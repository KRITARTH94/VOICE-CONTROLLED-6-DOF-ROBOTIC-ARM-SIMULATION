"""Phase 6 check, part 1: teach, copy, adapt, add a demonstration, survive a restart.

Uses its own skills folder and its own skill node, so your skills in skills/ are never touched.
"""
import shutil
import tempfile

import numpy as np
import rclpy

from probe import Probe, SkillNodeProcess, finish, save_rows
from voice_arm.arm_client import ArmClient
from voice_arm.kinematics import ArmKinematics
from voice_arm.skill_store import SkillStore

rclpy.init()
p = Probe()
p.wait_ready()
arm, model = ArmClient(p), ArmKinematics()
arm.wait_ready()
folder = tempfile.mkdtemp(prefix='voice_arm_skills_')
store = SkillStore(folder)
node = SkillNodeProcess(p, folder)
skills = node.client
results = []


def tcp():
    return model.tcp(p.q())[0]


def do(target, values=()):
    """Run a skill and return (accepted, message, the path that the arm really followed)."""
    p.log = []
    ok, message = skills.send('do', target, values)
    p.sleep(0.1)
    log, p.log = p.log, None
    return ok, message, log


def teach(name, moves):
    arm.send('go_to_joints', values=START)
    skills.send('learn', name)
    for command, target, values in moves:
        ok, message = arm.send(command, target, values)
        if not ok:
            raise SystemExit(f'teaching {name}: {message}')
    return skills.send('save')


def measured_copy_error(name, log):
    """RMSE (rad) between the demonstration and what the arm did, both on their own clock."""
    skill = store.load(name)
    demo = np.array(skill.demonstrations[-1])
    t, q = np.array([x[0] for x in log]), np.array([x[1] for x in log])
    end = np.flatnonzero(np.abs(np.diff(q, axis=0)).max(axis=1) > 1e-5)[-1] + 1
    duration = skill.current.duration
    clock = t[end] - duration + np.linspace(0, duration, len(demo))
    # The end of the movement is only known to about 0.1 s, so find the shift that fits best.
    return min(np.sqrt(np.mean([(np.interp(clock + shift, t, q[:, j]) - demo[:, j]) ** 2 for j in range(6)]))
               for shift in np.arange(-0.2, 0.2, 0.005))


# --- copying: three lessons of different length -------------------------------------------------
arm.send('set_speed', values=[1.0])
arm.send('go_to_pose', 'home')
arm.send('move_to', values=[0.42, 0.0, 0.30])
START = p.q().copy()
LESSONS = {
    'swing': [('move_by', '', [0, 0.15, 0]), ('move_by', '', [0, -0.25, 0.05])],
    'wave': [('move_joint', 'joint_1', [0.35]), ('move_joint', 'joint_5', [-0.4]), ('move_joint', 'joint_5', [0.4]),
             ('move_joint', 'joint_1', [-0.35])],
    'square': [('move_by', '', v) for v in ([0, 0.12, 0], [0, 0, 0.08], [0, -0.12, 0], [0, 0, -0.08])],
}
rows = []
for name, moves in LESSONS.items():
    ok, message = teach(name, moves)
    ran, answer, log = do(name)
    skill = store.load(name) if ok else None
    rows.append([name, len(moves), round(skill.current.duration, 2), round(skill.copy_error(), 5),
                 round(measured_copy_error(name, log), 5) if ran else 'nan', answer])
save_rows('copy_error.csv', ['skill', 'moves', 'seconds', 'dmp_rmse_rad', 'executed_rmse_rad', 'answer'], rows)
worst = [max(float(r[k]) for r in rows) for k in (3, 4)]
results.append(('copying', max(worst) <= 0.01,
                f'largest RMSE {worst[0]:.4f} rad for the DMP, {worst[1]:.4f} rad for the moving arm (limit 0.01)'))

# --- 10 new end points, chosen at random before anything is known about them --------------------
rng = np.random.default_rng(6)
rows = []
for i in range(10):
    target = rng.uniform([0.30, -0.40, 0.18], [0.55, 0.40, 0.40])
    ok, message, _ = do('swing', target)
    rows.append([i + 1, *target.round(4), ok, round(1000 * np.linalg.norm(tcp() - target), 3), message])
save_rows('new_end_points.csv', ['target', 'x', 'y', 'z', 'accepted', 'error_mm', 'message'], rows)
for r in rows:
    if not r[4]:
        print('refused:', r)
results.append(('new end points', all(r[4] and r[5] <= 5 for r in rows),
                f'{sum(r[4] and r[5] <= 5 for r in rows)} of 10 within 5 mm, '
                f'largest error {max(r[5] for r in rows):.2f} mm'))

ok, message, _ = do('swing blue_cube')
error = 1000 * np.linalg.norm(tcp() - p.objects['blue_cube'] - [0, 0, 0.10])
results.append(('do swing at the blue cube', ok and error < 5, f'{error:.2f} mm from the point above it'))
before = p.q()
ok, message, _ = do('swing', [0.45, 0.10, 0.045])
results.append(('unsafe end point refused', not ok and np.abs(p.q() - before).max() < 1e-3, f'"{message}"'))

# --- a second demonstration ---------------------------------------------------------------------
ok, message = teach('swing', [('move_by', '', [0, 0.12, 0]), ('move_by', '', [0, -0.20, 0.03])])
skill = store.load('swing')
results.append(('second demonstration', len(skill.demonstrations) == len(skill.versions) == 2,
                f'"{message}", older version kept'))

# --- refusals that must not move the arm --------------------------------------------------------
answers = [skills.send('do', 'dance'), skills.send('save'), skills.send('learn', '../sleep')]
skills.send('learn', 'dance')
answers += [skills.send('do', 'swing'), skills.send('save')]
results.append(('impossible requests', not any(ok for ok, _ in answers),
                ' / '.join(message for _, message in answers)))

# --- restart ------------------------------------------------------------------------------------
do('swing')
end = p.q()
node.restart()
arm.send('go_to_pose', 'home')
ok, message, _ = do('swing')
results.append(('after a restart', ok and np.abs(p.q() - end).max() < 0.002,
                f'"{message}", ends within {np.abs(p.q() - end).max():.5f} rad of the earlier run'))
node.close()
shutil.rmtree(folder)           # made by this check
finish(p, results)
