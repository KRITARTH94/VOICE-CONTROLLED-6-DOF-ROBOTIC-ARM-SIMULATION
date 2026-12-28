"""Phase 6 tests that need no simulation: recording, copying, adapting, storing and practising."""
import numpy as np
import pytest

from voice_arm import dmp
from voice_arm.clearance import ArmShape
from voice_arm.cost import Task, total_cost
from voice_arm.pi2 import practise, SAMPLES
from voice_arm.playback import joint_limits, make_trajectory
from voice_arm.recording import Recorder, resample, trim
from voice_arm.skill_store import Skill, SkillStore, Version

HOME = np.array([-0.491, -0.334, 0.840, 0.0, 2.635, -2.062])


def movement(goal, n=150, start=HOME):
    """A made-up lesson: start to goal with a swing in it."""
    x = dmp.min_jerk(np.linspace(0, 1, n))[:, None]
    return start + x * (np.asarray(goal) - start) + 0.2 * np.sin(2 * np.pi * x) * [1, 0, 0.5, 0, 1, 0]


@pytest.fixture(scope='module')
def shape():
    return ArmShape()


def test_recorder_keeps_50_samples_a_second():
    recorder = Recorder()
    recorder.add(0.0, HOME)                     # before the lesson: ignored
    recorder.start()
    for i in range(1001):
        recorder.add(i * 0.005, HOME)
    assert len(recorder.stop()) == 251


def test_trim_removes_the_pauses():
    path = movement(HOME + 0.3)
    samples = np.concatenate([np.tile(path[0], (100, 1)), path[:75], np.tile(path[75], (200, 1)), path[75:],
                              np.tile(path[-1], (100, 1))])
    trimmed = trim([(0.02 * i, q) for i, q in enumerate(samples)])
    assert abs(len(trimmed) - 150) < 15
    assert np.abs(np.diff(trimmed, axis=0)).max() < 0.03        # no jump where a pause was cut out
    assert trim([(0.02 * i, HOME) for i in range(200)]) is None


def test_copy_and_new_goal():
    path = movement(HOME + 0.3)
    weights = dmp.fit([path])
    assert np.sqrt(np.mean((dmp.rollout(weights, path[0], path[-1], 150) - path) ** 2)) < 0.001
    goal = HOME - 0.4
    adapted = dmp.rollout(weights, HOME, goal, 150)
    assert np.abs(adapted[-1] - goal).max() < 1e-4
    # Same shape: the difference to the original is only the smooth shift of the goal.
    shift = dmp.min_jerk(np.linspace(0, 1, 150))[:, None] * (goal - path[-1])
    assert np.abs(adapted - path - shift).max() < 0.002


def test_two_demonstrations_are_averaged_and_versions_kept(tmp_path):
    skill, store = Skill('wave'), SkillStore(str(tmp_path))
    assert store.load('wave') is None
    skill.add_demonstration(movement(HOME + 0.2))
    skill.add_demonstration(movement(HOME + 0.4, n=250))
    store.save(skill)
    loaded = store.load('wave')
    assert len(loaded.demonstrations) == len(loaded.versions) == 2
    assert np.allclose(loaded.current.path(100), skill.current.path(100))
    assert np.allclose(loaded.current.path(100)[-1], HOME + 0.3, atol=1e-4)


def test_playback_slows_down_for_a_far_goal():
    path = movement(HOME + 0.1)
    version = Version('taught', dmp.fit([path]), path[0], path[-1], 3.0)
    trajectory = make_trajectory(version, HOME + [2.5, 0, 0, 0, 0, 0])
    q = np.array([p.positions for p in trajectory.points])
    t = np.array([p.time_from_start.sec + 1e-9 * p.time_from_start.nanosec for p in trajectory.points])
    assert t[-1] > 3.0
    assert (np.abs(np.diff(q, axis=0) / np.diff(t)[:, None]) <= joint_limits()[0]).all()


def test_distance_to_a_box(shape):
    links, _ = shape.kinematics.frames(HOME)
    tip = links['tcp'][0][0]
    # A 2 cm box whose top is 5 cm below the tool. The fingertips reach 2.5 cm past the tool.
    below = [(tip - [0, 0.0, 0.06], np.eye(3), (0.2, 0.2, 0.02))]
    assert shape.distances(links, below)[0][0] == pytest.approx(0.025, abs=0.002)
    # Gripping a cube, the fingertips are the lowest part: 5 mm above the table.
    links, _ = shape.kinematics.frames(np.array([0.025, 0.046, 1.196, 0, 1.899, -1.546]))
    assert shape.distances(links, [])[1][0] == pytest.approx(0.005, abs=0.001)


@pytest.mark.parametrize('seed', range(3))
def test_practising_finds_a_way_around(shape, seed):
    arm = shape.kinematics
    down = arm.tcp(HOME)[1]
    start = arm.inverse([0.45, 0.2, 0.25], down, HOME)
    goal = arm.inverse([0.45, -0.2, 0.25], down, start)
    path = resample(np.array([start, goal]), 100)
    weights = dmp.fit([dmp.travel(start, goal, 100)])
    box = [(np.array([0.45, 0, 0.19]), np.eye(3), (0.08, 0.08, 0.30))]
    task = Task(shape, dmp.rollout(weights, start, goal, SAMPLES), goal, box)
    assert shape.distances(arm.frames(path)[0], box)[0].min() < 0
    better, costs = practise(task, weights, start, goal, seed)
    new = dmp.rollout(better, start, goal, 400)
    assert min(costs) < 0.1 * costs[0]
    assert shape.distances(arm.frames(new)[0], box)[0].min() > 0.03
    assert np.abs(new[-1] - goal).max() < 1e-3
    assert total_cost(task, dmp.rollout(better, start, goal, SAMPLES))[0] == pytest.approx(min(costs), rel=1e-6)


def test_practising_does_not_flatten_a_wave(shape):
    """With nothing in the way, a shorter path must not win over the taught shape."""
    start = HOME
    x = np.linspace(0, 1, 200)[:, None]
    path = start + 0.35 * np.sin(2 * np.pi * dmp.min_jerk(x)) * [1, 0, 0, 0, 0, 0]
    weights = dmp.fit([path])
    task = Task(shape, dmp.rollout(weights, start, path[-1], SAMPLES), path[-1], [])
    better, costs = practise(task, weights, start, path[-1])
    width = np.ptp(dmp.rollout(better, start, path[-1], 200)[:, 0])
    assert min(costs) < costs[0]
    assert width > 0.8 * np.ptp(path[:, 0])
