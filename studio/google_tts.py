"""Optional cloud voice: Google's Gemini text-to-speech, with your own API key.

Unlike the built-in engines this one is not local: the narration text is sent to Google. It is never
used unless project.json asks for it:

    { "language": "bn", "engine": "studio.google_tts:GoogleEngine", "voice": "builtin", "speed": 1.0 }

Key: get one at https://aistudio.google.com/apikey, then either set GOOGLE_API_KEY or GEMINI_API_KEY,
or save it (alone, as plain text) in ~/.config/voiceover-studio/google-key. Never put it in the repo.
A key from a project with billing turned on costs money; the engine cannot tell the two apart.

Voice: "builtin" is the prebuilt voice Kore with no style. For another voice, make a voice folder with
a reference.json; an emotion is a subfolder with its own:

    voices/presenter/reference.json     { "voice": "Sulafat", "style": "warm, clear and unhurried" }

Requests are limited per day, so a scene is sent as one request (speak_many) with a pause tag between
its phrases, and the audio is cut at those pauses.

API reference: https://ai.google.dev/gemini-api/docs/speech-generation
"""
import base64
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf

from studio.tts import normalise, stretch

URL = 'https://generativelanguage.googleapis.com/v1beta/interactions'
MODEL = 'gemini-3.8-flash-tts'
DEFAULT_VOICE = {'voice': 'Kore'}
KEY_FILE = Path('~/.config/voiceover-studio/google-key')
PAUSE = ' <long pause> '
TRIES = 3
LONGEST_WAIT = 90  # seconds to wait out a per-minute limit; anything longer is a daily one


def api_key() -> str:
    for name in ('GOOGLE_API_KEY', 'GEMINI_API_KEY'):  # the order Google's own SDK uses
        if os.environ.get(name, '').strip():
            return os.environ[name].strip()
    path = KEY_FILE.expanduser()
    if path.exists():
        if path.stat().st_mode & 0o077:
            print(f'warning: other users can read {path}; run: chmod 600 {path}', file=sys.stderr)
        key = path.read_text(encoding='utf-8').strip()
        if key:
            return key
    raise SystemExit(f'The Google voice needs an API key: set GEMINI_API_KEY, or save the key in {KEY_FILE} '
                     '(docs/GUIDE.md, "Google voice")')


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # a redirect would carry the key to another address
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def _retry_seconds(message: str) -> float | None:
    match = re.search(r'retry in (?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?', message)
    if not match or not any(match.groups()):
        return None
    hours, minutes, seconds = (float(part or 0) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def request(key: str, text: str, voice: dict) -> tuple[np.ndarray, int]:
    """One spoken text. Waits out a per-minute limit; stops with a clear message on a daily one."""
    content = {'type': 'text', 'text': text}
    if voice.get('style'):
        content['annotations'] = [{'type': 'speech_metadata', 'style': voice['style']}]
    body = json.dumps({
        'model': MODEL,
        'store': False,
        'input': [{'type': 'user_input', 'content': [content]}],
        'response_format': {'type': 'audio'},
        'generation_config': {'speech_config': [{'voice': voice['voice']}]},
    }).encode()
    for attempt in range(1, TRIES + 1):
        call = urllib.request.Request(URL, data=body, headers={'Content-Type': 'application/json', 'x-goog-api-key': key})
        try:
            with _opener.open(call, timeout=300) as response:
                return read_audio(json.load(response))
        except urllib.error.HTTPError as error:
            message = error_message(error, key)
            if error.code == 429:
                wait = _retry_seconds(message)
                daily = re.search(r'per ?day', message, re.I)
                if daily or attempt == TRIES or (wait or 0) > LONGEST_WAIT:
                    raise SystemExit(f'Google: the limit for this key is used up. Finished phrases are kept, so run '
                                     f'the same command again later.\n  {message}') from None
                wait = wait or 30
            elif error.code >= 500 and attempt < TRIES:
                wait = 5 * attempt
            else:
                raise SystemExit(f'Google refused the request ({error.code}): {message}') from None
        except (urllib.error.URLError, TimeoutError) as error:
            if attempt == TRIES:
                raise SystemExit(f'cannot reach Google: {getattr(error, "reason", error)}') from None
            wait = 5 * attempt
        print(f'  (Google: trying again in {wait:.0f}s)', flush=True)
        time.sleep(wait + 1)
    raise AssertionError('unreachable')


def error_message(error: urllib.error.HTTPError, key: str) -> str:
    raw = error.read().decode(errors='replace')
    try:
        raw = json.loads(raw)['error']['message']
    except (ValueError, KeyError, TypeError):
        pass
    return str(raw).replace(key, '<key>')[:400]


def read_audio(answer: dict) -> tuple[np.ndarray, int]:
    clips = [part['data'] for step in answer.get('steps', []) if step.get('type') == 'model_output'
             for part in step.get('content', []) if part.get('type') == 'audio' and part.get('data')]
    if not clips:
        raise SystemExit('Google sent no audio back. Run it again, or change the wording.')
    audio, rate = sf.read(io.BytesIO(base64.b64decode(clips[-1])), dtype='float32', always_2d=True)
    return audio.mean(axis=1), rate


FRAME = 0.01  # seconds


def _quiet_frames(audio: np.ndarray, rate: int) -> np.ndarray:
    size = int(rate * FRAME)
    count = len(audio) // size
    level = np.sqrt(np.mean(audio[:count * size].reshape(count, size) ** 2, axis=1))
    return level <= 0.03 * np.percentile(level, 95)


def split_at_pauses(audio: np.ndarray, rate: int, texts: list[str]) -> list[np.ndarray] | None:
    """Cut one recording of several phrases into one clip per phrase, or None if the pauses do not
    fit. The cuts are the long pauses closest to where each phrase should end, judging by its share
    of the text, so a pause inside a phrase is not mistaken for its end."""
    quiet = _quiet_frames(audio, rate)
    loud = np.flatnonzero(~quiet)
    if not len(loud):
        return None
    first, last = loud[0], loud[-1] + 1
    edges = np.flatnonzero(np.diff(quiet[first:last].astype(int))) + first + 1
    pauses = [(start, end) for start, end in zip(edges[::2], edges[1::2], strict=True) if (end - start) * FRAME >= 0.2]
    cuts = len(texts) - 1
    if len(pauses) < cuts:
        return None
    # Positions are measured in speech only, so the pauses themselves do not shift them.
    speech = np.cumsum(~quiet)
    position = [speech[start] / speech[-1] for start, _ in pauses]
    share = np.cumsum([len(text) for text in texts]) / sum(len(text) for text in texts)
    # best[c][p]: the best score with cut c at pause p; a longer pause is better, a misplaced one worse.
    best = np.full((cuts, len(pauses)), -np.inf)
    came_from = np.zeros((cuts, len(pauses)), dtype=int)
    for cut in range(cuts):
        for index, (start, end) in enumerate(pauses):
            score = min((end - start) * FRAME, 1.0) - 8 * abs(position[index] - share[cut])
            if cut == 0:
                best[cut, index] = score
            elif index:
                before = int(np.argmax(best[cut - 1, :index]))
                best[cut, index], came_from[cut, index] = best[cut - 1, before] + score, before
    chosen = []
    if cuts:
        index = int(np.argmax(best[-1]))
        if not np.isfinite(best[-1, index]):
            return None
        for cut in range(cuts - 1, -1, -1):
            chosen.append(pauses[index])
            index = came_from[cut, index]
    bounds = [first, *(edge for pause in reversed(chosen) for edge in pause), last]
    keep, size = 4, int(rate * FRAME)  # leave 40 ms around each clip so soft sounds are not clipped
    return [audio[max(0, (start - keep) * size):(end + keep) * size]
            for start, end in zip(bounds[::2], bounds[1::2], strict=True)]


class GoogleEngine:
    title = 'Google Gemini TTS (cloud)'
    languages = ('*',)
    files = ('reference.json',)
    builtin = True

    def __init__(self, device: str, language: str):
        self.key = api_key()
        self.voices = {None: DEFAULT_VOICE}
        print('voice: Google Gemini TTS (the narration text is sent to Google)', flush=True)

    def prepare(self, voice: Path | None) -> None:
        if voice not in self.voices:
            data = json.loads((voice / 'reference.json').read_text(encoding='utf-8'))
            if not data.get('voice'):
                raise SystemExit(f'{voice / "reference.json"} needs a "voice", e.g. {{"voice": "Kore"}}')
            self.voices[voice] = data

    def speak(self, text: str, speed: float, seconds: float | None, voice: Path | None) -> tuple[np.ndarray, int]:
        audio, rate = request(self.key, text, self.voices[voice])
        clips = split_at_pauses(audio, rate, [text])  # one phrase: only trims the silence around it
        audio = clips[0] if clips else audio
        audio = stretch(audio, rate, len(audio) / rate / seconds if seconds else speed)
        return normalise(audio), rate

    def speak_many(self, texts: list[str], speed: float, voice: Path | None) -> list[tuple[np.ndarray, int]] | None:
        audio, rate = request(self.key, PAUSE.join(texts), self.voices[voice])
        clips = split_at_pauses(normalise(audio), rate, texts)  # one level for the whole scene
        return clips and [(stretch(clip, rate, speed), rate) for clip in clips]
