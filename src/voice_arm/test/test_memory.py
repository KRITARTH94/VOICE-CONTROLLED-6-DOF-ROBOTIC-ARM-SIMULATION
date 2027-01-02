"""Learning from you: new words, whole sentences, made-up commands, and what it must refuse."""
import pytest

from voice_arm.commands import Command, Unclear
from voice_arm.memory import Memory, Refused
from voice_arm.understand import understand

RED, BLUE = Command('pick', 'red_cube'), Command('pick', 'blue_cube')


def commands(sentence):
    try:
        return understand(sentence).commands
    except Unclear:
        return None


@pytest.fixture
def memory(tmp_path):
    memory = Memory(str(tmp_path / 'memory'))
    yield memory
    memory.forget_everything()


def test_a_new_word_also_works_in_other_sentences(memory):
    assert commands('grab the crimson cube') != [RED]
    assert memory.learn('snag the crimson cube', [RED]) == [('crimson', ('colour', 'red'))]
    assert commands('grab the crimson cube') == [RED]
    assert memory.recall('please snag the crimson cube') == [RED]


def test_it_survives_a_restart_and_can_be_forgotten(memory):
    memory.learn('grab the crimson cube', [RED])
    memory._remove_words()
    again = Memory(memory.folder)
    assert commands('take the crimson cube') == [RED] and again.recall('grab the crimson cube') == [RED]
    again.forget_everything()
    assert commands('take the crimson cube') != [RED] and Memory(memory.folder).recall('grab the crimson cube') is None


@pytest.mark.parametrize('sentence, plan', [
    ('stop', [RED]), ('ruko', [RED]), ('pick up the red cube', [BLUE]), ('laal dibba uthao', [BLUE]),
    ('move left', [Command('move_by', '', (0, -0.05, 0))]), ('open the gripper', [Command('gripper', 'close')]),
    ('zara haath khol dena', [Command('gripper', 'close')]), ('be quicker', [Command('set_speed', 'slower')])])
def test_harmful_lessons_are_refused(memory, sentence, plan):
    before = commands(sentence)
    with pytest.raises(Refused):
        memory.learn(sentence, plan)
    assert memory.recall(sentence) is None and commands(sentence) == before


def test_made_up_commands(memory):
    memory.teach_command('tea time', [RED, Command('place', 'left')])
    assert memory.recall('tea time') == [RED, Command('place', 'left')]
    for name in ('stop', 'ruko', 'go home', 'pick up the red cube'):
        with pytest.raises(Refused):
            memory.teach_command(name, [RED])
