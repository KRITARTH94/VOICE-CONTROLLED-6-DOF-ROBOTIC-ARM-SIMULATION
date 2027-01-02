"""Phase 10 B: a taught movement goes around what stands in the way, and changes with one word.

Five scenes with the yellow box right in the way of a taught swing. "do swing" has to work without "practise", and touch nothing.
Then each of bigger, smaller, higher, lower, faster, slower: the measured size, height or time has to change by 15% or more.
Needs the simulation with skills:=false. Uses its own folder for the movements.
"""
import shutil
import tempfile

import numpy as np
import rclpy

from probe import finish, Probe, save_rows, SkillNodeProcess
from voice_arm.arm_client import ArmClient
from voice_arm.clearance import ArmShape
from voice_arm.gazebo import add_obstacle, remove_model, set_pose
from voice_arm.kinematics import ArmKinematics
from voice_arm.objects import CUBE_REST_Z, CUBES, OBSTACLE, OBSTACLE_SIZE, TABLE_TOP, WALLS
from voice_arm.skill_store import SkillStore

rclpy.init()
p = Probe()
p.wait_ready()
arm, model = ArmClient(p), ArmKinematics()
arm.wait_ready()
folder = tempfile.mkdtemp(prefix='voice_arm_skills_')
node = SkillNodeProcess(p, folder)
skills, results, rows = node.client, [], []
for name in list(p.objects):
    if name in WALLS or name == OBSTACLE:
        remove_model(name)
for name, (x, y) in {'green_cube': (0.30, 0.34), 'blue_cube': (0.30, -0.34), 'red_cube': (0.25, 0.38)}.items():
    set_pose(name, x, y, CUBE_REST_Z + 0.001)           # away from the swing
arm.send('gripper', 'open')
arm.send('set_speed', values=[0.5])         # the speed after the start, as somebody would teach it
arm.send('go_to_pose', 'home')
arm.send('move_to', values=[0.42, -0.20, 0.24])
START = p.q().copy()
skills.send('learn', 'swing')
for step in ([0, 0.40, 0], [0, 0, 0.06]):        # it ends on the left, because no way leads to an end inside the box
    ok, message = arm.send('move_by', values=step)
    if not ok:
        raise SystemExit(f'teaching: {message}')
print(skills.send('save'))


def do(command, target):
    """(accepted, message, size in m, mean height in m, seconds) of the movement that the arm really made."""
    p.log = []
    ok, message = skills.send(command, target)
    p.sleep(0.2)
    log, p.log = p.log, None
    t, q = np.array([x[0] for x in log]), np.array([x[1] for x in log])
    path = model.frames(q)[0]['tcp'][0]
    # The way to the start comes first. The movement itself begins where the arm is closest to the start of the primitive.
    version = SkillStore(folder).load('swing')
    return ok, message, t, q, path, version


def measure(version, t, q, path):
    """Size, height and time of the last part, from the start pose of the movement on."""
    begin = int(np.abs(q - version).max(axis=1).argmin())
    moving = np.flatnonzero(np.abs(np.diff(q[begin:], axis=0)).max(axis=1) > 1e-5)
    last = begin + (moving[-1] + 1 if len(moving) else 1)
    part = path[begin:last + 1]
    return float(np.ptp(part[:, 1])), float(part[:, 2].mean()), float(t[last] - t[begin])


def room(path, x, y):
    """Smallest distance (mm) between the arm and the box along some poses."""
    box = [(np.array([x, y, TABLE_TOP + OBSTACLE_SIZE[2] / 2]), np.eye(3), OBSTACLE_SIZE)]
    return 1000 * float(shape.distances(model.frames(np.atleast_2d(path))[0], box)[0].min())


shape, taught = ArmShape(), SkillStore(folder).load('swing').current
# --- five scenes ---------------------------------------------------------------------------------
for number, (x, y) in enumerate([(0.42, 0.00), (0.45, 0.06), (0.40, -0.06), (0.47, 0.02), (0.43, 0.10)], 1):
    arm.send('go_to_joints', values=START)
    ends, way = min(room(taught.start, x, y), room(taught.goal, x, y)), room(taught.path(100), x, y)
    if ends < 8 or way > 0:
        raise SystemExit(f'scene {number} tests nothing: {ends:.0f} mm of room at the ends, {way:.0f} mm on the taught way')
    add_obstacle(x, y)
    p.sleep(1.0)
    before = {n: v.copy() for n, v in p.objects.items()}
    ok, message, *_ = do('do', 'swing')
    moved = max(1000 * np.linalg.norm(p.objects[n] - v) for n, v in before.items())
    arm.send('go_to_joints', values=START)
    again, second, *_ = do('do', 'swing')
    versions = len(SkillStore(folder).load('swing').versions)
    rows.append([number, x, y, ok, message, round(moved, 2), again, second, versions])
    print(rows[-1], flush=True)
    remove_model(OBSTACLE)
    p.sleep(0.5)
save_rows('adapted_scenes.csv', ['scene', 'x', 'y', 'done', 'message', 'moved_mm', 'again', 'message_again', 'versions'], rows)
results.append(('taught movement with the box in the way', all(r[3] and r[5] < 1 for r in rows) and all('around' in r[4] for r in rows),
                f'{sum(r[3] for r in rows)} of 5 scenes done without "practise", nothing moved more than {max(r[5] for r in rows):.2f} mm'))
results.append(('the same scene again', all(r[6] and 'around' not in r[7] for r in rows), f'{sum(r[6] for r in rows)} of 5 done at once, with the remembered version'))

# --- six words -----------------------------------------------------------------------------------
arm.send('go_to_joints', values=START)
changes = []
for word, index, sign in (('bigger', 0, 1), ('smaller', 0, -1), ('higher', 1, 1), ('lower', 1, -1), ('faster', 2, -1), ('slower', 2, 1)):
    ok, _, t, q, path, skill = do('do', 'swing')
    old = measure(np.array(skill.current.start), t, q, path)
    ok, message, t, q, path, _ = do('refine', f'swing {word}')
    from voice_arm.refine import refined
    try:
        start = np.array(refined(skill.current, word, model).start)
        new = measure(start, t, q, path) if ok else old
    except Exception as error:                              # noqa: BLE001 - shown in the table
        new, message = old, f'{message} {error}'
    change = 100 * (new[index] / old[index] - 1)
    changes.append([word, ('size', 'height', 'time')[index], round(old[index], 4), round(new[index], 4), round(change, 1), message, sign * change >= 15])
    print(changes[-1], flush=True)
    skills.send('drop')
save_rows('refined.csv', ['word', 'what', 'before', 'after', 'change_percent', 'message', 'enough'], changes)
results.append(('six words', all(c[-1] for c in changes), ', '.join(f'{c[0]} {c[1]} {c[4]:+.0f}%' for c in changes) + ' (target 15%)'))
skills.send('refine', 'swing higher')
ok, message = skills.send('keep')
results.append(('keep it', ok and SkillStore(folder).load('swing').current.made_by == 'said: higher', f'"{message}"'))

node.close()
shutil.rmtree(folder)
for name, (x, y, _) in CUBES.items():
    set_pose(name, x, y, CUBE_REST_Z + 0.001)
finish(p, results)
