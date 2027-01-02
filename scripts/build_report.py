"""Builds the PDF report with Typst, see build_report.sh."""
import glob
import json
import os
import re
import sys
import time

import typst

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SOURCE, PDF = os.path.join(ROOT, 'report', 'report.typ'), os.path.join(ROOT, 'report', 'Robot_Arm_Report.pdf')


def author():
    with open(os.path.join(ROOT, 'LICENSE'), encoding='utf-8') as f:
        return re.search(r'Copyright (?:\(c\) )?\d{4}(?:-\d{4})? (.+)', f.read())[1].strip()


def errors():
    """The table in docs/errors/README.md as a JSON file for the report."""
    with open(os.path.join(ROOT, 'docs', 'errors', 'README.md'), encoding='utf-8') as f:
        rows = [[c.strip() for c in line.strip().strip('|').split('|')] for line in f if line.startswith('| [')]
    rows = [{'number': re.sub(r'\[(\d+)\].*', r'\1', r[0]), 'phase': r[1], 'summary': r[2], 'state': r[3]} for r in rows]
    with open(os.path.join(ROOT, 'report', 'errors.json'), 'w', encoding='utf-8') as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)


def main():
    errors()
    voice = os.path.exists(os.path.join(ROOT, 'results', 'train_voice_computer.csv'))
    options = {'root': ROOT, 'sys_inputs': {'author': author(), 'date': time.strftime('%d %B %Y').lstrip('0'), 'voice': 'yes' if voice else 'no'}}
    typst.compile(SOURCE, output=PDF, **options)
    folder = os.path.join(ROOT, 'logs', 'report_pages')
    os.makedirs(folder, exist_ok=True)
    for old in glob.glob(folder + '/*.png'):
        os.remove(old)
    pages = typst.compile(SOURCE, format='png', ppi=80, **options)
    pages = pages if isinstance(pages, list) else [pages]
    if '--pages' in sys.argv:
        for i, page in enumerate(pages, 1):
            with open(f'{folder}/{i:02}.png', 'wb') as f:
                f.write(page)
    print(f'report/Robot_Arm_Report.pdf: {len(pages)} pages')


if __name__ == '__main__':
    main()
