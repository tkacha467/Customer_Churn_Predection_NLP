/**
 * Shared frontend font mappings and studio design helpers.
 * Single source of truth used by both DynamicStudioTemplate and the Owner Studio.
 */

export const FONT_FAMILY_MAP = {
  playfair_display: "'Playfair Display', Georgia, 'Noto Serif Gujarati', 'Noto Serif Devanagari', serif",
  cormorant_garamond: "'Cormorant Garamond', Georgia, 'Noto Serif Gujarati', 'Noto Serif Devanagari', serif",
  space_grotesk: "'Space Grotesk', 'Plus Jakarta Sans', 'Noto Sans Gujarati', 'Noto Sans Devanagari', sans-serif",
  dm_sans: "'DM Sans', 'Inter', 'Noto Sans Gujarati', 'Noto Sans Devanagari', sans-serif",
  inter: "'Inter', system-ui, 'Noto Sans Gujarati', 'Noto Sans Devanagari', sans-serif",
  nunito: "'Nunito', 'Nunito Sans', 'Noto Sans Gujarati', 'Noto Sans Devanagari', sans-serif",
  lato: "'Lato', system-ui, 'Noto Sans Gujarati', 'Noto Sans Devanagari', sans-serif",
  system_ui: "system-ui, -apple-system, 'Noto Sans Gujarati', 'Noto Sans Devanagari', sans-serif",
};

export function resolveFontFamily(fontKey) {
  if (!fontKey) return FONT_FAMILY_MAP.inter;
  const k = String(fontKey).trim().toLowerCase();
  return FONT_FAMILY_MAP[k] || FONT_FAMILY_MAP.inter;
}

export function resolveBorderRadius(shape) {
  switch ((shape || 'rounded').toLowerCase()) {
    case 'pill':
      return '9999px';
    case 'sharp':
      return '6px';
    case 'rounded':
    default:
      return '12px';
  }
}

export function getContrastTextColor(hexColor) {
  if (!hexColor || typeof hexColor !== 'string') return '#FFFFFF';
  const clean = hexColor.replace('#', '');
  if (clean.length < 6) return '#FFFFFF';
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  if (Number.isNaN(r) || Number.isNaN(g) || Number.isNaN(b)) return '#FFFFFF';
  const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return luminance > 0.62 ? '#0F172A' : '#FFFFFF';
}

export function isDarkColor(hexColor) {
  return getContrastTextColor(hexColor) === '#FFFFFF';
}
