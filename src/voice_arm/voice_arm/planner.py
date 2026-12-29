"""Plans collision-free motions with MoveIt.

Three planners are used:
- Pilz PTP: all joints start and stop together. Quick and repeatable, but knows nothing of obstacles.
- Pilz LIN: the tool follows a straight line.
- OMPL RRTConnect: searches for a way around, used when the PTP motion would hit something.
Every plan is checked for collisions by MoveIt before it is returned.
"""
import copy
import os

from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import Pose
from moveit.planning import MoveItPy, PlanRequestParameters
from moveit_msgs.msg import AttachedCollisionObject, CollisionObject
import numpy as np
from scipy.spatial.transform import Rotation
from shape_msgs.msg import SolidPrimitive
import yaml

from .errors import MotionError
from .kinematics import ARM_JOINTS, ArmKinematics, load_urdf
from .objects import TABLE_TOP
from .path_check import dense_path

HOME = np.array([-0.491, -0.334, 0.840, 0.0, 2.635, -2.062])
NAMED_POSES = {'home': HOME, 'upright': np.zeros(6)}
FINGERTIP = 0.025          # the fingertips reach this far past the tcp
MARGINS = 0.015, 0.005, 0.0     # metres kept free around every box on the way, best first
FINGERS = ['left_finger', 'right_finger']
# Other starting guesses for the inverse kinematics, all in the same elbow position as home.
IK_SEEDS = [HOME, [0.025, 0.046, 1.196, 0, 1.899, -1.546], [-0.9, 0.2, 1.1, 0, 1.8, -2.4],
            [0.4, -0.3, 1.0, 0, 2.4, -1.2]]


def load_moveit_config():
    share = get_package_share_directory('voice_arm_moveit')
    with open(os.path.join(share, 'config', 'moveit.yaml')) as f:
        config = yaml.safe_load(f)
    with open(os.path.join(share, 'config', 'voice_arm.srdf')) as f:
        config['robot_description_semantic'] = f.read()
    config['robot_description'] = load_urdf()
    config['use_sim_time'] = True
    return config


class Planner:
    def __init__(self):
        config = load_moveit_config()
        self.kinematics = ArmKinematics(config['robot_description'])
        self.moveit = MoveItPy(node_name='moveit_planner', config_dict=config)
        self.arm = self.moveit.get_planning_component('arm')
        self.scene = self.moveit.get_planning_scene_monitor()
        self.model = self.moveit.get_robot_model()
        self.down = self.kinematics.tcp(HOME)[1]      # tool orientation: gripper straight down
        self.speed = 0.5
        self.boxes = {}             # name -> (position, quaternion, size)

    # --- joint targets -------------------------------------------------------------------------

    def solve_ik(self, position, rotation, start):
        """Joint angles for a tool pose, preferring the solution closest to `start`."""
        candidates = []
        for seed in [start, *IK_SEEDS]:
            q = self.kinematics.inverse(np.asarray(position, float), rotation, seed)
            if q is not None:
                candidates.append(q)
        if not candidates:
            raise MotionError('That is out of my reach.')
        return min(candidates, key=lambda q: np.abs(q - start).max())

    def check_goal(self, q):
        """Refuse a goal pose that breaks a joint limit or touches something, and say which."""
        for i, joint in enumerate(ARM_JOINTS):
            if not self.kinematics.lower[i] - 1e-6 <= q[i] <= self.kinematics.upper[i] + 1e-6:
                raise MotionError(f'That is past the limit of joint {i + 1}.')
        if self.in_collision(q):
            position, rotation = self.kinematics.tcp(q)
            if (position + FINGERTIP * rotation[:, 2])[2] < TABLE_TOP + 0.001:
                raise MotionError('That is too low, I would hit the table.')
            raise MotionError('I would hit something there.')

    def state(self, q):
        """The current robot state (fingers and held object included) with other arm angles."""
        with self.scene.read_only() as scene:
            state = copy.deepcopy(scene.current_state)
        state.set_joint_group_positions('arm', np.asarray(q, float))
        state.update()
        return state

    def in_collision(self, q):
        state = self.state(q)
        with self.scene.read_only() as scene:
            return scene.is_state_colliding(state, 'arm', False)

    def first_collision(self, path):
        """Index of the first pose of a joint path (N, 6) that collides, or None."""
        state = self.state(path[0])
        with self.scene.read_only() as scene:
            for i, q in enumerate(path):
                state.set_joint_group_positions('arm', np.asarray(q, float))
                state.update()
                if scene.is_state_colliding(state, 'arm', False):
                    return i
        return None

    # --- plans ---------------------------------------------------------------------------------

    def plan_joints(self, start, goal):
        """A motion to joint angles: PTP if the way is free, otherwise around the obstacles."""
        self.check_goal(goal)
        # The arm never follows a path to the millimetre, so it keeps a distance from everything. If it
        # already stands closer to something than that, or has to go there, a smaller one must do.
        for margin in MARGINS:
            self._grow_boxes(margin)
            try:
                for pipeline, name in ('pilz', 'PTP'), ('ompl', 'RRTConnect'):
                    plan = self._plan(pipeline, name, start, goal)
                    if plan is not None and self._is_free(plan):
                        return plan
            finally:
                self._grow_boxes(0.0)
        raise MotionError('Something is in the way and I found no path around it.')

    def _is_free(self, plan):
        """Check again in small steps: the planners look only at poses that can lie far apart."""
        return self.first_collision(dense_path(np.array([p.positions for p in plan.points]))) is None

    def _grow_boxes(self, margin):
        for name, (position, quaternion, size) in list(self.boxes.items()):
            self._apply_box(name, position, quaternion, [s + 2 * margin for s in size])

    def plan_line(self, start, position, rotation=None):
        """A straight line of the tool to a new position, keeping its orientation by default."""
        if rotation is None:
            rotation = self.kinematics.tcp(start)[1]
        goal = self.solve_ik(position, rotation, start)
        if np.abs(goal - start).max() > 1.5:       # the arm would have to flip on the way
            raise MotionError('I cannot go there in a straight line.')
        self.check_goal(goal)
        # A quick straight line can ask too much of one joint, so try again more slowly.
        for slower in (1.0, 0.5, 0.25):
            plan = self._plan('pilz', 'LIN', start, goal, self.speed * slower)
            if plan is not None and self._is_free(plan):
                return plan
        raise MotionError('I cannot go there in a straight line.')

    def _plan(self, pipeline, planner, start, goal, speed=None):
        params = PlanRequestParameters(self.moveit, '')
        params.planning_pipeline, params.planner_id = pipeline, planner
        params.planning_attempts, params.planning_time = 1, 3.0
        params.max_velocity_scaling_factor = params.max_acceleration_scaling_factor = speed or self.speed
        self.arm.set_start_state(robot_state=self.state(start))
        self.arm.set_goal_state(robot_state=self.state(goal))
        result = self.arm.plan(params)
        return result.trajectory.get_robot_trajectory_msg().joint_trajectory if result else None

    # --- what MoveIt knows about the surroundings ----------------------------------------------

    def set_box(self, name, position, quaternion, size):
        """Add or move a box. It is 2 mm smaller on each side, so that resting on the table or
        being held doesn't count as a collision."""
        self._apply_box(name, position, quaternion, size)
        self.boxes[name] = (position, quaternion, size)

    def _apply_box(self, name, position, quaternion, size):
        box = CollisionObject(id=name, operation=CollisionObject.ADD)
        box.header.frame_id = 'world'
        box.primitives = [SolidPrimitive(type=SolidPrimitive.BOX, dimensions=[s - 0.004 for s in size])]
        pose = Pose()
        pose.position.x, pose.position.y, pose.position.z = (float(v) for v in position)
        (pose.orientation.x, pose.orientation.y,
         pose.orientation.z, pose.orientation.w) = (float(v) for v in quaternion)
        box.primitive_poses = [pose]
        with self.scene.read_write() as scene:
            scene.apply_collision_object(box)
            scene.current_state.update()

    def remove_box(self, name):
        if name in self.boxes:
            with self.scene.read_write() as scene:
                scene.apply_collision_object(CollisionObject(id=name, operation=CollisionObject.REMOVE))
            del self.boxes[name]

    def allow_touch(self, name, allowed):
        """Let the fingers touch one object, for gripping it."""
        with self.scene.read_write() as scene:
            for finger in FINGERS:
                scene.allowed_collision_matrix.set_entry(finger, name, allowed)

    def attach(self, name):
        """From now on the box moves with the gripper and is checked against everything else."""
        self._attached(name, CollisionObject.ADD)
        self.boxes.pop(name, None)

    def detach(self, name):
        """Afterwards the box must be put back with set_box (Table.update does that)."""
        self._attached(name, CollisionObject.REMOVE)

    def _attached(self, name, operation):
        message = AttachedCollisionObject(link_name='gripper_base', touch_links=[*FINGERS, 'gripper_base'])
        message.object.id, message.object.operation = name, operation
        with self.scene.read_write() as scene:
            scene.process_attached_collision_object(message)
            scene.current_state.update()


def down_rotation(planner, yaw):
    """Gripper pointing down, turned about the vertical so the fingers line up with an object."""
    return Rotation.from_euler('z', yaw).as_matrix() @ planner.down
