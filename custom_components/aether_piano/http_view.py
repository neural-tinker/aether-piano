"""Authenticated, token-scoped real-time HTTP WAV streaming view for Aether Piano."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import re
import struct
import time
from typing import TYPE_CHECKING

from aiohttp import hdrs, web
from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import (
    BITS_PER_SAMPLE,
    BYTES_PER_SAMPLE,
    CHANNELS,
    DOMAIN,
    HTTP_CHUNK_SECONDS,
    HTTP_INITIAL_BURST_SECONDS,
    PREVIEW_URL_PATTERN,
    SAMPLE_RATE,
    STREAM_URL_PATTERN,
)

if TYPE_CHECKING:
    from .broadcast import PianoBroadcastManager
    from .storage import AetherPianoCoordinator

UNKNOWN_WAV_LENGTH = 0xFFFFFFFF
_RANGE_HEADER_RE = re.compile(r"^\s*bytes\s*=\s*(\d+)\s*-\s*(\d*)\s*$", re.IGNORECASE)
_PREVIEW_ID_RE = re.compile(r"^[0-9a-f]{24,64}$")

_STREAM_HEADERS: dict[str, str] = {
    hdrs.CONTENT_TYPE: "audio/wav",
    hdrs.CACHE_CONTROL: "no-store, no-cache, must-revalidate, max-age=0",
    hdrs.PRAGMA: "no-cache",
    hdrs.ACCEPT_RANGES: "none",
    "X-Content-Type-Options": "nosniff",
}

_PREVIEW_HEADERS: dict[str, str] = {
    hdrs.CONTENT_TYPE: "audio/wav",
    hdrs.CACHE_CONTROL: "private, max-age=60",
    hdrs.ACCEPT_RANGES: "bytes",
    "X-Content-Type-Options": "nosniff",
}


def build_streaming_wav_header(
    sample_rate: int = SAMPLE_RATE,
    channels: int = CHANNELS,
    bits_per_sample: int = BITS_PER_SAMPLE,
) -> bytes:
    """Build a 44-byte unknown-length (`0xFFFFFFFF`) RIFF/WAVE PCM header for live streaming."""
    byte_rate = sample_rate * channels * (bits_per_sample // 8)
    block_align = channels * (bits_per_sample // 8)
    return struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        UNKNOWN_WAV_LENGTH,
        b"WAVE",
        b"fmt ",
        16,
        1,
        channels,
        sample_rate,
        byte_rate,
        block_align,
        bits_per_sample,
        b"data",
        UNKNOWN_WAV_LENGTH,
    )


def _is_nonzero_byte_range(raw_range: str | None) -> bool:
    """Return True when a client requests a non-zero byte offset (`Range: bytes=N-`, N > 0)."""
    if not raw_range:
        return False
    match = _RANGE_HEADER_RE.match(raw_range)
    if match is None:
        return False
    try:
        start_byte = int(match.group(1))
    except ValueError:
        return False
    return start_byte > 0


class AetherPianoStreamView(HomeAssistantView):
    """Stream 24 kHz mono 16-bit classical piano WAV at strict 1.0x pacing after initial burst.

    Uses `requires_auth = True` paired with `async_sign_path` (`?authSig=...`, `use_content_user=True`)
    for bearer-less Cast / Sonos / ESPHome / DLNA receivers plus per-subscriber `stream_token` verification.
    """

    url = STREAM_URL_PATTERN
    name = "api:aether_piano:stream"
    requires_auth = True

    def __init__(
        self,
        *,
        burst_seconds: float = HTTP_INITIAL_BURST_SECONDS,
        chunk_seconds: float = HTTP_CHUNK_SECONDS,
        sleep_fn: Callable[[float], asyncio.Future[None]] | None = None,
    ) -> None:
        """Configure streaming burst and real-time chunk pacing intervals."""
        self._burst_samples = max(
            1, int(round(max(0.0, burst_seconds) * SAMPLE_RATE))
        )
        self._chunk_samples = max(
            256, int(round(max(0.02, chunk_seconds) * SAMPLE_RATE))
        )
        self._sleep_fn = sleep_fn or asyncio.sleep

    async def head(
        self,
        request: web.Request,
        subscriber_id: str,
        token: str,
    ) -> web.Response:
        """Answer receiver preflight HEAD probes without consuming ring-buffer PCM."""
        hass: HomeAssistant = request.app[KEY_HASS]
        domain_data = hass.data.get(DOMAIN)
        if not isinstance(domain_data, dict):
            return web.Response(status=404, text="Aether Piano station is not loaded")

        broadcaster: PianoBroadcastManager | None = domain_data.get("broadcaster")
        if broadcaster is None:
            return web.Response(status=404, text="Aether Piano broadcaster unavailable")

        status_code, cursor = broadcaster.validate_stream_token(subscriber_id, token)
        if status_code != 200 or cursor is None:
            return web.Response(
                status=status_code,
                text="Invalid, expired, or unknown Aether Piano stream token",
            )

        return web.Response(status=200, headers=dict(_STREAM_HEADERS))

    async def get(
        self,
        request: web.Request,
        subscriber_id: str,
        token: str,
    ) -> web.StreamResponse:
        """Stream live classical piano PCM WAV audio for a validated subscriber cursor."""
        hass: HomeAssistant = request.app[KEY_HASS]
        domain_data = hass.data.get(DOMAIN)
        if not isinstance(domain_data, dict):
            return web.Response(status=404, text="Aether Piano station is not loaded")

        broadcaster: PianoBroadcastManager | None = domain_data.get("broadcaster")
        watchdog = domain_data.get("watchdog")
        if broadcaster is None:
            return web.Response(status=404, text="Aether Piano broadcaster unavailable")

        status_code, cursor = broadcaster.validate_stream_token(subscriber_id, token)
        if status_code != 200 or cursor is None:
            return web.Response(
                status=status_code,
                text="Invalid, expired, or unknown Aether Piano stream token",
            )

        raw_range = (
            request.headers.get(hdrs.RANGE)
            if hasattr(request, "headers") and request.headers is not None
            else None
        )
        if _is_nonzero_byte_range(raw_range):
            return web.Response(
                status=416,
                headers={
                    **_STREAM_HEADERS,
                    hdrs.CONTENT_RANGE: "bytes */*",
                },
                text="Live audio stream does not support non-zero byte-range seeking",
            )

        entity_id = cursor.entity_id
        response = web.StreamResponse(
            status=200,
            reason="OK",
            headers=dict(_STREAM_HEADERS),
        )
        await response.prepare(request)

        broadcaster.acquire_stream_connection(subscriber_id, token)
        if watchdog is not None:
            watchdog.notify_stream_connected(entity_id, subscriber_id)

        abnormal_drop = False
        paced_chunks_emitted = 0
        try:
            await response.write(build_streaming_wav_header())

            burst_pcm = await hass.async_add_executor_job(
                broadcaster.read_subscriber_pcm,
                subscriber_id,
                self._burst_samples,
            )
            if not burst_pcm:
                return response
            await response.write(burst_pcm)

            pace_origin = time.monotonic()
            paced_samples_emitted = 0

            while True:
                check_code, active_cursor = broadcaster.validate_stream_token(
                    subscriber_id, token
                )
                if check_code != 200 or active_cursor is None:
                    break

                pcm_chunk = broadcaster.read_subscriber_pcm(
                    subscriber_id, self._chunk_samples
                )
                if not pcm_chunk:
                    break

                chunk_samples = len(pcm_chunk) // BYTES_PER_SAMPLE
                paced_samples_emitted += chunk_samples
                target_monotonic = pace_origin + (paced_samples_emitted / SAMPLE_RATE)
                delay = target_monotonic - time.monotonic()
                if delay > 0.0:
                    await self._sleep_fn(delay)

                await response.write(pcm_chunk)
                paced_chunks_emitted += 1

                if active_cursor.fade_out_complete:
                    break

        except (
            asyncio.CancelledError,
            ConnectionError,
            OSError,
            RuntimeError,
        ):
            check_code, active_cursor = broadcaster.validate_stream_token(
                subscriber_id, token
            )
            if (
                check_code == 200
                and active_cursor is not None
                and active_cursor.fade_out_total_samples is None
                and paced_chunks_emitted > 0
            ):
                abnormal_drop = True
        finally:
            remaining_conns = broadcaster.release_stream_connection(
                subscriber_id, token
            )
            if remaining_conns == 0 and watchdog is not None:
                watchdog.notify_stream_disconnected(
                    entity_id,
                    subscriber_id,
                    abnormal=abnormal_drop,
                )

        return response


def _parse_byte_range(raw_range: str | None, total_bytes: int) -> tuple[int, int] | None:
    """Parse an HTTP `Range: bytes=start-end` header against `total_bytes`."""
    if not raw_range or total_bytes <= 0:
        return None
    match = _RANGE_HEADER_RE.match(raw_range)
    if match is None:
        return None
    try:
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) else total_bytes - 1
    except ValueError:
        return None
    end = min(end, total_bytes - 1)
    if start < 0 or start >= total_bytes or start > end:
        return (-1, -1)
    return (start, end)


class AetherPianoPreviewView(HomeAssistantView):
    """Serve short-lived finite solo piano preview WAV clips with HTTP 206 byte-range support.

    Uses `requires_auth = True` + per-caller `async_sign_path` (`?authSig=...`) with
    `Cache-Control: private, max-age=60`.
    """

    url = PREVIEW_URL_PATTERN
    name = "api:aether_piano:preview"
    requires_auth = True

    def _resolve_preview_bytes(
        self, request: web.Request, preview_id: str
    ) -> bytes | None:
        if not preview_id or not _PREVIEW_ID_RE.match(preview_id):
            return None
        hass: HomeAssistant = request.app[KEY_HASS]
        domain_data = hass.data.get(DOMAIN)
        if not isinstance(domain_data, dict):
            return None
        coordinator: AetherPianoCoordinator | None = domain_data.get("coordinator")
        if coordinator is None:
            return None
        return coordinator.get_preview_wav(preview_id)

    async def head(self, request: web.Request, preview_id: str) -> web.Response:
        """Answer WebView/CoreAudio HEAD preflight probes with exact WAV Content-Length."""
        wav_bytes = self._resolve_preview_bytes(request, preview_id)
        if wav_bytes is None:
            return web.Response(status=404, text="Preview clip expired or not found")
        headers = {
            **_PREVIEW_HEADERS,
            hdrs.CONTENT_LENGTH: str(len(wav_bytes)),
        }
        return web.Response(status=200, headers=headers)

    async def get(self, request: web.Request, preview_id: str) -> web.Response:
        """Serve full 200 OK or 206 Partial Content WAV bytes for browser/Companion App audition."""
        wav_bytes = self._resolve_preview_bytes(request, preview_id)
        if wav_bytes is None:
            return web.Response(status=404, text="Preview clip expired or not found")

        total = len(wav_bytes)
        raw_range = (
            request.headers.get(hdrs.RANGE)
            if hasattr(request, "headers") and request.headers is not None
            else None
        )
        byte_range = _parse_byte_range(raw_range, total)
        if byte_range is not None:
            start, end = byte_range
            if start < 0:
                return web.Response(
                    status=416,
                    headers={
                        **_PREVIEW_HEADERS,
                        hdrs.CONTENT_RANGE: f"bytes */{total}",
                    },
                    text="Requested byte range is not satisfiable",
                )
            chunk = wav_bytes[start : end + 1]
            return web.Response(
                status=206,
                body=chunk,
                headers={
                    **_PREVIEW_HEADERS,
                    hdrs.CONTENT_RANGE: f"bytes {start}-{end}/{total}",
                    hdrs.CONTENT_LENGTH: str(len(chunk)),
                },
            )

        return web.Response(
            status=200,
            body=wav_bytes,
            headers={
                **_PREVIEW_HEADERS,
                hdrs.CONTENT_LENGTH: str(total),
            },
        )
