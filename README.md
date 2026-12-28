# Aether Piano

[![HACS Custom](https://img.shields.io/badge/HACS-Pending%20Approval%20(Custom%20Repo)-f59e0b.svg?style=flat-square)](https://www.hacs.xyz/)
[![Live Sandbox](https://img.shields.io/badge/Live%20Sandbox-GitHub%20Pages-0ea5e9.svg?style=flat-square)](https://neural-tinker.github.io/aether-piano/)
[![Zero Helpers](https://img.shields.io/badge/Home%20Assistant-Zero%20Helpers-18BCF2.svg?style=flat-square)](https://www.home-assistant.io/)
[![Version](https://img.shields.io/badge/version-v1.0.2-10b981.svg?style=flat-square)](./CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg?style=flat-square)](./LICENSE)

Procedural solo classical piano console with pure-NumPy string synthesis, multi-persona cadential hand-offs, Daytime/Nighttime dynamics, and LAN speaker streaming.

![Aether Piano Preview](https://raw.githubusercontent.com/neural-tinker/aether-piano/main/dist/aether-piano-story.gif)

> **Try It Live in Your Browser (No Install Required):** Open the [**Interactive GitHub Pages Sandbox**](https://neural-tinker.github.io/aether-piano/) to test **Aether Piano**, Admin vs. Non-Admin household user roles, simulated backend interactions, and Light/Dark themes right in your browser.

---

## Installation

### Option 1: Manual Installation

1. Copy `custom_components/aether_piano/` from the [latest release](https://github.com/neural-tinker/aether-piano/releases/latest) into `<config>/custom_components/aether_piano/`.
2. **Restart Home Assistant**.
3. Complete the **Important — Add the Integration** step below.

### Option 2: HACS / Home Assistant Marketplace — Custom Repository *(Pending Default Catalog Approval)*

> **Note:** Built-in catalog search in HACS / Home Assistant Marketplace is currently **pending [`hacs/default`](https://github.com/hacs/default) review**. Until merged into the default catalog, add this repository as a Custom Repository:

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=neural-tinker&repository=aether-piano&category=integration)

1. Open **HACS** (or **Settings → Marketplace** on Home Assistant `2026.11+`).
2. Open **⋮ (top right) → Custom repositories**, paste `https://github.com/neural-tinker/aether-piano`, select category **Integration**, and click **Add**.
3. Select **Aether Piano**, click **Download**, and **restart Home Assistant**.
4. Complete the **Important — Add the Integration** step below.

#### <span style="color: #dc2626;">🔴 Important — Required Final Step: Add the Integration!</span>

![Important](https://img.shields.io/badge/IMPORTANT-You%20MUST%20Add%20the%20Integration%20After%20Restarting-dc2626?style=flat-square)

> [!CAUTION]
> **Downloading via HACS or copying files into `custom_components/` only places the files on disk—the custom card will NOT appear until you add the integration!**
> After restarting Home Assistant, go to **Settings → Devices & Services → + Add Integration**, search for **Aether Piano**, and click **Submit** (or click the button below). Adding the integration starts the backend and automatically registers `/aether_piano_static/aether-piano.js?v=1.0.2` in Lovelace Dashboard Resources.

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=aether_piano)

---

## Configuration

Add **Aether Piano** from the Home Assistant **Add Card** picker, tune display settings visually in **Edit Mode** or the in-card **Settings Gear** drawer, or configure it in YAML.

### Minimal YAML

```yaml
type: custom:aether-piano
```

### Full YAML Configuration

```yaml
type: custom:aether-piano
# card_id: aether_piano_abc1234  # Optional; auto-generated per card instance when omitted
admin_lock: true
admin_control_only: false
title: Aether Piano
show_header: true
haptics: true
allow_character_handoffs: true
default_speaker: ""
show_visualizer: true
show_diagnostics: true
height_mode: auto
card_height: 680
```

### YAML Options

| Key | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `card_id` | `string` | Auto-generated | Unique card instance ID used for per-card UI settings (`localStorage` / `frontend/set_user_data`). |
| `admin_lock` | `boolean` | `true` | Visible only to Home Assistant Admins at the top of the Settings Drawer; when checked, hides card settings and the Settings Gear from non-admin users. |
| `admin_control_only` | `boolean` | `false` | Card-scoped Admin lock (synced from card YAML or the Settings Drawer to `.storage/aether_piano` `global_settings`) restricting View-Mode card playback, speaker, preset, headphone preview, and musical controls (`aether_piano/mutate`) strictly to Home Assistant Admins while leaving `aether_piano.*` services and Home Assistant entities open so household scripts and automations work without `Unauthorized` errors. |
| `title` | `string` | `"Aether Piano"` | Header title displayed on the card. |
| `show_header` | `boolean` | `true` | Show or hide the card header bar and live playback status pill. |
| `haptics` | `boolean` | `true` | Enable native Home Assistant Companion App haptic feedback (`window` `haptic` events). |
| `allow_character_handoffs` | `boolean` | `true` | Allow selecting 2–3 classical personas simultaneously in Section 1 for weighted Smart Cadential Hand-Offs across phrase boundaries (when `false`, locks Section 1 to single-persona switching). |
| `default_speaker` | `string` | `""` | Optional default `media_player.*` entity ID pre-selected in the card's native `<ha-selector>` target speaker picker. |
| `show_visualizer` | `boolean` | `true` | Show or hide the 4-chip legend bar and `68px` 4-trace Recital Horizon `<canvas>` visualizer. |
| `show_diagnostics` | `boolean` | `true` | Show or hide the bottom `24kHz PCM` synthesis speed, rolling phrase buffer, and watchdog reconnects strip. |
| `height_mode` | `string` | `"auto"` | `"auto"` (fits controls naturally; full-screen on Panel & Cast), `"fullscreen"`, or `"fixed"`. |
| `card_height` | `number` | `680` | Fixed card height in pixels (`420`–`980`, step `20`) when `height_mode` is `"fixed"`. |

---

## Services

| Service | Description | Fields |
| :--- | :--- | :--- |
| `aether_piano.start` | Apply a saved Aether Piano preset and start local LAN LIVE WAV streaming on the target speaker(s). | `preset`, `duration_minutes` |
| `aether_piano.random` | Start a one-time randomized solo classical piano recital across personas, phrasing tempo, salon resonance, and hammer voicing that automatically reverts to saved settings when stopped. | `dynamic_mode`, `volume_level`, `duration_minutes`, `fade_in_seconds`, `watchdog_mode` |
| `aether_piano.stop` | Smoothly fade out and stop Aether Piano playback on target or all active speakers and return the synthesis engine to 0% CPU dormancy. | `fade_out_seconds` |
| `aether_piano.set_dynamics` | Switch live between Daytime natural piano dynamics and Nighttime peak clamping (with optional slow high-shelf roll-off) without interrupting active streams. | `dynamic_mode`, `night_high_shelf` |

```yaml
action: aether_piano.start
data:
  preset: Default
  duration_minutes: 0
```

---

## Troubleshooting

1. **Can't see `Aether Piano` in the "Add Card" picker (or seeing `"Custom element doesn't exist: aether-piano"` )?**
   - **You likely forgot to add the integration after restarting!** Installing via HACS or copying `<config>/custom_components/aether_piano/` does **not** activate the card by itself. Go to **Settings → Devices & Services → + Add Integration**, search for **Aether Piano**, and click **Submit**. *(Do not manually add `/local/...` dashboard resources—activating the integration serves and registers `/aether_piano_static/aether-piano.js` automatically.)*

2. **`Aether Piano` doesn't appear when searching in `Settings → Devices & Services → + Add Integration`?**
   - **Did you do a full Home Assistant restart?** Go to **Developer Tools → YAML → Restart → Restart Home Assistant** (a *Quick Reload* will not discover new `custom_components/`).
   - **Refresh your browser's cached integration list:** Hard-refresh the **Devices & Services** page (`Ctrl+Shift+R` on Windows/Linux or `Cmd+Shift+R` on macOS).
   - **Check manual folder path & naming:** Confirm `manifest.json` sits directly at `<config>/custom_components/aether_piano/manifest.json` (using underscores `aether_piano`, not nested inside an extra subfolder).

3. **Home Assistant Companion App (iOS / Android) or wall tablet still shows `"Custom element doesn't exist"` or an older version after installing/updating?**
   - Mobile WebViews aggressively cache frontend JS modules. In the Companion App, open **Settings → Companion App → Troubleshooting → Reset Frontend Cache** (or force-close and reopen the app). On desktop browsers, press `Ctrl+Shift+R` / `Cmd+Shift+R`.

4. **Using YAML-mode Lovelace dashboards (`lovelace: mode: yaml`)?**
   - First confirm **Aether Piano** is added under **Settings → Devices & Services**. The integration calls `add_extra_js_url` automatically for YAML mode, but if your setup requires explicit `resources:` entries in `configuration.yaml`, add:
     ```yaml
     url: /aether_piano_static/aether-piano.js
     type: module
     ```

5. **Removed the files in HACS or `custom_components/` first, and now see a `404` console error for `/aether_piano_static/aether-piano.js`?**
   - Deleting the integration entry in **Settings → Devices & Services → Aether Piano → ⋮ → Delete** *before* uninstalling the files automatically removes the Lovelace resource. If you already deleted the files first, open **Settings → Dashboards → ⋮ (top right) → Resources** and delete the leftover `/aether_piano_static/aether-piano.js` entry.

---

## Uninstalling

1. Remove any `custom:aether-piano` cards from your dashboards.
2. Go to **Settings → Devices & Services → Aether Piano → ⋮ → Delete** (automatically cleans up the Lovelace Dashboard Resource, `<config>/.storage/aether_piano`, and `<config>/.storage/aether_piano_media/`).
3. Remove **Aether Piano** in HACS / Marketplace (or delete `<config>/custom_components/aether_piano/`) and restart Home Assistant.

---

## License

Released under the [MIT License](./LICENSE).
