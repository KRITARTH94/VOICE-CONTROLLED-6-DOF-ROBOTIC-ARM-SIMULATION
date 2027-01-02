# Simulation-Based Voice-Controlled and Motion Path Learning 6-DOF Robotic Arm

![The arm in Gazebo, holding the red cube](docs/images/arm.png)

A simulated robot arm (my own SolidWorks design) that follows spoken or typed commands.

- It understands sentences such as *pick up the red cube then put it down on the left*.
- It refuses what is not safe, and says why.
- It learns a movement from one demonstration, repeats it, and ends it somewhere else on request.
- It practises a movement by trial and error until it finds its own way around an obstacle.
- A small neural network plans quick ways around obstacles, and MoveIt checks every one of them.
- It learns by practice how to push a box that is too wide for its hand.
- It understands free sentences in Hindi, English and a mix, and learns from every misunderstanding.

Built with ROS 2 Lyrical, Gazebo Jetty, MoveIt 2, Vosk, Svarupa and Whisper (offline speech recognition), on Ubuntu 26.04.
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
| 8 Hindi and English, live listening | **In progress** | Typed test sentences: 146 of 150 right (97.3%), 0 wrong actions; 0 of 40 unrelated sentences start anything. My voice, 45 recordings: 45 right (100%), 0 wrong actions; the arm starts 1.1 s after the end of the sentence (median), 1.8 s at most. **Live test: not done yet** |
| 9 Network that plans paths | Yes | Alone it solves 99.7% of 300 unseen blocked problems with boxes 10 mm bigger (target 97%). In Gazebo 24 of 24 blocked scenes and 10 of 10 with a cube in the hand; median time 62% of RRTConnect's (target 75%) |
| 10 Learning by doing | Yes | 20 new pushes of the box to the side: median error 1.5 mm (target 6), 20 of 20 within 10 mm, none fell. Back to the arm 2.0 mm (7 of 7), cubes 1.5 mm (20 of 20). Forward is out of reach. Taught movements: 5 of 5 scenes with the box in the way, and all six words change them by 19 to 39% (target 15%) |
| 11 Free speech | Yes | New sentences in everyday words: 48 of 48 right, 0 wrong; for the new abilities 21 of 22; 150 more 95% right, 2% wrong; 1 of 60 unrelated ones starts something. The language model answers in 5.1 s (median, 7.4 s at most) while the simulation runs at 0.95 of real time |
| 12 Learning from every command | Yes, **except training on my real voice** | After the lessons 92 of 120 other ways to say it work (77%, target 60%), 43 before; 5 start something wrong, 2 before; no frozen test got worse; one lesson takes 1.7 s at most; 3 of 3 harmful corrections refused. Training the recogniser: 66% wrong words before, 33% after, with computer voices only |
| 13 Everything together | In progress | |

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
bash scripts/download_models.sh        # the offline speech and language models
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
./run_demo.sh --no-mic --scripted      # a demo of about 4 minutes that plays by itself: free sentences and learning
./run_demo.sh --no-mic --basics        # the older demo: the basic commands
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

**"Stop" and "ruko" always work**, also during a movement, and forget waiting commands.

<!-- made by scripts/make_command_table.py -->
| What it does | English | Hindi |
|---|---|---|
| go to a pose: home, standing upright, or where it was before | go home / stand up / go back to where you were | घर जाओ / seedhe khade ho jao / pehle wali jagah pe jao |
| move the hand in a straight line, also in two directions at once | move left ten centimetres / go up a bit / move up and left at the same time | दस सेंटीमीटर ऊपर जाओ / thoda left jao / upar aur left ek saath jao |
| turn one joint. base, forearm and hand turn left or right; shoulder, elbow and wrist up or down | turn the base left thirty degrees / bend the elbow up | बेस को बाएँ तीस डिग्री घुमाओ / kalai ko neeche modo |
| open or close the hand | open the gripper / close your hand | हाथ खोलो / gripper band karo |
| take a cube into the hand | pick up the red cube / grab the blue one | लाल डिब्बा उठाओ / green cube pakdo |
| put down the cube that is in the hand | put it down / put it on the left / drop it in the middle | इसे बीच में रखो / isko left mein rakho |
| put a cube on top of another one | put the red cube on the blue cube / put it on the green cube | लाल डिब्बा नीले डिब्बे के ऊपर रखो |
| put a cube next to, left of, right of, in front of or behind something, also with a distance | put the red cube next to the blue cube / put the red cube ten centimetres to the left of the green cube | लाल डिब्बे को हरे डिब्बे के पास रखो / hara cube deewar ke aage rakho |
| exchange the places of two cubes | swap the green and the red cube | लाल और नीले डिब्बे की जगह बदलो / red aur green cube swap karo |
| stack all three cubes | build a tower | एक टावर बनाओ |
| put the three cubes in a straight line with equal gaps | put the cubes in a line | डिब्बों को कतार में लगाओ |
| push something without gripping it. The yellow box is too wide for the hand | push the box to the left / push the box ten centimetres to the right / push the box aside | dibbe ko daayen dhakelo / box ko raaste se hatao |
| draw a shape in the air, in a given size | draw a circle / draw a big star / draw a square of ten centimetres | हवा में गोला बनाओ / chhota triangle banao |
| wave with the hand | wave / say hello | हाथ हिलाओ / namaste karo |
| point at something | point at the blue cube | नीले डिब्बे की तरफ़ इशारा करो |
| put a wall on the table | add a wall in the middle | beech mein deewar lagao |
| take the wall away | remove the wall | दीवार हटाओ |
| move faster or slower from now on | faster / slow down | तेज़ चलो / dheere chalo |
| do the last thing again | do that again / do that again but slower | फिर से करो / phir se karo lekin dheere |
| say what it can do | what can you do | तुम क्या कर सकते हो |
| answer a question: where a thing is, what is in the hand, what is on the table, what it just did | where is the red cube / what is in your hand / what is on the table / what did you just do | लाल डिब्बा कहाँ है / haath mein kya hai |
| learn, save, forget, repeat or practise a movement that was taught | learn dance / save it / do dance / do dance at the blue cube / practise dance | dance seekho / dance karo |
| change the learned movement or the shape that was just done | bigger / make it smaller | aur bada / chhota karo |
<!-- end -->

- These are examples. Other words work too. If the arm isn't sure, it says what it understood and waits 8 seconds for "haan" or "yes".
- Hindi works in both scripts, and mixed with English: *लाल डिब्बा उठाओ*, *laal cube uthao phir beech mein rakho*.
- Join commands with "then" or "phir": *pick up the red cube then put it on the left*.
- Say where things belong with distances in millimetres, centimetres or metres.

**Teach it something**

| Say | What happens |
|---|---|
| learn wave, ... , save it (or: forget it) | it records what you do with other commands or the RViz handle. Any name works |
| do wave / do wave at the blue cube | repeats it. If something is in the way, it finds a way around it first |
| practise wave | improves it by trial and error |
| bigger, smaller, higher, lower, faster, slower | right after a learned movement: changes it, shows it, and asks whether to keep it |
| practise pushing | pushes the box 6 times and learns from each push |
| when I say tea time, pick up the red cube and put it on the left | a command of your own |
| wrong / galat | takes the last action back, asks what you meant, and learns it |
| (a sentence that fails, then one that works) | it asks whether both mean the same, and learns it |
| forget my data | deletes everything that it learned from you |

Learned movements are in `skills/`, everything else that it learns from you in `memory/`. Both stay on your computer and survive a restart.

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
| `demo/` | the two scripted demos and the loose box |
| `data/` | the list of abilities, example sentences, and the frozen tests |
| `training/` | training of the networks (PyTorch), and practising to push |
| `trained/` | the small networks and the push tries |
| `report/` | the PDF report |
| `docs/` | the explanations below |
| `reference/` | the original SolidWorks export, unchanged (its log file is left out) |

These are made on your computer and are not on GitHub: `.venv/`, `build/`, `install/`, `log/`, `logs/`,
`models/`, `skills/`, `memory/`.

## Read more

- [docs/how_it_works.md](docs/how_it_works.md): what each part does and how the parts connect
- [docs/how_to_change.md](docs/how_to_change.md): add a command, a pose or an object, change speeds, save your change
- [report/Robot_Arm_Report.pdf](report/Robot_Arm_Report.pdf): the whole project with the mathematics and all measurements
- [docs/errors/](docs/errors/README.md): every error since phase 9, with its cause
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
