#!/usr/bin/env python3
"""Automatically render cover vocals with reference-derived DelayVerb settings.

Inputs:
  - cover dry vocal
  - original full mix
  - original dry vocal
  - original backing track

The script estimates the original vocal space from audio only. It does not use
file names, style labels, or any model/GPT call.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf


ROOT = Path(__file__).resolve().parents[1]
RENDER_PRESET = ROOT / "scripts" / "render_preset.py"

EPS = 1e-12
FRAME_SIZE = 2048
HOP_SIZE = 512
WET_RATIO_CALIBRATION = 0.82


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def db(value: float) -> float:
    return 20.0 * math.log10(max(value, EPS))


def decode_to_wav(input_path: Path, output_path: Path, sample_rate: int, channels: int) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-i",
        str(input_path),
        "-ar",
        str(sample_rate),
        "-ac",
        str(channels),
        str(output_path),
    ]
    subprocess.run(command, check=True)


def read_wav(path: Path) -> np.ndarray:
    audio, _ = sf.read(path, always_2d=True, dtype="float32")
    return audio.T.astype(np.float64, copy=False)


def write_wav(path: Path, audio: np.ndarray, sample_rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, audio.T, sample_rate)


def trim_to_same_length(*arrays: np.ndarray) -> list[np.ndarray]:
    length = min(array.shape[1] for array in arrays)
    return [array[:, :length] for array in arrays]


def frame_rms(audio: np.ndarray, frame: int = FRAME_SIZE, hop: int = HOP_SIZE) -> np.ndarray:
    mono = np.mean(audio, axis=0)
    if mono.size < frame:
        return np.array([np.sqrt(np.mean(mono * mono) + EPS)])
    count = 1 + (mono.size - frame) // hop
    rms = np.empty(count)
    for i in range(count):
        chunk = mono[i * hop : i * hop + frame]
        rms[i] = np.sqrt(np.mean(chunk * chunk) + EPS)
    return rms


def active_rms(audio: np.ndarray) -> float:
    rms = frame_rms(audio)
    threshold = np.percentile(rms, 65)
    active = rms[rms >= threshold]
    if active.size == 0:
        active = rms
    return float(np.median(active))


def stereo_width(audio: np.ndarray) -> float:
    left, right = audio[0], audio[1]
    mid = (left + right) * 0.5
    side = (left - right) * 0.5
    return float(np.sqrt(np.mean(side * side) + EPS) / (np.sqrt(np.mean(mid * mid) + EPS) + EPS))


def spectral_centroid(audio: np.ndarray, sample_rate: int) -> float:
    mono = np.mean(audio, axis=0)
    if mono.size < 2048:
        return 0.0
    window = np.hanning(2048)
    hop = 1024
    count = 1 + (mono.size - 2048) // hop
    centroids: list[float] = []
    freqs = np.fft.rfftfreq(2048, 1.0 / sample_rate)
    for i in range(0, count, max(1, count // 200)):
        chunk = mono[i * hop : i * hop + 2048] * window
        mag = np.abs(np.fft.rfft(chunk))
        energy = float(np.sum(mag))
        if energy > EPS:
            centroids.append(float(np.sum(freqs * mag) / energy))
    return float(np.median(centroids)) if centroids else 0.0


def estimate_tail_seconds(residual: np.ndarray, direct: np.ndarray, sample_rate: int) -> float:
    """Estimate reverb tail from residual decay after dry-vocal phrase endings."""
    wet_rms = frame_rms(residual)
    dry_rms = frame_rms(direct)
    count = min(wet_rms.size, dry_rms.size)
    if count < 8:
        return 0.6

    wet_rms = wet_rms[:count]
    dry_rms = dry_rms[:count]
    hop_seconds = HOP_SIZE / sample_rate
    active_threshold = max(np.percentile(dry_rms, 62), np.max(dry_rms) * 0.08)
    quiet_threshold = max(np.percentile(dry_rms, 28), active_threshold * 0.32)
    pre_frames = max(2, int(round(0.18 / hop_seconds)))
    quiet_frames = max(2, int(round(0.12 / hop_seconds)))
    max_tail_frames = max(4, int(round(4.0 / hop_seconds)))
    stable_frames = max(2, int(round(0.08 / hop_seconds)))

    candidates: list[float] = []
    i = pre_frames
    while i < count - quiet_frames - 1:
        was_active = np.median(dry_rms[i - pre_frames : i]) > active_threshold
        is_quiet = np.median(dry_rms[i : i + quiet_frames]) < quiet_threshold
        if not was_active or not is_quiet:
            i += 1
            continue

        search_end = min(count, i + max_tail_frames)
        next_active = np.flatnonzero(dry_rms[i:search_end] > active_threshold)
        if next_active.size:
            search_end = i + int(next_active[0])
        if search_end - i < quiet_frames:
            i += quiet_frames
            continue

        start_level = float(np.percentile(wet_rms[i : min(search_end, i + quiet_frames)], 70))
        if start_level <= EPS:
            i += quiet_frames
            continue
        floor = max(float(np.percentile(wet_rms, 20)), start_level * 0.015, EPS)
        decay_threshold = max(floor * 1.5, start_level * 0.1)

        tail_end = search_end
        for j in range(i + quiet_frames, max(i + quiet_frames, search_end - stable_frames)):
            if np.max(wet_rms[j : j + stable_frames]) <= decay_threshold:
                tail_end = j
                break

        duration = (tail_end - i) * hop_seconds
        if 0.18 <= duration <= 4.0:
            candidates.append(duration)
        i = max(i + quiet_frames, tail_end)

    if candidates:
        return float(clamp(np.percentile(candidates, 60), 0.35, 3.2))

    threshold = max(np.percentile(wet_rms, 35), np.max(wet_rms) * 0.035)
    active = np.flatnonzero(wet_rms > threshold)
    if active.size < 2:
        return 0.7
    gaps = np.diff(active) * hop_seconds
    long_gaps = gaps[gaps > 0.22]
    if long_gaps.size:
        return float(clamp(np.percentile(long_gaps, 70), 0.35, 2.4))
    return float(clamp((active[-1] - active[0]) * hop_seconds / 24.0, 0.45, 2.2))


def solve_channel_gains(mix: np.ndarray, backing: np.ndarray, dry: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    backing_gains = np.empty(mix.shape[0])
    dry_gains = np.empty(mix.shape[0])
    for channel in range(mix.shape[0]):
        y = mix[channel]
        x = np.stack([backing[channel], dry[channel]], axis=1)
        gains, *_ = np.linalg.lstsq(x, y, rcond=None)
        backing_gains[channel] = gains[0]
        dry_gains[channel] = gains[1]
    return backing_gains, dry_gains


def solve_reference_space(mix: np.ndarray, backing: np.ndarray, dry: np.ndarray, sample_rate: int) -> dict[str, Any]:
    mix, backing, dry = trim_to_same_length(mix, backing, dry)
    backing_gains, dry_gains = solve_channel_gains(mix, backing, dry)
    backing_gain = float(np.mean(backing_gains))
    dry_gain = float(np.mean(dry_gains))

    target_vocal = mix - backing_gains[:, np.newaxis] * backing
    direct_vocal = dry_gains[:, np.newaxis] * dry
    wet_residual = target_vocal - direct_vocal

    target_rms = active_rms(target_vocal)
    direct_rms = active_rms(direct_vocal)
    wet_rms = active_rms(wet_residual)
    wet_ratio_raw = float(clamp(wet_rms / (direct_rms + wet_rms + EPS), 0.03, 0.75))
    wet_ratio = float(clamp(wet_ratio_raw * WET_RATIO_CALIBRATION, 0.03, 0.62))
    width = stereo_width(wet_residual)
    centroid = spectral_centroid(wet_residual, sample_rate)
    tail = estimate_tail_seconds(wet_residual, direct_vocal, sample_rate)

    return {
        "backing_gain": backing_gain,
        "backing_gain_channels": backing_gains.tolist(),
        "dry_gain": dry_gain,
        "dry_gain_channels": dry_gains.tolist(),
        "target_rms": target_rms,
        "direct_rms": direct_rms,
        "wet_rms": wet_rms,
        "wet_ratio_raw": wet_ratio_raw,
        "wet_ratio": wet_ratio,
        "wet_width": width,
        "wet_centroid_hz": centroid,
        "tail_seconds": tail,
    }


def make_preset(metrics: dict[str, Any], cover: np.ndarray, original_dry: np.ndarray) -> dict[str, Any]:
    wet_ratio = float(metrics["wet_ratio"])
    tail = float(metrics["tail_seconds"])
    width = float(metrics["wet_width"])
    centroid = float(metrics["wet_centroid_hz"])

    cover_rms = active_rms(cover)
    ref_rms = active_rms(original_dry)
    input_gain_db = clamp(db(ref_rms / (cover_rms + EPS)), -9.0, 9.0)

    dry_wet = clamp(12.0 + wet_ratio * 52.0, 16.0, 48.0)
    reverb_level_db = clamp(-20.0 + wet_ratio * 19.0, -17.5, -7.5)
    delay_level_db = clamp(reverb_level_db - 8.0, -26.0, -12.0)
    target_reverb_time_s = clamp(0.65 + tail * 0.68, 0.8, 3.0)
    reverb_size = clamp(38.0 + tail * 14.0 + width * 6.0, 38.0, 82.0)
    reverb_damping = clamp(68.0 - centroid / 180.0, 35.0, 72.0)
    wet_lowpass_hz = clamp(centroid * 2.2, 3600.0, 9500.0)
    wet_highpass_hz = clamp(105.0 + wet_ratio * 85.0, 90.0, 220.0)
    delay_width = clamp(52.0 + width * 35.0, 45.0, 92.0)

    if target_reverb_time_s < 1.35:
        reverb_mode = "chamber"
        mode_time_multiplier = 0.72
    elif target_reverb_time_s < 2.25:
        reverb_mode = "plate"
        mode_time_multiplier = 0.95
    else:
        reverb_mode = "hall"
        mode_time_multiplier = 1.35
    reverb_time_s = clamp(target_reverb_time_s / mode_time_multiplier, 0.8, 3.2)

    if centroid < 2200.0:
        reverb_color = "dark"
        high_tone = -6.0
    elif centroid < 4200.0:
        reverb_color = "vintage"
        high_tone = -3.5
    else:
        reverb_color = "clean"
        high_tone = -1.5

    return {
        "_description": "Generated by auto_reverb_from_reference.py from audio analysis only.",
        "params": {
            "dry_wet": round(dry_wet, 2),
            "input_gain_db": round(input_gain_db, 2),
            "output_gain_db": -1.5,
            "delay_level_db": round(delay_level_db, 2),
            "delay_time_ms": int(clamp(260.0 + tail * 85.0, 220.0, 620.0)),
            "sync_to_tempo": False,
            "delay_repeats": round(clamp(10.0 + wet_ratio * 34.0, 8.0, 38.0), 2),
            "ping_pong": True,
            "delay_width": round(delay_width, 2),
            "tap_a_time_mult": 1.0,
            "tap_a_level_db": -7.0,
            "tap_a_pan": -round(delay_width * 0.55, 2),
            "tap_a_lowpass_hz": round(wet_lowpass_hz * 1.08, 2),
            "tap_a_reverb_send": round(clamp(14.0 + wet_ratio * 22.0, 12.0, 38.0), 2),
            "tap_b_time_mult": 1.5,
            "tap_b_level_db": -9.5,
            "tap_b_pan": round(delay_width * 0.58, 2),
            "tap_b_lowpass_hz": round(wet_lowpass_hz * 0.82, 2),
            "tap_b_reverb_send": round(clamp(20.0 + wet_ratio * 26.0, 18.0, 46.0), 2),
            "wet_highpass_hz": round(wet_highpass_hz, 2),
            "wet_lowpass_hz": round(wet_lowpass_hz, 2),
            "reverb_mode": reverb_mode,
            "reverb_color": reverb_color,
            "reverb_level_db": round(reverb_level_db, 2),
            "reverb_time_s": round(reverb_time_s, 2),
            "reverb_size": round(reverb_size, 2),
            "reverb_damping": round(reverb_damping, 2),
            "reverb_diffusion": round(clamp(72.0 + width * 18.0, 70.0, 94.0), 2),
            "reverb_mod_depth": round(clamp(8.0 + wet_ratio * 22.0, 8.0, 24.0), 2),
            "reverb_mod_rate_hz": 0.26,
            "reverb_predelay_ms": int(clamp(14.0 + (1.0 - wet_ratio) * 22.0, 12.0, 36.0)),
            "delay_to_reverb": round(clamp(16.0 + wet_ratio * 34.0, 14.0, 44.0), 2),
            "reverb_low_tone_db": -0.5,
            "reverb_high_tone_db": high_tone,
            "wet_ducking_db": round(clamp(4.0 + wet_ratio * 8.0, 4.0, 10.0), 2),
            "duck_threshold_db": -25,
            "safety_drive": 1.1,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Render cover vocals using reference-derived DelayVerb settings.")
    parser.add_argument("--cover-dry", required=True, type=Path, help="Cover dry vocal")
    parser.add_argument("--original-mix", required=True, type=Path, help="Original full mix")
    parser.add_argument("--original-dry", required=True, type=Path, help="Original dry vocal")
    parser.add_argument("--original-backing", required=True, type=Path, help="Original backing/instrumental")
    parser.add_argument("--output", required=True, type=Path, help="Output wet cover vocal")
    parser.add_argument("--work-dir", type=Path, default=ROOT / "build" / "auto_reverb", help="Working directory")
    parser.add_argument("--sample-rate", type=int, default=44100)
    parser.add_argument("--tail-seconds", type=float, default=2.0)
    parser.add_argument("--keep-work", action="store_true", help="Keep generated wav/preset files")
    args = parser.parse_args()

    work = args.work_dir.resolve()
    work.mkdir(parents=True, exist_ok=True)

    cover_wav = work / "cover_dual_mono.wav"
    mix_wav = work / "original_mix.wav"
    dry_wav = work / "original_dry.wav"
    backing_wav = work / "original_backing.wav"
    preset_path = work / "generated_preset.json"
    metrics_path = work / "reference_metrics.json"

    decode_to_wav(args.cover_dry, cover_wav, args.sample_rate, 2)
    decode_to_wav(args.original_mix, mix_wav, args.sample_rate, 2)
    decode_to_wav(args.original_dry, dry_wav, args.sample_rate, 2)
    decode_to_wav(args.original_backing, backing_wav, args.sample_rate, 2)

    cover = read_wav(cover_wav)
    mix = read_wav(mix_wav)
    dry = read_wav(dry_wav)
    backing = read_wav(backing_wav)

    metrics = solve_reference_space(mix, backing, dry, args.sample_rate)
    preset = make_preset(metrics, cover, dry)

    metrics_path.write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    preset_path.write_text(json.dumps(preset, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    continue_samples = int(round(args.tail_seconds * args.sample_rate))
    output_tmp = work / "cover_wet.wav"
    command = [
        str(ROOT / ".venv" / "bin" / "python"),
        str(RENDER_PRESET),
        str(cover_wav),
        str(output_tmp),
        str(preset_path),
        "--continue-samples",
        str(continue_samples),
    ]
    subprocess.run(command, check=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(output_tmp.read_bytes())

    print(json.dumps({
        "output": str(args.output),
        "preset": str(preset_path),
        "metrics": str(metrics_path),
        "wet_ratio": metrics["wet_ratio"],
        "tail_seconds": metrics["tail_seconds"],
        "wet_width": metrics["wet_width"],
        "wet_centroid_hz": metrics["wet_centroid_hz"],
    }, indent=2, sort_keys=True))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
