"""ElevenLabs text-to-speech with character timestamps (one call for the whole script,
so intonation flows across beats)."""
from __future__ import annotations

import base64
from pathlib import Path

import requests

from ..config import env
from .base import Narration, to_wav, wav_duration

API = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps"


class ElevenLabsVoice:
    def __init__(self, cfg: dict):
        self.voice_id = cfg.get("voice_id") or ""
        self.model_id = cfg.get("model_id", "eleven_multilingual_v2")
        if not self.voice_id:
            raise RuntimeError("Set elevenlabs.voice_id in config.yaml")

    def narrate(self, beats: list[str], out_dir: Path, language: str = "en") -> Narration:
        out_dir.mkdir(parents=True, exist_ok=True)
        # A blank line between beats gives a natural pause.
        sep = "\n\n"
        text = sep.join(beats)
        r = requests.post(
            API.format(voice_id=self.voice_id),
            headers={"xi-api-key": env("ELEVENLABS_API_KEY"), "Content-Type": "application/json"},
            json={"text": text, "model_id": self.model_id, "language_code": language},
            timeout=120,
        )
        r.raise_for_status()
        data = r.json()
        mp3 = out_dir / "narration.mp3"
        mp3.write_bytes(base64.b64decode(data["audio_base64"]))
        wav = out_dir / "narration.wav"
        to_wav(mp3, wav)

        al = data["alignment"]
        chars, cs, ce = al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]

        # Beat boundaries from character offsets.
        starts, ends, offset = [], [], 0
        for b in beats:
            starts.append(cs[min(offset, len(cs) - 1)])
            ends.append(ce[min(offset + len(b) - 1, len(ce) - 1)])
            offset += len(b) + len(sep)

        # Word timings from the character stream.
        words, cur, ws = [], "", None
        for ch, s, e in zip(chars, cs, ce):
            if ch.isspace():
                if cur:
                    words.append({"w": cur, "s": ws, "e": prev_e})
                cur, ws = "", None
            else:
                if not cur:
                    ws = s
                cur += ch
                prev_e = e
        if cur:
            words.append({"w": cur, "s": ws, "e": prev_e})
        return Narration(str(wav), wav_duration(wav), starts, ends, words)
