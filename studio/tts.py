"""Text-to-speech in a cloned voice, local by default. One `Voice` class over interchangeable engines:

    indicf5     Bangla (the default for "bn"). IndicF5, F5-TTS trained on Indian languages. Needs
                reference.wav + reference.txt.
    chatterbox  English (the default for "en"). Chatterbox Turbo (Resemble AI). Needs only
                reference.wav (at least 5 s), or the folder name "builtin" for the model's own voice.
                Its output carries Resemble's inaudible Perth watermark, which marks it as AI-generated.

A voice is a folder with `reference.wav` (8-12 s of clean speech) and, for IndicF5, `reference.txt`
(exactly what that clip says, English words written in Bangla script as spoken). Nothing is
trained: every call imitates the reference, so any voice can speak either language. The clone also
copies the clip's mood, so a voice can hold one subfolder per emotion (voices/rina/angry/...).

    from studio.tts import Voice
    voice = Voice('voices/speaker-00737', language='bn')
    audio, rate = voice.speak('আসসালামু আলাইকুম।', speed=0.9)
    voice.use('voices/rina/angry')  # same model, another reference

Adding an engine: project.json "engine": "mypackage.myengine:MyEngine" loads any class shaped like
the two below, without changing this repo. Import heavy libraries inside __init__, not at the top
of the module, so the text checks stay fast.

    class MyEngine:
        title = 'My TTS'              # for messages
        languages = ('bn',)           # language codes it speaks ('*' = any the studio supports)
        files = ('reference.wav',)    # what a voice folder must hold
        builtin = False               # True if voice "builtin" (None below) means its own voice

        def __init__(self, device: str, language: str): ...    # load the model once
        def prepare(self, voice: Path | None) -> None: ...      # get ready to speak in this folder
        def speak(self, text, speed, seconds, voice) -> tuple[np.ndarray, int]: ...
            # mono float audio and its sample rate; speed < 1 is slower; seconds, when set, is the
            # length the clip must have (use stretch() below if the model cannot do it itself)
        def speak_many(self, texts, speed, voice) -> list[tuple[np.ndarray, int]] | None: ...
            # optional, for engines that pay per request: several phrases of one speaker at once,
            # one clip each. None = could not tell them apart; they are then spoken one by one.

studio/google_tts.py is such an engine: an optional cloud voice that uses your own API key.
"""
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from studio.config import STUDIO_ROOT, load_engine_class, pick_engine, resolve_voice

MODEL_DIR = STUDIO_ROOT / 'models' / 'indicf5-base'
# IndicF5's architecture (from its model.py).
DIT_CONFIG = dict(dim=1024, depth=22, heads=16, ff_mult=2, text_dim=512, conv_layers=4)
SAMPLE_RATE = 24000
LANGUAGE_NAMES = {'bn': 'Bangla', 'en': 'English'}


def not_installed(language: str) -> SystemExit:
    return SystemExit(f'The {LANGUAGE_NAMES[language]} engine is not installed. Add it with: '
                      f'LANGUAGES={language} ./setup.sh  (this adds it; what is already installed is kept)')


def pick_device(requested: str = 'auto') -> str:
    if requested != 'auto':
        return requested
    try:
        import torch
    except ImportError:  # an engine that runs elsewhere (another venv, a server) needs no torch here
        return 'cpu'
    if torch.backends.mps.is_available():
        return 'mps'
    return 'cuda' if torch.cuda.is_available() else 'cpu'


def stretch(audio: np.ndarray, rate: int, factor: float) -> np.ndarray:
    """Change tempo without changing pitch (ffmpeg atempo); factor < 1 is slower."""
    if abs(factor - 1.0) < 0.01:
        return audio
    filters = []
    while factor < 0.5 or factor > 2.0:  # atempo takes 0.5-2.0 per stage
        step = 0.5 if factor < 0.5 else 2.0
        filters.append(f'atempo={step}')
        factor /= step
    filters.append(f'atempo={factor:.4f}')
    out = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'f32le', '-ar', str(rate), '-ac', '1', '-i', 'pipe:0',
                          '-af', ','.join(filters), '-f', 'f32le', 'pipe:1'],
                         input=audio.astype(np.float32).tobytes(), capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


def normalise(audio: np.ndarray) -> np.ndarray:
    audio = np.asarray(audio, dtype=np.float32)
    return audio / (float(np.max(np.abs(audio))) or 1.0) * 0.89


class IndicF5Engine:
    def __init__(self, device: str, language: str = 'bn'):
        try:
            from f5_tts.infer.utils_infer import load_model, load_vocoder, preprocess_ref_audio_text
            from f5_tts.model import DiT
        except ImportError:
            raise not_installed('bn') from None
        from safetensors.torch import load_file
        if not (MODEL_DIR / 'model.safetensors').exists():
            raise not_installed('bn')
        self.preprocess = preprocess_ref_audio_text
        self.references = {}
        self.device = device
        self.model = load_model(DiT, DIT_CONFIG, mel_spec_type='vocos',
                                vocab_file=str(MODEL_DIR / 'checkpoints' / 'vocab.txt'), device=device)
        # The weights are saved from a compiled EMA copy; strip that prefix and load strictly so a
        # mismatch fails loudly instead of quietly producing a different voice. The file also bundles
        # the vocoder's weights; only the EMA model's are loaded here.
        weights = load_file(str(MODEL_DIR / 'model.safetensors'), device='cpu')
        prefix = 'ema_model._orig_mod.'
        state = {k[len(prefix):]: v for k, v in weights.items() if k.startswith(prefix)}
        for key in ['mel_spec.mel_stft.mel_scale.fb', 'mel_spec.mel_stft.spectrogram.window']:
            state.pop(key, None)
        self.model.load_state_dict(state, strict=True)
        self.model = self.model.to(device).eval()
        self.vocoder = load_vocoder(vocoder_name='vocos', is_local=False, device=device)

    def prepare(self, voice: Path | None) -> None:
        if voice is None:
            raise SystemExit('Bangla needs a voice folder with reference.wav + reference.txt (no built-in voice)')
        if voice not in self.references:
            ref_audio, ref_text = self.preprocess(
                str(voice / 'reference.wav'), (voice / 'reference.txt').read_text(encoding='utf-8').strip())
            self.references[voice] = ref_audio, ref_text, sf.info(ref_audio).duration

    def speak(self, text: str, speed: float, seconds: float | None, voice: Path | None) -> tuple[np.ndarray, int]:
        import torch
        from f5_tts.infer.utils_infer import infer_process
        ref_audio, ref_text, ref_seconds = self.references[voice]
        with torch.inference_mode():
            audio, rate, _ = infer_process(
                ref_audio, ref_text, text, self.model, self.vocoder, mel_spec_type='vocos',
                speed=speed, device=self.device, fix_duration=ref_seconds + seconds if seconds else None)
        return normalise(audio), rate or SAMPLE_RATE


class ChatterboxEngine:
    """Chatterbox Turbo has no speed or length control, so both are applied afterwards with a
    pitch-preserving time stretch. It has no emotion setting either (Turbo ignores `exaggeration`):
    the mood comes from the reference clip, plus sound tags in the text such as [laugh] or [cough]."""

    def __init__(self, device: str, language: str = 'en'):
        import librosa
        try:
            from chatterbox.tts_turbo import ChatterboxTurboTTS
        except ImportError:
            raise not_installed('en') from None
        self.librosa = librosa
        self.model = ChatterboxTurboTTS.from_pretrained(device=device)
        self.references = {None: self.model.conds}  # None = the built-in voice

    def prepare(self, voice: Path | None) -> None:
        if voice not in self.references:
            reference = voice / 'reference.wav'
            if sf.info(str(reference)).duration <= 5.0:
                raise SystemExit(f'{reference} must be longer than 5 s for the English engine')
            self.model.prepare_conditionals(str(reference))
            self.references[voice] = self.model.conds

    def speak(self, text: str, speed: float, seconds: float | None, voice: Path | None) -> tuple[np.ndarray, int]:
        import torch
        self.model.conds = self.references[voice]
        with torch.inference_mode():
            audio = self.model.generate(text).squeeze(0).cpu().numpy()
        rate = self.model.sr
        audio, _ = self.librosa.effects.trim(audio, top_db=40)
        if seconds:
            audio = stretch(audio, rate, len(audio) / rate / seconds)
        else:
            audio = stretch(audio, rate, speed)
        return normalise(audio), rate


# Must match config.ENGINE_SPECS (a test checks this).
ENGINES = {'indicf5': IndicF5Engine, 'chatterbox': ChatterboxEngine}


class Voice:
    """A loaded model plus the reference voice it speaks in. Load once, speak many lines, and switch
    references (speakers, or one speaker's emotions) without reloading the model."""

    def __init__(self, voice_dir: str | Path | None, language: str = 'bn', device: str = 'auto',
                 engine: str | None = None):
        self.language = language
        self.engine_name = pick_engine(language, engine)
        cls = ENGINES.get(self.engine_name) or load_engine_class(self.engine_name)
        self.engine = cls(pick_device(device), language)
        self.use(voice_dir)

    def use(self, voice_dir: str | Path | None) -> None:
        """Speak from now on in this reference folder ("builtin" or None = the engine's own voice)."""
        self.reference = resolve_voice(voice_dir)
        self.engine.prepare(self.reference)

    def speak(self, text: str, speed: float = 0.9, seconds: float | None = None) -> tuple[np.ndarray, int]:
        """`speed` below 1 is slower. `seconds` forces the clip length (short phrases the model rushes)."""
        return self.engine.speak(text, speed, seconds, self.reference)

    @property
    def speaks_many(self) -> bool:
        return hasattr(self.engine, 'speak_many')

    def speak_many(self, texts: list[str], speed: float = 0.9) -> list[tuple[np.ndarray, int]] | None:
        return self.engine.speak_many(texts, speed, self.reference)
