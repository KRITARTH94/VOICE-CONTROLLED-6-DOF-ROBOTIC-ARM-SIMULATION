"""Shared helper for the checks: reads the simulation and sends plain joint trajectories."""
import atexit
import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time

import numpy as np
import rclpy
from control_msgs.action import FollowJointTrajectory
from rclpy.action import ActionClient
from rclpy.duration import Duration
from rclpy.executors import ExternalShutdownException, SingleThreadedExecutor
from rclpy.node import Node
from rclpy.parameter import Parameter
from rcl_interfaces.srv import SetParameters
from sensor_msgs.msg import JointState
from tf2_msgs.msg import TFMessage
from trajectory_msgs.msg import JointTrajectoryPoint

own_memory = None
if 'VOICE_ARM_MEMORY' not in os.environ:            # a check must not change what the arm learned from you
    own_memory = os.environ['VOICE_ARM_MEMORY'] = tempfile.mkdtemp(prefix='voice_arm_memory_')
    atexit.register(shutil.rmtree, own_memory, ignore_errors=True)

from report import report, save_rows  # noqa: F401  (the checks import save_rows from here)
from voice_arm.arm_client import ArmClient
from voice_arm.cpu import leave_simulation_core
from voice_arm.objects import CUBES

leave_simulation_core()
ARM = [f'joint_{i}' for i in range(1, 7)]
FINGERS = ['left_finger_joint', 'right_finger_joint']


class Probe(Node):
    def __init__(self, name='probe'):
        super().__init__(name, parameter_overrides=[Parameter('use_sim_time', value=True)])
        self.joints, self.velocities, self.objects = {}, {}, {}
        self.log = None                      # set to [] to record (sim time, arm angles)
        self.speeds = None                   # set to [] to record (sim time, fastest arm joint in rad/s)
        self.create_subscription(JointState, '/joint_states', self._on_joints, 50)
        self.create_subscription(TFMessage, '/object_poses', self._on_objects, 10)
        self.arm = ActionClient(self, FollowJointTrajectory, '/arm_controller/follow_joint_trajectory')
        self.gripper = ActionClient(self, FollowJointTrajectory, '/gripper_controller/follow_joint_trajectory')
        self.at_end = []                     # functions that close programs started by the check
        self.executor_ = SingleThreadedExecutor()
        self.executor_.add_node(self)
        threading.Thread(target=self._spin, daemon=True).start()

    def _spin(self):
        try:
            self.executor_.spin()
        except ExternalShutdownException:
            # Interrupted from outside. Simulation time stands still from now on, so don't wait for it.
            for clean_up in self.at_end:
                clean_up()
            os._exit(1)

    def _on_joints(self, msg):
        self.joints = dict(zip(msg.name, msg.position))
        self.velocities = dict(zip(msg.name, msg.velocity))
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
        if self.speeds is not None:
            self.speeds.append((stamp, max(abs(self.velocities[j]) for j in ARM)))
        if self.log is not None:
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
                if self.count_publishers('/joint_states') == 1:
                    return
                missing = ['a single source of /joint_states: close other robot programs, such as the slider window']
            time.sleep(0.1)
        seen = list(self.objects)
        shutdown(self)
        raise SystemExit(f'the simulation is not ready. Missing: {missing}; objects seen: {seen}')

    def q(self, names=ARM):
        return np.array([self.joints[j] for j in names])

    def set_parameter(self, node, name, value):
        """Change a setting of a running node, for example /motion path_network."""
        client = self.create_client(SetParameters, f'{node}/set_parameters')
        if not client.wait_for_service(30):
            raise TimeoutError(f'{node} does not answer')
        answer = wait(client.call_async(SetParameters.Request(parameters=[Parameter(name, value=value).to_parameter_msg()])))
        if not answer.results[0].successful:
            raise RuntimeError(answer.results[0].reason)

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


def shutdown(probe):
    """Stop the background thread before ROS goes away, otherwise Python crashes on exit."""
    probe.executor_.shutdown()
    rclpy.shutdown()


def finish(probe, results, part=''):
    """Print a pass/fail table and leave with the matching exit code."""
    code = report(results, part)
    if own_memory:
        shutil.rmtree(own_memory, ignore_errors=True)
    # Leave directly: tearing down ROS while its background thread runs can crash Python.
    os._exit(code)


class SkillNodeProcess:
    """A skill node with its own folder. The one from the launch file must not run at the same time."""

    def __init__(self, probe, folder):
        self.probe, self.folder, self.process = probe, folder, None
        self.client = ArmClient(probe, '/skills')
        if self._running():
            raise SystemExit('A skill node is already running. Start the simulation with skills:=false.')
        atexit.register(self.close)
        probe.at_end.append(self.close)
        self.start()

    def _running(self):
        time.sleep(1.0)                     # discovery takes a moment
        return 'skills' in self.probe.get_node_names()

    def start(self):
        environment = {**os.environ, 'VOICE_ARM_SKILLS': self.folder, 'OPENBLAS_NUM_THREADS': '1'}
        log = open(os.path.join(os.environ['VOICE_ARM_DIR'], 'logs', 'skill_node.log'), 'a')
        self.process = subprocess.Popen(['ros2', 'run', 'voice_arm', 'skill_node'], env=environment,
                                        stdout=log, stderr=log, start_new_session=True)
        if not self.client.wait_ready(30):
            raise SystemExit('the skill node did not start, see logs/skill_node.log')
        self.probe.sleep(0.5)               # let it see the joints and objects

    def close(self):
        if self.process and self.process.poll() is None:
            os.killpg(self.process.pid, signal.SIGINT)      # like Ctrl+C, so that ROS says goodbye
            try:
                self.process.wait(10)
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid, signal.SIGKILL)
                self.process.wait()

    def restart(self):
        self.close()
        while self.client.actions.server_is_ready():        # until the old node is forgotten
            time.sleep(0.1)
        self.start()
