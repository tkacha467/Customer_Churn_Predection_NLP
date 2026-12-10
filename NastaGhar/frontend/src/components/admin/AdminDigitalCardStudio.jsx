import { useState, useEffect, useCallback, useMemo } from 'react';
import { apiFetch } from '../../lib/api';
import AdminDigitalCardPreview from './AdminDigitalCardPreview';
import BusinessLogoUploader from './BusinessLogoUploader';
import {
  AdminCard,
  AdminButton,
  AdminInput,
  AdminNotification,
} from './common';
import {
  SaveIcon,
  CheckIcon,
  ResetIcon,
  ExternalLinkIcon,
  PlusIcon,
} from '../portal/PortalIcons';
import '../portal/UnifiedPortal.css';

const DEFAULT_SECTIONS = [
  { key: 'business_profile', label: 'Business Profile', visible: true },
  { key: 'about_business', label: 'About Business', visible: true },
  { key: 'contact_info', label: 'Contact Information', visible: true },
  { key: 'whatsapp_contact', label: 'WhatsApp Contact', visible: true },
  { key: 'social_links', label: 'Connect with us', visible: true },
  { key: 'featured_links', label: 'Featured Links', visible: true },
  { key: 'location_map', label: 'Find Us', visible: true },
  { key: 'business_hours', label: 'Business Hours', visible: true },
  { key: 'pdf_documents', label: 'Documents & Files', visible: true },
  { key: 'menus_catalogues', label: 'Menus & Catalogues', visible: true },
  { key: 'gallery_images', label: 'Gallery', visible: true },
  { key: 'download_vcard', label: 'Save Contact', visible: true },
];

export default function AdminDigitalCardStudio({
  tenants = [],
  selectedBusinessId = '',
  onChangeBusinessId,
  onOpenCardPreview,
}) {
  const activeClientList = useMemo(() => {
    const eligible = tenants.filter(
      (t) => !t.entitlements || t.entitlements.includes('digital_card')
    );
    return eligible.length > 0 ? eligible : tenants;
  }, [tenants]);

  const businessId =
    selectedBusinessId ||
    activeClientList[0]?.id ||
    tenants[0]?.id ||
    'default_business';

  const [templates, setTemplates] = useState([]);
  const [designOptions, setDesignOptions] = useState({
    fonts: [],
    heading_sizes: [],
    body_sizes: [],
    header_styles: [],
    layout_structures: [],
    button_styles: [],
    button_shapes: [],
    presets: [],
  });
  const [documents, setDocuments] = useState([]);
  const [isPublished, setIsPublished] = useState(false);
  const [hasUnpublishedChanges, setHasUnpublishedChanges] = useState(false);

  // Business Info & Links
  const [profileForm, setProfileForm] = useState({
    display_name: '',
    category: '',
    description: '',
    tagline: '',
    welcome_message: '',
    opening_hours: '',
    email: '',
    phone_number: '',
    website_url: '',
    address: '',
    map_url: '',
    whatsapp_url: '',
    whatsapp_group_url: '',
    instagram_url: '',
    facebook_url: '',
    youtube_url: '',
    linkedin_url: '',
    logo_path: '',
    cover_image_path: '',
    primary_accent: '#078BFF',
    background_preset: 'default_navy',
    overlay_opacity: 0.75,
    show_review_button: true,
    google_review_url: '',
  });
  const [customLinks, setCustomLinks] = useState([]);

  // Card Studio Design Config
  const [templateId, setTemplateId] = useState('premium_minimal');
  const [theme, setTheme] = useState({
    primary_color: '#0B1F43',
    secondary_color: '#153359',
    background_color: '#0C1524',
    card_surface_color: '#FFFFFF',
    text_color: '#0F172A',
    button_color: '#078BFF',
    border_color: '#E2E8F0',
    heading_font_key: 'inter',
    body_font_key: 'inter',
    heading_size: 'md',
    body_size: 'md',
  });
  const [layout, setLayout] = useState({
    header_style: 'centered_logo',
    layout_structure: 'modern_profile',
    button_style: 'solid',
    button_shape: 'medium_rounded',
  });
  const [sections, setSections] = useState(DEFAULT_SECTIONS);
  const [dragSectionIdx, setDragSectionIdx] = useState(null);

  // Preview & Actions
  const [previewViewport, setPreviewViewport] = useState('mobile');
  const [isLoading, setIsLoading] = useState(false);
  const [isSavingDraft, setIsSavingDraft] = useState(false);
  const [isPublishing, setIsPublishing] = useState(false);
  const [isResetting, setIsResetting] = useState(false);
  const [confirmAction, setConfirmAction] = useState(null); // 'publish' | 'reset' | null
  const [notice, setNotice] = useState({ type: '', text: '' });

  const hydrateState = useCallback((data) => {
    if (!data) return;
    setTemplates(Array.isArray(data.templates) ? data.templates : []);
    if (data.design_options) setDesignOptions(data.design_options);
    setDocuments(Array.isArray(data.documents) ? data.documents : []);
    setIsPublished(Boolean(data.is_published));
    setHasUnpublishedChanges(Boolean(data.has_unpublished_changes));

    const p = data.profile || {};
    setProfileForm({
      display_name: p.display_name || data.business_name || '',
      category: p.category || data.category || '',
      description: p.description || '',
      tagline: p.tagline || '',
      welcome_message: p.welcome_message || '',
      opening_hours: p.opening_hours || '',
      email: p.email || '',
      phone_number: p.phone_number || '',
      website_url: p.website_url || '',
      address: p.address || '',
      map_url: p.map_url || '',
      whatsapp_url: p.whatsapp_url || '',
      whatsapp_group_url: p.whatsapp_group_url || '',
      instagram_url: p.instagram_url || '',
      facebook_url: p.facebook_url || '',
      youtube_url: p.youtube_url || '',
      linkedin_url: p.linkedin_url || '',
      logo_path: p.logo_path || '',
      cover_image_path: p.cover_image_path || '',
      primary_accent: p.primary_accent || '#078BFF',
      background_preset: p.background_preset || 'default_navy',
      overlay_opacity: typeof p.overlay_opacity === 'number' ? p.overlay_opacity : 0.75,
      show_review_button: p.show_review_button !== false,
      google_review_url: p.google_review_url || '',
    });
    setCustomLinks(Array.isArray(p.custom_links) ? p.custom_links : []);

    const cfg = data.draft_config || {};
    setTemplateId(cfg.template_id || 'premium_minimal');
    if (cfg.theme) setTheme((prev) => ({ ...prev, ...cfg.theme }));
    if (cfg.layout) setLayout((prev) => ({ ...prev, ...cfg.layout }));
    if (Array.isArray(cfg.sections) && cfg.sections.length > 0) {
      setSections(cfg.sections);
    } else {
      setSections(DEFAULT_SECTIONS);
    }
  }, []);

  const loadCardStudio = useCallback(async () => {
    if (!businessId) return;
    setIsLoading(true);
    setNotice({ type: '', text: '' });
    try {
      const res = await apiFetch(`/api/platform/businesses/${encodeURIComponent(businessId)}/card-studio`);
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'Could not load Digital Card Studio.');
      hydrateState(data);
    } catch (err) {
      setNotice({ type: 'error', text: err.message || 'Failed loading Digital Card Studio.' });
    } finally {
      setIsLoading(false);
    }
  }, [businessId, hydrateState]);

  useEffect(() => {
    loadCardStudio();
  }, [loadCardStudio]);

  const buildPayload = () => ({
    profile: {
      ...profileForm,
      custom_links: customLinks.filter((l) => l.title?.trim() && l.url?.trim()),
    },
    studio_config: {
      template_id: templateId,
      theme,
      layout,
      sections,
    },
  });

  const handleSaveDraft = async () => {
    if (isSavingDraft) return;
    setIsSavingDraft(true);
    setNotice({ type: '', text: '' });
    try {
      const res = await apiFetch(`/api/platform/businesses/${encodeURIComponent(businessId)}/card-studio/draft`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(buildPayload()),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'Could not save Digital Card draft.');
      hydrateState(data);
      setNotice({ type: 'success', text: `Draft saved for ${profileForm.display_name || businessId}. Public card remains unchanged until published.` });
    } catch (err) {
      setNotice({ type: 'error', text: err.message || 'Failed saving draft.' });
    } finally {
      setIsSavingDraft(false);
    }
  };

  const handlePublish = async () => {
    if (isPublishing) return;
    setIsPublishing(true);
    setConfirmAction(null);
    setNotice({ type: '', text: '' });
    try {
      const res = await apiFetch(`/api/platform/businesses/${encodeURIComponent(businessId)}/card-studio/publish`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(buildPayload()),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'Could not publish Digital Card.');
      hydrateState(data);
      setNotice({ type: 'success', text: `Digital Card design published live for ${profileForm.display_name || businessId}!` });
    } catch (err) {
      setNotice({ type: 'error', text: err.message || 'Failed publishing Digital Card.' });
    } finally {
      setIsPublishing(false);
    }
  };

  const handleRestoreDefaults = async () => {
    if (isResetting) return;
    setIsResetting(true);
    setConfirmAction(null);
    setNotice({ type: '', text: '' });
    try {
      const res = await apiFetch(`/api/platform/businesses/${encodeURIComponent(businessId)}/card-studio/reset-default`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ template_id: templateId }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'Could not restore defaults.');
      hydrateState(data);
      setNotice({ type: 'success', text: 'Default Digital Card styling restored to draft. Business info, links, and documents preserved.' });
    } catch (err) {
      setNotice({ type: 'error', text: err.message || 'Failed restoring defaults.' });
    } finally {
      setIsResetting(false);
    }
  };

  const updateProfileField = (field, val) => {
    setProfileForm((prev) => ({ ...prev, [field]: val }));
    setHasUnpublishedChanges(true);
  };

  const moveSection = (idx, dir) => {
    const nextIdx = idx + dir;
    if (nextIdx < 0 || nextIdx >= sections.length) return;
    setSections((prev) => {
      const copy = [...prev];
      const [item] = copy.splice(idx, 1);
      copy.splice(nextIdx, 0, item);
      return copy;
    });
    setHasUnpublishedChanges(true);
  };

  const livePreviewData = useMemo(() => ({
    tenant_id: businessId,
    business_name: profileForm.display_name || businessId,
    ...profileForm,
    primary_accent: theme.button_color || profileForm.primary_accent || '#078BFF',
    background_preset: profileForm.background_preset || 'default_navy',
    overlay_opacity: profileForm.overlay_opacity ?? 0.75,
    custom_links: customLinks,
    documents: documents.filter((d) => d.is_published !== false),
    card_studio: {
      template_id: templateId,
      theme,
      layout,
      sections,
    },
  }), [businessId, profileForm, theme, layout, sections, customLinks, documents]);

  return (
    <div className="vajra-studio-shell" data-testid="digital-card-studio-root">
      {notice.text && (
        <AdminNotification
          type={notice.type || 'info'}
          message={notice.text}
          onDismiss={() => setNotice({ type: '', text: '' })}
        />
      )}

      {/* Top Sticky Action Header */}
      <div className="admin-table-header-row" style={{ marginBottom: '16px' }}>
        <div>
          <h2 style={{ margin: 0, fontSize: '20px', fontWeight: 700, color: '#26352F' }}>
            Product B — Digital Card Studio
          </h2>
          <p style={{ margin: '2px 0 0', fontSize: '14px', color: '#718078' }}>
            Configure design templates, colors, typography, sections, links, and live Digital Business Card presentation.
          </p>
        </div>

        <div className="admin-top-actions">
          <AdminButton
            type="button"
            variant="outline"
            size="sm"
            onClick={() => setConfirmAction('reset')}
            disabled={isResetting || isLoading}
            icon={<ResetIcon size={14} />}
            data-testid="card-studio-restore-btn"
          >
            {isResetting ? 'Restoring…' : 'Restore Default Settings'}
          </AdminButton>
          <AdminButton
            type="button"
            variant="secondary"
            size="sm"
            onClick={handleSaveDraft}
            disabled={isSavingDraft || isLoading}
            icon={<SaveIcon size={14} />}
            data-testid="card-studio-save-draft-btn"
          >
            {isSavingDraft ? 'Saving…' : 'Save Draft'}
          </AdminButton>
          <AdminButton
            type="button"
            variant="primary"
            size="sm"
            onClick={handlePublish}
            disabled={isPublishing || isLoading}
            icon={<CheckIcon size={14} />}
            data-testid="card-studio-publish-btn"
          >
            {isPublishing ? 'Publishing…' : 'Publish Design'}
          </AdminButton>
        </div>
      </div>

      {/* Two-Column Studio Workspace */}
      <div className={`vajra-studio-workspace ${previewViewport === 'desktop' ? 'vajra-studio-workspace--desktop' : ''}`}>
        {/* LEFT COLUMN: Configuration Panels */}
        <div className="vajra-studio-config-col">
          {/* 1. Select Client Profile */}
          <AdminCard
            title="1. Select Client Profile"
            subtitle="Choose the tenant whose Digital Business Card you are customizing."
            actions={
              <span className={`status-pill ${isPublished ? 'status-active' : 'status-suspended'}`}>
                {isPublished ? (hasUnpublishedChanges ? 'Published (Draft Pending)' : 'Published') : 'Draft Only'}
              </span>
            }
          >
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'flex-end' }}>
              <div className="vajra-form-group" style={{ flex: '1 1 240px', marginBottom: 0 }}>
                <label className="vajra-form-label" htmlFor="card-studio-client-select">Client Tenant</label>
                <select
                  id="card-studio-client-select"
                  data-testid="card-studio-client-select"
                  className="vajra-select"
                  value={businessId}
                  onChange={(e) => onChangeBusinessId?.(e.target.value)}
                >
                  {activeClientList.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.business_name} ({t.id})
                    </option>
                  ))}
                </select>
              </div>
              <AdminButton
                type="button"
                variant="secondary"
                size="sm"
                icon={<ExternalLinkIcon size={14} />}
                onClick={() => onOpenCardPreview?.(businessId)}
              >
                Open Public Digital Card
              </AdminButton>
            </div>
          </AdminCard>

          {/* 2. Business Information */}
          <AdminCard title="2. Business Information" subtitle="Canonical business profile details for this Digital Card.">
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '12px' }}>
              <AdminInput label="Business Name" value={profileForm.display_name} onChange={(e) => updateProfileField('display_name', e.target.value)} />
              <AdminInput label="Business Category" value={profileForm.category} onChange={(e) => updateProfileField('category', e.target.value)} />
              <AdminInput label="Tagline" value={profileForm.tagline} onChange={(e) => updateProfileField('tagline', e.target.value)} />
              <AdminInput label="Opening Hours" value={profileForm.opening_hours} onChange={(e) => updateProfileField('opening_hours', e.target.value)} placeholder="Mon–Sun 9:00 AM – 10:00 PM" />
              <AdminInput label="Contact Number" value={profileForm.phone_number} onChange={(e) => updateProfileField('phone_number', e.target.value)} />
              <AdminInput label="Email" type="email" value={profileForm.email} onChange={(e) => updateProfileField('email', e.target.value)} />
              <AdminInput label="Business Address" value={profileForm.address} onChange={(e) => updateProfileField('address', e.target.value)} />
              <BusinessLogoUploader
                businessId={businessId}
                logoUrl={profileForm.logo_path}
                onLogoUpdated={(nextUrl) => updateProfileField('logo_path', nextUrl)}
              />
            </div>
            <div className="vajra-form-group" style={{ marginTop: '12px', marginBottom: 0 }}>
              <label className="vajra-form-label" htmlFor="card-studio-desc">Business Description</label>
              <textarea
                id="card-studio-desc"
                rows={2}
                className="admin-input"
                value={profileForm.description}
                onChange={(e) => updateProfileField('description', e.target.value)}
                style={{ width: '100%', resize: 'vertical' }}
              />
            </div>
          </AdminCard>

          {/* 3. Assign Design Template */}
          <AdminCard title="3. Assign Design Template" subtitle="Choose a distinct Product B visual architecture.">
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '12px' }}>
              {templates.map((tpl) => {
                const isSelected = templateId === tpl.id;
                return (
                  <button
                    key={tpl.id}
                    type="button"
                    data-testid={`card-template-${tpl.id}`}
                    onClick={() => {
                      setTemplateId(tpl.id);
                      if (tpl.theme) setTheme((prev) => ({ ...prev, ...tpl.theme }));
                      if (tpl.layout) setLayout((prev) => ({ ...prev, ...tpl.layout }));
                      setProfileForm((prev) => ({
                        ...prev,
                        background_preset: 'default_navy',
                        primary_accent: tpl.theme?.button_color || tpl.theme?.primary_color || prev.primary_accent,
                      }));
                      setHasUnpublishedChanges(true);
                    }}
                    style={{
                      textAlign: 'left',
                      padding: '12px',
                      borderRadius: '10px',
                      border: isSelected ? '2px solid #174F3D' : '1px solid #DDE4DE',
                      backgroundColor: isSelected ? '#E7F3ED' : '#FFFFFF',
                      cursor: 'pointer',
                    }}
                  >
                    <div style={{ display: 'flex', gap: '4px', marginBottom: '8px' }}>
                      <span style={{ width: 14, height: 14, borderRadius: 4, backgroundColor: tpl.theme?.primary_color }} />
                      <span style={{ width: 14, height: 14, borderRadius: 4, backgroundColor: tpl.theme?.secondary_color }} />
                      <span style={{ width: 14, height: 14, borderRadius: 4, backgroundColor: tpl.theme?.background_color, border: '1px solid #DDE4DE' }} />
                    </div>
                    <div style={{ fontWeight: 700, fontSize: '14.5px', color: '#26352F' }}>{tpl.name}</div>
                    <div style={{ fontSize: '13px', color: '#718078', marginTop: '4px', lineHeight: 1.4 }}>{tpl.subtitle}</div>
                  </button>
                );
              })}
            </div>
          </AdminCard>

          {/* 4. Customize Appearance */}
          <AdminCard title="4. Customize Appearance" subtitle="Colors, presets, typography, header, layout, and button styling.">
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              {/* 7 Color Pickers */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(145px, 1fr))', gap: '10px' }}>
                {[
                  { key: 'primary_color', label: 'Primary Color', testid: 'card-color-primary' },
                  { key: 'secondary_color', label: 'Secondary Color', testid: 'card-color-secondary' },
                  { key: 'background_color', label: 'Background Color', testid: 'card-color-bg' },
                  { key: 'card_surface_color', label: 'Card Surface', testid: 'card-color-surface' },
                  { key: 'text_color', label: 'Text Color', testid: 'card-color-text' },
                  { key: 'button_color', label: 'Button Color', testid: 'card-color-button' },
                  { key: 'border_color', label: 'Border Color', testid: 'card-color-border' },
                ].map((c) => (
                  <label key={c.key} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '7px 9px', borderRadius: '8px', border: '1px solid #DDE4DE', background: '#FFFFFF', cursor: 'pointer' }}>
                    <input
                      type="color"
                      data-testid={c.testid}
                      value={theme[c.key] || '#174F3D'}
                      onChange={(e) => {
                        const val = e.target.value;
                        setTheme((prev) => ({ ...prev, [c.key]: val }));
                        if (c.key === 'primary_color' || c.key === 'secondary_color') {
                          setProfileForm((prev) => ({ ...prev, background_preset: 'default_navy' }));
                        } else if (c.key === 'button_color') {
                          setProfileForm((prev) => ({ ...prev, primary_accent: val }));
                        }
                        setHasUnpublishedChanges(true);
                      }}
                      style={{ width: 28, height: 28, border: 'none', padding: 0, background: 'none', cursor: 'pointer' }}
                    />
                    <div>
                      <div style={{ fontSize: '13px', fontWeight: 700, color: '#26352F' }}>{c.label}</div>
                      <div style={{ fontSize: '12px', color: '#718078', fontFamily: 'monospace' }}>{theme[c.key]}</div>
                    </div>
                  </label>
                ))}
              </div>

              {/* 6 Curated Presets */}
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                {(designOptions.presets || []).map((p) => (
                  <button
                    key={p.name}
                    type="button"
                    onClick={() => {
                      setTheme((prev) => ({
                        ...prev,
                        primary_color: p.primary,
                        secondary_color: p.secondary,
                        background_color: p.bg,
                        card_surface_color: p.surface,
                        text_color: p.text,
                        button_color: p.button,
                        border_color: p.border,
                      }));
                      setProfileForm((prev) => ({
                        ...prev,
                        background_preset: 'default_navy',
                        primary_accent: p.button || p.primary,
                      }));
                      setHasUnpublishedChanges(true);
                    }}
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: '6px',
                      padding: '6px 10px',
                      borderRadius: '9px',
                      border: '1px solid #DDE4DE',
                      backgroundColor: '#FFFFFF',
                      fontSize: '13.5px',
                      fontWeight: 600,
                      color: '#26352F',
                      cursor: 'pointer',
                    }}
                  >
                    <span style={{ width: 10, height: 10, borderRadius: '50%', backgroundColor: p.primary }} />
                    <span>{p.name}</span>
                  </button>
                ))}
              </div>

              {/* Typography, Header, Layout, Buttons */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(185px, 1fr))', gap: '12px' }}>
                <div className="vajra-form-group">
                  <label className="vajra-form-label" htmlFor="card-heading-font">Heading Font</label>
                  <select id="card-heading-font" className="vajra-select" value={theme.heading_font_key} onChange={(e) => { setTheme((p) => ({ ...p, heading_font_key: e.target.value })); setHasUnpublishedChanges(true); }}>
                    {(designOptions.fonts || []).map((f) => <option key={f.key} value={f.key}>{f.label}</option>)}
                  </select>
                </div>
                <div className="vajra-form-group">
                  <label className="vajra-form-label" htmlFor="card-body-font">Body Font</label>
                  <select id="card-body-font" className="vajra-select" value={theme.body_font_key} onChange={(e) => { setTheme((p) => ({ ...p, body_font_key: e.target.value })); setHasUnpublishedChanges(true); }}>
                    {(designOptions.fonts || []).map((f) => <option key={f.key} value={f.key}>{f.label}</option>)}
                  </select>
                </div>
                <div className="vajra-form-group">
                  <label className="vajra-form-label" htmlFor="card-heading-size">Heading Size</label>
                  <select id="card-heading-size" className="vajra-select" value={theme.heading_size} onChange={(e) => { setTheme((p) => ({ ...p, heading_size: e.target.value })); setHasUnpublishedChanges(true); }}>
                    {(designOptions.heading_sizes || []).map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
                  </select>
                </div>
                <div className="vajra-form-group">
                  <label className="vajra-form-label" htmlFor="card-body-size">Body Size</label>
                  <select id="card-body-size" className="vajra-select" value={theme.body_size} onChange={(e) => { setTheme((p) => ({ ...p, body_size: e.target.value })); setHasUnpublishedChanges(true); }}>
                    {(designOptions.body_sizes || []).map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
                  </select>
                </div>
                <div className="vajra-form-group">
                  <label className="vajra-form-label" htmlFor="card-header-style">Header Style</label>
                  <select id="card-header-style" className="vajra-select" value={layout.header_style} onChange={(e) => { setLayout((p) => ({ ...p, header_style: e.target.value })); setHasUnpublishedChanges(true); }}>
                    {(designOptions.header_styles || []).map((h) => <option key={h.key} value={h.key}>{h.label}</option>)}
                  </select>
                </div>
                <div className="vajra-form-group">
                  <label className="vajra-form-label" htmlFor="card-layout-structure">Layout Structure</label>
                  <select id="card-layout-structure" className="vajra-select" value={layout.layout_structure} onChange={(e) => { setLayout((p) => ({ ...p, layout_structure: e.target.value })); setHasUnpublishedChanges(true); }}>
                    {(designOptions.layout_structures || []).map((l) => <option key={l.key} value={l.key}>{l.label}</option>)}
                  </select>
                </div>
                <div className="vajra-form-group">
                  <label className="vajra-form-label" htmlFor="card-button-style">Button Style</label>
                  <select id="card-button-style" className="vajra-select" value={layout.button_style} onChange={(e) => { setLayout((p) => ({ ...p, button_style: e.target.value })); setHasUnpublishedChanges(true); }}>
                    {(designOptions.button_styles || []).map((b) => <option key={b.key} value={b.key}>{b.label}</option>)}
                  </select>
                </div>
                <div className="vajra-form-group">
                  <label className="vajra-form-label" htmlFor="card-button-shape">Button Shape</label>
                  <select id="card-button-shape" className="vajra-select" value={layout.button_shape} onChange={(e) => { setLayout((p) => ({ ...p, button_shape: e.target.value })); setHasUnpublishedChanges(true); }}>
                    {(designOptions.button_shapes || []).map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
                  </select>
                </div>
              </div>
            </div>
          </AdminCard>

          {/* 5. Configure Digital Card Sections */}
          <AdminCard title="5. Configure Digital Card Sections" subtitle="Show/hide sections, drag-and-drop or reorder, and customize section titles.">
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
              {sections.map((sec, idx) => (
                <div
                  key={sec.key}
                  draggable
                  onDragStart={() => setDragSectionIdx(idx)}
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={() => {
                    if (dragSectionIdx !== null && dragSectionIdx !== idx) {
                      setSections((prev) => {
                        const copy = [...prev];
                        const [moved] = copy.splice(dragSectionIdx, 1);
                        copy.splice(idx, 0, moved);
                        return copy;
                      });
                      setHasUnpublishedChanges(true);
                    }
                    setDragSectionIdx(null);
                  }}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '10px',
                    padding: '8px 10px',
                    borderRadius: '9px',
                    border: '1px solid #DDE4DE',
                    backgroundColor: sec.visible ? '#FFFFFF' : '#F5F3EB',
                  }}
                >
                  <span style={{ cursor: 'grab', color: '#718078', fontSize: '14px' }} aria-hidden="true">⋮⋮</span>
                  <input
                    type="checkbox"
                    checked={sec.visible !== false}
                    data-testid={`section-toggle-${sec.key}`}
                    onChange={(e) => {
                      const checked = e.target.checked;
                      setSections((prev) => prev.map((s) => (s.key === sec.key ? { ...s, visible: checked } : s)));
                      setHasUnpublishedChanges(true);
                    }}
                  />
                  <input
                    type="text"
                    value={sec.label}
                    aria-label={`${sec.key} section title`}
                    onChange={(e) => {
                      const val = e.target.value;
                      setSections((prev) => prev.map((s) => (s.key === sec.key ? { ...s, label: val } : s)));
                      setHasUnpublishedChanges(true);
                    }}
                    className="admin-input"
                    style={{ flex: 1, minWidth: '120px', padding: '5px 8px', fontSize: '14px' }}
                  />
                  <button type="button" className="vajra-btn vajra-btn-sm vajra-btn-secondary" data-testid={`section-up-${sec.key}`} disabled={idx === 0} onClick={() => moveSection(idx, -1)}>↑</button>
                  <button type="button" className="vajra-btn vajra-btn-sm vajra-btn-secondary" data-testid={`section-down-${sec.key}`} disabled={idx === sections.length - 1} onClick={() => moveSection(idx, 1)}>↓</button>
                </div>
              ))}
            </div>
          </AdminCard>

          {/* 6. Social Media & Featured Links */}
          <AdminCard title="6. Social Media & Featured Links" subtitle="Configure social channels and custom featured links.">
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '12px' }}>
              <AdminInput label="Instagram URL" value={profileForm.instagram_url} onChange={(e) => updateProfileField('instagram_url', e.target.value)} />
              <AdminInput label="Facebook URL" value={profileForm.facebook_url} onChange={(e) => updateProfileField('facebook_url', e.target.value)} />
              <AdminInput label="YouTube URL" value={profileForm.youtube_url} onChange={(e) => updateProfileField('youtube_url', e.target.value)} />
              <AdminInput label="LinkedIn URL" value={profileForm.linkedin_url} onChange={(e) => updateProfileField('linkedin_url', e.target.value)} />
              <AdminInput label="WhatsApp URL" value={profileForm.whatsapp_url} onChange={(e) => updateProfileField('whatsapp_url', e.target.value)} />
              <AdminInput label="Website URL" value={profileForm.website_url} onChange={(e) => updateProfileField('website_url', e.target.value)} />
              <AdminInput label="Google Maps URL" value={profileForm.map_url} onChange={(e) => updateProfileField('map_url', e.target.value)} />
            </div>

            <div style={{ marginTop: '14px', display: 'flex', flexDirection: 'column', gap: '8px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span className="vajra-form-label" style={{ margin: 0 }}>Featured Custom Links</span>
                <AdminButton
                  type="button"
                  variant="secondary"
                  size="sm"
                  icon={<PlusIcon size={13} />}
                  onClick={() => {
                    setCustomLinks((prev) => [...prev, { title: '', url: '', icon: 'link', visible: true }]);
                    setHasUnpublishedChanges(true);
                  }}
                >
                  Add Link
                </AdminButton>
              </div>
              {customLinks.map((lnk, idx) => (
                <div key={idx} style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'center' }}>
                  <input
                    type="text"
                    placeholder="Display title"
                    value={lnk.title || ''}
                    onChange={(e) => {
                      const v = e.target.value;
                      setCustomLinks((prev) => prev.map((it, i) => (i === idx ? { ...it, title: v } : it)));
                      setHasUnpublishedChanges(true);
                    }}
                    className="admin-input"
                    style={{ flex: '1 1 130px' }}
                  />
                  <input
                    type="url"
                    placeholder="https://..."
                    value={lnk.url || ''}
                    onChange={(e) => {
                      const v = e.target.value;
                      setCustomLinks((prev) => prev.map((it, i) => (i === idx ? { ...it, url: v } : it)));
                      setHasUnpublishedChanges(true);
                    }}
                    className="admin-input"
                    style={{ flex: '2 1 180px' }}
                  />
                  <button
                    type="button"
                    className="vajra-btn vajra-btn-sm vajra-btn-danger"
                    onClick={() => {
                      setCustomLinks((prev) => prev.filter((_, i) => i !== idx));
                      setHasUnpublishedChanges(true);
                    }}
                  >
                    Remove
                  </button>
                </div>
              ))}
            </div>
          </AdminCard>

          {/* Sticky Bottom Save & Publish Action Bar */}
          <div
            className="admin-studio-actions-bar"
            style={{
              position: 'sticky',
              bottom: '12px',
              zIndex: 25,
              boxShadow: hasUnpublishedChanges
                ? '0 10px 28px rgba(180, 83, 9, 0.22)'
                : '0 8px 20px rgba(15, 23, 42, 0.1)',
              borderColor: hasUnpublishedChanges ? '#F59E0B' : undefined,
            }}
          >
            <span style={{ fontSize: '14px', color: '#26352F', fontWeight: 600 }}>
              {hasUnpublishedChanges ? '⚠️ Unpublished design changes — click Publish Design to apply live' : `Live Card: ${profileForm.display_name || businessId}`}
            </span>
            <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
              <AdminButton
                type="button"
                variant="outline"
                size="sm"
                icon={<ExternalLinkIcon size={14} />}
                onClick={() => onOpenCardPreview?.(businessId)}
              >
                Open Live Card
              </AdminButton>
              <AdminButton
                type="button"
                variant="secondary"
                size="sm"
                onClick={handleSaveDraft}
                disabled={isSavingDraft || isLoading}
                icon={<SaveIcon size={14} />}
                data-testid="card-studio-bottom-draft-btn"
              >
                {isSavingDraft ? 'Saving…' : 'Save Draft'}
              </AdminButton>
              <AdminButton
                type="button"
                variant="primary"
                size="sm"
                onClick={handlePublish}
                disabled={isPublishing || isLoading}
                icon={<CheckIcon size={14} />}
                data-testid="card-studio-bottom-publish-btn"
              >
                {isPublishing ? 'Publishing…' : 'Publish Design'}
              </AdminButton>
            </div>
          </div>
        </div>

        {/* RIGHT COLUMN: Live Digital Card Preview (Actual DigitalCard component) */}
        <div className="vajra-studio-preview-col">
          <AdminCard
            title="Live Digital Card Preview"
            subtitle="Uses the exact Product B DigitalCard rendering engine."
            actions={
              <div style={{ display: 'flex', gap: '6px' }}>
                <button
                  type="button"
                  className={`vajra-btn vajra-btn-sm ${previewViewport === 'mobile' ? 'vajra-btn-primary' : 'vajra-btn-secondary'}`}
                  onClick={() => setPreviewViewport('mobile')}
                >
                  Mobile
                </button>
                <button
                  type="button"
                  className={`vajra-btn vajra-btn-sm ${previewViewport === 'desktop' ? 'vajra-btn-primary' : 'vajra-btn-secondary'}`}
                  onClick={() => setPreviewViewport('desktop')}
                >
                  Desktop
                </button>
              </div>
            }
          >
            <div
              data-testid="card-studio-preview-frame"
              style={{
                maxWidth: previewViewport === 'mobile' ? '390px' : '100%',
                margin: '0 auto',
                borderRadius: '16px',
                overflow: 'hidden',
                border: '1px solid #DDE4DE',
              }}
            >
              <AdminDigitalCardPreview
                cardData={livePreviewData}
                viewport={previewViewport}
              />
            </div>
          </AdminCard>
        </div>
      </div>

      {/* Confirmation Modal for Publish / Restore Defaults */}
      {confirmAction && (
        <div className="admin-modal-backdrop" onClick={() => setConfirmAction(null)}>
          <div className="admin-modal admin-modal-confirm" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className="admin-modal-header">
              <div>
                <h2>{confirmAction === 'publish' ? 'Publish Digital Card Design' : 'Restore Default Settings'}</h2>
                <p className="admin-modal-sub">{profileForm.display_name || businessId}</p>
              </div>
              <button type="button" className="admin-modal-close" onClick={() => setConfirmAction(null)}>×</button>
            </div>
            <p style={{ fontSize: '13.5px', lineHeight: 1.6, margin: 0 }}>
              {confirmAction === 'publish'
                ? 'Publishing will immediately update the live public Digital Business Card for this tenant.'
                : 'Restoring defaults resets the draft design settings (template, colors, typography, layout, and section visibility) without deleting business info, uploaded documents, or custom links.'}
            </p>
            <div className="admin-modal-footer">
              <button type="button" className="vajra-btn vajra-btn-secondary" onClick={() => setConfirmAction(null)}>Cancel</button>
              <button
                type="button"
                data-testid={confirmAction === 'publish' ? 'confirm-card-publish-btn' : 'confirm-card-reset-btn'}
                className={`vajra-btn ${confirmAction === 'publish' ? 'vajra-btn-primary' : 'vajra-btn-danger'}`}
                onClick={confirmAction === 'publish' ? handlePublish : handleRestoreDefaults}
              >
                {confirmAction === 'publish' ? 'Confirm Publish' : 'Confirm Restore Defaults'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
