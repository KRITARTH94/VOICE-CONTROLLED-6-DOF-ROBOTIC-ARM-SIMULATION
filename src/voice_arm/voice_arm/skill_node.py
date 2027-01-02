"""The learning part: teaching, repeating, adapting and practising movements.

command    target                 what it does
learn      wave                   start recording; then move the arm by voice or with the RViz marker
save                              end the lesson and store the skill
forget                            end the lesson and throw the recording away
do         wave                   repeat the skill
do         wave blue_cube         same shape, but end above the cube
do         wave   + values x y z  same shape, but end with the tool at this point
push       obstacle left  + metres   push it, and learn from it (left, right, forward, back, aside)
refine     wave bigger            change the movement and show it: bigger, smaller, higher, lower, faster, slower
keep / drop                       keep the changed movement, or the old one
practise   push                   push the box a few times, to get better at it
practise   wave                   improve the skill by trial and error, around objects in the way

This node never moves the arm itself. It hands paths to the motion node, which checks them with
MoveIt before it runs them.
"""
from dataclasses import replace
import threading
import time

import numpy as np
import rclpy
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from scipy.spatial.transform import Rotation
from sensor_msgs.msg import JointState
from std_msgs.msg import String
from std_srvs.srv import Trigger
from voice_arm_interfaces.action import ArmCommand

from . import error_log, names, push
from .arm_client import ArmClient
from .clearance import ArmShape
from .commands import SKILL_NAMES
from .cost import Task
from .errors import MotionError, Stopped
from .kinematics import ARM_JOINTS
from .listener import Listener
from .pi2 import practise, SAMPLES
from .playback import make_trajectory, safe_duration
from .recording import Recorder, trim
from .refine import refined
from .skill_store import Skill, SkillStore, Version
from .table import SIZES, Table

ABOVE_CUBE = 0.10           # metres from the cube's centre to the tool at the end of "do ... at the cube"
PUSH_DISTANCE, PUSHES = 0.10, 6     # metres if you don't say how far; pushes in one practice
CLEAR = 0.008               # metres of room that a movement needs to everything on the table
ATTEMPTS = 3                # practice runs with other random numbers if MoveIt rejects the result


class SkillNode(Node):
    def __init__(self):
        super().__init__('skills')
        group = ReentrantCallbackGroup()
        listener = Listener('skills_listener')
        self.arm = ArmClient(self)
        self.store = SkillStore()
        self.shape = ArmShape()
        self.table = Table(listener)
        self.recorder, self.lesson = Recorder(), None
        self.proposal = None                                # (name, version) that waits for "keep it"
        self.says = self.create_publisher(String, '/arm/says', 10)
        self.q = None
        self.busy, self.stop_requested = threading.Lock(), threading.Event()
        self.pushing, self.pushing_ready = {}, threading.Event()
        threading.Thread(target=self._load_pushing, daemon=True).start()
        self.commands = {'push': self.push, 'refine': self.refine, 'keep': self.keep, 'drop': self.drop, 'learn': self.learn, 'save': self.save, 'forget': self.forget,
                         'do': self.do, 'practise': self.practise}
        listener.create_subscription(JointState, '/joint_states', self.on_joints, 50)
        listener.start()
        self.create_service(Trigger, '/skills/stop', self.on_stop, callback_group=group)
        self.server = ActionServer(
            self, ArmCommand, '/skills/command', self.on_command, callback_group=group,
            goal_callback=lambda _: GoalResponse.ACCEPT, cancel_callback=self.on_cancel)
        self.get_logger().info('Ready to learn.')

    # --- requests ------------------------------------------------------------------------------

    def on_joints(self, msg):
        angles = dict(zip(msg.name, msg.position))
        if all(j in angles for j in ARM_JOINTS):
            self.q = np.array([angles[j] for j in ARM_JOINTS])
            self.recorder.add(msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9, self.q)

    def on_command(self, goal):
        result = ArmCommand.Result()
        if not self.busy.acquire(blocking=False):
            result.message = 'I am still busy with the last command.'
            goal.abort()
            return result
        try:
            self.stop_requested.clear()
            action = self.commands.get(goal.request.command)
            if action is None:
                raise MotionError(f'I do not know the command {goal.request.command}.')
            result.message = action(goal.request).replace('_', ' ')
            result.success = True
        except MotionError as error:
            result.message = str(error)
            error_log.write('skills', error_log.describe_request(goal.request), error)
        except Stopped:
            result.message = 'Halted.'
        except Exception as error:      # a bug must not leave the caller without an answer
            self.get_logger().error(f'{goal.request.command} failed: {error!r}')
            result.message = 'Something went wrong inside me. Please check the log.'
            error_log.write('skills', error_log.describe_request(goal.request), result.message, error)
        finally:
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
        self._interrupt()
        response.success = True
        return response

    def on_cancel(self, _):
        self._interrupt()
        return CancelResponse.ACCEPT

    def _interrupt(self):
        self.stop_requested.set()
        # Repeat until the command has ended: a path could be on its way to the motion node just now.
        while self.busy.locked() and self.stop_requested.is_set():
            self.arm.stop()
            time.sleep(0.05)

    # --- teaching ------------------------------------------------------------------------------

    def learn(self, request):
        if self.lesson:
            raise MotionError(f'We are still in the lesson for {self.lesson}. Say save it, or forget it.')
        if request.target not in SKILL_NAMES and not names.ALLOWED.fullmatch(request.target):
            raise MotionError(f'{request.target or "That"} is no name for a movement.')
        self.lesson = request.target
        self.recorder.start()
        return f'Show me {self.lesson}. Say save it when you are done.'

    def save(self, _):
        if not self.lesson:
            raise MotionError('There is no lesson to save.')
        self._wait_until_still()
        name, self.lesson = self.lesson, None
        path = trim(self.recorder.stop())
        if path is None:
            raise MotionError(f'I was not moved, so I did not learn {name}.')
        skill = self.store.load(name) or Skill(name)
        skill.add_demonstration(path)
        self.store.save(skill)
        self.get_logger().info(f'{name}: {len(path)} samples, copy error {skill.copy_error():.5f} rad')
        count = len(skill.demonstrations)
        return f'I learned {name}.' if count == 1 else f'I learned {name} from {count} demonstrations.'

    def _wait_until_still(self):
        """The last command counts as done when the arm is close to its goal. Without this short wait
        the recording ended up to 2 mm early."""
        for _ in range(15):
            before = self.q
            time.sleep(0.2)
            if np.abs(self.q - before).max() < 1e-5:
                break

    def forget(self, _):
        if not self.lesson:
            raise MotionError('There is no lesson to forget.')
        name, self.lesson = self.lesson, None
        self.recorder.stop()
        return f'I forgot this lesson for {name}.'

    # --- repeating and adapting ----------------------------------------------------------------

    def do(self, request):
        name, _, thing = request.target.partition(' ')
        skill, goal = self._skill(name), None
        version = skill.for_scene(self._scene()) or skill.current
        if thing:
            goal = self._goal_at(version, self.table.position(thing) + [0, 0, ABOVE_CUBE])
        elif len(request.values):
            if len(request.values) != 3 or not np.isfinite(request.values).all():
                raise MotionError('A new end point needs three numbers.')
            goal = self._goal_at(version, np.array(request.values))
        if self._is_clear(version, goal):
            self._run(version, goal, request.pace)
            return f'That was {name}.'
        self.says.publish(String(data='Something is in the way. I practise a way around it.'))
        found = self._practised(skill, version, goal)
        if found is None:
            raise MotionError('Something is in the way, and I found no way around it.')
        self._run(found, None, request.pace)
        skill.versions.append(found)
        self.store.save(skill)
        return f'That was {name}, around what is in the way.'

    def _run(self, version, goal=None, pace=''):
        if pace:
            duration = safe_duration(version.path(200, goal), version.duration) * {'slower': 2.0, 'faster': 0.6}[pace]
            version = replace(version, duration=duration)
        self._arm('run_trajectory', make_trajectory(version, goal))

    def _room(self, path):
        """Smallest distance (m) between the arm and the things on the table along a path."""
        boxes = self._boxes()
        return float(self.shape.distances(self.shape.kinematics.frames(path)[0], boxes)[0].min()) if boxes else np.inf

    def _is_clear(self, version, goal=None):
        """Is there enough room, and does the motion node agree?"""
        if self._room(version.path(SAMPLES, goal)) < CLEAR:
            return False
        try:
            self._arm('check_trajectory', make_trajectory(version, goal))
            return True
        except MotionError as error:
            if 'hit something' in str(error):
                return False
            raise

    def _scene(self):
        """What stands on the table now, for recognising it later."""
        out = []
        tool = self.shape.kinematics.tcp(self.q)[0]
        for name, (position, turn) in dict(self.table.poses).items():
            if name in SIZES and np.linalg.norm(position - tool) > 0.03:
                out.append([name, *(round(float(v), 4) for v in (*position[:2], Rotation.from_quat(turn).as_euler('zyx')[0]))])
        return out

    def _practised(self, skill, version, goal=None):
        """A version of this movement that goes around what stands on the table now, or None."""
        goal = np.array(version.goal if goal is None else goal)
        task = Task(self.shape, version.path(SAMPLES, goal), goal, self._boxes())
        for attempt in range(ATTEMPTS):
            weights, costs = practise(task, np.array(version.weights), version.start, goal,
                                      seed=1000 + 100 * len(skill.versions) + attempt, stopped=self.stop_requested.is_set)
            self._check_stop()
            new = Version('practised', weights.tolist(), version.start, goal.tolist(), version.duration, costs=costs, scene=self._scene())
            if self._is_clear(new):
                return new
        return None

    # --- changing it with words ----------------------------------------------------------------

    def refine(self, request):
        name, _, word = request.target.partition(' ')
        skill = self._skill(name)
        old = self.proposal[1] if self.proposal and self.proposal[0] == name else skill.current
        new = refined(old, word, self.shape.kinematics)
        if not self._is_clear(new):
            raise MotionError('Like that I would hit something.')
        self._run(new)
        self.proposal = name, new
        return 'Shall I keep it like that?'

    def keep(self, _):
        if self.proposal is None:
            raise MotionError('There is nothing to keep.')
        (name, version), self.proposal = self.proposal, None
        skill = self._skill(name)
        skill.versions.append(version)
        self.store.save(skill)
        return f'I will do {name} like that from now on.'

    def drop(self, _):
        self.proposal = None
        return 'Okay, I keep the old way.'

    def _goal_at(self, version, position):
        """Joint angles that end at another point, with the gripper turned as it was taught."""
        arm = self.shape.kinematics
        goal = arm.inverse(position, arm.tcp(version.goal)[1], version.goal)
        if goal is None:
            raise MotionError('That is out of my reach.')
        return goal

    # --- practising ----------------------------------------------------------------------------

    # --- pushing -------------------------------------------------------------------------------

    def _load_pushing(self):
        self.pushing = push.load_models()
        self.pushing_ready.set()

    def push(self, request):
        thing, _, way = request.target.partition(' ')
        if way not in ('left', 'right', 'forward', 'back', 'aside'):
            raise MotionError('Push it where? Left, right, forward or back?')
        if way == 'forward' and thing == 'obstacle':         # the hand doesn't fit between the box and the arm
            raise MotionError('I can push the box left, right or back, but not forward.')
        start = self.table.position(thing)[:2]
        goal = push.goal_of(start, way, float(request.values[0]) if len(request.values) else PUSH_DISTANCE)
        result = self._one_push(thing, goal)
        if result[3]:
            raise MotionError('It fell over.')
        return f'I pushed it. It is {1000 * np.hypot(*result[:2]):.0f} millimetres from where you wanted it.'

    def _one_push(self, thing, goal, explore=False):
        """Push and learn from it. Returns what came out, see push.outcome."""
        start = self.table.position(thing)[:2]
        self.pushing_ready.wait(30)
        kind = push.kind_of(thing, goal - start)
        model = self.pushing.setdefault(kind, push.PushModel(kind))
        reason = None
        for numbers in model.choose(start, goal, explore):
            self._check_stop()
            try:
                self._arm('push', target=thing, values=[*goal, *numbers])
                break
            except MotionError as error:
                reason = error                      # this posture doesn't work, the next one may
        else:
            raise reason
        time.sleep(0.5)
        position, turn = self.table.poses[thing]
        result = push.outcome(start, goal, position, Rotation.from_quat(turn).as_matrix())
        push.remember(kind, start, goal, numbers, result)
        model.add(start, goal, numbers, result)
        model.fit()
        return result

    def practise_pushing(self):
        """Push the box to and fro."""
        errors = []
        for number in range(PUSHES):
            x, y = self.table.position('obstacle')[:2]
            way = 'right' if y > 0 else 'left'
            result = self._one_push('obstacle', push.goal_of((x, y), way, 0.06 + 0.02 * (number % 4)), explore=True)
            if result[3]:
                raise MotionError('It fell over.')
            errors.append(1000 * np.hypot(*result[:2]))
        return f'I practised {len(errors)} pushes. The last one was {errors[-1]:.0f} millimetres off.'

    def practise(self, request):
        if request.target == 'push' and not self.store.load('push'):
            return self.practise_pushing()
        skill = self._skill(request.target)
        old = skill.current
        task = Task(self.shape, skill.taught.path(SAMPLES), np.array(old.goal), self._boxes())
        refusal = 'I found nothing better, so I keep the old way.'
        for attempt in range(ATTEMPTS):
            weights, costs = practise(task, np.array(old.weights), old.start, old.goal,
                                      seed=100 * len(skill.versions) + attempt,
                                      stopped=self.stop_requested.is_set)
            self._check_stop()
            if min(costs) >= costs[0]:
                continue
            new = Version('practised', weights.tolist(), old.start, old.goal, old.duration, costs=costs)
            try:
                self._arm('check_trajectory', make_trajectory(new))
            except MotionError as error:
                refusal = f'My new way is not safe, so I keep the old one. {error}'
                continue
            skill.versions.append(new)
            self.store.save(skill)
            return f'I got better at {skill.name}. The cost fell by {100 * (1 - min(costs) / costs[0]):.0f} percent.'
        raise MotionError(refusal)

    def _boxes(self):
        """Objects on the table as (centre, rotation, size), without the one in the hand."""
        tool = self.shape.kinematics.tcp(self.q)[0]
        with self.table.lock:
            poses = dict(self.table.poses)
        return [(position, Rotation.from_quat(turn).as_matrix(), SIZES[name])
                for name, (position, turn) in poses.items()
                if name in SIZES and np.linalg.norm(position - tool) > 0.03]

    # --- helpers -------------------------------------------------------------------------------

    def _skill(self, name):
        if self.lesson:
            raise MotionError(f'Please finish the lesson for {self.lesson} first.')
        skill = self.store.load(name) if name in SKILL_NAMES or names.ALLOWED.fullmatch(name) else None
        if skill is None:
            raise MotionError(f'I have not learned {name or "that"} yet.')
        return skill

    def _check_stop(self):
        if self.stop_requested.is_set():
            raise Stopped()

    def _arm(self, command, trajectory=None, target='', values=()):
        self._check_stop()
        if not self.arm.wait_ready(10):
            raise MotionError('I cannot reach my arm.')
        ok, message = self.arm.send(command, target, values, trajectory)
        self._check_stop()
        if not ok:
            raise MotionError(message)


def main():
    rclpy.init()
    executor = MultiThreadedExecutor(num_threads=5)
    executor.add_node(SkillNode())
    try:
        executor.spin()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
