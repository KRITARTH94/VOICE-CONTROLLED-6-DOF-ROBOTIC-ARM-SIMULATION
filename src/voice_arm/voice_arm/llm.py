"""The third stage of understanding: a small language model on this computer writes the plan.

It is only asked when the quick classifier is not sure, and the arm asks you before it moves. The output
is forced into the JSON schema of abilities.py, so the model can only write steps that the arm knows.
It runs in a process of its own with low priority, so that the arm and the simulation go on meanwhile.

The instructions at the beginning are always the same. They are read once (reading is the slow part on a
CPU), and the state after them is kept and loaded again for every question.
"""
import json
import multiprocessing
import os
import re
import threading

from .abilities import ability_list

MODEL = os.path.join(os.environ.get('VOICE_ARM_DIR', '.'), 'models', 'qwen3.5-2b', 'model.gguf')
# Reading is one big job for 4 threads. Writing is many tiny ones: there, threads that sleep in between (OMP_WAIT_POLICY in env.sh)
# need 0.37 s per token with 4 threads and 0.09 s with one, because waking up is slow in a virtual machine.
READERS, WRITERS, PRIORITY, CONTEXT, LONGEST = 4, 1, 10, 5120, 120
PATIENCE = 20.0                 # seconds; after that the question is given up


# --- the only text that the model can write --------------------------------------------------------
# It is made from abilities.json, like everything else. The general JSON grammar of llama.cpp would also work, but it allows
# spaces where this model never puts them, and then it finds no way to end a list.

NOTHING = '{"steps":[{"do":"nothing"}]}'      # a word like the others. "[" or "[]" would be decided by looks, not by meaning


def read(text):
    """What the model wrote -> steps. "Nothing" gives an empty list."""
    return [s for s in json.loads(text)['steps'] if s['do'] != 'nothing']


def _format(literal):
    """The format of a whole plan. `literal` writes fixed text. The rest means the same in GBNF and in a verbose regular expression."""
    abilities, once = ability_list()

    def value(rule):
        if 'enum' in rule:
            return '( ' + ' | '.join(literal(f'"{v}"') for v in rule['enum']) + ' )'
        if rule['type'] == 'string':
            return f'{literal(chr(34))} [a-z\u0900-\u097f]{{1,20}} ( {literal(" ")} [a-z\u0900-\u097f]{{1,20}} )? {literal(chr(34))}'
        return '[0-9]{1,3}' + ('' if rule['type'] == 'integer' else f' ( {literal(".")} [0-9]{{1,2}} )?')

    steps = []
    for name, a in abilities.items():
        parts = [literal(f'{{"do":"{name}"')]
        for key, rule in {**a['details'], **once}.items():
            part = f'{literal(f",{chr(34)}{key}{chr(34)}:")} {value(rule)}'
            parts.append(part if key in a.get('needs', a['details']) and key not in once else f'( {part} )?')
        steps.append(' '.join([*parts, literal('}')]))
    step = '( ' + ' | '.join(steps) + ' )'
    return step, literal('{"steps":['), literal(','), literal(']}')


def grammar():
    step, begin, comma, end = _format(lambda text: json.dumps(text, ensure_ascii=False))
    nothing = json.dumps(NOTHING)
    return f'root ::= {begin} step ( {comma} step ){{0,5}} {end} | {nothing}\nstep ::= {step}\n'


def as_regex():
    """The same as a regular expression, for the tests."""
    step, begin, comma, end = _format(lambda text: re.escape(text).replace('"', r'\"'))
    nothing = re.escape(NOTHING).replace('"', r'\"')
    return f'( {begin} {step} ( {comma} {step} ){{0,5}} {end} | {nothing} )'


def write(steps):
    """A plan in exactly this format."""
    if not steps:
        return NOTHING
    abilities, once = ability_list()
    ordered = [{'do': s['do'], **{k: s[k] for k in {**abilities[s['do']]['details'], **once} if k in s}} for s in steps]
    return json.dumps({'steps': ordered}, ensure_ascii=False, separators=(',', ':'))


FIXED = [
    ('what is the price of gold', []), ('kal school jaana hai', []), ('bring me a glass of water', []), ('pick up the purple cube', []),
    ('mind grabbing that ruby thing', [{'do': 'pick', 'cube': 'red'}]), ('hand me the sky coloured one', [{'do': 'pick', 'cube': 'blue'}]),
    ('usko thoda sa utha ke daayen taraf rakh dena', [{'do': 'place', 'where': 'right'}]), ('you can let it down now', [{'do': 'place', 'where': 'here'}]),
    ('the blue one should live on the left', [{'do': 'pick', 'cube': 'blue'}, {'do': 'place', 'where': 'left'}]),
    ('green belongs on red', [{'do': 'stack', 'top': 'green', 'base': 'red'}]), ('इसे नीले के ऊपर टिका दो', [{'do': 'stack', 'top': 'held', 'base': 'blue'}]),
    ('tuck the red cube behind the wall', [{'do': 'put_at', 'cube': 'red', 'where': 'behind', 'thing': 'wall'}]),
    ('hare wale se das centimetre door laal rakho', [{'do': 'put_at', 'cube': 'red', 'where': 'next_to', 'thing': 'green', 'cm': 10}]),
    ('red and blue should trade seats', [{'do': 'swap', 'one': 'red', 'other': 'blue'}]), ('make a skyscraper', [{'do': 'tower'}]),
    ('put the blocks in a queue', [{'do': 'line_up'}]), ('the yellow thing blocks the road', [{'do': 'push', 'thing': 'box', 'way': 'aside'}]),
    ('baksa chaar inch nahi, das centimetre baayen sarkao', [{'do': 'push', 'thing': 'box', 'way': 'left', 'cm': 10}]),
    ('sketch me a tiny circle', [{'do': 'draw', 'shape': 'circle', 'size': 'smaller'}]), ('greet our visitors', [{'do': 'wave'}]),
    ('show me which one is green', [{'do': 'point', 'thing': 'green'}]), ('we need a barrier on the right', [{'do': 'wall_add', 'where': 'right'}]),
    ('that barrier is in my way', [{'do': 'wall_remove'}]), ('you are sleepy today, hurry', [{'do': 'speed', 'change': 'faster'}]),
    ('itni hadbadi kyun', [{'do': 'speed', 'change': 'slower'}]), ('encore', [{'do': 'repeat'}]), ('what are you good at', [{'do': 'help'}]),
    ('anything between your fingers', [{'do': 'answer', 'about': 'holding'}]), ('laal wala kidhar chhupa hai', [{'do': 'answer', 'about': 'red'}]),
    ('back to your resting place', [{'do': 'go', 'pose': 'home'}]), ('stretch to your full height', [{'do': 'go', 'pose': 'upright'}]),
    ('a hair higher', [{'do': 'move', 'way': 'up', 'cm': 2}]), ('come eight centimetres nearer to the table', [{'do': 'move', 'way': 'down', 'cm': 8}]),
    ('scoot to the left', [{'do': 'move', 'way': 'left', 'cm': 5}]), ('twist your base a quarter turn to the right', [{'do': 'turn', 'joint': 'base', 'way': 'right', 'degrees': 90}]),
    ('unclench', [{'do': 'gripper', 'state': 'open'}]), ('hold your fingers together', [{'do': 'gripper', 'state': 'close'}]),
    ('let me teach you twirl', [{'do': 'skill', 'action': 'learn', 'name': 'twirl'}]), ('the same but larger', [{'do': 'refine', 'change': 'bigger'}]),
    ('get the green one and then wave twice', [{'do': 'pick', 'cube': 'green'}, {'do': 'wave', 'times': 2}])]



def fixed_examples():
    """They belong to the part that is read only once, so they cost no time later."""
    return FIXED


def instructions():
    """The fixed part of the prompt."""
    abilities, _ = ability_list()
    lines = []
    for name, a in abilities.items():
        details = ', '.join(f"{k}: {'|'.join(map(str, r['enum'])) if 'enum' in r else r.get('type', 'text')}"
                            f"{'' if k in a.get('needs', a['details']) else ' (optional)'}" for k, r in a['details'].items())
        lines.append(f"- {name}{': ' + details if details else ''}. {a['about']}")
    return (
        'You turn what a person says to a robot arm into a plan. The person speaks English, Hindi (also in Latin letters) or a mix. '
        'The arm stands at a table with a red, a green and a blue cube, a tall yellow box and sometimes a wall.\n'
        'Answer with JSON: {"steps": [...]}. Each step is one ability:\n' + '\n'.join(lines) + '\n'
        'Every step may also have "times" (2 to 10) and "pace" (slower or faster) if the person says so.\n'
        'left, right, forward and back are seen from the arm. Use only what was said. Never invent a number, a cube or a step.\n'
        'People often use unusual words. Find the ability that they most likely mean. Most sentences need only one step.\n'
        'Only if the sentence has nothing to do with the arm, its hand or the things on the table, write {"do":"nothing"}.\nExamples:\n'
        + ''.join(f'"{s}" -> {write(p)}\n' for s, p in fixed_examples()))


def _work(connection, path):
    """The process: answers (sentence, examples) with a list of steps, or with the text of an error."""
    os.nice(PRIORITY)
    from llama_cpp import Llama, LlamaGrammar
    llm = Llama(path, n_ctx=CONTEXT, n_threads=WRITERS, n_threads_batch=READERS, n_batch=256, verbose=False, seed=0)
    rules = LlamaGrammar.from_string(grammar(), verbose=False)
    fixed = llm.tokenize(f'<|im_start|>system\n{instructions()}<|im_end|>\n'.encode(), add_bos=False, special=True)
    llm.eval(fixed)
    state = llm.save_state()
    connection.send('ready')
    while True:
        try:
            sentence, examples = connection.recv()
        except EOFError:
            return
        try:
            shown = ''.join(f'"{s}" -> {write(steps)}\n' for s, steps in examples)
            text = (f'<|im_start|>user\nMore examples:\n{shown}\nSentence: "{sentence}"<|im_end|>\n'
                    '<|im_start|>assistant\n<think>\n\n</think>\n\n')
            llm.load_state(state)
            out = llm.create_completion(fixed + llm.tokenize(text.encode(), add_bos=False, special=True),
                                        max_tokens=LONGEST, temperature=0.0, grammar=rules)
            connection.send(read(out['choices'][0]['text']))
        except (ValueError, KeyError, RuntimeError) as error:       # for example an answer that was cut off
            connection.send(f'{type(error).__name__}: {error}')


class PlanWriter:
    """Asks the model. `plan` gives None if there is no answer, so everything else works without it."""

    def __init__(self, path=MODEL):
        self.lock, self.ready, self.path = threading.Lock(), False, path
        if not os.path.exists(path):
            raise FileNotFoundError(f'{path} is missing. Run scripts/download_models.sh')
        self._start()

    def _start(self):
        self.connection, other = multiprocessing.Pipe()
        self.process = multiprocessing.get_context('spawn').Process(target=_work, args=(other, self.path), daemon=True)
        self.process.start()
        other.close()

    def wait_ready(self, timeout=120):
        """The fixed instructions are read while the program starts."""
        with self.lock:
            try:
                if not self.ready and self.connection.poll(timeout):
                    self.ready = self.connection.recv() == 'ready'
            except EOFError:
                pass
            return self.ready

    def plan(self, sentence, examples=()):
        """A list of steps ([] means: not a command), or None."""
        if not self.wait_ready(PATIENCE):
            return None
        with self.lock:
            try:
                self.connection.send((sentence, list(examples)))
                if not self.connection.poll(PATIENCE):
                    self.close()                # a late answer would be taken for the next one
                    self._start()
                    return None
                answer = self.connection.recv()
            except (EOFError, OSError):
                self.ready = False
                return None
        return answer if isinstance(answer, list) else None

    def close(self):
        self.ready = False
        self.process.terminate()
