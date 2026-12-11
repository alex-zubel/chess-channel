"""HeyGen: upload our narration audio, render a lip-synced avatar on it, download.

We send our own audio (not HeyGen TTS) so the voice is identical whichever avatar
provider is used. Endpoints follow HeyGen's v2 API; check https://docs.heygen.com
if a call starts failing, since the API changes.
"""
from __future__ import annotations

import subprocess
import time
from pathlib import Path

import requests

from ..config import env
from . import AVATAR_SIZE

UPLOAD = "https://upload.heygen.com/v1/asset"
GENERATE = "https://api.heygen.com/v2/video/generate"
STATUS = "https://api.heygen.com/v1/video_status.get"


class HeyGenAvatar:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        if not (cfg.get("avatar_id") or cfg.get("talking_photo_id")):
            raise RuntimeError("Set heygen.avatar_id or heygen.talking_photo_id in config.yaml")

    def _headers(self, content_type="application/json"):
        return {"X-Api-Key": env("HEYGEN_API_KEY"), "Content-Type": content_type}

    def make_clip(self, audio_wav: str, out_mp4: Path) -> Path:
        mp3 = out_mp4.with_suffix(".upload.mp3")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", audio_wav, "-b:a", "128k", str(mp3)], check=True)
        r = requests.post(UPLOAD, headers=self._headers("audio/mpeg"), data=mp3.read_bytes(), timeout=120)
        r.raise_for_status()
        asset_id = r.json()["data"]["id"]

        # Photo avatars (looks) are accepted as talking photos by some accounts and as
        # avatars by others, so try the configured form first and fall back to the other.
        look = self.cfg.get("talking_photo_id") or self.cfg.get("avatar_id")
        forms = [{"type": "talking_photo", "talking_photo_id": look},
                 {"type": "avatar", "avatar_id": look, "avatar_style": "normal"}]
        if not self.cfg.get("talking_photo_id"):
            forms.reverse()
        errors = []
        video_id = None
        for character in forms:
            body = {
                "video_inputs": [{
                    "character": character,
                    "voice": {"type": "audio", "audio_asset_id": asset_id},
                    "background": {"type": "color", "value": self.cfg.get("background_color", "#f4efe6")},
                }],
                "dimension": {"width": 1280, "height": 720},
            }
            r = requests.post(GENERATE, headers=self._headers(), json=body, timeout=60)
            if r.ok:
                video_id = r.json()["data"]["video_id"]
                break
            errors.append(f"{character['type']}: HTTP {r.status_code} {r.text[:300]}")
            if r.status_code not in (400, 404, 422):
                break
        if not video_id:
            raise RuntimeError("HeyGen rejected the render: " + " | ".join(errors))

        deadline = time.time() + self.cfg.get("timeout_seconds", 900)
        while time.time() < deadline:
            time.sleep(self.cfg.get("poll_seconds", 10))
            s = requests.get(STATUS, headers=self._headers(), params={"video_id": video_id}, timeout=30)
            s.raise_for_status()
            data = s.json()["data"]
            if data["status"] == "completed":
                raw = out_mp4.with_suffix(".heygen.mp4")
                raw.write_bytes(requests.get(data["video_url"], timeout=300).content)
                return _fit(raw, out_mp4)
            if data["status"] == "failed":
                raise RuntimeError(f"HeyGen render failed: {data.get('error')}")
        raise TimeoutError(f"HeyGen video {video_id} not ready in time")


def _fit(src: Path, dst: Path) -> Path:
    w, h = AVATAR_SIZE
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf",
                    f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}", "-an",
                    "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(dst)], check=True)
    return dst
