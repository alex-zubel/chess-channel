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
    w, h = AVATAR_SIZE
    img = Image.new("RGB", (w, h), (244, 239, 230))
    d = ImageDraw.Draw(img)
    # simple flat illustration: shelf, plant, presenter silhouette
    d.rectangle([60, 250, 380, 262], fill=(214, 196, 168))
    for i, x in enumerate(range(90, 360, 45)):
        d.rectangle([x, 205 - (i % 3) * 12, x + 22, 250], fill=(120, 90, 60))
    d.ellipse([820, 420, 980, 600], fill=(126, 170, 120))
    cx = w // 2
    d.rounded_rectangle([cx - 230, 470, cx + 230, h + 40], radius=120, fill=(40, 110, 200))
    d.ellipse([cx - 120, 170, cx + 120, 430], fill=(236, 200, 170))
    d.pieslice([cx - 125, 150, cx + 125, 330], 180, 360, fill=(70, 50, 40))
    d.ellipse([cx - 60, 270, cx - 36, 294], fill=(40, 40, 40))
    d.ellipse([cx + 36, 270, cx + 60, 294], fill=(40, 40, 40))
    d.arc([cx - 50, 320, cx + 50, 380], 20, 160, fill=(140, 60, 60), width=6)
    d.text((24, h - 40), "placeholder avatar: set providers.avatar = heygen", fill=(110, 100, 90))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)


class StaticAvatar:
    def __init__(self, cfg: dict):
        self.image = ROOT / cfg.get("image", "assets/host.png")

    def make_clip(self, audio_wav: str, out_mp4: Path) -> Path:
        if not self.image.exists():
            _placeholder_host(self.image)
        w, h = AVATAR_SIZE
        dur = wav_duration(audio_wav)
        filt = (
            f"[0:v]scale={w * 2}:{h * 2},zoompan=z='1+0.04*sin(on/60)':d=1:s={w}x{h}:fps=30[bg];"
            f"[1:a]showwaves=s=360x60:mode=cline:colors=0x2a6ec8:rate=30[wv];"
            f"[bg][wv]overlay=(W-w)/2:H-80[v]"
        )
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(self.image), "-i", audio_wav,
                        "-filter_complex", filt, "-map", "[v]", "-t", f"{dur:.3f}", "-c:v", "libx264",
                        "-preset", "veryfast", "-pix_fmt", "yuv420p", str(out_mp4)], check=True)
        return out_mp4
