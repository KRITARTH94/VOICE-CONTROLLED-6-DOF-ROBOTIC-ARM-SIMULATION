# Source this in every terminal:  source env.sh
# It replaces editing ~/.bashrc.
VOICE_ARM_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export VOICE_ARM_DIR
source /opt/ros/lyrical/setup.bash
[ -f "$VOICE_ARM_DIR/.venv/bin/activate" ] && source "$VOICE_ARM_DIR/.venv/bin/activate"
[ -f "$VOICE_ARM_DIR/install/setup.bash" ] && source "$VOICE_ARM_DIR/install/setup.bash"

# Keep ROS traffic inside this computer: UDP on 127.0.0.1, set in config/fastdds.xml. The range must be SYSTEM_DEFAULT,
# because LOCALHOST would switch shared memory on again.
export ROS_AUTOMATIC_DISCOVERY_RANGE=SYSTEM_DEFAULT
export FASTDDS_DEFAULT_PROFILES_FILE="$VOICE_ARM_DIR/config/fastdds.xml"
export QT_QPA_PLATFORM=xcb                      # Gazebo and RViz need X11 on a Wayland desktop
# Threads that wait must sleep. By default they keep their core busy, and in a virtual machine
# that can block the whole computer for many seconds.
export OMP_WAIT_POLICY=PASSIVE OPENBLAS_NUM_THREADS=1
