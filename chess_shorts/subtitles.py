"""Burned-in subtitles drawn with Pillow (no libass needed, so any FFmpeg build works):
groups of up to three words in bold Montserrat caps with a dark outline; the word
being spoken lights up yellow. Rendered as a transparent video strip."""
from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from .fonts import montserrat

WIDTH, HEIGHT = 1080, 120
FONT_SIZE = 64
STROKE = 8
WHITE = (255, 255, 255, 255)
ACTIVE = (255, 214, 0, 255)
OUTLINE = (0, 0, 0, 255)


def groups(words: list[dict], chunk: int = 3) -> list[dict]:
    """[{words: [...], start, end}] — a group stays up until the next one starts (or briefly after it ends)."""
    out = []
    for i in range(0, len(words), chunk):
        g = words[i:i + chunk]
        nxt = words[i + chunk]["s"] if i + chunk < len(words) else g[-1]["e"] + 0.3
        out.append({"words": g, "start": g[0]["s"], "end": min(nxt, g[-1]["e"] + 0.4)})
    return out


class SubtitleTrack:
    def __init__(self, words: list[dict], chunk: int = 3):
        self.groups = groups(words, chunk)

    def frame(self, group: dict | None, active: int) -> Image.Image:
        img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        if not group:
            return img
        d = ImageDraw.Draw(img)
        texts = [w["w"].upper() for w in group["words"]]
        size = FONT_SIZE
        font = montserrat(size)
        while d.textlength(" ".join(texts), font=font) > WIDTH - 80 and size > 36:   # shrink long groups to fit
            size -= 4
            font = montserrat(size)
        space = d.textlength(" ", font=font)
        x = (WIDTH - d.textlength(" ".join(texts), font=font)) / 2
        for i, t in enumerate(texts):
            d.text((x, HEIGHT / 2), t, font=font, fill=ACTIVE if i == active else WHITE, anchor="lm",
                   stroke_width=STROKE, stroke_fill=OUTLINE)
            x += d.textlength(t, font=font) + space
        return img

    def render(self, duration: float, out_mov: Path, fps: int = 30) -> Path:
        proc = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
             "-s", f"{WIDTH}x{HEIGHT}", "-r", str(fps), "-i", "-", "-c:v", "qtrle", str(out_mov)],
            stdin=subprocess.PIPE,
        )
        cache: dict[tuple, bytes] = {}
        for i in range(int(duration * fps) + 1):
            t = i / fps
            gi = next((k for k, g in enumerate(self.groups) if g["start"] <= t < g["end"]), None)
            active = -1
            if gi is not None:
                ws = self.groups[gi]["words"]
                active = max((k for k, w in enumerate(ws) if w["s"] <= t), default=0)
            key = (gi, active)
            if key not in cache:
                cache[key] = self.frame(self.groups[gi] if gi is not None else None, active).tobytes()
            proc.stdin.write(cache[key])
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed while encoding the subtitles")
        return out_mov
