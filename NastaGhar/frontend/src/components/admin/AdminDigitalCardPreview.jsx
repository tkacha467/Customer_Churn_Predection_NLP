import { useState } from 'react';
import { resolveFontFamily, getContrastTextColor } from '../../templates/studioCatalog';
import {
  BACKGROUND_PRESETS,
  sanitizeAssetUrl,
  sanitizeExternalUrl,
  sanitizeHexColor,
  hexToRgba,
  getHeaderBackgroundStyle,
} from '../../lib/appearancePresets';

function extractDomainLabel(rawUrl) {
  if (!rawUrl || typeof rawUrl !== 'string') return '';
  try {
    const parsed = new URL(rawUrl.startsWith('http') ? rawUrl : `https://${rawUrl}`);
    return parsed.hostname.replace(/^www\./, '');
  } catch {
    return rawUrl.replace(/^https?:\/\/(www\.)?/, '').split('/')[0] || '';
  }
}

function getViewportBackgroundStyle(presetId, customBg) {
  const safeCustomBg = sanitizeHexColor(customBg, '#0C1524');
  // If user customized background away from default dark navy, honor their custom background
  if (safeCustomBg && safeCustomBg !== '#0C1524' && safeCustomBg !== '#061329') {
    return { background: safeCustomBg };
  }
  const preset = BACKGROUND_PRESETS.find((p) => p.id === presetId);
  if (preset && preset.backgroundCss) {
    return {
      backgroundColor: '#0C1524',
      backgroundImage: preset.backgroundCss,
    };
  }
  return {
    backgroundColor: '#0C1524',
    backgroundImage: 'radial-gradient(circle at 50% 0%, #153359 0%, #0C1524 85%)',
  };
}

function resolveBtnRadius(shape) {
  switch (String(shape || 'medium_rounded').toLowerCase()) {
    case 'small_rounded':
      return '8px';
    case 'pill':
      return '9999px';
    case 'medium_rounded':
    default:
      return '14px';
  }
}

export default function AdminDigitalCardPreview({ cardData, viewport = 'mobile' }) {
  const studio = cardData?.card_studio || {};
  const theme = studio.theme || {};
  const layout = studio.layout || {};
  const sections = Array.isArray(studio.sections) ? studio.sections : [];

  const templateId = studio.template_id || 'premium_minimal';
  const headerStyle = layout.header_style || 'centered_logo';
  const layoutStructure = layout.layout_structure || 'modern_profile';
  const buttonStyle = layout.button_style || 'solid';
  const buttonShape = layout.button_shape || 'medium_rounded';

  const primary = sanitizeHexColor(theme.primary_color, '#0B1F43');
  const secondary = sanitizeHexColor(theme.secondary_color, '#153359');
  const bg = sanitizeHexColor(theme.background_color, '#0C1524');
  const surface = sanitizeHexColor(theme.card_surface_color, '#FFFFFF');
  const text = sanitizeHexColor(theme.text_color, '#0F172A');
  const btnColor = sanitizeHexColor(theme.button_color || cardData?.primary_accent || '#078BFF', '#078BFF');
  const border = sanitizeHexColor(theme.border_color, '#E2E8F0');

  const headingFont = resolveFontFamily(theme.heading_font_key || 'inter');
  const bodyFont = resolveFontFamily(theme.body_font_key || 'inter');
  const isDesktop = viewport === 'desktop';
  const headingSize = theme.heading_size === 'lg'
    ? (isDesktop ? '30px' : '23px')
    : theme.heading_size === 'sm'
      ? (isDesktop ? '22px' : '18px')
      : (isDesktop ? '26px' : '21px');
  const bodySize = theme.body_size === 'lg' ? '14.5px' : theme.body_size === 'sm' ? '12.5px' : '13.5px';
  const btnRadius = resolveBtnRadius(buttonShape);
  const tileRadius = buttonShape === 'small_rounded' ? '10px' : buttonShape === 'pill' ? '22px' : '18px';

  const bizTitle = cardData?.display_name || cardData?.business_name || 'Business Name';
  const initials = bizTitle.split(' ').filter(Boolean).map((w) => w[0]).slice(0, 2).join('').toUpperCase() || 'VC';
  const safeLogo = sanitizeAssetUrl(cardData?.logo_path);
  const safeCover = sanitizeAssetUrl(cardData?.cover_image_path);
  const [failedLogoUrl, setFailedLogoUrl] = useState('');
  const [failedCoverUrl, setFailedCoverUrl] = useState('');
  const effectiveLogo = safeLogo && failedLogoUrl !== safeLogo ? safeLogo : '';
  const effectiveCover = safeCover && failedCoverUrl !== safeCover ? safeCover : '';
  const presetId = cardData?.background_preset || 'default_navy';
  const overlayOpacity = cardData?.overlay_opacity ?? 0.75;

  const isVisible = (key) => {
    const found = sections.find((s) => s.key === key);
    return found ? found.visible !== false : true;
  };
  const labelFor = (key, fallback) => sections.find((s) => s.key === key)?.label || fallback;

  const docs = Array.isArray(cardData?.documents) ? cardData.documents : [];
  const primaryDoc = docs[0];
  const safePhone = cardData?.phone_number ? String(cardData.phone_number).trim() : '';
  const safeWebsiteUrl = sanitizeExternalUrl(cardData?.website_url);
  const websiteDomain = extractDomainLabel(safeWebsiteUrl);
  const safeWhatsappUrl = sanitizeExternalUrl(cardData?.whatsapp_url);
  const safeWhatsappGroupUrl = sanitizeExternalUrl(cardData?.whatsapp_group_url);
  const safeGoogleReviewUrl = sanitizeExternalUrl(cardData?.google_review_url);
  const showReviewBanner = cardData?.show_review_button !== false && Boolean(safeGoogleReviewUrl);

  const customLinks = (Array.isArray(cardData?.custom_links) ? cardData.custom_links : []).filter(
    (l) => l?.visible !== false && l?.title
  );

  const socialChannels = [
    sanitizeExternalUrl(cardData?.instagram_url) && {
      key: 'instagram',
      label: 'Instagram',
      bg: 'radial-gradient(circle farthest-corner at 28% 100%, #fdf497 0%, #fdf497 4%, #fd5949 38%, #d6249f 60%, #285AEB 90%)',
      shadow: '0 6px 16px -3px rgba(214, 36, 159, 0.42)',
    },
    sanitizeExternalUrl(cardData?.facebook_url) && {
      key: 'facebook',
      label: 'Facebook',
      bg: 'linear-gradient(145deg, #18acfe 0%, #0165e1 100%)',
      shadow: '0 6px 16px -3px rgba(1, 101, 225, 0.42)',
    },
    sanitizeExternalUrl(cardData?.youtube_url) && {
      key: 'youtube',
      label: 'YouTube',
      bg: 'linear-gradient(145deg, #ff2a40 0%, #d90416 100%)',
      shadow: '0 6px 16px -3px rgba(217, 4, 22, 0.42)',
    },
    sanitizeExternalUrl(cardData?.linkedin_url) && {
      key: 'linkedin',
      label: 'LinkedIn',
      bg: 'linear-gradient(145deg, #38bdf8 0%, #0a66c2 100%)',
      shadow: '0 6px 16px -3px rgba(10, 102, 194, 0.42)',
    },
  ].filter(Boolean);

  const isDefaultNavyTheme = primary === '#0B1F43' || primary === '#061329' || primary === '#102D52';
  const headerStyleCss = (() => {
    if (effectiveCover) {
      return {
        ...getHeaderBackgroundStyle(effectiveCover, presetId, overlayOpacity),
        color: '#FFFFFF',
      };
    }
    if (templateId === 'modern_gradient' || templateId === 'creative_showcase') {
      return {
        background: `linear-gradient(135deg, ${primary} 0%, ${secondary} 100%)`,
        color: '#FFFFFF',
      };
    }
    if (isDefaultNavyTheme) {
      return {
        ...getHeaderBackgroundStyle('', presetId, overlayOpacity),
        color: '#FFFFFF',
      };
    }
    return {
      background: `linear-gradient(180deg, ${primary} 0%, ${secondary} 100%)`,
      color: getContrastTextColor(primary),
    };
  })();

  const actionBtnStyle = (() => {
    const base = {
      width: '100%',
      padding: '12px 16px',
      borderRadius: btnRadius,
      fontFamily: bodyFont,
      fontSize: '13px',
      fontWeight: 700,
      cursor: 'default',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      gap: '8px',
      boxSizing: 'border-box',
    };
    if (buttonStyle === 'outline') {
      return { ...base, background: 'transparent', color: btnColor, border: `2px solid ${btnColor}` };
    }
    if (buttonStyle === 'soft') {
      return { ...base, background: hexToRgba(btnColor, 0.14), color: btnColor, border: `1px solid ${hexToRgba(btnColor, 0.38)}` };
    }
    if (buttonStyle === 'elevated') {
      return {
        ...base,
        background: btnColor,
        color: getContrastTextColor(btnColor),
        border: 'none',
        boxShadow: `0 8px 20px -4px ${hexToRgba(btnColor, 0.45)}`,
      };
    }
    return {
      ...base,
      background: btnColor,
      color: getContrastTextColor(btnColor),
      border: 'none',
      boxShadow: `0 4px 12px ${hexToRgba(btnColor, 0.28)}`,
    };
  })();

  const viewportBgStyle = getViewportBackgroundStyle(presetId, bg);
  const isHorizontal = headerStyle === 'left_aligned' || headerStyle === 'split_showcase';
  const sectionHeaderStyle = {
    fontSize: '11.5px',
    fontWeight: 800,
    textTransform: 'uppercase',
    letterSpacing: '0.8px',
    color: isDefaultNavyTheme ? '#102D52' : primary,
    margin: '0 0 10px',
  };

  // Build Business Actions tiles matching DigitalCard.jsx exactly
  const showDocsTile = docs.length > 0 && (isVisible('menus_catalogues') || isVisible('pdf_documents'));
  const showSaveTile = isVisible('download_vcard');
  const showCallTile = isVisible('contact_info') && Boolean(safePhone);
  const showWaTile = isVisible('whatsapp_contact') && Boolean(safeWhatsappUrl);
  const showWaGroupTile = isVisible('whatsapp_contact') && Boolean(safeWhatsappGroupUrl);
  const showWebsiteTile = isVisible('contact_info') && Boolean(safeWebsiteUrl);

  const actionTiles = [
    showDocsTile && {
      key: 'menus_catalogues',
      title: 'Documents & Menu',
      subtitle: primaryDoc?.display_name || 'Document (PDF)',
      badge: 'Open PDF ↗',
      badgeBg: '#fff7ed',
      badgeColor: '#ea580c',
      badgeBorder: '#ffedd5',
      iconBg: 'linear-gradient(145deg, #fb923c 0%, #ea580c 100%)',
      iconShadow: '0 6px 16px -3px rgba(234, 88, 12, 0.42)',
      icon: '📖',
    },
    showSaveTile && {
      key: 'download_vcard',
      title: labelFor('download_vcard', 'Save Contact'),
      subtitle: 'Download vCard',
      badge: 'Save Contact ⤓',
      badgeBg: '#eff6ff',
      badgeColor: '#2563eb',
      badgeBorder: '#dbeafe',
      iconBg: 'linear-gradient(145deg, #60a5fa 0%, #2563eb 100%)',
      iconShadow: '0 6px 16px -3px rgba(37, 99, 235, 0.42)',
      icon: '👤',
    },
    showCallTile && {
      key: 'contact_info',
      title: 'Call Us',
      subtitle: safePhone,
      badge: 'Direct Call 📞',
      badgeBg: '#f0f9ff',
      badgeColor: '#0284c7',
      badgeBorder: '#e0f2fe',
      iconBg: 'linear-gradient(145deg, #38bdf8 0%, #0284c7 100%)',
      iconShadow: '0 6px 16px -3px rgba(2, 132, 199, 0.42)',
      icon: '📞',
    },
    showWaTile && {
      key: 'whatsapp_contact',
      title: 'WhatsApp',
      subtitle: 'Chat with us',
      badge: 'Instant Chat 💬',
      badgeBg: '#f0fdf4',
      badgeColor: '#16a34a',
      badgeBorder: '#dcfce7',
      iconBg: 'linear-gradient(145deg, #4ade80 0%, #16a34a 100%)',
      iconShadow: '0 6px 16px -3px rgba(22, 163, 74, 0.42)',
      icon: '💬',
    },
    showWaGroupTile && {
      key: 'whatsapp_group',
      title: 'WhatsApp Group',
      subtitle: 'VIP updates & offers',
      badge: 'Join Group ↗',
      badgeBg: '#f0fdfa',
      badgeColor: '#0f766e',
      badgeBorder: '#ccfbf1',
      iconBg: 'linear-gradient(145deg, #2dd4bf 0%, #0d9488 100%)',
      iconShadow: '0 6px 16px -3px rgba(13, 148, 136, 0.42)',
      icon: '👥',
    },
    showWebsiteTile && {
      key: 'website_link',
      title: 'Website',
      subtitle: websiteDomain || 'Official site',
      badge: 'Visit Site ↗',
      badgeBg: '#eef2ff',
      badgeColor: '#4338ca',
      badgeBorder: '#e0e7ff',
      iconBg: `linear-gradient(145deg, ${btnColor} 0%, #1d4ed8 100%)`,
      iconShadow: `0 6px 16px -3px ${hexToRgba(btnColor, 0.42)}`,
      icon: '🌐',
    },
  ].filter(Boolean);

  const ACTION_KEYS = new Set(['download_vcard', 'contact_info', 'whatsapp_contact', 'menus_catalogues', 'pdf_documents']);
  let renderedActionsBlock = false;

  const renderSection = (key) => {
    if (!isVisible(key)) return null;

    if (ACTION_KEYS.has(key)) {
      if (renderedActionsBlock || (actionTiles.length === 0 && !showReviewBanner)) return null;
      renderedActionsBlock = true;
      return (
        <div key="business_actions_block" data-section="business_actions" style={{ gridColumn: isDesktop ? '1 / -1' : undefined }}>
          <div style={sectionHeaderStyle}>Business actions</div>
          {actionTiles.length > 0 && (
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: isDesktop ? 'repeat(auto-fit, minmax(150px, 1fr))' : 'repeat(2, minmax(0, 1fr))',
                gap: isDesktop ? '12px' : '10px',
              }}
            >
              {actionTiles.map((tile) => (
                <div
                  key={tile.key}
                  data-section={tile.key}
                  style={{
                    background: 'linear-gradient(180deg, #ffffff 0%, #f8fafc 100%)',
                    border: `1px solid ${border}`,
                    borderRadius: tileRadius,
                    padding: isDesktop ? '15px 13px 13px' : '13px 11px 12px',
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'flex-start',
                    minWidth: 0,
                    boxShadow: '0 4px 12px -2px rgba(15, 23, 42, 0.04)',
                  }}
                >
                  <div
                    style={{
                      width: isDesktop ? 42 : 38,
                      height: isDesktop ? 42 : 38,
                      borderRadius: '12px',
                      background: tile.iconBg,
                      boxShadow: `inset 0 1px 1.5px rgba(255,255,255,0.5), ${tile.iconShadow}`,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      marginBottom: '9px',
                      fontSize: '18px',
                      color: '#FFFFFF',
                    }}
                  >
                    {tile.icon}
                  </div>
                  <div style={{ fontSize: isDesktop ? '14px' : '13px', fontWeight: 800, color: text, lineHeight: 1.2, maxWidth: '100%', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {tile.title}
                  </div>
                  <div style={{ fontSize: '11px', fontWeight: 500, color: '#64748b', marginTop: '3px', maxWidth: '100%', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {tile.subtitle}
                  </div>
                  <span
                    style={{
                      marginTop: '8px',
                      fontSize: '10px',
                      fontWeight: 700,
                      padding: '3px 7px',
                      borderRadius: '6px',
                      background: tile.badgeBg,
                      color: tile.badgeColor,
                      border: `1px solid ${tile.badgeBorder}`,
                    }}
                  >
                    {tile.badge}
                  </span>
                </div>
              ))}
            </div>
          )}

          {showReviewBanner && (
            <div
              style={{
                marginTop: '12px',
                background: '#fffbeb',
                border: '1px solid #fde68a',
                borderRadius: '14px',
                padding: '11px 14px',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '8px',
                color: '#92400e',
                fontSize: '12.5px',
                fontWeight: 700,
                boxShadow: '0 2px 6px rgba(245, 158, 11, 0.08)',
              }}
            >
              <span style={{ color: '#f59e0b', fontSize: '15px' }}>★</span>
              <span>Review us on Google Maps</span>
            </div>
          )}
        </div>
      );
    }

    switch (key) {
      case 'about_business':
        if (!cardData?.description) return null;
        return (
          <div
            key={key}
            data-section={key}
            style={{
              gridColumn: isDesktop ? '1 / -1' : undefined,
              padding: '14px 16px',
              borderRadius: tileRadius,
              border: `1px solid ${border}`,
              background: surface,
              boxShadow: '0 2px 8px rgba(15, 23, 42, 0.04)',
            }}
          >
            <div style={sectionHeaderStyle}>{labelFor(key, 'About Business')}</div>
            <div style={{ fontSize: bodySize, lineHeight: 1.5, color: text }}>{cardData.description}</div>
          </div>
        );

      case 'social_links':
        if (socialChannels.length === 0) return null;
        return (
          <div key={key} data-section={key}>
            <div style={sectionHeaderStyle}>{labelFor(key, 'Connect with us')}</div>
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: `repeat(${Math.min(socialChannels.length, 3)}, minmax(0, 1fr))`,
                gap: '10px',
              }}
            >
              {socialChannels.map((ch) => (
                <div
                  key={ch.key}
                  style={{
                    background: 'linear-gradient(180deg, #ffffff 0%, #f9fafb 100%)',
                    border: `1px solid ${border}`,
                    borderRadius: tileRadius,
                    padding: '13px 6px 11px',
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    gap: '7px',
                    boxShadow: '0 4px 12px -2px rgba(15, 23, 42, 0.05)',
                  }}
                >
                  <div
                    style={{
                      width: 42,
                      height: 42,
                      borderRadius: '13px',
                      background: ch.bg,
                      boxShadow: ch.shadow,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      color: '#FFFFFF',
                      fontWeight: 800,
                      fontSize: '15px',
                    }}
                  >
                    {ch.label[0]}
                  </div>
                  <span style={{ fontSize: '11.5px', fontWeight: 700, color: text }}>{ch.label}</span>
                </div>
              ))}
            </div>
          </div>
        );

      case 'featured_links':
        if (customLinks.length === 0) return null;
        return (
          <div key={key} data-section={key} style={{ gridColumn: isDesktop ? '1 / -1' : undefined }}>
            <div style={sectionHeaderStyle}>{labelFor(key, 'Featured Links')}</div>
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: isDesktop ? 'repeat(auto-fit, minmax(220px, 1fr))' : '1fr',
                gap: '10px',
              }}
            >
              {customLinks.map((l, i) => (
                <div
                  key={i}
                  style={{
                    background: 'linear-gradient(180deg, #ffffff 0%, #f8fafc 100%)',
                    border: `1px solid ${border}`,
                    borderRadius: '16px',
                    padding: '11px 14px',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '12px',
                    boxShadow: '0 3px 10px -2px rgba(15, 23, 42, 0.05)',
                  }}
                >
                  <span
                    style={{
                      width: 34,
                      height: 34,
                      borderRadius: '10px',
                      background: hexToRgba(btnColor, 0.14),
                      color: btnColor,
                      border: `1px solid ${hexToRgba(btnColor, 0.35)}`,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      fontWeight: 800,
                      flexShrink: 0,
                    }}
                  >
                    🔗
                  </span>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: '13px', fontWeight: 700, color: text, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {l.title}
                    </div>
                    {l.url && (
                      <div style={{ fontSize: '11px', color: '#64748b', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {extractDomainLabel(l.url)}
                      </div>
                    )}
                  </div>
                  <span style={{ fontSize: '14px', fontWeight: 700, color: btnColor }}>↗</span>
                </div>
              ))}
            </div>
          </div>
        );

      case 'location_map':
        if (!cardData?.address && !cardData?.map_url) return null;
        return (
          <div key={key} data-section={key}>
            <div style={sectionHeaderStyle}>{labelFor(key, 'Find Us')}</div>
            <div
              style={{
                background: surface,
                border: `1px solid ${border}`,
                borderRadius: tileRadius,
                padding: '15px',
                display: 'flex',
                flexDirection: 'column',
                gap: '12px',
                boxShadow: '0 2px 8px rgba(15, 23, 42, 0.05)',
              }}
            >
              {cardData?.address && (
                <div style={{ display: 'flex', alignItems: 'flex-start', gap: '11px' }}>
                  <div
                    style={{
                      width: 36,
                      height: 36,
                      borderRadius: '11px',
                      background: 'linear-gradient(135deg, #ef4444 0%, #dc2626 100%)',
                      boxShadow: '0 4px 12px rgba(239, 68, 68, 0.35)',
                      color: '#FFFFFF',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      flexShrink: 0,
                      fontSize: '16px',
                    }}
                  >
                    📍
                  </div>
                  <div style={{ fontSize: '13px', fontWeight: 700, color: isDefaultNavyTheme ? '#102D52' : text, lineHeight: 1.4 }}>
                    {cardData.address}
                  </div>
                </div>
              )}
              <button type="button" style={actionBtnStyle}>
                <span>➤</span>
                <span>Get Directions</span>
              </button>
            </div>
          </div>
        );

      case 'gallery_images':
        if (!effectiveCover) return null;
        return (
          <div key={key} data-section={key} style={{ gridColumn: isDesktop ? '1 / -1' : undefined }}>
            <div style={sectionHeaderStyle}>{labelFor(key, 'Gallery')}</div>
            <img
              src={effectiveCover}
              alt={`${bizTitle} gallery`}
              onError={() => setFailedCoverUrl(safeCover)}
              style={{
                width: '100%',
                maxHeight: '160px',
                objectFit: 'cover',
                borderRadius: tileRadius,
                border: `1px solid ${border}`,
              }}
            />
          </div>
        );

      default:
        return null;
    }
  };

  return (
    <div
      data-testid="admin-card-preview-root"
      style={{
        ...viewportBgStyle,
        padding: isDesktop ? '24px 20px' : '14px 12px',
        fontFamily: bodyFont,
        color: text,
      }}
    >
      <div
        className="admin-card-preview-shell"
        data-template={templateId}
        data-header-style={headerStyle}
        data-layout-structure={layoutStructure}
        data-button-style={buttonStyle}
        data-button-shape={buttonShape}
        style={{
          width: '100%',
          maxWidth: isDesktop ? '100%' : (layoutStructure === 'full_showcase' ? '440px' : '400px'),
          margin: '0 auto',
          background: surface,
          color: text,
          borderRadius: isDesktop ? '26px' : '22px',
          border: '1px solid rgba(255, 255, 255, 0.14)',
          overflow: 'hidden',
          boxShadow: '0 20px 48px -12px rgba(0, 0, 0, 0.45)',
        }}
      >
        {isVisible('business_profile') && (
          <header
            style={{
              ...headerStyleCss,
              padding: isDesktop ? '34px 28px 28px' : '26px 18px 22px',
              borderBottomLeftRadius: '20px',
              borderBottomRightRadius: '20px',
              position: 'relative',
              display: 'flex',
              flexDirection: isHorizontal ? (headerStyle === 'split_showcase' ? 'row-reverse' : 'row') : 'column',
              alignItems: 'center',
              justifyContent: headerStyle === 'split_showcase' ? 'space-between' : 'center',
              gap: isHorizontal ? '14px' : '0',
              textAlign: isHorizontal ? 'left' : 'center',
            }}
          >
            {/* Live Open Now Pill */}
            <div
              style={{
                position: 'absolute',
                top: isDesktop ? '16px' : '12px',
                right: isDesktop ? '18px' : '12px',
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
                background: 'rgba(22, 167, 101, 0.18)',
                border: '1px solid rgba(22, 167, 101, 0.4)',
                color: '#22c55e',
                fontSize: '11px',
                fontWeight: 700,
                padding: '4px 10px',
                borderRadius: '9999px',
              }}
            >
              <span style={{ width: 7, height: 7, borderRadius: '50%', background: '#16A765', boxShadow: '0 0 8px #16A765' }} />
              <span>Open Now</span>
            </div>

            {/* Logo / Avatar with Ring */}
            <div
              style={{
                width: isDesktop ? 84 : 74,
                height: isDesktop ? 84 : 74,
                borderRadius: '50%',
                padding: '3px',
                background: `linear-gradient(135deg, ${btnColor}, rgba(255, 255, 255, 0.35))`,
                boxShadow: '0 8px 24px rgba(0, 0, 0, 0.35)',
                marginTop: isHorizontal ? '0' : '6px',
                marginBottom: isHorizontal ? '0' : '12px',
                flexShrink: 0,
              }}
            >
              <div
                style={{
                  width: '100%',
                  height: '100%',
                  borderRadius: '50%',
                  background: effectiveLogo ? '#FFFFFF' : 'linear-gradient(135deg, #f97316 0%, #ea580c 100%)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  overflow: 'hidden',
                  fontWeight: 800,
                  fontSize: '22px',
                  color: '#FFFFFF',
                }}
              >
                {effectiveLogo ? (
                  <img
                    src={effectiveLogo}
                    alt={bizTitle}
                    onError={() => setFailedLogoUrl(safeLogo)}
                    style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                  />
                ) : initials}
              </div>
            </div>

            <div style={{ minWidth: 0, flex: isHorizontal ? 1 : undefined }}>
              <h3
                style={{
                  margin: '0 0 6px',
                  fontFamily: headingFont,
                  fontSize: headingSize,
                  fontWeight: 800,
                  lineHeight: 1.2,
                  letterSpacing: '-0.3px',
                  color: '#FFFFFF',
                }}
              >
                {bizTitle}
              </h3>
              {cardData?.category && (
                <div
                  style={{
                    display: 'inline-block',
                    background: hexToRgba(btnColor, 0.22),
                    border: `1px solid ${hexToRgba(btnColor, 0.45)}`,
                    color: '#f8fafc',
                    fontSize: '10.5px',
                    fontWeight: 700,
                    textTransform: 'uppercase',
                    letterSpacing: '0.6px',
                    padding: '3px 12px',
                    borderRadius: '9999px',
                    marginBottom: '8px',
                  }}
                >
                  {cardData.category}
                </div>
              )}
              {(cardData?.welcome_message || cardData?.tagline) && (
                <div style={{ fontSize: bodySize, color: 'rgba(255,255,255,0.9)', lineHeight: 1.45, maxWidth: '520px', margin: isHorizontal ? '0' : '0 auto' }}>
                  {cardData.welcome_message || cardData.tagline}
                </div>
              )}
              {cardData?.opening_hours && isVisible('business_hours') && (
                <div style={{ fontSize: '11.5px', color: 'rgba(255,255,255,0.75)', marginTop: '8px' }}>
                  🕒 {cardData.opening_hours}
                </div>
              )}
            </div>
          </header>
        )}

        <div
          style={{
            padding: isDesktop ? '24px 26px 28px' : '18px 14px 22px',
            display: isDesktop ? 'grid' : 'flex',
            gridTemplateColumns: isDesktop ? '1fr 1fr' : undefined,
            flexDirection: isDesktop ? undefined : 'column',
            gap: isDesktop ? '20px' : '18px',
            background: surface,
          }}
        >
          {sections.map((s) => renderSection(s.key))}
        </div>

        <footer
          style={{
            padding: '14px 16px 18px',
            textAlign: 'center',
            borderTop: `1px solid ${border}`,
            background: '#F8FAFC',
            fontSize: '11px',
            color: '#55708F',
          }}
        >
          Powered by <strong style={{ color: '#102D52' }}>Vajra Tech</strong>
        </footer>
      </div>
    </div>
  );
}
