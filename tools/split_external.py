"""Use narration recorded elsewhere (e.g. ElevenLabs) instead of studio.narrate.

    .venv/bin/python tools/split_external.py projects/<name> path/to/full.mp3

The audio must speak the pitch's scenes in order. Whisper (the same English model narrate uses for
retakes) gives word timestamps; they are aligned to the script's words, then the audio is cut into
narration/scene-NN.wav with narration/timings.json and captions.json, exactly what studio.build reads.
"""
import json
import re
import subprocess
import sys
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio.config import Project  # noqa: E402
from studio.narrate import ASR_MODELS, caption_text, read_scenes, split_phrases  # noqa: E402

RATE = 24000


def norm(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", word.lower())


def main() -> None:
    folder, source = Path(sys.argv[1]), Path(sys.argv[2])
    project = Project.load(folder)
    scenes = read_scenes(folder / 'pitch.md')
    out = folder / 'narration'
    out.mkdir(exist_ok=True)

    # Script words, each tagged with (scene, phrase index).
    script, phrases = [], {}
    for number, text in scenes.items():
        phrases[number] = [p.text for p in split_phrases(project, number, text)]
        for index, phrase in enumerate(phrases[number]):
            for word in caption_text(phrase).split():
                if norm(word):
                    script.append((norm(word), number, index))

    wav = out / '_full.wav'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(source), '-ac', '1', '-ar', str(RATE), str(wav)], check=True)

    import librosa
    import numpy as np
    import soundfile as sf
    from transformers import pipeline

    audio, _ = librosa.load(wav, sr=RATE, mono=True)
    asr = pipeline('automatic-speech-recognition', model=ASR_MODELS['en'], device='cpu')
    result = asr({'raw': librosa.resample(audio, orig_sr=RATE, target_sr=16000), 'sampling_rate': 16000},
                 return_timestamps='word', chunk_length_s=30, generate_kwargs={'language': 'en'})
    heard = [(norm(c['text']), c['timestamp'][0], c['timestamp'][1]) for c in result['chunks'] if norm(c['text'])]

    # Align heard words to script words; unmatched script words borrow neighbours' times.
    times: list[tuple[float, float] | None] = [None] * len(script)
    matcher = SequenceMatcher(a=[w for w, _, _ in script], b=[w for w, _, _ in heard], autojunk=False)
    for block in matcher.get_matching_blocks():
        for k in range(block.size):
            _, start, end = heard[block.b + k]
            times[block.a + k] = (start, end if end is not None else start + 0.3)
    matched = sum(t is not None for t in times)
    print(f'aligned {matched}/{len(script)} script words to {len(heard)} heard words')
    for i in range(len(times)):  # fill gaps from the nearest known neighbours
        if times[i] is None:
            prev = next((times[j] for j in range(i - 1, -1, -1) if times[j]), (0.0, 0.0))
            nxt = next((times[j] for j in range(i + 1, len(times)) if times[j]), (prev[1], prev[1]))
            times[i] = (prev[1], nxt[0])

    # Phrase spans and scene cut points (middle of the silence between scenes).
    span: dict[tuple[int, int], list[float]] = {}
    for (_, number, index), (start, end) in zip(script, times, strict=True):
        s = span.setdefault((number, index), [start, end])
        s[0], s[1] = min(s[0], start), max(s[1], end)
    numbers = sorted(scenes)
    bounds = {}
    total = len(audio) / RATE
    for number in numbers:
        first = span[(number, 0)][0]
        last = span[(number, len(phrases[number]) - 1)][1]
        bounds[number] = [first, last]
    cuts = {}
    for k, number in enumerate(numbers):
        start = 0.0 if k == 0 else (bounds[numbers[k - 1]][1] + bounds[number][0]) / 2
        end = total if k == len(numbers) - 1 else (bounds[number][1] + bounds[numbers[k + 1]][0]) / 2
        cuts[number] = (start, end)

    timings, captions = {}, {}
    for number in numbers:
        start, end = cuts[number]
        clip = audio[int(start * RATE):int(end * RATE)]
        sf.write(out / f'scene-{number:02d}.wav', clip, RATE)
        timings[str(number)] = [
            {'text': phrases[number][i], 'start': round(max(0.0, span[(number, i)][0] - start), 3),
             'end': round(span[(number, i)][1] - start, 3)}
            for i in range(len(phrases[number]))
        ]
        captions[number] = caption_text(scenes[number])
        print(f'scene {number:02d}: {end - start:5.2f}s, {len(phrases[number])} phrases')
    (out / 'timings.json').write_text(json.dumps(timings, indent=2), encoding='utf-8')
    (out / 'captions.json').write_text(json.dumps(captions, indent=2), encoding='utf-8')
    wav.unlink()
    _ = np


if __name__ == '__main__':
    main()
