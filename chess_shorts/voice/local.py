"""Free local voices. Piper sounds decent; espeak-ng is robotic and only for tests."""
from __future__ import annotations

import subprocess
from pathlib import Path

from .base import PerBeatVoice

ESPEAK_VOICES = {"en": "en-us", "ru": "ru", "es": "es", "de": "de", "fr": "fr", "pt": "pt", "pl": "pl"}


class EspeakVoice(PerBeatVoice):
    def __init__(self, cfg: dict):
        self.cfg = cfg

    def synth_one(self, text: str, out_wav: Path, language: str) -> None:
        subprocess.run(["espeak-ng", "-v", ESPEAK_VOICES.get(language, language), "-s", "170", "-w",
                        str(out_wav), text], check=True)


class PiperVoice(PerBeatVoice):
    """Needs `pip install piper-tts` and a voice model (.onnx) from the Piper voices repo."""

    def __init__(self, cfg: dict):
        self.model = cfg.get("model_path")
        if not self.model:
            raise RuntimeError("Set piper.model_path in config.yaml")

    def synth_one(self, text: str, out_wav: Path, language: str) -> None:
        subprocess.run(["piper", "--model", self.model, "--output_file", str(out_wav)],
                       input=text.encode("utf-8"), check=True)
