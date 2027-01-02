"""The sentences the speech engine listens for.

Vosk is told every phrase in advance. It then only has to choose between these instead of between all
English words, which makes it far more reliable. Anything else comes back as "[unk]" (unknown).
"""
from .commands import JOINTS, SKILL_NAMES
from .intent import examples
from .words import DEVANAGARI, split_words

UNKNOWN = '[unk]'
COLOURS = ('red', 'green', 'blue')
TENS = 'twenty thirty forty fifty sixty seventy eighty ninety'.split()
ONES = 'one two three four five six seven eight nine'.split()
TEENS = 'ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
# Listed in spoken order of preference: the model gets every spelling it knows.
CENTIMETRES = ('centimeters', 'centimetres')
GRIPPER = ('gripper', 'hand', 'claw')


def numbers_up_to_99():
    return ONES + TEENS + TENS + [f'{t} {o}' for t in TENS for o in ONES]


def single_commands():
    """Every single command, as plain sentences."""
    out = ['go home', 'stand up', 'faster', 'slower', 'go faster', 'go slower', 'put it down',
           'save it', 'forget it']
    distances = [n for n in numbers_up_to_99() if n != 'one']
    for direction in ('left', 'right', 'forward', 'back', 'up', 'down'):
        out.append(f'move {direction}')
        for unit in CENTIMETRES:
            out += [f'move {direction} {n} {unit}' for n in distances]
            out.append(f'move {direction} one {unit[:-1]}')
    for name, (_, signs) in JOINTS.items():
        the = '' if name.startswith('joint') else 'the '
        for direction in signs:
            out.append(f'turn {the}{name} {direction}')
            out += [f'turn {the}{name} {direction} {n} degrees'
                    for n in TEENS + TENS + ['five', 'forty five', 'one hundred', 'one hundred and eighty']]
    for word in GRIPPER:
        out += [f'open the {word}', f'close the {word}']
    for colour in COLOURS:
        out += [f'pick up the {colour} cube', f'pick up the {colour} block', f'grab the {colour} cube']
    out += ['put it down on the left', 'put it down on the right', 'put it down in the middle']
    for name in SKILL_NAMES:
        out += [f'learn {name}', f'do {name}', f'practise {name}', f'practice {name}']
        out += [f'do {name} at the {colour} cube' for colour in COLOURS]
    return out


def joined_commands():
    """Pairs with "then". Not every pair: enough for the model to expect "then" after any command
    ending and before any command beginning."""
    colours = [f'pick up the {c} cube' for c in COLOURS]
    first = [*colours, 'go home', 'stand up', 'open the hand', 'close the hand', 'open the gripper',
             'close the gripper', 'put it down', 'put it down on the left', 'put it down on the right',
             'put it down in the middle']
    for direction in ('left', 'right', 'forward', 'back', 'up', 'down'):
        first += [f'move {direction}', *(f'move {direction} {n} centimeters' for n in ('five', 'ten', 'twenty'))]
    for name in ('base', 'hand'):
        first += [f'turn the {name} {side} {n} degrees' for side in ('left', 'right') for n in ('ten', 'thirty')]
    return [f'{a} then {b}' for a in first for b in first if a != b]


STOP_ENGLISH = ['stop', 'stop stop', 'please stop', "don't move", 'halt']
STOP_HINDI = ['रुको', 'रुक जाओ', 'रुको रुको', 'रुक', 'रोको', 'हिलो मत', 'मत हिलो', 'ठहरो', 'स्टॉप']


def english_phrases():
    # "stop" and "then" stand alone as well, so they can appear anywhere in a sentence.
    # Hindi in Roman letters is left out: this model would only mistake English words for it.
    mine = [s.lower() for intent, s in examples(varied=False)
            if intent != 'none' and s.isascii() and not any(w.hindi for w in split_words(s))]
    return ['then', 'please', *STOP_ENGLISH, *single_commands(), *joined_commands(), *mine]


COLOUR_WORDS = [('लाल', 'लाल', 'लाल'), ('हरा', 'हरे', 'हरी'), ('नीला', 'नीले', 'नीली'), ('रेड',) * 3, ('ग्रीन',) * 3,
                ('ब्लू',) * 3]
WAYS = 'बाएं दाएं ऊपर नीचे आगे पीछे लेफ्ट राइट'.split()
HINDI_NUMBERS = ('एक दो तीन चार पांच छह सात आठ नौ दस बारह पंद्रह बीस पच्चीस तीस चालीस पचास साठ '
                 'नब्बे टेन ट्वेंटी थर्टी').split()


def hindi_phrases():
    mine = [s for intent, s in examples(varied=False) if intent != 'none' and DEVANAGARI.search(s)]
    out = ['फिर', 'उसके बाद', 'और फिर', *STOP_HINDI, *mine]
    for one, many, _ in COLOUR_WORDS:
        out += [f'{one} डिब्बा उठाओ', f'{many} डिब्बे को उठाओ', f'{one} क्यूब उठाओ', f'{one} क्यूब को पिक करो',
                f'{one} क्यूब उठाओ और उसके बाद', f'{one} डिब्बा उठाओ फिर']
        out += [f'{one} डिब्बा {other} डिब्बे के ऊपर रखो' for _, other, _ in COLOUR_WORDS if other != many]
    for way in WAYS:
        out += [f'{way} जाओ', f'{way} करो', f'{way} चलो', f'इसको {way} तरफ रखो', f'इसे {way} रख दो']
        for n in HINDI_NUMBERS:
            out += [f'{n} सेंटीमीटर {way} जाओ', f'{way} {n} सेंटीमीटर', f'{way} में {n} डिग्री घुमाओ']
    return out


def phrases(sentences, knows_word):
    """(usable sentences, words the model doesn't know). knows_word(word) -> bool."""
    unknown, usable = set(), []
    for phrase in sentences:
        missing = [w for w in phrase.split() if not knows_word(w)]
        unknown.update(missing)
        if not missing:
            usable.append(phrase)
    return sorted(set(usable)), sorted(unknown)
