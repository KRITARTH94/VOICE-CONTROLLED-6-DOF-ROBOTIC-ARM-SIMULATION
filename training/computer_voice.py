"""Makes recordings with computer voices (espeak-ng), to test scripts/train_voice.sh without a person.

    python training/computer_voice.py <folder> <number>

The sentences come from the examples of the classifier, never from the frozen tests. One "person": a fixed voice,
pitch and speed for each language.
"""
import json
import os
import random
import subprocess
import sys
import wave

import numpy as np

sys.path.insert(0, os.path.join(os.environ['VOICE_ARM_DIR'], 'scripts'))
from train_commands import training_rows                        # noqa: E402
from voice_arm.speech import read_wav                           # noqa: E402
from voice_arm.understand import is_hindi                       # noqa: E402
from voice_arm.words import split_words                         # noqa: E402

VOICES = {False: ['-v', 'en-us+m3', '-p', '38', '-s', '150'], True: ['-v', 'hi+m3', '-p', '38', '-s', '140']}


def main():
    folder, number = sys.argv[1], int(sys.argv[2])
    os.makedirs(folder)
    rows, _ = training_rows()
    sentences = sorted({s for i, s in rows if i != 'none' and 2 <= len(s.split()) <= 9})
    random.Random(4).shuffle(sentences)
    with open(os.path.join(folder, 'sentences.jsonl'), 'w', encoding='utf-8') as f:
        done = 0
        for sentence in sentences:
            hindi = any('\u0900' <= c <= '\u097f' for c in sentence)
            if not hindi and is_hindi(split_words(sentence)):
                continue                # the English voice would read Hindi in Latin letters wrongly
            path = os.path.join(folder, f'{done:03}.wav')
            subprocess.run(['espeak-ng', *VOICES[hindi], '-w', path, sentence], check=True)
            sound = read_wav(path)
            with wave.open(path, 'wb') as w:
                w.setparams((1, 2, 16000, 0, 'NONE', ''))
                w.writeframes(np.asarray(sound, np.int16).tobytes())
            f.write(json.dumps({'file': f'{done:03}.wav', 'sentence': sentence}, ensure_ascii=False) + '\n')
            done += 1
            if done == number:
                return


if __name__ == '__main__':
    main()
