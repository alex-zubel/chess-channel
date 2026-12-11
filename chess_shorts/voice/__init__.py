"""Voice providers. Each returns a Narration: one WAV plus beat and word timings."""
from __future__ import annotations

from .base import Narration  # noqa: F401


def get_voice(cfg: dict):
    name = cfg.get("providers", {}).get("voice", "elevenlabs")
    if name == "elevenlabs":
        from .elevenlabs import ElevenLabsVoice
        return ElevenLabsVoice(cfg.get("elevenlabs", {}))
    if name == "piper":
        from .local import PiperVoice
        return PiperVoice(cfg.get("piper", {}))
    if name == "espeak":
        from .local import EspeakVoice
        return EspeakVoice({})
    raise ValueError(f"Unknown voice provider '{name}'")
