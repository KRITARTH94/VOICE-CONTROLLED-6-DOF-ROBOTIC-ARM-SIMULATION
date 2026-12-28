#!/usr/bin/env python3
"""Save one picture from the Gazebo camera: snapshot.py out.png (launch with camera:=true)."""
import sys

import matplotlib.image
import numpy as np
import rclpy
from rclpy.wait_for_message import wait_for_message
from sensor_msgs.msg import Image

rclpy.init()
node = rclpy.create_node('snapshot')
ok, msg = wait_for_message(Image, node, '/camera', time_to_wait=20)
if not ok:
    raise SystemExit('no picture arrived; was the simulation started with camera:=true?')
matplotlib.image.imsave(sys.argv[1], np.frombuffer(msg.data, np.uint8).reshape(msg.height, msg.width, 3))
print('saved', sys.argv[1])
rclpy.shutdown()
