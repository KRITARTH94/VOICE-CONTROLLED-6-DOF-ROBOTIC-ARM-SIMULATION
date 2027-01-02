"""Speech to text, offline. Several engines with the same interface, and a separate listener for "stop".

    engine = make_engine('vosk')
    engine.transcribe(samples)          16-bit, 16 kHz, one channel -> text

checks/compare_engines.py compares them. DEFAULT_ENGINE is the best one that is there.
"""
import json
import multiprocessing
import os
import queue
import re
import wave

import numpy as np

from .grammar import english_phrases, hindi_phrases, phrases, UNKNOWN

RATE = 16000
MODEL_DIR = os.path.join(os.environ.get('VOICE_ARM_DIR', '.'), 'models')
VOSK_ENGLISH, VOSK_HINDI = 'vosk-model-small-en-us-0.15', 'vosk-model-small-hi-0.22'
ENGINES = ['vosk', 'whisper-small-hinglish', 'whisper-small', 'whisper-tiny-hinglish',
           'shruti-hi', 'svarupa', 'vosk-then-whisper-tiny', 'vosk-then-shruti-hi', 'vosk-then-svarupa']
MINE = 'whisper-tiny-mine'  # trained on your own voice by scripts/train_voice.sh, which keeps it only if it beats the others
THREADS = 4                 # for the Whisper models
MIN_CONFIDENCE = 0.6        # Vosk: a word below this counts as not heard
# Whisper expects words like the ones it has just read. This tells it what the talk is about.
PROMPTS = {
    'hindi': 'लाल क्यूब उठाओ। हरा डिब्बा बीच में रखो। ग्रिपर खोलो। दस सेंटीमीटर ऊपर जाओ। Move left. '
             'बेस को राइट घुमाओ। दीवार हटाओ।',
    'roman': 'laal cube uthao. hara dibba beech mein rakho. gripper kholo. das centimeter upar jao. '
             'move left. base ko right ghumao. deewar hatao.',
}


def model_path(name):
    path = os.path.join(MODEL_DIR, name)
    if not os.path.isdir(path):
        raise FileNotFoundError(f'{path} is missing. Run scripts/download_models.sh first.')
    return path


THEN = re.compile(' (?:then|और उसके बाद|उसके बाद|और फिर|फिर) ')      # between two steps


# --- the engines ---------------------------------------------------------------------------------

class VoskModel:
    """One Vosk model that only listens for the given sentences."""

    def __init__(self, name, sentences):
        from vosk import KaldiRecognizer, Model, SetLogLevel
        SetLogLevel(-1)
        model = Model(model_path(name))
        usable, self.unknown_words = phrases(sentences, lambda w: model.vosk_model_find_word(w) != -1)
        self.whole = set(usable)
        self.vosk = KaldiRecognizer(model, RATE, json.dumps([*usable, UNKNOWN], ensure_ascii=False))
        self.vosk.SetWords(True)

    def words(self, samples):
        self.vosk.Reset()
        self.vosk.AcceptWaveform(np.concatenate([samples, np.zeros(RATE // 2, np.int16)]).tobytes())
        return json.loads(self.vosk.FinalResult()).get('result', [])

    def is_whole(self, words):
        """True if every step is a complete sentence from the list. Vosk also glues pieces of different
        sentences together, especially when somebody talks about something else."""
        steps = THEN.split(' '.join(w for w in words if w != 'please'))
        return all(step in self.whole for step in steps)


class VoskPair:
    """An English and a Hindi model hear the same sound. The surer one wins."""

    def __init__(self):
        self.models = VoskModel(VOSK_ENGLISH, english_phrases()), VoskModel(VOSK_HINDI, hindi_phrases())

    def transcribe(self, samples):
        def sureness(words):
            known = sum(w['conf'] * (w['end'] - w['start']) for w in words if w['word'] != UNKNOWN)
            return known / max(1e-3, sum(w['end'] - w['start'] for w in words))
        english, hindi = (m.words(samples) for m in self.models)
        model, words = max(zip(self.models, (english, hindi)), key=lambda pair: sureness(pair[1]))
        text = [w['word'] if w['conf'] >= MIN_CONFIDENCE else UNKNOWN for w in words]
        # Without its doubtful words, "I like the colour red" would leave "red".
        return ' '.join(text) if model.is_whole(text) else UNKNOWN


class Whisper:
    def __init__(self, name, language='hi', prompt='hindi', threads=THREADS):
        from faster_whisper import WhisperModel
        self.model = WhisperModel(model_path(name), device='cpu', compute_type='int8', cpu_threads=threads)
        self.options = {'language': language, 'initial_prompt': PROMPTS.get(prompt), 'beam_size': 1,
                        'without_timestamps': True, 'condition_on_previous_text': False, 'temperature': 0.0,
                        'max_new_tokens': 60}

    def transcribe(self, samples):
        segments, _ = self.model.transcribe(samples.astype(np.float32) / 32768, **self.options)
        return ' '.join(s.text.strip() for s in segments if s.no_speech_prob < 0.8).strip()


class Sherpa:
    """Two newer recognisers for Indian speech, run with sherpa-onnx.

    The files of udgamlabs/Shruti-ONNX have the form of a Moonshine model, those of DewaCodes/svarupa-asr-0.6b a
    transducer that listens piece by piece."""

    def __init__(self, name, threads=THREADS):
        from sherpa_onnx import OfflineRecognizer, OnlineRecognizer
        at = lambda file: os.path.join(model_path(name), file)                                          # noqa: E731
        self.before, self.after = (0.5, 1.5) if name == 'svarupa' else (0.0, 0.3)       # seconds of silence it needs
        if name == 'svarupa':
            self.model = OnlineRecognizer.from_transducer(
                tokens=at('tokens.txt'), encoder=at('encoder.int8.onnx'), decoder=at('decoder.int8.onnx'), joiner=at('joiner.int8.onnx'),
                num_threads=threads)
        else:
            self.model = OfflineRecognizer.from_moonshine(
                at('preprocess.onnx'), at('encode.onnx'), at('uncached_decode.onnx'), at('cached_decode.onnx'), at('tokens.txt'),
                num_threads=threads)

    def transcribe(self, samples):
        quiet = [np.zeros(int(RATE * s), np.float32) for s in (self.before, self.after)]
        stream = self.model.create_stream()
        stream.accept_waveform(RATE, np.concatenate([quiet[0], samples.astype(np.float32) / 32768, quiet[1]]))
        if hasattr(self.model, 'is_ready'):
            stream.input_finished()
            while self.model.is_ready(stream):
                self.model.decode_stream(stream)
            return self.model.get_result(stream).strip()
        self.model.decode_stream(stream)
        return stream.result.text.strip()


class VoskThen:
    """Vosk first: it is quick, but it only knows the commands on its list. If it hears none of them,
    another engine listens to the same sound, one that also writes down other sentences."""

    def __init__(self, second):
        self.vosk = VoskPair()
        self.second = make_engine(second, threads=2)

    def transcribe(self, samples):
        text = self.vosk.transcribe(samples)
        return self.second.transcribe(samples) if text in ('', UNKNOWN) else text


def make_engine(name, threads=THREADS):
    if name == 'vosk':
        return VoskPair()
    if name.startswith('vosk-then-'):
        second = name.removeprefix('vosk-then-')
        return VoskThen('whisper-tiny-hinglish' if second == 'whisper-tiny' else second)
    if name in ('shruti-hi', 'svarupa'):
        return Sherpa(name, threads)
    if name in ('whisper-tiny-hinglish', MINE):         # it was trained to write Hindi in Roman letters
        return Whisper(name, language='en', prompt='roman', threads=threads)
    return Whisper(name, threads=threads)


def best_engine():
    """Your own model if there is one, otherwise the one that was best on my recordings, otherwise the small one."""
    there = [name for name in (MINE, 'svarupa') if os.path.isdir(os.path.join(MODEL_DIR, name))]
    return f"vosk-then-{[*there, 'whisper-tiny'][0]}"


DEFAULT_ENGINE = best_engine()


# --- the same in a process of its own ------------------------------------------------------------

def _work(connection, name):
    """Runs with low priority, so that the simulation gets the processor first."""
    import signal
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    os.nice(10)
    engine = make_engine(name)
    engine.transcribe(np.zeros(RATE, np.int16))     # the first call is slow, so do it now
    connection.send('ready')
    while True:
        try:
            connection.send(engine.transcribe(connection.recv()))
        except EOFError:
            return


class EngineProcess:
    def __init__(self, name=DEFAULT_ENGINE):
        self.connection, other = multiprocessing.Pipe()
        self.process = multiprocessing.get_context('spawn').Process(target=_work, args=(other, name), daemon=True)
        self.process.start()
        other.close()
        self._receive()

    def _receive(self):
        try:
            return self.connection.recv()
        except EOFError:
            raise RuntimeError('the speech recognition has ended') from None

    def transcribe(self, samples):
        self.connection.send(samples)
        return self._receive()


# --- stop ----------------------------------------------------------------------------------------

class StopListener:
    """Hears "stop", "ruko" and the like while they are spoken, also during a movement or a reply.

    It knows all the commands, not only the stop words. If it knew only those, it would take every
    other sound for one of them."""

    WORDS = {'stop', 'रुको', 'रुक', 'रोको', 'ठहरो', 'स्टॉप'}
    PAIRS = {("don't", 'move'), ('हिलो', 'मत'), ('मत', 'हिलो')}
    SURE, PAIR_SURE = 0.8, 0.6      # confidence that a finished word needs, alone or in a pair
    STEADY = 3          # or: a word that stays in the unfinished text for this many blocks

    def __init__(self):
        self.models = VoskModel(VOSK_ENGLISH, english_phrases()), VoskModel(VOSK_HINDI, hindi_phrases())
        self.steady = [0, 0]

    def reset(self):
        self.steady = [0, 0]
        for m in self.models:
            m.vosk.Reset()

    def feed(self, block):
        """'english' or 'hindi' as soon as a stop word of that language has been heard, otherwise None."""
        heard = [self._hears(i, m.vosk, block) for i, m in enumerate(self.models)]
        return next((language for language, h in zip(('english', 'hindi'), heard) if h), None)

    def _hears(self, i, vosk, block):
        if vosk.AcceptWaveform(block):
            self.steady[i] = 0
            words = json.loads(vosk.Result()).get('result', [])
            sure = [w['word'] for w in words if w['conf'] >= self.PAIR_SURE
                    and (w['word'] not in self.WORDS or w['conf'] >= self.SURE)]
            return self.has_stop(sure)
        words = json.loads(vosk.PartialResult())['partial'].split()
        self.steady[i] = self.steady[i] + 1 if self.has_stop(words) else 0
        return self.steady[i] >= self.STEADY

    @classmethod
    def has_stop(cls, words):
        return bool(cls.WORDS & set(words)) or bool(cls.PAIRS & set(zip(words, words[1:])))


# --- sound ---------------------------------------------------------------------------------------

def read_wav(path, pad=0.4):
    """Any 16-bit WAV file as 16 kHz samples, with a little silence around it."""
    with wave.open(path) as f:
        if f.getsampwidth() != 2:
            raise ValueError(f'{path} is not a 16-bit WAV file')
        audio = np.frombuffer(f.readframes(f.getnframes()), np.int16).reshape(-1, f.getnchannels())
        rate = f.getframerate()
    return resample(audio.mean(axis=1), rate, pad)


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
