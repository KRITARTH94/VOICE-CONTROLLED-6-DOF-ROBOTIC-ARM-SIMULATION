"""The second scripted demo: about 4 minutes of free sentences in Hindi, English and a mix of both.

Start it with:  ./run_demo.sh --scripted
It shows free commands, a correction that is learned on the spot, a command that you make up, the planning
network going around a wall, a taught movement that adapts by itself, and learning to push. After each sentence the
answer and the scene are compared with what should have happened, and it ends with an error if anything went wrong.
"""
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scripted_demo import run                                   # noqa: E402
from voice_arm.gazebo import add_obstacle, remove_model         # noqa: E402
from voice_arm.objects import OBSTACLE             # noqa: E402


def close_to(demo, name, thing, wanted, limit=10):
    time.sleep(0.5)
    error = 1000 * np.linalg.norm(demo.table.position(thing)[:len(wanted)] - wanted)
    demo.note(name, error <= limit, f'{error:.1f} mm off')


def play(demo):
    demo.title('Free sentences: English, Hindi and mixed')
    demo.say('could you please stand up', 'I am at upright')
    demo.say('घर जाओ', 'मैं घर आ गया')
    demo.say('haath ko das centimetre left le jao aur phir wapas right das centimetre', 'हो गया')
    demo.say('draw a small star', 'That was a star')
    demo.say('thoda jaldi karo', 'रफ़्तार')
    demo.say('laal dibbe ko neele dibbe ke peeche rakho', 'वहाँ')
    blue = demo.table.position('blue_cube')
    close_to(demo, 'the red cube stands behind the blue one', 'red_cube', [demo.table.position('red_cube')[0], blue[1]])
    demo.say('where is the red cube', 'The red cube is')
    demo.say('swap the red and the green cube', 'have changed places')

    demo.title('It asks before it does only half, and refuses what is not safe')
    demo.say('pick up the cube', 'Which cube')
    demo.say('hat 60 centimetre neeche karo', '')
    demo.say('how is the weather today', 'did not understand')

    demo.title('A correction that it learns on the spot')
    demo.say('snag the crimson cube', '')
    demo.say('pick up the red cube', "Should 'snag the crimson cube' mean")
    demo.say('yes', 'I learned that')
    demo.say('put it on the left', 'on the table')
    demo.say('please snag the crimson one', 'I have the red cube')
    demo.say('beech mein rakh do', 'रख दिया')

    demo.title('A command that you make up')
    demo.say('when I say tidy up, go home and then open the gripper', 'tidy up means')
    demo.say('tidy up', 'I am at home')

    demo.title('A wall, and the way around it')
    demo.say('move right 20 cm', 'Moved')
    demo.say('baayi taraf deewar lagao', 'दीवार')
    demo.say('neela dibba uthao', 'उठा लिया')
    demo.say('put it on the right', 'on the table')
    demo.say('deewar hatao', 'दीवार')

    demo.title('A taught movement goes around the box by itself')
    demo.say('go home', 'I am at home')
    demo.say('learn twirl', 'Show me twirl')
    demo.say('move right 20 cm then move left 20 cm', 'Moved. Moved.')
    demo.say('save it', 'I learned twirl')
    demo.say('do twirl', 'That was twirl')
    demo.say('aur bada', 'रखूँ')
    demo.say('haan', 'ऐसे ही')

    demo.title('Learning to push the box, which is too wide for the hand')
    demo.say('go home', 'I am at home')
    add_obstacle(0.35, 0.08)
    time.sleep(1.5)
    before = demo.table.position(OBSTACLE)
    demo.say('push the box 12 cm to the right', 'I pushed it')
    close_to(demo, 'the box is where it should be', OBSTACLE, [before[0], before[1] - 0.12], limit=15)
    demo.say('practise pushing', 'pushes')

    demo.title('Stop')
    demo.replies_seen.clear()
    demo.typed('seedhe khade ho jao')
    time.sleep(1.0)
    demo.typed('ruko')
    demo.finish('ruko', 'ठीक है')
    remove_model(OBSTACLE)
    demo.say('go home', 'I am at home')


if __name__ == '__main__':
    run(play, 'demo with free sentences')
