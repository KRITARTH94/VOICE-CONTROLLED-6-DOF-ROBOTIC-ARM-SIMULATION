"""Changing a learned movement with one word: bigger, smaller, higher, lower, faster or slower.

bigger, smaller   the movement is a primitive: the plain way from start to goal, plus a shape that depends
                  linearly on the weights. So scaling the weights scales the shape.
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
SHARE, LEAST = 0.20, 0.04           # of the mean height above the table plate; metres
WORDS = (*SCALE, *PACE, *SHIFT)


def refined(version, word, arm):
    """A new version of a movement. Raises MotionError if the arm can't do it."""
    weights, start, goal, duration = np.array(version.weights), version.start, version.goal, version.duration
    path = version.path(FIT_SAMPLES)
    if word in SCALE:
        weights = weights * SCALE[word]
    elif word in PACE:
        now = safe_duration(path, duration)
        duration = now * PACE[word]
        if word == 'faster' and safe_duration(path, duration) > 0.9 * now:
            raise MotionError('I cannot do it any faster.')
    elif word in SHIFT:
        position, rotation = arm.frames(path)[0]['tcp']
        shift = SHIFT[word] * max(LEAST, SHARE * position[:, 2].mean())
        out, q = [], path[0]
        for p, r in zip(position + [0, 0, shift], rotation):
            q = arm.inverse(p, r, q)
            if q is None or out and np.abs(q - out[-1]).max() > 0.2:
                raise MotionError('That is out of my reach.')
            out.append(q)
        weights, start, goal = dmp.fit([np.array(out)]), out[0].tolist(), out[-1].tolist()
    else:
        raise MotionError('I can make it bigger, smaller, higher, lower, faster or slower.')
    return Version(f'said: {word}', np.asarray(weights).tolist(), list(start), list(goal), float(duration))
