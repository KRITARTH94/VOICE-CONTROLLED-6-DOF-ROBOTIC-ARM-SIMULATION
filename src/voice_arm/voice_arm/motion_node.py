"""The one node that moves the arm. Everything else sends it ArmCommand requests.

command          target               values              what it does
go_to_pose       home / upright / previous                move to a named pose, or to where the last command began
move_by                               dx dy dz (m)        straight line by an offset
move_to                               x y z (m)           tool to a point, gripper pointing down
move_to_pose                          x y z and quaternion    tool to a full pose, straight if possible
move_joint       joint_1 ... joint_6  angle (rad)         turn one joint by an angle
go_to_joints                          six angles (rad)    move to joint angles
gripper          open / close
pick             red_cube ...
place            left / middle / right, or x y as values  put down the held object
stack            red_cube blue_cube                       put the first cube on the second
put_at           red_cube left_of blue_cube   distance (m)   put it next to something (next_to, left_of, right_of,
                                                          front_of, behind a cube, the wall or the obstacle)
swap             red_cube blue_cube                       exchange their places
push             obstacle / red_cube      x y and 5 numbers   push it there without gripping it, see push.py
tower / line_up                                           with all three cubes
point_at         red_cube / wall / obstacle               aim the hand at it
answer           where red_cube / holding / table         say it, nothing moves
draw             circle / square / triangle / star / eight, bigger or smaller, or width (m) as value
wave                                                      wave with the hand
wall             add left / add middle / add right / remove    a wall on the table
run_trajectory                        (trajectory field)  check a path, then follow it
check_trajectory                      (trajectory field)  only check it
set_speed        faster / slower, or 0.1 to 1.0 as value

`pace` slower or faster counts only for one request.
A request is refused with a reason if it can't be done safely; then nothing moves.
The service /arm/stop interrupts any motion at any time.
"""
import os
import threading

import numpy as np
import rclpy
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from scipy.spatial.transform import Rotation
from std_srvs.srv import Trigger
from voice_arm_interfaces.action import ArmCommand

from . import error_log, shapes
from .driver import Driver
from .errors import MotionError, Stopped
from .gazebo import add_wall, remove_model
from .kinematics import ARM_JOINTS
from .listener import Listener
from .objects import CUBES, TABLE_TOP, WALL_SIZE, WALLS
from .path_check import check_trajectory
from .path_net import NET_FILE
from .pick_place import PickPlace
from .planner import NAMED_POSES, Planner
from .table import Table
from .table_tasks import TableTasks


PACES = {'slower': 0.4, 'faster': 2.0}


class MotionNode(Node):
    def __init__(self):
        super().__init__('motion')
        group = ReentrantCallbackGroup()
        self.listener = Listener('motion_listener')
        self.driver = Driver(self, group, self.listener)
        self.planner = Planner()
        self.table = Table(self.listener, self.planner)
        self.listener.start()
        self.hand = PickPlace(self.driver, self.planner, self.table)
        self.tasks = TableTasks(self.hand)
        self.previous = None                                # joint angles before the last movement
        self.busy = threading.Lock()
        self.declare_parameter('path_network', NET_FILE)    # '' plans without the network
        self.declare_parameter('fast', True)                # full speed where there is room
        self.commands = {
            'go_to_pose': self.go_to_pose, 'move_by': self.move_by, 'move_to': self.move_to,
            'move_to_pose': self.move_to_pose,
            'move_joint': self.move_joint, 'go_to_joints': self.go_to_joints, 'gripper': self.gripper,
            'pick': lambda r: self.hand.pick(r.target),
            'place': lambda r: self.hand.place(r.target, list(r.values)),
            'stack': lambda r: self.hand.stack(r.target),
            'put_at': lambda r: self.tasks.put_at(r.target, r.values),
            'swap': lambda r: self.tasks.swap(r.target),
            'tower': lambda r: self.tasks.tower(), 'line_up': lambda r: self.tasks.line_up(),
            'push': lambda r: self.tasks.push(r.target, r.values),
            'point_at': lambda r: self.tasks.point_at(r.target), 'answer': lambda r: self.tasks.answer(r.target),
            'draw': self.draw, 'wave': self.wave, 'wall': self.wall,
            'run_trajectory': self.run_trajectory, 'check_trajectory': self.check_only,
            'set_speed': self.set_speed,
        }
        self.create_service(Trigger, '/arm/stop', self.on_stop, callback_group=group)
        self.server = ActionServer(
            self, ArmCommand, '/arm/command', self.on_command, callback_group=group,
            goal_callback=lambda _: GoalResponse.ACCEPT, cancel_callback=self.on_cancel)

    # --- requests ------------------------------------------------------------------------------

    def on_command(self, goal):
        result = ArmCommand.Result()
        # Never queue here: a motion that starts later than expected is a surprise.
        if not self.busy.acquire(blocking=False):
            result.message = 'I am still busy with the last command.'
            goal.abort()
            return result
        speed, began = self.planner.speed, None
        try:
            self.driver.stop_requested.clear()
            self.planner.use_network(self.get_parameter('path_network').value)
            self.planner.fast = self.get_parameter('fast').value
            if goal.request.pace:
                self.planner.speed = float(np.clip(speed * PACES.get(goal.request.pace, 1.0), 0.1, 1.0))
                self.planner.fast = self.planner.fast and goal.request.pace != 'slower'
            self.table.update()
            action, began = self.commands.get(goal.request.command), self.driver.q()
            if action is None:
                raise MotionError(f'I do not know the command {goal.request.command}.')
            result.message = action(goal.request)
            result.success = True
        except MotionError as error:
            result.message = str(error)
            error_log.write('motion', error_log.describe_request(goal.request), error)
        except Stopped:
            result.message = 'Halted.'
        except Exception as error:      # a bug must not leave the arm without an answer
            self.get_logger().error(f'{goal.request.command} failed: {error!r}')
            result.message = 'Something went wrong inside me. Please check the log.'
            error_log.write('motion', error_log.describe_request(goal.request), result.message, error)
        finally:
            if goal.request.command != 'set_speed':
                self.planner.speed = speed
            if began is not None and np.abs(self.driver.q() - began).max() > 0.01:
                self.previous = began
            self.busy.release()
        self.get_logger().info(f'{goal.request.command} {goal.request.target}: {result.message}')
        if result.success:
            goal.succeed()
        elif goal.is_cancel_requested:
            goal.canceled()
        else:
            goal.abort()
        return result

    def on_stop(self, _, response):
        self.driver.stop()
        response.success = True
        return response

    def on_cancel(self, _):
        self.driver.stop()
        return CancelResponse.ACCEPT

    # --- the simple commands -------------------------------------------------------------------

    def go_to_pose(self, request):
        if request.target == 'previous':
            if self.previous is None:
                raise MotionError('I have not moved yet.')
            self.driver.run(self.planner.plan_joints(self.driver.q(), self.previous))
            return 'I am back where I was.'
        if request.target not in NAMED_POSES:
            raise MotionError(f'I do not know the pose {request.target}.')
        self.driver.run(self.planner.plan_joints(self.driver.q(), NAMED_POSES[request.target]))
        return f'I am at {request.target}.'

    def move_by(self, request):
        offset = self.numbers(request, 3)
        start = self.driver.q()
        position = self.planner.kinematics.tcp(start)[0] + offset
        self.driver.run(self.planner.plan_line(start, position))
        return 'Moved.'

    def move_to(self, request):
        start = self.driver.q()
        goal = self.planner.solve_ik(self.numbers(request, 3), self.planner.down, start)
        self.driver.run(self.planner.plan_joints(start, goal))
        return 'I am there.'

    def move_to_pose(self, request):
        values = self.numbers(request, 7)
        start = self.driver.q()
        rotation = Rotation.from_quat(values[3:]).as_matrix()
        try:
            plan = self.planner.plan_line(start, values[:3], rotation)
        except MotionError:             # a big turn or something in between: any safe way will do
            plan = self.planner.plan_joints(start, self.planner.solve_ik(values[:3], rotation, start))
        self.driver.run(plan)
        return 'I am there.'

    def move_joint(self, request):
        if request.target not in ARM_JOINTS:
            raise MotionError(f'I do not have a joint called {request.target}.')
        goal = self.driver.q()
        goal[ARM_JOINTS.index(request.target)] += self.numbers(request, 1)[0]
        self.driver.run(self.planner.plan_joints(self.driver.q(), goal))
        return 'Turned.'

    def go_to_joints(self, request):
        self.driver.run(self.planner.plan_joints(self.driver.q(), self.numbers(request, 6)))
        return 'I am there.'

    def gripper(self, request):
        if request.target == 'open':
            return self.hand.open()
        if request.target == 'close':
            return self.hand.close()
        raise MotionError('The gripper can only open or close.')

    def set_speed(self, request):
        change = {'faster': 1.5, 'slower': 1 / 1.5}.get(request.target)
        wanted = self.planner.speed * change if change else self.numbers(request, 1)[0]
        self.planner.speed = float(np.clip(wanted, 0.1, 1.0))
        return f'Speed {round(100 * self.planner.speed)} percent.'

    # --- shapes and walls ----------------------------------------------------------------------

    def draw(self, request):
        shape, _, size = request.target.partition(' ')
        if shape not in shapes.SHAPES:
            raise MotionError('I can draw a circle, a square, a triangle, a star or an eight.')
        half = self.numbers(request, 1)[0] / 2 if len(request.values) else shapes.SIZE * shapes.FACTORS.get(size, 1.0)
        if not 0.02 <= half <= 0.20:
            raise MotionError('I can draw things from 4 to 40 centimetres.')
        self.follow(shapes.drawing(self.planner, shape, self.driver.q(), half))
        if shape == 'eight':
            return 'That was an eight.'
        return f'That was a {shape}.'

    def wave(self, _):
        if self.table.held:
            raise MotionError('I need my hand free to wave. Let me put the cube down first.')
        before = self.driver.q()
        self.follow(shapes.waving())
        self.driver.run(self.planner.plan_joints(self.driver.q(), before))
        return 'Hello!'

    def follow(self, q):
        """Check a path of joint angles, go to its start and follow it."""
        path = shapes.trajectory(q, shapes.STEP, self.planner.kinematics.max_velocity)
        check_trajectory(self.planner, path)
        self.driver.run(self.planner.plan_joints(self.driver.q(), q[0]))
        self.driver.run(path)

    def wall(self, request):
        action, _, place = request.target.partition(' ')
        if action == 'remove':
            there = [name for name in WALLS if name in self.table.poses]
            if not there:
                raise MotionError('There is no wall on the table.')
            for name in there:
                remove_model(name)
                self.table.wait_for(name, False)
            self.table.update()
            return 'The wall is gone.'
        name = f'wall_{place}'
        if action != 'add' or name not in WALLS:
            raise MotionError('I can add or remove a wall on the table.')
        if name in self.table.poses:
            raise MotionError('There is already a wall.')
        self.make_room(name)
        add_wall(name)
        self.table.wait_for(name, True)
        self.table.update()
        return 'The wall is there.'

    def make_room(self, name):
        """Refuse if a cube or the arm is where the wall would stand."""
        x, y = WALLS[name]
        for cube in CUBES:
            offset = np.abs(self.table.position(cube)[:2] - (x, y)) - np.array(WALL_SIZE[:2]) / 2
            if cube != self.table.held and (offset < 0.03).all():
                raise MotionError(f'The {cube.replace("_", " ")} is already there.')
        # A little bigger than the wall, so the arm doesn't stand right next to it either.
        size = [s + 0.03 for s in WALL_SIZE]
        self.planner.set_box(name, [x, y, TABLE_TOP + WALL_SIZE[2] / 2], [0, 0, 0, 1], size)
        try:
            if self.planner.in_collision(self.driver.q()):
                raise MotionError('My arm is in that place. Let me go home first.')
        finally:
            self.planner.remove_box(name)

    # --- learned paths -------------------------------------------------------------------------

    def run_trajectory(self, request):
        check_trajectory(self.planner, request.trajectory)
        first = np.array(request.trajectory.points[0].positions)
        if np.abs(first - self.driver.q()).max() > 0.005:      # go to the start of the path first
            self.driver.run(self.planner.plan_joints(self.driver.q(), first))
        self.driver.run(request.trajectory)
        return 'Done.'

    def check_only(self, request):
        check_trajectory(self.planner, request.trajectory)
        return 'The path is safe.'

    @staticmethod
    def numbers(request, count):
        values = np.array(request.values, float)
        if len(values) != count or not np.isfinite(values).all():
            raise MotionError(f'{request.command} needs {count} numbers.')
        return values


def announce(node):
    node.driver.wait_ready()
    if node.count_publishers('/joint_states') > 1:
        # For example the slider window of view.launch.py, which sends made-up joint angles.
        node.get_logger().error('Two programs publish /joint_states. Close the one that is not the simulation.')
    node.get_logger().info('Ready to move.')


def main():
    rclpy.init()
    node = MotionNode()
    executor = MultiThreadedExecutor(num_threads=6)
    executor.add_node(node)
    threading.Thread(target=announce, args=(node,), daemon=True).start()
    try:
        executor.spin()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    os._exit(0)         # MoveIt crashes while Python cleans it up, and there is nothing to save
