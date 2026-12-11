"""Avatar providers. Each turns the narration WAV into a lip-synced MP4 for the top panel."""
from __future__ import annotations

AVATAR_SIZE = (1080, 720)


def get_avatar(cfg: dict):
    name = cfg.get("providers", {}).get("avatar", "heygen")
    if name == "heygen":
        from .heygen import HeyGenAvatar
        return HeyGenAvatar(cfg.get("heygen", {}))
    if name == "static":
        from .static import StaticAvatar
        return StaticAvatar(cfg.get("static_avatar", {}))
    raise ValueError(f"Unknown avatar provider '{name}'")
