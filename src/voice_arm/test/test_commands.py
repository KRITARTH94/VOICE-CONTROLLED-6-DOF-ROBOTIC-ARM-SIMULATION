"""The phrase table, the queue, the replies and the rules around "stop"."""
import ast
import io
import os
import queue
import re
import threading
import time
import types

from phrase_table import PHRASES
import pytest

import voice_arm.assistant
from voice_arm.assistant import Assistant
from voice_arm.commands import Command, SKILL_NAMES, Unclear
from voice_arm.ears import Ears
from voice_arm.grammar import joined_commands, phrases, single_commands
from voice_arm.replies import describe, HELP, in_hindi
from voice_arm.screen import Screen
from voice_arm.understand import parse
from voice_arm.words import fold, read_number, split_words


def understood(sentence):
    try:
        return parse(sentence)
    except Unclear:
        return None


@pytest.mark.parametrize('sentence, expected', PHRASES)
def test_phrase(sentence, expected):
    assert understood(sentence) == expected


def test_table_is_large_enough():
    assert len({p for p, _ in PHRASES}) >= 60


def test_every_listened_phrase_is_a_command():
    for phrase in single_commands():
        assert understood(phrase), phrase
    for phrase in joined_commands():
        assert len(understood(phrase) or []) == 2, phrase


def value(sentence):
    words = split_words(sentence)
    number, used = read_number(words)
    return number if used == len(words) else None


def test_numbers():
    for text, wanted in (('one hundred and eighty', 180), ('a hundred and five', 105), ('forty two', 42), ('das', 10),
                         ('दस', 10), ('तीस', 30), ('२५', 25), ('ek sau bees', 120), ('sadhe teen', 3.5), ('ढाई', 2.5)):
        assert value(text) == wanted, text
    for wrong in ('two forty', 'hundred hundred', 'one two', 'point five five point', 'and', 'twenty eleven'):
        assert value(wrong) is None, wrong


def test_both_scripts_look_the_same():
    for hindi, roman in (('लाल', 'laal'), ('डिब्बा', 'dibba'), ('उठाओ', 'uthao'), ('दीवार', 'deewar'), ('नीचे', 'neeche')):
        assert fold(hindi) == fold(roman), hindi


def test_unknown_words_are_left_out():
    usable, unknown = phrases(single_commands(), lambda w: w != 'gripper')
    assert unknown == ['gripper']
    assert 'open the hand' in usable and 'open the gripper' not in usable


def message_texts():
    """Every sentence the programs can answer, read from their source code."""
    folder = os.path.dirname(voice_arm.assistant.__file__)
    for name in ('understand', 'pick_place', 'planner', 'path_check', 'table', 'motion_node', 'skill_node', 'shapes', 'abilities', 'table_tasks', 'refine', 'memory', 'assistant', 'names'):
        with open(os.path.join(folder, name + '.py')) as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, 'id', '') in ('MotionError', 'Unclear', 'Refused', 'need'):
                texts = node.args[-1:]
            elif isinstance(node, ast.Return) and node.value is not None:
                texts = node.value.elts[-1:] if isinstance(node.value, ast.Tuple) else [node.value]
            elif isinstance(node, ast.Call) and getattr(node.func, 'attr', '') in ('_ask', '_show'):
                texts = [a for a in node.args if isinstance(a, (ast.JoinedStr, ast.Constant))]
            else:
                continue
            for text in texts:
                if isinstance(text, ast.JoinedStr):
                    yield ''.join('red cube' if isinstance(p, ast.FormattedValue) else p.value for p in text.values)
                elif isinstance(text, ast.Constant) and isinstance(text.value, str):
                    yield text.value


# Only seen when a program is used in the wrong way.
TECHNICAL = ('I do not know', 'red cube needs', 'I do not have a joint', 'The gripper can only', 'That path is',
             'That path goes', 'A new end point', 'Something went wrong', 'I cannot pick up', 'My new way', 'red cube is not',
             'The path is safe')


def test_every_reply_has_a_hindi_version():
    texts = {t for t in message_texts() if ' ' in t and t[0].isupper() or t.startswith('red cube')} | {HELP, 'Okay.'}
    assert len(texts) > 60
    missing = []
    for text in texts:
        # In some sentences the placeholder stands for something else.
        tries = [text.replace('red cube', word) for word in ('red cube', 'left', '5', 'circle', 'home')]
        tries += [re.sub('turn red cube', 'turn up or down', text).replace('red cube', 'elbow'),
                  re.sub('^red cube', 'Open', text).replace('red cube', 'open')]
        if all(in_hindi(t) == t for t in tries) and not text.startswith(TECHNICAL):
            missing.append(text)
    assert not missing


def test_every_command_can_be_described():
    for _, expected in PHRASES:
        for command in expected or []:
            assert describe(command)
    assert describe(Command('move_by', '', (0, 0.1, 0))) == 'move left 10 cm'
    assert describe(Command('move_joint', 'joint_4', (0.5236,))) == 'turn the forearm right 30 degrees'


class PretendRobot:
    def __init__(self, fail=()):
        self.done, self.stops, self.fail = [], 0, fail
        self.interrupt = threading.Event()

    def execute(self, command):
        self.done.append(command)
        if command.target == 'home':            # a long motion
            self.interrupt.wait(2)
        return command.action not in self.fail, 'Something the robot says.'

    def stop(self):
        self.stops += 1
        self.interrupt.set()


def test_stop_interrupts_and_clears_the_queue():
    robot, said = PretendRobot(), []
    assistant = Assistant(robot, said.append)
    assistant.hear('go home then open the gripper')
    assistant.hear('move left')
    time.sleep(0.05)
    assistant.hear('stop')
    assert assistant.wait_idle(2)
    assert robot.stops == 1
    assert robot.done == [Command('go_to_pose', 'home')]
    assistant.hear('stand up')                  # it still works afterwards
    assert assistant.wait_idle(2)
    assert robot.done[-1] == Command('go_to_pose', 'upright')


def test_second_command_is_skipped_when_the_first_fails():
    robot = PretendRobot(fail=('pick',))
    assistant = Assistant(robot, lambda text: None)
    assistant.hear('pick up the red cube then put it down on the left')
    assert assistant.wait_idle(2)
    assert [c.action for c in robot.done] == ['pick']


def test_repeat():
    robot, said = PretendRobot(), []
    assistant = Assistant(robot, said.append)
    assistant.hear('repeat')
    assert said == ['There is nothing to repeat yet.']
    for sentence in ('move left', 'what can you do', 'phir se karo', 'move up and then repeat'):
        assistant.hear(sentence)
    assert assistant.wait_idle(2)
    left, up = Command('move_by', '', (0, 0.05, 0)), Command('move_by', '', (0, 0, 0.05))
    assert robot.done == [left, left, up, up]


def test_answers_in_the_language_of_the_sentence():
    said = []
    assistant = Assistant(PretendRobot(), said.append)
    for sentence in ('stop', 'रुको', 'ruko', 'pick up the cube', 'dibba uthao', 'what can you do', 'tum kya kar sakte ho'):
        assistant.hear(sentence)
        assert assistant.wait_idle(2)
    assert [bool(re.search('[\u0900-\u097f]', text)) for text in said] == [False, True, True, False, True, False, True]


def test_one_line_for_each_sentence():
    out = io.StringIO()
    assistant = Assistant(PretendRobot(), lambda text: None, Screen(out))
    assistant.hear('move left')
    assert assistant.wait_idle(2)
    assert out.getvalue() == 'heard: move left  |  doing: move left 5 cm  |  result: Something the robot says.\n'


class PretendStopper:
    def reset(self): ...

    def feed(self, block):
        return 'hindi' if block == b'RUKO' else None


class PretendDetector(PretendStopper):
    talking, silence = False, 0.6

    def feed(self, block):
        return block.decode() if block.startswith(b'say') else None


class PretendMicrophone:
    def __init__(self):
        self.blocks = queue.Queue()

    def read(self):
        try:
            return self.blocks.get(timeout=0.02)
        except queue.Empty:
            return b''


def test_live_listening():
    """While it speaks only stop words count, and a stop also drops what is still being recognised."""
    robot, microphone, speaker = PretendRobot(), PretendMicrophone(), types.SimpleNamespace(speaking=False)
    speaker.hush = lambda: setattr(speaker, 'speaking', False)
    slow = threading.Event()

    class Engine:
        def transcribe(self, sound):
            slow.wait(0.3 if 'up' in sound else 0)
            return sound[4:]
    assistant = Assistant(robot, lambda text: None)
    ears = Ears(microphone, Engine(), PretendStopper(), PretendDetector(), assistant, speaker)
    ears.start()

    def hear(block):
        microphone.blocks.put(block)
        time.sleep(0.1)
    hear(b'say move left')
    speaker.speaking = True
    hear(b'say move right')
    hear(b'RUKO')
    hear(b'say move up')
    hear(b'RUKO')
    time.sleep(0.4)
    ears.running = False
    assert [c.values for c in robot.done] == [(0, 0.05, 0)] and robot.stops == 2


def test_noise_and_nonsense_move_nothing():
    robot, said = PretendRobot(), []
    assistant = Assistant(robot, said.append)
    assistant.hear('[unk] [unk]')
    assert said == []                           # noise gets no answer
    for sentence, expected in PHRASES:
        if expected is None:
            assistant.hear(sentence)
    assert assistant.wait_idle(2)
    assert robot.done == []
    assert not any('stop' in text.lower() for text in said)


def test_skill_names_do_not_clash_with_other_words():
    assert 14 <= len(SKILL_NAMES) <= 16
    other = {w for p in single_commands() if not p.startswith(('do ', 'learn ', 'practi')) for w in p.split()}
    assert not other & set(SKILL_NAMES)
