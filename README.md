# Voice-controlled 6-DOF robot arm that learns movements

A simulated robot arm (my own SolidWorks design) that follows spoken or typed commands, and that learns a
movement from one demonstration. It can repeat the movement, end it somewhere else, and practise it until
it finds its own way around an obstacle.

Built with ROS 2 Lyrical, Gazebo Jetty (10.x), MoveIt 2 and Vosk, on Ubuntu 26.04.

![Practising a way around a box](results/obstacle_paths.png)

## Install

```bash
sudo bash scripts/install_system.sh    # ROS packages, espeak-ng and so on
bash scripts/setup_venv.sh             # Python environment with the speech engine
bash scripts/download_models.sh        # two offline speech models, about 80 MB
bash scripts/build.sh
```

## Run

```bash
./run_demo.sh                          # Gazebo window, microphone and keyboard
./run_demo.sh --no-mic                 # keyboard only
./run_demo.sh --no-mic --scripted      # a demo of about 3 minutes that plays by itself
./run_demo.sh --headless               # without the Gazebo window (faster)
./run_demo.sh --rviz                   # also RViz, to teach by dragging
```

Type a command and press Enter. Ctrl+C closes everything.

For your own terminal: `source env.sh`. Useful extras while the demo runs:

| Command | Purpose |
|---|---|
| `python demo/box.py add` / `remove` | stand a loose box in the way (move the green cube first) |
| `ros2 topic pub --once /voice/text std_msgs/String "{data: go home}"` | send a sentence from a program |
| `ros2 run voice_arm voice_node --wav file.wav` | recognise a recording |

**Microphone in VirtualBox:** switch the VM off, then Settings > Audio > Enable Audio Input. Test it with
`python checks/live_microphone.py`. It has not been tested with a real voice yet, because the microphone
did not work in the VM this was built in.

## Voice commands

| Say | What happens |
|---|---|
| go home / stand up | named poses |
| move left, right, forward, back, up, down (ten centimetres) | straight line; 5 cm if you give no distance |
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
| **stop** | always works, also during a movement; forgets waiting commands |

Join two commands with "then": *pick up the red cube then put it down on the left*.

Skill names: wave, circle, square, dance, salute, pour, swing, reach, push, shake, sweep, paint, greet,
draw, spiral. Skills are kept in `skills/` and survive a restart.

**Teach by dragging:** start with `--rviz`, say or type "learn reach", drag the arrows and rings around the
gripper in RViz (tool *Interact*) and let go: the arm follows. Then "save it".

## How the parts fit together

```mermaid
flowchart LR
  mic[Microphone, WAV<br>or keyboard] --> voice[voice_node<br>speech, parser, replies]
  voice -->|/arm/command, /arm/stop| motion[motion_node<br>MoveIt, safety checks]
  voice -->|/skills/command| skill[skill_node<br>DMP and PI2]
  skill -->|check or run a path| motion
  rviz[Drag handle in RViz] --> motion
  motion -->|trajectories| gazebo[Gazebo<br>arm, cubes, controllers]
  gazebo -->|joint angles, object positions| motion
  gazebo -->|joint angles, object positions| skill
  skill <--> files[(skills/*.json)]
```

Only `motion_node` moves the arm, so every movement passes the same safety checks.
[docs/how_it_works.md](docs/how_it_works.md) explains each part in simple words.

| Folder | Content |
|---|---|
| `src/voice_arm_description` | corrected robot model |
| `src/voice_arm_sim` | Gazebo world, controllers, two small plugins |
| `src/voice_arm_moveit` | MoveIt settings |
| `src/voice_arm_interfaces` | the one action that all parts use |
| `src/voice_arm` | motion, voice and learning (Python), with tests |
| `checks/`, `results/` | measurements, and their data, plots and tables |
| `demo/` | the scripted demo |
| `reference/` | the original SolidWorks export, unchanged |

## Tests and results

```bash
scripts/run_tests.sh                   # unit tests
scripts/run_checks.sh offline          # everything without simulation, 1 minute
scripts/run_checks.sh sim              # everything with simulation, about 15 minutes
scripts/run_checks.sh demo             # the scripted demo 3 times in a row
```

All measured numbers: [results/summary.md](results/summary.md).

## If something goes wrong

- *"A Gazebo server that this script did not start is running"*: close it, or `kill` the process it names.
- *"Two programs publish /joint_states"*: close other robot programs, such as the slider window of
  `ros2 launch voice_arm_description view.launch.py`.
- The Gazebo window is slow or flickers: `export LIBGL_ALWAYS_SOFTWARE=1`, or use `--headless --rviz`.
- Everything is written to `logs/`; the simulation to `logs/sim.log`.
