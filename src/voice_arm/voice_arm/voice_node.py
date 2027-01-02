"""Listens to the microphone, WAV files or typed text and passes commands to the arm.

    ros2 run voice_arm voice_node                    microphone, plus typed lines
    ros2 run voice_arm voice_node --no-mic           typed lines only
    ros2 run voice_arm voice_node --wav a.wav b.wav  recorded commands
Text sent to the topic /voice/text is treated like a typed line.
"""
import argparse
import os
import sys
import threading
import time

import rclpy
from rclpy.executors import ExternalShutdownException, SingleThreadedExecutor
from rclpy.node import Node
from std_msgs.msg import String

from .arm_client import ArmClient
from .assistant import Assistant, SKILL_ACTIONS
from .cpu import leave_simulation_core
from .ears import Ears
from .memory import Memory
from .screen import Screen
from .speaker import Speaker


class Robot:
    """Connects the assistant to the motion node and the skill node."""

    def __init__(self, node):
        self.arm, self.skills = ArmClient(node), ArmClient(node, '/skills')

    def execute(self, command):
        if command.action in SKILL_ACTIONS:
            if not self.skills.wait_ready(5):
                return False, 'My learning part is not running.'
            # "do wave at the blue cube" carries the cube name after the skill name
            target = ' '.join([command.target, *(v for v in command.values if isinstance(v, str))])
            numbers = [v for v in command.values if not isinstance(v, str)]
            return self.skills.send(command.action, target, numbers, pace=command.pace)
        # A command sent before the motion node is found would simply get lost.
        if not self.arm.wait_ready(20):
            return False, 'I cannot reach my arm. Is the simulation running?'
        return self.arm.send(command.action, command.target, command.values, pace=command.pace)

    def stop(self):
        self.arm.stop()
        self.skills.stop()


class VoiceNode(Node):
    def __init__(self, speak, think=True):
        super().__init__('voice')
        self.ears = None
        self.screen = Screen()
        self.speaker = Speaker(speak, lambda: self.ears is not None and self.ears.person_talking)
        self.assistant = Assistant(Robot(self), self.reply, self.screen, memory=Memory(), writer=self._writer(think))
        threading.Thread(target=self.assistant.memory.warm_up, daemon=True).start()
        self.replies = self.create_publisher(String, '/voice/reply', 10)
        self.create_subscription(String, '/voice/text', lambda m: self.typed(m.data), 10)

    def _writer(self, wanted):
        """The language model, if its file is there. Everything else works without it."""
        if not wanted:
            return None
        try:
            from .llm import PlanWriter
            return PlanWriter()
        except (FileNotFoundError, ImportError) as error:
            self.screen.note(f'{error}\nI work without the language model.')
            return None

    def reply(self, text):
        text = self.speaker.say(text)
        self.replies.publish(String(data=text))
        return text

    def typed(self, line):
        self.assistant.hear(line)

    def listen(self, microphone, engine=None):
        """Start live listening. Takes a few seconds, because the speech models are loaded."""
        from .endpoint import SpeechDetector
        from .speech import DEFAULT_ENGINE, EngineProcess, StopListener
        engine = EngineProcess(engine or DEFAULT_ENGINE)
        self.ears = Ears(microphone, engine, StopListener(), SpeechDetector(), self.assistant, self.speaker,
                         self.screen.note)
        self.ears.start()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--no-mic', action='store_true', help='typed commands only')
    parser.add_argument('--quiet', action='store_true', help='no spoken replies')
    parser.add_argument('--no-llm', action='store_true', help='without the language model')
    parser.add_argument('--wav', nargs='+', help='recognise these files instead of the microphone')
    parser.add_argument('--engine', help='speech engine, see ENGINES in speech.py')
    args, _ = parser.parse_known_args(rclpy.utilities.remove_ros_args(sys.argv)[1:])

    leave_simulation_core()
    rclpy.init()
    node = VoiceNode(speak=not args.quiet, think=not args.no_llm)
    executor = SingleThreadedExecutor()
    executor.add_node(node)
    threading.Thread(target=executor.spin, daemon=True).start()
    try:
        run(node, args)
    except (KeyboardInterrupt, ExternalShutdownException, EOFError):
        pass
    os._exit(0)         # the audio and ROS threads don't need a long goodbye


def run(node, args):
    from .speech import DEFAULT_ENGINE, make_engine, Microphone, read_wav
    if args.wav:
        engine = make_engine(args.engine or DEFAULT_ENGINE)
        for path in args.wav:
            node.typed(engine.transcribe(read_wav(path)))
            node.assistant.wait_idle()
        return
    if not args.no_mic:
        try:
            microphone = Microphone()
            node.screen.note('Loading the speech recognition ...')
            node.listen(microphone, args.engine)
            node.screen.note('Listening. Just talk, in Hindi or English. "Stop" or "ruko" interrupts.')
        except (RuntimeError, FileNotFoundError) as error:
            node.screen.note(f'{error}\nThe microphone is not used. See docs/troubleshooting.md. Type your commands.')
    node.screen.note('You can also type a command and press Enter (Ctrl+C to leave).')
    for line in sys.stdin:
        node.typed(line)
    while rclpy.ok():           # no keyboard, for example under ros2 launch: keep listening
        time.sleep(0.2)
