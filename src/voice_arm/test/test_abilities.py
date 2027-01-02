"""One list of abilities for everything."""
import csv
import os
import sys

import pytest

from voice_arm.abilities import ability_list, check, help_table, schema, to_command, to_step
from voice_arm.commands import Command, Unclear

ROOT = os.environ.get('VOICE_ARM_DIR', '.')
sys.path.insert(0, os.path.join(ROOT, 'checks'))
from check_understanding import expected  # noqa: E402


def expected_commands():
    """Every kind of command that a test sentence expects."""
    out = set()
    for name in ('typed', 'appendix', 'free', 'learning'):
        with open(os.path.join(ROOT, 'data', 'test', f'{name}.csv'), encoding='utf-8') as f:
            for row in csv.DictReader(f):
                for command in expected(row['expected']) or []:
                    out |= set(command.values) if command.action == 'remember' else {command}
    return sorted((c for c in out if c.action != 'stop'), key=str)


@pytest.mark.parametrize('command', expected_commands(), ids=str)
def test_there_and_back(command):
    assert to_command(to_step(command)) == command


def test_numbers_are_checked():
    check({'do': 'move', 'way': 'left', 'cm': 5})
    for wrong in ({'do': 'move', 'way': 'left', 'cm': 5000}, {'do': 'move', 'way': 'left', 'cm': -5}, {'do': 'move', 'way': 'left'},
                  {'do': 'move', 'way': 'around', 'cm': 5}, {'do': 'fly'}, {'do': 'pick', 'cube': 'red', 'speed': 9},
                  {'do': 'wave', 'times': 500}, {'do': 'wave', 'times': 2.5}, {'do': 'move', 'way': 'left', 'cm': True}):
        with pytest.raises(Unclear):
            check(wrong)
    for wrong in ({'do': 'stack', 'top': 'red', 'base': 'red'}, {'do': 'move', 'way': 'left', 'also': 'right', 'cm': 5},
                  {'do': 'turn', 'joint': 'base', 'way': 'up', 'degrees': 5}, {'do': 'swap', 'one': 'red', 'other': 'red'}):
        with pytest.raises(Unclear):
            to_command(wrong)


def test_schema_and_help_cover_everything():
    names = set(ability_list()[0])
    assert {s['properties']['do']['const'] for s in schema()['properties']['steps']['items']['anyOf']} == names
    assert len(help_table()) == len(names) and all(all(row) for row in help_table())


def test_command_has_defaults():
    assert Command('wave') == Command('wave', '', (), 1, '')


def test_the_readme_shows_every_ability():
    """If this fails: python scripts/make_command_table.py"""
    with open(os.path.join(ROOT, 'README.md'), encoding='utf-8') as f:
        readme = f.read()
    missing = [row for row in help_table() if f'| {" | ".join(row)} |' not in readme]
    assert not missing
