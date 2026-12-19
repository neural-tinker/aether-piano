"""Number entities for Aether Piano speaker volume, tempo, sustain, brightness, and phrase length."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import (
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_BRIGHTNESS,
    CONF_PHRASE_SECONDS,
    CONF_SUSTAIN_RESONANCE,
    CONF_TEMPO_BPM,
    CONF_VOLUME_LEVEL,
    DOMAIN,
    MAX_BRIGHTNESS,
    MAX_PHRASE_SECONDS,
    MAX_SUSTAIN_RESONANCE,
    MAX_TEMPO_BPM,
    MAX_VOLUME_LEVEL,
    MIN_BRIGHTNESS,
    MIN_PHRASE_SECONDS,
    MIN_SUSTAIN_RESONANCE,
    MIN_TEMPO_BPM,
    MIN_VOLUME_LEVEL,
    STATION_TITLE,
    VERSION,
)
from .storage import AetherPianoCoordinator


@dataclass(frozen=True, kw_only=True)
class AetherPianoNumberDescription(NumberEntityDescription):
    """Describe an Aether Piano numeric control."""

    param_key: str
    is_int: bool = False


NUMBER_DESCRIPTIONS: tuple[AetherPianoNumberDescription, ...] = (
    AetherPianoNumberDescription(
        key="volume_level",
        translation_key="volume_level",
        name="Volume",
        icon="mdi:volume-high",
        native_min_value=MIN_VOLUME_LEVEL,
        native_max_value=MAX_VOLUME_LEVEL,
        native_step=1.0,
        native_unit_of_measurement=PERCENTAGE,
        mode=NumberMode.SLIDER,
        param_key=CONF_VOLUME_LEVEL,
    ),
    AetherPianoNumberDescription(
        key="tempo_bpm",
        translation_key="tempo_bpm",
        name="Tempo",
        icon="mdi:metronome",
        native_min_value=float(MIN_TEMPO_BPM),
        native_max_value=float(MAX_TEMPO_BPM),
        native_step=1.0,
        native_unit_of_measurement="BPM",
        mode=NumberMode.SLIDER,
        param_key=CONF_TEMPO_BPM,
        is_int=True,
    ),
    AetherPianoNumberDescription(
        key="sustain_resonance",
        translation_key="sustain_resonance",
        name="Sustain resonance",
        icon="mdi:waveform",
        native_min_value=MIN_SUSTAIN_RESONANCE,
        native_max_value=MAX_SUSTAIN_RESONANCE,
        native_step=1.0,
        native_unit_of_measurement=PERCENTAGE,
        mode=NumberMode.SLIDER,
        param_key=CONF_SUSTAIN_RESONANCE,
    ),
    AetherPianoNumberDescription(
        key="brightness",
        translation_key="brightness",
        name="Hammer brightness",
        icon="mdi:brightness-6",
        native_min_value=MIN_BRIGHTNESS,
        native_max_value=MAX_BRIGHTNESS,
        native_step=1.0,
        native_unit_of_measurement=PERCENTAGE,
        mode=NumberMode.SLIDER,
        param_key=CONF_BRIGHTNESS,
    ),
    AetherPianoNumberDescription(
        key="phrase_seconds",
        translation_key="phrase_seconds",
        name="Phrase length",
        icon="mdi:timer-music-outline",
        native_min_value=MIN_PHRASE_SECONDS,
        native_max_value=MAX_PHRASE_SECONDS,
        native_step=5.0,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        mode=NumberMode.SLIDER,
        param_key=CONF_PHRASE_SECONDS,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Aether Piano Number entities."""
    coordinator: AetherPianoCoordinator = hass.data[DOMAIN]["coordinator"]
    async_add_entities(
        [
            AetherPianoNumberEntity(coordinator, entry, desc)
            for desc in NUMBER_DESCRIPTIONS
        ]
    )


class AetherPianoNumberEntity(NumberEntity):
    """Number entity bound to an Aether Piano continuous musical or volume parameter."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: AetherPianoNumberDescription

    def __init__(
        self,
        coordinator: AetherPianoCoordinator,
        entry: ConfigEntry,
        description: AetherPianoNumberDescription,
    ) -> None:
        self._coordinator = coordinator
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=STATION_TITLE,
            manufacturer="Neural Tinker",
            model="Procedural Classical Solo Piano Engine",
            sw_version=VERSION,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> float | None:
        val = self._coordinator.piano_settings.get(self.entity_description.param_key)
        if val is None:
            return None
        return float(int(round(float(val)))) if self.entity_description.is_int else float(val)

    async def async_set_native_value(self, value: float) -> None:
        coerced: int | float = (
            int(round(value)) if self.entity_description.is_int else float(value)
        )
        await self._coordinator.async_update_piano_settings(
            {self.entity_description.param_key: coerced},
            apply_volume_now=(self.entity_description.param_key == CONF_VOLUME_LEVEL),
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self._coordinator.async_subscribe(self._handle_update)
        )

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()
