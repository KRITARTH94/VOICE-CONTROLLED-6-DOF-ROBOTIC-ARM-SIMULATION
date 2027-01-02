"""The geometry of a push, and the model that learns from tries."""
import numpy as np

from voice_arm import push
from voice_arm.kinematics import ArmKinematics

HOME = [-0.491, -0.334, 0.840, 0.0, 2.635, -2.062]


def test_rectangles_from_above():
    a = push.corners(np.array([0, 0]), 0, (0.08, 0.08))
    assert push.overlap(a, push.corners(np.array([0.05, 0]), 0, (0.04, 0.04)))
    assert not push.overlap(a, push.corners(np.array([0.07, 0]), 0, (0.04, 0.04)))
    # Two squares turned by 45 degrees: their upright boxes would touch, they don't
    assert not push.overlap(push.corners(np.array([0, 0]), np.pi / 4, (0.08, 0.08)), push.corners(np.array([0.07, 0.07]), np.pi / 4, (0.04, 0.04)))


def test_the_hand_goes_straight_behind_the_box():
    arm = ArmKinematics()
    down = arm.tcp(np.array(HOME))[1]
    start, goal = np.array([0.35, 0.08]), np.array([0.35, -0.04])
    above, _, path, _, _ = next(push.ways_to_push(arm, down, 0.04, start, goal, [0.65, 0.085, 0.01, 0.1, 0.0]))
    tool = arm.frames(path)[0]['tcp'][0]
    assert np.allclose(tool[:, 2], 0.085, atol=1e-3) and np.ptp(tool[:, 0]) < 1e-3
    assert abs(tool[-1, 1] - (-0.04 + 0.04 + push.FINGER)) < 1e-3            # the front of the fingers stops at the box's side
    assert arm.frames(np.array([above]))[0]['tcp'][0][0, 2] > 0.18


def test_outcome():
    good = push.outcome(np.array([0.35, 0]), np.array([0.35, 0.1]), [0.35, 0.09, 0.2], np.eye(3))
    assert np.allclose(good[:3], [-0.01, 0, 0]) and not good[3]


def test_it_learns_from_tries():
    """A pretend world: the thing stops short, depending on the speed and the extra length."""
    rng, model = np.random.default_rng(0), push.PushModel('box side')

    def world(start, goal, numbers):
        way = (goal - start) / np.linalg.norm(goal - start)
        end = goal + way * (0.1 * (numbers[3] - 0.15) + numbers[4]) + [0.5 * numbers[2], 0]
        return push.outcome(start, goal, [*end, 0.2], np.eye(3))

    def task():
        side = rng.choice([-1, 1])
        start = np.array([0.35, -side * 0.06])
        return start, start + [0, side * rng.uniform(0.06, 0.18)]
    for _ in range(48):
        start, goal = task()
        numbers = model.choose(start, goal, explore=True)[0]
        model.add(start, goal, numbers, world(start, goal, numbers))
    model.fit()
    errors = [np.hypot(*world(s, g, model.choose(s, g)[0])[:2]) for s, g in (task() for _ in range(8))]
    assert np.median(errors) < 0.008


def test_aside():
    assert push.goal_of((0.35, 0.05), 'aside', 0.1)[1] > 0.1 and push.goal_of((0.35, -0.05), 'aside', 0.1)[1] < -0.1


def test_an_arm_at_its_limit_can_move_again():
    arm = ArmKinematics()
    q = np.array(HOME)
    q[2] = arm.upper[2] + 2e-6              # what the joint sensors say after stopping at the limit
    assert (arm.just_inside(q) < arm.upper).all() and np.abs(arm.just_inside(q) - q).max() < 2e-4
    q[2] = arm.upper[2] + 0.1
    assert arm.just_inside(q)[2] == q[2]    # a real error is not hidden
