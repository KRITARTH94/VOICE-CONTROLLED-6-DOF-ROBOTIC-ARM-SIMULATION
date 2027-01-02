"""The path network against RRTConnect in Gazebo: 24 scenes with a blocked direct way, and 10 with a cube in the hand.

    python checks/check_path_gazebo.py [number of scenes]
Every path comes from the motion node, so MoveIt checks it before the arm moves.
"""
import json
import os
import sys
import tempfile

import numpy as np
import rclpy
from trajectory_msgs.msg import JointTrajectory

from probe import finish, Probe, save_rows
from voice_arm.arm_client import ArmClient
from voice_arm.gazebo import add_obstacle, add_wall, remove_model
from voice_arm.kinematics import ArmKinematics
from voice_arm.objects import CUBES, OBSTACLE, WALLS
from voice_arm.path_net import NET_FILE
from voice_arm.pick_place import HOVER_Z, PLACES

ROOT = os.environ['VOICE_ARM_DIR']
SPOTS = {**{name: (x, y) for name, (x, y, _) in CUBES.items()}, **PLACES}
# name: (network file, full speed where there is room)
WAYS = {'RRTConnect': ('', False), 'network': (NET_FILE, False), 'network, fast': (NET_FILE, True)}
CARRIED = 'red_cube'
MOST_SLIP = 5                   # mm in one movement. More means that it is not held firmly, or lost.


class Compare:
    def __init__(self):
        self.probe = Probe('compare')
        self.probe.wait_ready(60)
        self.arm, self.model, self.plans = ArmClient(self.probe), ArmKinematics(), []
        self.probe.create_subscription(JointTrajectory, '/arm/path', self.plans.append, 10)
        self.arm.wait_ready()

    def setting(self, network, fast):
        self.probe.set_parameter('/motion', 'path_network', network)
        self.probe.set_parameter('/motion', 'fast', fast)

    def build(self, scene):
        for name in [n for n in self.probe.objects if n in WALLS or n == OBSTACLE]:
            remove_model(name)
        self.probe.sleep(0.5)
        self.probe.objects.clear()
        for wall in scene['walls']:
            add_wall(wall)
        if scene['box']:
            add_obstacle(*scene['box'])
        self.probe.sleep(1.0)
        missing = set(scene['walls']) - set(self.probe.objects)
        if missing:
            raise SystemExit(f'{missing} did not appear')

    def over(self, spot):
        return self.arm.send('move_to', values=[*SPOTS[spot], HOVER_Z])

    def measure(self, goal, held=None):
        """One movement: done?, planner, seconds, mm the worst object moved, mm from the path, mm the cube slipped."""
        before = {n: p.copy() for n, p in self.probe.objects.items() if n != held}
        grip = self.in_hand(held)
        self.plans.clear()
        self.probe.log = []
        ok, message = self.over(goal)
        log, self.probe.log = self.probe.log, None
        self.probe.sleep(0.3)
        if not ok or not self.plans:
            return ok, message, np.nan, np.nan, np.nan, np.nan
        when, q = np.array([t for t, _ in log]), np.array([a for _, a in log])
        moving = np.where(np.abs(np.diff(q, axis=0)).max(axis=1) > 2e-4)[0]
        seconds = when[moving[-1] + 1] - when[moving[0]]
        shifted = max(1000 * np.linalg.norm(self.probe.objects[n] - p) for n, p in before.items())
        planned = self.tool([p.positions for p in self.plans[-1].points])
        off = 1000 * max(self.to_line(p, planned) for p in self.tool(q))
        slipped = 1000 * np.linalg.norm(self.in_hand(held) - grip) if held else 0.0
        return ok, self.plans[-1].header.frame_id, seconds, shifted, off, slipped

    def tool(self, q):
        return self.model.frames(np.array(q))[0]['tcp'][0]

    @staticmethod
    def to_line(p, line):
        a, d = line[:-1], np.diff(line, axis=0)
        part = np.clip(((p - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
        return np.linalg.norm(a + part[:, None] * d - p, axis=1).min()

    def in_hand(self, held):
        if held is None:
            return None
        position, turn = self.model.tcp(self.probe.q())
        return turn.T @ (self.probe.objects[held] - position)


def random_network():
    """The same network with random weights."""
    rng, weights = np.random.default_rng(0), dict(np.load(NET_FILE))
    file = os.path.join(tempfile.mkdtemp(), 'random.npz')
    np.savez(file, **{k: v if k == 'wrist' else rng.normal(size=v.shape) * v.std() for k, v in weights.items()})
    return file


def main():
    rclpy.init()
    c = Compare()
    with open(os.path.join(ROOT, 'data', 'test', 'path_scenes.json')) as f:
        scenes = json.load(f)[:int(sys.argv[1]) if len(sys.argv) > 1 else None]
    c.arm.send('set_speed', values=[0.5])
    rows = []

    def run(number, scene, way, held=None):
        c.setting(NET_FILE, True)
        c.over(scene['start'])
        c.setting(*way_settings[way])
        row = c.measure(scene['goal'], held)
        rows.append([way + (', carrying' if held else ''), number, scene['start'], scene['goal'], row[0], row[1],
                     *(round(float(v), 3) for v in row[2:])])
        print(rows[-1], flush=True)

    way_settings = {**WAYS, 'random weights': (random_network(), False)}
    for number, scene in enumerate(scenes):
        c.arm.send('go_to_pose', 'home')
        c.build(scene)
        for way in [*WAYS, *(['random weights'] if number < 6 else [])]:
            run(number, scene, way)
    # The same walls and boxes with a cube in the hand, taken anew for each scene.
    def empty_table():
        c.setting(NET_FILE, True)
        c.arm.send('go_to_pose', 'home')
        c.build({'walls': [], 'box': None})

    empty_table()
    free = [(i, s) for i, s in enumerate(scenes) if CARRIED not in (s['start'], s['goal'])][:10]
    for number, scene in free:
        print(c.arm.send('pick', CARRIED), c.arm.send('go_to_pose', 'home'))
        c.build(scene)
        for way in 'RRTConnect', 'network, fast':
            run(number, scene, way, CARRIED)
        empty_table()
        print(c.arm.send('place', values=SPOTS[CARRIED]))
    c.arm.send('go_to_pose', 'home')
    save_rows('path_gazebo.csv', ['way', 'scene', 'start', 'goal', 'done', 'planner', 'seconds', 'object_moved_mm',
                                  'off_path_mm', 'cube_slipped_mm'], rows)

    def column(way, i):
        return np.array([r[i] for r in rows if r[0] == way], float)

    def line(way):
        planners = [r[5] for r in rows if r[0] == way]
        who = ', '.join(f'{p} {planners.count(p)}' for p in sorted(set(planners)))
        return (f'{int(column(way, 4).sum())} of {len(planners)} done, median {np.nanmedian(column(way, 6)):.2f} s, objects moved '
                f'{np.nanmax(column(way, 7)):.2f} mm at most, {np.nanmax(column(way, 8)):.1f} mm from the path at most ({who})')

    def fine(way):
        return column(way, 4).all() and np.nanmax(column(way, 7)) <= 1

    share = np.median(column('network', 6)) / np.median(column('RRTConnect', 6))
    slip = np.nanmax(column('network, fast, carrying', 9))
    finish(c.probe, [
        ('RRTConnect, same speed', None, line('RRTConnect')),
        ('blocked scenes, network', fine('network'), line('network')),
        ('median time, share of RRTConnect', share <= 0.75, f'{100 * share:.0f}% (target 75%)'),
        ('blocked scenes, full speed where there is room', fine('network, fast'), line('network, fast')),
        ('carrying, RRTConnect', None, line('RRTConnect, carrying')),
        ('carrying a cube', fine('network, fast, carrying') and slip <= MOST_SLIP, f'{line("network, fast, carrying")}; the cube slipped {slip:.1f} mm at most'),
        ('random weights still arrive', fine('random weights'), line('random weights'))])


if __name__ == '__main__':
    main()
