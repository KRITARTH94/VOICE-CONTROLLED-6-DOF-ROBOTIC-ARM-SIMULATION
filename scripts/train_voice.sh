#!/usr/bin/env bash
# Fine-tunes the speech recognition on your voice, once there are 100 confirmed recordings in memory/sounds.
#   scripts/train_voice.sh           keeps the result only if it is better on recordings that it did not learn from
#   scripts/train_voice.sh --test    tries all of this with computer voices, in a temporary folder
cd "$(dirname "$0")/.."
source env.sh               # before "set -u", because the setup file of ROS uses unset variables
set -euo pipefail
python -c 'import torch, transformers' 2> /dev/null || scripts/setup_venv.sh train
if [ ! -d models/whisper-tiny-hinglish-source ]; then
  .venv/bin/hf download abhishekgautamm/whisper-tiny-hinglish --local-dir models/whisper-tiny-hinglish-source > /dev/null
fi
if [ "${1:-}" = --test ]; then
  folder=$(mktemp -d); trap 'rm -rf "$folder"' EXIT
  python training/computer_voice.py "$folder/sounds" 150
  python training/train_voice.py --sounds "$folder/sounds" --out "$folder/model" --seeds 3 --report train_voice_computer
else
  python training/train_voice.py "$@"
fi
