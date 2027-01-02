"""Movements with a fixed form: shapes in the air, and waving."""
import numpy as np
from rclpy.duration import Duration
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint

from .errors import MotionError
from .kinematics import ARM_JOINTS

CENTRE = np.array([0.42, 0.0, 0.36])    # the shapes stand upright here, facing the front of the arm
SHAPES = 'circle', 'square', 'triangle', 'star', 'eight'
SIZE = 0.08                             # half the width of a shape
FACTORS = {'bigger': 1.5, 'smaller': 0.6}
STEP = 0.05                             # seconds between two points of a path
TOOL_SPEED = 0.25                       # m/s at full speed
WAVE_POSE = np.array([0.0, -0.5, 0.8, 0.0, 0.6, 0.0])   # the hand is up and points forward
WAVE_JOINT, WAVE_ANGLE, WAVE_TIMES, WAVE_SECONDS = 3, 0.4, 2.5, 2.0


def ease(n):
    """n numbers from 0 to 1 that start and end gently (speed and acceleration are zero there)."""
    t = np.linspace(0, 1, n)
    return t ** 3 * (10 - 15 * t + 6 * t ** 2)


def corners(shape):
    """Corner points (y, z) of a shape that is 2 wide, in drawing order. y points to the left."""
    if shape == 'square':
        return np.array([(-1, 1), (1, 1), (1, -1), (-1, -1), (-1, 1)], float)
    count, step = (3, 1) if shape == 'triangle' else (5, 2)         # a star joins every second of five points
    angles = np.pi / 2 + 2 * np.pi * step / count * np.arange(count + 1)
    points = np.column_stack([np.cos(angles), np.sin(angles)])
    points /= np.abs(points[:, 0]).max()
    return points - [0, (points[:, 1].max() + points[:, 1].min()) / 2]


def outline(shape, half=SIZE):
    """List of (function from 0..1 to points (x, y, z), its length). half: half the width, of an eight half the height."""
    if shape in ('circle', 'eight'):
        def curve(s):
            angle = 2 * np.pi * np.asarray(s, float)
            y, z = (np.sin(angle), np.cos(angle)) if shape == 'circle' else (0.5 * np.sin(2 * angle), np.cos(angle))
            return CENTRE + half * np.column_stack([0 * angle, y, z])
        points = curve(np.linspace(0, 1, 200))
        return [(curve, np.linalg.norm(np.diff(points, axis=0), axis=1).sum())]
    at = [CENTRE + half * np.array([0, *p]) for p in corners(shape)]
    return [(lambda s, a=a, b=b: a + (b - a) * np.asarray(s)[:, None], np.linalg.norm(b - a))
            for a, b in zip(at[:-1], at[1:])]


def drawing(planner, shape, start, half=SIZE):
    """Joint angles (N, 6) every STEP seconds that draw the shape with the gripper pointing down."""
    points = []
    for line, length in outline(shape, half):
        seconds = 1.875 * length / (TOOL_SPEED * planner.speed)     # 1.875: top speed / mean speed of ease()
        points.append(line(ease(max(8, int(np.ceil(seconds / STEP)) + 1)))[1 if points else 0:])
    q = [planner.solve_ik(points[0][0], planner.down, start)]
    for point in np.concatenate(points)[1:]:
        angles = planner.kinematics.inverse(point, planner.down, q[-1])
        if angles is None or np.abs(angles - q[-1]).max() > 0.3:
            raise MotionError('That is out of my reach.')
        q.append(angles)
    return np.array(q)


def waving():
    """Joint angles (N, 6) every STEP seconds: the hand swings from side to side."""
    t = np.linspace(0, 1, int(WAVE_TIMES * WAVE_SECONDS / STEP) + 1)
    grow = np.minimum(1, 4 * np.minimum(t, 1 - t))      # small at the start and at the end
    q = np.tile(WAVE_POSE, (len(t), 1))
    q[:, WAVE_JOINT] += WAVE_ANGLE * np.sin(2 * np.pi * WAVE_TIMES * t) * grow ** 2 * (3 - 2 * grow)
    return q


def trajectory(q, step, max_velocity):
    """Joint angles at a fixed time step -> JointTrajectory, slower if a joint would be too fast."""
    fastest = (np.abs(np.diff(q, axis=0)).max(axis=0) / step / (0.9 * max_velocity)).max()
    step *= max(1.0, fastest)
    speeds = np.gradient(q, step, axis=0)
    speeds[[0, -1]] = 0
    return JointTrajectory(joint_names=ARM_JOINTS, points=[
        JointTrajectoryPoint(positions=a.tolist(), velocities=v.tolist(),
                             time_from_start=Duration(seconds=(i + 1) * step).to_msg())
        for i, (a, v) in enumerate(zip(q, speeds))])
