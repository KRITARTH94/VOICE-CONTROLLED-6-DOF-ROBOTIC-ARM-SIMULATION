"""What the arm learns from you, sentence by sentence. Everything is in the folder memory/, only on your computer.

sentences.jsonl   sentences that you confirmed or corrected, each with its plan
words.json        new words: "crimson" means red
commands.json     commands that you made up: "tea time" means pick up the red cube, then put it on the left

After each new sentence the classifier is trained again and asked about the frozen test sentences. If it
knows one of them less well than before, the change is taken back. So a wrong correction can't spoil
what already worked.
"""
import copy
import csv
import json
import os
import shutil
import threading
import time
import wave

import numpy as np

from .abilities import check, to_command, to_step
from .commands import Command, Unclear
from .intent import IntentModel, simplify, stored_model, use_model
from .notation import expected
from .understand import is_hindi, NO_NUMBERS, parse, read_commands, says_stop, understand, Understood
from .words import DATA, FILLER, split_words, Word, word_list

HERE = os.environ.get('VOICE_ARM_DIR', '.')
LIBRARY = os.path.join(HERE, 'trained', 'plans.jsonl')
TESTS = 'typed', 'appendix', 'free'
CLOSE, MOST_WORDS = 0.55, 9      # how alike a sentence and a lesson must be (0 to 1); longer sentences say too much else
COUNTS = 5.0                    # how much more a sentence of yours counts than one that came with the program
# Kind of command in the classifier for each action. Plans with several steps are remembered word for word only.
INTENTS = {'go_to_pose home': 'home', 'go_to_pose upright': 'upright', 'go_to_pose previous': 'previous', 'move_by': 'move', 'move_joint': 'turn',
           'gripper open': 'open', 'gripper close': 'close', 'set_speed faster': 'faster', 'set_speed slower': 'slower', 'wall add': 'wall_add',
           'wall remove': 'wall_remove', 'answer where': 'where', 'answer holding': 'holding', 'answer table': 'table', 'answer last': 'last',
           **{a: a for a in ('pick', 'place', 'stack', 'wave', 'draw', 'repeat', 'help', 'learn', 'save', 'forget', 'do', 'practise', 'put_at',
                             'swap', 'tower', 'line_up', 'push', 'refine')}, 'point_at': 'point'}
COLOURS = ('red', 'green', 'blue')


# A word that can never mean this command.
OPPOSITES = {('gripper', 'open'): 'close', ('gripper', 'close'): 'open', ('set_speed', 'faster'): 'slow', ('set_speed', 'slower'): 'fast',
             ('wall', 'add'): 'remove'}


class Refused(Unclear):
    """A lesson that would do harm."""


def intent_of(commands):
    """'pick' for [Command('pick', ...)], and for a pick and place of the same cube 'place'."""
    if len(commands) == 2 and [c.action for c in commands] == ['pick', 'place']:
        return 'place'
    if len(commands) != 1:
        return None
    c = commands[0]
    return INTENTS.get(f"{c.action} {(c.target.split() or [''])[0]}") or INTENTS.get(c.action)


def details_of(commands):
    """{kind: meanings} that a plan needs from the words: colours, directions, joints, the middle."""
    out = {'colour': [], 'direction': [], 'joint': [], 'place': []}
    for command in commands:
        step = to_step(command)
        out['colour'] += [v for k, v in step.items() if k != 'do' and v in COLOURS]
        out['direction'] += [step[k] for k in ('way', 'also', 'where') if step.get(k) in ('left', 'right', 'up', 'down', 'forward', 'back')]
        out['joint'] += [command.target] if command.action == 'move_joint' else []
        out['place'] += ['middle'] if step.get('where') == 'middle' else []
    return out


def plain(words):
    return ' '.join(w.text for w in words if w.text not in FILLER and w.text != ',')


class Memory:
    def __init__(self, folder=None):
        self.folder = folder or os.environ.get('VOICE_ARM_MEMORY') or os.path.join(HERE, 'memory')
        self.lock, self.examples, self.known, self.library = threading.RLock(), None, None, None
        self.fixed, self.lessons = None, None
        self._read()
        self._apply_words()
        if self.sentences:
            self._train()

    # --- files ---------------------------------------------------------------------------------

    def _path(self, name):
        return os.path.join(self.folder, name)

    def _read(self):
        def load(name, empty):
            try:
                with open(self._path(name), encoding='utf-8') as f:
                    return json.load(f) if name.endswith('.json') else [json.loads(line) for line in f if line.strip()]
            except FileNotFoundError:
                return empty
        self.sentences = load('sentences.jsonl', [])
        self.words, self.commands = load('words.json', {}), load('commands.json', {})

    def _write(self):
        os.makedirs(self.folder, exist_ok=True)
        for name, text in (('sentences.jsonl', ''.join(json.dumps(s, ensure_ascii=False) + '\n' for s in self.sentences)),
                           ('words.json', json.dumps(self.words, ensure_ascii=False, indent=1)),
                           ('commands.json', json.dumps(self.commands, ensure_ascii=False, indent=1))):
            with open(self._path(name + '.new'), 'w', encoding='utf-8') as f:       # swapped, so a crash can't leave half a file
                f.write(text)
            os.replace(self._path(name + '.new'), self._path(name))

    def log(self, text):
        os.makedirs(self.folder, exist_ok=True)
        with open(self._path('log.txt'), 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + text + '\n')

    def forget_everything(self):
        """"Forget my data": everything in the folder goes away, and the program knows only what it came with."""
        with self.lock:
            self._remove_words()
            shutil.rmtree(self.folder, ignore_errors=True)
            self.sentences, self.words, self.commands = [], {}, {}
            use_model(None)

    # --- asking --------------------------------------------------------------------------------

    def recall(self, sentence):
        """The plan for a sentence that you taught or confirmed in exactly these words, or None."""
        words = split_words(sentence)
        if says_stop(words):
            return None
        key = plain(words)
        steps = self.commands.get(key) or next((s['plan'] for s in reversed(self.sentences) if s['key'] == key), None)
        return [to_command(check(step)) for step in steps] if steps else None

    def understand(self, sentence):
        """Everything together: your own words first, then the rules, then the nearest lesson. Raises Unclear."""
        commands = self.recall(sentence)
        if commands:
            return Understood(commands, is_hindi(split_words(sentence)))
        try:
            return understand(sentence)
        except Unclear as reason:
            commands = self.nearest(sentence)
            if commands is None:
                raise
            return Understood(commands, reason.hindi)

    def nearest(self, sentence):
        """The plan of the lesson that is most like this sentence, or None. Only asked if the rules refuse the sentence.

        "say hi to my mum" is close to the lesson "say hi to my friends". Every colour, direction, number and "not"
        must agree with the plan, so that a lesson about red is never used for blue."""
        words = [w for w in split_words(sentence) if w.text not in FILLER]
        if not self.sentences or not words or says_stop(words) or len(words) > MOST_WORDS:
            return None
        if any(w.get('flag') == 'negation' or w.get('unit') or w.get('number') and w.text not in NO_NUMBERS or w.text.isdigit() for w in words):
            return None                         # "not", and numbers that a lesson can't know
        vectorizer = stored_model().pipeline.steps[0][1]
        with self.lock:
            if self.lessons is None or self.lessons.shape[0] != len(self.sentences):
                self.lessons = vectorizer.transform([simplify([w for w in split_words(s['sentence']) if w.text not in FILLER])
                                                     for s in self.sentences])
            near = np.asarray((self.lessons @ vectorizer.transform([simplify(words)]).T).todense()).ravel()
            for i in np.argsort(-near):
                if near[i] < CLOSE:
                    return None
                commands = [to_command(check(step)) for step in self.sentences[i]['plan']]
                wanted = details_of(commands)
                said = {kind: {w.get(kind) for w in words} - {None} for kind in wanted}
                if all(said[kind] <= set(wanted[kind]) for kind in wanted) and not any(w.get('other_colour') for w in words) \
                        and set(wanted['colour']) <= said['colour']:
                    return commands
        return None

    def similar(self, sentence, count=8):
        """The sentences most like this one, each with its steps: examples for the language model. Yours count first."""
        with self.lock:
            if self.library is None:
                self.library = self._library()
                simple = [simplify(split_words(s)) for s, _ in self.library]
                self.shelf = stored_model().pipeline.steps[0][1].transform(simple)
                self.kinds = stored_model().pipeline.predict_proba(simple).argmax(axis=1)
            vectorizer = stored_model().pipeline.steps[0][1]
            wanted = vectorizer.transform([simplify(split_words(sentence))])
            # Alike in letters, and of a kind that the classifier finds likely. Letters alone would mostly match filler words.
            likely = stored_model().pipeline.predict_proba([simplify(split_words(sentence))])[0]
            near = np.asarray((self.shelf @ wanted.T).todense()).ravel() + likely[self.kinds]
            out, used = [], []
            if self.sentences:
                mine = vectorizer.transform([simplify(split_words(s['sentence'])) for s in self.sentences])
                close = np.asarray((mine @ wanted.T).todense()).ravel()
                out = [(self.sentences[i]['sentence'], self.sentences[i]['plan']) for i in np.argsort(-close)[:count // 2] if close[i] > 0.1]
            for i in np.argsort(-near):
                if len(out) >= count:
                    break
                sentence, steps = self.library[i]
                if used.count(steps) < (2 if steps else 1):               # eight times the same plan would teach the model nothing
                    out.append((sentence, steps))
                    used.append(steps)
            return out[::-1]                            # the most similar one last, right before the question

    @staticmethod
    def _library():
        """Example sentences with their plans, made by scripts/make_library.py."""
        if not os.path.exists(LIBRARY):
            return [('go home', [{'do': 'go', 'pose': 'home'}])]
        with open(LIBRARY, encoding='utf-8') as f:
            return [tuple(json.loads(line)) for line in f]

    def may_mean(self, sentence, commands):
        """False if it is pointless to ask: the sentence already contradicts these commands."""
        words = [w for w in split_words(sentence) if w.text not in FILLER]
        try:
            self._must_not_contradict(words, commands)
        except Refused:
            return False
        return bool(words) and not says_stop(words)

    def keep_sound(self, samples, sentence):
        """The sound of a sentence that you confirmed, for scripts/train_voice.sh. 16 bit, 16000 samples a second."""
        folder = self._path('sounds')
        os.makedirs(folder, exist_ok=True)
        name = time.strftime('%Y%m%d-%H%M%S-') + f'{time.time_ns() % 1000000:06d}'
        with wave.open(os.path.join(folder, name + '.wav'), 'wb') as f:
            f.setparams((1, 2, 16000, 0, 'NONE', ''))
            f.writeframes(np.asarray(samples, '<i2').tobytes())
        with open(os.path.join(folder, 'sentences.jsonl'), 'a', encoding='utf-8') as f:
            f.write(json.dumps({'file': name + '.wav', 'sentence': sentence}, ensure_ascii=False) + '\n')

    # --- learning ------------------------------------------------------------------------------

    def teach_command(self, name, commands):
        """"When I say tea time, ..." Refuses names that already mean something."""
        words = [w for w in split_words(name) if w.text not in FILLER]
        key = plain(words)
        if says_stop(words) or any(w.get('flag') in ('stop', 'enough') for w in words):
            raise Refused('That sounds like stop. Stop always means stop.')
        if len(key) < 3:
            raise Refused('That name is too short. Please take another one.')
        try:
            read_commands(words)
        except Unclear:
            pass
        else:
            raise Refused('That already means something. Please take another name.')
        with self.lock:
            self.commands[key] = [to_step(c) for c in commands]
            self._write()

    def learn(self, sentence, commands):
        """Learn that a sentence means this plan. Returns the new words [(word, meaning)]. Takes about a second."""
        words = [w for w in split_words(sentence) if w.text not in FILLER]
        if says_stop(words) or not words:
            raise Refused('That sounds like stop. Stop always means stop.')
        if any(c.action in ('stop', 'remember') for c in commands):
            raise Refused('I cannot learn that.')
        self._must_not_contradict(words, commands)
        fixed = self._came_with_the_program().get(plain(words))
        if fixed and [to_command(s) for s in fixed] != list(commands):
            raise Refused('That already means something. I do not change it.')
        with self.lock:
            before = self.sentences, dict(self.words)
            self._prepare()
            new = self._new_words(words, commands)
            self.words = {**self.words, **{w: list(meaning) for w, meaning in new}}
            self.sentences = [s for s in self.sentences if s['key'] != plain(words)] + [
                {'sentence': sentence, 'key': plain(words), 'plan': [to_step(c) for c in commands], 'when': time.strftime('%Y-%m-%d')}]
            self._apply_words()
            self._train()
            lost = self._lost()
            if lost:
                self._remove_words()
                self.sentences, self.words = before
                self._apply_words()
                self._train()
                self.log(f'not learned: "{sentence}", because then I would not know {lost[:3]}')
                raise Refused('I did not learn that, because then I would forget other things.')
            self._write()
            return [(next(w.said or w.text for w in words if w.text == word), meaning) for word, meaning in new]

    @staticmethod
    def _must_not_contradict(words, commands):
        """Red must never mean blue, and left never right."""
        wanted = details_of(commands)
        for kind in ('colour', 'direction'):
            said = {w.get(kind) for w in words if w.get(kind)}
            if said and wanted[kind] and not said & set(wanted[kind]):
                raise Refused(f'You said {sorted(said)[0]}. I do not learn that it means {wanted[kind][0]}.')
        flags = {w.get('flag') for w in words}
        for command in commands:
            for (action, target), word in OPPOSITES.items():
                if command.action == action and command.target.startswith(target) and word in flags:
                    raise Refused(f'You said {word}. I do not learn that it means the opposite.')

    def _came_with_the_program(self):
        """{sentence: plan} of the examples. These never change."""
        if self.fixed is None:
            self.fixed = {plain(split_words(s)): steps for s, steps in self._library()}
        return self.fixed

    def _new_words(self, words, commands):
        """One unknown word and one missing detail belong together: crimson means red.

        With several unknown words, a colour is the one right before "cube"."""
        unknown = [w.text for w in words if w.text not in self._vocabulary() and not w.meanings and not w.text.replace('.', '').isdigit()]
        missing = []
        for kind, wanted in details_of(commands).items():
            said = [w.get(kind) for w in words if w.get(kind)]
            missing += [(kind, m) for m in dict.fromkeys(wanted) if m not in said]
        if len(missing) == 1 and missing[0][0] == 'colour' and len(unknown) > 1:
            unknown = [a.text for a, b in zip(words, words[1:]) if a.text in unknown and b.get('flag') == 'cube']
        return [(unknown[0], missing[0])] if len(unknown) == 1 and len(missing) == 1 else []

    def _vocabulary(self):
        return stored_model().vocabulary

    def _apply_words(self):
        for word, (kind, meaning) in self.words.items():
            word_list().entries.setdefault(word, {}).setdefault(kind, meaning)

    def _remove_words(self):
        for word, (kind, _) in self.words.items():
            word_list().entries.get(word, {}).pop(kind, None)

    def warm_up(self):
        """Load everything that the first lesson needs, while nobody waits."""
        self._prepare()
        self.similar('go home')
        self._came_with_the_program()

    def _prepare(self):
        """The examples that came with the program as numbers. Once, about 3 seconds; the assistant does it while it starts."""
        with self.lock:
            if self.examples is None:
                from .intent import examples
                tests = {plain(split_words(t)) for t, _ in self._tests()}
                rows = [(i, t) for i, t in examples() if plain(split_words(t)) not in tests]       # never train on them
                vectorizer = stored_model().pipeline.steps[0][1]
                self.examples = vectorizer.transform([simplify(split_words(s)) for _, s in rows]), [i for i, _ in rows]
                self.known = self._right_ones()

    def _train(self):
        """Train again from where the classifier is, with your sentences. About half a second."""
        import scipy.sparse
        from sklearn.pipeline import make_pipeline
        self._prepare()
        self.lessons = None
        mine = [(intent_of([to_command(s) for s in row['plan']]), split_words(row['sentence'])) for row in self.sentences]
        mine = [(i, ws) for i, ws in mine if i]
        if not mine:
            return use_model(None)
        stored = stored_model()
        vectorizer, classifier = (copy.deepcopy(step) for _, step in stored.pipeline.steps)
        x, y = self.examples
        classifier.warm_start, classifier.max_iter = True, 50
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')                 # "did not converge" is fine: it starts close to the best
            classifier.fit(scipy.sparse.vstack([x, vectorizer.transform([simplify(ws) for _, ws in mine])]), y + [i for i, _ in mine],
                           sample_weight=np.r_[np.ones(len(y)), np.full(len(mine), COUNTS)])
        vocabulary = stored.vocabulary | {w.text for _, ws in mine for w in ws}
        moving = stored.moving | {w.text for i, ws in mine if i == 'move' for w in ws}
        use_model(IntentModel(make_pipeline(vectorizer, classifier), vocabulary, moving))

    # --- the frozen tests stand guard ----------------------------------------------------------

    @staticmethod
    def _tests():
        for name in TESTS:
            path = os.path.join(DATA, '..', 'test', name + '.csv')
            if os.path.exists(path):
                with open(path, encoding='utf-8') as f:
                    yield from ((r['sentence'], expected(r['expected'])) for r in csv.DictReader(f))

    def _right_ones(self):
        """The frozen test sentences that are understood correctly now."""
        out = set()
        for sentence, wanted in self._tests():
            try:
                right = self.understand(sentence).commands == wanted
            except Unclear:
                right = wanted is None
            if right:
                out.add(sentence)
        return out

    def _lost(self):
        """Test sentences that were right with the program as it came, and now are not. Also those that you taught otherwise."""
        now = self._right_ones()
        tests = {plain(split_words(s)): (s, wanted) for s, wanted in self._tests()}
        against = {tests[s['key']][0] for s in self.sentences
                   if s['key'] in tests and [to_command(step) for step in s['plan']] != (tests[s['key']][1] or [])}
        return sorted((self.known - now) | against)


__all__ = ['Command', 'Memory', 'Refused', 'Word', 'parse']
