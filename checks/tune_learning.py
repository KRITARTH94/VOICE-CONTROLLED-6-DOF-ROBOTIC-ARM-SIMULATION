"""Chooses memory.CLOSE with own development sentences (data/commands/dev/learning.csv), not with the frozen ones.

Teaches every sentence that fails, then counts for several values: other ways that are right, wrong actions on them, and
sentences that are no commands (from the examples, not from the tests) but start something.
"""
import csv
import os
import random
import tempfile

from voice_arm import memory as memory_module
from voice_arm.commands import Unclear
from voice_arm.intent import examples
from voice_arm.memory import Memory, Refused
from voice_arm.notation import expected
from voice_arm.understand import understand


def meaning(memory, sentence):
    if memory.recall(sentence):
        return memory.recall(sentence)
    try:
        return understand(sentence).commands
    except Unclear:
        return memory.nearest(sentence)


def main():
    with open(os.path.join(os.environ['VOICE_ARM_DIR'], 'data', 'commands', 'dev', 'learning.csv'), encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    memory, refused = Memory(tempfile.mkdtemp()), []
    for row in rows:
        plan = expected(row['expected'])
        if meaning(memory, row['sentence']) != plan:
            try:
                memory.learn(row['sentence'], plan)
            except Refused as reason:
                refused.append((row['sentence'], str(reason)))
    print('not learned:', refused)
    other = [s for i, s in examples() if i == 'none']
    random.Random(1).shuffle(other)
    for close in (2.0, 0.75, 0.65, 0.6, 0.55, 0.5, 0.45, 0.4, 0.35):
        memory_module.CLOSE = close
        got = [(row[k], meaning(memory, row[k]), expected(row['expected'])) for row in rows for k in ('other', 'another')]
        wrong = [(s, [c.action + ' ' + c.target for c in g]) for s, g, w in got if g and g != w]
        moved = [s for s in other[:400] if meaning(memory, s)]
        print(f'{close}: {sum(g == w for _, g, w in got)} of {len(got)} right, {len(wrong)} wrong, {len(moved)} of 400 unrelated start something')
    print('wrong:', wrong, '\nunrelated:', moved[:12])


if __name__ == '__main__':
    main()
