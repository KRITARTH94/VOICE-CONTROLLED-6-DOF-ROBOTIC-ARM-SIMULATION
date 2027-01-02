# Progress

## Phases 9 to 13: learning (IN PROGRESS)

**Next step:** wait for `training/learn_push.py side 80 --resume` (`logs/learn_push_side.log`), remove the row with `"result": null` from
`trained/push_tries.jsonl`, then `checks/check_push.py side` and `checks/check_adapt.py` with the simulation, then front and cube.
Without the simulation: `training/rl_paths.py`, `checks/check_free_speech.py` (language model), `checks/compare_engines.py`,
`scripts/train_voice.sh --test`. At the end both demos, all checks, fresh clone, report, tag v0.2.

### Phase 9: A neural network that plans the path

- 3 seeds, built into `planner.py`: 99.7% of 300 unseen blocked problems with boxes 10 mm bigger (worst seed 99.3%), 0.5 ms per plan.
  Median movement 1.95 s, "up and over" 3.26 s. With the boxes of another problem only 61.3% are free, so it really looks at them.
- Gazebo, 24 blocked scenes: all done, median 2.78 s against 4.47 s with RRTConnect (62%, target 75%), nothing moved more than 0.02 mm.
  At full speed where there is room 2.02 s. Carrying a cube 10 of 10, 1.87 s against 4.75 s. Random weights: 6 of 6 arrive.
- Requests to Gazebo are repeated up to 4 times; every refused movement and every error of a node is written to `logs/errors/`.

### Phase 10: Learning by doing (PASSED)

- Box to the side, 80 tries, 3 seeds on 10 frozen pushes: 3.7, 2.9 and 3.8 mm (12.1 mm before learning). All tries together on all 20 frozen pushes:
  1.5 mm in the middle, 20 of 20 within 10 mm, none fell, nothing else moved.
- Box back to the arm, 48 tries: 2.1, 2.1, 2.3 mm (10.9 before); check 2.0 mm, 7 of 7. Forward is out of reach (the hand doesn't fit behind the box).
- Cubes, 48 tries: 2.0, 2.9, 1.6 mm (6.8 before); check 1.5 mm, 20 of 20.
- Taught movements: 5 of 5 scenes with the box in the way without "practise", nothing touched. Bigger +35%, smaller -30%, higher +20%, lower -20%,
  faster -23%, slower +39% (target 15%). The first run failed, because the check asked for an end point inside the box (error 009).

### Phase 12: Learning from every command

- `checks/check_learning_over_time.py`, third attempt: 84 of 120 other ways to say it work (70%, target 60%; 32 before). First attempt 51%,
  second 70% but one harmful lesson was accepted. Frozen tests 443 right, 441 before. One lesson takes 1.44 s, 2.84 s at most.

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
- Gripper opens and closes within 0.04 mm. Cubes rest at z = 0.0600.
- Simulation speed without the window: 1.00 and 0.89 of real time in two runs (limit 0.8).
  With the Gazebo window about 0.78; with the window and RViz about 0.4 (no 3D acceleration in this VM).
- A camera picture shows the arm standing correctly on its plate.

## Phase 4: Motion (PASSED)

`motion_node` is the only program that moves the arm. Others send it `ArmCommand` requests.

- Random targets: 30 of 30 within 5 mm, largest error 0.32 mm.
- Straight moves: at most 0.36 mm from the line (limit 2 mm).
- A target inside the table is refused: "That is too low, I would hit the table."
- Pick and place: 5 of 5, largest error 1.59 mm (limit 10 mm).
- Stop: at rest after 0.18 s (limit 0.5 s).

## Phase 5: Voice control (PASSED, except the live microphone test: NOT TESTED)

- Parser: 95 phrases, including 43 pieces of nonsense and near-misses, all give the right result (target 95%).
- WAV files made with espeak-ng (45 commands, 3 voices): the US model understands 130 of 135 (96%, target
  90%), the Indian model 62 of 135 (46%). With the US model there were no wrong actions, and none of the
  45 nonsense recordings moved the arm. The US model is the default.
- With the simulated arm: 12 of 12 end-to-end checks pass, including refusals with a reason,
  "pick up the red cube then put it down on the left" (0.48 mm off) and "stop" (at rest after 0.24 s,
  waiting commands cleared).
- **Live microphone test: not tested.** The microphone does not work in this VM, so on 2026-12-28 it was
  decided to go on with typed commands. How well a real voice is understood is therefore unknown, and
  faster-whisper was not added, because there is no live score to compare. If a microphone works later:
  `python checks/live_microphone.py`.

## Phase 6: Motion path learning (PASSED)

Checked with typed commands. `skill_node` records, copies (DMP), adapts and practises (PI2). Every path
goes through the safety check of `motion_node`. All numbers: `results/summary.md`.

- Copying error: at most 0.0002 rad for the DMP and 0.0008 rad for the moving arm (limit 0.01).
- 10 of 10 new end points reached, all well below 5 mm.
- Obstacle test in Gazebo: the taught path knocks the box more than 20 cm away; the practised path moves
  it by 0.001 mm at most (limit 2 mm).
- 5 random seeds: 35 mm inside the box before practising, 58 to 69 mm clear of it afterwards, in seconds.
- Skills work after a restart; teaching again adds a demonstration; older versions stay in the file.
- Dragging was tested by sending the same message that RViz sends. The handle in the RViz window itself
  has not been looked at or used with a mouse yet.

Problems found on the way:
- Practising first shrank a 20 cm wave to 5 cm, because short paths are cheap. The cost now also contains
  the distance from the taught shape (my addition to the plan), and the wave keeps about 17 cm.
- MoveIt's own detours could brush against a box and move it. Detours now plan around boxes that are
  15 mm bigger, and every plan is checked again in small steps.
- A slider window left over from Phase 2 had been sending made-up joint angles since then. It is gone,
  the programs now warn about a second source, and all checks of Phases 3 to 5 were repeated without it.
- One "stop" took 0.81 s in an early run. The motion node was using a whole CPU core for messages, and the
  slider window was mixed into the measurement. After both were fixed: 0.18 to 0.22 s every time.
- The whole VM sometimes freezes for about 10 s (Ubuntu's own services log it too). The motion node now
  waits longer for an answer and cancels a motion that would start late.

## Phase 7: Demo, results and documentation (PASSED)

- From a clean clone: install of the Python parts and models, build, all tests and checks (50 passed,
  0 failed, live microphone not tested), and the scripted demo without window 3 times in a row,
  27 of 27 steps each time, about 2 minutes per run.
- The scripted demo with the Gazebo window: 27 of 27 steps in 155 s.
- Typing commands with Gazebo and RViz open works, and RViz connects to the drag handle.
- `scripts/install_system.sh` was not run again for the clean clone, because it needs root.

Open: the live microphone, dragging the handle with a real mouse, and whether the spoken replies can be
heard. Nobody has looked at the windows yet either.

## Publishing on GitHub (2026-12-28)

- Private repository `voice-controlled-robotic-arm`. Left out: the project plan, the original zip, `export.log`,
  learned movements, and everything the scripts create.
- New: `requirements.txt`, `docs/how_to_change.md`, `docs/troubleshooting.md`, a picture of the arm.
- The change guides were tried in a copy: a new command, a new pose, a new cube and lower speed limits, with
  unit tests and the motion and pick-and-place checks passing. Swapping the gripper or the robot was not tried.
- Fresh copy from GitHub, following the README without the root script: installed and built, 124 of 124 unit
  tests passed, the speech and learning checks passed (96.3% of commands, 5 of 5 seeds), and the scripted demo
  without windows got 27 of 27 steps right in 127 s. The longer simulation checks were not repeated there.
- After each finished phase from now on: update the README and this file, commit and push.

## Next version, part 1: voice control in Hindi and English (IN PROGRESS)

- 2026-12-29: the GitHub repository is now called `VOICE-CONTROLLED-6-DOF-ROBOTIC-ARM-SIMULATION` (the old one, renamed).
- The microphone works since audio input was enabled in VirtualBox (before that, every sample was 0).

Done and checked:
- **Understanding.** A small text classifier plus word lists for the details. Test set that was never used for
  training: 146 of 150 sentences right (97.3%; English 47, Hindi script 50, mixed 49 of 50 each), 0 wrong
  actions; 0 of 40 unrelated sentences start anything.
- **New actions.** Circle, square, wave, stack, walls, repeat, help. 11 of 11 checks pass in the simulation:
  shapes within 3 mm, stacking 0.9 mm off, walls moved by 0.03 mm at most.
- **Stop words while listening.** At rest 0.4 s after "stop" and 0.7 s after "ruko" (computer voices).
- Simulation speed while listening: 0.96 of real time without the window.

- **Speech recognition with my own voice.** 45 recorded sentences, 15 of each kind (`checks/compare_engines.py`):

| Engine | English | Hindi | Mixed | All 45 | Wrong actions | Typical / longest time |
|---|---|---|---|---|---|---|
| **Vosk, then Whisper tiny (in use)** | 15 | 15 | 14 | **44 (98%)** | 0 | 0.30 / 2.77 s |
| Whisper tiny Hinglish | 13 | 12 | 12 | 37 (82%) | 0 | 0.74 / 1.23 s |
| Vosk, Hindi and English models | 12 | 12 | 7 | 31 (69%) | 0 | 0.16 / 0.99 s |
| Whisper small Hinglish | 8 | 14 | 9 | 31 (69%) | 0 | 3.19 / 6.35 s |
| Whisper small multilingual | 0 | 9 | 4 | 13 (29%) | 3 | 4.20 / 8.55 s |

  None of the four engines alone reached the 85% target. Vosk and Whisper tiny mostly fail at different sentences,
  so the live mode asks Vosk first and Whisper tiny only if Vosk hears no complete command. This combination
  was chosen with the same 45 recordings, so 98% is probably a bit too good. The live test uses new sentences.
- Before the rule "only complete phrases" also held for Hindi, Vosk alone got 38 of 45. But then it made commands
  out of pieces of other talk ("I like the colour red" in Hindi became "red"): 6 of 85 unrelated sentences spoken by
  computer voices started an action. With the rule it is 1 of 85 ("light jala do" is heard as "right jao").
- **Whole chain with my recordings:** 6 of 6 commands understood, first movement 1.2 s after the end of the speech on
  average, 1.8 s at most (limit 3 s). Simulation at 1.00 of real time, without the window.
- After an unplanned shutdown of the VM the same day, nothing was damaged (files, recordings, models, 182 unit tests). The
  whole chain was measured five times again, without the window and with Firefox open. The first run was below the limit: 0.59 of
  real time, 5 of 6 commands understood, 4 moved. Three runs passed: 0.90, 0.82 and 0.80, 6 of 6 each, movement after 2.4 s
  at most. One run gave no result within 100 s, and the reason is not known. The cause of the slow run is not known either.

Not good enough or not tested yet:
- The stop listener hears 5 of 10 computer-made stop words by itself: all English ones and "स्टॉप", but not espeak's
  "रुको". With my voice it heard 2 of 2. In two of three runs it gave no false
  alarm in 153 other sentences, in one run it gave 2. A false alarm only stops the arm.
- The live test in the Gazebo window (`./run_demo.sh --live-test`) has not been done.

- Vosk, one of the four speech engines, understands 120 of 135 English computer-made commands (88.9%). That is
  below the target of 90% (it was 96% with the old, smaller list of commands). No wrong actions, and 0 of 45
  nonsense recordings move the arm. The live mode asks Whisper tiny about the rest.

Problems found on the way:
- Whisper sometimes needed 20 s for one sentence or got stuck. Its waiting threads kept their cores busy, which a
  virtual machine handles badly. `env.sh` now makes them sleep (`OMP_WAIT_POLICY=PASSIVE`).
- The stop listener first knew only stop words, and took 49 of 153 other sentences for one. Now it knows all
  commands, so it can tell them apart.
- The arm knocked over a wall while carrying a cube. The planned path was free, but by only 2 to 4 mm, and the
  arm doesn't follow a path that exactly at full speed. Every travel move now keeps 15 mm from everything if possible.
- The side walls stood where the arm needs to be to reach the cubes behind them. They moved by 4 and 3 cm.
- The whole VM froze for up to 16 s at a time on 2026-12-29. A plain timer stopped at the same moments as the
  simulation, and Ubuntu's log shows processor stalls. Two checks failed in such runs (sentences to movements, and
  learning by voice) and passed when repeated. The cause is probably outside the VM, on the host computer.
- Two simulations at once run at 0.52 and 0.38 of real time instead of 0.82 for one, so the checks
  stay one after another. Downloads also slow the simulation down.

## Differences from the original plan
- The address of the Lyrical install page in the plan returned 404 on 2026-12-28, because the page has
  moved. It was not needed, as the apt sources were already set up. The README has the new address.
- `~/.bashrc` already sources ROS (line 118). Left alone.
- **Speed.** At first the simulation ran at only 0.15 of real time. Waking a thread on another CPU core
  takes about 0.3 ms in this VM and Gazebo does that several times per 1 ms step. Fixes:
  the server gets one core for itself (`voice_arm/cpu.py`), joint angles are sent at 50 Hz, our plugin sends the clock at 50 Hz and
  does the pacing (`ros_link.cpp`), and the window gets 30 updates a second (`scene_throttle.cpp`).
- With the motion and skill nodes running as well, the speed was 0.64 to 0.82 of real time. It varies
  with how busy the host computer is.
- The ROS-Gazebo bridge drops object names, so `ros_link.cpp` also publishes the cube positions.
- The fingers start at 0.035 m, not 0.04. Exactly on the limit they stayed stuck.
- Gazebo's default contact solver let a gripped cube creep about 10 mm. The PGS solver holds it within 0.1 mm.
- A finger commanded exactly to 0 or 0.04 m can stay stuck, so the gripper uses 0.001 to 0.038 m.
- The Indian model does not know "gripper", "centimetre" or "metre", so the parser also accepts "hand" and
  "claw", and the speech engine listens for the spelling "centimeters".
- Skill names avoid "bow" and "stir", which were mistaken for "home" and "faster".
