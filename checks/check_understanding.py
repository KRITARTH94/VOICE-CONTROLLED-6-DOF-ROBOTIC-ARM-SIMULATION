"""Part 1 check: 150 typed commands and 40 unrelated sentences that were never used for training.

    python checks/check_understanding.py [-v]        needs no simulation
"""
import csv
from math import radians
import os
import sys

from report import report, save_rows
from voice_arm.commands import Command
from voice_arm.understand import parse, Unclear

ROOT = os.environ['VOICE_ARM_DIR']


def expected(text):
    """'pick red_cube; move_by 0 0 0.1' -> list of Command, or None for "none"."""
    if text == 'none':
        return None
    out = []
    for part in text.split(';'):
        action, *rest = part.split()
        if action == 'move_by':
            out.append(Command(action, '', tuple(float(v) for v in rest)))
        elif action == 'move_joint':
            out.append(Command(action, rest[0], (round(radians(float(rest[1])), 6),)))
        elif action == 'do':
            out.append(Command(action, rest[0], tuple(rest[1:])))
        else:
            out.append(Command(action, ' '.join(rest)))
    return out


def outcome(sentence, wanted):
    """'right', 'refused' or 'wrong action', and what was understood."""
    try:
        got = parse(sentence)
    except Unclear as reason:
        return ('right' if wanted is None else 'refused'), str(reason)
    return ('right' if got == wanted else 'wrong action'), '; '.join(
        ' '.join([c.action, c.target, *map(str, c.values)]).replace('  ', ' ').strip() for c in got)


def read(name):
    with open(os.path.join(ROOT, 'data', 'test', name + '.csv'), encoding='utf-8') as f:
        return list(csv.DictReader(f))


def main():
    rows = [[r['group'], r['sentence'], *outcome(r['sentence'], expected(r['expected']))] for r in read('typed')]
    save_rows('understanding.csv', ['group', 'sentence', 'outcome', 'understood'], rows)
    for group, sentence, result, got in rows:
        if result != 'right':
            print(f'  {group:9} {result:12} {sentence}  ->  {got}')
    results = []
    commands = [r for r in rows if r[0] != 'unrelated']
    for group in ('english', 'hindi', 'mixed', 'all'):
        mine = [r for r in commands if group in (r[0], 'all')]
        right = sum(r[2] == 'right' for r in mine)
        wrong = sum(r[2] == 'wrong action' for r in mine)
        passed = 100 * right >= 92 * len(mine) and 100 * wrong <= 2 * len(mine) if group == 'all' else None
        results.append((f'typed sentences, {group}', passed, f'{right} of {len(mine)} right '
                        f'({100 * right / len(mine):.1f}%), {wrong} wrong actions'))
    unrelated = [r for r in rows if r[0] == 'unrelated']
    moved = sum(r[2] == 'wrong action' for r in unrelated)
    results.append(('unrelated sentences', moved <= 1, f'{moved} of {len(unrelated)} started an action'))
    return report(results)


if __name__ == '__main__':
    sys.exit(main())
