"""Makes trained/plans.jsonl: example sentences with their plans, from which the language model is shown the 8 most similar.

    python scripts/make_library.py        after scripts/train_commands.py

At most 4 sentences for the same plan, and 150 that are not commands (an empty plan). The sentences are the same as
for the classifier, so no frozen test sentence is among them.
"""
from collections import Counter
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from train_commands import fits, training_rows                                  # noqa: E402
from voice_arm.abilities import to_step                                         # noqa: E402
from voice_arm.commands import Unclear                                          # noqa: E402
from voice_arm.memory import LIBRARY                                            # noqa: E402
from voice_arm.understand import understand                                     # noqa: E402

SAME_PLAN, NOT_COMMANDS = 4, 150


def main():
    rows, _ = training_rows()
    random.Random(0).shuffle(rows)
    used, out, seen = Counter(), [], set()
    for wanted, sentence in rows:
        if sentence in seen:
            continue
        seen.add(sentence)
        if wanted == 'none':
            if used['none'] < NOT_COMMANDS:
                used['none'] += 1
                out.append((sentence, []))
            continue
        try:
            commands = understand(sentence).commands
        except Unclear:
            continue
        if any(c.action in ('stop', 'remember') for c in commands) or not fits(wanted, commands):
            continue
        steps = [to_step(c) for c in commands]
        key = json.dumps(steps)
        if used[key] < SAME_PLAN:
            used[key] += 1
            out.append((sentence, steps))
    with open(LIBRARY, 'w', encoding='utf-8') as f:
        f.writelines(json.dumps(row, ensure_ascii=False) + '\n' for row in out)
    print(f'{len(out)} sentences with {len(used)} different plans, {os.path.getsize(LIBRARY) // 1024} KB')


if __name__ == '__main__':
    main()
