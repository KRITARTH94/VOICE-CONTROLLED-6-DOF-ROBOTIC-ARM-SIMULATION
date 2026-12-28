"""Turns a learned path into a trajectory for the controller, no faster than the joints allow."""
from functools import lru_cache
import os

from ament_index_python.packages import get_package_share_directory
import numpy as np
from rclpy.duration import Duration
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint
import yaml

from .kinematics import ARM_JOINTS
from .recording import STEP

MARGIN = 0.95           # stay a little below the limits


@lru_cache(maxsize=1)
def joint_limits():
    """Highest speed and acceleration of each joint, from the MoveIt settings."""
    path = os.path.join(get_package_share_directory('voice_arm_moveit'), 'config', 'moveit.yaml')
    with open(path) as f:
        limits = yaml.safe_load(f)['robot_description_planning']['joint_limits']
    return (np.array([limits[j]['max_velocity'] for j in ARM_JOINTS]),
            np.array([limits[j]['max_acceleration'] for j in ARM_JOINTS]))


def safe_duration(path, duration):
    """The wanted duration, or a longer one if a joint would be too fast.

    A changed end point or a detour makes the way longer, so it needs more time."""
    speed_limit, acceleration_limit = joint_limits()
    step = duration / (len(path) - 1)
    speed = (np.abs(np.diff(path, axis=0)).max(axis=0) / step / (MARGIN * speed_limit)).max()
    acceleration = (np.abs(np.diff(path, 2, axis=0)).max(axis=0) / step ** 2
                    / (MARGIN * acceleration_limit)).max()
    # Taking k times longer divides speed by k and acceleration by k squared.
    return duration * max(1.0, speed, np.sqrt(acceleration))


def make_trajectory(version, goal=None):
    """JointTrajectory for a skill version, on request with another goal (six joint angles)."""
    duration = safe_duration(version.path(200, goal), version.duration)
    n = int(np.ceil(duration / STEP)) + 1
    path = version.path(n, goal)
    times = np.linspace(0, duration, n)
    speed = np.gradient(path, times, axis=0)
    speed[0] = speed[-1] = 0
    trajectory = JointTrajectory(joint_names=ARM_JOINTS)
    trajectory.points = [
        JointTrajectoryPoint(positions=q.tolist(), velocities=v.tolist(),
                             time_from_start=Duration(seconds=float(t)).to_msg())
        for q, v, t in zip(path, speed, times)]
    return trajectory
