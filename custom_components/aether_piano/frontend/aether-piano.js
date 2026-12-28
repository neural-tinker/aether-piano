/*!
 * Aether Piano (aether-piano)
 * @version 1.0.2
 * @author neural-tinker
 * @license MIT
 * Copyright (c) 2026 neural-tinker
 * Bundled Lovelace card module for Home Assistant custom integration (HACS & HA Marketplace).
 */

const CARD_VERSION = "1.0.2";
const CARD_TAG = "aether-piano";
const EDITOR_TAG = `${CARD_TAG}-editor`;
const CARD_PREFIX = CARD_TAG.replace(/-/g, "_");
const INTEGRATION_DOMAIN = "aether_piano";
const CARD_TITLE = "Aether Piano";
const CARD_DESCRIPTION =
  "Procedural solo classical piano console with pure-NumPy string synthesis, multi-persona cadential hand-offs, Daytime/Nighttime dynamics, and LAN speaker streaming.";

const SAVE_DEBOUNCE_MS = 400;
const MIXER_DEBOUNCE_MS = 180;
const HAPTIC_SELECTION_THROTTLE_MS = 50;
const HAPTIC_CONFIRM_WINDOW_MS = 8000;

const HAPTIC_TYPES = Object.freeze(
  new Set(["light", "medium", "heavy", "selection", "success", "warning", "failure"])
);

// 40 ms silent mono PCM WAV data-URI to unlock iOS/Android WebView audio synchronously on tap
const SILENT_UNLOCK_WAV_URI =
  "data:audio/wav;base64,UklGRkQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YSAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";

// Populated automatically by `audit_and_bundle_hacs.py` during `/ha publish`
const INLINE_ASSETS = Object.freeze({});

/* -------------------------------------------------------------------------- */
/* Locked `DEFAULT_CONFIG` & Editor Schema (`10-ha-cards.md` Rule 1 & 2)      */
/* -------------------------------------------------------------------------- */

const DEFAULT_CONFIG = Object.freeze({
  type: `custom:${CARD_TAG}`,
  card_id: null,
  admin_lock: true,
  admin_control_only: false,
  title: CARD_TITLE,
  show_header: true,
  haptics: true,
  allow_character_handoffs: true,
  default_speaker: "",
  show_visualizer: true,
  show_diagnostics: true,
  height_mode: "auto",
  card_height: 680,
});

const HEIGHT_MODE_OPTIONS = Object.freeze([
  Object.freeze({ value: "auto", label: "Auto (Panel/Cast Full, Card Auto)" }),
  Object.freeze({ value: "fullscreen", label: "Always Full Viewport Height" }),
  Object.freeze({ value: "fixed", label: "Fixed Card Height" }),
]);

const DURATION_OPTIONS = Object.freeze([
  Object.freeze({ value: "0", label: "Continuous" }),
  Object.freeze({ value: "30", label: "30m" }),
  Object.freeze({ value: "60", label: "1h" }),
  Object.freeze({ value: "120", label: "2h" }),
  Object.freeze({ value: "240", label: "4h" }),
  Object.freeze({ value: "480", label: "8h" }),
]);

const MEDIA_PLAYER_ENTITY_SELECTOR = Object.freeze({
  entity: Object.freeze({
    domain: "media_player",
  }),
});

const EDITOR_SCHEMA = Object.freeze([
  {
    key: "admin_lock",
    label: "Admin Lock (Hide Card Settings from Non-Admins)",
    type: "boolean",
    adminOnly: true,
    isAdminLock: true,
  },
  {
    key: "admin_control_only",
    label: "Restrict Playback & Recital Controls to HA Admins",
    type: "boolean",
    adminOnly: true,
  },
  { key: "title", label: "Station Title", type: "text", placeholder: CARD_TITLE },
  { key: "show_header", label: "Show Station Header", type: "boolean" },
  { key: "haptics", label: "Haptic Feedback", type: "boolean" },
  {
    key: "allow_character_handoffs",
    label: "Allow Multi-Persona Smart Cadential Hand-Offs",
    type: "boolean",
  },
  {
    key: "default_speaker",
    label: "Default Target Speaker",
    type: "entity",
    domain: "media_player",
    placeholder: "None (auto-select speaker)",
  },
  {
    key: "show_visualizer",
    label: "Show 4-Trace Recital Horizon Visualizer",
    type: "boolean",
  },
  { key: "show_diagnostics", label: "Show Buffer & Synth Diagnostics Strip", type: "boolean" },
  {
    key: "height_mode",
    label: "Card Height Mode",
    type: "select",
    options: HEIGHT_MODE_OPTIONS,
  },
  {
    key: "card_height",
    label: "Base / Fixed Card Height",
    type: "range",
    min: 420,
    max: 980,
    step: 20,
    unit: "px",
  },
]);

const USER_SCOPED_KEYS = Object.freeze(
  new Set(EDITOR_SCHEMA.filter((f) => f.scope === "user").map((f) => f.key))
);

/* -------------------------------------------------------------------------- */
/* Musical Personas, Presets & Default Backend State                          */
/* -------------------------------------------------------------------------- */

const CHARACTER_CHOICES = Object.freeze([
  Object.freeze({
    value: "nocturne",
    label: "Nocturne",
    icon: "mdi:music-clef-treble",
    meter: "6/8 Cantabile",
  }),
  Object.freeze({
    value: "prelude",
    label: "Prelude",
    icon: "mdi:playlist-music-outline",
    meter: "4/4 Arpeggio",
  }),
  Object.freeze({
    value: "reverie",
    label: "Reverie",
    icon: "mdi:star-four-points",
    meter: "4/4 Impressionist",
  }),
]);

const VALID_CHARACTERS = Object.freeze(new Set(CHARACTER_CHOICES.map((c) => c.value)));

const RESONANCE_PRESETS = Object.freeze([
  Object.freeze({
    id: "study",
    label: "Intimate Study",
    icon: "mdi:door-closed",
    value: 25,
    min: 0,
    max: 39,
  }),
  Object.freeze({
    id: "salon",
    label: "Salon Parlor",
    icon: "mdi:sofa-outline",
    value: 55,
    min: 40,
    max: 72,
  }),
  Object.freeze({
    id: "hall",
    label: "Concert Hall",
    icon: "mdi:bank-outline",
    value: 85,
    min: 73,
    max: 100,
  }),
]);

const VOICING_PRESETS = Object.freeze([
  Object.freeze({
    id: "una_corda",
    label: "Una Corda Felt",
    icon: "mdi:feather",
    value: 28,
    min: 0,
    max: 41,
  }),
  Object.freeze({
    id: "concert",
    label: "Concert Felt",
    icon: "mdi:piano",
    value: 58,
    min: 42,
    max: 74,
  }),
  Object.freeze({
    id: "bright",
    label: "Bright Grand",
    icon: "mdi:music-note-plus",
    value: 85,
    min: 75,
    max: 100,
  }),
]);

const DYNAMIC_PRESETS = Object.freeze([
  Object.freeze({
    id: "daytime",
    label: "Daytime Natural",
    icon: "mdi:white-balance-sunny",
    dynamic_mode: "daytime",
    night_high_shelf: true,
  }),
  Object.freeze({
    id: "night_clamp",
    label: "Night Clamped",
    icon: "mdi:weather-night",
    dynamic_mode: "nighttime",
    night_high_shelf: false,
  }),
  Object.freeze({
    id: "night_warm",
    label: "Night + Warm Shelf",
    icon: "mdi:tune-vertical",
    dynamic_mode: "nighttime",
    night_high_shelf: true,
  }),
]);

const DEFAULT_PRESET_ID = "default";
const DEFAULT_PRESET_NAME = "Default";

const PRESET_PIANO_KEYS = Object.freeze([
  "character",
  "characters",
  "character_weights",
  "tempo_bpm",
  "sustain_resonance",
  "brightness",
  "dynamic_mode",
  "night_high_shelf",
  "phrase_seconds",
]);

const DEFAULT_PRESET_SETTINGS = Object.freeze({
  character: "nocturne",
  characters: Object.freeze(["nocturne"]),
  character_weights: Object.freeze({ nocturne: 60, prelude: 25, reverie: 15 }),
  tempo_bpm: 68,
  sustain_resonance: 55,
  brightness: 58,
  dynamic_mode: "daytime",
  night_high_shelf: true,
  phrase_seconds: 40,
});

const DEFAULT_PRESET_ENTRY = Object.freeze({
  id: DEFAULT_PRESET_ID,
  name: DEFAULT_PRESET_NAME,
  builtin: true,
  updated_at: 0,
  settings: DEFAULT_PRESET_SETTINGS,
});

const DEFAULT_PIANO_STATE = Object.freeze({
  status: "stopped",
  is_broadcasting: false,
  is_buffering: false,
  random_mode_active: false,
  presets: [
    {
      id: DEFAULT_PRESET_ID,
      name: DEFAULT_PRESET_NAME,
      builtin: true,
      updated_at: 0,
      settings: {
        ...DEFAULT_PRESET_SETTINGS,
        characters: ["nocturne"],
        character_weights: { nocturne: 60, prelude: 25, reverie: 15 },
      },
    },
  ],
  active_preset_id: DEFAULT_PRESET_ID,
  active_preset_name: DEFAULT_PRESET_NAME,
  active_preset_modified: false,
  session_seed: 20261218,
  target_speakers: [],
  active_speakers: [],
  subscriber_count: 0,
  subscribers: [],
  volume_level: 45,
  dynamic_mode: "daytime",
  nighttime_enabled: false,
  night_high_shelf: true,
  character: "nocturne",
  characters: ["nocturne"],
  character_weights: { nocturne: 60, prelude: 25, reverie: 15 },
  active_character: "nocturne",
  handoffs_completed: 0,
  tempo_bpm: 68,
  sustain_resonance: 55,
  brightness: 58,
  phrase_seconds: 40,
  current_key: "Db Major",
  phrases_generated: 0,
  last_phrase_synth_ms: 0,
  buffer_seconds: 0,
  fade_in_seconds: 3,
  default_fade_out_minutes: 5,
  watchdog_mode: "strict",
  watchdog_max_retries: 4,
  max_subscribers: 6,
  watchdog_reconnects: 0,
  last_error: null,
});

/* -------------------------------------------------------------------------- */
/* Helpers: Cloning, Escaping, Asset URLs, View-Mode `<ha-selector>` Warming  */
/* -------------------------------------------------------------------------- */

function deepClone(obj) {
  if (obj === null || typeof obj !== "object") return obj;
  if (typeof structuredClone === "function") {
    try {
      return structuredClone(obj);
    } catch (_) {
      return JSON.parse(JSON.stringify(obj));
    }
  }
  return JSON.parse(JSON.stringify(obj));
}

function clampNum(val, low, high) {
  const n = Number(val);
  if (!Number.isFinite(n)) return low;
  return Math.min(high, Math.max(low, n));
}

function generateUniqueCardId() {
  return `${CARD_PREFIX}_${Math.random().toString(36).slice(2, 9)}`;
}

function getStorageKey(cardId) {
  return `${CARD_PREFIX}_${cardId || "default"}`;
}

function getLockStorageKey(cardId) {
  return `${CARD_PREFIX}_lock_${cardId || "default"}`;
}

function canonicalizeForSig(val) {
  if (val === null || typeof val !== "object") return val;
  if (Array.isArray(val)) return val.map(canonicalizeForSig);
  const sorted = {};
  for (const k of Object.keys(val).sort()) {
    if (k === "card_id") continue;
    sorted[k] = canonicalizeForSig(val[k]);
  }
  return sorted;
}

function computeConfigSignature(config) {
  try {
    return JSON.stringify(canonicalizeForSig(config || {}));
  } catch (_) {
    return "";
  }
}

function parseOverrideEnvelope(rawValue, expectedBaseSig) {
  if (!rawValue || typeof rawValue !== "object") return null;
  if (
    Object.prototype.hasOwnProperty.call(rawValue, "config") &&
    rawValue.config &&
    typeof rawValue.config === "object"
  ) {
    if (expectedBaseSig && rawValue.base_sig && rawValue.base_sig !== expectedBaseSig) {
      return null;
    }
    return {
      base_sig: rawValue.base_sig || expectedBaseSig || "",
      updated_at: Number(rawValue.updated_at) || 0,
      config: rawValue.config,
    };
  }
  return null;
}

function stripGlobalAdminKeys(cfg) {
  if (!cfg || typeof cfg !== "object") return {};
  const clone = deepClone(cfg);
  delete clone.admin_control_only;
  return clone;
}

function hashStringFNV1a(input) {
  let h = 0x811c9dc5;
  const str = String(input || "");
  for (let i = 0; i < str.length; i += 1) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return (h >>> 0).toString(36);
}

function isInsideHaEditCardDialog(startNode) {
  let cur = startNode;
  let depth = 0;
  while (cur && depth < 40) {
    const tag = cur.tagName ? cur.tagName.toLowerCase() : "";
    if (tag === "hui-dialog-edit-card" || tag === "hui-card-element-editor") {
      return true;
    }
    if (cur.parentElement) {
      cur = cur.parentElement;
    } else {
      const root = typeof cur.getRootNode === "function" ? cur.getRootNode() : null;
      cur = root && root.host ? root.host : null;
    }
    depth += 1;
  }
  return false;
}

function computeComposedSlotPath(startNode) {
  const segments = [];
  let cur = startNode;
  let depth = 0;
  while (cur && depth < 40) {
    const tag = cur.tagName ? cur.tagName.toLowerCase() : "node";
    const parent = cur.parentNode;
    let idx = 0;
    if (parent && parent.children) {
      for (let i = 0; i < parent.children.length; i += 1) {
        if (parent.children[i] === cur) {
          idx = i;
          break;
        }
      }
    }
    segments.push(`${tag}_${idx}`);
    if (cur.parentElement) {
      cur = cur.parentElement;
    } else {
      const root = typeof cur.getRootNode === "function" ? cur.getRootNode() : null;
      cur = root && root.host ? root.host : null;
    }
    depth += 1;
  }
  const route =
    typeof window !== "undefined" && window.location
      ? `${window.location.pathname || "/"}${window.location.hash || ""}`
      : "/";
  return `${route}|${segments.join("/")}`;
}

function sanitizeOverrideForCaller(overrideCfg, isAdmin, isLocked) {
  if (!overrideCfg || typeof overrideCfg !== "object") return {};
  if (isAdmin || !isLocked) {
    return stripGlobalAdminKeys(overrideCfg);
  }
  const filtered = {};
  for (const key of USER_SCOPED_KEYS) {
    if (Object.prototype.hasOwnProperty.call(overrideCfg, key)) {
      filtered[key] = deepClone(overrideCfg[key]);
    }
  }
  return filtered;
}

function readLocalConfigOverride(cardId, expectedBaseSig) {
  try {
    const raw = window.localStorage.getItem(getStorageKey(cardId));
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    const env = parseOverrideEnvelope(parsed, expectedBaseSig);
    if (!env) {
      window.localStorage.removeItem(getStorageKey(cardId));
      return null;
    }
    return env;
  } catch (_) {
    return null;
  }
}

function writeLocalConfigOverride(cardId, config, baseSig, updatedAt = Date.now()) {
  try {
    const sanitizedConfig = stripGlobalAdminKeys(config);
    const envelope = {
      base_sig: baseSig || computeConfigSignature(sanitizedConfig),
      updated_at: updatedAt,
      config: sanitizedConfig,
    };
    window.localStorage.setItem(getStorageKey(cardId), JSON.stringify(envelope));
  } catch (_) {
    // Ignore storage quota errors on kiosk browsers
  }
}

function readLocalAdminLock(cardId, expectedBaseSig) {
  try {
    const raw = window.localStorage.getItem(getLockStorageKey(cardId));
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return null;
    if (expectedBaseSig && parsed.base_sig && parsed.base_sig !== expectedBaseSig) {
      window.localStorage.removeItem(getLockStorageKey(cardId));
      return null;
    }
    return typeof parsed.admin_lock === "boolean" ? parsed.admin_lock : null;
  } catch (_) {
    return null;
  }
}

function writeLocalAdminLock(cardId, adminLock, baseSig) {
  try {
    window.localStorage.setItem(
      getLockStorageKey(cardId),
      JSON.stringify({
        base_sig: baseSig || "",
        updated_at: Date.now(),
        admin_lock: Boolean(adminLock),
      })
    );
  } catch (_) {
    // Ignore storage quota errors
  }
}

function clearUserConfigOverride(hass, cardId) {
  const key = getStorageKey(cardId);
  try {
    window.localStorage.removeItem(key);
    window.localStorage.removeItem(getLockStorageKey(cardId));
  } catch (_) {}
  if (hass && typeof hass.callWS === "function") {
    Promise.resolve(
      hass.callWS({ type: "frontend/set_user_data", key, value: null })
    ).catch(() => {});
  }
}

let _haSelectorWarmPromise = null;

function ensureHaSelectorLoaded() {
  if (typeof customElements !== "undefined" && customElements.get("ha-selector")) {
    return Promise.resolve(true);
  }
  if (_haSelectorWarmPromise) {
    return _haSelectorWarmPromise;
  }
  _haSelectorWarmPromise = (async () => {
    try {
      if (typeof window !== "undefined" && typeof window.loadCardHelpers === "function") {
        const helpers = await window.loadCardHelpers();
        if (helpers && typeof helpers.createCardElement === "function") {
          for (const probeType of ["entities", "tile", "button"]) {
            if (customElements.get("ha-selector")) break;
            try {
              const probe = await helpers.createCardElement({
                type: probeType,
                entities: [],
              });
              const Ctor = probe?.constructor;
              if (Ctor && typeof Ctor.getConfigElement === "function") {
                await Ctor.getConfigElement();
              }
            } catch (_) {}
          }
        }
      }
      if (typeof customElements !== "undefined" && !customElements.get("ha-selector")) {
        for (const coreTag of ["hui-tile-card", "hui-entities-card", "hui-button-card"]) {
          const CoreCtor = customElements.get(coreTag);
          if (CoreCtor && typeof CoreCtor.getConfigElement === "function") {
            try {
              await CoreCtor.getConfigElement();
            } catch (_) {}
            if (customElements.get("ha-selector")) break;
          }
        }
      }
      if (typeof customElements !== "undefined" && customElements.get("ha-selector")) {
        return true;
      }
      if (
        typeof customElements !== "undefined" &&
        typeof customElements.whenDefined === "function"
      ) {
        const raced = await Promise.race([
          customElements.whenDefined("ha-selector").then(() => true),
          new Promise((resolve) => setTimeout(() => resolve(false), 1800)),
        ]);
        if (raced) return true;
      }
    } catch (_) {}
    const ok = typeof customElements !== "undefined" && Boolean(customElements.get("ha-selector"));
    if (!ok) {
      _haSelectorWarmPromise = null;
    }
    return ok;
  })();
  return _haSelectorWarmPromise;
}

function isInsideHomeAssistantTree(hostEl) {
  if (!hostEl || !hostEl.isConnected) return false;
  let node = hostEl;
  while (node) {
    const tag = node.tagName ? node.tagName.toUpperCase() : "";
    if (tag === "HOME-ASSISTANT") {
      return true;
    }
    const root = typeof node.getRootNode === "function" ? node.getRootNode() : null;
    if (node.parentElement) {
      node = node.parentElement;
    } else if (root && root !== document && root.host) {
      node = root.host;
    } else {
      node = null;
    }
  }
  return false;
}

function hasLiveHaSelectorHass(hostEl, hass) {
  const HaSel = typeof customElements !== "undefined" ? customElements.get("ha-selector") : null;
  if (HaSel && HaSel.isForgeSandboxShim === true) {
    return Boolean(hostEl?.isConnected && hass && typeof hass === "object");
  }
  return Boolean(
    isInsideHomeAssistantTree(hostEl) &&
      hass &&
      typeof hass === "object" &&
      typeof hass.localize === "function" &&
      hass.states &&
      typeof hass.states === "object"
  );
}

function resolveAssetUrl(relPath, hass = null) {
  if (!relPath) return "";
  const cleanRel = String(relPath).replace(/^\.?\//, "");
  if (Object.prototype.hasOwnProperty.call(INLINE_ASSETS, cleanRel)) {
    return INLINE_ASSETS[cleanRel];
  }
  if (/^(?:data:|blob:|https?:\/\/|\/)/i.test(relPath)) {
    return relPath;
  }

  let moduleDirPath = "";
  try {
    const moduleUrl = new URL(import.meta.url);
    moduleDirPath = moduleUrl.pathname.replace(/[^/]+$/, "");
  } catch (_) {}

  const isCustomMounted =
    moduleDirPath.startsWith("/local/community/") ||
    moduleDirPath.startsWith("/hacsfiles/") ||
    moduleDirPath.startsWith(`/${INTEGRATION_DOMAIN}_static/`);

  const canonicalPath = isCustomMounted
    ? `${moduleDirPath}${cleanRel}`
    : `/${INTEGRATION_DOMAIN}_static/${cleanRel}`;

  if (hass && typeof hass.hassUrl === "function") {
    try {
      return hass.hassUrl(canonicalPath);
    } catch (_) {}
  }
  const authBase = hass?.auth?.data?.hassUrl;
  if (typeof authBase === "string" && authBase.length > 0) {
    return `${authBase.replace(/\/$/, "")}${canonicalPath}`;
  }
  try {
    return new URL(cleanRel, import.meta.url).href;
  } catch (_) {
    return canonicalPath;
  }
}

function resolveSignedEndpointUrl(rawPath, hass = null) {
  if (!rawPath) return "";
  if (/^(?:data:|blob:|https?:\/\/)/i.test(rawPath)) {
    return rawPath;
  }
  if (hass && typeof hass.hassUrl === "function") {
    try {
      return hass.hassUrl(rawPath);
    } catch (_) {}
  }
  const authBase = hass?.auth?.data?.hassUrl;
  if (typeof authBase === "string" && authBase.length > 0) {
    return `${authBase.replace(/\/$/, "")}${rawPath}`;
  }
  return rawPath;
}

function formatHaEntityName(hass, stateObj, entityId) {
  if (!stateObj) return entityId || "";
  if (hass && typeof hass.formatEntityName === "function") {
    try {
      const formatted = hass.formatEntityName(stateObj, "entity");
      if (formatted) return formatted;
    } catch (_) {}
  }
  return stateObj.attributes?.friendly_name || entityId || "";
}

function dispatchHaMoreInfo(sourceEl, entityId) {
  if (!sourceEl || !entityId) return;
  sourceEl.dispatchEvent(
    new CustomEvent("hass-more-info", {
      detail: { entityId },
      bubbles: true,
      composed: true,
    })
  );
}

/* -------------------------------------------------------------------------- */
/* Musical Domain Formatters & Multi-Persona Helpers                          */
/* -------------------------------------------------------------------------- */

function getActiveCharacters(pianoState) {
  const out = [];
  const rawList = Array.isArray(pianoState?.characters) ? pianoState.characters : [];
  for (const item of rawList) {
    const key = String(item || "").toLowerCase();
    if (VALID_CHARACTERS.has(key) && !out.includes(key)) {
      out.push(key);
    }
  }
  if (out.length === 0) {
    const single = String(pianoState?.character || "nocturne").toLowerCase();
    out.push(VALID_CHARACTERS.has(single) ? single : "nocturne");
  }
  return out;
}

function getNormalizedCharacterWeights(pianoState) {
  const base = { nocturne: 60, prelude: 25, reverie: 15 };
  const raw = pianoState?.character_weights;
  if (raw && typeof raw === "object") {
    for (const c of CHARACTER_CHOICES) {
      if (raw[c.value] !== undefined && raw[c.value] !== null) {
        base[c.value] = Math.round(clampNum(raw[c.value], 0, 100));
      }
    }
  }
  return base;
}

function computeNormalizedPersonaShares(activeChars, weightsMap) {
  if (!activeChars || activeChars.length === 0) return { nocturne: 100 };
  if (activeChars.length === 1) return { [activeChars[0]]: 100 };
  const positive = activeChars.filter((k) => (Number(weightsMap?.[k]) || 0) > 0);
  if (positive.length === 0) {
    const eq = Math.round(100 / activeChars.length);
    const out = {};
    for (const k of activeChars) out[k] = eq;
    return out;
  }
  const sum = positive.reduce((acc, k) => acc + (Number(weightsMap[k]) || 0), 0);
  const shares = {};
  for (const k of activeChars) {
    const w = Number(weightsMap?.[k]) || 0;
    shares[k] = w <= 0 ? 0 : Math.round((w / sum) * 100);
  }
  return shares;
}

function extractPresetPianoSettings(source) {
  const st = source && typeof source === "object" ? source : DEFAULT_PRESET_SETTINGS;
  const chars = getActiveCharacters(st);
  const weights = getNormalizedCharacterWeights(st);
  const tempoBpm = Math.round(clampNum(st.tempo_bpm ?? 68, 44, 108));
  const sustainResonance = Math.round(clampNum(st.sustain_resonance ?? 55, 0, 100) * 10) / 10;
  const brightness = Math.round(clampNum(st.brightness ?? 58, 0, 100) * 10) / 10;
  const isNight =
    String(st.dynamic_mode || "").toLowerCase() === "nighttime" ||
    Boolean(st.nighttime_enabled);
  const dynamicMode = isNight ? "nighttime" : "daytime";
  const nightHighShelf = st.night_high_shelf !== false;
  const phraseSeconds = Math.round(clampNum(st.phrase_seconds ?? 40, 30, 60) * 10) / 10;

  return {
    character: chars[0],
    characters: chars,
    character_weights: weights,
    tempo_bpm: tempoBpm,
    sustain_resonance: sustainResonance,
    brightness,
    dynamic_mode: dynamicMode,
    night_high_shelf: nightHighShelf,
    phrase_seconds: phraseSeconds,
  };
}

function buildDefaultPresetObject() {
  return {
    id: DEFAULT_PRESET_ID,
    name: DEFAULT_PRESET_NAME,
    builtin: true,
    updated_at: 0,
    settings: extractPresetPianoSettings(DEFAULT_PRESET_SETTINGS),
  };
}

function normalizePresetsList(rawList) {
  const out = [buildDefaultPresetObject()];
  const seenIds = new Set([DEFAULT_PRESET_ID]);
  const seenNames = new Set([DEFAULT_PRESET_NAME.toLowerCase()]);
  if (!Array.isArray(rawList)) return out;

  for (const item of rawList) {
    if (!item || typeof item !== "object") continue;
    const rawId = String(item.id || "").trim();
    const rawName = String(item.name || "")
      .trim()
      .replace(/\s+/g, " ");
    if (!rawId || !rawName) continue;
    if (rawId.toLowerCase() === DEFAULT_PRESET_ID || item.builtin === true) continue;
    const lowerName = rawName.toLowerCase();
    if (seenIds.has(rawId) || seenNames.has(lowerName)) continue;
    seenIds.add(rawId);
    seenNames.add(lowerName);
    out.push({
      id: rawId,
      name: rawName.slice(0, 48),
      builtin: false,
      updated_at: Number(item.updated_at) || 0,
      settings: extractPresetPianoSettings(item.settings),
    });
  }
  return out;
}

function doesPianoMatchPreset(pianoState, presetSettings) {
  const a = extractPresetPianoSettings(pianoState);
  const b = extractPresetPianoSettings(presetSettings);

  if (a.characters.length !== b.characters.length) return false;
  for (let i = 0; i < a.characters.length; i += 1) {
    if (a.characters[i] !== b.characters[i]) return false;
  }
  if (a.characters.length > 1) {
    for (const k of a.characters) {
      if (Math.abs((a.character_weights[k] ?? 0) - (b.character_weights[k] ?? 0)) > 0.5) {
        return false;
      }
    }
  }

  if (a.tempo_bpm !== b.tempo_bpm) return false;
  if (Math.abs(a.sustain_resonance - b.sustain_resonance) > 0.05) return false;
  if (Math.abs(a.brightness - b.brightness) > 0.05) return false;
  if (a.dynamic_mode !== b.dynamic_mode) return false;
  if (a.dynamic_mode === "nighttime" && Boolean(a.night_high_shelf) !== Boolean(b.night_high_shelf)) {
    return false;
  }
  if (Math.abs(a.phrase_seconds - b.phrase_seconds) > 0.05) return false;
  return true;
}

function summarizePresetRecital(source) {
  const s = extractPresetPianoSettings(source);
  const shares = computeNormalizedPersonaShares(s.characters, s.character_weights);
  const personaPart =
    s.characters.length === 1
      ? (CHARACTER_CHOICES.find((c) => c.value === s.characters[0])?.label || s.characters[0])
      : s.characters
          .map((k) => {
            const lbl = CHARACTER_CHOICES.find((c) => c.value === k)?.label || k;
            return `${lbl} ${shares[k] ?? 0}%`;
          })
          .join(" + ");
  const dynPart =
    s.dynamic_mode === "nighttime"
      ? s.night_high_shelf
        ? "Night + Warm Shelf"
        : "Night Clamped"
      : "Daytime";
  return `${personaPart} · ${s.tempo_bpm} BPM · Resonance ${Math.round(
    s.sustain_resonance
  )}% · Voicing ${Math.round(s.brightness)}% · ${dynPart} · ${Math.round(s.phrase_seconds)}s`;
}

function describePersonaShareTier(rawVal, normalizedSharePct) {
  const v = Number(rawVal) || 0;
  if (v <= 0) return "Paused · 0%";
  if (normalizedSharePct >= 55) return `Lead · ${normalizedSharePct}%`;
  if (normalizedSharePct >= 30) return `Partner · ${normalizedSharePct}%`;
  return `Interlude · ${normalizedSharePct}%`;
}

function describeTempoMarking(bpm) {
  const t = Math.round(clampNum(bpm, 44, 108));
  if (t <= 54) return `Largo · ${t} BPM`;
  if (t <= 66) return `Adagio · ${t} BPM`;
  if (t <= 80) return `Andante · ${t} BPM`;
  if (t <= 94) return `Moderato · ${t} BPM`;
  return `Allegretto · ${t} BPM`;
}

function describeResonanceTier(pct) {
  const v = Math.round(clampNum(pct, 0, 100));
  if (v < 40) return `Intimate Study · ${v}%`;
  if (v <= 72) return `Salon Parlor · ${v}%`;
  return `Concert Hall · ${v}%`;
}

function describeVoicingTier(pct) {
  const v = Math.round(clampNum(pct, 0, 100));
  if (v < 42) return `Una Corda Felt · ${v}%`;
  if (v <= 74) return `Concert Felt · ${v}%`;
  return `Bright Grand · ${v}%`;
}

function describeDynamicsBadge(pianoState) {
  const isNight = pianoState?.dynamic_mode === "nighttime" || Boolean(pianoState?.nighttime_enabled);
  if (!isNight) return "Natural Swells";
  return pianoState?.night_high_shelf !== false ? "Clamp + 2.3kHz Shelf" : "Night Peak Clamp";
}

function buildInfoPopoverDefinition(topic, pianoState, allowHandoffs = true) {
  const activeChars = getActiveCharacters(pianoState);
  const weights = getNormalizedCharacterWeights(pianoState);
  const shares = computeNormalizedPersonaShares(activeChars, weights);
  const charLabelMap = Object.fromEntries(CHARACTER_CHOICES.map((c) => [c.value, c.label]));
  const activeNames = activeChars.map((k) => `${charLabelMap[k] || k} (${shares[k] ?? 0}%)`).join(" · ");
  const isNight = pianoState?.dynamic_mode === "nighttime" || Boolean(pianoState?.nighttime_enabled);

  if (topic === "watchdog") {
    const mode = pianoState?.watchdog_mode === "aggressive" ? "Aggressive" : "Strict";
    return {
      title: `Speaker Stream Watchdog (${mode})`,
      items: [
        {
          heading: "Strict Mode (Default — Voice & Tap Friendly)",
          body: "Automatically reconnects dropped Wi-Fi or Google Cast HTTP WAV streams using a silent 5-step volume ramp, while honoring intentional 'Hey Google, stop' or physical speaker pause commands cleanly.",
        },
        {
          heading: "Aggressive Mode (Overnight Continuous Recovery)",
          body: "Treats any unexpected external stream interruption as recoverable and silently re-tunes the speaker until you explicitly press Stop inside Home Assistant or an auto-stop timer completes.",
        },
        {
          heading: "Listening fit",
          body: "Keep Strict for daytime salon listening and voice-assistant households; switch to Aggressive in Integration Options if overnight Cast receivers reboot on router schedules.",
        },
      ],
    };
  }

  if (topic === "character") {
    return {
      title: `1. Character & Phrasing (${activeNames})`,
      items: [
        {
          heading: "Why Smart Cadential Hand-Offs (Not Simultaneous Stacking)?",
          body: allowHandoffs
            ? "Unlike ambient weather textures that blend simultaneously, playing a 6/8 Nocturne and a 4/4 Prelude at the exact same instant would collide like two pianists playing different pieces on one keyboard. When 2 or 3 personas are selected, Aether Piano completes the active phrase's authentic ii/IV -> V7 -> I cadence, pivots along the circle of fifths across a 200 ms damper-pedal breath, and hands off cleanly to the next persona weighted by your Recital Share % sliders."
            : "Multi-persona hand-offs are currently disabled in Card Settings, locking the recital to a single classical form until switched.",
        },
        {
          heading: "Three Pure-NumPy Classical Forms",
          body: "Nocturne (6/8 broken-tenth accompaniment under lyrical cantabile melodies), Prelude (4/4 continuous undulating two-hand arpeggios & harmonic suspensions), and Reverie (spacious open-fifth impressionist voicings with long breathing pedal sustain).",
        },
        {
          heading: `Phrasing Tempo (${describeTempoMarking(pianoState?.tempo_bpm ?? 68)}) & Listening fit`,
          body: "48–64 BPM suits deep reading or late-evening calm; 66–80 BPM (Andante) mirrors natural Chopin/Debussy salon pacing; 82–104 BPM brings lively daytime study energy.",
        },
      ],
    };
  }

  if (topic === "resonance") {
    const resVal = Math.round(Number(pianoState?.sustain_resonance) || 55);
    return {
      title: `2. Sustain & Resonance (${describeResonanceTier(resVal)})`,
      items: [
        {
          heading: "Damper Pedal Overlap & Wooden Soundboard Impulse",
          body: "Controls both harmonic damper-pedal sustain overlap between chords and the multi-tap wooden soundboard / acoustic room convolution tail—synthesized locally in pure NumPy with zero external reverb files.",
        },
        {
          heading: "Acoustic Space Presets",
          body: "Intimate Study (0–39%) keeps articulation dry and close-miked; Salon Parlor (40–72%) balances warm mahogany body with clear melodic diction; Concert Hall (73–100%) blooms into a spacious recital canopy.",
        },
        {
          heading: "Listening fit",
          body: "Choose Study or Salon for compact smart speakers and kitchen/desk listening; choose Concert Hall for stereo pairs, living rooms, and spacious Reverie phrases.",
        },
      ],
    };
  }

  if (topic === "voicing") {
    const brightVal = Math.round(Number(pianoState?.brightness) || 58);
    return {
      title: `3. Hammer Voicing (${describeVoicingTier(brightVal)})`,
      items: [
        {
          heading: "Coupled Inharmonic String Partials & Unison Trichords",
          body: "Shapes felt-hammer strike hardness and upper-partial spectral tilt across coupled unison string pairs (±0.45–0.85 cents detuning) with physical string-stiffness inharmonicity.",
        },
        {
          heading: "Felt Voicing Tiers",
          body: "Una Corda Felt (0–41%) softens upper partials like a shifted soft-pedal felt hammer; Concert Felt (42–74%) delivers balanced singing overtones; Bright Grand (75–100%) emphasizes crisp crystalline treble articulation.",
        },
        {
          heading: "Listening fit",
          body: "Una Corda Felt pairs naturally with nighttime reading or bedside speakers; Concert Felt and Bright Grand shine during daytime relaxing or open-room listening.",
        },
      ],
    };
  }

  if (topic === "dynamics") {
    const phraseSec = Math.round(Number(pianoState?.phrase_seconds) || 40);
    return {
      title: `4. Dynamics & Night Clamp (${isNight ? "Nighttime Active" : "Daytime Natural"} · ${phraseSec}s)`,
      items: [
        {
          heading: "Daytime Natural (Default — Full Musical Expression)",
          body: "Preserves natural classical dynamic arches (pp openings swelling to expressive mf peaks and gentle cadences), applying only a transparent -0.8 dBFS safety limiter to prevent speaker distortion.",
        },
        {
          heading: "Night Clamped & Warm 2.3 kHz High-Shelf",
          body: "Engages smooth 3.6:1 RMS/lookahead peak clamping (-7.5 dBFS ceiling) so accented melody notes never startle sleepers, plus an optional -4.8 dB high-shelf warmth roll-off above 2.3 kHz—switching live in under 1 second.",
        },
        {
          heading: `Rolling Phrase Horizon (${phraseSec}s) & Zero-Noise Guarantee`,
          body: "Generates 30–60 second solo piano phrases ahead of the playhead. If CPU starvation ever occurs, Aether Piano pauses cleanly to digital silence while re-buffering—never emitting white, pink, or brown noise.",
        },
      ],
    };
  }

  return {
    title: `Speaker Volume & S-Curve Fades (${Math.round(Number(pianoState?.volume_level) || 45)}%)`,
    items: [
      {
        heading: "Synchronized Multi-Speaker Volume",
        body: "Updates media_player.volume_set live across active target speakers while keeping PCM synthesis headroom pristine.",
      },
      {
        heading: "Cosine S-Curve Join, Stop & Silent Cast Reconnects",
        body: "Every stream starts and stops with a click-free cosine S-curve envelope, and Cast Wi-Fi drops recover behind a 2s chime-masking silence + 5-step volume ramp.",
      },
    ],
  };
}

/* -------------------------------------------------------------------------- */
/* Shared Visual Editor (`<aether-piano-editor>`) — 100% Native `<ha-selector>`*/
/* -------------------------------------------------------------------------- */

class AetherPianoCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = deepClone(DEFAULT_CONFIG);
    this._hass = null;
    this._rendered = false;
    this._hapticsBound = false;
    this._lastSelectionHaptic = 0;
    this._lastAdminFlag = undefined;
    this._lastUserId = undefined;
    this._warmingHaSelector = false;
  }

  setConfig(config) {
    this._config = {
      ...deepClone(DEFAULT_CONFIG),
      ...deepClone(config || {}),
      type: `custom:${CARD_TAG}`,
    };
    if (!this._config.card_id) {
      this._config.card_id = generateUniqueCardId();
    }
    if (!this._rendered) {
      this._render();
    } else {
      this._syncControlsFromConfig();
      this._syncAdminVisibility();
    }
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._rendered) return;

    const isAdmin = hass?.user?.is_admin;
    const userId = hass?.user?.id;
    if (isAdmin !== this._lastAdminFlag || userId !== this._lastUserId) {
      this._lastAdminFlag = isAdmin;
      this._lastUserId = userId;
      this._syncAdminVisibility();
    }
    this._syncHaPickers();
  }

  get hass() {
    return this._hass;
  }

  connectedCallback() {
    if (!this._rendered) {
      this._render();
    } else {
      this._syncAdminVisibility();
      this._syncHaPickers();
    }
    this._warmNativeHaSelector();
  }

  disconnectedCallback() {
    if (!this.shadowRoot) return;
    for (const slot of this.shadowRoot.querySelectorAll("[data-picker-slot-for]")) {
      if (slot._blurTimer) {
        clearTimeout(slot._blurTimer);
        slot._blurTimer = null;
      }
      slot._isInteracting = false;
      slot._pendingHassSync = false;
      slot._lastEntitySig = undefined;
      if (slot.dataset.pickerMode === "ha-selector") {
        slot.replaceChildren();
        delete slot.dataset.pickerMode;
      }
    }
  }

  _warmNativeHaSelector() {
    if (typeof customElements === "undefined") return;
    if (customElements.get("ha-selector")) {
      if (this.isConnected && this._rendered) {
        this._syncHaPickers();
      }
      return;
    }
    if (!this._waitingForHaSelectorDef && typeof customElements.whenDefined === "function") {
      this._waitingForHaSelectorDef = true;
      customElements
        .whenDefined("ha-selector")
        .then(() => {
          this._waitingForHaSelectorDef = false;
          if (this.isConnected && this._rendered) {
            this._syncHaPickers();
            this._syncControlsFromConfig();
          }
        })
        .catch(() => {
          this._waitingForHaSelectorDef = false;
        });
    }
    if (this._warmingHaSelector) return;
    this._warmingHaSelector = true;
    ensureHaSelectorLoaded()
      .then((loaded) => {
        this._warmingHaSelector = false;
        if (loaded && this.isConnected && this._rendered) {
          this._syncHaPickers();
          this._syncControlsFromConfig();
        }
      })
      .catch(() => {
        this._warmingHaSelector = false;
      });
  }

  _computePickerDomainSig(hass, field) {
    if (!hass || typeof hass !== "object") return "";
    const localeKey = `${hass.locale?.language || hass.language || ""}|${
      hass.selectedTheme?.theme || ""
    }`;
    const states = hass.states;
    if (!states || typeof states !== "object") return localeKey;
    const domains = field.domain
      ? new Set(
          (Array.isArray(field.domain) ? field.domain : [field.domain]).map((d) =>
            String(d).toLowerCase()
          )
        )
      : null;
    const parts = [localeKey];
    for (const entId of Object.keys(states).sort()) {
      const dom = entId.split(".")[0].toLowerCase();
      if (domains && !domains.has(dom)) continue;
      const st = states[entId];
      parts.push(
        `${entId}:${st?.state ?? ""}:${st?.attributes?.friendly_name ?? ""}:${
          st?.attributes?.icon ?? ""
        }`
      );
    }
    return parts.join("|");
  }

  _haptic(type) {
    if (this._config?.haptics === false) return;
    if (typeof document !== "undefined" && document.hidden) return;
    if (!HAPTIC_TYPES.has(type)) return;
    const now =
      typeof performance !== "undefined" && typeof performance.now === "function"
        ? performance.now()
        : Date.now();
    if (type === "selection") {
      if (now - this._lastSelectionHaptic < HAPTIC_SELECTION_THROTTLE_MS) return;
      this._lastSelectionHaptic = now;
    }
    window.dispatchEvent(new CustomEvent("haptic", { detail: type }));
  }

  _initHaptics() {
    if (this._hapticsBound || !this.shadowRoot) return;
    this._hapticsBound = true;
    this.shadowRoot.addEventListener(
      "click",
      (e) => {
        if (e.__forgeHapticHandled) return;
        const path = typeof e.composedPath === "function" ? e.composedPath() : [];
        const el = path.find(
          (n) => n instanceof HTMLElement && n.dataset && typeof n.dataset.haptic === "string"
        );
        if (
          !el ||
          el.disabled ||
          el.getAttribute("aria-disabled") === "true" ||
          el.dataset.disabled === "true"
        ) {
          return;
        }
        e.__forgeHapticHandled = true;
        this._haptic(el.dataset.haptic);
      },
      { capture: true }
    );
  }

  _isCurrentUserAdmin() {
    return this._hass?.user?.is_admin === true;
  }

  _isEffectiveLocked() {
    return Boolean(this._config?.admin_lock ?? DEFAULT_CONFIG.admin_lock);
  }

  _syncAdminVisibility() {
    if (!this._rendered || !this.shadowRoot) return;
    const isAdmin = this._isCurrentUserAdmin();
    const isLocked = this._isEffectiveLocked();

    const adminLockRow = this.shadowRoot.querySelector('[data-role="admin-lock-row"]');
    if (adminLockRow) {
      adminLockRow.hidden = !isAdmin;
    }

    for (const row of this.shadowRoot.querySelectorAll(".control-row")) {
      if (row.dataset.role === "admin-lock-row") continue;
      if (row.dataset.adminOnly === "true" && !isAdmin) {
        row.hidden = true;
        continue;
      }
      const isUserScoped = row.dataset.scope === "user";
      row.hidden = Boolean(!isAdmin && isLocked && !isUserScoped);
    }

    const footer = this.shadowRoot.querySelector('[data-role="editor-footer"]');
    if (footer) {
      footer.hidden = Boolean(!isAdmin && isLocked);
    }
  }

  _render() {
    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
          box-sizing: border-box;
          color: var(--primary-text-color, #212121);
          font-family: var(--paper-font-body1_-_font-family, inherit);
        }
        .editor-root {
          display: flex;
          flex-direction: column;
          gap: 13px;
          padding: 4px 0;
        }
        .control-row {
          display: flex;
          flex-direction: column;
          gap: 6px;
        }
        .control-row[hidden],
        .editor-footer[hidden] {
          display: none !important;
        }
        .control-row.inline {
          flex-direction: row;
          align-items: center;
          justify-content: space-between;
          padding: 4px 0;
        }
        .control-row.admin-lock-box {
          padding: 9px 11px;
          border-radius: 10px;
          border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.28));
          background: var(--secondary-background-color, rgba(127, 127, 127, 0.08));
        }
        .control-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          font-size: 13px;
          font-weight: 500;
          color: var(--primary-text-color, #212121);
        }
        .label-with-icon {
          display: inline-flex;
          align-items: center;
          gap: 7px;
        }
        .label-with-icon ha-icon {
          --mdc-icon-size: 17px;
          color: var(--primary-color, #03a9f4);
          flex-shrink: 0;
        }
        .value-badge {
          font-variant-numeric: tabular-nums;
          font-size: 12px;
          font-weight: 600;
          padding: 2px 8px;
          border-radius: 999px;
          background: var(--secondary-background-color, rgba(127, 127, 127, 0.14));
          color: var(--primary-color, #03a9f4);
        }
        input[type="range"] {
          width: 100%;
          accent-color: var(--primary-color, #03a9f4);
          cursor: pointer;
        }
        input[type="checkbox"] {
          width: 18px;
          height: 18px;
          accent-color: var(--primary-color, #03a9f4);
          cursor: pointer;
          flex-shrink: 0;
        }
        select,
        input[type="text"] {
          width: 100%;
          box-sizing: border-box;
          padding: 8px 10px;
          border-radius: 8px;
          border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.3));
          background: var(--card-background-color, var(--ha-card-background, #ffffff));
          color: var(--primary-text-color, #212121);
          font-size: 13px;
          outline: none;
        }
        .editor-picker-slot {
          width: 100%;
          box-sizing: border-box;
        }
        ha-selector {
          display: block;
          width: 100%;
        }
        select:focus,
        input[type="text"]:focus {
          border-color: var(--primary-color, #03a9f4);
        }
        input[type="checkbox"]:focus-visible,
        input[type="range"]:focus-visible,
        select:focus-visible,
        input[type="text"]:focus-visible,
        .reset-btn:focus-visible {
          outline: 2px solid var(--primary-color, #03a9f4);
          outline-offset: 2px;
        }
        .editor-footer {
          display: flex;
          justify-content: flex-end;
          padding-top: 8px;
          border-top: 1px solid var(--divider-color, rgba(127, 127, 127, 0.2));
        }
        .reset-btn {
          appearance: none;
          display: inline-flex;
          align-items: center;
          gap: 6px;
          border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.35));
          background: rgba(219, 68, 55, 0.1);
          background: color-mix(in srgb, var(--error-color, #db4437) 10%, transparent);
          color: var(--error-color, #db4437);
          border-radius: 8px;
          padding: 7px 12px;
          font-size: 12px;
          font-weight: 600;
          cursor: pointer;
          transition: background-color 0.15s ease, border-color 0.15s ease;
        }
        .reset-btn:hover {
          background: rgba(219, 68, 55, 0.18);
          background: color-mix(in srgb, var(--error-color, #db4437) 18%, transparent);
        }
      </style>
      <div class="editor-root" data-role="editor-controls"></div>
      <div class="editor-footer" data-role="editor-footer">
        <button type="button" class="reset-btn" data-role="reset-defaults" data-haptic="heavy">
          <ha-icon icon="mdi:restore" aria-hidden="true"></ha-icon>
          <span>Reset to Defaults</span>
        </button>
      </div>
    `;

    this._initHaptics();
    this._warmNativeHaSelector();
    const container = this.shadowRoot.querySelector('[data-role="editor-controls"]');

    for (const field of EDITOR_SCHEMA) {
      const row = document.createElement("div");
      row.className = field.type === "boolean" ? "control-row inline" : "control-row";
      if (field.isAdminLock) {
        row.classList.add("admin-lock-box");
        row.dataset.role = "admin-lock-row";
      }
      if (field.scope === "user") {
        row.dataset.scope = "user";
      }
      if (field.adminOnly) {
        row.dataset.adminOnly = "true";
        row.hidden = this._hass?.user?.is_admin !== true;
      }

      if (field.type === "boolean") {
        const label = document.createElement("label");
        label.className = "control-header";
        label.setAttribute("for", `ctrl-${field.key}`);
        if (field.isAdminLock) {
          const wrap = document.createElement("span");
          wrap.className = "label-with-icon";
          const icon = document.createElement("ha-icon");
          icon.setAttribute("icon", "mdi:shield-lock-outline");
          icon.setAttribute("aria-hidden", "true");
          const txt = document.createElement("span");
          txt.textContent = field.label;
          wrap.append(icon, txt);
          label.appendChild(wrap);
        } else {
          label.textContent = field.label;
        }

        const input = document.createElement("input");
        input.type = "checkbox";
        input.id = `ctrl-${field.key}`;
        input.dataset.key = field.key;
        if (field.isAdminLock) {
          input.dataset.role = "admin-lock";
        }
        if (field.scope === "user") {
          input.dataset.scope = "user";
        }
        if (field.key !== "haptics") {
          input.dataset.haptic = "light";
        }
        input.addEventListener("change", () => {
          this._updateField(field.key, input.checked);
          this._syncAdminVisibility();
          if (field.key === "haptics" && input.checked) {
            this._haptic("light");
          }
          if (
            (field.key === "admin_lock" || field.key === "admin_control_only") &&
            !isInsideHaEditCardDialog(this) &&
            this._hass?.user?.is_admin === true &&
            typeof this._hass?.callWS === "function"
          ) {
            const slotId =
              this.dataset.yamlSlotId ||
              (this._config?.card_id ? `id_${this._config.card_id}` : "default");
            Promise.resolve(
              this._hass.callWS({
                type: `${INTEGRATION_DOMAIN}/mutate`,
                action: "update_global_settings",
                payload: {
                  [field.key]: input.checked,
                  source:
                    this.dataset.role === "live-editor" || this.dataset.liveDrawer === "true"
                      ? "drawer"
                      : "editor",
                  card_id: slotId,
                  base_sig: this.dataset.baseSig || "",
                },
              })
            ).catch(() => {});
          }
        });

        row.append(label, input);
      } else if (field.type === "range") {
        const header = document.createElement("div");
        header.className = "control-header";

        const label = document.createElement("label");
        label.setAttribute("for", `ctrl-${field.key}`);
        label.textContent = field.label;

        const badge = document.createElement("span");
        badge.className = "value-badge";
        badge.dataset.badgeFor = field.key;

        header.append(label, badge);

        const input = document.createElement("input");
        input.type = "range";
        input.id = `ctrl-${field.key}`;
        input.dataset.key = field.key;
        input.min = String(field.min ?? 0);
        input.max = String(field.max ?? 100);
        input.step = String(field.step ?? 1);
        input.addEventListener("input", () => {
          const numericVal = Number(input.value);
          badge.textContent = `${numericVal}${field.unit || ""}`;
          if (String(numericVal) !== input.dataset.lastStepVal) {
            input.dataset.lastStepVal = String(numericVal);
            this._haptic("selection");
          }
          this._updateField(field.key, numericVal);
        });

        row.append(header, input);
      } else if (field.type === "select") {
        const header = document.createElement("div");
        header.className = "control-header";
        const label = document.createElement("label");
        label.setAttribute("for", `ctrl-${field.key}`);
        label.textContent = field.label;
        header.append(label);

        const select = document.createElement("select");
        select.id = `ctrl-${field.key}`;
        select.dataset.key = field.key;
        for (const opt of field.options || []) {
          const optionEl = document.createElement("option");
          optionEl.value = opt.value;
          optionEl.textContent = opt.label;
          select.appendChild(optionEl);
        }
        select.addEventListener("change", () => {
          this._haptic("selection");
          this._updateField(field.key, select.value);
        });

        row.append(header, select);
      } else if (field.type === "entity") {
        const header = document.createElement("div");
        header.className = "control-header";
        const label = document.createElement("label");
        label.setAttribute("for", `ctrl-${field.key}`);
        label.textContent = field.label;
        header.append(label);

        const pickerSlot = document.createElement("div");
        pickerSlot.className = "editor-picker-slot";
        pickerSlot.dataset.pickerSlotFor = field.key;
        this._bindPickerInteractionGuard(pickerSlot, field);
        this._mountPickerControl(pickerSlot, field);

        row.append(header, pickerSlot);
      } else {
        const header = document.createElement("div");
        header.className = "control-header";
        const label = document.createElement("label");
        label.setAttribute("for", `ctrl-${field.key}`);
        label.textContent = field.label;
        header.append(label);

        const input = document.createElement("input");
        input.type = "text";
        input.id = `ctrl-${field.key}`;
        input.dataset.key = field.key;
        input.placeholder = field.placeholder || "";
        input.addEventListener("input", () => {
          this._updateField(field.key, input.value);
        });

        row.append(header, input);
      }

      container.appendChild(row);
    }

    const resetBtn = this.shadowRoot.querySelector('[data-role="reset-defaults"]');
    resetBtn.addEventListener("click", () => {
      if (this._isEffectiveLocked() && !this._isCurrentUserAdmin()) {
        return;
      }
      this._resetToDefaults();
    });

    this._rendered = true;
    this._lastAdminFlag = this._hass?.user?.is_admin;
    this._lastUserId = this._hass?.user?.id;
    this._syncControlsFromConfig();
    this._syncAdminVisibility();
    this._syncHaPickers();
  }

  _bindPickerInteractionGuard(slotEl, field) {
    if (!slotEl || slotEl._guardBound) return;
    slotEl._guardBound = true;
    slotEl._isInteracting = false;
    slotEl._blurTimer = null;

    const markActive = () => {
      if (slotEl._blurTimer) {
        clearTimeout(slotEl._blurTimer);
        slotEl._blurTimer = null;
      }
      slotEl._isInteracting = true;
    };

    const scheduleRelease = () => {
      if (slotEl._blurTimer) {
        clearTimeout(slotEl._blurTimer);
      }
      slotEl._blurTimer = setTimeout(() => {
        slotEl._blurTimer = null;
        const stillFocused =
          (typeof slotEl.matches === "function" && slotEl.matches(":focus-within")) ||
          (this.shadowRoot?.activeElement && slotEl.contains(this.shadowRoot.activeElement));
        if (!stillFocused) {
          slotEl._isInteracting = false;
          if (slotEl._pendingHassSync && this._rendered && this.isConnected) {
            slotEl._pendingHassSync = false;
            this._syncSinglePickerSlot(slotEl, field);
          }
        }
      }, 260);
    };

    slotEl.addEventListener("pointerdown", markActive, { passive: true });
    slotEl.addEventListener("touchstart", markActive, { passive: true });
    slotEl.addEventListener("focusin", markActive);
    slotEl.addEventListener("focusout", scheduleRelease);
  }

  _isPickerSlotBusy(slotEl) {
    if (!slotEl) return false;
    if (slotEl._isInteracting) return true;
    if (typeof slotEl.matches === "function" && slotEl.matches(":focus-within")) {
      return true;
    }
    const active = this.shadowRoot?.activeElement;
    return Boolean(active && slotEl.contains(active));
  }

  _mountPickerControl(slotEl, field) {
    if (!slotEl) return;
    const useHaSelector =
      hasLiveHaSelectorHass(this, this._hass) &&
      typeof customElements !== "undefined" &&
      Boolean(customElements.get("ha-selector"));
    const desiredMode = useHaSelector ? "ha-selector" : "fallback-select";
    if (slotEl.dataset.pickerMode === desiredMode) return;
    if (
      desiredMode === "ha-selector" &&
      slotEl.dataset.pickerMode &&
      this._isPickerSlotBusy(slotEl)
    ) {
      slotEl._pendingHassSync = true;
      return;
    }

    slotEl.replaceChildren();
    slotEl.dataset.pickerMode = desiredMode;
    slotEl._lastEntitySig = undefined;
    const curVal = String(this._config[field.key] ?? DEFAULT_CONFIG[field.key] ?? "").trim();

    if (useHaSelector) {
      const sel = document.createElement("ha-selector");
      sel.id = `ctrl-${field.key}`;
      sel.dataset.key = field.key;
      sel.dataset.haSelectorKind = "entity";
      sel.hass = this._hass;
      sel.label = "";
      sel.required = false;
      sel.selector = MEDIA_PLAYER_ENTITY_SELECTOR;
      slotEl._lastEntitySig = this._computePickerDomainSig(this._hass, field);
      sel.value = curVal;
      sel.addEventListener("value-changed", (ev) => {
        ev.stopPropagation();
        const rawNext = ev.detail?.value;
        const nextVal = typeof rawNext === "string" ? rawNext.trim() : "";
        if (nextVal !== String(this._config[field.key] ?? "")) {
          this._haptic("selection");
          this._updateField(field.key, nextVal);
        }
      });
      slotEl.appendChild(sel);
      return;
    }

    const select = document.createElement("select");
    select.id = `ctrl-${field.key}`;
    select.dataset.key = field.key;
    select.setAttribute("aria-label", field.label);
    select.addEventListener("change", () => {
      this._haptic("selection");
      this._updateField(field.key, select.value);
    });
    slotEl.appendChild(select);
    this._populateFallbackEntitySelect(select, field, curVal);
    slotEl._lastEntitySig = this._computePickerDomainSig(this._hass, field);
  }

  _populateFallbackEntitySelect(selectEl, field, selectedVal = "") {
    if (!selectEl) return;
    const states = this._hass?.states || {};
    const domains = field.domain
      ? new Set(
          (Array.isArray(field.domain) ? field.domain : [field.domain]).map((d) =>
            String(d).toLowerCase()
          )
        )
      : null;

    const optionNodes = [];
    const noneOpt = document.createElement("option");
    noneOpt.value = "";
    noneOpt.textContent = field.placeholder || "None (auto-select speaker)";
    optionNodes.push(noneOpt);

    const seen = new Set([""]);
    for (const [entId, st] of Object.entries(states).sort(([a], [b]) => a.localeCompare(b))) {
      const dom = entId.split(".")[0].toLowerCase();
      if (domains && !domains.has(dom)) continue;
      seen.add(entId);
      const opt = document.createElement("option");
      opt.value = entId;
      const friendly = formatHaEntityName(this._hass, st, entId);
      opt.textContent = friendly !== entId ? `${friendly} (${entId})` : entId;
      optionNodes.push(opt);
    }

    if (selectedVal && !seen.has(selectedVal)) {
      const customOpt = document.createElement("option");
      customOpt.value = selectedVal;
      customOpt.textContent = selectedVal;
      optionNodes.push(customOpt);
    }

    selectEl.replaceChildren(...optionNodes);
    selectEl.value = selectedVal;
  }

  _syncSinglePickerSlot(slotEl, field) {
    this._mountPickerControl(slotEl, field);
    const nextSig = this._computePickerDomainSig(this._hass, field);
    const sel = slotEl.querySelector("ha-selector");
    if (sel && hasLiveHaSelectorHass(this, this._hass)) {
      if (!sel.hass || nextSig !== slotEl._lastEntitySig) {
        if (sel.hass && this._isPickerSlotBusy(slotEl)) {
          slotEl._pendingHassSync = true;
          return;
        }
        sel.hass = this._hass;
        slotEl._lastEntitySig = nextSig;
      }
      return;
    }

    const fallbackSelect = slotEl.querySelector("select");
    if (fallbackSelect && nextSig !== slotEl._lastEntitySig) {
      if (this._isPickerSlotBusy(slotEl)) {
        slotEl._pendingHassSync = true;
        return;
      }
      const curVal = String(this._config[field.key] ?? DEFAULT_CONFIG[field.key] ?? "").trim();
      this._populateFallbackEntitySelect(fallbackSelect, field, curVal);
      slotEl._lastEntitySig = nextSig;
    }
  }

  _syncHaPickers() {
    if (!this._rendered) return;
    for (const field of EDITOR_SCHEMA) {
      if (field.type !== "entity") continue;
      const slotEl = this.shadowRoot.querySelector(`[data-picker-slot-for="${field.key}"]`);
      if (!slotEl) continue;
      this._syncSinglePickerSlot(slotEl, field);
    }
  }

  _syncControlsFromConfig() {
    if (!this._rendered) return;
    for (const field of EDITOR_SCHEMA) {
      const control = this.shadowRoot.querySelector(`[data-key="${field.key}"]`);
      if (!control) continue;
      const val = this._config[field.key] ?? DEFAULT_CONFIG[field.key];
      if (field.type === "boolean") {
        control.checked = Boolean(val);
      } else if (control.tagName === "HA-SELECTOR") {
        const cleanVal = String(val ?? "").trim();
        if (String(control.value ?? "") !== cleanVal) {
          control.value = cleanVal;
        }
      } else {
        if (this.shadowRoot.activeElement !== control) {
          control.value = String(val ?? "");
        }
        if (field.type === "range") {
          control.dataset.lastStepVal = String(val ?? "");
        }
      }

      const badge = this.shadowRoot.querySelector(`[data-badge-for="${field.key}"]`);
      if (badge) {
        badge.textContent =
          field.type === "range" ? `${val}${field.unit || ""}` : String(val ?? "");
      }
    }
  }

  _updateField(key, value) {
    if (this._isEffectiveLocked() && !this._isCurrentUserAdmin() && !USER_SCOPED_KEYS.has(key)) {
      return;
    }
    const nextConfig = {
      ...deepClone(this._config),
      [key]: value,
      type: `custom:${CARD_TAG}`,
    };
    this._config = nextConfig;
    this._emitConfigChanged(nextConfig);
  }

  _resetToDefaults() {
    const preservedCardId = this._config?.card_id || generateUniqueCardId();
    const resetConfig = {
      ...deepClone(DEFAULT_CONFIG),
      type: `custom:${CARD_TAG}`,
      card_id: preservedCardId,
    };
    this._config = resetConfig;
    this._syncControlsFromConfig();
    this._syncAdminVisibility();
    if (
      !isInsideHaEditCardDialog(this) &&
      this._hass?.user?.is_admin === true &&
      typeof this._hass?.callWS === "function"
    ) {
      const slotId =
        this.dataset.yamlSlotId ||
        (this._config?.card_id ? `id_${this._config.card_id}` : `id_${preservedCardId}`);
      Promise.resolve(
        this._hass.callWS({
          type: `${INTEGRATION_DOMAIN}/mutate`,
          action: "update_global_settings",
          payload: {
            admin_lock: Boolean(DEFAULT_CONFIG.admin_lock),
            admin_control_only: Boolean(DEFAULT_CONFIG.admin_control_only),
            source: "reset",
            card_id: slotId,
            base_sig: this.dataset.baseSig || "",
          },
        })
      ).catch(() => {});
    }
    this._emitConfigChanged(resetConfig);
  }

  _emitConfigChanged(updatedConfig) {
    if (this.dataset.role !== "live-editor" && this.dataset.liveDrawer !== "true") {
      clearUserConfigOverride(this._hass, updatedConfig.card_id || "default");
    }
    this.dispatchEvent(
      new CustomEvent("config-changed", {
        detail: { config: deepClone(updatedConfig) },
        bubbles: true,
        composed: true,
      })
    );
  }
}

/* -------------------------------------------------------------------------- */
/* Main Bundled Lovelace Card (`<aether-piano>`)                              */
/* -------------------------------------------------------------------------- */

class AetherPianoCard extends HTMLElement {
  static generateCardId() {
    return generateUniqueCardId();
  }

  static getConfigElement() {
    return document.createElement(EDITOR_TAG);
  }

  static getStubConfig() {
    return {
      ...deepClone(DEFAULT_CONFIG),
      card_id: AetherPianoCard.generateCardId(),
    };
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = deepClone(DEFAULT_CONFIG);
    this._baseConfig = deepClone(DEFAULT_CONFIG);
    this._baseSig = "";
    this._localOverrideUpdatedAt = 0;
    this._hydratedUserDataKey = null;
    this._hydratingUserDataKey = null;
    this._hass = null;
    this._isPanel = false;
    this._editPreview = false;
    this._pickerPreviewMode = false;
    this._drawerOpen = false;
    this._activeInfoTopic = null;
    this._activeInfoAnchor = null;
    this._pctEditSpec = null;
    this._presetModalMode = null;
    this._presetModalTargetId = null;
    this._presetActionPending = false;
    this._lastPresetOptionsSig = "";
    this._domBuilt = false;
    this._hapticsBound = false;
    this._lastSelectionHaptic = 0;
    this._pendingHaptics = new Map();

    this._piano = deepClone(DEFAULT_PIANO_STATE);
    this._renderedCharacterRowsKey = "";

    this._globalAdminLock = null;
    this._globalAdminOnly = false;
    this._yamlAdminOnlyCards = {};
    this._yamlAdminOverrideSigs = {};
    this._yamlHasExplicitAdminControlOnly = false;
    this._yamlAdminControlOnly = false;
    this._hasExplicitCardId = false;
    this._explicitCardId = "";
    this._prevYamlSlotId = "";
    this._lastSyncedGlobalAdminSig = "";
    this._backendHydrated = false;
    this._wsUnsub = null;
    this._wsConnRef = null;
    this._wsSubscribing = false;
    this._pendingPianoPatch = {};
    this._pianoDebounceTimer = null;

    this._selectedSpeaker = "";
    this._userPickedSpeaker = false;
    this._lastConfiguredDefaultSpeaker = "";
    this._selectedDuration = "0";
    this._warmingHaSelector = false;

    this._previewAudio = null;
    this._previewBlobUrl = "";
    this._previewPlaying = false;
    this._previewLoading = false;
    this._previewReqToken = 0;

    this._highlightLayer = 0;
    this._highlightUntil = 0;

    this._statusNotice = "";
    this._statusNoticeTone = "info";
    this._lastShownStationError = "";
    this._lastMediaPlayerSig = "";
    this._lastSyncedServicePresetsSig = undefined;
    this._holdTimer = null;

    this._rafId = null;
    this._resizeObserver = null;
    this._saveDebounceTimer = null;
    this._postLayoutTimer = null;
    this._lastTimestamp = 0;
    this._wavePhase = 0;
    this._themeSampleTick = 0;
    this._cachedThemeColors = null;
    this._boundWindowResize = () => this._handleViewportEnvironmentChange();
    this._boundVisibilityChange = () => this._handleVisibilityChange();
    this._resolveAssetUrl = (relPath) => resolveAssetUrl(relPath, this._hass);
  }

  _triggerLayerHighlight(layerIndex) {
    const now = typeof performance !== "undefined" ? performance.now() : Date.now();
    this._highlightLayer = Number(layerIndex) || 0;
    this._highlightUntil = now + 1500;
  }

  set isPanel(value) {
    const next = Boolean(value);
    if (this._isPanel !== next) {
      this._isPanel = next;
      if (this.isConnected && !this._pickerPreviewMode) {
        this._applyConfigToView();
      }
    }
  }

  get isPanel() {
    return this._isPanel;
  }

  set preview(value) {
    const next = Boolean(value);
    if (this._editPreview !== next) {
      this._editPreview = next;
      if (this.isConnected && !this._pickerPreviewMode) {
        this._handleViewportEnvironmentChange();
      }
    }
  }

  get preview() {
    return this._editPreview;
  }

  _resolveYamlSlotId() {
    if (this._hasExplicitCardId && this._explicitCardId) {
      const cleaned = this._explicitCardId.replace(/[^a-zA-Z0-9_:-]+/g, "_").slice(0, 72);
      if (cleaned) {
        return `id_${cleaned}`;
      }
    }
    if (!this.isConnected) {
      return "";
    }
    return `anon_${hashStringFNV1a(computeComposedSlotPath(this))}`;
  }

  _isYamlAdminOnlyEffective() {
    if (!this._yamlHasExplicitAdminControlOnly || !this._yamlAdminControlOnly) {
      return false;
    }
    const slotId = this._resolveYamlSlotId();
    if (
      slotId &&
      this._yamlAdminOverrideSigs &&
      Object.prototype.hasOwnProperty.call(this._yamlAdminOverrideSigs, slotId) &&
      this._yamlAdminOverrideSigs[slotId] === (this._baseSig || "")
    ) {
      return false;
    }
    return true;
  }

  _isEffectiveAdminLocked() {
    const cardId = this._config?.card_id || "default";
    const localLock = readLocalAdminLock(cardId, this._baseSig);
    if (typeof localLock === "boolean") {
      return localLock;
    }
    if (typeof this._config?.admin_lock === "boolean") {
      return this._config.admin_lock;
    }
    if (typeof this._globalAdminLock === "boolean") {
      return this._globalAdminLock;
    }
    return Boolean(DEFAULT_CONFIG.admin_lock);
  }

  _isControlLockedForCaller() {
    const isAdmin = this._hass?.user?.is_admin === true;
    if (isAdmin) return false;
    const inEditDialog = this._editPreview || (this.isConnected && this._isInsideEditDialog());
    if (inEditDialog) {
      return Boolean(this._config?.admin_control_only);
    }
    if (this._backendHydrated) {
      return Boolean(this._globalAdminOnly || this._isYamlAdminOnlyEffective());
    }
    return Boolean(this._globalAdminOnly || this._config?.admin_control_only);
  }

  _maybeSyncYamlGlobalSettings() {
    if (
      !this.isConnected ||
      this._pickerPreviewMode ||
      this._editPreview ||
      this._isInsideEditDialog() ||
      !this._backendHydrated ||
      this._hass?.user?.is_admin !== true ||
      typeof this._hass?.callWS !== "function"
    ) {
      return;
    }

    const slotId = this._resolveYamlSlotId();
    if (!slotId) return;
    const baseSig = this._baseSig || "";

    if (
      this._prevYamlSlotId &&
      this._prevYamlSlotId !== slotId &&
      this._yamlAdminOnlyCards &&
      Object.prototype.hasOwnProperty.call(this._yamlAdminOnlyCards, this._prevYamlSlotId)
    ) {
      const retiredSlot = this._prevYamlSlotId;
      this._prevYamlSlotId = slotId;
      Promise.resolve(
        this._hass.callWS({
          type: `${INTEGRATION_DOMAIN}/mutate`,
          action: "update_global_settings",
          payload: {
            admin_control_only: false,
            source: "yaml",
            card_id: retiredSlot,
            base_sig: baseSig,
          },
        })
      ).catch(() => {});
    } else {
      this._prevYamlSlotId = slotId;
    }

    const registeredYamlSig =
      this._yamlAdminOnlyCards &&
      Object.prototype.hasOwnProperty.call(this._yamlAdminOnlyCards, slotId)
        ? this._yamlAdminOnlyCards[slotId]
        : null;
    const overrideSig =
      this._yamlAdminOverrideSigs &&
      Object.prototype.hasOwnProperty.call(this._yamlAdminOverrideSigs, slotId)
        ? this._yamlAdminOverrideSigs[slotId]
        : null;

    if (this._yamlHasExplicitAdminControlOnly && this._yamlAdminControlOnly === true) {
      if (overrideSig === baseSig) {
        return;
      }
      if (!this._globalAdminOnly || registeredYamlSig !== baseSig) {
        const syncKey = `yaml-on|${slotId}|${baseSig}|${this._globalAdminOnly}|${registeredYamlSig ?? ""}`;
        if (this._lastSyncedGlobalAdminSig === syncKey) return;
        this._lastSyncedGlobalAdminSig = syncKey;
        this._globalAdminOnly = true;
        this._config = {
          ...this._config,
          admin_control_only: true,
        };
        this._syncControlsFromStation();
        Promise.resolve(
          this._hass.callWS({
            type: `${INTEGRATION_DOMAIN}/mutate`,
            action: "update_global_settings",
            payload: {
              admin_control_only: true,
              source: "yaml",
              card_id: slotId,
              base_sig: baseSig,
            },
          })
        ).catch(() => {
          if (this._lastSyncedGlobalAdminSig === syncKey) {
            this._lastSyncedGlobalAdminSig = "";
          }
        });
      }
      return;
    }

    if (registeredYamlSig !== null || (overrideSig !== null && overrideSig !== baseSig)) {
      const syncKey = `yaml-off|${slotId}|${baseSig}|${registeredYamlSig ?? ""}|${overrideSig ?? ""}`;
      if (this._lastSyncedGlobalAdminSig === syncKey) return;
      this._lastSyncedGlobalAdminSig = syncKey;
      Promise.resolve(
        this._hass.callWS({
          type: `${INTEGRATION_DOMAIN}/mutate`,
          action: "update_global_settings",
          payload: {
            admin_control_only: false,
            source: "yaml",
            card_id: slotId,
            base_sig: baseSig,
          },
        })
      ).catch(() => {
        if (this._lastSyncedGlobalAdminSig === syncKey) {
          this._lastSyncedGlobalAdminSig = "";
        }
      });
    }
  }

  _syncDefaultSpeakerFromConfig() {
    const configured = String(this._config?.default_speaker || "").trim();
    if (configured !== this._lastConfiguredDefaultSpeaker) {
      this._lastConfiguredDefaultSpeaker = configured;
      this._userPickedSpeaker = false;
      this._selectedSpeaker = configured;
    } else if (configured && !this._userPickedSpeaker && !this._selectedSpeaker) {
      this._selectedSpeaker = configured;
    }
  }

  setConfig(config) {
    if (!config || typeof config !== "object") {
      throw new Error(`${CARD_TITLE}: Invalid configuration provided.`);
    }

    const clonedIncoming = deepClone(config);
    const rawIncomingId =
      typeof clonedIncoming.card_id === "string" ? clonedIncoming.card_id.trim() : "";
    this._hasExplicitCardId = Boolean(rawIncomingId);
    this._explicitCardId = rawIncomingId;
    const resolvedCardId = rawIncomingId || "default";

    this._yamlHasExplicitAdminControlOnly = Object.prototype.hasOwnProperty.call(
      clonedIncoming,
      "admin_control_only"
    );
    this._yamlAdminControlOnly = Boolean(clonedIncoming.admin_control_only);

    this._baseConfig = {
      ...deepClone(DEFAULT_CONFIG),
      ...clonedIncoming,
      type: `custom:${CARD_TAG}`,
      card_id: resolvedCardId,
    };
    const nextBaseSig = computeConfigSignature(this._baseConfig);
    if (this._baseSig && this._baseSig !== nextBaseSig) {
      this._hydratedUserDataKey = null;
    }
    this._baseSig = nextBaseSig;

    const inEditDialog = this._editPreview || (this.isConnected && this._isInsideEditDialog());
    const localEnv = inEditDialog
      ? null
      : readLocalConfigOverride(resolvedCardId, this._baseSig);
    const localLock = inEditDialog ? null : readLocalAdminLock(resolvedCardId, this._baseSig);
    this._localOverrideUpdatedAt = localEnv ? localEnv.updated_at : 0;

    const baseLock =
      typeof localLock === "boolean"
        ? localLock
        : Boolean(this._baseConfig.admin_lock ?? DEFAULT_CONFIG.admin_lock);
    const isAdmin = this._hass?.user?.is_admin === true;
    const sanitizedLocal = sanitizeOverrideForCaller(localEnv?.config, isAdmin, baseLock);

    const effectiveAdminOnly = inEditDialog
      ? Boolean(this._baseConfig.admin_control_only)
      : this._backendHydrated
      ? Boolean(this._globalAdminOnly || this._isYamlAdminOnlyEffective())
      : Boolean(this._baseConfig.admin_control_only);

    this._config = {
      ...deepClone(this._baseConfig),
      ...sanitizedLocal,
      admin_lock: baseLock,
      admin_control_only: effectiveAdminOnly,
      type: `custom:${CARD_TAG}`,
      card_id: resolvedCardId,
    };

    this._syncDefaultSpeakerFromConfig();

    if (!this._domBuilt) {
      this._buildShadowDOM();
    }

    if (this.isConnected) {
      this._pickerPreviewMode = this._isInsideCardPicker();
      this.dataset.pickerPreview = String(this._pickerPreviewMode);
      if (this._pickerPreviewMode) {
        this._applyPickerPreviewMode();
      } else {
        this._applyConfigToView();
        this._hydrateUserConfigFromHass();
        this._ensureBackendSubscription();
        this._maybeSyncYamlGlobalSettings();
      }
    }

    const liveEditor = this.shadowRoot?.querySelector('[data-role="live-editor"]');
    if (liveEditor && typeof liveEditor.setConfig === "function") {
      liveEditor.dataset.yamlSlotId = this._resolveYamlSlotId() || "";
      liveEditor.dataset.baseSig = this._baseSig || "";
      liveEditor.setConfig(this._config);
    }
  }

  _getMediaPlayerSignature(hass) {
    if (!hass || typeof hass !== "object") return "";
    const localeKey = `${hass.locale?.language || hass.language || ""}|${
      hass.selectedTheme?.theme || ""
    }`;
    const states = hass.states;
    if (!states || typeof states !== "object") return localeKey;
    const mpKeys = [];
    for (const key in states) {
      if (key.startsWith("media_player.")) {
        mpKeys.push(key);
      }
    }
    mpKeys.sort();
    const parts = [localeKey];
    for (const key of mpKeys) {
      const st = states[key];
      parts.push(
        `${key}:${st?.state || ""}:${st?.attributes?.friendly_name || ""}:${
          st?.attributes?.icon || ""
        }`
      );
    }
    return parts.join("|");
  }

  set hass(hass) {
    const prevHass = this._hass;
    this._hass = hass;
    const liveEditor = this.shadowRoot?.querySelector('[data-role="live-editor"]');
    if (liveEditor) {
      liveEditor.hass = hass;
    }
    if (!this.isConnected || this._pickerPreviewMode) {
      return;
    }

    const themeChanged =
      !prevHass ||
      prevHass.selectedTheme !== hass?.selectedTheme ||
      prevHass.themes?.darkMode !== hass?.themes?.darkMode;
    if (themeChanged) {
      this._cachedThemeColors = this._readThemeColors();
    }

    const userChanged =
      !prevHass ||
      prevHass.user?.id !== hass?.user?.id ||
      prevHass.user?.is_admin !== hass?.user?.is_admin;
    if (userChanged) {
      this._syncAdminLockUi();
      this._hydrateUserConfigFromHass();
      this._syncControlsFromStation();
      this._maybeSyncYamlGlobalSettings();
    }

    const mpInputsChanged =
      !prevHass ||
      prevHass.states !== hass?.states ||
      prevHass.locale !== hass?.locale ||
      prevHass.language !== hass?.language ||
      prevHass.selectedTheme !== hass?.selectedTheme;
    if (mpInputsChanged) {
      const mpSig = this._getMediaPlayerSignature(hass);
      if (mpSig !== this._lastMediaPlayerSig) {
        this._lastMediaPlayerSig = mpSig;
        this._syncViewModeHaPickers();
        this._renderSubscriberChips();
      }
    }

    if (this._wsConnRef && hass?.connection && this._wsConnRef !== hass.connection) {
      this._teardownBackendSubscription();
    }

    const statusObj = hass?.states?.["sensor.aether_piano_status"];
    if (statusObj && prevHass?.states?.["sensor.aether_piano_status"] !== statusObj) {
      if (!this._backendHydrated) {
        this._syncFromFallbackEntities();
      } else {
        const sensorBroadcasting =
          statusObj.state === "playing" || statusObj.state === "buffering";
        const sensorSubCount = Number(statusObj.attributes?.subscriber_count) || 0;
        if (
          sensorBroadcasting !== Boolean(this._piano?.is_broadcasting) ||
          sensorSubCount !== Number(this._piano?.subscriber_count || 0)
        ) {
          this._syncFromFallbackEntities();
          this._refreshBackendState();
        }
      }
    }

    this._ensureBackendSubscription();

    if (this._domBuilt && String(this._isFullHeightActive()) !== this.dataset.fullscreen) {
      this._handleViewportEnvironmentChange();
    }
  }

  get hass() {
    return this._hass;
  }

  getCardSize() {
    const liveH =
      this.isConnected && !this._pickerPreviewMode
        ? this.getBoundingClientRect().height
        : 0;
    const h = liveH >= 180 ? liveH : this._getCardHeight();
    return Math.max(1, Math.round(h / 50));
  }

  getGridOptions() {
    return {
      columns: 12,
      min_columns: 6,
      rows: 10,
      min_rows: 5,
    };
  }

  connectedCallback() {
    if (!this._domBuilt) {
      this._buildShadowDOM();
    }

    this._pickerPreviewMode = this._isInsideCardPicker();
    this.dataset.pickerPreview = String(this._pickerPreviewMode);

    if (this._pickerPreviewMode) {
      this._applyPickerPreviewMode();
      return;
    }

    if ((this._editPreview || this._isInsideEditDialog()) && this._baseConfig) {
      this._localOverrideUpdatedAt = 0;
      this._config = deepClone(this._baseConfig);
      this._syncDefaultSpeakerFromConfig();
    }

    this._warmViewModeHaSelector();
    this._setupResizeObserver();
    this._applyConfigToView();
    this._syncViewModeHaPickers();
    this._syncControlsFromStation();
    if (typeof document === "undefined" || !document.hidden) {
      this._startAnimationLoop();
    }
    this._hydrateUserConfigFromHass();
    this._ensureBackendSubscription();
    this._maybeSyncYamlGlobalSettings();

    if (typeof document !== "undefined") {
      document.addEventListener("visibilitychange", this._boundVisibilityChange);
    }
    if (typeof window !== "undefined") {
      window.addEventListener("resize", this._boundWindowResize, { passive: true });
      window.requestAnimationFrame(() => {
        if (this.isConnected && !this._pickerPreviewMode) {
          this._handleViewportEnvironmentChange();
        }
      });
      this._postLayoutTimer = setTimeout(() => {
        this._postLayoutTimer = null;
        if (this.isConnected && !this._pickerPreviewMode) {
          this._handleViewportEnvironmentChange();
        }
      }, 150);
    }
  }

  disconnectedCallback() {
    this._stopAnimationLoop();
    this._stopBrowserPreview();
    this._teardownBackendSubscription();
    this._closeInfoPopover();
    this._closePctEditor();
    this._closePresetModal();
    for (const dlg of this.shadowRoot?.querySelectorAll("dialog[open]") || []) {
      try {
        dlg.close();
      } catch (_) {}
    }
    for (const selEl of this.shadowRoot?.querySelectorAll("select") || []) {
      if (selEl._blurTimer) {
        clearTimeout(selEl._blurTimer);
        selEl._blurTimer = null;
      }
      selEl._isInteracting = false;
      selEl._pendingOptionSync = false;
    }
    this._pendingHaptics.clear();
    if (this._holdTimer) {
      clearTimeout(this._holdTimer);
      this._holdTimer = null;
    }
    if (this._pianoDebounceTimer) {
      clearTimeout(this._pianoDebounceTimer);
      this._pianoDebounceTimer = null;
    }
    if (typeof document !== "undefined") {
      document.removeEventListener("visibilitychange", this._boundVisibilityChange);
    }
    if (typeof window !== "undefined") {
      window.removeEventListener("resize", this._boundWindowResize);
    }
    if (this._postLayoutTimer) {
      clearTimeout(this._postLayoutTimer);
      this._postLayoutTimer = null;
    }
    if (this._resizeObserver) {
      this._resizeObserver.disconnect();
      this._resizeObserver = null;
    }
    if (this._saveDebounceTimer) {
      clearTimeout(this._saveDebounceTimer);
      this._saveDebounceTimer = null;
      this._persistUserConfigOverride();
    }
    if (this.shadowRoot) {
      for (const slot of this.shadowRoot.querySelectorAll("[data-picker-slot-for]")) {
        if (slot._blurTimer) {
          clearTimeout(slot._blurTimer);
          slot._blurTimer = null;
        }
        slot._isInteracting = false;
        slot._pendingHassSync = false;
        slot._lastSig = undefined;
        if (slot.dataset.pickerMode === "ha-selector") {
          slot.replaceChildren();
          delete slot.dataset.pickerMode;
        }
      }
    }
  }

  _handleVisibilityChange() {
    if (!this.isConnected || this._pickerPreviewMode) return;
    if (typeof document !== "undefined" && document.hidden) {
      this._stopAnimationLoop();
      if (this._previewPlaying || this._previewLoading) {
        this._stopBrowserPreview();
      }
    } else {
      this._lastTimestamp = performance.now();
      this._startAnimationLoop();
      this._refreshBackendState();
    }
  }

  /* -------------- Companion App 7-Intent Haptics (`10-ha-cards.md` #7) ----- */

  _haptic(type) {
    if (this._config?.haptics === false) return;
    if (this._pickerPreviewMode) return;
    if (typeof document !== "undefined" && document.hidden) return;
    if (!HAPTIC_TYPES.has(type)) return;

    const now =
      typeof performance !== "undefined" && typeof performance.now === "function"
        ? performance.now()
        : Date.now();
    if (type === "selection") {
      if (now - this._lastSelectionHaptic < HAPTIC_SELECTION_THROTTLE_MS) return;
      this._lastSelectionHaptic = now;
    }
    window.dispatchEvent(new CustomEvent("haptic", { detail: type }));
  }

  _initHaptics() {
    if (this._hapticsBound || !this.shadowRoot) return;
    this._hapticsBound = true;
    this.shadowRoot.addEventListener(
      "click",
      (e) => {
        if (e.__forgeHapticHandled) return;
        const path = typeof e.composedPath === "function" ? e.composedPath() : [];
        const el = path.find(
          (n) => n instanceof HTMLElement && n.dataset && typeof n.dataset.haptic === "string"
        );
        if (
          !el ||
          el.disabled ||
          el.getAttribute("aria-disabled") === "true" ||
          el.dataset.disabled === "true"
        ) {
          return;
        }
        e.__forgeHapticHandled = true;
        this._haptic(el.dataset.haptic);
      },
      { capture: true }
    );
  }

  _expectHapticConfirmation(key = "default") {
    this._pendingHaptics.set(key, Date.now() + HAPTIC_CONFIRM_WINDOW_MS);
  }

  _confirmPendingHaptic(key = "default", type = "success") {
    const exp = this._pendingHaptics.get(key);
    if (!exp) return;
    this._pendingHaptics.delete(key);
    if (Date.now() <= exp) {
      this._haptic(type);
    }
  }

  /* -------------- Panel / Cast / Card Picker Environment Detection --------- */

  _walkComposedAncestors(cb) {
    let node = this.parentNode;
    while (node) {
      if (cb(node) === true) return true;
      if (node.parentNode) {
        node = node.parentNode;
      } else if (node instanceof ShadowRoot && node.host) {
        node = node.host;
      } else {
        break;
      }
    }
    return false;
  }

  _isInsideCardPicker() {
    return this._walkComposedAncestors((node) => {
      const tag = node.tagName ? node.tagName.toLowerCase() : "";
      if (
        tag === "hui-card-picker" ||
        tag === "hui-card-preview" ||
        tag.endsWith("-card-picker")
      ) {
        if (tag === "hui-card-preview") {
          return !this._isInsideEditDialog();
        }
        return true;
      }
      return false;
    });
  }

  _isInsideEditDialog() {
    return this._walkComposedAncestors((node) => {
      const tag = node.tagName ? node.tagName.toLowerCase() : "";
      return tag === "hui-dialog-edit-card" || tag === "hui-card-element-editor";
    });
  }

  _isPanelOrCastContext() {
    if (this._isPanel) return true;
    const ua = (typeof navigator !== "undefined" && navigator.userAgent) || "";
    if (/CrKey|Fuchsia/i.test(ua)) return true;
    return this._walkComposedAncestors((node) => {
      const tag = node.tagName ? node.tagName.toLowerCase() : "";
      return tag === "hui-panel-view" || tag === "hc-main" || tag === "hc-lovelace";
    });
  }

  _isFullHeightActive() {
    if (this._pickerPreviewMode) return false;
    if (this._editPreview || this._isInsideEditDialog()) return false;
    const mode = this._config?.height_mode || "auto";
    if (mode === "fullscreen") return true;
    if (mode === "fixed") return false;
    return this._isPanelOrCastContext();
  }

  _getCardHeight() {
    return clampNum(this._config?.card_height ?? DEFAULT_CONFIG.card_height, 420, 980);
  }

  _applyPickerPreviewMode() {
    this._stopAnimationLoop();
    this._stopBrowserPreview();
    this._teardownBackendSubscription();
    this.dataset.pickerPreview = "true";
    this.dataset.fullscreen = "false";
    this.dataset.autoGrow = "false";
    const pickerTitle = this.shadowRoot?.querySelector('[data-role="picker-title"]');
    if (pickerTitle) {
      pickerTitle.textContent = this._config?.title || CARD_TITLE;
    }
  }

  _applyFullscreenHeight(viewport) {
    if (!viewport) return;
    const drawerFocused =
      this._drawerOpen &&
      Boolean(
        this.shadowRoot?.querySelector('[data-role="settings-drawer"]:focus-within')
      );
    const modalFocused = Boolean(
      this.shadowRoot?.querySelector("dialog[open]:focus-within")
    );
    if (drawerFocused || modalFocused) return;

    const full = this._isFullHeightActive();
    const fixedMode = (this._config?.height_mode || "auto") === "fixed";
    this.dataset.fullscreen = String(full);
    this.dataset.autoGrow = String(!full && !fixedMode);

    if (full) {
      const top = Math.max(0, this.getBoundingClientRect().top);
      const winH = (typeof window !== "undefined" && window.innerHeight) || 800;
      const targetH = Math.max(460, Math.floor(winH - top));
      viewport.style.height = `${targetH}px`;
      viewport.style.minHeight = `${targetH}px`;
    } else if (fixedMode) {
      const h = this._getCardHeight();
      viewport.style.height = `${h}px`;
      viewport.style.minHeight = `${h}px`;
    } else {
      viewport.style.height = "auto";
      viewport.style.minHeight = "0px";
    }
  }

  _handleViewportEnvironmentChange() {
    if (!this._domBuilt || this._pickerPreviewMode) return;
    const viewport = this.shadowRoot?.querySelector('[data-role="viewport"]');
    this._applyFullscreenHeight(viewport);
    if (typeof this._resizeCanvasNow === "function") {
      this._resizeCanvasNow();
    }
  }

  _syncAdminLockUi() {
    if (!this._domBuilt) return;
    const isAdmin = this._hass?.user?.is_admin === true;
    const isLocked = this._isEffectiveAdminLocked();
    const hasUserSettings = USER_SCOPED_KEYS.size > 0;
    const hideGear = Boolean(this._hass) && isLocked && !isAdmin && !hasUserSettings;

    const gearBtn = this.shadowRoot?.querySelector('[data-role="settings-gear"]');
    if (gearBtn) {
      gearBtn.hidden = hideGear;
    }
    if (hideGear && this._drawerOpen) {
      this._toggleDrawer(false);
    }

    const liveEditor = this.shadowRoot?.querySelector('[data-role="live-editor"]');
    if (liveEditor && typeof liveEditor._syncAdminVisibility === "function") {
      liveEditor._syncAdminVisibility();
    }
  }

  /* -------------- View-Mode Native Speaker Picker & Timer Select ----------- */

  _warmViewModeHaSelector() {
    if (typeof customElements === "undefined") return;
    if (customElements.get("ha-selector")) {
      if (this.isConnected && !this._pickerPreviewMode && this._domBuilt) {
        this._syncViewModeHaPickers();
      }
      return;
    }
    if (!this._waitingForViewHaSelector && typeof customElements.whenDefined === "function") {
      this._waitingForViewHaSelector = true;
      customElements
        .whenDefined("ha-selector")
        .then(() => {
          this._waitingForViewHaSelector = false;
          if (this.isConnected && !this._pickerPreviewMode && this._domBuilt) {
            this._syncViewModeHaPickers();
          }
        })
        .catch(() => {
          this._waitingForViewHaSelector = false;
        });
    }
    if (this._warmingHaSelector) return;
    this._warmingHaSelector = true;
    ensureHaSelectorLoaded()
      .then((loaded) => {
        this._warmingHaSelector = false;
        if (loaded && this.isConnected && !this._pickerPreviewMode && this._domBuilt) {
          this._syncViewModeHaPickers();
        }
      })
      .catch(() => {
        this._warmingHaSelector = false;
      });
  }

  _bindViewPickerGuard(slotEl) {
    if (!slotEl || slotEl._guardBound) return;
    slotEl._guardBound = true;
    slotEl._isInteracting = false;
    slotEl._blurTimer = null;

    const markActive = () => {
      if (slotEl._blurTimer) {
        clearTimeout(slotEl._blurTimer);
        slotEl._blurTimer = null;
      }
      slotEl._isInteracting = true;
    };

    const scheduleRelease = () => {
      if (slotEl._blurTimer) clearTimeout(slotEl._blurTimer);
      slotEl._blurTimer = setTimeout(() => {
        slotEl._blurTimer = null;
        const stillFocused =
          (typeof slotEl.matches === "function" && slotEl.matches(":focus-within")) ||
          (this.shadowRoot?.activeElement && slotEl.contains(this.shadowRoot.activeElement));
        if (!stillFocused) {
          slotEl._isInteracting = false;
          if (slotEl._pendingHassSync && this.isConnected && !this._pickerPreviewMode) {
            slotEl._pendingHassSync = false;
            this._syncSpeakerPickerSlot();
          }
        }
      }, 260);
    };

    slotEl.addEventListener("pointerdown", markActive, { passive: true });
    slotEl.addEventListener("touchstart", markActive, { passive: true });
    slotEl.addEventListener("focusin", markActive);
    slotEl.addEventListener("focusout", scheduleRelease);
  }

  _isViewPickerBusy(slotEl) {
    if (!slotEl) return false;
    if (slotEl._isInteracting) return true;
    if (typeof slotEl.matches === "function" && slotEl.matches(":focus-within")) return true;
    const active = this.shadowRoot?.activeElement;
    return Boolean(active && slotEl.contains(active));
  }

  _bindSelectGuard(selectEl, onIdleFlush = null) {
    if (!selectEl || selectEl._guardBound) return;
    selectEl._guardBound = true;
    selectEl._isInteracting = false;
    selectEl._blurTimer = null;

    const markActive = () => {
      if (selectEl._blurTimer) {
        clearTimeout(selectEl._blurTimer);
        selectEl._blurTimer = null;
      }
      selectEl._isInteracting = true;
    };

    const scheduleRelease = () => {
      if (selectEl._blurTimer) clearTimeout(selectEl._blurTimer);
      selectEl._blurTimer = setTimeout(() => {
        selectEl._blurTimer = null;
        const stillFocused =
          (typeof selectEl.matches === "function" && selectEl.matches(":focus-within")) ||
          this.shadowRoot?.activeElement === selectEl;
        if (!stillFocused) {
          selectEl._isInteracting = false;
          if (selectEl._pendingOptionSync && this.isConnected && !this._pickerPreviewMode) {
            selectEl._pendingOptionSync = false;
            if (typeof onIdleFlush === "function") onIdleFlush();
          }
        }
      }, 260);
    };

    selectEl.addEventListener("pointerdown", markActive, { passive: true });
    selectEl.addEventListener("touchstart", markActive, { passive: true });
    selectEl.addEventListener("focusin", markActive);
    selectEl.addEventListener("focusout", scheduleRelease);
  }

  _isSelectBusy(selectEl) {
    if (!selectEl) return false;
    if (selectEl._isInteracting) return true;
    if (typeof selectEl.matches === "function" && selectEl.matches(":focus-within")) return true;
    return this.shadowRoot?.activeElement === selectEl;
  }

  _resolveAutoDefaultSpeaker() {
    if (this._selectedSpeaker) return this._selectedSpeaker;
    const savedTargets = Array.isArray(this._piano?.target_speakers)
      ? this._piano.target_speakers
      : [];
    if (savedTargets.length > 0) {
      this._selectedSpeaker = savedTargets[0];
      return this._selectedSpeaker;
    }
    const configured = String(this._config?.default_speaker || "").trim();
    if (configured) {
      this._selectedSpeaker = configured;
      return this._selectedSpeaker;
    }
    const states = this._hass?.states || {};
    const firstMp = Object.keys(states)
      .filter(
        (k) =>
          k.startsWith("media_player.") &&
          states[k]?.state !== "unavailable" &&
          states[k]?.state !== "unknown"
      )
      .sort()[0];
    if (firstMp) {
      this._selectedSpeaker = firstMp;
      return firstMp;
    }
    return "";
  }

  _syncSpeakerPickerSlot() {
    const slotEl = this.shadowRoot?.querySelector('[data-picker-slot-for="speaker"]');
    if (!slotEl) return;
    this._bindViewPickerGuard(slotEl);

    const curSpeaker = this._resolveAutoDefaultSpeaker();
    const locked = this._isControlLockedForCaller();
    const useHaSelector =
      hasLiveHaSelectorHass(this, this._hass) &&
      typeof customElements !== "undefined" &&
      Boolean(customElements.get("ha-selector"));
    const desiredMode = useHaSelector ? "ha-selector" : "fallback-select";
    const mpSig = this._getMediaPlayerSignature(this._hass);

    if (slotEl.dataset.pickerMode !== desiredMode) {
      if (slotEl.dataset.pickerMode && this._isViewPickerBusy(slotEl)) {
        slotEl._pendingHassSync = true;
        return;
      }
      slotEl.replaceChildren();
      slotEl.dataset.pickerMode = desiredMode;
      slotEl._lastSig = undefined;

      if (useHaSelector) {
        const sel = document.createElement("ha-selector");
        sel.dataset.role = "speaker-ha-selector";
        sel.dataset.haSelectorKind = "entity";
        sel.hass = this._hass;
        sel.label = "";
        sel.required = false;
        sel.disabled = locked;
        sel.selector = MEDIA_PLAYER_ENTITY_SELECTOR;
        sel.value = curSpeaker;
        slotEl._lastSig = mpSig;
        sel.addEventListener("value-changed", (ev) => {
          ev.stopPropagation();
          const nextVal =
            typeof ev.detail?.value === "string" ? ev.detail.value.trim() : "";
          if (nextVal !== this._selectedSpeaker) {
            this._haptic("selection");
            this._userPickedSpeaker = true;
            this._selectedSpeaker = nextVal;
            if (nextVal) {
              this._queuePianoPatch({ target_speakers: [nextVal] });
            }
          }
        });
        slotEl.appendChild(sel);
        return;
      }

      const fallback = document.createElement("select");
      fallback.className = "compact-select";
      fallback.dataset.role = "speaker-fallback-select";
      fallback.setAttribute("aria-label", "Target Media Player Speaker");
      fallback.disabled = locked;
      fallback.addEventListener("change", () => {
        this._haptic("selection");
        this._userPickedSpeaker = true;
        this._selectedSpeaker = fallback.value;
        if (fallback.value) {
          this._queuePianoPatch({ target_speakers: [fallback.value] });
        }
      });
      slotEl.appendChild(fallback);
    }

    const haSel = slotEl.querySelector("ha-selector");
    if (haSel && hasLiveHaSelectorHass(this, this._hass)) {
      haSel.disabled = locked;
      if (!this._isViewPickerBusy(slotEl)) {
        if (!haSel.hass || slotEl._lastSig !== mpSig) {
          haSel.hass = this._hass;
          slotEl._lastSig = mpSig;
        }
        if (String(haSel.value ?? "") !== curSpeaker) {
          haSel.value = curSpeaker;
        }
      } else if (slotEl._lastSig !== mpSig) {
        slotEl._pendingHassSync = true;
      }
      return;
    }

    const fbSel = slotEl.querySelector("select");
    if (fbSel) {
      fbSel.disabled = locked;
      if (this._isViewPickerBusy(slotEl)) {
        if (slotEl._lastSig !== mpSig) slotEl._pendingHassSync = true;
        return;
      }
      if (slotEl._lastSig !== mpSig || fbSel.options.length === 0) {
        const states = this._hass?.states || {};
        const mpIds = Object.keys(states)
          .filter((entId) => entId.startsWith("media_player."))
          .sort();
        const opts = [];
        if (mpIds.length === 0) {
          const placeholder = document.createElement("option");
          placeholder.value = curSpeaker || "";
          placeholder.textContent = curSpeaker || "No media_player detected";
          opts.push(placeholder);
        } else {
          const seen = new Set();
          for (const entId of mpIds) {
            seen.add(entId);
            const opt = document.createElement("option");
            opt.value = entId;
            opt.textContent = formatHaEntityName(this._hass, states[entId], entId);
            opts.push(opt);
          }
          if (curSpeaker && !seen.has(curSpeaker)) {
            const extra = document.createElement("option");
            extra.value = curSpeaker;
            extra.textContent = curSpeaker;
            opts.push(extra);
          }
        }
        fbSel.replaceChildren(...opts);
        slotEl._lastSig = mpSig;
      }
      fbSel.value = curSpeaker;
    }
  }

  _syncDurationSelect() {
    const sel = this.shadowRoot?.querySelector('[data-role="duration-select"]');
    if (!sel) return;
    sel.disabled = this._isControlLockedForCaller();
    if (this.shadowRoot?.activeElement !== sel) {
      sel.value = String(this._selectedDuration || "0");
    }
  }

  _syncViewModeHaPickers() {
    if (!this._domBuilt || this._pickerPreviewMode) return;
    this._syncSpeakerPickerSlot();
    this._syncDurationSelect();
  }

  /* -------------- Browser / Companion App Headphone Preview ---------------- */

  _syncPreviewButtonUi() {
    if (!this._domBuilt) return;
    const btn = this.shadowRoot?.querySelector('[data-role="preview-btn"]');
    const icon = this.shadowRoot?.querySelector('[data-role="preview-icon"]');
    if (!btn || !icon) return;

    const active = Boolean(this._previewPlaying || this._previewLoading);
    btn.setAttribute("aria-pressed", String(active));
    btn.dataset.playing = String(active);
    icon.setAttribute("icon", active ? "mdi:stop" : "mdi:headphones");
    const labelText = active
      ? "Stop Local Browser Recital Preview"
      : "Audition Solo Piano Recital in Browser / Companion App";
    btn.title = labelText;
    btn.setAttribute("aria-label", labelText);
  }

  _revokePreviewBlobUrl() {
    if (
      this._previewBlobUrl &&
      typeof URL !== "undefined" &&
      typeof URL.revokeObjectURL === "function"
    ) {
      try {
        URL.revokeObjectURL(this._previewBlobUrl);
      } catch (_) {}
    }
    this._previewBlobUrl = "";
  }

  _stopBrowserPreview() {
    this._previewReqToken += 1;
    this._previewLoading = false;
    this._previewPlaying = false;
    if (this._previewAudio) {
      try {
        this._previewAudio.pause();
        this._previewAudio.removeAttribute("src");
        this._previewAudio.load();
      } catch (_) {}
      this._previewAudio = null;
    }
    this._revokePreviewBlobUrl();
    this._syncPreviewButtonUi();
  }

  _primeAudioElementFromGesture() {
    if (typeof Audio !== "function") return null;
    let audio = this._previewAudio;
    if (!audio) {
      try {
        audio = new Audio();
        audio.preload = "auto";
        audio.loop = true;
        audio.playsInline = true;
        this._previewAudio = audio;
      } catch (_) {
        return null;
      }
    }
    try {
      audio.src = SILENT_UNLOCK_WAV_URI;
      const playPromise = audio.play();
      if (playPromise && typeof playPromise.catch === "function") {
        playPromise.catch(() => {});
      }
    } catch (_) {}
    return audio;
  }

  async _fetchPreviewBlobOrSignedUrl(resolvedUrl) {
    if (
      typeof fetch === "function" &&
      typeof URL !== "undefined" &&
      typeof URL.createObjectURL === "function" &&
      resolvedUrl &&
      !/^(?:blob:|data:)/i.test(resolvedUrl)
    ) {
      try {
        const wavResp = await fetch(resolvedUrl, { credentials: "same-origin" });
        if (wavResp.ok) {
          const blob = await wavResp.blob();
          if (blob && blob.size > 44) {
            const blobUrl = URL.createObjectURL(blob);
            return { playUrl: blobUrl, blobUrl };
          }
        }
      } catch (_) {}
    }
    return { playUrl: resolvedUrl, blobUrl: "" };
  }

  async _toggleBrowserPreview() {
    if (this._isControlLockedForCaller()) {
      this._haptic("failure");
      this._setNotice("Recital controls are restricted to Home Assistant Admins.", "warning");
      return;
    }
    if (this._previewPlaying || this._previewLoading) {
      this._stopBrowserPreview();
      this._setNotice("Headphone preview stopped.", "info");
      return;
    }
    if (!this._hass || typeof this._hass.callWS !== "function") {
      this._setNotice("Home Assistant connection unavailable.", "warning");
      return;
    }

    const reqToken = ++this._previewReqToken;
    this._previewLoading = true;
    this._syncPreviewButtonUi();
    this._setNotice("Synthesizing 14s pure-NumPy solo piano preview...", "info");
    const audio = this._primeAudioElementFromGesture();

    try {
      const res = await this._hass.callWS({
        type: `${INTEGRATION_DOMAIN}/mutate`,
        action: "create_preview",
        payload: {},
        op_id: `${CARD_PREFIX}_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
      });
      if (reqToken !== this._previewReqToken || !this.isConnected) return;
      if (res?.state) {
        this._applyBackendPayload(res.state);
      }

      const p = res?.meta?.preview || {};
      const rawUrl = p.preview_url || res?.meta?.preview_url || "";
      const resolvedUrl = resolveSignedEndpointUrl(rawUrl, this._hass);
      const { playUrl, blobUrl } = await this._fetchPreviewBlobOrSignedUrl(resolvedUrl);

      if (reqToken !== this._previewReqToken || !this.isConnected) {
        if (blobUrl) {
          try {
            URL.revokeObjectURL(blobUrl);
          } catch (_) {}
        }
        return;
      }

      this._revokePreviewBlobUrl();
      this._previewBlobUrl = blobUrl;

      let audioStarted = false;
      if (audio && playUrl) {
        try {
          audio.pause();
          audio.loop = true;
          audio.src = playUrl;
          await audio.play();
          if (reqToken !== this._previewReqToken || !this.isConnected) {
            this._stopBrowserPreview();
            return;
          }
          audioStarted = true;
        } catch (_) {
          audioStarted = false;
        }
      }

      this._previewLoading = false;
      this._previewPlaying = audioStarted;
      if (!audioStarted && this._previewAudio) {
        this._stopBrowserPreview();
      } else {
        this._syncPreviewButtonUi();
      }

      const chars = Array.isArray(p.characters) && p.characters.length > 0
        ? p.characters
        : [p.character || "nocturne"];
      const formLabel =
        chars.length > 1
          ? `${chars.length}-Persona Hand-Off`
          : CHARACTER_CHOICES.find((c) => c.value === chars[0])?.label || "Nocturne";
      const keyLabel = p.key || this._piano?.current_key || "Db Major";
      const dynLabel = p.dynamic_mode === "nighttime" ? "Night Clamp" : "Daytime";

      this._setNotice(
        audioStarted
          ? `Previewing · ${formLabel} · ${keyLabel} · ${dynLabel}`
          : `Preview Ready · ${formLabel} · ${keyLabel} · ${dynLabel}`,
        audioStarted ? "success" : "info"
      );
    } catch (err) {
      if (reqToken === this._previewReqToken) {
        this._stopBrowserPreview();
        this._haptic("failure");
        this._setNotice(err?.message || "Unable to synthesize preview clip.", "error");
      }
    }
  }

  async _refreshActiveBrowserPreview() {
    if (!this._previewPlaying || !this._previewAudio || !this._hass?.callWS) return;
    const reqToken = ++this._previewReqToken;
    try {
      const res = await this._hass.callWS({
        type: `${INTEGRATION_DOMAIN}/mutate`,
        action: "create_preview",
        payload: {},
        op_id: `${CARD_PREFIX}_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
      });
      if (reqToken !== this._previewReqToken || !this._previewPlaying || !this._previewAudio) {
        return;
      }
      const p = res?.meta?.preview || {};
      const rawUrl = p.preview_url || res?.meta?.preview_url || "";
      const resolvedUrl = resolveSignedEndpointUrl(rawUrl, this._hass);
      if (!resolvedUrl) return;

      const { playUrl, blobUrl } = await this._fetchPreviewBlobOrSignedUrl(resolvedUrl);
      if (reqToken !== this._previewReqToken || !this._previewPlaying || !this._previewAudio) {
        if (blobUrl) {
          try {
            URL.revokeObjectURL(blobUrl);
          } catch (_) {}
        }
        return;
      }

      const prevTime = Number(this._previewAudio.currentTime) || 0;
      const oldBlob = this._previewBlobUrl;
      this._previewBlobUrl = blobUrl;

      this._previewAudio.src = playUrl;
      this._previewAudio.loop = true;
      if (prevTime > 0.35) {
        const restoreOffset = () => {
          try {
            const dur = Number(this._previewAudio?.duration) || 0;
            if (this._previewAudio && Number.isFinite(dur) && dur > 1.0) {
              this._previewAudio.currentTime = prevTime % dur;
            }
          } catch (_) {}
        };
        this._previewAudio.addEventListener("loadedmetadata", restoreOffset, { once: true });
      }
      await this._previewAudio.play();
      if (oldBlob && oldBlob !== blobUrl) {
        try {
          URL.revokeObjectURL(oldBlob);
        } catch (_) {}
      }
    } catch (_) {}
  }

  /* -------------- Backend Integration WS Sync & Mutations ------------------ */

  _ensureBackendSubscription() {
    if (
      !this.isConnected ||
      this._pickerPreviewMode ||
      this._wsUnsub ||
      this._wsSubscribing ||
      !this._hass
    ) {
      return;
    }

    const conn = this._hass.connection;
    if (conn && typeof conn.subscribeMessage === "function") {
      this._wsSubscribing = true;
      this._wsConnRef = conn;
      Promise.resolve(
        conn.subscribeMessage(
          (payload) => {
            this._applyBackendPayload(payload);
          },
          { type: `${INTEGRATION_DOMAIN}/subscribe` }
        )
      )
        .then((unsub) => {
          this._wsSubscribing = false;
          if (!this.isConnected || this._pickerPreviewMode) {
            this._wsConnRef = null;
            if (typeof unsub === "function") {
              Promise.resolve(unsub()).catch(() => {});
            }
            return;
          }
          this._wsUnsub = unsub;
        })
        .catch(() => {
          this._wsSubscribing = false;
          this._wsConnRef = null;
          this._refreshBackendState();
        });
      return;
    }

    if (!this._backendHydrated && typeof this._hass.callWS === "function") {
      this._refreshBackendState();
    }
  }

  async _refreshBackendState() {
    if (!this._hass || typeof this._hass.callWS !== "function") return;
    try {
      const state = await this._hass.callWS({ type: `${INTEGRATION_DOMAIN}/get_state` });
      if (state && typeof state === "object" && state.piano) {
        this._applyBackendPayload(state);
      }
    } catch (_) {
      this._syncFromFallbackEntities();
    }
  }

  _teardownBackendSubscription() {
    this._wsSubscribing = false;
    this._wsConnRef = null;
    if (this._wsUnsub) {
      const fn = this._wsUnsub;
      this._wsUnsub = null;
      Promise.resolve(fn()).catch(() => {});
    }
  }

  _getActivePresetObject(piano = this._piano) {
    const st = piano || DEFAULT_PIANO_STATE;
    const presets = normalizePresetsList(st.presets);
    const activeId = String(st.active_preset_id || DEFAULT_PRESET_ID).trim();
    return presets.find((p) => p.id === activeId) || presets[0];
  }

  _recomputePianoPresetState(piano) {
    const st = piano || this._piano;
    if (!st) return;
    st.presets = normalizePresetsList(st.presets);
    const active = st.presets.find((p) => p.id === st.active_preset_id) || st.presets[0];
    st.active_preset_id = active.id;
    st.active_preset_name = active.name;
    st.active_preset_modified = !doesPianoMatchPreset(st, active.settings);
  }

  _syncHaServiceDescriptionsForPresets(presetsList, forceRefresh = false) {
    const sig = normalizePresetsList(presetsList)
      .map((p) => p.name)
      .join("\u0000");
    if (this._lastSyncedServicePresetsSig === undefined && !forceRefresh) {
      this._lastSyncedServicePresetsSig = sig;
      return;
    }
    if (!forceRefresh && sig === this._lastSyncedServicePresetsSig) {
      return;
    }
    const prevSig = this._lastSyncedServicePresetsSig;
    this._lastSyncedServicePresetsSig = sig;
    const srvColl = this._hass?.connection?._srv;
    if (srvColl && typeof srvColl.refresh === "function") {
      Promise.resolve(srvColl.refresh()).catch(() => {
        if (this._lastSyncedServicePresetsSig === sig) {
          this._lastSyncedServicePresetsSig = prevSig;
        }
      });
    }
  }

  _applyBackendPayload(payload) {
    if (!payload || typeof payload !== "object") return;
    let globalAdminChanged = false;
    if (payload.global_settings && typeof payload.global_settings === "object") {
      this._backendHydrated = true;
      const nextGlobalAdminOnly = Boolean(payload.global_settings.admin_control_only);
      globalAdminChanged = nextGlobalAdminOnly !== this._globalAdminOnly;
      this._globalAdminOnly = nextGlobalAdminOnly;
      this._yamlAdminOnlyCards =
        payload.global_settings.yaml_admin_only_cards &&
        typeof payload.global_settings.yaml_admin_only_cards === "object"
          ? deepClone(payload.global_settings.yaml_admin_only_cards)
          : {};
      this._yamlAdminOverrideSigs =
        payload.global_settings.yaml_admin_override_sigs &&
        typeof payload.global_settings.yaml_admin_override_sigs === "object"
          ? deepClone(payload.global_settings.yaml_admin_override_sigs)
          : {};
      if (typeof payload.global_settings.admin_lock === "boolean") {
        this._globalAdminLock = payload.global_settings.admin_lock;
      }
      if (
        !this._editPreview &&
        !(this.isConnected && this._isInsideEditDialog())
      ) {
        const effectiveAdminOnly = Boolean(
          nextGlobalAdminOnly || this._isYamlAdminOnlyEffective()
        );
        if (Boolean(this._config?.admin_control_only) !== effectiveAdminOnly) {
          globalAdminChanged = true;
        }
        this._config = {
          ...this._config,
          admin_control_only: effectiveAdminOnly,
        };
        const liveEditor = this.shadowRoot?.querySelector('[data-role="live-editor"]');
        if (liveEditor && typeof liveEditor.setConfig === "function") {
          liveEditor.dataset.yamlSlotId = this._resolveYamlSlotId() || "";
          liveEditor.dataset.baseSig = this._baseSig || "";
          liveEditor.setConfig(this._config);
        }
      }
      this._syncAdminLockUi();
    }

    const incoming = payload.piano;
    if (incoming && typeof incoming === "object") {
      const nextPiano = {
        ...deepClone(DEFAULT_PIANO_STATE),
        ...deepClone(incoming),
      };
      for (const [k, v] of Object.entries(this._pendingPianoPatch)) {
        nextPiano[k] = deepClone(v);
      }
      nextPiano.characters = getActiveCharacters(nextPiano);
      nextPiano.character = nextPiano.characters[0];
      nextPiano.character_weights = getNormalizedCharacterWeights(nextPiano);
      nextPiano.nighttime_enabled = nextPiano.dynamic_mode === "nighttime";
      this._recomputePianoPresetState(nextPiano);

      const wasBroadcasting = Boolean(this._piano?.is_broadcasting);
      this._piano = nextPiano;
      this._backendHydrated = true;
      this._syncHaServiceDescriptionsForPresets(nextPiano.presets);

      if (!wasBroadcasting && nextPiano.is_broadcasting) {
        this._confirmPendingHaptic("start", "success");
        this._confirmPendingHaptic("random", "success");
      }
      this._confirmPendingHaptic("next_phrase", "success");

      if (nextPiano.last_error && nextPiano.last_error !== this._lastShownStationError) {
        this._lastShownStationError = nextPiano.last_error;
        this._setNotice(nextPiano.last_error, "error");
      } else if (!nextPiano.last_error) {
        this._lastShownStationError = "";
      }

      if (!this._userPickedSpeaker && !this._selectedSpeaker) {
        const targets = Array.isArray(nextPiano.target_speakers) ? nextPiano.target_speakers : [];
        if (targets.length > 0) {
          this._selectedSpeaker = targets[0];
        }
      }

      this._syncViewModeHaPickers();
      this._syncControlsFromStation();
      this._maybeSyncYamlGlobalSettings();
    } else if (payload.global_settings && typeof payload.global_settings === "object") {
      if (globalAdminChanged) {
        this._syncViewModeHaPickers();
        this._syncControlsFromStation();
      }
      this._maybeSyncYamlGlobalSettings();
    }
  }

  _syncFromFallbackEntities() {
    const states = this._hass?.states;
    if (!states) return;
    const statusSt = states["sensor.aether_piano_status"];
    if (!statusSt) return;
    const attrs = statusSt.attributes || {};
    const merged = {
      ...deepClone(this._piano),
      status: statusSt.state || "stopped",
      is_broadcasting: statusSt.state === "playing" || statusSt.state === "buffering",
      is_buffering: statusSt.state === "buffering",
      active_preset_id:
        attrs.active_preset_id || this._piano.active_preset_id || DEFAULT_PRESET_ID,
      active_preset_name:
        attrs.active_preset || this._piano.active_preset_name || DEFAULT_PRESET_NAME,
      active_preset_modified:
        typeof attrs.active_preset_modified === "boolean"
          ? attrs.active_preset_modified
          : Boolean(this._piano.active_preset_modified),
      current_key: attrs.current_key || this._piano.current_key,
      subscriber_count: Number(attrs.subscriber_count) || 0,
      buffer_seconds: Number(attrs.buffer_seconds) || 0,
    };
    this._recomputePianoPresetState(merged);
    this._piano = merged;
    this._syncControlsFromStation();
  }

  _queuePianoPatch(patch) {
    if (!patch || typeof patch !== "object") return;
    if (this._isControlLockedForCaller()) {
      this._haptic("failure");
      this._setNotice("Recital controls are locked to Home Assistant Admins.", "warning");
      return;
    }

    const nextLocal = {
      ...deepClone(this._piano),
      ...deepClone(patch),
    };
    if (patch.characters) {
      nextLocal.characters = getActiveCharacters(nextLocal);
      nextLocal.character = nextLocal.characters[0];
    } else if (patch.character) {
      nextLocal.character = patch.character;
      nextLocal.characters = [patch.character];
    }
    nextLocal.character_weights = getNormalizedCharacterWeights(nextLocal);
    nextLocal.nighttime_enabled = nextLocal.dynamic_mode === "nighttime";
    this._recomputePianoPresetState(nextLocal);
    this._piano = nextLocal;

    Object.assign(this._pendingPianoPatch, deepClone(patch));
    this._syncControlsFromStation();

    if (this._pianoDebounceTimer) {
      clearTimeout(this._pianoDebounceTimer);
    }
    this._pianoDebounceTimer = setTimeout(() => {
      this._pianoDebounceTimer = null;
      this._flushPianoPatch();
    }, MIXER_DEBOUNCE_MS);
  }

  async _flushPianoPatch() {
    const patch = this._pendingPianoPatch;
    this._pendingPianoPatch = {};
    if (!patch || Object.keys(patch).length === 0) return;
    if (!this._hass || typeof this._hass.callWS !== "function") return;

    try {
      const res = await this._hass.callWS({
        type: `${INTEGRATION_DOMAIN}/mutate`,
        action: "update_piano",
        payload: patch,
        op_id: `${CARD_PREFIX}_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
      });
      if (res?.state) {
        this._applyBackendPayload(res.state);
      }
      if (this._previewPlaying) {
        this._refreshActiveBrowserPreview();
      }
    } catch (err) {
      this._haptic("failure");
      this._setNotice(err?.message || "Failed to update piano recital settings.", "error");
      this._refreshBackendState();
    }
  }

  async _handlePresetSelectChange(presetId) {
    if (this._isControlLockedForCaller()) {
      this._haptic("failure");
      this._setNotice("Recital controls are locked to Home Assistant Admins.", "warning");
      this._syncControlsFromStation();
      return;
    }

    const presets = normalizePresetsList(this._piano?.presets);
    const chosen = presets.find((p) => p.id === presetId);
    if (!chosen) return;

    if (this._pianoDebounceTimer) {
      clearTimeout(this._pianoDebounceTimer);
      this._pianoDebounceTimer = null;
    }
    this._pendingPianoPatch = {};

    const nextSettings = extractPresetPianoSettings(chosen.settings);
    Object.assign(this._piano, deepClone(nextSettings), {
      nighttime_enabled: nextSettings.dynamic_mode === "nighttime",
      active_preset_id: chosen.id,
      active_preset_name: chosen.name,
      active_preset_modified: false,
      random_mode_active: false,
    });

    this._triggerLayerHighlight(1);
    this._syncControlsFromStation();

    if (!this._hass || typeof this._hass.callWS !== "function") {
      this._setNotice(`Applied preset "${chosen.name}".`, "info");
      return;
    }

    try {
      const res = await this._hass.callWS({
        type: `${INTEGRATION_DOMAIN}/mutate`,
        action: "select_preset",
        payload: { preset_id: chosen.id },
        op_id: `${CARD_PREFIX}_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
      });
      if (res?.state) {
        this._applyBackendPayload(res.state);
      }
      if (this._previewPlaying) {
        this._refreshActiveBrowserPreview();
      } else {
        this._setNotice(`Applied preset "${chosen.name}".`, "info");
      }
    } catch (err) {
      this._haptic("failure");
      this._setNotice(err?.message || "Unable to select preset.", "error");
    }
  }

  async _handleOverwriteCurrentPreset() {
    if (this._isControlLockedForCaller()) {
      this._haptic("failure");
      this._setNotice("Recital controls are locked to Home Assistant Admins.", "warning");
      return;
    }
    const active = this._getActivePresetObject();
    if (!active || active.builtin || active.id === DEFAULT_PRESET_ID) {
      this._haptic("warning");
      this._setNotice("Default preset is read-only — save as a new preset instead.", "warning");
      return;
    }
    if (this._presetActionPending) return;

    if (this._pianoDebounceTimer) {
      clearTimeout(this._pianoDebounceTimer);
      this._pianoDebounceTimer = null;
    }
    const snapshot = extractPresetPianoSettings(this._piano);
    this._pendingPianoPatch = {};
    this._presetActionPending = true;
    this._syncControlsFromStation();

    try {
      if (this._hass && typeof this._hass.callWS === "function") {
        const res = await this._hass.callWS({
          type: `${INTEGRATION_DOMAIN}/mutate`,
          action: "save_preset",
          payload: {
            preset_id: active.id,
            settings: snapshot,
          },
          op_id: `${CARD_PREFIX}_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
        });
        if (res?.state) {
          this._applyBackendPayload(res.state);
        }
      } else {
        this._piano.presets = normalizePresetsList(this._piano.presets).map((p) =>
          p.id === active.id ? { ...p, updated_at: Date.now(), settings: snapshot } : p
        );
        this._recomputePianoPresetState(this._piano);
      }
      this._setNotice(`Saved changes to preset "${active.name}".`, "success");
    } catch (err) {
      this._haptic("failure");
      this._setNotice(err?.message || "Unable to save preset.", "error");
    } finally {
      this._presetActionPending = false;
      this._syncControlsFromStation();
    }
  }

  async _handleDeleteCurrentPreset() {
    if (this._isControlLockedForCaller()) {
      this._haptic("failure");
      this._setNotice("Recital controls are locked to Home Assistant Admins.", "warning");
      return;
    }
    const active = this._getActivePresetObject();
    if (!active || active.builtin || active.id === DEFAULT_PRESET_ID) {
      this._haptic("warning");
      this._setNotice("The Default preset cannot be deleted.", "warning");
      return;
    }
    if (this._presetActionPending) return;

    if (this._pianoDebounceTimer) {
      clearTimeout(this._pianoDebounceTimer);
      this._pianoDebounceTimer = null;
    }
    this._pendingPianoPatch = {};
    this._presetActionPending = true;
    this._syncControlsFromStation();

    try {
      if (this._hass && typeof this._hass.callWS === "function") {
        if (this._lastSyncedServicePresetsSig === undefined) {
          this._syncHaServiceDescriptionsForPresets(this._piano?.presets);
        }
        const res = await this._hass.callWS({
          type: `${INTEGRATION_DOMAIN}/mutate`,
          action: "delete_preset",
          payload: { preset_id: active.id },
          op_id: `${CARD_PREFIX}_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
        });
        if (res?.state) {
          this._applyBackendPayload(res.state);
        } else {
          this._syncHaServiceDescriptionsForPresets(this._piano?.presets, true);
        }
        if (this._previewPlaying) {
          this._refreshActiveBrowserPreview();
        }
      } else {
        const nextPresets = normalizePresetsList(this._piano.presets).filter(
          (p) => p.id !== active.id
        );
        const def = nextPresets[0];
        Object.assign(this._piano, deepClone(def.settings), {
          presets: nextPresets,
          active_preset_id: DEFAULT_PRESET_ID,
          active_preset_name: DEFAULT_PRESET_NAME,
          active_preset_modified: false,
          nighttime_enabled: def.settings.dynamic_mode === "nighttime",
        });
        this._recomputePianoPresetState(this._piano);
      }
      this._setNotice(`Deleted preset "${active.name}" (reverted to Default).`, "info");
    } catch (err) {
      this._haptic("failure");
      this._setNotice(err?.message || "Unable to delete preset.", "error");
    } finally {
      this._presetActionPending = false;
      this._syncControlsFromStation();
    }
  }

  async _invokeAction(action, payload = {}, hapticKey = null) {
    if (this._isControlLockedForCaller()) {
      this._haptic("failure");
      this._setNotice("Recital controls are locked to Home Assistant Admins.", "warning");
      return;
    }
    if (!this._hass || typeof this._hass.callWS !== "function") {
      this._setNotice("Home Assistant connection unavailable.", "warning");
      return;
    }
    if (hapticKey) {
      this._expectHapticConfirmation(hapticKey);
    }

    try {
      const res = await this._hass.callWS({
        type: `${INTEGRATION_DOMAIN}/mutate`,
        action,
        payload,
        op_id: `${CARD_PREFIX}_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
      });
      if (res?.state) {
        this._applyBackendPayload(res.state);
      }
      if (action === "start" || action === "start_speakers" || action === "play") {
        this._confirmPendingHaptic("start", "success");
        const started = res?.meta?.started_speakers || payload.entity_ids || [];
        this._setNotice(
          started.length > 0
            ? `Streaming solo piano to ${started.length} speaker${started.length > 1 ? "s" : ""}.`
            : "Streaming solo classical piano.",
          "success"
        );
      } else if (action === "random" || action === "random_speakers") {
        this._confirmPendingHaptic("random", "success");
        this._setNotice(
          "One-Time Random Recital started (reverts to saved settings on Stop).",
          "success"
        );
      } else if (action === "next_phrase") {
        this._confirmPendingHaptic("next_phrase", "success");
        const activeCount = getActiveCharacters(this._piano).length;
        this._setNotice(
          activeCount > 1
            ? "Composing cadential persona hand-off phrase..."
            : "Composing next classical piano phrase...",
          "info"
        );
        if (this._previewPlaying) {
          this._refreshActiveBrowserPreview();
        }
      } else if (action === "stop" || action === "stop_speakers") {
        this._setNotice("Fading out piano stream cleanly...", "info");
      }
    } catch (err) {
      if (hapticKey) this._pendingHaptics.delete(hapticKey);
      this._haptic("failure");
      this._setNotice(err?.message || `Action '${action}' failed.`, "error");
    }
  }

  _setNotice(text, tone = "info") {
    this._statusNotice = String(text || "");
    this._statusNoticeTone = tone;
    const el = this.shadowRoot?.querySelector('[data-role="status-notice"]');
    if (!el) return;
    if (!this._statusNotice) {
      el.textContent = "";
      el.dataset.empty = "true";
    } else {
      el.textContent = this._statusNotice;
      el.dataset.tone = tone;
      el.dataset.empty = "false";
    }
  }

  /* -------------- Top-Layer Modals: Info Guide & Editable % ---------------- */

  _toggleInfoPopover(topic, anchorEl) {
    if (this._activeInfoTopic === topic && this._activeInfoAnchor === anchorEl) {
      this._closeInfoPopover();
      return;
    }
    this._closePctEditor();
    this._closePresetModal();
    this._openInfoPopover(topic, anchorEl);
  }

  _openInfoPopover(topic, anchorEl) {
    const pop = this.shadowRoot?.querySelector('[data-role="info-popover"]');
    const titleEl = this.shadowRoot?.querySelector('[data-role="info-popover-title"]');
    const bodyEl = this.shadowRoot?.querySelector('[data-role="info-popover-body"]');
    if (!pop || !titleEl || !bodyEl) return;

    if (this._activeInfoAnchor) {
      this._activeInfoAnchor.setAttribute("aria-expanded", "false");
    }
    this._activeInfoTopic = topic;
    this._activeInfoAnchor = anchorEl || null;
    if (this._activeInfoAnchor) {
      this._activeInfoAnchor.setAttribute("aria-expanded", "true");
    }

    const def = buildInfoPopoverDefinition(
      topic,
      this._piano,
      Boolean(this._config?.allow_character_handoffs !== false)
    );
    titleEl.textContent = def.title;

    const itemNodes = [];
    for (const item of def.items) {
      const wrap = document.createElement("div");
      wrap.className = "popover-item";
      const h = document.createElement("div");
      h.className = "popover-item-title";
      h.textContent = item.heading;
      const p = document.createElement("div");
      p.textContent = item.body;
      wrap.append(h, p);
      itemNodes.push(wrap);
    }
    bodyEl.replaceChildren(...itemNodes);

    if (!pop.open && typeof pop.showModal === "function") {
      try {
        pop.showModal();
      } catch (_) {}
    }
  }

  _closeInfoPopover() {
    if (this._activeInfoAnchor) {
      this._activeInfoAnchor.setAttribute("aria-expanded", "false");
    }
    this._activeInfoTopic = null;
    this._activeInfoAnchor = null;
    const pop = this.shadowRoot?.querySelector('[data-role="info-popover"]');
    if (pop?.open && typeof pop.close === "function") {
      try {
        pop.close();
      } catch (_) {}
    }
  }

  _openPctEditor(spec, _anchorEl) {
    if (this._isControlLockedForCaller()) {
      this._haptic("failure");
      this._setNotice("Recital controls are locked to Home Assistant Admins.", "warning");
      return;
    }
    this._closeInfoPopover();
    this._closePresetModal();
    const pop = this.shadowRoot?.querySelector('[data-role="pct-edit-popover"]');
    const titleEl = this.shadowRoot?.querySelector('[data-role="pct-edit-title"]');
    const inputEl = this.shadowRoot?.querySelector('[data-role="pct-edit-input"]');
    const unitEl = this.shadowRoot?.querySelector('[data-role="pct-edit-unit"]');
    if (!pop || !titleEl || !inputEl || !unitEl) return;

    this._pctEditSpec = spec;
    titleEl.textContent = spec.title || "Edit Value";
    inputEl.min = String(spec.min ?? 0);
    inputEl.max = String(spec.max ?? 100);
    inputEl.step = String(spec.step ?? 1);
    inputEl.value = String(spec.current ?? 0);
    unitEl.textContent = spec.unit || "%";

    if (!pop.open && typeof pop.showModal === "function") {
      try {
        pop.showModal();
      } catch (_) {}
    }
    window.requestAnimationFrame(() => {
      try {
        inputEl.focus();
        inputEl.select();
      } catch (_) {}
    });
  }

  _commitPctEditor() {
    const spec = this._pctEditSpec;
    const inputEl = this.shadowRoot?.querySelector('[data-role="pct-edit-input"]');
    if (!spec || !inputEl) {
      this._closePctEditor();
      return;
    }
    const raw = Number(inputEl.value);
    if (!Number.isFinite(raw)) {
      this._haptic("failure");
      return;
    }
    const clamped = clampNum(raw, spec.min ?? 0, spec.max ?? 100);
    const step = Number(spec.step) || 1;
    const rounded =
      step >= 1
        ? Math.round(clamped)
        : Number((Math.round(clamped / step) * step).toFixed(1));
    if (raw < (spec.min ?? 0) || raw > (spec.max ?? 100)) {
      this._haptic("warning");
    } else {
      this._haptic("light");
    }
    if (typeof spec.onSave === "function") {
      spec.onSave(rounded);
    }
    this._closePctEditor();
  }

  _closePctEditor() {
    this._pctEditSpec = null;
    const pop = this.shadowRoot?.querySelector('[data-role="pct-edit-popover"]');
    if (pop?.open && typeof pop.close === "function") {
      try {
        pop.close();
      } catch (_) {}
    }
  }

  _setPresetModalError(message = "") {
    const errEl = this.shadowRoot?.querySelector('[data-role="preset-modal-error"]');
    if (!errEl) return;
    const text = String(message || "").trim();
    errEl.textContent = text;
    errEl.hidden = !text;
  }

  _closePresetModal() {
    this._presetModalMode = null;
    this._presetModalTargetId = null;
    this._setPresetModalError("");
    const dlg = this.shadowRoot?.querySelector('[data-role="preset-form-modal"]');
    if (dlg?.open && typeof dlg.close === "function") {
      try {
        dlg.close();
      } catch (_) {}
    }
  }

  _openPresetModal(mode = "create") {
    if (this._isControlLockedForCaller()) {
      this._haptic("failure");
      this._setNotice("Recital controls are locked to Home Assistant Admins.", "warning");
      return;
    }
    if (this._presetActionPending) return;

    const active = this._getActivePresetObject();
    if (mode === "rename" && (!active || active.builtin || active.id === DEFAULT_PRESET_ID)) {
      this._haptic("warning");
      this._setNotice("The Default preset cannot be renamed.", "warning");
      return;
    }

    this._closeInfoPopover();
    this._closePctEditor();

    const dlg = this.shadowRoot?.querySelector('[data-role="preset-form-modal"]');
    const titleEl = this.shadowRoot?.querySelector('[data-role="preset-modal-title"]');
    const inputEl = this.shadowRoot?.querySelector('[data-role="preset-name-input"]');
    const summaryEl = this.shadowRoot?.querySelector('[data-role="preset-modal-summary"]');
    const saveBtn = this.shadowRoot?.querySelector('[data-role="preset-modal-save"]');
    if (!dlg || !titleEl || !inputEl || !summaryEl) return;

    this._presetModalMode = mode;
    this._presetModalTargetId = mode === "rename" ? active.id : null;
    this._setPresetModalError("");

    if (mode === "rename") {
      titleEl.textContent = "Rename Preset";
      inputEl.value = active.name;
      summaryEl.textContent = `Saved recital: ${summarizePresetRecital(active.settings)}`;
      if (saveBtn) {
        saveBtn.title = "Save Preset Name";
        saveBtn.setAttribute("aria-label", "Save Preset Name");
      }
    } else {
      titleEl.textContent = "Save Preset";
      inputEl.value = "";
      summaryEl.textContent = `Current 4-section recital: ${summarizePresetRecital(this._piano)}`;
      if (saveBtn) {
        saveBtn.title = "Save Preset";
        saveBtn.setAttribute("aria-label", "Save Preset");
      }
    }

    if (!dlg.open && typeof dlg.showModal === "function") {
      try {
        dlg.showModal();
      } catch (_) {}
    }
    window.requestAnimationFrame(() => {
      try {
        inputEl.focus();
        inputEl.select();
      } catch (_) {}
    });
  }

  async _submitPresetModal() {
    if (this._isControlLockedForCaller()) {
      this._haptic("failure");
      this._setPresetModalError("Recital controls are locked to Home Assistant Admins.");
      return;
    }
    if (this._presetActionPending) return;

    const mode = this._presetModalMode || "create";
    const targetId = this._presetModalTargetId;
    const inputEl = this.shadowRoot?.querySelector('[data-role="preset-name-input"]');
    const cleanName = String(inputEl?.value ?? "")
      .replace(/\s+/g, " ")
      .trim();

    if (!cleanName) {
      this._haptic("failure");
      this._setPresetModalError("Enter a preset name.");
      inputEl?.focus();
      return;
    }
    if (cleanName.length > 48) {
      this._haptic("failure");
      this._setPresetModalError("Preset name must be 48 characters or fewer.");
      inputEl?.focus();
      return;
    }
    if (cleanName.toLowerCase() === DEFAULT_PRESET_NAME.toLowerCase()) {
      this._haptic("failure");
      this._setPresetModalError('"Default" is reserved for the built-in preset.');
      inputEl?.focus();
      return;
    }

    const presets = normalizePresetsList(this._piano?.presets);
    const duplicate = presets.find(
      (p) =>
        p.name.toLowerCase() === cleanName.toLowerCase() &&
        (mode !== "rename" || p.id !== targetId)
    );
    if (duplicate) {
      this._haptic("failure");
      this._setPresetModalError(`A preset named "${duplicate.name}" already exists.`);
      inputEl?.focus();
      return;
    }
    if (presets.length >= 64 && mode === "create") {
      this._haptic("failure");
      this._setPresetModalError("Maximum of 64 presets reached — delete an unused preset first.");
      return;
    }

    this._haptic("light");
    this._setPresetModalError("");

    if (mode === "create" && this._pianoDebounceTimer) {
      clearTimeout(this._pianoDebounceTimer);
      this._pianoDebounceTimer = null;
    }
    const snapshot = extractPresetPianoSettings(this._piano);
    if (mode === "create") {
      this._pendingPianoPatch = {};
    }

    this._presetActionPending = true;
    this._syncControlsFromStation();

    try {
      if (this._hass && typeof this._hass.callWS === "function") {
        if (this._lastSyncedServicePresetsSig === undefined) {
          this._syncHaServiceDescriptionsForPresets(presets);
        }
        const res = await this._hass.callWS({
          type: `${INTEGRATION_DOMAIN}/mutate`,
          action: mode === "rename" ? "rename_preset" : "save_preset",
          payload:
            mode === "rename"
              ? { preset_id: targetId, name: cleanName }
              : { name: cleanName, settings: snapshot },
          op_id: `${CARD_PREFIX}_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
        });
        if (res?.state) {
          this._applyBackendPayload(res.state);
        } else {
          this._syncHaServiceDescriptionsForPresets(this._piano?.presets, true);
        }
      } else if (mode === "rename") {
        this._piano.presets = presets.map((p) =>
          p.id === targetId ? { ...p, name: cleanName, updated_at: Date.now() } : p
        );
        this._recomputePianoPresetState(this._piano);
      } else {
        const newId = `preset_${Math.random().toString(36).slice(2, 10)}`;
        const entry = {
          id: newId,
          name: cleanName,
          builtin: false,
          updated_at: Date.now(),
          settings: snapshot,
        };
        this._piano.presets = [...presets, entry];
        this._piano.active_preset_id = newId;
        this._recomputePianoPresetState(this._piano);
      }
      this._closePresetModal();
      this._setNotice(
        mode === "rename"
          ? `Renamed preset to "${cleanName}".`
          : `Saved preset "${cleanName}".`,
        "success"
      );
    } catch (err) {
      this._haptic("failure");
      this._setPresetModalError(err?.message || "Unable to save preset.");
    } finally {
      this._presetActionPending = false;
      this._syncControlsFromStation();
    }
  }

  /* -------------- Shadow DOM Construction & Interactive Bindings ----------- */

  _buildShadowDOM() {
    this.shadowRoot.innerHTML = `
      <style>
        :host {
          --ap-primary: var(--primary-color, #03a9f4);
          --ap-on-primary: var(--text-primary-color, #ffffff);
          --ap-bg: var(--ha-card-background, var(--card-background-color, #ffffff));
          --ap-surface: var(--secondary-background-color, rgba(127, 127, 127, 0.08));
          --ap-text: var(--primary-text-color, #212121);
          --ap-muted: var(--secondary-text-color, #727272);
          --ap-border: var(--ha-card-border-color, var(--divider-color, rgba(127, 127, 127, 0.22)));
          --ap-radius: var(--ha-card-border-radius, 12px);
          --ap-success: var(--success-color, #43a047);
          --ap-warning: var(--warning-color, #fb8c00);
          --ap-error: var(--error-color, #db4437);
          --ap-layer-1: #0288d1;
          --ap-layer-2: #00897b;
          --ap-layer-3: #8e24aa;
          --ap-layer-4: #ef6c00;
          display: block;
          box-sizing: border-box;
          width: 100%;
        }
        :host([data-dark="true"]) {
          --ap-layer-1: #29b6f6;
          --ap-layer-2: #00e676;
          --ap-layer-3: #e040fb;
          --ap-layer-4: #ffb300;
        }
        :host([data-fullscreen="true"]) {
          height: 100%;
        }
        ha-card {
          position: relative;
          display: block;
          width: 100%;
          height: 100%;
          overflow: hidden;
          border-radius: var(--ap-radius);
          background: var(--ap-bg);
          color: var(--ap-text);
          border: 1px solid var(--ap-border);
          box-sizing: border-box;
        }
        :host([data-fullscreen="true"]) ha-card {
          border-radius: 0;
          border: none;
        }
        .viewport {
          position: relative;
          width: 100%;
          box-sizing: border-box;
          display: flex;
          flex-direction: column;
          overflow: hidden;
        }
        :host([data-auto-grow="true"]) .viewport {
          height: auto;
          overflow: visible;
        }
        /* Zero-Lag Card Picker Static Preview */
        .picker-preview {
          display: none;
          position: relative;
          width: 100%;
          height: 180px;
          background: var(--ap-surface);
          align-items: flex-end;
          justify-content: flex-start;
          padding: 14px 16px;
          box-sizing: border-box;
          overflow: hidden;
        }
        :host([data-picker-preview="true"]) .picker-preview {
          display: flex;
        }
        :host([data-picker-preview="true"]) .console-shell,
        :host([data-picker-preview="true"]) .settings-gear-btn,
        :host([data-picker-preview="true"]) .drawer-backdrop,
        :host([data-picker-preview="true"]) .settings-drawer {
          display: none !important;
        }
        .picker-preview svg {
          position: absolute;
          inset: 0;
          width: 100%;
          height: 100%;
        }
        .picker-badge {
          position: relative;
          z-index: 1;
          padding: 5px 12px;
          border-radius: 999px;
          background: var(--ap-bg);
          border: 1px solid var(--ap-border);
          font-size: 13px;
          font-weight: 600;
          color: var(--ap-text);
        }
        /* Main Console Shell */
        .console-shell {
          position: relative;
          display: flex;
          flex-direction: column;
          width: 100%;
          height: 100%;
          min-height: 0;
          box-sizing: border-box;
        }
        :host([data-auto-grow="true"]) .console-shell {
          height: auto;
        }
        .header-bar {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 10px;
          padding: 11px 52px 6px 14px;
          min-height: 44px;
          box-sizing: border-box;
          flex-shrink: 0;
        }
        .header-bar[hidden],
        .visualizer-wrap[hidden],
        .legend-bar[hidden],
        .diag-strip[hidden],
        .metric-pill[hidden] {
          display: none !important;
        }
        .title-group {
          display: flex;
          align-items: center;
          gap: 8px;
          min-width: 0;
          flex-wrap: wrap;
        }
        .station-icon {
          --mdc-icon-size: 20px;
          color: var(--ap-primary);
          flex-shrink: 0;
        }
        .title-text {
          font-size: 15px;
          font-weight: 600;
          color: var(--ha-card-header-color, var(--ap-text));
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
          max-width: 100%;
        }
        .status-pill {
          display: inline-flex;
          align-items: center;
          gap: 6px;
          padding: 2.5px 9px;
          border-radius: 999px;
          font-size: 11px;
          font-weight: 600;
          white-space: nowrap;
          flex-shrink: 0;
          background: var(--ap-surface);
          border: 1px solid var(--ap-border);
          color: var(--ap-muted);
        }
        .status-pill[data-status="playing"] {
          background: color-mix(in srgb, var(--ap-success) 14%, var(--ap-bg));
          border-color: color-mix(in srgb, var(--ap-success) 38%, transparent);
          color: var(--ap-success);
        }
        .status-pill[data-status="buffering"],
        .status-pill[data-status="random"] {
          background: color-mix(in srgb, var(--ap-warning) 16%, var(--ap-bg));
          border-color: color-mix(in srgb, var(--ap-warning) 44%, transparent);
          color: var(--ap-warning);
        }
        .status-dot {
          width: 7px;
          height: 7px;
          border-radius: 50%;
          background: currentColor;
        }
        .legend-bar {
          display: flex;
          align-items: center;
          flex-wrap: wrap;
          gap: 10px;
          padding: 0 14px 5px;
          font-size: 10.5px;
          font-weight: 600;
          letter-spacing: 0.02em;
          color: var(--ap-muted);
          user-select: none;
          flex-shrink: 0;
        }
        .legend-chip {
          display: inline-flex;
          align-items: center;
          gap: 4px;
          color: var(--ap-text);
          transition: opacity 0.18s ease;
        }
        .legend-dot {
          width: 7px;
          height: 7px;
          border-radius: 50%;
          flex-shrink: 0;
        }
        .legend-dot[data-layer="1"] {
          background: var(--ap-layer-1);
          box-shadow: 0 0 6px color-mix(in srgb, var(--ap-layer-1) 60%, transparent);
        }
        .legend-dot[data-layer="2"] {
          background: var(--ap-layer-2);
          box-shadow: 0 0 6px color-mix(in srgb, var(--ap-layer-2) 60%, transparent);
        }
        .legend-dot[data-layer="3"] {
          background: var(--ap-layer-3);
          box-shadow: 0 0 6px color-mix(in srgb, var(--ap-layer-3) 60%, transparent);
        }
        .legend-dot[data-layer="4"] {
          background: var(--ap-layer-4);
          box-shadow: 0 0 6px color-mix(in srgb, var(--ap-layer-4) 60%, transparent);
        }
        .visualizer-wrap {
          position: relative;
          height: 68px;
          margin: 0 14px 6px;
          border-radius: 10px;
          overflow: hidden;
          border: 1px solid var(--ap-border);
          background: var(--ap-surface);
          flex-shrink: 0;
        }
        .visualizer-wrap canvas {
          display: block;
          width: 100%;
          height: 100%;
        }
        .subwave-bar {
          position: relative;
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          padding: 0 14px 6px;
          min-width: 0;
          flex-shrink: 0;
        }
        .preview-cluster {
          display: flex;
          align-items: center;
          gap: 8px;
          flex: 1;
          min-width: 0;
        }
        .preview-btn {
          appearance: none;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          width: 32px;
          height: 29px;
          border-radius: 8px;
          border: 1px solid var(--ap-border);
          background: var(--ap-surface);
          color: var(--ap-text);
          cursor: pointer;
          flex-shrink: 0;
          transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease;
        }
        .preview-btn ha-icon {
          --mdc-icon-size: 17px;
        }
        .preview-btn:hover {
          border-color: var(--ap-primary);
          color: var(--ap-primary);
        }
        .preview-btn[data-playing="true"] {
          background: var(--ap-primary);
          border-color: var(--ap-primary);
          color: var(--ap-on-primary);
        }
        .inline-notice {
          flex: 1;
          min-width: 0;
          font-size: 11.5px;
          line-height: 1.3;
          color: var(--ap-muted);
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }
        .inline-notice[data-empty="true"] {
          visibility: hidden;
        }
        .inline-notice[data-tone="info"] {
          color: var(--ap-text);
        }
        .inline-notice[data-tone="warning"] {
          color: var(--ap-warning);
        }
        .inline-notice[data-tone="error"] {
          color: var(--ap-error);
        }
        .inline-notice[data-tone="success"] {
          color: var(--ap-success);
        }
        .watchdog-pill,
        .info-pill {
          appearance: none;
          display: inline-flex;
          align-items: center;
          gap: 4px;
          padding: 3px 8px;
          border-radius: 999px;
          border: 1px solid color-mix(in srgb, var(--layer-accent, var(--ap-primary)) 34%, var(--ap-border));
          background: color-mix(in srgb, var(--layer-accent, var(--ap-primary)) 13%, var(--ap-bg));
          color: var(--ap-text);
          font-size: 11px;
          font-weight: 600;
          font-variant-numeric: tabular-nums;
          cursor: pointer;
          white-space: nowrap;
          flex-shrink: 0;
          transition: background-color 0.15s ease, border-color 0.15s ease;
        }
        .watchdog-pill {
          padding: 3.5px 9px;
          font-size: 11.5px;
          border-color: var(--ap-border);
          background: color-mix(in srgb, var(--ap-primary) 11%, var(--ap-bg));
        }
        .watchdog-pill ha-icon {
          --mdc-icon-size: 14px;
          color: var(--ap-primary);
        }
        .watchdog-pill .tip-hint-icon,
        .info-pill .tip-hint-icon {
          --mdc-icon-size: 12.5px;
          color: var(--ap-muted);
        }
        .watchdog-pill:hover,
        .watchdog-pill[aria-expanded="true"],
        .info-pill:hover,
        .info-pill[aria-expanded="true"] {
          border-color: var(--layer-accent, var(--ap-primary));
          background: color-mix(in srgb, var(--layer-accent, var(--ap-primary)) 21%, var(--ap-bg));
        }
        .console-scroll {
          flex: 1;
          min-height: 0;
          min-width: 0;
          overflow-y: auto;
          overflow-x: hidden;
          padding: 0 14px 10px;
          display: flex;
          flex-direction: column;
          gap: 7px;
        }
        :host([data-auto-grow="true"]) .console-scroll {
          overflow-y: visible;
        }
        .section-card {
          background: var(--ap-surface);
          border: 1px solid var(--ap-border);
          border-radius: 10px;
          padding: 8px 10px;
          display: flex;
          flex-direction: column;
          gap: 6px;
          min-width: 0;
        }
        .row-between {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          min-width: 0;
        }
        .section-header-left {
          display: flex;
          align-items: center;
          flex-wrap: wrap;
          gap: 6px;
          min-width: 0;
        }
        .section-label {
          display: inline-flex;
          align-items: center;
          gap: 6px;
          font-size: 11.5px;
          font-weight: 600;
          letter-spacing: 0.02em;
          text-transform: uppercase;
          color: var(--ap-muted);
        }
        .layer-block {
          --layer-accent: var(--ap-primary);
          display: flex;
          flex-direction: column;
          gap: 5px;
          padding-inline-start: 8px;
          border-inline-start: 3px solid var(--layer-accent);
          border-radius: 2px;
          min-width: 0;
        }
        .layer-block + .layer-block {
          margin-top: 3px;
          padding-top: 6px;
          border-top: 1px solid color-mix(in srgb, var(--ap-border) 55%, transparent);
        }
        .layer-block[data-layer="1"] {
          --layer-accent: var(--ap-layer-1);
        }
        .layer-block[data-layer="2"] {
          --layer-accent: var(--ap-layer-2);
        }
        .layer-block[data-layer="3"] {
          --layer-accent: var(--ap-layer-3);
        }
        .layer-block[data-layer="4"] {
          --layer-accent: var(--ap-layer-4);
        }
        .layer-swatch {
          width: 8px;
          height: 8px;
          border-radius: 50%;
          background: var(--layer-accent);
          box-shadow: 0 0 6px color-mix(in srgb, var(--layer-accent) 55%, transparent);
          flex-shrink: 0;
        }
        .metric-pill {
          font-variant-numeric: tabular-nums;
          font-size: 11px;
          font-weight: 600;
          padding: 2px 7px;
          border-radius: 999px;
          background: color-mix(in srgb, var(--layer-accent, var(--ap-primary)) 15%, var(--ap-bg));
          border: 1px solid color-mix(in srgb, var(--layer-accent, var(--ap-primary)) 34%, transparent);
          color: var(--ap-text);
          white-space: nowrap;
        }
        .metric-pill[data-tone="key"] {
          background: color-mix(in srgb, var(--ap-layer-1) 13%, var(--ap-bg));
          border-color: color-mix(in srgb, var(--ap-layer-1) 36%, transparent);
          color: var(--ap-layer-1);
        }
        .metric-pill[data-tone="night"] {
          background: color-mix(in srgb, var(--ap-layer-4) 16%, var(--ap-bg));
          border-color: color-mix(in srgb, var(--ap-layer-4) 44%, transparent);
          color: var(--ap-layer-4);
        }
        .metric-pill[data-tone="random"] {
          background: color-mix(in srgb, var(--ap-warning) 16%, var(--ap-bg));
          border-color: color-mix(in srgb, var(--ap-warning) 40%, transparent);
          color: var(--ap-warning);
        }
        button.editable-pct-pill {
          appearance: none;
          display: inline-flex;
          align-items: center;
          gap: 3px;
          cursor: pointer;
          font-family: inherit;
          transition: background-color 0.15s ease, border-color 0.15s ease;
        }
        button.editable-pct-pill:hover {
          border-color: var(--layer-accent, var(--ap-primary));
          background: color-mix(in srgb, var(--layer-accent, var(--ap-primary)) 24%, var(--ap-bg));
        }
        button.editable-pct-pill:disabled {
          opacity: 0.5;
          cursor: not-allowed;
        }
        .pill-group {
          display: flex;
          flex-wrap: wrap;
          gap: 5px;
          min-width: 0;
        }
        .choice-btn {
          appearance: none;
          display: inline-flex;
          align-items: center;
          gap: 4px;
          border: 1px solid var(--ap-border);
          background: var(--ap-bg);
          color: var(--ap-text);
          border-radius: 999px;
          padding: 3.5px 8.5px;
          font-size: 11px;
          font-weight: 500;
          cursor: pointer;
          transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease;
        }
        .choice-btn ha-icon {
          --mdc-icon-size: 13.5px;
        }
        .choice-btn[aria-pressed="true"] {
          background: color-mix(in srgb, var(--layer-accent, var(--ap-primary)) 22%, var(--ap-bg));
          border-color: var(--layer-accent, var(--ap-primary));
          box-shadow: inset 0 0 0 0.5px var(--layer-accent, var(--ap-primary));
          color: var(--ap-text);
          font-weight: 600;
        }
        .choice-btn[aria-pressed="true"] ha-icon {
          color: var(--layer-accent, var(--ap-primary));
        }
        .persona-sliders-stack {
          display: flex;
          flex-direction: column;
          gap: 5px;
          min-width: 0;
        }
        .persona-sliders-stack[hidden] {
          display: none !important;
        }
        .slider-row {
          display: grid;
          grid-template-columns: minmax(66px, auto) 1fr auto;
          align-items: center;
          gap: 7px;
          min-width: 0;
        }
        .slider-row.with-trailing-action {
          grid-template-columns: minmax(66px, auto) 1fr auto auto;
        }
        .slider-row[data-muted="true"] input[type="range"] {
          opacity: 0.42;
        }
        .slider-row[data-muted="true"] .slider-label {
          color: var(--ap-muted);
        }
        .slider-label-cluster {
          display: inline-flex;
          align-items: center;
          gap: 5px;
          min-width: 0;
        }
        .slider-label {
          font-size: 11.5px;
          font-weight: 500;
          color: var(--ap-text);
          white-space: nowrap;
        }
        input[type="range"] {
          width: 100%;
          min-width: 0;
          margin: 0;
          accent-color: var(--layer-accent, var(--ap-primary));
          cursor: pointer;
        }
        .speaker-grid {
          display: grid;
          grid-template-columns: 1fr auto;
          gap: 6px;
          min-width: 0;
          align-items: stretch;
        }
        @media (max-width: 400px) {
          .speaker-grid {
            grid-template-columns: 1fr;
          }
        }
        .picker-slot {
          min-width: 0;
          width: 100%;
          height: 34px;
          box-sizing: border-box;
          border-radius: 8px;
          border: 1px solid var(--ap-border);
          background: var(--ap-bg);
          display: flex;
          align-items: center;
          --ha-color-form-background: transparent;
          --ha-color-form-background-disabled: transparent;
          --ha-color-form-background-hover: transparent;
          --ha-color-border-neutral-loud: transparent;
          --mdc-text-field-fill-color: transparent;
          --mdc-text-field-idle-line-color: transparent;
          --mdc-text-field-hover-line-color: transparent;
          --mdc-theme-primary: var(--ap-primary);
          --mdc-shape-small: 8px;
          --mdc-typography-subtitle1-font-size: 12px;
        }
        .picker-slot:focus-within {
          border-color: var(--ap-primary);
        }
        .picker-slot ha-selector {
          display: block;
          width: 100%;
          min-width: 0;
        }
        .picker-slot select.compact-select {
          border: none;
          background: transparent;
          height: 100%;
        }
        select.compact-select {
          width: 100%;
          min-width: 0;
          height: 34px;
          box-sizing: border-box;
          padding: 0 9px;
          border-radius: 8px;
          border: 1px solid var(--ap-border);
          background: var(--ap-bg);
          color: var(--ap-text);
          font-size: 12px;
          font-weight: 500;
          outline: none;
          cursor: pointer;
        }
        select.compact-select:focus {
          border-color: var(--ap-primary);
        }
        .action-row {
          position: relative;
          z-index: 1;
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
          align-items: center;
        }
        .icon-btn,
        .btn-primary,
        .btn-secondary,
        .btn-danger {
          appearance: none;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          gap: 6px;
          border-radius: 8px;
          padding: 5px 10px;
          min-height: 31px;
          font-size: 12px;
          font-weight: 600;
          cursor: pointer;
          border: 1px solid transparent;
          transition: opacity 0.15s ease, background-color 0.15s ease, border-color 0.15s ease;
        }
        .icon-btn {
          padding: 4px 8px;
          min-height: 27px;
          background: var(--ap-bg);
          border-color: var(--ap-border);
          color: var(--ap-text);
        }
        .icon-btn ha-icon {
          --mdc-icon-size: 16px;
        }
        .icon-btn:hover,
        .btn-secondary:hover {
          border-color: var(--layer-accent, var(--ap-primary));
          color: var(--layer-accent, var(--ap-primary));
        }
        .btn-primary {
          background: var(--ap-primary);
          color: var(--ap-on-primary);
          flex: 1;
          min-width: 72px;
        }
        .btn-secondary {
          background: var(--ap-bg);
          border-color: var(--ap-border);
          color: var(--ap-text);
        }
        .btn-danger {
          background: color-mix(in srgb, var(--ap-error) 12%, var(--ap-bg));
          border-color: color-mix(in srgb, var(--ap-error) 42%, transparent);
          color: var(--ap-error);
        }
        .icon-btn:disabled,
        .btn-primary:disabled,
        .btn-secondary:disabled,
        .btn-danger:disabled,
        .preview-btn:disabled,
        .choice-btn:disabled {
          opacity: 0.48;
          cursor: not-allowed;
        }
        .active-chips {
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
          min-width: 0;
        }
        .speaker-chip {
          display: inline-flex;
          align-items: center;
          gap: 6px;
          max-width: 100%;
          padding: 3px 5px 3px 9px;
          border-radius: 999px;
          background: var(--ap-bg);
          border: 1px solid var(--ap-border);
          font-size: 11.5px;
          color: var(--ap-text);
        }
        .speaker-chip ha-icon.chip-speaker-icon {
          --mdc-icon-size: 14px;
          color: var(--ap-primary);
        }
        .speaker-chip-name {
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
          cursor: pointer;
        }
        .chip-stop-btn {
          appearance: none;
          border: none;
          background: var(--ap-surface);
          color: var(--ap-muted);
          width: 20px;
          height: 20px;
          border-radius: 50%;
          cursor: pointer;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          flex-shrink: 0;
          padding: 0;
        }
        .chip-stop-btn ha-icon {
          --mdc-icon-size: 13px;
        }
        .chip-stop-btn:hover {
          color: var(--ap-error);
        }
        .diag-strip {
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
          align-items: center;
          justify-content: space-between;
          padding-top: 2px;
          font-size: 11px;
          color: var(--ap-muted);
        }
        /* Preset Toolbar (Top of Solo Piano Recital Console) */
        .preset-toolbar {
          display: flex;
          align-items: center;
          gap: 6px;
          padding-bottom: 6px;
          margin-bottom: 2px;
          border-bottom: 1px solid color-mix(in srgb, var(--ap-border) 70%, transparent);
          min-width: 0;
        }
        .preset-toolbar-icon {
          --mdc-icon-size: 17px;
          color: var(--ap-primary);
          flex-shrink: 0;
        }
        select.preset-select {
          flex: 1 1 130px;
          min-width: 0;
          font-weight: 600;
        }
        .preset-actions {
          display: inline-flex;
          align-items: center;
          gap: 4px;
          flex-shrink: 0;
        }
        .preset-action-btn {
          width: 29px;
          height: 29px;
          min-height: 29px;
          padding: 0;
          flex-shrink: 0;
        }
        .preset-action-btn[data-accent="true"]:not(:disabled) {
          border-color: color-mix(in srgb, var(--ap-primary) 52%, var(--ap-border));
          background: color-mix(in srgb, var(--ap-primary) 13%, var(--ap-bg));
          color: var(--ap-primary);
        }
        .preset-action-btn.danger:not(:disabled):hover {
          border-color: var(--ap-error);
          color: var(--ap-error);
        }
        /* Top-Layer Home Assistant Modals (MODAL-DIALOG, MODAL-SINGLE-HEADER, MODAL-ICONS-THEME) */
        dialog.ha-modal {
          box-sizing: border-box;
          padding: 0;
          margin: auto;
          width: min(460px, calc(100vw - 32px));
          max-width: min(460px, calc(100vw - 32px));
          max-height: min(85vh, calc(100dvh - 32px));
          border: 1px solid var(--ha-card-border-color, var(--divider-color, rgba(0, 0, 0, 0.12)));
          border-radius: var(--ha-dialog-border-radius, var(--ha-card-border-radius, 16px));
          background: var(--card-background-color, var(--ha-card-background, #ffffff));
          color: var(--primary-text-color, #212121);
          box-shadow: 0 16px 48px rgba(0, 0, 0, 0.28);
          overflow: hidden;
        }
        dialog.ha-modal.ha-modal-compact {
          width: min(340px, calc(100vw - 32px));
          max-width: min(340px, calc(100vw - 32px));
        }
        dialog.ha-modal[open] {
          display: flex;
          flex-direction: column;
        }
        dialog.ha-modal::backdrop {
          background: var(--mdc-dialog-scrim-color, rgba(0, 0, 0, 0.6));
        }
        @media (max-width: 600px) {
          dialog.ha-modal,
          dialog.ha-modal.ha-modal-compact {
            width: 100vw;
            max-width: 100vw;
            height: 100vh;
            height: 100dvh;
            max-height: 100dvh;
            margin: 0;
            border: none;
            border-radius: 0;
            box-shadow: none;
            padding-top: env(safe-area-inset-top, 0px);
            padding-bottom: env(safe-area-inset-bottom, 0px);
            padding-left: env(safe-area-inset-left, 0px);
            padding-right: env(safe-area-inset-right, 0px);
          }
        }
        .ha-modal-surface {
          display: flex;
          flex-direction: column;
          width: 100%;
          height: 100%;
          min-height: 0;
          overflow: hidden;
        }
        .ha-modal-header {
          position: relative;
          display: flex;
          align-items: center;
          gap: 8px;
          min-height: 52px;
          padding: 8px 12px;
          border-bottom: 1px solid var(--divider-color, rgba(0, 0, 0, 0.12));
          flex-shrink: 0;
        }
        .ha-modal-title {
          flex: 1;
          min-width: 0;
          margin: 0;
          font-size: 16px;
          font-weight: 500;
          color: var(--primary-text-color, #212121);
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }
        .ha-modal-actions {
          position: relative;
          display: inline-flex;
          align-items: center;
          gap: 4px;
          flex-shrink: 0;
        }
        .ha-modal-icon-btn {
          appearance: none;
          width: 38px;
          height: 38px;
          padding: 0;
          border: none;
          border-radius: 50%;
          background: transparent;
          color: var(--secondary-text-color, #727272);
          display: inline-flex;
          align-items: center;
          justify-content: center;
          cursor: pointer;
          flex-shrink: 0;
          transition: color 0.15s ease, background-color 0.15s ease;
        }
        .ha-modal-icon-btn ha-icon,
        .ha-modal-confirm-btn ha-icon {
          --mdc-icon-size: 20px;
        }
        .ha-modal-icon-btn:hover {
          color: var(--primary-text-color, #212121);
          background: var(--secondary-background-color, rgba(0, 0, 0, 0.06));
          background: color-mix(in srgb, var(--primary-text-color, #212121) 8%, transparent);
        }
        .ha-modal-confirm-btn {
          appearance: none;
          width: 38px;
          height: 38px;
          padding: 0;
          border: none;
          border-radius: 50%;
          background: var(--primary-color, #03a9f4);
          color: var(--text-primary-color, #ffffff);
          display: inline-flex;
          align-items: center;
          justify-content: center;
          cursor: pointer;
          flex-shrink: 0;
          transition: opacity 0.15s ease;
        }
        .ha-modal-confirm-btn:hover {
          opacity: 0.9;
        }
        .ha-modal-confirm-btn:disabled {
          opacity: 0.45;
          cursor: not-allowed;
        }
        .ha-modal-body {
          flex: 1;
          min-height: 0;
          overflow-y: auto;
          -webkit-overflow-scrolling: touch;
          overscroll-behavior: contain;
          padding: 16px;
          display: flex;
          flex-direction: column;
          gap: 10px;
        }
        .ha-modal-field {
          display: flex;
          flex-direction: column;
          gap: 6px;
        }
        .ha-modal-label {
          font-size: 12px;
          font-weight: 600;
          color: var(--primary-text-color, #212121);
        }
        .ha-modal-input {
          flex: 1;
          width: 100%;
          box-sizing: border-box;
          padding: 8px 10px;
          border-radius: 8px;
          border: 1px solid var(--divider-color, rgba(0, 0, 0, 0.22));
          background: var(--secondary-background-color, #f5f5f5);
          color: var(--primary-text-color, #212121);
          font-family: inherit;
          font-size: 13.5px;
          font-weight: 500;
          outline: none;
        }
        .ha-modal-input:focus {
          border-color: var(--primary-color, #03a9f4);
        }
        .ha-modal-hint {
          padding: 8px 10px;
          border-radius: 8px;
          background: var(--secondary-background-color, #f5f5f5);
          border: 1px solid var(--divider-color, rgba(0, 0, 0, 0.12));
          font-size: 11.5px;
          line-height: 1.45;
          color: var(--secondary-text-color, #727272);
        }
        .ha-modal-error {
          font-size: 12px;
          font-weight: 500;
          color: var(--error-color, #db4437);
        }
        .popover-body {
          display: flex;
          flex-direction: column;
          gap: 10px;
          font-size: 13px;
          line-height: 1.5;
          color: var(--secondary-text-color, #727272);
        }
        .popover-item {
          display: flex;
          flex-direction: column;
          gap: 2px;
        }
        .popover-item-title {
          font-weight: 600;
          color: var(--primary-text-color, #212121);
        }
        .pct-edit-controls {
          display: flex;
          align-items: center;
          gap: 10px;
        }
        .pct-edit-input {
          flex: 1;
          min-width: 0;
          box-sizing: border-box;
          padding: 10px 12px;
          border-radius: 8px;
          border: 1px solid var(--divider-color, rgba(0, 0, 0, 0.12));
          background: var(--secondary-background-color, rgba(127, 127, 127, 0.08));
          color: var(--primary-text-color, #212121);
          font-size: 15px;
          font-weight: 600;
          font-variant-numeric: tabular-nums;
          outline: none;
        }
        .pct-edit-input:focus {
          border-color: var(--primary-color, #03a9f4);
        }
        .pct-edit-unit {
          font-size: 14px;
          font-weight: 600;
          color: var(--secondary-text-color, #727272);
          flex-shrink: 0;
        }
        /* Focus-Visible Accessibility Rings (WB-A11Y) */
        .choice-btn:focus-visible,
        .icon-btn:focus-visible,
        .preview-btn:focus-visible,
        .watchdog-pill:focus-visible,
        .info-pill:focus-visible,
        button.editable-pct-pill:focus-visible,
        .ha-modal-icon-btn:focus-visible,
        .ha-modal-confirm-btn:focus-visible,
        .ha-modal-input:focus-visible,
        .pct-edit-input:focus-visible,
        .btn-primary:focus-visible,
        .btn-secondary:focus-visible,
        .btn-danger:focus-visible,
        .chip-stop-btn:focus-visible,
        .speaker-chip-name:focus-visible,
        select.compact-select:focus-visible,
        input[type="range"]:focus-visible,
        .settings-gear-btn:focus-visible,
        .drawer-close-btn:focus-visible {
          outline: 2px solid var(--ap-primary);
          outline-offset: 2px;
        }
        /* Live Settings Gear & Off-Canvas Drawer (inset-inline-end, transform: none) */
        .settings-gear-btn {
          position: absolute;
          top: 8px;
          inset-inline-end: 12px;
          z-index: 5;
          width: 34px;
          height: 34px;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          border: 1px solid var(--ap-border);
          border-radius: 50%;
          background: var(--ap-bg);
          background: color-mix(in srgb, var(--ap-bg) 86%, transparent);
          color: var(--ap-muted);
          cursor: pointer;
          opacity: 0.68;
          transition: opacity 0.2s ease, transform 0.2s ease, background-color 0.2s ease, color 0.2s ease;
        }
        .settings-gear-btn[hidden] {
          display: none !important;
        }
        ha-card:hover .settings-gear-btn,
        .settings-gear-btn:focus-visible,
        .settings-gear-btn[data-active="true"] {
          opacity: 1;
          color: var(--ap-text);
          background: var(--ap-surface);
        }
        .settings-gear-btn:hover {
          transform: rotate(24deg);
        }
        .settings-gear-btn ha-icon {
          --mdc-icon-size: 18px;
        }
        .drawer-backdrop {
          position: absolute;
          inset: 0;
          z-index: 10;
          background: rgba(0, 0, 0, 0.45);
          opacity: 0;
          pointer-events: none;
          transition: opacity 0.2s ease;
        }
        .drawer-backdrop[data-open="true"] {
          opacity: 1;
          pointer-events: auto;
        }
        .settings-drawer {
          position: absolute;
          top: 0;
          inset-inline-end: -340px;
          bottom: 0;
          z-index: 11;
          width: min(320px, 88%);
          max-height: 100%;
          box-sizing: border-box;
          display: flex;
          flex-direction: column;
          background: var(--ap-bg);
          color: var(--ap-text);
          border-inline-start: 1px solid var(--ap-border);
          box-shadow: none;
          pointer-events: none;
          visibility: hidden;
          transform: none;
          transition: inset-inline-end 0.22s cubic-bezier(0.16, 1, 0.3, 1), visibility 0s linear 0.22s;
        }
        .settings-drawer[data-open="true"] {
          inset-inline-end: 0;
          transform: none;
          box-shadow: -8px 0 28px rgba(0, 0, 0, 0.2);
          pointer-events: auto;
          visibility: visible;
          transition: inset-inline-end 0.22s cubic-bezier(0.16, 1, 0.3, 1), visibility 0s linear 0s;
        }
        .drawer-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          padding: 12px 14px;
          border-bottom: 1px solid var(--ap-border);
        }
        .drawer-title {
          font-size: 14px;
          font-weight: 600;
          color: var(--ap-text);
        }
        .drawer-close-btn {
          appearance: none;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          border: 1px solid var(--ap-border);
          background: transparent;
          color: var(--ap-muted);
          width: 30px;
          height: 30px;
          padding: 0;
          border-radius: 6px;
          cursor: pointer;
        }
        .drawer-close-btn:hover {
          color: var(--ap-text);
          background: var(--ap-surface);
        }
        .drawer-body {
          flex: 1;
          overflow-y: auto;
          -webkit-overflow-scrolling: touch;
          overscroll-behavior: contain;
          padding: 12px 14px 28px;
        }
      </style>
      <ha-card>
        <div class="viewport" data-role="viewport">
          <div class="picker-preview" data-role="picker-preview" aria-hidden="true">
            <svg viewBox="0 0 400 180" preserveAspectRatio="none">
              <path d="M0,122 C64,98 128,136 198,112 C268,88 334,130 400,106 L400,136 L0,136 Z" fill="var(--ap-layer-1)" opacity="0.18"/>
              <path d="M0,122 C64,98 128,136 198,112 C268,88 334,130 400,106" fill="none" stroke="var(--ap-layer-1)" stroke-width="2.5" opacity="0.88"/>
              <path d="M0,92 C62,64 124,116 196,84 C268,52 336,108 400,78" fill="none" stroke="var(--ap-layer-2)" stroke-width="2.3" opacity="0.86"/>
              <path d="M0,68 C84,52 168,84 252,62 C318,48 360,76 400,60" fill="none" stroke="var(--ap-layer-4)" stroke-width="1.9" stroke-dasharray="5 4" opacity="0.82"/>
              <path d="M16,40 Q100,20 188,42 T384,36" fill="none" stroke="var(--ap-layer-3)" stroke-width="2.1" opacity="0.84"/>
              <g opacity="0.34">
                <line x1="0" y1="136" x2="400" y2="136" stroke="var(--ap-muted)" stroke-width="1"/>
                <rect x="28.6" y="136" width="28.5" height="44" fill="var(--ap-layer-1)" opacity="0.35"/>
                <rect x="142.8" y="136" width="28.5" height="44" fill="var(--ap-layer-1)" opacity="0.28"/>
                <rect x="257.1" y="136" width="28.5" height="44" fill="var(--ap-layer-1)" opacity="0.35"/>
                <path d="M28.57,136 V180 M57.14,136 V180 M85.71,136 V180 M114.28,136 V180 M142.85,136 V180 M171.42,136 V180 M200,136 V180 M228.57,136 V180 M257.14,136 V180 M285.71,136 V180 M314.28,136 V180 M342.85,136 V180 M371.42,136 V180" stroke="var(--ap-muted)" stroke-width="0.9"/>
                <g fill="var(--ap-muted)">
                  <rect x="20.5" y="136" width="16" height="27" rx="1.5"/>
                  <rect x="49.1" y="136" width="16" height="27" rx="1.5"/>
                  <rect x="106.2" y="136" width="16" height="27" rx="1.5"/>
                  <rect x="134.8" y="136" width="16" height="27" rx="1.5"/>
                  <rect x="163.4" y="136" width="16" height="27" rx="1.5"/>
                  <rect x="220.5" y="136" width="16" height="27" rx="1.5"/>
                  <rect x="249.1" y="136" width="16" height="27" rx="1.5"/>
                  <rect x="306.2" y="136" width="16" height="27" rx="1.5"/>
                  <rect x="334.8" y="136" width="16" height="27" rx="1.5"/>
                  <rect x="363.4" y="136" width="16" height="27" rx="1.5"/>
                </g>
              </g>
            </svg>
            <div class="picker-badge" data-role="picker-title">Aether Piano</div>
          </div>

          <div class="console-shell" data-role="console-shell">
            <header class="header-bar" data-role="header-bar">
              <div class="title-group">
                <ha-icon class="station-icon" icon="mdi:piano" aria-hidden="true"></ha-icon>
                <span class="title-text" data-role="title-text"></span>
                <div class="status-pill" data-role="status-pill" data-status="dormant">
                  <span class="status-dot"></span>
                  <span data-role="status-label">Dormant (0% CPU)</span>
                </div>
              </div>
            </header>

            <div class="legend-bar" data-role="legend-bar" aria-label="Recital Horizon Layer Legend">
              <span class="legend-chip" data-role="legend-layer-1">
                <span class="legend-dot" data-layer="1"></span>
                <span>1·Character</span>
              </span>
              <span class="legend-chip" data-role="legend-layer-2">
                <span class="legend-dot" data-layer="2"></span>
                <span>2·Resonance</span>
              </span>
              <span class="legend-chip" data-role="legend-layer-3">
                <span class="legend-dot" data-layer="3"></span>
                <span>3·Voicing</span>
              </span>
              <span class="legend-chip" data-role="legend-layer-4">
                <span class="legend-dot" data-layer="4"></span>
                <span>4·Dynamics</span>
              </span>
            </div>

            <div class="visualizer-wrap" data-role="visualizer-wrap">
              <canvas data-role="canvas"></canvas>
            </div>

            <div class="subwave-bar" data-role="subwave-bar">
              <div class="preview-cluster">
                <button
                  type="button"
                  class="preview-btn"
                  data-role="preview-btn"
                  data-haptic="light"
                  aria-pressed="false"
                  title="Audition Solo Piano Recital in Browser / Companion App"
                  aria-label="Audition Solo Piano Recital in Browser / Companion App"
                >
                  <ha-icon data-role="preview-icon" icon="mdi:headphones" aria-hidden="true"></ha-icon>
                </button>
                <div
                  class="inline-notice"
                  data-role="status-notice"
                  data-empty="true"
                  aria-live="polite"
                ></div>
              </div>

              <button
                type="button"
                class="watchdog-pill"
                data-role="watchdog-pill"
                data-haptic="light"
                aria-expanded="false"
                title="Stream Watchdog: Strict — Auto-reconnects dropped Wi-Fi/Cast streams while letting voice or physical stop end playback cleanly. Click for details."
                aria-label="Stream Watchdog Mode Info"
              >
                <ha-icon icon="mdi:shield-sync-outline" aria-hidden="true"></ha-icon>
                <span data-role="watchdog-badge">Strict</span>
                <ha-icon class="tip-hint-icon" icon="mdi:information-outline" aria-hidden="true"></ha-icon>
              </button>
            </div>

            <div class="console-scroll">
              <section class="section-card" aria-label="Four Section Solo Piano Recital Console">
                <!-- PRESET SELECTOR & SAVE/MANAGE TOOLBAR -->
                <div class="preset-toolbar" data-role="preset-toolbar">
                  <ha-icon
                    class="preset-toolbar-icon"
                    icon="mdi:bookmark-music-outline"
                    aria-hidden="true"
                  ></ha-icon>
                  <select
                    class="compact-select preset-select"
                    data-role="preset-select"
                    title="Select Recital Preset"
                    aria-label="Recital Preset"
                  ></select>
                  <div class="preset-actions">
                    <button
                      type="button"
                      class="icon-btn preset-action-btn"
                      data-role="preset-overwrite-btn"
                      data-haptic="light"
                      title="Save Changes to Current Preset"
                      aria-label="Save Changes to Current Preset"
                      disabled
                    >
                      <ha-icon icon="mdi:content-save-outline" aria-hidden="true"></ha-icon>
                    </button>
                    <button
                      type="button"
                      class="icon-btn preset-action-btn"
                      data-role="preset-new-btn"
                      data-haptic="light"
                      title="Save Current Recital as New Preset"
                      aria-label="Save Current Recital as New Preset"
                    >
                      <ha-icon icon="mdi:bookmark-plus-outline" aria-hidden="true"></ha-icon>
                    </button>
                    <button
                      type="button"
                      class="icon-btn preset-action-btn"
                      data-role="preset-rename-btn"
                      data-haptic="light"
                      title="Rename Preset"
                      aria-label="Rename Preset"
                      disabled
                    >
                      <ha-icon icon="mdi:pencil-outline" aria-hidden="true"></ha-icon>
                    </button>
                    <button
                      type="button"
                      class="icon-btn preset-action-btn danger"
                      data-role="preset-delete-btn"
                      data-haptic="heavy"
                      title="Delete Preset"
                      aria-label="Delete Preset"
                      disabled
                    >
                      <ha-icon icon="mdi:delete-outline" aria-hidden="true"></ha-icon>
                    </button>
                  </div>
                </div>

                <!-- 1. CHARACTER & PHRASING -->
                <div class="layer-block" data-layer="1">
                  <div class="section-header-left">
                    <span class="section-label">
                      <span class="layer-swatch" aria-hidden="true"></span>
                      <span>1. Character &amp; Phrasing</span>
                    </span>
                    <button
                      type="button"
                      class="metric-pill editable-pct-pill"
                      data-role="tempo-badge"
                      data-haptic="light"
                      title="Click to enter exact Phrasing Tempo (44–108 BPM)"
                      aria-label="Edit Phrasing Tempo BPM"
                    >68 BPM</button>
                    <span class="metric-pill" data-role="key-badge" data-tone="key">Db Major</span>
                  </div>
                  <div class="pill-group" data-role="character-pills"></div>
                  <div class="persona-sliders-stack" data-role="persona-sliders-wrap" hidden></div>
                  <div class="slider-row with-trailing-action" data-role="tempo-slider-row">
                    <label class="slider-label" for="ap-tempo">Tempo</label>
                    <input id="ap-tempo" type="range" min="44" max="108" step="1" data-role="tempo-slider" aria-label="Phrasing Tempo BPM" />
                    <button
                      type="button"
                      class="info-pill"
                      data-role="character-info-pill"
                      data-haptic="light"
                      aria-expanded="false"
                      title="Classical Personas, Smart Cadential Hand-Offs & Tempo Guide — Click for details"
                      aria-label="Character Personas and Cadential Hand-Off Explanation"
                    >
                      <span data-role="tempo-marking-badge">Andante · 68 BPM</span>
                      <ha-icon class="tip-hint-icon" icon="mdi:information-outline" aria-hidden="true"></ha-icon>
                    </button>
                    <button
                      type="button"
                      class="icon-btn"
                      data-role="next-phrase-btn"
                      data-haptic="light"
                      title="Compose Next Phrase / Cadential Hand-Off Now"
                      aria-label="Compose Next Phrase / Cadential Hand-Off Now"
                    >
                      <ha-icon icon="mdi:skip-next-outline" aria-hidden="true"></ha-icon>
                    </button>
                  </div>
                </div>

                <!-- 2. SUSTAIN & RESONANCE -->
                <div class="layer-block" data-layer="2">
                  <div class="section-header-left">
                    <span class="section-label">
                      <span class="layer-swatch" aria-hidden="true"></span>
                      <span>2. Sustain &amp; Resonance</span>
                    </span>
                    <button
                      type="button"
                      class="metric-pill editable-pct-pill"
                      data-role="resonance-badge"
                      data-haptic="light"
                      title="Click to enter exact Sustain & Soundboard Resonance %"
                      aria-label="Edit Sustain and Resonance percentage"
                    >55%</button>
                  </div>
                  <div class="pill-group" data-role="resonance-pills"></div>
                  <div class="slider-row" data-role="resonance-slider-row">
                    <label class="slider-label" for="ap-resonance">Resonance</label>
                    <input id="ap-resonance" type="range" min="0" max="100" step="1" data-role="resonance-slider" aria-label="Sustain Pedal and Soundboard Resonance" />
                    <button
                      type="button"
                      class="info-pill"
                      data-role="resonance-info-pill"
                      data-haptic="light"
                      aria-expanded="false"
                      title="Damper-Pedal Sustain & Wooden Soundboard Space — Click for listening fit guide"
                      aria-label="Sustain and Resonance Explanation"
                    >
                      <span data-role="resonance-tier-badge">Salon Parlor · 55%</span>
                      <ha-icon class="tip-hint-icon" icon="mdi:information-outline" aria-hidden="true"></ha-icon>
                    </button>
                  </div>
                </div>

                <!-- 3. HAMMER VOICING -->
                <div class="layer-block" data-layer="3">
                  <div class="section-header-left">
                    <span class="section-label">
                      <span class="layer-swatch" aria-hidden="true"></span>
                      <span>3. Hammer Voicing</span>
                    </span>
                    <button
                      type="button"
                      class="metric-pill editable-pct-pill"
                      data-role="voicing-badge"
                      data-haptic="light"
                      title="Click to enter exact Felt Hammer Voicing %"
                      aria-label="Edit Felt Hammer Voicing percentage"
                    >58%</button>
                  </div>
                  <div class="pill-group" data-role="voicing-pills"></div>
                  <div class="slider-row" data-role="voicing-slider-row">
                    <label class="slider-label" for="ap-voicing">Voicing</label>
                    <input id="ap-voicing" type="range" min="0" max="100" step="1" data-role="voicing-slider" aria-label="Felt Hammer Voicing Brightness" />
                    <button
                      type="button"
                      class="info-pill"
                      data-role="voicing-info-pill"
                      data-haptic="light"
                      aria-expanded="false"
                      title="Felt Hammer Voicing & Inharmonic String Partials — Click for listening fit guide"
                      aria-label="Hammer Voicing Explanation"
                    >
                      <span data-role="voicing-tier-badge">Concert Felt · 58%</span>
                      <ha-icon class="tip-hint-icon" icon="mdi:information-outline" aria-hidden="true"></ha-icon>
                    </button>
                  </div>
                </div>

                <!-- 4. DYNAMICS & NIGHT CLAMP -->
                <div class="layer-block" data-layer="4">
                  <div class="section-header-left">
                    <span class="section-label">
                      <span class="layer-swatch" aria-hidden="true"></span>
                      <span>4. Dynamics &amp; Night Clamp</span>
                    </span>
                    <button
                      type="button"
                      class="metric-pill editable-pct-pill"
                      data-role="phrase-badge"
                      data-haptic="light"
                      title="Click to enter exact Rolling Phrase Horizon (30–60s)"
                      aria-label="Edit Rolling Phrase Horizon seconds"
                    >40s</button>
                    <span class="metric-pill" data-role="night-active-badge" data-tone="night" hidden>Night Clamp</span>
                  </div>
                  <div class="pill-group" data-role="dynamics-pills"></div>
                  <div class="slider-row" data-role="phrase-slider-row">
                    <label class="slider-label" for="ap-phrase">Phrase</label>
                    <input id="ap-phrase" type="range" min="30" max="60" step="1" data-role="phrase-slider" aria-label="Rolling Phrase Horizon Seconds" />
                    <button
                      type="button"
                      class="info-pill"
                      data-role="dynamics-info-pill"
                      data-haptic="light"
                      aria-expanded="false"
                      title="Daytime Natural Swells vs. Nighttime Peak Clamping & Warm High-Shelf — Click for details"
                      aria-label="Dynamics and Night Clamp Explanation"
                    >
                      <span data-role="dynamics-tier-badge">Natural Swells</span>
                      <ha-icon class="tip-hint-icon" icon="mdi:information-outline" aria-hidden="true"></ha-icon>
                    </button>
                  </div>
                </div>
              </section>

              <section class="section-card" aria-label="Local LAN Speaker Broadcast">
                <div class="row-between">
                  <span class="section-label">Local LAN Speaker Stream</span>
                  <span class="metric-pill" data-role="random-badge" data-tone="random" hidden>One-Time Random</span>
                </div>
                <div class="speaker-grid">
                  <div class="picker-slot" data-picker-slot-for="speaker"></div>
                  <select class="compact-select" data-role="duration-select" aria-label="Auto-Stop Timer Duration"></select>
                </div>
                <div class="action-row">
                  <button
                    type="button"
                    class="btn-primary"
                    data-role="start-btn"
                    data-haptic="light"
                    title="Tune In Target Speaker"
                    aria-label="Tune In Target Speaker"
                  >
                    <ha-icon icon="mdi:cast-audio" aria-hidden="true"></ha-icon>
                  </button>
                  <button
                    type="button"
                    class="btn-secondary"
                    data-role="random-btn"
                    data-haptic="light"
                    title="Start One-Time Random Classical Recital (Reverts to Saved Settings on Stop)"
                    aria-label="Start One-Time Random Classical Recital"
                  >
                    <ha-icon icon="mdi:shuffle-variant" aria-hidden="true"></ha-icon>
                  </button>
                  <button
                    type="button"
                    class="btn-danger"
                    data-role="stop-all-btn"
                    data-haptic="heavy"
                    title="Stop All Speakers"
                    aria-label="Stop All Speakers"
                  >
                    <ha-icon icon="mdi:stop-circle-outline" aria-hidden="true"></ha-icon>
                  </button>
                </div>
                <div class="active-chips" data-role="subscriber-chips"></div>
              </section>

              <div class="diag-strip" data-role="diag-strip">
                <span data-role="diag-engine">24kHz PCM · 0% Idle CPU</span>
                <span data-role="diag-buffer">Buffer: 0.0 s</span>
                <span data-role="diag-reconnects">Reconnects: 0</span>
              </div>
            </div>

            <!-- Acoustic / Musical Explanation Modal (MODAL-DIALOG View Modal) -->
            <dialog
              class="ha-modal"
              data-role="info-popover"
              data-modal-kind="view"
              aria-labelledby="ap-info-modal-title"
            >
              <div class="ha-modal-surface">
                <header class="ha-modal-header" data-role="modal-header">
                  <button
                    type="button"
                    class="ha-modal-icon-btn"
                    data-role="info-popover-close"
                    data-modal-action="close"
                    data-haptic="light"
                    title="Close"
                    aria-label="Close"
                  >
                    <ha-icon icon="mdi:close" aria-hidden="true"></ha-icon>
                  </button>
                  <h2
                    class="ha-modal-title"
                    id="ap-info-modal-title"
                    data-role="info-popover-title"
                  ></h2>
                </header>
                <div class="ha-modal-body popover-body" data-role="info-popover-body"></div>
              </div>
            </dialog>

            <!-- Direct-Entry Editable % / BPM / s Modal (MODAL-DIALOG Form Modal) -->
            <dialog
              class="ha-modal ha-modal-compact"
              data-role="pct-edit-popover"
              data-modal-kind="form"
              aria-labelledby="ap-pct-modal-title"
            >
              <form class="ha-modal-surface" data-role="pct-edit-form" novalidate>
                <header class="ha-modal-header" data-role="modal-header">
                  <button
                    type="button"
                    class="ha-modal-icon-btn"
                    data-role="pct-edit-cancel"
                    data-modal-action="close"
                    data-haptic="light"
                    title="Cancel"
                    aria-label="Cancel"
                  >
                    <ha-icon icon="mdi:close" aria-hidden="true"></ha-icon>
                  </button>
                  <h2
                    class="ha-modal-title"
                    id="ap-pct-modal-title"
                    data-role="pct-edit-title"
                  ></h2>
                  <div class="ha-modal-actions">
                    <button
                      type="submit"
                      class="ha-modal-confirm-btn"
                      data-role="pct-edit-save"
                      data-modal-action="confirm"
                      title="Save Value"
                      aria-label="Save Value"
                    >
                      <ha-icon icon="mdi:check" aria-hidden="true"></ha-icon>
                    </button>
                  </div>
                </header>
                <div class="ha-modal-body">
                  <div class="pct-edit-controls">
                    <input
                      type="number"
                      class="pct-edit-input"
                      data-role="pct-edit-input"
                      aria-label="Numeric Value"
                    />
                    <span class="pct-edit-unit" data-role="pct-edit-unit">%</span>
                  </div>
                </div>
              </form>
            </dialog>

            <!-- Save New Preset / Rename Preset Form Modal (MODAL-* Top-Layer <dialog>) -->
            <dialog
              class="ha-modal"
              data-role="preset-form-modal"
              data-modal-kind="form"
              aria-labelledby="ap-preset-modal-title"
            >
              <form class="ha-modal-surface" data-role="preset-modal-form" novalidate>
                <header class="ha-modal-header" data-role="modal-header">
                  <button
                    type="button"
                    class="ha-modal-icon-btn"
                    data-role="preset-modal-close"
                    data-modal-action="close"
                    data-haptic="light"
                    title="Cancel"
                    aria-label="Cancel"
                  >
                    <ha-icon icon="mdi:close" aria-hidden="true"></ha-icon>
                  </button>
                  <h2
                    class="ha-modal-title"
                    id="ap-preset-modal-title"
                    data-role="preset-modal-title"
                  >Save Preset</h2>
                  <div class="ha-modal-actions">
                    <button
                      type="submit"
                      class="ha-modal-confirm-btn"
                      data-role="preset-modal-save"
                      data-modal-action="confirm"
                      title="Save Preset"
                      aria-label="Save Preset"
                    >
                      <ha-icon icon="mdi:check" aria-hidden="true"></ha-icon>
                    </button>
                  </div>
                </header>
                <div class="ha-modal-body">
                  <div class="ha-modal-field">
                    <label class="ha-modal-label" for="ap-preset-name-input">Preset Name</label>
                    <input
                      id="ap-preset-name-input"
                      type="text"
                      maxlength="48"
                      class="ha-modal-input"
                      data-role="preset-name-input"
                      placeholder="e.g. Late Night Nocturne"
                      aria-label="Preset Name"
                    />
                  </div>
                  <div class="ha-modal-hint" data-role="preset-modal-summary"></div>
                  <div class="ha-modal-error" data-role="preset-modal-error" hidden></div>
                </div>
              </form>
            </dialog>
          </div>

          <button
            type="button"
            class="settings-gear-btn"
            data-role="settings-gear"
            data-haptic="light"
            title="Card Settings"
            aria-label="Card Settings"
          >
            <ha-icon icon="mdi:cog" aria-hidden="true"></ha-icon>
          </button>

          <div class="drawer-backdrop" data-role="drawer-backdrop" data-open="false"></div>
          <aside
            class="settings-drawer"
            data-role="settings-drawer"
            data-open="false"
            aria-label="Aether Piano Card Settings"
          >
            <div class="drawer-header">
              <span class="drawer-title">Card Settings</span>
              <button
                type="button"
                class="drawer-close-btn"
                data-role="settings-close"
                data-haptic="light"
                title="Close Settings"
                aria-label="Close Settings"
              >
                <ha-icon icon="mdi:close" aria-hidden="true"></ha-icon>
              </button>
            </div>
            <div class="drawer-body" data-role="drawer-body"></div>
          </aside>
        </div>
      </ha-card>
    `;

    this._initHaptics();
    this._mountStaticChoicePills();
    this._bindConsoleEvents();
    this._domBuilt = true;
  }

  _mountStaticChoicePills() {
    // 1. Character Persona Multi-Select Buttons
    const charWrap = this.shadowRoot.querySelector('[data-role="character-pills"]');
    for (const choice of CHARACTER_CHOICES) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "choice-btn";
      btn.dataset.characterChoice = choice.value;
      btn.dataset.haptic = "light";
      btn.setAttribute("aria-pressed", "false");
      btn.title = `${choice.label} (${choice.meter}) — Tap to select or combine for Smart Cadential Hand-Offs`;
      const icon = document.createElement("ha-icon");
      icon.setAttribute("icon", choice.icon);
      icon.setAttribute("aria-hidden", "true");
      const lbl = document.createElement("span");
      lbl.textContent = choice.label;
      btn.append(icon, lbl);
      btn.addEventListener("click", () => {
        this._handleCharacterPillClick(choice.value);
      });
      charWrap.appendChild(btn);
    }

    // 2. Sustain & Resonance Acoustic Room Preset Buttons
    const resWrap = this.shadowRoot.querySelector('[data-role="resonance-pills"]');
    for (const preset of RESONANCE_PRESETS) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "choice-btn";
      btn.dataset.resonancePreset = preset.id;
      btn.dataset.haptic = "light";
      btn.setAttribute("aria-pressed", "false");
      btn.title = `${preset.label} (${preset.value}% Resonance)`;
      const icon = document.createElement("ha-icon");
      icon.setAttribute("icon", preset.icon);
      icon.setAttribute("aria-hidden", "true");
      const lbl = document.createElement("span");
      lbl.textContent = preset.label;
      btn.append(icon, lbl);
      btn.addEventListener("click", () => {
        this._triggerLayerHighlight(2);
        this._queuePianoPatch({ sustain_resonance: preset.value });
      });
      resWrap.appendChild(btn);
    }

    // 3. Hammer Voicing Felt Preset Buttons
    const voiceWrap = this.shadowRoot.querySelector('[data-role="voicing-pills"]');
    for (const preset of VOICING_PRESETS) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "choice-btn";
      btn.dataset.voicingPreset = preset.id;
      btn.dataset.haptic = "light";
      btn.setAttribute("aria-pressed", "false");
      btn.title = `${preset.label} (${preset.value}% Voicing)`;
      const icon = document.createElement("ha-icon");
      icon.setAttribute("icon", preset.icon);
      icon.setAttribute("aria-hidden", "true");
      const lbl = document.createElement("span");
      lbl.textContent = preset.label;
      btn.append(icon, lbl);
      btn.addEventListener("click", () => {
        this._triggerLayerHighlight(3);
        this._queuePianoPatch({ brightness: preset.value });
      });
      voiceWrap.appendChild(btn);
    }

    // 4. Dynamics & Night Clamp Preset Buttons
    const dynWrap = this.shadowRoot.querySelector('[data-role="dynamics-pills"]');
    for (const preset of DYNAMIC_PRESETS) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "choice-btn";
      btn.dataset.dynamicsPreset = preset.id;
      btn.dataset.haptic = "light";
      btn.setAttribute("aria-pressed", "false");
      btn.title = preset.label;
      const icon = document.createElement("ha-icon");
      icon.setAttribute("icon", preset.icon);
      icon.setAttribute("aria-hidden", "true");
      const lbl = document.createElement("span");
      lbl.textContent = preset.label;
      btn.append(icon, lbl);
      btn.addEventListener("click", () => {
        this._triggerLayerHighlight(4);
        this._queuePianoPatch({
          dynamic_mode: preset.dynamic_mode,
          night_high_shelf: preset.night_high_shelf,
        });
      });
      dynWrap.appendChild(btn);
    }
  }

  _handleCharacterPillClick(charValue) {
    if (this._isControlLockedForCaller()) {
      this._haptic("failure");
      this._setNotice("Recital controls are locked to Home Assistant Admins.", "warning");
      return;
    }
    this._triggerLayerHighlight(1);
    const allowHandoffs = this._config?.allow_character_handoffs !== false;
    if (!allowHandoffs) {
      this._queuePianoPatch({
        character: charValue,
        characters: [charValue],
      });
      return;
    }

    const curActive = getActiveCharacters(this._piano);
    const weights = getNormalizedCharacterWeights(this._piano);
    let nextChars;
    if (curActive.includes(charValue)) {
      if (curActive.length <= 1) {
        this._haptic("warning");
        this._setNotice(
          "At least one classical persona remains active. Tap a second persona to enable Smart Cadential Hand-Offs.",
          "info"
        );
        return;
      }
      nextChars = curActive.filter((c) => c !== charValue);
    } else {
      nextChars = [...curActive, charValue];
      if ((Number(weights[charValue]) || 0) <= 0) {
        weights[charValue] = 30;
      }
    }

    this._queuePianoPatch({
      character: nextChars[0],
      characters: nextChars,
      character_weights: weights,
    });

    if (nextChars.length > 1) {
      const names = nextChars
        .map((k) => CHARACTER_CHOICES.find((c) => c.value === k)?.label || k)
        .join(" + ");
      this._setNotice(
        `Smart Cadential Hand-Offs active (${names}) — transitions smoothly at phrase cadences.`,
        "info"
      );
    }
  }

  _bindConsoleEvents() {
    const sr = this.shadowRoot;

    // Settings drawer open/close
    sr.querySelector('[data-role="settings-gear"]').addEventListener("click", (ev) => {
      ev.stopPropagation();
      this._toggleDrawer(!this._drawerOpen);
    });
    sr.querySelector('[data-role="settings-close"]').addEventListener("click", () => {
      this._toggleDrawer(false);
    });
    sr.querySelector('[data-role="drawer-backdrop"]').addEventListener("click", () => {
      this._toggleDrawer(false);
    });

    // Native <dialog> modal backdrop dismissal, close sync & form submit
    const infoPop = sr.querySelector('[data-role="info-popover"]');
    infoPop.addEventListener("click", (ev) => {
      ev.stopPropagation();
      if (ev.target === infoPop) {
        this._closeInfoPopover();
      }
    });
    infoPop.addEventListener("close", () => {
      if (this._activeInfoAnchor) {
        this._activeInfoAnchor.setAttribute("aria-expanded", "false");
      }
      this._activeInfoTopic = null;
      this._activeInfoAnchor = null;
    });
    sr.querySelector('[data-role="info-popover-close"]').addEventListener("click", (ev) => {
      ev.stopPropagation();
      this._closeInfoPopover();
    });

    const pctPop = sr.querySelector('[data-role="pct-edit-popover"]');
    pctPop.addEventListener("click", (ev) => {
      ev.stopPropagation();
      if (ev.target === pctPop) {
        this._closePctEditor();
      }
    });
    pctPop.addEventListener("close", () => {
      this._pctEditSpec = null;
    });
    sr.querySelector('[data-role="pct-edit-form"]').addEventListener("submit", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      this._commitPctEditor();
    });
    sr.querySelector('[data-role="pct-edit-cancel"]').addEventListener("click", (ev) => {
      ev.stopPropagation();
      this._closePctEditor();
    });

    const presetDlg = sr.querySelector('[data-role="preset-form-modal"]');
    presetDlg.addEventListener("click", (ev) => {
      ev.stopPropagation();
      if (ev.target === presetDlg) {
        this._closePresetModal();
      }
    });
    presetDlg.addEventListener("close", () => {
      this._presetModalMode = null;
      this._presetModalTargetId = null;
      this._setPresetModalError("");
    });
    sr.querySelector('[data-role="preset-modal-form"]').addEventListener("submit", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      this._submitPresetModal();
    });
    sr.querySelector('[data-role="preset-modal-close"]').addEventListener("click", (ev) => {
      ev.stopPropagation();
      this._closePresetModal();
    });
    sr.querySelector('[data-role="preset-name-input"]').addEventListener("input", () => {
      if (!sr.querySelector('[data-role="preset-modal-error"]')?.hidden) {
        this._setPresetModalError("");
      }
    });

    // Preset selector & save/manage toolbar
    const presetSelect = sr.querySelector('[data-role="preset-select"]');
    this._bindSelectGuard(presetSelect, () => {
      this._syncPresetControls(
        this._piano || DEFAULT_PIANO_STATE,
        this._isControlLockedForCaller()
      );
    });
    presetSelect.addEventListener("change", () => {
      this._haptic("selection");
      this._handlePresetSelectChange(presetSelect.value);
    });
    sr.querySelector('[data-role="preset-overwrite-btn"]').addEventListener("click", () => {
      this._handleOverwriteCurrentPreset();
    });
    sr.querySelector('[data-role="preset-new-btn"]').addEventListener("click", () => {
      this._openPresetModal("create");
    });
    sr.querySelector('[data-role="preset-rename-btn"]').addEventListener("click", () => {
      this._openPresetModal("rename");
    });
    sr.querySelector('[data-role="preset-delete-btn"]').addEventListener("click", () => {
      this._handleDeleteCurrentPreset();
    });

    // Info popover trigger buttons
    const bindInfoTrigger = (role, topic) => {
      const btn = sr.querySelector(`[data-role="${role}"]`);
      if (!btn) return;
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        this._toggleInfoPopover(topic, btn);
      });
    };
    bindInfoTrigger("watchdog-pill", "watchdog");
    bindInfoTrigger("character-info-pill", "character");
    bindInfoTrigger("resonance-info-pill", "resonance");
    bindInfoTrigger("voicing-info-pill", "voicing");
    bindInfoTrigger("dynamics-info-pill", "dynamics");

    // Populate native Timer dropdown options
    const durationSelect = sr.querySelector('[data-role="duration-select"]');
    if (durationSelect) {
      const durNodes = [];
      for (const opt of DURATION_OPTIONS) {
        const optEl = document.createElement("option");
        optEl.value = opt.value;
        optEl.textContent = opt.label;
        durNodes.push(optEl);
      }
      durationSelect.replaceChildren(...durNodes);
      durationSelect.value = String(this._selectedDuration || "0");
      durationSelect.addEventListener("change", () => {
        this._haptic("selection");
        this._selectedDuration = durationSelect.value;
      });
    }

    // Clickable direct-entry metric pills
    const tempoBadge = sr.querySelector('[data-role="tempo-badge"]');
    tempoBadge.addEventListener("click", (ev) => {
      ev.stopPropagation();
      this._openPctEditor(
        {
          title: "Phrasing Tempo (44–108 BPM)",
          min: 44,
          max: 108,
          step: 1,
          unit: "BPM",
          current: Math.round(Number(this._piano?.tempo_bpm) || 68),
          onSave: (val) => {
            this._triggerLayerHighlight(1);
            this._queuePianoPatch({ tempo_bpm: val });
          },
        },
        tempoBadge
      );
    });

    const resBadge = sr.querySelector('[data-role="resonance-badge"]');
    resBadge.addEventListener("click", (ev) => {
      ev.stopPropagation();
      this._openPctEditor(
        {
          title: "Sustain & Resonance (0–100%)",
          min: 0,
          max: 100,
          step: 1,
          unit: "%",
          current: Math.round(Number(this._piano?.sustain_resonance) ?? 55),
          onSave: (val) => {
            this._triggerLayerHighlight(2);
            this._queuePianoPatch({ sustain_resonance: val });
          },
        },
        resBadge
      );
    });

    const voiceBadge = sr.querySelector('[data-role="voicing-badge"]');
    voiceBadge.addEventListener("click", (ev) => {
      ev.stopPropagation();
      this._openPctEditor(
        {
          title: "Hammer Voicing Brightness (0–100%)",
          min: 0,
          max: 100,
          step: 1,
          unit: "%",
          current: Math.round(Number(this._piano?.brightness) ?? 58),
          onSave: (val) => {
            this._triggerLayerHighlight(3);
            this._queuePianoPatch({ brightness: val });
          },
        },
        voiceBadge
      );
    });

    const phraseBadge = sr.querySelector('[data-role="phrase-badge"]');
    phraseBadge.addEventListener("click", (ev) => {
      ev.stopPropagation();
      this._openPctEditor(
        {
          title: "Rolling Phrase Horizon (30–60s)",
          min: 30,
          max: 60,
          step: 1,
          unit: "s",
          current: Math.round(Number(this._piano?.phrase_seconds) || 40),
          onSave: (val) => {
            this._triggerLayerHighlight(4);
            this._queuePianoPatch({ phrase_seconds: val });
          },
        },
        phraseBadge
      );
    });

    // Global click & Escape dismissal inside shadow root
    sr.addEventListener("click", () => {
      if (this._activeInfoTopic) this._closeInfoPopover();
      if (this._pctEditSpec) this._closePctEditor();
    });

    sr.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") {
        if (this._presetModalMode) {
          ev.stopPropagation();
          this._closePresetModal();
        } else if (this._pctEditSpec) {
          ev.stopPropagation();
          this._closePctEditor();
        } else if (this._activeInfoTopic) {
          ev.stopPropagation();
          this._closeInfoPopover();
        } else if (this._drawerOpen) {
          ev.stopPropagation();
          this._toggleDrawer(false);
        }
      }
    });

    // Continuous Range Sliders (50ms-throttled selection haptics)
    const bindRange = (role, paramKey, layerIdx) => {
      const slider = sr.querySelector(`[data-role="${role}"]`);
      if (!slider) return;
      slider.addEventListener("input", () => {
        const val = Number(slider.value);
        if (String(val) !== slider.dataset.lastStep) {
          slider.dataset.lastStep = String(val);
          this._haptic("selection");
        }
        if (layerIdx > 0) {
          this._triggerLayerHighlight(layerIdx);
        }
        this._queuePianoPatch({ [paramKey]: val });
      });
    };
    bindRange("tempo-slider", "tempo_bpm", 1);
    bindRange("resonance-slider", "sustain_resonance", 2);
    bindRange("voicing-slider", "brightness", 3);
    bindRange("phrase-slider", "phrase_seconds", 4);

    // Next Phrase / Preview / Transport Buttons
    sr.querySelector('[data-role="next-phrase-btn"]').addEventListener("click", () => {
      this._triggerLayerHighlight(1);
      this._invokeAction("next_phrase", {}, "next_phrase");
    });

    sr.querySelector('[data-role="preview-btn"]').addEventListener("click", () => {
      this._toggleBrowserPreview();
    });

    const startTargetStream = (actionName, hapticKey) => {
      const target = this._resolveAutoDefaultSpeaker();
      if (!target) {
        this._haptic("warning");
        this._setNotice("Select a target media_player speaker first.", "warning");
        return;
      }
      const dur = Number(this._selectedDuration) || 0;
      this._invokeAction(
        actionName,
        {
          entity_ids: [target],
          duration_minutes: dur,
        },
        hapticKey
      );
    };

    sr.querySelector('[data-role="start-btn"]').addEventListener("click", () => {
      startTargetStream("start_speakers", "start");
    });

    sr.querySelector('[data-role="random-btn"]').addEventListener("click", () => {
      startTargetStream("random", "random");
    });

    sr.querySelector('[data-role="stop-all-btn"]').addEventListener("click", () => {
      this._invokeAction("stop", { fade_out_seconds: 2.5 });
    });
  }

  _syncDynamicPersonaShareSliders(activeChars, weightsMap, locked) {
    const wrap = this.shadowRoot?.querySelector('[data-role="persona-sliders-wrap"]');
    if (!wrap) return;

    const allowHandoffs = this._config?.allow_character_handoffs !== false;
    const showMulti = allowHandoffs && activeChars.length > 1;
    wrap.hidden = !showMulti;

    if (!showMulti) {
      if (this._renderedCharacterRowsKey !== "single") {
        this._renderedCharacterRowsKey = "single";
        wrap.replaceChildren();
      }
      return;
    }

    const rowKey = activeChars.join(",");
    if (this._renderedCharacterRowsKey !== rowKey) {
      this._renderedCharacterRowsKey = rowKey;
      const rows = [];
      for (const charKey of activeChars) {
        const choice = CHARACTER_CHOICES.find((c) => c.value === charKey);
        const labelName = choice ? choice.label : charKey;

        const row = document.createElement("div");
        row.className = "slider-row";
        row.dataset.personaRowFor = charKey;

        const cluster = document.createElement("span");
        cluster.className = "slider-label-cluster";
        const lbl = document.createElement("label");
        lbl.className = "slider-label";
        lbl.setAttribute("for", `ap-share-${charKey}`);
        lbl.textContent = `${labelName} Share`;

        const pctBtn = document.createElement("button");
        pctBtn.type = "button";
        pctBtn.className = "metric-pill editable-pct-pill";
        pctBtn.dataset.personaPctFor = charKey;
        pctBtn.dataset.haptic = "light";
        pctBtn.title = `Click to enter exact ${labelName} Recital Share %`;
        pctBtn.setAttribute("aria-label", `Edit ${labelName} Recital Share percentage`);
        pctBtn.addEventListener("click", (ev) => {
          ev.stopPropagation();
          const curWeights = getNormalizedCharacterWeights(this._piano);
          this._openPctEditor(
            {
              title: `${labelName} Recital Share (0–100%)`,
              min: 0,
              max: 100,
              step: 1,
              unit: "%",
              current: Math.round(curWeights[charKey] ?? 50),
              onSave: (val) => {
                this._triggerLayerHighlight(1);
                const nextWeights = {
                  ...getNormalizedCharacterWeights(this._piano),
                  [charKey]: val,
                };
                this._queuePianoPatch({ character_weights: nextWeights });
              },
            },
            pctBtn
          );
        });

        cluster.append(lbl, pctBtn);

        const slider = document.createElement("input");
        slider.id = `ap-share-${charKey}`;
        slider.type = "range";
        slider.min = "0";
        slider.max = "100";
        slider.step = "1";
        slider.dataset.personaSliderFor = charKey;
        slider.setAttribute("aria-label", `${labelName} Recital Share Weight`);
        slider.addEventListener("input", () => {
          const val = Number(slider.value);
          if (String(val) !== slider.dataset.lastStep) {
            slider.dataset.lastStep = String(val);
            this._haptic("selection");
          }
          this._triggerLayerHighlight(1);
          const nextWeights = {
            ...getNormalizedCharacterWeights(this._piano),
            [charKey]: val,
          };
          this._queuePianoPatch({ character_weights: nextWeights });
        });

        const infoBtn = document.createElement("button");
        infoBtn.type = "button";
        infoBtn.className = "info-pill";
        infoBtn.dataset.personaInfoFor = charKey;
        infoBtn.dataset.haptic = "light";
        infoBtn.setAttribute("aria-expanded", "false");
        infoBtn.title = "Smart Cadential Hand-Off Share — Click for explanation";
        infoBtn.setAttribute("aria-label", `${labelName} Cadential Hand-Off Share Explanation`);
        const tierTxt = document.createElement("span");
        tierTxt.dataset.personaTierFor = charKey;
        const tipIcon = document.createElement("ha-icon");
        tipIcon.className = "tip-hint-icon";
        tipIcon.setAttribute("icon", "mdi:information-outline");
        tipIcon.setAttribute("aria-hidden", "true");
        infoBtn.append(tierTxt, tipIcon);
        infoBtn.addEventListener("click", (ev) => {
          ev.stopPropagation();
          this._toggleInfoPopover("character", infoBtn);
        });

        row.append(cluster, slider, infoBtn);
        rows.push(row);
      }
      wrap.replaceChildren(...rows);
    }

    const shares = computeNormalizedPersonaShares(activeChars, weightsMap);
    for (const charKey of activeChars) {
      const rawWeight = Math.round(clampNum(weightsMap[charKey] ?? 50, 0, 100));
      const row = wrap.querySelector(`[data-persona-rowFor="${charKey}"], [data-persona-row-for="${charKey}"]`);
      if (row) {
        row.dataset.muted = String(rawWeight <= 0);
      }
      const pctBtn = wrap.querySelector(`[data-persona-pct-for="${charKey}"]`);
      if (pctBtn) {
        pctBtn.textContent = `${rawWeight}%`;
        pctBtn.disabled = locked;
      }
      const slider = wrap.querySelector(`[data-persona-slider-for="${charKey}"]`);
      if (slider) {
        slider.disabled = locked;
        if (this.shadowRoot.activeElement !== slider) {
          slider.value = String(rawWeight);
        }
      }
      const tierSpan = wrap.querySelector(`[data-persona-tier-for="${charKey}"]`);
      if (tierSpan) {
        tierSpan.textContent = describePersonaShareTier(rawWeight, shares[charKey] ?? 0);
      }
    }
  }

  _syncPresetControls(st, locked) {
    if (!this._domBuilt) return;
    const sr = this.shadowRoot;
    const presetSelect = sr.querySelector('[data-role="preset-select"]');
    const overwriteBtn = sr.querySelector('[data-role="preset-overwrite-btn"]');
    const newBtn = sr.querySelector('[data-role="preset-new-btn"]');
    const renameBtn = sr.querySelector('[data-role="preset-rename-btn"]');
    const deleteBtn = sr.querySelector('[data-role="preset-delete-btn"]');
    if (!presetSelect) return;

    const presets = normalizePresetsList(st?.presets);
    const active = presets.find((p) => p.id === st?.active_preset_id) || presets[0];
    const isCustom = Boolean(active && !active.builtin && active.id !== DEFAULT_PRESET_ID);
    const isModified = Boolean(st?.active_preset_modified && !st?.random_mode_active);

    const optionsSig = presets
      .map((p) => `${p.id}:${p.id === active.id && isModified ? 1 : 0}:${p.name}`)
      .join("|");

    if (this._lastPresetOptionsSig !== optionsSig) {
      if (this._isSelectBusy(presetSelect)) {
        presetSelect._pendingOptionSync = true;
      } else {
        const optionNodes = presets.map((p) => {
          const opt = document.createElement("option");
          opt.value = p.id;
          opt.textContent =
            p.id === active.id && isModified ? `${p.name} · Edited` : p.name;
          return opt;
        });
        presetSelect.replaceChildren(...optionNodes);
        this._lastPresetOptionsSig = optionsSig;
        presetSelect.value = active.id;
      }
    } else if (!this._isSelectBusy(presetSelect) && presetSelect.value !== active.id) {
      presetSelect.value = active.id;
    }

    const busyOrLocked = Boolean(locked || this._presetActionPending);
    presetSelect.disabled = busyOrLocked;

    if (overwriteBtn) {
      const canOverwrite = !busyOrLocked && isCustom && isModified;
      overwriteBtn.disabled = !canOverwrite;
      overwriteBtn.dataset.accent = isCustom && isModified ? "true" : "false";
      const overwriteLabel = !isCustom
        ? "Default Preset is Read-Only (Save as New Preset)"
        : isModified
          ? `Save Changes to "${active.name}"`
          : `"${active.name}" Has No Unsaved Changes`;
      overwriteBtn.title = overwriteLabel;
      overwriteBtn.setAttribute("aria-label", overwriteLabel);
    }

    if (newBtn) {
      newBtn.disabled = busyOrLocked;
      newBtn.dataset.accent = !isCustom && isModified ? "true" : "false";
      newBtn.title = "Save Current Recital as New Preset";
      newBtn.setAttribute("aria-label", "Save Current Recital as New Preset");
    }

    if (renameBtn) {
      renameBtn.disabled = busyOrLocked || !isCustom;
      const renameLabel = isCustom
        ? `Rename Preset "${active.name}"`
        : "Default Preset Cannot Be Renamed";
      renameBtn.title = renameLabel;
      renameBtn.setAttribute("aria-label", renameLabel);
    }

    if (deleteBtn) {
      deleteBtn.disabled = busyOrLocked || !isCustom;
      const deleteLabel = isCustom
        ? `Delete Preset "${active.name}"`
        : "Default Preset Cannot Be Deleted";
      deleteBtn.title = deleteLabel;
      deleteBtn.setAttribute("aria-label", deleteLabel);
    }
  }

  _syncControlsFromStation() {
    if (!this._domBuilt || this._pickerPreviewMode) return;
    const sr = this.shadowRoot;
    const st = this._piano || DEFAULT_PIANO_STATE;
    const locked = this._isControlLockedForCaller();
    this._syncPresetControls(st, locked);
    const setBadge = (role, text) => {
      const el = sr.querySelector(`[data-role="${role}"]`);
      if (el && el.textContent !== text) {
        el.textContent = text;
      }
    };

    // Header Status Pill
    const statusPill = sr.querySelector('[data-role="status-pill"]');
    const isBcast = Boolean(st.is_broadcasting);
    const subCount = Number(st.subscriber_count) || 0;
    if (statusPill) {
      if (!isBcast) {
        statusPill.dataset.status = "dormant";
        setBadge("status-label", "Dormant (0% CPU)");
      } else if (st.is_buffering || st.status === "buffering") {
        statusPill.dataset.status = "buffering";
        setBadge("status-label", "Buffering Phrase...");
      } else if (st.random_mode_active) {
        statusPill.dataset.status = "random";
        setBadge("status-label", `Random (${Math.max(1, subCount)} Playing)`);
      } else {
        statusPill.dataset.status = "playing";
        setBadge(
          "status-label",
          `${Math.max(1, subCount)} Playing · ${st.current_key || "Db Major"}`
        );
      }
    }

    const randomBadge = sr.querySelector('[data-role="random-badge"]');
    if (randomBadge) {
      randomBadge.hidden = !Boolean(st.random_mode_active && isBcast);
    }

    // 1. Character & Phrasing
    const activeChars = getActiveCharacters(st);
    const weights = getNormalizedCharacterWeights(st);
    const tempoVal = Math.round(clampNum(st.tempo_bpm ?? 68, 44, 108));
    setBadge("tempo-badge", `${tempoVal} BPM`);
    const activeCharObj = CHARACTER_CHOICES.find(
      (c) => c.value === (st.active_character || activeChars[0])
    );
    const keyPillText =
      activeChars.length > 1
        ? `${st.current_key || "Db Major"} · ${activeCharObj ? activeCharObj.label : "Nocturne"}`
        : st.current_key || "Db Major";
    setBadge("key-badge", keyPillText);
    setBadge("tempo-marking-badge", describeTempoMarking(tempoVal));

    for (const btn of sr.querySelectorAll("[data-character-choice]")) {
      const key = btn.dataset.characterChoice;
      btn.setAttribute("aria-pressed", String(activeChars.includes(key)));
      btn.disabled = locked;
    }

    this._syncDynamicPersonaShareSliders(activeChars, weights, locked);

    const tempoSlider = sr.querySelector('[data-role="tempo-slider"]');
    if (tempoSlider) {
      tempoSlider.disabled = locked;
      if (sr.activeElement !== tempoSlider) {
        tempoSlider.value = String(tempoVal);
      }
    }
    const tempoBadgeBtn = sr.querySelector('[data-role="tempo-badge"]');
    if (tempoBadgeBtn) tempoBadgeBtn.disabled = locked;

    // 2. Sustain & Resonance
    const resVal = Math.round(clampNum(st.sustain_resonance ?? 55, 0, 100));
    setBadge("resonance-badge", `${resVal}%`);
    setBadge("resonance-tier-badge", describeResonanceTier(resVal));
    for (const btn of sr.querySelectorAll("[data-resonance-preset]")) {
      const preset = RESONANCE_PRESETS.find((p) => p.id === btn.dataset.resonancePreset);
      const match = Boolean(preset && resVal >= preset.min && resVal <= preset.max);
      btn.setAttribute("aria-pressed", String(match));
      btn.disabled = locked;
    }
    const resSlider = sr.querySelector('[data-role="resonance-slider"]');
    if (resSlider) {
      resSlider.disabled = locked;
      if (sr.activeElement !== resSlider) resSlider.value = String(resVal);
    }
    const resBadgeBtn = sr.querySelector('[data-role="resonance-badge"]');
    if (resBadgeBtn) resBadgeBtn.disabled = locked;

    // 3. Hammer Voicing
    const voiceVal = Math.round(clampNum(st.brightness ?? 58, 0, 100));
    setBadge("voicing-badge", `${voiceVal}%`);
    setBadge("voicing-tier-badge", describeVoicingTier(voiceVal));
    for (const btn of sr.querySelectorAll("[data-voicing-preset]")) {
      const preset = VOICING_PRESETS.find((p) => p.id === btn.dataset.voicingPreset);
      const match = Boolean(preset && voiceVal >= preset.min && voiceVal <= preset.max);
      btn.setAttribute("aria-pressed", String(match));
      btn.disabled = locked;
    }
    const voiceSlider = sr.querySelector('[data-role="voicing-slider"]');
    if (voiceSlider) {
      voiceSlider.disabled = locked;
      if (sr.activeElement !== voiceSlider) voiceSlider.value = String(voiceVal);
    }
    const voiceBadgeBtn = sr.querySelector('[data-role="voicing-badge"]');
    if (voiceBadgeBtn) voiceBadgeBtn.disabled = locked;

    // 4. Dynamics & Night Clamp
    const phraseVal = Math.round(clampNum(st.phrase_seconds ?? 40, 30, 60));
    const isNight = st.dynamic_mode === "nighttime" || Boolean(st.nighttime_enabled);
    const hasShelf = st.night_high_shelf !== false;
    setBadge("phrase-badge", `${phraseVal}s`);
    setBadge("dynamics-tier-badge", describeDynamicsBadge(st));

    const nightBadge = sr.querySelector('[data-role="night-active-badge"]');
    if (nightBadge) {
      nightBadge.hidden = !isNight;
      nightBadge.textContent = hasShelf ? "Night Clamp + Shelf" : "Night Clamp";
    }

    for (const btn of sr.querySelectorAll("[data-dynamics-preset]")) {
      const id = btn.dataset.dynamicsPreset;
      const pressed =
        (id === "daytime" && !isNight) ||
        (id === "night_clamp" && isNight && !hasShelf) ||
        (id === "night_warm" && isNight && hasShelf);
      btn.setAttribute("aria-pressed", String(pressed));
      btn.disabled = locked;
    }
    const phraseSlider = sr.querySelector('[data-role="phrase-slider"]');
    if (phraseSlider) {
      phraseSlider.disabled = locked;
      if (sr.activeElement !== phraseSlider) phraseSlider.value = String(phraseVal);
    }
    const phraseBadgeBtn = sr.querySelector('[data-role="phrase-badge"]');
    if (phraseBadgeBtn) phraseBadgeBtn.disabled = locked;

    // Watchdog Pill
    const isAggressive = st.watchdog_mode === "aggressive";
    setBadge("watchdog-badge", isAggressive ? "Aggressive" : "Strict");
    const watchdogPill = sr.querySelector('[data-role="watchdog-pill"]');
    if (watchdogPill) {
      const tipSummary = isAggressive
        ? "Stream Watchdog: Aggressive (Always Recover) — Automatically restarts playback after any drop until stopped from Home Assistant. Click for details."
        : "Stream Watchdog: Strict (Voice-Stop Friendly) — Auto-reconnects dropped Wi-Fi/Cast streams while letting voice or physical stop end playback cleanly. Click for details.";
      watchdogPill.title = tipSummary;
      watchdogPill.setAttribute("aria-label", tipSummary);
    }

    // Diagnostics Strip
    const synthMs = Number(st.last_phrase_synth_ms) || 0;
    const handoffs = Number(st.handoffs_completed) || 0;
    setBadge(
      "diag-engine",
      isBcast
        ? `24kHz PCM · Synth ${Math.round(synthMs)}ms${handoffs > 0 ? ` · ${handoffs} Hand-Offs` : ""}`
        : "24kHz PCM · 0% Idle CPU"
    );
    setBadge("diag-buffer", `Buffer: ${Number(st.buffer_seconds || 0).toFixed(1)} s`);
    setBadge("diag-reconnects", `Reconnects: ${Number(st.watchdog_reconnects) || 0}`);

    const previewBtn = sr.querySelector('[data-role="preview-btn"]');
    if (previewBtn) previewBtn.disabled = locked;
    const nextBtn = sr.querySelector('[data-role="next-phrase-btn"]');
    if (nextBtn) nextBtn.disabled = locked;
    const startBtn = sr.querySelector('[data-role="start-btn"]');
    if (startBtn) startBtn.disabled = locked;
    const randomBtn = sr.querySelector('[data-role="random-btn"]');
    if (randomBtn) randomBtn.disabled = locked;
    const stopAllBtn = sr.querySelector('[data-role="stop-all-btn"]');
    if (stopAllBtn) stopAllBtn.disabled = locked || !isBcast;

    this._syncViewModeHaPickers();
    this._renderSubscriberChips();

    if (this._activeInfoTopic && this._activeInfoAnchor) {
      this._openInfoPopover(this._activeInfoTopic, this._activeInfoAnchor);
    }
  }

  _renderSubscriberChips() {
    if (!this._domBuilt) return;
    const wrap = this.shadowRoot.querySelector('[data-role="subscriber-chips"]');
    if (!wrap) return;

    const subs = Array.isArray(this._piano?.subscribers)
      ? this._piano.subscribers
      : (this._piano?.active_speakers || []).map((eid) => ({
          entity_id: eid,
          state: "playing",
        }));

    const nodes = [];
    for (const sub of subs) {
      const entityId = String(sub.entity_id || "");
      if (!entityId) continue;
      const stObj = this._hass?.states?.[entityId];
      const friendly = formatHaEntityName(this._hass, stObj, entityId);

      const chip = document.createElement("div");
      chip.className = "speaker-chip";

      const spkIcon = document.createElement("ha-icon");
      spkIcon.className = "chip-speaker-icon";
      spkIcon.setAttribute("icon", "mdi:speaker-wireless");
      spkIcon.setAttribute("aria-hidden", "true");

      const nameBtn = document.createElement("span");
      nameBtn.className = "speaker-chip-name";
      nameBtn.tabIndex = 0;
      nameBtn.setAttribute("role", "button");
      nameBtn.setAttribute("aria-label", `Inspect ${friendly}`);
      nameBtn.title = `Hold to inspect ${friendly}`;
      const subState = sub.state ? ` · ${sub.state}` : "";
      nameBtn.textContent = `${friendly}${subState}`;

      nameBtn.addEventListener("pointerdown", () => {
        if (this._holdTimer) clearTimeout(this._holdTimer);
        this._holdTimer = setTimeout(() => {
          this._holdTimer = null;
          this._haptic("medium");
          dispatchHaMoreInfo(this, entityId);
        }, 460);
      });
      const clearHold = () => {
        if (this._holdTimer) {
          clearTimeout(this._holdTimer);
          this._holdTimer = null;
        }
      };
      nameBtn.addEventListener("pointerup", clearHold);
      nameBtn.addEventListener("pointercancel", clearHold);
      nameBtn.addEventListener("pointerleave", clearHold);
      nameBtn.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          dispatchHaMoreInfo(this, entityId);
        }
      });

      const stopBtn = document.createElement("button");
      stopBtn.type = "button";
      stopBtn.className = "chip-stop-btn";
      stopBtn.dataset.haptic = "light";
      stopBtn.setAttribute("aria-label", `Stop ${friendly}`);
      stopBtn.title = `Stop ${friendly}`;
      const closeIcon = document.createElement("ha-icon");
      closeIcon.setAttribute("icon", "mdi:close");
      closeIcon.setAttribute("aria-hidden", "true");
      stopBtn.appendChild(closeIcon);
      stopBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        this._invokeAction("stop", {
          entity_ids: [entityId],
          fade_out_seconds: 2.0,
        });
      });

      chip.append(spkIcon, nameBtn, stopBtn);
      nodes.push(chip);
    }

    wrap.replaceChildren(...nodes);
  }

  _toggleDrawer(open) {
    const isAdmin = this._hass?.user?.is_admin === true;
    const isLocked = this._isEffectiveAdminLocked();
    if (open && isLocked && !isAdmin && USER_SCOPED_KEYS.size === 0) {
      return;
    }

    this._drawerOpen = Boolean(open);
    const drawer = this.shadowRoot.querySelector('[data-role="settings-drawer"]');
    const backdrop = this.shadowRoot.querySelector('[data-role="drawer-backdrop"]');
    const gearBtn = this.shadowRoot.querySelector('[data-role="settings-gear"]');
    const drawerBody = this.shadowRoot.querySelector('[data-role="drawer-body"]');

    if (this._drawerOpen) {
      let liveEditor = drawerBody.querySelector('[data-role="live-editor"]');
      if (!liveEditor) {
        liveEditor = document.createElement(EDITOR_TAG);
        liveEditor.dataset.role = "live-editor";
        liveEditor.addEventListener("config-changed", (ev) => {
          this._handleLiveEditorConfigChanged(ev);
        });
        drawerBody.appendChild(liveEditor);
      }
      liveEditor.dataset.yamlSlotId = this._resolveYamlSlotId() || "";
      liveEditor.dataset.baseSig = this._baseSig || "";
      liveEditor.hass = this._hass;
      liveEditor.setConfig(this._config);
    }

    drawer.dataset.open = String(this._drawerOpen);
    backdrop.dataset.open = String(this._drawerOpen);
    gearBtn.dataset.active = String(this._drawerOpen);
  }

  /* ------------ Card-Owned Persistence (Live Settings Drawer) -------------- */

  _handleLiveEditorConfigChanged(event) {
    event.stopPropagation();
    const updated = event.detail?.config;
    if (!updated || typeof updated !== "object") return;

    const prevAllowHandoffs = Boolean(this._config?.allow_character_handoffs !== false);
    const cardId = this._config?.card_id || updated.card_id || "default";
    const isAdmin = this._hass?.user?.is_admin === true;
    const currentlyLocked = this._isEffectiveAdminLocked();

    if (!isAdmin && currentlyLocked) {
      const nextCfg = { ...deepClone(this._config) };
      for (const k of USER_SCOPED_KEYS) {
        if (Object.prototype.hasOwnProperty.call(updated, k)) {
          nextCfg[k] = updated[k];
        }
      }
      this._config = {
        ...nextCfg,
        admin_lock: true,
        admin_control_only: Boolean(
          this._backendHydrated
            ? this._globalAdminOnly || this._isYamlAdminOnlyEffective()
            : this._config?.admin_control_only
        ),
        type: `custom:${CARD_TAG}`,
        card_id: cardId,
      };
    } else {
      const nextLock = isAdmin
        ? Boolean(updated.admin_lock ?? DEFAULT_CONFIG.admin_lock)
        : currentlyLocked;
      if (isAdmin) {
        writeLocalAdminLock(cardId, nextLock, this._baseSig);
        if (
          Object.prototype.hasOwnProperty.call(updated, "admin_control_only") &&
          Boolean(updated.admin_control_only) !== Boolean(this._globalAdminOnly)
        ) {
          this._globalAdminOnly = Boolean(updated.admin_control_only);
        }
      }
      const allowedPatch = sanitizeOverrideForCaller(updated, isAdmin, nextLock);
      const effectiveAdminOnly = isAdmin
        ? Boolean(this._globalAdminOnly)
        : Boolean(
            this._backendHydrated
              ? this._globalAdminOnly || this._isYamlAdminOnlyEffective()
              : this._config?.admin_control_only
          );
      this._config = {
        ...deepClone(DEFAULT_CONFIG),
        ...deepClone(this._baseConfig),
        ...allowedPatch,
        admin_lock: nextLock,
        admin_control_only: effectiveAdminOnly,
        type: `custom:${CARD_TAG}`,
        card_id: cardId,
      };
    }

    if (prevAllowHandoffs && this._config.allow_character_handoffs === false) {
      const activeChars = getActiveCharacters(this._piano);
      if (activeChars.length > 1) {
        this._queuePianoPatch({
          character: activeChars[0],
          characters: [activeChars[0]],
        });
      }
    }

    this._applyConfigToView();
    this._syncControlsFromStation();
    this._syncAdminLockUi();

    const now = Date.now();
    this._localOverrideUpdatedAt = now;
    writeLocalConfigOverride(cardId, this._config, this._baseSig, now);

    if (this._saveDebounceTimer) {
      clearTimeout(this._saveDebounceTimer);
    }
    this._saveDebounceTimer = setTimeout(() => {
      this._saveDebounceTimer = null;
      this._persistUserConfigOverride();
    }, SAVE_DEBOUNCE_MS);
  }

  async _persistUserConfigOverride() {
    if (!this._hass || typeof this._hass.callWS !== "function") return;
    const cardId = this._config?.card_id || "default";
    const storageKey = getStorageKey(cardId);
    const payload = {
      base_sig: this._baseSig || computeConfigSignature(this._baseConfig || this._config),
      updated_at: this._localOverrideUpdatedAt || Date.now(),
      config: stripGlobalAdminKeys(this._config),
    };
    try {
      await this._hass.callWS({
        type: "frontend/set_user_data",
        key: storageKey,
        value: payload,
      });
    } catch (_) {}
  }

  async _hydrateUserConfigFromHass() {
    if (
      !this.isConnected ||
      this._pickerPreviewMode ||
      this._editPreview ||
      this._isInsideEditDialog() ||
      !this._hass ||
      typeof this._hass.callWS !== "function"
    ) {
      return;
    }

    const userId = this._hass.user?.id || "anon";
    const cardId = this._config?.card_id || "default";
    const hydrateKey = `${userId}|${cardId}|${this._baseSig || ""}`;
    if (
      this._hydratedUserDataKey === hydrateKey ||
      this._hydratingUserDataKey === hydrateKey
    ) {
      return;
    }
    this._hydratingUserDataKey = hydrateKey;

    try {
      const res = await this._hass.callWS({
        type: "frontend/get_user_data",
        key: getStorageKey(cardId),
      });
      this._hydratedUserDataKey = hydrateKey;
      this._hydratingUserDataKey = null;

      if (
        !this.isConnected ||
        this._pickerPreviewMode ||
        this._editPreview ||
        this._isInsideEditDialog() ||
        this._saveDebounceTimer
      ) {
        return;
      }

      const remoteEnv = parseOverrideEnvelope(res?.value, this._baseSig);
      if (
        res &&
        Object.prototype.hasOwnProperty.call(res, "value") &&
        res.value &&
        !remoteEnv
      ) {
        Promise.resolve(
          this._hass.callWS({
            type: "frontend/set_user_data",
            key: getStorageKey(cardId),
            value: null,
          })
        ).catch(() => {});
        return;
      }

      if (remoteEnv && remoteEnv.updated_at >= (this._localOverrideUpdatedAt || 0)) {
        const isAdmin = this._hass?.user?.is_admin === true;
        const effectiveLock =
          isAdmin && typeof remoteEnv.config?.admin_lock === "boolean"
            ? remoteEnv.config.admin_lock
            : this._isEffectiveAdminLocked();
        if (isAdmin && typeof remoteEnv.config?.admin_lock === "boolean") {
          writeLocalAdminLock(cardId, effectiveLock, this._baseSig);
        }
        const sanitizedRemote = sanitizeOverrideForCaller(
          remoteEnv.config,
          isAdmin,
          effectiveLock
        );
        const effectiveAdminOnly = this._backendHydrated
          ? Boolean(this._globalAdminOnly || this._isYamlAdminOnlyEffective())
          : Boolean(this._baseConfig?.admin_control_only);
        this._localOverrideUpdatedAt = remoteEnv.updated_at;
        this._config = {
          ...deepClone(this._baseConfig || DEFAULT_CONFIG),
          ...sanitizedRemote,
          admin_lock: effectiveLock,
          admin_control_only: effectiveAdminOnly,
          type: `custom:${CARD_TAG}`,
          card_id: cardId,
        };
        writeLocalConfigOverride(cardId, this._config, this._baseSig, remoteEnv.updated_at);
        const liveEditor = this.shadowRoot?.querySelector('[data-role="live-editor"]');
        if (liveEditor && typeof liveEditor.setConfig === "function") {
          liveEditor.dataset.yamlSlotId = this._resolveYamlSlotId() || "";
          liveEditor.dataset.baseSig = this._baseSig || "";
          liveEditor.setConfig(this._config);
        }
        this._applyConfigToView();
        this._syncControlsFromStation();
        this._syncAdminLockUi();
      }
    } catch (_) {
      this._hydratingUserDataKey = null;
    }
  }

  /* ---------------------- 4-Trace Recital Horizon Canvas ------------------- */

  _detectDarkSurface(rawColor) {
    if (typeof this._hass?.themes?.darkMode === "boolean") {
      return this._hass.themes.darkMode;
    }
    const c = String(rawColor || "").trim();
    const hexMatch = c.match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/i);
    if (hexMatch) {
      const hex = hexMatch[1];
      const r =
        hex.length === 3 ? parseInt(hex[0] + hex[0], 16) : parseInt(hex.slice(0, 2), 16);
      const g =
        hex.length === 3 ? parseInt(hex[1] + hex[1], 16) : parseInt(hex.slice(2, 4), 16);
      const b =
        hex.length === 3 ? parseInt(hex[2] + hex[2], 16) : parseInt(hex.slice(4, 6), 16);
      return 0.2126 * r + 0.7152 * g + 0.0722 * b < 135;
    }
    const rgbMatch = c.match(/rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/i);
    if (rgbMatch) {
      const r = Number(rgbMatch[1]);
      const g = Number(rgbMatch[2]);
      const b = Number(rgbMatch[3]);
      return 0.2126 * r + 0.7152 * g + 0.0722 * b < 135;
    }
    return false;
  }

  _readThemeColors() {
    if (typeof window === "undefined" || typeof window.getComputedStyle !== "function") {
      return {
        bg: "#f5f5f5",
        muted: "#727272",
        isDark: false,
        layer1: "#0288d1",
        layer2: "#00897b",
        layer3: "#8e24aa",
        layer4: "#ef6c00",
      };
    }
    const cs = window.getComputedStyle(this);
    const cardBg =
      cs.getPropertyValue("--ha-card-background").trim() ||
      cs.getPropertyValue("--card-background-color").trim() ||
      "#ffffff";
    const bg = cs.getPropertyValue("--secondary-background-color").trim() || cardBg || "#f5f5f5";
    const muted = cs.getPropertyValue("--secondary-text-color").trim() || "#727272";
    const isDark = this._detectDarkSurface(bg || cardBg);
    if (this.dataset.dark !== String(isDark)) {
      this.dataset.dark = String(isDark);
    }
    return {
      bg,
      muted,
      isDark,
      layer1: isDark ? "#29b6f6" : "#0288d1",
      layer2: isDark ? "#00e676" : "#00897b",
      layer3: isDark ? "#e040fb" : "#8e24aa",
      layer4: isDark ? "#ffb300" : "#ef6c00",
    };
  }

  _applyConfigToView() {
    if (!this._domBuilt) return;
    if (this._pickerPreviewMode) {
      this._applyPickerPreviewMode();
      return;
    }

    const viewport = this.shadowRoot.querySelector('[data-role="viewport"]');
    this._applyFullscreenHeight(viewport);

    const headerBar = this.shadowRoot.querySelector('[data-role="header-bar"]');
    const titleText = this.shadowRoot.querySelector('[data-role="title-text"]');
    if (titleText) {
      titleText.textContent = this._config.title || CARD_TITLE;
    }
    if (headerBar) {
      headerBar.hidden = !this._config.show_header;
    }

    const visWrap = this.shadowRoot.querySelector('[data-role="visualizer-wrap"]');
    const legendBar = this.shadowRoot.querySelector('[data-role="legend-bar"]');
    if (visWrap) visWrap.hidden = !this._config.show_visualizer;
    if (legendBar) legendBar.hidden = !this._config.show_visualizer;

    const diagStrip = this.shadowRoot.querySelector('[data-role="diag-strip"]');
    if (diagStrip) diagStrip.hidden = !this._config.show_diagnostics;

    this._syncDefaultSpeakerFromConfig();
    this._syncViewModeHaPickers();
    this._syncControlsFromStation();
    this._syncAdminLockUi();

    this._cachedThemeColors = this._readThemeColors();
    if (typeof this._resizeCanvasNow === "function") {
      this._resizeCanvasNow();
    }
  }

  _setupResizeObserver() {
    const visWrap = this.shadowRoot?.querySelector('[data-role="visualizer-wrap"]');
    const canvas = this.shadowRoot?.querySelector('[data-role="canvas"]');
    if (!visWrap || !canvas) return;

    const resize = () => {
      const rect = visWrap.getBoundingClientRect();
      const dpr = Math.min((typeof window !== "undefined" ? window.devicePixelRatio : 1) || 1, 2);
      const width = Math.max(1, Math.floor((rect.width || 300) * dpr));
      const height = Math.max(1, Math.floor((rect.height || 68) * dpr));
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
      }
    };

    this._resizeCanvasNow = resize;
    resize();
    if (typeof ResizeObserver === "function" && !this._resizeObserver) {
      this._resizeObserver = new ResizeObserver(resize);
      this._resizeObserver.observe(visWrap);
    }
  }

  _startAnimationLoop() {
    if (this._rafId !== null || !this.isConnected || this._pickerPreviewMode) return;
    if (typeof document !== "undefined" && document.hidden) return;
    this._lastTimestamp = performance.now();

    const tick = (now) => {
      if (
        !this.isConnected ||
        this._pickerPreviewMode ||
        (typeof document !== "undefined" && document.hidden)
      ) {
        this._rafId = null;
        return;
      }
      const dt = Math.min(0.05, Math.max(0, (now - this._lastTimestamp) / 1000));
      this._lastTimestamp = now;
      this._renderVisualizerFrame(dt);
      this._rafId = window.requestAnimationFrame(tick);
    };

    this._rafId = window.requestAnimationFrame(tick);
  }

  _stopAnimationLoop() {
    if (this._rafId !== null) {
      window.cancelAnimationFrame(this._rafId);
      this._rafId = null;
    }
  }

  _resolveChordSemitonesForKey(keyName) {
    const k = String(keyName || "Db Major").trim();
    switch (k) {
      case "Eb Major":
        return [3, 7, 10, 15, 19, 22];
      case "F Major":
        return [5, 9, 12, 17, 21, 0];
      case "Ab Major":
        return [8, 12, 15, 20, 0, 3];
      case "C Minor":
        return [0, 3, 7, 12, 15, 19];
      case "G Major":
        return [7, 11, 14, 19, 23, 2];
      case "E Minor":
        return [4, 7, 11, 16, 19, 23];
      case "Bb Major":
        return [10, 14, 17, 22, 2, 5];
      case "Db Major":
      default:
        return [1, 5, 8, 13, 17, 20];
    }
  }

  _renderVisualizerFrame(dt) {
    if (!this._config.show_visualizer) return;
    const canvas = this.shadowRoot?.querySelector('[data-role="canvas"]');
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    this._themeSampleTick = ((this._themeSampleTick || 0) + 1) % 90;
    if (!this._cachedThemeColors || this._themeSampleTick === 0) {
      this._cachedThemeColors = this._readThemeColors();
    }

    const nowMs = typeof performance !== "undefined" ? performance.now() : Date.now();
    const hlLayer = nowMs < (this._highlightUntil || 0) ? this._highlightLayer : 0;

    const st = this._piano || DEFAULT_PIANO_STATE;
    const playing = Boolean(st.is_broadcasting || this._previewPlaying);
    const energized = playing || hlLayer > 0;
    const tempoNorm = clampNum(((Number(st.tempo_bpm) || 68) - 44) / 64, 0, 1);
    const resNorm = clampNum((Number(st.sustain_resonance) ?? 55) / 100, 0, 1);
    const voiceNorm = clampNum((Number(st.brightness) ?? 58) / 100, 0, 1);
    const isNight = st.dynamic_mode === "nighttime" || Boolean(st.nighttime_enabled);

    const speed = playing ? 1.25 + 0.75 * tempoNorm : hlLayer > 0 ? 1.1 : 0.38;
    this._wavePhase = (this._wavePhase + dt * speed) % (Math.PI * 240);

    const w = canvas.width || 300;
    const h = canvas.height || 68;
    const dpr = Math.max(1, h / 68);
    const { bg, isDark, layer1, layer2, layer3, layer4 } = this._cachedThemeColors;

    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);

    // Acoustic wave chamber sits above the 2-octave grand piano keyboard silhouette
    const keyTop = Math.floor(h * 0.71);
    const keyH = Math.max(10, h - keyTop);
    const chamberH = Math.max(24, keyTop);
    const maxWaveY = Math.max(chamberH * 0.2, keyTop - 1.5 * dpr);

    const activeChars = getActiveCharacters(st);
    const hasPrelude = activeChars.includes("prelude");
    const hasReverie = activeChars.includes("reverie");
    const steps = 96;
    const ph = this._wavePhase;
    ctx.lineJoin = "round";
    ctx.lineCap = "round";

    const layerAlpha = (idx, activeBase = 0.88, idleBase = 0.68) => {
      if (hlLayer > 0) return hlLayer === idx ? 1.0 : 0.28;
      return energized ? activeBase : idleBase;
    };

    // LAYER 1 (Cyan): 1. Character & Phrasing — Cantabile & Arpeggio Contour
    const yL1 = chamberH * 0.75;
    const l1Points = new Array(steps + 1);
    const l1Cycles = (hasPrelude ? 4.4 : hasReverie ? 2.6 : 3.4) + 1.4 * tempoNorm;
    const l1Amp = chamberH * (0.11 + 0.08 * tempoNorm) * (energized ? 1.0 : 0.78);
    for (let i = 0; i <= steps; i++) {
      const u = i / steps;
      const x = u * w;
      const arp = hasPrelude ? Math.sin(u * 26 + ph * 2.6) * (l1Amp * 0.24) : 0;
      const main =
        Math.sin(u * Math.PI * l1Cycles + ph * 0.95) * l1Amp +
        Math.cos(u * Math.PI * (l1Cycles * 1.5) - ph * 0.58) * (l1Amp * 0.32) +
        arp;
      l1Points[i] = [x, Math.max(chamberH * 0.14, Math.min(maxWaveY, yL1 + main))];
    }
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(0, keyTop);
    for (let i = 0; i <= steps; i++) ctx.lineTo(l1Points[i][0], l1Points[i][1]);
    ctx.lineTo(w, keyTop);
    ctx.closePath();
    const grad1 = ctx.createLinearGradient(0, chamberH * 0.3, 0, keyTop);
    grad1.addColorStop(0, layer1);
    grad1.addColorStop(1, "rgba(0, 0, 0, 0)");
    ctx.fillStyle = grad1;
    ctx.globalAlpha = hlLayer === 1 ? 0.34 : energized ? 0.22 : 0.14;
    ctx.fill();

    ctx.beginPath();
    for (let i = 0; i <= steps; i++) {
      if (i === 0) ctx.moveTo(l1Points[i][0], l1Points[i][1]);
      else ctx.lineTo(l1Points[i][0], l1Points[i][1]);
    }
    ctx.strokeStyle = layer1;
    ctx.globalAlpha = layerAlpha(1, 0.92, 0.72);
    ctx.lineWidth = (hlLayer === 1 ? 2.8 : 2.0) * dpr;
    if (hlLayer === 1) {
      ctx.shadowColor = layer1;
      ctx.shadowBlur = 8 * dpr;
    }
    ctx.stroke();
    ctx.restore();

    // LAYER 4 (Amber): 4. Dynamics & Night Clamp — Phrase Swell vs. Clamped Ceiling
    const yL4 = chamberH * 0.59;
    const l4Amp = chamberH * (isNight ? 0.055 : 0.14) * (energized ? 1.0 : 0.82);
    ctx.save();
    ctx.beginPath();
    ctx.setLineDash([5 * dpr, 3.5 * dpr]);
    for (let i = 0; i <= steps; i++) {
      const u = i / steps;
      const x = u * w;
      let swell =
        Math.sin(u * Math.PI * 2.4 + ph * 0.55) * 0.7 +
        Math.cos(u * Math.PI * 4.2 - ph * 0.38) * 0.3;
      if (isNight) {
        swell = Math.tanh(swell * 1.6) * 0.68;
      }
      const y = Math.max(chamberH * 0.12, Math.min(maxWaveY, yL4 + swell * l4Amp));
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.strokeStyle = layer4;
    ctx.globalAlpha = layerAlpha(4, 0.86, 0.66);
    ctx.lineWidth = (hlLayer === 4 ? 2.7 : 1.8) * dpr;
    if (hlLayer === 4) {
      ctx.shadowColor = layer4;
      ctx.shadowBlur = 8 * dpr;
    }
    ctx.stroke();
    ctx.restore();

    // LAYER 2 (Emerald): 2. Sustain & Resonance — Damper Pedal & Soundboard Bloom
    const yL2 = chamberH * 0.43;
    const l2Amp = chamberH * (0.045 + 0.14 * resNorm) * (energized ? 1.0 : 0.8);
    ctx.save();
    ctx.beginPath();
    for (let i = 0; i <= steps; i++) {
      const u = i / steps;
      const x = u * w;
      const pedalWave =
        Math.sin(u * Math.PI * (3.1 - 0.9 * resNorm) - ph * 0.78) * 0.68 +
        Math.sin(u * Math.PI * 6.4 + ph * 1.12) * (0.32 * resNorm);
      const y = Math.max(chamberH * 0.09, Math.min(maxWaveY, yL2 + pedalWave * l2Amp));
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.strokeStyle = layer2;
    ctx.globalAlpha = layerAlpha(2, 0.9, 0.7);
    ctx.lineWidth = (hlLayer === 2 ? 2.7 : 1.95) * dpr;
    if (hlLayer === 2) {
      ctx.shadowColor = layer2;
      ctx.shadowBlur = 8 * dpr;
    }
    ctx.stroke();
    ctx.restore();

    // LAYER 3 (Violet): 3. Hammer Voicing — Coupled Unison String Overtone Shimmer
    const yL3 = chamberH * 0.25;
    const l3Amp = chamberH * (0.035 + 0.105 * voiceNorm) * (energized ? 1.0 : 0.78);
    ctx.save();
    ctx.beginPath();
    for (let i = 0; i <= steps; i++) {
      const u = i / steps;
      const x = u * w;
      const env = 0.45 + 0.55 * Math.sin(u * Math.PI);
      const harmonic =
        Math.sin(u * Math.PI * (6.0 + 7.0 * voiceNorm) + ph * 1.85) * 0.64 +
        Math.cos(u * Math.PI * (12.0 + 10.0 * voiceNorm) - ph * 2.4) * (0.36 * voiceNorm);
      const y = Math.max(chamberH * 0.06, Math.min(maxWaveY, yL3 + harmonic * env * l3Amp));
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.strokeStyle = layer3;
    ctx.globalAlpha = layerAlpha(3, 0.88, 0.68);
    ctx.lineWidth = (hlLayer === 3 ? 2.6 : 1.85) * dpr;
    if (hlLayer === 3) {
      ctx.shadowColor = layer3;
      ctx.shadowBlur = 8 * dpr;
    }
    ctx.stroke();
    ctx.restore();

    // 2-Octave (14 White Keys + 10 Black Keys) Piano Keyboard Silhouette
    const whiteCount = 14;
    const whiteW = w / whiteCount;
    const whiteSemitones = [0, 2, 4, 5, 7, 9, 11, 12, 14, 16, 17, 19, 21, 23];
    const blackSpecs = [
      { afterWhite: 0, semi: 1 },
      { afterWhite: 1, semi: 3 },
      { afterWhite: 3, semi: 6 },
      { afterWhite: 4, semi: 8 },
      { afterWhite: 5, semi: 10 },
      { afterWhite: 7, semi: 13 },
      { afterWhite: 8, semi: 15 },
      { afterWhite: 10, semi: 18 },
      { afterWhite: 11, semi: 20 },
      { afterWhite: 12, semi: 22 },
    ];
    const chordSemis = this._resolveChordSemitonesForKey(st.current_key);
    const keyAccent = isNight ? layer4 : layer1;

    const getNoteGlow = (semi) => {
      const idx = chordSemis.indexOf(semi);
      if (idx === -1) return 0;
      const pulse = 0.5 + 0.5 * Math.sin(ph * (hasPrelude ? 1.8 : 1.1) - idx * 0.95);
      if (playing || hlLayer === 1) {
        return 0.24 + 0.44 * pulse;
      }
      return 0.1 + 0.12 * pulse;
    };

    ctx.save();
    // Ivory white keys bed
    ctx.fillStyle = isDark ? "rgba(255, 255, 255, 0.12)" : "rgba(255, 255, 255, 0.94)";
    ctx.fillRect(0, keyTop, w, keyH);

    // Chord-tone illumination on white keys
    for (let wk = 0; wk < whiteCount; wk++) {
      const glow = getNoteGlow(whiteSemitones[wk]);
      if (glow > 0.01) {
        ctx.save();
        ctx.fillStyle = keyAccent;
        ctx.globalAlpha = glow;
        ctx.fillRect(wk * whiteW + 0.5 * dpr, keyTop + 0.5 * dpr, whiteW - 1 * dpr, keyH - 0.5 * dpr);
        ctx.restore();
      }
    }

    // Keybed top felt rail & crisp vertical white-key dividers
    ctx.beginPath();
    ctx.moveTo(0, keyTop + 0.5 * dpr);
    ctx.lineTo(w, keyTop + 0.5 * dpr);
    for (let wk = 1; wk < whiteCount; wk++) {
      const x = Math.round(wk * whiteW) + 0.5;
      ctx.moveTo(x, keyTop);
      ctx.lineTo(x, h);
    }
    ctx.strokeStyle = isDark ? "rgba(255, 255, 255, 0.18)" : "rgba(0, 0, 0, 0.15)";
    ctx.lineWidth = Math.max(1, 0.95 * dpr);
    ctx.stroke();

    // Ebony black keys (2-3 grouping × 2 octaves) + active chord-tone illumination
    const blackW = whiteW * 0.56;
    const blackH = Math.floor(keyH * 0.62);
    for (const bk of blackSpecs) {
      const bx = (bk.afterWhite + 1) * whiteW - blackW * 0.5;
      ctx.fillStyle = isDark ? "#0d1015" : "#292f3a";
      ctx.fillRect(bx, keyTop, blackW, blackH);

      const glow = getNoteGlow(bk.semi);
      if (glow > 0.01) {
        ctx.save();
        ctx.fillStyle = keyAccent;
        ctx.globalAlpha = Math.min(0.88, glow * 1.25);
        ctx.fillRect(
          bx + 1 * dpr,
          keyTop + 0.5 * dpr,
          Math.max(1, blackW - 2 * dpr),
          Math.max(1, blackH - 1.5 * dpr)
        );
        ctx.restore();
      }

      ctx.strokeStyle = isDark ? "rgba(255, 255, 255, 0.22)" : "rgba(0, 0, 0, 0.32)";
      ctx.lineWidth = Math.max(1, 0.85 * dpr);
      ctx.strokeRect(bx, keyTop, blackW, blackH);
    }
    ctx.restore();
  }
}

/* -------------------------------------------------------------------------- */
/* Safe Custom Element Registration & Lovelace Card Picker Metadata           */
/* -------------------------------------------------------------------------- */

if (!customElements.get(EDITOR_TAG)) {
  customElements.define(EDITOR_TAG, AetherPianoCardEditor);
}
if (!customElements.get(CARD_TAG)) {
  customElements.define(CARD_TAG, AetherPianoCard);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((card) => card.type === CARD_TAG)) {
  window.customCards.push({
    type: CARD_TAG,
    name: CARD_TITLE,
    description: CARD_DESCRIPTION,
    preview: true,
    documentationURL: "https://github.com/neural-tinker/aether-piano",
  });
}

if (typeof window !== "undefined") {
  window.__forgeHaLoggedCards = window.__forgeHaLoggedCards || new Set();
  if (!window.__forgeHaLoggedCards.has("aether-piano")) {
    window.__forgeHaLoggedCards.add("aether-piano");
    console.info(
      `%c ${"Aether Piano"} %c v1.0.2 `,
      "background:#0ea5e9;color:#082f49;font-weight:700;padding:2px 6px;border-radius:4px 0 0 4px;",
      "background:#1e293b;color:#f8fafc;font-weight:600;padding:2px 6px;border-radius:0 4px 4px 0;"
    );
  }
}
