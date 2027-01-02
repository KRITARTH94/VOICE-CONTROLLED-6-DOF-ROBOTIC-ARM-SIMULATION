#!/usr/bin/env bash
# Your own 30 sentences: type or say them, tell the program what you meant, and see the score. Nothing moves.
#   scripts/my_sentences.sh            type them
#   scripts/my_sentences.sh --speak    say them into the microphone
#   scripts/my_sentences.sh --no-llm   without the language model
cd "$(dirname "$0")/.."
source env.sh
exec python scripts/my_sentences.py "$@"
