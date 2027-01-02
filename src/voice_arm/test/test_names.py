"""Learned movements may have any name."""
import pytest

from voice_arm.commands import Command, Unclear
from voice_arm.understand import understand


@pytest.fixture(autouse=True)
def skills(tmp_path, monkeypatch):
    monkeypatch.setenv('VOICE_ARM_SKILLS', str(tmp_path))
    return tmp_path


@pytest.mark.parametrize('sentence, name', [
    ('learn twirl', 'twirl'), ('let me teach you a movement called happy hopper', 'happy_hopper'), ('learn dance', 'dance'),
    ('jhoola seekho', 'jhoola'), ('झूला सीखो', 'jhula')])
def test_learning_any_name(sentence, name):
    assert understand(sentence).commands == [Command('learn', name)]


@pytest.mark.parametrize('sentence', ['learn stop', 'learn red', 'learn left', 'learn up', 'learn pick up the red cube', 'learn a movement called go home',
                                      'learn to cook'])
def test_names_that_sound_like_commands(sentence):
    try:
        assert understand(sentence).commands == [Command('stop')]
    except Unclear:
        pass


def test_known_names_work_like_the_fixed_ones(skills):
    with pytest.raises(Unclear):
        understand('do twirl')
    for name in ('twirl', 'happy_hopper'):
        (skills / f'{name}.json').write_text('{}')
    assert understand('do twirl').commands == [Command('do', 'twirl')]
    assert understand('do happy hopper').commands == [Command('do', 'happy_hopper')]
    assert understand('twirl karo').commands == [Command('do', 'twirl')]
    assert understand('practise twirl').commands == [Command('practise', 'twirl')]
    assert understand('do twirl at the blue cube').commands == [Command('do', 'twirl', ('blue_cube',))]
    assert understand('pick up the red cube').commands == [Command('pick', 'red_cube')]
