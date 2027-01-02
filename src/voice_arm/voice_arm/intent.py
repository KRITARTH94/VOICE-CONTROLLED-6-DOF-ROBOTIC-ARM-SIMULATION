"""The text classifier: what kind of command is this sentence?

It is trained on the example sentences in data/commands/*.csv with scripts/train_commands.sh.
How it works: every sentence is cut into pieces of 2 to 5 letters. TF-IDF counts them and gives rare
pieces more weight. Logistic regression learns how much each piece speaks for each kind of command.
Details such as "red" or "ten" are replaced by a placeholder first, so that one example with "red"
also teaches "blue".
"""
import csv
from functools import lru_cache
import glob
import os

from .commands import SKILL_NAMES
from .words import DATA, FILLER, split_words

MODEL_FILE = os.path.join(os.environ.get('VOICE_ARM_DIR', '.'), 'trained', 'commands.joblib')
SURE = 0.45                 # chance the winner needs
SURE_WITH_UNKNOWN = 0.70    # the same if the sentence contains a word that is in no example
PLACEHOLDERS = {'colour': 'xcolour', 'other_colour': 'xcolour', 'direction': 'xway', 'number': 'xnum',
                'unit': None, 'joint': 'xjoint', 'place': 'xplace'}
FLAG_WORDS = {'cube': 'xcube', 'wall': 'xwall', 'gripper': 'xhand', 'hand': 'xhand', 'arm': '', 'little': ''}


def counts(words, i):
    """True if the number word is really used as a number: "do" is also "do it", "at" is also "aath"."""
    before, after = words[i - 1] if i else None, words[i + 1] if i + 1 < len(words) else None
    return bool(after and (after.get('unit') or after.get('number')) or before and before.get('flag') == 'joint')


def simplify(words):
    """List of Word -> the text the classifier sees."""
    out = []
    words = [w for w in words if w.text not in FILLER]
    for i, word in enumerate(words):
        kinds = dict(word.meanings)
        if 'number' in kinds and not counts(words, i):
            kinds.pop('number')
        if word.text.replace('.', '').isdigit():
            token = 'xnum'
        elif 'unit' in kinds:
            token = 'xdegree' if kinds['unit'] == 'degree' else 'xlength'
        elif word.text in ('raise', 'lover', 'lift'):   # also about speed, or a cube
            token = word.text + ' xway'
        elif 'direction' in kinds or 'colour' in kinds or 'joint' in kinds or 'number' in kinds \
                or 'place' in kinds or 'other_colour' in kinds:
            token = next(PLACEHOLDERS[k] for k in PLACEHOLDERS if k in kinds)
        elif kinds.get('flag') in FLAG_WORDS:
            token = FLAG_WORDS[kinds['flag']]
        elif 'skill' in kinds and kinds['skill'] not in SKILL_NAMES:
            token = 'dance'                     # a name that you made up
        else:
            token = word.text
        if token and not (token == 'xnum' and out[-1:] == ['xnum']):
            out.append(token)
    return ' '.join(out)


def examples(folder=DATA, varied=True):
    """All example sentences: (intent, sentence). words.csv is not one of them.

    varied=False leaves out the ones made by scripts/make_examples.py."""
    rows = []
    for path in sorted(glob.glob(os.path.join(folder, '*.csv'))):
        if os.path.basename(path) != 'words.csv' and (varied or os.path.basename(path) != 'varied.csv'):
            with open(path, encoding='utf-8') as f:
                rows += [(r['intent'].strip(), r['sentence'].strip()) for r in csv.DictReader(f)]
    return rows


def unknown_words(words, vocabulary):
    return [w.text for w in words if w.text not in vocabulary and not w.meanings and not w.text.replace('.', '').isdigit()]


class IntentModel:
    def __init__(self, pipeline, vocabulary, moving=frozenset()):
        """moving: the words of the examples for "move". "tidy" is known, but not from there."""
        self.pipeline, self.vocabulary, self.moving = pipeline, vocabulary, moving

    @classmethod
    def train(cls, rows):
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        words = [split_words(s) for _, s in rows]
        pipeline = make_pipeline(
            TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 5), sublinear_tf=True),
            LogisticRegression(alpha=1 / 30, class_weight='balanced', max_iter=2000))
        pipeline.fit([simplify(w) for w in words], [intent for intent, _ in rows])
        # Words of the unrelated sentences don't count as known.
        known = {w.text for (intent, _), ws in zip(rows, words) if intent != 'none' for w in ws}
        moving = {w.text for (intent, _), ws in zip(rows, words) if intent == 'move' for w in ws}
        return cls(pipeline, known, moving)

    def unknown(self, words):
        """The words that are in no example of a command and in no word list."""
        return unknown_words(words, self.vocabulary)

    def not_about_moving(self, words):
        return unknown_words(words, self.moving)

    def classify(self, words):
        """(intent, True if sure enough)"""
        chances = self.pipeline.predict_proba([simplify(words)])[0]
        best = int(chances.argmax())
        limit = SURE_WITH_UNKNOWN if self.unknown(words) else SURE
        return str(self.pipeline.classes_[best]), chances[best] >= limit

    def sureness(self, words):
        return float(self.pipeline.predict_proba([simplify(words)])[0].max())

    def save(self, path=MODEL_FILE):
        import joblib
        os.makedirs(os.path.dirname(path), exist_ok=True)
        joblib.dump({'pipeline': self.pipeline, 'vocabulary': self.vocabulary, 'moving': self.moving}, path, compress=3)


_better = None          # the model after learning from you, see memory.py


def use_model(model):
    """Use another classifier from now on. None: the one that came with the program."""
    global _better
    _better = model


def intent_model():
    return _better or stored_model()


@lru_cache(maxsize=1)
def stored_model():
    import joblib
    if not os.path.exists(MODEL_FILE):
        raise FileNotFoundError(f'{MODEL_FILE} is missing. Run scripts/train_commands.sh first.')
    return IntentModel(**joblib.load(MODEL_FILE))
