"""Project configuration: one folder per video under projects/, described by project.json.

A project folder holds:
    project.json   settings (voice, pacing, cards, insets, output path)
    pitch.md       the script: "### Scene N: ..." blocks, each with a "**Narration:**" paragraph
    cues.json      per scene: which screenshot to show and what to highlight on which phrase
    shots/         screenshots (any width; boxes in cues.json use that screenshot's own pixels)
    assets/        logo and other images used by the cards
Generated (safe to delete): narration/, cards/, work/
"""
import importlib
import json
from dataclasses import dataclass, field
from pathlib import Path

STUDIO_ROOT = Path(__file__).resolve().parent.parent
BUILTIN = 'builtin'
NARRATOR = 'narrator'
NEUTRAL = 'neutral'


@dataclass(frozen=True)
class EngineSpec:
    """What a TTS engine needs, known without loading it (studio.tts holds the engines themselves)."""
    title: str
    languages: tuple[str, ...]  # language codes it can speak; '*' = any
    files: tuple[str, ...] = ('reference.wav',)  # what a voice folder must hold for it
    builtin: bool = False  # has a voice of its own (voice "builtin")


# The engines that ship with the studio, and the one each language uses unless project.json says
# "engine". Any other engine is a class named as "package.module:Class" (see studio.tts).
ENGINE_SPECS = {
    'indicf5': EngineSpec('IndicF5', ('bn',), ('reference.wav', 'reference.txt')),
    'chatterbox': EngineSpec('Chatterbox Turbo', ('en',), builtin=True),
}
DEFAULT_ENGINE = {'bn': 'indicf5', 'en': 'chatterbox'}


def load_engine_class(name: str):
    """The class of a third-party engine named "package.module:Class"."""
    module, _, attribute = name.partition(':')
    if not module or not attribute:
        raise SystemExit(f'unknown engine {name!r}: use one of {", ".join(ENGINE_SPECS)} or "package.module:Class"')
    try:
        return getattr(importlib.import_module(module), attribute)
    except (ImportError, AttributeError) as error:
        raise SystemExit(f'cannot load engine {name!r}: {error}') from None


def engine_spec(name: str) -> EngineSpec:
    if name in ENGINE_SPECS:
        return ENGINE_SPECS[name]
    cls = load_engine_class(name)
    return EngineSpec(getattr(cls, 'title', name), tuple(getattr(cls, 'languages', ('*',))),
                      tuple(getattr(cls, 'files', ('reference.wav',))), bool(getattr(cls, 'builtin', False)))


def pick_engine(language: str, engine: str | None = None) -> str:
    """The engine to use for this language: the one asked for, or the language's default."""
    if engine is None:
        if language not in DEFAULT_ENGINE:
            raise SystemExit(f'language must be one of {", ".join(DEFAULT_ENGINE)} unless project.json names an '
                             f'"engine" that speaks it, not {language!r}')
        return DEFAULT_ENGINE[language]
    spec = engine_spec(engine)
    if '*' not in spec.languages and language not in spec.languages:
        raise SystemExit(f'engine {engine} speaks {", ".join(spec.languages)}, not {language!r}')
    return engine


def resolve_voice(voice_dir: str | Path | None) -> Path | None:
    """The voice folder, or None for the English engine's built-in voice."""
    if voice_dir is None or str(voice_dir) == BUILTIN or Path(voice_dir).name == BUILTIN:
        return None
    voice = Path(voice_dir)
    return voice if voice.is_absolute() else STUDIO_ROOT / voice


def reference_dir(voice: Path | None, emotion: str | None, engine: str) -> Path | None:
    """The folder whose clip the model imitates: the voice folder for neutral speech, or its
    <emotion>/ subfolder (voices/rina/angry/reference.wav), since the clip's mood is what the clone
    copies. None is the engine's built-in voice. Fails if a file the engine needs is missing."""
    spec = engine_spec(engine)
    folder = voice
    if emotion and emotion != NEUTRAL:
        if voice is None:
            raise SystemExit(f'the built-in voice has no "{emotion}" clip: give this speaker a voice folder')
        folder = voice / emotion
    if folder is None:
        if not spec.builtin:
            raise SystemExit(f'{spec.title} has no built-in voice: give a voice folder with {" + ".join(spec.files)}')
        return None
    missing = [name for name in spec.files if not (folder / name).exists()]
    if missing:
        raise SystemExit(f'{folder} needs {" and ".join(missing)}'
                         + (f' (the "{emotion}" clip of {voice.name})' if folder != voice else ''))
    return folder


@dataclass
class Project:
    root: Path
    data: dict = field(default_factory=dict)

    @classmethod
    def load(cls, folder: str | Path) -> 'Project':
        root = Path(folder).expanduser().resolve()
        data = json.loads((root / 'project.json').read_text(encoding='utf-8'))
        return cls(root, data)

    def get(self, key: str, default=None):
        return self.data.get(key, default)

    @property
    def pitch(self) -> Path:
        return self.root / self.get('pitch', 'pitch.md')

    @property
    def cues(self) -> Path:
        return self.root / self.get('cues', 'cues.json')

    @property
    def shots(self) -> Path:
        return self.root / 'shots'

    @property
    def narration(self) -> Path:
        return self.root / 'narration'

    @property
    def cards(self) -> Path:
        return self.root / 'cards'

    @property
    def work(self) -> Path:
        return self.root / 'work'

    @property
    def language(self) -> str:
        """'bn' (Bangla, IndicF5) or 'en' (English, Chatterbox)."""
        return self.get('language', 'bn')

    @property
    def engine(self) -> str:
        """The TTS engine: project.json "engine", or the language's default (indicf5 / chatterbox)."""
        return pick_engine(self.language, self.get('engine'))

    @property
    def font(self) -> str:
        """Default font for captions and cards: Kalpurush shapes Bangla well; Arial exists on macOS
        and is aliased by fontconfig on Linux (Liberation Sans / DejaVu Sans)."""
        return 'Kalpurush' if self.language == 'bn' else 'Arial'

    @property
    def voice(self) -> Path:
        voice = Path(self.get('voice', 'voices/speaker-00737'))
        return voice if voice.is_absolute() else STUDIO_ROOT / voice

    def speaker_voice(self, speaker: str) -> Path | None:
        """A speaker's voice folder (None = the English model's built-in voice): `voice` for the
        narrator, `cast` for everyone else."""
        if speaker == NARRATOR:
            return resolve_voice(self.voice)
        cast = {name.lower(): voice for name, voice in self.get('cast', {}).items()}
        if speaker not in cast:
            raise SystemExit(f'speaker "{speaker}" is not in project.json "cast" '
                             f'(add e.g. "cast": {{"{speaker}": "voices/{speaker}"}})')
        return resolve_voice(cast[speaker])

    @property
    def output(self) -> Path:
        """Where the full build goes: absolute or ~ paths as given, relative paths inside the project
        folder (not the folder the command runs from)."""
        output = Path(self.get('output', 'video.mp4')).expanduser()
        return output if output.is_absolute() else self.root / output

    def asset(self, name: str) -> Path:
        path = Path(name)
        return path if path.is_absolute() else self.root / path
