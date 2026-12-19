"""Procedural solo classical piano composer (Markov harmony, voice leading, and rubato).

Generates expressive 30–60 second solo piano phrases (`nocturne`, `prelude`, `reverie`)
with left-hand broken-chord accompaniments, cantabile right-hand melodies, cadential
resolutions, and damper-pedal intervals using pure Python and `numpy`.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Final

import numpy as np

from .const import (
    CHARACTER_OPTIONS,
    DEFAULT_BRIGHTNESS,
    DEFAULT_CHARACTER,
    DEFAULT_CHARACTER_WEIGHTS,
    DEFAULT_DYNAMIC_MODE,
    DEFAULT_NIGHT_HIGH_SHELF,
    DEFAULT_PHRASE_SECONDS,
    DEFAULT_SUSTAIN_RESONANCE,
    DEFAULT_TEMPO_BPM,
    DYNAMIC_MODE_OPTIONS,
    MAX_BRIGHTNESS,
    MAX_PHRASE_SECONDS,
    MAX_SUSTAIN_RESONANCE,
    MAX_TEMPO_BPM,
    MIN_BRIGHTNESS,
    MIN_PHRASE_SECONDS,
    MIN_SUSTAIN_RESONANCE,
    MIN_TEMPO_BPM,
    PianoCharacter,
)

_DEFAULT_WEIGHTS_TUPLE: Final[tuple[tuple[str, float], ...]] = tuple(
    (k, float(DEFAULT_CHARACTER_WEIGHTS[k])) for k in CHARACTER_OPTIONS
)


def clamp_float(value: float, low: float, high: float) -> float:
    """Clamp a finite numeric value into `[low, high]`."""
    if not math.isfinite(value):
        return low
    return min(high, max(low, float(value)))


def normalize_characters_list(
    raw_characters: object, fallback_character: str = DEFAULT_CHARACTER
) -> tuple[str, ...]:
    """Return a deduplicated non-empty tuple of valid `CHARACTER_OPTIONS`."""
    out: list[str] = []
    if isinstance(raw_characters, str):
        items: list[object] = [raw_characters]
    elif isinstance(raw_characters, (list, tuple)):
        items = list(raw_characters)
    else:
        items = []
    for item in items:
        if isinstance(item, str) and item in CHARACTER_OPTIONS and item not in out:
            out.append(item)
    if not out:
        fb = (
            fallback_character
            if fallback_character in CHARACTER_OPTIONS
            else DEFAULT_CHARACTER
        )
        out.append(fb)
    return tuple(out)


def normalize_character_weights(
    raw_weights: object,
) -> tuple[tuple[str, float], ...]:
    """Normalize per-persona recital share percentages (`0.0` to `100.0`)."""
    src: dict[str, float] = {}
    if isinstance(raw_weights, dict):
        for k, v in raw_weights.items():
            if k in CHARACTER_OPTIONS and v is not None:
                try:
                    src[str(k)] = round(clamp_float(float(v), 0.0, 100.0), 1)
                except (TypeError, ValueError):
                    continue
    elif isinstance(raw_weights, (list, tuple)):
        for pair in raw_weights:
            if (
                isinstance(pair, (list, tuple))
                and len(pair) == 2
                and pair[0] in CHARACTER_OPTIONS
            ):
                try:
                    src[str(pair[0])] = round(clamp_float(float(pair[1]), 0.0, 100.0), 1)
                except (TypeError, ValueError):
                    continue

    return tuple(
        (
            char_key,
            src.get(char_key, float(DEFAULT_CHARACTER_WEIGHTS.get(char_key, 33.0))),
        )
        for char_key in CHARACTER_OPTIONS
    )


@dataclass(frozen=True)
class PianoParams:
    """Immutable synthesis and composition settings for Aether Piano."""

    seed: int = 20261218
    character: str = DEFAULT_CHARACTER
    characters: tuple[str, ...] = ()
    character_weights: tuple[tuple[str, float], ...] = _DEFAULT_WEIGHTS_TUPLE
    tempo_bpm: int = DEFAULT_TEMPO_BPM
    sustain_resonance: float = DEFAULT_SUSTAIN_RESONANCE
    brightness: float = DEFAULT_BRIGHTNESS
    phrase_seconds: float = DEFAULT_PHRASE_SECONDS
    dynamic_mode: str = DEFAULT_DYNAMIC_MODE
    night_high_shelf: bool = DEFAULT_NIGHT_HIGH_SHELF

    def normalized(self) -> PianoParams:
        """Return a bounds-clamped copy of these parameters."""
        char = (
            self.character
            if self.character in CHARACTER_OPTIONS
            else DEFAULT_CHARACTER
        )
        chars_tuple = (
            normalize_characters_list(self.characters, char)
            if self.characters
            else (char,)
        )
        primary_char = chars_tuple[0]
        weights_tuple = normalize_character_weights(self.character_weights)
        dyn = (
            self.dynamic_mode
            if self.dynamic_mode in DYNAMIC_MODE_OPTIONS
            else DEFAULT_DYNAMIC_MODE
        )
        return PianoParams(
            seed=max(1, int(self.seed) & 0x7FFFFFFF),
            character=primary_char,
            characters=chars_tuple,
            character_weights=weights_tuple,
            tempo_bpm=int(
                round(clamp_float(float(self.tempo_bpm), MIN_TEMPO_BPM, MAX_TEMPO_BPM))
            ),
            sustain_resonance=round(
                clamp_float(
                    float(self.sustain_resonance),
                    MIN_SUSTAIN_RESONANCE,
                    MAX_SUSTAIN_RESONANCE,
                ),
                1,
            ),
            brightness=round(
                clamp_float(float(self.brightness), MIN_BRIGHTNESS, MAX_BRIGHTNESS), 1
            ),
            phrase_seconds=round(
                clamp_float(
                    float(self.phrase_seconds), MIN_PHRASE_SECONDS, MAX_PHRASE_SECONDS
                ),
                1,
            ),
            dynamic_mode=dyn,
            night_high_shelf=bool(self.night_high_shelf),
        )

    def weights_dict(self) -> dict[str, float]:
        """Return per-persona share weights as a `dict[str, float]`."""
        return dict(normalize_character_weights(self.character_weights))

    def active_weighted_characters(self) -> tuple[tuple[str, float], ...]:
        """Return `(character, normalized_probability)` pairs for selected personas."""
        norm = self.normalized()
        w_map = dict(norm.character_weights)
        raw_pairs = [(c, max(0.0, float(w_map.get(c, 0.0)))) for c in norm.characters]
        positive = [(c, w) for c, w in raw_pairs if w > 0.0]
        if not positive:
            eq = 1.0 / max(1, len(norm.characters))
            return tuple((c, eq) for c in norm.characters)
        total = sum(w for _, w in positive)
        return tuple((c, w / total) for c, w in positive)

    def to_dict(self) -> dict[str, object]:
        """Serialize parameters to a JSON-friendly dictionary."""
        norm = self.normalized()
        return {
            "seed": norm.seed,
            "character": norm.character,
            "characters": list(norm.characters),
            "character_weights": dict(norm.character_weights),
            "tempo_bpm": norm.tempo_bpm,
            "sustain_resonance": norm.sustain_resonance,
            "brightness": norm.brightness,
            "phrase_seconds": norm.phrase_seconds,
            "dynamic_mode": norm.dynamic_mode,
            "night_high_shelf": norm.night_high_shelf,
        }


@dataclass(frozen=True)
class PianoNoteEvent:
    """Single note strike and damper-release event inside a composed piano phrase."""

    midi: int
    start_sec: float
    hold_sec: float
    velocity: float
    hand: str  # "lh" | "rh"


@dataclass(frozen=True)
class ComposedPhrase:
    """Complete 30–60 second solo classical piano phrase ready for synthesis."""

    phrase_index: int
    key_name: str
    character: str
    tempo_bpm: int
    duration_sec: float
    notes: tuple[PianoNoteEvent, ...]
    handoff_from: str | None = None


@dataclass(frozen=True)
class _KeySignature:
    name: str
    tonic_pc: int  # 0 = C, 1 = Db, ..., 11 = B
    is_minor: bool
    scale_intervals: tuple[int, ...]


CLASSICAL_KEYS: Final[tuple[_KeySignature, ...]] = (
    _KeySignature("Db Major", 1, False, (0, 2, 4, 5, 7, 9, 11)),
    _KeySignature("Eb Major", 3, False, (0, 2, 4, 5, 7, 9, 11)),
    _KeySignature("F Major", 5, False, (0, 2, 4, 5, 7, 9, 11)),
    _KeySignature("Ab Major", 8, False, (0, 2, 4, 5, 7, 9, 11)),
    _KeySignature("C Minor", 0, True, (0, 2, 3, 5, 7, 8, 10)),
    _KeySignature("G Major", 7, False, (0, 2, 4, 5, 7, 9, 11)),
    _KeySignature("E Minor", 4, True, (0, 2, 3, 5, 7, 8, 10)),
    _KeySignature("Bb Major", 10, False, (0, 2, 4, 5, 7, 9, 11)),
)

# Smooth circle-of-fifths / relative-minor modulation adjacency indices into CLASSICAL_KEYS
_KEY_MODULATIONS: Final[dict[int, tuple[int, ...]]] = {
    0: (0, 0, 3, 2),  # Db Major -> Db, Ab, F
    1: (1, 1, 4, 3, 7),  # Eb Major -> Eb, Cm, Ab, Bb
    2: (2, 2, 7, 0, 5),  # F Major -> F, Bb, Db, G
    3: (3, 3, 0, 1, 4),  # Ab Major -> Ab, Db, Eb, Cm
    4: (4, 4, 1, 3, 7),  # C Minor -> Cm, Eb, Ab, Bb
    5: (5, 5, 6, 2),  # G Major -> G, Em, F
    6: (6, 6, 5, 4),  # E Minor -> Em, G, Cm
    7: (7, 7, 1, 2, 4),  # Bb Major -> Bb, Eb, F, Cm
}

# Functional classical harmonic Markov tables over 1-indexed scale degrees (1..7)
_MAJOR_TRANSITIONS: Final[dict[int, tuple[tuple[int, float], ...]]] = {
    1: ((6, 0.30), (4, 0.28), (5, 0.20), (3, 0.12), (2, 0.10)),
    2: ((5, 0.72), (7, 0.14), (4, 0.14)),
    3: ((6, 0.56), (4, 0.34), (2, 0.10)),
    4: ((5, 0.42), (2, 0.28), (1, 0.20), (7, 0.10)),
    5: ((1, 0.64), (6, 0.24), (4, 0.12)),
    6: ((4, 0.42), (2, 0.36), (5, 0.14), (3, 0.08)),
    7: ((1, 0.76), (6, 0.24)),
}

_MINOR_TRANSITIONS: Final[dict[int, tuple[tuple[int, float], ...]]] = {
    1: ((6, 0.30), (4, 0.30), (7, 0.18), (5, 0.14), (3, 0.08)),
    2: ((5, 0.80), (7, 0.20)),
    3: ((6, 0.52), (4, 0.34), (7, 0.14)),
    4: ((5, 0.48), (1, 0.22), (7, 0.16), (2, 0.14)),
    5: ((1, 0.68), (6, 0.24), (4, 0.08)),
    6: ((4, 0.42), (2, 0.30), (5, 0.20), (7, 0.08)),
    7: ((3, 0.62), (1, 0.24), (6, 0.14)),
}


def _degree_pitch_classes(
    key: _KeySignature, degree: int, *, add_seventh: bool = False, raised_leading: bool = False
) -> tuple[int, ...]:
    """Return pitch classes `(root, third, fifth[, seventh])` for 1-indexed `degree`."""
    scale = key.scale_intervals
    idx = (degree - 1) % 7
    root_iv = scale[idx]
    third_iv = scale[(idx + 2) % 7]
    fifth_iv = scale[(idx + 4) % 7]

    # Harmonic minor V / vii° leading-tone raise
    if key.is_minor and raised_leading and degree == 5:
        third_iv = (scale[6] + 1) % 12
    elif key.is_minor and raised_leading and degree == 7:
        root_iv = (scale[6] + 1) % 12

    pcs = [
        (key.tonic_pc + root_iv) % 12,
        (key.tonic_pc + third_iv) % 12,
        (key.tonic_pc + fifth_iv) % 12,
    ]
    if add_seventh:
        sev_iv = scale[(idx + 6) % 7]
        pcs.append((key.tonic_pc + sev_iv) % 12)
    return tuple(pcs)


def _scale_midi_pool(key: _KeySignature, low_midi: int, high_midi: int) -> list[int]:
    """Return sorted diatonic MIDI notes for `key` within `[low_midi, high_midi]`."""
    allowed = {(key.tonic_pc + iv) % 12 for iv in key.scale_intervals}
    return [m for m in range(low_midi, high_midi + 1) if (m % 12) in allowed]


def _nearest_midi_with_pc(pc: int, target_midi: int, low: int, high: int) -> int:
    """Find the MIDI note matching pitch class `pc` closest to `target_midi` inside `[low, high]`."""
    candidates = [m for m in range(low, high + 1) if (m % 12) == (pc % 12)]
    if not candidates:
        return int(min(high, max(low, target_midi)))
    return min(candidates, key=lambda m: abs(m - target_midi))


class ClassicalPianoComposer:
    """Stateful procedural composer producing evolving solo classical piano phrases."""

    def __init__(self, seed: int = 20261218) -> None:
        self._base_seed = max(1, int(seed) & 0x7FFFFFFF)
        self._rng = np.random.default_rng(self._base_seed)
        self._phrase_index: int = 0
        self._key_idx: int = int(self._rng.integers(0, len(CLASSICAL_KEYS)))
        self._last_melody_midi: int = 68
        self._active_character: str = DEFAULT_CHARACTER
        self._handoffs_completed: int = 0
        self._persona_deficits: dict[str, float] = {
            c: 0.0 for c in CHARACTER_OPTIONS
        }

    @property
    def current_key_name(self) -> str:
        """Return the active classical key name (e.g. 'Db Major')."""
        return CLASSICAL_KEYS[self._key_idx].name

    @property
    def active_character(self) -> str:
        """Return the persona active on the most recently composed phrase."""
        return self._active_character

    @property
    def handoffs_completed(self) -> int:
        """Return total cadential persona hand-offs completed in this session."""
        return self._handoffs_completed

    @property
    def phrase_index(self) -> int:
        """Return total phrases composed so far in this session."""
        return self._phrase_index

    def reset_seed(self, seed: int) -> None:
        """Re-seed the composer and pick a fresh starting key."""
        self._base_seed = max(1, int(seed) & 0x7FFFFFFF)
        self._rng = np.random.default_rng(self._base_seed)
        self._phrase_index = 0
        self._key_idx = int(self._rng.integers(0, len(CLASSICAL_KEYS)))
        self._last_melody_midi = 68
        self._handoffs_completed = 0
        self._persona_deficits = {c: 0.0 for c in CHARACTER_OPTIONS}

    def _select_phrase_character(self, norm: PianoParams) -> tuple[str, str | None]:
        """Choose the active solo persona for the next phrase using smooth weighted-deficit hand-offs."""
        weighted = norm.active_weighted_characters()
        prev_char = self._active_character if self._phrase_index > 0 else None

        if len(weighted) <= 1:
            chosen = weighted[0][0] if weighted else norm.character
            self._persona_deficits = {c: 0.0 for c in CHARACTER_OPTIONS}
            self._active_character = chosen
            handoff_from = (
                prev_char if (prev_char is not None and prev_char != chosen) else None
            )
            if handoff_from is not None:
                self._handoffs_completed += 1
            return chosen, handoff_from

        active_keys = {c for c, _ in weighted}
        for k in list(self._persona_deficits.keys()):
            if k not in active_keys:
                self._persona_deficits[k] = 0.0

        for char_key, prob in weighted:
            self._persona_deficits[char_key] = (
                self._persona_deficits.get(char_key, 0.0) + prob
            )

        if self._phrase_index == 0:
            # Opening phrase leads with the highest-share persona (tie-broken deterministically)
            chosen = max(
                weighted,
                key=lambda item: (item[1], float(self._rng.uniform(0.0, 0.04))),
            )[0]
        else:
            # Smooth weighted-deficit scheduler with subtle musical jitter prevents long starvation
            chosen = max(
                weighted,
                key=lambda item: (
                    self._persona_deficits.get(item[0], 0.0)
                    + float(self._rng.uniform(-0.04, 0.04))
                ),
            )[0]

        self._persona_deficits[chosen] -= 1.0
        self._active_character = chosen
        handoff_from = (
            prev_char if (prev_char is not None and prev_char != chosen) else None
        )
        if handoff_from is not None:
            self._handoffs_completed += 1
        return chosen, handoff_from

    def _choose_next_degree(self, key: _KeySignature, current_degree: int) -> int:
        table = _MINOR_TRANSITIONS if key.is_minor else _MAJOR_TRANSITIONS
        choices = table.get(current_degree, table[1])
        degrees = [item[0] for item in choices]
        probs = np.array([item[1] for item in choices], dtype=np.float64)
        probs /= probs.sum()
        return int(self._rng.choice(degrees, p=probs))

    def _build_chord_sequence(self, key: _KeySignature, num_bars: int) -> list[int]:
        """Generate a phrase-length functional harmonic progression ending in a clear cadence."""
        degrees: list[int] = [1]
        cur = 1
        for bar_idx in range(1, num_bars):
            remaining = num_bars - bar_idx
            if remaining == 3:
                # Predominant preparation (IV or ii)
                cur = int(self._rng.choice([4, 2], p=[0.55, 0.45]))
            elif remaining == 2:
                # Dominant tension (V)
                cur = 5
            elif remaining == 1:
                # Authentic tonic resolution (I / i)
                cur = 1
            elif bar_idx == (num_bars // 2) and num_bars >= 8:
                # Half-cadence breath in the middle of the phrase
                cur = 5
            else:
                cur = self._choose_next_degree(key, cur)
            degrees.append(cur)
        return degrees

    def compose_phrase(self, params: PianoParams) -> ComposedPhrase:
        """Compose a complete 30–60 second solo piano phrase with pedal sustain and rubato."""
        norm = params.normalized()
        character, handoff_from = self._select_phrase_character(norm)

        if self._phrase_index > 0:
            adj = _KEY_MODULATIONS.get(self._key_idx, (self._key_idx,))
            if handoff_from is not None and len(adj) > 1:
                # Cadential pivot modulation: prefer a fresh neighboring circle-of-fifths key on persona hand-off
                pivot_candidates = tuple(idx for idx in adj if idx != self._key_idx) or adj
                self._key_idx = int(self._rng.choice(pivot_candidates))
            else:
                self._key_idx = int(self._rng.choice(adj))
        key = CLASSICAL_KEYS[self._key_idx]
        self._phrase_index += 1

        # Expressive time signature: Nocturne in flowing 6/8 (3 beats/bar),
        # Prelude & Reverie in 4/4 (4 quarter beats/bar).
        beats_per_bar = 3.0 if character == PianoCharacter.NOCTURNE.value else 4.0
        sec_per_beat = 60.0 / float(norm.tempo_bpm)
        bar_sec = beats_per_bar * sec_per_beat

        # Leave ~0.45 s natural decay breath at phrase tail for seamless crossfading
        usable_sec = max(28.0, norm.phrase_seconds - 0.45)
        num_bars = max(6, int(round(usable_sec / bar_sec)))
        degrees = self._build_chord_sequence(key, num_bars)

        melody_pool = _scale_midi_pool(key, 60, 85)
        sustain_norm = norm.sustain_resonance / 100.0
        pedal_overlap = 0.04 + 0.14 * sustain_norm

        events: list[PianoNoteEvent] = []
        # Slightly deeper cadential breath (90 ms) when handing off between personas
        cursor_sec = 0.09 if handoff_from is not None else 0.06

        # Smooth voice-leading bridge from the previous phrase's final tonic note
        opening_chord_pc = (
            (key.tonic_pc + key.scale_intervals[0]) % 12
            if handoff_from is not None
            else (key.tonic_pc + key.scale_intervals[2]) % 12
        )
        mel_midi = _nearest_midi_with_pc(
            opening_chord_pc,
            self._last_melody_midi,
            62,
            78,
        )

        for bar_idx, degree in enumerate(degrees):
            phrase_prog = bar_idx / max(1, num_bars - 1)
            # Phrase dynamic arch: soft opening -> lyrical swell around 62% -> gentle cadence
            arch = math.sin(math.pi * min(1.0, phrase_prog ** 0.88))
            is_final_bar = bar_idx == (num_bars - 1)
            is_penultimate = bar_idx == (num_bars - 2)

            # Subtle classical rubato: breathe slightly slower into the final cadence
            rubato_scale = 1.0
            if is_final_bar:
                rubato_scale = 1.14
            elif is_penultimate:
                rubato_scale = 1.06
            else:
                rubato_scale = 1.0 + 0.03 * math.sin(2.0 * math.pi * phrase_prog)

            local_beat_sec = sec_per_beat * rubato_scale
            local_bar_sec = beats_per_bar * local_beat_sec
            pedal_end_sec = cursor_sec + local_bar_sec + (0.28 if is_final_bar else pedal_overlap)

            use_seventh = degree in (2, 5) or (
                character == PianoCharacter.REVERIE.value and degree in (1, 4, 6)
            )
            chord_pcs = _degree_pitch_classes(
                key,
                degree,
                add_seventh=use_seventh,
                raised_leading=(degree in (5, 7)),
            )

            # --- 1. Left-Hand Accompaniment (held until harmonic pedal change) ---
            bass_midi = _nearest_midi_with_pc(chord_pcs[0], 43, 36, 51)
            fifth_midi = _nearest_midi_with_pc(chord_pcs[2], bass_midi + 7, bass_midi + 5, 58)
            tenth_midi = _nearest_midi_with_pc(chord_pcs[1], bass_midi + 15, bass_midi + 12, 63)
            upper_acc_midi = _nearest_midi_with_pc(
                chord_pcs[-1], tenth_midi + 4, tenth_midi + 2, 66
            )

            lh_base_vel = 0.31 + 0.16 * arch
            if is_final_bar:
                lh_base_vel *= 0.84

            if character == PianoCharacter.NOCTURNE.value:
                # 6/8 Nocturne broken-chord accompaniment (6 eighth subdivisions across 3 beats)
                sub_sec = local_bar_sec / 6.0
                lh_pattern = (
                    (0, bass_midi, 1.06),
                    (1, fifth_midi, 0.76),
                    (2, tenth_midi, 0.84),
                    (3, upper_acc_midi, 0.78),
                    (4, tenth_midi, 0.74),
                    (5, fifth_midi, 0.70),
                )
                if is_final_bar:
                    lh_pattern = (
                        (0, bass_midi, 1.04),
                        (1, fifth_midi, 0.76),
                        (2, tenth_midi, 0.82),
                    )
                for step_idx, note_m, vel_mul in lh_pattern:
                    jitter = float(self._rng.uniform(-0.006, 0.007)) if step_idx > 0 else 0.0
                    t_on = max(0.0, cursor_sec + step_idx * sub_sec + jitter)
                    hold = max(0.22, pedal_end_sec - t_on)
                    vel = clamp_float(
                        lh_base_vel * vel_mul + float(self._rng.uniform(-0.025, 0.025)),
                        0.16,
                        0.68,
                    )
                    events.append(PianoNoteEvent(note_m, t_on, hold, vel, "lh"))

            elif character == PianoCharacter.PRELUDE.value:
                # Flowing 8-note undulating arpeggio across 4 beats
                sub_sec = local_bar_sec / 8.0
                octave_root = min(64, bass_midi + 12)
                arp_notes = (
                    bass_midi,
                    fifth_midi,
                    octave_root,
                    tenth_midi,
                    upper_acc_midi,
                    tenth_midi,
                    octave_root,
                    fifth_midi,
                )
                steps_to_play = 5 if is_final_bar else 8
                for step_idx in range(steps_to_play):
                    note_m = arp_notes[step_idx]
                    vel_shape = 1.05 if step_idx in (0, 4) else 0.78
                    t_on = max(
                        0.0,
                        cursor_sec
                        + step_idx * sub_sec
                        + float(self._rng.uniform(-0.004, 0.005)),
                    )
                    hold = max(0.20, pedal_end_sec - t_on)
                    vel = clamp_float(
                        (0.33 + 0.17 * arch) * vel_shape
                        + float(self._rng.uniform(-0.02, 0.02)),
                        0.18,
                        0.72,
                    )
                    events.append(PianoNoteEvent(note_m, t_on, hold, vel, "lh"))

            else:
                # Reverie: Spacious open-fifth & warm tenth voicings with breathing space
                events.append(
                    PianoNoteEvent(
                        bass_midi,
                        cursor_sec,
                        max(0.4, pedal_end_sec - cursor_sec),
                        clamp_float(lh_base_vel * 0.96, 0.16, 0.58),
                        "lh",
                    )
                )
                events.append(
                    PianoNoteEvent(
                        fifth_midi,
                        cursor_sec + 0.022,
                        max(0.4, pedal_end_sec - cursor_sec - 0.022),
                        clamp_float(lh_base_vel * 0.80, 0.15, 0.52),
                        "lh",
                    )
                )
                if not is_final_bar:
                    mid_t = cursor_sec + 2.0 * local_beat_sec
                    events.append(
                        PianoNoteEvent(
                            tenth_midi,
                            mid_t,
                            max(0.3, pedal_end_sec - mid_t),
                            clamp_float(lh_base_vel * 0.82, 0.15, 0.54),
                            "lh",
                        )
                    )
                    if len(chord_pcs) >= 4:
                        events.append(
                            PianoNoteEvent(
                                upper_acc_midi,
                                mid_t + 0.028,
                                max(0.3, pedal_end_sec - mid_t - 0.028),
                                clamp_float(lh_base_vel * 0.74, 0.14, 0.50),
                                "lh",
                            )
                        )

            # --- 2. Right-Hand Expressive Cantabile Melody ---
            target_register = int(round(67 + 9.0 * arch))
            if is_final_bar:
                # Resolve gracefully onto tonic or third in comfortable middle-upper register
                cadence_pc = chord_pcs[0] if self._rng.random() < 0.72 else chord_pcs[1]
                mel_midi = _nearest_midi_with_pc(cadence_pc, 66, 60, 75)
                t_mel = cursor_sec + 0.012
                rh_vel = clamp_float(0.46 + 0.10 * arch, 0.28, 0.74)
                events.append(
                    PianoNoteEvent(
                        mel_midi,
                        t_mel,
                        max(0.65, pedal_end_sec - t_mel + 0.18),
                        rh_vel,
                        "rh",
                    )
                )
                # Gentle consonant sixth beneath final tonic resolution
                sixth_below = _nearest_midi_with_pc(
                    chord_pcs[1] if cadence_pc == chord_pcs[0] else chord_pcs[0],
                    mel_midi - 8,
                    55,
                    mel_midi - 3,
                )
                events.append(
                    PianoNoteEvent(
                        sixth_below,
                        t_mel + 0.026,
                        max(0.60, pedal_end_sec - t_mel + 0.12),
                        clamp_float(rh_vel * 0.76, 0.20, 0.58),
                        "rh",
                    )
                )
            else:
                # Build 2 to 4 lyrical melody notes in this bar
                if character == PianoCharacter.REVERIE.value:
                    beat_offsets = (
                        [(0.0, 2.5), (2.5, 1.5)]
                        if self._rng.random() < 0.65
                        else [(0.0, 4.0)]
                    )
                elif character == PianoCharacter.PRELUDE.value:
                    beat_offsets = (
                        [(0.0, 2.0), (2.0, 2.0)]
                        if self._rng.random() < 0.58
                        else [(0.0, 1.5), (1.5, 1.5), (3.0, 1.0)]
                    )
                else:
                    # Nocturne lyrical rhythms in 3-beat bar
                    rhythm_pick = float(self._rng.random())
                    if rhythm_pick < 0.36:
                        beat_offsets = [(0.0, 1.5), (1.5, 1.0), (2.5, 0.5)]
                    elif rhythm_pick < 0.72:
                        beat_offsets = [(0.0, 2.0), (2.0, 0.5), (2.5, 0.5)]
                    else:
                        beat_offsets = [(0.0, 1.0), (1.0, 1.0), (2.0, 1.0)]

                for note_idx, (b_start, b_dur) in enumerate(beat_offsets):
                    if note_idx == 0:
                        # Strong beat anchors on a chord tone steered smoothly toward target_register
                        steered = int(round(0.68 * mel_midi + 0.32 * target_register))
                        chosen_pc = int(self._rng.choice(chord_pcs[:3]))
                        mel_midi = _nearest_midi_with_pc(chosen_pc, steered, 61, 84)
                    else:
                        # Stepwise diatonic passing/neighbor motion or small expressive third leap
                        if mel_midi in melody_pool:
                            pool_idx = melody_pool.index(mel_midi)
                        else:
                            pool_idx = min(
                                range(len(melody_pool)),
                                key=lambda i: abs(melody_pool[i] - mel_midi),
                            )
                        step = int(
                            self._rng.choice(
                                [-2, -1, 1, 2],
                                p=[0.14, 0.38, 0.36, 0.12],
                            )
                        )
                        next_idx = max(0, min(len(melody_pool) - 1, pool_idx + step))
                        mel_midi = melody_pool[next_idx]

                    # Expressive right-hand cantabile voicing (~10-20 ms micro-rubato)
                    micro_lead = float(self._rng.uniform(0.006, 0.020))
                    t_mel = cursor_sec + b_start * local_beat_sec + micro_lead
                    legato_hold = max(
                        0.24,
                        min(
                            pedal_end_sec - t_mel,
                            b_dur * local_beat_sec * (1.08 + 0.25 * sustain_norm),
                        ),
                    )
                    rh_vel = clamp_float(
                        0.48
                        + 0.32 * arch
                        + (0.05 if note_idx == 0 else -0.04)
                        + float(self._rng.uniform(-0.035, 0.035)),
                        0.28,
                        0.92,
                    )
                    events.append(
                        PianoNoteEvent(mel_midi, t_mel, legato_hold, rh_vel, "rh")
                    )

                    # Occasional warm harmonic sixth/third dyad at phrase peak
                    if (
                        note_idx == 0
                        and arch > 0.62
                        and self._rng.random() < 0.34
                        and mel_midi >= 68
                    ):
                        dyad_pc = chord_pcs[0] if (mel_midi % 12) != chord_pcs[0] else chord_pcs[2]
                        dyad_midi = _nearest_midi_with_pc(
                            dyad_pc, mel_midi - 8, 58, mel_midi - 3
                        )
                        events.append(
                            PianoNoteEvent(
                                dyad_midi,
                                t_mel + 0.018,
                                legato_hold * 0.95,
                                clamp_float(rh_vel * 0.72, 0.22, 0.66),
                                "rh",
                            )
                        )

            cursor_sec += local_bar_sec

        self._last_melody_midi = mel_midi
        total_duration = max(norm.phrase_seconds, cursor_sec + 0.40)
        events.sort(key=lambda ev: ev.start_sec)

        return ComposedPhrase(
            phrase_index=self._phrase_index,
            key_name=key.name,
            character=character,
            tempo_bpm=norm.tempo_bpm,
            duration_sec=round(total_duration, 3),
            notes=tuple(events),
            handoff_from=handoff_from,
        )
