"""Compares three ways to tell what kind of command a sentence is, 

    source env.sh && python training/train_intent.py            about 11 minutes, needs requirements-train.txt

1. tfidf: today's classifier, letter groups and logistic regression. It doesn't use a network.
2. net:   the same letter groups, then a small network.
3. e5:    the network also gets the meaning of the sentence, from the multilingual-e5-small encoder.

Each one goes through the whole understanding on data/commands/dev/ (own sentences, not test sentences), with three random seeds. The frozen tests are only reported and decide nothing.
"""
import csv
import os
import sys
import time

import numpy as np
import torch

ROOT = os.environ['VOICE_ARM_DIR']
sys.path[:0] = [os.path.join(ROOT, 'scripts'), os.path.join(ROOT, 'checks')]
from check_understanding import expected, outcome, read       # noqa: E402
from train_commands import training_rows                     # noqa: E402
import intent_net                                            # noqa: E402
from voice_arm import understand                             # noqa: E402
from voice_arm.intent import IntentModel, simplify           # noqa: E402
from voice_arm.words import FILLER, split_words                      # noqa: E402

SCALE = 2.0
LIMITS = (0.45, 0.70), (0.55, 0.75), (0.65, 0.80), (0.75, 0.85), (0.85, 0.92)


def train_net(x, y, classes, seed, steps=1500, width=128):
    """A network with one hidden layer. Returns its weights as numpy arrays."""
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    first, second = torch.nn.Linear(x.shape[1], width), torch.nn.Linear(width, classes)
    optimizer = torch.optim.AdamW([*first.parameters(), *second.parameters()], 2e-3, weight_decay=0.02)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimizer, 6e-3, steps)
    groups = [np.flatnonzero(y == c) for c in range(classes)]
    for _ in range(steps):
        pick = np.concatenate([rng.choice(g, 8) for g in groups])        # every kind equally often
        inputs = torch.nn.functional.dropout(torch.from_numpy(x[pick]), 0.3)
        out = second(torch.nn.functional.dropout(torch.relu(first(inputs)), 0.3))
        loss = torch.nn.functional.cross_entropy(out, torch.from_numpy(y[pick]), label_smoothing=0.05)
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        schedule.step()
    return [t.detach().numpy().astype(np.float32) for t in (first.weight, first.bias, second.weight, second.bias)]


def score(model, rows):
    """(right, wrong, commands, unrelated ones that started something)"""
    understand.intent_model = lambda: model
    right = wrong = started = commands = 0
    for sentence, wanted in rows:
        result = outcome(sentence, wanted)[0]
        if wanted is None:
            started += result == 'wrong action'
        else:
            commands += 1
            right += result == 'right'
            wrong += result == 'wrong action'
    return right, wrong, commands, started


def best_limits(model, rows):
    def value(limits):
        model.limits = limits
        right, wrong, _, started = score(model, rows)
        return right - 3 * (wrong + started)
    model.limits = max(LIMITS, key=value)


def main():
    torch.set_num_threads(4)
    rows, _ = training_rows()
    words = [split_words(s) for _, s in rows]
    texts, kinds = [simplify(w) for w in words], sorted({i for i, _ in rows})
    y = np.array([kinds.index(i) for i, _ in rows])
    dev = []
    for name in ('tuning', 'tuning2'):
        with open(os.path.join(ROOT, 'data', 'commands', 'dev', name + '.csv'), encoding='utf-8') as f:
            dev += [(r['sentence'], expected(r['expected'])) for r in csv.DictReader(f)]
    tests = {n: [(r['sentence'], expected(r['expected'])) for r in read(n)] for n in ('typed', 'appendix', 'free')}
    base = IntentModel.train(rows)
    letters = intent_net.Letters.train(texts)
    parts = {'net': letters(texts)}
    encoder = intent_net.Encoder()
    sentences = [intent_net.as_said([w for w in ws if w.text not in FILLER]) for ws in words]
    meaning = encoder(sentences)
    middle = meaning.mean(0)            # all sentences are alike for the encoder, so only the differences count
    parts['e5'] = np.hstack([parts['net'], SCALE * (meaning - middle)])
    table = []
    for way in ('tfidf', 'net', 'e5'):
        for seed in (0,) if way == 'tfidf' else (0, 1, 2):
            model = base
            if way != 'tfidf':
                weights = train_net(parts[way], y, len(kinds), seed)
                if way == 'e5':         # the same network for numbers that are not centred
                    weights[0][:, -len(middle):] *= SCALE
                    weights[1] -= weights[0][:, -len(middle):] @ middle
                model = intent_net.IntentNet(letters, encoder if way == 'e5' else None, weights, kinds, base.vocabulary)
                best_limits(model, dev)
            row = [way, seed, *score(model, dev)]
            for name in tests:
                row += score(model, tests[name])
            start = time.perf_counter()
            for sentence, _ in dev:
                model.classify(split_words(sentence))
            row.append(round(1000 * (time.perf_counter() - start) / len(dev), 1))
            table.append(row)
            print(*row, getattr(model, 'limits', ''), flush=True)
    with open(os.path.join(ROOT, 'results', 'intent_models.csv'), 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['model', 'seed', *(f'{t}_{k}' for t in ('dev', *tests) for k in ('right', 'wrong', 'commands', 'started')), 'ms'])
        writer.writerows(table)


if __name__ == '__main__':
    main()
