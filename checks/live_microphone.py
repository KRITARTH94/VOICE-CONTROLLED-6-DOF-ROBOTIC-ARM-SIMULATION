"""Live microphone test: read ten phrases aloud and see how many are understood. Nothing moves.

    source env.sh && python checks/live_microphone.py

Your recordings stay in logs/live/ on this machine, so that speech engines can be compared later.
"""
import csv
import os
import sys
import time
import wave

import numpy as np

from voice_arm.commands import parse, Unclear
from voice_arm.speech import Microphone, RATE, Recognizer

ROOT = os.environ['VOICE_ARM_DIR']
FOLDER = os.path.join(ROOT, 'logs', 'live')
MODELS = ['vosk-model-small-en-us-0.15', 'vosk-model-small-en-in-0.4']
PHRASES = [
    'go home', 'move left ten centimeters', 'turn the base right thirty degrees', 'open the gripper',
    'pick up the red cube', 'put it down on the left', 'move up five centimeters then move back',
    'learn wave', 'do circle at the blue cube', 'stop',
]
SECONDS = 5


def understood(text):
    try:
        return parse(text)
    except Unclear:
        return None


def record(microphone):
    while microphone.blocks.qsize():        # throw away what was heard before Enter
        microphone.read()
    audio, end = b'', time.time() + SECONDS
    while time.time() < end:
        audio += microphone.read(0.3)
    return audio


def main():
    try:
        microphone = Microphone()
    except RuntimeError as error:
        sys.exit(f'{error}\nIn VirtualBox, shut the VM down and turn on Settings > Audio > Enable Audio Input.')
    os.makedirs(FOLDER, exist_ok=True)
    recognizers = {name: Recognizer(name) for name in MODELS}
    score, rows = dict.fromkeys(MODELS, 0), []
    print(f'\nFor each phrase: press Enter, then say it. You have {SECONDS} seconds.\n')
    for i, phrase in enumerate(PHRASES, 1):
        input(f'{i:2}. "{phrase}"   [Enter] ')
        audio = record(microphone)
        with wave.open(os.path.join(FOLDER, f'{i:02}.wav'), 'wb') as f:
            f.setnchannels(1), f.setsampwidth(2), f.setframerate(RATE), f.writeframes(audio)
        level = int(np.abs(np.frombuffer(audio, np.int16).astype(int)).max()) if audio else 0
        if level < 300:
            print('     Almost silent. Is the microphone on in VirtualBox, Ubuntu and Windows?')
        for name in MODELS:
            heard = recognizers[name].transcribe_wav(os.path.join(FOLDER, f'{i:02}.wav'))
            good = understood(heard) == parse(phrase)
            score[name] += good
            rows.append([name, phrase, heard, 'yes' if good else 'no', level])
            print(f"     {'ok ' if good else 'NO '} {name[17:]}: {heard or '(nothing)'}")
    with open(os.path.join(ROOT, 'results', 'live_microphone.csv'), 'w', newline='') as f:
        csv.writer(f).writerows([['model', 'phrase', 'heard', 'understood', 'peak_level'], *rows])
    print('\nScore:', ', '.join(f'{name[17:]} {n} out of {len(PHRASES)}' for name, n in score.items()))
    print('Saved in results/live_microphone.csv')


if __name__ == '__main__':
    main()
