"""Turns a sentence into commands for the robot. Pure text in, plain data out: no speech, no ROS.

A sentence must match one of the patterns completely. If it doesn't, `Unclear` says why and nothing
moves. The parser never picks the "closest" command.
"""
from dataclasses import dataclass
import math
import re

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

UNITS = {'centimetre': 0.01, 'centimeter': 0.01, 'cm': 0.01, 'millimetre': 0.001, 'millimeter': 0.001,
         'mm': 0.001, 'metre': 1.0, 'meter': 1.0}
SMALL = {w: i for i, w in enumerate(
    'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen '
    'sixteen seventeen eighteen nineteen'.split())}
TENS = {w: 10 * i for i, w in enumerate(
    'twenty thirty forty fifty sixty seventy eighty ninety'.split(), start=2)}

FILLER = {'the', 'please', 'robot', 'now', 'ok', 'okay'}


@dataclass(frozen=True)
class Command:
    action: str                 # the same names the motion and skill nodes use
    target: str = ''
    values: tuple = ()


class Unclear(Exception):
    """The sentence is not understood. The text is the spoken answer."""


def number(words):
    """'one hundred and twenty five' -> 125.0, 'two point five' -> 2.5, '10' -> 10.0, else None."""
    text = ' '.join(words)
    if re.fullmatch(r'\d+(\.\d+)?', text):
        return float(text)
    if 'point' in words:
        i = words.index('point')
        whole, digits = number(words[:i]), words[i + 1:]
        if whole is None or not digits or any(d not in SMALL or SMALL[d] > 9 for d in digits):
            return None
        return whole + float('0.' + ''.join(str(SMALL[d]) for d in digits))
    if 'hundred' in words:
        i = words.index('hundred')
        front = 1.0 if words[:i] in ([], ['a']) else number(words[:i])
        rest = words[i + 1:]
        if rest[:1] == ['and']:
            rest = rest[1:]
            if not rest:
                return None
        back = number(rest) if rest else 0.0
        if front is None or back is None or not 1 <= front <= 9 or back >= 100:
            return None
        return 100 * front + back
    if len(words) == 1:
        return float(SMALL[words[0]]) if words[0] in SMALL else \
            float(TENS[words[0]]) if words[0] in TENS else None
    if len(words) == 2 and words[0] in TENS and 1 <= SMALL.get(words[1], 0) <= 9:
        return float(TENS[words[0]] + SMALL[words[1]])
    return None


def parse(sentence):
    """Sentence -> list of one or two Commands. 'stop' anywhere wins over everything else."""
    text = sentence.lower().replace('-', ' ').replace('°', ' degrees ')
    text = re.sub(r'(\d)\s*(cm|mm)\b', r'\1 \2', text)
    text = re.sub(r'(?<!\d)\.|\.(?!\d)|[,!?;:"]', ' ', text)
    words = text.split()
    if 'stop' in words:
        return [Command('stop')]
    words = [w for w in words if w not in FILLER]
    if not words:
        raise Unclear('I did not hear a command.')
    parts = ' '.join(words).split(' then ') if 'then' in words else [' '.join(words)]
    parts = [re.sub(r'^and | and$', '', part).strip() for part in parts]
    if len(parts) > 2:
        raise Unclear('I can only do two commands at a time.')
    if any(not part or 'then' in part.split() for part in parts):
        raise Unclear('I only heard half of that.')
    commands = [parse_one(part) for part in parts]
    # A lesson is a dialogue, so its commands can't be chained.
    if len(commands) == 2 and any(c.action in ('learn', 'save', 'forget') for c in commands):
        raise Unclear('Please say learning commands one at a time.')
    return commands


def parse_one(text):
    for pattern, build in PATTERNS:
        match = re.fullmatch(pattern, text)
        if match:
            return build(match.groupdict())
    raise Unclear(explain(text))


def _move(m):
    distance = DEFAULT_DISTANCE
    if m['amount']:
        words = m['amount'].split()
        unit = UNITS.get(words[-1], UNITS.get(words[-1].rstrip('s')))
        if unit is None:
            raise Unclear('How far? Please say it in centimetres.')
        value = number(words[:-1])
        if not value:
            raise Unclear('I did not catch the distance.')
        distance = value * unit
    return Command('move_by', '', tuple(round(distance * v, 6) for v in DIRECTIONS[m['direction']]))


def _turn(m):
    joint, signs = JOINTS[m['joint']]
    if m['direction'] not in signs:
        raise Unclear(f"The {m['joint']} can only turn {' or '.join(signs)}.")
    angle = DEFAULT_ANGLE
    if m['amount']:
        words = m['amount'].split()
        if words[-1] not in ('degree', 'degrees'):
            raise Unclear('How far? Please say it in degrees.')
        value = number(words[:-1])
        if not value:
            raise Unclear('I did not catch the angle.')
        angle = math.radians(value)
    return Command('move_joint', joint, (round(signs[m['direction']] * angle, 6),))


def _skill(m):
    if m['name'] not in SKILL_NAMES:
        raise Unclear(f"{m['name'].capitalize()} is not one of my skill names.")
    if m.get('cube'):
        return Command('do', m['name'], (m['cube'] + '_cube',))
    return Command({'learn': 'learn', 'practise': 'practise', 'practice': 'practise'}.get(m['verb'], 'do'),
                   m['name'])


_directions = '|'.join(DIRECTIONS)
_joints = '|'.join(JOINTS)
_block = '(?:cube|block|box)'
_hand = '(?:gripper|hand|claw)'

PATTERNS = [
    (r'(?:go |move )?(?:to )?home(?: position)?', lambda m: Command('go_to_pose', 'home')),
    (r'stand up(?: straight)?', lambda m: Command('go_to_pose', 'upright')),
    (rf'(?:move|go) (?:arm )?(?:to )?(?P<direction>{_directions})(?: by)?(?: (?P<amount>.+))?', _move),
    (rf'(?:turn|rotate|move|bend) (?P<joint>{_joints}) (?:to )?(?P<direction>{_directions})'
     r'(?: by)?(?: (?P<amount>.+))?', _turn),
    (rf'open(?: {_hand})?', lambda m: Command('gripper', 'open')),
    (rf'close(?: {_hand})?', lambda m: Command('gripper', 'close')),
    (rf'(?:pick up|grab|take) (?P<colour>red|green|blue) {_block}',
     lambda m: Command('pick', m['colour'] + '_cube')),
    (rf'pick (?P<colour>red|green|blue) {_block} up', lambda m: Command('pick', m['colour'] + '_cube')),
    (r'put (?:it down|down|it)(?: (?:on|to|in|at) (?P<place>left|right|middle|center|centre))',
     lambda m: Command('place', 'middle' if m['place'] in ('center', 'centre') else m['place'])),
    (r'put (?:it down|down)', lambda m: Command('place')),
    (r'(?:go |move )?faster', lambda m: Command('set_speed', 'faster')),
    (r'(?:go |move )?slower', lambda m: Command('set_speed', 'slower')),
    (r'(?P<verb>learn|practise|practice|do) (?P<name>\w+)', _skill),
    (rf'(?P<verb>do) (?P<name>\w+) (?:at|to) (?P<cube>red|green|blue) {_block}', _skill),
    (r'save(?: it)?', lambda m: Command('save')),
    (r'forget it', lambda m: Command('forget')),
]


def explain(text):
    """Why a sentence matched nothing, if the first words give it away."""
    if re.match(r'(pick up|pick|grab|take)\b', text):
        return 'Which cube? Red, green or blue?'
    if re.match(r'(move|go)\b', text):
        return 'Move where? Say left, right, forward, back, up or down.'
    if re.match(r'(turn|rotate|bend)\b', text):
        return 'Turn what, and which way? For example, turn the base left.'
    if re.match(r'put\b', text):
        return 'Put it where? Left, right or middle?'
    if re.match(r'(learn|do|practise|practice)\b', text):
        return 'Which skill do you mean?'
    return 'I did not understand that.'
