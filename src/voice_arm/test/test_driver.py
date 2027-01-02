"""A motion that starts after we gave up on it must be cancelled. No simulation needed."""
from concurrent.futures import Future
from types import SimpleNamespace

import pytest
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint

from voice_arm import driver as driver_module
from voice_arm.errors import MotionError


class Handle:
    accepted, cancelled = True, False

    def cancel_goal_async(self):
        self.cancelled = True

    def get_result_async(self):
        return Future()                 # never finishes


def make_driver(monkeypatch, answer):
    client = SimpleNamespace(send_goal_async=lambda goal: answer)
    monkeypatch.setattr(driver_module, 'ActionClient', lambda *args, **kwargs: client)
    monkeypatch.setattr(driver_module, 'ANSWER_TIME', 0.05)
    listener = SimpleNamespace(get_clock=lambda: None, create_subscription=lambda *args: None)
    node = SimpleNamespace(create_publisher=lambda *args: SimpleNamespace(publish=lambda message: None))
    return driver_module.Driver(node, None, listener)


def test_late_motion_is_cancelled(monkeypatch):
    answer, handle = Future(), Handle()
    driver = make_driver(monkeypatch, answer)
    with pytest.raises(MotionError):
        driver.run(JointTrajectory(points=[JointTrajectoryPoint()]))
    assert not handle.cancelled
    answer.set_result(handle)           # the controller wakes up now
    assert handle.cancelled
