"""Part 1 check: the stop listener hears "stop" and "ruko", and nothing else. Computer voices, no simulation.

Everything the arm itself says is played to it too: it must not interrupt itself.
"""
from concurrent.futures import ProcessPoolExecutor
import os
import subprocess
import sys
import tempfile

import numpy as np

from check_understanding import read
from report import report, save_rows
from voice_arm.cpu import leave_simulation_core
from voice_arm.replies import HELP, HINDI, in_hindi, NAMES
from voice_arm.speech import RATE, read_wav, StopListener

BLOCK = RATE // 10
STOPS = [('en-us', 'stop'), ('en-gb', 'stop'), ('en-us', 'stop stop'), ('en-gb', "don't move"), ('hi', 'रुको'),
         ('hi+f2', 'रुको'), ('hi', 'रुको रुको'), ('hi', 'रुक जाओ'), ('hi+f2', 'हिलो मत'), ('hi', 'स्टॉप')]
ENGLISH_REPLIES = [
    'Okay.', 'I am at home.', 'I am at upright.', 'Moved.', 'Turned.', 'The gripper is open.', 'The gripper is closed.',
    'I have the red cube.', 'It is on the table.', 'The red cube is on the blue cube.', 'That was a circle.', 'Hello!',
    'The wall is there.', 'The wall is gone.', 'Speed 75 percent.', 'I did not understand that. Please say it again.',
    'The green cube is already there.', 'I am already holding the red cube.', 'That is out of my reach.',
    'That is too low, I would hit the table.', 'Which cube? Red, green or blue?', 'Put it where? Left, right or middle?',
    'Something is in the way and I found no path around it.', 'Move where? Say left, right, forward, back, up or down.',
    'How far? Please say it in centimetres.', 'I do not have a yellow cube. I can take red, green or blue.', HELP]


def hears(job):
    """Seconds after the end of the sound at which a stop was heard, or None."""
    global listener
    kind, voice, text = job
    leave_simulation_core()
    if 'listener' not in globals():
        listener = StopListener()
    with tempfile.NamedTemporaryFile(suffix='.wav') as f:
        speed = '150' if voice.startswith('hi') else '165'
        subprocess.run(['espeak-ng', '-v', voice, '-s', speed, '-w', f.name, text], check=True)
        sound = read_wav(f.name, 0)
    end = np.flatnonzero(np.abs(sound) > 300)[-1]
    sound = np.concatenate([np.zeros(RATE // 2, np.int16), sound, np.zeros(2 * RATE, np.int16)])
    listener.reset()
    for i in range(0, len(sound) - BLOCK, BLOCK):
        if listener.feed(sound[i:i + BLOCK].tobytes()):
            return [kind, voice, text, round((i + BLOCK - RATE // 2 - end) / RATE, 1)]
    return [kind, voice, text, '']


def main():
    jobs = [('stop', *s) for s in STOPS]
    jobs += [('command', 'en-us' if r['language'] == 'english' else 'hi', r['sentence'])
             for r in read('spoken') if r['expected'] != 'stop']
    jobs += [('reply', 'en-us', t) for t in ENGLISH_REPLIES]
    hindi = {in_hindi(t) for t in ENGLISH_REPLIES} | {h.format(*[NAMES['left']] * 3) for _, h in HINDI}
    jobs += [('reply', 'hi', t) for t in sorted(hindi)]
    with ProcessPoolExecutor(6, initializer=os.nice, initargs=(10,)) as pool:
        rows = list(pool.map(hears, jobs, chunksize=2))
    save_rows('stop_words.csv', ['kind', 'voice', 'text', 'seconds_after_the_word'], rows)
    if '-v' in sys.argv:
        for r in rows:
            if (r[0] == 'stop') == (r[3] == '') or r[0] == 'stop':
                print('  ', *r)
    heard = [r[3] for r in rows if r[0] == 'stop' and r[3] != '']
    results = [('stop words heard', len(heard) == len(STOPS), f'{len(heard)} of {len(STOPS)}, at most '
                f'{max(heard, default=0)} s after the word')]
    for kind, name in ('command', 'other commands'), ('reply', 'its own voice'):
        mine = [r for r in rows if r[0] == kind]
        false = [r[2] for r in mine if r[3] != '']
        results.append((f'false alarms, {name}', not false, f'{len(false)} of {len(mine)} {"; ".join(false)}'))
    return report(results)


if __name__ == '__main__':
    sys.exit(main())
