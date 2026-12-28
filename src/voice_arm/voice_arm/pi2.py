"""PI2 (policy improvement with path integrals): practising by trial and error.

Each update tries 16 noisy versions of the weights, all calculated without Gazebo. Versions with a
low cost from some moment on get a high share in the new weights for that moment. No gradients needed.
"""
import numpy as np

from .cost import step_costs, total_cost
from .dmp import bumps, response, rollout

TRIALS = 16
UPDATES = 60
SAMPLES = 100               # moments per path while practising
NOISE = 0.06                # rad: how far one bump typically moves a joint in a trial
FINE_NOISE = 0.01           # rad: the same when nothing is wrong and only polishing is left
SMOOTHNESS = 2.0            # neighbouring bumps get similar noise, so trials are smooth, not shaky
NOISE_DECAY = 0.97          # explore widely at first, then ever finer
GREED = 10.0                # how strongly good trials are preferred


def practise(task, weights, start, goal, seed=0, updates=UPDATES, stopped=lambda: False):
    """Returns (best weights, list with the cost after each update, starting with update 0)."""
    rng = np.random.default_rng(seed)
    effect = response(SAMPLES)
    strength = np.abs(effect).max(axis=0)[:, None]
    # Equal noise should move the arm equally far, except for the last bumps, which have faded away.
    size = 1 / np.maximum(strength, 0.1 * strength.max())
    keep_end = _keep_end(effect * size.T)
    apart = np.subtract.outer(np.arange(len(weights)), np.arange(len(weights)))
    blend = np.exp(-0.5 * (apart / SMOOTHNESS) ** 2)
    blend /= np.linalg.norm(blend, axis=1, keepdims=True)
    # Later weights only matter later, so each weight learns from the moments its bump is active.
    # Early moments count more, because they influence everything that follows.
    active = bumps(SAMPLES) * np.arange(SAMPLES, 0, -1)[:, None]
    active = active / active.sum(axis=0)

    base = rollout(weights, start, goal, SAMPLES)
    now = np.zeros_like(weights)                    # what practising has added so far
    best_cost, parts = total_cost(task, base)
    best = now
    # Look far for a way around something, but close by when the path is already free.
    level = NOISE if parts['obstacles'] + parts['limits'] > 0.01 else FINE_NOISE
    curve = [best_cost]
    for update in range(updates):
        if stopped():
            break
        noise = rng.normal(size=(TRIALS, *weights.shape)) * level * NOISE_DECAY ** update
        noise = keep_end @ blend @ noise
        paths = base + effect @ (size * (now + noise))
        cost = sum(step_costs(task, paths).values())
        to_come = np.cumsum(cost[:, ::-1], axis=1)[:, ::-1]                     # (trials, moments)
        spread = np.ptp(to_come, axis=0) + 1e-12
        share = np.exp(-GREED * (to_come - to_come.min(axis=0)) / spread)
        share /= share.sum(axis=0)
        change = np.einsum('kt,tb,kbj->bj', share, active, noise)
        now = now + keep_end @ change
        curve.append(total_cost(task, base + effect @ (size * now))[0])
        if curve[-1] < best_cost:
            best, best_cost = now, curve[-1]
    return weights + size * best, curve


def _keep_end(effect):
    """Matrix that removes the part of a weight change that would move the end point.

    The cost punishes a wrong end point too, but random trials alone never hit it exactly."""
    end = np.array([effect[-1], effect[-1] - effect[-2]])       # position and speed at the end
    return np.eye(effect.shape[1]) - np.linalg.pinv(end) @ end
