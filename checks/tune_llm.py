"""Tuning the language model with my own hard sentences (data/commands/dev/hard.csv). Never with the frozen tests."""
import csv
import os
import sys
import tempfile
import time

from check_free_speech import ask
from voice_arm.llm import PlanWriter
from voice_arm.memory import Memory
from voice_arm.notation import expected

if __name__ == '__main__':
    memory, writer = Memory(tempfile.mkdtemp()), PlanWriter()
    if not writer.wait_ready(300):
        sys.exit('The language model did not start.')
    memory.similar('warm up')
    with open(os.path.join(os.environ['VOICE_ARM_DIR'], 'data', 'commands', 'dev', 'hard.csv'), encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    right, bad, times = 0, 0, []
    plan = writer.plan
    raw = []
    writer.plan = lambda *a: raw.append(plan(*a)) or raw[-1]
    for row in rows:
        began = time.monotonic()
        wanted, got = expected(row['expected']), ask(writer, memory, row['sentence'])
        times.append(time.monotonic() - began)
        right, bad = right + (got == wanted), bad + (got is not None and got != wanted)
        if got != wanted or '-v' in sys.argv:
            print(f"{times[-1]:4.1f} s  {row['sentence']}  [{row['expected']}]  ->  "
                  f"{'; '.join(' '.join([c.action, c.target, *map(str, c.values)]) for c in got or []) or 'nothing'}  {raw[-1] if got is None else ''}", flush=True)
    writer.close()
    print(f'{right} of {len(rows)} right, {bad} wrong questions; {sorted(times)[len(times) // 2]:.1f} s in the middle, {max(times):.1f} s at most')
