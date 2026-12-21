# Changelog

All notable changes to **Aether Piano** (`aether-piano` / `custom_components/aether_piano/`) are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.1] - 2026-12-21

- **Savable 4-Section Recital Presets:** Added the interactive Recital Preset toolbar (`Default` read-only preset + Save/Overwrite, Save New, Rename, and Delete actions persisted in `.storage/aether_piano`), Top-Layer `MODAL-*` Save/Rename Preset dialog, and live-updating `select.aether_piano_preset` entity.
- **Streamlined `aether_piano.start` Automation Service & Live Preset Picker Refresh:** Replaced `aether_piano.play` with `aether_piano.start` (`target` speakers/areas/devices, dynamic `preset` selector, optional `duration_minutes`) and wired `EVENT_SERVICE_REGISTERED` + frontend `hass.connection._srv.refresh()` so Script & Automation preset dropdowns update immediately after creating, renaming, or deleting presets without a browser refresh or Companion App restart.
- **Interactive Sandbox & Showcase Refresh:** Upgraded the offline GitHub Pages live demo (`docs/`) with full Recital Preset CRUD and `aether_piano.start` support, and refreshed the feature showcase GIF (`dist/aether-piano-story.gif`).

## [1.0.0] - 2026-12-19

- Initial public HACS & Home Assistant Marketplace release (`v1.0.0`) of **Aether Piano** (`aether_piano` / `custom:aether-piano`).
- **Pure-NumPy Coupled-String Classical Piano Engine:** Local `24,000 Hz` 16-bit mono solo piano synthesis with stiffness inharmonicity, trichord unison beating, velocity-dependent felt-hammer voicing, salon room resonance, and `0%` CPU / `0 MB` RAM dormancy when stopped—with zero external binaries, add-ons, SoundFonts, audio loops, or noise fallbacks.
- **Multi-Persona Smart Cadential Hand-Offs:** Combine `nocturne`, `prelude`, and `reverie` with per-persona Recital Share `%` sliders (`0–100%`) for authentic `ii/IV -> V7 -> I` cadential transitions across a `200 ms` damper-pedal crossfade.
- **Daytime Natural Dynamics & Opt-In Nighttime Clamping:** Expressive phrase swells by default with live-toggleable Nighttime peak clamping and slow `2.3 kHz` high-shelf warmth roll-off (`aether_piano.set_dynamics`).
- **Multi-Room LAN WAV Broadcaster & Interactive Card:** Exposes 16 HA entities, 4 services (`play`, `random`, `stop`, `set_dynamics`), automatic `/aether_piano_static/aether-piano.js` Lovelace registration, 4-trace Recital Horizon + 2-octave grand piano keybed `<canvas>`, browser headphone preview, Top-Layer `<dialog>` modals (`MODAL-*`), native `<ha-selector>` speaker pickers, top-of-drawer Admin Lock (`admin_lock: true`), Companion App haptics, and an offline interactive GitHub Pages live demo (`docs/`).
