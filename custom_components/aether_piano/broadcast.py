"""Single-producer, multi-subscriber rolling 30–60s classical piano phrase broadcaster.

Maintains a shared float32 ring buffer of procedurally composed solo piano phrases with
equal-power crossfades across phrase boundaries, per-subscriber real-time Daytime/Nighttime
mastering bus processing, smooth cosine S-curve join/leave fades, and a strict
zero-noise-fallback guarantee (gracefully pausing/re-buffering with silence if starved).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
import math
import secrets
import threading
import time
from typing import Any
import uuid

import numpy as np

from .composer import ClassicalPianoComposer, PianoParams, clamp_float
from .const import (
    DEFAULT_FADE_IN_SECONDS,
    INITIAL_PRIME_SECONDS,
    MAX_FADE_IN_SECONDS,
    MIN_FADE_IN_SECONDS,
    PHRASE_CROSSFADE_SECONDS,
    PlaybackStatus,
    RING_BUFFER_CAPACITY_SECONDS,
    RING_BUFFER_TARGET_SECONDS,
    SAMPLE_RATE,
)
from .piano_synth import (
    AetherPianoSynthesizer,
    DynamicMasteringBus,
    float_to_pcm16_bytes,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class SubscriberCursor:
    """Independent per-speaker read cursor, mastering bus state, and fade envelopes."""

    subscriber_id: str
    entity_id: str
    stream_token: str
    read_pos: int
    fade_in_total_samples: int
    mastering_bus: DynamicMasteringBus = field(
        default_factory=lambda: DynamicMasteringBus(sample_rate=SAMPLE_RATE)
    )
    created_monotonic: float = field(default_factory=time.monotonic)
    fade_in_progress_samples: int = 0
    fade_out_total_samples: int | None = None
    fade_out_progress_samples: int = 0
    fade_out_complete: bool = False
    was_starved: bool = False
    stream_connected: bool = False
    active_connections: int = 0
    revoked: bool = False
    bus_lock: threading.Lock = field(
        default_factory=threading.Lock, repr=False, compare=False
    )

    def reset_for_reconnect(self, new_read_pos: int, fade_in_seconds: float) -> str:
        """Rotate cryptographic stream token and re-arm cosine fade-in for Cast reconnect."""
        self.stream_token = secrets.token_urlsafe(24)
        self.read_pos = new_read_pos
        fade_samples = max(
            1,
            int(
                round(
                    clamp_float(
                        fade_in_seconds, MIN_FADE_IN_SECONDS, MAX_FADE_IN_SECONDS
                    )
                    * SAMPLE_RATE
                )
            ),
        )
        with self.bus_lock:
            self.fade_in_total_samples = fade_samples
            self.fade_in_progress_samples = 0
            self.fade_out_total_samples = None
            self.fade_out_progress_samples = 0
            self.fade_out_complete = False
            self.mastering_bus.reset()
        self.was_starved = False
        self.active_connections = 0
        self.stream_connected = False
        self.revoked = False
        return self.stream_token

    def start_fade_out(self, duration_seconds: float) -> None:
        """Begin a smooth cosine S-curve fade-out on this subscriber's stream."""
        total = max(1, int(round(max(0.05, float(duration_seconds)) * SAMPLE_RATE)))
        with self.bus_lock:
            self.fade_out_total_samples = total
            self.fade_out_progress_samples = 0
            if duration_seconds <= 0.0:
                self.fade_out_complete = True


class PianoBroadcastManager:
    """Dormant-until-needed rolling classical piano phrase broadcaster (zero noise fallback)."""

    def __init__(
        self,
        *,
        target_buffer_seconds: float = RING_BUFFER_TARGET_SECONDS,
        capacity_seconds: float = RING_BUFFER_CAPACITY_SECONDS,
    ) -> None:
        self._target_samples = max(
            SAMPLE_RATE * 15, int(round(target_buffer_seconds * SAMPLE_RATE))
        )
        self._capacity_samples = max(
            self._target_samples + SAMPLE_RATE * 35,
            int(round(capacity_seconds * SAMPLE_RATE)),
        )
        self._crossfade_samples = max(
            128, int(round(PHRASE_CROSSFADE_SECONDS * SAMPLE_RATE))
        )

        self._cond = threading.Condition()
        self._stop_event = threading.Event()
        self._force_next_phrase = False
        self._producer_paused = False

        self._worker_thread: threading.Thread | None = None
        self._composer: ClassicalPianoComposer | None = None
        self._synth: AetherPianoSynthesizer | None = None
        self._params = PianoParams()
        self._ring: np.ndarray | None = None
        self._pending_tail: np.ndarray | None = None
        self._write_pos: int = 0
        self._is_broadcasting: bool = False
        self._is_waking: bool = False
        self._session_epoch: int = 0
        self._is_buffering: bool = False
        self._current_key_name: str = "Db Major"
        self._current_character: str = "nocturne"
        self._handoffs_completed: int = 0
        self._phrases_generated: int = 0
        self._last_phrase_synth_ms: float = 0.0
        self._last_error: str | None = None

        self._subscribers: dict[str, SubscriberCursor] = {}
        self._entity_to_sub_id: dict[str, str] = {}

    @property
    def is_broadcasting(self) -> bool:
        """Return True while the piano producer thread and shared ring buffer are awake."""
        with self._cond:
            return self._is_broadcasting

    @property
    def is_waking(self) -> bool:
        """Return True while the opening phrase is being synthesized prior to worker start."""
        with self._cond:
            return self._is_waking

    @property
    def is_active_or_waking(self) -> bool:
        """Return True while actively broadcasting or in the middle of waking up."""
        with self._cond:
            return self._is_broadcasting or self._is_waking

    @property
    def playback_status(self) -> str:
        """Return `stopped`, `buffering`, or `playing`."""
        with self._cond:
            if self._is_waking:
                return PlaybackStatus.BUFFERING.value
            if not self._is_broadcasting:
                return PlaybackStatus.STOPPED.value
            any_connected = any(s.stream_connected for s in self._subscribers.values())
            if self._is_buffering or (self._subscribers and not any_connected):
                return PlaybackStatus.BUFFERING.value
            return PlaybackStatus.PLAYING.value

    @property
    def is_buffering(self) -> bool:
        """Return True while initial stream connect or phrase re-buffering is in progress."""
        return self.playback_status == PlaybackStatus.BUFFERING.value

    @property
    def subscriber_count(self) -> int:
        """Return number of active subscribed speakers."""
        with self._cond:
            return len(self._subscribers)

    @property
    def buffer_seconds(self) -> float:
        """Return minimum unread pre-buffer seconds available across active subscribers."""
        with self._cond:
            if not self._is_broadcasting or self._ring is None:
                return 0.0
            return round(self._min_buffered_samples_locked() / SAMPLE_RATE, 2)

    @property
    def current_key_name(self) -> str:
        """Return the musical key of the most recently composed phrase."""
        with self._cond:
            return self._current_key_name

    @property
    def current_character(self) -> str:
        """Return the active classical persona of the most recently composed phrase."""
        with self._cond:
            return self._current_character

    @property
    def handoffs_completed(self) -> int:
        """Return count of Smart Cadential Hand-Offs completed during this session."""
        with self._cond:
            return self._handoffs_completed

    @property
    def phrases_generated(self) -> int:
        """Return count of phrases generated during the active session."""
        with self._cond:
            return self._phrases_generated

    @property
    def last_phrase_synth_ms(self) -> float:
        """Return synthesis wall-clock milliseconds for the latest phrase."""
        with self._cond:
            return self._last_phrase_synth_ms

    @property
    def last_error(self) -> str | None:
        """Return last phrase synthesis error message, if any."""
        with self._cond:
            return self._last_error

    @property
    def effective_params(self) -> PianoParams:
        """Return a normalized copy of the active piano parameters."""
        with self._cond:
            return self._params.normalized()

    def _min_buffered_samples_locked(self) -> int:
        if not self._subscribers:
            return min(self._write_pos, self._capacity_samples)
        min_read = min(sub.read_pos for sub in self._subscribers.values())
        return max(0, self._write_pos - min_read)

    def _write_samples_locked(self, samples: np.ndarray) -> None:
        if self._ring is None or samples.size == 0:
            return
        n = int(samples.size)
        cap = self._capacity_samples
        start = self._write_pos % cap
        end = start + n
        if end <= cap:
            self._ring[start:end] = samples
        else:
            first = cap - start
            self._ring[start:cap] = samples[:first]
            self._ring[0 : n - first] = samples[first:]
        self._write_pos += n

    def _read_ring_slice_locked(self, start_pos: int, count: int) -> np.ndarray:
        if self._ring is None or count <= 0:
            return np.zeros(max(0, count), dtype=np.float32)
        cap = self._capacity_samples
        start = start_pos % cap
        end = start + count
        if end <= cap:
            return self._ring[start:end].copy()
        first = cap - start
        return np.concatenate((self._ring[start:cap], self._ring[0 : count - first]))

    def _compose_and_render_phrase_unlocked(
        self,
        composer: ClassicalPianoComposer,
        synth: AetherPianoSynthesizer,
        params: PianoParams,
    ) -> tuple[np.ndarray, str, str, int, float]:
        """Compose and synthesize one 30–60s dry solo piano phrase outside the lock."""
        t0 = time.perf_counter()
        phrase = composer.compose_phrase(params)
        dry_audio = synth.render_phrase_dry_master(phrase, params)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return (
            dry_audio,
            phrase.key_name,
            phrase.character,
            composer.handoffs_completed,
            elapsed_ms,
        )

    def _append_phrase_with_crossfade_locked(self, dry_phrase: np.ndarray) -> None:
        """Crossfade `dry_phrase` with the previous phrase's saved tail and write to ring."""
        xf = self._crossfade_samples
        if dry_phrase.size <= xf * 2:
            self._write_samples_locked(dry_phrase)
            self._pending_tail = None
            return

        if self._pending_tail is not None and self._pending_tail.size == xf:
            theta = np.linspace(
                0.0, 0.5 * math.pi, xf, endpoint=False, dtype=np.float32
            )
            blended_head = self._pending_tail * np.cos(theta) + dry_phrase[:xf] * np.sin(
                theta
            )
            body = dry_phrase[xf:-xf]
            self._pending_tail = dry_phrase[-xf:].copy()
            self._write_samples_locked(blended_head)
            if body.size > 0:
                self._write_samples_locked(body)
        else:
            self._pending_tail = dry_phrase[-xf:].copy()
            self._write_samples_locked(dry_phrase[:-xf])

    def _splice_fresh_phrase_near_playhead_locked(self, dry_phrase: np.ndarray) -> None:
        """Smoothly crossfade a newly requested phrase ~0.35s ahead of active listeners."""
        if self._ring is None or dry_phrase.size <= self._crossfade_samples * 2:
            return
        xf = self._crossfade_samples
        if self._subscribers:
            lead_read = max(s.read_pos for s in self._subscribers.values())
            splice_pos = min(
                self._write_pos,
                lead_read + int(round(0.35 * SAMPLE_RATE)),
            )
        else:
            splice_pos = max(0, self._write_pos - int(round(INITIAL_PRIME_SECONDS * SAMPLE_RATE)))

        avail_overlap = max(0, self._write_pos - splice_pos)
        actual_xf = min(xf, avail_overlap)
        self._write_pos = splice_pos
        if actual_xf > 16:
            existing = self._read_ring_slice_locked(splice_pos, actual_xf)
            theta = np.linspace(
                0.0, 0.5 * math.pi, actual_xf, endpoint=False, dtype=np.float32
            )
            head = existing * np.cos(theta) + dry_phrase[:actual_xf] * np.sin(theta)
            self._write_samples_locked(head)
            body = dry_phrase[actual_xf:-xf]
        else:
            body = dry_phrase[:-xf]

        if body.size > 0:
            self._write_samples_locked(body)
        self._pending_tail = dry_phrase[-xf:].copy()

    def _sleep_locked(self) -> threading.Thread | None:
        """Stop worker thread and release all synthesis & ring buffers (0% CPU, 0 MB RAM)."""
        self._session_epoch += 1
        self._is_waking = False
        self._stop_event.set()
        thread = self._worker_thread
        self._worker_thread = None
        self._is_broadcasting = False
        self._is_buffering = False
        self._force_next_phrase = False
        if self._synth is not None:
            self._synth.clear_cache()
        self._synth = None
        self._composer = None
        self._ring = None
        self._pending_tail = None
        self._write_pos = 0
        self._cond.notify_all()
        return thread

    def _producer_loop(self) -> None:
        """Background single-producer thread generating rolling 30–60s phrases ahead of readers."""
        while not self._stop_event.is_set():
            with self._cond:
                if self._stop_event.is_set() or not self._is_broadcasting:
                    return
                force_splice = self._force_next_phrase
                buffered = self._min_buffered_samples_locked()
                params_snap = self._params.normalized()
                phrase_samples = int(round(params_snap.phrase_seconds * SAMPLE_RATE))

                # Check if ring has enough room for a full phrase without overwriting slowest reader
                if self._subscribers:
                    slowest = min(s.read_pos for s in self._subscribers.values())
                    free_room = (slowest + self._capacity_samples - SAMPLE_RATE * 2) - self._write_pos
                else:
                    free_room = self._capacity_samples - buffered

                need_more = force_splice or (
                    not self._producer_paused
                    and buffered < self._target_samples
                    and free_room >= min(phrase_samples, SAMPLE_RATE * 12)
                )
                if not need_more:
                    self._cond.wait(timeout=0.25)
                    continue

                self._force_next_phrase = False
                composer = self._composer
                synth = self._synth

            if composer is None or synth is None:
                return

            try:
                (
                    dry_phrase,
                    key_name,
                    active_char,
                    handoffs_count,
                    elapsed_ms,
                ) = self._compose_and_render_phrase_unlocked(
                    composer, synth, params_snap
                )
            except Exception as err:
                _LOGGER.error(
                    "Aether Piano phrase generation encountered an error (pausing cleanly, zero noise fallback): %s",
                    err,
                )
                with self._cond:
                    self._last_error = f"Phrase synthesis error: {err}"
                    self._is_buffering = True
                    self._cond.wait(timeout=1.0)
                continue

            with self._cond:
                if self._stop_event.is_set() or not self._is_broadcasting:
                    return
                if force_splice:
                    self._splice_fresh_phrase_near_playhead_locked(dry_phrase)
                else:
                    if self._subscribers:
                        slowest = min(s.read_pos for s in self._subscribers.values())
                        max_writable = (
                            slowest + self._capacity_samples - SAMPLE_RATE
                        ) - self._write_pos
                        if max_writable < dry_phrase.size:
                            # Wait briefly for readers to advance so full phrase fits cleanly
                            self._cond.wait(timeout=0.4)
                            if self._stop_event.is_set() or not self._is_broadcasting:
                                return
                    self._append_phrase_with_crossfade_locked(dry_phrase)

                self._current_key_name = key_name
                self._current_character = active_char
                self._handoffs_completed = handoffs_count
                self._phrases_generated += 1
                self._last_phrase_synth_ms = elapsed_ms
                self._last_error = None
                if self._min_buffered_samples_locked() >= SAMPLE_RATE * 2:
                    self._is_buffering = False
                self._cond.notify_all()

    def update_params(self, params: PianoParams, *, splice_phrase: bool = False) -> None:
        """Update active piano settings; splice a fresh phrase if active character excluded or musical contour shifted."""
        next_params = params.normalized()
        with self._cond:
            prev = self._params
            active_excluded = self._current_character not in next_params.characters
            musical_changed = (
                active_excluded
                or (
                    len(next_params.characters) == 1
                    and prev.character != next_params.character
                )
                or abs(prev.tempo_bpm - next_params.tempo_bpm) >= 3
                or abs(prev.sustain_resonance - next_params.sustain_resonance) >= 8.0
                or abs(prev.brightness - next_params.brightness) >= 8.0
            )
            self._params = next_params
            if (self._is_broadcasting or self._is_waking) and (
                splice_phrase or musical_changed
            ):
                self._force_next_phrase = True
                self._cond.notify_all()

    def trigger_next_phrase(self) -> None:
        """Request an immediate smooth modulation/crossfade into a newly composed phrase."""
        with self._cond:
            if self._is_broadcasting or self._is_waking:
                self._force_next_phrase = True
                self._cond.notify_all()

    def set_producer_paused(self, paused: bool) -> None:
        """Pause or resume background phrase generation (used in unit tests for starvation safety)."""
        with self._cond:
            self._producer_paused = bool(paused)
            self._cond.notify_all()

    def _choose_join_read_pos_locked(self) -> int:
        """Place a new subscriber cursor with initial burst + continuous pre-buffer."""
        oldest_valid = max(0, self._write_pos - self._capacity_samples + SAMPLE_RATE)
        if self._subscribers:
            peer_pos = max(s.read_pos for s in self._subscribers.values())
            return max(oldest_valid, peer_pos)
        # Start near the beginning of the newly composed opening phrase!
        return oldest_valid

    def _register_or_refresh_cursor_locked(
        self,
        entity_id: str,
        fade_samples: int,
    ) -> SubscriberCursor:
        """Create or refresh a subscriber read cursor (caller holds `self._cond`)."""
        existing_id = self._entity_to_sub_id.get(entity_id)
        if existing_id and existing_id in self._subscribers:
            existing = self._subscribers[existing_id]
            with existing.bus_lock:
                existing.fade_out_total_samples = None
                existing.fade_out_progress_samples = 0
                existing.fade_out_complete = False
            return existing

        sub_id = uuid.uuid4().hex
        token = secrets.token_urlsafe(24)
        read_pos = self._choose_join_read_pos_locked()
        cursor = SubscriberCursor(
            subscriber_id=sub_id,
            entity_id=entity_id,
            stream_token=token,
            read_pos=read_pos,
            fade_in_total_samples=fade_samples,
        )
        self._subscribers[sub_id] = cursor
        self._entity_to_sub_id[entity_id] = sub_id
        self._cond.notify_all()
        return cursor

    def subscribe_speaker(
        self,
        entity_id: str,
        params: PianoParams,
        *,
        fade_in_seconds: float = DEFAULT_FADE_IN_SECONDS,
    ) -> SubscriberCursor:
        """Subscribe or refresh a media_player speaker on the shared piano stream.

        Opening phrase synthesis and ring-buffer allocation run outside `self._cond` so
        concurrent status property reads never block while an executor wakes the engine.
        """
        fade_samples = max(
            1,
            int(
                round(
                    clamp_float(
                        fade_in_seconds, MIN_FADE_IN_SECONDS, MAX_FADE_IN_SECONDS
                    )
                    * SAMPLE_RATE
                )
            ),
        )
        norm_params = params.normalized()
        wake_epoch: int | None = None
        composer: ClassicalPianoComposer | None = None
        synth: AetherPianoSynthesizer | None = None

        with self._cond:
            if self._is_waking:
                wait_epoch = self._session_epoch
                while (
                    self._is_waking
                    and self._session_epoch == wait_epoch
                    and not self._stop_event.is_set()
                ):
                    self._cond.wait(timeout=0.25)
                if self._session_epoch != wait_epoch or self._stop_event.is_set():
                    raise RuntimeError("Aether Piano broadcaster stopped while waking.")

            if self._is_broadcasting:
                self._params = norm_params
                return self._register_or_refresh_cursor_locked(entity_id, fade_samples)

            self._session_epoch += 1
            wake_epoch = self._session_epoch
            self._params = norm_params
            self._is_waking = True
            self._is_buffering = True
            self._phrases_generated = 0
            self._handoffs_completed = 0
            self._last_error = None
            self._force_next_phrase = False
            self._stop_event.clear()
            composer = ClassicalPianoComposer(seed=norm_params.seed)
            synth = AetherPianoSynthesizer(sample_rate=SAMPLE_RATE)

        try:
            ring = np.zeros(self._capacity_samples, dtype=np.float32)
            (
                dry_phrase,
                key_name,
                active_char,
                handoffs_count,
                elapsed_ms,
            ) = self._compose_and_render_phrase_unlocked(
                composer, synth, norm_params
            )
        except Exception as err:
            synth.clear_cache()
            with self._cond:
                if self._session_epoch == wake_epoch:
                    self._is_waking = False
                    self._is_buffering = False
                    self._last_error = f"Phrase synthesis error: {err}"
                self._cond.notify_all()
            raise

        with self._cond:
            if self._session_epoch != wake_epoch or self._stop_event.is_set():
                if self._session_epoch == wake_epoch:
                    self._is_waking = False
                    self._is_buffering = False
                synth.clear_cache()
                self._cond.notify_all()
                raise RuntimeError("Aether Piano broadcaster shut down while waking.")

            latest_params = self._params
            self._composer = composer
            self._synth = synth
            self._ring = ring
            self._pending_tail = None
            self._write_pos = 0
            self._append_phrase_with_crossfade_locked(dry_phrase)
            self._current_key_name = key_name
            self._current_character = active_char
            self._handoffs_completed = handoffs_count
            self._phrases_generated = 1
            self._last_phrase_synth_ms = elapsed_ms
            self._last_error = None
            self._is_waking = False
            self._is_buffering = False
            self._is_broadcasting = True
            if latest_params != norm_params:
                self._force_next_phrase = True
            self._worker_thread = threading.Thread(
                target=self._producer_loop,
                name="aether_piano_phrase_producer",
                daemon=True,
            )
            self._worker_thread.start()
            return self._register_or_refresh_cursor_locked(entity_id, fade_samples)

    def rotate_reconnect_token(
        self, entity_id: str, *, fade_in_seconds: float = DEFAULT_FADE_IN_SECONDS
    ) -> SubscriberCursor | None:
        """Rotate stream token and reset read cursor/fade-in for silent Cast recovery."""
        with self._cond:
            sub_id = self._entity_to_sub_id.get(entity_id)
            if not sub_id or sub_id not in self._subscribers:
                return None
            cursor = self._subscribers[sub_id]
            new_pos = self._choose_join_read_pos_locked()
            cursor.reset_for_reconnect(new_pos, fade_in_seconds)
            self._cond.notify_all()
            return cursor

    def begin_fade_out(self, entity_id: str, fade_out_seconds: float) -> bool:
        """Trigger a smooth cosine fade-out on a subscribed speaker's stream."""
        with self._cond:
            sub_id = self._entity_to_sub_id.get(entity_id)
            if not sub_id or sub_id not in self._subscribers:
                return False
            self._subscribers[sub_id].start_fade_out(fade_out_seconds)
            return True

    @staticmethod
    def join_worker_thread(
        thread: threading.Thread | None, timeout: float = 2.0
    ) -> None:
        """Join a stopped producer thread (safe to invoke in an executor job)."""
        if (
            thread is not None
            and thread.is_alive()
            and thread is not threading.current_thread()
        ):
            thread.join(timeout=timeout)

    def detach_subscriber(self, entity_id: str) -> threading.Thread | None:
        """Revoke token, remove subscriber, and return producer thread to join if last speaker left."""
        with self._cond:
            sub_id = self._entity_to_sub_id.pop(entity_id, None)
            if sub_id:
                sub = self._subscribers.pop(sub_id, None)
                if sub is not None:
                    sub.revoked = True
            if not self._subscribers and (self._is_broadcasting or self._is_waking):
                return self._sleep_locked()
            return None

    def unsubscribe_speaker(self, entity_id: str) -> None:
        """Revoke token, remove subscriber, and sleep synthesis engine when last speaker leaves."""
        thread_to_join = self.detach_subscriber(entity_id)
        self.join_worker_thread(thread_to_join, timeout=2.0)

    def detach_all_for_shutdown(self) -> threading.Thread | None:
        """Revoke all subscribers, release buffers, and return producer thread to join."""
        with self._cond:
            for sub in self._subscribers.values():
                sub.revoked = True
                with sub.bus_lock:
                    sub.fade_out_complete = True
            self._subscribers.clear()
            self._entity_to_sub_id.clear()
            return self._sleep_locked()

    def shutdown(self) -> None:
        """Stop all subscribers, terminate producer thread, and free all RAM buffers."""
        thread_to_join = self.detach_all_for_shutdown()
        self.join_worker_thread(thread_to_join, timeout=2.0)

    def get_subscriber(self, subscriber_id: str) -> SubscriberCursor | None:
        """Look up an active subscriber by UUID."""
        with self._cond:
            return self._subscribers.get(subscriber_id)

    def get_subscriber_by_entity(self, entity_id: str) -> SubscriberCursor | None:
        """Look up an active subscriber by `media_player` entity_id."""
        with self._cond:
            sub_id = self._entity_to_sub_id.get(entity_id)
            return self._subscribers.get(sub_id) if sub_id else None

    def validate_stream_token(
        self, subscriber_id: str, token: str
    ) -> tuple[int, SubscriberCursor | None]:
        """Validate subscriber UUID and cryptographic stream token (`200`, `403`, or `404`)."""
        if not subscriber_id or not token:
            return 403, None
        with self._cond:
            cursor = self._subscribers.get(subscriber_id)
            if cursor is None:
                return 404, None
            if cursor.revoked or not secrets.compare_digest(cursor.stream_token, token):
                return 403, None
            return 200, cursor

    def acquire_stream_connection(self, subscriber_id: str, token: str) -> int:
        """Increment active HTTP reader count for a validated subscriber token."""
        with self._cond:
            cursor = self._subscribers.get(subscriber_id)
            if (
                cursor is None
                or cursor.revoked
                or not secrets.compare_digest(cursor.stream_token, token)
            ):
                return 0
            cursor.active_connections += 1
            cursor.stream_connected = True
            return cursor.active_connections

    def release_stream_connection(self, subscriber_id: str, token: str) -> int:
        """Decrement active HTTP reader count and return remaining open connections."""
        with self._cond:
            cursor = self._subscribers.get(subscriber_id)
            if cursor is None:
                return 0
            if not secrets.compare_digest(cursor.stream_token, token):
                return cursor.active_connections
            cursor.active_connections = max(0, cursor.active_connections - 1)
            cursor.stream_connected = cursor.active_connections > 0
            return cursor.active_connections

    def _apply_subscriber_bus_and_fades(
        self,
        sub: SubscriberCursor,
        dry_chunk: np.ndarray,
        params: PianoParams,
    ) -> np.ndarray:
        """Apply live Daytime/Nighttime mastering bus plus cosine S-curve join/leave fades."""
        n = int(dry_chunk.size)
        if n == 0:
            return dry_chunk

        with sub.bus_lock:
            mastered = sub.mastering_bus.process(
                dry_chunk,
                dynamic_mode=params.dynamic_mode,
                night_high_shelf=params.night_high_shelf,
            )

            gain = np.ones(n, dtype=np.float32)

            if sub.fade_in_progress_samples < sub.fade_in_total_samples:
                rem = sub.fade_in_total_samples - sub.fade_in_progress_samples
                span = min(n, rem)
                prog = (
                    sub.fade_in_progress_samples
                    + np.arange(1, span + 1, dtype=np.float64)
                ) / sub.fade_in_total_samples
                env_in = (0.5 - 0.5 * np.cos(math.pi * prog)).astype(np.float32)
                gain[:span] *= env_in
                sub.fade_in_progress_samples += span

            total_out = sub.fade_out_total_samples
            if total_out is not None:
                rem_out = max(0, total_out - sub.fade_out_progress_samples)
                if rem_out == 0:
                    gain[:] = 0.0
                    sub.fade_out_complete = True
                else:
                    span_out = min(n, rem_out)
                    prog_out = (
                        sub.fade_out_progress_samples
                        + np.arange(1, span_out + 1, dtype=np.float64)
                    ) / total_out
                    env_out = (0.5 * (1.0 + np.cos(math.pi * prog_out))).astype(
                        np.float32
                    )
                    gain[:span_out] *= env_out
                    if span_out < n:
                        gain[span_out:] = 0.0
                    sub.fade_out_progress_samples += span_out
                    if sub.fade_out_progress_samples >= total_out:
                        sub.fade_out_complete = True

            return (mastered * gain).astype(np.float32, copy=False)

    def read_subscriber_samples(
        self, subscriber_id: str, num_samples: int
    ) -> np.ndarray | None:
        """Read `num_samples` of mastered piano audio; emit click-free silence if re-buffering.

        NEVER falls back to white, pink, or brown noise under any starvation or error condition.
        """
        if num_samples <= 0:
            return np.zeros(0, dtype=np.float32)

        with self._cond:
            sub = self._subscribers.get(subscriber_id)
            if (
                sub is None
                or sub.revoked
                or sub.fade_out_complete
                or not self._is_broadcasting
            ):
                return None

            params = self._params.normalized()
            oldest_valid = max(0, self._write_pos - self._capacity_samples)
            if sub.read_pos < oldest_valid:
                sub.read_pos = oldest_valid

            avail = self._write_pos - sub.read_pos
            if avail < num_samples:
                # Re-buffering: taper any remaining samples cleanly to digital silence (ZERO noise!)
                self._is_buffering = True
                dry_chunk = np.zeros(num_samples, dtype=np.float32)
                if avail > 0:
                    tail = self._read_ring_slice_locked(sub.read_pos, avail)
                    sub.read_pos += avail
                    taper = (
                        0.5
                        * (
                            1.0
                            + np.cos(
                                np.linspace(0.0, math.pi, avail, dtype=np.float32)
                            )
                        )
                    ).astype(np.float32)
                    dry_chunk[:avail] = tail * taper
                sub.was_starved = True
                self._cond.notify_all()
            else:
                dry_chunk = self._read_ring_slice_locked(sub.read_pos, num_samples)
                sub.read_pos += num_samples
                if sub.was_starved:
                    # Smooth 40 ms cosine resume after re-buffering completes
                    resume_n = min(num_samples, int(round(0.040 * SAMPLE_RATE)))
                    if resume_n > 4:
                        dry_chunk[:resume_n] *= (
                            0.5
                            - 0.5
                            * np.cos(
                                np.linspace(0.0, math.pi, resume_n, dtype=np.float32)
                            )
                        )
                    sub.was_starved = False
                    if self._min_buffered_samples_locked() >= SAMPLE_RATE:
                        self._is_buffering = False

                self._cond.notify_all()

        return self._apply_subscriber_bus_and_fades(sub, dry_chunk, params)

    def read_subscriber_pcm(self, subscriber_id: str, num_samples: int) -> bytes | None:
        """Read `num_samples` as 16-bit little-endian mono PCM bytes for HTTP WAV streaming."""
        samples = self.read_subscriber_samples(subscriber_id, num_samples)
        if samples is None:
            return None
        return float_to_pcm16_bytes(samples)

    def diagnostics_snapshot(self) -> dict[str, Any]:
        """Return redacted ring-buffer health, phrase timing, and subscriber states."""
        with self._cond:
            return {
                "playback_status": (
                    PlaybackStatus.BUFFERING.value
                    if self._is_waking
                    else (
                        PlaybackStatus.STOPPED.value
                        if not self._is_broadcasting
                        else (
                            PlaybackStatus.BUFFERING.value
                            if self._is_buffering
                            else PlaybackStatus.PLAYING.value
                        )
                    )
                ),
                "is_broadcasting": self._is_broadcasting,
                "is_waking": self._is_waking,
                "is_buffering": self._is_buffering or self._is_waking,
                "current_key": self._current_key_name,
                "active_character": self._current_character,
                "handoffs_completed": self._handoffs_completed,
                "phrases_generated": self._phrases_generated,
                "last_phrase_synth_ms": self._last_phrase_synth_ms,
                "buffer_seconds": (
                    round(self._min_buffered_samples_locked() / SAMPLE_RATE, 2)
                    if self._is_broadcasting
                    else 0.0
                ),
                "capacity_seconds": round(self._capacity_samples / SAMPLE_RATE, 2),
                "target_buffer_seconds": round(self._target_samples / SAMPLE_RATE, 2),
                "last_error": self._last_error,
                "subscriber_cursors": [
                    {
                        "subscriber_id": sub.subscriber_id[:8],
                        "entity_id": sub.entity_id,
                        "buffered_ahead_seconds": round(
                            max(0, self._write_pos - sub.read_pos) / SAMPLE_RATE, 2
                        ),
                        "stream_connected": sub.stream_connected,
                        "fading_out": sub.fade_out_total_samples is not None,
                    }
                    for sub in self._subscribers.values()
                ],
            }
