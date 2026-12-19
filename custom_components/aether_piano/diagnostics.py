"""Redacted Diagnostics support for Aether Piano."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_INTERNAL_URL_OVERRIDE, DOMAIN
from .storage import AetherPianoCoordinator

TO_REDACT = {
    CONF_INTERNAL_URL_OVERRIDE,
    "stream_token",
    "authSig",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return redacted diagnostics for an Aether Piano ConfigEntry."""
    domain_data = hass.data.get(DOMAIN, {})
    coordinator: AetherPianoCoordinator | None = domain_data.get("coordinator")
    payload: dict[str, Any] = {
        "entry_data": dict(entry.data),
        "entry_options": dict(entry.options),
    }
    if coordinator is not None:
        payload["status"] = coordinator.get_status_payload()
        payload["broadcaster"] = coordinator.broadcaster.diagnostics_snapshot()
        payload["watchdog_recent_events"] = coordinator.watchdog.recent_events
    return async_redact_data(payload, TO_REDACT)
