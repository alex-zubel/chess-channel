"""Bundled fonts (all freely licensed, see assets/fonts/LICENSE-*), so every machine
renders the same: Montserrat for subtitles and titles, Inter for the move log,
DejaVu Sans for the board coordinates."""
from __future__ import annotations

from functools import lru_cache

from PIL import ImageFont

from .config import ROOT

FONTS = ROOT / "assets" / "fonts"


@lru_cache(maxsize=64)
def montserrat(size: int, weight: int = 900) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(FONTS / "Montserrat-Variable.ttf"), size)
    try:
        font.set_variation_by_axes([weight])
    except (OSError, AttributeError):   # FreeType without variable-font support: default weight
        pass
    return font


@lru_cache(maxsize=64)
def inter(size: int, weight: str = "SemiBold") -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / f"Inter-{weight}.otf"), size)
