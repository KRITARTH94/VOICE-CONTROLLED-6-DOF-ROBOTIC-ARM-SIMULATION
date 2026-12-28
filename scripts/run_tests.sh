#!/usr/bin/env bash
# Runs the tests that need no simulation. Extra arguments go to pytest.
cd "$(dirname "$0")/.."
source env.sh
python -m pytest -q src/voice_arm/test "$@"
