"""Offline placeholder avatar: a still host image with a gentle zoom and a voice
waveform, so layouts and timing can be tested without spending HeyGen credits.
Swap in LivePortrait/SadTalker here for a free lip-synced option on a GPU."""
from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from ..config import ROOT
from ..voice.base import wav_duration
from . import AVATAR_SIZE


def _placeholder_host(path: Path) -> None:
    """A flat cartoon host in a dim study, 3:4 like a HeyGen photo avatar."""
    w, h = AVATAR_SIZE
    img = Image.new("RGB", (w, h), (52, 56, 60))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 140], fill=(60, 64, 68))
    d.rectangle([30, 360, 300, 372], fill=(120, 92, 64))            # shelf
    for i, x in enumerate(range(50, 290, 38)):                      # pieces on the shelf
        d.rectangle([x, 318 - (i % 3) * 12, x + 20, 360], fill=(200, 180, 150) if i % 2 else (40, 34, 30))
    d.rectangle([560, 120, 760, 320], fill=(200, 180, 150))         # chessboard poster
    for r in range(8):
        for c in range(8):
            if (r + c) % 2:
                d.rectangle([560 + c * 25, 120 + r * 25, 585 + c * 25, 145 + r * 25], fill=(120, 92, 64))
    cx = w // 2
    d.rounded_rectangle([cx - 260, 700, cx + 260, h + 60], radius=140, fill=(34, 60, 48))   # hoodie
    d.ellipse([cx - 130, 300, cx + 130, 600], fill=(232, 196, 166))                         # face
    d.pieslice([cx - 136, 270, cx + 136, 470], 180, 360, fill=(70, 50, 40))                 # hair
    d.ellipse([cx - 64, 420, cx - 38, 446], fill=(40, 40, 40))
    d.ellipse([cx + 38, 420, cx + 64, 446], fill=(40, 40, 40))
    d.arc([cx - 54, 480, cx + 54, 540], 20, 160, fill=(140, 60, 60), width=6)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)


class StaticAvatar:
    def __init__(self, cfg: dict):
        self.image = ROOT / cfg.get("image", "assets/host_portrait.png")

    def make_clip(self, audio_wav: str, out_mp4: Path) -> Path:
        if not self.image.exists():
            _placeholder_host(self.image)
        w, h = AVATAR_SIZE
        dur = wav_duration(audio_wav)
        filt = (
            f"[0:v]scale={w * 2}:{h * 2},zoompan=z='1+0.04*sin(on/60)':d=1:s={w}x{h}:fps=30[bg];"
            f"[1:a]showwaves=s=300x60:mode=cline:colors=0x2a6ec8:rate=30[wv];"
            f"[bg][wv]overlay=(W-w)/2:H-120[v]"
        )
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(self.image), "-i", audio_wav,
                        "-filter_complex", filt, "-map", "[v]", "-t", f"{dur:.3f}", "-c:v", "libx264",
                        "-preset", "veryfast", "-pix_fmt", "yuv420p", str(out_mp4)], check=True)
        return out_mp4
