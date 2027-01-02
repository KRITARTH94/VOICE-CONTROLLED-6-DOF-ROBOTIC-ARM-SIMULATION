"""Decides what to do with each sentence: queue it, refuse it or stop everything.

Independent of ROS and audio, so the tests can use it with a pretend robot.
"""
from collections import deque
from dataclasses import dataclass, replace
import itertools
import threading
import time
from typing import Callable

from . import dialogue, error_log
from .abilities import check, to_command
from .commands import Command, Unclear
from .grammar import UNKNOWN
from .replies import describe, HELP, in_hindi
from .understand import AGAIN_PLEASE, is_hindi, said_all, says_stop, understand
from .words import split_words

SKILL_ACTIONS = ('push', 'refine', 'keep', 'drop', 'learn', 'save', 'forget', 'do', 'practise')
NOT_LEARNED = ('repeat', 'help', 'answer', 'refine', 'keep', 'drop', 'remember', 'save', 'forget')     # a second try with these means nothing
NOT_REPEATED = ('repeat', 'help', 'learn', 'save', 'forget', 'answer', 'refine')
WIDTHS = {'': 0.16, 'bigger': 0.24, 'smaller': 0.096}          # metres, as shapes.py draws them


@dataclass
class Job:
    """Something else to do in the queue: run() -> (ok, message)."""
    text: str
    run: Callable


@dataclass
class Question:
    yes: list                   # what to do then: Commands and Jobs
    no: list
    until: float
    answer: str = 'Okay.'       # to "no"


@dataclass
class Sentence:
    text: str
    when: float
    commands: list = None
    sound: object = None


class NoScreen:
    """Shows nothing. See screen.py for the real one."""

    def begin(self, number, heard, plan): ...

    def end(self, number, result): ...


class Assistant:
    def __init__(self, robot, say, screen=None, memory=None, writer=None, clock=time.monotonic):
        """robot.execute(command) -> (ok, message), robot.stop(); say(text) speaks a reply.

        memory: what it learns from you (memory.py). writer: the language model (llm.py). Both may be missing."""
        self.robot, self.say, self.screen = robot, say, screen or NoScreen()
        self.memory, self.writer, self.clock = memory, writer, clock
        self.question = None            # what "yes" and "no" belong to
        self.failed = None              # the last Sentence that was not understood
        self.latest = None              # the last Sentence that was carried out, for "wrong"
        self.corrected = None           # the Sentence that was wrong; the next one says what it means
        self.waiting = deque()
        self.changed = threading.Condition()
        self.generation = 0             # counts the stops, so an old batch can't continue after one
        self.running = None             # number of the sentence that is being carried out
        self.last = None                # commands of the last sentence, for "repeat"
        self.done = None                # the last thing that worked, for "what did you just do"
        self.numbers = itertools.count(1)
        threading.Thread(target=self._work, daemon=True).start()

    def hear(self, sentence, sound=None):
        """Handle one sentence. Returns the commands accepted from it."""
        sentence = sentence.strip()
        if not sentence.replace(UNKNOWN, '').strip():
            return []                   # only noise
        words = split_words(sentence)
        hindi = is_hindi(words)
        if says_stop(words):            # always first
            self.stop(hindi, sentence)
            return [Command('stop')]
        question, self.question = self.question, None
        answer = dialogue.yes_or_no(words)
        if question and answer is not None and self.clock() <= question.until:
            todo = question.yes if answer else question.no or [Job('nothing', lambda: (True, question.answer))]
            return self._queue(sentence, todo, hindi)
        if self.memory:
            self._keep_sound(dialogue.says_wrong(words) is not None)
            if dialogue.says_forget_data(words):
                return self._queue(sentence, [Job('ask first', self._ask_to_forget)], hindi)
            rest = dialogue.says_wrong(words)
            if rest is not None:
                return self._wrong(sentence, rest, hindi)
        return self._understand(Sentence(sentence, self.clock(), sound=sound), words, hindi)

    def _keep_sound(self, wrong):
        """The last sentence was carried out, and this one doesn't say that it was wrong. So its sound is a good example."""
        latest = self.latest
        if latest and latest.sound is not None:
            if not wrong:
                self.memory.keep_sound(latest.sound, latest.text)
            latest.sound = None

    def _understand(self, heard, words, hindi):
        try:
            understood = (self.memory.understand if self.memory else understand)(heard.text)
            commands, hindi = understood.commands, understood.hindi
            if commands[0].action == 'remember':
                return self._queue(heard.text, [self._new_command(commands[0])], hindi)
            commands = self._with_repeats(commands)
        except Unclear as reason:
            self.failed = heard
            text = str(reason)
            if self.writer and (text == AGAIN_PLEASE or self._has_unknown(words)):
                return self._queue(heard.text, [Job('think', lambda: self._ask_model(heard, text))], hindi)
            self._show(heard.text, text, hindi)
            return []
        heard.commands = commands
        return self._queue(heard.text, [*commands, *self._lessons(heard)], hindi, heard)

    def _show(self, sentence, answer, hindi):
        number = next(self.numbers)
        self.screen.begin(number, sentence, 'nothing')
        self.screen.end(number, self._answer(answer, hindi))

    def _queue(self, sentence, todo, hindi, heard=None):
        number = next(self.numbers)
        plan = [describe(t) if isinstance(t, Command) else t.text for t in todo]
        self.screen.begin(number, sentence, ', then '.join(p for p in plan if p))
        with self.changed:
            self.waiting.append((number, self.generation, todo, hindi, heard))
            self.changed.notify_all()
        return [t for t in todo if isinstance(t, Command)]

    # --- learning from the conversation --------------------------------------------------------

    def _ask(self, text, yes, no=(), answer='Okay.'):
        self.question = Question(list(yes), list(no), self.clock() + len(text) / dialogue.SPOKEN + dialogue.ANSWER_WITHIN, answer)
        return True, text

    def _has_unknown(self, words):
        from .intent import intent_model
        return bool(intent_model().unknown(words))

    def _lessons(self, heard):
        """What to learn after this sentence has worked: it may explain the one before."""
        failed, corrected, self.failed, self.corrected = self.failed, self.corrected, None, None
        if not self.memory or any(c.action in NOT_LEARNED for c in heard.commands):
            return []
        for wrong in (corrected, failed):
            if wrong and heard.when - wrong.when <= dialogue.SECOND_TRY and wrong.text != heard.text:
                if wrong is corrected:
                    return [Job('', lambda: self._learn(wrong, heard.commands, quiet=True))]
                if self.memory.may_mean(wrong.text, heard.commands):
                    text = f"Should '{wrong.text}' mean: {', then '.join(map(describe, heard.commands))}?"
                    return [Job('', lambda: self._ask(text, [Job('learn it', lambda: self._learn(wrong, heard.commands))]))]
        return []

    def _learn(self, sentence, commands, quiet=False):
        """Learn that a sentence means these commands. quiet: nobody asked for it, so a refusal is no failure."""
        try:
            new = self.memory.learn(sentence.text, commands)
        except Unclear as reason:
            return (True, '') if quiet else (False, str(reason))
        if sentence.sound is not None:
            self.memory.keep_sound(sentence.sound, sentence.text)
        words = ''.join(f' {word} means {meaning}.' for word, (_, meaning) in new)
        return True, f'I learned that.{words}'

    def _wrong(self, sentence, rest, hindi):
        """Take the last action back, and ask what was meant, unless the sentence says it too."""
        latest, self.latest = self.latest, None
        if latest is None:
            self._show(sentence, 'I have not done anything yet.', hindi)
            return []
        with self.changed:
            busy = self.running is not None or bool(self.waiting)
        if busy:                                # it is still doing the wrong thing
            self._drop_all()
        self.corrected = replace(latest, when=self.clock())
        back = dialogue.undo(latest.commands)
        if rest:
            self._queue(sentence, back, hindi) if back else None
            text = ' '.join(w.said or w.text for w in rest)
            return self._understand(Sentence(text, self.clock()), rest, hindi)
        return self._queue(sentence, [*back, Job('ask', lambda: (True, 'Sorry. What did you mean?'))], hindi)

    def _ask_model(self, heard, reason):
        """The language model makes a plan. It is checked like every other plan, and done only after "yes"."""
        steps = self.writer.plan(heard.text, self.memory.similar(heard.text) if self.memory else ())
        try:
            commands = [to_command(check(step)) for step in steps or []]
            if not commands:
                return False, reason
            said_all(heard.text, commands)
        except (Unclear, KeyError, TypeError, ValueError):
            return False, reason
        heard.commands = commands
        learn = [Job('', lambda: self._learn(heard, commands, quiet=True))] if self.memory else []
        return self._ask(f"Did you mean: {', then '.join(map(describe, commands))}?", [*commands, *learn], answer='Okay. Please say it in other words.')

    def _new_command(self, command):
        def learn():
            if not self.memory:
                return False, 'I cannot learn that.'
            try:
                self.memory.teach_command(command.target, command.values)
            except Unclear as reason:
                return False, str(reason)
            return True, f"Okay. {command.target} means: {', then '.join(map(describe, command.values))}."
        return Job(describe(command), learn)

    def _ask_to_forget(self):
        def forget():
            self.memory.forget_everything()
            self.failed = self.corrected = self.latest = None
            return True, 'I have deleted everything that I learned from you.'
        return self._ask('Shall I really delete everything that I learned from you?', [Job('delete it', forget)], answer='Okay. I delete nothing.')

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

    def _drop_all(self):
        """Interrupt the robot and forget what is waiting. Returns the numbers of the dropped sentences."""
        with self.changed:
            self.generation += 1
            dropped = [number for number, *_ in self.waiting]
            self.waiting.clear()
        self.robot.stop()
        for number in dropped:
            self.screen.end(number, 'cancelled')

    def stop(self, hindi=False, heard='stop'):
        """Interrupt everything now."""
        self.question = self.corrected = None
        self._drop_all()
        number = next(self.numbers)
        self.screen.begin(number, heard, 'stop')
        self.screen.end(number, self._answer('Okay.', hindi))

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
        if isinstance(command, Job):
            return command.run()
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
                self.running, generation, commands, hindi, heard = self.waiting.popleft()
            results, ok = [], False
            if heard:
                self.latest = heard         # also while it runs, for "wrong"
            for command in commands:
                if generation != self.generation:
                    break
                try:
                    ok, message = self._do(command, lambda: generation == self.generation)
                except Exception as error:
                    ok, message = False, f'Something went wrong: {error}'
                    error_log.write('voice', command.text if isinstance(command, Job) else describe(command), message, error)
                if generation != self.generation:
                    self.question = None
                    break               # the reply to "stop" was already given
                if isinstance(command, Command) and command.action == 'refine' and ok:
                    self._ask(message, [Command('keep')], [Command('drop')])
                if message:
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
