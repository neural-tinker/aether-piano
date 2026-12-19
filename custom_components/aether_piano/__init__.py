"""The Aether Piano — Procedural Classical Solo Piano Home Assistant Integration."""

from __future__ import annotations

from contextlib import suppress
from pathlib import Path
from typing import Any

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_AREA_ID, ATTR_DEVICE_ID, ATTR_ENTITY_ID, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import (
    async_extract_entity_ids,
    async_set_service_schema,
)
from homeassistant.helpers.typing import ConfigType
import voluptuous as vol

from .const import (
    ATTR_CHARACTER,
    ATTR_DURATION_MINUTES,
    ATTR_DYNAMIC_MODE,
    ATTR_FADE_IN_SECONDS,
    ATTR_FADE_OUT_SECONDS,
    ATTR_NIGHT_HIGH_SHELF,
    ATTR_TEMPO_BPM,
    ATTR_VOLUME_LEVEL,
    ATTR_WATCHDOG_MODE,
    CARD_SLUG,
    CHARACTER_OPTIONS,
    CONF_DYNAMIC_MODE,
    CONF_NIGHT_HIGH_SHELF,
    DEFAULT_STOP_FADE_SECONDS,
    DOMAIN,
    DYNAMIC_MODE_OPTIONS,
    FRONTEND_SCRIPT_URL,
    MAX_DURATION_MINUTES,
    MAX_FADE_IN_SECONDS,
    MAX_STOP_FADE_SECONDS,
    MAX_TEMPO_BPM,
    MAX_VOLUME_LEVEL,
    MIN_FADE_IN_SECONDS,
    MIN_STOP_FADE_SECONDS,
    MIN_TEMPO_BPM,
    MIN_VOLUME_LEVEL,
    PLAY_UI_DESCRIPTION,
    RANDOM_UI_DESCRIPTION,
    SERVICE_PLAY,
    SERVICE_RANDOM,
    SERVICE_SET_DYNAMICS,
    SERVICE_STOP,
    SET_DYNAMICS_UI_DESCRIPTION,
    STATIC_URL_BASE,
    STOP_UI_DESCRIPTION,
    WATCHDOG_MODE_OPTIONS,
)
from .http_view import AetherPianoPreviewView, AetherPianoStreamView
from .storage import AetherPianoCoordinator, async_remove_all_storage
from .websocket_api import async_register_websocket_commands

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.SELECT,
    Platform.NUMBER,
    Platform.BUTTON,
]

_ROUTES_REGISTERED_KEY = f"{DOMAIN}_routes_registered"

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

_TARGET_FIELDS: dict[Any, Any] = {
    vol.Optional(ATTR_ENTITY_ID): cv.comp_entity_ids,
    vol.Optional(ATTR_DEVICE_ID): vol.All(cv.ensure_list, [cv.string]),
    vol.Optional(ATTR_AREA_ID): vol.All(cv.ensure_list, [cv.string]),
}

SERVICE_PLAY_SCHEMA = vol.Schema(
    {
        **_TARGET_FIELDS,
        vol.Optional(ATTR_DYNAMIC_MODE): vol.In(DYNAMIC_MODE_OPTIONS),
        vol.Optional(ATTR_CHARACTER): vol.In(CHARACTER_OPTIONS),
        vol.Optional(ATTR_TEMPO_BPM): vol.All(
            vol.Coerce(int),
            vol.Range(min=MIN_TEMPO_BPM, max=MAX_TEMPO_BPM),
        ),
        vol.Optional(ATTR_VOLUME_LEVEL): vol.All(
            vol.Coerce(float),
            vol.Range(min=MIN_VOLUME_LEVEL, max=MAX_VOLUME_LEVEL),
        ),
        vol.Optional(ATTR_DURATION_MINUTES): vol.All(
            vol.Coerce(int),
            vol.Any(0, vol.Range(min=15, max=MAX_DURATION_MINUTES)),
        ),
        vol.Optional(ATTR_FADE_IN_SECONDS): vol.All(
            vol.Coerce(int),
            vol.Range(min=MIN_FADE_IN_SECONDS, max=MAX_FADE_IN_SECONDS),
        ),
        vol.Optional(ATTR_WATCHDOG_MODE): vol.In(WATCHDOG_MODE_OPTIONS),
    },
    extra=vol.ALLOW_EXTRA,
)

SERVICE_RANDOM_SCHEMA = vol.Schema(
    {
        **_TARGET_FIELDS,
        vol.Optional(ATTR_DYNAMIC_MODE): vol.In(DYNAMIC_MODE_OPTIONS),
        vol.Optional(ATTR_VOLUME_LEVEL): vol.All(
            vol.Coerce(float),
            vol.Range(min=MIN_VOLUME_LEVEL, max=MAX_VOLUME_LEVEL),
        ),
        vol.Optional(ATTR_DURATION_MINUTES): vol.All(
            vol.Coerce(int),
            vol.Any(0, vol.Range(min=15, max=MAX_DURATION_MINUTES)),
        ),
        vol.Optional(ATTR_FADE_IN_SECONDS): vol.All(
            vol.Coerce(int),
            vol.Range(min=MIN_FADE_IN_SECONDS, max=MAX_FADE_IN_SECONDS),
        ),
        vol.Optional(ATTR_WATCHDOG_MODE): vol.In(WATCHDOG_MODE_OPTIONS),
    },
    extra=vol.ALLOW_EXTRA,
)

SERVICE_STOP_SCHEMA = vol.Schema(
    {
        **_TARGET_FIELDS,
        vol.Optional(
            ATTR_FADE_OUT_SECONDS, default=DEFAULT_STOP_FADE_SECONDS
        ): vol.All(
            vol.Coerce(float),
            vol.Range(min=MIN_STOP_FADE_SECONDS, max=MAX_STOP_FADE_SECONDS),
        ),
    },
    extra=vol.ALLOW_EXTRA,
)

SERVICE_SET_DYNAMICS_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DYNAMIC_MODE): vol.In(DYNAMIC_MODE_OPTIONS),
        vol.Optional(ATTR_NIGHT_HIGH_SHELF): cv.boolean,
    }
)


async def _async_resolve_target_media_players(
    hass: HomeAssistant, call: ServiceCall
) -> list[str]:
    """Resolve `media_player.*` entity IDs from explicit `entity_id` or HA `target` selectors."""
    discovered: list[str] = []
    raw_eids = call.data.get(ATTR_ENTITY_ID)
    if isinstance(raw_eids, str):
        discovered.append(raw_eids)
    elif isinstance(raw_eids, list):
        discovered.extend(str(item) for item in raw_eids)

    with suppress(Exception):
        try:
            extracted = await async_extract_entity_ids(call)
        except TypeError:
            extracted = await async_extract_entity_ids(hass, call)  # type: ignore[arg-type]
        for eid in extracted:
            if eid not in discovered:
                discovered.append(eid)

    return [
        eid.strip()
        for eid in discovered
        if isinstance(eid, str) and eid.strip().startswith("media_player.")
    ]


async def _async_register_lovelace_resource(hass: HomeAssistant) -> bool:
    """Register or update `/aether_piano_static/aether-piano.js` in Lovelace storage resources."""
    lovelace_data = hass.data.get(LOVELACE_DATA)
    resources = getattr(lovelace_data, "resources", None)
    if resources is None or not hasattr(resources, "async_create_item"):
        return False

    if not getattr(resources, "loaded", False):
        await resources.async_load()
        resources.loaded = True

    canonical_base = f"{STATIC_URL_BASE}/{CARD_SLUG}.js"
    matches = [
        item
        for item in (resources.async_items() or [])
        if str(item.get("url") or "").split("?", 1)[0].rstrip("/") == canonical_base
    ]

    if not matches:
        await resources.async_create_item(
            {"res_type": "module", "url": FRONTEND_SCRIPT_URL}
        )
    else:
        primary = matches[0]
        if (
            primary.get("url") != FRONTEND_SCRIPT_URL
            or primary.get("type") != "module"
        ):
            await resources.async_update_item(
                primary["id"],
                {"res_type": "module", "url": FRONTEND_SCRIPT_URL},
            )
        for duplicate in matches[1:]:
            with suppress(Exception):
                await resources.async_delete_item(duplicate["id"])
    return True


async def _async_unregister_lovelace_resource(hass: HomeAssistant) -> None:
    """Remove `/aether_piano_static/aether-piano.js` entries from Lovelace storage resources."""
    lovelace_data = hass.data.get(LOVELACE_DATA)
    resources = getattr(lovelace_data, "resources", None)
    if resources is None or not hasattr(resources, "async_delete_item"):
        return

    if not getattr(resources, "loaded", False):
        await resources.async_load()
        resources.loaded = True

    canonical_base = f"{STATIC_URL_BASE}/{CARD_SLUG}.js"
    for item in list(resources.async_items() or []):
        if str(item.get("url") or "").split("?", 1)[0].rstrip("/") == canonical_base:
            with suppress(Exception):
                await resources.async_delete_item(item["id"])


def _register_services(
    hass: HomeAssistant, coordinator: AetherPianoCoordinator
) -> None:
    """Register `aether_piano.play`, `aether_piano.random`, `aether_piano.stop`, and `aether_piano.set_dynamics`."""

    async def _async_handle_play(call: ServiceCall) -> None:
        targets = await _async_resolve_target_media_players(hass, call)
        await coordinator.async_play(
            targets or None,
            dynamic_mode=call.data.get(ATTR_DYNAMIC_MODE),
            character=call.data.get(ATTR_CHARACTER),
            tempo_bpm=call.data.get(ATTR_TEMPO_BPM),
            volume_level=call.data.get(ATTR_VOLUME_LEVEL),
            duration_minutes=call.data.get(ATTR_DURATION_MINUTES),
            fade_in_seconds=call.data.get(ATTR_FADE_IN_SECONDS),
            watchdog_mode=call.data.get(ATTR_WATCHDOG_MODE),
        )

    async def _async_handle_random(call: ServiceCall) -> None:
        targets = await _async_resolve_target_media_players(hass, call)
        await coordinator.async_start_random_session(
            targets or None,
            dynamic_mode=call.data.get(ATTR_DYNAMIC_MODE),
            volume_level=call.data.get(ATTR_VOLUME_LEVEL),
            duration_minutes=call.data.get(ATTR_DURATION_MINUTES),
            fade_in_seconds=call.data.get(ATTR_FADE_IN_SECONDS),
            watchdog_mode=call.data.get(ATTR_WATCHDOG_MODE),
        )

    async def _async_handle_stop(call: ServiceCall) -> None:
        has_explicit_target = any(
            key in call.data
            for key in (ATTR_ENTITY_ID, ATTR_DEVICE_ID, ATTR_AREA_ID)
        )
        targets = (
            await _async_resolve_target_media_players(hass, call)
            if has_explicit_target
            else None
        )
        fade_sec = float(
            call.data.get(ATTR_FADE_OUT_SECONDS, DEFAULT_STOP_FADE_SECONDS)
        )
        await coordinator.watchdog.async_stop_speakers(
            targets, fade_out_seconds=fade_sec
        )
        if not coordinator.broadcaster.is_broadcasting:
            coordinator._random_override = None
            coordinator._notify_subscribers()

    async def _async_handle_set_dynamics(call: ServiceCall) -> None:
        partial: dict[str, Any] = {
            CONF_DYNAMIC_MODE: call.data[ATTR_DYNAMIC_MODE],
        }
        if ATTR_NIGHT_HIGH_SHELF in call.data:
            partial[CONF_NIGHT_HIGH_SHELF] = bool(call.data[ATTR_NIGHT_HIGH_SHELF])
        await coordinator.async_update_piano_settings(partial, apply_volume_now=False)

    hass.services.async_register(
        DOMAIN, SERVICE_PLAY, _async_handle_play, schema=SERVICE_PLAY_SCHEMA
    )
    async_set_service_schema(hass, DOMAIN, SERVICE_PLAY, PLAY_UI_DESCRIPTION)

    hass.services.async_register(
        DOMAIN, SERVICE_RANDOM, _async_handle_random, schema=SERVICE_RANDOM_SCHEMA
    )
    async_set_service_schema(hass, DOMAIN, SERVICE_RANDOM, RANDOM_UI_DESCRIPTION)

    hass.services.async_register(
        DOMAIN, SERVICE_STOP, _async_handle_stop, schema=SERVICE_STOP_SCHEMA
    )
    async_set_service_schema(hass, DOMAIN, SERVICE_STOP, STOP_UI_DESCRIPTION)

    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_DYNAMICS,
        _async_handle_set_dynamics,
        schema=SERVICE_SET_DYNAMICS_SCHEMA,
    )
    async_set_service_schema(
        hass, DOMAIN, SERVICE_SET_DYNAMICS, SET_DYNAMICS_UI_DESCRIPTION
    )


async def _async_update_options(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Apply Options Flow updates in-place without dropping active piano streams."""
    domain_data = hass.data.get(DOMAIN)
    if not isinstance(domain_data, dict):
        return
    coordinator: AetherPianoCoordinator | None = domain_data.get("coordinator")
    if coordinator is None:
        return
    coordinator.attach_entry(entry)
    coordinator._notify_subscribers()


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Initialize Aether Piano domain data container."""
    hass.data.setdefault(DOMAIN, {})
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Aether Piano from a single UI ConfigEntry."""
    domain_data = hass.data.setdefault(DOMAIN, {})

    coordinator = AetherPianoCoordinator(hass, entry)
    await coordinator.async_load()

    domain_data["coordinator"] = coordinator
    domain_data["broadcaster"] = coordinator.broadcaster
    domain_data["watchdog"] = coordinator.watchdog
    domain_data["initialized"] = True

    if not hass.data.get(_ROUTES_REGISTERED_KEY):
        frontend_dir = Path(__file__).parent / "frontend"
        if hasattr(hass, "http") and hass.http is not None:
            if frontend_dir.is_dir():
                await hass.http.async_register_static_paths(
                    [
                        StaticPathConfig(
                            STATIC_URL_BASE,
                            str(frontend_dir),
                            cache_headers=False,
                        )
                    ]
                )
            hass.http.register_view(AetherPianoStreamView())
            hass.http.register_view(AetherPianoPreviewView())
        async_register_websocket_commands(hass)
        hass.data[_ROUTES_REGISTERED_KEY] = True

    await _async_register_lovelace_resource(hass)
    if "frontend" in hass.config.components or hasattr(hass, "http"):
        with suppress(Exception):
            frontend.add_extra_js_url(hass, FRONTEND_SCRIPT_URL)

    _register_services(hass, coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_options))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload entities, services, speaker watchdogs, and background synthesis worker."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if not unload_ok:
        return False

    for svc in (SERVICE_PLAY, SERVICE_RANDOM, SERVICE_STOP, SERVICE_SET_DYNAMICS):
        if hass.services.has_service(DOMAIN, svc):
            hass.services.async_remove(DOMAIN, svc)

    domain_data = hass.data.pop(DOMAIN, None)
    if isinstance(domain_data, dict):
        coordinator: AetherPianoCoordinator | None = domain_data.get("coordinator")
        if coordinator is not None:
            await coordinator.async_unload()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Cleanly remove auto-registered Lovelace resource and `.storage/aether_piano`."""
    extra_urls = hass.data.get(frontend.DATA_EXTRA_MODULE_URL)
    if hasattr(extra_urls, "discard"):
        extra_urls.discard(FRONTEND_SCRIPT_URL)
    await _async_unregister_lovelace_resource(hass)
    await async_remove_all_storage(hass)
