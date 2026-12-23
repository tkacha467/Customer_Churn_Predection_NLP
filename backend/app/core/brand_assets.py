"""Cached PNG renderer of the official VAJRA Techworks brand mark for emails and PDFs."""

from __future__ import annotations

from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image

_CANONICAL_LOGO_PATH = Path(__file__).resolve().parent / "assets" / "vajra-icon.png"


@lru_cache(maxsize=8)
def get_vajra_logo_png(size: int = 96) -> bytes:
    """Load the official emerald circular VAJRA brand mark and resize cleanly."""
    target = max(16, int(size))
    with Image.open(_CANONICAL_LOGO_PATH) as src:
        img = src.convert("RGBA")
        if img.size != (target, target):
            img = img.resize((target, target), Image.Resampling.LANCZOS)
        buf = BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return buf.getvalue()
