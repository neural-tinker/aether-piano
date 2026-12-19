"""Switch entities for Nighttime dynamic clamping and Nighttime high-shelf roll-off."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_DYNAMIC_MODE,
    CONF_NIGHT_HIGH_SHELF,
    DOMAIN,
    DynamicMode,
    STATION_TITLE,
    VERSION,
)
from .storage import AetherPianoCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Aether Piano Nighttime dynamics switches."""
    coordinator: AetherPianoCoordinator = hass.data[DOMAIN]["coordinator"]
    async_add_entities(
        [
            AetherPianoNighttimeModeSwitch(coordinator, entry),
            AetherPianoNightHighShelfSwitch(coordinator, entry),
        ]
    )


class _BaseAetherPianoSwitch(SwitchEntity):
    """Base push-updated switch entity for Aether Piano."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        coordinator: AetherPianoCoordinator,
        entry: ConfigEntry,
        key: str,
    ) -> None:
        self._coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=STATION_TITLE,
            manufacturer="Neural Tinker",
            model="Procedural Classical Solo Piano Engine",
            sw_version=VERSION,
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self._coordinator.async_subscribe(self._handle_update)
        )

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()


class AetherPianoNighttimeModeSwitch(_BaseAetherPianoSwitch):
    """Toggle Nighttime dynamic peak clamping vs. Daytime natural dynamics."""

    _attr_translation_key = "nighttime_mode"
    _attr_name = "Nighttime dynamic clamping"
    _attr_icon = "mdi:weather-night"

    def __init__(
        self, coordinator: AetherPianoCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator, entry, "nighttime_mode")

    @property
    def is_on(self) -> bool:
        return (
            self._coordinator.piano_settings.get(CONF_DYNAMIC_MODE)
            == DynamicMode.NIGHTTIME.value
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._coordinator.async_update_piano_settings(
            {CONF_DYNAMIC_MODE: DynamicMode.NIGHTTIME.value},
            apply_volume_now=False,
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._coordinator.async_update_piano_settings(
            {CONF_DYNAMIC_MODE: DynamicMode.DAYTIME.value},
            apply_volume_now=False,
        )


class AetherPianoNightHighShelfSwitch(_BaseAetherPianoSwitch):
    """Toggle gentle high-shelf warmth roll-off when Nighttime clamping is active."""

    _attr_translation_key = "night_high_shelf"
    _attr_name = "Nighttime high-shelf roll-off"
    _attr_icon = "mdi:tune-vertical"

    def __init__(
        self, coordinator: AetherPianoCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator, entry, "night_high_shelf")

    @property
    def is_on(self) -> bool:
        return bool(self._coordinator.piano_settings.get(CONF_NIGHT_HIGH_SHELF, True))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._coordinator.async_update_piano_settings(
            {CONF_NIGHT_HIGH_SHELF: True},
            apply_volume_now=False,
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._coordinator.async_update_piano_settings(
            {CONF_NIGHT_HIGH_SHELF: False},
            apply_volume_now=False,
        )
