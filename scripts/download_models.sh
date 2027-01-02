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

# fetch_files <folder in models/> <Hugging Face project> <version> <file[=new name]>...
fetch_files() {
  local name=$1 project=$2 version=$3 tmp file; shift 3
  [ -d "models/$name" ] && { echo "$name: already here"; return; }
  tmp=$(mktemp -d -p models)
  mkdir "$tmp/out"
  for file in "$@"; do
    curl -fsSL --retry 3 -o "$tmp/out/${file#*=}" "https://huggingface.co/$project/resolve/$version/${file%%=*}" ||
      { echo "$name: FAILED" >&2; rm -rf "$tmp"; return 1; }
  done
  mv "$tmp/out" "models/$name" && echo "$name: downloaded"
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
# For free speech: the small language model (1.3 GB). Everything else works without it.
fetch_files qwen3.5-2b unsloth/Qwen3.5-2B-GGUF f6d5376be1edb4d416d56da11e5397a961aca8ae \
  Qwen3.5-2B-Q4_K_M.gguf=model.gguf & jobs+=($!)
# The recogniser for everything that Vosk doesn't know (0.7 GB). Without it, the small Whisper does this.
fetch_files svarupa DewaCodes/svarupa-asr-0.6b-v1-sherpa-onnx-int8 35cd497f7c4c376a49a6ae8df908d3035d145d82 \
  encoder.int8.onnx decoder.int8.onnx joiner.int8.onnx tokens.txt & jobs+=($!)
if [ "${1:-}" = all ]; then
  fetch_hub whisper-small Systran/faster-whisper-small & jobs+=($!)
  fetch_hub whisper-small-hinglish jatinbishla/whisper-small-hinglish-lora ct2-int8 & jobs+=($!)
  # only for training/train_intent.py
  fetch_files e5-small intfloat/multilingual-e5-small 614241f622f53c4eeff9890bdc4f31cfecc418b3 \
    onnx/model_qint8_avx512_vnni.onnx=model.onnx onnx/tokenizer.json=tokenizer.json & jobs+=($!)
  for file in cached_decode.onnx encode.onnx preprocess.onnx tokens.txt uncached_decode.onnx; do shruti+=("hi/sherpa-onnx/$file=$file"); done
  fetch_files shruti-hi udgamlabs/Shruti-ONNX a15d53d46583a36213432797e4f5318d9f552437 "${shruti[@]}" & jobs+=($!)
fi
status=0
for job in "${jobs[@]}"; do wait "$job" || status=1; done
exit $status
