#!/usr/bin/env bash
# One-time bootstrap of the Real-ESRGAN ncnn-vulkan macOS build (universal
# binary + pre-trained models) into .cache/realesrgan/app/. The DocBuilder
# build itself never touches the network; this explicit script is the only
# download, so builds stay offline and deterministic.
#
#   scripts/setup_realesrgan.sh [--force]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$ROOT/.cache/realesrgan"
APP="$DEST/app"
BIN="$APP/realesrgan-ncnn-vulkan"
URL="https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-macos.zip"

if [[ -x "$BIN" && -f "$APP/models/realesrgan-x4plus.param" && "${1:-}" != "--force" ]]; then
    echo "Real-ESRGAN already set up: $BIN"
    exit 0
fi

mkdir -p "$DEST"
echo "Downloading realesrgan-ncnn-vulkan-20220424-macos.zip (~52 MB)..."
curl -fL --silent --show-error -o "$DEST/realesrgan.zip" "$URL"

rm -rf "$APP.tmp"
unzip -q -o "$DEST/realesrgan.zip" -d "$APP.tmp"
rm -rf "$APP"
mv "$APP.tmp" "$APP"
rm -f "$DEST/realesrgan.zip"
chmod +x "$BIN"

if [[ ! -f "$APP/models/realesrgan-x4plus.param" ]]; then
    echo "ERROR: realesrgan-x4plus model missing after unpack — inspect $APP" >&2
    exit 1
fi
echo "Ready: $BIN (+ models/)"
