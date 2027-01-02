"""Forward and inverse kinematics read straight from the URDF, using only numpy.

MoveIt does the kinematics when the arm moves. This small version exists for the
tests and for the learning code, which must check thousands of poses in seconds.
"""
import os
import xml.etree.ElementTree as ET

import numpy as np

ARM_JOINTS = [f'joint_{i}' for i in range(1, 7)]


def load_urdf():
    """Return the robot model as URDF text."""
    import xacro
    from ament_index_python.packages import get_package_share_directory
    share = get_package_share_directory('voice_arm_description')
    return xacro.process_file(os.path.join(share, 'urdf', 'voice_arm.urdf.xacro')).toxml()


def rpy_matrix(roll, pitch, yaw):
    """Rotation matrix for URDF roll-pitch-yaw angles."""
    cr, sr, cp, sp = np.cos(roll), np.sin(roll), np.cos(pitch), np.sin(pitch)
    cy, sy = np.cos(yaw), np.sin(yaw)
    return np.array([
        [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
        [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
        [-sp, cp * sr, cp * cr]])


def axis_rotations(axis, angles):
    """Rotation matrices about one axis for many angles (Rodrigues' formula)."""
    x, y, z = axis
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    angles = np.asarray(angles)[:, None, None]
    return np.eye(3) + np.sin(angles) * k + (1 - np.cos(angles)) * (k @ k)


class ArmKinematics:
    """The chain world -> tcp. All methods take joint angles of shape (6,) or (N, 6)."""

    def __init__(self, urdf_text=None):
        root = ET.fromstring(urdf_text or load_urdf())
        by_child = {j.find('child').get('link'): j for j in root.findall('joint')}
        chain, link = [], 'tcp'
        while link in by_child:                 # walk from the tool back to the world
            chain.insert(0, by_child[link])
            link = by_child[link].find('parent').get('link')

        self.steps, lower, upper, velocity = [], [], [], []
        for joint in chain:
            origin = joint.find('origin')
            xyz = np.array([float(v) for v in origin.get('xyz', '0 0 0').split()])
            rot = rpy_matrix(*[float(v) for v in origin.get('rpy', '0 0 0').split()])
            axis = None
            if joint.get('type') == 'revolute':
                axis = np.array([float(v) for v in joint.find('axis').get('xyz').split()])
                limit = joint.find('limit')
                lower.append(float(limit.get('lower')))
                upper.append(float(limit.get('upper')))
                velocity.append(float(limit.get('velocity')))
            self.steps.append((joint.find('child').get('link'), xyz, rot, axis))
        self.lower, self.upper = np.array(lower), np.array(upper)
        self.max_velocity = np.array(velocity)

    def frames(self, q):
        """Pose of every link: {link: (positions (N,3), rotations (N,3,3))}, plus the joint axes."""
        q = np.atleast_2d(q)
        pos = np.zeros((len(q), 3))
        rot = np.tile(np.eye(3), (len(q), 1, 1))
        links, axes, i = {}, [], 0
        for name, xyz, fixed_rot, axis in self.steps:
            pos = pos + rot @ xyz
            rot = rot @ fixed_rot
            if axis is not None:
                axes.append((pos, rot @ axis))
                rot = rot @ axis_rotations(axis, q[:, i])
                i += 1
            links[name] = (pos, rot)
        return links, axes

    def tcp(self, q):
        """Position (3,) and rotation (3,3) of the tool for one pose."""
        pos, rot = self.frames(q)[0]['tcp']
        return pos[0], rot[0]

    def jacobian(self, q):
        """6x6 matrix that turns joint speeds into tool speed (linear, then angular)."""
        links, axes = self.frames(q)
        tip = links['tcp'][0][0]
        return np.array([np.r_[np.cross(a[0], tip - p[0]), a[0]] for p, a in axes]).T

    def just_inside(self, q):
        """A measured pose that is a hair beyond a joint limit, put back to it. MoveIt plans nothing from outside, so
        an arm that stopped exactly at a limit could never move again. More than 0.01 rad is a real error and stays."""
        inside = np.clip(q, self.lower + 1e-4, self.upper - 1e-4)
        return np.where(np.abs(inside - q) < 0.01, inside, q)

    def inverse(self, position, rotation, start, tolerance=1e-5, max_steps=200):
        """Joint angles that put the tool at a pose, searching from `start`. None if not found."""
        q = np.array(start, float)
        for _ in range(max_steps):
            pos, rot = self.tcp(q)
            # orientation error as a rotation vector (small-angle form)
            turn = 0.5 * sum(np.cross(rot[:, k], rotation[:, k]) for k in range(3))
            error = np.r_[position - pos, turn]
            if np.linalg.norm(error) < tolerance:
                return q
            jac = self.jacobian(q)
            # damped least squares: stays calm close to singular poses
            step = jac.T @ np.linalg.solve(jac @ jac.T + 1e-4 * np.eye(6), error)
            step *= min(1.0, 0.3 / max(np.abs(step).max(), 1e-9))
            q = np.clip(q + step, self.lower, self.upper)
        return None
