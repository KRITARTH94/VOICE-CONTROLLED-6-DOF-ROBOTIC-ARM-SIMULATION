# Progress

## Phase 1: Check the VM and install (PASSED)

| Item | Found |
|---|---|
| OS | Ubuntu 26.04.1 LTS, kernel 7.0.0-56 |
| Hypervisor | VirtualBox (`systemd-detect-virt`: oracle) |
| CPU | 8 cores, AMD Ryzen 7 260 |
| RAM | 13 GB, no swap |
| Free disk | 81 GB |
| Graphics | VMware SVGA II adapter; renderer llvmpipe (software only, no 3D acceleration) |
| Microphone | capture device present (Intel ICH, card 0 device 0); not yet tested with sound |
| Gazebo | 10.7.0 |

Check result: `gz sim --versions` prints 10.7.0; `moveit_py`, `gz_ros2_control` and `ros_gz_sim` are found;
the venv Python 3.14 imports `rclpy`, `moveit`, `vosk` and `sounddevice` together, still using the system numpy 2.3.5.

## Differences from PROMPT.md
- The Lyrical install page address in PROMPT.md returned 404 on 2026-12-28. It was not needed,
  because the apt sources were already set up.
- `~/.bashrc` already sources ROS (line 118). Left alone.
