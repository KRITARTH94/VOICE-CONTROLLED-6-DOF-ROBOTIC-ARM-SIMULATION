"""Quick estimate of how close the arm comes to boxes, for thousands of poses per second.

The arm is covered with sample points taken from its collision shapes. MoveIt has the last word on
collisions, but it would be far too slow for practising and can't say which way is better.
"""
import xml.etree.ElementTree as ET

import numpy as np

from .kinematics import ArmKinematics, load_urdf, rpy_matrix
from .objects import CUBE_SIZE, OPEN, TABLE_TOP

SPACING = 0.03              # metres between neighbouring sample points
FAR = 0.10                  # metres; no exact distance is needed beyond this


class ArmShape:
    def __init__(self, urdf_text=None, carrying=False):
        """carrying: also cover a cube between the fingers."""
        urdf_text = urdf_text or load_urdf()
        self.kinematics = ArmKinematics(urdf_text)
        self.points = {}
        root = ET.fromstring(urdf_text)
        for link in root.findall('link'):
            name = link.get('name')
            if name in ('world', 'Base', 'link1', 'tcp'):           # these never move, or are empty
                continue
            points = surface_points(link.find('collision'))
            if name.endswith('_finger'):                            # taken as fixed to an open gripper
                side = 1 if name.startswith('left') else -1
                points = points + [0, side * (0.006 + OPEN), 0.05]
                name = 'gripper_base'
            self.points[name] = np.concatenate([self.points.get(name, np.zeros((0, 3))), points])
        if carrying:
            self.points['tcp'] = thin_out(box_triangles([CUBE_SIZE - 0.004] * 3).reshape(-1, 3), 0.01)
        self.balls = {}                                             # {link: (middle, radius)}
        for name, points in self.points.items():
            middle = (points.min(axis=0) + points.max(axis=0)) / 2
            self.balls[name] = middle, np.linalg.norm(points - middle, axis=1).max()

    def distances(self, links, boxes):
        """Smallest distance (N,) to any box and (N,) to the table; negative means inside.

        links: result of ArmKinematics.frames for N poses. boxes: list of (centre, rotation, size).
        Beyond FAR the distance to a box is only a lower estimate, which saves most of the work."""
        poses = len(links['tcp'][0])
        to_box, to_table = np.full(poses, np.inf), np.full(poses, np.inf)
        for name, points in self.points.items():
            position, rotation = links[name]
            to_table = np.minimum(to_table, position[:, 2] + (rotation[:, 2] @ points.T).min(axis=1))
            middle, radius = self.balls[name]
            centre_of_link = position + rotation @ middle
            for centre, turn, size in boxes:
                # A ball around the link and one around the box: far apart means nothing to do.
                gap = np.linalg.norm(centre_of_link - centre, axis=1) - radius - np.linalg.norm(size) / 2
                near = gap < FAR
                if near.any():
                    world = position[near, None] + points @ rotation[near].transpose(0, 2, 1)
                    outside = np.abs((world - centre) @ turn) - np.asarray(size) / 2
                    gap[near] = (np.sqrt((np.maximum(outside, 0) ** 2).sum(axis=2))
                                 + np.minimum(outside.max(axis=2), 0)).min(axis=1)
                to_box = np.minimum(to_box, gap)
        return to_box, to_table - TABLE_TOP


def surface_points(collision):
    """Points spread over the surface of a URDF collision shape, in the frame of its link."""
    mesh, box = collision.find('geometry/mesh'), collision.find('geometry/box')
    triangles = read_stl(mesh.get('filename').removeprefix('file://')) if mesh is not None else \
        box_triangles([float(v) for v in box.get('size').split()])
    # The corners are the parts that stick out, so they must be in. The flat parts in between get
    # filled with a grid finer than SPACING, of which one point per small cell is kept.
    corners = thin_out(triangles.reshape(-1, 3), 0.01)
    a, b, c = triangles[:, 0], triangles[:, 1], triangles[:, 2]
    points = []
    for p, q, r in zip(a, b, c):
        k = int(np.ceil(max(np.linalg.norm(q - p), np.linalg.norm(r - p)) / (SPACING / 2))) + 1
        u, v = np.meshgrid(np.linspace(0, 1, k), np.linspace(0, 1, k))
        inside = u + v <= 1 + 1e-9
        points.append(p + u[inside][:, None] * (q - p) + v[inside][:, None] * (r - p))
    points = np.concatenate([corners, thin_out(np.concatenate(points), SPACING)])
    origin = collision.find('origin')
    xyz, rpy = ([float(v) for v in origin.get(k, '0 0 0').split()] for k in ('xyz', 'rpy'))
    return points @ rpy_matrix(*rpy).T + xyz


def thin_out(points, cell):
    """One point for each small cube of space."""
    _, first = np.unique(np.round(points / cell), axis=0, return_index=True)
    return points[first]


def read_stl(path):
    """Triangles (N, 3, 3) of a binary STL file."""
    with open(path, 'rb') as f:
        f.seek(80)
        count = int(np.fromfile(f, '<u4', 1)[0])
        rows = np.fromfile(f, np.dtype([('normal', '<f4', 3), ('corners', '<f4', (3, 3)), ('x', '<u2')]), count)
    return rows['corners'].astype(float)


def box_triangles(size):
    """The 12 triangles of a box centred on the origin."""
    triangles = []
    for axis in range(3):
        for side in (-0.5, 0.5):
            corners = np.zeros((4, 3))
            corners[:, axis] = side
            corners[:, (axis + 1) % 3] = [-0.5, 0.5, 0.5, -0.5]
            corners[:, (axis + 2) % 3] = [-0.5, -0.5, 0.5, 0.5]
            triangles += [corners[[0, 1, 2]], corners[[0, 2, 3]]]
    return np.array(triangles) * size
