"""Phase 6 check, part 2: the obstacle test in Gazebo.

1. Teach a direct path from (0.45, 0.20, 0.25) to (0.45, -0.20, 0.25) with nothing in the way.
2. Stand a loose box at (0.45, 0). The taught path must knock it over.
3. Stand a new box there, practise, and run the new path. The box may move by 2 mm at most.
"""
import shutil
import tempfile

from control_msgs.action import FollowJointTrajectory
import numpy as np
import rclpy

from probe import Probe, SkillNodeProcess, finish, save_rows, wait
from voice_arm.arm_client import ArmClient
from voice_arm.gazebo import add_model, add_obstacle, remove_model
from voice_arm.kinematics import ArmKinematics
from voice_arm.objects import CUBE_REST_Z, cube_sdf, CUBES, OBSTACLE, OBSTACLE_SIZE, TABLE_TOP
from voice_arm.playback import make_trajectory
from voice_arm.skill_store import SkillStore
from voice_arm_interfaces.action import ArmCommand

BOX = np.array([0.45, 0.0, TABLE_TOP + OBSTACLE_SIZE[2] / 2])

rclpy.init()
p = Probe()
p.wait_ready()
arm, model = ArmClient(p), ArmKinematics()
arm.wait_ready()
folder = tempfile.mkdtemp(prefix='voice_arm_skills_')
node = SkillNodeProcess(p, folder)
store, results, rows = SkillStore(folder), [], []


def must(answer):
    if not answer[0]:
        raise SystemExit(f'preparation failed: {answer[1]}')
    return answer[1]


def fresh_box():
    """A new box in the right place, at rest."""
    if OBSTACLE in p.objects:
        remove_model(OBSTACLE)
        p.sleep(0.3)
    p.objects.clear()
    add_obstacle(*BOX[:2])
    while OBSTACLE not in p.objects:
        p.sleep(0.05)
    p.sleep(0.7)


def run_and_watch(label, run):
    """Run a path and return the largest movement of the box in mm, during and after it."""
    before, largest, tool = p.objects[OBSTACLE].copy(), 0.0, []
    p.log = []
    future = run()
    while not future.done():
        largest = max(largest, np.linalg.norm(p.objects[OBSTACLE] - before))
        p.sleep(0.02)
    p.sleep(1.0)                        # a box that was only nudged may still fall
    largest = 1000 * max(largest, np.linalg.norm(p.objects[OBSTACLE] - before))
    log, p.log = np.array([q for _, q in p.log]), None
    for point in model.frames(log)[0]['tcp'][0][::5]:
        tool.append([label, *point.round(5)])
    rows.extend(tool)
    return largest


def straight_to_controller(trajectory):
    """Past the motion node on purpose: its safety check would refuse the taught path."""
    handle = wait(p.arm.send_goal_async(FollowJointTrajectory.Goal(trajectory=trajectory)))
    return handle.get_result_async()


def send_do():
    goal = ArmCommand.Goal(command='do', target='sweep')
    return wait(node.client.actions.send_goal_async(goal)).get_result_async()


# --- 1. teach -------------------------------------------------------------------------------------
if 'green_cube' in p.objects:
    remove_model('green_cube')              # it stands where the box has to go
must(arm.send('set_speed', values=[1.0]))
must(arm.send('move_to', values=[0.45, 0.20, 0.25]))
start = p.q()
must(node.client.send('learn', 'sweep'))
must(arm.send('move_by', values=[0, -0.40, 0]))
must(node.client.send('save'))
must(arm.send('go_to_joints', values=start))

# --- 2. the taught path hits the box --------------------------------------------------------------
fresh_box()
taught = store.load('sweep').current
ok, message = node.client.send('do', 'sweep')
results.append(('taught path refused by the safety check', not ok, f'"{message}"'))
moved = run_and_watch('taught', lambda: straight_to_controller(make_trajectory(taught)))
fallen = p.objects[OBSTACLE][2] < BOX[2] - 0.05
results.append(('taught path knocks the box over', fallen, f'box moved {moved:.0f} mm'))

# --- 3. practise and try again --------------------------------------------------------------------
remove_model(OBSTACLE)
p.sleep(0.5)
must(arm.send('go_to_joints', values=start))
fresh_box()
ok, message = node.client.send('practise', 'sweep')
results.append(('practising', ok, f'"{message}"'))
if ok:
    moved = run_and_watch('practised', send_do)
    end = 1000 * np.linalg.norm(model.tcp(p.q())[0] - [0.45, -0.20, 0.25])
    results.append(('practised path leaves the box alone', moved <= 2 and end < 5,
                    f'box moved {moved:.3f} mm (limit 2), tool ends {end:.2f} mm from the goal'))
    # Back and forth with the box in the way: MoveIt has to find its own way, new each time.
    far_side, moved, answers = p.q(), 0.0, []
    for goal in (start, far_side) * 3:
        before = p.objects[OBSTACLE].copy()
        ok, message = arm.send('go_to_joints', values=goal)
        p.sleep(0.3)
        moved = max(moved, 1000 * np.linalg.norm(p.objects[OBSTACLE] - before))
        answers.append(ok)
    results.append(('MoveIt detours around the box, 6 times', all(answers) and moved <= 2,
                    f'{sum(answers)} of 6 reached, box moved {moved:.3f} mm at most'))
save_rows('obstacle_paths.csv', ['path', 'x', 'y', 'z'], rows)
save_rows('obstacle.csv', ['check', 'passed', 'result'], results)

# leave the table as it was
remove_model(OBSTACLE)
x, y, _ = CUBES['green_cube']
arm.send('go_to_pose', 'home')
add_model('green_cube', cube_sdf('green_cube'), x, y, CUBE_REST_Z + 0.002)
node.close()
shutil.rmtree(folder)                       # made by this check
finish(p, results)
