"""The first scripted demo: about 3 minutes of typed commands, so it also works without a microphone.

Start it with:  ./run_demo.sh --basics       (./run_demo.sh --scripted shows free sentences and learning)
Every sentence goes through the same parser as speech. After each one the demo compares the answer
and the scene with what should have happened, and it ends with an error if anything went wrong.
"""
import argparse
import os
import sys
import threading
import time

import numpy as np
import rclpy
from rclpy.executors import SingleThreadedExecutor

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'checks'))
from report import report                                       # noqa: E402
from voice_arm.gazebo import add_obstacle, remove_model         # noqa: E402
from voice_arm.objects import OBSTACLE                          # noqa: E402
from voice_arm.pick_place import PLACES                         # noqa: E402
from voice_arm.table import Table                               # noqa: E402
from voice_arm.voice_node import VoiceNode                      # noqa: E402


class Demo(VoiceNode):
    def __init__(self, speak):
        super().__init__(speak, think=False)        # without the language model, so that it is the same every time
        self.replies_seen, self.steps = [], []
        self.table = Table(self)

    def reply(self, text):
        self.replies_seen.append(text)
        super().reply(text)

    def title(self, text):
        print(f'\n== {text} ==', flush=True)

    def say(self, sentence, expect):
        """Type a sentence, wait until it is done and look for the expected words in the answer."""
        self.replies_seen.clear()
        self.typed(sentence)
        self.finish(sentence, expect)

    def finish(self, sentence, expect):
        done = self.assistant.wait_idle(120)
        while self.speaker.speaking:
            time.sleep(0.05)
        answer = ' '.join(self.replies_seen)
        self.note(sentence, done and expect in answer, f'said "{answer}", expected "{expect}"')

    def note(self, name, passed, detail):
        self.steps.append((name, passed, detail))
        if not passed:
            print(f'  !! {name}: {detail}', flush=True)

    def cube_is_at(self, cube, place):
        time.sleep(0.5)
        error = 1000 * np.linalg.norm(self.table.position(cube)[:2] - PLACES[place])
        self.note(f'{cube} lies {place}', error < 10, f'{error:.1f} mm off')


def play(demo):
    demo.title('Poses, straight lines and single joints')
    demo.say('stand up', 'I am at upright')
    demo.say('go home', 'I am at home')
    demo.say('move left ten centimetres then move right ten centimetres', 'Moved. Moved.')
    demo.say('turn the base left thirty degrees', 'Turned')
    demo.say('go home', 'I am at home')

    demo.title('It refuses what it cannot do safely')
    demo.say('move down thirty eight centimetres', 'hit the table')
    demo.say('pick up the yellow cube', 'do not have a yellow cube')

    demo.title('Pick and place')
    demo.say('faster', 'Speed')
    demo.say('pick up the red cube then put it down on the left', 'on the table')
    demo.cube_is_at('red_cube', 'left')
    demo.say('pick up the green cube then put it down in the middle', 'on the table')
    demo.cube_is_at('green_cube', 'middle')

    demo.title('Teach a movement once, then repeat it and adapt it')
    demo.say('go home', 'I am at home')
    demo.say('move left twenty centimetres then move down fifteen centimetres', 'Moved. Moved.')
    demo.say('move forward five centimetres', 'Moved')
    demo.say('learn sweep', 'Show me sweep')
    demo.say('move right forty centimetres', 'Moved')
    demo.say('save it', 'I learned sweep')
    demo.say('do sweep', 'That was sweep')
    demo.say('do sweep at the blue cube', 'That was sweep')

    demo.title('Something is in the way: it finds its own way around')
    demo.say('go home', 'I am at home')
    add_obstacle(0.45, 0.0)
    time.sleep(2)
    box = demo.table.position(OBSTACLE)
    demo.say('do sweep', 'around what is in the way')
    demo.say('practise sweep', 'I got better')
    demo.say('do sweep', 'That was sweep')
    time.sleep(0.5)
    moved = 1000 * np.linalg.norm(demo.table.position(OBSTACLE) - box)
    demo.note('box still stands', moved < 2, f'it moved {moved:.3f} mm')
    print(f'  (the box moved {moved:.3f} mm)', flush=True)

    demo.title('Stop')
    demo.replies_seen.clear()
    demo.typed('stand up')
    time.sleep(1.5)
    demo.typed('stop')
    demo.finish('stop', 'Okay.')
    remove_model(OBSTACLE)
    demo.say('go home', 'I am at home')


def run(play, name):
    options = argparse.ArgumentParser()
    options.add_argument('--quiet', action='store_true', help='no spoken replies')
    args = options.parse_args()
    rclpy.init()
    demo = Demo(speak=not args.quiet)
    executor = SingleThreadedExecutor()
    executor.add_node(demo)
    threading.Thread(target=executor.spin, daemon=True).start()
    while not demo.table.poses:
        time.sleep(0.1)
    began = time.time()
    try:
        play(demo)
    except Exception as error:
        demo.note('the demo itself', False, repr(error))
    good = sum(passed for _, passed, _ in demo.steps)
    wrong = '; '.join(f'{name}: {detail}' for name, passed, detail in demo.steps if not passed)
    print()
    code = report([(name, good == len(demo.steps), f'{good} of {len(demo.steps)} steps right in '
                    f'{time.time() - began:.0f} s. {wrong}')])
    os._exit(code)          # the audio and ROS threads don't need a long goodbye


if __name__ == '__main__':
    run(play, 'scripted demo')
