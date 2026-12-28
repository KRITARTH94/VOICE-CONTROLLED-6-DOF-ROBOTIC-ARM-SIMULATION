"""Start the simulation, the motion node and the skill node. With RViz also the drag handle.

    ros2 launch voice_arm arm.launch.py gui:=true rviz:=false
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

from voice_arm.cpu import leave_simulation_core

OPTIONS = {'gui': 'true', 'rviz': 'false', 'camera': 'false'}


def generate_launch_description():
    leave_simulation_core()
    sim = os.path.join(get_package_share_directory('voice_arm_sim'), 'launch', 'sim.launch.py')
    return LaunchDescription([
        *[DeclareLaunchArgument(name, default_value=value) for name, value in OPTIONS.items()],
        # The checks switch this off and start their own skill node with an empty skills folder.
        DeclareLaunchArgument('skills', default_value='true'),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(sim), launch_arguments={
            name: LaunchConfiguration(name) for name in OPTIONS}.items()),
        Node(package='voice_arm', executable='motion_node', output='screen'),
        # One maths thread: more of them would only take time from the simulation.
        Node(package='voice_arm', executable='skill_node', output='screen',
             additional_env={'OPENBLAS_NUM_THREADS': '1'}, condition=IfCondition(LaunchConfiguration('skills'))),
        Node(package='voice_arm', executable='drag_marker', output='screen',
             condition=IfCondition(LaunchConfiguration('rviz'))),
    ])
