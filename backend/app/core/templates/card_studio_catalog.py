"""
VAJRA AI — Product B Digital Card Studio Catalog & Configuration Helpers.
Defines the 4 distinct Digital Card design templates, 6 curated color palettes,
typography/header/layout/button options, and 12 configurable card sections.
"""
from copy import deepcopy
from typing import Any, Dict, List

from backend.app.core.templates.studio_catalog import (
    SUPPORTED_FONT_OPTIONS,
    SUPPORTED_FONT_KEYS,
)

CARD_STUDIO_TEMPLATES: List[Dict[str, Any]] = [
    {
        "id": "premium_minimal",
        "name": "VAJRA Midnight (Default)",
        "subtitle": "Signature Product B midnight navy hero with crisp white action tiles and electric blue accent",
        "theme": {
            "primary_color": "#0B1F43",
            "secondary_color": "#153359",
            "background_color": "#0C1524",
            "card_surface_color": "#FFFFFF",
            "text_color": "#0F172A",
            "button_color": "#078BFF",
            "border_color": "#E2E8F0",
            "heading_font_key": "inter",
            "body_font_key": "inter",
            "heading_size": "md",
            "body_size": "md",
        },
        "layout": {
            "header_style": "centered_logo",
            "layout_structure": "modern_profile",
            "button_style": "solid",
            "button_shape": "medium_rounded",
        },
    },
    {
        "id": "modern_gradient",
        "name": "Modern Gradient",
        "subtitle": "Vibrant dual-tone gradient header with elevated action cards",
        "theme": {
            "primary_color": "#0F4C81",
            "secondary_color": "#06B6D4",
            "background_color": "#F0F7FF",
            "card_surface_color": "#FFFFFF",
            "text_color": "#0F172A",
            "button_color": "#0F4C81",
            "border_color": "#CBD5E1",
            "heading_font_key": "space_grotesk",
            "body_font_key": "dm_sans",
            "heading_size": "lg",
            "body_size": "md",
        },
        "layout": {
            "header_style": "banner_header",
            "layout_structure": "modern_profile",
            "button_style": "elevated",
            "button_shape": "pill",
        },
    },
    {
        "id": "classic_business",
        "name": "Classic Business",
        "subtitle": "Executive structured layout with warm ivory surfaces and formal hierarchy",
        "theme": {
            "primary_color": "#1E293B",
            "secondary_color": "#B45309",
            "background_color": "#F8FAFC",
            "card_surface_color": "#FFFFFF",
            "text_color": "#0F172A",
            "button_color": "#1E293B",
            "border_color": "#CBD5E1",
            "heading_font_key": "cormorant_garamond",
            "body_font_key": "lato",
            "heading_size": "md",
            "body_size": "md",
        },
        "layout": {
            "header_style": "left_aligned",
            "layout_structure": "classic_card",
            "button_style": "outline",
            "button_shape": "small_rounded",
        },
    },
    {
        "id": "creative_showcase",
        "name": "Creative Showcase",
        "subtitle": "Split brand showcase with prominent cover banner, gallery & featured links",
        "theme": {
            "primary_color": "#5C2D16",
            "secondary_color": "#D6B36A",
            "background_color": "#FAF7F2",
            "card_surface_color": "#FFFFFF",
            "text_color": "#2C1A12",
            "button_color": "#5C2D16",
            "border_color": "#E6D7C3",
            "heading_font_key": "playfair_display",
            "body_font_key": "nunito",
            "heading_size": "lg",
            "body_size": "md",
        },
        "layout": {
            "header_style": "split_showcase",
            "layout_structure": "full_showcase",
            "button_style": "soft",
            "button_shape": "pill",
        },
    },
]

CARD_TEMPLATE_IDS = {t["id"] for t in CARD_STUDIO_TEMPLATES}

CARD_PRESET_PALETTES: List[Dict[str, str]] = [
    {
        "name": "VAJRA Midnight (Default)",
        "primary": "#0B1F43",
        "secondary": "#153359",
        "bg": "#0C1524",
        "surface": "#FFFFFF",
        "text": "#0F172A",
        "button": "#078BFF",
        "border": "#E2E8F0",
    },
    {
        "name": "Modern Emerald",
        "primary": "#174F3D",
        "secondary": "#286A53",
        "bg": "#F5F3EB",
        "surface": "#FFFFFF",
        "text": "#26352F",
        "button": "#174F3D",
        "border": "#DDE4DE",
    },
    {
        "name": "Traditional Ivory",
        "primary": "#9A3412",
        "secondary": "#D97706",
        "bg": "#FBF3E4",
        "surface": "#FFFBF2",
        "text": "#2A180D",
        "button": "#8C3D19",
        "border": "#E5D0B1",
    },
    {
        "name": "Luxury Gold",
        "primary": "#1C1917",
        "secondary": "#D6B36A",
        "bg": "#0C0A09",
        "surface": "#1C1917",
        "text": "#FAFAF9",
        "button": "#D6B36A",
        "border": "#44403C",
    },
    {
        "name": "Ocean Blue",
        "primary": "#0369A1",
        "secondary": "#06B6D4",
        "bg": "#F0F9FF",
        "surface": "#FFFFFF",
        "text": "#0C4A6E",
        "button": "#0284C7",
        "border": "#BAE6FD",
    },
    {
        "name": "Warm Roastery",
        "primary": "#5C2D16",
        "secondary": "#C68B59",
        "bg": "#F7F1E8",
        "surface": "#FFFDF9",
        "text": "#2C1A12",
        "button": "#5C2D16",
        "border": "#E6D7C3",
    },
]

DEFAULT_CARD_SECTIONS: List[Dict[str, Any]] = [
    {"key": "business_profile", "label": "Business Profile", "visible": True},
    {"key": "about_business", "label": "About Business", "visible": True},
    {"key": "contact_info", "label": "Contact Information", "visible": True},
    {"key": "whatsapp_contact", "label": "WhatsApp Contact", "visible": True},
    {"key": "social_links", "label": "Connect with us", "visible": True},
    {"key": "featured_links", "label": "Featured Links", "visible": True},
    {"key": "location_map", "label": "Find Us", "visible": True},
    {"key": "business_hours", "label": "Business Hours", "visible": True},
    {"key": "pdf_documents", "label": "Documents & Files", "visible": True},
    {"key": "menus_catalogues", "label": "Menus & Catalogues", "visible": True},
    {"key": "gallery_images", "label": "Gallery", "visible": True},
    {"key": "download_vcard", "label": "Save Contact", "visible": True},
]

CARD_SECTION_KEYS = {s["key"] for s in DEFAULT_CARD_SECTIONS}

CARD_HEADER_STYLES = [
    {"key": "centered_logo", "label": "Centered Logo"},
    {"key": "left_aligned", "label": "Left-Aligned Header"},
    {"key": "banner_header", "label": "Banner Header"},
    {"key": "split_showcase", "label": "Split Showcase"},
]
CARD_HEADER_STYLE_KEYS = {h["key"] for h in CARD_HEADER_STYLES}

CARD_LAYOUT_STRUCTURES = [
    {"key": "classic_card", "label": "Classic Business Card"},
    {"key": "modern_profile", "label": "Modern Profile"},
    {"key": "compact_minimal", "label": "Compact Minimal"},
    {"key": "full_showcase", "label": "Full Showcase"},
]
CARD_LAYOUT_STRUCTURE_KEYS = {l["key"] for l in CARD_LAYOUT_STRUCTURES}

CARD_BUTTON_STYLES = [
    {"key": "solid", "label": "Solid"},
    {"key": "outline", "label": "Outline"},
    {"key": "soft", "label": "Soft"},
    {"key": "elevated", "label": "Elevated Shadow"},
]
CARD_BUTTON_STYLE_KEYS = {b["key"] for b in CARD_BUTTON_STYLES}

CARD_BUTTON_SHAPES = [
    {"key": "small_rounded", "label": "Small Rounded (6px)"},
    {"key": "medium_rounded", "label": "Medium Rounded (12px)"},
    {"key": "pill", "label": "Fully Rounded (Pill)"},
]
CARD_BUTTON_SHAPE_KEYS = {s["key"] for s in CARD_BUTTON_SHAPES}

CARD_SIZES = [
    {"key": "sm", "label": "Compact"},
    {"key": "md", "label": "Standard"},
    {"key": "lg", "label": "Large"},
]
CARD_SIZE_KEYS = {s["key"] for s in CARD_SIZES}


def get_card_design_options() -> Dict[str, Any]:
    return {
        "fonts": SUPPORTED_FONT_OPTIONS,
        "heading_sizes": CARD_SIZES,
        "body_sizes": CARD_SIZES,
        "header_styles": CARD_HEADER_STYLES,
        "layout_structures": CARD_LAYOUT_STRUCTURES,
        "button_styles": CARD_BUTTON_STYLES,
        "button_shapes": CARD_BUTTON_SHAPES,
        "presets": CARD_PRESET_PALETTES,
    }


def build_default_card_studio_config(template_id: str = "premium_minimal") -> Dict[str, Any]:
    tpl = next((t for t in CARD_STUDIO_TEMPLATES if t["id"] == template_id), CARD_STUDIO_TEMPLATES[0])
    return {
        "template_id": tpl["id"],
        "theme": deepcopy(tpl["theme"]),
        "layout": deepcopy(tpl["layout"]),
        "sections": deepcopy(DEFAULT_CARD_SECTIONS),
    }


def _sanitize_hex(val: Any, fallback: str) -> str:
    s = str(val or "").strip()
    if len(s) in (4, 7) and s.startswith("#"):
        try:
            int(s[1:], 16)
            return s
        except ValueError:
            pass
    return fallback


def normalize_card_studio_config(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return build_default_card_studio_config()
    tpl_id = str(raw.get("template_id") or "premium_minimal").strip()
    if tpl_id not in CARD_TEMPLATE_IDS:
        tpl_id = "premium_minimal"
    base = build_default_card_studio_config(tpl_id)

    raw_theme = raw.get("theme") if isinstance(raw.get("theme"), dict) else {}
    raw_layout = raw.get("layout") if isinstance(raw.get("layout"), dict) else {}

    # Detect legacy pre-fix emerald seed on `premium_minimal` (when layout & font are also
    # untouched legacy defaults) so existing tenants automatically display VAJRA Midnight (Default)
    # matching the live Product B DigitalCard page, while intentional preset selections remain intact.
    is_legacy_seed = (
        tpl_id == "premium_minimal"
        and str(raw_theme.get("primary_color") or "").strip().upper() == "#174F3D"
        and str(raw_theme.get("secondary_color") or "").strip().upper() == "#286A53"
        and str(raw_theme.get("background_color") or "").strip().upper() == "#F5F3EB"
        and str(raw_theme.get("button_color") or "").strip().upper() == "#174F3D"
        and str(raw_theme.get("heading_font_key") or "").strip() == "playfair_display"
        and str(raw_layout.get("layout_structure") or "").strip() == "compact_minimal"
    )
    if is_legacy_seed:
        raw_theme = {}
        raw_layout = {}

    theme = base["theme"]
    for k in (
        "primary_color", "secondary_color", "background_color",
        "card_surface_color", "text_color", "button_color", "border_color",
    ):
        if k in raw_theme:
            theme[k] = _sanitize_hex(raw_theme[k], theme[k])
    if raw_theme.get("heading_font_key") in SUPPORTED_FONT_KEYS:
        theme["heading_font_key"] = raw_theme["heading_font_key"]
    if raw_theme.get("body_font_key") in SUPPORTED_FONT_KEYS:
        theme["body_font_key"] = raw_theme["body_font_key"]
    if raw_theme.get("heading_size") in CARD_SIZE_KEYS:
        theme["heading_size"] = raw_theme["heading_size"]
    if raw_theme.get("body_size") in CARD_SIZE_KEYS:
        theme["body_size"] = raw_theme["body_size"]

    layout = base["layout"]
    if raw_layout.get("header_style") in CARD_HEADER_STYLE_KEYS:
        layout["header_style"] = raw_layout["header_style"]
    if raw_layout.get("layout_structure") in CARD_LAYOUT_STRUCTURE_KEYS:
        layout["layout_structure"] = raw_layout["layout_structure"]
    if raw_layout.get("button_style") in CARD_BUTTON_STYLE_KEYS:
        layout["button_style"] = raw_layout["button_style"]
    if raw_layout.get("button_shape") in CARD_BUTTON_SHAPE_KEYS:
        layout["button_shape"] = raw_layout["button_shape"]

    raw_sections = raw.get("sections")
    if isinstance(raw_sections, list) and raw_sections:
        default_map = {s["key"]: s for s in DEFAULT_CARD_SECTIONS}
        seen = set()
        normalized_sections = []
        for item in raw_sections:
            if not isinstance(item, dict):
                continue
            key = str(item.get("key") or "").strip()
            if key in CARD_SECTION_KEYS and key not in seen:
                seen.add(key)
                lbl = str(item.get("label") or default_map[key]["label"]).strip()[:80] or default_map[key]["label"]
                normalized_sections.append({
                    "key": key,
                    "label": lbl,
                    "visible": bool(item.get("visible", True)),
                })
        for s in DEFAULT_CARD_SECTIONS:
            if s["key"] not in seen:
                normalized_sections.append(deepcopy(s))
        base["sections"] = normalized_sections

    return {
        "template_id": tpl_id,
        "theme": theme,
        "layout": layout,
        "sections": base["sections"],
    }
