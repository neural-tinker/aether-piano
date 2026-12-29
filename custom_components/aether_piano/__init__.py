"""The Aether Piano — Procedural Classical Solo Piano Home Assistant Integration."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from contextlib import suppress
from pathlib import Path
from typing import Any

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_AREA_ID,
    ATTR_DEVICE_ID,
    ATTR_ENTITY_ID,
    CONF_EXCLUDE,
    ENTITY_MATCH_ALL,
    ENTITY_MATCH_NONE,
    Platform,
)
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import (
    area_registry as ar,
    config_validation as cv,
    device_registry as dr,
    entity_registry as er,
    target as target_helpers,
)
from homeassistant.helpers.service import (
    async_extract_entity_ids,
    async_set_service_schema,
)
from homeassistant.helpers.typing import ConfigType
import voluptuous as vol

from .const import (
    ATTR_DURATION_MINUTES,
    ATTR_DYNAMIC_MODE,
    ATTR_FADE_IN_SECONDS,
    ATTR_FADE_OUT_SECONDS,
    ATTR_NIGHT_HIGH_SHELF,
    ATTR_PRESET,
    ATTR_VOLUME_LEVEL,
    ATTR_WATCHDOG_MODE,
    CARD_SLUG,
    CONF_DYNAMIC_MODE,
    CONF_NIGHT_HIGH_SHELF,
    DEFAULT_PRESET_NAME,
    DEFAULT_STOP_FADE_SECONDS,
    DOMAIN,
    DYNAMIC_MODE_OPTIONS,
    FRONTEND_SCRIPT_URL,
    MAX_DURATION_MINUTES,
    MAX_FADE_IN_SECONDS,
    MAX_STOP_FADE_SECONDS,
    MAX_VOLUME_LEVEL,
    MIN_FADE_IN_SECONDS,
    MIN_STOP_FADE_SECONDS,
    MIN_VOLUME_LEVEL,
    RANDOM_UI_DESCRIPTION,
    SERVICE_RANDOM,
    SERVICE_SET_DYNAMICS,
    SERVICE_START,
    SERVICE_STOP,
    SET_DYNAMICS_UI_DESCRIPTION,
    START_UI_DESCRIPTION,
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

_FALLBACK_TARGET_FIELDS: dict[Any, Any] = {
    vol.Optional(ATTR_ENTITY_ID): cv.comp_entity_ids,
    vol.Optional(ATTR_DEVICE_ID): vol.All(cv.ensure_list, [cv.string]),
    vol.Optional(ATTR_AREA_ID): vol.All(cv.ensure_list, [cv.string]),
    vol.Optional("floor_id"): vol.All(cv.ensure_list, [cv.string]),
    vol.Optional("label_id"): vol.All(cv.ensure_list, [cv.string]),
    vol.Optional(CONF_EXCLUDE): dict,
}

_TARGET_FIELDS: dict[Any, Any] = dict(
    getattr(cv, "TARGET_SERVICE_FIELDS", None) or _FALLBACK_TARGET_FIELDS
)

SERVICE_START_SCHEMA = vol.Schema(
    {
        **_TARGET_FIELDS,
        vol.Optional(ATTR_PRESET, default=DEFAULT_PRESET_NAME): vol.All(
            cv.string,
            vol.Length(min=1, max=80),
        ),
        vol.Optional(ATTR_DURATION_MINUTES, default=0): vol.All(
            vol.Coerce(int),
            vol.Any(0, vol.Range(min=15, max=MAX_DURATION_MINUTES)),
        ),
    }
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


_TARGET_KEYS: tuple[str, ...] = (
    ATTR_ENTITY_ID,
    ATTR_DEVICE_ID,
    ATTR_AREA_ID,
    "floor_id",
    "label_id",
    CONF_EXCLUDE,
)


def _has_explicit_service_target(call: ServiceCall) -> bool:
    """Return True when the service call explicitly supplied any HA target selector key."""
    return any(key in call.data for key in _TARGET_KEYS)


def _resolve_entity_ids_or_uuids(
    hass: HomeAssistant, raw_value: Any
) -> tuple[list[str], bool]:
    """Resolve entity IDs or 32-hex Entity Registry UUIDs, detecting `entity_id: all`."""
    if raw_value is None or raw_value == ENTITY_MATCH_NONE:
        return [], False
    if isinstance(raw_value, str):
        items = [raw_value]
    elif isinstance(raw_value, Iterable):
        items = [str(item) for item in raw_value if item is not None]
    else:
        return [], False

    ent_reg: er.EntityRegistry | None = None
    with suppress(Exception):
        ent_reg = er.async_get(hass)

    resolved: list[str] = []
    match_all = False
    for raw_item in items:
        cleaned = raw_item.strip()
        if not cleaned or cleaned == ENTITY_MATCH_NONE:
            continue
        if cleaned == ENTITY_MATCH_ALL:
            match_all = True
            continue
        if "." in cleaned:
            if cleaned not in resolved:
                resolved.append(cleaned)
            continue
        if ent_reg is not None:
            entry = ent_reg.entities.get_entry(cleaned)
            if entry is not None and entry.entity_id not in resolved:
                resolved.append(entry.entity_id)
    return resolved, match_all


def _normalize_target_data(
    hass: HomeAssistant, data: Mapping[str, Any]
) -> tuple[dict[str, Any], list[str], bool, bool]:
    """Normalize UUIDs and `all`/`none` tokens in top-level and `exclude` target dicts."""
    normalized: dict[str, Any] = dict(data)
    ordered_explicit_eids: list[str] = []
    include_all = False
    if ATTR_ENTITY_ID in normalized:
        ordered_explicit_eids, include_all = _resolve_entity_ids_or_uuids(
            hass, normalized[ATTR_ENTITY_ID]
        )
        normalized[ATTR_ENTITY_ID] = ordered_explicit_eids

    exclude_all = False
    raw_exclude = normalized.get(CONF_EXCLUDE)
    if isinstance(raw_exclude, Mapping):
        excl_copy: dict[str, Any] = dict(raw_exclude)
        if ATTR_ENTITY_ID in excl_copy:
            excl_eids, exclude_all = _resolve_entity_ids_or_uuids(
                hass, excl_copy[ATTR_ENTITY_ID]
            )
            excl_copy[ATTR_ENTITY_ID] = excl_eids
        normalized[CONF_EXCLUDE] = excl_copy

    return normalized, ordered_explicit_eids, include_all, exclude_all


def _extract_registry_targets_fallback(
    hass: HomeAssistant, spec: Mapping[str, Any]
) -> set[str]:
    """Resolve entity/device/area/floor/label targets directly from HA registries when TargetSelection is unavailable."""
    out: set[str] = set()
    eids = spec.get(ATTR_ENTITY_ID)
    if isinstance(eids, str) and eids not in (ENTITY_MATCH_ALL, ENTITY_MATCH_NONE):
        out.add(eids)
    elif isinstance(eids, Iterable) and not isinstance(eids, (str, bytes)):
        out.update(
            str(eid)
            for eid in eids
            if eid and str(eid) not in (ENTITY_MATCH_ALL, ENTITY_MATCH_NONE)
        )

    def _to_set(val: Any) -> set[str]:
        if val is None or val == ENTITY_MATCH_NONE:
            return set()
        if isinstance(val, str):
            return {val.strip()} if val.strip() else set()
        if isinstance(val, Iterable):
            return {str(v).strip() for v in val if v is not None and str(v).strip()}
        return set()

    want_areas = _to_set(spec.get(ATTR_AREA_ID))
    want_devs = _to_set(spec.get(ATTR_DEVICE_ID))
    want_floors = _to_set(spec.get("floor_id"))
    want_labels = _to_set(spec.get("label_id"))
    if not (want_areas or want_devs or want_floors or want_labels):
        return out

    with suppress(Exception):
        ent_reg = er.async_get(hass)
        dev_reg: dr.DeviceRegistry | None = None
        area_reg: ar.AreaRegistry | None = None
        with suppress(Exception):
            dev_reg = dr.async_get(hass)
        with suppress(Exception):
            area_reg = ar.async_get(hass)
        for entry in ent_reg.entities.values():
            dev = (
                dev_reg.async_get(entry.device_id)
                if dev_reg is not None and entry.device_id
                else None
            )
            eff_area_id = entry.area_id or (dev.area_id if dev is not None else None)
            area = (
                area_reg.async_get_area(eff_area_id)
                if area_reg is not None and eff_area_id
                else None
            )
            eff_floor_id = area.floor_id if area is not None else None
            eff_labels = (
                set(entry.labels or ())
                | (set(dev.labels or ()) if dev is not None else set())
                | (set(area.labels or ()) if area is not None else set())
            )
            if (
                (entry.device_id and entry.device_id in want_devs)
                or (eff_area_id and eff_area_id in want_areas)
                or (eff_floor_id and eff_floor_id in want_floors)
                or bool(eff_labels & want_labels)
            ):
                out.add(entry.entity_id)
    return out


async def _async_resolve_target_media_players(
    hass: HomeAssistant,
    call: ServiceCall,
    *,
    include_unavailable_all: bool = False,
    extra_all_candidates: Iterable[str] = (),
) -> list[str]:
    """Resolve `media_player.*` entity IDs from explicit `entity_id` or HA `target` selectors."""
    normalized, ordered_explicit_eids, include_all, exclude_all = (
        _normalize_target_data(hass, call.data)
    )
    if exclude_all:
        return []

    excluded_ids: set[str] = set()
    raw_exclude = normalized.get(CONF_EXCLUDE)
    if isinstance(raw_exclude, Mapping):
        excl_eids = raw_exclude.get(ATTR_ENTITY_ID)
        if isinstance(excl_eids, list):
            excluded_ids.update(str(eid) for eid in excl_eids if eid)

    referenced_ids: set[str] = set()
    extracted_via_target_helpers = False

    with suppress(Exception):
        target_selection = target_helpers.TargetSelection(normalized)
        extract_excluded_fn = getattr(
            target_helpers, "async_extract_excluded_entity_ids", None
        )
        if callable(extract_excluded_fn):
            excluded_ids.update(
                extract_excluded_fn(hass, target_selection, expand_group=True)
            )
        elif isinstance(raw_exclude, Mapping):
            excl_selection = target_helpers.TargetSelection(dict(raw_exclude))
            excl_referenced = target_helpers.async_extract_referenced_entity_ids(
                hass, excl_selection, expand_group=True
            )
            excl_resolved, _ = _resolve_entity_ids_or_uuids(
                hass,
                excl_referenced.referenced | excl_referenced.indirectly_referenced,
            )
            excluded_ids.update(excl_resolved)

        referenced = target_helpers.async_extract_referenced_entity_ids(
            hass, target_selection, expand_group=True
        )
        ref_resolved, _ = _resolve_entity_ids_or_uuids(
            hass, referenced.referenced | referenced.indirectly_referenced
        )
        referenced_ids = set(ref_resolved) - excluded_ids
        extracted_via_target_helpers = True

    if not extracted_via_target_helpers:
        if isinstance(raw_exclude, Mapping):
            excluded_ids.update(_extract_registry_targets_fallback(hass, raw_exclude))
            if any(
                k in raw_exclude
                for k in (
                    ATTR_ENTITY_ID,
                    ATTR_DEVICE_ID,
                    ATTR_AREA_ID,
                    "floor_id",
                    "label_id",
                )
            ):
                with suppress(Exception):
                    excl_call = ServiceCall(
                        hass,
                        call.domain,
                        call.service,
                        dict(raw_exclude),
                        context=call.context,
                    )
                    try:
                        excl_extracted = await async_extract_entity_ids(excl_call)
                    except TypeError:
                        excl_extracted = await async_extract_entity_ids(
                            hass, excl_call  # type: ignore[arg-type]
                        )
                    excl_resolved, _ = _resolve_entity_ids_or_uuids(
                        hass, excl_extracted
                    )
                    excluded_ids.update(excl_resolved)

        norm_no_excl = {
            k: v for k, v in normalized.items() if k != CONF_EXCLUDE
        }
        extracted_set: set[str] = _extract_registry_targets_fallback(hass, norm_no_excl)
        if any(
            k in norm_no_excl
            for k in (
                ATTR_ENTITY_ID,
                ATTR_DEVICE_ID,
                ATTR_AREA_ID,
                "floor_id",
                "label_id",
            )
        ):
            with suppress(Exception):
                norm_call = ServiceCall(
                    hass,
                    call.domain,
                    call.service,
                    norm_no_excl,
                    context=call.context,
                )
                try:
                    raw_extracted = await async_extract_entity_ids(norm_call)
                except TypeError:
                    raw_extracted = await async_extract_entity_ids(
                        hass, norm_call  # type: ignore[arg-type]
                    )
                resolved_extracted, _ = _resolve_entity_ids_or_uuids(
                    hass, raw_extracted
                )
                extracted_set.update(resolved_extracted)
        referenced_ids = (extracted_set | set(ordered_explicit_eids)) - excluded_ids
        extracted_via_target_helpers = True

    if not extracted_via_target_helpers:
        referenced_ids = set(ordered_explicit_eids) - excluded_ids

    ordered_candidates: list[str] = []
    if include_all:
        with suppress(Exception):
            for st in sorted(
                hass.states.async_all("media_player"), key=lambda s: s.entity_id
            ):
                if (
                    include_unavailable_all
                    or st.state not in ("unavailable", "unknown")
                ) and st.entity_id not in excluded_ids:
                    ordered_candidates.append(st.entity_id)
        for extra_eid in extra_all_candidates:
            if extra_eid not in excluded_ids:
                ordered_candidates.append(extra_eid)

    for eid in ordered_explicit_eids:
        if eid in referenced_ids:
            ordered_candidates.append(eid)
    for eid in sorted(referenced_ids):
        ordered_candidates.append(eid)

    resolved: list[str] = []
    for eid in ordered_candidates:
        if not isinstance(eid, str):
            continue
        cleaned = eid.strip()
        if cleaned.startswith("media_player.") and cleaned not in resolved:
            resolved.append(cleaned)
    return resolved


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
    """Register `aether_piano.start`, `aether_piano.random`, `aether_piano.stop`, and `aether_piano.set_dynamics`."""

    async def _async_handle_start(call: ServiceCall) -> None:
        targets = (
            await _async_resolve_target_media_players(hass, call)
            if _has_explicit_service_target(call)
            else None
        )
        if targets is not None and not targets:
            raise ServiceValidationError(
                "No media_player entities matched the specified target.",
                translation_domain=DOMAIN,
                translation_key="no_target_media_players",
            )
        await coordinator.async_start_station(
            targets,
            preset=call.data.get(ATTR_PRESET, DEFAULT_PRESET_NAME),
            duration_minutes=call.data.get(ATTR_DURATION_MINUTES, 0),
        )

    async def _async_handle_random(call: ServiceCall) -> None:
        targets = (
            await _async_resolve_target_media_players(hass, call)
            if _has_explicit_service_target(call)
            else None
        )
        if targets is not None and not targets:
            raise ServiceValidationError(
                "No media_player entities matched the specified target.",
                translation_domain=DOMAIN,
                translation_key="no_target_media_players",
            )
        await coordinator.async_start_random_session(
            targets,
            dynamic_mode=call.data.get(ATTR_DYNAMIC_MODE),
            volume_level=call.data.get(ATTR_VOLUME_LEVEL),
            duration_minutes=call.data.get(ATTR_DURATION_MINUTES),
            fade_in_seconds=call.data.get(ATTR_FADE_IN_SECONDS),
            watchdog_mode=call.data.get(ATTR_WATCHDOG_MODE),
        )

    async def _async_handle_stop(call: ServiceCall) -> None:
        targets = (
            await _async_resolve_target_media_players(
                hass,
                call,
                include_unavailable_all=True,
                extra_all_candidates=coordinator.watchdog.active_or_starting_speakers,
            )
            if _has_explicit_service_target(call)
            else None
        )
        fade_sec = float(
            call.data.get(ATTR_FADE_OUT_SECONDS, DEFAULT_STOP_FADE_SECONDS)
        )
        await coordinator.watchdog.async_stop_speakers(
            targets, fade_out_seconds=fade_sec
        )
        if not coordinator.broadcaster.is_active_or_waking:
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
        DOMAIN, SERVICE_START, _async_handle_start, schema=SERVICE_START_SCHEMA
    )
    async_set_service_schema(hass, DOMAIN, SERVICE_START, START_UI_DESCRIPTION)
    coordinator.refresh_start_service_schema()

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
            if await hass.async_add_executor_job(frontend_dir.is_dir):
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

    for svc in (SERVICE_START, SERVICE_RANDOM, SERVICE_STOP, SERVICE_SET_DYNAMICS):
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
