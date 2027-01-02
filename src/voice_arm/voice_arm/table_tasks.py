"""Work with several things on the table: next to, swap, tower, line, point at, and where everything is."""
import numpy as np
from scipy.spatial.transform import Rotation

from . import push, shapes
from .errors import MotionError
from .objects import CUBE_REST_Z, CUBE_SIZE, CUBES, OBSTACLE, WALLS
from .path_check import check_limits, dense_path
from .pick_place import PLACES
from .planner import GRIPPER
from .table import SIZES

# The sides of a thing, in the arm's own view: x points away from the arm, y to its left.
SIDES = {'left_of': (0, 1), 'right_of': (0, -1), 'front_of': (-1, 0), 'behind': (1, 0)}
NEXT_GAP = 0.05                     # free space between two things that stand next to each other
TALL_GAPS = 0.05, 0.08, 0.11, 0.14  # beside a wall or the box the whole hand needs room
ROOM = 0.03                         # free space that a cube needs around it
NEAR, FAR, ASIDE = 0.25, 0.55, 0.36   # where the gripper can put things down, pointing straight down
GOOD = 0.010                        # a cube that is this close to its goal is there
POINT_DISTANCE = 0.14
LINE_X, LINE_GAPS = (0.45, 0.40, 0.35, 0.50), (0.14, 0.12, 0.10)


def label(name):
    return 'box' if name == OBSTACLE else 'wall' if name in WALLS else name.replace('_', ' ')


class TableTasks:
    def __init__(self, hand):
        self.hand, self.driver, self.planner, self.table = hand, hand.driver, hand.planner, hand.table

    # --- next to something ---------------------------------------------------------------------

    def find(self, thing):
        """'wall' -> the wall that stands there. Everything else has its own name."""
        if thing == 'wall':
            there = [w for w in WALLS if w in self.table.poses]
            if not there:
                raise MotionError('There is no wall on the table.')
            return there[0]
        if thing == OBSTACLE and OBSTACLE not in self.table.poses:
            raise MotionError('There is no box on the table.')
        return thing

    def spots(self, where, thing, distance):
        """Places (x, y) next to a thing, best first. distance: between the middles of two cubes, else from its side."""
        centre, size = self.table.position(thing)[:2], np.array(SIZES[thing][:2])
        angle = self.table.yaw(thing) if thing in CUBES else Rotation.from_quat(self.table.poses[thing][1]).as_euler('zyx')[0]
        half = np.abs(np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]]) * size / 2).sum(1)
        sides = SIDES.values() if where == 'next_to' else [SIDES[where]]
        out = []
        for side in map(np.array, sides):
            reach = half @ np.abs(side) + CUBE_SIZE / 2
            gaps = (NEXT_GAP,) if thing in CUBES else TALL_GAPS
            if distance is not None:
                gaps = (distance - reach if thing in CUBES else distance,)
            out += [(gap, *(centre + side * (reach + gap))) for gap in gaps]
        return [np.array(p[1:]) for p in sorted(out, key=lambda p: (p[0], np.hypot(p[1] - 0.40, p[2])))]

    def is_free(self, spot, room=ROOM):
        x, y = spot
        return NEAR <= np.hypot(x, y) <= FAR and abs(y) <= ASIDE and x > 0.15 and not self.table.blocked_by(x, y, CUBE_SIZE / 2 + room)

    def put_at(self, target, values):
        *cube, where, thing = target.split()
        thing, held = self.find(thing), self.table.held
        cube = cube[0] if cube else held
        if cube is None:
            raise MotionError('I am not holding anything.')
        if cube == thing:
            raise MotionError('Next to what? Say for example, next to the blue cube.')
        distance = float(values[0]) if len(values) else None
        if distance is not None and thing in CUBES and distance < CUBE_SIZE + 0.005:
            raise MotionError('That is too close. Cubes need 5 centimetres from middle to middle.')
        spots = [s for s in self.spots(where, thing, distance) if self._free_for(cube, s, 0.0 if distance else ROOM)]
        if not spots:
            raise MotionError(f'There is no free place there, next to the {label(thing)}.')
        reason = None
        for spot in spots:
            try:
                self.carry(cube, spot)
                return f'The {label(cube)} is there.'
            except MotionError as error:
                reason = error
                if self.table.held != cube:
                    break                           # it is not in the hand any more: trying again makes no sense
        raise reason

    def _free_for(self, cube, spot, room):
        """Like is_free, but the cube itself may stand there now."""
        held, self.table.held = self.table.held, cube
        try:
            return self.is_free(spot, room)
        finally:
            self.table.held = held

    def carry(self, cube, spot):
        """Take a cube if it isn't in the hand, and put it on a spot of the table."""
        if self.table.held != cube:
            if self.table.held:
                raise MotionError(f'I am already holding the {label(self.table.held)}.')
            self.hand.pick(cube)
        self.hand.put_on_table(*spot)
        self.driver.pause(0.2)
        off = np.linalg.norm(self.table.position(cube)[:2] - spot)
        if off > 2 * GOOD:
            raise MotionError(f'The {label(cube)} did not stay where I put it.')

    def free_spot(self, taken=()):
        """A free place for putting something aside."""
        for x, y in [*PLACES.values(), (0.30, 0.0), (0.45, 0.10), (0.45, -0.10), (0.30, 0.20), (0.30, -0.20), (0.50, 0.0)]:
            if self.is_free((x, y)) and all(np.hypot(x - a, y - b) > CUBE_SIZE + ROOM for a, b in taken):
                return np.array([x, y])
        raise MotionError('There is no free place left on the table.')

    # --- all cubes -----------------------------------------------------------------------------

    def hand_must_be_free(self):
        if self.table.held:
            raise MotionError(f'I am already holding the {label(self.table.held)}.')

    def swap(self, target):
        self.hand_must_be_free()
        first, second = target.split()
        for name in (first, second):
            if self.table.on_top_of(name) or abs(self.table.position(name)[2] - CUBE_REST_Z) > 0.01:
                raise MotionError('I can only swap cubes that stand alone on the table.')
        a, b = self.table.position(first)[:2], self.table.position(second)[:2]
        self.carry(first, self.free_spot())
        self.table.update()
        self.carry(second, a)
        self.table.update()
        self.carry(first, b)
        return f'The {label(first)} and the {label(second)} have changed places.'

    def chain(self, base):
        """The cubes of a stack, from the bottom up."""
        out = [base]
        while self.table.on_top_of(out[-1]):
            out.append(self.table.on_top_of(out[-1]))
        return out

    def tower(self):
        held = self.table.held
        ground = [c for c in CUBES if c != held and abs(self.table.position(c)[2] - CUBE_REST_Z) < 0.01]
        if not ground:
            raise MotionError('I see no cube that stands on the table.')
        # Build on the highest stack, or on the cube that is easiest to reach.
        base = max(ground, key=lambda c: (len(self.chain(c)), -np.linalg.norm(self.table.position(c)[:2] - [0.40, 0.0])))
        tower = self.chain(base)
        others = sorted((c for c in CUBES if c not in tower), key=lambda c: (c != held, -self.table.position(c)[2]))
        for cube in others:
            self.table.update()
            self.hand.stack(f'{cube} {tower[-1]}')
            tower.append(cube)
        return 'The tower is ready.'

    def line_up(self):
        self.hand_must_be_free()
        for cube in CUBES:
            if self.table.on_top_of(cube):
                top = self.chain(cube)[-1]
                self.carry(top, self.free_spot())
                self.table.update()
        for _ in range(8):
            where = {c: self.table.position(c)[:2] for c in CUBES}
            goals = self.line_goals(where)
            left = [c for c in CUBES if np.linalg.norm(where[c] - goals[c]) > GOOD]
            if not left:
                return 'The cubes are in a line.'
            ready = [c for c in left if self._free_for(c, goals[c], 0.01)]
            if ready:
                self.carry(ready[0], goals[ready[0]])
            else:
                self.carry(left[0], self.free_spot(goals.values()))
            self.table.update()
        raise MotionError('I could not put the cubes in a line.')

    def line_goals(self, where):
        """The line across the table, with equal gaps, that needs the fewest movements."""
        best, order = None, sorted(CUBES, key=lambda c: where[c][1])
        for x in LINE_X:
            for gap in LINE_GAPS:
                for middle in (0.0, 0.08, -0.08):
                    goals = {c: np.array([x, middle + (i - 1) * gap]) for i, c in enumerate(order)}
                    if any(self._others_near(g) for g in goals.values()):
                        continue
                    moves = sum(np.linalg.norm(where[c] - g) > GOOD for c, g in goals.items())
                    way = sum(np.linalg.norm(where[c] - g) for c, g in goals.items())
                    if best is None or (moves, way) < best[0]:
                        best = (moves, way), goals
        if best is None:
            raise MotionError('There is no free place left on the table.')
        return best[1]

    def _others_near(self, spot):
        """True if a wall or the box is close to a spot."""
        return any(np.abs(self.table.position(n)[:2] - spot).max() < max(SIZES[n][:2]) / 2 + CUBE_SIZE / 2 + ROOM
                   for n in self.table.poses if n not in CUBES and n in SIZES)

    # --- push ----------------------------------------------------------------------------------

    def push(self, name, values):
        """Push a thing to (x, y) without gripping it. values: x, y and the five numbers of push.py.

        Only the gripper may touch it, and only this thing. Everything else is checked as always."""
        if len(values) != 7 or not np.isfinite(values).all():
            raise MotionError('push needs 7 numbers.')
        self.hand_must_be_free()
        name = self.find(name)
        box = name == OBSTACLE
        start, goal = self.table.position(name)[:2], np.array(values[:2])
        low, high = push.limits_of(push.kind_of(name, goal - start))
        if np.linalg.norm(goal - start) < 0.01 or name in WALLS:
            raise MotionError('I cannot push it like that.')
        if name in CUBES and (self.table.on_top_of(name) or abs(self.table.position(name)[2] - CUBE_REST_Z) > 0.01):
            raise MotionError(f'The {label(name)} does not stand alone on the table.')
        self._way_is_free(name, start, goal)
        poses = push.ways_to_push(self.planner.kinematics, self.planner.down, push.half_width(name), start, goal,
                                  np.clip(values[2:], low, high), (self.driver.q(),))
        opening, reason = push.OPENING if box else push.CUBE_OPENING, MotionError('I cannot reach that.')
        for above, *parts in poses:
            try:
                self.planner.check_goal(above)
                paths = [shapes.trajectory(p, push.STEP, self.planner.kinematics.max_velocity) for p in parts]
                self.planner.allow_touch(name, True, GRIPPER)
                try:
                    self._check_push(name, paths, start, goal)
                finally:
                    self.planner.allow_touch(name, False, GRIPPER)
                    self.table.update()
                approach = self.planner.plan_joints(self.driver.q(), above)
            except MotionError as error:
                reason = error
                continue
            self.driver.run(approach)
            self.driver.move_gripper(opening)
            for path in paths:
                self.driver.run(path)
            self.table.update()
            return f'I pushed the {label(name)}.'
        raise reason

    def _check_push(self, name, paths, start, goal):
        """Like every path: limits, speed, collisions. But in MoveIt's picture the pushed thing moves along
        with the hand. Otherwise the wrist would "hit" it where it no longer is."""
        position, turn = self.table.position(name), self.table.poses[name][1]
        way, moved = (goal - start) / np.linalg.norm(goal - start), 0.0
        face = start @ way - push.half_width(name) - push.FINGER
        for path in paths:
            poses = dense_path(check_limits(self.planner, path))
            for i in range(0, len(poses), 4):
                some = poses[i:i + 5]
                tools = self.planner.kinematics.frames(some)[0]['tcp'][0]
                moved = max(moved, float((tools[:, :2] @ way).max() - face))
                self.planner.set_box(name, [*(position[:2] + moved * way), position[2]], turn, SIZES[name])
                if self.planner.first_collision(some) is not None:
                    raise MotionError('That path would hit something.')

    def _way_is_free(self, name, start, goal):
        """Refuse if the pushed thing itself would run into something, or leave the table."""
        if not NEAR - 0.05 <= np.hypot(*goal) <= FAR + 0.05 or abs(goal[1]) > ASIDE + 0.04:
            raise MotionError(f'The {label(name)} would be too far away there.')
        angle = Rotation.from_quat(self.table.poses[name][1]).as_euler('zyx')[0]
        for part in np.linspace(0, 1, 12):
            mine = push.corners(start + (goal - start) * part, angle, SIZES[name], room=0.008)
            for other, (position, turn) in list(self.table.poses.items()):
                if other != name and other in SIZES and push.overlap(
                        mine, push.corners(position[:2], Rotation.from_quat(turn).as_euler('zyx')[0], SIZES[other])):
                    raise MotionError(f'The {label(other)} is in the way.')

    # --- point and tell ------------------------------------------------------------------------

    def point_at(self, thing):
        """Aim the hand at a thing from the side of the arm."""
        name = self.find(thing)
        if name == self.table.held:
            raise MotionError(f'The {label(name)} is in my hand.')
        centre, start = self.table.position(name), self.driver.q()
        top = np.array([*centre[:2], centre[2] + SIZES[name][2] / 2])
        reason = MotionError('I cannot point there.')
        for height, distance in ((0.35, POINT_DISTANCE), (0.6, POINT_DISTANCE), (1.0, POINT_DISTANCE), (1.0, 0.20), (2.0, 0.16)):
            back = np.array([0.10, 0.0]) - centre[:2]
            away = np.array([*(back / np.linalg.norm(back)), height])
            away /= np.linalg.norm(away)
            tool = -away                                            # the tool looks along its own z
            side = np.cross([0, 0, 1.0], tool)
            side /= np.linalg.norm(side)
            turn = np.column_stack([np.cross(side, tool), side, tool])
            for roll in (0, np.pi / 2, np.pi, -np.pi / 2):
                try:
                    goal = self.planner.solve_ik(top + away * distance, turn @ Rotation.from_euler('z', roll).as_matrix(), start)
                    self.driver.run(self.planner.plan_joints(start, goal))
                    return f'That is the {label(name)}.'
                except MotionError as error:
                    reason = error
        raise reason

    def answer(self, question):
        about, _, thing = question.partition(' ')
        held = self.table.held
        if about == 'holding':
            return f'I have the {label(held)} in my hand.' if held else 'My hand is empty.'
        if about == 'table':
            there = [n for n in (*CUBES, OBSTACLE, *WALLS) if n in self.table.poses and n != held]
            names = [f'a {label(n)}' for n in there]
            return 'The table is empty.' if not names else f"On the table I see {' and '.join(filter(None, [', '.join(names[:-1]), names[-1]]))}."
        if about != 'where':
            raise MotionError('I do not know the answer.')
        name = self.find(thing)
        if name == held:
            return f'The {label(name)} is in my hand.'
        under = next((c for c in CUBES if c != name and c in self.table.poses and self.table.on_top_of(c) == name), None)
        if under:
            return f'The {label(name)} is on the {label(under)}.'
        x, y, _ = self.table.position(name)
        if abs(y) < 0.03:
            return f'The {label(name)} is {100 * x:.0f} centimetres in front of me, straight ahead.'
        side = 'left' if y > 0 else 'right'
        return f'The {label(name)} is {100 * x:.0f} centimetres in front of me, {abs(100 * y):.0f} centimetres to the {side}.'
