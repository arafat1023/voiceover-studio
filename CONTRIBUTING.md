# Contributing

Thanks for helping. Issues and pull requests are welcome, especially for more languages and voice engines, Bangla text handling, and Linux/GPU reports.

## Setup

Follow **Install** in the [README](README.md#install). For the tests alone you don't need the models:

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
```

## Before you open a pull request

```bash
.venv/bin/ruff check studio tests examples tools    # lint (settings in pyproject.toml)
.venv/bin/python -m pytest -q                       # unit tests, no models needed
```

CI runs both on every push and pull request.

The unit tests cover the text, timing, caption and setup logic, and run `narrate` and `make` end to end with a fake engine (`tests/fake_engine.py`). Anything that touches the voice engines, setup.sh or the video build also needs a real run, because CI doesn't download the models (~6 GB):

1. `./setup.sh` (or `LANGUAGES=bn` / `en`), then `.venv/bin/python -m studio.device`
2. Build both demo projects (see [examples/README.md](examples/README.md)) and watch the result.
3. Say in the pull request what you ran it on (macOS / Linux, CPU / GPU, languages).

## Guidelines

- Keep changes small and focused. Match the existing style (see `pyproject.toml`).
- New engines: first try it as a plug-in (`"engine": "package.module:Class"`, contract at the top of `studio/tts.py`); it needs no change here. To ship one with the studio: the class in `studio/tts.py`, its entry in `ENGINE_SPECS` (`studio/config.py`), a `requirements-<lang>.txt`, setup.sh support, and the licence in `docs/MODELS.md`. Built-in models must allow commercial use and run locally. A cloud service can only be a plug-in that a project opts into with the user's own key, like `studio/google_tts.py`.
- **Voices and consent:** never commit a real person's voice recording or transcript without their written consent. Corpus voices need their licence and credit (see `voices/speaker-00737/README.txt`).
- Don't commit client material, generated videos or narration (the `.gitignore` covers the usual paths).
