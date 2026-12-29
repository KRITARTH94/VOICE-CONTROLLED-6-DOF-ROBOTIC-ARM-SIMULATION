"""Turns a sentence in English, Hindi or a mix into commands for the robot.

    "laal cube uthao phir beech mein rakho"  ->  [pick red_cube, place middle]

1. Stop words are found with a plain rule, before anything else.
2. The sentence is split at words like "then" and "phir".
3. A small text classifier says what kind of command each part is (intent.py).
4. The details (colour, direction, distance ...) are read with word lists (words.py).
5. The command is only accepted if the sentence contains what it needs. A pick needs a colour, for
   example. If anything is missing, `Unclear` is raised and nothing moves. It never guesses.
"""
from dataclasses import dataclass
import math

from .commands import (Command, DEFAULT_ANGLE, DEFAULT_DISTANCE, DIRECTIONS, JOINTS, SKILL_NAMES,
                       Unclear)
from .intent import intent_model
from .words import FILLER, fold, read_number, split_words, Word

MOST_STEPS = 6
AGAIN_PLEASE = 'I did not understand that. Please say it again.'
LITTLE = {'cm': 0.02, 'degree': math.radians(5)}
UNITS = {'cm': 0.01, 'mm': 0.001, 'm': 1.0}
JOINT_SIGNS = {joint: signs for joint, signs in JOINTS.values()}
JOINT_NAMES = {'joint_1': 'base', 'joint_2': 'shoulder', 'joint_3': 'elbow', 'joint_4': 'forearm',
               'joint_5': 'wrist', 'joint_6': 'hand'}
THEN = {fold(w) for w in 'then afterwards फिर phir fir तब tab'.split()}
AGAIN = {fold(w) for w in 'से se'.split()}                 # "phir se" means again, not then
AFTER = {fold(w) for w in 'उसके इसके uske iske'.split()}, {fold(w) for w in 'बाद baad'.split()}
AND = {fold(w) for w in 'and और aur'.split()} | {','}
GO = {fold(w) for w in 'move हिलो हिलना हिल hilo hilna hil चलो chalo चलना chalna मूव'.split()}
NOT = {fold(w) for w in "मत mat dont don't नहीं nahi not".split()}
DO = {fold(w) for w in 'do karo कर करो kar'.split()}


@dataclass
class Understood:
    commands: list
    hindi: bool             # answer in this language


def understand(sentence):
    """Sentence -> Understood. Raises Unclear with the spoken answer if it is not clear."""
    words = split_words(sentence)
    hindi = is_hindi(words)
    try:
        return Understood(read_commands(words), hindi)
    except Unclear as reason:
        reason.hindi = hindi
        raise


def parse(sentence):
    return understand(sentence).commands


def is_hindi(words):
    return any(w.hindi for w in words)


def says_stop(words):
    """The direct rule for stopping. Better one stop too many than one too few."""
    texts = [w.text for w in words]
    if any(w.get('flag') == 'stop' for w in words):
        return True
    if [w.get('flag') for w in words if w.text not in DO][:1] == ['enough'] and len(words) <= 2:
        return True
    # "don't move", "hilo mat", "mat hilo", "do not move"
    for i, text in enumerate(texts):
        if text in GO and (set(texts[max(0, i - 1):i]) | set(texts[i + 1:i + 2])) & NOT:
            return True
    return False


def read_commands(words):
    if says_stop(words):
        return [Command('stop')]
    words = [w for w in words if w.text not in FILLER]
    if not any(w.text != ',' for w in words):
        raise Unclear('I did not hear a command.')
    parts = split_steps(words)
    commands = [c for part in parts for c in read_step(part)]
    if len(commands) > MOST_STEPS:
        raise Unclear(f'That is too much at once. I can do {MOST_STEPS} steps.')
    # A lesson is a dialogue, so its commands can't be chained.
    if len(commands) > 1 and any(c.action in ('learn', 'save', 'forget') for c in commands):
        raise Unclear('Please say learning commands one at a time.')
    return commands


def split_steps(words):
    """Cut at "then" words. At "and" only if both sides are complete commands."""
    parts, part, i = [], [], 0
    while i < len(words):
        text = words[i].text
        following = words[i + 1].text if i + 1 < len(words) else ''
        if text in THEN and following not in AGAIN:
            parts.append(part)
            part = []
        elif text in AFTER[0] and following in AFTER[1]:
            parts.append(part)
            part, i = [], i + 1
        elif text == 'after' and following == 'that':
            parts.append(part)
            part, i = [], i + 1
        else:
            part.append(words[i])
        i += 1
    parts.append(part)
    parts = [strip_and(p) for p in parts]
    while len(parts) > 1 and not parts[0]:          # "then go home"
        parts.pop(0)
    if not all(parts):
        raise Unclear('I only heard half of that.')
    return [step for p in parts for step in split_and(p)]


def strip_and(words):
    while words and words[0].text in AND and len(words) > 1:
        words = words[1:]
    while words and words[-1].text in AND:
        words = words[:-1]
    return words


def split_and(words):
    for i, word in enumerate(words):
        if word.text in AND and words[i - 1].get('number') is None:
            left, right = strip_and(words[:i]), strip_and(words[i:])
            try:
                read_step(left)
                right = split_and(right)
                for step in right:
                    read_step(step)
                return [left, *right]
            except Unclear:
                continue
    return [[w for w in words if w.text != ',']]


# --- one step ------------------------------------------------------------------------------------

class Details:
    """Everything the word lists find in one step."""

    def __init__(self, words):
        self.words = words
        self.flags = {w.get('flag') for w in words} - {None}
        self.colours = [(i, w.get('colour')) for i, w in enumerate(words) if w.get('colour')]
        self.other_colour = next((w.get('other_colour') for w in words if w.get('other_colour')), None)
        self.directions = {w.get('direction') for w in words} - {None}
        self.middle = any(w.get('place') for w in words)
        self.skills = [w.get('skill') for w in words if w.get('skill')]
        self.joint = self._joint()
        self.unit, self.amount, self.bad_amount = self._amount()

    def _joint(self):
        for i, w in enumerate(self.words):
            if w.get('joint'):
                return w.get('joint')
            if w.get('flag') == 'joint':
                near = self.words[i + 1:i + 2]
                number = near[0].text if near and near[0].text.isdigit() else near and near[0].get('number')
                return f'joint_{number}' if number and str(number) in '123456' else 'unknown'
        return None

    def _amount(self):
        """(unit, value, True if the number makes no sense)"""
        units = [(i, w.get('unit')) for i, w in enumerate(self.words) if w.get('unit')]
        if not units:
            # A number without unit, except the one of "joint two" and "do" (also "give" in Hindi).
            loose = [w for i, w in enumerate(self.words) if w.get('number') and w.text not in ('do', 'ek', 'one')
                     and (i == 0 or self.words[i - 1].get('flag') != 'joint')]
            loose += [w for i, w in enumerate(self.words) if w.text.replace('.', '').isdigit()
                      and (i == 0 or self.words[i - 1].get('flag') != 'joint')]
            return None, None, bool(loose)
        if len(units) > 1:
            return units[0][1], None, True
        i, unit = units[0]
        value, used = read_number(self.words[:i])
        before = self.words[i - used - 1] if used and i - used - 1 >= 0 else Word('')
        doubled = before.get('number') is not None and before.text != 'do'
        if before.get('number') and i - used - 2 >= 0 and self.words[i - used - 2].get('flag') == 'joint':
            doubled = False                 # "joint two twenty degrees"
        return unit, value, not value or doubled


def read_step(words):
    """The commands for one step. Usually one, two for "put the red cube on the left"."""
    d = Details(words)
    if any(w.get('flag') == 'negation' for w in words):
        raise Unclear('Okay, I will not do that.')
    intent, sure = intent_model().classify(words)
    if intent == 'none' or not sure:
        raise Unclear(why_unclear(d))
    return BUILD[intent](d)


def why_unclear(d):
    if d.other_colour and ('cube' in d.flags or 'wala' in d.flags):
        return f'I do not have a {d.other_colour} cube. I can take red, green or blue.'
    if d.directions and not d.joint and len(d.words) <= 2:
        return 'Move where? For example, move left ten centimetres.'
    return AGAIN_PLEASE


def need(condition, answer):
    if not condition:
        raise Unclear(answer)


def cube_named(d):
    if d.other_colour:
        raise Unclear(f'I do not have a {d.other_colour} cube. I can take red, green or blue.')
    need(d.colours, 'Which cube? Red, green or blue?')
    need(len({c for _, c in d.colours}) == 1, 'One cube at a time, please. Red, green or blue?')
    need(d.flags & {'cube', 'wala'} or not intent_model().unknown(d.words),
         'I can only pick up the red, green or blue cube.')
    return d.colours[0][1] + '_cube'


def pick(d):
    cube = Command('pick', cube_named(d))
    # "laal cube uthakar left mein rakho", "move the red cube to the left"
    return [cube, place_only(d)] if d.flags & {'put', 'go'} and place_name(d) else [cube]


def place_name(d):
    sides = d.directions & {'left', 'right'}
    names = sorted(sides) + ['middle'] * d.middle
    need(len(names) <= 1, 'Put it where? Left, right or middle?')
    return names[0] if names else ''


def place_only(d):
    name = place_name(d)
    need(name or not d.directions & {'forward', 'back'} or any(w.text in ('table', 'tebal', 'mej') for w in d.words),
         'I can put it on the left, on the right or in the middle.')
    need(name or 'up' not in d.directions, 'On top of which cube? Red, green or blue?')
    return Command('place', name)


def place(d):
    if d.colours:
        if len({c for _, c in d.colours}) == 2 or on_marker(d):
            return stack(d)
        cube = cube_named(d)
        need(place_name(d) or 'down' in d.directions, 'Put it where? Left, right or middle?')
        return [Command('pick', cube), place_only(d)] if place_name(d) else [Command('place')]
    need(not d.other_colour, 'I can take the red, green or blue cube.')
    need(d.flags & {'put', 'cube', 'it', 'gripper'} or 'down' in d.directions or not intent_model().unknown(d.words),
         AGAIN_PLEASE)
    need(not intent_model().unknown(d.words) or place_name(d) and d.flags & {'it', 'cube'},
         'Put it where? Left, right or middle?')
    return [place_only(d)]


def on_marker(d):
    """Colour of the cube that something is put on, or None.

    English: "on (top of) the red cube". Hindi: "laal cube par" or "laal cube ke upar"."""
    for i, colour in d.colours:
        after = i + 1
        while after < len(d.words) and (d.words[after].get('flag') in ('cube', 'wala')
                                        or d.words[after].text in ('ke', 'ki')):
            after += 1
        if after < len(d.words) and (d.words[after].get('flag') == 'on_hindi'
                                     or d.words[after].hindi and d.words[after].get('direction') == 'up'):
            return colour
    for i, colour in d.colours:
        before = i - 1
        while before >= 0 and d.words[before].text in ('top', 'of', 'the', 'ov'):
            before -= 1
        if before >= 0 and d.words[before].get('flag') == 'on_english':
            return colour
    return None


def stack(d):
    colours = {c for _, c in d.colours}
    base = on_marker(d)
    need(not d.other_colour, 'I can stack the red, green and blue cube.')
    need(base and len(colours) <= 2, 'Which cube on which one? For example, put the red cube on the blue cube.')
    top = colours - {base}
    if top:
        return [Command('stack', f'{top.pop()}_cube {base}_cube')]
    return [Command('stack', f'{base}_cube')]       # the cube in the hand goes on this one


def one_direction(d, answer):
    need(d.directions, answer)
    need(len(d.directions) == 1, 'One direction at a time, please.')
    return next(iter(d.directions))


def move(d):
    if d.joint or d.unit == 'degree':
        return turn(d)
    if d.flags & {'slow', 'speed'} and not d.unit:          # "slow down"
        return speed('slower')(d)
    direction = one_direction(d, 'Move where? Say left, right, forward, back, up or down.')
    need(len(d.words) > 1, 'Move where? For example, move left ten centimetres.')
    need(not d.bad_amount, 'How far? Please say it in centimetres.')
    need(not intent_model().unknown(d.words) or d.unit, AGAIN_PLEASE)
    distance = d.amount * UNITS[d.unit] if d.unit else LITTLE['cm'] if 'little' in d.flags else DEFAULT_DISTANCE
    return [Command('move_by', '', tuple(round(distance * v, 6) for v in DIRECTIONS[direction]))]


def turn(d):
    joint = d.joint or ('joint_6' if d.flags & {'hand', 'gripper'} else None)
    need(joint != 'unknown', 'I have joints one to six.')
    need(joint, 'Turn what? For example, turn the base left thirty degrees.')
    signs = JOINT_SIGNS[joint]
    direction = one_direction(d, f"Which way? The {JOINT_NAMES[joint]} can turn {' or '.join(signs)}.")
    need(direction in signs, f"The {JOINT_NAMES[joint]} can only turn {' or '.join(signs)}.")
    need(not d.bad_amount and d.unit in (None, 'degree'), 'How far? Please say it in degrees.')
    angle = math.radians(d.amount) if d.unit else LITTLE['degree'] if 'little' in d.flags else DEFAULT_ANGLE
    return [Command('move_joint', joint, (round(signs[direction] * angle, 6),))]


def by_word(d, yes, no, otherwise):
    """Opposite commands look alike to the classifier, so a clear word decides."""
    if yes in d.flags and no in d.flags:
        raise Unclear(AGAIN_PLEASE)
    return True if yes in d.flags else False if no in d.flags else otherwise


def gripper(guess):
    def build(d):
        what = 'open' if by_word(d, 'open', 'close', guess == 'open') else 'close'
        need(d.flags & {'hand', 'gripper'},
             f'{what.capitalize()} what? I can {what} the gripper.')
        return [Command('gripper', what)]
    return build


def wall(guess):
    def build(d):
        what = 'remove' if 'remove' in d.flags else guess
        need('wall' in d.flags, 'I can add or remove a wall on the table.')
        need(what == 'add' or not d.colours, 'I can add or remove a wall on the table.')
        return [Command('wall', f'add {place_name(d) or "middle"}' if what == 'add' else 'remove')]
    return build


def speed(guess):
    def build(d):
        up = {'fast', 'more'} & d.flags or {'speed'} <= d.flags and 'up' in d.directions
        down = {'slow', 'less'} & d.flags or d.words[0].text == 'tu'       # "too fast"
        up = up and not ('less' in d.flags or d.words[0].text == 'tu')
        need(not (up and down), AGAIN_PLEASE)
        need(up or down or d.flags & {'speed'} or d.words[0].text == 'aram', AGAIN_PLEASE)
        need(not intent_model().unknown(d.words), AGAIN_PLEASE)
        return [Command('set_speed', 'faster' if up else 'slower' if down else guess)]
    return build


def draw(d):
    shapes = d.flags & {'circle', 'square'}
    need(len(shapes) == 1, 'I can draw a circle or a square.')
    return [Command('draw', shapes.pop())]


def wave(d):
    need(d.flags & {'wave', 'hand', 'greet', 'shake_hand'}, AGAIN_PLEASE)
    return [Command('wave')]


def skill(action):
    def build(d):
        need(d.skills, 'Which skill do you mean? For example, wave, dance or sweep.')
        need(len(set(d.skills)) == 1 or d.skills[-1] == 'draw', 'One skill at a time, please.')
        need(not d.other_colour, 'I have a red, a green and a blue cube.')
        need(len(d.colours) <= 1, 'One cube at a time, please. Red, green or blue?')
        cube = ((d.colours[0][1] + '_cube',) if d.colours and action == 'do' else ())
        return [Command(action, d.skills[0], cube)]
    return build


def simple(flags, answer, *command):
    """A command without details. Needs one of the flags."""
    def build(d):
        need(not flags or d.flags & flags, answer)
        need(not intent_model().unknown(d.words), AGAIN_PLEASE)
        return [Command(*command)]
    return build


BUILD = {
    'home': simple({'home'}, AGAIN_PLEASE, 'go_to_pose', 'home'),
    'upright': simple({'upright'}, AGAIN_PLEASE, 'go_to_pose', 'upright'),
    'move': move, 'turn': turn, 'open': gripper('open'), 'close': gripper('close'),
    'pick': pick, 'place': place, 'stack': place, 'draw': draw, 'wave': wave,
    'faster': speed('faster'), 'slower': speed('slower'),
    'repeat': simple(set(), '', 'repeat'), 'help': simple(set(), '', 'help'),
    'wall_add': wall('add'), 'wall_remove': wall('remove'),
    'learn': skill('learn'), 'do': skill('do'), 'practise': skill('practise'),
    'save': simple(set(), '', 'save'), 'forget': simple(set(), '', 'forget'),
}
__all__ = ['parse', 'SKILL_NAMES', 'understand', 'Unclear']
