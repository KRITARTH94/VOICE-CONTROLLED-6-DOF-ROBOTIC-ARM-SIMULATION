"""Phase 5 check: speak commands into WAV files with espeak-ng and count how many are understood.

Compares the two English Vosk models with each other. checks/compare_engines.py compares all speech
engines with a real voice. No simulation needed.
"""
from concurrent.futures import ProcessPoolExecutor
import csv
import os
import subprocess
import sys
import tempfile

from report import report
from voice_arm.grammar import english_phrases, UNKNOWN
from voice_arm.speech import MIN_CONFIDENCE, read_wav, VoskModel
from voice_arm.understand import parse, Unclear

RESULTS = os.path.join(os.environ['VOICE_ARM_DIR'], 'results')
MODELS = ['vosk-model-small-en-in-0.4', 'vosk-model-small-en-us-0.15']
VOICES = ['en-us', 'en-gb', 'en-gb-x-rp']
COMMANDS = [
    'go home', 'stand up', 'faster', 'slower', 'stop', 'move left', 'move right ten centimeters',
    'move forward five centimeters', 'move back twelve centimeters', 'move up twenty centimeters',
    'move down three centimeters', 'move left thirty five centimeters', 'move up one centimeter',
    'turn the base left thirty degrees', 'turn the base right ninety degrees', 'turn the shoulder up ten degrees',
    'turn the elbow down fifteen degrees', 'turn the forearm left forty five degrees',
    'turn the wrist up twenty degrees', 'turn the hand right sixty degrees', 'turn joint one left ten degrees',
    'open the hand', 'close the hand', 'open the gripper', 'close the gripper',
    'pick up the red cube', 'pick up the green cube', 'pick up the blue cube', 'grab the red cube',
    'put it down', 'put it down on the left', 'put it down on the right', 'put it down in the middle',
    'learn wave', 'learn circle', 'save it', 'forget it', 'do wave', 'do circle', 'do wave at the blue cube',
    'practise wave', 'practise circle', 'pick up the red cube then put it down on the right',
    'go home then open the hand', 'move up ten centimeters then move left',
]
NONSENSE = [
    'what is the weather today', 'the quick brown fox jumps over the lazy dog', 'my name is robert',
    'can you make me some coffee', 'bananas are yellow', 'where did you put my keys',
    'i would like a train ticket to london', 'who won the football game', 'happy birthday to you',
    'the meeting starts at noon tomorrow', 'please call my mother', 'seven green bottles',
    'it is raining outside', 'she sells sea shells', 'tell me a story',
]


def understood(text):
    try:
        return parse(text)
    except Unclear:
        return None


def try_model(job):
    model, voice, folder = job
    recognizer = VoskModel(model, english_phrases())
    rows = []
    for i, sentence in enumerate(COMMANDS + NONSENSE):
        path = os.path.join(folder, f'{model}_{voice}_{i}.wav')
        subprocess.run(['espeak-ng', '-v', voice, '-s', '145', '-w', path, sentence], check=True)
        words = recognizer.words(read_wav(path))
        # A doubtful word becomes "unknown", so that the sentence is refused.
        heard = [w['word'] if w['conf'] >= MIN_CONFIDENCE else UNKNOWN for w in words]
        heard = ' '.join(heard) if recognizer.is_whole(heard) else f'{UNKNOWN} ({" ".join(heard)})'
        wanted = parse(sentence) if i < len(COMMANDS) else None
        got = None if UNKNOWN in heard else understood(heard)
        outcome = 'right' if got == wanted else 'refused' if got is None else \
            'needless stop' if got[0].action == 'stop' else 'wrong action'
        rows.append([model, voice, 'command' if wanted else 'nonsense', sentence, heard, outcome])
    return rows


def main():
    with tempfile.TemporaryDirectory() as folder, ProcessPoolExecutor(4) as pool:
        jobs = [(m, v, folder) for m in MODELS for v in VOICES]
        rows = [row for part in pool.map(try_model, jobs) for row in part]

    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, 'speech_wav.csv'), 'w', newline='') as f:
        csv.writer(f).writerows([['model', 'voice', 'kind', 'said', 'heard', 'outcome'], *rows])

    summary = []
    for model in MODELS:
        for voice in [*VOICES, 'all']:
            mine = [r for r in rows if r[0] == model and voice in (r[1], 'all')]
            commands = [r for r in mine if r[2] == 'command']
            nonsense = [r for r in mine if r[2] == 'nonsense']
            right = sum(r[5] == 'right' for r in commands)
            wrong = sum(r[5] == 'wrong action' for r in commands)
            moved = sum(r[5] == 'wrong action' for r in nonsense)
            summary.append([model, voice, right, len(commands), round(100 * right / len(commands), 1), wrong,
                            moved, len(nonsense)])
            print(f'{model:30} {voice:11} {right}/{len(commands)} right ({100 * right / len(commands):.0f}%), '
                  f'{wrong} wrong actions, {moved}/{len(nonsense)} nonsense sentences moved the arm')
    with open(os.path.join(RESULTS, 'speech_summary.csv'), 'w', newline='') as f:
        csv.writer(f).writerows([['model', 'voice', 'right', 'commands', 'percent', 'wrong_action',
                                  'nonsense_moved_arm', 'nonsense'], *summary])
    if '-v' in sys.argv:
        for r in rows:
            if r[5] != 'right':
                print(' | '.join(r[i][-10:] if i == 0 else r[i] for i in (0, 1, 3, 4, 5)))
    # The US model is the one in use; the Indian one is only reported for comparison.
    indian, us = (r for r in summary if r[1] == 'all')
    return report([(f'recorded speech, {name} model', passed, f'{r[2]} of {r[3]} commands understood ({r[4]}%), '
                    f'{r[5]} wrong actions, {r[6]} of {r[7]} nonsense sentences moved the arm')
                   for name, r, passed in (('US', us, us[4] >= 90 and us[6] == 0),
                                           ('Indian (not used)', indian, None))])


if __name__ == '__main__':
    raise SystemExit(main())
