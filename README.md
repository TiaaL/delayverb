# Faust DelayVerb

Standalone stereo delay + reverb plugin-core built in Faust.

This folder is intentionally separate from the older batch-processing Faust chain in the parent project. Treat this as its own plugin project: DSP source, build files, smoke test, and README live here.

## What It Does

`delay_reverb.dsp` is a 2-in / 2-out effect with:

- dry/wet, input gain, and output gain
- SuperTap-inspired dual-tap delay with host/tap/manual tempo sync, per-tap time, level, pan, lowpass, and reverb send
- Valhalla-inspired JPverb stereo reverb modes with color, modulation, time, size, diffusion, damping, predelay, and tone
- `Delay To Reverb`, so echoes can smear into the reverb tail
- input-driven wet ducking
- soft output safety stage

The default preset is voiced as a vocal/instrument space: filtered repeats, a plate-ish tail, and moderate ducking.

## Requirements

```bash
brew install faust sox ffmpeg libsndfile
```

Also required: `make` and `clang++` from Xcode Command Line Tools.

For Python automation, create the project environment once:

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Build

```bash
make
```

This creates:

```text
build/delay_reverb
```

## Render A Stereo File

```bash
./scripts/render.sh stereo_input.wav delayverb_out.wav
```

The render script builds the processor if it is missing and validates that the input is stereo.

## Render With A JSON Preset

```bash
.venv/bin/python scripts/render_preset.py stereo_input.wav delayverb_out.wav presets/vocal_plate.json
```

Preset files use friendly parameter names and are translated to the Faust command-line flags at runtime, so changing mix parameters does not require recompiling the DSP. You can also override values from automation code:

```bash
.venv/bin/python scripts/render_preset.py stereo_input.wav delayverb_out.wav presets/vocal_plate.json \
  --set dry_wet=24 \
  --set reverb_time_s=1.8 \
  --set reverb_color=dark
```

Use `--continue-samples` to render extra tail after the input ends:

```bash
.venv/bin/python scripts/render_preset.py stereo_input.wav delayverb_out.wav presets/vocal_plate.json --continue-samples 44100
```

## Extract Space Features

```bash
.venv/bin/python scripts/extract_space_features.py delayverb_out.wav -o space_features.json
```

The first-pass extractor writes 12 interpretable proxy features for automatic-mixing labels:

```text
tail_spectral_centroid
low_mid_tail_energy
hf_tail_energy_ratio
lf_tail_energy_ratio
stereo_width
lr_correlation
ms_ratio
side_tail_energy
decay_slope
tail_length_s
late_energy_ratio
transient_smearing
```

These are intended for labels such as close/medium/far, clean/muddy, balanced/wide/over-diffuse, dark/neutral/bright, and short/medium/long tail. They are not strict RT60, DRR, C50, or C80 measurements without a dry reference or impulse response.

To include Demucs vocal/instrumental separation, add `--demucs`:

```bash
.venv/bin/python scripts/extract_space_features.py mix.wav --demucs -o space_features.json
```

This writes feature groups for `mix`, `vocals`, and `instrumental`. Demucs stems are cached under `build/demucs/` by default. `pyloudnorm` is used when available to add integrated LUFS, a perceptual loudness measure useful for level matching and automatic mix decisions.

## Delay Tempo Sync

The DSP exposes three tempo sources for plugin wrappers:

- `Host`: DAW/plugin host BPM. The future JUCE wrapper should read the host playhead tempo and write it to `Host BPM`.
- `Tap`: BPM calculated by a UI tap-tempo button. The wrapper should average recent taps and write the result to `Tap BPM`.
- `Manual`: user-entered BPM, available directly in the generated Faust UI.

When `Sync To Tempo` is enabled, the delay base time is calculated from `Tempo Source` and `Sync Division`.
When sync is disabled, the plain millisecond `Time` control is used. The calculated base delay time is clamped to the existing 40-2000 ms range.

The delay section has two main tap lanes:

- `Tap A`: default left-side, clearer repeat lane.
- `Tap B`: default right-side, later/darker repeat lane.

Each lane has independent time multiplier, level, pan, lowpass, and reverb send controls. The global `Repeats` control fades later echoes in both lanes. The effective tap delay is clamped internally to keep long tempo divisions and high tap multipliers inside the fixed delay buffer.

## Reverb Modes

The reverb section keeps one stable JPverb core but exposes higher-level mode and color controls:

- `Room`: short, tighter space for close ambience.
- `Chamber`: medium density and a studio echo-chamber feel.
- `Plate`: the default vocal/instrument plate-ish space.
- `Hall`: wider and slower, with a longer tail.
- `Space`: extended, modulated, delay/reverb hybrid territory.

`Color` shifts the reverb tone and motion:

- `Clean`: open and modern.
- `Vintage`: darker, more modulated.
- `Dark`: rolled-off and distant.
- `Dirty`: more saturated and characterful.

## Smoke Test

```bash
make smoke
```

The smoke test generates a short stereo sine input, renders it through DelayVerb, and checks that the output file exists.

## Plugin Export Direction

This is the plugin-ready DSP core. Next targets can be added here without touching the parent project:

- CLAP via `faust2clap.py`
- JUCE project via `faust2juce`
- AU/VST3 through the JUCE export path

The key rule for this folder: keep plugin-specific build, UI, preset, and validation work local to `delayverb/`.
