"""Phase 3 check: holding still, single-joint moves, gripper and simulation speed."""
import time

import numpy as np
import rclpy

from probe import ARM, FINGERS, Probe, finish, save_rows

HOME = np.array([-0.491, -0.334, 0.840, 0.0, 2.635, -2.062])

rclpy.init()
p = Probe()
p.wait_ready()
p.move_arm(HOME, 1.0)
p.sleep(1.0)
results, rows = [], []

# 1. hold home for 10 s, and measure the simulation speed meanwhile
p.log = []
wall, sim = time.time(), p.now()
p.sleep(10.0)
speed = (p.now() - sim) / (time.time() - wall)
drift = np.abs(np.array([q for _, q in p.log]) - HOME).max()
p.log = None
results.append(('hold home 10 s', drift < 0.01, f'largest error {drift:.5f} rad (limit 0.01)'))
results.append(('simulation speed', speed >= 0.8, f'{speed:.3f} of real time (limit 0.8)'))
rows += [('hold_error_rad', drift), ('real_time_factor', speed)]

# 2. each joint on its own
for i, joint in enumerate(ARM):
    target = HOME.copy()
    target[i] += 0.4 if i != 4 else -0.4     # joint_5 starts near its upper limit
    p.move_arm(target, 1.2)
    p.sleep(0.3)
    error = np.abs(p.q() - target)
    others = np.delete(error, i).max()
    results.append((f'{joint} alone', error.max() < 0.01, f'error {error[i]:.5f} rad, other joints {others:.5f}'))
    rows.append((f'{joint}_error_rad', error[i]))
    p.move_arm(HOME, 1.2)

# 3. gripper
for name, opening in (('close', 0.001), ('open', 0.038)):
    p.move_gripper(opening)
    p.sleep(0.4)
    error = np.abs(p.q(FINGERS) - opening).max()
    results.append((f'gripper {name}', error < 0.002, f'error {1000 * error:.2f} mm'))
    rows.append((f'gripper_{name}_error_m', error))

heights = {n: p.objects[n][2] for n in ('red_cube', 'green_cube', 'blue_cube')}
on_table = all(abs(z - 0.060) < 0.002 for z in heights.values())
results.append(('cubes rest on the table', on_table, ', '.join(f'{n} z={z:.4f}' for n, z in heights.items())))
save_rows('simulation.csv', ['measure', 'value'], rows)
finish(p, results)
