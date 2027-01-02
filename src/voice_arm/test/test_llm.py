"""The fixed format of the language model: it can write every plan, and nothing else. The model itself isn't needed."""
import json
import os
import re

import pytest

from voice_arm.abilities import ability_list, check
from voice_arm.llm import as_regex, fixed_examples, grammar, read, write

ROOT = os.environ.get('VOICE_ARM_DIR', '.')
FORMAT = re.compile(as_regex(), re.VERBOSE)


def plans():
    with open(os.path.join(ROOT, 'trained', 'plans.jsonl'), encoding='utf-8') as f:
        return [json.loads(line) for line in f]


def test_every_known_plan_can_be_written():
    impossible = [(s, write(p)) for s, p in plans() if not FORMAT.fullmatch(write(p))]
    assert not impossible


def test_what_is_written_can_be_read_back():
    for _, plan in plans():
        assert read(write(plan)) == plan


@pytest.mark.parametrize('text', [
    '{"steps":[{"do":"fly"}]}', '{"steps":[{"do":"pick"}]}', '{"steps":[{"do":"pick","cube":"yellow"}]}', 'I think you want the red cube',
    '{"steps":[{"do":"move","way":"up"}]}', '{"steps":[{"do":"wave"}', '{"steps":[' + ','.join(['{"do":"wave"}'] * 7) + ']}'])
def test_nothing_else_can_be_written(text):
    assert not FORMAT.fullmatch(text)


def test_the_fixed_examples_show_every_ability():
    shown = {step['do'] for _, steps in fixed_examples() for step in steps}
    assert shown == set(ability_list()[0])
    assert any(not steps for _, steps in fixed_examples())
    for _, steps in fixed_examples():
        assert all(check(s) for s in steps)


def test_grammar_names_every_ability():
    text = grammar()
    assert all(f'\\"do\\":\\"{name}\\"' in text for name in ability_list()[0])
