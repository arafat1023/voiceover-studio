# Changelog

## Unreleased

- **Optional Google voice:** `"engine": "studio.google_tts:GoogleEngine"` speaks through Gemini text-to-speech with your own API key. A scene is one request, cut into phrases at the pauses. The local engines stay the default.
- **Engines can speak several phrases at once:** the optional `speak_many()`, for engines that pay per request.
- **Promo videos in 16:9:** `"size": [1920, 1080]` in `timeline.json`, plus `--timeline` and `--audio` to keep several cuts in one project.
- **One command:** `studio.make projects/<name>` narrates, draws cards, checks every cue and builds the video (`--styled` for the Remotion render). Each step is skipped when its inputs haven't changed.
- **Only changed phrases are re-narrated:** takes are cached in `narration/takes/`, keyed by the spoken text, voice clip, engine and settings. A run where nothing changed loads no model. `--fresh` asks for new takes.
- **Pluggable voice engines:** project.json `"engine"` picks the TTS engine, and `"package.module:Class"` loads one from outside the repo. PyTorch is imported only by the built-in engines.
- **`tools/split_external.py`:** use narration recorded elsewhere (e.g. ElevenLabs) by cutting it into scenes with Whisper timestamps.
- **Characters and emotions:** `{rina: afraid}` tags in the narration switch speaker and mood, with voices listed in `"cast"` and one reference clip per emotion (`voices/rina/afraid/`). The model loads once and switches clips per phrase. English also passes `[laugh]`-style sound tags to Chatterbox Turbo. Tags are left out of captions.

## v0.1.0 (2026-10-15)

First public release.

- **Narrated demo videos from a script and screenshots:**
  - cloned-voice narration, spoken phrase by phrase
  - highlight boxes timed to the words
  - burned-in captions
  - title and closing cards, process-map frames and picture-in-picture insets
- **Bangla:** IndicF5, zero-shot cloning from a 8-12 s clip and its transcript. Bundled stock voice `speaker-00737` (SLR37, CC BY-SA 4.0).
- **English:** Chatterbox Turbo, zero-shot cloning from a 5+ s clip, or its built-in voice.
- **Install only what you need:** `LANGUAGES=bn`, `en` or both, and add a language later.
- **Automatic retakes:** Whisper checks each phrase and regenerates wrong ones (`"retakes"`).
- **Voice tools:** `make_voice` cuts a reference clip from a recording, with a draft transcript.
- **Platforms:** macOS (Apple Silicon) and Linux. On Linux: CPU (`TORCH_CPU=1`), NVIDIA GPU with CUDA 13 (driver 580+) or CUDA 12.6 (`TORCH_CUDA=cu126`). `studio.device` reports what's in use.
- **Python 3.12,** with every package at its newest compatible release.
- **Claude Code skill:**
  - loaded automatically in the repo
  - guided, one-shot or custom checkpoints
- **Demos:** English and Bangla demo videos, built with the tool itself (`examples/`).
- **Tests and CI:** unit tests and lint on every push.

Tested on macOS (Apple Silicon) and on CPU-only Linux (Debian, Python 3.12). GPU on Linux uses the standard PyTorch CUDA builds but hasn't been tested on NVIDIA hardware yet.
