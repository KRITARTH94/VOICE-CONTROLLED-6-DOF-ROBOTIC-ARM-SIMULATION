"""Keeps the learned skills in skills/<name>.json, so they survive a restart.

One file holds all demonstrations and every version ever made of a skill:
  demonstrations  recorded paths, 50 samples a second
  versions        each with weights, start, goal, duration and how it was made (taught / practised)
The last version is the one in use.
"""
from dataclasses import asdict, dataclass, field
import json
import os
import time

import numpy as np

from . import dmp
from .recording import resample, STEP

FIT_SAMPLES = 400


@dataclass
class Version:
    made_by: str                    # 'taught' or 'practised'
    weights: list                   # (bumps, joints)
    start: list
    goal: list
    duration: float                 # seconds
    created: str = field(default_factory=lambda: time.strftime('%Y-%m-%d %H:%M:%S'))
    costs: list = field(default_factory=list)       # learning curve, only after practising
    scene: list = field(default_factory=list)       # [name, x, y, yaw] of the things it goes around; empty: always usable

    def path(self, n, goal=None):
        """The movement as n poses, on request with another goal."""
        return dmp.rollout(np.array(self.weights), self.start, self.goal if goal is None else goal, n)


@dataclass
class Skill:
    name: str
    demonstrations: list = field(default_factory=list)
    versions: list = field(default_factory=list)

    @property
    def current(self):
        """The newest version that is not only for one scene."""
        return [v for v in self.versions if not v.scene][-1]

    def for_scene(self, scene):
        """The newest version that was practised for the things that stand there now, or None."""
        for version in reversed(self.versions):
            if version.scene and same_scene(version.scene, scene):
                return version
            if not version.scene:
                return None             # taught or changed after that, so the older detours don't fit any more
        return None

    @property
    def taught(self):
        """The newest version that comes straight from the demonstrations."""
        return [v for v in self.versions if v.made_by == 'taught'][-1]

    def add_demonstration(self, path):
        """Add a recording and fit a new version to all recordings together."""
        self.demonstrations.append(np.asarray(path).round(6).tolist())
        demos = [np.array(d) for d in self.demonstrations]
        weights = dmp.fit([resample(d, FIT_SAMPLES) for d in demos])
        self.versions.append(Version(
            'taught', weights.tolist(), np.mean([d[0] for d in demos], axis=0).tolist(),
            np.mean([d[-1] for d in demos], axis=0).tolist(),
            float(np.mean([(len(d) - 1) * STEP for d in demos]))))

    def copy_error(self):
        """Root mean square difference (rad) between the last recording and the taught version."""
        demo = np.array(self.demonstrations[-1])
        return float(np.sqrt(np.mean((self.taught.path(len(demo)) - demo) ** 2)))


def same_scene(a, b):
    """The same things, each within 1.5 cm and 10 degrees."""
    a, b = sorted(a), sorted(b)
    return [x[0] for x in a] == [x[0] for x in b] and all(
        np.hypot(x[1] - y[1], x[2] - y[2]) < 0.015 and abs((x[3] - y[3] + np.pi / 4) % (np.pi / 2) - np.pi / 4) < 0.17
        for x, y in zip(a, b))


class SkillStore:
    def __init__(self, folder=None):
        self.folder = folder or os.environ.get('VOICE_ARM_SKILLS') or \
            os.path.join(os.environ.get('VOICE_ARM_DIR', '.'), 'skills')

    def load(self, name):
        """The skill, or None if it was never taught."""
        try:
            with open(self._file(name)) as f:
                data = json.load(f)
        except FileNotFoundError:
            return None
        return Skill(data['name'], data['demonstrations'], [Version(**v) for v in data['versions']])

    def save(self, skill):
        os.makedirs(self.folder, exist_ok=True)
        # Write next to the old file and swap, so a crash can't leave half a skill behind.
        with open(self._file(skill.name) + '.new', 'w') as f:
            json.dump(asdict(skill), f)
        os.replace(self._file(skill.name) + '.new', self._file(skill.name))

    def _file(self, name):
        return os.path.join(self.folder, f'{name}.json')
