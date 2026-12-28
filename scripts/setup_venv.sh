#!/usr/bin/env bash
# Creates .venv for the speech packages. No root needed.
set -euo pipefail
cd "$(dirname "$0")/.."

# --system-site-packages keeps ROS (rclpy, moveit) and the system numpy visible.
[ -x .venv/bin/python ] || /usr/bin/python3 -m venv --system-site-packages .venv

# Pin numpy to the system version, because ROS was compiled against it.
constraints=$(mktemp); trap 'rm -f "$constraints"' EXIT
/usr/bin/python3 -c 'import numpy; print(f"numpy=={numpy.__version__}")' > "$constraints"
.venv/bin/pip install -c "$constraints" vosk==0.3.45 sounddevice

touch .venv/COLCON_IGNORE   # colcon must not search the venv for packages
