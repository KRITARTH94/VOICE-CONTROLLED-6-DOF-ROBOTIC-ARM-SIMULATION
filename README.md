# Simulation-Based Voice-Controlled and Motion Path Learning 6-DOF Robotic Arm

![The arm in Gazebo, holding the red cube](docs/images/arm.png)

A simulated robot arm (my own SolidWorks design) that follows spoken or typed commands.

- It understands sentences such as *pick up the red cube then put it down on the left*.
- It refuses what is not safe, and says why.
- It learns a movement from one demonstration, repeats it, and ends it somewhere else on request.
- It practises a movement by trial and error until it finds its own way around an obstacle.

Built with ROS 2 Lyrical, Gazebo Jetty, MoveIt 2, Vosk and Whisper (offline speech recognition), on Ubuntu 26.04.
Everything runs in simulation. There is no real arm yet.

## Status

| Phase | Done? | Measured result |
|---|---|---|
| 1 Computer check and installation | Yes | All parts found; Gazebo 10.7.0 |
| 2 Corrected robot model | Yes | Tool within 0.43 mm in four known poses (limit 1 mm) |
| 3 Gazebo simulation | Yes | Holds still within 0.00001 rad; runs at 1.00 of real time without other programs |
| 4 Motion and pick and place | Yes | 30 of 30 random targets, at most 0.32 mm off; 5 of 5 cubes placed, at most 1.59 mm off; at rest 0.18 s after "stop" |
| 5 Voice control | **Partly** | Computer-made voices: 120 of 135 commands understood by Vosk (88.9%, target 90%), none of 45 nonsense sentences moved the arm. For my real voice see phase 8 |
| 6 Learning movements | Yes, **except dragging with a mouse** | Copies a movement within 0.0008 rad; 10 of 10 new end points, at most 0.16 mm off; the practised path leaves the box alone (0.000 mm), the taught path knocks it 259 mm away. The RViz drag handle was only tested with a simulated mouse message |
| 7 Demo, results, documentation | Yes | Scripted demo: 3 of 3 runs, 27 of 27 steps each |
| 8 Hindi and English, live listening | **In progress** | Typed test sentences: 146 of 150 right (97.3%), 0 wrong actions; 0 of 40 unrelated sentences start anything. My voice, 45 recordings: 44 right (98%), 0 wrong actions; the arm starts 1.2 to 1.5 s after the end of the sentence on average, 2.4 s at most. **Live test: not done yet** |

**Unfinished or not tested**
- The live test: 20 new sentences spoken in front of the Gazebo window (`./run_demo.sh --live-test`).
- Speech recognition has only been measured with one person's voice.
- Dragging the handle in RViz with a real mouse.
- Nobody has confirmed yet that the spoken replies can be heard and that the windows look right.
- `scripts/install_system.sh` has run on one computer only, on which ROS was already installed.

Every number is in [results/summary.md](results/summary.md), and the history in [PROGRESS.md](PROGRESS.md).

## Install on a new Ubuntu 26.04 computer

It was built on a virtual machine with 8 CPU cores and 13 GB of RAM. Smaller computers have not been tried.

**1. Get the project.**

```bash
sudo apt update && sudo apt install -y git curl
git clone https://github.com/KRITARTH94/VOICE-CONTROLLED-6-DOF-ROBOTIC-ARM-SIMULATION.git
cd VOICE-CONTROLLED-6-DOF-ROBOTIC-ARM-SIMULATION
```

**2. Tell Ubuntu where to find ROS 2.** Skip this if ROS 2 Lyrical is already installed. These commands
come from the [ROS installation page](https://docs.ros.org/en/lyrical/Get-Started/Installation/Ubuntu-Install-Debs.html).

```bash
sudo apt install -y software-properties-common
sudo add-apt-repository -y universe
export ROS_APT_SOURCE_VERSION=$(curl -fsSL -o /dev/null -w '%{url_effective}' https://github.com/ros-infrastructure/ros-apt-source/releases/latest | awk -F/ '{print $NF}')
curl -L -o /tmp/ros2-apt-source.deb "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ROS_APT_SOURCE_VERSION}/ros2-apt-source_${ROS_APT_SOURCE_VERSION}.$(. /etc/os-release && echo ${UBUNTU_CODENAME})_all.deb"
sudo dpkg -i /tmp/ros2-apt-source.deb
```

**3. Install and build the project.** Only the first script needs root.

```bash
sudo bash scripts/install_system.sh    # ROS, Gazebo, MoveIt, espeak-ng and so on
bash scripts/setup_venv.sh             # Python environment with the packages in requirements.txt
bash scripts/download_models.sh        # the offline speech models, about 400 MB
bash scripts/build.sh
```

**4. Check it.**

```bash
scripts/run_tests.sh                   # less than a minute, no simulation needed
```

## Run

```bash
./run_demo.sh                          # Gazebo window, microphone and keyboard
./run_demo.sh --no-mic                 # keyboard only
./run_demo.sh --no-mic --scripted      # a demo of 2 to 3 minutes that plays by itself
./run_demo.sh --headless               # without the Gazebo window (faster)
./run_demo.sh --rviz                   # also RViz, to teach by dragging
./run_demo.sh --quiet                  # no spoken replies
```

The options can be combined. Type a command and press Enter. Ctrl+C closes everything.

For your own terminal: `source env.sh`. Useful extras while the demo runs:

| Command | Purpose |
|---|---|
| `python demo/box.py add` / `python demo/box.py remove` | stand a loose box in the way (move the green cube first) |
| `ros2 topic pub --once /voice/text std_msgs/msg/String "{data: go home}"` | send a sentence from a program |
| `ros2 run voice_arm voice_node --wav file.wav` | recognise a recording |

**Microphone in VirtualBox:** switch the VM off, then Settings > Audio > Enable Audio Input. Then
`./run_demo.sh --live-test` shows 20 sentences to say and gives a score.

## Voice commands

| Say | What happens |
|---|---|
| go home / stand up | named poses |
| move left, right, forward, back, up, down (ten centimetres) | straight line; 5 cm if you give no distance. Millimetres and metres can be typed too |
| turn the base left / right (thirty degrees) | one joint; 10 degrees if you give no angle |
| turn the forearm or hand left / right | |
| turn the shoulder, elbow or wrist up / down | |
| turn joint one ... joint six ... | the same joints by number |
| open / close the gripper (or hand, claw) | |
| pick up the red / green / blue cube | also "grab" and "take" |
| put it down (on the left / on the right / in the middle) | without a place: straight below |
| faster / slower | speed of all movements except learned ones |
| learn wave | start a lesson; then move the arm with other commands or the RViz handle |
| save it / forget it | end the lesson and keep it, or throw it away |
| do wave | repeat it |
| do wave at the blue cube | same shape, ends 10 cm above the cube |
| practise wave | improve it by trial and error, around whatever stands on the table |
| stack the red cube on the blue cube | |
| draw a circle / a square, wave | in the air |
| add a wall in the middle / on the left / on the right, remove the wall | a wall on the table |
| do that again, what can you do | |
| **stop** | always works, also during a movement; forgets waiting commands |

Join two commands with "then": *pick up the red cube then put it down on the left*. Learning commands
(learn, save it, forget it) must be said one at a time.

The same works in Hindi, in both scripts, and mixed: *लाल डिब्बा उठाओ*, *laal cube uthao phir beech mein rakho*,
*das centimetre upar jao*, *base ko left ghumao*, *beech mein deewar lagao*, *deewar hatao*, *kya kar sakte ho*, *ruko*.

Skill names: wave, circle, square, dance, salute, pour, swing, reach, push, shake, sweep, paint, greet,
draw, spiral. Skills are kept in `skills/` on your computer and survive a restart. They are not on GitHub.

**Teach by dragging:** start with `--rviz`, say or type "learn reach", drag the arrows and rings around the
gripper in RViz (tool *Interact*) and let go: the arm follows. Then "save it".

## What each folder contains

| Folder | Content |
|---|---|
| `src/voice_arm_description` | corrected robot model |
| `src/voice_arm_sim` | Gazebo world, controllers, two small plugins |
| `src/voice_arm_moveit` | MoveIt settings |
| `src/voice_arm_interfaces` | the one action that all parts use |
| `src/voice_arm` | motion, voice and learning (Python), with tests |
| `scripts/` | install, build, test, start and stop |
| `checks/` | measurements with and without the simulation |
| `results/` | their data, plots and tables |
| `demo/` | the scripted demo and the loose box |
| `docs/` | the explanations below |
| `reference/` | the original SolidWorks export, unchanged (its log file is left out) |

These are made on your computer and are not on GitHub: `.venv/`, `build/`, `install/`, `log/`, `logs/`,
`models/`, `skills/`.

## Read more

- [docs/how_it_works.md](docs/how_it_works.md): what each part does and how the parts connect
- [docs/how_to_change.md](docs/how_to_change.md): add a command, a pose or an object, change speeds, save your change
- [docs/troubleshooting.md](docs/troubleshooting.md): problems that came up, and their fixes

![Practising a way around a box](results/obstacle_paths.png)

## Tests

```bash
scripts/run_tests.sh                   # unit tests
scripts/run_checks.sh offline          # everything without simulation, 1 to 2 minutes
scripts/run_checks.sh sim              # everything with simulation, about 15 minutes
scripts/run_checks.sh demo             # the scripted demo 3 times in a row, about 8 minutes
```

`run_checks.sh` writes its measurements to `results/`, so git shows these files as changed afterwards.
The table it prints also counts saved results of checks that did not run this time.

## License

Copyright 2026 KRITARTH94. Licensed under the [Apache License 2.0](LICENSE).
