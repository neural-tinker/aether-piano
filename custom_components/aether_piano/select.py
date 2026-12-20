"""Select entities for Aether Piano dynamic mode, musical character, and watchdog mode."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CHARACTER_OPTIONS,
    CONF_CHARACTER,
    CONF_DYNAMIC_MODE,
    CONF_WATCHDOG_MODE,
    DOMAIN,
    DYNAMIC_MODE_OPTIONS,
    STATION_TITLE,
    VERSION,
    WATCHDOG_MODE_OPTIONS,
)
from .storage import AetherPianoCoordinator

LABEL_ALIASES: dict[str, str] = {
    "daytime": "daytime",
    "daytime (natural dynamics)": "daytime",
    "nighttime": "nighttime",
    "nighttime (peak clamping)": "nighttime",
    "nocturne": "nocturne",
    "prelude": "prelude",
    "reverie": "reverie",
    "strict": "strict",
    "aggressive": "aggressive",
}


@dataclass(frozen=True, kw_only=True)
class AetherPianoSelectDescription(SelectEntityDescription):
    """Describe an Aether Piano select control."""

    param_key: str


SELECT_DESCRIPTIONS: tuple[AetherPianoSelectDescription, ...] = (
    AetherPianoSelectDescription(
        key="dynamic_mode",
        translation_key="dynamic_mode",
        name="Dynamic mode",
        icon="mdi:contrast-circle",
        options=DYNAMIC_MODE_OPTIONS,
        param_key=CONF_DYNAMIC_MODE,
    ),
    AetherPianoSelectDescription(
        key="character",
        translation_key="character",
        name="Character",
        icon="mdi:music-clef-treble",
        options=CHARACTER_OPTIONS,
        param_key=CONF_CHARACTER,
    ),
    AetherPianoSelectDescription(
        key="watchdog_mode",
        translation_key="watchdog_mode",
        name="Watchdog mode",
        icon="mdi:shield-sync-outline",
        options=WATCHDOG_MODE_OPTIONS,
        param_key=CONF_WATCHDOG_MODE,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Aether Piano Select entities."""
    coordinator: AetherPianoCoordinator = hass.data[DOMAIN]["coordinator"]
    entities: list[SelectEntity] = [
        AetherPianoPresetSelectEntity(coordinator, entry),
        *[
            AetherPianoSelectEntity(coordinator, entry, desc)
            for desc in SELECT_DESCRIPTIONS
        ],
    ]
    async_add_entities(entities)


class AetherPianoPresetSelectEntity(SelectEntity):
    """Dynamic Select entity listing all saved Aether Piano recital presets (including Default)."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "preset"
    _attr_name = "Preset"
    _attr_icon = "mdi:bookmark-music-outline"

    def __init__(
        self,
        coordinator: AetherPianoCoordinator,
        entry: ConfigEntry,
    ) -> None:
        self._coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_preset"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=STATION_TITLE,
            manufacturer="Neural Tinker",
            model="Procedural Classical Solo Piano Engine",
            sw_version=VERSION,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def options(self) -> list[str]:
        """Return ordered display names of all saved presets."""
        return self._coordinator.preset_names

    @property
    def current_option(self) -> str | None:
        """Return the active preset display name."""
        return str(self._coordinator.get_active_preset_entry()["name"])

    async def async_select_option(self, option: str) -> None:
        """Select the chosen preset and auto-adjust recital parameters."""
        resolved = self._coordinator.resolve_preset(option)
        if resolved is None:
            raise ValueError(f"Invalid preset '{option}' for {self.entity_id}")
        await self._coordinator.async_select_preset(str(resolved["id"]))

    async def async_added_to_hass(self) -> None:
        """Subscribe to recital updates when added to Home Assistant."""
        self.async_on_remove(
            self._coordinator.async_subscribe(self._handle_update)
        )

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()


class AetherPianoSelectEntity(SelectEntity):
    """Select entity bound to an Aether Piano musical or dynamic setting."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: AetherPianoSelectDescription

    def __init__(
        self,
        coordinator: AetherPianoCoordinator,
        entry: ConfigEntry,
        description: AetherPianoSelectDescription,
    ) -> None:
        self._coordinator = coordinator
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_options = list(description.options or [])
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=STATION_TITLE,
            manufacturer="Neural Tinker",
            model="Procedural Classical Solo Piano Engine",
            sw_version=VERSION,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def current_option(self) -> str | None:
        val = self._coordinator.piano_settings.get(self.entity_description.param_key)
        return str(val) if val is not None else None

    async def async_select_option(self, option: str) -> None:
        normalized = LABEL_ALIASES.get(option.strip().lower(), option.strip())
        if normalized not in (self.entity_description.options or []):
            raise ValueError(f"Invalid option '{option}' for {self.entity_id}")
        await self._coordinator.async_update_piano_settings(
            {self.entity_description.param_key: normalized},
            apply_volume_now=False,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self._coordinator.async_subscribe(self._handle_update)
        )

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()
