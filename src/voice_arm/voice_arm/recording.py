"""Records the arm while it is taught, and cleans the recording up."""
import numpy as np

STEP = 0.02                 # seconds between samples: 50 Hz
STILL_SPEED = 0.01          # rad/s; slower than this in all joints counts as standing still
MIN_TRAVEL = 0.05           # rad; less movement than this is not a lesson


class Recorder:
    """Keeps one sample of the joint angles every 20 ms of simulation time."""

    def __init__(self):
        self.samples = None                 # None means: not recording

    def start(self):
        self.samples = []

    def add(self, time, q):
        if self.samples is None:
            return
        # Half a millisecond of tolerance, because times are rounded.
        if not self.samples or time - self.samples[-1][0] >= STEP - 0.0005:
            self.samples.append((time, np.array(q)))

    def stop(self):
        samples, self.samples = self.samples or [], None
        return samples


def trim(samples):
    """Cut out every part in which the arm stood still, also between two commands.

    Returns a path (N, joints) with STEP seconds between rows, or None if the arm hardly moved.
    Cutting between two halts leaves no jump: the arm is in the same place before and after.
    """
    if len(samples) < 3:
        return None
    time = np.array([t for t, _ in samples])
    q = np.array([x for _, x in samples])
    even = np.arange(time[0], time[-1], STEP)               # a late message must not bend the path
    q = np.array([np.interp(even, time, column) for column in q.T]).T
    moving = np.abs(np.diff(q, axis=0)).max(axis=1) > STILL_SPEED * STEP
    q = np.concatenate([q[:1], q[1:][moving]])
    return q if len(q) > 10 and np.ptp(q, axis=0).max() > MIN_TRAVEL else None


def resample(path, n):
    """The same path with n evenly spaced samples."""
    old, new = np.linspace(0, 1, len(path)), np.linspace(0, 1, n)
    return np.array([np.interp(new, old, column) for column in path.T]).T
