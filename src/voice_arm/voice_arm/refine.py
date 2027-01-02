"""Changing a learned movement with one word: bigger, smaller, higher, lower, faster or slower.

bigger, smaller   the movement is a primitive: the plain way from start to goal, plus a shape that depends
                  linearly on the weights. So scaling the weights scales the shape. A long way with nearly no shape is
                  scaled about its middle instead, and a new primitive is fitted to it.
higher, lower     the whole path of the tool is moved up or down, and a new primitive is fitted to it.
faster, slower    another duration.
"""
import numpy as np

from . import dmp
from .errors import MotionError
from .playback import safe_duration
from .skill_store import FIT_SAMPLES, Version

SCALE = {'bigger': 1.35, 'smaller': 0.7}
PACE = {'faster': 0.7, 'slower': 1.4}
SHIFT = {'higher': 1, 'lower': -1}
ENOUGH = 0.15                       # a smaller change of the size can hardly be seen
SHARE, LEAST = 0.20, 0.04           # of the mean height above the table plate; metres
WORDS = (*SCALE, *PACE, *SHIFT)


def moved(arm, path, places):
    """(weights, start, goal) of a movement whose tool goes through other places, turned as before."""
    out, q = [], path[0]
    for p, r in zip(places, arm.frames(path)[0]['tcp'][1]):
        q = arm.inverse(p, r, q)
        if q is None or out and np.abs(q - out[-1]).max() > 0.2:
            raise MotionError('That is out of my reach.')
        out.append(q)
    return dmp.fit([np.array(out)]), out[0].tolist(), out[-1].tolist()


def refined(version, word, arm):
    """A new version of a movement. Raises MotionError if the arm can't do it."""
    weights, start, goal, duration = np.array(version.weights), version.start, version.goal, version.duration
    path = version.path(FIT_SAMPLES)
    if word in SCALE:
        weights = weights * SCALE[word]
        tool = arm.frames(path)[0]['tcp'][0]
        after = arm.frames(dmp.rollout(weights, start, goal, FIT_SAMPLES))[0]['tcp'][0]
        if abs(np.ptp(after, axis=0).max() / np.ptp(tool, axis=0).max() - 1) < ENOUGH:
            middle = (tool.min(axis=0) + tool.max(axis=0)) / 2
            middle[2] = tool[:, 2].min()                        # never closer to the table
            weights, start, goal = moved(arm, path, middle + SCALE[word] * (tool - middle))
    elif word in PACE:
        now = safe_duration(path, duration)
        duration = now * PACE[word]
        if word == 'faster' and safe_duration(path, duration) > 0.9 * now:
            raise MotionError('I cannot do it any faster.')
    elif word in SHIFT:
        position = arm.frames(path)[0]['tcp'][0]
        shift = SHIFT[word] * max(LEAST, SHARE * position[:, 2].mean())
        weights, start, goal = moved(arm, path, position + [0, 0, shift])
    else:
        raise MotionError('I can make it bigger, smaller, higher, lower, faster or slower.')
    return Version(f'said: {word}', np.asarray(weights).tolist(), list(start), list(goal), float(duration))
