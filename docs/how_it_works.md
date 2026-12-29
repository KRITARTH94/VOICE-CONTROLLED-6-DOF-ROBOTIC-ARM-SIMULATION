# How it works

Each part in simple words, in the order in which a command passes through it.

```mermaid
flowchart LR
  mic[Microphone, WAV<br>or keyboard] --> voice[voice_node<br>listening, understanding, replies]
  voice -->|/arm/command, /arm/stop| motion[motion_node<br>MoveIt, safety checks]
  voice -->|/skills/command, /skills/stop| skill[skill_node<br>DMP and PI2]
  skill -->|check or run a path| motion
  rviz[Drag handle in RViz<br>drag_marker] -->|/arm/command| motion
  motion -->|trajectories| gazebo[Gazebo<br>arm, cubes, controllers]
  gazebo -->|/joint_states, /object_poses| motion
  gazebo -->|/joint_states, /object_poses| skill
  skill <--> files[(skills/*.json)]
```

| Program | Job | Main files in `src/voice_arm/voice_arm` |
|---|---|---|
| `voice_node` | sentences in, commands out, spoken replies | `voice_node.py`, `ears.py`, `endpoint.py`, `speech.py`, `understand.py`, `intent.py`, `words.py`, `assistant.py`, `replies.py`, `speaker.py` |
| `motion_node` | plans, checks and runs every movement | `motion_node.py`, `planner.py`, `pick_place.py`, `driver.py`, `table.py`, `path_check.py` |
| `skill_node` | learns, repeats and practises movements | `skill_node.py`, `recording.py`, `dmp.py`, `pi2.py`, `cost.py`, `clearance.py`, `playback.py`, `skill_store.py` |
| `drag_marker` | the handle in RViz | `drag_marker.py` |

All of them talk with one kind of message, `ArmCommand` (`src/voice_arm_interfaces/action/ArmCommand.action`):
a command, a target and numbers go in; success and a sentence to say come out. **Only `motion_node` moves the
arm**, so every movement passes the same safety checks.

## 1. The robot model, and what was wrong with it

SolidWorks exported the arm as a URDF file. This file lists the solid parts (links) and how they are
connected (joints). The export could not be used as it was:

| Problem | Fix |
|---|---|
| It was a ROS 1 package | New ROS 2 package `voice_arm_description` |
| The arm hung upside down from its base plate, with the wrist about 20 cm below the floor | A fixed joint `world_to_base` turns the whole arm over and puts the base axis at the origin |
| Only 5 joints moved, and two of them turned about the same axis | The 30 mm shaft holes in the meshes show where the six motors belong. `joint1` became fixed, and a sixth joint was added at the tool |
| `joint_5` did not sit on its shaft hole | The joint was moved onto the real axis, and the drawing of `link8` was moved back by the same 0.255 m |
| No joint limits | Limits chosen so that the arm can't hit itself, with motors strong enough to carry its weight |
| The base's centre of mass was in the wrong place | Moved to the middle of the plate |
| The hand was missing | A simple two-finger gripper made of boxes |

Masses, inertias and meshes are otherwise unchanged. A test compares the tool position in four known poses
with the expected values, to within 1 mm.

## 2. The simulation

Gazebo calculates the physics in steps of 1 ms. `ros2_control` runs inside it: a *joint trajectory
controller* receives a list of joint angles with times and moves the joints along it, 200 times a second.

**Two own plugins.** In a virtual machine, waking up a program on another CPU core is slow (0.3 ms here).
With the standard tools this happened several times per step, and the simulation ran at 0.15 of real
time. So:
- `ros_link.cpp` sends the clock and the object positions from inside Gazebo, only as often as needed.
- `scene_throttle.cpp` updates the window 30 times a second instead of at every step.
- After start-up, Gazebo gets one CPU core for itself.

**Gripping.** The fingers close to 2 mm less than half the width of the cube, so they press lightly.
Gazebo's default contact solver let the cube creep along the fingers; the "PGS" solver holds it.

## 3. Motion

`motion_node` is the only program that moves the arm. For each request it:
1. copies the true positions of all objects from Gazebo into MoveIt,
2. turns a target point into joint angles (inverse kinematics),
3. plans a path,
4. checks the path for collisions in small steps,
5. sends it to the controller and waits, always ready to cancel.

If a step fails, nothing moves and the reason is spoken.

Three planners are used. **PTP** turns all joints so that they start and arrive together. **LIN** moves
the tool in a straight line. **RRTConnect** grows two random trees of safe poses, from the start and from
the goal, until they meet; it is used when the direct way is blocked. RRTConnect likes to brush past
obstacles, so it plans around boxes that are 15 mm bigger on each side than the real ones.

**Stop** cancels the controller's current goal. The controller then holds the arm where it is.
The fast sensor messages have a listener and a thread of their own (`listener.py`), so that "stop" never
has to wait behind them.

## 4. Voice

The way of one spoken sentence:

1. **When does somebody talk?** (`endpoint.py`) A tiny ready-made neural network (Silero) says for every 32 ms
   of sound how likely it is speech. A sentence begins when that is high and ends after 0.6 s of silence.
   So no key has to be pressed.
2. **Sound to text** (`speech.py`). Two ready-made recognisers work offline. Vosk is quick, but knows only the
   commands on its list. If it hears no complete command, a small Whisper network listens to the same sound and
   writes down whatever was said. With my voice they got 31 and 37 of 45 sentences right alone, and 44 together.
   This runs in a process of its own with low priority, so that the simulation gets the processor first.
3. **Text to command** (`understand.py`). This part is trained in this project:
   - Hindi script is turned into Roman letters first (`words.py`), so लाल and "laal" become the same word.
   - Longer sentences are cut at words like "then" and "phir", and the steps are done in order.
   - A **text classifier** (`intent.py`) decides what *kind* of command each step is, for example "pick" or
     "move". It cuts the sentence into pieces of 2 to 5 letters. TF-IDF gives rare pieces more weight than
     common ones. Logistic regression has learned from about 1,700 example sentences how much each piece speaks for each
     kind. Because it looks at pieces and not whole words, a spelling it has never seen, such as "uthaao", still works.
   - The **details** (colour, direction, distance, joint, place) are read with word lists, not learned. A list can't
     mistake red for blue.
   - A **safety rule** at the end: a command counts only if the sentence contains what it needs. Picking needs a
     colour, opening needs the hand. "Pankha band karo" (switch off the fan) sounds like "close", but
     has no hand in it, so nothing moves. If something is unclear, the arm asks. It never guesses.
4. **Doing it** (`assistant.py`). Commands wait in a queue. The answer comes in the language of the sentence.

**Stop** takes a shortcut. A second, small recogniser (Vosk, one model for English and one for Hindi) listens all the
time for "stop" and "ruko" and doesn't wait for the end of the sentence. It knows the other commands too. When
it knew only stop words, it took every third sentence for one of them. While the arm speaks, only this
recogniser listens, so the arm doesn't react to its own voice.

## 5. Learning a movement

**Recording.** During a lesson the joint angles are stored 50 times a second. Parts in which the arm
stood still, for example while you were thinking, are cut out.

**DMP (Dynamic Movement Primitive).** A recording is only a list of numbers: it can be replayed, but not
changed sensibly. A DMP describes the same movement as a formula, for each joint:

> a spring and a damper pull the joint towards a target that travels smoothly from start to goal,
> plus a learned push that adds the shape

The push is a sum of 25 overlapping bumps, one after the other in time. Each bump has a weight, and
learning means finding the 25 weights per joint that copy the recording best. This is ordinary least
squares fitting. Several demonstrations of one skill are fitted together, which averages them.

The push fades out towards the end. So if you move the goal ("do wave at the blue cube"), the arm arrives
at the new goal, and the shape stays.

One choice differs from the oldest version of the DMP: the spring's target *travels* to the goal instead
of jumping there. That avoids a jerk at the start, and the arm lands exactly on a new goal.

**Practising with PI² (policy improvement with path integrals).** Trial and error, without any
derivatives:
1. Make 16 copies of the weights with a little random noise.
2. Calculate the path of each copy and its cost.
3. The new weights are an average of the 16 copies in which cheap copies count much more. This is done
   for each moment separately, looking only at the cost from that moment on, because a change can't
   influence the past.
4. Repeat 60 times, with less noise each time.

This takes a few seconds, because it is calculated without Gazebo. The DMP helps here: a path is a simple
matrix product of the weights.

**The cost** adds up: path length, jerkiness, closeness to obstacles and the table, closeness to joint
limits, missing the end point, and moving away from the taught shape. The last one is my addition: without
it, practising shrank a 20 cm wave to 5 cm, because a short path is cheap. The noise is also chosen so
that it cannot move the end point.

If the taught path is already free, the noise is small and practising only smooths the movement. If
something is in the way, the noise is large, to find a way around.

**Distance to obstacles** is estimated from about 2400 points on the surface of the arm. This is quick,
but only an estimate. MoveIt has the last word.

**Safety.** Every learned path is checked by `motion_node` before it runs: joint limits, speeds and
collisions along the whole path. A practised version is only kept if it passes and costs less than the old
one. Older versions stay in the file.

## 6. Limits of this project

- The arm is simulated. Object positions come from Gazebo; a real arm would need a camera.
- The joint limits and motor strengths are chosen values, not data of real motors.
- Speech recognition was measured with one person's voice and with computer voices. Other people may get
  better or worse results.
- Learned movements contain joint angles only, not the gripper.
- "Faster" and "slower" do not change learned movements. They run at the speed at which they were taught,
  or slower if a joint would otherwise be too fast.
