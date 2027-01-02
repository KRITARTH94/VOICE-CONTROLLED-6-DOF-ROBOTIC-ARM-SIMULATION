"""Every refused movement and every unexpected error is written down."""
from voice_arm import error_log


def test_refusal_and_error(tmp_path, monkeypatch):
    monkeypatch.setattr(error_log, 'FOLDER', str(tmp_path))
    error_log.write('motion', 'move_by [0, 0, 5]', 'That is out of my reach.')
    try:
        1 / 0
    except ZeroDivisionError as error:
        error_log.write('motion', 'pick red_cube', 'Something went wrong inside me.', error)
    files = list(tmp_path.iterdir())
    assert len(files) == 1 and files[0].suffix == '.md'
    text = files[0].read_text()
    assert 'move_by [0, 0, 5]' in text and 'That is out of my reach.' in text
    assert 'ZeroDivisionError' in text and 'test_error_log.py' in text
    assert text.count('\n## ') == 2


def test_never_raises(tmp_path, monkeypatch):
    blocked = tmp_path / 'file'
    blocked.write_text('')
    monkeypatch.setattr(error_log, 'FOLDER', str(blocked))      # a file where the folder should be
    error_log.write('motion', 'x', 'y')
