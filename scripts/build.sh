#!/usr/bin/env bash
# Builds the workspace. Extra arguments go to colcon.
cd "$(dirname "$0")/.."
source env.sh
# Run colcon with the venv's Python: installed nodes then start with it too and can import vosk.
python "$(command -v colcon)" build --base-paths src --symlink-install --event-handlers console_direct- "$@"
