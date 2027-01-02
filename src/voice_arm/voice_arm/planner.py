"""Plans collision-free motions.

To a set of joint angles, these are tried one after the other until MoveIt finds a path that is free:
- PTP (Pilz): all joints start and stop together. Quick and repeatable, but knows nothing of obstacles.
- network: the neural network of path_net.py bends that path around the obstacles.
- detour: PI2 (pi2.py) repairs the network's path for a second, with the cost of cost.py, and RRTConnect (OMPL)
  searches at random. The quicker path of the two is taken.
LIN (Pilz) is for straight lines of the tool.
Every plan is checked for collisions by MoveIt before it is returned, whoever made it.
"""
import copy
import os

from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import Pose
from moveit.core.robot_trajectory import RobotTrajectory
from moveit.planning import MoveItPy, PlanRequestParameters
from moveit_msgs.msg import AttachedCollisionObject, CollisionObject, RobotTrajectory as RobotTrajectoryMsg
import numpy as np
from rclpy.duration import Duration
from scipy.spatial.transform import Rotation
from shape_msgs.msg import SolidPrimitive
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint
import yaml

from . import dmp, path_net, pi2
from .clearance import ArmShape
from .cost import Task
from .errors import MotionError
from .kinematics import ARM_JOINTS, ArmKinematics, load_urdf
from .objects import TABLE_TOP
from .path_check import dense_path

HOME = np.array([-0.491, -0.334, 0.840, 0.0, 2.635, -2.062])
NAMED_POSES = {'home': HOME, 'upright': np.zeros(6)}
FINGERTIP = 0.025          # the fingertips reach this far past the tcp
# What plan_joints tries, in this order: metres kept free around every box on the way, and the planners. The arm
# never follows a path to the millimetre, so it keeps a distance from everything. Less than that is only for a start
# or goal close to something. "detour" is the quicker one of the repaired path and RRTConnect.
ATTEMPTS = ((0.015, ('direct', 'network')), (0.010, ('network',)), (0.005, ('network',)), (0.015, ('detour',)),
            (0.005, ('direct', 'detour')), (0.0, ('direct', 'network', 'detour')))
FAST_ROOM = 0.010               # with this much room the arm moves twice as fast as the speed setting says
REPAIR_UPDATES = 20             # of PI2, about a second
FINGERS = ['left_finger', 'right_finger']
GRIPPER = [*FINGERS, 'gripper_base']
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
        self.speed, self.fast = 0.5, True
        self.boxes = {}             # name -> (position, quaternion, size)
        self.carrying = None        # name of the box in the hand
        self.net, self.net_file = None, None
        self.use_network(path_net.NET_FILE)
        self.shapes = {False: ArmShape(config['robot_description']),
                       True: ArmShape(config['robot_description'], carrying=True)}

    def use_network(self, file):
        """Load the path network. An empty name: plan without it."""
        if file != self.net_file:
            self.net = path_net.PathNet(file, self.kinematics) if file and os.path.exists(file) else None
            self.net_file = file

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

    def in_collision(self, q, opening=None):
        """opening: what if the fingers were open this far?"""
        state = self.state(q)
        if opening is not None:
            fingers = state.joint_positions
            state.joint_positions = {**fingers, **{name: opening for name in fingers if 'finger' in name}}
            state.update()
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
        """A motion to joint angles: straight there if the way is free, otherwise around the obstacles."""
        start = self.kinematics.just_inside(start)
        self.check_goal(goal)
        for margin, ways in ATTEMPTS:
            self._grow_boxes(margin)
            try:
                if margin and self.boxes and (self.in_collision(start) or self.in_collision(goal)):
                    continue
                speed = min(1.0, 2 * self.speed) if self.fast and margin >= FAST_ROOM else self.speed
                for way in ways:
                    plan = getattr(self, f'_{way}')(start, goal, speed)
                    if plan is not None:
                        return plan
                if margin == FAST_ROOM and self.net is not None and self.boxes:
                    path_net.remember_missed(start, goal, self._seen(), bool(self.carrying))
            finally:
                self._grow_boxes(0.0)
        raise MotionError('Something is in the way and I found no path around it.')

    def _checked(self, name, plan):
        """The plan with the name of its maker for the checks, or None if it would hit something."""
        if plan is None or not self._is_free(plan):
            return None
        plan.header.frame_id = name
        return plan

    def _direct(self, start, goal, speed):
        return self._checked('direct', self._plan('pilz', 'PTP', start, goal, speed))

    def _detour(self, start, goal, speed):
        plans = [self._repaired(start, goal, speed),
                 self._checked('RRTConnect', self._plan('ompl', 'RRTConnect', start, goal, speed))]
        return min((p for p in plans if p), key=seconds, default=None)

    def _network(self, start, goal, speed):
        if self.net is None or not self.boxes:
            return None
        path = self.net.plan(start, goal, self._seen(), bool(self.carrying))
        return self._checked('network', self.timed(path, speed))

    def _repaired(self, start, goal, speed):
        if self.net is None or not self.boxes:
            return None
        path = self.net.plan(start, goal, self._seen(), bool(self.carrying), pi2.SAMPLES)
        boxes = [(np.array(p), Rotation.from_quat(q).as_matrix(), size) for p, q, size in self.boxes.values()]
        task = Task(self.shapes[bool(self.carrying)], path, np.asarray(goal), boxes)
        weights, _ = pi2.practise(task, dmp.fit([path]), start, goal, updates=REPAIR_UPDATES)
        return self._checked('repaired', self.timed(dmp.rollout(weights, start, goal, path_net.POSES), speed))

    def _seen(self):
        """The boxes as the network knows them."""
        return [path_net.as_box(p, Rotation.from_quat(q).as_matrix(), size) for p, q, size in self.boxes.values()]

    def timed(self, path, speed):
        """Poses (n, 6) -> the quickest JointTrajectory along them that the joints allow, or None."""
        if (path < self.kinematics.lower).any() or (path > self.kinematics.upper).any():
            return None
        points = [JointTrajectoryPoint(positions=q.tolist(), time_from_start=Duration(seconds=0.1 * i).to_msg())
                  for i, q in enumerate(path)]
        message = RobotTrajectoryMsg(joint_trajectory=JointTrajectory(joint_names=ARM_JOINTS, points=points))
        trajectory = RobotTrajectory(self.model)
        trajectory.joint_model_group_name = 'arm'
        trajectory.set_robot_trajectory_msg(self.state(path[0]), message)
        # MoveIt may cut corners by the tolerance (rad). The result is checked for collisions, not the input.
        if not trajectory.apply_totg_time_parameterization(speed, speed, path_tolerance=0.002, resample_dt=0.02):
            return None
        return trajectory.get_robot_trajectory_msg().joint_trajectory

    def _is_free(self, plan):
        """Check again in small steps: the planners look only at poses that can lie far apart."""
        return self.first_collision(dense_path(np.array([p.positions for p in plan.points]))) is None

    def _grow_boxes(self, margin):
        for name, (position, quaternion, size) in list(self.boxes.items()):
            self._apply_box(name, position, quaternion, [s + 2 * margin for s in size])

    def plan_line(self, start, position, rotation=None):
        """A straight line of the tool to a new position, keeping its orientation by default."""
        start = self.kinematics.just_inside(start)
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

    def allow_touch(self, name, allowed, links=FINGERS):
        """Let the fingers touch one object, for gripping it. For pushing: the whole gripper."""
        with self.scene.read_write() as scene:
            for finger in links:
                scene.allowed_collision_matrix.set_entry(finger, name, allowed)

    def attach(self, name, q):
        """From now on the box moves with the gripper and is checked against everything else.

        q: where the arm is now. MoveIt's own copy can be older, and then the box would sit beside the hand."""
        self._attached(name, CollisionObject.ADD, q)
        self.boxes.pop(name, None)
        self.carrying = name

    def detach(self, name):
        """Afterwards the box must be put back with set_box (Table.update does that)."""
        self._attached(name, CollisionObject.REMOVE)
        self.carrying = None

    def _attached(self, name, operation, q=None):
        message = AttachedCollisionObject(link_name='gripper_base', touch_links=[*FINGERS, 'gripper_base'])
        message.object.id, message.object.operation = name, operation
        with self.scene.read_write() as scene:
            if q is not None:
                scene.current_state.set_joint_group_positions('arm', np.asarray(q, float))
                scene.current_state.update()
            scene.process_attached_collision_object(message)
            scene.current_state.update()


def seconds(plan):
    last = plan.points[-1].time_from_start
    return last.sec + last.nanosec * 1e-9


def down_rotation(planner, yaw):
    """Gripper pointing down, turned about the vertical so the fingers line up with an object."""
    return Rotation.from_euler('z', yaw).as_matrix() @ planner.down
