"""HeyGen (API v3): upload our narration audio, render the presenter lip-synced to it,
download the result.

We send our own audio (not HeyGen text-to-speech) so the voice is identical whichever
avatar provider is used. Docs: https://developers.heygen.com (Assets, Create Video,
Get Video). HeyGen changes its API from time to time; if a call fails, check there.
"""
from __future__ import annotations

import subprocess
import time
from pathlib import Path

import requests

from ..config import env
from . import AVATAR_SIZE

API = "https://api.heygen.com"


class HeyGenAvatar:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.look = cfg.get("avatar_id") or cfg.get("talking_photo_id")
        if not self.look:
            raise RuntimeError("Set heygen.avatar_id (the avatar look ID) in config.yaml")

    def _headers(self) -> dict:
        return {"x-api-key": env("HEYGEN_API_KEY")}

    def _check(self, r: requests.Response, what: str) -> dict:
        if not r.ok:
            raise RuntimeError(f"HeyGen {what} failed: HTTP {r.status_code} {r.text[:400]}")
        return r.json()["data"]

    def make_clip(self, audio_wav: str, out_mp4: Path) -> Path:
        mp3 = out_mp4.with_suffix(".upload.mp3")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", audio_wav, "-b:a", "128k", str(mp3)], check=True)

        with open(mp3, "rb") as fh:
            asset = self._check(requests.post(f"{API}/v3/assets", headers=self._headers(),
                                              files={"file": (mp3.name, fh, "audio/mpeg")}, timeout=120),
                                "audio upload")

        body = {
            "type": "avatar",
            "avatar_id": self.look,
            "audio_asset_id": asset["asset_id"],
            "background": {"type": "color", "value": self.cfg.get("background_color", "#f4efe6")},
            "aspect_ratio": "16:9",
            "resolution": self.cfg.get("resolution", "1080p"),
            "title": out_mp4.parent.parent.name,  # the job id
        }
        if self.cfg.get("engine"):
            body["engine"] = {"type": self.cfg["engine"]}
        video = self._check(requests.post(f"{API}/v3/videos", headers=self._headers(), json=body, timeout=60),
                            "video request")
        video_id = video["video_id"]

        deadline = time.time() + self.cfg.get("timeout_seconds", 900)
        while time.time() < deadline:
            time.sleep(self.cfg.get("poll_seconds", 10))
            data = self._check(requests.get(f"{API}/v3/videos/{video_id}", headers=self._headers(), timeout=30),
                               "status check")
            if data["status"] == "completed":
                raw = out_mp4.with_suffix(".heygen.mp4")
                raw.write_bytes(requests.get(data["video_url"], timeout=300).content)
                return _fit(raw, out_mp4)
            if data["status"] == "failed":
                raise RuntimeError(f"HeyGen render failed: {data.get('failure_code')} {data.get('failure_message')}")
        raise TimeoutError(f"HeyGen video {video_id} not ready after {self.cfg.get('timeout_seconds', 900)}s")


def _fit(src: Path, dst: Path) -> Path:
    w, h = AVATAR_SIZE
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf",
                    f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}", "-an",
                    "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(dst)], check=True)
    return dst
