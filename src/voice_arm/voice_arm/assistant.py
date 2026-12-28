"""Decides what to do with each sentence: queue it, refuse it or stop everything.

Independent of ROS and audio, so the tests can use it with a pretend robot.
"""
from collections import deque
import threading

from .commands import Command, parse, Unclear
from .grammar import UNKNOWN

SKILL_ACTIONS = ('learn', 'save', 'forget', 'do', 'practise')


class Assistant:
    def __init__(self, robot, say):
        """robot.execute(command) -> (ok, message), robot.stop(); say(text) speaks a reply."""
        self.robot, self.say = robot, say
        self.waiting = deque()
        self.changed = threading.Condition()
        self.generation = 0             # counts the stops, so an old batch can't continue after one
        self.running = False
        threading.Thread(target=self._work, daemon=True).start()

    def hear(self, sentence, while_speaking=False):
        """Handle one sentence. Returns the commands accepted from it."""
        if while_speaking and 'stop' not in sentence.split():
            return []                   # probably our own voice
        if not sentence.replace(UNKNOWN, '').strip():
            return []                   # only noise
        try:
            commands = parse(sentence)
        except Unclear as reason:
            self.say(str(reason))
            return []
        if commands[0].action == 'stop':
            self.stop()
            return commands
        with self.changed:
            self.waiting.append((self.generation, commands))
            self.changed.notify_all()
        return commands

    def stop(self):
        with self.changed:
            self.generation += 1
            self.waiting.clear()
        self.robot.stop()
        self.say('Okay.')

    def idle(self):
        with self.changed:
            return not self.running and not self.waiting

    def wait_idle(self, timeout=None):
        with self.changed:
            return self.changed.wait_for(lambda: not self.running and not self.waiting, timeout)

    def _work(self):
        while True:
            with self.changed:
                self.changed.wait_for(lambda: self.waiting)
                generation, commands = self.waiting.popleft()
                self.running = True
            for command in commands:
                if generation != self.generation:
                    break
                try:
                    ok, message = self.robot.execute(command)
                except Exception as error:
                    ok, message = False, f'Something went wrong: {error}'
                if generation != self.generation:
                    break               # the reply to "stop" was already given
                self.say(message)
                if not ok:
                    break               # don't do the second half if the first half failed
            with self.changed:
                self.running = False
                self.changed.notify_all()


__all__ = ['Assistant', 'Command', 'SKILL_ACTIONS']
