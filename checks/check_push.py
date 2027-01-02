"""Phase 10 A: 20 frozen pushes that were never practised, and "push the box" through the skill node.

    python checks/check_push.py [side|front|cube]      needs the simulation with skills:=false

The networks learn only from trained/push_tries.jsonl (training/learn_push.py). During the 20 pushes nothing is learned.
"""
import os
import shutil
import sys
import tempfile

MEMORY = tempfile.mkdtemp(prefix='voice_arm_memory_')
os.environ['VOICE_ARM_MEMORY'] = MEMORY                     # your own pushes stay untouched
sys.path.insert(0, os.path.join(os.environ['VOICE_ARM_DIR'], 'training'))

import numpy as np                                          # noqa: E402
import rclpy                                                # noqa: E402

from learn_push import error, frozen, Table                 # noqa: E402
from probe import finish, save_rows, SkillNodeProcess       # noqa: E402
from voice_arm import push                                  # noqa: E402
from voice_arm.objects import OBSTACLE                      # noqa: E402

what = (sys.argv[1:] or ['side'])[0]
kind = 'cube side' if what == 'cube' else f'box {what}'
rclpy.init()
table = Table('green_cube' if what == 'cube' else OBSTACLE)
model = push.load_models([push.TRIES]).get(kind)
if model is None or not model.nets:
    raise SystemExit(f'nothing learned for {kind}: run training/learn_push.py {what}')
rows, results = [], []
for start, goal in frozen(what):
    if what == 'front' and goal[0] > start[0]:
        continue                        # forward is out of reach, see push.LIMITS
    before = {n: p.copy() for n, p in table.probe.objects.items() if n != table.thing}
    numbers, result, message = table.push(start, goal, model.choose(start, goal))
    others = max((1000 * np.linalg.norm(table.probe.objects[n] - p) for n, p in before.items()), default=0)
    rows.append([what, *start, *goal, *np.round(numbers, 4), round(error(result), 2), result is not None and bool(result[3]), round(others, 2), message])
    print(rows[-1], flush=True)
save_rows(f'push_{what}.csv', ['what', 'x', 'y', 'goal_x', 'goal_y', 'tilt', 'height', 'sideways', 'speed', 'extra', 'error_mm', 'fell', 'others_mm', 'message'], rows)
errors = np.array([r[-4] for r in rows])
fell, good = sum(r[-3] for r in rows), int((errors <= 10).sum())
results.append((f'{len(rows)} new pushes ({what})', bool(np.median(errors) <= 6 and good >= 0.85 * len(rows) and fell <= 1),
                f'median error {np.median(errors):.1f} mm (target 6), {good} of {len(rows)} within 10 mm (target {int(np.ceil(0.85 * len(rows)))}), {fell} fell over (target 1 at most), '
                f'{int(np.isinf(errors).sum())} failed, {len(model.seen)} tries learned from'))
results.append((f'nothing else was moved ({what})', max(r[-2] for r in rows) < 1, f'{max(r[-2] for r in rows):.2f} mm at most'))

if what == 'side':
    table.arm.send('go_to_pose', 'home')
    table.put(0.35, 0.06)
    node = SkillNodeProcess(table.probe, tempfile.mkdtemp(prefix='voice_arm_skills_'))
    ok, message = node.client.send('push', f'{OBSTACLE} right', [0.12])
    table.probe.sleep(0.5)
    off = 1000 * np.linalg.norm(table.probe.objects[OBSTACLE][:2] - [0.35, -0.06])
    with open(push.MY_TRIES) as f:
        learned = len(f.readlines())
    results.append(('"push the box 12 cm to the right"', ok and off < 15 and learned == 1, f'"{message}", {off:.1f} mm off, {learned} try remembered'))
    ok, message = node.client.send('push', f'{OBSTACLE} left', [0.45])
    results.append(('a push off the table is refused', not ok, f'"{message}"'))
    node.close()
table.done()
shutil.rmtree(MEMORY)
finish(table.probe, results, what)
