"""The sentences the speech engine listens for.

Vosk is told every phrase in advance. It then only has to choose between these instead of between all
English words, which makes it far more reliable. Anything else comes back as "[unk]" (unknown).
"""
from .commands import JOINTS, SKILL_NAMES

UNKNOWN = '[unk]'
COLOURS = ('red', 'green', 'blue')
TENS = 'twenty thirty forty fifty sixty seventy eighty ninety'.split()
ONES = 'one two three four five six seven eight nine'.split()
TEENS = 'ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
# Listed in spoken order of preference: the model gets every spelling it knows.
CENTIMETRES = ('centimeters', 'centimetres')
GRIPPER = ('gripper', 'hand', 'claw')


def numbers_up_to_99():
    return ONES + TEENS + TENS + [f'{t} {o}' for t in TENS for o in ONES]


def single_commands():
    """Every single command, as plain sentences."""
    out = ['go home', 'stand up', 'faster', 'slower', 'go faster', 'go slower', 'put it down',
           'save it', 'forget it']
    distances = [n for n in numbers_up_to_99() if n != 'one']
    for direction in ('left', 'right', 'forward', 'back', 'up', 'down'):
        out.append(f'move {direction}')
        for unit in CENTIMETRES:
            out += [f'move {direction} {n} {unit}' for n in distances]
            out.append(f'move {direction} one {unit[:-1]}')
    for name, (_, signs) in JOINTS.items():
        the = '' if name.startswith('joint') else 'the '
        for direction in signs:
            out.append(f'turn {the}{name} {direction}')
            out += [f'turn {the}{name} {direction} {n} degrees'
                    for n in TEENS + TENS + ['five', 'forty five', 'one hundred', 'one hundred and eighty']]
    for word in GRIPPER:
        out += [f'open the {word}', f'close the {word}']
    for colour in COLOURS:
        out += [f'pick up the {colour} cube', f'pick up the {colour} block', f'grab the {colour} cube']
    out += ['put it down on the left', 'put it down on the right', 'put it down in the middle']
    for name in SKILL_NAMES:
        out += [f'learn {name}', f'do {name}', f'practise {name}', f'practice {name}']
        out += [f'do {name} at the {colour} cube' for colour in COLOURS]
    return out


def joined_commands():
    """Pairs with "then". Not every pair: enough for the model to expect "then" after any command
    ending and before any command beginning."""
    colours = [f'pick up the {c} cube' for c in COLOURS]
    first = [*colours, 'go home', 'stand up', 'open the hand', 'close the hand', 'open the gripper',
             'close the gripper', 'put it down', 'put it down on the left', 'put it down on the right',
             'put it down in the middle']
    for direction in ('left', 'right', 'forward', 'back', 'up', 'down'):
        first += [f'move {direction}', *(f'move {direction} {n} centimeters' for n in ('five', 'ten', 'twenty'))]
    for name in ('base', 'hand'):
        first += [f'turn the {name} {side} {n} degrees' for side in ('left', 'right') for n in ('ten', 'thirty')]
    return [f'{a} then {b}' for a in first for b in first if a != b]


def phrases(knows_word):
    """All phrases the model can hear, plus the words it doesn't know. knows_word(word) -> bool."""
    unknown, usable = set(), []
    # "stop" and "then" stand alone as well, so they can appear anywhere in a sentence.
    for phrase in ['stop', 'then', 'please', *single_commands(), *joined_commands()]:
        missing = [w for w in phrase.split() if not knows_word(w)]
        unknown.update(missing)
        if not missing:
            usable.append(phrase)
    return usable, sorted(unknown)
