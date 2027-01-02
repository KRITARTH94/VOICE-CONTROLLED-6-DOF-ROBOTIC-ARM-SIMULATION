"""How other programs talk to the motion node and to the skill node (both use the same action)."""
import threading

from rclpy.action import ActionClient
from std_srvs.srv import Trigger
from trajectory_msgs.msg import JointTrajectory
from voice_arm_interfaces.action import ArmCommand


class ArmClient:
    """The node that owns this client must be spinning in another thread."""

    def __init__(self, node, prefix='/arm'):
        self.actions = ActionClient(node, ArmCommand, f'{prefix}/command')
        self.stopper = node.create_client(Trigger, f'{prefix}/stop')

    def wait_ready(self, timeout=60):
        return self.actions.wait_for_server(timeout) and self.stopper.wait_for_service(timeout)

    def send(self, command, target='', values=(), trajectory=None, pace=''):
        """Send one command and wait for its end. Returns (success, message)."""
        goal = ArmCommand.Goal(command=command, target=target, values=[float(v) for v in values], pace=pace,
                               trajectory=trajectory or JointTrajectory())
        # The answer "accepted" comes at once. If not, the other node has just died.
        handle = wait_for(self.actions.send_goal_async(goal), timeout=30)
        result = wait_for(handle.get_result_async()).result
        return result.success, result.message

    def stop(self):
        """Interrupt the arm now. Doesn't wait."""
        return self.stopper.call_async(Trigger.Request())


def wait_for(future, timeout=600):
    done = threading.Event()
    future.add_done_callback(lambda _: done.set())
    if not done.wait(timeout):
        raise TimeoutError('the motion node did not answer')
    return future.result()
