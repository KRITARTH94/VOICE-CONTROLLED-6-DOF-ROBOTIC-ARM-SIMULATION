# How to change things

Short guides. Each names the file and the setting, and ends with the test to run.

**Before you start**
- Make a branch first (see [Save your change](#save-your-change)), so that you can always go back.
- In every new terminal: `source env.sh`.
- Restart the program after a change. You only need `bash scripts/build.sh` after adding a new file or after
  changing C++ (`.cpp`), a `CMakeLists.txt`, a `package.xml`, `setup.py` or an `.action` file. Running it when it
  is not needed does no harm.

**How to run one check with the simulated arm.** Several guides end with this. Replace the name in the
middle line.

```bash
scripts/sim.sh start voice_arm arm.launch.py gui:=false skills:=false && scripts/wait_ready.sh
python checks/check_motion_accuracy.py
scripts/sim.sh stop
```

`check_simulation.py` is the exception: it needs `scripts/sim.sh start voice_arm_sim sim.launch.py gui:=false`
in the first line instead, and about 20 seconds to start.

**Contents**
1. [Add a voice command](#add-a-voice-command)
2. [Add a named pose](#add-a-named-pose)
3. [Add or move an object](#add-or-move-an-object)
4. [Change speeds and joint limits](#change-speeds-and-joint-limits)
5. [Swap the gripper](#swap-the-gripper)
6. [Swap the robot model](#swap-the-robot-model)
7. [Teach or remove a learned movement](#teach-or-remove-a-learned-movement)
8. [Save your change](#save-your-change)

## Add sentences the arm should understand

The examples are in `data/commands/`: `english.csv`, `hindi.csv`, `roman.csv` (Hindi in Roman letters) and
`unrelated.csv` (sentences that mean nothing to the arm). Each line is the kind of command and a sentence:

```
home,wapas ghar chalo
open,let go of it
```

Use a kind that is already in the file. Then train again, which takes a few seconds, and test:

```bash
scripts/train_commands.sh
source env.sh && python checks/check_understanding.py -v
```

Words for colours, directions, numbers, joints and places are in `data/commands/words.csv`.
**Never copy sentences from `data/test/` into the examples.** The test would then only show that the
model has a good memory. The training script leaves such sentences out by itself.

For something the arm can't do yet, write a new method in the class `MotionNode` in `motion_node.py` and add it to
`self.commands` there. Return a short sentence to say, or raise `MotionError('reason')` to refuse. Then add
example sentences with a new kind, and a function that turns this kind into a `Command` in `understand.py`.

**Test:** `scripts/run_tests.sh`. Then try it: `./run_demo.sh --no-mic`.

## Add a named pose

Example: "go to rest".

1. **Find the joint angles.** Start `./run_demo.sh --no-mic` and move the arm where you want it. In a second
   terminal:
   ```bash
   source env.sh
   ros2 topic echo --once /joint_states
   ```
   The list `position` has the same order as the list `name`. Write down `joint_1` to `joint_6`. They are in
   radians.
2. **Save the pose.** In `src/voice_arm/voice_arm/planner.py`, add it to `NAMED_POSES`:
   ```python
   NAMED_POSES = {'home': HOME, 'upright': np.zeros(6),
                  'rest': np.array([0.0, -0.6, 1.2, 0.0, 2.2, -1.5])}
   ```
3. **Give it a sentence**, as in [Add a voice command](#add-a-voice-command):
   - `commands.py`, in `PATTERNS`: `(r'(?:go )?to rest', lambda m: Command('go_to_pose', 'rest')),`
   - `grammar.py`, in `single_commands`: `'go to rest'`
   - `phrase_table.py`, in `PHRASES`: `('go to rest', [C('go_to_pose', 'rest')]),`

If you change `home` itself, change it in all of these, because the arm starts there: `HOME` in `planner.py`, the
`start` values in `src/voice_arm_description/urdf/simulation.xacro`, `HOME` in `checks/check_simulation.py`, and the
second line of `POSES` in `src/voice_arm/test/test_robot_model.py`. Keep the gripper pointing straight down, because
picking uses that direction.

**Test:** `scripts/run_tests.sh`. Then type the command in `./run_demo.sh --no-mic`. If the pose is not safe, the arm
refuses and says why.

## Add or move an object

**Move a cube:** in `src/voice_arm/voice_arm/objects.py`, change the first two numbers (x and y, in metres) of its line
in `CUBES`. x points away from the arm, y to its left. Keep at least 10 cm between cubes. The plate ends 60 cm from
the middle: a cube closer than about 3 cm to the edge falls off.

**Change the size of the cubes:** `CUBE_SIZE` in the same file. The gripper opens to 76 mm. If the height changes
much, adapt `GRASP_Z` and `HOVER_Z` in `src/voice_arm/voice_arm/pick_place.py`.

**Add a cube**, for example a purple one:

1. `src/voice_arm/voice_arm/objects.py`, in `CUBES` (x, y and the colour as red, green, blue, opacity):
   ```python
   'purple_cube': (0.35, -0.10, '0.55 0.15 0.75 1'),
   ```
2. `src/voice_arm_sim/worlds/table.sdf`: add `<object>purple_cube</object>` below the other `<object>` lines. Without
   it the arm can't see the cube.
3. `src/voice_arm/voice_arm/commands.py`, in `PATTERNS`: change `red|green|blue` to `red|green|blue|purple` in all
   three places. Also change the sentence `Which cube? Red, green or blue?` in `explain`.
4. `src/voice_arm/voice_arm/grammar.py`: add `'purple'` to `COLOURS`.
5. `src/voice_arm/test/phrase_table.py`, in `PHRASES`:
   ```python
   ('pick up the purple cube', [C('pick', 'purple_cube')]),
   ```

Don't use yellow without changing the tests: they use "the yellow cube" as an example of a cube that does not exist.

**Change the loose box** that stands in the way: `OBSTACLE_SIZE` and `OBSTACLE_MASS` in `objects.py`. Its place is
given when you add it: `python demo/box.py add 0.5 0.1`.

**Test:** `scripts/run_tests.sh`, then `checks/check_pick_and_stop.py` with the simulated arm (see the top of this
page). It uses the red, green and blue cubes. For a new cube, type "pick up the purple cube" in
`./run_demo.sh --no-mic`.

## Change speeds and joint limits

| To change | File | Setting |
|---|---|---|
| Speed after start-up (0.5 = half of the limits) | `src/voice_arm/voice_arm/planner.py` | `self.speed` |
| How much "faster" and "slower" change it | `src/voice_arm/voice_arm/motion_node.py` | `1.5` in `set_speed` |
| Highest speed and acceleration of each joint | `src/voice_arm_moveit/config/moveit.yaml` | `max_velocity`, `max_acceleration` |
| Highest speed the model allows | `src/voice_arm_description/urdf/arm.xacro` | `velocity` of each `motor_joint` |
| Highest speed of the tool in a straight line | `src/voice_arm_moveit/config/moveit.yaml` | `cartesian_limits` |
| How far each joint may turn (rad) | `src/voice_arm_description/urdf/arm.xacro` | `lower`, `upper` of each `motor_joint` |
| Strength of each motor (Nm) | `src/voice_arm_description/urdf/arm.xacro` | `effort` of each `motor_joint` |

- **Speed is in two files.** Change `max_velocity` in `moveit.yaml` and `velocity` in `arm.xacro` to the same value.
  If `moveit.yaml` is higher, learned movements can be refused with "That path is too fast for my joints."
- **Limits that are too wide** let the arm turn further than it was tested for. MoveIt still checks for
  collisions.
- Learned movements were taught inside the old limits. If you make the limits narrower, some may be refused.

**Test:** `scripts/run_tests.sh`, then `checks/check_motion_accuracy.py` and `checks/check_pick_and_stop.py` with the
simulated arm.

## Swap the gripper

*This guide lists every place that knows the gripper. It has not been tried with another gripper yet.*

The least work: keep the names `tool_flange`, `gripper_base`, `left_finger`, `right_finger`, `left_finger_joint`,
`right_finger_joint` and `tcp`, and change only shapes and sizes.

1. **The model:** `src/voice_arm_description/urdf/gripper.xacro`. Meshes go into
   `src/voice_arm_description/meshes/`. Set the joint `gripper_to_tcp` so that `tcp` lies between the fingertips.
2. **The sizes used for gripping:** `OPEN`, `CLOSED`, `GRIP`, `GRASP_Z` and `HOVER_Z` in
   `src/voice_arm/voice_arm/pick_place.py`, and `FINGERTIP` in `src/voice_arm/voice_arm/planner.py` (how far the
   fingers reach past `tcp`).
3. **The finger position for practising:** the line with `0.006 + OPEN` in `src/voice_arm/voice_arm/clearance.py`.
   It repeats the position of the finger joints in `gripper.xacro`.
4. **Friction and starting position:** `src/voice_arm_description/urdf/simulation.xacro`.
5. **Only if you change names or the number of fingers:** `src/voice_arm_moveit/config/voice_arm.srdf`,
   `src/voice_arm_moveit/config/moveit.yaml`, `src/voice_arm_sim/config/controllers.yaml`, `FINGER_JOINTS` in
   `driver.py`, `FINGERS` in `planner.py`, and `FINGERS` in `checks/probe.py`.
6. **The expected tool positions:** if `tcp` moved, `POSES` in `src/voice_arm/test/test_robot_model.py`. Work them out
   from your drawing. Don't copy what the program prints, or the test proves nothing.

**Test:** `bash scripts/build.sh`, `scripts/run_tests.sh`, then `checks/check_pick_and_stop.py` with the simulated arm.

## Swap the robot model

*This guide has not been tried with another robot yet. Expect a few days of work, not an hour.*

Easiest with another 6-joint arm whose joints are called `joint_1` to `joint_6`.

1. **The model:** replace `src/voice_arm_description/urdf/arm.xacro` and the meshes. The first link is called
   `world`, and the link that carries the gripper `tool_flange`. All meshes must be binary STL files. Look at it
   with `ros2 launch voice_arm_description view.launch.py`, move the sliders, and close the window again.
2. **The table:** here the arm's base plate is the table. Its height is `TABLE_TOP` in
   `src/voice_arm/voice_arm/objects.py`. If your arm has no plate, add a table to
   `src/voice_arm_sim/worlds/table.sdf` and also to MoveIt with `set_box` (see `planner.py`).
3. **MoveIt:** in `src/voice_arm_moveit/config/voice_arm.srdf` the first link of the chain (`Base`) and the pairs of
   neighbouring links that always touch; in `moveit.yaml` the joint limits.
4. **The simulation:** starting angles in `src/voice_arm_description/urdf/simulation.xacro`; joint names in
   `src/voice_arm_sim/config/controllers.yaml`.
5. **The poses:** `HOME`, `NAMED_POSES` and `IK_SEEDS` in `src/voice_arm/voice_arm/planner.py`. In `home` the gripper
   must point straight down.
6. **The words:** `JOINTS` in `src/voice_arm/voice_arm/commands.py` says which word moves which joint, and which way
   is "left" or "up".
7. **Links that never move:** the list `('world', 'Base', 'link1', 'tcp')` in `src/voice_arm/voice_arm/clearance.py`.
8. **The expected values:** `POSES` and the axis directions in `src/voice_arm/test/test_robot_model.py`, and `HOME` in
   `checks/check_simulation.py`.

Learned movements are joint angles, so they do not fit another arm. Teach them again.

**Test:** `bash scripts/build.sh`, `scripts/run_tests.sh`, then everything: `scripts/run_checks.sh sim`.

## Teach or remove a learned movement

**Teach:** start `./run_demo.sh --no-mic` and type, for example:

```
go home
learn wave
move left ten centimetres
move right twenty centimetres
move left ten centimetres
save it
go home
do wave
```

Use `forget it` instead of `save it` to throw the lesson away. If you teach the same name again, the arm learns the
average of all demonstrations.

**See what it knows:** `ls skills`. Each movement is one file, for example `skills/wave.json`.

**Remove one:** `rm skills/wave.json`. This also deletes its demonstrations. To keep a copy, move the file somewhere
else instead.

**Go back to the version before the last practice or lesson:**

```bash
source env.sh
python - <<'END'
from voice_arm.skill_store import SkillStore
store = SkillStore()
skill = store.load('wave')
print('versions:', [v.made_by for v in skill.versions])
if len(skill.versions) > 1:
    skill.versions.pop()
    store.save(skill)
END
```

**Names:** any name works, unless it already means something else to the arm ("stop", "red", "left"). `names.py` decides that.
If Vosk doesn't know the word, the second recogniser listens to it, which takes a little longer.

`skills/` is not on GitHub. To use a movement on another computer, copy its file into `skills/` there.

**Test:** `scripts/run_tests.sh`, then `checks/check_voice_learning.py` with the simulated arm. The checks use an
empty skills folder of their own, so they don't touch yours.

## Add an ability

1. Describe it in `data/abilities.json`: its name, details with the allowed values, and how people say it. The language model and the
   help text read this list.
2. `abilities.py`: turn the step into a command (`to_command`) and back (`to_step`).
3. `motion_node.py` or `table_tasks.py`: do it. Plan with `self.planner`, never send a path that wasn't checked.
4. `understand.py`: read its details, and add example sentences as shown above. `replies.py`: describe it, also in Hindi.
5. `scripts/run_tests.sh`. A test makes sure that every ability can be described, translated and turned back.

## Train the path network again

```bash
scripts/setup_venv.sh train      # once: PyTorch for the processor, and the exact collision check
scripts/train_paths.sh           # hours, not minutes. Don't run the simulation meanwhile
python checks/check_path_net.py
```
It also practises on the problems that it missed on your table (`memory/missed_paths.jsonl`).

## Practise pushing again

Needed after a change of the gripper, the box or the friction. Delete `trained/push_tries.jsonl` first, because old tries would be wrong.

```bash
scripts/sim.sh start voice_arm arm.launch.py gui:=false skills:=false
python training/learn_push.py side 80       # about 90 minutes for 3 random seeds; --resume goes on after a crash
python checks/check_push.py side
```

## Train the recognition on your voice

`scripts/train_voice.sh` works once 100 recordings are in `memory/sounds`. `scripts/train_voice.sh --test` tries it with computer voices.

## Save your change

```bash
git switch main
git pull                               # start from the newest version
git switch -c add-let-go               # 1. a new branch, with a name for your change

# ... change the files ...

scripts/run_tests.sh                   # 2. test, plus the test at the end of the guide
git status                             # 3. look at what changed
git diff
git add -A
git commit -m "Add the command let go"
git push -u origin add-let-go          # 4. a copy of the branch on GitHub

git switch main                        # 5. merge it when it works
git merge add-let-go
git push
git branch -d add-let-go               # the branch is no longer needed
git push origin --delete add-let-go
```

- `scripts/run_checks.sh` writes new measurements into `results/`. If you don't want to save them:
  `git restore results`.
- To throw away changes you have not committed: `git restore .` (this can't be undone).
- To look at the first published version: `git switch --detach v0.1`. To return: `git switch main`.
