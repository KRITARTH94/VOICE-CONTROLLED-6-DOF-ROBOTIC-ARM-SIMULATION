#!/usr/bin/env bash
# Installs every system package the project needs. Run once:  sudo bash scripts/install_system.sh
# This is the only script that needs root. It adds packages and removes nothing.
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "Please run with sudo: sudo bash $0" >&2; exit 1
fi
. /etc/os-release
if [ "${VERSION_ID}" != "26.04" ]; then
  echo "This project needs Ubuntu 26.04 (ROS 2 Lyrical); this is ${VERSION_ID}." >&2; exit 1
fi

apt-get update

# The ROS apt source must already be set up; stop with a clear message if it isn't.
if ! apt-cache show ros-lyrical-desktop >/dev/null 2>&1; then
  echo "The ROS 2 Lyrical apt source is missing. Add it by following the 'Ubuntu (deb packages)'" >&2
  echo "installation page on https://docs.ros.org for Lyrical, then run this script again." >&2
  exit 1
fi

packages=(
  # ROS 2, MoveIt, Gazebo bridge and controllers
  ros-lyrical-desktop ros-dev-tools
  ros-lyrical-moveit ros-lyrical-moveit-py
  ros-lyrical-ros-gz ros-lyrical-gz-ros2-control
  ros-lyrical-ros2-control ros-lyrical-ros2-controllers
  ros-lyrical-xacro ros-lyrical-joint-state-publisher-gui
  # graphics check, sound, speech output
  mesa-utils alsa-utils pipewire-alsa libportaudio2 espeak-ng
  # Python
  python3-venv python3-scipy python3-matplotlib python3-pytest
  # tools: version control, check_urdf, unpacking the speech models
  git liburdfdom-tools unzip curl
)
# --no-remove: stop instead of removing anything that is already installed.
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-remove "${packages[@]}"

echo
echo "All system packages are installed."
