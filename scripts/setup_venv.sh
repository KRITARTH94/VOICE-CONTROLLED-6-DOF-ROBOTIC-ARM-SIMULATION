#!/usr/bin/env bash
# Creates .venv for the Python packages. No root needed.
#   scripts/setup_venv.sh          what the robot programs need (requirements.txt)
#   scripts/setup_venv.sh train    also PyTorch and Typst, for training and the report
set -euo pipefail
cd "$(dirname "$0")/.."

# --system-site-packages keeps ROS (rclpy, moveit) and the system numpy visible.
[ -x .venv/bin/python ] || /usr/bin/python3 -m venv --system-site-packages .venv

# Pin numpy to the system version, because ROS was compiled against it.
constraints=$(mktemp); trap 'rm -f "$constraints"' EXIT
/usr/bin/python3 -c 'import numpy; print(f"numpy=={numpy.__version__}")' > "$constraints"
.venv/bin/pip install -c "$constraints" -r requirements.txt
[ "${1:-}" != train ] || .venv/bin/pip install -c "$constraints" -r requirements-train.txt

touch .venv/COLCON_IGNORE   # colcon must not search the venv for packages
