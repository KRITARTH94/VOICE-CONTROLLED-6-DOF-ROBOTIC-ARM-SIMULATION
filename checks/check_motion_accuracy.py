"""Phase 4 check, part 1: random targets, straight lines and refusing the table."""
import numpy as np
import rclpy

from probe import Probe, finish, save_rows
from voice_arm.arm_client import ArmClient
from voice_arm.kinematics import ArmKinematics

rclpy.init()
p = Probe()
p.wait_ready()
arm, model = ArmClient(p), ArmKinematics()
arm.wait_ready()
arm.send('set_speed', values=[1.0])
results = []


def tcp():
    return model.tcp(p.q())[0]


# 30 random targets in the area the arm should reach
rng = np.random.default_rng(1)
rows = []
arm.send('go_to_pose', 'home')
for i in range(30):
    target = rng.uniform([0.30, -0.40, 0.07], [0.55, 0.40, 0.40])
    ok, message = arm.send('move_to', values=target)
    p.sleep(0.1)
    error = 1000 * np.linalg.norm(tcp() - target)
    rows.append([i + 1, *target.round(4), ok, round(error, 3), message])
    if not ok or error > 5:
        print('missed:', target.round(3), message, f'{error:.2f} mm')
good = sum(r[4] and r[5] <= 5 for r in rows)
worst = max((r[5] for r in rows if r[4]), default=float('nan'))
save_rows('random_targets.csv', ['target', 'x', 'y', 'z', 'accepted', 'error_mm', 'message'], rows)
results.append(('random targets', good >= 29, f'{good} of 30 within 5 mm, largest error {worst:.2f} mm'))

# straight moves
rows = []
for offset in ([0, 0.10, 0], [0, -0.20, 0], [0.10, 0, 0], [-0.10, 0, 0.05], [0, 0, -0.15], [0.05, 0.15, 0.10]):
    arm.send('go_to_pose', 'home') if offset[1] == 0.10 else None
    p.sleep(0.1)
    start = tcp()
    p.log = []
    ok, message = arm.send('move_by', values=offset)
    p.sleep(0.1)
    path = model.frames(np.array([q for _, q in p.log]))[0]['tcp'][0]
    p.log = None
    direction = np.array(offset) / np.linalg.norm(offset)
    rel = path - start
    off_line = 1000 * np.linalg.norm(rel - np.outer(rel @ direction, direction), axis=1).max()
    end = 1000 * np.linalg.norm(tcp() - start - offset)
    rows.append([*offset, ok, round(off_line, 3), round(end, 3)])
save_rows('straight_moves.csv', ['dx', 'dy', 'dz', 'accepted', 'off_line_mm', 'end_error_mm'], rows)
results.append(('straight moves', all(r[3] and r[4] <= 2 and r[5] <= 2 for r in rows),
                f'largest distance from the line {max(r[4] for r in rows):.2f} mm (limit 2), '
                f'largest end error {max(r[5] for r in rows):.2f} mm'))

# a target inside the table
before = p.q()
ok, message = arm.send('move_to', values=[0.45, 0.10, 0.055])
p.sleep(0.3)
moved = np.abs(p.q() - before).max()
results.append(('target inside the table', not ok and moved < 1e-3, f'refused with "{message}"'))
finish(p, results)
