"""Puts objects into the running simulation and takes them out again."""
import subprocess

from .objects import OBSTACLE, OBSTACLE_SIZE, obstacle_sdf, TABLE_TOP


def add_model(name, sdf, x, y, z):
    subprocess.run(['ros2', 'run', 'ros_gz_sim', 'create', '-world', 'lab', '-name', name, '-string', sdf,
                    '-x', str(x), '-y', str(y), '-z', str(z)],
                   check=True, timeout=30, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def remove_model(name):
    answer = subprocess.run(['gz', 'service', '-s', '/world/lab/remove', '--reqtype', 'gz.msgs.Entity',
                             '--reptype', 'gz.msgs.Boolean', '--timeout', '5000',
                             '--req', f'name: "{name}" type: MODEL'],
                            check=True, timeout=30, capture_output=True, text=True)
    if 'true' not in answer.stdout:
        raise RuntimeError(f'Gazebo did not remove {name}: {answer.stdout}{answer.stderr}')


def add_obstacle(x, y):
    """Stand the loose box for the learning demo on the table."""
    add_model(OBSTACLE, obstacle_sdf(), x, y, TABLE_TOP + OBSTACLE_SIZE[2] / 2 + 0.001)
