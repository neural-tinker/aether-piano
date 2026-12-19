"""Button entities for Aether Piano Play/Pause toggle, Compose Next Phrase, and Stop All."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DEFAULT_STOP_FADE_SECONDS, DOMAIN, STATION_TITLE, VERSION
from .storage import AetherPianoCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Aether Piano transport Button entities."""
    coordinator: AetherPianoCoordinator = hass.data[DOMAIN]["coordinator"]
    async_add_entities(
        [
            AetherPianoPlayPauseButton(coordinator, entry),
            AetherPianoNextPhraseButton(coordinator, entry),
            AetherPianoStopAllButton(coordinator, entry),
        ]
    )


class _BaseAetherPianoButton(ButtonEntity):
    """Base button attached to the Aether Piano service device."""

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


class AetherPianoPlayPauseButton(_BaseAetherPianoButton):
    """Toggle procedural classical piano streaming on selected target speakers."""

    _attr_translation_key = "play_pause"
    _attr_name = "Play or stop"
    _attr_icon = "mdi:play-pause"

    def __init__(
        self, coordinator: AetherPianoCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator, entry, "play_pause")

    async def async_press(self) -> None:
        await self._coordinator.async_toggle_play_stop()


class AetherPianoNextPhraseButton(_BaseAetherPianoButton):
    """Compose and crossfade into a new classical piano phrase immediately."""

    _attr_translation_key = "next_phrase"
    _attr_name = "Next phrase"
    _attr_icon = "mdi:skip-next-outline"

    def __init__(
        self, coordinator: AetherPianoCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator, entry, "next_phrase")

    async def async_press(self) -> None:
        await self._coordinator.async_next_phrase()


class AetherPianoStopAllButton(_BaseAetherPianoButton):
    """Smoothly fade out and stop Aether Piano playback across all active speakers."""

    _attr_translation_key = "stop_all"
    _attr_name = "Stop all"
    _attr_icon = "mdi:stop-circle-outline"

    def __init__(
        self, coordinator: AetherPianoCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator, entry, "stop_all")

    async def async_press(self) -> None:
        await self._coordinator.watchdog.async_stop_speakers(
            None, fade_out_seconds=DEFAULT_STOP_FADE_SECONDS
        )
