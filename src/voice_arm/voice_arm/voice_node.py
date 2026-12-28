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
            target = ' '.join([command.target, *command.values])
            return self.skills.send(command.action, target)
        # A command sent before the motion node is found would simply get lost.
        if not self.arm.wait_ready(20):
            return False, 'I cannot reach my arm. Is the simulation running?'
        return self.arm.send(command.action, command.target, command.values)

    def stop(self):
        self.arm.stop()
        self.skills.stop()


class VoiceNode(Node):
    def __init__(self, speak):
        super().__init__('voice')
        self.speaker = Speaker(speak)
        self.assistant = Assistant(Robot(self), self.reply)
        self.replies = self.create_publisher(String, '/voice/reply', 10)
        self.create_subscription(String, '/voice/text', lambda m: self.typed(m.data), 10)

    def reply(self, text):
        text = self.speaker.say(text)
        print(f'  arm: {text}', flush=True)
        self.replies.publish(String(data=text))

    def typed(self, line):
        if line.strip():
            print(f'  you: {line.strip()}', flush=True)
            self.assistant.hear(line)

    def listen(self, recognizer, microphone):
        """Endless loop over the microphone."""
        was_speaking = False
        while rclpy.ok():
            block = microphone.read()
            speaking = self.speaker.speaking
            if was_speaking and not speaking:
                recognizer.reset()          # forget what we heard of our own voice
            was_speaking = speaking
            if not block:
                continue
            text, final = recognizer.feed(block)
            if 'stop' in text.split():      # act at once, without waiting for the end of the sentence
                print('  you: stop', flush=True)
                self.speaker.hush()
                self.assistant.stop()
                recognizer.reset()
            elif final and text and not speaking:
                print(f'  you: {text}', flush=True)
                self.assistant.hear(text)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--no-mic', action='store_true', help='typed commands only')
    parser.add_argument('--quiet', action='store_true', help='no spoken replies')
    parser.add_argument('--wav', nargs='+', help='recognise these files instead of the microphone')
    parser.add_argument('--model', help='name of a folder in models/')
    args, _ = parser.parse_known_args(rclpy.utilities.remove_ros_args(sys.argv)[1:])

    rclpy.init()
    node = VoiceNode(speak=not args.quiet)
    executor = SingleThreadedExecutor()
    executor.add_node(node)
    threading.Thread(target=executor.spin, daemon=True).start()
    try:
        run(node, args)
    except (KeyboardInterrupt, ExternalShutdownException, EOFError):
        pass
    os._exit(0)         # the audio and ROS threads don't need a long goodbye


def run(node, args):
    options = {'model_name': args.model} if args.model else {}
    if args.wav:
        from .speech import Recognizer
        recognizer = Recognizer(**options)
        for path in args.wav:
            node.typed(recognizer.transcribe_wav(path) or '[unk]')
            node.assistant.wait_idle()
        return
    if not args.no_mic:
        start_microphone(node, options)
    print('Type a command and press Enter (Ctrl+C to leave).', flush=True)
    for line in sys.stdin:
        node.typed(line)
    while rclpy.ok():           # no keyboard, for example under ros2 launch: keep listening
        time.sleep(0.2)


def start_microphone(node, options):
    from .speech import Microphone, Recognizer
    recognizer = Recognizer(**options)
    if recognizer.unknown_words:
        print('The speech model does not know:', ', '.join(recognizer.unknown_words))
    try:
        microphone = Microphone()
    except RuntimeError as error:
        print(f'{error}\nIn VirtualBox, switch the VM off and turn on Settings > Audio > Enable Audio '
              'Input. Until then, type your commands.', flush=True)
        return
    threading.Thread(target=node.listen, args=(recognizer, microphone), daemon=True).start()
    print('Listening.', flush=True)
