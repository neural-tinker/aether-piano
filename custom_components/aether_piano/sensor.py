"""Status, musical key, and buffer health Sensor entities for Aether Piano."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, PLAYBACK_STATUS_OPTIONS, STATION_TITLE, VERSION
from .storage import AetherPianoCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Aether Piano status, key, and diagnostic sensors."""
    coordinator: AetherPianoCoordinator = hass.data[DOMAIN]["coordinator"]
    async_add_entities(
        [
            AetherPianoStatusSensor(coordinator, entry),
            AetherPianoCurrentKeySensor(coordinator, entry),
            AetherPianoBufferHealthSensor(coordinator, entry),
        ]
    )


class _BaseAetherPianoSensor(SensorEntity):
    """Base push-updated sensor attached to the Aether Piano service device."""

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


class AetherPianoStatusSensor(_BaseAetherPianoSensor):
    """Expose playback state (`stopped`, `buffering`, or `playing`) and active stream metadata."""

    _attr_translation_key = "status"
    _attr_name = "Status"
    _attr_icon = "mdi:piano"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = PLAYBACK_STATUS_OPTIONS

    def __init__(
        self, coordinator: AetherPianoCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator, entry, "status")

    @property
    def native_value(self) -> str:
        return self._coordinator.broadcaster.playback_status

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        payload = self._coordinator.get_status_payload()
        return {
            "active_speakers": payload["active_speakers"],
            "target_speakers": payload["target_speakers"],
            "subscriber_count": payload["subscriber_count"],
            "active_preset_id": payload["active_preset_id"],
            "active_preset": payload["active_preset_name"],
            "active_preset_modified": payload["active_preset_modified"],
            "dynamic_mode": payload["dynamic_mode"],
            "night_high_shelf": payload["night_high_shelf"],
            "character": payload["character"],
            "tempo_bpm": payload["tempo_bpm"],
            "current_key": payload["current_key"],
            "phrase_seconds": payload["phrase_seconds"],
            "phrases_generated": payload["phrases_generated"],
            "last_error": payload["last_error"],
        }


class AetherPianoCurrentKeySensor(_BaseAetherPianoSensor):
    """Expose the active classical key signature (e.g. 'Db Major')."""

    _attr_translation_key = "current_key"
    _attr_name = "Current key"
    _attr_icon = "mdi:music-clef-treble"

    def __init__(
        self, coordinator: AetherPianoCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator, entry, "current_key")

    @property
    def native_value(self) -> str:
        return self._coordinator.broadcaster.current_key_name


class AetherPianoBufferHealthSensor(_BaseAetherPianoSensor):
    """Diagnostic sensor reporting unread phrase pre-buffer seconds in RAM."""

    _attr_translation_key = "buffer_health"
    _attr_name = "Buffer health"
    _attr_icon = "mdi:memory"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self, coordinator: AetherPianoCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator, entry, "buffer_health")

    @property
    def native_value(self) -> float:
        return self._coordinator.broadcaster.buffer_seconds

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "last_phrase_synth_ms": self._coordinator.broadcaster.last_phrase_synth_ms,
            "watchdog_reconnects": self._coordinator.watchdog.total_reconnects,
        }
