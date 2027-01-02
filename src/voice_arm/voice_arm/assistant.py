"""Decides what to do with each sentence: queue it, refuse it or stop everything.

Independent of ROS and audio, so the tests can use it with a pretend robot.
"""
from collections import deque
from dataclasses import replace
import itertools
import threading

from . import error_log
from .commands import Command, Unclear
from .grammar import UNKNOWN
from .replies import describe, HELP, in_hindi
from .understand import understand

SKILL_ACTIONS = ('push', 'learn', 'save', 'forget', 'do', 'practise')
NOT_REPEATED = ('repeat', 'help', 'learn', 'save', 'forget', 'answer', 'refine')
WIDTHS = {'': 0.16, 'bigger': 0.24, 'smaller': 0.096}          # metres, as shapes.py draws them


class NoScreen:
    """Shows nothing. See screen.py for the real one."""

    def begin(self, number, heard, plan): ...

    def end(self, number, result): ...


class Assistant:
    def __init__(self, robot, say, screen=None):
        """robot.execute(command) -> (ok, message), robot.stop(); say(text) speaks a reply."""
        self.robot, self.say, self.screen = robot, say, screen or NoScreen()
        self.waiting = deque()
        self.changed = threading.Condition()
        self.generation = 0             # counts the stops, so an old batch can't continue after one
        self.running = None             # number of the sentence that is being carried out
        self.last = None                # commands of the last sentence, for "repeat"
        self.done = None                # the last thing that worked, for "what did you just do"
        self.numbers = itertools.count(1)
        threading.Thread(target=self._work, daemon=True).start()

    def hear(self, sentence):
        """Handle one sentence. Returns the commands accepted from it."""
        sentence = sentence.strip()
        if not sentence.replace(UNKNOWN, '').strip():
            return []                   # only noise
        number, hindi = next(self.numbers), None
        try:
            understood = understand(sentence)
            commands, hindi = understood.commands, understood.hindi
            if commands[0].action == 'stop':
                self.stop(hindi, sentence)
                return commands
            commands = self._with_repeats(commands)
        except Unclear as reason:
            self.screen.begin(number, sentence, 'nothing')
            self.screen.end(number, self._answer(str(reason), reason.hindi if hindi is None else hindi))
            return []
        self.screen.begin(number, sentence, ', then '.join(map(describe, commands)))
        with self.changed:
            self.waiting.append((number, self.generation, commands, hindi))
            self.changed.notify_all()
        return commands

    def _with_repeats(self, commands):
        """Put the last commands in the place of "repeat"."""
        out = []
        for command in commands:
            if command.action == 'repeat':
                if not (out or self.last):
                    raise Unclear('There is nothing to repeat yet.')
                again = out[-1:] or self.last
                out += [replace(c, times=command.times if command.times > 1 else c.times, pace=command.pace or c.pace) for c in again]
            elif command.action == 'refine':
                out.append(self._refined(command))
            else:
                out.append(command)
        kept = [c for c in out if c.action not in NOT_REPEATED]
        self.last = kept or self.last
        return out

    def _refined(self, command):
        """ "bigger" after a shape: the same shape again, in another size. After a learned movement: change that."""
        last = (self.last or [None])[-1]
        if last is None or last.action not in ('draw', 'do'):
            raise Unclear('What shall I change? First let me draw something or do a movement that I learned.')
        if last.action == 'do':
            return Command('refine', f'{last.target} {command.target}', last.values)
        if command.target not in ('bigger', 'smaller'):
            return replace(last, pace={'slower': 'slower', 'faster': 'faster'}.get(command.target, ''))
        shape, _, size = last.target.partition(' ')
        width = last.values[0] if last.values else WIDTHS[size]
        return Command('draw', shape, (round(min(0.4, max(0.04, width * (1.4 if command.target == 'bigger' else 0.7))), 3),))

    def stop(self, hindi=False, heard='stop'):
        """Interrupt everything now."""
        with self.changed:
            self.generation += 1
            dropped = [number for number, *_ in self.waiting]
            self.waiting.clear()
        self.robot.stop()
        number = next(self.numbers)
        self.screen.begin(number, heard, 'stop')
        self.screen.end(number, self._answer('Okay.', hindi))
        for number in dropped:
            self.screen.end(number, 'cancelled')

    def _answer(self, text, hindi):
        return self.say(in_hindi(text) if hindi else text) or text

    def idle(self):
        with self.changed:
            return not self.running and not self.waiting

    def wait_idle(self, timeout=None):
        with self.changed:
            return self.changed.wait_for(lambda: not self.running and not self.waiting, timeout)

    def _do(self, command, wanted):
        """Carry out one command, as often as it says. (ok, message)"""
        if command.action == 'help':
            return True, HELP
        if command == Command('answer', 'last'):
            return True, f'I did this: {describe(self.done)}.' if self.done else 'I have not done anything yet.'
        for _ in range(command.times):
            ok, message = self.robot.execute(command)
            if not ok or not wanted():
                break
        if ok and command.action not in ('answer', 'set_speed'):
            self.done = command
        return ok, message

    def _work(self):
        while True:
            with self.changed:
                self.changed.wait_for(lambda: self.waiting)
                self.running, generation, commands, hindi = self.waiting.popleft()
            results = []
            for command in commands:
                if generation != self.generation:
                    break
                try:
                    ok, message = self._do(command, lambda: generation == self.generation)
                except Exception as error:
                    ok, message = False, f'Something went wrong: {error}'
                    error_log.write('voice', describe(command), message, error)
                if generation != self.generation:
                    break               # the reply to "stop" was already given
                results.append(self._answer(message, hindi))
                if not ok:
                    break               # don't do the second half if the first half failed
            if generation != self.generation:
                results.append('interrupted')
            self.screen.end(self.running, ' '.join(results))
            with self.changed:
                self.running = None
                self.changed.notify_all()


__all__ = ['Assistant', 'Command', 'SKILL_ACTIONS']
