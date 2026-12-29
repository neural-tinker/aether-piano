"""Per-speaker controller, Cast-safe LAN URL resolver, volume sync, and stream watchdog."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import timedelta
from functools import partial
import ipaddress
import logging
import math
import socket
import time
from typing import Any
from urllib.parse import urlparse

from homeassistant.components.http.auth import (
    STORAGE_KEY as HTTP_AUTH_STORAGE_KEY,
    async_sign_path,
)
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.network import NoURLAvailableError, get_url

from .broadcast import PianoBroadcastManager, SubscriberCursor
from .composer import PianoParams, clamp_float
from .const import (
    ABNORMAL_HTTP_DROP_GRACE_SECONDS,
    CAST_CHIME_SILENCE_SECONDS,
    CONF_DEFAULT_FADE_OUT_MINUTES,
    CONF_FADE_IN_SECONDS,
    CONF_INTERNAL_URL_OVERRIDE,
    CONF_MAX_SUBSCRIBERS,
    CONF_WATCHDOG_MAX_RETRIES,
    CONF_WATCHDOG_MODE,
    DEFAULT_FADE_IN_SECONDS,
    DEFAULT_FADE_OUT_MINUTES,
    DEFAULT_MAX_SUBSCRIBERS,
    DEFAULT_STOP_FADE_SECONDS,
    DEFAULT_WATCHDOG_MAX_RETRIES,
    DEFAULT_WATCHDOG_MODE,
    MAX_DURATION_MINUTES,
    MAX_FADE_IN_SECONDS,
    MAX_FADE_OUT_MINUTES,
    MAX_MAX_SUBSCRIBERS,
    MAX_WATCHDOG_RETRIES,
    MIN_DURATION_MINUTES,
    MIN_FADE_IN_SECONDS,
    MIN_FADE_OUT_MINUTES,
    MIN_MAX_SUBSCRIBERS,
    MIN_STOP_FADE_SECONDS,
    MIN_WATCHDOG_RETRIES,
    RECONNECT_VOLUME_RAMP_SECONDS,
    RECONNECT_VOLUME_RAMP_STEPS,
    STARTUP_STREAM_CONNECT_TIMEOUT_SECONDS,
    STATION_TITLE,
    STREAM_SIGN_EXPIRATION_SECONDS,
    SubscriberState,
    WatchdogMode,
)

_LOGGER = logging.getLogger(__name__)

CLOUD_HOST_SUFFIXES = (".ui.nabu.casa", ".nabu.casa")
STOPPED_MEDIA_STATES = frozenset({"idle", "off", "standby", "paused"})
UNAVAILABLE_MEDIA_STATES = frozenset({"unavailable", "unknown"})


def _is_valid_non_loopback_ipv4(raw_host: str | None) -> bool:
    if not raw_host:
        return False
    try:
        addr = ipaddress.ip_address(str(raw_host).strip())
    except ValueError:
        return False
    return (
        isinstance(addr, ipaddress.IPv4Address)
        and not addr.is_loopback
        and not addr.is_unspecified
    )


def _is_ip_literal(raw_host: str | None) -> bool:
    if not raw_host:
        return False
    try:
        ipaddress.ip_address(str(raw_host).strip())
        return True
    except ValueError:
        return False


def _is_cast_unresolvable_local_hostname(hostname: str | None) -> bool:
    if not hostname:
        return True
    host = hostname.strip().lower()
    if _is_ip_literal(host):
        return False
    if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        return True
    return "." not in host


def _detect_local_ipv4_sync(hass: HomeAssistant) -> str | None:
    api = getattr(getattr(hass, "config", None), "api", None)
    api_ip = getattr(api, "local_ip", None)
    if isinstance(api_ip, str) and _is_valid_non_loopback_ipv4(api_ip):
        return api_ip.strip()

    for probe_target in ("192.0.2.1", "224.0.0.251"):
        sock: socket.socket | None = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.connect((probe_target, 80))
            candidate = sock.getsockname()[0]
            if _is_valid_non_loopback_ipv4(candidate):
                return candidate
        except OSError:
            continue
        finally:
            if sock is not None:
                with suppress(OSError):
                    sock.close()
    return None


async def _async_detect_local_ipv4(hass: HomeAssistant) -> str | None:
    api = getattr(getattr(hass, "config", None), "api", None)
    api_ip = getattr(api, "local_ip", None)
    if isinstance(api_ip, str) and _is_valid_non_loopback_ipv4(api_ip):
        return api_ip.strip()

    with suppress(Exception):
        from homeassistant.components.network import async_get_source_ip

        src_ip = await async_get_source_ip(hass)
        if isinstance(src_ip, str) and _is_valid_non_loopback_ipv4(src_ip):
            return src_ip.strip()

    return _detect_local_ipv4_sync(hass)


def _get_ha_http_port_and_ssl(hass: HomeAssistant) -> tuple[int, bool]:
    api = getattr(getattr(hass, "config", None), "api", None)
    api_port = getattr(api, "port", None)
    http_port = getattr(getattr(hass, "http", None), "server_port", None)
    port = int(api_port or http_port or 8123)
    use_ssl = bool(getattr(api, "use_ssl", False))
    return port, use_ssl


def _rewrite_mdns_url_to_lan_ip(base_url: str, lan_ip: str | None) -> str:
    if not lan_ip or not _is_valid_non_loopback_ipv4(lan_ip):
        return base_url
    parsed = urlparse(base_url)
    if parsed.scheme != "http" or not parsed.hostname:
        return base_url
    if _is_cast_unresolvable_local_hostname(parsed.hostname):
        port_part = f":{parsed.port}" if parsed.port else ""
        return f"http://{lan_ip}{port_part}"
    return base_url


def validate_local_base_url(raw_url: str | None) -> str | None:
    """Validate an explicit local LAN HTTP(S) base URL and reject cloud Nabu Casa URLs."""
    if raw_url is None:
        return None
    cleaned = str(raw_url).strip().rstrip("/")
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or not parsed.hostname:
        raise ValueError("Internal URL must be a valid http:// or https:// base URL.")
    host = parsed.hostname.lower()
    if any(host.endswith(suffix) for suffix in CLOUD_HOST_SUFFIXES):
        raise ValueError("Cloud URLs are not allowed for local piano audio streaming.")
    return f"{parsed.scheme}://{parsed.netloc}"


def _resolve_local_lan_base_url_with_ip(
    hass: HomeAssistant,
    internal_url_override: str | None = None,
    detected_lan_ip: str | None = None,
) -> str:
    override = validate_local_base_url(internal_url_override)
    if override:
        return override

    port, use_ssl = _get_ha_http_port_and_ssl(hass)

    try:
        resolved = get_url(
            hass,
            allow_internal=True,
            allow_external=False,
            allow_cloud=False,
            prefer_external=False,
            allow_ip=True,
        )
        validated = validate_local_base_url(resolved)
        if validated:
            return _rewrite_mdns_url_to_lan_ip(validated, detected_lan_ip)
    except (NoURLAvailableError, ValueError):
        pass

    if not use_ssl and detected_lan_ip and _is_valid_non_loopback_ipv4(detected_lan_ip):
        return f"http://{detected_lan_ip}:{port}"

    try:
        resolved_ext = get_url(
            hass,
            allow_internal=True,
            allow_external=True,
            allow_cloud=False,
            prefer_external=False,
            allow_ip=True,
        )
        validated_ext = validate_local_base_url(resolved_ext)
        if validated_ext:
            return _rewrite_mdns_url_to_lan_ip(validated_ext, detected_lan_ip)
    except (NoURLAvailableError, ValueError):
        pass

    return f"http://127.0.0.1:{port}"


def resolve_local_lan_base_url(
    hass: HomeAssistant, internal_url_override: str | None = None
) -> str:
    """Synchronous LAN base URL resolver used by Config Flow validation and unit tests."""
    lan_ip = _detect_local_ipv4_sync(hass)
    return _resolve_local_lan_base_url_with_ip(hass, internal_url_override, lan_ip)


async def async_resolve_local_lan_base_url(
    hass: HomeAssistant, internal_url_override: str | None = None
) -> str:
    """Async Cast-safe LAN base URL resolver using Home Assistant's network discovery."""
    override = validate_local_base_url(internal_url_override)
    if override:
        return override
    lan_ip = await _async_detect_local_ipv4(hass)
    return _resolve_local_lan_base_url_with_ip(hass, None, lan_ip)


@dataclass
class ManagedSubscriber:
    """Runtime watchdog & timer state for one subscribed `media_player` speaker."""

    entity_id: str
    subscriber_id: str
    stream_token: str
    fade_in_seconds: int
    watchdog_mode: str
    duration_minutes: int | None
    last_known_volume: float | None = None
    pre_mute_volume: float | None = None
    volume_muted_for_recovery: bool = False
    state: str = SubscriberState.STARTING.value
    reconnect_count: int = 0
    consecutive_failures: int = 0
    saw_unavailable: bool = False
    abnormal_http_drop: bool = False
    disarmed: bool = False
    launching: bool = True
    has_played: bool = False
    stream_ever_connected: bool = False
    launch_completed_monotonic: float = field(default_factory=time.monotonic)
    joined_at: float = field(default_factory=time.time)
    unsub_state_listener: Callable[[], None] | None = None
    timer_task: asyncio.Task[None] | None = None
    recovery_task: asyncio.Task[None] | None = None
    startup_task: asyncio.Task[None] | None = None
    drop_grace_task: asyncio.Task[None] | None = None

    def to_public_dict(self) -> dict[str, Any]:
        """Serialize safe public status fields (omitting cryptographic stream_token)."""
        return {
            "entity_id": self.entity_id,
            "subscriber_id": self.subscriber_id[:8],
            "state": self.state,
            "fade_in_seconds": self.fade_in_seconds,
            "watchdog_mode": self.watchdog_mode,
            "duration_minutes": self.duration_minutes,
            "reconnect_count": self.reconnect_count,
        }


class PianoSpeakerWatchdog:
    """Manage per-speaker LIVE classical piano WAV launch, volume sync, timers, and Cast recovery."""

    def __init__(
        self,
        hass: HomeAssistant,
        broadcaster: PianoBroadcastManager,
        *,
        on_state_change: Callable[[], None] | None = None,
        on_wake_params: Callable[[], PianoParams] | None = None,
        chime_silence_seconds: float = CAST_CHIME_SILENCE_SECONDS,
        reconnect_ramp_seconds: float = RECONNECT_VOLUME_RAMP_SECONDS,
        reconnect_ramp_steps: int = RECONNECT_VOLUME_RAMP_STEPS,
        base_backoff_seconds: float = 2.0,
        startup_timeout_seconds: float = STARTUP_STREAM_CONNECT_TIMEOUT_SECONDS,
        http_drop_grace_seconds: float = ABNORMAL_HTTP_DROP_GRACE_SECONDS,
    ) -> None:
        self.hass = hass
        self.broadcaster = broadcaster
        self._on_state_change = on_state_change
        self._on_wake_params = on_wake_params

        self._chime_silence_seconds = max(0.0, float(chime_silence_seconds))
        self._reconnect_ramp_seconds = max(0.0, float(reconnect_ramp_seconds))
        self._reconnect_ramp_steps = max(1, int(reconnect_ramp_steps))
        self._base_backoff_seconds = max(0.0, float(base_backoff_seconds))
        self._startup_timeout_seconds = max(0.0, float(startup_timeout_seconds))
        self._http_drop_grace_seconds = max(0.0, float(http_drop_grace_seconds))

        self._subscribers: dict[str, ManagedSubscriber] = {}
        self._starting_targets: set[str] = set()
        self._canceled_start_targets: set[str] = set()
        self._cancel_all_starts: bool = False
        self._total_reconnects: int = 0
        self._last_error: str | None = None
        self._recent_events: deque[dict[str, Any]] = deque(maxlen=40)
        self._config_getter: Callable[[], dict[str, Any]] = lambda: {}
        self._lock = asyncio.Lock()

    def set_config_getter(self, getter: Callable[[], dict[str, Any]]) -> None:
        """Bind callback returning merged configuration & live piano settings."""
        self._config_getter = getter

    @property
    def total_reconnects(self) -> int:
        """Return total watchdog reconnects across the current/last session."""
        return self._total_reconnects

    @property
    def last_error(self) -> str | None:
        """Return the most recent speaker stream startup or recovery failure message."""
        return self._last_error or self.broadcaster.last_error

    @property
    def active_speakers(self) -> list[str]:
        """Return sorted list of currently subscribed `media_player` entity IDs."""
        return sorted(self._subscribers.keys())

    @property
    def active_or_starting_speakers(self) -> list[str]:
        """Return sorted list of subscribed or currently waking `media_player` entity IDs."""
        return sorted(set(self._subscribers.keys()) | set(self._starting_targets))

    @property
    def subscribers_public(self) -> list[dict[str, Any]]:
        """Return public subscriber status dicts for sensors and WebSocket clients."""
        return [
            self._subscribers[eid].to_public_dict()
            for eid in sorted(self._subscribers.keys())
        ]

    @property
    def recent_events(self) -> list[dict[str, Any]]:
        """Return recent watchdog events for redacted diagnostics."""
        return list(self._recent_events)

    def _record_event(self, entity_id: str, event_type: str, detail: str = "") -> None:
        self._recent_events.append(
            {
                "timestamp": round(time.time(), 2),
                "entity_id": entity_id,
                "event": event_type,
                "detail": detail,
            }
        )

    def _emit_change(self) -> None:
        if self._on_state_change is not None:
            self._on_state_change()

    async def _async_build_signed_stream_url(
        self, cursor: SubscriberCursor
    ) -> tuple[str, str]:
        """Build Cast-safe local LAN signed `/api/aether_piano/stream/<id>/<token>.wav?authSig=...` URL."""
        cfg = self._config_getter()
        base_url = await async_resolve_local_lan_base_url(
            self.hass, cfg.get(CONF_INTERNAL_URL_OVERRIDE)
        )
        raw_path = (
            f"/api/aether_piano/stream/{cursor.subscriber_id}/{cursor.stream_token}.wav"
        )
        try:
            use_content_user = HTTP_AUTH_STORAGE_KEY in self.hass.data
            signed_path = async_sign_path(
                self.hass,
                raw_path,
                timedelta(seconds=STREAM_SIGN_EXPIRATION_SECONDS),
                use_content_user=use_content_user,
            )
        except Exception:
            signed_path = raw_path
        return f"{base_url}{signed_path}", base_url

    async def _async_set_speaker_volume(
        self,
        entity_id: str,
        volume_level: float,
        *,
        record_known: bool = True,
    ) -> None:
        """Safely invoke `media_player.volume_set` (`0.0..1.0`) without crashing if unsupported."""
        clamped = round(clamp_float(volume_level, 0.0, 1.0), 3)
        try:
            await self.hass.services.async_call(
                "media_player",
                "volume_set",
                {"entity_id": entity_id, "volume_level": clamped},
                blocking=True,
            )
            if record_known:
                managed = self._subscribers.get(entity_id)
                if managed is not None:
                    managed.last_known_volume = clamped
        except Exception as err:
            _LOGGER.debug(
                "Volume set skipped or unsupported on %s (level=%.2f): %s",
                entity_id,
                clamped,
                err,
            )

    async def async_apply_volume_percent(
        self, volume_pct: float, entity_ids: list[str] | None = None
    ) -> None:
        """Apply `0..100%` volume level across active or specified `media_player` speakers."""
        norm_level = clamp_float(volume_pct / 100.0, 0.0, 1.0)
        targets = (
            [
                eid.strip()
                for eid in entity_ids
                if isinstance(eid, str) and eid.strip().startswith("media_player.")
            ]
            if entity_ids is not None
            else list(self._subscribers.keys())
        )
        for eid in targets:
            managed = self._subscribers.get(eid)
            if managed is not None and managed.pre_mute_volume is not None:
                managed.pre_mute_volume = round(norm_level, 3)
            await self._async_set_speaker_volume(eid, norm_level, record_known=True)

    def _read_current_speaker_volume(self, entity_id: str) -> float | None:
        st = self.hass.states.get(entity_id)
        if st is None:
            return None
        raw_vol = st.attributes.get("volume_level")
        if isinstance(raw_vol, (int, float)) and math.isfinite(float(raw_vol)):
            return clamp_float(float(raw_vol), 0.0, 1.0)
        return None

    async def _async_play_live_stream(self, entity_id: str, stream_url: str) -> None:
        """Start local HTTP WAV playback with Cast `stream_type: LIVE` metadata."""
        await self.hass.services.async_call(
            "media_player",
            "play_media",
            {
                "entity_id": entity_id,
                "media_content_id": stream_url,
                "media_content_type": "audio/wav",
                "extra": {
                    "stream_type": "LIVE",
                    "title": STATION_TITLE,
                },
            },
            blocking=True,
        )

    def _cancel_task(self, task: asyncio.Task[None] | None) -> None:
        current = asyncio.current_task()
        if (
            task is not None
            and not task.done()
            and task is not current
            and getattr(task, "cancelling", lambda: 0)() == 0
        ):
            task.cancel()

    def _arm_startup_verification(
        self, managed: ManagedSubscriber, base_url: str
    ) -> None:
        self._cancel_task(managed.startup_task)
        managed.startup_task = None
        if self._startup_timeout_seconds <= 0.0:
            return
        if managed.has_played or managed.stream_ever_connected:
            return
        managed.startup_task = self.hass.async_create_background_task(
            self._async_verify_startup_playback(
                managed.entity_id,
                managed.stream_token,
                base_url,
            ),
            name=f"aether_piano_startup_verify_{managed.entity_id}",
        )

    async def _async_verify_startup_playback(
        self,
        entity_id: str,
        expected_token: str,
        base_url: str,
    ) -> None:
        try:
            await asyncio.sleep(self._startup_timeout_seconds)
            managed = self._subscribers.get(entity_id)
            if (
                managed is None
                or managed.disarmed
                or managed.stream_token != expected_token
                or managed.state == SubscriberState.RECOVERING.value
            ):
                return

            cur = self.broadcaster.get_subscriber_by_entity(entity_id)
            st_obj = self.hass.states.get(entity_id)
            cur_ha_state = st_obj.state.strip().lower() if st_obj else "unknown"
            if cur_ha_state == "playing":
                managed.has_played = True
                managed.state = SubscriberState.PLAYING.value
                self._emit_change()
                return

            if (
                managed.has_played
                or managed.stream_ever_connected
                or (cur is not None and cur.stream_connected)
            ):
                return

            msg = (
                f"{entity_id} did not connect to {base_url} within "
                f"{int(round(self._startup_timeout_seconds))}s (state={cur_ha_state}). "
                "Verify Home Assistant's Local Network URL is reachable from the speaker subnet."
            )
            _LOGGER.warning("Aether Piano stream startup timed out: %s", msg)
            self._last_error = msg
            self._record_event(
                entity_id,
                "startup_stream_connect_timeout",
                f"state={cur_ha_state}, base_url={base_url}",
            )
            managed.abnormal_http_drop = True
            self._schedule_recovery(entity_id, reason="startup_stream_connect_timeout")
        except asyncio.CancelledError:
            return

    def _sync_post_launch_entity_state(self, managed: ManagedSubscriber) -> None:
        managed.launching = False
        managed.launch_completed_monotonic = time.monotonic()
        st_obj = self.hass.states.get(managed.entity_id)
        st_val = st_obj.state.strip().lower() if st_obj is not None else ""
        if st_val == "playing":
            managed.has_played = True
            managed.state = SubscriberState.PLAYING.value
            self._last_error = None
            self._cancel_task(managed.startup_task)
            managed.startup_task = None
        elif managed.stream_ever_connected:
            managed.state = SubscriberState.PLAYING.value
            self._last_error = None
        else:
            managed.state = SubscriberState.STARTING.value

    async def async_start_speakers(
        self,
        entity_ids: list[str],
        *,
        duration_minutes: int | None = None,
        fade_in_seconds: int | None = None,
        watchdog_mode: str | None = None,
        volume_percent: float | None = None,
        params_override: PianoParams | None = None,
    ) -> list[str]:
        """Wake shared piano synthesizer if dormant and start LIVE streaming with PCM fade-in."""
        targets = [
            eid.strip()
            for eid in entity_ids
            if isinstance(eid, str) and eid.strip().startswith("media_player.")
        ]
        if not targets:
            raise HomeAssistantError("At least one media_player speaker target is required.")

        async with self._lock:
            cfg = self._config_getter()
            max_subs = int(
                clamp_float(
                    float(cfg.get(CONF_MAX_SUBSCRIBERS, DEFAULT_MAX_SUBSCRIBERS)),
                    MIN_MAX_SUBSCRIBERS,
                    MAX_MAX_SUBSCRIBERS,
                )
            )
            new_targets = [eid for eid in targets if eid not in self._subscribers]
            if len(self._subscribers) + len(new_targets) > max_subs:
                raise HomeAssistantError(
                    f"Cannot exceed max_subscribers limit ({max_subs} concurrent speakers)."
                )

            self._last_error = None
            self._cancel_all_starts = False
            for eid in targets:
                self._starting_targets.add(eid)
                self._canceled_start_targets.discard(eid)

            try:
                if not self.broadcaster.is_active_or_waking:
                    self._total_reconnects = 0
                    if params_override is not None:
                        params = params_override.normalized()
                    elif self._on_wake_params is not None:
                        params = self._on_wake_params().normalized()
                    else:
                        params = self.broadcaster.effective_params
                else:
                    if params_override is not None:
                        params = params_override.normalized()
                        self.broadcaster.update_params(params)
                    else:
                        params = self.broadcaster.effective_params

                resolved_fade_in = int(
                    clamp_float(
                        float(
                            fade_in_seconds
                            if fade_in_seconds is not None
                            else cfg.get(CONF_FADE_IN_SECONDS, DEFAULT_FADE_IN_SECONDS)
                        ),
                        MIN_FADE_IN_SECONDS,
                        MAX_FADE_IN_SECONDS,
                    )
                )
                resolved_mode = str(
                    watchdog_mode
                    or cfg.get(CONF_WATCHDOG_MODE)
                    or DEFAULT_WATCHDOG_MODE
                )
                if resolved_mode not in (
                    WatchdogMode.STRICT.value,
                    WatchdogMode.AGGRESSIVE.value,
                ):
                    resolved_mode = DEFAULT_WATCHDOG_MODE

                resolved_duration: int | None = None
                if duration_minutes is not None:
                    dur_int = int(
                        clamp_float(
                            float(duration_minutes),
                            MIN_DURATION_MINUTES,
                            MAX_DURATION_MINUTES,
                        )
                    )
                    if dur_int > 0:
                        resolved_duration = dur_int

                explicit_vol: float | None = (
                    clamp_float(volume_percent / 100.0, 0.0, 1.0)
                    if volume_percent is not None
                    else None
                )

                started: list[str] = []
                for entity_id in targets:
                    if (
                        self._cancel_all_starts
                        or entity_id in self._canceled_start_targets
                    ):
                        self._canceled_start_targets.discard(entity_id)
                        continue

                    existing = self._subscribers.get(entity_id)
                    was_recovering = False
                    was_muted_for_recovery = False
                    if existing is not None:
                        was_recovering = bool(
                            existing.recovery_task is not None
                            and not existing.recovery_task.done()
                        )
                        was_muted_for_recovery = bool(
                            existing.volume_muted_for_recovery
                        )
                        if explicit_vol is not None and (
                            existing.pre_mute_volume is not None
                            or existing.volume_muted_for_recovery
                        ):
                            existing.pre_mute_volume = round(explicit_vol, 3)

                        pending_existing: list[asyncio.Task[None]] = []
                        cur_task = asyncio.current_task()
                        for t_attr in (
                            "recovery_task",
                            "drop_grace_task",
                            "startup_task",
                        ):
                            t_obj = getattr(existing, t_attr, None)
                            if (
                                t_obj is not None
                                and not t_obj.done()
                                and t_obj is not cur_task
                            ):
                                self._cancel_task(t_obj)
                                pending_existing.append(t_obj)
                            setattr(existing, t_attr, None)
                        if pending_existing:
                            await asyncio.gather(
                                *pending_existing, return_exceptions=True
                            )

                    if (
                        self._cancel_all_starts
                        or entity_id in self._canceled_start_targets
                    ):
                        self._canceled_start_targets.discard(entity_id)
                        if entity_id in self._subscribers:
                            await self._async_cleanup_single_locked(
                                entity_id, call_media_stop=True
                            )
                        continue

                    if explicit_vol is not None:
                        await self._async_set_speaker_volume(
                            entity_id, explicit_vol, record_known=True
                        )

                    observed_vol = self._read_current_speaker_volume(entity_id)
                    existing = self._subscribers.get(entity_id)
                    if existing is not None and not existing.disarmed:
                        st_now = self.hass.states.get(entity_id)
                        ha_playing = (
                            st_now is not None
                            and st_now.state.strip().lower()
                            in ("playing", "buffering")
                        )
                        cur_existing = self.broadcaster.get_subscriber_by_entity(
                            entity_id
                        )
                        http_alive = bool(
                            cur_existing and cur_existing.stream_connected
                        )

                        if (
                            observed_vol is not None
                            and explicit_vol is None
                            and not was_muted_for_recovery
                            and not existing.volume_muted_for_recovery
                        ):
                            existing.last_known_volume = observed_vol
                        existing.watchdog_mode = resolved_mode
                        existing.duration_minutes = resolved_duration
                        self._arm_sleep_timer(existing)

                        if (ha_playing or http_alive) and not was_recovering:
                            self._record_event(
                                entity_id, "refreshed", f"mode={resolved_mode}"
                            )
                            started.append(entity_id)
                            continue

                        rotated = self.broadcaster.rotate_reconnect_token(
                            entity_id, fade_in_seconds=resolved_fade_in
                        )
                        if rotated is not None:
                            existing.stream_token = rotated.stream_token
                            existing.launching = True
                            existing.has_played = False
                            existing.stream_ever_connected = False
                            existing.consecutive_failures = 0
                            existing.saw_unavailable = False
                            existing.abnormal_http_drop = False
                            existing.state = SubscriberState.STARTING.value
                            stream_url, base_url = (
                                await self._async_build_signed_stream_url(rotated)
                            )
                            if (
                                self._cancel_all_starts
                                or entity_id in self._canceled_start_targets
                            ):
                                self._canceled_start_targets.discard(entity_id)
                                await self._async_cleanup_single_locked(
                                    entity_id, call_media_stop=True
                                )
                                continue
                            await self._async_play_live_stream(entity_id, stream_url)
                            if (
                                self._cancel_all_starts
                                or entity_id in self._canceled_start_targets
                            ):
                                self._canceled_start_targets.discard(entity_id)
                                await self._async_cleanup_single_locked(
                                    entity_id, call_media_stop=True
                                )
                                continue
                            self._sync_post_launch_entity_state(existing)
                            self._arm_startup_verification(existing, base_url)
                            self._record_event(
                                entity_id,
                                "restarted_idle_subscriber",
                                f"mode={resolved_mode}",
                            )
                            started.append(entity_id)
                            continue

                    try:
                        cursor = await self.hass.async_add_executor_job(
                            partial(
                                self.broadcaster.subscribe_speaker,
                                entity_id,
                                params,
                                fade_in_seconds=resolved_fade_in,
                            )
                        )
                    except RuntimeError as err:
                        if (
                            self._cancel_all_starts
                            or entity_id in self._canceled_start_targets
                        ):
                            self._canceled_start_targets.discard(entity_id)
                            continue
                        raise HomeAssistantError(
                            f"Failed waking Aether Piano on {entity_id}: {err}"
                        ) from err

                    if (
                        self._cancel_all_starts
                        or entity_id in self._canceled_start_targets
                    ):
                        self._canceled_start_targets.discard(entity_id)
                        thread_to_join = self.broadcaster.detach_subscriber(entity_id)
                        if thread_to_join is not None:
                            await self.hass.async_add_executor_job(
                                self.broadcaster.join_worker_thread, thread_to_join
                            )
                        continue

                    managed = ManagedSubscriber(
                        entity_id=entity_id,
                        subscriber_id=cursor.subscriber_id,
                        stream_token=cursor.stream_token,
                        fade_in_seconds=resolved_fade_in,
                        watchdog_mode=resolved_mode,
                        duration_minutes=resolved_duration,
                        last_known_volume=observed_vol,
                        launching=True,
                        has_played=False,
                        stream_ever_connected=False,
                    )
                    managed.unsub_state_listener = async_track_state_change_event(
                        self.hass,
                        [entity_id],
                        self._make_state_listener(entity_id),
                    )
                    self._subscribers[entity_id] = managed
                    self._arm_sleep_timer(managed)

                    stream_url, base_url = await self._async_build_signed_stream_url(
                        cursor
                    )
                    if (
                        self._cancel_all_starts
                        or entity_id in self._canceled_start_targets
                    ):
                        self._canceled_start_targets.discard(entity_id)
                        await self._async_cleanup_single_locked(
                            entity_id, call_media_stop=False
                        )
                        continue
                    try:
                        await self._async_play_live_stream(entity_id, stream_url)
                        if (
                            self._cancel_all_starts
                            or entity_id in self._canceled_start_targets
                        ):
                            self._canceled_start_targets.discard(entity_id)
                            await self._async_cleanup_single_locked(
                                entity_id, call_media_stop=True
                            )
                            continue
                        self._sync_post_launch_entity_state(managed)
                        self._arm_startup_verification(managed, base_url)
                        self._record_event(
                            entity_id,
                            "started",
                            f"mode={resolved_mode}, base={base_url}",
                        )
                        started.append(entity_id)
                    except Exception as err:
                        _LOGGER.warning(
                            "Initial play_media failed for %s (%s); cleaning up subscriber",
                            entity_id,
                            err,
                        )
                        self._last_error = (
                            f"Failed starting Aether Piano on {entity_id}: {err}"
                        )
                        await self._async_cleanup_single_locked(
                            entity_id, call_media_stop=False
                        )
                        raise HomeAssistantError(
                            f"Failed starting Aether Piano on {entity_id}: {err}"
                        ) from err
            finally:
                for eid in targets:
                    self._starting_targets.discard(eid)
                    self._canceled_start_targets.discard(eid)
                if not self._starting_targets:
                    self._cancel_all_starts = False

        self._emit_change()
        return started

    def _arm_sleep_timer(self, managed: ManagedSubscriber) -> None:
        self._cancel_task(managed.timer_task)
        managed.timer_task = None
        if managed.duration_minutes and managed.duration_minutes > 0:
            managed.timer_task = self.hass.async_create_background_task(
                self._async_run_sleep_timer(
                    managed.entity_id, managed.duration_minutes
                ),
                name=f"aether_piano_sleep_timer_{managed.entity_id}",
            )

    async def _async_run_sleep_timer(
        self, entity_id: str, duration_minutes: int
    ) -> None:
        try:
            await asyncio.sleep(max(0.1, duration_minutes * 60.0))
            cfg = self._config_getter()
            fade_minutes = clamp_float(
                float(
                    cfg.get(
                        CONF_DEFAULT_FADE_OUT_MINUTES, DEFAULT_FADE_OUT_MINUTES
                    )
                ),
                MIN_FADE_OUT_MINUTES,
                MAX_FADE_OUT_MINUTES,
            )
            await self.async_stop_speakers(
                [entity_id], fade_out_seconds=fade_minutes * 60.0
            )
        except asyncio.CancelledError:
            return

    def _make_state_listener(
        self, entity_id: str
    ) -> Callable[[Event[EventStateChangedData]], None]:
        @callback
        def _listener(event: Event[EventStateChangedData]) -> None:
            managed = self._subscribers.get(entity_id)
            if managed is None or managed.disarmed:
                return

            new_state_obj = event.data.get("new_state")
            if new_state_obj is None:
                return
            if (
                managed.state != SubscriberState.RECOVERING.value
                and not managed.volume_muted_for_recovery
            ):
                raw_vol = new_state_obj.attributes.get("volume_level")
                if isinstance(raw_vol, (int, float)) and math.isfinite(float(raw_vol)):
                    managed.last_known_volume = clamp_float(float(raw_vol), 0.0, 1.0)
            old_state_obj = event.data.get("old_state")
            new_state = new_state_obj.state.strip().lower()
            old_state = (
                old_state_obj.state.strip().lower()
                if old_state_obj is not None
                else None
            )

            if old_state == new_state and new_state not in ("playing", "buffering"):
                return

            if new_state == "playing":
                managed.has_played = True
                self._last_error = None
                self._cancel_task(managed.startup_task)
                managed.startup_task = None
                self._cancel_task(managed.drop_grace_task)
                managed.drop_grace_task = None
                if managed.state != SubscriberState.RECOVERING.value:
                    managed.state = SubscriberState.PLAYING.value
                    managed.consecutive_failures = 0
                    managed.saw_unavailable = False
                    managed.abnormal_http_drop = False
                    self._emit_change()
                return

            if new_state == "buffering":
                if (
                    managed.state != SubscriberState.RECOVERING.value
                    and managed.state != SubscriberState.PLAYING.value
                ):
                    managed.state = SubscriberState.BUFFERING.value
                    self._emit_change()
                return

            if new_state in UNAVAILABLE_MEDIA_STATES:
                managed.saw_unavailable = True
                self._record_event(entity_id, "unavailable_detected", new_state)
                self._schedule_recovery(entity_id, reason=f"state_{new_state}")
                return

            if new_state in STOPPED_MEDIA_STATES:
                if managed.state == SubscriberState.RECOVERING.value:
                    return

                if managed.launching or not managed.has_played:
                    if managed.saw_unavailable or managed.abnormal_http_drop:
                        self._schedule_recovery(
                            entity_id, reason=f"startup_abnormal_{new_state}"
                        )
                    return

                if managed.watchdog_mode == WatchdogMode.AGGRESSIVE.value:
                    self._schedule_recovery(
                        entity_id, reason=f"aggressive_{new_state}"
                    )
                elif managed.saw_unavailable or managed.abnormal_http_drop:
                    self._schedule_recovery(
                        entity_id, reason=f"strict_abnormal_{new_state}"
                    )
                else:
                    self._record_event(
                        entity_id, "voice_or_clean_stop_unsubscribed", new_state
                    )
                    self.hass.async_create_background_task(
                        self._async_handle_clean_external_stop(entity_id),
                        name=f"aether_piano_clean_stop_{entity_id}",
                    )

        return _listener

    @callback
    def notify_stream_connected(
        self, entity_id: str, subscriber_id: str
    ) -> None:
        """Record active HTTP stream connection from target `media_player`."""
        managed = self._subscribers.get(entity_id)
        if managed is None or managed.subscriber_id != subscriber_id:
            return
        managed.stream_ever_connected = True
        managed.abnormal_http_drop = False
        self._last_error = None
        self._cancel_task(managed.startup_task)
        managed.startup_task = None
        self._cancel_task(managed.drop_grace_task)
        managed.drop_grace_task = None
        if not managed.disarmed and managed.state in (
            SubscriberState.STARTING.value,
            SubscriberState.BUFFERING.value,
        ):
            managed.state = SubscriberState.PLAYING.value
            self._emit_change()

    @callback
    def notify_stream_disconnected(
        self,
        entity_id: str,
        subscriber_id: str,
        *,
        abnormal: bool,
    ) -> None:
        """Handle unexpected HTTP socket drop with brief reconnect probe grace."""
        managed = self._subscribers.get(entity_id)
        if (
            managed is None
            or managed.disarmed
            or managed.subscriber_id != subscriber_id
            or not abnormal
        ):
            return

        managed.abnormal_http_drop = True
        self._record_event(entity_id, "abnormal_http_drop")
        if self._http_drop_grace_seconds <= 0.0:
            self._schedule_recovery(entity_id, reason="abnormal_http_socket_drop")
            return

        self._cancel_task(managed.drop_grace_task)
        managed.drop_grace_task = self.hass.async_create_background_task(
            self._async_confirm_abnormal_http_drop(
                entity_id, subscriber_id, managed.stream_token
            ),
            name=f"aether_piano_drop_grace_{entity_id}",
        )

    async def _async_confirm_abnormal_http_drop(
        self,
        entity_id: str,
        subscriber_id: str,
        expected_token: str,
    ) -> None:
        try:
            await asyncio.sleep(self._http_drop_grace_seconds)
            managed = self._subscribers.get(entity_id)
            if (
                managed is None
                or managed.disarmed
                or managed.subscriber_id != subscriber_id
                or managed.stream_token != expected_token
            ):
                return
            cur = self.broadcaster.get_subscriber(subscriber_id)
            if cur is not None and cur.stream_connected:
                managed.abnormal_http_drop = False
                return
            st_obj = self.hass.states.get(entity_id)
            st_val = st_obj.state.strip().lower() if st_obj else ""
            if (
                managed.watchdog_mode == WatchdogMode.STRICT.value
                and managed.has_played
                and not managed.saw_unavailable
                and st_val in STOPPED_MEDIA_STATES
            ):
                await self._async_handle_clean_external_stop(entity_id)
                return
            self._schedule_recovery(entity_id, reason="abnormal_http_socket_drop")
        except asyncio.CancelledError:
            return

    @callback
    def _schedule_recovery(self, entity_id: str, *, reason: str) -> None:
        managed = self._subscribers.get(entity_id)
        if managed is None or managed.disarmed:
            return
        if managed.recovery_task is not None and not managed.recovery_task.done():
            return
        self._cancel_task(managed.startup_task)
        managed.startup_task = None
        managed.state = SubscriberState.RECOVERING.value
        managed.recovery_task = self.hass.async_create_background_task(
            self._async_recover_speaker(entity_id, reason=reason),
            name=f"aether_piano_recover_{entity_id}",
        )
        self._emit_change()

    async def _async_recover_speaker(
        self, entity_id: str, *, reason: str
    ) -> None:
        managed_ref = self._subscribers.get(entity_id)
        restore_volume: float | None = (
            managed_ref.pre_mute_volume if managed_ref is not None else None
        )
        volume_altered = bool(
            managed_ref is not None and managed_ref.volume_muted_for_recovery
        )

        try:
            while True:
                managed = self._subscribers.get(entity_id)
                if managed is None or managed.disarmed:
                    return
                managed_ref = managed

                cfg = self._config_getter()
                max_retries = int(
                    clamp_float(
                        float(
                            cfg.get(
                                CONF_WATCHDOG_MAX_RETRIES,
                                DEFAULT_WATCHDOG_MAX_RETRIES,
                            )
                        ),
                        MIN_WATCHDOG_RETRIES,
                        MAX_WATCHDOG_RETRIES,
                    )
                )

                if managed.consecutive_failures >= max_retries:
                    msg = (
                        f"Aether Piano disarmed {entity_id} after {max_retries} failed stream "
                        f"attempts ({reason}). Check speaker connectivity and Local Network URL."
                    )
                    _LOGGER.warning("%s", msg)
                    self._last_error = msg
                    async with self._lock:
                        await self._async_cleanup_single_locked(
                            entity_id, call_media_stop=False
                        )
                    self._emit_change()
                    return

                attempt = managed.consecutive_failures + 1
                managed.consecutive_failures = attempt
                backoff = self._base_backoff_seconds * (2 ** (attempt - 1))
                if backoff > 0.0:
                    await asyncio.sleep(min(backoff, 45.0))

                managed = self._subscribers.get(entity_id)
                if managed is None or managed.disarmed:
                    return
                managed_ref = managed

                cursor = self.broadcaster.rotate_reconnect_token(
                    entity_id, fade_in_seconds=managed.fade_in_seconds
                )
                if cursor is None:
                    return
                managed.stream_token = cursor.stream_token
                managed.launching = True
                managed.has_played = False
                managed.stream_ever_connected = False

                # Capture pre-mute speaker volume once before the very first recovery mute;
                # never overwrite it with 0.0 or intermediate ramp steps across retry attempts.
                if restore_volume is None and not volume_altered:
                    if managed.pre_mute_volume is not None:
                        restore_volume = managed.pre_mute_volume
                    else:
                        current_vol = self._read_current_speaker_volume(entity_id)
                        if current_vol is not None:
                            managed.last_known_volume = current_vol
                            restore_volume = current_vol
                        else:
                            restore_volume = managed.last_known_volume
                    managed.pre_mute_volume = restore_volume
                elif managed.pre_mute_volume is not None:
                    restore_volume = managed.pre_mute_volume

                stream_url, base_url = await self._async_build_signed_stream_url(
                    cursor
                )

                try:
                    if restore_volume is not None and restore_volume > 0.0:
                        volume_altered = True
                        managed.volume_muted_for_recovery = True
                        await self._async_set_speaker_volume(
                            entity_id, 0.0, record_known=False
                        )

                    await self._async_play_live_stream(entity_id, stream_url)
                    managed.launching = False
                    managed.launch_completed_monotonic = time.monotonic()

                    managed.reconnect_count += 1
                    self._total_reconnects += 1

                    if restore_volume is not None and restore_volume > 0.0:
                        if self._chime_silence_seconds > 0.0:
                            await asyncio.sleep(self._chime_silence_seconds)

                        steps = self._reconnect_ramp_steps
                        step_delay = (
                            self._reconnect_ramp_seconds / steps if steps > 0 else 0.0
                        )
                        for step_idx in range(1, steps + 1):
                            if managed.disarmed or entity_id not in self._subscribers:
                                return
                            target_vol = (
                                managed.pre_mute_volume
                                if managed.pre_mute_volume is not None
                                else restore_volume
                            )
                            restore_volume = target_vol
                            frac = 0.5 - 0.5 * math.cos(
                                math.pi * (step_idx / steps)
                            )
                            is_final_step = step_idx == steps
                            await self._async_set_speaker_volume(
                                entity_id,
                                target_vol * frac,
                                record_known=is_final_step,
                            )
                            if is_final_step:
                                volume_altered = False
                                managed.volume_muted_for_recovery = False
                                managed.pre_mute_volume = None
                            elif step_delay > 0.0:
                                await asyncio.sleep(step_delay)

                    st_after = self.hass.states.get(entity_id)
                    st_after_val = (
                        st_after.state.strip().lower() if st_after else ""
                    )
                    if st_after_val == "playing":
                        managed.has_played = True

                    cur_after = self.broadcaster.get_subscriber_by_entity(entity_id)
                    stream_ok = bool(
                        managed.has_played
                        or managed.stream_ever_connected
                        or (cur_after is not None and cur_after.stream_connected)
                    )

                    if not stream_ok and self._startup_timeout_seconds > 0.0:
                        managed.state = SubscriberState.STARTING.value
                        self._arm_startup_verification(managed, base_url)
                        self._emit_change()
                        return

                    managed.saw_unavailable = False
                    managed.abnormal_http_drop = False
                    managed.consecutive_failures = 0
                    managed.state = SubscriberState.PLAYING.value
                    self._last_error = None
                    self._emit_change()
                    return
                except asyncio.CancelledError:
                    raise
                except Exception as err:
                    managed.launching = False
                    _LOGGER.warning(
                        "Aether Piano reconnect attempt %d/%d failed for %s: %s",
                        attempt,
                        max_retries,
                        entity_id,
                        err,
                    )
        except asyncio.CancelledError:
            return
        finally:
            if managed_ref is not None and managed_ref.pre_mute_volume is not None:
                restore_volume = managed_ref.pre_mute_volume
            if (
                volume_altered
                and restore_volume is not None
                and restore_volume > 0.0
            ):
                with suppress(Exception, asyncio.CancelledError):
                    await asyncio.shield(
                        self._async_set_speaker_volume(
                            entity_id, restore_volume, record_known=True
                        )
                    )
            if managed_ref is not None:
                managed_ref.volume_muted_for_recovery = False
                managed_ref.pre_mute_volume = None

    async def _async_handle_clean_external_stop(self, entity_id: str) -> None:
        async with self._lock:
            await self._async_cleanup_single_locked(entity_id, call_media_stop=False)
        self._emit_change()

    async def async_stop_speakers(
        self,
        entity_ids: list[str] | None = None,
        *,
        fade_out_seconds: float = DEFAULT_STOP_FADE_SECONDS,
    ) -> list[str]:
        """Disarm watchdogs, apply smooth fade-out, stop `media_player`s, and auto-sleep."""
        clamped_fade = max(MIN_STOP_FADE_SECONDS, float(fade_out_seconds))
        requested_eids = (
            [
                eid.strip()
                for eid in entity_ids
                if isinstance(eid, str) and eid.strip()
            ]
            if entity_ids is not None
            else None
        )

        waking_matches: list[str] = []
        if requested_eids is None:
            if self._starting_targets or self.broadcaster.is_waking:
                self._cancel_all_starts = True
                waking_matches = list(self._starting_targets)
                if not self._subscribers:
                    thread_to_join = self.broadcaster.detach_all_for_shutdown()
                    if thread_to_join is not None:
                        await self.hass.async_add_executor_job(
                            self.broadcaster.join_worker_thread, thread_to_join
                        )
            targets = list(self._subscribers.keys())
        else:
            for eid in requested_eids:
                if eid in self._starting_targets:
                    self._canceled_start_targets.add(eid)
                    waking_matches.append(eid)
            targets = [eid for eid in requested_eids if eid in self._subscribers]

        if not targets and not waking_matches:
            return []

        for eid in targets:
            managed = self._subscribers.get(eid)
            if managed is None:
                continue
            managed.disarmed = True
            managed.state = SubscriberState.FADING_OUT.value
            self._cancel_task(managed.timer_task)
            self._cancel_task(managed.recovery_task)
            self._cancel_task(managed.startup_task)
            self._cancel_task(managed.drop_grace_task)
            self.broadcaster.begin_fade_out(eid, clamped_fade)

        self._emit_change()

        connected_any = any(
            bool(
                (cur := self.broadcaster.get_subscriber_by_entity(eid))
                and cur.stream_connected
            )
            for eid in targets
        )
        if targets and clamped_fade > 0.0 and connected_any:
            await asyncio.sleep(min(clamped_fade, MAX_FADE_OUT_MINUTES * 60.0))
        elif targets and clamped_fade > 0.0:
            await asyncio.sleep(min(clamped_fade, 0.05))

        stopped: list[str] = []
        async with self._lock:
            cleanup_targets = (
                list(self._subscribers.keys())
                if requested_eids is None
                else [eid for eid in requested_eids if eid in self._subscribers]
            )
            for eid in cleanup_targets:
                await self._async_cleanup_single_locked(
                    eid, call_media_stop=True
                )
                stopped.append(eid)
            for eid in waking_matches:
                if eid not in stopped:
                    stopped.append(eid)

        self._emit_change()
        return stopped

    async def _async_cleanup_single_locked(
        self, entity_id: str, *, call_media_stop: bool
    ) -> None:
        managed = self._subscribers.pop(entity_id, None)
        tasks_to_await: list[asyncio.Task[None]] = []
        current = asyncio.current_task()
        if managed is not None:
            managed.disarmed = True
            if managed.unsub_state_listener is not None:
                with suppress(Exception):
                    managed.unsub_state_listener()
                managed.unsub_state_listener = None
            for task in (
                managed.timer_task,
                managed.recovery_task,
                managed.startup_task,
                managed.drop_grace_task,
            ):
                if task is not None and not task.done() and task is not current:
                    self._cancel_task(task)
                    tasks_to_await.append(task)

        thread_to_join = self.broadcaster.detach_subscriber(entity_id)
        if thread_to_join is not None:
            await self.hass.async_add_executor_job(
                self.broadcaster.join_worker_thread, thread_to_join
            )

        if call_media_stop:
            with suppress(Exception):
                await self.hass.services.async_call(
                    "media_player",
                    "media_stop",
                    {"entity_id": entity_id},
                    blocking=True,
                )

        if tasks_to_await:
            await asyncio.gather(*tasks_to_await, return_exceptions=True)

        self._record_event(entity_id, "stopped")

    async def async_shutdown(self) -> None:
        """Cleanly cancel all tasks, detach all state listeners, and shut down broadcaster."""
        async with self._lock:
            entity_ids = list(self._subscribers.keys())
            tasks_to_await: list[asyncio.Task[None]] = []
            current = asyncio.current_task()
            for eid in entity_ids:
                managed = self._subscribers.pop(eid, None)
                if managed is None:
                    continue
                managed.disarmed = True
                if managed.unsub_state_listener is not None:
                    with suppress(Exception):
                        managed.unsub_state_listener()
                    managed.unsub_state_listener = None
                for task in (
                    managed.timer_task,
                    managed.recovery_task,
                    managed.startup_task,
                    managed.drop_grace_task,
                ):
                    if task is not None and not task.done() and task is not current:
                        self._cancel_task(task)
                        tasks_to_await.append(task)

            if tasks_to_await:
                await asyncio.gather(*tasks_to_await, return_exceptions=True)

            thread_to_join = self.broadcaster.detach_all_for_shutdown()
            if thread_to_join is not None:
                await self.hass.async_add_executor_job(
                    self.broadcaster.join_worker_thread, thread_to_join
                )
