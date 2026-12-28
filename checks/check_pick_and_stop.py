"""Phase 4 check, part 2: pick and place five times, then stop in the middle of motions."""
import threading

import numpy as np
import rclpy

from probe import ARM, Probe, finish, save_rows, wait
from voice_arm.arm_client import ArmClient
from voice_arm.pick_place import PLACES

rclpy.init()
p = Probe()
p.wait_ready()
arm = ArmClient(p)
arm.wait_ready()
arm.send('set_speed', values=[1.0])
results, rows = [], []

arm.send('go_to_pose', 'home')
for cube, place in [('red_cube', PLACES['left']), ('blue_cube', PLACES['right']), ('green_cube', PLACES['middle']),
                    ('red_cube', (0.45, 0.20)), ('blue_cube', (0.45, -0.20))]:
    picked = arm.send('pick', cube)
    placed = arm.send('place', values=place) if picked[0] else (False, 'not picked')
    p.sleep(0.3)
    error = 1000 * np.linalg.norm(p.objects[cube] - [*place, 0.060])
    good = picked[0] and placed[0] and error <= 10
    rows.append([cube, *place, good, round(error, 2)])
    print(cube, picked, placed, f'{error:.2f} mm')
save_rows('pick_and_place.csv', ['cube', 'x', 'y', 'success', 'error_mm'], rows)
results.append(('pick and place', all(r[3] for r in rows),
                f'{sum(r[3] for r in rows)} of 5, largest error {max(r[4] for r in rows):.2f} mm (limit 10)'))

rows = []
for i, (command, target, values) in enumerate([
        ('go_to_pose', 'upright', []), ('go_to_pose', 'home', []), ('move_joint', 'joint_1', [1.2])]):
    p.log = []
    thread = threading.Thread(target=arm.send, args=(command, target, values))
    before = p.q()
    thread.start()
    while np.abs(p.q() - before).max() < 0.25:     # wait until the arm is well on its way
        p.sleep(0.01)
    speed = max(abs(p.velocities[j]) for j in ARM)
    asked = p.now()
    wait(arm.stop())
    p.sleep(1.0)
    thread.join()
    times = np.array([t for t, _ in p.log])
    q = np.array([v for _, v in p.log])
    p.log = None
    # at rest = from here on no joint moves more than 0.001 rad from where the arm ends up
    moving = np.abs(q - q[-1]).max(axis=1) > 0.001
    rest = max(0.0, times[moving][-1] - asked) if moving.any() else 0.0
    rows.append([command, target, round(speed, 3), round(rest, 3)])
save_rows('stop.csv', ['command', 'target', 'speed_when_stopped_rad_s', 'time_to_rest_s'], rows)
results.append(('stop during a motion', all(r[3] <= 0.5 and r[2] > 0.1 for r in rows),
                f'at rest after {", ".join(str(r[3]) for r in rows)} s (limit 0.5), '
                f'from {", ".join(str(r[2]) for r in rows)} rad/s'))
finish(p, results)
