"""narrate and make end to end, with the fake engine (tests/fake_engine.py) instead of a model."""
import json

import pytest
import soundfile as sf

from studio.config import Project
from studio.narrate import narrate
from tests.fake_engine import FakeEngine

PITCH = '''# Demo

### Scene 1: Intro
**Narration:**
Welcome to the demo. It is short.

### Scene 2: End
**Narration:**
Thanks for watching.
'''


@pytest.fixture
def project(tmp_path):
    FakeEngine.loads, FakeEngine.spoken = 0, []
    (tmp_path / 'project.json').write_text(json.dumps(
        {'language': 'en', 'engine': 'tests.fake_engine:FakeEngine', 'voice': 'builtin'}), encoding='utf-8')
    (tmp_path / 'pitch.md').write_text(PITCH, encoding='utf-8')
    return lambda: Project.load(tmp_path)


def test_narrate_writes_scenes_and_timings(project):
    narrate(project())
    out = project().narration
    timings = json.loads((out / 'timings.json').read_text(encoding='utf-8'))
    assert [p['text'] for p in timings['1']] == ['Welcome to the demo.', 'It is short.']
    assert timings['1'][1]['start'] == pytest.approx(timings['1'][0]['end'] + 0.32, abs=0.001)
    assert sf.info(str(out / 'scene-02.wav')).duration == pytest.approx(timings['2'][-1]['end'], abs=0.01)


def test_second_run_reuses_every_take_without_loading_the_model(project):
    narrate(project())
    first = (project().narration / 'scene-01.wav').read_bytes()
    FakeEngine.loads, FakeEngine.spoken = 0, []
    narrate(project())
    assert (FakeEngine.loads, FakeEngine.spoken) == (0, [])
    assert (project().narration / 'scene-01.wav').read_bytes() == first


def test_only_the_changed_phrase_is_spoken_again(project):
    narrate(project())
    FakeEngine.spoken = []
    pitch = project().pitch
    pitch.write_text(PITCH.replace('It is short.', 'It is very short.'), encoding='utf-8')
    narrate(project())
    assert FakeEngine.spoken == ['It is very short.']
    assert len(list((project().narration / 'takes').glob('*.wav'))) == 3  # the old take was pruned


def test_settings_that_change_the_audio_invalidate_the_take(project):
    narrate(project())
    FakeEngine.spoken = []
    narrate(project(), speed=0.8)
    assert len(FakeEngine.spoken) == 3


def test_fresh_and_only(project):
    narrate(project())
    FakeEngine.spoken = []
    narrate(project(), only={2}, fresh=True)
    assert FakeEngine.spoken == ['Thanks for watching.']
    assert len(list((project().narration / 'takes').glob('*.wav'))) == 3  # --only never prunes
    with pytest.raises(SystemExit, match='no such scene'):
        narrate(project(), only={9})


def test_make_stops_on_a_cue_that_is_not_in_the_narration(project, monkeypatch):
    from studio import make
    project().cues.write_text(json.dumps({'1': [{'at': None, 'shot': 'a'}, {'at': 'nowhere', 'box': [0, 0, 1, 1]}],
                                          '2': [{'at': None, 'shot': 'a'}]}), encoding='utf-8')
    monkeypatch.setattr('studio.build.Builder.build', lambda self, out, only=None: pytest.fail('built anyway'))
    with pytest.raises(SystemExit, match='scene 1: cue phrase not found'):
        make.make(project())


def test_make_skips_an_unchanged_video(project, monkeypatch):
    from studio import make
    project().cues.write_text(json.dumps({'1': [{'at': None, 'shot': 'a'}], '2': [{'at': None, 'shot': 'a'}]}),
                              encoding='utf-8')
    built = []

    def fake_build(self, out, only=None):
        built.append(out)
        out.write_bytes(b'video')
    monkeypatch.setattr('studio.build.Builder.build', fake_build)
    make.make(project())
    make.make(project())
    assert len(built) == 1
    project().cues.write_text(json.dumps({'1': [{'at': 'Welcome', 'shot': 'a'}], '2': [{'at': None, 'shot': 'a'}]}),
                              encoding='utf-8')
    make.make(project())
    assert len(built) == 2
    make.make(project(), force=True)
    assert len(built) == 3
