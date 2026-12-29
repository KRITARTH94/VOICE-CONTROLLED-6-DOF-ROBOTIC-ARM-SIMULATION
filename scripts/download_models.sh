#!/usr/bin/env bash
# Downloads the offline speech models into models/. No root needed.
#   scripts/download_models.sh          what the live mode and the checks need
#   scripts/download_models.sh all      also the other engines of checks/compare_engines.py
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

# fetch_hub <folder in models/> <Hugging Face project> [subfolder]
fetch_hub() {
  local name=$1 project=$2 sub=${3:-} tmp
  [ -f "models/$name/model.bin" ] && { echo "$name: already here"; return; }
  tmp=$(mktemp -d -p models)
  .venv/bin/hf download "$project" ${sub:+--include "$sub/*"} --local-dir "$tmp" > /dev/null &&
    rm -rf "$tmp/.cache" && mkdir -p "models/$name" && cp -r "$tmp/$sub"/* "models/$name/" &&
    echo "$name: downloaded" || { echo "$name: FAILED" >&2; rm -rf "$tmp"; return 1; }
  rm -rf "$tmp"
}

# This one has to be converted first. That needs PyTorch, so it happens in a throwaway environment.
convert_tiny() {
  local name=whisper-tiny-hinglish tmp
  [ -f "models/$name/model.bin" ] && { echo "$name: already here"; return; }
  tmp=$(mktemp -d -p models)
  .venv/bin/hf download "abhishekgautamm/$name" --local-dir "$tmp/source" > /dev/null &&
    /usr/bin/python3 -m venv "$tmp/venv" &&
    "$tmp/venv/bin/pip" -q install torch --index-url https://download.pytorch.org/whl/cpu &&
    "$tmp/venv/bin/pip" -q install transformers ctranslate2 &&
    "$tmp/venv/bin/ct2-transformers-converter" --model "$tmp/source" --output_dir "$tmp/out" \
      --quantization int8 --copy_files preprocessor_config.json &&
    "$tmp/venv/bin/python" -c "from transformers import AutoTokenizer as A; \
A.from_pretrained('$tmp/source').backend_tokenizer.save('$tmp/out/tokenizer.json')" &&
    mv "$tmp/out" "models/$name" &&
    echo "$name: converted" || { echo "$name: FAILED" >&2; rm -rf "$tmp"; return 1; }
  rm -rf "$tmp"
}

# All at once, because the servers limit the speed of each download.
jobs=()
for name in vosk-model-small-en-in-0.4 vosk-model-small-en-us-0.15 vosk-model-small-hi-0.22; do
  fetch $name & jobs+=($!)
done
convert_tiny & jobs+=($!)
if [ "${1:-}" = all ]; then
  fetch_hub whisper-small Systran/faster-whisper-small & jobs+=($!)
  fetch_hub whisper-small-hinglish jatinbishla/whisper-small-hinglish-lora ct2-int8 & jobs+=($!)
fi
status=0
for job in "${jobs[@]}"; do wait "$job" || status=1; done
exit $status
