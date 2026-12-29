# Source this in every terminal:  source env.sh
# It replaces editing ~/.bashrc.
VOICE_ARM_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export VOICE_ARM_DIR
source /opt/ros/lyrical/setup.bash
[ -f "$VOICE_ARM_DIR/.venv/bin/activate" ] && source "$VOICE_ARM_DIR/.venv/bin/activate"
[ -f "$VOICE_ARM_DIR/install/setup.bash" ] && source "$VOICE_ARM_DIR/install/setup.bash"

export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST  # keep ROS traffic inside this VM
export QT_QPA_PLATFORM=xcb                      # Gazebo and RViz need X11 on a Wayland desktop
# Threads that wait must sleep. By default they keep their core busy, and in a virtual machine
# that can block the whole computer for many seconds.
export OMP_WAIT_POLICY=PASSIVE OPENBLAS_NUM_THREADS=1
