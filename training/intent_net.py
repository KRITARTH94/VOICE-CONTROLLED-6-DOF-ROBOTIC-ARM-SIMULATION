"""What kind of command is it? A small network, only for the comparison in train_intent.py: it lost against the
logistic regression of voice_arm/intent.py, so the program doesn't use it.

It sees two things: which groups of letters are in the sentence, and (if the encoder is there) the
meaning of the sentence as 384 numbers from multilingual-e5-small, which knows many languages.
"""
from functools import lru_cache
import json
import os
from zlib import crc32

import numpy as np

from voice_arm.intent import simplify, SURE, SURE_WITH_UNKNOWN, unknown_words

ENCODER = os.path.join(os.environ.get('VOICE_ARM_DIR', '.'), 'models', 'e5-small')
BUCKETS = 8192


class Letters:
    """Groups of 2 to 5 letters, counted in a fixed number of buckets."""

    def __init__(self, weight):
        self.weight = weight                # rare groups count more

    @staticmethod
    def count(texts):
        out = np.zeros((len(texts), BUCKETS), np.float32)
        for row, text in zip(out, texts):
            for word in text.split():
                word = f' {word} '
                for n in range(2, 6):
                    for i in range(max(1, len(word) - n + 1)):
                        row[crc32(word[i:i + n].encode()) % BUCKETS] += 1
        return np.log1p(out)

    @classmethod
    def train(cls, texts):
        seen = (cls.count(texts) > 0).sum(0)
        return cls((np.log((1 + len(texts)) / (1 + seen)) + 1).astype(np.float32))

    def __call__(self, texts):
        x = self.count(texts) * self.weight
        return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)


class Encoder:
    """Sentence -> 384 numbers of length 1."""

    def __init__(self, folder=ENCODER):
        import onnxruntime
        from tokenizers import Tokenizer
        self.tokens = Tokenizer.from_file(os.path.join(folder, 'tokenizer.json'))
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = onnxruntime.InferenceSession(os.path.join(folder, 'model.onnx'), options, providers=['CPUExecutionProvider'])
        self.inputs = {i.name for i in self.session.get_inputs()}

    def one(self, sentence):
        ids = np.array([self.tokens.encode('query: ' + sentence).ids[:64]], np.int64)
        feed = {'input_ids': ids, 'attention_mask': np.ones_like(ids), 'token_type_ids': np.zeros_like(ids)}
        hidden = self.session.run(None, {k: v for k, v in feed.items() if k in self.inputs})[0][0]
        mean = hidden.mean(0)
        return (mean / np.linalg.norm(mean)).astype(np.float32)

    def __call__(self, sentences):
        return np.stack([self.one(s) for s in sentences])


def as_said(words):
    return ' '.join(w.said or w.text for w in words)


class IntentNet:
    """The same questions and answers as intent.IntentModel."""

    def __init__(self, letters, encoder, weights, kinds, vocabulary, limits=(SURE, SURE_WITH_UNKNOWN)):
        self.letters, self.encoder, self.weights, self.kinds = letters, encoder, weights, list(kinds)
        self.vocabulary, self.limits = vocabulary, limits
        self.chances = lru_cache(maxsize=512)(self._chances)

    def _chances(self, text, sentence):
        x = self.letters([text])[0]
        if self.encoder:
            x = np.concatenate([x, self.encoder.one(sentence)])
        w1, b1, w2, b2 = self.weights
        out = w2 @ np.maximum(w1 @ x + b1, 0) + b2
        out = np.exp(out - out.max())
        return out / out.sum()

    def unknown(self, words):
        return unknown_words(words, self.vocabulary)

    def classify(self, words):
        chances = self.chances(simplify(words), as_said(words))
        best = int(chances.argmax())
        return self.kinds[best], bool(chances[best] >= self.limits[bool(self.unknown(words))])

    def sureness(self, words):
        return float(self.chances(simplify(words), as_said(words)).max())

    def save(self, path):
        arrays = {f'w{i}': w.astype(np.float16) for i, w in enumerate(self.weights)}
        about = {'kinds': self.kinds, 'vocabulary': sorted(self.vocabulary), 'limits': self.limits, 'encoder': self.encoder is not None}
        np.savez_compressed(path, letters=self.letters.weight, about=json.dumps(about), **arrays)

    @classmethod
    def load(cls, path):
        with np.load(path) as f:
            about = json.loads(str(f['about']))
            weights = [f[f'w{i}'].astype(np.float32) for i in range(4)]
            letters = Letters(f['letters'])
        return cls(letters, Encoder() if about['encoder'] else None, weights, about['kinds'], set(about['vocabulary']), tuple(about['limits']))
