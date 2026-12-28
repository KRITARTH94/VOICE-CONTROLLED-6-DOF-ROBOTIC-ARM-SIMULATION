"""Phase 6 check, part 3: learning curves for 5 random seeds. Needs no simulation.

The task is the obstacle test: from (0.45, 0.20, 0.25) to (0.45, -0.20, 0.25) with a box at (0.45, 0).
"""
from concurrent.futures import ProcessPoolExecutor
import os
import time

os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')      # one core per seed is quicker than sharing
import numpy as np                                      # noqa: E402

from report import report, save_rows                    # noqa: E402
from voice_arm import dmp                               # noqa: E402
from voice_arm.clearance import ArmShape                # noqa: E402
from voice_arm.cost import Task                         # noqa: E402
from voice_arm.objects import CUBE_REST_Z, CUBES, OBSTACLE_SIZE, TABLE_TOP      # noqa: E402
from voice_arm.pi2 import practise, SAMPLES             # noqa: E402

HOME = np.array([-0.491, -0.334, 0.840, 0.0, 2.635, -2.062])
SEEDS = range(5)


def make_task():
    shape = ArmShape()
    arm, down = shape.kinematics, shape.kinematics.tcp(HOME)[1]
    path = [arm.inverse([0.45, 0.20, 0.25], down, HOME)]
    for part in dmp.min_jerk(np.linspace(0, 1, 200))[1:]:
        path.append(arm.inverse([0.45, 0.20 - 0.40 * part, 0.25], down, path[-1]))
    weights = dmp.fit([np.array(path)])
    boxes = [(np.array([0.45, 0, TABLE_TOP + OBSTACLE_SIZE[2] / 2]), np.eye(3), OBSTACLE_SIZE)]
    boxes += [(np.array([x, y, CUBE_REST_Z]), np.eye(3), (0.04,) * 3)
              for name, (x, y, _) in CUBES.items() if name != 'green_cube']
    return Task(shape, dmp.rollout(weights, path[0], path[-1], SAMPLES), path[-1], boxes), weights, path[0]


def run(seed):
    task, weights, start = make_task()
    began = time.time()
    better, costs = practise(task, weights, start, task.goal, seed)
    seconds = time.time() - began
    frames = task.shape.kinematics.frames
    gaps = [1000 * task.shape.distances(frames(dmp.rollout(w, start, task.goal, 400))[0], task.boxes[:1])[0].min()
            for w in (weights, better)]
    drift = np.abs(dmp.rollout(better, start, task.goal, 400)[-1] - task.goal).max()
    return costs, seconds, gaps, drift


if __name__ == '__main__':
    with ProcessPoolExecutor(5) as pool:
        runs = list(pool.map(run, SEEDS))
    save_rows('learning_curves.csv', ['update', *[f'seed_{s}' for s in SEEDS]],
              [[u, *[round(r[0][u], 5) for r in runs]] for u in range(len(runs[0][0]))])
    rows = [[s, round(c[0], 3), round(min(c), 3), round(g[0], 1), round(g[1], 1), round(d, 6), round(t, 1)]
            for s, (c, t, g, d) in zip(SEEDS, runs)]
    save_rows('learning_summary.csv', ['seed', 'cost_before', 'cost_after', 'clearance_before_mm',
                                       'clearance_after_mm', 'end_drift_rad', 'seconds'], rows)
    good = all(r[2] < r[1] and r[4] > 0 and r[5] < 0.001 for r in rows)
    raise SystemExit(report([('learning curves, 5 seeds', good, (
        f'cost {rows[0][1]} before, {min(r[2] for r in rows)} to {max(r[2] for r in rows)} after; clearance '
        f'{rows[0][3]:.0f} mm before, {min(r[4] for r in rows):.0f} to {max(r[4] for r in rows):.0f} mm after; '
        f'end point moved {max(r[5] for r in rows):.6f} rad'))]))
