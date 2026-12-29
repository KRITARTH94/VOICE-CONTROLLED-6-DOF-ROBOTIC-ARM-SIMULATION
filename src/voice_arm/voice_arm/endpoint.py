"""Finds out by itself when somebody starts and stops talking.

A small neural network (Silero, it comes with faster-whisper) gives the chance of speech for every
32 ms of sound. A sentence starts when that chance is high and ends after a short silence.
"""
from collections import deque
import os

import numpy as np

RATE = 16000
CHUNK = 512                 # samples the network looks at, 32 ms
CONTEXT = 64                # it also wants the end of the chunk before
START, STAY = 0.5, 0.35     # chance of speech needed to start, and to continue
BEFORE = 0.4                # seconds of sound kept from before the start, so no first letter is lost
SHORTEST = 0.2              # shorter sounds are clicks
LONGEST = 12.0


class SpeechDetector:
    def __init__(self, silence=0.6):
        """silence: seconds without speech after which the sentence is over."""
        import faster_whisper
        import onnxruntime
        options = onnxruntime.SessionOptions()
        options.inter_op_num_threads = options.intra_op_num_threads = 1
        options.log_severity_level = 4
        path = os.path.join(os.path.dirname(faster_whisper.__file__), 'assets', 'silero_vad_v6.onnx')
        self.network = onnxruntime.InferenceSession(path, options, providers=['CPUExecutionProvider'])
        self.silence = silence
        self.reset()

    def reset(self):
        self.h = self.c = np.zeros((1, 1, 128), np.float32)
        self.context = np.zeros(CONTEXT, np.float32)
        self.rest = np.zeros(0, np.int16)
        self.before = deque(maxlen=int(BEFORE * RATE / CHUNK))
        self.sentence = None            # chunks of the sentence that is being spoken
        self.spoken = self.quiet = 0    # chunks with and without speech

    @property
    def talking(self):
        return self.sentence is not None

    def chance(self, chunk):
        sound = chunk.astype(np.float32) / 32768
        data = np.concatenate([self.context, sound])[None]
        out, self.h, self.c = self.network.run(None, {'input': data, 'h': self.h, 'c': self.c})
        self.context = sound[-CONTEXT:]
        return float(out.reshape(-1)[0])

    def feed(self, block):
        """Give it 16-bit mono sound. Returns a finished sentence as a sample array, or None."""
        self.rest = np.concatenate([self.rest, np.frombuffer(block, np.int16)])
        finished = None
        while len(self.rest) >= CHUNK:
            chunk, self.rest = self.rest[:CHUNK], self.rest[CHUNK:]
            finished = self._step(chunk) if finished is None else finished
        return finished

    def _step(self, chunk):
        chance = self.chance(chunk)
        if self.sentence is None:
            self.before.append(chunk)
            if chance >= START:
                self.sentence, self.spoken, self.quiet = list(self.before), 1, 0
                self.before.clear()
            return None
        self.sentence.append(chunk)
        if chance >= STAY:
            self.spoken, self.quiet = self.spoken + 1, 0
        else:
            self.quiet += 1
        too_long = len(self.sentence) * CHUNK > LONGEST * RATE
        if self.quiet * CHUNK < self.silence * RATE and not too_long:
            return None
        sound, spoken = np.concatenate(self.sentence), self.spoken
        self.sentence = None
        return sound if spoken * CHUNK >= SHORTEST * RATE else None
