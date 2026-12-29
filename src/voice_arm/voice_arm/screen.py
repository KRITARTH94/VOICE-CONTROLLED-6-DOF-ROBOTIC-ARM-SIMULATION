"""Prints one line for each sentence: what was heard, what the arm will do, and the result."""
import sys
import threading


class Screen:
    def __init__(self, out=sys.stdout):
        self.out, self.lock = out, threading.Lock()
        self.lines = {}                 # number of the sentence -> the part known so far
        self.open = None                # the sentence whose line has no end yet

    def begin(self, number, heard, plan):
        with self.lock:
            self._finish_line()
            self.lines[number] = f'heard: {heard}  |  doing: {plan}  |  '
            print(self.lines[number], end='', file=self.out, flush=True)
            self.open = number

    def end(self, number, result):
        with self.lock:
            line = self.lines.pop(number, '')
            if self.open == number:     # nothing was printed since: complete the same line
                line = ''
                self.open = None
            else:
                self._finish_line()
            print(f'{line}result: {result}', file=self.out, flush=True)

    def note(self, text):
        with self.lock:
            self._finish_line()
            print(text, file=self.out, flush=True)

    def _finish_line(self):
        if self.open is not None:
            print('(waiting)', file=self.out)
            self.open = None
