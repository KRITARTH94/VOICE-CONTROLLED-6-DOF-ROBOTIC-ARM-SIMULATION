"""Pushing something that can't be gripped: how to move the hand, and a model that learns what a push does.

A push is five numbers: tilt of the hand (the fingertips lead), height of the tool, offset to the side,
speed, and extra length. Nobody can calculate their best values, because that depends on friction and
contact. So five small networks learn from every try what a push will do, and the arm takes the push
that looks best and on which the networks agree. While it practises, one random network decides
(Thompson sampling), so it also tries what it doesn't know yet.
"""
import json
import os

import numpy as np
from scipy.spatial.transform import Rotation

from .objects import CUBE_SIZE, OBSTACLE, OBSTACLE_SIZE

OPENING = 0.030                 # so that both fingertips touch the box
CUBE_OPENING = 0.012            # the same for a cube
FINGER = 0.015                  # half the depth of a finger
STEP = 0.02                     # seconds between two poses of a path
ABOVE = 0.10
ROOM = 0.02                     # rad that a push stays away from the joint limits
NEEDED = 24                     # tries before the networks decide
# tilt (rad), height (m), sideways (m), speed (m/s), extra length (m)
# With less than 0.55 rad the last link of the arm reaches the tall box before the fingers do, and only the gripper may touch it.
LIMITS = {'box': (np.array([0.55, 0.069, -0.03, 0.05, -0.03]), np.array([0.85, 0.110, 0.03, 0.30, 0.03])),
          # Pulling it back: the joints reach only up to about 0.6 rad there. Pushing it forward is out of reach.
          'box front': (np.array([0.50, 0.069, -0.03, 0.05, -0.03]), np.array([0.62, 0.110, 0.03, 0.30, 0.03])),
          'cube': (np.array([0.10, 0.067, -0.01, 0.05, -0.02]), np.array([0.50, 0.072, 0.01, 0.25, 0.02]))}
SIDE_ELBOWS = [0.09, -0.33, 1.31, 0, 2.16, 0.09], [0.29, -0.07, 1.06, -0.31, 2.23, 0.55], [0.42, 0.10, 0.90, -0.46, 2.34, 0.79]
TRIES = os.path.join(os.environ.get('VOICE_ARM_DIR', '.'), 'trained', 'push_tries.jsonl')       # from practising in Gazebo
MEMORY = os.environ.get('VOICE_ARM_MEMORY') or os.path.join(os.environ.get('VOICE_ARM_DIR', '.'), 'memory')
MY_TRIES = os.path.join(MEMORY, 'push_tries.jsonl')     # the pushes you asked for


def kind_of(thing, way):
    """Which model a push belongs to: box or cube, to the side or along the arm's own direction."""
    return f"{'box' if thing == OBSTACLE else 'cube'} {'side' if abs(way[1]) >= abs(way[0]) else 'front'}"


def limits_of(kind):
    return LIMITS.get(kind) or LIMITS[kind.split()[0]]


def half_width(thing):
    return (OBSTACLE_SIZE[0] if thing == OBSTACLE else CUBE_SIZE) / 2


# --- the movement ----------------------------------------------------------------------------------

def hand_rotation(down, way, tilt):
    """Fingers side by side across the push direction, tilted so that the fingertips go first."""
    finger = down[:, 1]
    turn = np.arctan2(way[1], way[0]) - np.pi / 2 - np.arctan2(finger[1], finger[0])
    turn = (turn + np.pi / 2) % np.pi - np.pi / 2
    axis = -np.cross([0, 0, 1], [*way, 0])
    return Rotation.from_rotvec(axis * tilt).as_matrix() @ Rotation.from_euler('z', turn).as_matrix() @ down


def line(arm, q, a, b, hand, speed):
    """Joint angles every STEP seconds for a straight, gentle movement of the tool, or None."""
    x = np.linspace(0, 1, max(8, int(1.875 * np.linalg.norm(b - a) / speed / STEP)))
    out = []
    for part in x ** 3 * (10 - 15 * x + 6 * x * x):
        q = arm.inverse(a + (b - a) * part, hand, q)
        if q is None or out and np.abs(q - out[-1]).max() > 0.3 or (q < arm.lower + ROOM).any() or (q > arm.upper - ROOM).any():
            return None
        out.append(q)
    return np.array(out)


def ways_to_push(arm, down, half, start, goal, push, guesses=()):
    """Yield (pose above, path down, push, way back, way up) for every posture with which the arm can do it."""
    tilt, height, sideways, speed, extra = push
    length = np.linalg.norm(goal - start)
    way = (goal - start) / length
    side = np.array([-way[1], way[0]]) * sideways
    behind = np.array([*(start - way * (half + 0.06) + side), height])
    end = np.array([*(goal - way * (half + FINGER - extra) + side), height])
    back, up = end - np.array([*way * 0.05, 0]), np.array([0, 0, ABOVE])
    hand = hand_rotation(down, way, tilt)
    for half_turn in (0, np.pi):                    # the gripper looks the same when turned by half a turn
        turned = hand @ Rotation.from_euler('z', half_turn).as_matrix()
        for guess in [*SIDE_ELBOWS, *guesses]:
            above = arm.inverse(behind + up, turned, np.array(guess, float))
            if above is None:
                continue
            parts, q = [], above
            for a, b, v in (behind + up, behind, 0.25), (behind, end, speed), (end, back, 0.20), (back, back + up, 0.25):
                part = line(arm, q, a, b, turned, v)
                if part is None:
                    break
                parts.append(part)
                q = part[-1]
            if len(parts) == 4:
                yield above, *parts


def corners(centre, yaw, size, room=0.0):
    c, s = np.cos(yaw), np.sin(yaw)
    half = np.array(size[:2]) / 2 + room
    return centre + np.array([(1, 1), (-1, 1), (-1, -1), (1, -1)]) * half @ np.array([[c, s], [-s, c]])


def overlap(a, b):
    """True if two rectangles (corner points) seen from above touch each other."""
    for shape in (a, b):
        for edge in (shape[1] - shape[0], shape[2] - shape[1]):
            p, q = a @ edge, b @ edge
            if p.max() < q.min() or q.max() < p.min():
                return False
    return True


# --- learning --------------------------------------------------------------------------------------

def outcome(start, goal, position, rotation):
    """(error along the way, error across, rotation in rad, fell over) of a finished push."""
    way = (goal - start) / np.linalg.norm(goal - start)
    yaw = abs((np.arctan2(rotation[1, 0], rotation[0, 0]) + np.pi / 4) % (np.pi / 2) - np.pi / 4)
    off = np.asarray(position)[:2] - goal
    return [float(off @ way), float(off @ [-way[1], way[0]]), float(yaw), bool(rotation[2, 2] < 0.9)]


class PushModel:
    """Five small networks predict what a push will do, and one more how likely it goes wrong."""

    def __init__(self, kind, seed=0):
        self.kind, self.low, self.high = kind, *limits_of(kind)
        self.seen, self.results, self.rng = [], [], np.random.default_rng(seed)
        self.nets, self.risk, self.seed = [], None, seed

    def features(self, start, goal, pushes):
        way, length = goal - start, np.linalg.norm(goal - start)
        if self.kind.endswith('front'):
            way, start = way[::-1], start[::-1]
        side, slant = np.sign(way[1]), 4 * way[0] / length
        # slant * side is the angle between push and box as the hand sees it
        scene = [20 * start[0], 8 * start[1], side, slant, slant * side, 10 * length]
        return np.column_stack([np.tile(scene, (len(pushes), 1)), (pushes - self.low) / (self.high - self.low) * 2 - 1])

    def add(self, start, goal, push, result):
        """result: what `outcome` says, or None if the arm could not do this push."""
        self.seen.append(self.features(np.asarray(start), np.asarray(goal), np.asarray(push)[None])[0])
        self.results.append(result)

    def fit(self):
        """Train again on all tries. Takes a second or two."""
        from sklearn.neural_network import MLPClassifier, MLPRegressor
        from sklearn.preprocessing import StandardScaler
        fine = np.array([r is not None and not r[3] for r in self.results], bool)
        if len(fine) < NEEDED or fine.sum() < NEEDED // 2:
            return
        self.scale_in = StandardScaler().fit(self.seen)
        x, y = self.scale_in.transform(self.seen), np.array([r[:3] for r, f in zip(self.results, fine) if f], float)
        self.scale_out = StandardScaler().fit(y)
        self.nets = []
        for i in range(5):          # each sees another random selection, so they disagree where little is known
            some = self.rng.integers(0, len(y), len(y))
            self.nets.append(MLPRegressor(hidden_layer_sizes=(32, 32), alpha=0.3, max_iter=800, learning_rate_init=5e-3,
                                          random_state=10 * self.seed + i).fit(x[fine][some], self.scale_out.transform(y)[some]))
        self.risk = MLPClassifier(hidden_layer_sizes=(16,), alpha=0.1, max_iter=500, random_state=self.seed).fit(x, ~fine) \
            if 2 <= (~fine).sum() < len(fine) else None

    def cost(self, start, goal, pushes, nets):
        """Expected distance and rotation, plus how much the networks disagree, plus the risk."""
        x = self.scale_in.transform(self.features(start, goal, pushes))
        y = [self.scale_out.inverse_transform(n.predict(x)) for n in nets]
        risk = 3 * self.risk.predict_proba(x)[:, 1] if self.risk else 0
        prices = np.array([10 * np.hypot(r[:, 0], r[:, 1]) + 0.5 * np.abs(r[:, 2]) for r in y])
        return prices.mean(axis=0) + prices.std(axis=0) + risk

    def choose(self, start, goal, explore=False, count=6):
        """The pushes that look best, best first."""
        if not self.nets:
            return self.rng.uniform(self.low, self.high, (count, 5))
        nets = [self.nets[self.rng.integers(5)]] if explore else self.nets
        wide = self.rng.uniform(self.low, self.high, (1500, 5))
        best = wide[np.argsort(self.cost(start, goal, wide, nets))[:8]]
        close = np.repeat(best, 60, axis=0) + self.rng.normal(size=(480, 5)) * (self.high - self.low) * 0.05
        close = np.clip(close, self.low, self.high)
        order = np.argsort(self.cost(start, goal, close, nets))
        return np.array([close[order[0]], *close[order[20::40]][:count - 1]])        # spares that differ a little


def load_models(files=(TRIES, MY_TRIES), seed=0):
    """{kind: PushModel}, trained on all tries that are stored."""
    models = {}
    for file in files:
        if os.path.exists(file):
            with open(file) as f:
                for row in map(json.loads, f):
                    model = models.setdefault(row['kind'], PushModel(row['kind'], seed))
                    model.add(row['start'], row['goal'], row['push'], row['result'])
    for model in models.values():
        model.fit()
    return models


def remember(kind, start, goal, push, result, file=MY_TRIES, **more):
    os.makedirs(os.path.dirname(file), exist_ok=True)
    row = {**more, 'kind': kind, 'start': np.round(start, 5).tolist(), 'goal': np.round(goal, 5).tolist(),
           'push': np.round(push, 5).tolist(), 'result': result and [round(float(v), 5) for v in result[:3]] + [result[3]]}
    with open(file, 'a') as f:
        f.write(json.dumps(row) + '\n')
    return row


def goal_of(start, way, distance):
    """'aside' goes to the side on which the thing already stands."""
    x, y = start
    if way == 'aside':
        way = 'left' if y > 0 else 'right'
    return np.array(start) + distance * np.array({'left': (0, 1), 'right': (0, -1), 'forward': (1, 0), 'back': (-1, 0)}[way], float)

