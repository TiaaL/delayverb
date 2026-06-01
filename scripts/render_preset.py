#!/usr/bin/env python3
"""Render DelayVerb with a friendly JSON preset.

This is a thin adapter over the Faust-generated command line renderer. It keeps
the DSP compiled once, while automation code can vary parameters through JSON.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BINARY = ROOT / "build" / "delay_reverb"


PARAMS: dict[str, dict[str, Any]] = {
    "delay_bypass": {"flag": "-faustdelayverbdelaydelaybypass", "min": 0, "max": 1},
    "delay_level_db": {"flag": "-faustdelayverbdelaydelaylevel", "min": -60, "max": 6},
    "host_bpm": {"flag": "-faustdelayverbdelayhostbpm", "min": 20, "max": 300},
    "manual_bpm": {"flag": "-faustdelayverbdelaymanualbpm", "min": 20, "max": 300},
    "delay_mod_depth_ms": {"flag": "-faustdelayverbdelaymoddepth", "min": 0, "max": 18},
    "delay_mod_rate_hz": {"flag": "-faustdelayverbdelaymodrate", "min": 0.01, "max": 4},
    "ping_pong": {"flag": "-faustdelayverbdelaypingpong", "min": 0, "max": 1},
    "delay_repeats": {"flag": "-faustdelayverbdelayrepeats", "min": 0, "max": 92},
    "sync_division": {
        "flag": "-faustdelayverbdelaysyncdivision",
        "min": 0,
        "max": 7,
        "enum": {
            "1/1": 0,
            "1/2": 1,
            "1/4": 2,
            "1/8": 3,
            "1/8d": 4,
            "1/8t": 5,
            "1/16": 6,
            "1/16d": 7,
        },
    },
    "sync_to_tempo": {"flag": "-faustdelayverbdelaysynctotempo", "min": 0, "max": 1},
    "tap_a_level_db": {"flag": "-faustdelayverbdelaytapalevel", "min": -60, "max": 6},
    "tap_a_lowpass_hz": {"flag": "-faustdelayverbdelaytapalowpass", "min": 800, "max": 18000},
    "tap_a_pan": {"flag": "-faustdelayverbdelaytapapan", "min": -100, "max": 100},
    "tap_a_reverb_send": {"flag": "-faustdelayverbdelaytapareverbsend", "min": 0, "max": 100},
    "tap_a_time_mult": {"flag": "-faustdelayverbdelaytapatimemult", "min": 0.125, "max": 4},
    "tap_b_level_db": {"flag": "-faustdelayverbdelaytapblevel", "min": -60, "max": 6},
    "tap_b_lowpass_hz": {"flag": "-faustdelayverbdelaytapblowpass", "min": 800, "max": 18000},
    "tap_b_pan": {"flag": "-faustdelayverbdelaytapbpan", "min": -100, "max": 100},
    "tap_bpm": {"flag": "-faustdelayverbdelaytapbpm", "min": 20, "max": 300},
    "tap_b_reverb_send": {"flag": "-faustdelayverbdelaytapbreverbsend", "min": 0, "max": 100},
    "tap_b_time_mult": {"flag": "-faustdelayverbdelaytapbtimemult", "min": 0.125, "max": 4},
    "tempo_source": {
        "flag": "-faustdelayverbdelaytemposource",
        "min": 0,
        "max": 2,
        "enum": {"host": 0, "tap": 1, "manual": 2},
    },
    "delay_time_ms": {"flag": "-faustdelayverbdelaytime", "min": 40, "max": 2000},
    "delay_width": {"flag": "-faustdelayverbdelaywidth", "min": 0, "max": 100},
    "duck_threshold_db": {"flag": "-faustdelayverbdynamicsduckthreshold", "min": -60, "max": 0},
    "safety_drive": {"flag": "-faustdelayverbdynamicssafetydrive", "min": 0.5, "max": 3},
    "wet_ducking_db": {"flag": "-faustdelayverbdynamicswetducking", "min": 0, "max": 18},
    "dry_wet": {"flag": "-faustdelayverbinputdrywet", "min": 0, "max": 100},
    "input_gain_db": {"flag": "-faustdelayverbinputinputgain", "min": -24, "max": 12},
    "output_gain_db": {"flag": "-faustdelayverbinputoutputgain", "min": -24, "max": 12},
    "reverb_color": {
        "flag": "-faustdelayverbreverbcolor",
        "min": 0,
        "max": 3,
        "enum": {"clean": 0, "vintage": 1, "dark": 2, "dirty": 3},
    },
    "reverb_damping": {"flag": "-faustdelayverbreverbdamping", "min": 0, "max": 100},
    "delay_to_reverb": {"flag": "-faustdelayverbreverbdelaytoreverb", "min": 0, "max": 100},
    "reverb_diffusion": {"flag": "-faustdelayverbreverbdiffusion", "min": 20, "max": 100},
    "reverb_mod_depth": {"flag": "-faustdelayverbreverbmoddepth", "min": 0, "max": 100},
    "reverb_mode": {
        "flag": "-faustdelayverbreverbmode",
        "min": 0,
        "max": 4,
        "enum": {"room": 0, "chamber": 1, "plate": 2, "hall": 3, "space": 4},
    },
    "reverb_mod_rate_hz": {"flag": "-faustdelayverbreverbmodrate", "min": 0.01, "max": 2},
    "reverb_predelay_ms": {"flag": "-faustdelayverbreverbpredelay", "min": 0, "max": 250},
    "reverb_bypass": {"flag": "-faustdelayverbreverbreverbbypass", "min": 0, "max": 1},
    "reverb_level_db": {"flag": "-faustdelayverbreverbreverblevel", "min": -60, "max": 6},
    "reverb_size": {"flag": "-faustdelayverbreverbsize", "min": 5, "max": 100},
    "reverb_time_s": {"flag": "-faustdelayverbreverbtime", "min": 0.2, "max": 12},
    "reverb_high_tone_db": {"flag": "-faustdelayverbtonereverbhightone", "min": -18, "max": 6},
    "reverb_low_tone_db": {"flag": "-faustdelayverbtonereverblowtone", "min": -12, "max": 6},
    "wet_highpass_hz": {"flag": "-faustdelayverbtonewethighpass", "min": 20, "max": 1000},
    "wet_lowpass_hz": {"flag": "-faustdelayverbtonewetlowpass", "min": 800, "max": 18000},
}


def load_preset(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON preset: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit("Preset must be a JSON object.")
    params = data.get("params", data)
    if not isinstance(params, dict):
        raise SystemExit("Preset 'params' must be a JSON object.")
    return dict(params)


def parse_override(raw: str) -> tuple[str, Any]:
    if "=" not in raw:
        raise SystemExit(f"Override must use key=value form: {raw}")
    key, value = raw.split("=", 1)
    try:
        return key, json.loads(value)
    except json.JSONDecodeError:
        return key, value


def coerce_value(key: str, value: Any) -> float:
    spec = PARAMS[key]
    if isinstance(value, bool):
        value = int(value)
    enum = spec.get("enum")
    if enum and isinstance(value, str):
        enum_key = value.strip().lower()
        if enum_key not in enum:
            allowed = ", ".join(enum)
            raise SystemExit(f"Invalid value for {key}: {value!r}. Allowed: {allowed}")
        value = enum[enum_key]
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise SystemExit(f"Invalid numeric value for {key}: {value!r}") from exc
    if number < spec["min"] or number > spec["max"]:
        raise SystemExit(f"{key}={number:g} is outside {spec['min']}..{spec['max']}")
    return number


def format_value(value: float) -> str:
    if value.is_integer():
        return str(int(value))
    return f"{value:g}"


def build_command(args: argparse.Namespace) -> list[str]:
    params = load_preset(args.preset)
    for raw in args.set:
        key, value = parse_override(raw)
        params[key] = value

    unknown = sorted(key for key in params if key not in PARAMS and not key.startswith("_"))
    if unknown:
        valid = ", ".join(sorted(PARAMS))
        raise SystemExit(f"Unknown preset parameter(s): {', '.join(unknown)}\nValid keys: {valid}")

    binary = args.binary.resolve()
    if not binary.exists():
        subprocess.run(["make", "-C", str(ROOT), "build/delay_reverb"], check=True)
    if not binary.exists():
        raise SystemExit(f"DelayVerb binary not found: {binary}")

    command = [str(binary)]
    if args.continue_samples:
        command.extend(["--continue", str(args.continue_samples)])

    for key in sorted(params):
        if key.startswith("_"):
            continue
        value = coerce_value(key, params[key])
        command.extend([PARAMS[key]["flag"], format_value(value)])

    command.extend([str(args.input), str(args.output)])
    return command


def main() -> int:
    parser = argparse.ArgumentParser(description="Render DelayVerb with a JSON preset.")
    parser.add_argument("input", type=Path, help="Input stereo audio file")
    parser.add_argument("output", type=Path, help="Output audio file")
    parser.add_argument("preset", type=Path, help="JSON preset path")
    parser.add_argument("--binary", type=Path, default=DEFAULT_BINARY, help="DelayVerb binary path")
    parser.add_argument("--continue-samples", type=int, default=0, help="Append silent input samples to render effect tail")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="Override one preset value")
    parser.add_argument("--dry-run", action="store_true", help="Print the command without running it")
    args = parser.parse_args()

    command = build_command(args)
    print(" ".join(command))
    if args.dry_run:
        return 0
    subprocess.run(command, check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
