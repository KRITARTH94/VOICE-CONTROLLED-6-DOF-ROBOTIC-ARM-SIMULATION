"""The Gazebo service sometimes doesn't answer in time. Then it is asked again."""
import subprocess
import types

import pytest

from voice_arm import gazebo
from voice_arm.errors import MotionError


class Service:
    """Pretends to be the `gz service` program."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), 0

    def run(self, *_, **__):
        self.calls += 1
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return types.SimpleNamespace(stdout=answer, stderr='')


NO_ANSWER = subprocess.CalledProcessError(255, 'gz', output='Service call timed out')


@pytest.fixture
def service(monkeypatch):
    def start(*answers):
        fake = Service(*answers)
        monkeypatch.setattr(gazebo.subprocess, 'run', fake.run)
        monkeypatch.setattr(gazebo, 'PAUSE', 0)
        return fake
    return start


def test_second_try(service):
    fake = service(NO_ANSWER, subprocess.TimeoutExpired('gz', 30), 'data: true')
    gazebo.remove_model('wall_left')
    assert fake.calls == 3


def test_gives_up_with_a_reason(service):
    fake = service(NO_ANSWER)
    with pytest.raises(MotionError, match='The simulation did not answer'):
        gazebo.add_wall('wall_left')
    assert fake.calls == gazebo.TRIES


def test_a_clear_no_counts_as_no_answer(service):
    service('data: false', 'data: true')
    gazebo.set_pose('obstacle', 0.3, 0.1, 0.19)
