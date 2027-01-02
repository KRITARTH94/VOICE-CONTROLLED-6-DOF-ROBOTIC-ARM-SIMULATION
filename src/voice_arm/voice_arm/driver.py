"""Sends trajectories to the controllers and can stop them at any moment."""
import threading
import time

from control_msgs.action import FollowJointTrajectory
import numpy as np
from rclpy.action import ActionClient
from rclpy.duration import Duration
from sensor_msgs.msg import JointState
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint

from .errors import MotionError, Stopped
from .kinematics import ARM_JOINTS

FINGER_JOINTS = ['left_finger_joint', 'right_finger_joint']
ANSWER_TIME = 30        # seconds; the virtual machine itself sometimes freezes for about 10


class Driver:
    def __init__(self, node, callback_group, listener):
        self.clock = listener.get_clock()          # simulation time
        self.positions, self.velocities = {}, {}
        self.stop_requested = threading.Event()
        self.lock = threading.Lock()
        self.active = None              # the goal that is running now
        listener.create_subscription(JointState, '/joint_states', self._on_joints, 10)
        # Shows the checks what is about to run. header.frame_id names the planner.
        self.announce = node.create_publisher(JointTrajectory, '/arm/path', 10)
        self.arm = ActionClient(node, FollowJointTrajectory, '/arm_controller/follow_joint_trajectory',
                                callback_group=callback_group)
        self.gripper = ActionClient(node, FollowJointTrajectory,
                                    '/gripper_controller/follow_joint_trajectory',
                                    callback_group=callback_group)

    def _on_joints(self, msg):
        self.velocities = dict(zip(msg.name, msg.velocity))
        self.positions = dict(zip(msg.name, msg.position))

    def wait_ready(self):
        while not all(j in self.positions for j in ARM_JOINTS + FINGER_JOINTS):
            time.sleep(0.1)
        self.arm.wait_for_server()
        self.gripper.wait_for_server()

    def q(self):
        return np.array([self.positions[j] for j in ARM_JOINTS])

    def opening(self):
        """How far each finger is open, in metres."""
        return np.array([self.positions[j] for j in FINGER_JOINTS])

    def stop(self):
        """Cancel whatever runs. The controller then holds the arm where it is."""
        self.stop_requested.set()
        with self.lock:
            active = self.active
        if active is not None:
            active.cancel_goal_async()

    def run(self, trajectory):
        """Follow a joint trajectory and wait until it has ended."""
        self.announce.publish(trajectory)
        self._execute(self.arm, trajectory)

    def move_gripper(self, opening, seconds=0.6):
        trajectory = JointTrajectory(joint_names=FINGER_JOINTS)
        trajectory.points = [JointTrajectoryPoint(positions=[float(opening)] * 2, velocities=[0.0, 0.0],
                                                  time_from_start=Duration(seconds=seconds).to_msg())]
        self._execute(self.gripper, trajectory)
        self.pause(0.25)                # let the fingers settle

    def pause(self, seconds):
        """Wait in simulation time, unless stopped."""
        end = self.clock.now() + Duration(seconds=seconds)
        while self.clock.now() < end:
            self.check_stop()
            time.sleep(0.005)

    def check_stop(self):
        if self.stop_requested.is_set():
            raise Stopped()

    def _execute(self, client, trajectory):
        self.check_stop()
        trajectory.header.stamp.sec = trajectory.header.stamp.nanosec = 0     # 0 means start now
        future = client.send_goal_async(FollowJointTrajectory.Goal(trajectory=trajectory))
        try:
            handle = self._wait(future, ANSWER_TIME)
        except MotionError:
            # We report a failure now, so a goal that arrives late must not move the arm any more.
            future.add_done_callback(lambda late: late.result().accepted and late.result().cancel_goal_async())
            raise
        if not handle.accepted:
            raise MotionError('The controller refused the motion.')
        with self.lock:
            self.active = handle
        if self.stop_requested.is_set():      # stop arrived while the goal was being sent
            handle.cancel_goal_async()
        last = trajectory.points[-1].time_from_start
        # Generous limit in real time, because the simulation can run slower than real time.
        try:
            result = self._wait(handle.get_result_async(), 10 * (last.sec + 1) + 30)
        except MotionError:
            handle.cancel_goal_async()
            raise
        finally:
            with self.lock:
                self.active = None
        self.check_stop()
        if result.result.error_code != 0:
            raise MotionError('The motion did not finish properly.')

    @staticmethod
    def _wait(future, timeout):
        done = threading.Event()
        future.add_done_callback(lambda _: done.set())
        if not done.wait(timeout):
            raise MotionError('The controller did not answer.')
        return future.result()
