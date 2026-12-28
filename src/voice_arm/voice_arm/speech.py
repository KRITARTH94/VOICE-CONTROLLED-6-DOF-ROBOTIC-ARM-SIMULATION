"""Speech to text with Vosk, offline. Works on a microphone or on WAV files."""
import json
import os
import queue
import wave

import numpy as np
from vosk import KaldiRecognizer, Model, SetLogLevel

from .grammar import UNKNOWN, phrases

RATE = 16000
MIN_CONFIDENCE = 0.6        # below this for any word, the sentence counts as unclear
MODEL_DIR = os.path.join(os.environ.get('VOICE_ARM_DIR', '.'), 'models')
DEFAULT_MODEL = 'vosk-model-small-en-us-0.15'


class Recognizer:
    def __init__(self, model_name=DEFAULT_MODEL):
        SetLogLevel(-1)
        path = os.path.join(MODEL_DIR, model_name)
        if not os.path.isdir(path):
            raise FileNotFoundError(f'{path} is missing. Run scripts/download_models.sh first.')
        model = Model(path)
        usable, self.unknown_words = phrases(lambda w: model.vosk_model_find_word(w) != -1)
        self.vosk = KaldiRecognizer(model, RATE, json.dumps([*usable, UNKNOWN]))
        self.vosk.SetWords(True)

    def reset(self):
        self.vosk.Reset()

    def feed(self, audio):
        """Give it 16-bit mono audio. Returns (text, is_final); text is '' when nothing was heard."""
        if self.vosk.AcceptWaveform(audio):
            return self._final(self.vosk.Result()), True
        return json.loads(self.vosk.PartialResult()).get('partial', ''), False

    def finish(self):
        return self._final(self.vosk.FinalResult())

    @staticmethod
    def _final(result):
        """The text, with every doubtful word replaced by [unk] so that the parser refuses it."""
        words = json.loads(result).get('result', [])
        sure = [w['word'] if w['conf'] >= MIN_CONFIDENCE else UNKNOWN for w in words]
        return ' '.join(sure)

    def transcribe_wav(self, path):
        self.reset()
        self.vosk.AcceptWaveform(read_wav(path))
        return self.finish()


def read_wav(path):
    """Any 16-bit WAV file as 16 kHz mono audio, with a little silence around it."""
    with wave.open(path) as f:
        if f.getsampwidth() != 2:
            raise ValueError(f'{path} is not a 16-bit WAV file')
        audio = np.frombuffer(f.readframes(f.getnframes()), np.int16).reshape(-1, f.getnchannels())
        rate = f.getframerate()
    return resample(audio.mean(axis=1), rate, pad=0.4).tobytes()


def resample(audio, rate, pad=0.0):
    from math import gcd
    from scipy.signal import resample_poly
    if rate != RATE:
        g = gcd(rate, RATE)
        audio = resample_poly(audio, RATE // g, rate // g)
    silence = np.zeros(int(pad * RATE))
    return np.clip(np.concatenate([silence, audio, silence]), -32768, 32767).astype(np.int16)


class Microphone:
    """Yields blocks of 16 kHz mono audio. Raises RuntimeError if there is no microphone."""

    def __init__(self, device=None):
        import sounddevice
        self.blocks = queue.Queue()
        try:
            self.stream = sounddevice.RawInputStream(
                samplerate=RATE, blocksize=RATE // 10, dtype='int16', channels=1, device=device,
                callback=lambda data, *_: self.blocks.put(bytes(data)))
            self.stream.start()
        except Exception as error:
            raise RuntimeError(f'no microphone: {error}') from error

    def read(self, timeout=1.0):
        try:
            return self.blocks.get(timeout=timeout)
        except queue.Empty:
            return b''

    def close(self):
        self.stream.close()
