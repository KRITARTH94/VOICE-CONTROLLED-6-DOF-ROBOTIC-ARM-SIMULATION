"""Records you reading 45 sentences (15 English, 15 Hindi, 15 mixed). Nothing moves. About 6 minutes.

    source env.sh && python checks/record_sentences.py

You can leave with Ctrl+C and go on later: finished sentences are kept. "--again" starts over.
The recordings stay in recordings/ on this computer and are never pushed to GitHub.
"""
import csv
import os
import sys
import time
import wave

import numpy as np

from voice_arm.endpoint import RATE, SpeechDetector
from voice_arm.speech import Microphone

ROOT = os.environ['VOICE_ARM_DIR']
FOLDER = os.path.join(ROOT, 'recordings', 'sentences')
WAIT = 12           # seconds to start talking


def sentences():
    with open(os.path.join(ROOT, 'data', 'test', 'spoken.csv'), encoding='utf-8') as f:
        return list(csv.DictReader(f))


def record(microphone, detector):
    """The sound from just before the first word until 1.2 s after the last one, or None."""
    while microphone.blocks.qsize():        # throw away what was heard before
        microphone.read()
    detector.reset()
    end = time.time() + WAIT
    while time.time() < end or detector.talking:
        sound = detector.feed(microphone.read(0.3))
        if sound is not None:
            return sound
    return None


def save(path, sound):
    with wave.open(path + '.part', 'wb') as f:
        f.setnchannels(1), f.setsampwidth(2), f.setframerate(RATE), f.writeframes(sound.tobytes())
    os.replace(path + '.part', path)


def main():
    rows = sentences()
    os.makedirs(FOLDER, exist_ok=True)
    path = {r['id']: os.path.join(FOLDER, r['id'] + '.wav') for r in rows}
    todo = [r for r in rows if '--again' in sys.argv or not os.path.exists(path[r['id']])]
    if not todo:
        print('All 45 sentences are recorded. To start over: python checks/record_sentences.py --again')
        return
    try:
        microphone = Microphone()
    except RuntimeError as error:
        sys.exit(str(error))
    # A long silence here, so that a pause inside a sentence doesn't cut it.
    detector = SpeechDetector(silence=1.2)
    print(f'\n{len(todo)} sentences to record. Read each one aloud, the way you normally talk.')
    print('Press Enter, speak, and wait: it notices by itself when you are done.')
    for r in todo:
        number = rows.index(r) + 1
        while True:
            input(f"\n{number:2} of {len(rows)}   >>>   {r['sentence']}   <<<   [Enter, then speak] ")
            print('     listening ...', flush=True)
            sound = record(microphone, detector)
            if sound is None:
                print('     I heard nothing. Once more, please.')
                continue
            peak = int(np.abs(sound.astype(int)).max())
            note = '  (very quiet, move closer)' if peak < 1500 else '  (too loud)' if peak > 32700 else ''
            print(f'     {len(sound) / RATE:.1f} s, loudness {100 * peak // 32768}%{note}')
            if input('     Enter = keep it,  r + Enter = record it again: ').strip().lower() != 'r':
                save(path[r['id']], sound)
                break
    print('\nDone, thank you. All sentences are recorded.')


if __name__ == '__main__':
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print('\nSaved what you recorded so far. Start it again to go on.')
