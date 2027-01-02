"""What the robot can be told: the Command that all parts use, and the fixed names and numbers.

understand.py turns sentences into these commands.
"""
from dataclasses import dataclass
import math

# Chosen to sound unlike the commands: "bow" was heard for "home" and "stir" for "faster".
SKILL_NAMES = ['wave', 'circle', 'square', 'dance', 'salute', 'pour', 'swing', 'reach',
               'push', 'shake', 'sweep', 'paint', 'greet', 'draw', 'spiral']

DEFAULT_DISTANCE = 0.05                 # metres, when no distance is said
DEFAULT_ANGLE = math.radians(10)

DIRECTIONS = {'left': (0, 1, 0), 'right': (0, -1, 0), 'forward': (1, 0, 0), 'forwards': (1, 0, 0),
              'back': (-1, 0, 0), 'backward': (-1, 0, 0), 'backwards': (-1, 0, 0),
              'up': (0, 0, 1), 'down': (0, 0, -1)}

# Joint name -> (joint, {direction word: sign}). For the hand and forearm, left is anticlockwise as
# seen from above (hand) or from behind (forearm).
SIDEWAYS = {'left': 1, 'right': -1}
SIDEWAYS_REVERSED = {'left': -1, 'right': 1}
UP_DOWN = {'up': -1, 'down': 1}
JOINTS = {'base': ('joint_1', SIDEWAYS), 'shoulder': ('joint_2', UP_DOWN), 'elbow': ('joint_3', UP_DOWN),
          'forearm': ('joint_4', SIDEWAYS_REVERSED), 'wrist': ('joint_5', UP_DOWN),
          'hand': ('joint_6', SIDEWAYS_REVERSED)}
for number, joint_name in zip(('one', 'two', 'three', 'four', 'five', 'six'), list(JOINTS)):
    JOINTS[f'joint {number}'] = JOINTS[joint_name]

@dataclass(frozen=True)
class Command:
    action: str                 # the same names the motion and skill nodes use
    target: str = ''
    values: tuple = ()
    times: int = 1              # how often to do it
    pace: str = ''              # 'slower' or 'faster': only this once


class Unclear(Exception):
    """The sentence is not clear or not possible. The text is the spoken answer."""

    hindi = False           # the language of the sentence
