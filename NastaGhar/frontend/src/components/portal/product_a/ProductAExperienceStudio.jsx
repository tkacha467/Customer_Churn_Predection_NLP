import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { usePortalSession } from '../PortalSessionContext';
import { API_BASE, apiFetch } from '../../../lib/api';
import IndustryExperienceTemplate from '../../../templates/IndustryExperienceTemplate';
import './ProductAExperienceStudio.css';

const resolveAssetUrl = (value) => {
  if (!value || typeof value !== 'string') return '';
  if (value.startsWith('https://') || value.startsWith('http://')) return value;
  return `${API_BASE}${value.startsWith('/') ? value : `/${value}`}`;
};

const noop = () => {};

const DEFAULT_THEME = {
  primaryAccent: '#9A4B22',
  secondaryAccent: '#D8A85C',
  backgroundColor: '#FAF7F2',
  textColor: '#1E293B',
  fontKey: 'editorial',
  templateStyle: 'classic',
};
const DEFAULT_EXPERIENCE = {
  animation: 'smooth',
  background_overlay: 0.34,
  welcome_title: '',
  welcome_caption: '',
  tagline: 'We would love to hear about your visit.',
  hotspots_enabled: true,
  hotspots: [],
};

async function readResponse(response, fallback) {
  if (response.ok) return response.json();
  const error = await response.json().catch(() => ({}));
  throw new Error(error.detail || fallback);
}

async function optimizeCoverImage(file) {
  if (!file || typeof createImageBitmap !== 'function' || typeof document === 'undefined') return file;
  try {
    const bitmap = await createImageBitmap(file);
    const maxDimension = 1800;
    const scale = Math.min(1, maxDimension / Math.max(bitmap.width, bitmap.height));
    if (scale >= 1 && file.size <= 900 * 1024) {
      bitmap.close?.();
      return file;
    }
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const context = canvas.getContext('2d');
    if (!context) {
      bitmap.close?.();
      return file;
    }
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close?.();
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/webp', 0.82));
    if (!blob) return file;
    return new File([blob], `cover-${Date.now()}.webp`, { type: 'image/webp', lastModified: Date.now() });
  } catch {
    // If browser decoding or WebP encoding is unavailable, upload the original validated image.
    return file;
  }
}

export function ProductAExperienceStudio({ businessId: propBusinessId, onPreviewReview }) {
  const { activeTenant, user, handleSessionExpired } = usePortalSession();
  const businessId = propBusinessId || activeTenant?.id || 'default_business';
  const canEdit = (activeTenant?.role || '').toLowerCase() === 'owner' || Boolean(user?.is_platform_admin);

  const [templates, setTemplates] = useState([]);
  const [selectedTemplateId, setSelectedTemplateId] = useState('');
  const [selectedIndustry, setSelectedIndustry] = useState('restaurant');
  const [theme, setTheme] = useState(DEFAULT_THEME);
  const [experience, setExperience] = useState(DEFAULT_EXPERIENCE);
  const [logoUrl, setLogoUrl] = useState('');
  const [coverImageUrl, setCoverImageUrl] = useState('');
  const [topics, setTopics] = useState([]);
  const [newTopicLabel, setNewTopicLabel] = useState('');
  const [newTopicIcon, setNewTopicIcon] = useState('✨');
  const [studio, setStudio] = useState({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [uploading, setUploading] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const selectedTemplate = useMemo(
    () => templates.find((item) => item.id === selectedTemplateId) || null,
    [templates, selectedTemplateId]
  );

  const businessTypes = useMemo(() => {
    const unique = new Map();
    templates.forEach((item) => {
      if (item.business_type && !unique.has(item.business_type)) {
        unique.set(item.business_type, {
          slug: item.business_type,
          name: item.business_type_name || item.business_type,
          industry: item.industry_slug || 'other',
          icon: item.business_type_icon || item.industry_icon || '🏢',
        });
      }
    });
    return [...unique.values()];
  }, [templates]);

  const visibleTemplates = useMemo(
    () => templates.filter((item) => item.business_type === selectedIndustry),
    [templates, selectedIndustry]
  );

  const applyTemplate = useCallback((tpl, keepBranding = true) => {
    if (!tpl) return;
    const config = tpl.configuration || {};
    const incomingTheme = config.theme || {};
    const incomingExperience = config.experience || {};
    setSelectedTemplateId(tpl.id);
    setSelectedIndustry(tpl.business_type || 'restaurant');
    setTheme({
      ...DEFAULT_THEME,
      primaryAccent: incomingTheme.primaryAccent || incomingTheme.primary_accent || DEFAULT_THEME.primaryAccent,
      secondaryAccent: incomingTheme.secondaryAccent || DEFAULT_THEME.secondaryAccent,
      backgroundColor: incomingTheme.backgroundColor || incomingTheme.background_color || DEFAULT_THEME.backgroundColor,
      textColor: incomingTheme.textColor || DEFAULT_THEME.textColor,
      fontKey: incomingTheme.fontKey || DEFAULT_THEME.fontKey,
      templateStyle: incomingTheme.templateStyle || 'classic',
    });
    setExperience({
      ...DEFAULT_EXPERIENCE,
      ...incomingExperience,
      welcome_title: incomingExperience.welcome_title || tpl.business_type_name || tpl.name,
      welcome_caption: incomingExperience.welcome_caption || incomingTheme.badgeText || '',
      hotspots: Array.isArray(incomingExperience.hotspots) ? incomingExperience.hotspots : [],
    });
    setTopics(Array.isArray(config.topics) ? config.topics : []);
    if (!keepBranding) {
      setLogoUrl('');
      setCoverImageUrl('');
    }
  }, []);

  const loadStudio = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const response = await apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/template-studio`);
      if (response.status === 401) {
        handleSessionExpired?.();
        return;
      }
      const data = await readResponse(response, 'Could not load the template studio.');
      const catalog = Array.isArray(data.templates) ? data.templates : [];
      setTemplates(catalog);
      setStudio(data.studio || {});
      setLogoUrl(data.business_config?.logo_url || '');
      setCoverImageUrl(data.business_config?.cover_image_url || '');

      const draft = data.studio?.draft || {};
      const published = data.studio?.published || {};
      const currentTemplateId = draft.template_id || published.template_id || data.assignment?.template_id;
      const initialTemplate = catalog.find((item) => item.id === currentTemplateId)
        || catalog.find((item) => item.business_type === 'restaurant' && item.slug.endsWith('_classic'))
        || catalog.find((item) => item.deployable);
      if (initialTemplate) {
        applyTemplate(initialTemplate);
        if (draft.template_id || published.template_id) {
          setTheme((previous) => ({ ...previous, ...(draft.theme || published.theme || {}) }));
          setExperience((previous) => ({ ...previous, ...(draft.experience || published.experience || {}) }));
          setLogoUrl((draft.branding || published.branding)?.logo_url || data.business_config?.logo_url || '');
          setCoverImageUrl((draft.branding || published.branding)?.cover_image_url || data.business_config?.cover_image_url || '');
          setTopics(draft.topics || published.topics || initialTemplate.configuration?.topics || []);
        }
      }
    } catch (err) {
      setError(err.message || 'Failed to load the template studio.');
    } finally {
      setLoading(false);
    }
  }, [businessId, handleSessionExpired, applyTemplate]);

  useEffect(() => { loadStudio(); }, [loadStudio]);

  const updateTheme = (key, value) => setTheme((current) => ({ ...current, [key]: value }));
  const updateExperience = (key, value) => setExperience((current) => ({ ...current, [key]: value }));

  const uploadAsset = async (assetType, file) => {
    if (!file) return;
    setUploading(assetType);
    setError('');
    setNotice('');
    try {
      const uploadFile = assetType === 'cover' ? await optimizeCoverImage(file) : file;
      const form = new FormData();
      form.append('file', uploadFile);
      form.append('asset_type', assetType);
      const response = await apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/template-studio/assets`, {
        method: 'POST',
        body: form,
      });
      if (response.status === 401) {
        handleSessionExpired?.();
        return;
      }
      const data = await readResponse(response, 'Image upload failed.');
      if (assetType === 'logo') setLogoUrl(data.url);
      else setCoverImageUrl(data.url);
      setNotice(assetType === 'logo' ? 'Business logo uploaded.' : 'Background photo uploaded.');
    } catch (err) {
      setError(err.message || 'Could not upload the image.');
    } finally {
      setUploading('');
    }
  };

  const buildDraftPayload = () => ({
    template_id: selectedTemplate?.id,
    version_id: selectedTemplate?.active_version_id,
    business_type: selectedTemplate?.business_type || selectedIndustry,
    theme: {
      primaryAccent: theme.primaryAccent,
      secondaryAccent: theme.secondaryAccent,
      backgroundColor: theme.backgroundColor,
      textColor: theme.textColor,
      fontKey: theme.fontKey,
      templateStyle: theme.templateStyle,
    },
    branding: { logo_url: logoUrl, cover_image_url: coverImageUrl },
    experience: {
      animation: experience.animation,
      background_overlay: Number(experience.background_overlay),
      welcome_title: experience.welcome_title,
      welcome_caption: experience.welcome_caption,
      tagline: experience.tagline,
      hotspots_enabled: Boolean(experience.hotspots_enabled),
      hotspots: Array.isArray(experience.hotspots) ? experience.hotspots : [],
    },
    topics,
  });

  const saveDraft = async () => {
    if (!selectedTemplate) throw new Error('Choose a template before saving.');
    const response = await apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/template-studio/draft`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(buildDraftPayload()),
    });
    if (response.status === 401) {
      handleSessionExpired?.();
      throw new Error('Your session has expired. Sign in again.');
    }
    await readResponse(response, 'Could not save your design draft.');
  };

  const handleSaveDraft = async () => {
    setSaving(true);
    setError('');
    setNotice('');
    try {
      await saveDraft();
      setNotice('Draft saved. Your live customer page has not changed.');
      setStudio((current) => ({ ...current, has_draft: true, draft: buildDraftPayload() }));
    } catch (err) {
      setError(err.message || 'Could not save the draft.');
    } finally {
      setSaving(false);
    }
  };

  const handlePublish = async () => {
    if (!selectedTemplate) return;
    if (!selectedTemplate.deployable || selectedTemplate.preview_only) {
      setError('This template is preview-only and cannot be published until the required compliance review is completed.');
      return;
    }
    setPublishing(true);
    setError('');
    setNotice('');
    try {
      await saveDraft();
      const response = await apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/template-studio/publish`, { method: 'POST' });
      if (response.status === 401) {
        handleSessionExpired?.();
        return;
      }
      const result = await readResponse(response, 'Could not publish the selected design.');
      setStudio((current) => ({
        ...current,
        has_draft: true,
        published: buildDraftPayload(),
        published_at: result.data?.published_at,
      }));
      setNotice('Your customized review experience is now published.');
      await loadStudio();
    } catch (err) {
      setError(err.message || 'Could not publish the design.');
    } finally {
      setPublishing(false);
    }
  };

  const addHotspot = () => {
    if ((experience.hotspots || []).length >= 8) return;
    updateExperience('hotspots', [
      ...(experience.hotspots || []),
      { id: `spot-${Date.now()}`, label: 'New highlight', caption: 'Add a short description.', x: 50, y: 55 },
    ]);
  };

  const updateHotspot = (index, key, value) => {
    const next = [...(experience.hotspots || [])];
    next[index] = { ...next[index], [key]: value };
    updateExperience('hotspots', next);
  };

  const removeHotspot = (index) => {
    updateExperience('hotspots', (experience.hotspots || []).filter((_, i) => i !== index));
  };

  const addTopic = () => {
    const label = newTopicLabel.trim();
    if (!label || topics.length >= 15 || topics.some((topic) => topic.label.toLowerCase() === label.toLowerCase())) return;
    setTopics((current) => [...current, { label, icon: newTopicIcon || '✦' }]);
    setNewTopicLabel('');
  };

  const updateTopicLabel = (index, label) => {
    setTopics((current) => current.map((topic, i) => i === index ? { ...topic, label } : topic));
  };

  const removeTopic = (index) => setTopics((current) => current.filter((_, i) => i !== index));

  // Use the same component as the public customer page for a faithful live preview.
  const previewTopics = topics.length ? topics : (selectedTemplate?.configuration?.topics || []);
  const previewTemplateData = {
    businessName: activeTenant?.business_name || 'Your Business',
    businessType: selectedTemplate?.business_type || selectedIndustry,
    template: { id: selectedTemplate?.id, slug: selectedTemplate?.slug },
    industry: {
      slug: selectedTemplate?.industry_slug || selectedIndustry,
      icon: selectedTemplate?.business_type_icon || selectedTemplate?.industry_icon || '🏢',
    },
    businessTypeIcon: selectedTemplate?.business_type_icon || selectedTemplate?.industry_icon || '🏢',
    theme: {
      ...(selectedTemplate?.configuration?.theme || {}),
      ...theme,
      primaryAccent: theme.primaryAccent,
      secondaryAccent: theme.secondaryAccent,
      backgroundColor: theme.backgroundColor,
      textColor: theme.textColor,
      fontKey: theme.fontKey,
      templateStyle: theme.templateStyle,
    },
    experience: { ...experience },
    branding: {
      logoUrl: resolveAssetUrl(logoUrl),
      coverImageUrl: resolveAssetUrl(coverImageUrl),
    },
    experienceLabels: selectedTemplate?.configuration?.experience_labels || {},
    topics: previewTopics,
  };
  const previewJourneyState = {
    rating: 5,
    setRating: noop,
    hoverRating: 0,
    setHoverRating: noop,
    ratingLabel: { text: 'Loved it!', emoji: '🤩' },
    availableTopics: previewTopics,
    selectedTopics: previewTopics.slice(0, 2).map((topic) => topic.label),
    toggleTopic: noop,
    nothingSpecific: false,
    setNothingSpecific: noop,
    personalNote: '',
    setPersonalNote: noop,
    touchpointLabel: 'Branch',
    touchpointValue: activeTenant?.branch || '',
    ideas: [
      { id: 'preview-short', focus: 'SHORT & NATURAL', text: 'Really enjoyed the experience. The service and atmosphere were excellent.' },
      { id: 'preview-detail', focus: 'DETAILED', text: 'A welcoming experience with thoughtful service and attention to detail.' },
    ],
    loadingIdeas: false,
    selectedIdeaId: 'preview-short',
    onSelectIdea: noop,
    draftReview: 'Really enjoyed the experience. The service and atmosphere were excellent.',
    onDirectGoogleHandoff: noop,
    onOpenPrivateFeedback: noop,
    t: {
      howWasVisit: 'How was your experience?',
      whatStoodOut: 'What stood out?',
      reviewIdeas: 'Review ideas',
      personalNote: 'Personal note',
      optional: 'optional',
      notePlaceholder: 'Add a detail about your visit...',
      copyAndOpenGoogle: 'Copy review & continue to Google',
      sendPrivateNote: 'Send private feedback',
    },
  };

  if (loading) {
    return <div className="pa-studio-loading"><span className="pa-studio-spinner" /> Loading your review experience studio…</div>;
  }

  if (error && templates.length === 0) {
    return <section className="pa-studio-shell"><div className="pa-studio-alert pa-studio-alert-error">{error}</div><button type="button" className="pa-studio-button secondary" onClick={loadStudio}>Retry</button></section>;
  }

  return (
    <section className="pa-studio-shell" data-testid="product-a-experience-studio">
      <header className="pa-studio-header">
        <div>
          <span className="pa-studio-eyebrow">PRODUCT A · CUSTOMER EXPERIENCE</span>
          <h1>Customize your review page</h1>
          <p>Choose a reusable design, add your brand, and publish your own mobile review experience.</p>
        </div>
        <div className="pa-studio-header-actions">
          <button type="button" className="pa-studio-button secondary" onClick={loadStudio} disabled={saving || publishing}>Refresh</button>
          <button type="button" className="pa-studio-button secondary" onClick={handleSaveDraft} disabled={!canEdit || saving || publishing}>{saving ? 'Saving…' : 'Save draft'}</button>
          <button type="button" className="pa-studio-button primary" onClick={handlePublish} disabled={!canEdit || publishing || saving || !selectedTemplate?.deployable}>{publishing ? 'Publishing…' : 'Publish design'}</button>
        </div>
      </header>

      {!canEdit && <div className="pa-studio-alert pa-studio-alert-info">You have preview access. An owner must save or publish changes.</div>}
      {notice && <div className="pa-studio-alert pa-studio-alert-success" role="status">{notice}</div>}
      {error && <div className="pa-studio-alert pa-studio-alert-error" role="alert">{error}</div>}

      <div className="pa-studio-status-row">
        <span><strong>{businessId}</strong> · Business-specific configuration</span>
        <span>{studio?.published?.template_id ? 'A design is currently published' : 'Using the default published experience'}</span>
      </div>

      <div className="pa-studio-layout">
        <div className="pa-studio-controls">
          <section className="pa-studio-card">
            <div className="pa-studio-card-heading"><span>01</span><div><h2>Choose your business type</h2><p>Every category has three distinct starting designs.</p></div></div>
            <div className="pa-studio-business-types">
              {businessTypes.map((type) => (
                <button
                  type="button"
                  key={type.slug}
                  className={selectedIndustry === type.slug ? 'active' : ''}
                  onClick={() => {
                    setSelectedIndustry(type.slug);
                    const match = templates.find((item) => item.business_type === type.slug && item.slug.endsWith('_classic')) || templates.find((item) => item.business_type === type.slug);
                    if (match) applyTemplate(match);
                  }}
                >
                  <span>{type.icon}</span><span>{type.name}</span>
                </button>
              ))}
            </div>
            <div className="pa-studio-template-grid">
              {visibleTemplates.map((tpl) => {
                const tplTheme = tpl.configuration?.theme || {};
                return (
                  <button
                    type="button"
                    key={tpl.id}
                    className={`pa-studio-template-card ${selectedTemplateId === tpl.id ? 'selected' : ''} ${tpl.preview_only ? 'preview-only' : ''}`}
                    onClick={() => applyTemplate(tpl)}
                  >
                    <span className="pa-studio-template-swatch" style={{ background: `linear-gradient(135deg, ${tplTheme.primaryAccent || '#315B7D'}, ${tplTheme.secondaryAccent || '#D1AD73'})` }} />
                    <span className="pa-studio-template-title">{tpl.name}</span>
                    <span className="pa-studio-template-meta">{tpl.preview_only ? 'Preview only · compliance review pending' : 'Ready to publish'}</span>
                    {selectedTemplateId === tpl.id && <span className="pa-studio-template-check">Selected ✓</span>}
                  </button>
                );
              })}
            </div>
          </section>

          <section className="pa-studio-card">
            <div className="pa-studio-card-heading"><span>02</span><div><h2>Brand your experience</h2><p>Your logo and photographs belong to this business only.</p></div></div>
            <div className="pa-studio-upload-grid">
              <div className="pa-studio-upload-wrap">
                <label className="pa-studio-upload">
                  <strong>Business logo (optional)</strong>
                  <span>{logoUrl ? 'Replace uploaded logo' : 'Upload PNG, JPEG or WebP'}</span>
                  {logoUrl && <img src={resolveAssetUrl(logoUrl)} alt="Current business logo" />}
                  <input type="file" accept="image/png,image/jpeg,image/webp" disabled={!canEdit || uploading === 'logo'} onChange={(event) => { const file = event.target.files?.[0]; event.target.value = ''; if (file) uploadAsset('logo', file); }} />
                  {uploading === 'logo' && <small>Uploading…</small>}
                </label>
                {logoUrl && <button type="button" className="pa-studio-clear-asset" disabled={!canEdit} onClick={() => setLogoUrl('')}>Remove logo</button>}
              </div>
              <div className="pa-studio-upload-wrap">
                <label className="pa-studio-upload">
                  <strong>Background photo</strong>
                  <span>{coverImageUrl ? 'Replace background photograph' : 'Upload a shop, interior or product photo'}</span>
                  {coverImageUrl && <img src={resolveAssetUrl(coverImageUrl)} alt="Current business background" />}
                  <input type="file" accept="image/png,image/jpeg,image/webp" disabled={!canEdit || uploading === 'cover'} onChange={(event) => { const file = event.target.files?.[0]; event.target.value = ''; if (file) uploadAsset('cover', file); }} />
                  {uploading === 'cover' && <small>Uploading…</small>}
                </label>
                {coverImageUrl && <button type="button" className="pa-studio-clear-asset" disabled={!canEdit} onClick={() => setCoverImageUrl('')}>Remove background</button>}
              </div>
            </div>
            <div className="pa-studio-field-grid">
              <label>Primary brand color<input type="color" value={theme.primaryAccent} disabled={!canEdit} onChange={(event) => updateTheme('primaryAccent', event.target.value)} /></label>
              <label>Secondary color<input type="color" value={theme.secondaryAccent} disabled={!canEdit} onChange={(event) => updateTheme('secondaryAccent', event.target.value)} /></label>
              <label>Page background<input type="color" value={theme.backgroundColor} disabled={!canEdit} onChange={(event) => updateTheme('backgroundColor', event.target.value)} /></label>
              <label>Text color<input type="color" value={theme.textColor} disabled={!canEdit} onChange={(event) => updateTheme('textColor', event.target.value)} /></label>
            </div>
            <label className="pa-studio-select-label">Typography style
              <select value={theme.fontKey} disabled={!canEdit} onChange={(event) => updateTheme('fontKey', event.target.value)}>
                <option value="editorial">Editorial</option><option value="modern">Modern</option><option value="bold">Bold</option>
              </select>
            </label>
          </section>

          <section className="pa-studio-card">
            <div className="pa-studio-card-heading"><span>03</span><div><h2>Review categories</h2><p>Choose the topics customers can select when describing their visit.</p></div></div>
            <div className="pa-studio-topic-list">
              {topics.map((topic, index) => (
                <div className="pa-studio-topic-row" key={`${topic.label}-${index}`}>
                  <input aria-label={`Icon for ${topic.label}`} value={topic.icon || ''} disabled={!canEdit} maxLength={4} onChange={(event) => setTopics((current) => current.map((item, i) => i === index ? { ...item, icon: event.target.value } : item))} />
                  <input aria-label={`Review category ${index + 1}`} value={topic.label} disabled={!canEdit} maxLength={60} onChange={(event) => updateTopicLabel(index, event.target.value)} />
                  <button type="button" className="pa-studio-remove" disabled={!canEdit || topics.length <= 1} onClick={() => removeTopic(index)}>Remove</button>
                </div>
              ))}
            </div>
            <div className="pa-studio-add-topic">
              <input aria-label="New category icon" value={newTopicIcon} disabled={!canEdit || topics.length >= 15} maxLength={4} onChange={(event) => setNewTopicIcon(event.target.value)} />
              <input aria-label="New review category" placeholder="Add a category, e.g. Staff Behaviour" value={newTopicLabel} disabled={!canEdit || topics.length >= 15} maxLength={60} onChange={(event) => setNewTopicLabel(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') { event.preventDefault(); addTopic(); } }} />
              <button type="button" className="pa-studio-button small secondary" disabled={!canEdit || topics.length >= 15 || !newTopicLabel.trim()} onClick={addTopic}>Add</button>
            </div>
            <small className="pa-studio-topic-limit">{topics.length}/15 categories · At least one category should remain enabled.</small>
          </section>

          <section className="pa-studio-card">
            <div className="pa-studio-card-heading"><span>04</span><div><h2>Scene & interaction</h2><p>Change the welcome text and how the page feels.</p></div></div>
            <div className="pa-studio-field-stack">
              <label>Welcome heading<input value={experience.welcome_title || ''} disabled={!canEdit} maxLength={80} onChange={(event) => updateExperience('welcome_title', event.target.value)} /></label>
              <label>Animated caption<input value={experience.welcome_caption || ''} disabled={!canEdit} maxLength={100} onChange={(event) => updateExperience('welcome_caption', event.target.value)} /></label>
              <label>Short description<textarea value={experience.tagline || ''} disabled={!canEdit} rows={2} maxLength={180} onChange={(event) => updateExperience('tagline', event.target.value)} /></label>
              <label>Animation style
                <select value={experience.animation || 'smooth'} disabled={!canEdit} onChange={(event) => updateExperience('animation', event.target.value)}>
                  <option value="none">No animation</option><option value="smooth">Smooth transitions</option><option value="subtle">Subtle motion</option><option value="dynamic">Dynamic motion</option>
                </select>
              </label>
              <label>Image overlay strength <span>{Math.round(Number(experience.background_overlay || 0) * 100)}%</span>
                <input type="range" min="0" max="0.75" step="0.05" value={experience.background_overlay ?? 0.34} disabled={!canEdit} onChange={(event) => updateExperience('background_overlay', Number(event.target.value))} />
              </label>
            </div>
            <div className="pa-studio-hotspot-head">
              <div><strong>Tap-able photo highlights</strong><small>Add up to 8 interactive captions to the background scene.</small></div>
              <button type="button" className="pa-studio-button small secondary" onClick={addHotspot} disabled={!canEdit || (experience.hotspots || []).length >= 8}>+ Add hotspot</button>
            </div>
            {(experience.hotspots || []).map((spot, index) => (
              <div className="pa-studio-hotspot-editor" key={spot.id || index}>
                <label>Label<input value={spot.label || ''} disabled={!canEdit} maxLength={36} onChange={(event) => updateHotspot(index, 'label', event.target.value)} /></label>
                <label>Caption<input value={spot.caption || ''} disabled={!canEdit} maxLength={120} onChange={(event) => updateHotspot(index, 'caption', event.target.value)} /></label>
                <label>Left %<input type="number" min="3" max="97" value={spot.x ?? 50} disabled={!canEdit} onChange={(event) => updateHotspot(index, 'x', Number(event.target.value))} /></label>
                <label>Top %<input type="number" min="3" max="97" value={spot.y ?? 55} disabled={!canEdit} onChange={(event) => updateHotspot(index, 'y', Number(event.target.value))} /></label>
                <button type="button" className="pa-studio-remove" disabled={!canEdit} onClick={() => removeHotspot(index)}>Remove</button>
              </div>
            ))}
          </section>
        </div>

        <aside className="pa-studio-preview-column">
          <div className="pa-studio-preview-heading"><div><span className="pa-studio-eyebrow">LIVE PREVIEW</span><h2>Customer phone view</h2></div><span className="pa-studio-live-dot">● Live</span></div>
          <div className="pa-studio-phone">
            <div className="pa-studio-phone-notch" />
            <div className="pa-studio-phone-screen pa-studio-phone-screen-live">
              <IndustryExperienceTemplate
                templateData={previewTemplateData}
                journeyState={previewJourneyState}
              />
            </div>
          </div>
          <div className="pa-studio-preview-note">Preview updates as you customize. The public customer page changes only after publishing.</div>
          {selectedTemplate?.preview_only && <div className="pa-studio-alert pa-studio-alert-warning">Healthcare templates are preview-only while the production compliance restriction remains active.</div>}
          <button type="button" className="pa-studio-button primary pa-studio-full-button" onClick={onPreviewReview} disabled={!onPreviewReview}>Open current published review page ↗</button>
        </aside>
      </div>
    </section>
  );
}
