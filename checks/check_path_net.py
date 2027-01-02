"""How good is the path network alone? 300 frozen problems with something in the direct way, checked with the
real meshes. No simulation needed. Needs `scripts/setup_venv.sh train`.

    python checks/check_path_net.py             the network in trained/, and the 3 seeds if they are in results/
    python checks/check_path_net.py --freeze    make data/test/path_problems.json (only once)
"""
import glob
import json
import os
import sys
import time

import numpy as np

from report import report, save_rows

ROOT = os.environ['VOICE_ARM_DIR']
sys.path.insert(0, os.path.join(ROOT, 'training'))
from arm_model import RealArm                                                   # noqa: E402
from path_problems import blocked_problems, success, up_and_over                # noqa: E402
from timing import moments                                                      # noqa: E402
from voice_arm.path_net import NET_FILE, PathNet                                # noqa: E402

FILE = os.path.join(ROOT, 'data', 'test', 'path_problems.json')
COUNT, SEED = 300, 2024
MARGINS = -0.002, 0.010, 0.015          # the planner's own boxes are 2 mm smaller than the real ones


def frozen():
    with open(FILE) as f:
        return [(np.array(t['start']), np.array(t['goal']), np.array(t['boxes']), t['carrying']) for t in json.load(f)]


def freeze(real):
    if os.path.exists(FILE):
        sys.exit('The test problems are frozen. Delete the file only if the robot itself changes.')
    rows = [{'start': s.round(5).tolist(), 'goal': g.round(5).tolist(), 'boxes': b.round(4).tolist(), 'carrying': c}
            for s, g, b, c in blocked_problems(real, COUNT, SEED)]
    with open(FILE, 'w') as f:
        f.write('[\n' + ',\n'.join(map(json.dumps, rows)) + '\n]\n')
    print(f'{len(rows)} problems saved.')


def main():
    real = RealArm()
    if '--freeze' in sys.argv:
        return freeze(real)
    tasks = frozen()
    others = tasks[1:] + tasks[:1]
    net = PathNet()
    began = time.perf_counter()
    learned = [net.plan(*t) for t in tasks]
    each = 1000 * (time.perf_counter() - began) / len(tasks)
    planners = {'direct path': [up_and_over(s, g, 0) for s, g, *_ in tasks],
                'up and over, small lift': [up_and_over(s, g, 0.4) for s, g, *_ in tasks],
                'up and over, big lift': [up_and_over(s, g, 0.7) for s, g, *_ in tasks],
                'network': learned,
                'network, boxes of another problem': [net.plan(t[0], t[1], o[2], t[3]) for t, o in zip(tasks, others)]}
    rows = {}
    for name, paths in planners.items():
        free = [100 * success(real, paths, tasks, m) for m in MARGINS]
        rows[name] = [*free, float(np.median(moments(np.array(paths))[:, -1]))]
        print(f'{name:36}' + ''.join(f'{f:7.1f}%' for f in free) + f'{rows[name][-1]:7.2f} s', flush=True)
    save_rows('path_net.csv', ['planner', 'free_percent', 'free_10mm_percent', 'free_15mm_percent', 'median_seconds'],
              [[n, *(round(v, 2) for v in r)] for n, r in rows.items()])

    results, mine, lift = [], rows['network'], rows['up and over, big lift']
    wrong = rows['network, boxes of another problem']
    results.append(('network alone, boxes 10 mm bigger', mine[1] >= 97, f'{mine[1]:.1f}% of {len(tasks)} blocked problems '
                    f'(target 97%), {each:.1f} ms per plan'))
    results.append(('faster than up and over', mine[3] < 0.8 * lift[3], f'median {mine[3]:.2f} s, up and over {lift[3]:.2f} s '
                    f'with {lift[1]:.1f}% free'))
    results.append(('looks at the boxes', wrong[1] < mine[1] - 20, f'{wrong[1]:.1f}% with the boxes of another problem'))
    seeds = sorted(glob.glob(os.path.join(ROOT, 'logs', 'training', 'path_net_[0-9].npz')))
    if len(seeds) == 3:                 # only on the computer that trained them
        scores = []
        for file in seeds:
            paths = [PathNet(file).plan(*t) for t in tasks]
            scores.append([100 * success(real, paths, tasks, 0.010), float(np.median(moments(np.array(paths))[:, -1]))])
        save_rows('path_net_seeds.csv', ['seed', 'free_10mm_percent', 'median_seconds'],
                  [[i, round(a, 2), round(b, 3)] for i, (a, b) in enumerate(scores)])
        free = sorted(a for a, _ in scores)
        results.append(('3 random seeds, boxes 10 mm bigger', free[0] >= 97, f'middle {free[1]:.1f}%, worst {free[0]:.1f}%'))
    return report(results)


if __name__ == '__main__':
    sys.exit(main())
