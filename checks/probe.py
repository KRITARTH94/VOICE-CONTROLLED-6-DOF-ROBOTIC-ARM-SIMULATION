"""Shared helper for the checks: reads the simulation and sends plain joint trajectories."""
import csv
import os
import sys
import threading
import time

import numpy as np
import rclpy
from control_msgs.action import FollowJointTrajectory
from rclpy.action import ActionClient
from rclpy.duration import Duration
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.parameter import Parameter
from sensor_msgs.msg import JointState
from tf2_msgs.msg import TFMessage
from trajectory_msgs.msg import JointTrajectoryPoint

from voice_arm.cpu import leave_simulation_core
from voice_arm.objects import CUBES

leave_simulation_core()
ARM = [f'joint_{i}' for i in range(1, 7)]
FINGERS = ['left_finger_joint', 'right_finger_joint']
RESULTS = os.path.join(os.environ.get('VOICE_ARM_DIR', '.'), 'results')


class Probe(Node):
    def __init__(self, name='probe'):
        super().__init__(name, parameter_overrides=[Parameter('use_sim_time', value=True)])
        self.joints, self.velocities, self.objects = {}, {}, {}
        self.log = None                      # set to [] to record (sim time, arm angles)
        self.create_subscription(JointState, '/joint_states', self._on_joints, 50)
        self.create_subscription(TFMessage, '/object_poses', self._on_objects, 10)
        self.arm = ActionClient(self, FollowJointTrajectory, '/arm_controller/follow_joint_trajectory')
        self.gripper = ActionClient(self, FollowJointTrajectory, '/gripper_controller/follow_joint_trajectory')
        self.executor_ = SingleThreadedExecutor()
        self.executor_.add_node(self)
        threading.Thread(target=self.executor_.spin, daemon=True).start()

    def _on_joints(self, msg):
        self.joints = dict(zip(msg.name, msg.position))
        self.velocities = dict(zip(msg.name, msg.velocity))
        if self.log is not None:
            stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
            self.log.append((stamp, [self.joints[j] for j in ARM]))

    def _on_objects(self, msg):
        for t in msg.transforms:
            p = t.transform.translation
            self.objects[t.child_frame_id] = np.array([p.x, p.y, p.z])

    def now(self):
        return self.get_clock().now().nanoseconds * 1e-9

    def sleep(self, seconds):
        """Wait in simulation time."""
        end = self.now() + seconds
        while self.now() < end:
            time.sleep(0.005)

    def wait_ready(self, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            missing = [j for j in ARM + FINGERS if j not in self.joints]
            missing += [c for c in CUBES if c not in self.objects]
            missing += [n for n, c in (('arm', self.arm), ('gripper', self.gripper)) if not c.server_is_ready()]
            if not missing:
                return
            time.sleep(0.1)
        seen = list(self.objects)
        shutdown(self)
        raise SystemExit(f'the simulation is not ready. Missing: {missing}; objects seen: {seen}')

    def q(self, names=ARM):
        return np.array([self.joints[j] for j in names])

    def send(self, client, names, target, seconds):
        goal = FollowJointTrajectory.Goal()
        goal.trajectory.joint_names = list(names)
        goal.trajectory.points = [JointTrajectoryPoint(
            positions=[float(v) for v in target], velocities=[0.0] * len(names),
            time_from_start=Duration(seconds=seconds).to_msg())]
        handle = wait(client.send_goal_async(goal))
        return wait(handle.get_result_async()).result.error_code

    def move_arm(self, target, seconds):
        return self.send(self.arm, ARM, target, seconds)

    def move_gripper(self, opening, seconds=0.6):
        return self.send(self.gripper, FINGERS, [opening] * 2, seconds)


def wait(future, timeout=60):
    end = time.time() + timeout
    while not future.done():
        if time.time() > end:
            raise TimeoutError('no answer from ROS')
        time.sleep(0.002)
    return future.result()


def save_rows(filename, header, rows):
    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, filename), 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def shutdown(probe):
    """Stop the background thread before ROS goes away, otherwise Python crashes on exit."""
    probe.executor_.shutdown()
    rclpy.shutdown()


def finish(probe, results):
    """Print a pass/fail table and leave with the matching exit code."""
    for name, passed, detail in results:
        print(f"{'PASS' if passed else 'FAIL'}  {name}: {detail}")
    sys.stdout.flush()
    # Leave directly: tearing down ROS while its background thread runs can crash Python.
    os._exit(0 if all(r[1] for r in results) else 1)
