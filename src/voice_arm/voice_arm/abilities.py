"""The one list of what the arm can do: data/abilities.json.

A plan is a list of steps, and a step is one ability with its details, for example
    {"do": "put_at", "cube": "red", "where": "left_of", "thing": "green", "cm": 10}
The classifier, the language model, the safety check, the help text and the README all use this list.
`to_command` turns a step into the Command for the robot, `to_step` goes back, and `check` refuses
every step that breaks the rules of the list.
"""
from functools import lru_cache
import json
from math import degrees, radians
import os

from .commands import Command, DIRECTIONS, JOINTS, Unclear
from .words import DATA

FILE = os.path.join(DATA, '..', 'abilities.json')
JOINT_IDS = {name: joint for name, (joint, _) in JOINTS.items() if not name.startswith('joint')}
THINGS = {'red': 'red_cube', 'green': 'green_cube', 'blue': 'blue_cube', 'held': '', 'wall': 'wall', 'box': 'obstacle'}
NAMES = {v: k for k, v in THINGS.items()}
# Steps whose command has the same name and whose details are simply the target.
TARGETS = {'pick': 'cube', 'point': 'thing', 'gripper': 'state', 'go': 'pose', 'speed': 'change', 'answer': 'about', 'refine': 'change'}
ACTIONS = {'go': 'go_to_pose', 'speed': 'set_speed', 'point': 'point_at'}
DOERS = {v: k for k, v in ACTIONS.items()}
SKILLS = ('learn', 'save', 'forget', 'do', 'practise')
NOT_MORE_THAN_ONCE = ('learn', 'save', 'forget', 'answer', 'help', 'set_speed', 'refine')


@lru_cache(maxsize=1)
def ability_list():
    with open(FILE, encoding='utf-8') as f:
        data = json.load(f)
    return {a['do']: a for a in data['abilities']}, data['once']


def schema(most_steps=6):
    """JSON schema of a whole plan. The language model can't write anything else."""
    abilities, once = ability_list()
    steps = [{'type': 'object', 'properties': {'do': {'const': name}, **a['details'], **once},
              'required': ['do', *a.get('needs', a['details'])], 'additionalProperties': False}
             for name, a in abilities.items()]
    return {'type': 'object', 'properties': {'steps': {'type': 'array', 'items': {'anyOf': steps}, 'minItems': 0, 'maxItems': most_steps}},
            'required': ['steps'], 'additionalProperties': False}


def check(step):
    """Raise Unclear if a step is not in the list or a detail breaks its rule."""
    abilities, once = ability_list()
    ability = abilities.get(step.get('do'))
    if ability is None:
        raise Unclear('I did not understand that. Please say it again.')
    rules = {**ability['details'], **once}
    for name in ability.get('needs', ability['details']):
        if name not in step:
            raise Unclear('I only heard half of that.')
    for name, value in step.items():
        if name == 'do':
            continue
        rule = rules.get(name)
        if rule is None or 'enum' in rule and value not in rule['enum'] or rule.get('type') == 'string' and not isinstance(value, str):
            raise Unclear('I did not understand that. Please say it again.')
        if 'minimum' in rule and (isinstance(value, bool) or not isinstance(value, (int, float))
                                  or not rule['minimum'] <= value <= rule['maximum']):
            raise Unclear(f'{value:g} is not possible there. I can do {rule["minimum"]:g} to {rule["maximum"]:g}.'
                          if isinstance(value, (int, float)) else 'I did not understand that. Please say it again.')
        if rule.get('type') == 'integer' and value != int(value):
            raise Unclear('I did not understand that. Please say it again.')
    return step


def to_command(step):
    """A step -> the Command for the robot. Raises Unclear if the step is not possible."""
    check(step)
    do, get = step['do'], step.get
    target, values = '', ()
    if do in TARGETS:
        target = get(TARGETS[do])
        target = THINGS[target] if do in ('pick', 'point') else f'where {THINGS[target]}' if do == 'answer' and target in THINGS else target
        if do == 'pick':
            target = f'{get("cube")}_cube'
    elif do == 'move':
        ways = [get('way'), *([get('also')] if get('also') else [])]
        offset = [sum(DIRECTIONS[w][i] for w in ways) for i in range(3)]
        if sum(map(abs, offset)) != len(ways) or max(map(abs, offset)) > 1:
            raise Unclear('One direction at a time, please.')
        do, values = 'move_by', tuple(round(get('cm') / 100 * o, 6) for o in offset)
    elif do == 'turn':
        signs = JOINTS[get('joint')][1]
        if get('way') not in signs:
            raise Unclear(f"The {get('joint')} can only turn {' or '.join(signs)}.")
        do, target, values = 'move_joint', JOINT_IDS[get('joint')], (round(signs[get('way')] * radians(get('degrees')), 6),)
    elif do == 'place':
        target = '' if get('where') == 'here' else get('where')
    elif do == 'stack':
        if get('top') == get('base'):
            raise Unclear('I can stack the red, green and blue cube.')
        target = f"{THINGS[get('top')]} {THINGS[get('base')]}".strip()
    elif do == 'put_at':
        if get('cube') == get('thing'):
            raise Unclear('Next to what? Say for example, next to the blue cube.')
        target = f"{THINGS[get('cube')]} {get('where')} {THINGS[get('thing')]}".strip()
        values = (round(get('cm') / 100, 6),) if get('cm') else ()
    elif do == 'swap':
        if get('one') == get('other'):
            raise Unclear('Which two cubes? For example, swap the red and the blue cube.')
        target = ' '.join(f'{c}_cube' for c in ('red', 'green', 'blue') if c in (get('one'), get('other')))
    elif do == 'push':
        target = f"{THINGS[get('thing')]} {get('way')}"
        values = (round(get('cm') / 100, 6),) if get('cm') else ()
    elif do == 'draw':
        target = get('shape') + (f" {get('size')}" if get('size') and not get('cm') else '')
        values = (round(get('cm') / 100, 6),) if get('cm') else ()
    elif do in ('wall_add', 'wall_remove'):
        do, target = 'wall', f"add {get('where')}" if do == 'wall_add' else 'remove'
    elif do == 'skill':
        do = get('action')
        if do in ('learn', 'do', 'practise') and not get('name'):
            raise Unclear('Which skill do you mean? For example, wave, dance or sweep.')
        target = get('name', '') if do in ('learn', 'do', 'practise') else ''
        values = (THINGS[get('thing')],) if get('thing') and do == 'do' else ()
    do = ACTIONS.get(do, do)
    times = int(get('times', 1))
    if times > 1 and do in NOT_MORE_THAN_ONCE:
        raise Unclear('I did not understand that. Please say it again.')
    return Command(do, target, values, times, get('pace', ''))


def to_step(command):
    """A Command -> the step it came from."""
    action, target, values = command.action, command.target, command.values
    words, do = target.split(), DOERS.get(action, action)
    step = {'do': do}
    if action == 'move_by':
        size = max(map(abs, values))
        ways = [w for w in ('left', 'right', 'up', 'down', 'forward', 'back')
                if sum(a * b for a, b in zip(DIRECTIONS[w], values)) > 0]
        step = {'do': 'move', 'way': ways[0], 'cm': round(100 * size, 4), **({'also': ways[1]} if len(ways) > 1 else {})}
    elif action == 'move_joint':
        joint = next(n for n, j in JOINT_IDS.items() if j == target)
        way = next(w for w, sign in JOINTS[joint][1].items() if sign * values[0] > 0)
        step = {'do': 'turn', 'joint': joint, 'way': way, 'degrees': round(abs(degrees(values[0])), 3)}
    elif action == 'pick':
        step['cube'] = target.removesuffix('_cube')
    elif action == 'point_at':
        step['thing'] = NAMES[target]
    elif action == 'answer':
        step['about'] = NAMES[words[1]] if words[0] == 'where' else target
    elif do in TARGETS:
        step[TARGETS[do]] = target
    elif action == 'place':
        step['where'] = target or 'here'
    elif action == 'stack':
        *top, base = words
        step.update(top=NAMES[top[0]] if top else 'held', base=NAMES[base])
    elif action == 'put_at':
        *cube, where, thing = words
        step.update(cube=NAMES[cube[0]] if cube else 'held', where=where, thing=NAMES[thing])
    elif action == 'swap':
        step.update(one=NAMES[words[0]], other=NAMES[words[1]])
    elif action == 'push':
        step.update(thing=NAMES[words[0]], way=words[1])
    elif action == 'draw':
        step.update(shape=words[0], **({'size': words[1]} if len(words) > 1 else {}))
    elif action == 'wall':
        step = {'do': 'wall_add', 'where': words[1]} if words[0] == 'add' else {'do': 'wall_remove'}
    elif action in SKILLS:
        step = {'do': 'skill', 'action': action, **({'name': target} if target else {}), **({'thing': NAMES[values[0]]} if values else {})}
    if action in ('put_at', 'push', 'draw') and values:
        step['cm'] = round(100 * values[0], 4)
    if command.times > 1:
        step['times'] = command.times
    if command.pace:
        step['pace'] = command.pace
    return step


def checked(command):
    """The same command, if it follows the rules of the list. The last check before anything is done."""
    check(to_step(command))
    return command


def help_table():
    """Rows for the README: what it does, in English, in Hindi."""
    return [(a['about'], ' / '.join(a['say']), ' / '.join(a['hindi'])) for a in ability_list()[0].values()]
