"""Phase 11: free speech with the frozen sentences, without and with the language model. Needs no simulation.

    python checks/check_free_speech.py [--no-llm]

It prints only numbers, never the sentences, so that nobody is tempted to tune for them. A plan of the language model
counts as right only if it is exactly the expected one. The arm asks before it does such a plan, so a wrong one is not
a wrong action. These are counted separately, as wrong questions.
"""
import statistics
import sys
import tempfile
import time

from check_understanding import read
from report import report, save_rows
from voice_arm.abilities import check, to_command
from voice_arm.commands import Unclear
from voice_arm.memory import Memory
from voice_arm.notation import expected
from voice_arm.understand import said_all

# name, file, groups, share that must be right, most wrong actions
TESTS = [('everyday words', 'appendix', ('everyday',), 44, 1), ('new abilities', 'appendix', ('new',), 18, 22),
         ('150 own sentences', 'free', ('english', 'hindi', 'mixed'), 135, 3), ('60 unrelated sentences', 'free', ('unrelated',), 59, 1),
         ('older typed sentences', 'typed', ('english', 'hindi', 'mixed'), 146, 0)]


def ask(writer, memory, sentence):
    """The plan that the arm would ask about, or None. The same checks as in assistant.py."""
    try:
        commands = [to_command(check(step)) for step in writer.plan(sentence, memory.similar(sentence)) or []]
        if commands:
            said_all(sentence, commands)
        return commands or None
    except (Unclear, KeyError, TypeError, ValueError):
        return None


def main():
    memory, writer, times = Memory(tempfile.mkdtemp()), None, []       # an empty memory: nothing learned from anybody
    if '--no-llm' not in sys.argv:
        from voice_arm.llm import PlanWriter
        writer = PlanWriter()
        if not writer.wait_ready(300):
            sys.exit('The language model did not start.')
    results, table = [], []
    for name, file, groups, needed, most_wrong in TESTS:
        rows = [(r['sentence'], expected(r['expected'])) for r in read(file) if r['group'] in groups]
        right = wrong = refused = helped = bad = 0
        for sentence, wanted in rows:
            try:
                got = memory.understand(sentence).commands
            except Unclear:
                got = None
            if got is not None:
                right, wrong = right + (got == wanted), wrong + (got != wanted)
                continue
            refused += 1
            idea = None
            if writer:
                began = time.monotonic()
                idea = ask(writer, memory, sentence)
                times.append(time.monotonic() - began)
            if wanted is None:
                right += 1                          # nothing moves without a yes
            helped += wanted is not None and idea == wanted
            bad += idea is not None and idea != wanted
        total = right + helped
        table.append([name, len(rows), needed, right, total if writer else '-', wrong, bad if writer else '-'])
        print(table[-1], flush=True)
        results.append((name, total >= needed and wrong <= most_wrong,
                        f'{total} of {len(rows)} right (target {needed}), {wrong} wrong actions (target {most_wrong} at most); '
                        f'{right} without the language model' + (f'; {bad} wrong questions' if writer else '')))
    save_rows('free_speech.csv', ['test', 'sentences', 'target', 'right_without_model', 'right_with_model', 'wrong_actions', 'wrong_questions'], table)
    if times:
        results.append(('time of the language model', None, f'{statistics.median(times):.1f} s in the middle, {max(times):.1f} s at most, without a simulation'))
        writer.close()
    return report(results)


if __name__ == '__main__':
    sys.exit(main())
