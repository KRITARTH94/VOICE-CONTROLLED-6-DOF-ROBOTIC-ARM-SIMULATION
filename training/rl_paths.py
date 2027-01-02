"""Experiment for the report: does reinforcement learning make the path network better?

    python training/rl_paths.py             3 seeds, needs logs/training/path_net_*_narrow.npz from scripts/train_paths.sh

It starts from the network before its training with the wide margin. For each problem it tries 12 random
variations of the proposed path. The exact collision check (real meshes, boxes 15 mm bigger) and the motion time say
how good each one is, and the network is pulled towards the good ones. No derivative of the score is needed.
The comparison is the plain training with the wider margin. Both are tested on the 300 frozen problems.
"""
from concurrent.futures import ProcessPoolExecutor
import os
import sys
import time

import numpy as np
import torch

from arm_model import RealArm
from path_learning import PathNet as TorchNet
from path_problems import blocked_problems, success
from timing import moments
from voice_arm.path_net import bend, PathNet, spline

ROOT = os.environ['VOICE_ARM_DIR']
sys.path.insert(0, os.path.join(ROOT, 'checks'))
ROUNDS, PROBLEMS, VARIATIONS = 72, 64, 12
NOISE, GREED, CRASH = 0.08, 4.0, 3.0    # rad; how strongly good variations are preferred; seconds that a collision costs
WORKERS = 6
REAL = None


def score(job):
    """Seconds of motion, plus a fixed price for a collision, for some paths of one problem."""
    global REAL
    REAL = REAL or RealArm()
    (start, goal, boxes, carrying), points = job
    paths = np.array([bend(start, goal, p) for p in points])
    solid = [REAL.box(b, 0.015) for b in boxes]
    free = np.array([REAL.path_is_free(p[::3], solid, carrying) for p in paths])
    return moments(paths)[:, -1] + CRASH * ~free, free


def improve(file, seed, pool, out):
    """Reinforcement learning, starting from a trained network."""
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    weights = {k: torch.tensor(v) for k, v in np.load(file).items()}
    wrist = weights.pop('wrist')
    net = TorchNet()
    net.load_state_dict(weights)
    optimiser = torch.optim.AdamW(net.parameters(), 2e-4, weight_decay=1e-4)
    smooth = np.linalg.cholesky(np.exp(-0.5 * np.subtract.outer(np.arange(6), np.arange(6)) ** 2 / 1.5) + 1e-6 * np.eye(6))
    tasks = blocked_problems(REAL or RealArm(), ROUNDS * PROBLEMS // 3, 5000 + seed)     # each comes three times
    curve = []
    for number in range(ROUNDS):
        mine = [tasks[i] for i in rng.choice(len(tasks), PROBLEMS, replace=False)]
        batch = tensors(mine)
        with torch.no_grad():
            points = net(*batch).double().numpy()
        noise = NOISE * np.einsum('kl,pvlj->pvkj', smooth, rng.normal(size=(PROBLEMS, VARIATIONS, 6, 6)))
        tries = points[:, None] + np.concatenate([np.zeros((PROBLEMS, 1, 6, 6)), noise], 1)
        prices, free = map(np.array, zip(*pool.map(score, zip(mine, tries), chunksize=4)))
        share = np.exp(-GREED * (prices - prices.min(1, keepdims=True)))
        share /= share.sum(1, keepdims=True)
        target = torch.tensor(np.einsum('pv,pvkj->pkj', share, tries), dtype=torch.float32)
        curve.append(float(free[:, 0].mean()))
        for _ in range(8):
            loss = ((net(*batch) - target) ** 2).sum((1, 2)).mean()
            optimiser.zero_grad()
            loss.backward()
            optimiser.step()
        if number % 12 == 11:
            print(f'  seed {seed}, round {number + 1}: {100 * np.mean(curve[-12:]):.1f}% of the proposals free', flush=True)
    np.savez(out, **{k: v.numpy() for k, v in net.state_dict().items()}, wrist=wrist.numpy())


def tensors(tasks):
    most = max(len(t[2]) for t in tasks)
    boxes, there = np.full((len(tasks), most, 7), 0.02), np.zeros((len(tasks), most))
    for i, t in enumerate(tasks):
        boxes[i, :len(t[2])], there[i, :len(t[2])] = t[2], 1
    f = [torch.tensor(np.array(a), dtype=torch.float32) for a in ([t[0] for t in tasks], [t[1] for t in tasks], boxes, there)]
    return [*f, torch.tensor([t[3] for t in tasks])]


def main():
    from check_path_net import frozen
    from report import save_rows
    torch.set_num_threads(1)
    real, rows, tests = RealArm(), [], frozen()
    with ProcessPoolExecutor(WORKERS) as pool:
        for seed in range(3):
            base = os.path.join(ROOT, 'logs', 'training', f'path_net_{seed}')
            began = time.time()
            improve(base + '_narrow.npz', seed, pool, base + '_rl.npz')
            spent = time.time() - began
            for name, file in (('25 mm margin', '_narrow'), ('25 mm margin, then RL', '_rl'), ('25 mm, then 45 mm margin', '')):
                paths = [PathNet(base + file + '.npz').plan(*t) for t in tests]
                failed = 100 * (1 - success(real, paths, tests, 0.015))
                rows.append([name, seed, round(failed, 2), round(float(np.median(moments(np.array(paths))[:, -1])), 3),
                             round(spent) if file == '_rl' else ''])
                print(rows[-1], flush=True)
    save_rows('path_rl.csv', ['training', 'seed', 'failures_15mm_percent', 'median_seconds', 'rl_seconds'], rows)


if __name__ == '__main__':
    assert spline(10)[0].shape == (10, 6)
    main()
