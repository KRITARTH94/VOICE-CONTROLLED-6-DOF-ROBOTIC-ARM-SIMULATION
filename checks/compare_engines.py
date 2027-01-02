"""Part 1 check: which speech engine understands me best? Nothing moves.

    python checks/compare_engines.py            my recordings (checks/record_sentences.py)
    python checks/compare_engines.py --only=svarupa,shruti-hi      only these, the others keep the text they heard
    python checks/compare_engines.py --computer computer voices, only to test the program

Each engine hears the same recordings. What counts is the action that comes out, not the spelling.
"""
import csv
from concurrent.futures import ProcessPoolExecutor
import os
import subprocess
import sys
import tempfile
import time

from check_understanding import expected, outcome, read
from report import report, save_rows
from voice_arm.speech import DEFAULT_ENGINE, ENGINES, make_engine, model_path, read_wav, StopListener, THREADS

ROOT = os.environ['VOICE_ARM_DIR']
SILENCE = 0.6           # the live mode waits this long to be sure that a sentence is over


def try_engine(job):
    """(engine, its options, folder, sentences) -> one row for each sentence"""
    name, options, folder, sentences = job
    engine = make_engine(name, **options)
    engine.transcribe(read_wav(os.path.join(folder, sentences[0]['id'] + '.wav')))      # warm up
    rows = []
    for r in sentences:
        sound = read_wav(os.path.join(folder, r['id'] + '.wav'), pad=0)
        began = time.perf_counter()
        heard = engine.transcribe(sound)
        seconds = time.perf_counter() - began
        result, got = outcome(heard, expected(r['expected']))
        rows.append([name, r['language'], r['id'], r['sentence'], heard, result, got, round(seconds, 2)])
    return rows


def listen_to_all(engines, folder, sentences):
    """One engine at a time, as in the live mode. Side by side their threads block each other."""
    rows = []
    for name in engines:
        with ProcessPoolExecutor(1) as pool:            # a new process, so that the memory is free again
            rows += pool.submit(try_engine, (name, {}, folder, sentences)).result()
        print(f'{name}: done', flush=True)
    return rows


def try_stop(folder, sentences):
    """How often the stop listener hears "stop" where there is one, and where there is none."""
    listener, found, false = StopListener(), 0, []
    for r in sentences:
        listener.reset()
        sound = read_wav(os.path.join(folder, r['id'] + '.wav'), pad=0.6).tobytes()
        heard = any([listener.feed(sound[i:i + 3200]) for i in range(0, len(sound), 3200)])
        if r['expected'] == 'stop':
            found += heard
        elif heard:
            false.append(r['sentence'])
    return found, false


def computer_voices(folder, sentences):
    for r in sentences:
        voice = 'en-us' if r['language'] == 'english' else 'hi'
        subprocess.run(['espeak-ng', '-v', voice, '-s', '140', '-w', os.path.join(folder, r['id'] + '.wav'),
                        r['sentence']], check=True)


def main():
    sentences, computer = read('spoken'), '--computer' in sys.argv
    temporary = tempfile.TemporaryDirectory()
    folder = temporary.name if computer else os.path.join(ROOT, 'recordings', 'sentences')
    if computer:
        computer_voices(folder, sentences)
    missing = [r['id'] for r in sentences if not os.path.exists(os.path.join(folder, r['id'] + '.wav'))]
    if missing:
        sys.exit(f'{len(missing)} recordings are missing. Run: python checks/record_sentences.py')
    engines = []
    for name in ENGINES:
        try:
            engines += [name] if name.startswith('vosk') and name.count('-then-') == 0 or \
                model_path(name.removeprefix('vosk-then-').replace('whisper-tiny', 'whisper-tiny-hinglish').replace('-hinglish-hinglish', '-hinglish')) else []
        except FileNotFoundError:
            print(f'{name}: not downloaded, left out')
    only = next((a.removeprefix('--only=').split(',') for a in sys.argv if a.startswith('--only=')), None)
    wanted = {r['id']: r['expected'] for r in sentences}
    rows, prefix = [], 'computer_voice' if computer else 'my_voice'
    if only:                                    # the others keep their last measurement
        with open(os.path.join(ROOT, 'results', f'{prefix}_engines_all.csv'), encoding='utf-8') as f:
            rows = [[r['engine'], r['language'], r['id'], r['said'], r['heard'],        # judged again: the understanding may have changed
                     *outcome(r['heard'], expected(wanted[r['id']])), float(r['seconds'])]
                    for r in csv.DictReader(f) if r['engine'] not in only]
    rows += listen_to_all([e for e in engines if not only or e in only], folder, sentences)
    engines = [e for e in engines if any(r[0] == e for r in rows)]
    found, false = try_stop(folder, sentences)
    save_rows(f'{prefix}_engines_all.csv', ['engine', 'language', 'id', 'said', 'heard', 'outcome',
                                            'understood', 'seconds'], rows)
    results, table = [], []
    for name in engines:
        mine = [r for r in rows if r[0] == name]
        right = {g: sum(r[5] == 'right' for r in mine if g in (r[1], 'all'))
                 for g in ('english', 'hindi', 'mixed', 'all')}
        wrong = sum(r[5] == 'wrong action' for r in mine)
        times = sorted(r[7] for r in mine)
        percent = 100 * right['all'] / len(mine)
        table.append([name, *right.values(), len(mine), round(percent, 1), wrong, times[len(times) // 2], times[-1]])
        used = name == DEFAULT_ENGINE and not computer
        results.append((f'{prefix}, {name}', percent >= 85 if used else None,
                        f"{right['all']} of {len(mine)} right ({percent:.0f}%): English {right['english']}, Hindi "
                        f"{right['hindi']}, mixed {right['mixed']}; {wrong} wrong actions; {times[len(times) // 2]:.2f} s "
                        f'per sentence, longest {times[-1]:.2f} s, plus {SILENCE} s to notice the end'))
    save_rows(f'{prefix}_engines.csv', ['engine', 'english', 'hindi', 'mixed', 'right', 'of', 'percent',
                                        'wrong_actions', 'seconds_median', 'seconds_longest'], table)
    if '-v' in sys.argv:
        for r in rows:
            if r[5] != 'right':
                print(f'  {r[0]:24} {r[5]:12} {r[3]}  |  {r[4]}  |  {r[6]}')
    stops = sum(r['expected'] == 'stop' for r in sentences)
    results.append((f'{prefix}, stop listener', None, f'{found} of {stops} stop words heard, {len(false)} false alarms '
                    f'in {len(sentences) - stops} other sentences {false or ""}'))
    results.append(('threads per engine', None, str(THREADS)))
    return report(results)


if __name__ == '__main__':
    sys.exit(main())
