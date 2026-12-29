"""Puts objects into the running simulation and takes them out again."""
import subprocess

from .objects import OBSTACLE, OBSTACLE_SIZE, obstacle_sdf, TABLE_TOP, WALL_SIZE, wall_sdf, WALLS


def add_model(name, sdf, x, y, z):
    text = ' '.join(sdf.split()).replace('"', "'")
    ask('create', 'EntityFactory', f'sdf: "{text}" name: "{name}" pose: {{position: {{x: {x} y: {y} z: {z}}}}}')


def remove_model(name):
    ask('remove', 'Entity', f'name: "{name}" type: MODEL')


def ask(service, kind, request):
    answer = subprocess.run(['gz', 'service', '-s', f'/world/lab/{service}', '--reqtype', f'gz.msgs.{kind}',
                             '--reptype', 'gz.msgs.Boolean', '--timeout', '5000', '--req', request],
                            check=True, timeout=30, capture_output=True, text=True)
    if 'true' not in answer.stdout:
        raise RuntimeError(f'Gazebo did not {service} it: {answer.stdout}{answer.stderr}')


def add_wall(name):
    add_model(name, wall_sdf(name), *WALLS[name], TABLE_TOP + WALL_SIZE[2] / 2 + 0.001)


def add_obstacle(x, y):
    """Stand the loose box for the learning demo on the table."""
    add_model(OBSTACLE, obstacle_sdf(), x, y, TABLE_TOP + OBSTACLE_SIZE[2] / 2 + 0.001)
