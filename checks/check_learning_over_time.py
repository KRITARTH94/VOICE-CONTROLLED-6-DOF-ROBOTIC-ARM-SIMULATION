"""Does the arm get better with every correction? Without a simulation.

Uses data/test/learning.csv: 60 everyday sentences, each with two other ways to say it. In a temporary memory the
sentences that fail are corrected, one after another, through the same dialogue that you use ("wrong" or a second try,
then "yes"). After every 5 corrections the other 120 sentences are tried. They are never corrected, so they show what
was really learned. Then: three harmful corrections, a restart, and the time for one lesson.

    python checks/check_learning_over_time.py       results: results/learning_over_time.csv
"""
import csv
import os
import statistics
import sys
import tempfile
import time

from report import report, save_rows
from voice_arm.assistant import Assistant
from voice_arm.commands import Command, Unclear
from voice_arm.memory import Memory
from voice_arm.notation import expected
from voice_arm.replies import describe
from voice_arm.understand import understand

FILE = os.path.join(os.environ['VOICE_ARM_DIR'], 'data', 'test', 'learning.csv')
EVERY = 5


class Robot:
    def execute(self, command):
        return True, 'Done.'

    def stop(self): ...


def meaning(memory, sentence):
    """What the arm would do now, or None."""
    try:
        return memory.understand(sentence).commands
    except Unclear:
        return None


def score(memory, rows):
    """(right, wrong action, refused) on the sentences that are never corrected."""
    got = [(meaning(memory, r[k]), r['plan']) for r in rows for k in ('other', 'another')]
    right = sum(g == w for g, w in got)
    return right, sum(g is not None and g != w for g, w in got), sum(g is None for g, _ in got)


def plain_sentence(command):
    """A sentence that the arm surely understands, as you would say it the second time."""
    for text in (describe(command), SECOND.get(describe(command), '')):
        try:
            if text and understand(text).commands == [command]:
                return text
        except Unclear:
            pass
    raise ValueError(f'no plain sentence for {command}: {describe(command)}')


SECOND = {describe(Command(*c)): text for c, text in (
    (('gripper', 'open'), 'open the gripper'), (('gripper', 'close'), 'close the gripper'), (('go_to_pose', 'home'), 'go home'),
    (('go_to_pose', 'upright'), 'stand up'), (('wave',), 'wave'), (('set_speed', 'faster'), 'faster'), (('set_speed', 'slower'), 'slower'),
    (('repeat',), 'repeat'), (('wall', 'add middle'), 'put a wall in the middle'), (('wall', 'remove'), 'remove the wall'), (('help',), 'help'),
    (('tower',), 'build a tower'), (('line_up',), 'line up the cubes'), (('draw', 'circle'), 'draw a circle'), (('draw', 'square'), 'draw a square'),
    (('answer', 'holding'), 'what are you holding'), (('swap', 'red_cube blue_cube'), 'swap the red and the blue cube'),
    (('place', 'left'), 'put it on the left'), (('place', 'right'), 'put it on the right'), (('place', 'middle'), 'put it in the middle'))}


def main():
    with open(FILE, encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        row['plan'] = expected(row['expected'])
    folder = tempfile.mkdtemp(prefix='voice_arm_memory_')
    memory, said = Memory(folder), []
    memory._prepare()
    assistant = Assistant(Robot(), said.append, memory=memory)

    def say(sentence):
        assistant.hear(sentence)
        assert assistant.wait_idle(20)
        return said[-1] if said else ''

    known = set(memory.known)
    curve, times, corrected, refused = [[0, *score(memory, rows)]], [], 0, []
    first = sum(meaning(memory, r['sentence']) == r['plan'] for r in rows)
    print(f'at first {first} of {len(rows)} sentences and {curve[0][1]} of {2 * len(rows)} other ways are right', flush=True)
    for row in rows:
        before = meaning(memory, row['sentence'])
        if before == row['plan']:
            continue
        say('move up')                                  # so that "repeat" and "wrong" have something to refer to
        assistant.failed = None
        say(row['sentence'])
        if before is not None:
            say('wrong')
        began = time.monotonic()
        answer = say(plain_sentence(row['plan'][0]))
        if answer.startswith('Should'):
            answer = say('yes')
        times.append(time.monotonic() - began)
        corrected += 1
        if meaning(memory, row['sentence']) != row['plan']:
            refused.append((row['sentence'], answer))
        if corrected % EVERY == 0:
            curve.append([corrected, *score(memory, rows)])
            print(f'after {corrected} corrections: {curve[-1][1]} right, {curve[-1][2]} wrong, {curve[-1][3]} refused', flush=True)
    if curve[-1][0] != corrected:
        curve.append([corrected, *score(memory, rows)])
    save_rows('learning_over_time.csv', ['corrections', 'right', 'wrong_action', 'refused', 'of'], [[*c, 2 * len(rows)] for c in curve])

    results, total = [], 2 * len(rows)
    share = curve[-1][1] / total
    results.append(('other ways to say it', share >= 0.6, f'{curve[-1][1]} of {total} right ({100 * share:.0f}%, target 60%), before {curve[0][1]}; '
                          f'{curve[-1][2]} wrong actions, before {curve[0][2]}'))
    results.append(('not learned', None, f'{len(refused)} of {corrected} corrections: {len([1 for _, a in refused if 'forget' in a])} of them to protect the frozen tests'))
    lost = memory._lost()
    results.append(('frozen tests', not lost and len(memory._right_ones() & known) == len(known), f'{len(memory._right_ones())} right now, {len(known)} before, {len(lost)} lost{': ' + str(lost[:3]) if lost else ''}'))
    results.append(('one lesson', max(times) < 3, f'{statistics.median(times):.2f} s in the middle, {max(times):.2f} s at most (target 3 s)'))
    results.append(harmful(memory))
    memory.teach_command('tea time', [Command('pick', 'red_cube'), Command('place', 'left')])
    taught = {r['sentence']: meaning(memory, r['sentence']) for r in rows}
    memory._remove_words()
    again = Memory(folder)
    same = {s: meaning(again, s) for s in taught} == taught and score(again, rows) == tuple(curve[-1][1:])
    results.append(('after a restart', same and len(again.recall('tea time') or []) == 2, f'{len(again.sentences)} sentences, {len(again.words)} words and {len(again.commands)} command(s) are still there'))
    again.forget_everything()
    results.append(('forget my data', not os.path.exists(folder), 'the folder is gone'))
    return report(results)


def harmful(memory):
    """Three lessons that must not be learned."""
    bad = [('stop', [Command('pick', 'red_cube')]), ('pick up the red cube', [Command('pick', 'blue_cube')]),
           ('open the gripper', [Command('gripper', 'close')])]
    before, refused = [meaning(memory, s) for s, _ in bad], []
    for sentence, plan in bad:
        try:
            memory.learn(sentence, plan)
        except Unclear as reason:
            refused.append(str(reason))
    unchanged = [meaning(memory, s) for s, _ in bad] == before
    return 'harmful corrections', len(refused) == 3 and unchanged, f'{len(refused)} of 3 refused, nothing changed: {unchanged}'


if __name__ == '__main__':
    sys.exit(main())
