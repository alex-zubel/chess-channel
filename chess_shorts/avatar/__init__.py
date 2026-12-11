"""Avatar providers. Each turns the narration WAV into a lip-synced MP4 for the top panel."""
from __future__ import annotations

AVATAR_SIZE = (810, 1080)   # 3:4 portrait, the shape of a HeyGen photo avatar


def get_avatar(cfg: dict):
    name = cfg.get("providers", {}).get("avatar", "heygen")
    if name == "heygen":
        from .heygen import HeyGenAvatar
        return HeyGenAvatar(cfg.get("heygen", {}))
    if name == "static":
        from .static import StaticAvatar
        return StaticAvatar(cfg.get("static_avatar", {}))
    raise ValueError(f"Unknown avatar provider '{name}'")
