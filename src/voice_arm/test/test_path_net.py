"""The path network's own arithmetic. How good its paths are is measured by checks/check_path_net.py."""
import os

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from voice_arm import path_net
from voice_arm.objects import TABLE_TOP, WALL_SIZE
from voice_arm.path_net import as_box, bend, KNOTS, PathNet, spline

START, GOAL = np.array([-0.5, -0.3, 0.8, 0, 2.6, -2.0]), np.array([0.5, 0.0, 1.0, 0.1, 2.1, 0.2])
WALL = [0.31, 0.0, 0.0, 0.09, 0.015, 0.25, 0.0]


@pytest.fixture(scope='module')
def net():
    return PathNet()


def test_spline_keeps_the_ends():
    curve, step = spline(50)
    assert curve.shape == (50, KNOTS)
    assert np.abs(curve[[0, -1]]).max() < 1e-12 and step[0] == 0 and step[-1] == 1
    path = bend(START, GOAL, np.ones((KNOTS, 6)))
    assert np.allclose(path[0], START) and np.allclose(path[-1], GOAL)


def test_order_and_number_of_boxes_do_not_matter(net):
    a, b = [0.45, 0.2, 0.3, 0.02, 0.02, 0.04, 0.0], [0.4, -0.2, 0.0, 0.04, 0.04, 0.3, 0.0]
    assert np.allclose(net.plan(START, GOAL, [WALL, a, b]), net.plan(START, GOAL, [b, WALL, a]))
    assert net.plan(START, GOAL, [WALL]).shape == (path_net.POSES, 6)


def test_a_wall_changes_the_path(net):
    low, high = [*WALL[:5], 0.03, 0.0], WALL
    assert np.abs(net.plan(START, GOAL, [low]) - net.plan(START, GOAL, [high])).max() > 0.05


def test_as_box():
    standing = as_box([0.3, 0.1, TABLE_TOP + 0.125], np.eye(3), WALL_SIZE)
    assert np.allclose(standing, [0.3, 0.1, 0, 0.09, 0.015, 0.25, 0], atol=1e-9)
    turned = as_box([0.3, 0.1, TABLE_TOP + 0.125], Rotation.from_euler('z', 0.5).as_matrix(), WALL_SIZE)
    assert np.allclose(turned, [0.3, 0.1, 0.5, 0.09, 0.015, 0.25, 0], atol=1e-9)
    fallen = as_box([0.3, 0.1, TABLE_TOP + 0.015], Rotation.from_euler('x', np.pi / 2).as_matrix(), WALL_SIZE)
    assert np.allclose(sorted(fallen[3:5]), [0.09, 0.125]) and np.isclose(fallen[5], 0.03)


def test_missed_problems_are_kept(tmp_path):
    file = str(tmp_path / 'memory' / 'missed.jsonl')
    assert path_net.missed_problems(file) == []
    path_net.remember_missed(START, GOAL, [np.array(WALL)], True, file)
    path_net.remember_missed(START, GOAL, [np.array(WALL)], False, file)
    rows = path_net.missed_problems(file)
    assert len(rows) == 2 and rows[0]['carrying'] is True and np.allclose(rows[0]['boxes'][0], WALL)


def test_the_robot_programs_never_import_pytorch():
    folder = os.path.dirname(path_net.__file__)
    for name in os.listdir(folder):
        if name.endswith('.py'):
            with open(os.path.join(folder, name), encoding='utf-8') as f:
                assert 'import torch' not in f.read(), name
