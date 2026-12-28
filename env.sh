# Source this in every terminal:  source env.sh
# It replaces editing ~/.bashrc.
VOICE_ARM_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export VOICE_ARM_DIR
source /opt/ros/lyrical/setup.bash
[ -f "$VOICE_ARM_DIR/.venv/bin/activate" ] && source "$VOICE_ARM_DIR/.venv/bin/activate"
[ -f "$VOICE_ARM_DIR/install/setup.bash" ] && source "$VOICE_ARM_DIR/install/setup.bash"

export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST  # keep ROS traffic inside this VM
export QT_QPA_PLATFORM=xcb                      # Gazebo and RViz need X11 on a Wayland desktop
