"""What makes one path better than another. Lower is better.

path length    metres travelled by the tool
jerkiness      sudden changes of acceleration
obstacles      coming closer than 6 cm to an object, or 2 cm to the table
joint limits   coming closer than 0.1 rad to a limit
end point      missing the goal
shape          moving away from the taught path. Without it, practising a wave would flatten it into
               a straight line, because that is the shortest path.
"""
from dataclasses import dataclass, field

import numpy as np

SAFE_DISTANCE, SAFE_TABLE, SAFE_ANGLE = 0.06, 0.02, 0.1
WEIGHTS = {'length': 0.3, 'jerk': 2e-7, 'obstacles': 60.0, 'limits': 20.0, 'end': 1000.0, 'shape': 10.0}


@dataclass
class Task:
    """Everything the cost depends on besides the path."""
    shape: object                       # ArmShape
    taught: np.ndarray                  # the taught path (n, 6)
    goal: np.ndarray
    boxes: list = field(default_factory=list)


def step_costs(task, paths):
    """Costs of paths (K, n, 6), split by moment: {name: (K, n)}. The sum over all is the total."""
    trials, n, joints = paths.shape
    flat = paths.reshape(-1, joints)
    arm = task.shape.kinematics

    links, _ = arm.frames(flat)
    tool = links['tcp'][0].reshape(trials, n, 3)
    length = np.zeros((trials, n))
    length[:, 1:] = np.linalg.norm(np.diff(tool, axis=1), axis=2)

    # Third derivative in scaled time (the movement lasts from 0 to 1).
    jerk = np.zeros((trials, n))
    jerk[:, 3:] = ((np.diff(paths, 3, axis=1) * (n - 1) ** 3) ** 2).sum(axis=2) / n

    to_box, to_table = (d.reshape(trials, n) for d in task.shape.distances(links, task.boxes))
    obstacles = (np.maximum(SAFE_DISTANCE - to_box, 0) / SAFE_DISTANCE) ** 2 / n \
        + (np.maximum(SAFE_TABLE - to_table, 0) / SAFE_TABLE) ** 2 / n

    past = np.maximum(arm.lower + SAFE_ANGLE - paths, 0) + np.maximum(paths - arm.upper + SAFE_ANGLE, 0)
    end = np.zeros((trials, n))
    end[:, -1] = ((paths[:, -1] - task.goal) ** 2).sum(axis=1)
    parts = {'length': length, 'jerk': jerk, 'obstacles': obstacles,
             'limits': (past ** 2).sum(axis=2) / (SAFE_ANGLE ** 2 * n), 'end': end,
             'shape': ((paths - task.taught) ** 2).sum(axis=2) / n}
    return {name: WEIGHTS[name] * value for name, value in parts.items()}


def total_cost(task, path):
    """(total, {part: cost}) of one path (n, 6)."""
    parts = {name: float(value.sum()) for name, value in step_costs(task, path[None]).items()}
    return sum(parts.values()), parts
