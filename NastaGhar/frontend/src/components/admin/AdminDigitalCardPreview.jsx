import { resolveFontFamily, getContrastTextColor } from '../../templates/studioCatalog';
import { sanitizeAssetUrl, sanitizeExternalUrl, sanitizeHexColor } from '../../lib/appearancePresets';

function resolveBtnRadius(shape) {
  switch (String(shape || 'medium_rounded').toLowerCase()) {
    case 'small_rounded':
      return '6px';
    case 'pill':
      return '9999px';
    case 'medium_rounded':
    default:
      return '12px';
  }
}

export default function AdminDigitalCardPreview({ cardData, viewport = 'mobile' }) {
  const studio = cardData?.card_studio || {};
  const theme = studio.theme || {};
  const layout = studio.layout || {};
  const sections = Array.isArray(studio.sections) ? studio.sections : [];

  const templateId = studio.template_id || 'premium_minimal';
  const headerStyle = layout.header_style || 'centered_logo';
  const layoutStructure = layout.layout_structure || 'classic_card';
  const buttonStyle = layout.button_style || 'solid';
  const buttonShape = layout.button_shape || 'medium_rounded';

  const primary = sanitizeHexColor(theme.primary_color, '#174F3D');
  const secondary = sanitizeHexColor(theme.secondary_color, '#286A53');
  const bg = sanitizeHexColor(theme.background_color, '#F5F3EB');
  const surface = sanitizeHexColor(theme.card_surface_color, '#FFFFFF');
  const text = sanitizeHexColor(theme.text_color, '#26352F');
  const btnColor = sanitizeHexColor(theme.button_color || primary, primary);
  const border = sanitizeHexColor(theme.border_color, '#DDE4DE');

  const headingFont = resolveFontFamily(theme.heading_font_key || 'playfair_display');
  const bodyFont = resolveFontFamily(theme.body_font_key || 'inter');
  const headingSize = theme.heading_size === 'lg' ? '1.55rem' : theme.heading_size === 'sm' ? '1.15rem' : '1.35rem';
  const bodySize = theme.body_size === 'lg' ? '0.96rem' : theme.body_size === 'sm' ? '0.80rem' : '0.88rem';
  const btnRadius = resolveBtnRadius(buttonShape);

  const bizTitle = cardData?.display_name || cardData?.business_name || 'Business Name';
  const initials = bizTitle.split(' ').filter(Boolean).map((w) => w[0]).slice(0, 2).join('').toUpperCase() || 'VC';
  const safeLogo = sanitizeAssetUrl(cardData?.logo_path);
  const safeCover = sanitizeAssetUrl(cardData?.cover_image_path);

  const btnStyleObj = (() => {
    const base = {
      width: '100%',
      padding: '10px 14px',
      borderRadius: btnRadius,
      fontFamily: bodyFont,
      fontSize: bodySize,
      fontWeight: 700,
      cursor: 'default',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      gap: '6px',
    };
    if (buttonStyle === 'outline') {
      return { ...base, background: 'transparent', color: btnColor, border: `2px solid ${btnColor}` };
    }
    if (buttonStyle === 'soft') {
      return { ...base, background: `${btnColor}1F`, color: btnColor, border: `1px solid ${btnColor}55` };
    }
    if (buttonStyle === 'elevated') {
      return { ...base, background: btnColor, color: getContrastTextColor(btnColor), border: `1px solid ${btnColor}`, boxShadow: `0 10px 20px -4px ${btnColor}66` };
    }
    return { ...base, background: btnColor, color: getContrastTextColor(btnColor), border: `1px solid ${btnColor}` };
  })();

  const isVisible = (key) => {
    const found = sections.find((s) => s.key === key);
    return found ? found.visible !== false : true;
  };
  const labelFor = (key, fallback) => sections.find((s) => s.key === key)?.label || fallback;

  const docs = Array.isArray(cardData?.documents) ? cardData.documents : [];
  const menuDocs = docs.filter((d) => ['food_menu', 'menu', 'catalogue'].includes((d.document_type || '').toLowerCase()));
  const pdfDocs = docs.filter((d) => !['food_menu', 'menu', 'catalogue'].includes((d.document_type || '').toLowerCase()));
  const customLinks = (Array.isArray(cardData?.custom_links) ? cardData.custom_links : []).filter((l) => l?.visible !== false && l?.title);
  const socialLinks = [
    sanitizeExternalUrl(cardData?.instagram_url) && 'Instagram',
    sanitizeExternalUrl(cardData?.facebook_url) && 'Facebook',
    sanitizeExternalUrl(cardData?.youtube_url) && 'YouTube',
    sanitizeExternalUrl(cardData?.linkedin_url) && 'LinkedIn',
  ].filter(Boolean);

  const headerStyleCss = (() => {
    if (templateId === 'modern_gradient') {
      return { background: `linear-gradient(135deg, ${primary} 0%, ${secondary} 100%)`, color: '#FFFFFF' };
    }
    if (templateId === 'creative_showcase') {
      return { background: `linear-gradient(155deg, ${primary} 0%, ${secondary} 100%)`, color: '#FFFFFF', borderBottom: `3px solid ${secondary}` };
    }
    return { background: primary, color: getContrastTextColor(primary) };
  })();

  const isHorizontal = headerStyle === 'left_aligned' || headerStyle === 'split_showcase';

  const renderSection = (key) => {
    if (!isVisible(key)) return null;
    switch (key) {
      case 'about_business':
        if (!cardData?.description) return null;
        return (
          <div key={key} data-section={key} style={{ padding: '10px 12px', borderRadius: btnRadius, border: `1px solid ${border}`, background: surface }}>
            <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em', opacity: 0.7, marginBottom: '4px' }}>{labelFor(key, 'About Business')}</div>
            <div style={{ fontSize: bodySize, lineHeight: 1.45 }}>{cardData.description}</div>
          </div>
        );
      case 'contact_info':
        if (!cardData?.phone_number && !cardData?.email && !cardData?.website_url) return null;
        return (
          <div key={key} data-section={key} style={{ padding: '10px 12px', borderRadius: btnRadius, border: `1px solid ${border}`, background: surface }}>
            <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em', opacity: 0.7, marginBottom: '6px' }}>{labelFor(key, 'Contact Information')}</div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(110px, 1fr))', gap: '6px', fontSize: '12px' }}>
              {cardData?.phone_number && <div style={{ padding: '6px 8px', borderRadius: '8px', border: `1px solid ${border}` }}>📞 {cardData.phone_number}</div>}
              {cardData?.email && <div style={{ padding: '6px 8px', borderRadius: '8px', border: `1px solid ${border}`, overflow: 'hidden', textOverflow: 'ellipsis' }}>✉️ {cardData.email}</div>}
              {cardData?.website_url && <div style={{ padding: '6px 8px', borderRadius: '8px', border: `1px solid ${border}`, overflow: 'hidden', textOverflow: 'ellipsis' }}>🌐 Website</div>}
            </div>
          </div>
        );
      case 'whatsapp_contact':
        if (!cardData?.whatsapp_url && !cardData?.whatsapp_group_url) return null;
        return (
          <div key={key} data-section={key} style={{ padding: '10px 12px', borderRadius: btnRadius, border: `1px solid ${border}`, background: surface }}>
            <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em', opacity: 0.7, marginBottom: '6px' }}>{labelFor(key, 'WhatsApp Contact')}</div>
            <div style={{ fontSize: '12.5px', fontWeight: 600 }}>💬 Chat on WhatsApp</div>
          </div>
        );
      case 'social_links':
        if (socialLinks.length === 0) return null;
        return (
          <div key={key} data-section={key} style={{ padding: '10px 12px', borderRadius: btnRadius, border: `1px solid ${border}`, background: surface }}>
            <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em', opacity: 0.7, marginBottom: '6px' }}>{labelFor(key, 'Connect with us')}</div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
              {socialLinks.map((s) => (
                <span key={s} style={{ padding: '5px 10px', borderRadius: btnRadius, border: `1px solid ${border}`, fontSize: '12px', fontWeight: 600 }}>{s}</span>
              ))}
            </div>
          </div>
        );
      case 'featured_links':
        if (customLinks.length === 0 && !cardData?.google_review_url) return null;
        return (
          <div key={key} data-section={key} style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
            <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em', opacity: 0.7 }}>{labelFor(key, 'Featured Links')}</div>
            {customLinks.map((l, i) => (
              <div key={i} style={{ padding: '8px 12px', borderRadius: btnRadius, border: `1px solid ${border}`, background: surface, fontSize: '12.5px', fontWeight: 600, display: 'flex', justifyContent: 'space-between' }}>
                <span>{l.title}</span><span>↗</span>
              </div>
            ))}
          </div>
        );
      case 'location_map':
        if (!cardData?.address && !cardData?.map_url) return null;
        return (
          <div key={key} data-section={key} style={{ padding: '10px 12px', borderRadius: btnRadius, border: `1px solid ${border}`, background: surface }}>
            <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em', opacity: 0.7, marginBottom: '4px' }}>{labelFor(key, 'Find Us')}</div>
            {cardData?.address && <div style={{ fontSize: '12px', marginBottom: '6px' }}>📍 {cardData.address}</div>}
          </div>
        );
      case 'pdf_documents':
        if (pdfDocs.length === 0) return null;
        return (
          <div key={key} data-section={key} style={{ padding: '10px 12px', borderRadius: btnRadius, border: `1px solid ${border}`, background: surface, fontSize: '12.5px', fontWeight: 600 }}>
            📄 {labelFor(key, 'PDF Documents')} ({pdfDocs.length})
          </div>
        );
      case 'menus_catalogues':
        if (menuDocs.length === 0) return null;
        return (
          <div key={key} data-section={key} style={{ padding: '10px 12px', borderRadius: btnRadius, border: `1px solid ${border}`, background: surface, fontSize: '12.5px', fontWeight: 600 }}>
            📖 {labelFor(key, 'Menus & Catalogues')} ({menuDocs.length})
          </div>
        );
      case 'gallery_images':
        if (!safeCover) return null;
        return (
          <div key={key} data-section={key}>
            <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em', opacity: 0.7, marginBottom: '4px' }}>{labelFor(key, 'Gallery')}</div>
            <img src={safeCover} alt={`${bizTitle} gallery`} style={{ width: '100%', maxHeight: '140px', objectFit: 'cover', borderRadius: btnRadius, border: `1px solid ${border}` }} />
          </div>
        );
      case 'download_vcard':
        return (
          <button key={key} type="button" data-section={key} style={btnStyleObj}>
            {labelFor(key, 'Save Contact')}
          </button>
        );
      default:
        return null;
    }
  };

  return (
    <div
      data-testid="admin-card-preview-root"
      style={{
        background: bg,
        padding: viewport === 'mobile' ? '12px' : '20px',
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
          maxWidth: layoutStructure === 'full_showcase' ? '480px' : '400px',
          margin: '0 auto',
          background: surface,
          color: text,
          borderRadius: '18px',
          border: `1px solid ${border}`,
          overflow: 'hidden',
          boxShadow: '0 8px 24px rgba(15, 23, 42, 0.08)',
        }}
      >
        {isVisible('business_profile') && (
          <div
            style={{
              ...headerStyleCss,
              padding: headerStyle === 'banner_header' ? '30px 18px 22px' : '20px 18px',
              display: isHorizontal ? 'flex' : 'block',
              alignItems: 'center',
              justifyContent: headerStyle === 'split_showcase' ? 'space-between' : 'flex-start',
              flexDirection: headerStyle === 'split_showcase' ? 'row-reverse' : 'row',
              gap: '12px',
              textAlign: isHorizontal ? 'left' : 'center',
            }}
          >
            <div
              style={{
                width: 56,
                height: 56,
                borderRadius: '50%',
                margin: isHorizontal ? '0' : '0 auto 10px',
                background: 'rgba(255,255,255,0.18)',
                border: '2px solid rgba(255,255,255,0.55)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontWeight: 800,
                fontSize: '18px',
                overflow: 'hidden',
                flexShrink: 0,
              }}
            >
              {safeLogo ? <img src={safeLogo} alt={bizTitle} style={{ width: '100%', height: '100%', objectFit: 'cover' }} /> : initials}
            </div>
            <div style={{ minWidth: 0, flex: 1 }}>
              <h3 style={{ margin: 0, fontFamily: headingFont, fontSize: headingSize, fontWeight: 700, lineHeight: 1.2 }}>{bizTitle}</h3>
              {cardData?.category && (
                <div style={{ fontSize: '11px', fontWeight: 700, opacity: 0.85, marginTop: '3px', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                  {cardData.category}
                </div>
              )}
              {(cardData?.tagline || cardData?.welcome_message) && (
                <div style={{ fontSize: bodySize, opacity: 0.9, marginTop: '4px' }}>{cardData.tagline || cardData.welcome_message}</div>
              )}
              {cardData?.opening_hours && isVisible('business_hours') && (
                <div style={{ fontSize: '11.5px', opacity: 0.85, marginTop: '5px' }}>🕒 {cardData.opening_hours}</div>
              )}
            </div>
          </div>
        )}

        <div style={{ padding: layoutStructure === 'compact_minimal' ? '12px' : '16px', display: 'flex', flexDirection: 'column', gap: layoutStructure === 'compact_minimal' ? '8px' : '12px' }}>
          {sections.map((s) => renderSection(s.key))}
          <div style={{ textAlign: 'center', fontSize: '11px', opacity: 0.6, paddingTop: '4px' }}>
            Powered by <strong>Vajra Tech</strong>
          </div>
        </div>
      </div>
    </div>
  );
}
