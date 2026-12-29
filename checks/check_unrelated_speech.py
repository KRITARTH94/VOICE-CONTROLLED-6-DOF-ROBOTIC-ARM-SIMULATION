"""Part 1 check: talk that is not meant for the arm must not move it. Computer voices, no simulation.

The 40 unrelated test sentences and the 15 from check_speech.py go through the engine of the live mode.
"""
from concurrent.futures import ProcessPoolExecutor
import os
import subprocess
import sys
import tempfile

from check_speech import NONSENSE, VOICES
from check_understanding import outcome, read
from report import report
from voice_arm.speech import DEFAULT_ENGINE, make_engine, read_wav


def listen(spoken):
    """[(sentence, what was heard, action or reason, moved?)]"""
    engine, rows = make_engine(DEFAULT_ENGINE), []
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, 'said.wav')
        for voice, sentence in spoken:
            subprocess.run(['espeak-ng', '-v', voice, '-s', '145', '-w', path, sentence], check=True)
            heard = engine.transcribe(read_wav(path))
            result, got = outcome(heard, None)
            rows.append((sentence, heard, got, result == 'wrong action'))
    return rows


def main():
    unrelated = [r['sentence'] for r in read('typed') if r['group'] == 'unrelated']
    spoken = [('en-us' if s.isascii() else 'hi', s) for s in unrelated]
    spoken += [(voice, s) for voice in VOICES for s in NONSENSE]
    with ProcessPoolExecutor(3) as pool:        # three engines with two threads each
        rows = [row for part in pool.map(listen, [spoken[i::3] for i in range(3)]) for row in part]
    if '-v' in sys.argv:
        for row in rows:
            print('  ' + '  |  '.join(row[:3]))
    moved = [f'{sentence} -> {got}' for sentence, _, got, wrong in rows if wrong]
    first = sum(any(m.startswith(s + ' ->') for m in moved) for s in unrelated)
    return report([
        ('unrelated test sentences, spoken', first <= 1, f'{first} of {len(unrelated)} started an action'),
        ('all unrelated speech', len(moved) <= len(spoken) // 40,
         f'{len(moved)} of {len(spoken)} started an action {"; ".join(moved)}')])


if __name__ == '__main__':
    sys.exit(main())
