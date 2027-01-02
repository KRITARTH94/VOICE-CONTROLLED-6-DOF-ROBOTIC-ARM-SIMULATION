"""Scores 30 sentences of your own, see my_sentences.sh. The arm is not needed, and nothing moves.

For each sentence the program shows what it understood, and you answer: y (right), n (wrong), or u (it is not a command
for the arm). Your sentences stay on this computer, in memory/my_sentences.csv, and are not used for learning.
"""
import argparse
import csv
import os
import queue
import time

from voice_arm.abilities import check, to_command
from voice_arm.commands import Unclear
from voice_arm.memory import Memory
from voice_arm.replies import describe
from voice_arm.understand import said_all

COUNT = 30


def listener():
    """A function that waits for one spoken sentence and returns its text."""
    from voice_arm.endpoint import SpeechDetector
    from voice_arm.speech import DEFAULT_ENGINE, make_engine, Microphone
    microphone, engine, detector, heard = Microphone(), make_engine(DEFAULT_ENGINE), SpeechDetector(), queue.Queue()

    def listen():
        detector.reset()
        while heard.empty():
            sound = detector.feed(microphone.read())
            if sound is not None:
                heard.put(engine.transcribe(sound))
        return heard.get()
    return listen


def understood(memory, writer, sentence):
    """(text of the plan or '', who made it, seconds)"""
    began = time.monotonic()
    try:
        return ', then '.join(map(describe, memory.understand(sentence).commands)), 'rules', time.monotonic() - began
    except Unclear as reason:
        answer = str(reason)
    if writer:
        try:
            commands = [to_command(check(s)) for s in writer.plan(sentence, memory.similar(sentence)) or []]
            if commands:
                said_all(sentence, commands)
                return ', then '.join(map(describe, commands)), 'language model (it would ask first)', time.monotonic() - began
        except (Unclear, KeyError, TypeError, ValueError):
            pass
    return '', answer, time.monotonic() - began


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--speak', action='store_true')
    parser.add_argument('--no-llm', action='store_true')
    parser.add_argument('--count', type=int, default=COUNT)
    args = parser.parse_args()
    memory, writer = Memory(), None
    if not args.no_llm:
        try:
            from voice_arm.llm import PlanWriter
            writer = PlanWriter()
            print('Loading the language model ...')
            writer.wait_ready()
        except (FileNotFoundError, ImportError) as error:
            print(f'{error}\nWithout the language model.')
    listen = listener() if args.speak else None
    print(f'{args.count} sentences, in your own words, as you would talk to the arm. Hindi, English or mixed. Empty line: stop.\n')
    rows = []
    for number in range(1, args.count + 1):
        if listen:
            print(f'{number:2}. Speak ...', end=' ', flush=True)
            sentence = listen()
            print(sentence)
        else:
            sentence = input(f'{number:2}. ').strip()
        if not sentence:
            break
        plan, by, seconds = understood(memory, writer, sentence)
        print(f'    {plan or "nothing"}   ({by}, {seconds:.1f} s)')
        answer = ''
        while answer not in ('y', 'n', 'u'):
            answer = input('    right? y = yes, n = no, u = it was no command: ').strip().lower()[:1]
        result = {'y': 'right', 'u': 'right' if not plan else 'wrong action', 'n': 'wrong action' if plan else 'not understood'}[answer]
        rows.append([sentence, plan, by, round(seconds, 2), result])
    if not rows:
        return
    os.makedirs(memory.folder, exist_ok=True)
    path = os.path.join(memory.folder, 'my_sentences.csv')
    with open(path, 'w', newline='', encoding='utf-8') as f:
        csv.writer(f).writerows([['sentence', 'understood', 'by', 'seconds', 'result'], *rows])
    print(f'\n{len(rows)} sentences: ' + ', '.join(f'{sum(r[-1] == k for r in rows)} {k}' for k in ('right', 'wrong action', 'not understood')))
    print(f'Saved in {os.path.relpath(path)}. This file is never uploaded.')


if __name__ == '__main__':
    main()
