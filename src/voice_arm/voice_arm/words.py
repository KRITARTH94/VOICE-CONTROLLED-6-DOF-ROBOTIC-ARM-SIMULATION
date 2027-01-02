"""Spelling and word lists for English, Hindi script and Hindi in Roman letters.

`fold` turns every word into one simple Roman spelling, so "लाल", "laal" and "lal" become the same.
The word lists are in data/commands/words.csv. Add a spelling there if a word is not recognised.
"""
import csv
from dataclasses import dataclass, field
from functools import lru_cache
import os
import re
import unicodedata

DATA = os.path.join(os.environ.get('VOICE_ARM_DIR', '.'), 'data', 'commands')

CONSONANTS = dict(zip('कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह',
                      'k kh g gh n ch ch j jh n t th d dh n t th d dh n p f b bh m y r l v sh sh s h'.split()))
VOWELS = dict(zip('अआइईउऊऋएऐओऔऑऍ', 'a a i i u u ri e ai o au o e'.split()))
SIGNS = dict(zip('ािीुूृेैोौॉॅ', 'a i i u u ri e ai o au o e'.split()))
NASAL, NUKTA, VIRAMA = 'ंँ', '़', '्'
DIGITS = {ord('०') + i: str(i) for i in range(10)}
DEVANAGARI = re.compile('[\u0900-\u097f]')


def to_roman(word):
    """One word in Hindi script -> Roman letters: 'डिब्बा' -> 'dibba'."""
    sounds = []                             # [consonant, vowel]; vowel '?' is the unwritten short a
    for letter in unicodedata.normalize('NFD', word):
        if letter in CONSONANTS:
            sounds.append([CONSONANTS[letter], '?'])
        elif letter in SIGNS and sounds:
            sounds[-1][1] = SIGNS[letter]
        elif letter == VIRAMA and sounds:
            sounds[-1][1] = ''
        elif letter in VOWELS:
            sounds.append(['', VOWELS[letter]])
        elif letter in NASAL and sounds:
            sounds[-1][1] = sounds[-1][1].replace('?', 'a')
            sounds.append(['n', ''])
        elif letter not in NUKTA and not DEVANAGARI.match(letter):
            sounds.append([letter, ''])
    # The short a is not spoken at the end of a word, and between "vowel consonant _ consonant vowel".
    for i in range(len(sounds) - 1, -1, -1):
        if sounds[i][1] == '?':
            last = i == len(sounds) - 1 and i > 0
            between = 0 < i < len(sounds) - 1 and sounds[i - 1][1] and sounds[i + 1][1] and sounds[i + 1][0]
            sounds[i][1] = '' if last or between else 'a'
    return ''.join(c + v for c, v in sounds)


FOLDS = [(r"[^a-z0-9.]", ''), ('chh', 'ch'), ('ph', 'f'), ('aa+', 'a'), ('ee+|ii+', 'i'), ('oo+|uu+', 'u'), ('w', 'v'),
         ('z', 'j'), ('q', 'k'), ('x', 'ks'), ('c(?!h)', 'k'), (r'([a-z])\1+', r'\1'),
         ('(?<=[aeiou])y(?=[aeiou])', ''), ('ei', 'e')]


@lru_cache(maxsize=20000)
def fold(word):
    """The simple spelling of one word."""
    word = word.lower()
    if DEVANAGARI.search(word):
        word = to_roman(word)
    for pattern, new in FOLDS:
        word = re.sub(pattern, new, word)
    return word


# Words that change nothing.
FILLER = {fold(w) for w in 'oho yaar yar यार hey whoa wow alright oh well somewhere neatly nicely kindly properly exactly simply carefully the please robot now ok okay kripya zara plz कृपया अब ab अच्छा achha acha '
          'द da just can could would you um uh'.split()}


# Hindi words that are also English ones. They don't show which language a sentence is in.
ENGLISH_TOO = {fold(w) for w in 'a do me or hi par per age band char hat to so us tab tel bus pay hero'.split()}


@dataclass(frozen=True)
class Word:
    """A word of a sentence. `meanings` maps a kind ("colour") to a meaning ("red")."""
    text: str
    meanings: tuple = ()
    hindi: bool = False
    said: str = field(default='', compare=False)        # as it was written

    def get(self, kind):
        return dict(self.meanings).get(kind)


class WordList:
    def __init__(self, path=os.path.join(DATA, 'words.csv')):
        self.entries, self.hindi, english = {}, set(), set()
        with open(path, encoding='utf-8') as f:
            for row in csv.DictReader(f):
                for column in ('english', 'hindi'):
                    for spelling in row[column].split():
                        key = fold(spelling)
                        if column == 'english':
                            english.add(key)
                        elif not self._english_in_hindi_script(row, spelling):
                            self.hindi.add(key)
                        kind = 'flag' if row['kind'] == 'word' else row['kind']
                        if kind != 'hindi_word':
                            self.entries.setdefault(key, {}).setdefault(kind, row['meaning'])
        self.hindi -= english | ENGLISH_TOO
        self.long = [k for k in self.entries if len(k) >= 6]

    @staticmethod
    def _english_in_hindi_script(row, spelling):
        """Speech engines write "red" as "रेड". That alone does not make a sentence Hindi."""
        if not DEVANAGARI.search(spelling):
            return False
        sound = fold(spelling)
        for word in row['english'].split():
            a, b = _bones(sound), _bones(fold(word))
            if a[:1] == b[:1] and _distance(a, b) <= (1 if len(a) > 2 else 0):
                return True
        return False

    def look_up(self, text):
        key = fold(text)
        found = self.entries.get(key)
        if found is None and len(key) >= 6 and key not in self.hindi:     # one wrong letter in a long word
            near = [k for k in self.long if abs(len(k) - len(key)) <= 1 and _distance(k, key) == 1]
            found = self.entries[near[0]] if len({str(self.entries[k]) for k in near}) == 1 else None
        return Word(key, tuple((found or {}).items()), key in self.hindi, text)


def _bones(word):
    return re.sub('[aeiouy]', '', re.sub('^k(?=ent)', 's', word))


def _distance(a, b):
    """How many letters must be changed, added or removed."""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1]


@lru_cache(maxsize=1)
def word_list():
    return WordList()


# Spelled differently before the folding, because they would turn into another word: "pile" into "peele" (yellow),
# "kaam" (work) into "kam" (less).
NOT_THE_SAME = {'pile': 'heap', 'piled': 'heap', 'piles': 'heap', 'whats': 'what', "what's": 'what', 'kaam': 'karya', 'काम': 'karya',
                'अरे': 'oho', 'arre': 'oho', 'arey': 'oho'}        # not the English "are"


def split_words(sentence):
    """Sentence -> list of Word. Commas become words of their own, other punctuation goes away."""
    text = unicodedata.normalize('NFC', sentence).lower().translate(DIGITS)
    text = text.replace('°', ' degrees ').replace('’', "'").replace('-', ' ')
    text = re.sub(r'(\d)\s*([^\W\d])', r'\1 \2', text)
    text = re.sub(r'(?<!\d)\.|\.(?!\d)|[!?;:"।|()]', ' ', text)
    text = re.sub(r'(?<!\d),|,(?!\d)', ' , ', text)
    look_up = word_list().look_up
    return [Word(',') if t == ',' else look_up(NOT_THE_SAME.get(t, t)) for t in text.split()]


def read_number(words):
    """Value of the number that ends the list, and how many words it has. (None, 0) without one.

    'one hundred and twenty', 'twenty five', 'das', 'ek sau bees', 'saadhe teen', '2.5'
    """
    best = (None, 0)
    for n in range(1, min(6, len(words)) + 1):
        value = _value(words[-n:])
        if value is not None:
            best = (value, n)
    return best


def _value(words):
    texts = [w.text for w in words]
    if len(words) == 1:
        if re.fullmatch(r'\d+(\.\d+)?', texts[0]):
            return float(texts[0])
        number = words[0].get('number')
        return float(number) if number is not None else None
    if texts == ['half', 'a']:
        return 0.5
    if texts[0] in ('sadhe',):              # "saadhe teen" is three and a half
        rest = _value(words[1:])
        return rest + 0.5 if rest is not None else None
    points = [i for i, t in enumerate(texts) if t in ('point', 'dashamlav')]
    if points:
        i = points[0]
        whole, digits = _value(words[:i]) if i else None, [_value([w]) for w in words[i + 1:]]
        if whole is None or not digits or any(d is None or d > 9 or d % 1 for d in digits):
            return None
        return whole + float('0.' + ''.join(str(int(d)) for d in digits))
    if len(texts) > 3 and texts[-3:] == ['and', 'a', 'half']:           # "twelve and a half"
        whole = _value(words[:-3])
        return whole + 0.5 if whole is not None and whole % 1 == 0 else None
    hundreds = [i for i, w in enumerate(words) if w.get('number') == '100']
    if hundreds:
        i = hundreds[0]
        front = 1.0 if texts[:i] in ([], ['a']) else _value(words[:i])
        rest = words[i + 1:]
        if rest and rest[0].text == 'and':
            rest = rest[1:] or [Word('?')]
        back = _value(rest) if rest else 0.0
        if front is None or back is None or not 1 <= front <= 9 or back >= 100:
            return None
        return 100 * front + back
    if len(words) == 2:                     # twenty five
        tens, ones = _value(words[:1]), _value(words[1:])
        english = not words[0].hindi and not words[1].hindi
        if english and tens in range(20, 100, 10) and ones in range(1, 10) and not texts[1].isdigit():
            return tens + ones
    return None
