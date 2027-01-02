"""Writes every unexpected error and every refused movement into logs/errors/<date>.md.

The file stays on this computer, because it contains what was said.
"""
import os
import time
import traceback

FOLDER = os.path.join(os.environ.get('VOICE_ARM_DIR', '.'), 'logs', 'errors')


def write(where, command, answer, error=None):
    """where: the program. command: what it was asked. error: the exception, if it was a bug."""
    lines = [f'\n## {time.strftime("%H:%M:%S")} {where}: {"error" if error else "refused"}\n',
             f'- Command: `{command}`', f'- Answer: {answer}']
    if error is not None:
        lines += ['', '```text', ''.join(traceback.format_exception(error)).strip(), '```']
    try:
        os.makedirs(FOLDER, exist_ok=True)
        with open(os.path.join(FOLDER, time.strftime('%Y-%m-%d.md')), 'a', encoding='utf-8') as f:
            f.write('\n'.join(lines) + '\n')
    except OSError:
        pass                    # a full disk must not stop the arm from answering


def describe_request(request):
    """'move_by [0, 0, 0.1]' for an ArmCommand request."""
    values = f' {[round(v, 4) for v in request.values]}' if len(request.values) else ''
    return f'{request.command} {request.target}'.strip() + values
