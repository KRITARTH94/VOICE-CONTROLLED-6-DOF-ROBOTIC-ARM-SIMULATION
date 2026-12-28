"""A helper node for the fast sensor messages (joints, objects, clock), with a thread of its own.

The main node of a program handles requests with several threads, so that "stop" gets through while a
motion runs. ROS does a lot of work per message for such a node: with the 100 joint messages a second
on it, the motion node kept a whole CPU core busy, and "stop" had to wait its turn.
"""
import threading

from rclpy.executors import ExternalShutdownException, SingleThreadedExecutor
from rclpy.node import Node
from rclpy.parameter import Parameter


class Listener(Node):
    def __init__(self, name):
        super().__init__(name, parameter_overrides=[Parameter('use_sim_time', value=True)])

    def start(self):
        """Call this after all subscriptions have been made."""
        self._executor = SingleThreadedExecutor()
        self._executor.add_node(self)
        threading.Thread(target=self._spin, daemon=True).start()

    def _spin(self):
        try:
            self._executor.spin()
        except ExternalShutdownException:
            pass
