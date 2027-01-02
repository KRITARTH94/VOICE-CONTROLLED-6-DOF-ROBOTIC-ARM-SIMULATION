"""The rules around the speech engines, with pretended engines."""
import pytest

from voice_arm.grammar import UNKNOWN
from voice_arm.speech import VoskModel, VoskPair, VoskThen


class PretendModel(VoskModel):
    def __init__(self, heard, whole):
        self.heard, self.whole = heard, whole

    def words(self, samples):
        return [{'word': w, 'conf': c, 'start': i, 'end': i + 1} for i, (w, c) in enumerate(self.heard)]


def pair(hindi):
    vosk = VoskPair.__new__(VoskPair)
    vosk.models = (PretendModel([(UNKNOWN, 1.0)], {'go home'}),
                   PretendModel(hindi, {'लाल क्यूब उठाओ', 'राइट में रखो'}))
    return vosk


@pytest.mark.parametrize('sentence', ['लाल क्यूब उठाओ', 'लाल क्यूब उठाओ फिर राइट में रखो',
                                      'लाल क्यूब उठाओ और उसके बाद राइट में रखो'])
def test_whole_sentences_are_accepted(sentence):
    assert pair([(w, 1.0) for w in sentence.split()]).transcribe(None) == sentence


@pytest.mark.parametrize('heard', [
    [('लाल', 1.0)],                                         # from "I like the colour red"
    [('लाल', 1.0), ('क्यूब', 0.4), ('उठाओ', 1.0)],          # one doubtful word
    [(UNKNOWN, 0.9), ('लाल', 1.0), ('क्यूब', 1.0), ('उठाओ', 1.0)]])
def test_pieces_of_sentences_are_not(heard):
    assert pair(heard).transcribe(None) == UNKNOWN


@pytest.mark.parametrize('vosk, result', [('go home', 'go home'), (UNKNOWN, 'whisper'), ('', 'whisper')])
def test_whisper_only_listens_if_vosk_knows_nothing(vosk, result):
    class Says:
        def __init__(self, text):
            self.transcribe = lambda samples: text
    engine = VoskThen.__new__(VoskThen)
    engine.vosk, engine.second = Says(vosk), Says('whisper')
    assert engine.transcribe(None) == result


def test_the_best_engine_that_is_there(tmp_path, monkeypatch):
    from voice_arm import speech
    monkeypatch.setattr(speech, 'MODEL_DIR', str(tmp_path))
    assert speech.best_engine() == 'vosk-then-whisper-tiny'
    (tmp_path / 'svarupa').mkdir()
    assert speech.best_engine() == 'vosk-then-svarupa'
    (tmp_path / speech.MINE).mkdir()
    assert speech.best_engine() == 'vosk-then-whisper-tiny-mine'


def test_which_model_is_second(monkeypatch):
    from voice_arm import speech
    monkeypatch.setattr(speech, 'VoskThen', lambda second: second)
    assert speech.make_engine('vosk-then-whisper-tiny') == 'whisper-tiny-hinglish'
    assert speech.make_engine('vosk-then-whisper-tiny-mine') == speech.MINE
    assert speech.make_engine('vosk-then-svarupa') == 'svarupa'
