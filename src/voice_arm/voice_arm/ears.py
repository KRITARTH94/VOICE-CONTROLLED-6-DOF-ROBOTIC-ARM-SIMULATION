"""Live listening: finds sentences in the microphone's sound and passes them to the assistant.

Two things listen at the same time:
- the stop listener hears "stop" and "ruko" at once, also while the arm moves or speaks;
- the speech detector cuts out whole sentences, which the speech engine turns into text. That happens
  in a process of its own, so that listening goes on meanwhile.
"""
import queue
import threading
import time

SILENT_FOR = 10.0           # seconds of perfect silence after which something must be wrong


class Ears:
    def __init__(self, microphone, engine, stopper, detector, assistant, speaker, note=print):
        self.microphone, self.engine, self.stopper, self.detector = microphone, engine, stopper, detector
        self.assistant, self.speaker, self.note = assistant, speaker, note
        self.sentences = queue.Queue()
        self.round = 0                      # counts the stops: what was said before one is dropped
        self.running = True
        self.times = []                     # (end of speech, text known), for the checks

    @property
    def person_talking(self):
        return self.detector.talking

    def start(self):
        for work in (self.listen, self.recognise):
            threading.Thread(target=work, daemon=True).start()

    def listen(self):
        was_speaking, last_sound = False, time.monotonic()
        while self.running:
            block = self.microphone.read()
            if any(block):
                last_sound = time.monotonic()
            elif time.monotonic() - last_sound > SILENT_FOR:
                self.note('The microphone gives only silence. See docs/troubleshooting.md. You can type instead.')
                last_sound = float('inf')
            if not block:
                continue
            speaking = self.speaker.speaking
            if speaking != was_speaking:    # forget what was heard of our own voice
                self.detector.reset()
                self.stopper.reset()
                was_speaking = speaking
            language = self.stopper.feed(block)
            if language:
                self.round += 1
                self.speaker.hush()
                self.assistant.stop(hindi=language == 'hindi', heard='ruko' if language == 'hindi' else 'stop')
                self.detector.reset()
                self.stopper.reset()
            elif not speaking:
                sound = self.detector.feed(block)
                if sound is not None:
                    self.sentences.put((self.round, time.monotonic() - self.detector.silence, sound))

    def recognise(self):
        while self.running:
            number, ended, sound = self.sentences.get()
            if number != self.round:
                continue
            try:
                text = self.engine.transcribe(sound)
            except RuntimeError as error:
                self.note(f'{error}. You can still type.')
                self.running = False
                return
            if number == self.round:
                self.times.append((ended, time.monotonic(), text))
                self.assistant.hear(text, sound)
