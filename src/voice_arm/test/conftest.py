import pytest

from voice_arm import error_log


@pytest.fixture(autouse=True)
def own_error_log(tmp_path, monkeypatch):
    """The refusals that the tests provoke don't belong in the real log."""
    monkeypatch.setattr(error_log, 'FOLDER', str(tmp_path / 'errors'))
