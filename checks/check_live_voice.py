"""Part 1 check: the whole live chain, from sound to movement, with the simulated arm.

    python checks/check_live_voice.py            my recordings, if there are any
    python checks/check_live_voice.py --computer    computer voices
    --engine=NAME       another engine than the one in use, see ENGINES in speech.py

The sound is fed in at the speed of a real microphone. Measured: the time from the end of the speech to
the first movement, how fast a spoken "stop" works, and the speed of the simulation meanwhile.
"""
import collections
import os
import subprocess
import sys
import tempfile
import threading
import time

import numpy as np
import rclpy
from rclpy.executors import SingleThreadedExecutor

from check_understanding import expected
from probe import finish, Probe
from voice_arm.speech import RATE, read_wav
from voice_arm.voice_node import VoiceNode

BLOCK = RATE // 10
MOVING = 0.01           # rad/s
LIMIT = 3.0             # seconds from the end of the speech to the first movement
SENTENCES = [           # (voice, sentence, id of my recording, what should happen)
    ('en-us', 'Move up ten centimetres', 'en04', 'move_by 0 0 0.1'),
    ('hi', 'पाँच सेंटीमीटर पीछे जाओ', 'hi05', 'move_by -0.05 0 0'),
    ('en-us', 'Go home', 'en01', 'go_to_pose home'),
    ('hi', 'बेस को लेफ्ट में तीस डिग्री घुमाओ', 'mx09', 'move_joint joint_1 30'),
    ('hi', 'घर जाओ', 'hi01', 'go_to_pose home'),
    ('hi', 'लाल डिब्बा उठाओ', 'hi02', 'pick red_cube'),
]
STOPS = [('en-us', 'stop', 'en15'), ('hi', 'रुको', 'hi15')]


class PretendMicrophone:
    """Gives silence with a little noise, and whatever is played, 100 ms at a time."""

    def __init__(self):
        self.sound, self.due = collections.deque(), time.monotonic()
        self.noise = np.random.default_rng(0)
        self.spoken_until = None

    def play(self, samples):
        loud = np.flatnonzero(np.abs(samples) > 300)
        samples = samples[:loud[-1] + 1]        # so that the end of the array is the end of the speech
        self.spoken_until = None
        self.sound.extend(samples[i:i + BLOCK] for i in range(0, len(samples), BLOCK))

    def read(self):
        self.due = max(self.due + 0.1, time.monotonic() - 0.5)
        time.sleep(max(0, self.due - time.monotonic()))
        block = self.noise.normal(0, 5, BLOCK).astype(np.int16)
        if self.sound:
            part = self.sound.popleft()
            block[:len(part)] += part
            if not self.sound:
                self.spoken_until = time.monotonic()
        return block.tobytes()


def main():
    recordings = os.path.join(os.environ['VOICE_ARM_DIR'], 'recordings', 'sentences')
    mine = os.path.isdir(recordings) and '--computer' not in sys.argv
    rclpy.init()
    p = Probe()
    p.wait_ready()
    node = VoiceNode(speak=False)
    executor = SingleThreadedExecutor()
    executor.add_node(node)
    threading.Thread(target=executor.spin, daemon=True).start()
    microphone = PretendMicrophone()
    node.listen(microphone, next((a.split('=')[1] for a in sys.argv if a.startswith('--engine=')), None))
    accepted = []
    hear = node.assistant.hear
    node.assistant.hear = lambda text, sound=None: accepted.append(hear(text)) or accepted[-1]
    node.typed('go home')
    node.assistant.wait_idle(60)
    accepted.clear()

    folder = tempfile.mkdtemp()

    def sound_of(voice, sentence, name):
        if mine:
            return read_wav(os.path.join(recordings, name + '.wav'), 0)
        path = os.path.join(folder, name + '.wav')
        subprocess.run(['espeak-ng', '-v', voice, '-s', '135', '-w', path, sentence], check=True)
        return read_wav(path, 0)

    def speed():
        return max(abs(v) for v in p.velocities.values())

    def wait(condition, seconds):
        end = time.monotonic() + seconds
        while not condition() and time.monotonic() < end:
            time.sleep(0.005)
        return condition()

    def speak(*what):
        microphone.play(sound_of(*what))
        wait(lambda: microphone.spoken_until, 15)
        return microphone.spoken_until

    def at_rest():
        """Wait until nothing has moved for half a second. Otherwise the end of the last movement counts as the next one."""
        quiet = time.monotonic()
        end = quiet + 30
        while time.monotonic() - quiet < 0.5 and time.monotonic() < end:
            if speed() > MOVING or not node.assistant.idle():
                quiet = time.monotonic()
            time.sleep(0.005)

    began = time.monotonic(), p.now()
    delays, wrong = [], []
    for voice, sentence, name, wanted in SENTENCES:
        at_rest()
        accepted.clear()
        ended = speak(voice, sentence, name)
        if wait(lambda: accepted, 8) and wait(lambda: speed() > MOVING, 8):
            delays.append(time.monotonic() - ended)
            print(f'  {name}: moves after {delays[-1]:.2f} s', flush=True)
        node.assistant.wait_idle(60)
        if accepted != [expected(wanted)]:
            wrong.append(sentence)
    factor = (p.now() - began[1]) / (time.monotonic() - began[0])

    rests, stops, stop = [], [], node.assistant.stop
    node.assistant.stop = lambda *a, **k: (stops.append((time.monotonic(), speed())), stop(*a, **k))
    for what in STOPS:
        node.typed('stand up' if not rests else 'go home')
        moving = wait(lambda: speed() > 0.3, 10)
        accepted.clear()
        stops.clear()
        ended = speak(*what)
        if moving and wait(lambda: speed() < MOVING, 6) and wait(node.assistant.idle, 2):
            if stops and stops[0][1] > MOVING:          # it was still moving when the word was understood
                rests.append(time.monotonic() - ended)
            print(f'  {what[2]}: ' + (f'understood {stops[0][0] - ended:+.2f} s from the end of the word, at {stops[0][1]:.2f} rad/s' if stops else 'not heard'), flush=True)
    at_rest()
    for line in ('put it on the left', 'go home'):      # so that the next run finds an empty hand
        node.typed(line)
        node.assistant.wait_idle(60)
    kind = 'my recordings' if mine else 'computer voices'
    finish(p, [
        (f'spoken commands understood, {kind}', None, f'{len(SENTENCES) - len(wrong)} of {len(SENTENCES)}'
         + (f', not: {"; ".join(wrong)}' if wrong else '')),
        ('from the end of the speech to the first movement', bool(delays) and max(delays) <= LIMIT,
         f'{np.mean(delays) if delays else 0:.1f} s on average, longest {max(delays, default=0):.1f} s, {len(delays)} moved'),
        ('spoken stop', len(rests) == len(STOPS) and max(rests) < 1.5,
         f'at rest {" and ".join(f"{r:.1f} s" for r in rests)} after the word ("stop", "ruko")'),
        ('simulation speed while listening', factor >= 0.7, f'{factor:.2f} of real time')])


if __name__ == '__main__':
    main()
