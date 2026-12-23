export const PLATFORM_ADMIN_TITLE = 'VAJRA AI — Admin Panel';
export const PLATFORM_FAVICON_URL = '/favicon.svg?v=2';

let activeBrandingToken = 0;

function sanitizeColor(color) {
  const raw = String(color || '').trim();
  return /^#[0-9a-fA-F]{6}$/.test(raw) ? raw : '#0F172A';
}

function escapeXml(str) {
  return String(str || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;');
}

export function buildMonogramFaviconUrl(name, accentColor = '#0F172A') {
  const clean = String(name || '').trim();
  const initials = clean
    .split(/\s+/)
    .filter(Boolean)
    .map((w) => w[0])
    .slice(0, 2)
    .join('')
    .toUpperCase() || 'V';
  const bg = sanitizeColor(accentColor);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="16" fill="${bg}"/><text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle" fill="#FFFFFF" font-family="Inter,system-ui,sans-serif" font-size="28" font-weight="700">${escapeXml(initials)}</text></svg>`;
  return `data:image/svg+xml,${encodeURIComponent(svg)}`;
}

export function setDocumentFavicon(href) {
  if (typeof document === 'undefined' || !href) return;
  const links = Array.from(document.querySelectorAll('link[rel="icon"]'));
  if (links.length === 0) {
    const link = document.createElement('link');
    link.setAttribute('rel', 'icon');
    document.head.appendChild(link);
    links.push(link);
  }
  const isSvg = href.startsWith('data:image/svg+xml') || href.endsWith('.svg');
  for (const link of links) {
    if (isSvg) {
      link.setAttribute('type', 'image/svg+xml');
    } else {
      link.removeAttribute('type');
    }
    if (link.getAttribute('href') !== href) {
      link.setAttribute('href', href);
    }
  }
}

export function applyPlatformAdminBranding() {
  activeBrandingToken += 1;
  if (typeof document === 'undefined') return;
  document.title = PLATFORM_ADMIN_TITLE;
  setDocumentFavicon(PLATFORM_FAVICON_URL);
}

export function applyBusinessBrowserBranding({
  title = '',
  businessName = '',
  logoUrl = '',
  accentColor = '#0F172A',
  fallbackToPlatformIcon = false,
} = {}) {
  const token = ++activeBrandingToken;
  if (typeof document === 'undefined') return;

  const resolvedTitle = String(title || businessName || 'VAJRA AI').trim() || 'VAJRA AI';
  document.title = resolvedTitle;

  const fallbackIcon = fallbackToPlatformIcon
    ? PLATFORM_FAVICON_URL
    : buildMonogramFaviconUrl(businessName || resolvedTitle, accentColor);
  const cleanLogo = typeof logoUrl === 'string' ? logoUrl.trim() : '';

  if (!cleanLogo) {
    setDocumentFavicon(fallbackIcon);
    return;
  }

  // Immediately clear any previous tenant/platform icon while verifying the target logo
  setDocumentFavicon(fallbackIcon);

  if (typeof Image === 'undefined') {
    setDocumentFavicon(cleanLogo);
    return;
  }

  const probe = new Image();
  probe.onload = () => {
    if (token === activeBrandingToken) {
      setDocumentFavicon(cleanLogo);
    }
  };
  probe.onerror = () => {
    if (token === activeBrandingToken) {
      setDocumentFavicon(fallbackIcon);
    }
  };
  probe.src = cleanLogo;
}
