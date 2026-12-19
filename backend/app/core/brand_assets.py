"""Cached PNG renderer of the official VAJRA Techworks brand mark for emails and PDFs."""

from __future__ import annotations

from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageDraw

# Official palette derived from NastaGhar/frontend/public/favicon.svg & Admin design tokens
DEEP_EMERALD = (23, 77, 58, 255)      # #174D3A
VAJRA_PURPLE = (134, 59, 255, 255)    # #863BFF
VAJRA_CYAN = (71, 191, 255, 255)      # #47BFFF


@lru_cache(maxsize=4)
def get_vajra_logo_png(size: int = 96) -> bytes:
    """Render a crisp, minimal VAJRA emblem on a flat deep emerald rounded square."""
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    radius = int(s * 0.22)
    draw.rounded_rectangle([0, 0, s - 1, s - 1], radius=radius, fill=DEEP_EMERALD)

    def pt(x: float, y: float) -> tuple[float, float]:
        margin = s * 0.20
        inner = s - 2 * margin
        return (margin + (x / 48.0) * inner, margin + (y / 46.0) * inner)

    bolt = [
        pt(13, 2),
        pt(37, 2),
        pt(26, 19),
        pt(40, 19),
        pt(21, 44),
        pt(23, 26),
        pt(10, 26),
    ]
    draw.polygon(bolt, fill=VAJRA_PURPLE)

    highlight = [
        pt(26, 19),
        pt(40, 19),
        pt(29, 33),
        pt(31, 22),
    ]
    draw.polygon(highlight, fill=VAJRA_CYAN)

    img = img.resize((size, size), Image.Resampling.LANCZOS)
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
