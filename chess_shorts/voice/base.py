from __future__ import annotations

import json
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

GAP_S = 0.18  # pause between beats


@dataclass
class Narration:
    audio: str                 # path to WAV (48 kHz mono)
    duration: float
    beat_starts: list[float]
    beat_ends: list[float]
    words: list[dict]          # [{"w": "word", "s": start, "e": end}]

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Narration":
        return cls(**json.loads(path.read_text(encoding="utf-8")))


def wav_duration(path: str | Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                          "default=nw=1:nk=1", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def to_wav(src: str | Path, dst: str | Path) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ar", "48000", "-ac", "1", str(dst)],
                   check=True)


def spread_words(text: str, start: float, end: float) -> list[dict]:
    """Approximate word timings inside a span, weighted by word length."""
    words = text.split()
    if not words:
        return []
    weights = [len(w) + 2 for w in words]
    total = sum(weights)
    out, t = [], start
    for w, wt in zip(words, weights):
        d = (end - start) * wt / total
        out.append({"w": w, "s": round(t, 3), "e": round(t + d, 3)})
        t += d
    return out


class PerBeatVoice:
    """Synthesises each beat separately and joins them. Gives exact beat timings."""

    def synth_one(self, text: str, out_wav: Path, language: str) -> None:  # pragma: no cover
        raise NotImplementedError

    def narrate(self, beats: list[str], out_dir: Path, language: str = "en") -> Narration:
        out_dir.mkdir(parents=True, exist_ok=True)
        parts, starts, ends, words = [], [], [], []
        silence = out_dir / "gap.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        f"anullsrc=r=48000:cl=mono", "-t", str(GAP_S), str(silence)], check=True)
        t = 0.0
        for i, text in enumerate(beats):
            raw = out_dir / f"beat_{i:02d}_raw.wav"
            wav = out_dir / f"beat_{i:02d}.wav"
            self.synth_one(text, raw, language)
            to_wav(raw, wav)
            d = wav_duration(wav)
            starts.append(round(t, 3))
            ends.append(round(t + d, 3))
            words += spread_words(text, t, t + d)
            parts += [wav, silence]
            t += d + GAP_S
        concat = out_dir / "concat.txt"
        concat.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
        audio = out_dir / "narration.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat),
                        "-c", "copy", str(audio)], check=True)
        return Narration(str(audio), wav_duration(audio), starts, ends, words)
