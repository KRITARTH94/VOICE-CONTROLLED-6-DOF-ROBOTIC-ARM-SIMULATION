"""The arm learns to push the tall box (too wide for the gripper) by trying it in Gazebo.

    python training/learn_push.py --freeze          make data/test/pushes.json (only once, before the first try)
    python training/learn_push.py [side|front|cube] [tries] [--resume]     3 seeds, needs a running simulation

Every try goes through the `push` command of the motion node, so MoveIt checks it. After 0, 24, 48 and 80 tries
the networks do 10 of the frozen pushes, from which they never learn. Results: results/push_learning_<what>.csv.
All tries together go into trained/push_tries.jsonl, and the skill node learns from them when it starts.
"""
import csv
import json
import os
import sys
import time

import numpy as np
import rclpy
from scipy.spatial.transform import Rotation
from sensor_msgs.msg import JointState
from tf2_msgs.msg import TFMessage

ROOT = os.environ['VOICE_ARM_DIR']
sys.path.insert(0, os.path.join(ROOT, 'checks'))
from probe import Probe, save_rows                                                          # noqa: E402
from voice_arm import push                                                                  # noqa: E402
from voice_arm.arm_client import ArmClient                                                  # noqa: E402
from voice_arm.gazebo import add_obstacle, remove_model, set_pose                           # noqa: E402
from voice_arm.kinematics import ARM_JOINTS, ArmKinematics                                    # noqa: E402
from voice_arm.objects import CUBE_REST_Z, CUBES, OBSTACLE, OBSTACLE_SIZE, TABLE_TOP, WALLS     # noqa: E402

EXAMS = 0, 24, 48, 80
FROZEN = os.path.join(ROOT, 'data', 'test', 'pushes.json')
FIRST = {'box side': [0.65, 0.085, 0.0, 0.10, 0.0], 'box front': [0.55, 0.085, 0.0, 0.10, 0.0], 'cube side': [0.30, 0.070, 0.0, 0.10, 0.0]}       # before anything is learned
PARKED = -0.30, 0.40             # behind the arm, out of the way
ASIDE = {'green_cube': (0.52, 0.28), 'blue_cube': (0.52, -0.28), 'red_cube': (0.56, 0.20)}  # the cubes wait here


def random_task(rng, what='side', back=False):
    """Start and goal: 6 to 18 cm to the left or right, or 5 to 12 cm forward or back (back=True: only back)."""
    while True:
        if what == 'front':
            side, length, angle = -1 if back else rng.choice([-1, 1]), rng.uniform(0.05, 0.12), rng.uniform(-0.2, 0.2)
            start = np.array([rng.uniform(0.33, 0.47), rng.uniform(-0.12, 0.12)])
            goal = start + length * np.array([side * np.cos(angle), np.sin(angle)])
            if 0.33 < goal[0] < 0.47 and abs(goal[1]) < 0.14:
                return start, goal
            continue
        side, length, angle = rng.choice([-1, 1]), rng.uniform(0.06, 0.18), rng.uniform(-0.25, 0.25)
        start = np.array([rng.uniform(0.33, 0.365), -side * rng.uniform(0.02, 0.14)])
        goal = start + length * np.array([np.sin(angle), side * np.cos(angle)])
        if abs(goal[1]) < 0.16 and 0.32 < goal[0] < 0.375:
            return start, goal


def frozen(what):
    with open(FROZEN) as f:
        return [(np.array(a), np.array(b)) for a, b in json.load(f)[what]]


def freeze():
    if os.path.exists(FROZEN):
        sys.exit('The test pushes are frozen.')
    tasks = {what: [[p.round(4).tolist() for p in random_task(rng, what)] for _ in range(20)]
             for what, rng in (('side', np.random.default_rng(77)), ('front', np.random.default_rng(78)), ('cube', np.random.default_rng(79)))}
    with open(FROZEN, 'w') as f:
        json.dump(tasks, f, indent=0)


class Table:
    def __init__(self, thing=OBSTACLE):
        self.probe, self.turned, self.thing = Probe('pushing'), {}, thing
        self.probe.create_subscription(TFMessage, '/object_poses', self._on_poses, 10)
        self.kinematics, self.q = ArmKinematics(), None
        self.probe.create_subscription(JointState, '/joint_states', self._on_joints, 10)
        self.probe.wait_ready(60)
        self.arm = ArmClient(self.probe)
        self.arm.wait_ready(30)
        self.arm.send('gripper', 'open')
        self.arm.send('go_to_pose', 'home')
        for name in [n for n in self.probe.objects if n in WALLS or n == OBSTACLE]:
            remove_model(name)
        for name, spot in ASIDE.items():
            if name != thing:
                set_pose(name, *spot, CUBE_REST_Z + 0.001)
        self.probe.sleep(0.5)
        if thing == OBSTACLE:
            add_obstacle(0.35, 0.0)
        self.probe.sleep(0.8)
        self.arm.send('set_speed', values=[1.0])

    def _on_poses(self, msg):
        for t in msg.transforms:
            r = t.transform.rotation
            self.turned[t.child_frame_id] = np.array([r.x, r.y, r.z, r.w])

    def hand(self):
        return self.kinematics.tcp(self.q)[0]

    def _on_joints(self, msg):
        angles = dict(zip(msg.name, msg.position))
        if all(j in angles for j in ARM_JOINTS):
            self.q = np.array([angles[j] for j in ARM_JOINTS])

    def put(self, x, y):
        height = TABLE_TOP + OBSTACLE_SIZE[2] / 2 if self.thing == OBSTACLE else CUBE_REST_Z
        set_pose(self.thing, x, y, height + 0.001)
        self.probe.sleep(0.5)

    def push(self, start, goal, choices):
        """Put the thing on its start and push it. Returns (numbers used, outcome or None, message)."""
        if np.linalg.norm(self.hand()[:2] - start) < 0.25:      # never put it down on the hand
            self.put(*PARKED)
            self.arm.send('go_to_pose', 'home')
        self.put(*start)
        message = ''
        for numbers in choices:
            ok, message = self.arm.send('push', self.thing, [*goal, *numbers])
            if ok:
                self.probe.sleep(0.6)
                turn = Rotation.from_quat(self.turned[self.thing]).as_matrix()
                return numbers, push.outcome(start, goal, self.probe.objects[self.thing], turn), message
        return choices[0], None, message

    def done(self):
        self.arm.send('go_to_pose', 'home')
        if self.thing == OBSTACLE:
            remove_model(OBSTACLE)
        for name, (x, y, _) in CUBES.items():
            set_pose(name, x, y, CUBE_REST_Z + 0.001)


def error(result):
    """Millimetres from the goal; infinite if it fell over or could not be done."""
    return np.inf if result is None or result[3] else 1000 * float(np.hypot(*result[:2]))


def main():
    if '--freeze' in sys.argv:
        return freeze()
    what = (sys.argv[1:] or ['side'])[0]
    tries = int((sys.argv[2:] or [80])[0])
    rclpy.init()
    table = Table('green_cube' if what == 'cube' else OBSTACLE)
    kind = 'cube side' if what == 'cube' else f'box {what}'
    # Of the frozen pushes along the arm only those towards it are possible (see push.LIMITS).
    exam, rows, began = [t for t in frozen(what) if what != 'front' or t[1][0] < t[0][0]][:10], [], time.time()
    old, table_file = [], os.path.join(ROOT, 'results', f'push_learning_{what}.csv')
    if '--resume' in sys.argv:                  # go on after a crash
        with open(push.TRIES) as f:
            old = [r for r in map(json.loads, f) if r['kind'] == kind]
        with open(table_file) as f:
            rows = [[r['what'], int(r['seed']), int(r['tries']), float(r['median_mm']), int(r['within_10mm']), int(r['failed']), int(r['of'])]
                    for r in csv.DictReader(f)]
    for seed in (0, 1, 2):
        model, rng = push.PushModel(kind, seed), np.random.default_rng(100 + seed)
        mine = [r for r in old if r['seed'] == seed]
        for number in range(tries + 1):
            if number < len(mine):
                random_task(rng, what, back=True)          # the same tasks as without the crash
                r = mine[number]
                model.add(r['start'], r['goal'], np.array(r['push']), r['result'])
                if number == len(mine) - 1:
                    model.fit()
                continue
            examined = [what, seed, number] in [r[:3] for r in rows]
            if (number in EXAMS or number == tries) and not examined:
                errors = []
                for start, goal in exam:
                    choices = model.choose(start, goal) if model.nets else np.array([FIRST[kind]])
                    errors.append(error(table.push(start, goal, choices)[1]))
                rows.append([what, seed, number, round(float(np.median(errors)), 2), sum(e <= 10 for e in errors),
                             sum(np.isinf(errors)), len(errors)])
                print(f'{time.time() - began:5.0f} s  seed {seed}, after {number} tries: median {np.median(errors):.1f} mm, '
                      f'{rows[-1][4]} of {len(errors)} within 10 mm, {rows[-1][5]} failed', flush=True)
                save_rows(f'push_learning_{what}.csv', ['what', 'seed', 'tries', 'median_mm', 'within_10mm', 'failed', 'of'], rows)
            if number < tries:
                start, goal = random_task(rng, what, back=True)
                used, result, message = table.push(start, goal, model.choose(start, goal, explore=True))
                model.add(start, goal, used, result)
                model.fit()
                push.remember(kind, start, goal, used, result, push.TRIES, seed=seed)
                if result is None:
                    print('   not possible:', message, flush=True)
    table.done()


if __name__ == '__main__':
    main()
    os._exit(0)
