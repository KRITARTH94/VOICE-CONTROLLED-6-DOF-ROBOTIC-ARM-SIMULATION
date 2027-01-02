"""Conversations with the assistant: yes, no, wrong, a second try, made-up commands. The robot and the model are pretended."""
import threading
import time

import pytest

from voice_arm.assistant import Assistant
from voice_arm.commands import Command
from voice_arm.memory import Memory

RED, BLUE = Command('pick', 'red_cube'), Command('pick', 'blue_cube')
ODD = 'kindly snaffle the crimson thingy'


class Robot:
    def __init__(self):
        self.done, self.stops = [], 0

    def execute(self, command):
        self.done.append(command)
        return True, 'Shall I keep it like that?' if command.action == 'refine' else 'Done.'

    def stop(self):
        self.stops += 1


class Writer:
    """A language model that always has the same idea."""
    def __init__(self, steps, wait=None):
        self.steps, self.asked, self.wait = steps, [], wait

    def plan(self, sentence, examples=()):
        self.asked.append(sentence)
        if self.wait:
            self.wait.wait(3)
        return self.steps


class Talk:
    def __init__(self, folder, writer=None):
        self.robot, self.said, self.now = Robot(), [], 1000.0
        self.memory = Memory(folder)
        self.assistant = Assistant(self.robot, self.said.append, memory=self.memory, writer=writer, clock=lambda: self.now)

    def __call__(self, *sentences, later=1.0):
        for sentence in sentences:
            self.now += later
            self.assistant.hear(sentence)
            assert self.assistant.wait_idle(15)
        return self.said[-1]


@pytest.fixture
def talk(tmp_path):
    made = []

    def make(writer=None):
        made.append(Talk(str(tmp_path / 'memory'), writer))
        return made[-1]
    yield make
    for t in made:
        t.memory.forget_everything()


def test_second_try_is_learned_after_yes(talk):
    t = talk()
    assert 'pick up the red cube' in t(ODD, 'pick up the red cube') and 'Should' in t.said[-1]
    t('haan')
    t.robot.done.clear()
    t(ODD)
    assert t.robot.done == [RED]


def test_second_try_is_not_learned_after_no_or_too_late(talk):
    t = talk()
    t(ODD, 'pick up the red cube', 'no')
    assert t.memory.sentences == []
    t(ODD)
    assert 'Should' not in t('pick up the red cube', later=31)
    t(ODD, 'pick up the red cube')
    t('yes', later=20)
    assert t.memory.sentences == []


def test_wrong_undoes_and_learns(talk):
    t = talk()
    t('move left 10 cm', 'galat')
    assert t.robot.done[-1] == Command('go_to_pose', 'previous')
    assert 'mean' in t.said[-1]
    assert talk()('wrong') == 'I have not done anything yet.'


def test_wrong_never_turns_red_into_blue(talk):
    t = talk()
    t('pick up the red cube', 'wrong', 'pick up the blue cube')
    assert t.robot.done[-1] == BLUE and t.memory.sentences == []
    t.robot.done.clear()
    t('pick up the red cube')
    assert t.robot.done == [RED]


def test_the_model_is_asked_and_nothing_moves_before_yes(talk):
    writer = Writer([{'do': 'pick', 'cube': 'red'}])
    t = talk(writer)
    assert 'pick up the red cube' in t(ODD)
    assert t.robot.done == [] and writer.asked == [ODD]
    t('ji haan')
    assert t.robot.done == [RED]
    t(ODD)                                              # now the quick way knows it
    assert t.robot.done == [RED, RED] and len(writer.asked) == 1


@pytest.mark.parametrize('answer, later', [('no', 1), ('yes', 30)])
def test_no_or_a_late_yes_moves_nothing(talk, answer, later):
    t = talk(Writer([{'do': 'pick', 'cube': 'red'}]))
    t(ODD)
    t(answer, later=later)
    assert t.robot.done == [] and t.memory.sentences == []


@pytest.mark.parametrize('steps', [[], None, [{'do': 'fly'}], [{'do': 'move', 'way': 'left', 'cm': 100000}], [{'do': 'pick', 'cube': 'pink'}]])
def test_nonsense_from_the_model_is_not_even_offered(talk, steps):
    t = talk(Writer(steps))
    t(ODD, 'yes')
    assert t.robot.done == []


def test_the_model_may_not_contradict_the_sentence(talk):
    t = talk(Writer([{'do': 'pick', 'cube': 'blue'}]))
    t('kindly snaffle the red thingy', 'yes')
    assert BLUE not in t.robot.done


def test_stop_during_a_question_and_while_the_model_thinks(talk):
    t = talk(Writer([{'do': 'pick', 'cube': 'red'}]))
    t(ODD, 'stop', 'yes')
    assert t.robot.stops == 1 and t.robot.done == []
    thinking = threading.Event()
    t = talk(Writer([{'do': 'pick', 'cube': 'red'}], thinking))
    t.assistant.hear(ODD)
    time.sleep(0.1)
    began = time.monotonic()
    t.assistant.hear('ruko')
    assert t.robot.stops == 1 and time.monotonic() - began < 0.1
    thinking.set()
    assert t.assistant.wait_idle(5)
    t('yes')
    assert t.robot.done == []


def test_made_up_command(talk):
    t = talk()
    t('when I say tea time, pick up the red cube and put it on the left')
    assert t.robot.done == []
    t('tea time')
    assert t.robot.done == [RED, Command('place', 'left')]
    t.memory._remove_words()
    again = talk()
    again('tea time')
    assert again.robot.done == [RED, Command('place', 'left')]


def test_keep_or_drop_a_changed_movement(talk):
    t = talk()
    t('do wave bigger') if t.assistant.hear('do wave') is None else t('bigger', 'haan')
    assert [c.action for c in t.robot.done] == ['do', 'refine', 'keep']


def test_forget_my_data_asks_first(talk):
    t = talk()
    t(ODD, 'pick up the red cube', 'yes', 'forget my data')
    assert t.memory.sentences
    t('yes')
    assert t.memory.sentences == []


def test_questions_are_also_asked_in_hindi():
    from voice_arm.replies import in_hindi
    for text, hindi in (('Did you mean: pick up the red cube, then put it down on the left?', 'लाल डिब्बा उठाना, फिर बाएँ रखना'),
                        ('Did you mean: put the red cube 10 cm behind the blue cube?', 'लाल डिब्बे को नीले डिब्बे के पीछे रखना, 10 सेंटीमीटर'),
                        ('Did you mean: wave, 3 times?', '3 बार हाथ हिलाना')):
        assert hindi in in_hindi(text), in_hindi(text)


def test_the_sound_is_kept_unless_it_was_wrong(talk):
    import glob
    import numpy as np
    t, sound = talk(), np.zeros(1600, np.int16)
    t.assistant.hear('move left', sound)
    t.assistant.wait_idle(5)
    t('move up')
    assert len(glob.glob(t.memory.folder + '/sounds/*.wav')) == 1
    t.assistant.hear('move right', sound)
    t.assistant.wait_idle(5)
    t('wrong')
    assert len(glob.glob(t.memory.folder + '/sounds/*.wav')) == 1
