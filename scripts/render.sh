#!/usr/bin/env bash
# ================================================================
# render.sh — Render stereo audio through Faust DelayVerb
# ================================================================
# Usage:
#   ./scripts/render.sh input_stereo.wav output_stereo.wav
# ================================================================

set -euo pipefail

INPUT="${1:-}"
OUTPUT="${2:-}"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
BUILD_DIR="$ROOT_DIR/build"

if [[ -d /opt/homebrew/bin && ":$PATH:" != *":/opt/homebrew/bin:"* ]]; then
    export PATH="/opt/homebrew/bin:$PATH"
elif [[ -d /usr/local/bin && ":$PATH:" != *":/usr/local/bin:"* ]]; then
    export PATH="/usr/local/bin:$PATH"
fi

ensure_command() {
    local name="$1"
    local install_hint="${2:-}"

    if command -v "$name" >/dev/null 2>&1; then
        return
    fi

    echo "Error: required command not found: $name" >&2
    if [[ -n "$install_hint" ]]; then
        echo "Hint: $install_hint" >&2
    fi
    exit 1
}

audio_channels() {
    ffprobe -v error -select_streams a:0 -show_entries stream=channels -of default=noprint_wrappers=1:nokey=1 "$1"
}

ensure_audio_channels() {
    local path="$1"
    local expected="$2"
    local actual

    actual="$(audio_channels "$path")"
    if [[ "$actual" != "$expected" ]]; then
        echo "Error: DelayVerb input must have $expected channel(s), got $actual: $path" >&2
        exit 1
    fi
}

ensure_parent_writable() {
    local path="$1"
    local parent
    parent="$(cd "$(dirname "$path")" && pwd)"

    if [[ ! -w "$parent" ]]; then
        echo "Error: output directory is not writable: $parent" >&2
        exit 1
    fi
}

if [[ -z "$INPUT" || -z "$OUTPUT" ]]; then
    echo "Usage: $0 <input_stereo.wav> <output_stereo.wav>"
    exit 1
fi

if [[ ! -f "$INPUT" ]]; then
    echo "Error: input file not found: $INPUT"
    exit 1
fi

ensure_command "sox" "Install SoX to inspect input and output stats"
ensure_command "ffprobe" "Install FFmpeg so ffprobe is available"
ensure_command "make" "Install make to build the DelayVerb processor"
ensure_parent_writable "$OUTPUT"
ensure_audio_channels "$INPUT" "2"

if [[ ! -x "$BUILD_DIR/delay_reverb" ]]; then
    make -C "$ROOT_DIR" build/delay_reverb
fi

show_stats() {
    local label="$1"
    local file="$2"

    echo ""
    echo "=== $label: $file ==="
    sox "$file" -n stat 2>&1 | grep -E "Duration|Channels|Sample Rate|Maximum|Minimum|RMS ampl" || true
}

show_stats "Input" "$INPUT"

echo ""
echo "[run] delay_reverb"
echo "      in : $INPUT"
echo "      out: $OUTPUT"
"$BUILD_DIR/delay_reverb" "$INPUT" "$OUTPUT"

show_stats "Output" "$OUTPUT"

echo ""
echo "[done] DelayVerb render finished."
echo "       Output: $OUTPUT"
