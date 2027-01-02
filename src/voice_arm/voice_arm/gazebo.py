"""Puts objects into the running simulation, moves them and takes them out again."""
import subprocess
import time

from .errors import MotionError
from .objects import OBSTACLE, OBSTACLE_SIZE, obstacle_sdf, TABLE_TOP, WALL_SIZE, wall_sdf, WALLS

TRIES, PAUSE = 4, 1.0       # Gazebo sometimes doesn't answer in time, more often when the computer is busy


def add_model(name, sdf, x, y, z):
    text = ' '.join(sdf.split()).replace('"', "'")
    ask('create', 'EntityFactory', f'sdf: "{text}" name: "{name}" pose: {{position: {{x: {x} y: {y} z: {z}}}}}')


def remove_model(name):
    ask('remove', 'Entity', f'name: "{name}" type: MODEL')


def set_pose(name, x, y, z):
    """Put an object upright at another place. Only for practising and for the checks."""
    ask('set_pose', 'Pose', f'name: "{name}", position: {{x: {x} y: {y} z: {z}}}, orientation: {{w: 1}}')


def ask(service, kind, request):
    """All requests can be repeated safely: Gazebo ignores a second object with the same name."""
    for attempt in range(TRIES):
        try:
            answer = subprocess.run(['gz', 'service', '-s', f'/world/lab/{service}', '--reqtype', f'gz.msgs.{kind}',
                                     '--reptype', 'gz.msgs.Boolean', '--timeout', '5000', '--req', request],
                                    check=True, timeout=30, capture_output=True, text=True)
            if 'true' in answer.stdout:
                return
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            pass
        if attempt < TRIES - 1:
            time.sleep(PAUSE)
    raise MotionError('The simulation did not answer.')


def add_wall(name):
    add_model(name, wall_sdf(name), *WALLS[name], TABLE_TOP + WALL_SIZE[2] / 2 + 0.001)


def add_obstacle(x, y):
    """Stand the loose box for the learning demo on the table."""
    add_model(OBSTACLE, obstacle_sdf(), x, y, TABLE_TOP + OBSTACLE_SIZE[2] / 2 + 0.001)
