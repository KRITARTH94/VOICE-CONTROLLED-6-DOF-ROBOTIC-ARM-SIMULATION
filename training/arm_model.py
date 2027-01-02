"""The arm in two versions, both made from the URDF of this project:

BallArm   49 balls, quick and differentiable: for training (PyTorch)
RealArm   the real meshes: for exact checks (FCL)

A box on the table is (x, y, yaw, half length x, half length y, height, underside above the table), in metres.
Only for training and for the offline checks. Needs torch, trimesh and python-fcl (requirements-train.txt).
"""
import itertools
import os
import xml.etree.ElementTree as ET

from ament_index_python.packages import get_package_share_directory
import fcl
import numpy as np
import torch
import trimesh

from voice_arm.kinematics import ArmKinematics, load_urdf, rpy_matrix
from voice_arm.objects import CUBE_SIZE, GRIP, OPEN, TABLE_TOP

HOME = np.array([-0.491, -0.334, 0.840, 0.0, 2.635, -2.062])
URDF = load_urdf()
ARM = ArmKinematics(URDF)
DOWN = ARM.tcp(HOME)[1]                     # tool orientation: gripper straight down
TCP = 0.105                                 # from gripper_base to the tcp
BALLS = {'link2': 3, 'link3': 7, 'link4': 3, 'link5': 7, 'link6': 3, 'link7': 4, 'link8': 5, 'gripper_base': 3,
         'left_finger': 3, 'right_finger': 3}


def read_meshes():
    """Collision shape of every link, in the frame of the link."""
    meshes = {}
    for link in ET.fromstring(URDF).findall('link'):
        collision = link.find('collision')
        if collision is None:
            continue
        mesh, box = collision.find('geometry/mesh'), collision.find('geometry/box')
        shape = trimesh.load(mesh.get('filename').removeprefix('file://')) if mesh is not None else \
            trimesh.creation.box([float(v) for v in box.get('size').split()])
        origin, place = collision.find('origin'), np.eye(4)
        if origin is not None:
            place[:3, :3] = rpy_matrix(*[float(v) for v in origin.get('rpy', '0 0 0').split()])
            place[:3, 3] = [float(v) for v in origin.get('xyz', '0 0 0').split()]
        shape = shape.copy()
        shape.apply_transform(place)
        meshes[link.get('name')] = shape
    return meshes


MESHES = read_meshes()


def finger_offset(name, opening):
    """Where a finger sits in the frame of gripper_base."""
    return np.array([0, (1 if name.startswith('left') else -1) * (0.006 + opening), 0.05])


class RealArm:
    def __init__(self):
        srdf = os.path.join(get_package_share_directory('voice_arm_moveit'), 'config', 'voice_arm.srdf')
        touching = {frozenset((e.get('link1'), e.get('link2'))) for e in ET.parse(srdf).getroot().iter('disable_collisions')}
        self.parts = {}
        for name, mesh in MESHES.items():
            model = fcl.BVHModel()
            model.beginModel(len(mesh.vertices), len(mesh.faces))
            model.addSubModel(mesh.vertices, mesh.faces)
            model.endModel()
            self.parts[name] = fcl.CollisionObject(model, fcl.Transform())
        self.cube = fcl.CollisionObject(fcl.Box(*[CUBE_SIZE - 0.004] * 3), fcl.Transform())
        self.pairs = [p for p in itertools.combinations(self.parts, 2) if frozenset(p) not in touching]
        self.moving = [self.parts[n] for n in self.parts if n not in ('Base', 'link1')]

    @staticmethod
    def box(box, margin=-0.002):
        """A box for is_free, made bigger by the margin on every side. The planner's own boxes are 2 mm smaller."""
        x, y, yaw, hx, hy, height, under = (float(v) for v in box)
        c, s = np.cos(yaw), np.sin(yaw)
        return fcl.CollisionObject(fcl.Box(2 * (hx + margin), 2 * (hy + margin), height + 2 * margin), fcl.Transform(
            np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]), np.array([x, y, TABLE_TOP + under + height / 2])))

    def is_free(self, q, boxes=(), carrying=False):
        links, _ = ARM.frames(q)
        base, turn = links['gripper_base'][0][0], links['gripper_base'][1][0]
        for name, part in self.parts.items():
            if name.endswith('_finger'):
                part.setTransform(fcl.Transform(turn, base + turn @ finger_offset(name, GRIP if carrying else OPEN)))
            else:
                part.setTransform(fcl.Transform(links[name][1][0], links[name][0][0]))
        if any(touch(self.parts[a], self.parts[b]) for a, b in self.pairs):
            return False
        moving = self.moving
        if carrying:
            self.cube.setTransform(fcl.Transform(links['tcp'][1][0], links['tcp'][0][0]))
            if touch(self.cube, self.parts['Base']):
                return False
            moving = [*moving, self.cube]
        return not any(touch(part, box) for box in boxes for part in moving)

    def path_is_free(self, path, boxes=(), carrying=False):
        inside = (path >= ARM.lower - 1e-3).all() and (path <= ARM.upper + 1e-3).all()
        return bool(inside) and all(self.is_free(q, boxes, carrying) for q in path)


def touch(a, b):
    return fcl.collide(a, b, fcl.CollisionRequest(), fcl.CollisionResult()) > 0


def cover(mesh, count, rng):
    """Middle points and radii of balls that cover a mesh (k-means on points of its surface)."""
    points = trimesh.sample.sample_surface(mesh, 1500, seed=1)[0]
    middle = points[rng.choice(len(points), count, replace=False)]
    for _ in range(30):
        nearest = ((points[:, None] - middle) ** 2).sum(-1).argmin(1)
        middle = np.array([(points[nearest == i].min(0) + points[nearest == i].max(0)) / 2 if (nearest == i).any()
                           else middle[i] for i in range(count)])
    nearest = ((points[:, None] - middle) ** 2).sum(-1).argmin(1)
    radius = [np.quantile(np.linalg.norm(points[nearest == i] - middle[i], axis=1), 0.98) if (nearest == i).any()
              else 0.01 for i in range(count)]
    return middle, np.array(radius)


class BallArm:
    """Batched forward kinematics for the balls. The last 8 balls are the carried cube."""

    def __init__(self):
        rng, rows = np.random.default_rng(0), []
        for name, count in BALLS.items():
            middle, radius = cover(MESHES[name], count, rng)
            finger = name.endswith('_finger')
            middle = middle + finger_offset(name, OPEN) if finger else middle
            rows += [('gripper_base' if finger else name, c, r, name) for c, r in zip(middle, radius)]
        rows += [('gripper_base', np.array([x, y, TCP + z]), 0.018, 'cube')
                 for x in (-0.01, 0.01) for y in (-0.01, 0.01) for z in (-0.01, 0.01)]
        self.parts = [r[3] for r in rows]
        self.radius = torch.tensor([r[2] for r in rows], dtype=torch.float32)
        self.middle = torch.tensor(np.array([r[1] for r in rows]), dtype=torch.float32)
        self.cube = torch.tensor([p == 'cube' for p in self.parts])
        self.wrist = self.parts.index('link6')              # this ball tells the network where the wrist is
        self.steps = []
        for name, xyz, turn, axis in ARM.steps:
            cross = None if axis is None else torch.tensor(
                [[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]], dtype=torch.float32)
            mine = torch.tensor([i for i, r in enumerate(rows) if r[0] == name])
            self.steps.append((torch.tensor(xyz, dtype=torch.float32), torch.tensor(turn, dtype=torch.float32), cross, mine))
        self.order = torch.argsort(torch.cat([s[3] for s in self.steps]))

    def __call__(self, q):
        """Joint angles (..., 6) -> middle points of the balls (..., 49, 3) and the tool position (..., 3)."""
        shape, q = q.shape[:-1], q.reshape(-1, 6)
        place, turn = torch.zeros(len(q), 3), torch.eye(3).expand(len(q), 3, 3)
        out, joint = [], 0
        for xyz, fixed, cross, mine in self.steps:
            place, turn = place + turn @ xyz, turn @ fixed
            if cross is not None:                           # Rodrigues' formula
                angle = q[:, joint, None, None]
                turn = turn @ (torch.eye(3) + torch.sin(angle) * cross + (1 - torch.cos(angle)) * (cross @ cross))
                joint += 1
            if len(mine):
                out.append(torch.einsum('bij,sj->bsi', turn, self.middle[mine]) + place[:, None])
        return torch.cat(out, 1)[:, self.order].reshape(*shape, len(self.parts), 3), place.reshape(*shape, 3)
