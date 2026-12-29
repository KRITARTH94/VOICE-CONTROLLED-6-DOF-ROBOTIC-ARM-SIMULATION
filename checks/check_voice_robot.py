"""Phase 5 check with the simulated arm: sentences in, movement out.

Starts its own voice node without microphone and sound. Needs a running simulation.
"""
import atexit
import os
import signal
import subprocess
import tempfile
import time

import numpy as np
import rclpy
from std_msgs.msg import String

from probe import Probe, finish
from voice_arm.arm_client import ArmClient
from voice_arm.kinematics import ArmKinematics
from voice_arm.pick_place import PLACES

rclpy.init()
p = Probe()
p.wait_ready()
arm, model = ArmClient(p), ArmKinematics()
arm.wait_ready()
arm.send('set_speed', values=[0.8])
arm.send('go_to_pose', 'home')

replies = []
p.create_subscription(String, '/voice/reply', lambda m: replies.append(m.data), 10)
out = p.create_publisher(String, '/voice/text', 10)
voice = subprocess.Popen(['ros2', 'run', 'voice_arm', 'voice_node', '--no-mic', '--quiet'],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, start_new_session=True)


def close_voice():
    if voice.poll() is None:
        os.killpg(voice.pid, signal.SIGKILL)
        voice.wait()


atexit.register(close_voice)        # also after a crash: two voice nodes would both answer
p.at_end.append(close_voice)
while out.get_subscription_count() == 0 or p.count_publishers('/voice/reply') == 0:
    time.sleep(0.1)
time.sleep(0.5)
if out.get_subscription_count() != 1:
    raise SystemExit('Another voice node is running. Close it first.')
results = []


def say(sentence, answers=1, timeout=60):
    """Send a sentence and wait for the replies. Returns them."""
    replies.clear()
    out.publish(String(data=sentence))
    end = time.time() + timeout
    while len(replies) < answers and time.time() < end:
        time.sleep(0.02)
    p.sleep(0.15)
    return list(replies)


def tcp():
    return model.tcp(p.q())[0]


def refused(sentence):
    before = p.q()
    answer = say(sentence, timeout=8)
    p.sleep(0.3)
    still = np.abs(p.q() - before).max() < 1e-3
    results.append((f'refuses "{sentence}"', still and bool(answer), f'says "{" ".join(answer)}"'))


start = tcp()
say('move left ten centimetres')
error = 1000 * np.linalg.norm(tcp() - start - [0, 0.10, 0])
results.append(('move left ten centimetres', error < 2, f'error {error:.2f} mm'))

start = p.q()
say('turn the base right twenty degrees')
error = np.abs(p.q() - start - [-np.radians(20), 0, 0, 0, 0, 0]).max()
results.append(('turn the base right twenty degrees', error < 0.005, f'error {error:.4f} rad'))

for sentence in ('what is the weather today', 'move left ten', 'pick up the yellow cube', 'move forward ninety centimetres',
                 'move down thirty eight centimetres', 'put it down on the left', 'turn the wrist down ninety degrees'):
    refused(sentence)

say('pick up the red cube then put it down on the left', answers=2)
p.sleep(0.2)
error = 1000 * np.linalg.norm(p.objects['red_cube'][:2] - PLACES['left'])
results.append(('pick up ... then put it down on the left', error < 10, f'{error:.2f} mm from the place'))

# stop during a motion, with another command waiting
say('go home')
replies.clear()
out.publish(String(data='stand up then open the gripper'))
out.publish(String(data='move left'))
before = p.q()
while np.abs(p.q() - before).max() < 0.2:
    time.sleep(0.01)
out.publish(String(data='stop'))
asked = p.now()
while max(abs(v) for v in p.velocities.values()) > 0.01:
    time.sleep(0.005)
rest = p.now() - asked
halted = p.q()
p.sleep(2.0)
moved = np.abs(p.q() - halted).max()
results.append(('stop during a motion', rest < 0.5 and moved < 0.005 and replies == ['Okay.'],
                f'at rest after {rest:.2f} s, moved {moved:.4f} rad in the next 2 s, replies {replies}'))

# a computer voice (Whisper can't follow it, Vosk can), through the speech engine and all the way to the arm
close_voice()
with tempfile.TemporaryDirectory() as folder:
    path = os.path.join(folder, 'left.wav')
    subprocess.run(['espeak-ng', '-v', 'en-us', '-s', '145', '-w', path, 'move left ten centimeters'], check=True)
    start = tcp()
    subprocess.run(['ros2', 'run', 'voice_arm', 'voice_node', '--quiet', '--engine', 'vosk', '--wav', path], timeout=40,
                   stdout=subprocess.DEVNULL, check=False)
p.sleep(0.2)
error = 1000 * np.linalg.norm(tcp() - start - [0, 0.10, 0])
results.append(('WAV file "move left ten centimeters"', error < 2, f'error {error:.2f} mm'))
finish(p, results)
