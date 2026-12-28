"""Phase 6 check, part 4: learning by typed sentences, the drag handle and stop.

Sentences go through the same parser as speech. Needs the simulation with skills:=false.
"""
import atexit
import os
import shutil
import signal
import subprocess
import tempfile
import time

import numpy as np
import rclpy
from scipy.spatial.transform import Rotation
from std_msgs.msg import String
from visualization_msgs.msg import InteractiveMarkerFeedback

from probe import Probe, SkillNodeProcess, finish, save_rows
from voice_arm.arm_client import ArmClient
from voice_arm.kinematics import ArmKinematics
from voice_arm.skill_store import SkillStore

rclpy.init()
p = Probe()
p.wait_ready()
arm, model = ArmClient(p), ArmKinematics()
arm.wait_ready()
folder = tempfile.mkdtemp(prefix='voice_arm_skills_')
node = SkillNodeProcess(p, folder)
replies = []


class Report(list):
    """Shows every result at once, because this check takes about two minutes."""

    def append(self, result):
        print('...', result[0], 'ok' if result[1] else 'FAILED', flush=True)
        super().append(result)


results = Report()
p.create_subscription(String, '/voice/reply', lambda m: replies.append(m.data), 10)
out = p.create_publisher(String, '/voice/text', 10)
drag = p.create_publisher(InteractiveMarkerFeedback, '/drag/feedback', 10)
programs = [subprocess.Popen(['ros2', 'run', 'voice_arm', *args], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            for args in (['voice_node', '--no-mic', '--quiet'], ['drag_marker'])]


def close_programs():
    for program in programs:
        if program.poll() is None:
            os.killpg(program.pid, signal.SIGKILL)
            program.wait()


atexit.register(close_programs)
p.at_end.append(close_programs)
while not (out.get_subscription_count() and drag.get_subscription_count() and p.count_publishers('/voice/reply')):
    time.sleep(0.1)
time.sleep(1.0)


def say(sentence, answers=1, timeout=40):
    replies.clear()
    out.publish(String(data=sentence))
    end = time.time() + timeout
    while len(replies) < answers and time.time() < end:
        time.sleep(0.02)
    p.sleep(0.1)
    return ' '.join(replies)


def tcp():
    return model.tcp(p.q())[0]


# teach by voice commands, repeat, adapt and practise
arm.send('set_speed', values=[1.0])
say('go home')
talk = [say(s) for s in ('learn wave', 'move left fifteen centimetres', 'move right twenty centimetres', 'save it')]
taught_end = tcp()
say('go home')
talk.append(say('do wave'))
error = 1000 * np.linalg.norm(tcp() - taught_end)
results.append(('teach and repeat by typed sentences', error < 5, f'{error:.2f} mm from the taught end; {talk}'))
answer = say('do wave at the red cube')
error = 1000 * np.linalg.norm(tcp() - p.objects['red_cube'] - [0, 0, 0.10])
results.append(('"do wave at the red cube"', error < 5, f'{error:.2f} mm; "{answer}"'))
began = time.time()
answer = say('practise wave')
skill = SkillStore(folder).load('wave')
swing = np.ptp(model.frames(skill.current.path(100))[0]['tcp'][0][:, 1])
results.append(('"practise wave" keeps the wave', len(skill.versions) == 2 and swing > 0.15,
                f'"{answer}" after {time.time() - began:.1f} s, still {100 * swing:.0f} cm wide (taught 20)'))

# teach with the drag handle: the same messages that RViz sends when the mouse lets go
say('go home')
say('learn reach')
_, turn = model.tcp(p.q())
goal = tcp() + [0.05, 0.12, -0.08]
message = InteractiveMarkerFeedback(marker_name='tool', event_type=InteractiveMarkerFeedback.MOUSE_UP)
message.header.frame_id = 'world'
message.pose.position.x, message.pose.position.y, message.pose.position.z = goal
quaternion = Rotation.from_matrix(turn).as_quat()
(message.pose.orientation.x, message.pose.orientation.y,
 message.pose.orientation.z, message.pose.orientation.w) = quaternion
drag.publish(message)
end = time.time() + 20
while np.linalg.norm(tcp() - goal) > 0.001 and time.time() < end:
    time.sleep(0.05)
p.sleep(0.3)
error = 1000 * np.linalg.norm(tcp() - goal)
say('save it')
say('go home')
say('do reach')
again = 1000 * np.linalg.norm(tcp() - goal)
results.append(('teach with the drag handle', error < 2 and again < 2,
                f'dragged to {error:.2f} mm, repeated to {again:.2f} mm'))

# stop in the middle of a skill, five times; the slowest one counts
rests, moved, wrong = [], 0.0, []
for i in range(5):
    say('go home')
    replies.clear()
    before = p.q()
    p.speeds = []
    out.publish(String(data='do wave'))
    while np.abs(p.q() - before).max() < 0.10 + 0.02 * i:
        time.sleep(0.005)
    asked = p.now()
    out.publish(String(data='stop'))
    p.sleep(1.0)
    halted = p.q()
    p.sleep(0.5)
    moved = max(moved, np.abs(p.q() - halted).max())
    rests.append(max(t for t, speed in p.speeds if speed > 0.01) - asked)
    if replies != ['Okay.']:
        wrong.append(list(replies))
p.speeds = None
save_rows('stop_skill.csv', ['run', 'time_to_rest_s'], [[i + 1, round(r, 3)] for i, r in enumerate(rests)])
results.append(('stop during a skill, 5 times', max(rests) < 0.5 and moved < 0.001 and not wrong,
                f'at rest after {min(rests):.2f} to {max(rests):.2f} s, then moved {moved:.4f} rad {wrong or ""}'))
answer = say('go home')
results.append(('ready again after stop', 'home' in answer, f'"{answer}"'))
close_programs()
node.close()
shutil.rmtree(folder)           # made by this check
finish(p, results)
