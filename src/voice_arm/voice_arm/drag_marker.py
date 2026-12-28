"""A handle in RViz for teaching by hand: drag it, let go, and the arm follows.

It also draws the objects on the table, so that RViz alone is enough for a lesson.
"""
import threading

from interactive_markers.interactive_marker_server import InteractiveMarkerServer
import numpy as np
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.parameter import Parameter
from scipy.spatial.transform import Rotation
from sensor_msgs.msg import JointState
from visualization_msgs.msg import (InteractiveMarker, InteractiveMarkerControl, InteractiveMarkerFeedback,
                                    Marker, MarkerArray)

from .arm_client import ArmClient
from .kinematics import ARM_JOINTS, ArmKinematics
from .objects import CUBES
from .table import SIZES, Table

NAME = 'tool'


class DragMarker(Node):
    def __init__(self):
        super().__init__('drag_marker', parameter_overrides=[Parameter('use_sim_time', value=True)])
        self.arm, self.kinematics = ArmClient(self), ArmKinematics()
        self.table = Table(self)
        self.q, self.dragging, self.moving = None, False, False
        self.server = InteractiveMarkerServer(self, 'drag')
        self.server.insert(make_handle(), feedback_callback=self.on_feedback)
        self.server.applyChanges()
        self.objects = self.create_publisher(MarkerArray, '/objects', 1)
        self.create_subscription(JointState, '/joint_states', self.on_joints, 1)
        self.create_timer(0.2, self.refresh)

    def on_joints(self, msg):
        angles = dict(zip(msg.name, msg.position))
        self.q = np.array([angles[j] for j in ARM_JOINTS])

    def refresh(self):
        """Keep the handle on the tool while nobody drags it, and redraw the objects."""
        if self.q is not None and not self.dragging and not self.moving:
            position, rotation = self.kinematics.tcp(self.q)
            handle = self.server.get(NAME)
            set_pose(handle.pose, position, Rotation.from_matrix(rotation).as_quat())
            self.server.setPose(NAME, handle.pose)
            self.server.applyChanges()
        with self.table.lock:
            poses = dict(self.table.poses)
        self.objects.publish(MarkerArray(markers=[
            make_box(i, name, *poses[name]) for i, name in enumerate(SIZES) if name in poses]))

    def on_feedback(self, feedback):
        if feedback.event_type == InteractiveMarkerFeedback.MOUSE_DOWN:
            self.dragging = True
        elif feedback.event_type == InteractiveMarkerFeedback.MOUSE_UP:
            self.dragging = False
            if not self.moving:
                self.moving = True
                p, o = feedback.pose.position, feedback.pose.orientation
                threading.Thread(target=self.follow, args=([p.x, p.y, p.z, o.x, o.y, o.z, o.w],),
                                 daemon=True).start()

    def follow(self, pose):
        try:
            ok, message = self.arm.send('move_to_pose', values=pose)
            if not ok:
                self.get_logger().warning(message)      # the handle jumps back to the tool
        finally:
            self.moving = False


def set_pose(pose, position, quaternion):
    pose.position.x, pose.position.y, pose.position.z = (float(v) for v in position)
    (pose.orientation.x, pose.orientation.y,
     pose.orientation.z, pose.orientation.w) = (float(v) for v in quaternion)


def make_handle():
    """An arrow and a ring for each axis."""
    handle = InteractiveMarker(name=NAME, description='drag me, then let go', scale=0.25)
    handle.header.frame_id = 'world'
    half = float(np.sqrt(0.5))
    for axis in 'xyz':
        for mode in (InteractiveMarkerControl.MOVE_AXIS, InteractiveMarkerControl.ROTATE_AXIS):
            control = InteractiveMarkerControl(name=f'{axis}{mode}', interaction_mode=mode)
            control.orientation.w = half            # a quarter turn that points the control along the axis
            setattr(control.orientation, {'x': 'x', 'y': 'z', 'z': 'y'}[axis], half)
            handle.controls.append(control)
    return handle


def make_box(number, name, position, quaternion):
    box = Marker(ns='objects', id=number, type=Marker.CUBE)
    box.header.frame_id = 'world'
    box.lifetime.sec = 1                            # disappears by itself when the object is gone
    set_pose(box.pose, position, quaternion)
    box.scale.x, box.scale.y, box.scale.z = SIZES[name]
    colour = CUBES[name][2] if name in CUBES else '0.90 0.75 0.10 1'
    box.color.r, box.color.g, box.color.b, box.color.a = (float(v) for v in colour.split())
    return box


def main():
    rclpy.init()
    try:
        rclpy.spin(DragMarker())
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
