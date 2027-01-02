"""The short way to write a plan in the test files, for example "pick red_cube; place left". See data/test/README.md."""
from math import radians
import re

from .commands import Command
from .understand import fold_name


def expected(text):
    """-> list of Command, or None for "none"."""
    if text == 'none':
        return None
    if text.startswith('remember '):
        name, _, steps = text.removeprefix('remember ').partition(' = ')
        return [Command('remember', fold_name(name), tuple(one_step(s) for s in steps.split(' + ')))]
    return [one_step(part) for part in text.split(';')]


def one_step(text):
    action, *rest = text.split()
    times, pace = 1, ''
    while rest and (rest[-1][0] == '~' or re.fullmatch(r'x\d+', rest[-1])):
        word = rest.pop()
        times, pace = (times, word[1:]) if word[0] == '~' else (int(word[1:]), pace)
    if action == 'move_by':
        return Command(action, '', tuple(float(v) for v in rest), times, pace)
    if action == 'move_joint':
        return Command(action, rest[0], (round(radians(float(rest[1])), 6),), times, pace)
    if action == 'do':
        return Command(action, rest[0], tuple(rest[1:]), times, pace)
    numbers = tuple(float(v) for v in rest if re.fullmatch(r'[\d.]+', v))
    return Command(action, ' '.join(v for v in rest if not re.fullmatch(r'[\d.]+', v)), numbers, times, pace)
