import { useState, useEffect } from 'react';
import { apiFetch } from '../lib/api';
import { initSecurityShield } from '../lib/securityShield';
import { applyBusinessBrowserBranding } from '../lib/browserBranding';
import {
  sanitizeExternalUrl,
  sanitizeAssetUrl,
  sanitizeHexColor,
  hexToRgba,
  getContrastTextColor,
  extractDomainLabel,
  getHeaderBackgroundStyle,
  getViewportBackgroundStyle,
  resolveFontFamily,
} from '../lib/appearancePresets';
import './DigitalCard.css';

function sanitizeTelHref(phoneStr) {
  if (!phoneStr || typeof phoneStr !== 'string') return '';
  const cleaned = phoneStr.replace(/[^\d+\-().\s]/g, '').trim();
  const digitsOnly = cleaned.replace(/\D/g, '');
  return digitsOnly.length >= 5 ? cleaned : '';
}

function renderCustomLinkIcon(iconName) {
  const key = (iconName || '').toLowerCase();
  if (key.includes('calendar') || key.includes('book') || key.includes('event')) {
    return (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
        <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
        <line x1="16" y1="2" x2="16" y2="6" />
        <line x1="8" y1="2" x2="8" y2="6" />
        <line x1="3" y1="10" x2="21" y2="10" />
      </svg>
    );
  }
  if (key.includes('shop') || key.includes('order') || key.includes('food') || key.includes('cart')) {
    return (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="9" cy="21" r="1" />
        <circle cx="20" cy="21" r="1" />
        <path d="M1 1h4l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L23 6H6" />
      </svg>
    );
  }
  if (key.includes('star') || key.includes('review')) {
    return (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
        <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2" />
      </svg>
    );
  }
  if (key.includes('globe') || key.includes('web')) {
    return (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="12" cy="12" r="10" />
        <line x1="2" y1="12" x2="22" y2="12" />
        <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
      </svg>
    );
  }
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
      <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" />
      <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" />
    </svg>
  );
}

/**
 * Generates an RFC 2426 vCard 3.0 string from actual tenant data.
 */
function generateVCard(cardData) {
  const name = cardData.display_name || cardData.business_name || 'Business Contact';
  const org = cardData.display_name || cardData.business_name || '';
  const title = cardData.category || '';
  const phone = cardData.phone_number ? cardData.phone_number.trim() : '';
  const email = cardData.email ? cardData.email.trim() : '';
  const safeSite = sanitizeExternalUrl(cardData.website_url);
  const url = safeSite || window.location.href;
  const address = cardData.address ? cardData.address.trim().replace(/[\r\n]+/g, ', ') : '';
  const note = cardData.welcome_message || cardData.tagline || '';

  const lines = [
    'BEGIN:VCARD',
    'VERSION:3.0',
    `FN;CHARSET=UTF-8:${name}`,
    `ORG;CHARSET=UTF-8:${org}`,
  ];
  if (title) lines.push(`TITLE;CHARSET=UTF-8:${title}`);
  if (phone) lines.push(`TEL;TYPE=WORK,VOICE:${phone}`);
  if (email) lines.push(`EMAIL;TYPE=WORK:${email}`);
  if (url) lines.push(`URL;TYPE=WORK:${url}`);
  if (address) lines.push(`ADR;TYPE=WORK:;;${address};;;;`);
  if (note) lines.push(`NOTE;CHARSET=UTF-8:${note.replace(/[\r\n]+/g, ' ')}`);
  lines.push('END:VCARD');

  return lines.join('\r\n');
}

export default function DigitalCard({
  businessId = 'default_business',
  _isPreview = false,
  previewData = null,
  onOpenEditor = null,
}) {
  const [cardData, setCardData] = useState(previewData);
  const [cardError, setCardError] = useState('');
  const [isLoading, setIsLoading] = useState(!previewData);
  const [toastMessage, setToastMessage] = useState('');
  const [isMenuModalOpen, setIsMenuModalOpen] = useState(false);
  const [failedLogoUrl, setFailedLogoUrl] = useState('');

  // Initialize Product B Client-Side Security Shield (Anti-Inspect, Anti-Tamper)
  useEffect(() => {
    const cleanupSecurity = initSecurityShield();
    return () => cleanupSecurity();
  }, []);

  // Close modals on Escape key
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        setIsMenuModalOpen(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  useEffect(() => {
    if (previewData) {
      setCardData(previewData);
      setCardError('');
      setIsLoading(false);
      return;
    }

    let active = true;
    setCardData(null);
    setFailedLogoUrl('');
    setIsLoading(true);
    setCardError('');

    apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/card`)
      .then(async (res) => {
        if (!active) return;
        if (res.ok) {
          const data = await res.json();
          setCardData(data);
        } else {
          let detail = '';
          try {
            const errJson = await res.json();
            detail = errJson?.detail || '';
          } catch {
            detail = '';
          }
          setCardData(null);
          if (res.status === 403) {
            setCardError(detail || 'Digital Business Card is not enabled for this business.');
          } else if (res.status === 404) {
            setCardError(detail || 'Business digital card not found.');
          } else {
            setCardError(detail || 'Unable to load digital business card right now.');
          }
        }
      })
      .catch(() => {
        if (!active) return;
        setCardData(null);
        setCardError('Unable to reach server to load this digital business card.');
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    const refreshOnFocus = () => {
      if (document.visibilityState === 'hidden') return;
      apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/card`)
        .then(async (res) => {
          if (!active || !res.ok) return;
          const fresh = await res.json();
          if (active && fresh) {
            setCardData(fresh);
            setCardError('');
          }
        })
        .catch(() => {});
    };

    window.addEventListener('focus', refreshOnFocus);
    document.addEventListener('visibilitychange', refreshOnFocus);
    return () => {
      active = false;
      window.removeEventListener('focus', refreshOnFocus);
      document.removeEventListener('visibilitychange', refreshOnFocus);
    };
  }, [businessId, previewData]);

  useEffect(() => {
    if (_isPreview || previewData) return;
    if (!cardData) {
      const formattedId = businessId === 'default_business'
        ? ''
        : String(businessId || '').replace(/[-_]/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
      applyBusinessBrowserBranding({
        title: formattedId ? `${formattedId} — Digital Card` : 'Digital Business Card — VAJRA AI',
        businessName: formattedId || 'Digital Card',
        logoUrl: '',
        fallbackToPlatformIcon: !formattedId,
      });
      return;
    }
    const activeCardTitle = cardData?.display_name || cardData?.business_name || businessId;
    const rawCardLogo = cardData.logo_url || cardData.logo_path || '';
    const resolvedLogo = (rawCardLogo && failedLogoUrl !== rawCardLogo) ? rawCardLogo : '';
    const accent = sanitizeHexColor(cardData?.card_studio?.theme?.button_color || cardData?.primary_accent, '#078BFF');
    applyBusinessBrowserBranding({
      title: activeCardTitle,
      businessName: activeCardTitle,
      logoUrl: resolvedLogo,
      accentColor: accent,
    });
  }, [_isPreview, previewData, cardData, businessId, failedLogoUrl]);

  const showToast = (msg) => {
    setToastMessage(msg);
    setTimeout(() => setToastMessage(''), 3000);
  };

  const handleSaveContact = () => {
    if (!cardData) return;
    try {
      const vcfContent = generateVCard(cardData);
      const blob = new Blob([vcfContent], { type: 'text/vcard;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `${(cardData.business_name || 'Business').replace(/\s+/g, '_')}.vcf`);
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
      showToast('Contact vCard downloaded!');
    } catch {
      showToast('Could not download contact.');
    }
  };

  if (isLoading) {
    return (
      <div className="vcard-redesign-viewport" style={{ justifyContent: 'center' }}>
        <div className="vcard-loading-spinner" />
        <p style={{ color: '#ffffff', fontSize: '14px', fontWeight: 600, marginTop: '14px' }}>
          Loading Digital Card...
        </p>
      </div>
    );
  }

  if (cardError || !cardData) {
    return (
      <div className="vcard-redesign-viewport" style={{ justifyContent: 'center', padding: '24px' }}>
        <main className="vcard-redesign-shell" aria-label="Digital Business Card Unavailable" style={{ maxWidth: '420px', textAlign: 'center', padding: '32px 24px', background: '#0f172a', color: '#f8fafc', borderRadius: '20px', border: '1px solid rgba(148,163,184,0.2)' }}>
          <div style={{ fontSize: '2.5rem', marginBottom: '12px' }}>🪪</div>
          <h1 style={{ fontSize: '1.35rem', fontWeight: 700, margin: '0 0 8px' }}>Digital Card Unavailable</h1>
          <p style={{ fontSize: '0.92rem', color: '#94a3b8', margin: '0 0 20px', lineHeight: 1.5 }}>
            {cardError || 'This business digital card could not be loaded.'}
          </p>
          {onOpenEditor && (
            <button
              type="button"
              onClick={onOpenEditor}
              className="vcard-footer-editor-link"
            >
              Owner Studio ⚙️
            </button>
          )}
        </main>
      </div>
    );
  }

  const docs = Array.isArray(cardData?.documents) ? cardData.documents : [];
  const primaryDoc = docs[0];
  const bizTitle = cardData?.display_name || cardData?.business_name || businessId;
  const fallbackInitials = bizTitle
    .split(' ')
    .filter(Boolean)
    .map((w) => w[0])
    .slice(0, 2)
    .join('')
    .toUpperCase() || 'VC';

  // Studio Config + Appearance presets & accent theming (WYSIWYG parity with Admin Studio)
  const studio = cardData?.card_studio || {};
  const studioTheme = studio.theme || {};
  const studioLayout = studio.layout || {};
  const studioSections = Array.isArray(studio.sections) ? studio.sections : [];
  const templateId = studio.template_id || 'premium_minimal';
  const headerStyle = studioLayout.header_style || 'centered_logo';
  const layoutStructure = studioLayout.layout_structure || 'modern_profile';
  const buttonStyle = studioLayout.button_style || 'solid';
  const buttonShape = studioLayout.button_shape || 'medium_rounded';

  const isSectionVisible = (key) => {
    if (studioSections.length === 0) return true;
    const found = studioSections.find((s) => s.key === key);
    return found ? found.visible !== false : true;
  };
  const labelFor = (key, fallback) => studioSections.find((s) => s.key === key)?.label || fallback;

  const studioPrimary = sanitizeHexColor(studioTheme.primary_color, '#0B1F43');
  const studioSecondary = sanitizeHexColor(studioTheme.secondary_color, '#153359');
  const studioBg = sanitizeHexColor(studioTheme.background_color, '#0C1524');
  const studioSurface = sanitizeHexColor(studioTheme.card_surface_color, '#FFFFFF');
  const studioText = sanitizeHexColor(studioTheme.text_color, '#0F172A');
  const studioBorder = sanitizeHexColor(studioTheme.border_color, '#E2E8F0');
  const isDarkSurface = getContrastTextColor(studioSurface) === '#FFFFFF';
  const isDefaultNavyTheme = studioPrimary === '#0B1F43' || studioPrimary === '#061329' || studioPrimary === '#102D52';

  const studioBtnColor = studioTheme.button_color;
  const rawAccent = studioBtnColor
    || ((cardData?.primary_accent && String(cardData.primary_accent).toUpperCase() !== '#174F3D')
      ? cardData.primary_accent
      : '#078BFF');
  const safeAccent = sanitizeHexColor(rawAccent, '#078BFF');

  const btnRadius = buttonShape === 'small_rounded' ? '8px' : buttonShape === 'pill' ? '9999px' : '14px';
  const tileRadius = buttonShape === 'small_rounded' ? '10px' : buttonShape === 'pill' ? '22px' : '18px';
  const headingFont = resolveFontFamily(studioTheme.heading_font_key || 'inter');
  const bodyFont = resolveFontFamily(studioTheme.body_font_key || 'inter');

  const safeCoverUrl = sanitizeAssetUrl(cardData?.cover_image_path);
  const headerTextColor = (safeCoverUrl || templateId === 'modern_gradient' || templateId === 'creative_showcase' || isDefaultNavyTheme)
    ? '#FFFFFF'
    : getContrastTextColor(studioPrimary);

  const headerBackgroundStyle = (() => {
    if (safeCoverUrl) {
      return {
        ...getHeaderBackgroundStyle(safeCoverUrl, cardData?.background_preset, cardData?.overlay_opacity),
        color: '#FFFFFF',
      };
    }
    if (templateId === 'modern_gradient' || templateId === 'creative_showcase') {
      return {
        background: `linear-gradient(135deg, ${studioPrimary} 0%, ${studioSecondary} 100%)`,
        color: '#FFFFFF',
      };
    }
    if (isDefaultNavyTheme && !studioTheme.primary_color) {
      return {
        ...getHeaderBackgroundStyle('', cardData?.background_preset, cardData?.overlay_opacity),
        color: '#FFFFFF',
      };
    }
    if (isDefaultNavyTheme) {
      return {
        ...getHeaderBackgroundStyle('', cardData?.background_preset || 'default_navy', cardData?.overlay_opacity),
        color: '#FFFFFF',
      };
    }
    return {
      background: `linear-gradient(180deg, ${studioPrimary} 0%, ${studioSecondary} 100%)`,
      color: headerTextColor,
    };
  })();

  const viewportBackgroundStyle = (() => {
    if (_isPreview) return undefined;
    if (studioTheme.background_color && studioBg !== '#0C1524' && studioBg !== '#061329') {
      return { backgroundColor: studioBg, backgroundImage: 'none' };
    }
    return getViewportBackgroundStyle(cardData?.background_preset);
  })();

  const shellThemeVars = {
    '--vcard-primary': studioPrimary,
    '--vcard-accent': safeAccent,
    '--vcard-accent-soft': hexToRgba(safeAccent, 0.14),
    '--vcard-accent-border': hexToRgba(safeAccent, 0.35),
    '--vcard-accent-shadow': hexToRgba(safeAccent, 0.28),
    '--vcard-accent-contrast': getContrastTextColor(safeAccent),
    '--vcard-surface': studioSurface,
    '--vcard-tile-bg': isDarkSurface ? 'rgba(255, 255, 255, 0.05)' : `linear-gradient(180deg, ${studioSurface} 0%, #f8fafc 100%)`,
    '--vcard-text': studioText,
    '--vcard-muted-text': isDarkSurface ? 'rgba(255, 255, 255, 0.72)' : '#64748b',
    '--vcard-section-title': isDarkSurface ? '#FFFFFF' : (isDefaultNavyTheme ? '#102D52' : studioPrimary),
    '--vcard-border': studioBorder,
    '--vcard-footer-bg': isDarkSurface ? 'rgba(0, 0, 0, 0.24)' : '#F8FAFC',
    '--vcard-heading-font': headingFont,
    '--vcard-body-font': bodyFont,
    '--vcard-btn-radius': btnRadius,
    '--vcard-tile-radius': tileRadius,
    '--vcard-header-text': headerTextColor,
    '--vcard-header-subtext': headerTextColor === '#0F172A' ? 'rgba(15, 23, 42, 0.8)' : 'rgba(255, 255, 255, 0.9)',
  };
  const safeLogoUrl = sanitizeAssetUrl(cardData?.logo_path);

  // Sanitized external URLs & contact channels
  const safePhoneHref = sanitizeTelHref(cardData?.phone_number);
  const safeWebsiteUrl = sanitizeExternalUrl(cardData?.website_url);
  const websiteDomain = extractDomainLabel(safeWebsiteUrl);
  const safeWhatsappUrl = sanitizeExternalUrl(cardData?.whatsapp_url);
  const safeWhatsappGroupUrl = sanitizeExternalUrl(cardData?.whatsapp_group_url);
  const safeInstagramUrl = sanitizeExternalUrl(cardData?.instagram_url);
  const safeFacebookUrl = sanitizeExternalUrl(cardData?.facebook_url);
  const safeYouTubeUrl = sanitizeExternalUrl(cardData?.youtube_url);
  const safeLinkedInUrl = sanitizeExternalUrl(cardData?.linkedin_url);
  const safeGoogleReviewUrl = sanitizeExternalUrl(cardData?.google_review_url);
  const showReviewBanner = cardData?.show_review_button !== false && Boolean(safeGoogleReviewUrl);

  const safeCustomLinks = (Array.isArray(cardData?.custom_links) ? cardData.custom_links : [])
    .map((item) => {
      const title = typeof item?.title === 'string' ? item.title.trim() : '';
      const url = sanitizeExternalUrl(item?.url);
      if (!title || !url) return null;
      return {
        title,
        url,
        icon: item?.icon || 'link',
        domain: extractDomainLabel(url),
      };
    })
    .filter(Boolean);

  const configuredMapUrl = sanitizeExternalUrl(cardData?.map_url);
  const trimmedAddress = typeof cardData?.address === 'string' ? cardData.address.trim() : '';
  const directionsHref = configuredMapUrl || (trimmedAddress
    ? `https://maps.google.com/?q=${encodeURIComponent(trimmedAddress)}`
    : '');
  const hasLocationSection = Boolean(trimmedAddress || directionsHref);

  const visibleSocialChannels = [
    safeInstagramUrl && {
      key: 'instagram',
      label: 'Instagram',
      ariaLabel: 'Visit Instagram page',
      href: safeInstagramUrl,
    },
    safeFacebookUrl && {
      key: 'facebook',
      label: 'Facebook',
      ariaLabel: 'Visit Facebook page',
      href: safeFacebookUrl,
    },
    safeYouTubeUrl && {
      key: 'youtube',
      label: 'YouTube',
      ariaLabel: 'Visit YouTube channel',
      href: safeYouTubeUrl,
    },
    safeLinkedInUrl && {
      key: 'linkedin',
      label: 'LinkedIn',
      ariaLabel: 'Visit LinkedIn profile',
      href: safeLinkedInUrl,
    },
  ].filter(Boolean);

  return (
    <div className="vcard-redesign-viewport" style={viewportBackgroundStyle}>

      {/* FLOATING TOAST NOTIFICATION */}
      <div className={`vcard-toast ${toastMessage ? 'show' : ''}`} role="alert" aria-live="polite">
        <span className="vcard-toast-icon">✓</span>
        <span>{toastMessage}</span>
      </div>

      {/* 📱 DIGITAL BUSINESS CARD SHELL (RESPONSIVE: MOBILE, TABLET, AND DESKTOP) */}
      <main
        className="vcard-redesign-shell"
        aria-label="Digital Business Card"
        style={shellThemeVars}
        data-preset={cardData?.background_preset || 'default_navy'}
        data-template={templateId}
        data-header-style={headerStyle}
        data-layout-structure={layoutStructure}
        data-button-style={buttonStyle}
        data-button-shape={buttonShape}
        data-heading-size={studioTheme.heading_size || 'md'}
        data-body-size={studioTheme.body_size || 'md'}
      >

        {/* 1. BUSINESS IDENTITY HEADER */}
        {isSectionVisible('business_profile') && (
        <header
          className="vcard-redesign-header"
          data-header-style={headerStyle}
          style={headerBackgroundStyle}
        >
          {/* Status Indicator (Open Now) */}
          <div className="vcard-status-pill">
            <span className="vcard-status-dot" />
            <span>Open Now</span>
          </div>

          {/* Avatar / Company Logo */}
          <div className="vcard-avatar-wrap">
            <div className="vcard-avatar-inner">
              {safeLogoUrl && failedLogoUrl !== safeLogoUrl ? (
                <img
                  src={safeLogoUrl}
                  alt={bizTitle}
                  className="vcard-avatar-img"
                  onError={() => setFailedLogoUrl(safeLogoUrl)}
                />
              ) : (
                <div className="vcard-avatar-fallback" style={{ display: 'flex' }}>
                  {fallbackInitials}
                </div>
              )}
            </div>
          </div>

          <div className="vcard-header-identity">
            {/* Business Title */}
            <h1 className="vcard-biz-title">
              {bizTitle}
            </h1>

            {/* Category Badge */}
            {cardData?.category && (
              <span className="vcard-category-badge">
                {cardData.category}
              </span>
            )}

            {/* Introduction / Welcome text */}
            {(cardData?.welcome_message || cardData?.tagline) && (
              <p className="vcard-intro-text">
                {cardData?.welcome_message || cardData?.tagline}
              </p>
            )}

            {/* Operating Hours */}
            {cardData?.opening_hours && isSectionVisible('business_hours') && (
              <div className="vcard-hours-line">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <circle cx="12" cy="12" r="10" />
                  <polyline points="12 6 12 12 16 14" />
                </svg>
                <span>{cardData.opening_hours}</span>
              </div>
            )}
          </div>
        </header>
        )}

        {/* MAIN BODY CONTENT */}
        <div className="vcard-content-body">

          {/* 2. CONNECT WITH US — SOCIAL MEDIA GRID */}
          {visibleSocialChannels.length > 0 && isSectionVisible('social_links') && (
            <section className={`vcard-section-social ${!hasLocationSection || !isSectionVisible('location_map') ? 'vcard-section-social--full' : ''}`} aria-label="Social Media Channels">
              <div className="vcard-section-title">
                <span>{labelFor('social_links', 'Connect with us')}</span>
              </div>

              <div className={`vcard-social-grid vcard-social-grid--cols-${visibleSocialChannels.length}`}>
                {visibleSocialChannels.map((ch) => (
                  <a
                    key={ch.key}
                    href={ch.href}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="vcard-social-tile"
                    aria-label={ch.ariaLabel}
                  >
                    <div className={`vcard-social-icon-box ${ch.key}`}>
                      {ch.key === 'instagram' && (
                        <svg width="25" height="25" viewBox="0 0 24 24" fill="none">
                          <rect x="2.5" y="2.5" width="19" height="19" rx="5.5" stroke="#ffffff" strokeWidth="2.1" />
                          <circle cx="12" cy="12" r="4.2" stroke="#ffffff" strokeWidth="2.1" />
                          <circle cx="17.4" cy="6.6" r="1.3" fill="#ffffff" />
                        </svg>
                      )}
                      {ch.key === 'facebook' && (
                        <svg width="22" height="22" viewBox="0 0 24 24" fill="#ffffff">
                          <path d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z" />
                        </svg>
                      )}
                      {ch.key === 'youtube' && (
                        <svg width="22" height="22" viewBox="0 0 24 24" fill="#ffffff">
                          <path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z" />
                        </svg>
                      )}
                      {ch.key === 'linkedin' && (
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="#ffffff">
                          <path d="M19 3a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14m-.5 15.5v-5.3a3.26 3.26 0 0 0-3.26-3.26c-.85 0-1.84.52-2.28 1.3v-1.11h-2.79v8.37h2.79v-4.93c0-.77.62-1.4 1.39-1.4a1.4 1.4 0 0 1 1.4 1.4v4.93h2.75M6.88 8.56a1.68 1.68 0 0 0 1.68-1.68c0-.93-.75-1.69-1.68-1.69a1.69 1.69 0 0 0-1.69 1.69c0 .93.76 1.68 1.69 1.68m1.39 9.94v-8.37H5.5v8.37h2.77z" />
                        </svg>
                      )}
                    </div>
                    <span className="vcard-social-label">{ch.label}</span>
                  </a>
                ))}
              </div>
            </section>
          )}

          {/* 3. BUSINESS ACTIONS SECTION */}
          <section className="vcard-section-actions" aria-label="Quick Actions">
            <div className="vcard-section-title">
              <span>Business actions</span>
            </div>

            <div className="vcard-actions-grid">

              {/* ACTION A: VIEW DOCUMENTS / MENU */}
              {docs.length > 0 && (isSectionVisible('menus_catalogues') || isSectionVisible('pdf_documents')) && (
                <button
                  type="button"
                  onClick={() => setIsMenuModalOpen(true)}
                  className="vcard-action-tile"
                  aria-label="View business documents"
                >
                  <div className="vcard-action-icon-circle menu">
                    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#ffffff" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z" />
                      <path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z" />
                    </svg>
                  </div>
                  <h2 className="vcard-action-title">Documents & Menu</h2>
                  <p className="vcard-action-subtitle">
                    {primaryDoc?.display_name || 'Document (PDF)'}
                  </p>
                  <span className="vcard-action-badge orange">Open PDF ↗</span>
                </button>
              )}

              {/* ACTION B: SAVE CONTACT */}
              {isSectionVisible('download_vcard') && (
              <button
                type="button"
                onClick={handleSaveContact}
                className="vcard-action-tile"
                aria-label="Save contact to phone address book"
              >
                <div className="vcard-action-icon-circle contact">
                  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#ffffff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
                    <circle cx="8.5" cy="7" r="4" />
                    <line x1="20" y1="8" x2="20" y2="14" />
                    <line x1="23" y1="11" x2="17" y2="11" />
                  </svg>
                </div>
                <h2 className="vcard-action-title">{labelFor('download_vcard', 'Save Contact')}</h2>
                <p className="vcard-action-subtitle">Download vCard</p>
                <span className="vcard-action-badge blue">Save Contact ⤓</span>
              </button>
              )}

              {/* ACTION C: CALL US */}
              {safePhoneHref && isSectionVisible('contact_info') && (
                <a
                  href={`tel:${safePhoneHref.replace(/\s+/g, '')}`}
                  onClick={() => showToast(`Dialing ${safePhoneHref}...`)}
                  className="vcard-action-tile"
                  aria-label={`Call ${safePhoneHref}`}
                >
                  <div className="vcard-action-icon-circle call">
                    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#ffffff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z" />
                    </svg>
                  </div>
                  <h2 className="vcard-action-title">Call Us</h2>
                  <p className="vcard-action-subtitle">{safePhoneHref}</p>
                  <span className="vcard-action-badge sky">Direct Call 📞</span>
                </a>
              )}

              {/* ACTION D: WHATSAPP */}
              {safeWhatsappUrl && isSectionVisible('whatsapp_contact') && (
                <a
                  href={safeWhatsappUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  onClick={() => showToast('Opening WhatsApp Chat...')}
                  className="vcard-action-tile"
                  aria-label="Chat on WhatsApp"
                >
                  <div className="vcard-action-icon-circle whatsapp">
                    <svg width="22" height="22" viewBox="0 0 24 24" fill="#ffffff">
                      <path d="M12.031 0C5.394 0 0 5.394 0 12.031c0 2.122.553 4.195 1.603 6.016L.062 24l6.166-1.617c1.76.96 3.754 1.467 5.803 1.467 6.637 0 12.031-5.394 12.031-12.031S18.668 0 12.031 0zm0 21.848c-1.8 0-3.565-.484-5.105-1.399l-.366-.217-3.791.994 1.012-3.696-.238-.379c-1.006-1.6-1.537-3.463-1.537-5.37 0-5.518 4.488-10.006 10.025-10.006 5.518 0 10.006 4.488 10.006 10.006 0 5.536-4.488 10.067-10.006 10.067z" />
                      <path d="M17.473 14.382c-.301-.15-1.782-.88-2.058-.98-.276-.1-.476-.15-.677.15-.201.3-.777.98-.953 1.18-.175.2-.351.226-.652.075-.301-.15-1.272-.469-2.423-1.496-.895-.798-1.5-1.784-1.676-2.085-.175-.301-.019-.464.132-.614.136-.135.301-.351.451-.527.151-.175.201-.301.301-.501.1-.201.05-.376-.025-.527-.075-.15-.677-1.631-.928-2.233-.244-.587-.493-.507-.677-.517-.175-.01-.376-.01-.577-.01s-.527.075-.803.376c-.276.3-1.053 1.029-1.053 2.509s1.079 2.91 1.229 3.11c.15.201 2.122 3.24 5.141 4.544.718.311 1.279.497 1.716.636.721.23 1.377.197 1.895.12.577-.086 1.782-.728 2.033-1.431.251-.703.251-1.305.176-1.431-.076-.126-.276-.201-.577-.351z" fill="#ffffff" />
                    </svg>
                  </div>
                  <h2 className="vcard-action-title">WhatsApp</h2>
                  <p className="vcard-action-subtitle">Chat with us</p>
                  <span className="vcard-action-badge green">Instant Chat 💬</span>
                </a>
              )}

              {/* ACTION E: WHATSAPP GROUP */}
              {safeWhatsappGroupUrl && isSectionVisible('whatsapp_contact') && (
                <a
                  href={safeWhatsappGroupUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  onClick={() => showToast('Opening WhatsApp Community...')}
                  className="vcard-action-tile"
                  aria-label="Join WhatsApp Group"
                >
                  <div className="vcard-action-icon-circle whatsapp-group">
                    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#ffffff" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
                      <circle cx="9" cy="7" r="4" />
                      <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
                      <path d="M16 3.13a4 4 0 0 1 0 7.75" />
                    </svg>
                  </div>
                  <h2 className="vcard-action-title">WhatsApp Group</h2>
                  <p className="vcard-action-subtitle">VIP updates & offers</p>
                  <span className="vcard-action-badge teal">Join Group ↗</span>
                </a>
              )}

              {/* ACTION F: WEBSITE URL */}
              {safeWebsiteUrl && isSectionVisible('contact_info') && (
                <a
                  href={safeWebsiteUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="vcard-action-tile"
                  aria-label={`Visit website ${websiteDomain}`}
                >
                  <div className="vcard-action-icon-circle website">
                    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#ffffff" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
                      <circle cx="12" cy="12" r="10" />
                      <line x1="2" y1="12" x2="22" y2="12" />
                      <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
                    </svg>
                  </div>
                  <h2 className="vcard-action-title">Website</h2>
                  <p className="vcard-action-subtitle">{websiteDomain || 'Official site'}</p>
                  <span className="vcard-action-badge indigo">Visit Site ↗</span>
                </a>
              )}
            </div>

            {/* OPTIONAL GOOGLE REVIEW BUTTON (ENFORCED BY CONFIG & URL VALIDITY) */}
            {showReviewBanner && (
              <a
                href={safeGoogleReviewUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="vcard-review-banner"
                aria-label="Review us on Google Maps"
              >
                <div className="vcard-review-banner-left">
                  <span className="vcard-review-star-box" aria-hidden="true">★</span>
                  <div className="vcard-review-text-group">
                    <span className="vcard-review-title">Review us on Google Maps</span>
                    <span className="vcard-review-sub">Loved visiting us? Share a quick ★★★★★ rating</span>
                  </div>
                </div>
                <span className="vcard-review-cta-pill">Write Review ↗</span>
              </a>
            )}
          </section>

          {/* 4. CUSTOM EXTERNAL LINKS SECTION */}
          {safeCustomLinks.length > 0 && isSectionVisible('featured_links') && (
            <section className="vcard-section-links" aria-label="Featured Links">
              <div className="vcard-section-title">
                <span>{labelFor('featured_links', 'Featured Links')}</span>
              </div>

              <div className="vcard-custom-links-list">
                {safeCustomLinks.map((linkItem, idx) => (
                  <a
                    key={`${linkItem.url}-${idx}`}
                    href={linkItem.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="vcard-custom-link-row"
                    aria-label={linkItem.title}
                  >
                    <span className="vcard-custom-link-icon" aria-hidden="true">
                      {renderCustomLinkIcon(linkItem.icon)}
                    </span>
                    <span className="vcard-custom-link-meta">
                      <span className="vcard-custom-link-title">{linkItem.title}</span>
                      {linkItem.domain && (
                        <span className="vcard-custom-link-domain">{linkItem.domain}</span>
                      )}
                    </span>
                    <span className="vcard-custom-link-arrow" aria-hidden="true">↗</span>
                  </a>
                ))}
              </div>
            </section>
          )}

          {/* 5. FIND US SECTION */}
          {hasLocationSection && isSectionVisible('location_map') && (
            <section className={`vcard-section-location ${visibleSocialChannels.length === 0 || !isSectionVisible('social_links') ? 'vcard-section-location--full' : ''}`} aria-label="Location and Directions">
              <div className="vcard-section-title">
                <span>{labelFor('location_map', 'Find Us')}</span>
              </div>

              <div className="vcard-find-us-card">
                {trimmedAddress && (
                  <div className="vcard-location-row">
                    <div className="vcard-location-pin" aria-hidden="true">
                      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#ffffff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                        <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" />
                        <circle cx="12" cy="10" r="3" />
                      </svg>
                    </div>
                    <div className="vcard-location-details">
                      <p className="vcard-address-main">
                        {trimmedAddress}
                      </p>
                    </div>
                  </div>
                )}

                {/* Get Directions Button */}
                {directionsHref && (
                  <a
                    href={directionsHref}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="vcard-directions-btn"
                    aria-label="Open directions in Google Maps"
                  >
                    <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                      <polygon points="3 11 22 2 13 21 11 13 3 11" />
                    </svg>
                    <span>Get Directions</span>
                  </a>
                )}
              </div>
            </section>
          )}

        </div>

        {/* 6. MINIMAL VAJRA TECH FOOTER */}
        <footer className="vcard-redesign-footer">
          <p>
            Powered by <strong>Vajra Tech</strong>
          </p>
          {onOpenEditor && (
            <button
              type="button"
              onClick={onOpenEditor}
              className="vcard-footer-editor-link"
            >
              Owner Studio ⚙️
            </button>
          )}
        </footer>

      </main>

      {/* PDF VIEWER MODAL */}
      {isMenuModalOpen && (
        <div
          className="vcard-modal-overlay"
          onClick={(e) => {
            if (e.target === e.currentTarget) setIsMenuModalOpen(false);
          }}
          role="dialog"
          aria-modal="true"
          aria-labelledby="menu-modal-title"
        >
          <div className="vcard-modal-content">
            <div className="vcard-modal-header">
              <div>
                <h3 id="menu-modal-title" className="vcard-modal-title">
                  {primaryDoc?.display_name || 'Business Menu'}
                </h3>
                <p className="vcard-modal-sub">PDF Document</p>
              </div>
              <button
                type="button"
                onClick={() => setIsMenuModalOpen(false)}
                className="vcard-modal-close"
                aria-label="Close menu dialog"
              >
                ✕
              </button>
            </div>

            <div className="vcard-modal-body">
              {docs.length > 0 ? (
                docs.map((doc) => (
                  <div key={doc.id || doc.display_name} className="vcard-menu-item-row">
                    <span>{doc.display_name || doc.original_filename || 'Document'}</span>
                    {doc.download_url ? (
                      <a href={doc.download_url} target="_blank" rel="noopener noreferrer" style={{ color: '#2563eb', fontWeight: 600 }}>
                        Open PDF ↗
                      </a>
                    ) : (
                      <span>{doc.document_type || 'PDF'}</span>
                    )}
                  </div>
                ))
              ) : (
                <p style={{ textAlign: 'center', fontSize: '13px', color: '#64748b', margin: '8px 0' }}>
                  No documents published yet.
                </p>
              )}
            </div>

            <div className="vcard-modal-actions">
              {primaryDoc?.download_url ? (
                <a
                  href={primaryDoc.download_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="vcard-modal-download-btn"
                >
                  Download Original PDF
                </a>
              ) : (
                <button
                  type="button"
                  onClick={() => showToast('Opening original menu PDF...')}
                  className="vcard-modal-download-btn"
                >
                  Download Menu PDF
                </button>
              )}
              <button
                type="button"
                onClick={() => setIsMenuModalOpen(false)}
                className="vcard-modal-cancel-btn"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}
