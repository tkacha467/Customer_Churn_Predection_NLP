/**
 * VAJRA AI Digital Card — Appearance, URL Safety & Preset Helpers
 * Provides curated, royalty-free background presets, brand accent helpers,
 * and strict external/asset URL sanitization for the public card UI.
 */

const SAFE_HEX_REGEX = /^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/;
const EXPLICIT_SCHEME_REGEX = /^([a-zA-Z][a-zA-Z0-9+.-]*):/;

/**
 * Validates and normalizes an external http(s) URL before rendering links.
 * Rejects dangerous protocols such as javascript:, data:, vbscript:, or file:.
 */
export function sanitizeExternalUrl(rawUrl) {
  if (!rawUrl || typeof rawUrl !== 'string') return '';
  const trimmed = rawUrl.trim();
  if (!trimmed || trimmed.startsWith('//')) return '';

  const schemeMatch = trimmed.match(EXPLICIT_SCHEME_REGEX);
  let candidate = trimmed;
  if (schemeMatch) {
    const scheme = schemeMatch[1].toLowerCase();
    if (scheme !== 'http' && scheme !== 'https') {
      return '';
    }
  } else {
    candidate = `https://${trimmed}`;
  }

  try {
    const parsed = new URL(candidate);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
      return '';
    }
    if (!parsed.hostname) {
      return '';
    }
    return parsed.toString();
  } catch {
    return '';
  }
}

/**
 * Extracts a clean display hostname (without www.) for safe http(s) links.
 */
export function extractDomainLabel(safeUrl) {
  if (!safeUrl) return '';
  try {
    const parsed = new URL(safeUrl);
    return parsed.hostname.replace(/^www\./i, '');
  } catch {
    return '';
  }
}

/**
 * Validates relative image paths (/api/..., /uploads/...) or safe http(s) URLs.
 */
export function sanitizeAssetUrl(rawUrl) {
  if (!rawUrl || typeof rawUrl !== 'string') return '';
  const trimmed = rawUrl.trim();
  if (!trimmed) return '';
  if (trimmed.startsWith('/') && !trimmed.startsWith('//')) {
    return trimmed.replace(/["'()<>]/g, '');
  }
  const external = sanitizeExternalUrl(trimmed);
  return external ? external.replace(/["'()<>]/g, '') : '';
}

/**
 * Validates a CSS hex color (#RGB or #RRGGBB) with a safe default fallback.
 */
export function sanitizeHexColor(rawColor, fallback = '#078BFF') {
  if (!rawColor || typeof rawColor !== 'string') return fallback;
  const trimmed = rawColor.trim();
  if (!SAFE_HEX_REGEX.test(trimmed)) return fallback;
  if (trimmed.length === 4) {
    const [, r, g, b] = trimmed;
    return `#${r}${r}${g}${g}${b}${b}`.toUpperCase();
  }
  return trimmed.toUpperCase();
}

export function hexToRgba(hexColor, alpha = 1) {
  const safeHex = sanitizeHexColor(hexColor, '#078BFF');
  const r = parseInt(safeHex.slice(1, 3), 16);
  const g = parseInt(safeHex.slice(3, 5), 16);
  const b = parseInt(safeHex.slice(5, 7), 16);
  const clampedAlpha = Math.max(0, Math.min(1, Number(alpha) || 0));
  return `rgba(${r}, ${g}, ${b}, ${clampedAlpha})`;
}

export function getContrastTextColor(hexColor) {
  const safeHex = sanitizeHexColor(hexColor, '#078BFF');
  const r = parseInt(safeHex.slice(1, 3), 16);
  const g = parseInt(safeHex.slice(3, 5), 16);
  const b = parseInt(safeHex.slice(5, 7), 16);
  const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return luminance > 0.62 ? '#0F172A' : '#FFFFFF';
}

export const ACCENT_PRESETS = [
  { id: 'electric_blue', label: 'Electric Blue', hex: '#078BFF', border: '#078BFF' },
  { id: 'cyan_neon', label: 'Cyan Horizon', hex: '#12C8F5', border: '#12C8F5' },
  { id: 'champagne_gold', label: 'Champagne Gold', hex: '#E7BD59', border: '#E7BD59' },
  { id: 'emerald_mint', label: 'Emerald Mint', hex: '#10B981', border: '#10B981' },
  { id: 'crimson_flame', label: 'Crimson Flame', hex: '#EF4444', border: '#EF4444' },
  { id: 'royal_purple', label: 'Royal Violet', hex: '#8B5CF6', border: '#8B5CF6' },
];

export const BACKGROUND_PRESETS = [
  {
    id: 'default_navy',
    name: 'VAJRA Midnight (Default)',
    category: 'VAJRA Core',
    description: 'Layered midnight navy with subtle electric-blue ambiance',
    backgroundCss: 'linear-gradient(135deg, #061329 0%, #0b1f43 55%, #081a38 100%)',
    previewGradient: 'linear-gradient(135deg, #061329, #0b1f43, #078bff)',
  },
  {
    id: 'electric_cyber',
    name: 'Electric Cyber',
    category: 'Tech & Modern',
    description: 'Dynamic electric-blue gradient mesh over deep obsidian',
    backgroundCss: 'radial-gradient(ellipse at 80% 20%, rgba(7, 139, 255, 0.45) 0%, transparent 60%), linear-gradient(135deg, #040e1f 0%, #0a2550 50%, #061329 100%)',
    previewGradient: 'linear-gradient(135deg, #040e1f, #0a2550, #078bff)',
  },
  {
    id: 'cyan_horizon',
    name: 'Cyan Horizon',
    category: 'Tech & Modern',
    description: 'Deep twilight navy with electric cyan starlight glow',
    backgroundCss: 'radial-gradient(ellipse at 20% 10%, rgba(18, 200, 245, 0.35) 0%, transparent 55%), linear-gradient(135deg, #040e1f 0%, #071f40 60%, #0a335c 100%)',
    previewGradient: 'linear-gradient(135deg, #040e1f, #071f40, #12c8f5)',
  },
  {
    id: 'restaurant_gourmet',
    name: 'Bistro & Gourmet',
    category: 'Dining & Hospitality',
    description: 'Warm ambient champagne culinary glow over midnight navy',
    backgroundCss: 'radial-gradient(ellipse at 50% 15%, rgba(231, 189, 89, 0.28) 0%, transparent 60%), linear-gradient(180deg, #081528 0%, #061329 100%)',
    previewGradient: 'linear-gradient(135deg, #081528, #1a2233, #e7bd59)',
  },
  {
    id: 'gym_athletic',
    name: 'Pulse Fitness & Power',
    category: 'Fitness & Health',
    description: 'High-energy athletic kinetic grid with neon blue pulse',
    backgroundCss: 'repeating-linear-gradient(45deg, rgba(7, 139, 255, 0.08) 0px, rgba(7, 139, 255, 0.08) 2px, transparent 2px, transparent 16px), linear-gradient(180deg, #040d1c 0%, #081d3d 100%)',
    previewGradient: 'linear-gradient(135deg, #040d1c, #078bff, #081d3d)',
  },
  {
    id: 'corporate_legal',
    name: 'Executive & Legal',
    category: 'Corporate & Legal',
    description: 'Structured architectural pinstripe grid with gold accents',
    backgroundCss: 'linear-gradient(90deg, rgba(231, 189, 89, 0.05) 1px, transparent 1px) 0 0 / 20px 20px, linear-gradient(rgba(231, 189, 89, 0.05) 1px, transparent 1px) 0 0 / 20px 20px, linear-gradient(180deg, #061329 0%, #0b1f43 100%)',
    previewGradient: 'linear-gradient(135deg, #061329, #0b1f43, #e7bd59)',
  },
  {
    id: 'champagne_luxury',
    name: 'Champagne Luxury',
    category: 'Luxury & VIP',
    description: 'Deep navy infused with opulent champagne gold nebula',
    backgroundCss: 'radial-gradient(circle at 80% 20%, rgba(231, 189, 89, 0.25) 0%, transparent 50%), linear-gradient(135deg, #061329 0%, #141c2b 50%, #292419 100%)',
    previewGradient: 'linear-gradient(135deg, #061329, #1e2433, #e7bd59)',
  },
  {
    id: 'solid_navy',
    name: 'Solid Midnight',
    category: 'Minimalist',
    description: 'Ultra-clean solid midnight navy surface',
    backgroundCss: '#061329',
    previewGradient: '#061329',
  },
];

/**
 * Computes the hero header style based on cover photo, preset, and overlay opacity.
 */
export function getHeaderBackgroundStyle(coverImagePath, presetId, overlayOpacity = 0.75) {
  const numericOpacity = Number(overlayOpacity);
  const safeOpacity = !Number.isNaN(numericOpacity)
    ? Math.max(0.0, Math.min(0.95, numericOpacity))
    : 0.75;

  const baseGradient = `linear-gradient(180deg, rgba(6, 19, 41, ${safeOpacity}) 0%, rgba(11, 31, 67, ${Math.min(0.98, safeOpacity + 0.14)}) 100%)`;

  // 1. If tenant uploaded a custom cover image or photo (validated against XSS/unsafe schemes)
  const safeCoverUrl = sanitizeAssetUrl(coverImagePath);
  if (safeCoverUrl) {
    return {
      backgroundColor: '#061329',
      backgroundImage: `${baseGradient}, url("${safeCoverUrl}")`,
      backgroundSize: 'cover',
      backgroundPosition: 'center',
      backgroundRepeat: 'no-repeat',
    };
  }

  // 2. If tenant selected a curated preset
  const preset = BACKGROUND_PRESETS.find((p) => p.id === presetId);
  if (preset) {
    if (preset.id === 'solid_navy') {
      return {
        backgroundColor: '#061329',
        backgroundImage: 'none',
      };
    }
    return {
      backgroundColor: '#061329',
      backgroundImage: `${baseGradient}, ${preset.backgroundCss}`,
      backgroundSize: 'cover',
      backgroundPosition: 'center',
      backgroundRepeat: 'no-repeat',
    };
  }

  // 3. Default VAJRA Midnight fallback
  const defaultPreset = BACKGROUND_PRESETS[0];
  return {
    backgroundColor: '#061329',
    backgroundImage: `${baseGradient}, ${defaultPreset.backgroundCss}`,
    backgroundSize: 'cover',
    backgroundPosition: 'center',
    backgroundRepeat: 'no-repeat',
  };
}

/**
 * Computes the outer ambient backdrop style matching the configured background preset.
 */
export function getViewportBackgroundStyle(presetId) {
  const preset = BACKGROUND_PRESETS.find((p) => p.id === presetId);
  if (!preset) return {};
  if (preset.id === 'solid_navy') {
    return {
      backgroundColor: '#061329',
      backgroundImage: 'none',
    };
  }
  return {
    backgroundColor: '#061329',
    backgroundImage: preset.backgroundCss,
  };
}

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
