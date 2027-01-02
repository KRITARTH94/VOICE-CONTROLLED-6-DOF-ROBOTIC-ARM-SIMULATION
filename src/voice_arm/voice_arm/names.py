"""Names of learned movements. Besides the 15 in commands.py, any one or two words that mean nothing else.

The names that exist are simply the files in skills/, so they survive a restart and nothing has to be kept in step.
"""
import os
import re

from .commands import SKILL_NAMES, Unclear
from .words import FILLER, fold, Word

ALLOWED = re.compile(r'[^\W\d]{3,20}(_[^\W\d]{2,20})?')         # also a file name, so nothing but letters
CALLED = {fold(w) for w in 'called named name naam नाम'.split()}
AROUND = {fold(w) for w in (                                    # words around the name in "let me teach you ..."
    'learn teach seekho sikho seekh sikh sikhata sikhati sikhaunga sikhaungi hoon hun seekhna sikhna sikhao let me you us now new movement move '
    'trick thing something a an the this it is will i want to show watch how do karna karo ek nayi naya cheez chalo ab yeh ye isko ise iska is ka ki '
    'hai tum tumhe mujhe se ko lo jao called named name naam please remember as और').split()}


NO_NAME = {fold(w) for w in 'to the your my how from about for'.split()}
TEACH = {fold(w) for w in 'learn teach seekho sikho seekh सीखो सीख'.split()}


def is_lesson(words):
    """"learn ...", "... seekho" or "let me teach you a movement called ..."."""
    texts = [w.text for w in words if w.text not in FILLER and w.text != ',']
    return bool(texts) and (texts[0] in TEACH or texts[-1] in TEACH or bool(set(texts) & TEACH and set(texts) & CALLED))


def folder():
    return os.environ.get('VOICE_ARM_SKILLS') or os.path.join(os.environ.get('VOICE_ARM_DIR', '.'), 'skills')


def own_names():
    """The names that you made up, for example ['twirl', 'happy_dance']."""
    try:
        files = os.listdir(folder())
    except FileNotFoundError:
        return []
    return [f[:-5] for f in files if f.endswith('.json') and f[:-5] not in SKILL_NAMES and ALLOWED.fullmatch(f[:-5])]


def mark(words):
    """Replace every known name by one Word of the kind "skill", so that the rest treats it like "dance"."""
    names = {tuple(map(fold, name.split('_'))): name for name in own_names()}
    if not names:
        return words
    out, i = [], 0
    while i < len(words):
        for length in (2, 1):
            name = names.get(tuple(w.text for w in words[i:i + length]))
            if name:
                out.append(Word(name, (('skill', name),), said=name.replace('_', ' ')))
                i += length
                break
        else:
            out.append(words[i])
            i += 1
    return out


def new_name(words):
    """The name in "learn twirl", "let me teach you a movement called happy dance", "jhoola seekho". Raises Unclear."""
    texts = [w.text for w in words]
    called = [i for i, t in enumerate(texts) if t in CALLED]
    if not called and any(a in TEACH and b in NO_NAME for a, b in zip(texts, texts[1:])):
        raise Unclear('I can learn movements. For example, say learn twirl, and then move me.')     # "learn to cook"
    rest = words[called[-1] + 1:] if called and called[-1] + 1 < len(words) else words
    rest = [w for w in rest if w.text not in AROUND and w.text not in FILLER and w.text != ',']
    if not rest:
        raise Unclear('How shall I call it? For example, learn twirl.')
    if len(rest) > 2 or any(w.meanings for w in rest):
        raise Unclear('That name sounds like a command. Please take another one, with one or two words.')
    # As you wrote it. Hindi letters become Latin ones, as everywhere in the program.
    name = '_'.join(w.said.lower() if w.said.isascii() and w.said.isalpha() else w.text for w in rest)
    if not ALLOWED.fullmatch(name):
        raise Unclear('That name is too short. Please take another one.')
    return name
