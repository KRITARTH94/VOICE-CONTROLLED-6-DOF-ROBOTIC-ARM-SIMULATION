"""Speaks short replies with espeak-ng, in the background."""
import queue
import re
import shutil
import subprocess
import threading
import time

ECHO_TAIL = 0.4     # seconds the room (or the audio buffer) may still echo after speaking


class Speaker:
    def __init__(self, enabled=True):
        self.program = shutil.which('espeak-ng') if enabled else None
        self.waiting = queue.Queue()
        self.pending = 0
        self.lock = threading.Lock()
        self.process = None
        self.quiet_at = 0.0
        threading.Thread(target=self._run, daemon=True).start()

    @property
    def speaking(self):
        return self.pending > 0 or time.monotonic() < self.quiet_at

    def say(self, text):
        # Never say the emergency word: the microphone would hear it.
        text = re.sub(r'\bstop\w*', 'halt', text, flags=re.IGNORECASE)
        if self.program:
            with self.lock:
                self.pending += 1
            self.waiting.put(text)
        return text

    def hush(self):
        """Drop everything that is being or waiting to be said."""
        while True:
            try:
                self.waiting.get_nowait()
                with self.lock:
                    self.pending -= 1
            except queue.Empty:
                break
        if self.process and self.process.poll() is None:
            self.process.terminate()

    def _run(self):
        while True:
            text = self.waiting.get()
            try:
                self.process = subprocess.Popen([self.program, '-s', '165', text],
                                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.process.wait(timeout=20)
            except (OSError, subprocess.TimeoutExpired):
                pass
            finally:
                self.quiet_at = time.monotonic() + ECHO_TAIL
                with self.lock:
                    self.pending -= 1
