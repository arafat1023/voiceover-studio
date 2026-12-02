"""A TTS engine for tests: a quiet tone whose length follows the text. No model, no PyTorch."""
import numpy as np


class FakeEngine:
    title = 'Fake'
    languages = ('en', 'bn')
    files = ('reference.wav',)
    builtin = True
    loads = 0  # models loaded, across all instances
    spoken: list[str] = []  # every text spoken, in order

    def __init__(self, device: str, language: str):
        FakeEngine.loads += 1

    def prepare(self, voice):
        pass

    def speak(self, text, speed, seconds, voice):
        FakeEngine.spoken.append(text)
        rate = 8000
        length = int(rate * (seconds or 0.05 * len(text)))
        return (0.1 * np.sin(np.arange(length) / 10)).astype(np.float32), rate


class EnglishOnly(FakeEngine):
    languages = ('en',)
    builtin = False
