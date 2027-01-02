# Troubleshooting

Problems found while building this project in a VirtualBox VM, and their fixes. "Fixed" means that the project
already contains the fix, and it is here so that you know why something looks the way it does.

First look in `logs/`. The simulation writes to `logs/sim.log`, each check to its own file.

## Installing

| Problem | Fix |
|---|---|
| `The ROS 2 Lyrical apt source is missing` | Do step 2 of the installation in the README, then run the script again |
| An old link to the ROS installation page gives "404" | The page has moved: <https://docs.ros.org/en/lyrical/Get-Started/Installation/Ubuntu-Install-Debs.html> |
| `python: command not found` | Run `source env.sh` in that terminal. Ubuntu only has `python3` |
| Nodes can't import `vosk` | Build with `bash scripts/build.sh`, not with plain `colcon build`. The script uses the Python in `.venv`, and the nodes then use it too |
| numpy errors after installing a Python package | ROS needs Ubuntu's own numpy. Delete `.venv` and run `bash scripts/setup_venv.sh`, which keeps that version |
| `... is missing. Run scripts/download_models.sh first.` | Run `bash scripts/download_models.sh` |

## Starting and stopping

| Problem | Fix |
|---|---|
| `A Gazebo server that this script did not start is running` | Two servers at once give false errors. The message shows the process number: `kill` it. The process is called `gz-sim-main`, so `pkill -f "gz sim"` does not find it |
| `Two programs publish /joint_states` | Close other robot programs. Here a forgotten slider window (`ros2 launch voice_arm_description view.launch.py`) had been sending made-up joint angles for hours |
| `The simulation did not get ready in 2 minutes` | Usually the computer is too busy. Close other programs, run `scripts/sim.sh stop` and start again |
| Gazebo or RViz does not open on a Wayland desktop | Fixed: `env.sh` sets `QT_QPA_PLATFORM=xcb` |
| The window flickers or stays black | `export LIBGL_ALWAYS_SOFTWARE=1`, or work without the Gazebo window: `./run_demo.sh --headless --rviz` |
| MoveIt crashed when the program closed | Fixed: `motion_node` ends without the clean-up that crashes |

## Speed

| Problem | Fix |
|---|---|
| The simulation ran at 0.15 of real time | Fixed. Waking a program on another CPU core takes about 0.3 ms in this VM, and Gazebo did that several times per 1 ms step. Now Gazebo has one core for itself (`voice_arm/cpu.py`), joint angles are sent only 50 times a second, and two small plugins send less (`ros_link.cpp`, `scene_throttle.cpp`) |
| Movements are two or three times slower than usual | Something else uses the computer. Even a large download does, because Ubuntu handles it on the core that Gazebo runs on |
| It is slow with windows open | There is no graphics card in the VM. With the Gazebo window it ran at about 0.78 of real time, with Gazebo and RViz at about 0.4. Use `--headless` when you don't need the picture |
| Everything freezes for 2 to 10 seconds | The whole VM is paused, most likely because the host computer is busy. Close programs on the host, and plug a laptop in. The arm waits up to 30 seconds for an answer |
| `The controller did not answer` | Caused by such a freeze. The motion is cancelled, so that it can't start late. Say the command again |

## Moving and gripping

| Problem | Fix |
|---|---|
| A gripped cube crept 10 mm along the fingers | Fixed: the "PGS" contact solver in `worlds/table.sdf` |
| The fingers got stuck fully open or fully closed | Fixed: the gripper stays between 0.001 and 0.038 m, and starts at 0.035 m |
| Controller settings had no effect | Fixed: `sim.launch.py` gives them to the spawner with `--param-file`, because those given to the Gazebo plugin don't arrive |
| Object names were missing in ROS | Fixed: the standard bridge drops them, so `ros_link.cpp` sends `/object_poses` |
| A detour brushed against the box and moved it | Fixed: detours are planned around boxes that are 15 mm bigger, and checked again in small steps |
| "Stop" once took 0.81 s instead of 0.2 s | Fixed: the motion node was busy with sensor messages. They now have a thread of their own (`listener.py`) |

## Speech

| Problem | Fix |
|---|---|
| No microphone in VirtualBox, or only silence | Switch the VM off completely (not just restart it), then Settings > Audio > Enable Audio Input. That solved it here |
| The Indian English Vosk model understood only 46% of the computer-made voices | The US model is used instead (96%) |
| Whisper needs many seconds for a short sentence, or the VM freezes meanwhile | Run `source env.sh` first. It lets waiting threads sleep (`OMP_WAIT_POLICY=PASSIVE`) |
| A model does not know "gripper" or "centimetre" | Fixed: "hand" and "claw" work too, and both spellings of centimetre are listened for |
| "bow" was heard as "home", "stir" as "faster" | Fixed: these are not used as skill names. Keep this in mind when you add one |
| The arm heard its own voice | Fixed: while it speaks, only "stop" is listened to, and it never says that word itself |

## Learning

| Problem | Fix |
|---|---|
| Practising made a 20 cm wave only 5 cm wide | Fixed: the cost also counts the distance from the taught shape. The wave stays about 17 cm wide |
| Practising did not get better | Fixed: the penalty for jerky movements was too strong, and the random changes had the wrong size |
| The estimated distance to a box was 13 mm wrong at the fingertips | Fixed: the corners of all parts are always among the sample points |
| A recording ended up to 2 mm early | Fixed: "save it" waits until the arm stands still |
| `That path would hit something.` | This is the safety check, not a fault. Say "practise ..." or take the object away |

## Learning from you, and free speech

| Problem | Fix |
|---|---|
| It learned something wrong | Say "galat" or "wrong", then say it right. Or delete the line in `memory/sentences.jsonl` and start again. "Forget my data" deletes everything |
| `I did not learn that, because then I would forget other things.` | The lesson would have made a known sentence worse. Use other words, or make a command of your own: "when I say ..., ..." |
| `I work without the language model.` | The file `models/qwen3.5-2b/model.gguf` is missing. Run `bash scripts/download_models.sh` (1.3 GB), or ignore it: all other sentences work |
| The language model is slow or the computer is small | Start with `ros2 run voice_arm voice_node --no-llm` |
| `That path would hit something.` for every push | Fixed: MoveIt saw the box at its old place, and with little tilt the last arm link touched it first ([decisions](decisions.md)) |
| Every movement was refused after the arm had stopped at a joint limit | Fixed, see [error 008](errors/008-stuck-at-a-joint-limit.md) |
| `The controller did not answer` for every movement, or the simulation never gets ready and `logs/sim.log` has only 7 lines | Fixed: ROS no longer uses shared memory (`config/fastdds.xml`), because killed programs left broken files there ([005](errors/005-stale-shared-memory.md), [011](errors/011-half-made-shared-memory.md)). Other ROS programs on the computer can still be blocked by such a file; a restart of the computer removes it |

All errors that came up since phase 9, with cause and proof, are in [errors/](errors/README.md).

## The original robot model

The SolidWorks export had seven faults, for example an arm hanging upside down and only five moving joints. They are
listed with their fixes in [how_it_works.md](how_it_works.md#1-the-robot-model-and-what-was-wrong-with-it).
