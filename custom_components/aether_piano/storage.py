"""Coordinator, `.storage/aether_piano` persistence, ACLs, and real-time pub/sub."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from contextlib import suppress
import copy
from datetime import timedelta
from pathlib import Path
import re
import secrets
import time
from typing import Any

from homeassistant.auth.models import User
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import STORAGE_DIR, Store

from .broadcast import PianoBroadcastManager
from .composer import (
    PianoParams,
    clamp_float,
    normalize_character_weights,
    normalize_characters_list,
)
from .const import (
    CARD_SLUG,
    CHARACTER_OPTIONS,
    CONF_BRIGHTNESS,
    CONF_CHARACTER,
    CONF_CHARACTERS,
    CONF_CHARACTER_WEIGHTS,
    CONF_DEFAULT_FADE_OUT_MINUTES,
    CONF_DYNAMIC_MODE,
    CONF_FADE_IN_SECONDS,
    CONF_MAX_SUBSCRIBERS,
    CONF_NIGHT_HIGH_SHELF,
    CONF_PHRASE_SECONDS,
    CONF_SUSTAIN_RESONANCE,
    CONF_TARGET_SPEAKERS,
    CONF_TEMPO_BPM,
    CONF_VOLUME_LEVEL,
    CONF_WATCHDOG_MAX_RETRIES,
    CONF_WATCHDOG_MODE,
    DEFAULT_CHARACTER,
    DEFAULT_GLOBAL_SETTINGS,
    DEFAULT_PIANO_SETTINGS,
    DEFAULT_STOP_FADE_SECONDS,
    DYNAMIC_MODE_OPTIONS,
    DynamicMode,
    MAX_BRIGHTNESS,
    MAX_CARD_SETTINGS_ENTRIES,
    MAX_FADE_IN_SECONDS,
    MAX_FADE_OUT_MINUTES,
    MAX_MAX_SUBSCRIBERS,
    MAX_PHRASE_SECONDS,
    MAX_PREVIEW_CACHE_ENTRIES,
    MAX_SUSTAIN_RESONANCE,
    MAX_TEMPO_BPM,
    MAX_VOLUME_LEVEL,
    MAX_WATCHDOG_RETRIES,
    MIN_BRIGHTNESS,
    MIN_FADE_IN_SECONDS,
    MIN_FADE_OUT_MINUTES,
    MIN_MAX_SUBSCRIBERS,
    MIN_PHRASE_SECONDS,
    MIN_SUSTAIN_RESONANCE,
    MIN_TEMPO_BPM,
    MIN_VOLUME_LEVEL,
    MIN_WATCHDOG_RETRIES,
    PREVIEW_DURATION_SECONDS,
    PREVIEW_SIGN_EXPIRATION_SECONDS,
    STORAGE_KEY,
    STORAGE_VERSION,
    WATCHDOG_MODE_OPTIONS,
)
from .piano_synth import build_preview_wav_bytes
from .watchdog import PianoSpeakerWatchdog

SAFE_ID_RE = re.compile(r"[^a-zA-Z0-9_:-]+")


def _now_ms() -> int:
    return int(time.time() * 1000)


def _sanitize_slot_id(raw: Any, fallback: str = "default") -> str:
    cleaned = SAFE_ID_RE.sub("_", str(raw or "").strip())[:80]
    return cleaned if cleaned else fallback


def _normalize_speaker_list(raw: Any) -> list[str]:
    if isinstance(raw, str):
        items = [raw]
    elif isinstance(raw, (list, tuple)):
        items = list(raw)
    else:
        return []
    out: list[str] = []
    for item in items:
        if not isinstance(item, str):
            continue
        eid = item.strip()
        if eid.startswith("media_player.") and eid not in out:
            out.append(eid)
    return out[:12]


def _normalize_piano_settings(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Validate and clamp persisted Aether Piano musical, speaker, and guardrail settings."""
    src = raw if isinstance(raw, dict) else {}
    out = copy.deepcopy(DEFAULT_PIANO_SETTINGS)

    if CONF_TARGET_SPEAKERS in src:
        out[CONF_TARGET_SPEAKERS] = _normalize_speaker_list(src[CONF_TARGET_SPEAKERS])
    if CONF_VOLUME_LEVEL in src and src[CONF_VOLUME_LEVEL] is not None:
        out[CONF_VOLUME_LEVEL] = round(
            clamp_float(
                float(src[CONF_VOLUME_LEVEL]), MIN_VOLUME_LEVEL, MAX_VOLUME_LEVEL
            ),
            1,
        )
    if src.get(CONF_DYNAMIC_MODE) in DYNAMIC_MODE_OPTIONS:
        out[CONF_DYNAMIC_MODE] = str(src[CONF_DYNAMIC_MODE])
    if CONF_NIGHT_HIGH_SHELF in src and src[CONF_NIGHT_HIGH_SHELF] is not None:
        out[CONF_NIGHT_HIGH_SHELF] = bool(src[CONF_NIGHT_HIGH_SHELF])

    raw_char = (
        str(src[CONF_CHARACTER])
        if src.get(CONF_CHARACTER) in CHARACTER_OPTIONS
        else DEFAULT_CHARACTER
    )
    if CONF_CHARACTERS in src and src[CONF_CHARACTERS] is not None:
        chars_tuple = normalize_characters_list(src[CONF_CHARACTERS], raw_char)
        out[CONF_CHARACTERS] = list(chars_tuple)
        out[CONF_CHARACTER] = chars_tuple[0]
    elif src.get(CONF_CHARACTER) in CHARACTER_OPTIONS:
        out[CONF_CHARACTER] = raw_char
        out[CONF_CHARACTERS] = [raw_char]

    if CONF_CHARACTER_WEIGHTS in src and src[CONF_CHARACTER_WEIGHTS] is not None:
        out[CONF_CHARACTER_WEIGHTS] = dict(
            normalize_character_weights(src[CONF_CHARACTER_WEIGHTS])
        )

    if CONF_TEMPO_BPM in src and src[CONF_TEMPO_BPM] is not None:
        out[CONF_TEMPO_BPM] = int(
            round(clamp_float(float(src[CONF_TEMPO_BPM]), MIN_TEMPO_BPM, MAX_TEMPO_BPM))
        )
    if CONF_SUSTAIN_RESONANCE in src and src[CONF_SUSTAIN_RESONANCE] is not None:
        out[CONF_SUSTAIN_RESONANCE] = round(
            clamp_float(
                float(src[CONF_SUSTAIN_RESONANCE]),
                MIN_SUSTAIN_RESONANCE,
                MAX_SUSTAIN_RESONANCE,
            ),
            1,
        )
    if CONF_BRIGHTNESS in src and src[CONF_BRIGHTNESS] is not None:
        out[CONF_BRIGHTNESS] = round(
            clamp_float(float(src[CONF_BRIGHTNESS]), MIN_BRIGHTNESS, MAX_BRIGHTNESS), 1
        )
    if CONF_PHRASE_SECONDS in src and src[CONF_PHRASE_SECONDS] is not None:
        out[CONF_PHRASE_SECONDS] = round(
            clamp_float(
                float(src[CONF_PHRASE_SECONDS]), MIN_PHRASE_SECONDS, MAX_PHRASE_SECONDS
            ),
            1,
        )
    if CONF_FADE_IN_SECONDS in src and src[CONF_FADE_IN_SECONDS] is not None:
        out[CONF_FADE_IN_SECONDS] = int(
            clamp_float(
                float(src[CONF_FADE_IN_SECONDS]),
                MIN_FADE_IN_SECONDS,
                MAX_FADE_IN_SECONDS,
            )
        )
    if (
        CONF_DEFAULT_FADE_OUT_MINUTES in src
        and src[CONF_DEFAULT_FADE_OUT_MINUTES] is not None
    ):
        out[CONF_DEFAULT_FADE_OUT_MINUTES] = int(
            clamp_float(
                float(src[CONF_DEFAULT_FADE_OUT_MINUTES]),
                MIN_FADE_OUT_MINUTES,
                MAX_FADE_OUT_MINUTES,
            )
        )
    if src.get(CONF_WATCHDOG_MODE) in WATCHDOG_MODE_OPTIONS:
        out[CONF_WATCHDOG_MODE] = str(src[CONF_WATCHDOG_MODE])
    if CONF_WATCHDOG_MAX_RETRIES in src and src[CONF_WATCHDOG_MAX_RETRIES] is not None:
        out[CONF_WATCHDOG_MAX_RETRIES] = int(
            clamp_float(
                float(src[CONF_WATCHDOG_MAX_RETRIES]),
                MIN_WATCHDOG_RETRIES,
                MAX_WATCHDOG_RETRIES,
            )
        )
    if CONF_MAX_SUBSCRIBERS in src and src[CONF_MAX_SUBSCRIBERS] is not None:
        out[CONF_MAX_SUBSCRIBERS] = int(
            clamp_float(
                float(src[CONF_MAX_SUBSCRIBERS]),
                MIN_MAX_SUBSCRIBERS,
                MAX_MAX_SUBSCRIBERS,
            )
        )
    return out


def _normalize_card_settings_map(raw_map: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(raw_map, dict):
        return {}
    normalized: dict[str, dict[str, Any]] = {}
    for raw_key, entry in raw_map.items():
        if not isinstance(entry, dict):
            continue
        card_type = _sanitize_slot_id(entry.get("card_type") or CARD_SLUG, CARD_SLUG)
        card_id = _sanitize_slot_id(
            entry.get("card_id")
            or (str(raw_key).split(":", 1)[1] if ":" in str(raw_key) else raw_key)
        )
        slot_key = f"{card_type}:{card_id}"
        settings = entry.get("settings")
        base_cfg = entry.get("base_config")
        normalized[slot_key] = {
            "card_type": card_type,
            "card_id": card_id,
            "updated_at": int(entry.get("updated_at") or _now_ms()),
            "settings": dict(settings) if isinstance(settings, dict) else {},
            "base_config": dict(base_cfg) if isinstance(base_cfg, dict) else {},
        }
    if len(normalized) > MAX_CARD_SETTINGS_ENTRIES:
        keep = set(
            sorted(
                normalized.keys(),
                key=lambda k: int(normalized[k].get("updated_at") or 0),
                reverse=True,
            )[:MAX_CARD_SETTINGS_ENTRIES]
        )
        normalized = {k: v for k, v in normalized.items() if k in keep}
    return normalized


async def async_remove_all_storage(hass: HomeAssistant) -> None:
    """Completely remove `.storage/aether_piano` on integration removal."""
    store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
    with suppress(Exception):
        await store.async_remove()
    json_path = Path(hass.config.path(STORAGE_DIR, STORAGE_KEY))
    await hass.async_add_executor_job(lambda: json_path.unlink(missing_ok=True))


class AetherPianoCoordinator:
    """Central runtime coordinator linking ConfigEntry, Store, Broadcaster, Watchdog, Entities, and WS."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry | None = None,
    ) -> None:
        self.hass = hass
        self.entry = entry
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._lock = asyncio.Lock()
        self._loaded = False
        self._listeners: set[Callable[[], None]] = set()
        self._processed_ops: deque[str] = deque(maxlen=256)
        self._unsub_pulse: Callable[[], None] | None = None
        self._session_seed: int = secrets.SystemRandom().randint(1, 0x7FFFFFFF)
        self._preview_cache: dict[str, tuple[float, bytes]] = {}
        self._random_override: dict[str, Any] | None = None

        self._data: dict[str, Any] = {
            "schema_version": STORAGE_VERSION,
            "revision": 1,
            "global_settings": dict(DEFAULT_GLOBAL_SETTINGS),
            "piano_settings": dict(DEFAULT_PIANO_SETTINGS),
            "card_settings": {},
            "processed_ops": [],
        }

        self.broadcaster = PianoBroadcastManager()
        self.watchdog = PianoSpeakerWatchdog(
            hass,
            self.broadcaster,
            on_state_change=self._handle_runtime_state_change,
            on_wake_params=self.build_current_piano_params,
        )
        self.watchdog.set_config_getter(self.get_merged_config)

    def _effective_piano_settings(self) -> dict[str, Any]:
        """Return active ephemeral random recital settings when broadcasting, else saved settings."""
        if self._random_override is not None and self.broadcaster.is_broadcasting:
            return self._random_override
        if self._random_override is not None and not self.broadcaster.is_broadcasting:
            self._random_override = None
        return self._data["piano_settings"]

    def build_current_piano_params(self, *, new_seed: bool = False) -> PianoParams:
        """Construct normalized `PianoParams` from active (ephemeral or saved) piano settings."""
        if new_seed:
            self._session_seed = secrets.SystemRandom().randint(1, 0x7FFFFFFF)
        st = self._effective_piano_settings()
        chars = tuple(
            normalize_characters_list(
                st.get(CONF_CHARACTERS),
                str(st.get(CONF_CHARACTER) or DEFAULT_CHARACTER),
            )
        )
        weights = normalize_character_weights(st.get(CONF_CHARACTER_WEIGHTS))
        return PianoParams(
            seed=self._session_seed,
            character=chars[0],
            characters=chars,
            character_weights=weights,
            tempo_bpm=int(st[CONF_TEMPO_BPM]),
            sustain_resonance=float(st[CONF_SUSTAIN_RESONANCE]),
            brightness=float(st[CONF_BRIGHTNESS]),
            phrase_seconds=float(st[CONF_PHRASE_SECONDS]),
            dynamic_mode=str(st[CONF_DYNAMIC_MODE]),
            night_high_shelf=bool(st[CONF_NIGHT_HIGH_SHELF]),
        ).normalized()

    def get_preview_wav(self, preview_id: str) -> bytes | None:
        """Return cached finite preview WAV bytes if present and unexpired."""
        now = time.monotonic()
        expired = [k for k, (exp, _) in self._preview_cache.items() if now >= exp]
        for k in expired:
            self._preview_cache.pop(k, None)
        entry = self._preview_cache.get(preview_id)
        return entry[1] if entry is not None else None

    async def async_create_preview_clip(self, params: PianoParams) -> str:
        """Synthesize a 14s solo piano audition WAV clip in an executor job and cache briefly."""
        wav_bytes = await self.hass.async_add_executor_job(
            build_preview_wav_bytes,
            params.normalized(),
            PREVIEW_DURATION_SECONDS,
        )
        now = time.monotonic()
        expired = [k for k, (exp, _) in self._preview_cache.items() if now >= exp]
        for k in expired:
            self._preview_cache.pop(k, None)

        while len(self._preview_cache) >= MAX_PREVIEW_CACHE_ENTRIES:
            oldest_key = min(
                self._preview_cache.keys(),
                key=lambda k: self._preview_cache[k][0],
            )
            self._preview_cache.pop(oldest_key, None)

        preview_id = secrets.token_hex(16)
        self._preview_cache[preview_id] = (
            now + PREVIEW_SIGN_EXPIRATION_SECONDS + 30.0,
            wav_bytes,
        )
        return f"/api/aether_piano/preview/{preview_id}.wav"

    def attach_entry(self, entry: ConfigEntry) -> None:
        """Bind or update the active ConfigEntry and sync guardrail option overrides."""
        self.entry = entry
        entry_merged = {**dict(entry.data), **dict(entry.options)}
        current = dict(self._data["piano_settings"])
        for opt_key in (
            CONF_FADE_IN_SECONDS,
            CONF_DEFAULT_FADE_OUT_MINUTES,
            CONF_WATCHDOG_MODE,
            CONF_WATCHDOG_MAX_RETRIES,
            CONF_MAX_SUBSCRIBERS,
        ):
            if opt_key in entry_merged and entry_merged[opt_key] is not None:
                current[opt_key] = entry_merged[opt_key]
        self._data["piano_settings"] = _normalize_piano_settings(current)

    def get_merged_config(self) -> dict[str, Any]:
        """Return merged ConfigEntry data/options + live piano settings."""
        merged: dict[str, Any] = {}
        if self.entry is not None:
            merged.update(dict(self.entry.data))
            merged.update(dict(self.entry.options))
        merged.update(self._effective_piano_settings())
        return merged

    async def async_load(self) -> None:
        """Load persisted `.storage/aether_piano` settings once."""
        if self._loaded:
            return
        async with self._lock:
            if self._loaded:
                return
            stored = await self._store.async_load()
            if isinstance(stored, dict):
                g_settings = dict(DEFAULT_GLOBAL_SETTINGS)
                if isinstance(stored.get("global_settings"), dict):
                    if "admin_lock" in stored["global_settings"]:
                        g_settings["admin_lock"] = bool(
                            stored["global_settings"]["admin_lock"]
                        )
                    if "admin_control_only" in stored["global_settings"]:
                        g_settings["admin_control_only"] = bool(
                            stored["global_settings"]["admin_control_only"]
                        )
                p_settings = _normalize_piano_settings(stored.get("piano_settings"))
                card_settings = _normalize_card_settings_map(
                    stored.get("card_settings")
                )
                ops = [
                    str(op)
                    for op in (stored.get("processed_ops") or [])
                    if isinstance(op, str)
                ][-256:]
                self._processed_ops = deque(ops, maxlen=256)
                self._data = {
                    "schema_version": STORAGE_VERSION,
                    "revision": int(stored.get("revision") or 1),
                    "global_settings": g_settings,
                    "piano_settings": p_settings,
                    "card_settings": card_settings,
                    "processed_ops": list(self._processed_ops),
                }
            if self.entry is not None:
                self.attach_entry(self.entry)
            self._loaded = True

    def _discover_fallback_speakers(self) -> list[str]:
        """Return saved target speakers, or first available `media_player.*` if none saved."""
        saved = list(self._data["piano_settings"].get(CONF_TARGET_SPEAKERS) or [])
        if saved:
            return saved
        all_mp = sorted(
            st.entity_id
            for st in self.hass.states.async_all("media_player")
            if st.state not in ("unavailable", "unknown")
        )
        return [all_mp[0]] if all_mp else []

    async def async_play(
        self,
        entity_ids: list[str] | None = None,
        *,
        dynamic_mode: str | None = None,
        character: str | None = None,
        characters: list[str] | None = None,
        tempo_bpm: int | None = None,
        volume_level: float | None = None,
        duration_minutes: int | None = None,
        fade_in_seconds: int | None = None,
        watchdog_mode: str | None = None,
    ) -> list[str]:
        """Start procedural classical piano streaming on selected or saved speakers."""
        await self.async_load()
        self._random_override = None
        updates: dict[str, Any] = {}
        explicit_targets = _normalize_speaker_list(entity_ids) if entity_ids else []
        if explicit_targets:
            updates[CONF_TARGET_SPEAKERS] = explicit_targets
        if dynamic_mode in DYNAMIC_MODE_OPTIONS:
            updates[CONF_DYNAMIC_MODE] = dynamic_mode
        if characters:
            norm_chars = list(normalize_characters_list(characters, character or DEFAULT_CHARACTER))
            updates[CONF_CHARACTERS] = norm_chars
            updates[CONF_CHARACTER] = norm_chars[0]
        elif character in CHARACTER_OPTIONS:
            updates[CONF_CHARACTER] = character
            updates[CONF_CHARACTERS] = [character]
        if tempo_bpm is not None:
            updates[CONF_TEMPO_BPM] = tempo_bpm
        if volume_level is not None:
            updates[CONF_VOLUME_LEVEL] = volume_level

        if updates:
            await self.async_update_piano_settings(updates, apply_volume_now=False)

        targets = explicit_targets or self._discover_fallback_speakers()
        if not targets:
            raise HomeAssistantError(
                "Select at least one media_player speaker before starting Aether Piano."
            )

        if not self._data["piano_settings"].get(CONF_TARGET_SPEAKERS):
            await self.async_update_piano_settings(
                {CONF_TARGET_SPEAKERS: targets}, apply_volume_now=False
            )

        params = self.build_current_piano_params(
            new_seed=not self.broadcaster.is_broadcasting
        )
        started = await self.watchdog.async_start_speakers(
            targets,
            duration_minutes=duration_minutes,
            fade_in_seconds=fade_in_seconds,
            watchdog_mode=watchdog_mode,
            volume_percent=(
                float(self._data["piano_settings"][CONF_VOLUME_LEVEL])
                if volume_level is not None
                else None
            ),
            params_override=params,
        )
        self._ensure_pulse_timer()
        self._notify_subscribers()
        return started

    async def async_start_random_session(
        self,
        entity_ids: list[str] | None = None,
        *,
        dynamic_mode: str | None = None,
        volume_level: float | None = None,
        duration_minutes: int | None = None,
        fade_in_seconds: int | None = None,
        watchdog_mode: str | None = None,
    ) -> list[str]:
        """Start an ephemeral randomized solo piano recital that reverts to saved settings on Stop."""
        await self.async_load()
        explicit_targets = _normalize_speaker_list(entity_ids) if entity_ids else []
        targets = explicit_targets or self._discover_fallback_speakers()
        if not targets:
            raise HomeAssistantError(
                "Select at least one media_player speaker before starting a random recital."
            )

        if not self._data["piano_settings"].get(CONF_TARGET_SPEAKERS):
            await self.async_update_piano_settings(
                {CONF_TARGET_SPEAKERS: targets}, apply_volume_now=False
            )

        rng = secrets.SystemRandom()
        saved = copy.deepcopy(self._data["piano_settings"])
        persona_count = rng.choice([2, 2, 3, 1])
        picked_chars = rng.sample(list(CHARACTER_OPTIONS), k=persona_count)
        rand_weights = {
            c: float(rng.randint(35, 85) if c in picked_chars else rng.randint(15, 45))
            for c in CHARACTER_OPTIONS
        }
        chosen_dyn = (
            dynamic_mode
            if dynamic_mode in DYNAMIC_MODE_OPTIONS
            else str(saved[CONF_DYNAMIC_MODE])
        )
        ephemeral = _normalize_piano_settings(
            {
                **saved,
                CONF_TARGET_SPEAKERS: targets,
                CONF_VOLUME_LEVEL: (
                    volume_level
                    if volume_level is not None
                    else saved[CONF_VOLUME_LEVEL]
                ),
                CONF_DYNAMIC_MODE: chosen_dyn,
                CONF_CHARACTER: picked_chars[0],
                CONF_CHARACTERS: picked_chars,
                CONF_CHARACTER_WEIGHTS: rand_weights,
                CONF_TEMPO_BPM: rng.randint(52, 92),
                CONF_SUSTAIN_RESONANCE: round(rng.uniform(28.0, 88.0), 0),
                CONF_BRIGHTNESS: round(rng.uniform(30.0, 84.0), 0),
                CONF_PHRASE_SECONDS: float(rng.choice([34, 38, 42, 46, 50])),
            }
        )
        self._random_override = ephemeral
        self._session_seed = rng.randint(1, 0x7FFFFFFF)
        params = PianoParams(
            seed=self._session_seed,
            character=ephemeral[CONF_CHARACTER],
            characters=tuple(ephemeral[CONF_CHARACTERS]),
            character_weights=normalize_character_weights(
                ephemeral[CONF_CHARACTER_WEIGHTS]
            ),
            tempo_bpm=int(ephemeral[CONF_TEMPO_BPM]),
            sustain_resonance=float(ephemeral[CONF_SUSTAIN_RESONANCE]),
            brightness=float(ephemeral[CONF_BRIGHTNESS]),
            phrase_seconds=float(ephemeral[CONF_PHRASE_SECONDS]),
            dynamic_mode=str(ephemeral[CONF_DYNAMIC_MODE]),
            night_high_shelf=bool(ephemeral[CONF_NIGHT_HIGH_SHELF]),
        ).normalized()

        if self.broadcaster.is_broadcasting:
            self.broadcaster.update_params(params, splice_phrase=True)

        started = await self.watchdog.async_start_speakers(
            targets,
            duration_minutes=duration_minutes,
            fade_in_seconds=fade_in_seconds,
            watchdog_mode=watchdog_mode,
            volume_percent=(
                float(ephemeral[CONF_VOLUME_LEVEL])
                if volume_level is not None
                else None
            ),
            params_override=params,
        )
        self._ensure_pulse_timer()
        self._notify_subscribers()
        return started

    async def async_toggle_play_stop(self) -> str:
        """Toggle between playing on target speakers and smoothly fading out to stopped."""
        await self.async_load()
        if self.broadcaster.is_broadcasting:
            await self.watchdog.async_stop_speakers(
                None, fade_out_seconds=DEFAULT_STOP_FADE_SECONDS
            )
            self._random_override = None
            self._ensure_pulse_timer()
            self._notify_subscribers()
            return "stopped"
        await self.async_play()
        return "playing"

    async def async_next_phrase(self) -> None:
        """Compose and crossfade into a fresh classical piano phrase (or persona hand-off) immediately."""
        await self.async_load()
        self._session_seed = secrets.SystemRandom().randint(1, 0x7FFFFFFF)
        if self.broadcaster.is_broadcasting:
            self.broadcaster.trigger_next_phrase()
        self._notify_subscribers()

    async def async_update_piano_settings(
        self,
        partial: dict[str, Any],
        *,
        apply_volume_now: bool = True,
    ) -> dict[str, Any]:
        """Persist updated musical/dynamic/volume settings and hot-sync active playback."""
        await self.async_load()
        volume_changed = CONF_VOLUME_LEVEL in partial and partial[CONF_VOLUME_LEVEL] is not None
        async with self._lock:
            base_settings = (
                dict(self._random_override)
                if self._random_override is not None and self.broadcaster.is_broadcasting
                else dict(self._data["piano_settings"])
            )
            merged = {**base_settings, **partial}
            if CONF_CHARACTER in partial and CONF_CHARACTERS not in partial:
                # Single-character entity/service change promotes that character cleanly
                c_val = str(partial[CONF_CHARACTER])
                if c_val in CHARACTER_OPTIONS:
                    existing_chars = list(base_settings.get(CONF_CHARACTERS) or [])
                    if len(existing_chars) <= 1:
                        merged[CONF_CHARACTERS] = [c_val]
                    else:
                        merged[CONF_CHARACTERS] = [c_val] + [
                            x for x in existing_chars if x != c_val
                        ]
            normalized = _normalize_piano_settings(merged)
            self._random_override = None
            self._data["piano_settings"] = normalized
            self._data["revision"] = int(self._data["revision"]) + 1
            await self._store.async_save(self._data)

        if self.broadcaster.is_broadcasting:
            self.broadcaster.update_params(self.build_current_piano_params())

        if volume_changed and apply_volume_now:
            vol_targets = (
                self.watchdog.active_speakers
                or list(normalized.get(CONF_TARGET_SPEAKERS) or [])
            )
            if vol_targets:
                await self.watchdog.async_apply_volume_percent(
                    float(normalized[CONF_VOLUME_LEVEL]), vol_targets
                )

        self._notify_subscribers()
        return copy.deepcopy(normalized)

    @callback
    def _ensure_pulse_timer(self) -> None:
        """Run a 2s buffer/status refresh timer ONLY while actively broadcasting."""
        if self.broadcaster.is_broadcasting:
            if self._unsub_pulse is None:
                self._unsub_pulse = async_track_time_interval(
                    self.hass,
                    self._handle_pulse_tick,
                    timedelta(seconds=2),
                )
        else:
            self._random_override = None
            if self._unsub_pulse is not None:
                with suppress(Exception):
                    self._unsub_pulse()
                self._unsub_pulse = None

    @callback
    def _handle_pulse_tick(self, _now: Any) -> None:
        if not self.broadcaster.is_broadcasting:
            self._ensure_pulse_timer()
        self._notify_subscribers()

    @callback
    def _handle_runtime_state_change(self) -> None:
        if not self.broadcaster.is_broadcasting:
            self._random_override = None
        self._ensure_pulse_timer()
        self._notify_subscribers()

    @callback
    def async_subscribe(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Subscribe an entity or WebSocket callback to real-time updates."""
        self._listeners.add(listener)

        @callback
        def _unsub() -> None:
            self._listeners.discard(listener)

        return _unsub

    @callback
    def _notify_subscribers(self) -> None:
        for listener in list(self._listeners):
            listener()

    @property
    def piano_settings(self) -> dict[str, Any]:
        """Return a copy of persisted default piano & speaker settings."""
        return copy.deepcopy(self._data["piano_settings"])

    def get_status_payload(self) -> dict[str, Any]:
        """Build unified live status payload for HA entities, card UI, and diagnostics."""
        st = self._effective_piano_settings()
        active_speakers = self.watchdog.active_speakers
        playback_status = self.broadcaster.playback_status
        is_bcast = self.broadcaster.is_broadcasting
        chars = list(
            normalize_characters_list(
                st.get(CONF_CHARACTERS),
                str(st.get(CONF_CHARACTER) or DEFAULT_CHARACTER),
            )
        )
        weights = dict(normalize_character_weights(st.get(CONF_CHARACTER_WEIGHTS)))
        active_char = (
            self.broadcaster.current_character if is_bcast else chars[0]
        )
        return {
            "status": playback_status,
            "is_broadcasting": is_bcast,
            "is_buffering": self.broadcaster.is_buffering,
            "random_mode_active": bool(self._random_override is not None and is_bcast),
            "session_seed": self._session_seed,
            "target_speakers": list(st.get(CONF_TARGET_SPEAKERS) or []),
            "active_speakers": active_speakers,
            "subscriber_count": len(active_speakers),
            "subscribers": self.watchdog.subscribers_public,
            "volume_level": st[CONF_VOLUME_LEVEL],
            "dynamic_mode": st[CONF_DYNAMIC_MODE],
            "nighttime_enabled": st[CONF_DYNAMIC_MODE] == DynamicMode.NIGHTTIME.value,
            "night_high_shelf": bool(st[CONF_NIGHT_HIGH_SHELF]),
            "character": chars[0],
            "characters": chars,
            "character_weights": weights,
            "active_character": active_char,
            "handoffs_completed": self.broadcaster.handoffs_completed,
            "tempo_bpm": st[CONF_TEMPO_BPM],
            "sustain_resonance": st[CONF_SUSTAIN_RESONANCE],
            "brightness": st[CONF_BRIGHTNESS],
            "phrase_seconds": st[CONF_PHRASE_SECONDS],
            "current_key": self.broadcaster.current_key_name,
            "phrases_generated": self.broadcaster.phrases_generated,
            "last_phrase_synth_ms": self.broadcaster.last_phrase_synth_ms,
            "buffer_seconds": self.broadcaster.buffer_seconds,
            "fade_in_seconds": st[CONF_FADE_IN_SECONDS],
            "default_fade_out_minutes": st[CONF_DEFAULT_FADE_OUT_MINUTES],
            "watchdog_mode": st[CONF_WATCHDOG_MODE],
            "watchdog_max_retries": st[CONF_WATCHDOG_MAX_RETRIES],
            "max_subscribers": st[CONF_MAX_SUBSCRIBERS],
            "watchdog_reconnects": self.watchdog.total_reconnects,
            "last_error": self.watchdog.last_error,
        }

    def get_state_for_user(self, _user_id: str | None = None) -> dict[str, Any]:
        """Return full WebSocket state snapshot for authenticated household accounts."""
        return {
            "revision": self._data["revision"],
            "global_settings": copy.deepcopy(self._data["global_settings"]),
            "card_settings": copy.deepcopy(self._data.get("card_settings", {})),
            "piano": self.get_status_payload(),
        }

    async def async_mutate(
        self,
        *,
        user: User | None,
        action: str,
        payload: dict[str, Any],
        op_id: str | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Execute an ACL-enforced mutation from the bundled `<aether-piano>` card."""
        await self.async_load()
        user_id = user.id if user else None
        is_admin = bool(user and user.is_admin)

        async with self._lock:
            if op_id and op_id in self._processed_ops:
                return (
                    self.get_state_for_user(user_id),
                    {"deduplicated": True, "op_id": op_id},
                )
            admin_control_only = bool(
                self._data["global_settings"].get("admin_control_only")
            )
            admin_lock = bool(self._data["global_settings"].get("admin_lock", True))

        meta: dict[str, Any] = {}

        if action == "update_global_settings":
            if not is_admin:
                raise Unauthorized
            async with self._lock:
                if "admin_lock" in payload:
                    self._data["global_settings"]["admin_lock"] = bool(
                        payload["admin_lock"]
                    )
                if "admin_control_only" in payload:
                    self._data["global_settings"]["admin_control_only"] = bool(
                        payload["admin_control_only"]
                    )
                self._data["revision"] = int(self._data["revision"]) + 1
                if op_id:
                    self._processed_ops.append(op_id)
                    self._data["processed_ops"] = list(self._processed_ops)
                await self._store.async_save(self._data)
            self._notify_subscribers()

        elif action == "update_card_settings":
            if (admin_lock or admin_control_only) and not is_admin:
                raise Unauthorized
            async with self._lock:
                card_type = _sanitize_slot_id(
                    payload.get("card_type") or CARD_SLUG, CARD_SLUG
                )
                card_id = _sanitize_slot_id(payload.get("card_id") or "default")
                slot_key = f"{card_type}:{card_id}"
                raw_settings = payload.get("settings")
                raw_base = payload.get("base_config")
                card_map = self._data.setdefault("card_settings", {})
                card_map[slot_key] = {
                    "card_type": card_type,
                    "card_id": card_id,
                    "updated_at": _now_ms(),
                    "settings": (
                        dict(raw_settings) if isinstance(raw_settings, dict) else {}
                    ),
                    "base_config": dict(raw_base) if isinstance(raw_base, dict) else {},
                }
                if len(card_map) > MAX_CARD_SETTINGS_ENTRIES:
                    oldest = sorted(
                        card_map.keys(),
                        key=lambda k: int(card_map[k].get("updated_at") or 0),
                    )[: len(card_map) - MAX_CARD_SETTINGS_ENTRIES]
                    for old_key in oldest:
                        card_map.pop(old_key, None)
                self._data["revision"] = int(self._data["revision"]) + 1
                if op_id:
                    self._processed_ops.append(op_id)
                    self._data["processed_ops"] = list(self._processed_ops)
                await self._store.async_save(self._data)
            self._notify_subscribers()

        elif action in ("update_piano", "update_mixer"):
            if admin_control_only and not is_admin:
                raise Unauthorized
            allowed_keys = {
                CONF_TARGET_SPEAKERS,
                CONF_VOLUME_LEVEL,
                CONF_DYNAMIC_MODE,
                CONF_NIGHT_HIGH_SHELF,
                CONF_CHARACTER,
                CONF_CHARACTERS,
                CONF_CHARACTER_WEIGHTS,
                CONF_TEMPO_BPM,
                CONF_SUSTAIN_RESONANCE,
                CONF_BRIGHTNESS,
                CONF_PHRASE_SECONDS,
                CONF_WATCHDOG_MODE,
            }
            filtered = {k: v for k, v in payload.items() if k in allowed_keys}
            if "nighttime_enabled" in payload and CONF_DYNAMIC_MODE not in filtered:
                filtered[CONF_DYNAMIC_MODE] = (
                    DynamicMode.NIGHTTIME.value
                    if payload["nighttime_enabled"]
                    else DynamicMode.DAYTIME.value
                )
            await self.async_update_piano_settings(filtered)
            if op_id:
                async with self._lock:
                    self._processed_ops.append(op_id)
                    self._data["processed_ops"] = list(self._processed_ops)
                    await self._store.async_save(self._data)

        elif action in ("play", "start_speakers"):
            if admin_control_only and not is_admin:
                raise Unauthorized
            raw_targets = payload.get("entity_ids") or payload.get("target_speakers")
            duration_raw = payload.get("duration_minutes")
            duration_val = (
                int(duration_raw)
                if isinstance(duration_raw, (int, float)) and int(duration_raw) > 0
                else None
            )
            try:
                started = await self.async_play(
                    _normalize_speaker_list(raw_targets) if raw_targets else None,
                    dynamic_mode=payload.get(CONF_DYNAMIC_MODE),
                    character=payload.get(CONF_CHARACTER),
                    characters=payload.get(CONF_CHARACTERS),
                    tempo_bpm=payload.get(CONF_TEMPO_BPM),
                    volume_level=payload.get(CONF_VOLUME_LEVEL),
                    duration_minutes=duration_val,
                )
            except HomeAssistantError as err:
                raise ValueError(str(err)) from err
            meta["started_speakers"] = started

        elif action in ("random", "random_speakers"):
            if admin_control_only and not is_admin:
                raise Unauthorized
            raw_targets = payload.get("entity_ids") or payload.get("target_speakers")
            duration_raw = payload.get("duration_minutes")
            duration_val = (
                int(duration_raw)
                if isinstance(duration_raw, (int, float)) and int(duration_raw) > 0
                else None
            )
            try:
                started = await self.async_start_random_session(
                    _normalize_speaker_list(raw_targets) if raw_targets else None,
                    dynamic_mode=payload.get(CONF_DYNAMIC_MODE),
                    volume_level=payload.get(CONF_VOLUME_LEVEL),
                    duration_minutes=duration_val,
                )
            except HomeAssistantError as err:
                raise ValueError(str(err)) from err
            meta["started_speakers"] = started
            meta["random_mode_active"] = True

        elif action in ("stop", "stop_speakers"):
            if admin_control_only and not is_admin:
                raise Unauthorized
            raw_targets = payload.get("entity_ids")
            fade_sec = float(
                payload.get("fade_out_seconds", DEFAULT_STOP_FADE_SECONDS)
            )
            targets = _normalize_speaker_list(raw_targets) if raw_targets else None
            stopped = await self.watchdog.async_stop_speakers(
                targets, fade_out_seconds=fade_sec
            )
            if not self.broadcaster.is_broadcasting:
                self._random_override = None
            self._ensure_pulse_timer()
            self._notify_subscribers()
            meta["stopped_speakers"] = stopped

        elif action in ("next_phrase", "reroll_seed"):
            if admin_control_only and not is_admin:
                raise Unauthorized
            await self.async_next_phrase()

        elif action in ("create_preview", "preview_soundscape"):
            preview_params = self.build_current_piano_params()
            raw_path = await self.async_create_preview_clip(preview_params)
            meta["preview_raw_path"] = raw_path
            meta["preview"] = {
                "duration_seconds": PREVIEW_DURATION_SECONDS,
                "seed": preview_params.seed,
                "key": self.broadcaster.current_key_name,
                "character": preview_params.character,
                "characters": list(preview_params.characters),
                "tempo_bpm": preview_params.tempo_bpm,
                "dynamic_mode": preview_params.dynamic_mode,
                "night_high_shelf": preview_params.night_high_shelf,
            }

        else:
            raise ValueError(f"Unsupported mutation action: {action}")

        snapshot = self.get_state_for_user(user_id)
        meta["revision"] = snapshot["revision"]
        return snapshot, meta

    async def async_unload(self) -> None:
        """Stop pulse timer, shut down speakers/broadcaster, and clear listeners."""
        self._random_override = None
        if self._unsub_pulse is not None:
            with suppress(Exception):
                self._unsub_pulse()
            self._unsub_pulse = None
        await self.watchdog.async_shutdown()
        self._preview_cache.clear()
        self._listeners.clear()
