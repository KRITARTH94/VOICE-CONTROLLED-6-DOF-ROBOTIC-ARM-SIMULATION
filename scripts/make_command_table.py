"""Writes the command table of the README from data/abilities.json."""
import os

from voice_arm.abilities import help_table

README = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'README.md')
BEGIN, END = '<!-- made by scripts/make_command_table.py -->\n', '<!-- end -->\n'


def table():
    rows = ''.join(f'| {about} | {english} | {hindi} |\n' for about, english, hindi in help_table())
    return '| What it does | English | Hindi |\n|---|---|---|\n' + rows


if __name__ == '__main__':
    with open(README, encoding='utf-8') as f:
        before, rest = f.read().split(BEGIN)
    with open(README, 'w', encoding='utf-8') as f:
        f.write(before + BEGIN + table() + END + rest.split(END)[1])
