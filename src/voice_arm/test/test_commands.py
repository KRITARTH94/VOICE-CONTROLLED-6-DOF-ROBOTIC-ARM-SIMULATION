"""Phase 5 check: the phrase table, the queue and the rules around "stop"."""
import threading
import time

from phrase_table import PHRASES
import pytest

from voice_arm.assistant import Assistant
from voice_arm.commands import Command, number, parse, SKILL_NAMES, Unclear
from voice_arm.grammar import joined_commands, phrases, single_commands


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


def test_numbers():
    assert number('one hundred and eighty'.split()) == 180
    assert number('a hundred and five'.split()) == 105
    assert number('forty two'.split()) == 42
    for wrong in ('two forty', 'hundred hundred', 'one two', 'point five five point', 'and', 'twenty eleven'):
        assert number(wrong.split()) is None, wrong


def test_unknown_words_are_left_out():
    usable, unknown = phrases(lambda w: w != 'gripper')
    assert unknown == ['gripper']
    assert 'open the hand' in usable and 'open the gripper' not in usable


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


def test_only_stop_is_heard_while_speaking():
    robot = PretendRobot()
    assistant = Assistant(robot, lambda text: None)
    assert assistant.hear('stand up', while_speaking=True) == []
    assert assistant.hear('stop', while_speaking=True)
    assert robot.done == [] and robot.stops == 1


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
