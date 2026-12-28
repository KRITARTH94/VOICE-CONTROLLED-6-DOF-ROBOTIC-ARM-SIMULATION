"""Start Gazebo with the arm, its controllers and three cubes.

    ros2 launch voice_arm_sim sim.launch.py gui:=true rviz:=false
"""
import os
import tempfile

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (DeclareLaunchArgument, ExecuteProcess, LogInfo, OpaqueFunction,
                            RegisterEventHandler, Shutdown)
from launch.conditions import IfCondition
from launch.event_handlers import OnProcessExit
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
import xacro

from voice_arm.cpu import leave_simulation_core, simulation_core
from voice_arm.objects import CUBE_REST_Z, CUBES, cube_sdf

# Without a graphics card, Mesa draws with every CPU core and starves the simulation. One thread
# per window is enough.
DRAWING = {'LP_NUM_THREADS': '1'}


def pin_gazebo():
    """Move the running Gazebo server, with all its threads, to its own core (see voice_arm/cpu.py).

    This happens after start-up, because loading everything on one core takes too long.
    """
    if simulation_core() is None:
        return LogInfo(msg='Few CPU cores: leaving the simulation on all of them.')
    # [g] stops the search pattern from matching this shell command itself.
    return ExecuteProcess(name='pin', output='log', cmd=[
        'bash', '-c',
        f'for p in $(pgrep -f "[g]z-sim-main.* -s"); do taskset -a -cp {simulation_core()} $p; done'])


def start_gazebo(context, world):
    env = {'GZ_SIM_SYSTEM_PLUGIN_PATH': os.environ.get('LD_LIBRARY_PATH', '')}
    server = ['gz', 'sim', '-s', '-r']
    if LaunchConfiguration('camera').perform(context).lower() == 'true':
        # Add the camera and the renderer it needs. Off by default because it costs speed.
        with open(world) as f, open(world.replace('table.sdf', 'camera.sdf')) as extra:
            text = f.read().replace('<!-- camera goes here -->', extra.read())
        with tempfile.NamedTemporaryFile('w', suffix='.sdf', delete=False) as f:
            f.write(text)
        world = f.name
        if not os.environ.get('DISPLAY'):
            server.append('--headless-rendering')   # draw without a desktop session
    actions = [ExecuteProcess(cmd=server + [world], name='gazebo', output='screen',
                              additional_env=env, on_exit=Shutdown(reason='Gazebo stopped'))]
    if LaunchConfiguration('gui').perform(context).lower() == 'true':
        actions.append(ExecuteProcess(cmd=['gz', 'sim', '-g'], name='gazebo_window', output='screen',
                                      additional_env=DRAWING))
    return actions


def generate_launch_description():
    leave_simulation_core()
    sim = get_package_share_directory('voice_arm_sim')
    description = get_package_share_directory('voice_arm_description')
    controllers = os.path.join(sim, 'config', 'controllers.yaml')
    urdf = xacro.process_file(
        os.path.join(description, 'urdf', 'voice_arm.urdf.xacro'),
        mappings={'sim': 'true', 'controllers_file': controllers}).toxml()
    sim_time = {'use_sim_time': True}

    spawn_robot = Node(package='ros_gz_sim', executable='create', output='screen',
                       arguments=['-world', 'lab', '-name', 'voice_arm', '-string', urdf])
    # --param-file is needed: the parameters given to the Gazebo plugin don't reach the controllers.
    spawn_controllers = Node(
        package='controller_manager', executable='spawner', output='screen',
        arguments=['joint_state_broadcaster', 'arm_controller', 'gripper_controller',
                   '--param-file', controllers, '--controller-manager-timeout', '60',
                   '--switch-timeout', '30', '--service-call-timeout', '30'])
    spawn_cubes = [
        Node(package='ros_gz_sim', executable='create', output='screen', name=f'spawn_{name}',
             arguments=['-world', 'lab', '-name', name, '-string', cube_sdf(name),
                        '-x', str(x), '-y', str(y), '-z', str(CUBE_REST_Z + 0.002)])
        for name, (x, y, _) in CUBES.items()]

    return LaunchDescription([
        DeclareLaunchArgument('gui', default_value='true', description='show the Gazebo window'),
        DeclareLaunchArgument('rviz', default_value='false', description='show RViz'),
        DeclareLaunchArgument('camera', default_value='false', description='add a camera for scripts/snapshot.py'),
        OpaqueFunction(function=start_gazebo, args=[os.path.join(sim, 'worlds', 'table.sdf')]),
        Node(package='robot_state_publisher', executable='robot_state_publisher',
             parameters=[{'robot_description': urdf}, sim_time]),
        Node(package='ros_gz_bridge', executable='parameter_bridge', name='camera_bridge',
             arguments=['/camera@sensor_msgs/msg/Image[gz.msgs.Image'],
             condition=IfCondition(LaunchConfiguration('camera'))),
        spawn_robot,
        RegisterEventHandler(OnProcessExit(target_action=spawn_robot,
                                           on_exit=[spawn_controllers, *spawn_cubes])),
        RegisterEventHandler(OnProcessExit(target_action=spawn_controllers, on_exit=[pin_gazebo()])),
        Node(package='rviz2', executable='rviz2', parameters=[sim_time],
             arguments=['-d', os.path.join(description, 'rviz', 'teach.rviz')],
             additional_env=DRAWING, condition=IfCondition(LaunchConfiguration('rviz'))),
    ])
