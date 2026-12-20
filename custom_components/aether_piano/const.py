"""Constants, musical enums, safety bounds, and service UI schemas for Aether Piano."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Final

DOMAIN: Final = "aether_piano"
VERSION: Final = "1.0.1"
CARD_SLUG: Final = "aether-piano"
STATION_TITLE: Final = "Aether Piano"

STORAGE_VERSION: Final = 1
STORAGE_KEY: Final = "aether_piano"
MAX_CARD_SETTINGS_ENTRIES: Final = 128
MAX_PRESETS: Final = 64
MAX_PRESET_NAME_LENGTH: Final = 48
DEFAULT_PRESET_ID: Final = "default"
DEFAULT_PRESET_NAME: Final = "Default"

STATIC_URL_BASE: Final = "/aether_piano_static"
FRONTEND_SCRIPT_URL: Final = f"{STATIC_URL_BASE}/{CARD_SLUG}.js?v={VERSION}"

STREAM_URL_PATTERN: Final = "/api/aether_piano/stream/{subscriber_id}/{token}.wav"
STREAM_SIGN_EXPIRATION_SECONDS: Final = 86400

PREVIEW_URL_PATTERN: Final = "/api/aether_piano/preview/{preview_id}.wav"
PREVIEW_DURATION_SECONDS: Final = 14.0
PREVIEW_SIGN_EXPIRATION_SECONDS: Final = 120
MAX_PREVIEW_CACHE_ENTRIES: Final = 3

# Audio Synthesis & Rolling Phrase Ring-Buffer Constants (24 kHz 16-bit mono PCM)
SAMPLE_RATE: Final = 24000
CHANNELS: Final = 1
BITS_PER_SAMPLE: Final = 16
BYTES_PER_SAMPLE: Final = 2

MIN_PHRASE_SECONDS: Final = 30.0
MAX_PHRASE_SECONDS: Final = 60.0
DEFAULT_PHRASE_SECONDS: Final = 40.0
PHRASE_CROSSFADE_SECONDS: Final = 0.20

RING_BUFFER_TARGET_SECONDS: Final = 45.0
RING_BUFFER_CAPACITY_SECONDS: Final = 96.0
INITIAL_PRIME_SECONDS: Final = 8.0

HTTP_INITIAL_BURST_SECONDS: Final = 3.5
HTTP_CHUNK_SECONDS: Final = 0.25

# Musical & Dynamic Parameter Bounds
MIN_VOLUME_LEVEL: Final = 0.0
MAX_VOLUME_LEVEL: Final = 100.0
DEFAULT_VOLUME_LEVEL: Final = 45.0

MIN_TEMPO_BPM: Final = 44
MAX_TEMPO_BPM: Final = 108
DEFAULT_TEMPO_BPM: Final = 68

MIN_SUSTAIN_RESONANCE: Final = 0.0
MAX_SUSTAIN_RESONANCE: Final = 100.0
DEFAULT_SUSTAIN_RESONANCE: Final = 55.0

MIN_BRIGHTNESS: Final = 0.0
MAX_BRIGHTNESS: Final = 100.0
DEFAULT_BRIGHTNESS: Final = 58.0

MIN_FADE_IN_SECONDS: Final = 1
MAX_FADE_IN_SECONDS: Final = 12
DEFAULT_FADE_IN_SECONDS: Final = 3

MIN_STOP_FADE_SECONDS: Final = 0.0
MAX_STOP_FADE_SECONDS: Final = 20.0
DEFAULT_STOP_FADE_SECONDS: Final = 2.0

MIN_FADE_OUT_MINUTES: Final = 1
MAX_FADE_OUT_MINUTES: Final = 45
DEFAULT_FADE_OUT_MINUTES: Final = 5

MIN_DURATION_MINUTES: Final = 0
MAX_DURATION_MINUTES: Final = 720

MIN_WATCHDOG_RETRIES: Final = 0
MAX_WATCHDOG_RETRIES: Final = 10
DEFAULT_WATCHDOG_MAX_RETRIES: Final = 4

MIN_MAX_SUBSCRIBERS: Final = 1
MAX_MAX_SUBSCRIBERS: Final = 12
DEFAULT_MAX_SUBSCRIBERS: Final = 6

# Silent Cast Reconnect & Startup Verification Timing
CAST_CHIME_SILENCE_SECONDS: Final = 2.0
RECONNECT_VOLUME_RAMP_SECONDS: Final = 5.0
RECONNECT_VOLUME_RAMP_STEPS: Final = 5
STARTUP_STREAM_CONNECT_TIMEOUT_SECONDS: Final = 20.0
ABNORMAL_HTTP_DROP_GRACE_SECONDS: Final = 1.5


class PlaybackStatus(StrEnum):
    """Playback lifecycle states for Aether Piano."""

    STOPPED = "stopped"
    BUFFERING = "buffering"
    PLAYING = "playing"


class DynamicMode(StrEnum):
    """Dynamic processing modes."""

    DAYTIME = "daytime"
    NIGHTTIME = "nighttime"


class PianoCharacter(StrEnum):
    """Procedural solo classical piano stylistic characters."""

    NOCTURNE = "nocturne"
    PRELUDE = "prelude"
    REVERIE = "reverie"


class WatchdogMode(StrEnum):
    """Speaker stream recovery policies."""

    STRICT = "strict"
    AGGRESSIVE = "aggressive"


class SubscriberState(StrEnum):
    """Per-speaker subscriber states."""

    STARTING = "starting"
    PLAYING = "playing"
    BUFFERING = "buffering"
    RECOVERING = "recovering"
    FADING_OUT = "fading_out"


PLAYBACK_STATUS_OPTIONS: Final[list[str]] = [item.value for item in PlaybackStatus]
DYNAMIC_MODE_OPTIONS: Final[list[str]] = [item.value for item in DynamicMode]
CHARACTER_OPTIONS: Final[list[str]] = [item.value for item in PianoCharacter]
WATCHDOG_MODE_OPTIONS: Final[list[str]] = [item.value for item in WatchdogMode]

DEFAULT_DYNAMIC_MODE: Final = DynamicMode.DAYTIME.value
DEFAULT_NIGHT_HIGH_SHELF: Final = True
DEFAULT_CHARACTER: Final = PianoCharacter.NOCTURNE.value
DEFAULT_CHARACTERS: Final[list[str]] = [PianoCharacter.NOCTURNE.value]
DEFAULT_CHARACTER_WEIGHTS: Final[dict[str, float]] = {
    PianoCharacter.NOCTURNE.value: 60.0,
    PianoCharacter.PRELUDE.value: 25.0,
    PianoCharacter.REVERIE.value: 15.0,
}
DEFAULT_WATCHDOG_MODE: Final = WatchdogMode.STRICT.value

# Config Entry & Station Parameter Keys
CONF_INTERNAL_URL_OVERRIDE: Final = "internal_url_override"
CONF_TARGET_SPEAKERS: Final = "target_speakers"
CONF_VOLUME_LEVEL: Final = "volume_level"
CONF_DYNAMIC_MODE: Final = "dynamic_mode"
CONF_NIGHT_HIGH_SHELF: Final = "night_high_shelf"
CONF_CHARACTER: Final = "character"
CONF_CHARACTERS: Final = "characters"
CONF_CHARACTER_WEIGHTS: Final = "character_weights"
CONF_TEMPO_BPM: Final = "tempo_bpm"
CONF_SUSTAIN_RESONANCE: Final = "sustain_resonance"
CONF_BRIGHTNESS: Final = "brightness"
CONF_PHRASE_SECONDS: Final = "phrase_seconds"
CONF_FADE_IN_SECONDS: Final = "fade_in_seconds"
CONF_DEFAULT_FADE_OUT_MINUTES: Final = "default_fade_out_minutes"
CONF_WATCHDOG_MODE: Final = "watchdog_mode"
CONF_WATCHDOG_MAX_RETRIES: Final = "watchdog_max_retries"
CONF_MAX_SUBSCRIBERS: Final = "max_subscribers"

DEFAULT_GLOBAL_SETTINGS: Final[dict[str, Any]] = {
    "admin_lock": True,
    "admin_control_only": False,
}

PRESET_PIANO_KEYS: Final[tuple[str, ...]] = (
    CONF_CHARACTER,
    CONF_CHARACTERS,
    CONF_CHARACTER_WEIGHTS,
    CONF_TEMPO_BPM,
    CONF_SUSTAIN_RESONANCE,
    CONF_BRIGHTNESS,
    CONF_DYNAMIC_MODE,
    CONF_NIGHT_HIGH_SHELF,
    CONF_PHRASE_SECONDS,
)

DEFAULT_PRESET_SETTINGS: Final[dict[str, Any]] = {
    CONF_CHARACTER: DEFAULT_CHARACTER,
    CONF_CHARACTERS: list(DEFAULT_CHARACTERS),
    CONF_CHARACTER_WEIGHTS: dict(DEFAULT_CHARACTER_WEIGHTS),
    CONF_TEMPO_BPM: DEFAULT_TEMPO_BPM,
    CONF_SUSTAIN_RESONANCE: DEFAULT_SUSTAIN_RESONANCE,
    CONF_BRIGHTNESS: DEFAULT_BRIGHTNESS,
    CONF_DYNAMIC_MODE: DEFAULT_DYNAMIC_MODE,
    CONF_NIGHT_HIGH_SHELF: DEFAULT_NIGHT_HIGH_SHELF,
    CONF_PHRASE_SECONDS: DEFAULT_PHRASE_SECONDS,
}

DEFAULT_PRESET_ENTRY: Final[dict[str, Any]] = {
    "id": DEFAULT_PRESET_ID,
    "name": DEFAULT_PRESET_NAME,
    "builtin": True,
    "updated_at": 0,
    "settings": dict(DEFAULT_PRESET_SETTINGS),
}

DEFAULT_PIANO_SETTINGS: Final[dict[str, Any]] = {
    CONF_TARGET_SPEAKERS: [],
    CONF_VOLUME_LEVEL: DEFAULT_VOLUME_LEVEL,
    CONF_DYNAMIC_MODE: DEFAULT_DYNAMIC_MODE,
    CONF_NIGHT_HIGH_SHELF: DEFAULT_NIGHT_HIGH_SHELF,
    CONF_CHARACTER: DEFAULT_CHARACTER,
    CONF_CHARACTERS: list(DEFAULT_CHARACTERS),
    CONF_CHARACTER_WEIGHTS: dict(DEFAULT_CHARACTER_WEIGHTS),
    CONF_TEMPO_BPM: DEFAULT_TEMPO_BPM,
    CONF_SUSTAIN_RESONANCE: DEFAULT_SUSTAIN_RESONANCE,
    CONF_BRIGHTNESS: DEFAULT_BRIGHTNESS,
    CONF_PHRASE_SECONDS: DEFAULT_PHRASE_SECONDS,
    CONF_FADE_IN_SECONDS: DEFAULT_FADE_IN_SECONDS,
    CONF_DEFAULT_FADE_OUT_MINUTES: DEFAULT_FADE_OUT_MINUTES,
    CONF_WATCHDOG_MODE: DEFAULT_WATCHDOG_MODE,
    CONF_WATCHDOG_MAX_RETRIES: DEFAULT_WATCHDOG_MAX_RETRIES,
    CONF_MAX_SUBSCRIBERS: DEFAULT_MAX_SUBSCRIBERS,
}

# Service Names & Attributes
SERVICE_START: Final = "start"
SERVICE_RANDOM: Final = "random"
SERVICE_STOP: Final = "stop"
SERVICE_SET_DYNAMICS: Final = "set_dynamics"

ATTR_PRESET: Final = "preset"
ATTR_DYNAMIC_MODE: Final = "dynamic_mode"
ATTR_NIGHT_HIGH_SHELF: Final = "night_high_shelf"
ATTR_CHARACTER: Final = "character"
ATTR_TEMPO_BPM: Final = "tempo_bpm"
ATTR_VOLUME_LEVEL: Final = "volume_level"
ATTR_DURATION_MINUTES: Final = "duration_minutes"
ATTR_FADE_IN_SECONDS: Final = "fade_in_seconds"
ATTR_FADE_OUT_SECONDS: Final = "fade_out_seconds"
ATTR_WATCHDOG_MODE: Final = "watchdog_mode"

# Literal UI Service Schemas for `async_set_service_schema` (auto-extracted into services.yaml on `/ha publish`)
START_UI_DESCRIPTION: Final[dict[str, Any]] = {
    "name": "Start classical piano recital",
    "description": "Apply a saved Aether Piano preset and start local LAN LIVE WAV streaming on the target speaker(s).",
    "target": {
        "entity": [
            {
                "domain": ["media_player"],
            }
        ]
    },
    "fields": {
        "preset": {
            "name": "Preset",
            "description": "Saved recital preset to play (defaults to Default when omitted).",
            "required": False,
            "default": "Default",
            "example": "Default",
            "selector": {
                "select": {
                    "options": ["Default"],
                    "custom_value": True,
                }
            },
        },
        "duration_minutes": {
            "name": "Auto-stop timer",
            "description": "Minutes until automatic fade-out begins (0 for forever until stopped, or 15 to 720 minutes).",
            "required": False,
            "default": 0,
            "example": 0,
            "selector": {
                "number": {
                    "min": 0,
                    "max": 720,
                    "step": 5,
                    "unit_of_measurement": "min",
                    "mode": "box",
                }
            },
        },
    },
}


def build_start_ui_description(
    preset_names: list[str] | None = None,
) -> dict[str, Any]:
    """Return a fresh `START_UI_DESCRIPTION` populated with all currently saved preset names."""
    options: list[str] = []
    for raw in preset_names or [DEFAULT_PRESET_NAME]:
        clean = str(raw or "").strip()
        if clean and clean not in options:
            options.append(clean)
    if DEFAULT_PRESET_NAME not in options:
        options.insert(0, DEFAULT_PRESET_NAME)
    return {
        "name": START_UI_DESCRIPTION["name"],
        "description": START_UI_DESCRIPTION["description"],
        "target": START_UI_DESCRIPTION["target"],
        "fields": {
            "preset": {
                "name": "Preset",
                "description": "Saved recital preset to play (defaults to Default when omitted).",
                "required": False,
                "default": DEFAULT_PRESET_NAME,
                "example": DEFAULT_PRESET_NAME,
                "selector": {
                    "select": {
                        "options": options,
                        "custom_value": True,
                    }
                },
            },
            "duration_minutes": START_UI_DESCRIPTION["fields"]["duration_minutes"],
        },
    }

STOP_UI_DESCRIPTION: Final[dict[str, Any]] = {
    "name": "Stop classical piano stream",
    "description": (
        "Smoothly fade out and stop Aether Piano playback on target or all active "
        "speakers and return the synthesis engine to 0% CPU dormancy."
    ),
    "target": {
        "entity": {
            "domain": "media_player",
        }
    },
    "fields": {
        ATTR_FADE_OUT_SECONDS: {
            "name": "Fade-out duration",
            "description": "Smooth cosine fade-out duration in seconds (0 to 20).",
            "required": False,
            "default": DEFAULT_STOP_FADE_SECONDS,
            "example": 2.0,
            "selector": {
                "number": {
                    "min": MIN_STOP_FADE_SECONDS,
                    "max": MAX_STOP_FADE_SECONDS,
                    "step": 0.5,
                    "unit_of_measurement": "s",
                    "mode": "slider",
                }
            },
        },
    },
}

SET_DYNAMICS_UI_DESCRIPTION: Final[dict[str, Any]] = {
    "name": "Set dynamic mode",
    "description": (
        "Switch live between Daytime natural piano dynamics and Nighttime peak clamping "
        "(with optional slow high-shelf roll-off) without interrupting active streams."
    ),
    "fields": {
        ATTR_DYNAMIC_MODE: {
            "name": "Dynamic mode",
            "description": "Daytime natural phrase swells or Nighttime peak clamping.",
            "required": True,
            "example": "nighttime",
            "selector": {
                "select": {
                    "options": DYNAMIC_MODE_OPTIONS,
                }
            },
        },
        ATTR_NIGHT_HIGH_SHELF: {
            "name": "Nighttime high-shelf roll-off",
            "description": "Enable gentle high-frequency warmth roll-off while Nighttime mode is active.",
            "required": False,
            "example": True,
            "selector": {
                "boolean": {},
            },
        },
    },
}

RANDOM_UI_DESCRIPTION: Final[dict[str, Any]] = {
    "name": "Play one-time random recital",
    "description": (
        "Start a one-time randomized solo classical piano recital across personas, "
        "phrasing tempo, salon resonance, and hammer voicing that automatically "
        "reverts to saved settings when stopped."
    ),
    "target": {
        "entity": {
            "domain": "media_player",
        }
    },
    "fields": {
        ATTR_DYNAMIC_MODE: {
            "name": "Dynamic mode",
            "description": "Optional Daytime or Nighttime dynamic mode override for this random session.",
            "required": False,
            "example": "daytime",
            "selector": {
                "select": {
                    "options": DYNAMIC_MODE_OPTIONS,
                }
            },
        },
        ATTR_VOLUME_LEVEL: {
            "name": "Speaker volume (%)",
            "description": "Optional speaker volume percentage (0 to 100) applied on start.",
            "required": False,
            "example": 45,
            "selector": {
                "number": {
                    "min": MIN_VOLUME_LEVEL,
                    "max": MAX_VOLUME_LEVEL,
                    "step": 1,
                    "unit_of_measurement": "%",
                    "mode": "slider",
                }
            },
        },
        ATTR_DURATION_MINUTES: {
            "name": "Auto-stop timer",
            "description": "Minutes until automatic fade-out begins (0 for continuous playback, or 15 to 720).",
            "required": False,
            "example": 60,
            "selector": {
                "number": {
                    "min": 0,
                    "max": MAX_DURATION_MINUTES,
                    "step": 15,
                    "unit_of_measurement": "min",
                    "mode": "box",
                }
            },
        },
        ATTR_FADE_IN_SECONDS: {
            "name": "Fade-in duration",
            "description": "Cosine S-curve PCM fade-in duration in seconds (1 to 12).",
            "required": False,
            "example": DEFAULT_FADE_IN_SECONDS,
            "selector": {
                "number": {
                    "min": MIN_FADE_IN_SECONDS,
                    "max": MAX_FADE_IN_SECONDS,
                    "step": 1,
                    "unit_of_measurement": "s",
                    "mode": "slider",
                }
            },
        },
        ATTR_WATCHDOG_MODE: {
            "name": "Watchdog mode",
            "description": "Strict (voice-stop friendly) or Aggressive (always recover until stopped).",
            "required": False,
            "example": DEFAULT_WATCHDOG_MODE,
            "selector": {
                "select": {
                    "options": WATCHDOG_MODE_OPTIONS,
                }
            },
        },
    },
}
