"""Speaks short replies with espeak-ng in English or Hindi, in the background."""
import queue
import re
import shutil
import subprocess
import threading
import time

ECHO_TAIL = 0.4     # seconds the room (or the audio buffer) may still echo after speaking
MOST_WAIT = 4.0     # seconds a reply waits at most until the person has finished talking
DEVANAGARI = re.compile('[\u0900-\u097f]')


class Speaker:
    def __init__(self, enabled=True, person_talking=lambda: False):
        self.program = shutil.which('espeak-ng') if enabled else None
        self.person_talking = person_talking
        self.waiting = queue.Queue()
        self.pending = 0                # replies not finished yet
        self.lock = threading.Lock()
        self.process = None
        self.talking = False
        self.quiet_at = 0.0
        threading.Thread(target=self._run, daemon=True).start()

    @property
    def speaking(self):
        """True while its own voice can be heard."""
        return self.talking or time.monotonic() < self.quiet_at

    @property
    def busy(self):
        return self.pending > 0 or self.speaking

    def say(self, text):
        # Never say an emergency word: the microphone would hear it.
        text = re.sub(r'\b(stop|halt)\w*', 'pause', text, flags=re.IGNORECASE)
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
            end = time.monotonic() + MOST_WAIT
            while self.person_talking() and time.monotonic() < end:
                time.sleep(0.05)
            voice, speed = ('hi', '150') if DEVANAGARI.search(text) else ('en-us', '165')
            self.talking = True
            try:
                self.process = subprocess.Popen([self.program, '-v', voice, '-s', speed, text],
                                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.process.kill()
            except OSError:
                pass
            finally:
                self.quiet_at = time.monotonic() + ECHO_TAIL
                self.talking = False
                with self.lock:
                    self.pending -= 1
