"""Problems for testing the path network, checked with the real meshes, and the simple planners it has to beat."""
import numpy as np
import torch

from path_learning import poses, problems
from voice_arm.path_net import bend, spline


def blocked_problems(real, count, seed):
    """(start, goal, boxes, carrying): start and goal are free, and the direct path hits something."""
    out, rng = [], torch.Generator().manual_seed(seed)
    bank = poses(1000, seed + 1, real)
    while len(out) < count:
        for start, goal, boxes, there, carrying in zip(*problems(bank, 1000, rng)):
            start, goal = start.double().numpy(), goal.double().numpy()
            boxes, carrying = boxes[there > 0].double().numpy(), bool(carrying)
            solid = [real.box(b) for b in boxes]
            if real.is_free(start, solid, carrying) and real.is_free(goal, solid, carrying) and not all(
                    real.is_free(q, solid, carrying) for q in start + spline(24)[1][:, None] * (goal - start)):
                out.append((start, goal, boxes, carrying))
    return out[:count]


def up_and_over(start, goal, lift):
    """A detour without any learning: always lift the arm by the same amount in the middle. 0: the direct path."""
    points = np.zeros((6, 6))
    points[:, 1] = -lift * np.array([.6, 1, 1, 1, 1, .6])
    points[:, 2] = -.3 * lift * np.array([.6, 1, 1, 1, 1, .6])
    return bend(start, goal, points)


def success(real, paths, tasks, margin):
    """Share of the paths that are free when every box is `margin` bigger on each side."""
    return float(np.mean([real.path_is_free(path[::2], [real.box(b, margin) for b in boxes], carrying)
                          for path, (_, _, boxes, carrying) in zip(paths, tasks)]))
