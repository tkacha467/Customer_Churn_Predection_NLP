"""Generates a crisp cached PNG of the official VAJRA Techworks brand mark for emails and PDFs."""

from __future__ import annotations

from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageDraw

# Official palette derived from NastaGhar/frontend/public/favicon.svg & Admin tokens
DEEP_EMERALD = (23, 77, 58, 255)      # #174D3A
MUTED_GOLD = (198, 166, 107, 255)     # #C6A66B
VAJRA_PURPLE = (134, 59, 255, 255)    # #863BFF
VAJRA_CYAN = (71, 191, 255, 255)      # #47BFFF


@lru_cache(maxsize=4)
def get_vajra_logo_png(size: int = 96) -> bytes:
    """Render the VAJRA lightning emblem on a deep emerald rounded square with a subtle gold ring."""
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(s * 0.04)
    radius = int(s * 0.22)
    draw.rounded_rectangle(
        [pad, pad, s - pad, s - pad],
        radius=radius,
        fill=DEEP_EMERALD,
        outline=MUTED_GOLD,
        width=max(2, int(s * 0.035)),
    )

    # Lightning bolt polygon adapted proportionally from NastaGhar/frontend/public/favicon.svg (48x46)
    def pt(x: float, y: float) -> tuple[float, float]:
        margin = s * 0.22
        inner = s - 2 * margin
        return (margin + (x / 48.0) * inner, margin + (y / 46.0) * inner)

    bolt = [
        pt(12, 2),
        pt(38, 2),
        pt(27, 19),
        pt(41, 19),
        pt(21, 44),
        pt(23, 27),
        pt(9, 27),
    ]
    draw.polygon(bolt, fill=VAJRA_PURPLE)

    highlight = [
        pt(27, 19),
        pt(41, 19),
        pt(29, 34),
        pt(32, 22),
    ]
    draw.polygon(highlight, fill=VAJRA_CYAN)

    img = img.resize((size, size), Image.Resampling.LANCZOS)
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
