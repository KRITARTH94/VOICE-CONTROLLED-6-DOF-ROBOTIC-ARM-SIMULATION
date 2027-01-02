"""Trains the command classifier and says how good it is on sentences it did not train on.

The fixed test sentences in data/test/ are never used here. A sentence that is also a test sentence is
left out of the training.
"""
import csv
import os
import sys

from joblib import delayed, Parallel, parallel_config
from sklearn.model_selection import StratifiedKFold

from voice_arm import understand
from voice_arm.commands import Unclear
from voice_arm.intent import examples, IntentModel, MODEL_FILE
from voice_arm.words import split_words

ROOT = os.environ['VOICE_ARM_DIR']


def test_sentences():
    out = set()
    for name in ('typed', 'spoken', 'live', 'appendix', 'free', 'learning'):
        with open(os.path.join(ROOT, 'data', 'test', name + '.csv'), encoding='utf-8') as f:
            out |= {' '.join(w.text for w in split_words(r[k])) for r in csv.DictReader(f)
                    for k in ('sentence', 'other', 'another') if r.get(k)}
    return out


def training_rows():
    forbidden = test_sentences()
    rows = examples()
    kept = [r for r in rows if ' '.join(w.text for w in split_words(r[1])) not in forbidden]
    return kept, len(rows) - len(kept)


# What each kind of command turns into. "place" with a colour starts with a pick.
ACTIONS = {'home': 'go_to_pose', 'upright': 'go_to_pose', 'move': 'move_by', 'turn': 'move_joint', 'open': 'gripper',
           'close': 'gripper', 'faster': 'set_speed', 'slower': 'set_speed', 'wall_add': 'wall', 'wall_remove': 'wall',
           'point': 'point_at', 'where': 'answer', 'holding': 'answer', 'table': 'answer', 'last': 'answer', 'previous': 'go_to_pose'}
TARGETS = {'home': 'home', 'upright': 'upright', 'open': 'open', 'close': 'close', 'faster': 'faster',
           'slower': 'slower', 'wall_add': 'add', 'wall_remove': 'remove',
           'where': 'where', 'holding': 'holding', 'table': 'table', 'last': 'last', 'previous': 'previous'}


def fits(wanted, commands):
    command = commands[-1]
    return command.action == ACTIONS.get(wanted, wanted) and command.target.startswith(TARGETS.get(wanted, ''))


def one_part(rows, train, test):
    """Train on one part, then send the other sentences through the whole understanding."""
    model = IntentModel.train([rows[i] for i in train])
    understand.intent_model = lambda: model
    out = []
    for i in test:
        wanted, sentence = rows[i]
        try:
            commands, reason = understand.parse(sentence), ''
        except Unclear as error:
            commands, reason = None, str(error)
        out.append((wanted, sentence, commands, reason))
    return out


def cross_validate(rows, show):
    """Five times: train on 4/5 of the sentences, try the rest."""
    parts = StratifiedKFold(5, shuffle=True, random_state=0).split(rows, [i for i, _ in rows])
    with parallel_config(backend='loky', inner_max_num_threads=1):
        done = Parallel(n_jobs=min(5, max(1, os.cpu_count() - 2)))(
            delayed(one_part)(rows, *part) for part in parts)
    done = [r for part in done for r in part]
    # Sentences such as "pick up the cube" (no colour) are refused on purpose.
    known = [r for r in done if r[0] != 'none']
    right = [r for r in known if r[2] and fits(r[0], r[2])]
    wrong = [r for r in known if r[2] and not fits(r[0], r[2])]
    refused = [r for r in known if not r[2]]
    unrelated = [r for r in done if r[0] == 'none']
    moved = [r for r in unrelated if r[2]]
    if show:
        for title, some in ('refused', refused), ('wrong', wrong), ('unrelated, but accepted', moved):
            print(f'-- {title}')
            for wanted, sentence, commands, reason in sorted(some):
                print(f'{wanted:12} {sentence}  ->  {commands or reason}')
    n = len(known)
    print(f'On sentences left out of the training: {100 * len(right) / n:.1f}% right, {100 * len(refused) / n:.1f}% '
          f'refused, {100 * len(wrong) / n:.1f}% wrong; {len(moved)} of {len(unrelated)} unrelated ones accepted.')


def main():
    rows, left_out = training_rows()
    print(f'{len(rows)} example sentences ({left_out} left out, because they are test sentences).')
    cross_validate(rows, '-v' in sys.argv)
    IntentModel.train(rows).save()
    print(f'Saved {os.path.relpath(MODEL_FILE, ROOT)} ({os.path.getsize(MODEL_FILE) // 1024} KB).')


if __name__ == '__main__':
    main()
