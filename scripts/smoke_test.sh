#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

if [[ -d /opt/homebrew/bin && ":$PATH:" != *":/opt/homebrew/bin:"* ]]; then
    export PATH="/opt/homebrew/bin:$PATH"
elif [[ -d /usr/local/bin && ":$PATH:" != *":/usr/local/bin:"* ]]; then
    export PATH="/usr/local/bin:$PATH"
fi

for cmd in sox ffprobe; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "Smoke test failed: required command not found: $cmd" >&2
        exit 1
    fi
done

tmpdir="$(mktemp -d "${TMPDIR:-/tmp}/delayverb_smoke.XXXXXX")"
trap 'rm -rf "$tmpdir"' EXIT

input="$tmpdir/input.wav"
output="$tmpdir/output.wav"

echo "[smoke] Generating stereo input"
sox -n -r 44100 -b 16 -c 2 "$input" synth 2 sine 330 sine 440 gain -12

echo "[smoke] Rendering DelayVerb"
"$SCRIPT_DIR/render.sh" "$input" "$output" >/dev/null

if [[ ! -s "$output" ]]; then
    echo "Smoke test failed: output file missing or empty: $output" >&2
    exit 1
fi

channels="$(ffprobe -v error -select_streams a:0 -show_entries stream=channels -of default=noprint_wrappers=1:nokey=1 "$output")"
if [[ "$channels" != "2" ]]; then
    echo "Smoke test failed: expected stereo output, got $channels channel(s)" >&2
    exit 1
fi

echo "[smoke] OK"
