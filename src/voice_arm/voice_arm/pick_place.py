"""Gripper, picking up and putting down."""
import numpy as np

from .errors import MotionError
from .objects import CLOSED, CUBE_REST_Z, CUBE_SIZE, CUBES, GRIP, OPEN
from .planner import down_rotation

GRASP_Z = 0.070                     # height of the tcp when gripping a cube on the table
HOVER_Z = 0.170
STACK_ERROR = 0.015                 # further off than this, a stacked cube counts as fallen
LOST = 0.03                         # further than this from the hand, the cube isn't held any more
PLACES = {'left': (0.35, 0.28), 'middle': (0.35, 0.10), 'right': (0.35, -0.28)}


class PickPlace:
    def __init__(self, driver, planner, table):
        self.driver, self.planner, self.table = driver, planner, table

    def open(self):
        self.driver.move_gripper(OPEN)
        self._let_go()
        return 'The gripper is open.'

    def close(self):
        self.driver.move_gripper(CLOSED if self.table.held is None else GRIP)
        return 'The gripper is closed.'

    def pick(self, name):
        label = name.replace('_', ' ')
        if name not in CUBES:
            raise MotionError(f'I cannot pick up the {label or "object"}.')
        if self.table.held:
            raise MotionError(f'I am already holding the {self.table.held.replace("_", " ")}.')
        x, y, z = self.table.position(name)
        level = max(0, round((z - CUBE_REST_Z) / CUBE_SIZE)) * CUBE_SIZE     # it can stand on another cube
        if abs(z - CUBE_REST_Z - level) > 0.01:
            raise MotionError(f'The {label} is not lying on the table.')
        other = self.table.on_top_of(name)
        if other:
            raise MotionError(f'The {other.replace("_", " ")} is on top of the {label}.')
        # Plan the way there before moving anything, so an impossible request changes nothing.
        rotation, approach = self._way_to(x, y, level, self.table.yaw(name), OPEN, name)
        self.driver.move_gripper(OPEN)
        self.driver.run(approach)
        self.planner.allow_touch(name, True)
        try:
            self._line_to([x, y, GRASP_Z + level], rotation)
            self.driver.move_gripper(GRIP)
            self.planner.attach(name, self.driver.q())
            self.table.held = name
            self._line_to([x, y, HOVER_Z + level], rotation)
        finally:
            self.planner.allow_touch(name, False)
        self.driver.pause(0.1)
        if self.table.position(name)[2] < CUBE_REST_Z + level + 0.05:
            self._let_go()
            raise MotionError(f'The {label} slipped out of my hand.')
        return f'I have the {label}.'

    def check_hand(self):
        """Notice it if the held cube is not between the fingers any more."""
        held = self.table.held
        if held:
            hand = self.planner.kinematics.tcp(self.driver.q())[0]
            if np.linalg.norm(self.table.position(held) - hand) > LOST:
                self._let_go()
                raise MotionError(f'I lost the {held.replace("_", " ")} on the way.')

    def place(self, place, values):
        self.check_hand()
        held = self.table.held
        if held is None:
            raise MotionError('I am not holding anything.')
        if len(values) == 2:
            x, y = values
        elif place in PLACES:
            x, y = PLACES[place]
        elif not place:                 # just "put it down": straight below the hand
            x, y = self.planner.kinematics.tcp(self.driver.q())[0][:2]
        else:
            raise MotionError(f'I do not know the place {place}.')
        other = self.table.blocked_by(x, y)
        if other:
            raise MotionError(f'The {other.replace("_", " ")} is already there.')
        self.put_on_table(x, y)
        return 'It is on the table.'

    def put_on_table(self, x, y):
        """Put the held cube on a spot that is known to be free."""
        self.check_hand()
        rotation, _ = self._way_to(x, y, 0.0, 0.0, OPEN)
        self._put_down(x, y, rotation, 0.0)

    def _way_to(self, x, y, level, yaw, opening, name=None):
        """(hand rotation, plan to the place above). If something stands beside the cube, turn the hand by 90 degrees."""
        reason = None
        for turn in (yaw, yaw + np.pi / 2, yaw - np.pi / 2):
            rotation = down_rotation(self.planner, turn)
            try:
                approach = self._above(x, y, rotation, level)
                above = np.array(approach.points[-1].positions)
                if self._fits([x, y, GRASP_Z + level + 0.001], rotation, above, opening, name):
                    return rotation, approach
                reason = reason or MotionError('I would hit something there.')
            except MotionError as error:
                reason = reason or error
        raise reason

    def _fits(self, position, rotation, start, opening, name):
        """True if the open hand has room around the cube."""
        if name:
            self.planner.allow_touch(name, True)
        try:
            return not self.planner.in_collision(self.planner.solve_ik(position, rotation, start), opening)
        finally:
            if name:
                self.planner.allow_touch(name, False)

    def stack(self, target):
        """'red_cube blue_cube' puts the red one on the blue one. 'blue_cube': the held one goes there."""
        *first, base = target.split()
        self.check_hand()
        held = self.table.held
        top = first[0] if first else held
        if top is None:
            raise MotionError('I am not holding anything.')
        if base not in CUBES or top not in CUBES or top == base:
            raise MotionError('I can stack the red, green and blue cube.')
        label = base.replace('_', ' ')
        other = self.table.on_top_of(base)
        if other == top:
            return f'The {top.replace("_", " ")} is on the {label}.'
        if other:
            raise MotionError(f'The {other.replace("_", " ")} is on top of the {label}.')
        if held != top:
            self.pick(top)
        x, y, z = self.table.position(base)
        rotation = down_rotation(self.planner, self.table.yaw(base))
        self._put_down(x, y, rotation, z - CUBE_REST_Z + CUBE_SIZE)
        self.driver.pause(0.3)
        offset = self.table.position(top) - self.table.position(base) - [0, 0, CUBE_SIZE]
        if np.linalg.norm(offset) > STACK_ERROR:
            raise MotionError(f'The {top.replace("_", " ")} fell off.')
        return f'The {top.replace("_", " ")} is on the {label}.'

    def _put_down(self, x, y, rotation, level):
        held = self.table.held
        self.driver.run(self._above(x, y, rotation, level))
        self._line_to([x, y, GRASP_Z + level + 0.001], rotation)
        self.driver.move_gripper(OPEN)
        self._let_go()
        self.planner.allow_touch(held, True)
        try:
            self._line_to([x, y, HOVER_Z + level], rotation)
        finally:
            self.planner.allow_touch(held, False)

    def _above(self, x, y, rotation, level=0.0):
        start = self.driver.q()
        return self.planner.plan_joints(start, self.planner.solve_ik([x, y, HOVER_Z + level], rotation, start))

    def _line_to(self, position, rotation):
        self.driver.run(self.planner.plan_line(self.driver.q(), np.array(position), rotation))

    def _let_go(self):
        if self.table.held:
            self.planner.detach(self.table.held)
            self.table.held = None
            self.table.update()
