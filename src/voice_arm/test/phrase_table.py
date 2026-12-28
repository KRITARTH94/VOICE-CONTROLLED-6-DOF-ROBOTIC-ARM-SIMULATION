"""What the arm should understand. None means: refuse, and don't move."""
from math import radians

from voice_arm.commands import Command as C


def move(x=0.0, y=0.0, z=0.0):
    return C('move_by', '', (x, y, z))


def turn(joint, degrees):
    return C('move_joint', f'joint_{joint}', (round(radians(degrees), 6),))


HOME, UP, STOP = C('go_to_pose', 'home'), C('go_to_pose', 'upright'), C('stop')
OPEN, CLOSE = C('gripper', 'open'), C('gripper', 'close')
RED, GREEN, BLUE = (C('pick', f'{c}_cube') for c in ('red', 'green', 'blue'))

PHRASES = [
    # poses
    ('go home', [HOME]), ('Go to the home position, please.', [HOME]), ('stand up', [UP]),
    # straight moves
    ('move left', [move(y=0.05)]), ('move left ten centimetres', [move(y=0.10)]),
    ('move right twenty five centimeters', [move(y=-0.25)]), ('move forward 8 cm', [move(x=0.08)]),
    ('move back five centimetres', [move(x=-0.05)]), ('go up twelve centimetres', [move(z=0.12)]),
    ('move down two point five centimetres', [move(z=-0.025)]), ('move up 30mm', [move(z=0.03)]),
    ('move to the right by three centimetres', [move(y=-0.03)]),
    ('move down one centimetre', [move(z=-0.01)]), ('robot move forward', [move(x=0.05)]),
    # single joints
    ('turn the base left thirty degrees', [turn(1, 30)]), ('turn the base right', [turn(1, -10)]),
    ('turn the shoulder up ten degrees', [turn(2, -10)]), ('turn the elbow down 15 degrees', [turn(3, 15)]),
    ('rotate the forearm left forty five degrees', [turn(4, -45)]),
    ('turn the wrist up five degrees', [turn(5, -5)]), ('turn the hand right ninety degrees', [turn(6, 90)]),
    ('turn joint one left twenty degrees', [turn(1, 20)]),
    ('turn the base left one hundred and twenty degrees', [turn(1, 120)]),
    # gripper
    ('open the gripper', [OPEN]), ('close the gripper', [CLOSE]), ('open the hand', [OPEN]), ('close', [CLOSE]),
    # cubes
    ('pick up the red cube', [RED]), ('pick up the green cube', [GREEN]), ('grab the blue block', [BLUE]),
    ('pick the red cube up', [RED]), ('put it down', [C('place')]),
    ('put it down on the left', [C('place', 'left')]), ('put it down on the right', [C('place', 'right')]),
    ('put it down in the middle', [C('place', 'middle')]),
    # speed and stop
    ('faster', [C('set_speed', 'faster')]), ('go slower', [C('set_speed', 'slower')]),
    ('stop', [STOP]), ('stop stop stop', [STOP]), ('please stop now', [STOP]),
    ('move left then stop', [STOP]), ("don't stop", [STOP]),
    # learning
    ('learn wave', [C('learn', 'wave')]), ('save it', [C('save')]), ('forget it', [C('forget')]),
    ('do wave', [C('do', 'wave')]), ('do circle at the blue cube', [C('do', 'circle', ('blue_cube',))]),
    ('practise wave', [C('practise', 'wave')]), ('practice dance', [C('practise', 'dance')]),
    # two commands
    ('pick up the red cube then put it down on the right', [RED, C('place', 'right')]),
    ('go home and then open the gripper', [HOME, OPEN]),
    ('move up ten centimetres then move left', [move(z=0.10), move(y=0.05)]),
    # nonsense and near-misses
    ('', None), ('hello there', None), ('what is the weather today', None), ('banana', None),
    ('[unk] left', None), ('left', None), ('ten centimetres', None), ('home sweet home', None),
    ('move', None), ('move left ten', None), ('move left ten degrees', None), ('move left many centimetres', None),
    ('move left zero centimetres', None), ('move left ten twenty centimetres', None), ('move sideways', None),
    ("don't move left", None), ('do not go home', None), ('never open the gripper', None),
    ('turn left', None), ('turn the base up', None), ('turn the shoulder left ten degrees', None),
    ('turn the base left thirty', None), ('turn the base left thirty centimetres', None),
    ('turn joint seven left ten degrees', None), ('open the door', None), ('close your eyes', None),
    ('pick up the cube', None), ('pick up the yellow cube', None), ('pick up the red ball', None),
    ('pick up the red green cube', None), ('put it down on the moon', None), ('learn', None),
    ('learn banana', None), ('do wave at the yellow cube', None), ('do the dishes', None),
    ('go home then', None), ('then go home', None), ('go home then banana', None),
    ('banana then go home', None), ('go home then stand up then go home', None),
    ('learn wave then save it', None), ('the red cube is nice', None), ('i went home', None),
]
