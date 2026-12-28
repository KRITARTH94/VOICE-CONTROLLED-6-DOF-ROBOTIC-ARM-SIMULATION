"""Gripper, picking up and putting down."""
import numpy as np

from .errors import MotionError
from .objects import CUBE_REST_Z, CUBE_SIZE, CUBES
from .planner import down_rotation

# In Gazebo a finger pushed exactly onto its end stop (0 or 0.04 m) stays stuck, so stay inside.
OPEN, CLOSED = 0.038, 0.001
GRIP = CUBE_SIZE / 2 - 0.002        # 2 mm less than half the cube; closing fully made it creep
GRASP_Z = 0.070                     # height of the tcp when gripping a cube on the table
HOVER_Z = 0.170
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
        if abs(z - CUBE_REST_Z) > 0.01:
            raise MotionError(f'The {label} is not lying on the table.')
        rotation = down_rotation(self.planner, self.table.yaw(name))
        # Plan the way there before moving anything, so an impossible request changes nothing.
        approach = self._above(x, y, rotation)
        self.driver.move_gripper(OPEN)
        self.driver.run(approach)
        self.planner.allow_touch(name, True)
        try:
            self._line_to([x, y, GRASP_Z], rotation)
            self.driver.move_gripper(GRIP)
            self.planner.attach(name)
            self.table.held = name
            self._line_to([x, y, HOVER_Z], rotation)
        finally:
            self.planner.allow_touch(name, False)
        self.driver.pause(0.1)
        if self.table.position(name)[2] < CUBE_REST_Z + 0.05:
            self._let_go()
            raise MotionError(f'The {label} slipped out of my hand.')
        return f'I have the {label}.'

    def place(self, place, values):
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
        self.driver.run(self._above(x, y, self.planner.down))
        self._line_to([x, y, GRASP_Z + 0.001], self.planner.down)
        self.driver.move_gripper(OPEN)
        self._let_go()
        self.planner.allow_touch(held, True)
        try:
            self._line_to([x, y, HOVER_Z], self.planner.down)
        finally:
            self.planner.allow_touch(held, False)
        return 'It is on the table.'

    def _above(self, x, y, rotation):
        start = self.driver.q()
        return self.planner.plan_joints(start, self.planner.solve_ik([x, y, HOVER_Z], rotation, start))

    def _line_to(self, position, rotation):
        self.driver.run(self.planner.plan_line(self.driver.q(), np.array(position), rotation))

    def _let_go(self):
        if self.table.held:
            self.planner.detach(self.table.held)
            self.table.held = None
            self.table.update()
