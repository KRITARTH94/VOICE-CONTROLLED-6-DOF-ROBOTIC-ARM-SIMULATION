"""One word changes a learned movement, in the right direction and by enough to see it."""
import numpy as np
import pytest

from voice_arm import dmp
from voice_arm.errors import MotionError
from voice_arm.kinematics import ArmKinematics
from voice_arm.refine import refined, WORDS
from voice_arm.skill_store import same_scene, Skill, Version

ARM = ArmKinematics()


def movement():
    """A swing of the tool to the side and back, 30 cm above the table plate."""
    down = ARM.tcp(np.array([-0.491, -0.334, 0.840, 0.0, 2.635, -2.062]))[1]
    q, out = np.array([-0.491, -0.334, 0.840, 0.0, 2.635, -2.062]), []
    for s in dmp.min_jerk(np.linspace(0, 1, 400)):
        q = ARM.inverse(np.array([0.40, 0.10 * np.sin(2 * np.pi * s), 0.30]), down, q)
        out.append(q)
    return Version('taught', dmp.fit([np.array(out)]).tolist(), out[0].tolist(), out[-1].tolist(), 6.0)


def measure(version):
    tool = ARM.frames(version.path(200))[0]['tcp'][0]
    return {'size': np.ptp(tool[:, 1]), 'height': tool[:, 2].mean(), 'time': version.duration}


@pytest.mark.parametrize('word', WORDS)
def test_each_word(word):
    what, sign = {'bigger': ('size', 1), 'smaller': ('size', -1), 'higher': ('height', 1), 'lower': ('height', -1),
                  'faster': ('time', -1), 'slower': ('time', 1)}[word]
    old = movement()
    before, after = measure(old), measure(refined(old, word, ARM))
    assert sign * (after[what] / before[what] - 1) >= 0.15


def one_way():
    """A wide swing that ends on the other side: all way and nearly no shape."""
    down = ARM.tcp(np.array([-0.491, -0.334, 0.840, 0.0, 2.635, -2.062]))[1]
    q, out = np.array([-0.491, -0.334, 0.840, 0.0, 2.635, -2.062]), []
    for s in dmp.min_jerk(np.linspace(0, 1, 400)):
        q = ARM.inverse(np.array([0.42, -0.18 + 0.36 * s, 0.30]), down, q)
        out.append(q)
    return Version('taught', dmp.fit([np.array(out)]).tolist(), out[0].tolist(), out[-1].tolist(), 6.0)


@pytest.mark.parametrize('word, sign', [('bigger', 1), ('smaller', -1)])
def test_size_of_a_movement_that_ends_somewhere_else(word, sign):
    old = one_way()
    assert sign * (measure(refined(old, word, ARM))['size'] / measure(old)['size'] - 1) >= 0.15


def test_no_faster_than_the_joints_allow():
    old = one_way()
    old.duration = 0.1
    with pytest.raises(MotionError, match='any faster'):
        refined(old, 'faster', ARM)


def test_unknown_word():
    with pytest.raises(MotionError):
        refined(movement(), 'greener', ARM)


def test_versions_for_one_scene():
    taught, scene = movement(), [['obstacle', 0.45, 0.0, 0.0]]
    around = Version('practised', taught.weights, taught.start, taught.goal, 6.0, scene=scene)
    skill = Skill('wave', [], [taught, around])
    assert skill.current is taught
    assert skill.for_scene([['obstacle', 0.455, 0.005, 0.05]]) is around
    assert skill.for_scene([['obstacle', 0.48, 0.0, 0.0]]) is None and skill.for_scene([]) is None
    assert same_scene([], []) and not same_scene(scene, [*scene, ['red_cube', 0.4, 0.2, 0.0]])
