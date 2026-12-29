"""Prints the results of a check and keeps them for the summary table (scripts/make_summary.py)."""
import csv
import os
import sys

RESULTS = os.path.join(os.environ.get('VOICE_ARM_DIR', '.'), 'results')


def save_rows(filename, header, rows):
    path = os.path.join(RESULTS, filename)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def word(passed):
    return 'INFO' if passed is None else 'PASS' if passed else 'FAIL'


def report(results, part=''):
    """results: list of (name, passed, detail); passed is None for a number that is only informative.
    Returns the exit code, 0 if nothing failed."""
    for name, passed, detail in results:
        print(f'{word(passed)}  {name}: {detail}')
    script = os.path.splitext(os.path.basename(sys.argv[0]))[0] + (part and f'_{part}')
    save_rows(f'checks/{script}.csv', ['check', 'result', 'measured'],
              [[name, word(passed), detail] for name, passed, detail in results])
    sys.stdout.flush()
    return 1 if any(word(r[1]) == 'FAIL' for r in results) else 0
