"""Start the simulation and the motion node.

    ros2 launch voice_arm arm.launch.py gui:=true rviz:=false
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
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
        IncludeLaunchDescription(PythonLaunchDescriptionSource(sim), launch_arguments={
            name: LaunchConfiguration(name) for name in OPTIONS}.items()),
        Node(package='voice_arm', executable='motion_node', output='screen'),
    ])
