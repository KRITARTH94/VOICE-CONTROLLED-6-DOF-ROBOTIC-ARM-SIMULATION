"""Dynamic Movement Primitive (DMP): one smooth, adjustable description of a taught movement.

For each joint, a spring and damper pull the joint towards a target r that travels smoothly from the
start to the goal. A learned push f, made of 25 overlapping bumps, adds the shape of the demonstration:

    y'' = K (r - y) + D (r' - y') + r'' + f(s),     f(s) = s * sum(bump_i(s) * w_i) / sum(bump_i(s))

Time is scaled so that every movement runs from 0 to 1. The phase s falls from 1 to 0 in that time, so
the push has faded away at the end and the arm arrives at the goal, wherever the goal was moved to.

The equation is linear in the weights w. So we work out once how the joint responds to each bump alone
(the matrix `response`) and get any path as  y = r + response @ w.  This makes fitting a simple least
squares problem and lets the practice code (pi2.py) try thousands of paths per second.
"""
from functools import lru_cache

import numpy as np
from scipy.signal import lsim

BUMPS = 25
DAMPING = 50.0
STIFFNESS = DAMPING ** 2 / 4        # critically damped: as quick as possible without overshoot
END_WEIGHT = 100.0                  # how much more the end point counts than any other sample


def min_jerk(x):
    """Smooth step from 0 to 1 that starts and ends at rest."""
    return x ** 3 * (10 - 15 * x + 6 * x * x)


@lru_cache(maxsize=16)
def bumps(n):
    """The scaled bumps at n moments: matrix (n, BUMPS)."""
    s = 1 - np.linspace(0, 1, n)
    centres = np.linspace(1, 0, BUMPS)
    width = 1 / (BUMPS - 1)
    psi = np.exp(-0.5 * ((s[:, None] - centres) / width) ** 2)
    return s[:, None] * psi / psi.sum(axis=1, keepdims=True)


@lru_cache(maxsize=16)
def response(n):
    """How far each bump alone moves the joint over time: matrix (n, BUMPS)."""
    fine = max(n, 400)              # solve on a fine grid even if few samples are wanted
    x = np.linspace(0, 1, fine)
    spring = ([1.0], [1.0, DAMPING, STIFFNESS])
    columns = [lsim(spring, push, x)[1] for push in bumps(fine).T]
    if fine == n:
        return np.array(columns).T
    return np.array([np.interp(np.linspace(0, 1, n), x, c) for c in columns]).T


def fit(paths):
    """Weights (BUMPS, joints) that copy one or more demonstrations of shape (n, joints), same n."""
    n = len(paths[0])
    # What is left of each demonstration after taking away the plain start-to-goal movement.
    shape = np.mean([p - travel(p[0], p[-1], n) for p in paths], axis=0)
    weight = np.ones(n)
    weight[-2:] = END_WEIGHT        # last two samples: right place, and at rest
    return np.linalg.lstsq(response(n) * weight[:, None], shape * weight[:, None], rcond=1e-8)[0]


def travel(start, goal, n):
    """The moving target r: straight in joint space, starting and ending at rest."""
    start, goal = np.asarray(start), np.asarray(goal)
    return start + min_jerk(np.linspace(0, 1, n))[:, None] * (goal - start)


def rollout(weights, start, goal, n):
    """The path (n, joints) of a primitive between any start and goal."""
    return travel(start, goal, n) + response(n) @ weights
