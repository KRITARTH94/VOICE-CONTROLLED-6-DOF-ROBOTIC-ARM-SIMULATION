"""Knows where the objects are and keeps MoveIt's picture of them up to date."""
import threading
import time

import numpy as np
from scipy.spatial.transform import Rotation
from tf2_msgs.msg import TFMessage

from .errors import MotionError
from .objects import CUBE_SIZE, CUBES, OBSTACLE, OBSTACLE_SIZE, WALL_SIZE, WALLS

SIZES = {**{name: (CUBE_SIZE,) * 3 for name in CUBES}, OBSTACLE: OBSTACLE_SIZE,
         **{name: WALL_SIZE for name in WALLS}}


class Table:
    """The planner is only needed for update(); other programs just look things up."""

    def __init__(self, listener, planner=None):
        self.planner = planner
        self.lock = threading.Lock()
        self.poses, self.held = {}, None
        listener.create_subscription(TFMessage, '/object_poses', self._on_poses, 10)

    def _on_poses(self, msg):
        poses = {}
        for t in msg.transforms:
            p, r = t.transform.translation, t.transform.rotation
            poses[t.child_frame_id] = (np.array([p.x, p.y, p.z]), np.array([r.x, r.y, r.z, r.w]))
        with self.lock:
            self.poses = poses

    def update(self):
        """Copy the true positions into MoveIt. The held object is left out: it moves with the hand."""
        with self.lock:
            poses = dict(self.poses)
        for name, (position, quaternion) in poses.items():
            if name in SIZES and name != self.held:
                self.planner.set_box(name, position, quaternion, SIZES[name])
        for name in list(self.planner.boxes.keys() - set(poses)):
            self.planner.remove_box(name)

    def position(self, name):
        with self.lock:
            if name not in self.poses:
                raise MotionError(f'I cannot see the {name.replace("_", " ")}.')
            return self.poses[name][0].copy()

    def yaw(self, name):
        """Rotation about the vertical, between -45 and 45 degrees: a cube looks the same every 90."""
        with self.lock:
            angle = Rotation.from_quat(self.poses[name][1]).as_euler('zyx')[0]
        return (angle + np.pi / 4) % (np.pi / 2) - np.pi / 4

    def blocked_by(self, x, y, clearance=0.05):
        """Name of an object whose side is closer to a spot than this, or None."""
        with self.lock:
            for name, (position, turn) in self.poses.items():
                if name == self.held:
                    continue
                angle = Rotation.from_quat(turn).as_euler('zyx')[0]
                dx, dy = x - position[0], y - position[1]
                along = abs(np.cos(angle) * dx + np.sin(angle) * dy) - SIZES[name][0] / 2
                across = abs(np.cos(angle) * dy - np.sin(angle) * dx) - SIZES[name][1] / 2
                if np.hypot(max(along, 0), max(across, 0)) < clearance:
                    return name
        return None

    def on_top_of(self, name):
        """The cube that stands on this one, or None."""
        base = self.position(name)
        with self.lock:
            for other, (position, _) in self.poses.items():
                offset = position - base
                if other in CUBES and other not in (name, self.held) and np.hypot(*offset[:2]) < CUBE_SIZE \
                        and 0.5 * CUBE_SIZE < offset[2] < 1.5 * CUBE_SIZE:
                    return other
        return None

    def wait_for(self, name, there, timeout=5.0):
        """Wait until an object has appeared or gone."""
        end = time.monotonic() + timeout
        while (name in self.poses) != there:
            if time.monotonic() > end:
                raise MotionError('The simulation did not answer.')
            time.sleep(0.02)
