"""The neural network that proposes a way around obstacles. Plain numpy, about 1 ms per plan.

It was trained by training/train_path_net.py. From the start, the goal and the boxes on the table it
calculates 6 control points per joint. They bend the direct path as a smooth curve (a cubic B-spline);
start and goal stay exact. It only proposes: MoveIt checks every path before the arm moves.

A box is (x, y, yaw, half length x, half length y, height, underside above the table), in metres.
"""
from functools import lru_cache
import json
import os

import numpy as np

from .kinematics import ArmKinematics
from .objects import TABLE_TOP

KNOTS = 6                   # control points per joint
POSES = 100                 # on the way from start to goal
ROOT = os.environ.get('VOICE_ARM_DIR', '.')
NET_FILE = os.path.join(ROOT, 'trained', 'path_net.npz')
MISSED_FILE = os.path.join(ROOT, 'memory', 'missed_paths.jsonl')


@lru_cache(maxsize=8)
def spline(n):
    """Cubic B-spline with both ends fixed: matrix (n, KNOTS), and the smooth step from 0 to 1."""
    t = np.linspace(0, 1, n)
    knots = np.array([0.0] * 4 + [i / (KNOTS - 1) for i in range(1, KNOTS - 1)] + [1.0] * 4)
    b = [((t >= knots[i]) & (t < knots[i + 1])).astype(float) for i in range(len(knots) - 1)]
    b[KNOTS + 1] = ((t >= knots[KNOTS + 1]) & (t <= 1)).astype(float)
    for p in range(1, 4):
        b = [((t - knots[i]) / (knots[i + p] - knots[i]) if knots[i + p] > knots[i] else 0) * b[i]
             + ((knots[i + p + 1] - t) / (knots[i + p + 1] - knots[i + 1]) if knots[i + p + 1] > knots[i + 1] else 0)
             * b[i + 1] for i in range(len(b) - 1)]
    return np.stack(b, 1)[:, 1:-1], t ** 3 * (10 - 15 * t + 6 * t * t)


def bend(start, goal, points, n=POSES):
    """The direct path, bent by control points (KNOTS, 6): n poses from start to goal."""
    curve, step = spline(n)
    start, goal = np.asarray(start, float), np.asarray(goal, float)
    return start + step[:, None] * (goal - start) + curve @ points


def as_box(position, rotation, size):
    """A box in any position -> the upright box around it, as the network sees it."""
    edges = np.asarray(rotation) * np.asarray(size, float)          # columns: its three edges
    lying = np.linalg.norm(edges[:2], axis=0)
    along = edges[:2, int(np.argmax(lying))]                        # the longest edge seen from above
    yaw = float(np.arctan2(along[1], along[0]))
    yaw = (yaw + np.pi / 2) % np.pi - np.pi / 2
    c, s = np.cos(yaw), np.sin(yaw)
    half = np.abs(np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]]) @ edges).sum(axis=1) / 2
    return np.array([position[0], position[1], yaw, half[0], half[1], 2 * half[2],
                     max(0.0, position[2] - half[2] - TABLE_TOP)])


def features(boxes):
    """What the network gets to know about each box (n, 8)."""
    x, y, yaw, hx, hy, height, under = np.asarray(boxes, float).reshape(-1, 7).T
    return np.stack([(x - .45) / .1, y / .25, np.sin(2 * yaw), np.cos(2 * yaw) * (hx - hy) / .05, (hx - .05) / .03,
                     (hy - .05) / .03, (under + height - .25) / .15, under / .2], -1)


class PathNet:
    def __init__(self, file=NET_FILE, arm=None):
        self.weights, self.arm = dict(np.load(file)), arm or ArmKinematics()

    def _run(self, x, name):
        """Layers with the SiLU function x / (1 + exp(-x)) in between."""
        numbers = sorted(int(k.split('.')[1]) for k in self.weights if k.startswith(name) and k.endswith('weight'))
        for i in numbers:
            x = x @ self.weights[f'{name}.{i}.weight'].T + self.weights[f'{name}.{i}.bias']
            x = x / (1 + np.exp(-np.clip(x, -50, 50))) if i < numbers[-1] else x
        return x

    def control_points(self, start, goal, boxes, carrying=False):
        seen = self._run(features(boxes), 'boxes')
        links, _ = self.arm.frames(np.array([start, goal]))
        wrist = links['link6'][0] + links['link6'][1] @ self.weights['wrist']
        places = np.concatenate([links['tcp'][0], wrist], 1).ravel()
        return self._run(np.concatenate([start, goal, places, np.sin(3 * places), np.cos(3 * places), [float(carrying)],
                                         np.maximum(seen.max(0), -3), seen.sum(0)]), 'body').reshape(KNOTS, 6)

    def plan(self, start, goal, boxes, carrying=False, n=POSES):
        """n poses (n, 6) from start to goal, still to be checked."""
        return bend(start, goal, self.control_points(start, goal, boxes, carrying), n)


def remember_missed(start, goal, boxes, carrying, file=MISSED_FILE):
    """Keep a problem that the network got wrong. The next training practises on it."""
    row = {'start': start, 'goal': goal, 'boxes': boxes, 'carrying': bool(carrying)}
    row = {k: np.round(v, 5).tolist() if k != 'carrying' else v for k, v in row.items()}
    try:
        os.makedirs(os.path.dirname(file), exist_ok=True)
        with open(file, 'a') as f:
            f.write(json.dumps(row) + '\n')
    except OSError:
        pass


def missed_problems(file=MISSED_FILE):
    try:
        with open(file) as f:
            return [json.loads(line) for line in f if line.strip()]
    except FileNotFoundError:
        return []
