"""Generate the narration: one clip per scene, spoken one phrase at a time, with exact timings.

    .venv/bin/python -m studio.narrate projects/<name> [--only 7,10] [--fresh]

Reads "### Scene N: ... **Narration:**" blocks from the project's pitch.md. Each scene is split into
phrases (at the end of each sentence and at colons), each phrase is spoken separately and joined with
a short gap, so the start and end of every phrase is known. Writes narration/scene-NN.wav,
narration/timings.json (used for synced captions and highlights) and narration/captions.json (the
original text).

Takes are cached in narration/takes/, keyed by the spoken text, the voice clip, the engine, speed,
fixed length and retakes. A run only speaks phrases that changed, and loads no model when none did,
so editing one sentence and running again is quick. --fresh speaks everything again. A full run (no
--only) deletes takes no phrase uses any more.

Dialogue: a tag in the narration switches speaker and emotion until the next tag; every scene starts
with the narrator, neutral. Sound tags like [laugh] are passed to the English engine and left out
of the captions.
    The door opened. {rina: afraid} Who's there? {tom} It's only me. [chuckle] {narrator} She laughed.

project.json keys used (all optional):
    language         "bn" (default, IndicF5) or "en" (Chatterbox)
    engine           another TTS engine for that language (see studio.tts)
    voice            voice folder (default voices/speaker-00737); "builtin" = English model's own voice
    cast             {"rina": "voices/rina"}: the other speakers' voice folders. An emotion is a
                     subfolder with its own clip: voices/rina/afraid/reference.wav (+ .txt for bn)
    speaker_gap      silence when the speaker changes (default 0.5)
    speed            below 1 is slower (default 0.9)
    voice_spellings  {"সিএসভি": "সি-এস-ভি"}: the voice gets the right side, captions keep the left
    fixed_seconds    {"আসসালামু আলাইকুম।": 1.8}: force the length of short phrases
    pause_before     {"1": "অনেকটাই স্বয়ংক্রিয়"}: split that scene's phrase there with a longer pause
    pause_seconds    length of that pause (default 0.5)
    sentence_gap / colon_gap            gaps after a sentence / a colon (0.32 / 0.18)
    comma_scenes + comma_gap            scenes whose lists are spoken item by item (pause after each)
    slow_scenes + slow_gap              scenes with a longer pause between sentences
    require_word_numbers                refuse digits in narration (default: true for bn, false for en)
    retakes          extra takes per phrase when Whisper hears different words (default 0 = off)
"""
import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import numpy as np
import soundfile as sf

from studio.config import NARRATOR, Project, reference_dir, resolve_voice

if TYPE_CHECKING:
    from studio.tts import Voice

# Sentence ends, and the words that join the last two items of a list, per language.
SENTENCE_END = {'bn': '।?!:', 'en': '.?!:'}
LIST_JOINERS = {'bn': '(?:এবং|আর)', 'en': '(?:and|or)'}
# Speech recognisers used to check takes (only when "retakes" is set).
ASR_MODELS = {'bn': 'bengaliAI/tugstugi_bengaliai-asr_whisper-medium', 'en': 'openai/whisper-small'}
GOOD_ENOUGH = 0.1
# {speaker} or {speaker: emotion}; [laugh], [cough], ... are Chatterbox Turbo's sound tags.
SPEAKER_TAG = re.compile(r'\{\s*([^{}:]+?)\s*(?::\s*([^{}]*?)\s*)?\}')
SOUND_TAG = re.compile(r'\s*\[[a-z ]+\]')


class Phrase(NamedTuple):
    text: str
    gap: float  # silence after it
    speaker: str = NARRATOR
    emotion: str | None = None  # None = neutral


def caption_text(text: str) -> str:
    """What the captions show and the cues match: the text without speaker and sound tags."""
    return re.sub(r'\s+', ' ', SOUND_TAG.sub('', SPEAKER_TAG.sub(' ', text))).strip()


def read_scenes(pitch) -> dict[int, str]:
    text = pitch.read_text(encoding='utf-8')
    scenes = {}
    for match in re.finditer(r'### Scene (\d+):.*?\*\*Narration:\*\*\n(.+?)(?=\n\n|\n###|\Z)', text, re.S):
        scenes[int(match.group(1))] = match.group(2).strip()
    return scenes


def split_phrases(project: Project, number: int, text: str) -> list[Phrase]:
    """Phrases with the silence that follows each one and who says them, in which mood."""
    pieces = SPEAKER_TAG.split(text)  # text, speaker, emotion, text, ...
    speaker_gap = project.get('speaker_gap', 0.5)
    parts, speaker, emotion = [], NARRATOR, None
    for index in range(0, len(pieces), 3):
        if index:
            new_speaker, emotion = pieces[index - 2].lower(), (pieces[index - 1] or '').lower() or None
            if parts and new_speaker != speaker:
                parts[-1] = parts[-1]._replace(gap=max(parts[-1].gap, speaker_gap))
            speaker = new_speaker
        parts += [Phrase(phrase, gap, speaker, emotion) for phrase, gap in _sentences(project, number, pieces[index])]
    marker = project.get('pause_before', {}).get(str(number))
    if marker:
        for index, part in enumerate(parts):
            if marker in part.text:
                first, second = part.text.split(marker, 1)
                parts[index:index + 1] = [part._replace(text=first.rstrip(' ,'), gap=project.get('pause_seconds', 0.5)),
                                          part._replace(text=marker + second)]
                break
    return parts


def _sentences(project: Project, number: int, text: str) -> list[tuple[str, float]]:
    language = project.language
    sentence_gap = project.get('sentence_gap', 0.32)
    colon_gap = project.get('colon_gap', 0.18)
    comma_gap = project.get('comma_gap', 0.8) if number in project.get('comma_scenes', []) else None
    slow_gap = project.get('slow_gap', 1.0) if number in project.get('slow_scenes', []) else None
    parts = []
    for match in re.finditer(rf'.+?(?:[{SENTENCE_END[language]}]|$)(?=\s|$)', text):
        phrase = match.group(0).strip()
        if not phrase:
            continue
        gap = colon_gap if phrase.endswith(':') else (slow_gap or sentence_gap)
        if comma_gap is None:
            parts.append((phrase, gap))
            continue
        items = [item.strip() for item in re.split(rf'(?<=,)\s+|\s+(?={LIST_JOINERS[language]}\s)', phrase) if item.strip()]
        parts += [(item, comma_gap) for item in items[:-1]] + [(items[-1], gap)]
    return parts


def for_voice(project: Project, text: str) -> str:
    for plain, spoken in project.get('voice_spellings', {}).items():
        text = text.replace(plain, spoken)
    if project.get('require_word_numbers', project.language == 'bn') and re.search(r'[0-9০-৯]', text):
        raise ValueError(f'digits in narration (write numbers in words): {text[:60]}')
    if project.language != 'en' and SOUND_TAG.search(text):
        raise ValueError(f'sound tags like [laugh] work only in English: {text[:60]}')
    return text


def _words(text: str) -> list[str]:
    # NFC first: Bangla letters like য় can be one code point or two (য + nukta), and the script and
    # the recogniser often store the same word in different forms.
    text = unicodedata.normalize('NFC', text).lower()
    return re.sub(r'[^\wঀ-৿]+', ' ', text).split()


def _same(expected: str, heard: str) -> bool:
    # A number in digits matches any one word: recognisers write "10" for "ten", which is not a
    # mistake in the take.
    return expected == heard or bool(re.fullmatch(r'[0-9০-৯]+', heard) or re.fullmatch(r'[0-9০-৯]+', expected))


def word_error(expected: str, heard: str) -> float:
    ref, hyp = _words(expected), _words(heard)
    if ''.join(ref) == ''.join(hyp):  # only the spacing differs, e.g. "ভয়েসওভার" heard as "ভয়েস ওভার"
        return 0.0
    row = list(range(len(hyp) + 1))
    for i in range(1, len(ref) + 1):
        diagonal, row[0] = row[0], i
        for j in range(1, len(hyp) + 1):
            cost = 0 if _same(ref[i - 1], hyp[j - 1]) else 1
            diagonal, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, diagonal + cost)
    return row[len(hyp)] / max(len(ref), 1)


class TakeChecker:
    """Transcribes a take and scores it against the text it should say."""

    def __init__(self, language: str):
        import librosa
        from transformers import pipeline
        self.librosa = librosa
        self.asr = pipeline('automatic-speech-recognition', model=ASR_MODELS[language], device='cpu')

    def score(self, text: str, audio: np.ndarray, rate: int) -> float:
        heard = self.asr({'raw': self.librosa.resample(audio, orig_sr=rate, target_sr=16000),
                          'sampling_rate': 16000})['text']
        return word_error(text, heard)


def best_take(voice: 'Voice', checker: TakeChecker | None, retakes: int, text: str, spoken: str,
              speed: float, seconds: float | None) -> tuple[np.ndarray, int]:
    best = None
    for _ in range(1 + (retakes if checker else 0)):
        audio, rate = voice.speak(spoken, speed=speed, seconds=seconds)
        if checker is None:
            return audio, rate
        error = checker.score(SOUND_TAG.sub('', spoken), audio, rate)
        if best is None or error < best[0]:
            best = (error, audio, rate)
        if error <= GOOD_ENOUGH:
            break
    if best[0] > GOOD_ENOUGH:
        print(f'  (best take still differs: {text[:50]})', flush=True)
    return best[1], best[2]


def speak_together(voice: 'Voice', checker: TakeChecker | None, group: list[tuple], speed: float) -> int:
    """Speak several phrases of one speaker in a single request and save them as takes. Whatever
    cannot be told apart, or fails the check, is left for the phrase-by-phrase loop."""
    voice.use(group[0][0])
    clips = voice.speak_many([spoken for _, spoken, _ in group], speed=speed)
    if clips is None:
        print(f'  (could not split {len(group)} phrases, speaking them one by one)', flush=True)
        return 0
    saved = 0
    for (_, spoken, take), (audio, rate) in zip(group, clips, strict=True):
        if checker is None or checker.score(SOUND_TAG.sub('', spoken), audio, rate) <= GOOD_ENOUGH:
            sf.write(str(take), audio, rate, subtype='FLOAT')
            saved += 1
    return saved


class TakeCache:
    """Finished takes on disk, so unchanged phrases are not spoken again."""

    VERSION = 1  # bump when the audio a key produces changes

    def __init__(self, folder: Path, engine: str, language: str):
        self.folder, self.engine, self.language = folder, engine, language
        self.references: dict[Path | None, str] = {}
        self.used: set[Path] = set()

    def _reference(self, reference: Path | None) -> str:
        if reference not in self.references:
            digest = hashlib.sha256(b'builtin' if reference is None else b'')
            if reference is not None:
                for path in sorted(reference.iterdir()):
                    if path.is_file() and path.name.startswith('reference.'):
                        digest.update(path.name.encode() + b'\0' + path.read_bytes())
            self.references[reference] = digest.hexdigest()
        return self.references[reference]

    def path(self, reference: Path | None, spoken: str, speed: float, seconds: float | None, retakes: int) -> Path:
        key = json.dumps([self.VERSION, self.engine, self.language, self._reference(reference), spoken,
                          round(speed, 4), seconds, retakes], ensure_ascii=False)
        path = self.folder / f'{hashlib.sha256(key.encode()).hexdigest()[:24]}.wav'
        self.used.add(path)
        return path

    def prune(self) -> int:
        stale = [path for path in self.folder.glob('*.wav') if path not in self.used]
        for path in stale:
            path.unlink()
        return len(stale)


def narrate(project: Project, only: set[int] | None = None, voice_override: str | None = None,
            speed: float | None = None, fresh: bool = False) -> None:
    scenes = read_scenes(project.pitch)
    wanted = only or set(scenes)
    missing = sorted(wanted - set(scenes))
    if missing:
        raise SystemExit(f'no such scene in {project.pitch.name}: {", ".join(map(str, missing))}')
    engine = project.engine
    # Check the text and every speaker's clips before loading the model.
    references = {}
    for number in wanted:
        for phrase in split_phrases(project, number, scenes[number]):
            for_voice(project, phrase.text)
            if (phrase.speaker, phrase.emotion) not in references:
                voice_dir = (resolve_voice(voice_override) if voice_override and phrase.speaker == NARRATOR
                             else project.speaker_voice(phrase.speaker))
                references[phrase.speaker, phrase.emotion] = reference_dir(voice_dir, phrase.emotion, engine)

    out = project.narration
    out.mkdir(parents=True, exist_ok=True)
    captions = {number: caption_text(text) for number, text in scenes.items()}
    (out / 'captions.json').write_text(json.dumps(captions, ensure_ascii=False, indent=2), encoding='utf-8')
    speed = speed or project.get('speed', 0.9)
    fixed = project.get('fixed_seconds', {})
    retakes = project.get('retakes', 0)
    cache = TakeCache(out / 'takes', engine, project.language)
    cache.folder.mkdir(exist_ok=True)
    voice, checker = None, None  # loaded on the first phrase that is not cached

    timings_path = out / 'timings.json'
    timings = json.loads(timings_path.read_text(encoding='utf-8')) if timings_path.exists() else {}
    for number in sorted(wanted):
        pieces, phrases, clock, rate, spoken_now = [], [], 0.0, 24000, 0
        script = []
        for phrase in split_phrases(project, number, scenes[number]):
            reference = references[phrase.speaker, phrase.emotion]
            spoken, seconds = for_voice(project, phrase.text), fixed.get(phrase.text)
            script.append((phrase, reference, spoken, seconds, cache.path(reference, spoken, speed, seconds, retakes)))
        todo = {take: (reference, spoken, take, seconds) for _, reference, spoken, seconds, take in script
                if fresh or not take.exists()}
        if todo and voice is None:
            from studio.tts import Voice  # imported here so cached runs need no PyTorch
            voice = Voice(next(iter(todo.values()))[0], language=project.language, engine=engine)
            checker = TakeChecker(project.language) if retakes else None
        if todo and voice.speaks_many:
            for reference in dict.fromkeys(item[0] for item in todo.values()):
                group = [item[:3] for item in todo.values() if item[0] == reference and item[3] is None]
                if len(group) > 1:
                    if fresh:
                        for _, _, take in group:
                            take.unlink(missing_ok=True)
                    spoken_now += speak_together(voice, checker, group, speed)
                    for _, _, take in group:
                        if take.exists():
                            del todo[take]
        for phrase, reference, spoken, seconds, take in script:
            if take not in todo:
                audio, rate = sf.read(str(take), dtype='float32')
            else:
                voice.use(reference)
                audio, rate = best_take(voice, checker, retakes, phrase.text, spoken, speed, seconds)
                sf.write(str(take), audio, rate, subtype='FLOAT')
                del todo[take]  # a phrase said twice in the scene is spoken once
                spoken_now += 1
            phrases.append({'text': caption_text(phrase.text), 'start': round(clock, 3),
                            'end': round(clock + len(audio) / rate, 3)})
            pieces += [audio, np.zeros(int(rate * phrase.gap), dtype=np.float32)]
            clock += len(audio) / rate + phrase.gap
        audio = np.concatenate(pieces[:-1])
        path = out / f'scene-{number:02d}.wav'
        sf.write(str(path), audio, rate)
        timings[str(number)] = phrases
        timings_path.write_text(json.dumps(timings, ensure_ascii=False, indent=2), encoding='utf-8')
        note = f'{spoken_now} new' if spoken_now < len(phrases) else 'all new'
        print(f'scene {number:2d}: {len(audio) / rate:5.1f}s in {len(phrases)} phrases ({note}) -> {path.name}', flush=True)
    if only is None:
        cache.prune()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('project')
    parser.add_argument('--only', default='', help='comma-separated scene numbers')
    parser.add_argument('--voice', help='override the project voice folder')
    parser.add_argument('--speed', type=float, help='override the project speed')
    parser.add_argument('--fresh', action='store_true', help='speak every phrase again, ignoring cached takes')
    args = parser.parse_args()
    narrate(Project.load(args.project), {int(n) for n in args.only.split(',') if n} or None,
            args.voice, args.speed, args.fresh)


if __name__ == '__main__':
    main()
