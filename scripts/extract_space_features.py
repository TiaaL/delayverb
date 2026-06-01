#!/usr/bin/env python3
"""Extract first-pass spatial proxy features from a stereo audio file.

These features are designed for automatic-mixing labels, not strict room
acoustics. Without dry/processed pairs or impulse responses, RT60/DRR/C50-like
measurements should remain proxy estimates.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
from scipy import signal


EPS = 1e-12


def read_audio(path: Path, target_sr: int | None) -> tuple[np.ndarray, int]:
    audio, sr = sf.read(path, always_2d=True, dtype="float32")
    audio = audio.T
    if audio.shape[0] == 1:
        audio = np.vstack([audio[0], audio[0]])
    elif audio.shape[0] > 2:
        audio = audio[:2]
    if target_sr and sr != target_sr:
        gcd = math.gcd(sr, target_sr)
        audio = signal.resample_poly(audio, target_sr // gcd, sr // gcd, axis=1)
        sr = target_sr
    return audio.astype(np.float32, copy=False), sr


def frame_signal(x: np.ndarray, frame_length: int, hop_length: int) -> np.ndarray:
    if x.size < frame_length:
        padded = np.pad(x, (0, frame_length - x.size))
    else:
        extra = (-(x.size - frame_length)) % hop_length
        padded = np.pad(x, (0, extra))
    frame_count = 1 + (padded.size - frame_length) // hop_length
    stride = padded.strides[0]
    return np.lib.stride_tricks.as_strided(
        padded,
        shape=(frame_count, frame_length),
        strides=(hop_length * stride, stride),
        writeable=False,
    )


def rms_frames(mono: np.ndarray, frame_length: int, hop_length: int) -> np.ndarray:
    frames = frame_signal(mono, frame_length, hop_length)
    return np.sqrt(np.mean(frames * frames, axis=1) + EPS)


def amplitude_to_db(values: np.ndarray, ref: float | None = None) -> np.ndarray:
    reference = float(ref if ref is not None else np.max(values))
    reference = max(reference, EPS)
    return 20.0 * np.log10(np.maximum(values, EPS) / reference)


def band_energy(spec_power: np.ndarray, freqs: np.ndarray, low: float, high: float) -> np.ndarray:
    mask = (freqs >= low) & (freqs < high)
    if not np.any(mask):
        return np.zeros(spec_power.shape[1], dtype=np.float64)
    return np.sum(spec_power[mask], axis=0)


def tail_mask_from_onsets(rms: np.ndarray, sr: int, hop_length: int) -> np.ndarray:
    if rms.size == 0:
        return np.zeros(0, dtype=bool)
    db = amplitude_to_db(rms)
    onset = np.maximum(0.0, np.diff(db, prepend=db[0]))
    active = db > max(-55.0, np.percentile(db, 35))
    if np.any(active):
        onset_threshold = np.percentile(onset[active], 85)
    else:
        onset_threshold = np.percentile(onset, 85)
    transient_frames = np.flatnonzero((onset >= onset_threshold) & active)
    mask = np.zeros_like(rms, dtype=bool)
    start_offset = max(1, int(round(0.08 * sr / hop_length)))
    end_offset = max(start_offset + 1, int(round(0.75 * sr / hop_length)))
    for idx in transient_frames:
        start = min(mask.size, idx + start_offset)
        end = min(mask.size, idx + end_offset)
        mask[start:end] = True
    mask &= active
    if np.count_nonzero(mask) < max(8, mask.size // 50):
        threshold = np.percentile(rms, 55)
        mask = rms <= threshold
    return mask


def decay_features(rms: np.ndarray, sr: int, hop_length: int) -> tuple[float, float, float]:
    db = amplitude_to_db(rms + EPS)
    peak = int(np.argmax(rms))
    tail_db = db[peak:]
    tail_times = np.arange(tail_db.size) * hop_length / sr
    fit_mask = (tail_db < -5.0) & (tail_db > -45.0)
    if np.count_nonzero(fit_mask) >= 6:
        slope, _ = np.polyfit(tail_times[fit_mask], tail_db[fit_mask], 1)
    else:
        slope = 0.0
    below = np.flatnonzero(tail_db <= -45.0)
    tail_length = float(tail_times[below[0]]) if below.size else float(tail_times[-1] if tail_times.size else 0.0)

    late_start = int(round(0.16 * sr / hop_length))
    total_energy = float(np.sum(rms * rms) + EPS)
    late_energy = float(np.sum(rms[peak + late_start :] ** 2)) if peak + late_start < rms.size else 0.0
    return float(slope), tail_length, late_energy / total_energy


def transient_smearing(rms: np.ndarray, sr: int, hop_length: int) -> float:
    db = amplitude_to_db(rms)
    onset = np.maximum(0.0, np.diff(db, prepend=db[0]))
    if onset.size == 0:
        return 0.0
    onset_threshold = np.percentile(onset, 90)
    transient_idxs = np.flatnonzero(onset >= onset_threshold)
    if transient_idxs.size == 0:
        return 0.0
    pre = max(1, int(round(0.04 * sr / hop_length)))
    post = max(pre + 1, int(round(0.22 * sr / hop_length)))
    ratios = []
    for idx in transient_idxs[:80]:
        direct = np.sum(rms[max(0, idx - pre) : idx + 1] ** 2)
        smear = np.sum(rms[idx + 1 : min(rms.size, idx + post)] ** 2)
        ratios.append(float(smear / (direct + EPS)))
    return float(np.median(ratios)) if ratios else 0.0


def safe_corr(left: np.ndarray, right: np.ndarray) -> float:
    if left.size < 2 or right.size < 2:
        return 0.0
    if np.std(left) < EPS or np.std(right) < EPS:
        return 0.0
    return float(np.corrcoef(left, right)[0, 1])


def compute_features(audio: np.ndarray, sr: int) -> dict[str, Any]:
    left, right = audio[0], audio[1]
    mono = np.mean(audio, axis=0)
    mid = (left + right) * 0.5
    side = (left - right) * 0.5

    frame_length = 2048
    hop_length = 512
    rms = rms_frames(mono, frame_length, hop_length)
    tail_mask = tail_mask_from_onsets(rms, sr, hop_length)
    decay_slope, tail_length_s, late_energy_ratio = decay_features(rms, sr, hop_length)

    freqs, _, stft = signal.stft(
        mono,
        fs=sr,
        window="hann",
        nperseg=frame_length,
        noverlap=frame_length - hop_length,
        nfft=frame_length,
        boundary="zeros",
        padded=True,
    )
    magnitude = np.abs(stft)
    power = magnitude**2
    n_frames = min(power.shape[1], tail_mask.size)
    power = power[:, :n_frames]
    tail_mask = tail_mask[:n_frames]
    if not np.any(tail_mask):
        tail_mask = np.ones(n_frames, dtype=bool)
    tail_power = power[:, tail_mask]

    spectral_centroid = np.sum(freqs[:, None] * magnitude[:, :n_frames], axis=0) / (
        np.sum(magnitude[:, :n_frames], axis=0) + EPS
    )
    tail_spectral_centroid = float(np.median(spectral_centroid[:n_frames][tail_mask]))

    low_mid_tail = band_energy(tail_power, freqs, 200.0, 800.0)
    hf_tail = band_energy(tail_power, freqs, 4000.0, min(16000.0, sr * 0.5))
    lf_tail = band_energy(tail_power, freqs, 80.0, 500.0)
    low_mid_tail_energy = float(np.mean(low_mid_tail))
    hf_tail_energy_ratio = float(np.sum(hf_tail) / (np.sum(tail_power) + EPS))
    lf_tail_energy_ratio = float(np.sum(lf_tail) / (np.sum(tail_power) + EPS))

    left_rms = math.sqrt(float(np.mean(left * left) + EPS))
    right_rms = math.sqrt(float(np.mean(right * right) + EPS))
    side_rms = math.sqrt(float(np.mean(side * side) + EPS))
    mid_rms = math.sqrt(float(np.mean(mid * mid) + EPS))
    stereo_width = float(side_rms / (mid_rms + EPS))
    lr_correlation = safe_corr(left, right)
    ms_ratio = float(side_rms / (mid_rms + EPS))

    side_rms_frames = rms_frames(side, frame_length, hop_length)[:n_frames]
    side_tail_energy = float(np.mean(side_rms_frames[tail_mask] ** 2))

    features = {
        "tail_spectral_centroid": tail_spectral_centroid,
        "low_mid_tail_energy": low_mid_tail_energy,
        "hf_tail_energy_ratio": hf_tail_energy_ratio,
        "lf_tail_energy_ratio": lf_tail_energy_ratio,
        "stereo_width": stereo_width,
        "lr_correlation": lr_correlation,
        "ms_ratio": ms_ratio,
        "side_tail_energy": side_tail_energy,
        "decay_slope": decay_slope,
        "tail_length_s": tail_length_s,
        "late_energy_ratio": late_energy_ratio,
        "transient_smearing": transient_smearing(rms, sr, hop_length),
    }

    loudness = optional_loudness(mono, sr)
    return {
        "schema": "delayverb.space_features.v1",
        "sample_rate": sr,
        "duration_s": float(audio.shape[1] / sr),
        "notes": "Proxy features for labeling space perception; not strict RT60/DRR/C50 measurements.",
        "features": features,
        "optional": loudness,
    }


def optional_loudness(mono: np.ndarray, sr: int) -> dict[str, float | None]:
    try:
        import pyloudnorm as pyln
    except ImportError:
        return {"integrated_lufs": None}
    meter = pyln.Meter(sr)
    return {"integrated_lufs": float(meter.integrated_loudness(mono))}


def run_demucs(
    input_path: Path,
    output_dir: Path,
    model: str,
    device: str | None,
    python_executable: str,
) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    command = [
        python_executable,
        "-m",
        "demucs",
        "-n",
        model,
        "--two-stems",
        "vocals",
        "-o",
        str(output_dir),
    ]
    if device:
        command.extend(["-d", device])
    command.append(str(input_path))
    cache_dir = output_dir.parent / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.setdefault("TORCH_HOME", str((cache_dir / "torch").resolve()))
    env.setdefault("XDG_CACHE_HOME", str(cache_dir.resolve()))
    subprocess.run(command, check=True, env=env)

    source_dir = output_dir / model / input_path.stem
    vocals = source_dir / "vocals.wav"
    instrumental = source_dir / "no_vocals.wav"
    if not vocals.exists() or not instrumental.exists():
        raise SystemExit(f"Demucs finished, but expected stems were not found in {source_dir}")
    return {"vocals": vocals, "instrumental": instrumental}


def analyze_path(path: Path, sample_rate: int) -> dict[str, Any]:
    audio, sr = read_audio(path, sample_rate)
    result = compute_features(audio, sr)
    result["path"] = str(path)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract first-pass spatial proxy features.")
    parser.add_argument("input", type=Path, help="Input audio file")
    parser.add_argument("-o", "--output", type=Path, help="Write JSON to this path")
    parser.add_argument("--sample-rate", type=int, default=44100, help="Analysis sample rate")
    parser.add_argument("--demucs", action="store_true", help="Separate vocals/instrumental before feature extraction")
    parser.add_argument("--demucs-output-dir", type=Path, default=Path("build/demucs"), help="Directory for Demucs stems")
    parser.add_argument("--demucs-model", default="htdemucs", help="Demucs model name")
    parser.add_argument("--demucs-device", default="cpu", help="Demucs device, for example cpu or mps")
    parser.add_argument("--demucs-python", default=sys.executable, help="Python executable used to run Demucs")
    args = parser.parse_args()

    mix_result = analyze_path(args.input, args.sample_rate)
    if args.demucs:
        stems = run_demucs(
            input_path=args.input,
            output_dir=args.demucs_output_dir,
            model=args.demucs_model,
            device=args.demucs_device,
            python_executable=args.demucs_python,
        )
        result = {
            "schema": "delayverb.space_features.v1",
            "notes": "Proxy features for labeling space perception; not strict RT60/DRR/C50 measurements.",
            "demucs": {
                "enabled": True,
                "model": args.demucs_model,
                "device": args.demucs_device,
                "output_dir": str(args.demucs_output_dir),
            },
            "sources": {
                "mix": mix_result,
                "vocals": analyze_path(stems["vocals"], args.sample_rate),
                "instrumental": analyze_path(stems["instrumental"], args.sample_rate),
            },
            "features": mix_result["features"],
            "optional": mix_result["optional"],
        }
    else:
        result = mix_result
    text = json.dumps(result, indent=2, sort_keys=True)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
