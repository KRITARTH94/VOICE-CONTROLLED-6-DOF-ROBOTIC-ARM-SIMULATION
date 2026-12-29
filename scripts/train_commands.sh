#!/usr/bin/env bash
# Trains the command classifier on data/commands/*.csv again. Takes a few seconds.
cd "$(dirname "$0")/.."
source env.sh
python scripts/train_commands.py "$@"
