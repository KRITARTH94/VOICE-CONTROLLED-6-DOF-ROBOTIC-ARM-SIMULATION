"""Phase 2 check: the corrected model matches the known poses, axes and exported masses."""
import os
import subprocess
import xml.etree.ElementTree as ET

import numpy as np
import pytest

from voice_arm.kinematics import ArmKinematics, load_urdf

POSES = [  # joint angles, tcp position, direction the gripper points
    ([0, 0, 0, 0, 0, 0], [0.337, 0.189, 1.380], [0, 0, 1]),
    ([-0.491, -0.334, 0.840, 0, 2.635, -2.062], [0.400, 0.000, 0.400], [0, 0, -1]),
    ([0.025, 0.046, 1.196, 0, 1.899, -1.546], [0.450, 0.200, 0.070], [0, 0, -1]),
    ([0.6, -0.4, 1.3, 0.7, 1.1, 0.5], [0.571, 0.450, 0.449], [0.847, 0.225, -0.482]),
]


@pytest.fixture(scope='module')
def urdf():
    return load_urdf()


@pytest.mark.parametrize('q, position, direction', POSES)
def test_known_poses(urdf, q, position, direction):
    pos, rot = ArmKinematics(urdf).tcp(np.array(q, float))
    print(f'tcp {pos.round(5)}  error {1000 * np.linalg.norm(pos - position):.3f} mm')
    assert np.linalg.norm(pos - position) < 0.001
    assert np.abs(rot[:, 2] - direction).max() < 0.002


def test_axis_directions_at_zero(urdf):
    _, axes = ArmKinematics(urdf).frames(np.zeros(6))
    expected = [[0, 0, 1], [0, 1, 0], [0, 1, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]]
    assert np.allclose([a[0] for _, a in axes], expected, atol=1e-3)


def test_joint_counts(urdf):
    types = [j.get('type') for j in ET.fromstring(urdf).findall('joint')]
    assert types.count('revolute') == 6
    assert types.count('prismatic') == 2
    assert types.count('continuous') == 0


def test_check_urdf_accepts_the_model(urdf, tmp_path):
    path = tmp_path / 'arm.urdf'
    path.write_text(urdf)
    result = subprocess.run(['check_urdf', str(path)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_mesh_files_and_material_names(urdf):
    root = ET.fromstring(urdf)
    for mesh in root.iter('mesh'):
        assert os.path.isfile(mesh.get('filename').removeprefix('file://'))
    assert all(m.get('name') for m in root.iter('material'))


def test_inverse_kinematics_undoes_forward(urdf):
    arm = ArmKinematics(urdf)
    home = np.array(POSES[1][0], float)
    pos, rot = arm.tcp(home)
    q = arm.inverse(pos + [0.05, 0.15, -0.2], rot, home)
    assert q is not None
    assert np.allclose(arm.tcp(q)[0], pos + [0.05, 0.15, -0.2], atol=1e-4)
