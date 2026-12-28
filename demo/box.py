"""Stands the loose box for the learning demo on the table, or takes it away.

    python demo/box.py add          at x 0.45, y 0 (move the green cube away first)
    python demo/box.py add 0.5 0.1  somewhere else
    python demo/box.py remove
"""
import sys

import rclpy

from voice_arm.gazebo import add_obstacle, remove_model
from voice_arm.listener import Listener
from voice_arm.objects import OBSTACLE
from voice_arm.table import Table

if sys.argv[1:] == ['remove']:
    remove_model(OBSTACLE)
elif sys.argv[1:2] == ['add'] and len(sys.argv) in (2, 4):
    x, y = (float(v) for v in sys.argv[2:]) if len(sys.argv) == 4 else (0.45, 0.0)
    rclpy.init()
    node = Listener('box')
    table = Table(node)
    while rclpy.ok() and not table.poses:
        rclpy.spin_once(node, timeout_sec=0.2)
    there = table.blocked_by(x, y, clearance=0.09)
    if there:
        raise SystemExit(f'The {there.replace("_", " ")} is in that place. Move it first.')
    add_obstacle(x, y)
else:
    raise SystemExit(__doc__)
