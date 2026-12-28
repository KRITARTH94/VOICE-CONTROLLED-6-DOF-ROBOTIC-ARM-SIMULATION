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
| Microphone | capture device listed (Intel ICH, card 0 device 0), but it does not work in this VM |
| Gazebo | 10.7.0 |

Check result: `gz sim --versions` prints 10.7.0; `moveit_py`, `gz_ros2_control` and `ros_gz_sim` are found;
the venv Python 3.14 imports `rclpy`, `moveit`, `vosk` and `sounddevice` together, still using the system numpy 2.3.5.

## Phase 2: Robot model (PASSED)

- `voice_arm_description` holds the corrected xacro model. 9 automated tests pass.
- Four known poses: tcp errors 0.25, 0.25, 0.43 and 0.34 mm (limit 1 mm). All six axis directions match.
- `check_urdf` passes; 6 revolute and 2 finger joints.

## Phase 3: Gazebo simulation (PASSED)

- Holding `home` for 10 s: drift below 0.00001 rad. Every joint alone ends within 0.00001 rad.
- Gripper opens and closes within 0.01 mm. Cubes rest at z = 0.0600.
- Simulation speed without the window: 1.00 and 0.89 of real time in two runs (limit 0.8).
  With the Gazebo window about 0.78; with the window and RViz about 0.4 (no 3D acceleration in this VM).
- A camera picture shows the arm standing correctly on its plate.

## Phase 4: Motion (PASSED)

`motion_node` is the only program that moves the arm. Others send it `ArmCommand` requests.

- Random targets: 30 of 30 within 5 mm, largest error 0.24 mm.
- Straight moves: at most 0.35 mm from the line (limit 2 mm).
- A target inside the table is refused: "That is too low, I would hit the table."
- Pick and place: 5 of 5, largest error 0.28 mm (limit 10 mm).
- Stop: at rest after 0.18 s (limit 0.5 s).

## Phase 5: Voice control (PASSED, except the live microphone test: NOT TESTED)

- Parser: 95 phrases, including 43 pieces of nonsense and near-misses, all give the right result (target 95%).
- WAV files made with espeak-ng (45 commands, 3 voices): the US model understands 129 of 135 (96%, target
  90%), the Indian model 62 of 135 (46%). With the US model there were no wrong actions, and none of the
  45 nonsense recordings moved the arm. The US model is the default.
- With the simulated arm: 12 of 12 end-to-end checks pass, including refusals with a reason,
  "pick up the red cube then put it down on the left" (0.21 mm off) and "stop" (at rest after 0.23 s,
  waiting commands cleared).
- **Live microphone test: not tested.** The microphone does not work in this VM, so on 2026-12-28 it was
  decided to go on with typed commands. How well a real voice is understood is therefore unknown, and
  faster-whisper was not added, because there is no live score to compare. If a microphone works later:
  `python checks/live_microphone.py`.

## Differences from PROMPT.md
- The Lyrical install page address in PROMPT.md returned 404 on 2026-12-28. It was not needed,
  because the apt sources were already set up.
- `~/.bashrc` already sources ROS (line 118). Left alone.
- **Speed.** At first the simulation ran at only 0.15 of real time. Waking a thread on another CPU core
  takes about 0.3 ms in this VM and Gazebo does that several times per 1 ms step. Fixes:
  the server gets one core for itself (`voice_arm/cpu.py`), our plugin sends the clock at 100 Hz and
  does the pacing (`ros_link.cpp`), and the window gets 30 updates a second (`scene_throttle.cpp`).
- The ROS-Gazebo bridge drops object names, so `ros_link.cpp` also publishes the cube positions.
- The fingers start at 0.035 m, not 0.04. Exactly on the limit they stayed stuck.
- Gazebo's default contact solver let a gripped cube creep about 10 mm. The PGS solver holds it within 0.1 mm.
- A finger commanded exactly to 0 or 0.04 m can stay stuck, so the gripper uses 0.001 to 0.038 m.
- The Indian model does not know "gripper", "centimetre" or "metre", so the parser also accepts "hand" and
  "claw", and the speech engine listens for the spelling "centimeters".
- Skill names avoid "bow" and "stir", which were mistaken for "home" and "faster".
