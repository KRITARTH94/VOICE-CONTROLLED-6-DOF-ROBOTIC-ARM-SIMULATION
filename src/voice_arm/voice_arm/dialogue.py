"""Short answers in a conversation: yes, no, "that was wrong", "forget my data", and how to undo something."""
from .commands import Command
from .words import fold

YES, NO, WRONG, POLITE, FORGET, DATA_WORDS = ({fold(w) for w in words.split()} for words in (
    'yes yeah yep yup sure correct right exactly haan han ha ji bilkul sahi theek thik ok okay हाँ हां जी बिल्कुल सही ठीक ओके यस',
    'no nope nah nahi nahin na नहीं नही ना नो',
    'wrong galat गलत ग़लत रॉन्ग',
    'please do it that keep hai kar karo do the is was so this ye yeh tha thi है करो कर दो यह ये था thats and i said you did me ने',
    'forget delete erase bhul bhool jao mita mitao भूल मिटा मिटाओ जाओ',
    'data memory डेटा डाटा याददाश्त'))
ANSWER_WITHIN = 8.0             # seconds for "haan" or "yes", after the question has been spoken
SPOKEN = 14.0                   # letters per second of the voice
SECOND_TRY = 30.0               # seconds in which the next sentence counts as a second try

MOVEMENTS = 'move_by', 'move_joint', 'go_to_pose', 'wave', 'point_at', 'do'


def yes_or_no(words):
    """True, False or None, if the sentence is something else."""
    texts = [w.text for w in words if w.text != ',']
    rest = set(texts) - POLITE
    if not rest or len(texts) > 5:
        return None
    if rest <= NO | YES and rest & NO:
        return False
    return True if rest <= YES else None


def says_wrong(words):
    """The words after "wrong" (maybe none), or None if that was not said. Only at the beginning, or in a short sentence."""
    texts = [w.text for w in words]
    for i, text in enumerate(texts):
        if text in WRONG and set(texts[:i]) <= POLITE | NO | {','}:
            rest = [w for w in words[i + 1:]]
            while rest and rest[0].text in POLITE - {fold('do')} | {','}:
                rest.pop(0)
            return rest
    return None


def says_forget_data(words):
    texts = {w.text for w in words}
    return bool(texts & FORGET) and bool(texts & DATA_WORDS)


def undo(commands):
    """Commands that take back the last one, or [] if that is not possible."""
    last = commands[-1]
    if last.action in MOVEMENTS:
        return [Command('go_to_pose', 'previous')]
    if last.action == 'pick':
        return [Command('place', '')]
    if last.action == 'swap':
        return [last]
    if last.action == 'set_speed':
        return [Command('set_speed', {'faster': 'slower', 'slower': 'faster'}[last.target])]
    if last.action == 'wall' and last.target.startswith('add'):
        return [Command('wall', 'remove')]
    return []
