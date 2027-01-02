"""Trains the path network from nothing and saves it for numpy.

    source env.sh && python training/train_path_net.py [--seed 0] [--steps 2600 900] [--out trained/path_net.npz]
Takes some minutes. Don't run it while the simulation runs. No examples are needed: the network invents
problems, proposes paths, and the cost in path_learning.py says how they could be better.
Problems that the robot's network got wrong (memory/missed_paths.jsonl) are practised again and again.
"""
import argparse
import os
import time

import numpy as np
import torch

from arm_model import RealArm
from path_learning import BALL_ARM, cost, MOST_BOXES, path, PathNet, poses, problems
from voice_arm.path_net import missed_problems, NET_FILE

INVENTED = 520              # per step; about a quarter of them is fair and blocked enough to keep
REPEATED = 16               # missed problems per step


def missed():
    """The problems from memory/ as tensors, or None."""
    rows = missed_problems()
    if not rows:
        return None
    boxes, there = torch.zeros(len(rows), MOST_BOXES, 7), torch.zeros(len(rows), MOST_BOXES)
    boxes[..., 3:6] = 0.02
    for i, row in enumerate(rows):
        mine = torch.tensor(row['boxes'], dtype=torch.float32)[:MOST_BOXES]
        boxes[i, :len(mine)], there[i, :len(mine)] = mine, 1
    return [torch.tensor([r['start'] for r in rows], dtype=torch.float32),
            torch.tensor([r['goal'] for r in rows], dtype=torch.float32), boxes, there,
            torch.tensor([r['carrying'] for r in rows])]


def train(net, bank, steps, rate, margin, schedule, rng, again=None):
    optimiser = torch.optim.AdamW(net.parameters(), rate, weight_decay=1e-4)
    plan = schedule(optimiser)
    began = time.time()
    for step in range(steps):
        batch = problems(bank, INVENTED, rng)
        if again is not None:
            some = torch.randint(len(again[0]), (REPEATED,), generator=rng)
            batch = [torch.cat([a, b[some]]) for a, b in zip(batch, again)]
        start, goal, *scene = batch
        loss = cost(path(start, goal, net(start, goal, *scene), 24), *scene, margin).clamp(max=60).mean()
        optimiser.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 5.0)
        optimiser.step()
        plan.step()
        if (step + 1) % max(1, steps // 8) == 0:
            print(f'margin {1000 * margin:.0f} mm, step {step + 1}: cost {loss.item():.2f}, {len(start)} problems, '
                  f'{time.time() - began:.0f} s', flush=True)


def save(net, file):
    """Weights, and where the wrist ball sits, so that no PyTorch is needed to use the network."""
    np.savez(file, **{name: value.numpy() for name, value in net.state_dict().items()},
             wrist=BALL_ARM.middle[BALL_ARM.wrist].numpy())


def make(seed, steps, out, real=None):
    torch.manual_seed(seed)
    rng = torch.Generator().manual_seed(1000 + seed)
    bank = poses(4000, 10 + seed, real or RealArm())
    net, again = PathNet(), missed()
    print(f'{sum(p.numel() for p in net.parameters())} parameters, {len(again[0]) if again else 0} missed problems', flush=True)
    first, second = steps
    train(net, bank, first, 1e-3, 0.025, lambda o: torch.optim.lr_scheduler.OneCycleLR(o, 2e-3, first, pct_start=0.1),
          rng, again)
    save(net, out.replace('.npz', '_narrow.npz'))       # before the wide margin, for the experiment with RL
    train(net, bank, second, 6e-4, 0.045, lambda o: torch.optim.lr_scheduler.CosineAnnealingLR(o, second), rng, again)
    save(net, out)
    print(f'saved {os.path.basename(out)}', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--steps', type=int, nargs=2, default=(2600, 900))
    parser.add_argument('--out', default=NET_FILE)
    args = parser.parse_args()
    torch.set_num_threads(1)            # in this virtual machine two threads are slower than one
    make(args.seed, args.steps, args.out)
