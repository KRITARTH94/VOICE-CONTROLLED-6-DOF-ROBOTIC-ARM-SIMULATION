"""The fastest safe timing for a given path, within the speed and acceleration limits of every joint.

It walks along the path twice: backwards to see how fast the arm may be at each point and still slow down in time, then
forwards as fast as that allows. MoveIt's time-optimal parameterization does the same job; this one needs no ROS and can
time many paths at once.
"""
import numpy as np

SPEED = np.array([1.5, 1.2, 1.5, 2.0, 2.0, 2.5])            # rad/s and rad/s^2, as in moveit.yaml
ACCELERATION = np.array([2.0, 1.5, 2.0, 3.0, 3.0, 4.0])
FIRST, SECOND = np.triu_indices(16, 1)


def moments(paths, scale=1.0):
    """When each pose is reached: paths (many, n, 6) -> seconds (many, n). The last column is the duration."""
    many, n, _ = paths.shape
    h = 1 / (n - 1)
    slope = np.gradient(paths, h, axis=1, edge_order=2)
    bend = np.gradient(slope, h, axis=1, edge_order=2)
    top = ((scale * SPEED / np.maximum(np.abs(slope), 1e-9)).min(-1)) ** 2
    force, zero = np.tile(scale * ACCELERATION, (many, 1)), np.zeros(many)

    def limits(i, after):
        """All rules at point i as  p x + r u <= b.  x: speed along the path squared, u: acceleration along it."""
        p = np.concatenate([bend[:, i], -bend[:, i], np.tile([1.0, -1.0, 1.0, -1.0], (many, 1))], 1)
        r = np.concatenate([slope[:, i], -slope[:, i], np.tile([0.0, 0.0, 2 * h, -2 * h], (many, 1))], 1)
        return p, r, np.concatenate([force, force, np.stack([top[:, i], zero, after, zero], 1)], 1)

    fastest = np.zeros((many, n))                           # at the end the arm stands still
    for i in range(n - 2, -1, -1):
        p, r, b = limits(i, fastest[:, i + 1])
        det = p[:, FIRST] * r[:, SECOND] - p[:, SECOND] * r[:, FIRST]
        cross = np.abs(det) > 1e-12
        det = np.where(cross, det, 1)
        x = (b[:, FIRST] * r[:, SECOND] - b[:, SECOND] * r[:, FIRST]) / det
        u = (p[:, FIRST] * b[:, SECOND] - p[:, SECOND] * b[:, FIRST]) / det
        fine = (p[:, None] * x[..., None] + r[:, None] * u[..., None] <= b[:, None] + 1e-7 * (1 + np.abs(b[:, None]))).all(-1)
        fastest[:, i] = np.maximum(np.where(cross & fine, x, -1).max(1), 0)
    x, t = np.zeros(many), [np.zeros(many)]
    for i in range(n - 1):
        p, r, b = limits(i, fastest[:, i + 1])
        up = r > 1e-12
        u = np.where(up, (b - p * x[:, None]) / np.where(up, r, 1), np.inf).min(1)
        then = np.clip(x + 2 * h * u, 1e-10, np.maximum(fastest[:, i + 1], 1e-10))
        t.append(t[-1] + 2 * h / (np.sqrt(np.maximum(x, 0)) + np.sqrt(then)))
        x = then
    return np.stack(t, 1)


def timed(path, scale=1.0, step=0.02):
    """One path (n, 6) -> times, poses and joint speeds every 20 ms, ready for a JointTrajectory."""
    when = moments(path[None], scale)[0]
    t = np.linspace(0, when[-1], max(3, int(np.ceil(when[-1] / step)) + 1))
    along, even = np.interp(t, when, np.linspace(0, 1, len(path))), np.linspace(0, 1, len(path))
    poses = np.array([np.interp(along, even, column) for column in path.T]).T
    speeds = np.gradient(poses, t, axis=0)
    speeds[[0, -1]] = 0
    return t, poses, speeds
