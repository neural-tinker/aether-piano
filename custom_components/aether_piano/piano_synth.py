"""Pure-NumPy coupled-string modal piano synthesizer and Daytime/Nighttime mastering bus.

Synthesizes solo classical piano phrases at 24 kHz 16-bit mono PCM using:
- Stiffness-inharmonic partials (`f_k = k * f_0 * sqrt(1 + B * k^2)`)
- Trichord/bichord unison string detuning for natural two-stage piano sustain
- Velocity-dependent felt-hammer spectral tilt and damped keybed strike excitation
- Deterministic multi-tap salon soundboard & room resonance (FFT overlap-add)
- Live-toggleable Daytime natural dynamics vs. Nighttime peak clamping + high-shelf roll-off
- Zero white/pink/brown noise generators and zero non-native binaries
"""

from __future__ import annotations

from collections import OrderedDict
import math
import struct

import numpy as np

from .composer import ClassicalPianoComposer, ComposedPhrase, PianoParams, clamp_float
from .const import (
    BITS_PER_SAMPLE,
    CHANNELS,
    DynamicMode,
    SAMPLE_RATE,
)

MAX_CACHED_KEYS = 32
KEY_BASIS_SECONDS = 4.5
KEY_BASIS_SAMPLES = int(round(KEY_BASIS_SECONDS * SAMPLE_RATE))
DAMPER_RELEASE_SAMPLES = int(round(0.068 * SAMPLE_RATE))  # 68 ms felt damper release


def midi_to_hz(midi_note: int) -> float:
    """Convert MIDI note number (`21..108`) to fundamental frequency in Hz (`A4 = 440 Hz`)."""
    return 440.0 * (2.0 ** ((float(midi_note) - 69.0) / 12.0))


def _string_inharmonicity_b(midi_note: int) -> float:
    """Return physical piano string stiffness coefficient `B` across the 88-key register."""
    # Wound copper bass strings have low B (~0.00009), stiff short treble wires rise (~0.0014)
    norm = clamp_float((float(midi_note) - 21.0) / 87.0, 0.0, 1.0)
    return 0.000085 * math.exp(2.85 * (norm**1.55))


def soft_clip_safety(samples: np.ndarray, ceiling: float = 0.93) -> np.ndarray:
    """Apply transparent soft-knee `tanh` speaker protection without crushing daytime dynamics."""
    if samples.size == 0:
        return samples.astype(np.float32, copy=False)
    c = max(0.25, float(ceiling))
    knee = 0.72 * c
    x = samples.astype(np.float32, copy=False)
    abs_x = np.abs(x)
    over = abs_x > knee
    if not np.any(over):
        return x
    out = x.copy()
    span = max(1e-4, c - knee)
    excess = (abs_x[over] - knee) / span
    shaped = knee + span * np.tanh(excess)
    out[over] = np.sign(x[over]) * shaped
    return out


def float_to_pcm16_bytes(samples: np.ndarray) -> bytes:
    """Convert float32 waveform in `[-1.0, 1.0]` to little-endian 16-bit PCM bytes."""
    if samples.size == 0:
        return b""
    clipped = np.clip(samples, -1.0, 1.0)
    pcm16 = np.rint(clipped * 32767.0).astype("<i2")
    return pcm16.tobytes()


def build_finite_wav_bytes(
    samples: np.ndarray,
    *,
    sample_rate: int = SAMPLE_RATE,
    channels: int = CHANNELS,
    bits_per_sample: int = BITS_PER_SAMPLE,
) -> bytes:
    """Wrap float32 audio samples into a finite standard RIFF/WAVE PCM byte buffer."""
    pcm_bytes = float_to_pcm16_bytes(samples)
    data_len = len(pcm_bytes)
    byte_rate = sample_rate * channels * (bits_per_sample // 8)
    block_align = channels * (bits_per_sample // 8)
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_len,
        b"WAVE",
        b"fmt ",
        16,
        1,
        channels,
        sample_rate,
        byte_rate,
        block_align,
        bits_per_sample,
        b"data",
        data_len,
    )
    return header + pcm_bytes


def _synthesize_key_modal_banks(
    midi_note: int, sample_rate: int = SAMPLE_RATE
) -> tuple[np.ndarray, np.ndarray]:
    """Precompute `(warm_body_bank, bright_upper_bank)` for one piano key using pure NumPy.

    Separating lower body partials (`k=1..4`) from upper brilliance partials (`k=5..12` +
    pitched felt-hammer bridge impulse) lets every note event blend velocity-dependent
    spectral tilt dynamically in O(N) vector addition without per-note trig loops.
    """
    f0 = midi_to_hz(midi_note)
    nyquist_guard = 0.465 * float(sample_rate)
    b_coeff = _string_inharmonicity_b(midi_note)

    t = np.arange(KEY_BASIS_SAMPLES, dtype=np.float32) / float(sample_rate)

    # Register-dependent fundamental sustain time (longer in singing bass/tenor, crisp in high treble)
    reg = clamp_float((float(midi_note) - 24.0) / 76.0, 0.0, 1.0)
    tau_base = 3.25 * ((1.0 - 0.72 * reg) ** 1.35) + 0.42

    warm_bank = np.zeros(KEY_BASIS_SAMPLES, dtype=np.float32)
    bright_bank = np.zeros(KEY_BASIS_SAMPLES, dtype=np.float32)

    max_partials = 12 if f0 < 900.0 else 7
    two_pi = np.float32(2.0 * math.pi)

    for k in range(1, max_partials + 1):
        fk = f0 * float(k) * math.sqrt(1.0 + b_coeff * float(k * k))
        if fk >= nyquist_guard:
            break

        # Partial amplitude roll-off (`1 / k^1.32`) with slight singing 2nd/3rd partial warmth
        amp_k = 1.0 / (float(k) ** 1.32)
        if k == 2:
            amp_k *= 0.88
        elif k == 3:
            amp_k *= 0.62

        # Higher partials decay faster due to soundboard radiation and internal wire damping
        tau_prompt = max(0.06, (tau_base * 0.34) / (1.0 + 0.36 * float(k - 1) ** 1.25))
        tau_after = max(0.14, (tau_base * 1.25) / (1.0 + 0.24 * float(k - 1) ** 1.18))

        # Two-stage piano decay ("prompt sound" + coupled "aftersound")
        env = np.float32(0.58) * np.exp(-t / np.float32(tau_prompt)) + np.float32(
            0.42
        ) * np.exp(-t / np.float32(tau_after))

        # Unison string detuning (bichord/trichord beating in mid & treble registers)
        cents_detune = (0.32 + 0.45 * reg) if midi_note >= 38 else 0.14
        detune_ratio = 2.0 ** (cents_detune / 1200.0)
        w_center = two_pi * np.float32(fk)
        phase_offset = np.float32((k * 0.6180339) % (2.0 * math.pi))

        if midi_note >= 48 and k <= 6:
            # Trichord coupled unison strings
            wave = (
                np.float32(0.42) * np.sin(w_center * t + phase_offset)
                + np.float32(0.30)
                * np.sin((w_center * np.float32(detune_ratio)) * t + phase_offset * np.float32(1.3))
                + np.float32(0.28)
                * np.sin((w_center / np.float32(detune_ratio)) * t + phase_offset * np.float32(0.7))
            )
        else:
            wave = np.float32(0.56) * np.sin(w_center * t + phase_offset) + np.float32(
                0.44
            ) * np.sin((w_center * np.float32(detune_ratio)) * t)

        partial_sig = np.float32(amp_k) * env * wave
        if k <= 3:
            warm_bank += partial_sig
        elif k == 4:
            warm_bank += np.float32(0.55) * partial_sig
            bright_bank += np.float32(0.45) * partial_sig
        else:
            bright_bank += partial_sig

    # Felt-hammer attack envelope (2.5–6 ms soft rise so piano attacks are percussive yet never click)
    attack_sec = clamp_float(0.0055 - 0.0032 * reg, 0.0018, 0.0065)
    attack_n = max(8, int(round(attack_sec * sample_rate)))
    attack_curve = (
        0.5 - 0.5 * np.cos(np.linspace(0.0, math.pi, attack_n, dtype=np.float32))
    ).astype(np.float32)
    warm_bank[:attack_n] *= attack_curve
    bright_bank[:attack_n] *= attack_curve

    # Deterministic woody bridge/hammer thump impulse (<16 ms damped low-mid modal cosine burst — zero noise)
    thump_n = min(KEY_BASIS_SAMPLES, int(round(0.016 * sample_rate)))
    t_thump = np.arange(thump_n, dtype=np.float32) / float(sample_rate)
    thump_freq = clamp_float(115.0 + 0.35 * f0, 110.0, 520.0)
    thump_env = np.sin(math.pi * np.linspace(0.0, 1.0, thump_n, dtype=np.float32)) * np.exp(
        -t_thump / np.float32(0.0045)
    )
    thump = (
        np.float32(0.085)
        * thump_env
        * (
            np.sin(two_pi * np.float32(thump_freq) * t_thump)
            + np.float32(0.45) * np.sin(two_pi * np.float32(thump_freq * 1.73) * t_thump)
        )
    )
    bright_bank[:thump_n] += thump

    # Normalize combined peak of key basis for predictable polyphonic headroom
    peak = float(np.max(np.abs(warm_bank + bright_bank)))
    if peak > 1e-6:
        inv = np.float32(0.30 / peak)
        warm_bank *= inv
        bright_bank *= inv

    return warm_bank, bright_bank


def _build_salon_impulse_response(
    resonance_pct: float, sample_rate: int = SAMPLE_RATE
) -> np.ndarray:
    """Build a deterministic wooden soundboard + intimate recital-room impulse response (zero noise)."""
    res = clamp_float(resonance_pct / 100.0, 0.0, 1.0)
    ir_seconds = 0.55 + 1.05 * res
    ir_len = max(512, int(round(ir_seconds * sample_rate)))
    ir = np.zeros(ir_len, dtype=np.float32)
    ir[0] = 1.0

    if res <= 0.01:
        return ir

    # Early wooden soundboard & salon wall reflections at mutually prime delays
    early_taps_ms = (
        (11.3, 0.14),
        (17.9, -0.11),
        (26.7, 0.10),
        (37.1, 0.085),
        (51.4, -0.072),
        (68.9, 0.062),
        (89.3, -0.052),
    )
    wet_scale = 0.14 + 0.34 * res
    for delay_ms, gain in early_taps_ms:
        idx = int(round((delay_ms / 1000.0) * sample_rate))
        if 0 < idx < ir_len:
            ir[idx] += np.float32(gain * wet_scale)

    # Dense deterministic golden-ratio late reflection tap series (exponentially damped + warm low-pass)
    rt60 = 0.45 + 1.15 * res
    decay_tau = rt60 / 6.91
    tap_cursor = int(round(0.055 * sample_rate))
    step_base = max(17, int(round(0.0029 * sample_rate)))
    sign = 1.0
    hop_idx = 1
    while tap_cursor < ir_len:
        t_sec = tap_cursor / float(sample_rate)
        amp = wet_scale * 0.048 * math.exp(-t_sec / decay_tau) * sign
        ir[tap_cursor] += np.float32(amp)
        # Golden-ratio jittered spacing prevents metallic flutter echoes without random noise
        frac = ((hop_idx * 0.61803398875) % 1.0) + 0.55
        tap_cursor += max(7, int(round(step_base * frac)))
        sign = -sign if (hop_idx % 3 != 0) else sign
        hop_idx += 1

    # Smooth 5-point moving low-pass on wet tail (`ir[1:]`) for warm wooden absorption
    if ir_len > 16:
        tail = ir[1:].copy()
        kernel = np.array([0.12, 0.22, 0.32, 0.22, 0.12], dtype=np.float32)
        ir[1:] = np.convolve(tail, kernel, mode="same").astype(np.float32)

    return ir


def _fft_convolve_same_length(signal: np.ndarray, ir: np.ndarray) -> np.ndarray:
    """Fast FFT convolution preserving `signal.size` length."""
    if signal.size == 0 or ir.size <= 1:
        return signal.astype(np.float32, copy=False)
    n_out = signal.size
    fft_n = 1 << int(math.ceil(math.log2(n_out + ir.size - 1)))
    sig_f = np.fft.rfft(signal, n=fft_n)
    ir_f = np.fft.rfft(ir, n=fft_n)
    conv = np.fft.irfft(sig_f * ir_f, n=fft_n)[:n_out]
    return conv.astype(np.float32, copy=False)


class DynamicMasteringBus:
    """Stateful Daytime vs. Nighttime dynamic mastering bus applied smoothly across stream chunks.

    - `daytime`: Preserves natural classical dynamic swells and phrase contrast, applying only
      transparent safety soft-clipping (`ceiling = 0.93`) to protect speakers.
    - `nighttime`: Engages smooth envelope bus compression/peak clamping so sudden loud melody
      accents stay gently bounded for overnight listening, plus an optional slow high-shelf
      warmth roll-off above ~2.3 kHz.
    """

    def __init__(self, sample_rate: int = SAMPLE_RATE) -> None:
        self._sr = float(sample_rate)
        self._env_sq: float = 0.012
        self._lp_state: float = 0.0

    def reset(self) -> None:
        """Reset continuous filter and envelope states."""
        self._env_sq = 0.012
        self._lp_state = 0.0

    def process(
        self,
        samples: np.ndarray,
        *,
        dynamic_mode: str,
        night_high_shelf: bool = True,
    ) -> np.ndarray:
        """Process a chunk of mono float32 piano samples without boundary clicks."""
        if samples.size == 0:
            return samples.astype(np.float32, copy=False)

        x = samples.astype(np.float32, copy=True)

        if dynamic_mode != DynamicMode.NIGHTTIME.value:
            # Daytime mode: keep natural dynamic contrast intact; keep LP tracker warm for clickless toggling
            self._lp_state = float(x[-1])
            return soft_clip_safety(x, ceiling=0.93)

        # 1. Optional Nighttime slow high-shelf warmth roll-off (~ -4.8 dB above ~2.3 kHz)
        if night_high_shelf:
            cutoff_hz = 2300.0
            rc = 1.0 / (2.0 * math.pi * cutoff_hz)
            dt = 1.0 / self._sr
            alpha = float(dt / (rc + dt))
            # Block-vectorized 1-pole low-pass extraction (`y[n] = (1-a)*y[n-1] + a*x[n]`)
            # Split into 256-sample blocks using analytical powers so numpy runs in C speed!
            block_sz = 256
            b_decay = (1.0 - alpha) ** np.arange(1, block_sz + 1, dtype=np.float64)
            powers_rev = (1.0 - alpha) ** np.arange(block_sz - 1, -1, -1, dtype=np.float64)
            # Toeplitz impulse row for exact 1-pole IIR within 256-sample blocks
            idx_mat = np.subtract.outer(
                np.arange(block_sz), np.arange(block_sz)
            )
            lower_mask = idx_mat >= 0
            decay_mat = np.where(
                lower_mask,
                alpha * ((1.0 - alpha) ** np.maximum(0, idx_mat)),
                0.0,
            ).astype(np.float32)

            lp_out = np.empty_like(x)
            state = np.float32(self._lp_state)
            n_total = x.size
            pos = 0
            while pos < n_total:
                end = min(n_total, pos + block_sz)
                seg = x[pos:end]
                m = seg.size
                if m == block_sz:
                    seg_lp = decay_mat @ seg + state * b_decay.astype(np.float32)
                    state = seg_lp[-1]
                else:
                    seg_lp = (
                        decay_mat[:m, :m] @ seg
                        + state * b_decay[:m].astype(np.float32)
                    )
                    state = seg_lp[-1]
                lp_out[pos:end] = seg_lp
                pos = end
            self._lp_state = float(state)
            # Blend low-passed signal with dry signal to form a smooth -4.8 dB high-shelf
            high_band = x - lp_out
            x = lp_out + np.float32(0.56) * high_band
        else:
            self._lp_state = float(x[-1])

        # 2. Nighttime smooth envelope compressor + peak clamping
        # Evaluate RMS envelope on 64-sample (~2.6 ms) sub-blocks and interpolate linearly
        hop = 64
        n_samples = x.size
        n_frames = (n_samples + hop - 1) // hop
        padded_len = n_frames * hop
        if padded_len > n_samples:
            padded = np.zeros(padded_len, dtype=np.float32)
            padded[:n_samples] = x
        else:
            padded = x
        frames = padded.reshape(n_frames, hop)
        frame_energy = np.mean(frames * frames, axis=1) + 1e-8
        frame_peak = np.max(np.abs(frames), axis=1) + 1e-8

        # Attack ~8 ms (3 frames), Release ~240 ms (90 frames)
        att_c = 0.42
        rel_c = 0.028
        env_sq = self._env_sq
        frame_gains = np.empty(n_frames, dtype=np.float32)

        threshold_rms = 0.085  # ~ -21.4 dBFS
        ratio = 3.6
        makeup = 1.16
        peak_clamp_target = 0.42  # ~ -7.5 dBFS soft ceiling for peaceful overnight peaks

        for i in range(n_frames):
            e_now = float(max(frame_energy[i], 0.38 * frame_peak[i] * frame_peak[i]))
            coeff = att_c if e_now > env_sq else rel_c
            env_sq = (1.0 - coeff) * env_sq + coeff * e_now
            rms = math.sqrt(env_sq)

            if rms > threshold_rms:
                db_over = 20.0 * math.log10(rms / threshold_rms)
                db_gain = -db_over * (1.0 - 1.0 / ratio)
                g = (10.0 ** (db_gain / 20.0)) * makeup
            else:
                g = makeup

            # Fast lookahead peak guard so sudden accented notes never pierce the night ceiling
            projected_peak = float(frame_peak[i]) * g
            if projected_peak > peak_clamp_target:
                g *= peak_clamp_target / projected_peak

            frame_gains[i] = np.float32(g)

        self._env_sq = env_sq

        # Linearly interpolate frame gains to sample rate for zero zipper noise
        centers = np.arange(n_frames, dtype=np.float32) * float(hop) + float(hop // 2)
        sample_idx = np.arange(n_samples, dtype=np.float32)
        smooth_gain = np.interp(sample_idx, centers, frame_gains).astype(np.float32)

        clamped = x * smooth_gain
        return soft_clip_safety(clamped, ceiling=0.48)


class AetherPianoSynthesizer:
    """Pure-NumPy polyphonic classical piano phrase synthesizer with bounded LRU key cache."""

    def __init__(self, sample_rate: int = SAMPLE_RATE) -> None:
        self._sr = sample_rate
        self._key_cache: OrderedDict[int, tuple[np.ndarray, np.ndarray]] = OrderedDict()
        self._cached_ir_res: float | None = None
        self._cached_ir: np.ndarray | None = None

    def clear_cache(self) -> None:
        """Release all cached modal string banks and salon IR arrays (`0 MB` dormant RAM)."""
        self._key_cache.clear()
        self._cached_ir = None
        self._cached_ir_res = None

    def _get_key_banks(self, midi_note: int) -> tuple[np.ndarray, np.ndarray]:
        clamped_midi = max(21, min(108, int(midi_note)))
        cached = self._key_cache.get(clamped_midi)
        if cached is not None:
            self._key_cache.move_to_end(clamped_midi)
            return cached
        banks = _synthesize_key_modal_banks(clamped_midi, self._sr)
        self._key_cache[clamped_midi] = banks
        while len(self._key_cache) > MAX_CACHED_KEYS:
            self._key_cache.popitem(last=False)
        return banks

    def _get_salon_ir(self, resonance_pct: float) -> np.ndarray:
        quantized = round(clamp_float(resonance_pct, 0.0, 100.0), 0)
        if self._cached_ir is not None and self._cached_ir_res == quantized:
            return self._cached_ir
        self._cached_ir = _build_salon_impulse_response(quantized, self._sr)
        self._cached_ir_res = quantized
        return self._cached_ir

    def render_phrase_dry_master(
        self, phrase: ComposedPhrase, params: PianoParams
    ) -> np.ndarray:
        """Synthesize a composed classical piano phrase into un-clamped salon float32 audio.

        Dynamic mode clamping (`daytime` vs. `nighttime`) is applied downstream by
        `DynamicMasteringBus` so toggling Nighttime Mode takes effect in real time!
        """
        norm = params.normalized()
        total_samples = max(
            self._sr, int(round(phrase.duration_sec * float(self._sr)))
        )
        mix = np.zeros(total_samples, dtype=np.float32)

        bright_norm = norm.brightness / 100.0
        # Voicing curve: 0% brightness = warm intimate felt, 100% = clear concert Steinway brilliance
        bright_voicing = 0.24 + 1.18 * (bright_norm**1.15)

        damper_len = DAMPER_RELEASE_SAMPLES
        damper_curve = (
            0.5 * (1.0 + np.cos(np.linspace(0.0, math.pi, damper_len, dtype=np.float32)))
        ).astype(np.float32)

        for idx, ev in enumerate(phrase.notes):
            start_idx = int(round(ev.start_sec * float(self._sr)))
            if start_idx >= total_samples:
                continue
            start_idx = max(0, start_idx)

            warm_bank, bright_bank = self._get_key_banks(ev.midi)
            hold_samples = max(
                int(0.10 * self._sr), int(round(ev.hold_sec * float(self._sr)))
            )
            total_note_samples = min(
                KEY_BASIS_SAMPLES,
                total_samples - start_idx,
                hold_samples + damper_len,
            )
            if total_note_samples <= 16:
                continue

            vel = clamp_float(ev.velocity, 0.08, 1.0)
            # Velocity-dependent spectral tilt: soft pp strikes excite warm fundamentals,
            # expressive mf/f melody notes bloom with upper harmonics.
            warm_gain = np.float32((vel**0.88) * (0.95 if ev.hand == "rh" else 0.78))
            # Subtle deterministic per-note hammer voicing variation prevents identical repeats
            strike_var = 0.93 + 0.14 * (((idx * 37) % 19) / 18.0)
            bright_gain = np.float32(
                (vel**1.62) * bright_voicing * strike_var * (1.08 if ev.hand == "rh" else 0.72)
            )

            note_wave = (
                warm_gain * warm_bank[:total_note_samples]
                + bright_gain * bright_bank[:total_note_samples]
            )

            # Smooth felt-damper release at end of hold interval
            rel_start = min(hold_samples, max(0, total_note_samples - damper_len))
            rel_span = total_note_samples - rel_start
            if rel_span > 0:
                if rel_span == damper_len:
                    note_wave[rel_start:] *= damper_curve
                else:
                    custom_rel = (
                        0.5
                        * (
                            1.0
                            + np.cos(
                                np.linspace(0.0, math.pi, rel_span, dtype=np.float32)
                            )
                        )
                    ).astype(np.float32)
                    note_wave[rel_start:] *= custom_rel

            mix[start_idx : start_idx + total_note_samples] += note_wave

        # Convolve with deterministic wooden soundboard & salon impulse response
        ir = self._get_salon_ir(norm.sustain_resonance)
        if ir.size > 1:
            mix = _fft_convolve_same_length(mix, ir)

        # Gentle edge tapers (15 ms head, 35 ms tail) so phrase crossfades never click
        head_n = min(mix.size // 4, int(round(0.015 * self._sr)))
        tail_n = min(mix.size // 4, int(round(0.035 * self._sr)))
        if head_n > 2:
            mix[:head_n] *= (
                0.5 - 0.5 * np.cos(np.linspace(0.0, math.pi, head_n, dtype=np.float32))
            )
        if tail_n > 2:
            mix[-tail_n:] *= (
                0.5 * (1.0 + np.cos(np.linspace(0.0, math.pi, tail_n, dtype=np.float32)))
            )

        return mix


def build_preview_wav_bytes(
    params: PianoParams, duration_seconds: float = 14.0
) -> bytes:
    """Compose and synthesize a self-contained finite solo piano audition WAV clip."""
    norm = params.normalized()
    preview_params = PianoParams(
        seed=norm.seed,
        character=norm.character,
        characters=norm.characters,
        character_weights=norm.character_weights,
        tempo_bpm=norm.tempo_bpm,
        sustain_resonance=norm.sustain_resonance,
        brightness=norm.brightness,
        phrase_seconds=max(30.0, norm.phrase_seconds),
        dynamic_mode=norm.dynamic_mode,
        night_high_shelf=norm.night_high_shelf,
    )
    composer = ClassicalPianoComposer(seed=norm.seed)
    synth = AetherPianoSynthesizer(sample_rate=SAMPLE_RATE)
    phrase_one = composer.compose_phrase(preview_params)
    dry_one = synth.render_phrase_dry_master(phrase_one, preview_params)

    clip_samples = max(
        SAMPLE_RATE * 4, int(round(duration_seconds * SAMPLE_RATE))
    )

    weighted = preview_params.active_weighted_characters()
    if len(weighted) > 1 and duration_seconds >= 10.0 and dry_one.size >= clip_samples:
        # Compose the next phrase and splice the authentic V7->I cadential tail of phrase 1
        # into the opening of phrase 2 so headphone previewers hear the Smart Cadential Hand-Off!
        phrase_two = composer.compose_phrase(preview_params)
        dry_two = synth.render_phrase_dry_master(phrase_two, preview_params)
        xf = max(128, int(round(0.20 * SAMPLE_RATE)))
        first_len = clip_samples // 2 + xf // 2
        second_len = clip_samples - (first_len - xf)
        seg_a = dry_one[-min(dry_one.size, first_len) :].copy()
        seg_b = dry_two[: min(dry_two.size, second_len)].copy()
        actual_xf = min(xf, seg_a.size // 3, seg_b.size // 3)
        if actual_xf > 32:
            theta = np.linspace(
                0.0, 0.5 * math.pi, actual_xf, endpoint=False, dtype=np.float32
            )
            cross = (
                seg_a[-actual_xf:] * np.cos(theta) + seg_b[:actual_xf] * np.sin(theta)
            )
            dry_clip = np.concatenate((seg_a[:-actual_xf], cross, seg_b[actual_xf:]))
        else:
            dry_clip = np.concatenate((seg_a, seg_b))[:clip_samples]
    else:
        dry_clip = dry_one[: min(dry_one.size, clip_samples)]

    bus = DynamicMasteringBus(sample_rate=SAMPLE_RATE)
    mastered = bus.process(
        dry_clip,
        dynamic_mode=norm.dynamic_mode,
        night_high_shelf=norm.night_high_shelf,
    )

    # Smooth 0.04s head & 0.45s tail tapers for click-free looped auditioning
    head_n = min(mastered.size // 8, int(round(0.04 * SAMPLE_RATE)))
    if head_n > 8:
        mastered[:head_n] *= (
            0.5 - 0.5 * np.cos(np.linspace(0.0, math.pi, head_n, dtype=np.float32))
        )
    fade_n = min(mastered.size // 4, int(round(0.45 * SAMPLE_RATE)))
    if fade_n > 8:
        mastered[-fade_n:] *= (
            0.5 * (1.0 + np.cos(np.linspace(0.0, math.pi, fade_n, dtype=np.float32)))
        )
    return build_finite_wav_bytes(mastered)
