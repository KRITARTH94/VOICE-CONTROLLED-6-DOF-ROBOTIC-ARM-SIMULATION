#!/usr/bin/env bash
# Downloads the two offline Vosk speech models into models/. No root needed.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p models

fetch() {
  local name=$1 tmp
  [ -d "models/$name" ] && { echo "$name: already here"; return; }
  tmp=$(mktemp -d)
  curl -fsSL --retry 3 -o "$tmp/model.zip" "https://alphacephei.com/vosk/models/$name.zip" &&
    unzip -q "$tmp/model.zip" -d "$tmp/unpacked" &&
    mv "$tmp/unpacked/$name" models/ &&
    echo "$name: downloaded" || { echo "$name: FAILED" >&2; rm -rf "$tmp"; return 1; }
  rm -rf "$tmp"
}

# Both at once, because the server limits the speed of each download.
fetch vosk-model-small-en-in-0.4 & first=$!
fetch vosk-model-small-en-us-0.15 & second=$!
status=0
wait $first || status=1
wait $second || status=1
exit $status
