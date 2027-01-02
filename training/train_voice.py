"""Fine-tunes the small recogniser (Whisper tiny) on your voice. Started by scripts/train_voice.sh.

It uses the sounds of sentences that were understood and not called wrong (memory/sounds). Four fifths are for training.
The rest is only for the test. The new model (models/whisper-tiny-mine) is kept and used only if it makes fewer mistakes
there than the old one and than svarupa, the bigger recogniser that the program uses otherwise. Nothing leaves this computer.

    python training/train_voice.py [--sounds folder] [--out folder] [--seeds 1] [--least 100] [--report name]
"""
import argparse
import csv
import json
import os
import random
import re
import shutil
import sys
import tempfile
import wave

import numpy as np

ROOT = os.environ['VOICE_ARM_DIR']
SOURCE = os.path.join(ROOT, 'models', 'whisper-tiny-hinglish-source')       # the original, which can be trained
EPOCHS, BATCH, RATE, RATE_OF_LEARNING = 8, 8, 16000, 1e-5
DEVANAGARI = re.compile('[\u0900-\u097f]')


def roman_words():
    """{Hindi word: the same word in Latin letters}, from the word list. This model writes Hindi in Latin letters."""
    from voice_arm.words import fold
    out = {}
    with open(os.path.join(ROOT, 'data', 'commands', 'words.csv'), encoding='utf-8') as f:
        for row in csv.DictReader(f):
            latin = {}
            words = f"{row['english']} {row['hindi']}".split()
            for w in words:
                if not DEVANAGARI.search(w):
                    latin.setdefault(fold(w), w)
            for w in words:
                if DEVANAGARI.search(w) and fold(w) in latin:
                    out.setdefault(w, latin[fold(w)])
    return out


def in_latin(text, table):
    """The text in Latin letters: with the spelling of the word list, otherwise letter by letter."""
    from voice_arm.words import to_roman
    return ' '.join(table.get(w) or (to_roman(w) if DEVANAGARI.search(w) else w) for w in text.lower().split())


def load(folder):
    """[(samples, text)] of all sounds."""
    table, out, seen = roman_words(), [], set()
    with open(os.path.join(folder, 'sentences.jsonl'), encoding='utf-8') as f:
        for row in map(json.loads, f):
            text = in_latin(row['sentence'], table)
            path = os.path.join(folder, row['file'])
            if '[unk]' in text or not os.path.exists(path) or row['file'] in seen:
                continue
            seen.add(row['file'])
            with wave.open(path) as w:
                out.append((np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768, text))
    return out


def mistakes(wanted, got):
    """(number of wrong, missing and extra words, number of words). Spelling variants count as the same word."""
    from voice_arm.words import fold
    a, b = ([fold(w) for w in re.sub(r'[^\w\s]', ' ', t.lower()).split()] for t in (wanted, got))
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        before, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (x != y))
    return row[-1], len(a)


def error_rate(model_folder, data):
    """Word error rate of a finished model, exactly as the live mode uses it."""
    from voice_arm.speech import make_engine, Whisper
    engine = make_engine('svarupa') if model_folder == 'svarupa' else Whisper(model_folder, language='en', prompt='roman')
    table, pairs = roman_words(), []
    for sound, text in data:
        heard = engine.transcribe((sound * 32767).astype(np.int16))
        pairs.append(mistakes(text, in_latin(heard, table)))         # svarupa writes Hindi in its own letters
    return sum(e for e, _ in pairs) / max(1, sum(n for _, n in pairs))


def train(data, seed):
    """Fine-tune a fresh copy of the original. Only the decoder learns: it has few weights, and 100 sentences are little."""
    import torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor
    torch.set_num_threads(4)
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    processor = WhisperProcessor.from_pretrained(SOURCE)
    model = WhisperForConditionalGeneration.from_pretrained(SOURCE)
    for p in model.model.encoder.parameters():
        p.requires_grad = False
    start = processor.tokenizer.convert_tokens_to_ids(['<|startoftranscript|>', '<|en|>', '<|transcribe|>', '<|notimestamps|>'])
    end = processor.tokenizer.convert_tokens_to_ids('<|endoftext|>')
    learner = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=RATE_OF_LEARNING, weight_decay=0.01)
    steps, model = EPOCHS * ((len(data) + BATCH - 1) // BATCH), model.train()
    speed = torch.optim.lr_scheduler.OneCycleLR(learner, RATE_OF_LEARNING * 3, total_steps=steps)
    for epoch in range(EPOCHS):
        order, total = rng.permutation(len(data)), 0.0
        for i in range(0, len(order), BATCH):
            some = [data[k] for k in order[i:i + BATCH]]
            sounds = [change(s, rng) for s, _ in some]
            features = processor.feature_extractor(sounds, sampling_rate=RATE, return_tensors='pt').input_features
            texts = [[*start, *processor.tokenizer(' ' + t, add_special_tokens=False).input_ids, end] for _, t in some]
            longest = max(map(len, texts))
            tokens = torch.tensor([t + [end] * (longest - len(t)) for t in texts])
            labels = torch.tensor([t[1:] + [-100] * (longest - len(t)) for t in texts])
            labels[:, :len(start) - 1] = -100
            out = model(input_features=features, decoder_input_ids=tokens[:, :-1]).logits
            loss = torch.nn.functional.cross_entropy(out.reshape(-1, out.shape[-1]), labels.reshape(-1), ignore_index=-100)
            learner.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            learner.step()
            speed.step()
            total += loss.item() * len(some)
        print(f'  seed {seed}, round {epoch + 1} of {EPOCHS}: loss {total / len(data):.3f}', flush=True)
    return model, processor


def change(sound, rng):
    """A little louder or softer, faster or slower, with some noise, so that it learns the voice and not the recording."""
    factor = rng.uniform(0.93, 1.07)
    sound = np.interp(np.arange(0, len(sound), factor), np.arange(len(sound)), sound)
    return (sound * rng.uniform(0.6, 1.3) + rng.normal(0, rng.uniform(0, 0.004), len(sound))).astype(np.float32)


def convert(model, processor, out):
    """Into the small, quick form (int8) that the program uses."""
    from ctranslate2.converters import TransformersConverter
    with tempfile.TemporaryDirectory() as folder:
        model.save_pretrained(folder)
        processor.save_pretrained(folder)
        TransformersConverter(folder).convert(out, quantization='int8', force=True)
    for name in ('preprocessor_config.json', 'tokenizer.json', 'tokenizer_config.json'):        # as the old model has them
        old = os.path.join(ROOT, 'models', 'whisper-tiny-hinglish', name)
        if os.path.exists(old):
            shutil.copy(old, out)


def main():
    parser = argparse.ArgumentParser()
    memory = os.environ.get('VOICE_ARM_MEMORY') or os.path.join(ROOT, 'memory')
    parser.add_argument('--sounds', default=os.path.join(memory, 'sounds'))
    parser.add_argument('--out', default=os.path.join(ROOT, 'models', 'whisper-tiny-mine'))
    parser.add_argument('--seeds', type=int, default=1)
    parser.add_argument('--least', type=int, default=100)
    parser.add_argument('--report', help='also write results/<name>.csv')
    args = parser.parse_args()
    data = load(args.sounds) if os.path.exists(os.path.join(args.sounds, 'sentences.jsonl')) else []
    if len(data) < args.least:
        sys.exit(f'{len(data)} usable recordings so far. I need {args.least}. Just keep talking to the arm.')
    random.Random(0).shuffle(data)
    test, learn = data[:len(data) // 5], data[len(data) // 5:]
    before = error_rate('whisper-tiny-hinglish', test)
    print(f'{len(learn)} recordings to learn from, {len(test)} for the test. Mistakes before: {100 * before:.1f}% of the words', flush=True)
    bigger = error_rate('svarupa', test) if os.path.isdir(os.path.join(ROOT, 'models', 'svarupa')) else None
    if bigger is not None:
        print(f'The bigger recogniser makes {100 * bigger:.1f}% mistakes', flush=True)
    rows, best = [], None
    with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'models')) as folder:
        for seed in range(args.seeds):
            out = os.path.join(folder, str(seed))
            convert(*train(learn, seed), out)
            after = error_rate(out, test)
            rows.append([seed, len(learn), len(test), round(100 * before, 2), round(100 * after, 2), '' if bigger is None else round(100 * bigger, 2)])
            print(f'seed {seed}: {100 * after:.1f}% after the training', flush=True)
            if best is None or after < best[0]:
                best = after, out
        if args.report:
            sys.path.insert(0, os.path.join(ROOT, 'checks'))
            from probe import save_rows
            save_rows(f'{args.report}.csv', ['seed', 'learned_from', 'tested_on', 'word_errors_before_percent', 'word_errors_after_percent', 'word_errors_svarupa_percent'], rows)
        if best[0] < min(before, 1.0 if bigger is None else bigger):
            shutil.rmtree(args.out, ignore_errors=True)
            shutil.move(best[1], args.out)
            print(f'Better, so I keep it: {os.path.relpath(args.out, ROOT)}. Delete that folder to go back.')
        else:
            print("Not better than what is used now, so I don't keep it.")


if __name__ == '__main__':
    main()
