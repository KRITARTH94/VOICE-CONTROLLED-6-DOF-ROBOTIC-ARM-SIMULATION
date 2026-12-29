"""Part 1 check: stack, draw, wave and walls with the simulated arm. Needs a running simulation.

    python checks/check_new_actions.py [shapes | walls]        one half, or both
"""
import sys
import time

import numpy as np
import rclpy

from probe import finish, Probe
from voice_arm.arm_client import ArmClient
from voice_arm.kinematics import ArmKinematics
from voice_arm.objects import CUBE_SIZE, CUBES, WALLS
from voice_arm.pick_place import PLACES
from voice_arm.shapes import CENTRE, SIZE

rclpy.init()
p = Probe()
p.wait_ready()
arm, model = ArmClient(p), ArmKinematics()
arm.wait_ready()
results = []


def do(command, target='', values=()):
    began = time.time()
    ok, answer = arm.send(command, target, values)
    print(f'  {command} {target}: {answer} ({time.time() - began:.1f} s)', flush=True)
    return ok, answer


def path_of(command, target=''):
    p.log = []
    ok, _ = do(command, target)
    p.sleep(0.1)
    log, p.log = p.log, None
    return ok, model.frames(np.array([q for _, q in log]))[0]['tcp'][0]


do('set_speed', values=[1.0])
do('go_to_pose', 'home')

part = sys.argv[1] if len(sys.argv) > 1 else ''

if part != 'walls':
    for shape in ('circle', 'square'):
        ok, path = path_of('draw', shape)
        y, z = (path - CENTRE)[:, 1:].T
        radius = np.hypot(y, z) if shape == 'circle' else np.maximum(abs(y), abs(z))
        drawn = np.abs(radius - SIZE) < 0.003
        # The whole outline counts as drawn if every 10 degrees of it were passed.
        parts = len(set((np.degrees(np.arctan2(y, z))[drawn] // 10).tolist()))
        results.append((f'draw a {shape}', ok and parts == 36, f'{parts} of 36 parts of the outline within 3 mm'))

    ok, path = path_of('wave')
    results.append(('wave', ok and np.ptp(path[:, 1]) > 0.15, f'the hand swings {100 * np.ptp(path[:, 1]):.0f} cm'))

    ok, _ = do('stack', 'green_cube blue_cube')
    p.sleep(0.5)
    offset = 1000 * np.linalg.norm(p.objects['green_cube'] - p.objects['blue_cube'] - [0, 0, CUBE_SIZE])
    results.append(('stack green on blue', ok and offset < 10, f'{offset:.1f} mm off'))
    refused, answer = do('pick', 'blue_cube')
    results.append(('the lower cube is left alone', not refused, f'"{answer}"'))
    taken = do('pick', 'green_cube')[0] and do('place', 'middle')[0]
    p.sleep(0.3)
    error = 1000 * np.linalg.norm(p.objects['green_cube'][:2] - PLACES['middle'])
    results.append(('take it down again', taken and error < 10, f'{error:.1f} mm off'))

if part != 'shapes':
    ok, _ = do('wall', 'add middle')
    wall = p.objects.get('wall_middle')
    again, answer = do('wall', 'add middle')
    results.append(('add a wall', ok and wall is not None and not again, f'a second one is refused: "{answer}"'))
    p.sleep(1)
    wall = p.objects['wall_middle'].copy()
    picked = [do('pick', 'red_cube')[0], do('place', 'right')[0]]
    p.sleep(0.5)
    moved = 1000 * np.linalg.norm(p.objects['wall_middle'] - wall)
    error = 1000 * np.linalg.norm(p.objects['red_cube'][:2] - PLACES['right'])
    results.append(('carry a cube around the wall', all(picked) and moved < 3 and error < 10,
                    f'the wall moved {moved:.2f} mm, the cube is {error:.1f} mm off'))
    ok, _ = do('wall', 'remove')
    again, answer = do('wall', 'remove')
    results.append(('remove the wall', ok and not again and not set(WALLS) & set(p.objects) - {'wall_middle'},
                    f'afterwards: "{answer}"'))

    for side in ('left', 'right'):              # the other walls must leave room to work
        cube = {'left': 'red_cube', 'right': 'blue_cube'}[side]
        do('go_to_pose', 'home')
        ok = do('wall', f'add {side}')[0]
        p.sleep(0.5)
        wall = p.objects[f'wall_{side}'].copy() if ok else 0
        ok = ok and do('pick', cube)[0] and do('place', side)[0]
        p.sleep(0.3)
        moved = 1000 * np.linalg.norm(p.objects.get(f'wall_{side}', np.inf) - wall)
        results.append((f'work next to the {side} wall', ok and moved < 3, f'it moved {moved:.2f} mm'))
        do('wall', 'remove')

do('go_to_pose', 'home')
do('set_speed', values=[0.5])
finish(p, results, part)
