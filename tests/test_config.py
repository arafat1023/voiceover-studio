from pathlib import Path

import pytest

from studio.config import ENGINE_SPECS, STUDIO_ROOT, engine_spec, reference_dir


def test_defaults_are_bangla(make_project):
    project = make_project()
    assert project.language == 'bn'
    assert project.font == 'Kalpurush'
    assert project.voice == STUDIO_ROOT / 'voices' / 'speaker-00737'


def test_english_uses_a_latin_font(make_project):
    assert make_project({'language': 'en'}).font == 'Arial'


def test_output_defaults_to_the_project_folder(make_project):
    project = make_project()
    assert project.output == project.root / 'video.mp4'


def test_relative_output_is_inside_the_project(make_project):
    project = make_project({'output': 'out/demo.mp4'})
    assert project.output == project.root / 'out' / 'demo.mp4'


def test_home_and_absolute_outputs_are_kept(make_project, tmp_path):
    assert make_project({'output': '~/x.mp4'}).output == Path.home() / 'x.mp4'
    absolute = str(tmp_path / 'abs.mp4')
    assert make_project({'output': absolute}).output == Path(absolute)


def test_relative_voice_is_under_the_repo(make_project):
    assert make_project({'voice': 'voices/alice'}).voice == STUDIO_ROOT / 'voices' / 'alice'


def test_cast_maps_speakers_to_voices(make_project):
    project = make_project({'voice': 'builtin', 'cast': {'Rina': 'voices/rina'}})
    assert project.speaker_voice('narrator') is None
    assert project.speaker_voice('rina') == STUDIO_ROOT / 'voices' / 'rina'
    with pytest.raises(SystemExit, match='not in project.json "cast"'):
        project.speaker_voice('tom')


def test_emotion_uses_the_voice_subfolder(tmp_path):
    (tmp_path / 'angry').mkdir()
    (tmp_path / 'reference.wav').touch()
    (tmp_path / 'angry' / 'reference.wav').touch()
    assert reference_dir(tmp_path, None, 'chatterbox') == tmp_path
    assert reference_dir(tmp_path, 'neutral', 'chatterbox') == tmp_path
    assert reference_dir(tmp_path, 'angry', 'chatterbox') == tmp_path / 'angry'
    with pytest.raises(SystemExit, match='reference.txt'):
        reference_dir(tmp_path, 'angry', 'indicf5')
    with pytest.raises(SystemExit, match='"sad" clip'):
        reference_dir(tmp_path, 'sad', 'chatterbox')


def test_builtin_voice_has_no_emotions_and_only_some_engines_have_one():
    assert reference_dir(None, None, 'chatterbox') is None
    with pytest.raises(SystemExit, match='built-in voice has no'):
        reference_dir(None, 'angry', 'chatterbox')
    with pytest.raises(SystemExit, match='IndicF5 has no built-in voice'):
        reference_dir(None, None, 'indicf5')


def test_each_language_has_a_default_engine(make_project):
    assert make_project().engine == 'indicf5'
    assert make_project({'language': 'en'}).engine == 'chatterbox'
    with pytest.raises(SystemExit, match='language must be one of'):
        make_project({'language': 'xx'}).engine  # noqa: B018


def test_project_can_name_another_engine(make_project):
    assert make_project({'engine': 'tests.fake_engine:FakeEngine'}).engine == 'tests.fake_engine:FakeEngine'
    with pytest.raises(SystemExit, match="speaks en, not 'bn'"):
        make_project({'engine': 'tests.fake_engine:EnglishOnly'}).engine  # noqa: B018
    with pytest.raises(SystemExit, match='speaks en'):
        make_project({'engine': 'chatterbox'}).engine  # noqa: B018 (Bangla project)


def test_third_party_engine_spec_comes_from_the_class():
    spec = engine_spec('tests.fake_engine:EnglishOnly')
    assert (spec.title, spec.languages, spec.files, spec.builtin) == ('Fake', ('en',), ('reference.wav',), False)
    with pytest.raises(SystemExit, match='unknown engine'):
        engine_spec('nosuch')
    with pytest.raises(SystemExit, match='cannot load engine'):
        engine_spec('tests.fake_engine:Missing')


def test_built_in_engines_match_their_specs():
    tts = pytest.importorskip('studio.tts')
    assert set(tts.ENGINES) == set(ENGINE_SPECS)
