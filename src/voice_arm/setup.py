from glob import glob

from setuptools import find_packages, setup

setup(
    name='voice_arm',
    version='1.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/voice_arm']),
        ('share/voice_arm', ['package.xml']),
        ('share/voice_arm/launch', glob('launch/*.launch.py')),
    ],
    install_requires=['setuptools'],
    maintainer='voice_arm',
    maintainer_email='user@example.com',
    description='Motion, voice control and motion learning for the 6-DOF arm.',
    license='BSD-3-Clause',
    entry_points={'console_scripts': [
        'motion_node = voice_arm.motion_node:main',
        'skill_node = voice_arm.skill_node:main',
        'drag_marker = voice_arm.drag_marker:main',
        'voice_node = voice_arm.voice_node:main',
    ]},
)
