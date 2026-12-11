"""Burned-in subtitles drawn with Pillow (no libass needed, so they work with any FFmpeg
build, including Homebrew's): short word groups in bold white with a dark outline,
shown one group at a time, rendered as a transparent video strip."""
from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from .board import _font

WIDTH, HEIGHT = 1080, 120
FONT_SIZE = 62
STROKE = 7


def groups(words: list[dict], chunk: int = 3) -> list[dict]:
    """[{text, start, end}] — each group stays up until the next one starts (or briefly after it ends)."""
    out = []
    for i in range(0, len(words), chunk):
        g = words[i:i + chunk]
        nxt = words[i + chunk]["s"] if i + chunk < len(words) else g[-1]["e"] + 0.3
        out.append({"text": " ".join(w["w"] for w in g).upper(), "start": g[0]["s"],
                    "end": min(nxt, g[-1]["e"] + 0.4)})
    return out


class SubtitleTrack:
    def __init__(self, words: list[dict], chunk: int = 3):
        self.groups = groups(words, chunk)
        self.font = _font(FONT_SIZE)

    def frame(self, text: str | None) -> Image.Image:
        img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        if text:
            d = ImageDraw.Draw(img)
            size = FONT_SIZE
            font = self.font
            while d.textlength(text, font=font) > WIDTH - 80 and size > 36:   # shrink long groups to fit
                size -= 4
                font = _font(size)
            d.text((WIDTH / 2, HEIGHT / 2), text, font=font, fill=(255, 255, 255, 255), anchor="mm",
                   stroke_width=STROKE, stroke_fill=(16, 16, 16, 255))
        return img

    def render(self, duration: float, out_mov: Path, fps: int = 30) -> Path:
        proc = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
             "-s", f"{WIDTH}x{HEIGHT}", "-r", str(fps), "-i", "-", "-c:v", "qtrle", str(out_mov)],
            stdin=subprocess.PIPE,
        )
        cache: dict[str | None, bytes] = {}
        for i in range(int(duration * fps) + 1):
            t = i / fps
            text = next((g["text"] for g in self.groups if g["start"] <= t < g["end"]), None)
            if text not in cache:
                cache[text] = self.frame(text).tobytes()
            proc.stdin.write(cache[text])
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed while encoding the subtitles")
        return out_mov
