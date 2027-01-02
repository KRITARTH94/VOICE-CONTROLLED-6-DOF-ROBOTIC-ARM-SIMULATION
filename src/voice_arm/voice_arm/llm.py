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
import threading

from .abilities import ability_list, schema

MODEL = os.path.join(os.environ.get('VOICE_ARM_DIR', '.'), 'models', 'qwen3.5-2b', 'model.gguf')
THREADS, PRIORITY, CONTEXT, LONGEST = 4, 10, 4096, 160
PATIENCE = 20.0                 # seconds; after that the question is given up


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
        'If the sentence is not a command for the arm, or the arm cannot do it, answer {"steps": []}.')


def _work(connection, path):
    """The process: answers (sentence, examples) with a list of steps, or with the text of an error."""
    os.nice(PRIORITY)
    from llama_cpp import Llama, LlamaGrammar
    llm = Llama(path, n_ctx=CONTEXT, n_threads=THREADS, n_threads_batch=THREADS, n_batch=256, verbose=False, seed=0)
    grammar = LlamaGrammar.from_json_schema(json.dumps(schema()), verbose=False)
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
            shown = ''.join(f'"{s}" -> {json.dumps({"steps": steps}, ensure_ascii=False)}\n' for s, steps in examples)
            text = (f'<|im_start|>user\nExamples:\n{shown}\nSentence: "{sentence}"<|im_end|>\n'
                    '<|im_start|>assistant\n<think>\n\n</think>\n\n')
            llm.load_state(state)
            grammar.reset() if hasattr(grammar, 'reset') else None
            out = llm.create_completion(fixed + llm.tokenize(text.encode(), add_bos=False, special=True),
                                        max_tokens=LONGEST, temperature=0.0, grammar=grammar)
            connection.send(json.loads(out['choices'][0]['text'])['steps'])
        except (ValueError, KeyError, RuntimeError) as error:       # for example an answer that was cut off
            connection.send(f'{type(error).__name__}: {error}')


class PlanWriter:
    """Asks the model. `plan` gives None if there is no answer, so everything else works without it."""

    def __init__(self, path=MODEL):
        self.lock, self.ready = threading.Lock(), False
        if not os.path.exists(path):
            raise FileNotFoundError(f'{path} is missing. Run scripts/download_models.sh')
        self.connection, other = multiprocessing.Pipe()
        self.process = multiprocessing.get_context('spawn').Process(target=_work, args=(other, path), daemon=True)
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
                    return None
                answer = self.connection.recv()
            except (EOFError, OSError):
                self.ready = False
                return None
        return answer if isinstance(answer, list) else None

    def close(self):
        self.ready = False
        self.process.terminate()
