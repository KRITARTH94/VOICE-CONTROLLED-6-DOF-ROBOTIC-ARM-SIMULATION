"""The path planning network, the cost it learns from, and the random problems it practises on.

PyTorch, for training only. The robot uses voice_arm/path_net.py, which needs nothing but numpy.
"""
import math

import numpy as np
import torch
from torch import nn

from arm_model import ARM, BallArm, DOWN, HOME, TABLE_TOP
from voice_arm.objects import ALL_OBJECTS, CUBE_SIZE, WALL_SIZE, WALLS
from voice_arm.path_net import KNOTS, spline

MOST_BOXES = len(ALL_OBJECTS)       # as many as can stand on the table at once
BALL_ARM = BallArm()
LOWER, UPPER = torch.tensor(ARM.lower, dtype=torch.float32), torch.tensor(ARM.upper, dtype=torch.float32)


def path(start, goal, points, n):
    """Joint angles (batch, n, 6): the direct way plus a smooth curve from the control points (batch, KNOTS, 6)."""
    curve, step = (torch.tensor(m, dtype=torch.float32) for m in spline(n))
    return start[:, None] + (goal - start)[:, None] * step[:, None] + torch.einsum('tk,bkj->btj', curve, points)


class PathNet(nn.Module):
    """start, goal, boxes, carrying -> control points. About 588,000 parameters."""

    def __init__(self, width=384):
        super().__init__()
        self.boxes = nn.Sequential(nn.Linear(8, 96), nn.SiLU(), nn.Linear(96, 128))
        sizes = [12 + 36 + 1 + 256, width, width, width, width]
        layers = [part for a, b in zip(sizes, sizes[1:]) for part in (nn.Linear(a, b), nn.SiLU())]
        self.body = nn.Sequential(*layers, nn.Linear(width, KNOTS * 6))
        nn.init.normal_(self.body[-1].weight, 0, 1e-3)          # at first it suggests the direct path
        nn.init.zeros_(self.body[-1].bias)

    def forward(self, start, goal, boxes, there, carrying):
        x, y, yaw, hx, hy, height, under = boxes.unbind(-1)
        seen = self.boxes(torch.stack([(x - .45) / .1, y / .25, torch.sin(2 * yaw), torch.cos(2 * yaw) * (hx - hy) / .05,
                                       (hx - .05) / .03, (hy - .05) / .03, (under + height - .25) / .15, under / .2], -1))
        real = there[..., None] > 0                             # the same small network looks at every box
        most = torch.where(real, seen, torch.full_like(seen, -9.0)).amax(1).clamp(min=-3)
        total = torch.where(real, seen, torch.zeros_like(seen)).sum(1)
        with torch.no_grad():
            balls, tool = BALL_ARM(torch.stack([start, goal], 1))
            places = torch.cat([tool, balls[:, :, BALL_ARM.wrist]], -1).flatten(1)
        return self.body(torch.cat([start, goal, places, torch.sin(3 * places), torch.cos(3 * places),
                                    carrying.float()[:, None], most, total], -1)).reshape(-1, KNOTS, 6)


# --- what makes a path good ------------------------------------------------------------------------

def box_distance(balls, boxes, there, carrying):
    """Distance of every ball (batch, n, 49) to the nearest box; negative means inside."""
    x, y, yaw, hx, hy, height, under = boxes.unbind(-1)
    away = balls[:, :, :, None] - torch.stack([x, y, TABLE_TOP + under + height / 2], -1)[:, None, None]
    c, s = torch.cos(yaw)[:, None, None], torch.sin(yaw)[:, None, None]
    outside = torch.stack([c * away[..., 0] + s * away[..., 1], c * away[..., 1] - s * away[..., 0], away[..., 2]], -1).abs() \
        - torch.stack([hx, hy, height / 2], -1)[:, None, None]
    gap = torch.linalg.norm(outside.clamp(min=0) + 1e-9, dim=-1) + outside.amax(-1).clamp(max=0)
    gap = torch.where(there[:, None, None] > 0, gap, torch.full_like(gap, 9.0)).amin(-1) - BALL_ARM.radius
    unused = (BALL_ARM.cube[None] & ~carrying[:, None])[:, None]            # no cube in the hand: ignore its balls
    return torch.where(unused, torch.full_like(gap, 9.0), gap)


def _parts(*names):
    return torch.tensor([i for i, p in enumerate(BALL_ARM.parts) if p in names])


NEAR_BASE, NEAR_HAND = _parts('link2', 'link3'), _parts('link7', 'link8', 'gripper_base', 'left_finger', 'right_finger')
OVER_TABLE = torch.tensor([i for i, p in enumerate(BALL_ARM.parts) if p not in ('link2', 'link3', 'link4')])
LOWEST = torch.tensor([BALL_ARM.parts[i] in ('left_finger', 'right_finger', 'cube') for i in OVER_TABLE])


def cost(q, boxes, there, carrying, margin):
    """One number per path (batch, n, 6): coming too close to anything, joint limits, length, jerkiness. Lower is better."""
    balls, _ = BALL_ARM(q)
    close = (margin - box_distance(balls, boxes, there, carrying)).clamp(min=0).sum(-1)
    height = balls[:, :, OVER_TABLE, 2] - BALL_ARM.radius[OVER_TABLE] - TABLE_TOP
    height = torch.where((BALL_ARM.cube[OVER_TABLE] & ~carrying[:, None])[:, None], torch.full_like(height, 9.0), height)
    table = torch.where(LOWEST, (0.003 - height).clamp(min=0), 0.3 * (0.012 - height).clamp(min=0)).sum(-1)
    between = torch.linalg.norm(balls[:, :, NEAR_BASE][:, :, :, None] - balls[:, :, NEAR_HAND][:, :, None], dim=-1)
    itself = (BALL_ARM.radius[NEAR_BASE][:, None] + BALL_ARM.radius[NEAR_HAND] - 0.01 - between).clamp(min=0).sum((-1, -2))
    n = q.shape[1]
    limits = ((q - UPPER + 0.02).clamp(min=0) + (LOWER + 0.02 - q).clamp(min=0)).sum((1, 2)) / n
    step = q[:, 1:] - q[:, :-1]
    bend = step[:, 1:] - step[:, :-1]
    return 60 * (close + table + itself).mean(1) + 20 * limits + 0.35 * torch.linalg.norm(step, dim=-1).sum(1) \
        + 0.0015 * (bend ** 2).sum((1, 2)) * n ** 3 / 24


# --- problems to practise on -----------------------------------------------------------------------

def poses(count, seed, real):
    """Collision-free arm poses with the gripper pointing down, 9 to 40 cm high, over the whole table."""
    rng, out = np.random.default_rng(seed), []
    while len(out) < count:
        x, y, a = rng.uniform(.28, .58), rng.uniform(-.42, .42), rng.uniform(-.8, .8)
        z = rng.choice([.17, rng.uniform(.09, .40), rng.uniform(.12, .22)])
        turn = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
        q = ARM.inverse(np.array([x, y, z]), turn @ DOWN, HOME)
        if q is not None and abs(q[3]) < 0.8 and real.is_free(q):
            out.append(q)
    out[:max(1, count // 60)] = [HOME] * max(1, count // 60)
    return torch.tensor(np.array(out), dtype=torch.float32)


def problems(bank, count, rng):
    """Random starts, goals and 1 to 7 things on the table. Returns fewer than asked: unfair ones are left out."""
    def rand(*shape):
        return torch.rand(*shape, generator=rng)
    start, goal = bank[torch.randint(len(bank), (count,), generator=rng)], bank[torch.randint(len(bank), (count,), generator=rng)]
    carrying, m = rand(count) < 0.4, MOST_BOXES
    boxes = torch.stack([.26 + .36 * rand(count, m), -.42 + .84 * rand(count, m), (rand(count, m) - .5) * math.pi,
                         .02 + .06 * rand(count, m), .02 + .06 * rand(count, m), .05 + .55 * rand(count, m),
                         torch.zeros(count, m)], -1)
    kind = rand(count, m)
    cube, wall, bar = kind < .30, (kind > .30) & (kind < .50), (kind > .50) & (kind < .62)     # the rest: any box
    half = CUBE_SIZE / 2
    boxes[..., 3:6] = torch.where(cube[..., None], torch.tensor([half, half, CUBE_SIZE]), boxes[..., 3:6])
    boxes[..., 3:6] = torch.where(wall[..., None], torch.tensor([WALL_SIZE[0] / 2, WALL_SIZE[1] / 2, WALL_SIZE[2]]),
                                  boxes[..., 3:6])
    usual = torch.tensor(list(WALLS.values()), dtype=torch.float32)[torch.randint(len(WALLS), (count, m), generator=rng)]
    in_place = wall & (rand(count, m) < .5)                     # half of the walls stand where "add a wall" puts them
    boxes[..., :2] = torch.where(in_place[..., None], usual, boxes[..., :2])
    boxes[..., 2] = torch.where(in_place, torch.zeros(()), boxes[..., 2])
    # Most other things stand close to the direct path. Otherwise the problems are too easy.
    between = start[:, None] + (goal - start)[:, None] * (.2 + .6 * rand(count, m, 1))
    tool = BALL_ARM(between)[1]
    near = (rand(count, m) < .7) & ~cube & ~in_place
    boxes[..., :2] = torch.where(near[..., None], tool[..., :2] + .04 * torch.randn(count, m, 2, generator=rng), boxes[..., :2])
    height = (tool[..., 2] - TABLE_TOP - .06 + .36 * rand(count, m)).clamp(.08, .62)
    boxes[..., 5] = torch.where(near & ~wall, height, boxes[..., 5])
    boxes[..., 3] = torch.where(bar, .08 + .12 * rand(count, m), boxes[..., 3])                 # a bar hangs in the air
    boxes[..., 4] = torch.where(bar, torch.tensor(.02), boxes[..., 4])
    boxes[..., 5] = torch.where(bar, torch.tensor(.04), boxes[..., 5])
    boxes[..., 6] = torch.where(bar, (tool[..., 2] - TABLE_TOP + .02 + .14 * rand(count, m)).clamp(.16, .55), boxes[..., 6])
    there = (torch.arange(m)[None] < torch.randint(1, m + 1, (count,), generator=rng)[:, None]).float()
    there = there * (torch.linalg.norm(boxes[..., :2], dim=-1) > .20)                           # not inside the arm's base
    gap = box_distance(BALL_ARM(torch.stack([start, goal], 1))[0], boxes, there, carrying).amin((1, 2))
    fair = (gap > .02) & ((start - goal).norm(dim=1) > .3) & (there.sum(1) > 0)
    return [t[fair] for t in (start, goal, boxes, there, carrying)]
