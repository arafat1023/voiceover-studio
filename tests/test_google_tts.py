"""The Google engine without Google: the splitter, the key handling and the request flow."""
import base64
import io
import json
import urllib.error

import numpy as np
import pytest
import soundfile as sf

from studio import google_tts
from studio.config import Project
from studio.google_tts import PAUSE, GoogleEngine, split_at_pauses
from studio.narrate import narrate

RATE = 24000
ENGINE = 'studio.google_tts:GoogleEngine'


def tone(seconds):
    return (0.3 * np.sin(np.arange(int(RATE * seconds)) / 8)).astype(np.float32)


def silence(seconds):
    return np.zeros(int(RATE * seconds), dtype=np.float32)


def answer(audio):
    file = io.BytesIO()
    sf.write(file, audio, RATE, format='WAV', subtype='PCM_16')
    return {'steps': [{'type': 'model_output', 'content': [
        {'type': 'audio', 'data': base64.b64encode(file.getvalue()).decode()}]}]}


class FakeGoogle:
    """Answers with a tone as long as each phrase, and a pause at each pause tag."""

    def __init__(self, errors=(), pause=0.8):
        self.errors, self.pause, self.bodies, self.headers = list(errors), pause, [], []

    def open(self, call, timeout):
        self.bodies.append(json.loads(call.data))
        self.headers.append(call.headers)
        if self.errors:
            code, message = self.errors.pop(0)
            raise urllib.error.HTTPError(call.full_url, code, '', {}, io.BytesIO(
                json.dumps({'error': {'message': message}}).encode()))
        text = self.bodies[-1]['input'][0]['content'][0]['text']
        parts = [silence(0.1)]
        for phrase in text.split(PAUSE):
            parts += [tone(0.05 * len(phrase)), silence(self.pause)]
        return io.BytesIO(json.dumps(answer(np.concatenate(parts))).encode())


@pytest.fixture
def google(monkeypatch):
    fake = FakeGoogle()
    monkeypatch.setattr(google_tts, '_opener', fake)
    monkeypatch.setattr(google_tts.time, 'sleep', lambda seconds: None)
    monkeypatch.setenv('GEMINI_API_KEY', 'secret-key')
    monkeypatch.delenv('GOOGLE_API_KEY', raising=False)
    return fake


@pytest.fixture
def project(tmp_path):
    (tmp_path / 'project.json').write_text(json.dumps(
        {'language': 'en', 'engine': ENGINE, 'voice': 'builtin', 'speed': 1.0}), encoding='utf-8')
    (tmp_path / 'pitch.md').write_text(
        '### Scene 1: A\n**Narration:**\nHello there everyone. This is the second one. Bye.\n\n'
        '### Scene 2: B\n**Narration:**\nOnly one here.\n', encoding='utf-8')
    return Project.load(tmp_path)


def test_split_ignores_a_pause_inside_a_phrase():
    texts = ['a' * 40, 'b' * 20]  # the first phrase holds a pause longer than the real break
    audio = np.concatenate([silence(0.2), tone(1), silence(0.7), tone(1), silence(0.5), tone(1), silence(0.3)])
    first, second = split_at_pauses(audio, RATE, texts)
    assert len(first) / RATE == pytest.approx(2.78, abs=0.05)
    assert len(second) / RATE == pytest.approx(1.08, abs=0.05)


def test_split_gives_up_when_there_are_too_few_pauses():
    assert split_at_pauses(tone(3), RATE, ['one', 'two']) is None
    assert split_at_pauses(silence(1), RATE, ['one']) is None


def test_a_scene_is_one_request_and_keeps_its_phrases(project, google):
    narrate(project)
    assert len(google.bodies) == 2
    timings = json.loads((project.narration / 'timings.json').read_text())
    assert [p['text'] for p in timings['1']] == ['Hello there everyone.', 'This is the second one.', 'Bye.']
    lengths = [p['end'] - p['start'] for p in timings['1']]
    assert lengths == pytest.approx([0.05 * 21 + 0.08, 0.05 * 23 + 0.08, 0.05 * 4 + 0.08], abs=0.04)
    narrate(project)
    assert len(google.bodies) == 2  # everything cached
    narrate(project, only={1}, fresh=True)
    assert len(google.bodies) == 3


def test_phrases_that_cannot_be_split_are_spoken_one_by_one(project, google):
    google.pause = 0
    narrate(project, only={1})
    assert len(google.bodies) == 4  # the scene, then its three phrases


def test_voice_folder_sets_voice_and_style(tmp_path, google):
    (tmp_path / 'reference.json').write_text('{"voice": "Puck", "style": "calm"}', encoding='utf-8')
    engine = GoogleEngine('cpu', 'bn')
    engine.prepare(tmp_path)
    engine.speak('Hello.', 1.0, None, tmp_path)
    body = google.bodies[0]
    assert body['generation_config'] == {'speech_config': [{'voice': 'Puck'}]}
    assert body['input'][0]['content'][0]['annotations'] == [{'type': 'speech_metadata', 'style': 'calm'}]
    assert body['store'] is False


def test_daily_limit_stops_at_once_and_hides_the_key(google):
    google.errors = [(429, 'Quota exceeded: requests per day for secret-key')]
    with pytest.raises(SystemExit) as stopped:
        GoogleEngine('cpu', 'en').speak('Hello.', 1.0, None, None)
    assert 'again later' in str(stopped.value) and 'secret-key' not in str(stopped.value)
    assert len(google.bodies) == 1


def test_minute_limit_and_server_errors_are_retried(google):
    google.errors = [(429, 'per minute. Please retry in 12.5s'), (503, 'overloaded')]
    GoogleEngine('cpu', 'en').speak('Hello.', 1.0, None, None)
    assert len(google.bodies) == 3


def test_a_wrong_key_is_not_retried(google):
    google.errors = [(400, 'API key not valid')]
    with pytest.raises(SystemExit, match='API key not valid'):
        GoogleEngine('cpu', 'en').speak('Hello.', 1.0, None, None)
    assert len(google.bodies) == 1


def test_key_from_file_or_a_clear_message(monkeypatch, tmp_path):
    for name in ('GOOGLE_API_KEY', 'GEMINI_API_KEY'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(google_tts, 'KEY_FILE', tmp_path / 'google-key')
    with pytest.raises(SystemExit, match='needs an API key'):
        google_tts.api_key()
    (tmp_path / 'google-key').write_text(' from-file \n', encoding='utf-8')
    assert google_tts.api_key() == 'from-file'
