"""Safety check for paths that did not come from MoveIt, such as learned ones."""
import numpy as np

from .errors import MotionError
from .kinematics import ARM_JOINTS

MAX_STEP = 0.02     # rad between two collision checks


def dense_path(q):
    """Add poses in between so that no joint turns more than MAX_STEP from one to the next."""
    out = [q[:1]]
    for a, b in zip(q[:-1], q[1:]):
        n = max(1, int(np.ceil(np.abs(b - a).max() / MAX_STEP)))
        out.append(a + (b - a) * np.linspace(0, 1, n + 1)[1:, None])
    return np.concatenate(out)


def check_trajectory(planner, trajectory):
    """Raise MotionError unless joint limits, speeds and collisions are all fine."""
    q = check_limits(planner, trajectory)
    if planner.first_collision(dense_path(q)) is not None:
        raise MotionError('That path would hit something.')


def check_limits(planner, trajectory):
    """Everything except collisions. Returns the poses (N, 6)."""
    if list(trajectory.joint_names) != ARM_JOINTS or len(trajectory.points) < 2:
        raise MotionError('That path is not complete.')
    q = np.array([p.positions for p in trajectory.points])
    t = np.array([p.time_from_start.sec + p.time_from_start.nanosec * 1e-9 for p in trajectory.points])
    arm = planner.kinematics
    if not np.isfinite(q).all() or (np.diff(t) <= 0).any():
        raise MotionError('That path is not valid.')
    if (q < arm.lower).any() or (q > arm.upper).any():
        joint = int(np.argmax(np.maximum(arm.lower - q, q - arm.upper).max(axis=0)))
        raise MotionError(f'That path goes past the limit of joint {joint + 1}.')
    speed = np.abs(np.diff(q, axis=0)) / np.diff(t)[:, None]
    if (speed > arm.max_velocity).any():
        raise MotionError('That path is too fast for my joints.')
    return q
