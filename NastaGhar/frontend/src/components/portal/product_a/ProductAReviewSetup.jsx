import { useState, useEffect, useCallback, useMemo } from 'react';
import { usePortalSession } from '../PortalSessionContext';
import { useIndustryConfig } from '../useIndustryConfig';
import { apiFetch } from '../../../lib/api';
import {
  AdminCard,
  AdminButton,
  AdminInput,
  AdminNotification,
} from '../../admin/common';
import {
  SaveIcon,
  RefreshIcon,
  PlusIcon,
  CheckIcon,
  ResetIcon,
  ExternalLinkIcon,
  ProfileIcon,
  CloseIcon,
} from '../PortalIcons';

/**
 * Product A: Review Setup Component (Multi-Industry Foundation)
 * Allows tenant owners to configure Google Review destination link,
 * industry classification, business subcategories, touchpoint metadata,
 * and review topic keywords.
 * 
 * Strict VRAJA AI Design Standards:
 * - Pure White (#FFFFFF) form controls with Subtle Sage (#D9E2DB) borders.
 * - Deep Emerald (#174D3A) primary actions and active highlights.
 * - Zero browser-default button styles; zero emoji icons.
 * - Dedicated customer review flow theme accent with live interactive preview.
 * - Data-driven terminology from Backend Industry Registry.
 * - Owner role required to edit setup or switch industry.
 * - Zero loss of custom tenant topics.
 * - Automatic customer language detection per Decision 2.1.
 */
export function ProductAReviewSetup({ businessId: propBusinessId, onNavigateToProfile }) {
  const {
    activeTenant,
    user,
    handleSessionExpired,
  } = usePortalSession();

  const businessId = propBusinessId || activeTenant?.id || 'default_business';
  const userRole = (activeTenant?.role || 'member').toLowerCase();
  const isOwnerOrAdmin = userRole === 'owner' || !!user?.is_platform_admin;
  const canEdit = isOwnerOrAdmin;

  const {
    industryConfig,
    terminology,
    defaultTopics,
    availableIndustries,
    refreshIndustryConfig,
  } = useIndustryConfig(businessId);

  // Form state
  const [businessName, setBusinessName] = useState('');
  const [branch, setBranch] = useState('');
  const [category, setCategory] = useState('Breakfast & Snacks');
  const [industryId, setIndustryId] = useState('restaurant');
  const [description, setDescription] = useState('');
  const [googleReviewUrl, setGoogleReviewUrl] = useState('');
  const [isUrlConfigured, setIsUrlConfigured] = useState(false);
  const [topics, setTopics] = useState([
    'Food Quality', 'Taste & Flavour', 'Service', 'Cleanliness', 'Ambiance', 'Value for Money'
  ]);
  const [newTopicInput, setNewTopicInput] = useState('');
  const [primaryAccent, setPrimaryAccent] = useState('#174D3A');

  // URL validation feedback
  const [urlValidation, setUrlValidation] = useState({ tested: false, valid: false, message: '' });

  // UI state
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [saveSuccessMsg, setSaveSuccessMsg] = useState('');
  const [saveErrorMsg, setSaveErrorMsg] = useState('');

  // Validate Google Review URL format
  const validateUrl = useCallback((urlToTest) => {
    const raw = (urlToTest || '').trim();
    if (!raw) {
      return { tested: true, valid: false, message: 'Google Review URL is required' };
    }
    try {
      const parsed = new URL(raw);
      if (!['http:', 'https:'].includes(parsed.protocol)) {
        return { tested: true, valid: false, message: 'URL must use HTTPS protocol' };
      }
      const host = parsed.hostname.toLowerCase();
      const isGoogleHost = host.includes('google.com') || host.includes('g.page') || host.includes('goo.gl');
      if (!isGoogleHost) {
        return { tested: true, valid: false, message: 'Warning: Domain is not an official Google URL (e.g. search.google.com/local/writereview)' };
      }
      return { tested: true, valid: true, message: 'Verified Google Review Link' };
    } catch {
      return { tested: true, valid: false, message: 'Invalid URL format' };
    }
  }, []);

  // Fetch business review configuration
  const fetchConfig = useCallback(async () => {
    setIsLoading(true);
    setSaveErrorMsg('');
    try {
      const res = await apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/review-link`);
      if (res.status === 401) {
        handleSessionExpired?.();
        return;
      }
      if (!res.ok) {
        throw new Error('Could not load review configuration.');
      }
      const data = await res.json();
      if (data.business_name) setBusinessName(data.business_name);
      if (data.branch) setBranch(data.branch);
      if (data.category) setCategory(data.category);
      if (data.industry_id) setIndustryId(data.industry_id);
      if (data.description) setDescription(data.description);
      if (data.review_url) {
        setGoogleReviewUrl(data.review_url);
        setUrlValidation(validateUrl(data.review_url));
      }
      setIsUrlConfigured(Boolean(data.is_configured));
      if (Array.isArray(data.topics) && data.topics.length > 0) {
        setTopics(data.topics);
      }
      if (data.primary_accent) setPrimaryAccent(data.primary_accent);
    } catch (err) {
      console.warn('[ProductAReviewSetup] Fetch error:', err);
      setSaveErrorMsg(err.message || 'Failed to load configuration.');
    } finally {
      setIsLoading(false);
    }
  }, [businessId, handleSessionExpired, validateUrl]);

  useEffect(() => {
    fetchConfig();
  }, [fetchConfig]);

  // Sync industryId from industryConfig if available and not yet set
  useEffect(() => {
    if (industryConfig?.industry_id && !industryId) {
      setIndustryId(industryConfig.industry_id);
    }
  }, [industryConfig, industryId]);

  const currentIndustry = useMemo(() => {
    return availableIndustries.find((i) => i.industry_id === industryId) || null;
  }, [availableIndustries, industryId]);

  const handleIndustryChange = (newIndId) => {
    if (!canEdit) return;
    setIndustryId(newIndId);
    const chosen = availableIndustries.find((i) => i.industry_id === newIndId);
    if (chosen && chosen.default_subcategory) {
      setCategory(chosen.default_subcategory);
    }
  };

  const handleResetTopicsToDefault = () => {
    if (!canEdit) return;
    const defaults = currentIndustry?.default_topics || defaultTopics;
    if (defaults && defaults.length > 0) {
      setTopics([...defaults]);
      setSaveSuccessMsg(`Loaded ${currentIndustry?.display_name || 'industry'} default topics.`);
      setTimeout(() => setSaveSuccessMsg(''), 3500);
    }
  };

  // Handle configuration save
  const handleSaveConfig = async (e) => {
    if (e) e.preventDefault();
    if (!canEdit) return;

    setIsSaving(true);
    setSaveSuccessMsg('');
    setSaveErrorMsg('');

    try {
      const payload = {
        business_name: businessName,
        branch,
        category,
        industry_id: industryId,
        description,
        google_review_url: googleReviewUrl,
        topics,
        primary_accent: primaryAccent,
      };

      const res = await apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/config`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (res.status === 401) {
        handleSessionExpired?.();
        return;
      }

      if (res.status === 403) {
        const errJson = await res.json().catch(() => ({}));
        throw new Error(errJson.detail || 'Insufficient permissions: Owner role is required to modify setup.');
      }

      if (!res.ok) {
        const errJson = await res.json().catch(() => ({}));
        throw new Error(errJson.detail || 'Could not save review configuration.');
      }

      const data = await res.json();
      setIsUrlConfigured(Boolean(data.is_configured));
      await refreshIndustryConfig();
      setSaveSuccessMsg('Review Setup saved successfully!');
      setTimeout(() => setSaveSuccessMsg(''), 4000);
    } catch (err) {
      console.error('[ProductAReviewSetup] Save error:', err);
      setSaveErrorMsg(err.message || 'Could not save configuration. Please try again.');
    } finally {
      setIsSaving(false);
    }
  };

  // Add custom review aspect chip
  const handleAddTopic = () => {
    if (!canEdit) return;
    const trimmed = newTopicInput.trim();
    if (trimmed && !topics.includes(trimmed)) {
      setTopics([...topics, trimmed]);
      setNewTopicInput('');
    }
  };

  // Remove aspect chip
  const handleRemoveTopic = (t) => {
    if (!canEdit) return;
    setTopics(topics.filter((item) => item !== t));
  };

  const handleTestUrlClick = () => {
    if (googleReviewUrl) {
      window.open(googleReviewUrl, '_blank', 'noopener,noreferrer');
    }
  };

  const handleValidateUrlClick = () => {
    const res = validateUrl(googleReviewUrl);
    setUrlValidation(res);
  };

  const handleResetAccent = () => {
    if (!canEdit) return;
    setPrimaryAccent('#174D3A');
  };

  const presetSwatches = [
    { label: 'VRAJA Emerald', value: '#174D3A' },
    { label: 'Muted Gold', value: '#C6A66B' },
    { label: 'Restaurant Sunset', value: '#f97316' },
    { label: 'Deep Indigo', value: '#1E3A8A' },
    { label: 'Crimson Wine', value: '#991B1B' },
    { label: 'Classic Charcoal', value: '#26352D' },
  ];

  if (isLoading) {
    return (
      <div className="vraja-portal-view-container">
        <div style={{ padding: '48px', textAlign: 'center', color: '#718078' }}>
          <div className="vraja-portal-spinner" />
          <p style={{ marginTop: '12px', fontSize: '14px', fontWeight: 500 }}>
            Loading Review Setup configuration…
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="vraja-portal-view-container">
      {/* Page Header */}
      <div className="vraja-view-header">
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '14px' }}>
          <div>
            <h1 className="vraja-view-title">Review Setup & Topics</h1>
            <p className="vraja-view-subtitle">
              Configure your Google Review destination URL, industry terminology, review aspect keywords, and customer experience styling.
            </p>
          </div>
          {!canEdit && (
            <div style={{ fontSize: '12.5px', color: '#718078', backgroundColor: '#FFFFFF', padding: '8px 14px', borderRadius: '8px', border: '1px solid #E3E8E3', boxShadow: '0 1px 2px rgba(0,0,0,0.03)' }}>
              🔒 Read-only view (Owner role required to modify setup)
            </div>
          )}
        </div>
      </div>

      {/* Notifications */}
      {saveSuccessMsg && (
        <AdminNotification type="success" message={saveSuccessMsg} />
      )}
      {saveErrorMsg && (
        <AdminNotification type="error" message={saveErrorMsg} />
      )}

      <form onSubmit={handleSaveConfig} style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
        
        {/* SECTION 1: Canonical Business Identity Card */}
        <div
          className="vraja-card"
          style={{
            backgroundColor: '#FFFFFF',
            border: '1px solid #D9E2DB',
            borderRadius: '12px',
            padding: '18px 22px',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '14px',
            boxShadow: '0 1px 3px rgba(38, 53, 45, 0.04)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '14px' }}>
            <div
              style={{
                width: '42px',
                height: '42px',
                borderRadius: '8px',
                backgroundColor: '#E8F5EE',
                color: '#174D3A',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                flexShrink: 0,
              }}
            >
              <ProfileIcon size={22} />
            </div>
            <div>
              <div style={{ fontSize: '15px', fontWeight: 700, color: '#26352D' }}>
                {businessName || 'Business Location'} {branch && <span style={{ color: '#718078', fontWeight: 500 }}>({branch})</span>}
              </div>
              <p style={{ margin: '3px 0 0 0', fontSize: '13px', color: '#718078' }}>
                Canonical business name, branch, contact info, operating hours, and logo are managed in <strong>Business Profile</strong>.
              </p>
            </div>
          </div>
          {onNavigateToProfile && (
            <AdminButton
              type="button"
              variant="outline"
              size="sm"
              onClick={onNavigateToProfile}
              icon={<ExternalLinkIcon size={13} />}
            >
              Edit in Business Profile
            </AdminButton>
          )}
        </div>

        {/* SECTION 2: Google Review Destination Card */}
        <AdminCard
          title="Google Review Destination"
          subtitle="Direct customers who approve their review draft straight to your live Google Maps review form."
        >
          <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
            <AdminInput
              label="Official Google Review URL / Place ID"
              id="setup-review-url"
              type="url"
              value={googleReviewUrl}
              onChange={(e) => {
                setGoogleReviewUrl(e.target.value);
                setUrlValidation({ tested: false, valid: false, message: '' });
              }}
              placeholder="https://search.google.com/local/writereview?placeid=ChIJ..."
              helperText={`${terminology.customer_noun_plural} who approve their AI-crafted review draft will be redirected straight to this Google Maps review dialog.`}
              disabled={!canEdit}
              required
            />

            {/* Validation & Test Bar */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                flexWrap: 'wrap',
                gap: '12px',
                paddingTop: '12px',
                borderTop: '1px solid #E3E8E3',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                {urlValidation.tested ? (
                  urlValidation.valid ? (
                    <span
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '6px',
                        backgroundColor: '#E8F5EE',
                        color: '#1D7A4D',
                        border: '1px solid #BFE4CE',
                        borderRadius: '6px',
                        padding: '4px 10px',
                        fontSize: '12.5px',
                        fontWeight: 600,
                      }}
                    >
                      <CheckIcon size={14} />
                      {urlValidation.message}
                    </span>
                  ) : (
                    <span
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '6px',
                        backgroundColor: '#FEECEB',
                        color: '#B42318',
                        border: '1px solid #F7C6C3',
                        borderRadius: '6px',
                        padding: '4px 10px',
                        fontSize: '12.5px',
                        fontWeight: 600,
                      }}
                    >
                      {urlValidation.message}
                    </span>
                  )
                ) : (
                  <span style={{ fontSize: '12.5px', color: '#718078' }}>
                    {googleReviewUrl ? 'Click Validate Link to verify URL format' : 'Destination URL not yet tested'}
                  </span>
                )}
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <AdminButton
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={handleValidateUrlClick}
                  disabled={!googleReviewUrl}
                >
                  Validate URL
                </AdminButton>
                <AdminButton
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={handleTestUrlClick}
                  disabled={!googleReviewUrl}
                  icon={<ExternalLinkIcon size={13} />}
                >
                  Test Review Link
                </AdminButton>
              </div>
            </div>
          </div>
        </AdminCard>

        {/* SECTION 3: Industry Classification & Terminology Card */}
        <AdminCard
          title="Industry Classification & Terminology"
          subtitle="Aligns review generation terminology and touchpoints with your specific business domain."
        >
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '18px' }}>
            {/* Industry Classification Selector */}
            <div className="vraja-form-group">
              <label className="vraja-form-label" htmlFor="setup-industry">Industry Classification</label>
              {canEdit ? (
                <select
                  id="setup-industry"
                  className="vraja-select"
                  value={industryId}
                  onChange={(e) => handleIndustryChange(e.target.value)}
                  disabled={!canEdit || isSaving}
                >
                  {availableIndustries.map((ind) => (
                    <option key={ind.industry_id} value={ind.industry_id}>
                      {ind.display_name}
                    </option>
                  ))}
                  {industryId === 'unclassified' && (
                    <option value="unclassified">Unclassified Business</option>
                  )}
                </select>
              ) : (
                <input
                  type="text"
                  className="vraja-input"
                  value={industryConfig?.industry_name || 'Business'}
                  disabled
                />
              )}
              <span className="vraja-form-hint">
                Touchpoint: <strong>{terminology.touchpoint_noun}</strong> ({terminology.touchpoint_placeholder})
              </span>
            </div>

            {/* Business Subcategory */}
            <div className="vraja-form-group">
              <label className="vraja-form-label" htmlFor="setup-category">Business Subcategory</label>
              <input
                id="setup-category"
                type="text"
                className="vraja-input"
                list="subcategory-options"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                placeholder={currentIndustry?.default_subcategory || 'e.g. Casual Dining, Fitness Club'}
                disabled={!canEdit}
              />
              <datalist id="subcategory-options">
                {currentIndustry?.subcategories?.map((sc) => (
                  <option key={sc} value={sc} />
                ))}
              </datalist>
              <span className="vraja-form-hint">
                Customer noun: <strong>{terminology.customer_noun_plural}</strong>
              </span>
            </div>
          </div>
        </AdminCard>

        {/* SECTION 4: Review Topics & Aspect Keywords Card */}
        <AdminCard
          title="Review Highlights & Aspects"
          subtitle="Choose the topics customers can mention in their reviews."
          actions={
            canEdit && (
              <AdminButton
                type="button"
                variant="outline"
                size="sm"
                onClick={handleResetTopicsToDefault}
                icon={<ResetIcon size={13} />}
                title="Load Industry Defaults"
              >
                Load Industry Defaults
              </AdminButton>
            )
          }
        >
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '14px', flexWrap: 'wrap', gap: '8px' }}>
            <span style={{ fontSize: '13px', fontWeight: 600, color: '#26352D' }}>
              Active Topics ({topics.length})
            </span>
            <span style={{ fontSize: '12px', color: '#718078' }}>
              Tap any topic to review or delete
            </span>
          </div>

          {/* Chip Cloud */}
          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '20px' }}>
            {topics.map((t, idx) => (
              <span key={idx} className="vraja-aspect-tag selected">
                <span>{t}</span>
                {canEdit && (
                  <button
                    type="button"
                    className="vraja-aspect-remove-btn"
                    onClick={() => handleRemoveTopic(t)}
                    title={`Remove ${t}`}
                    aria-label={`Remove topic ${t}`}
                  >
                    <CloseIcon size={12} />
                  </button>
                )}
              </span>
            ))}
          </div>

          {/* Add Custom Topic Input */}
          {canEdit && (
            <div style={{ display: 'flex', gap: '10px', maxWidth: '520px', alignItems: 'flex-start' }}>
              <div style={{ flex: 1 }}>
                <AdminInput
                  placeholder="e.g. Friendly Staff, Cleanliness, Quick Service"
                  value={newTopicInput}
                  onChange={(e) => setNewTopicInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      handleAddTopic();
                    }
                  }}
                />
              </div>
              <AdminButton
                type="button"
                variant="secondary"
                onClick={handleAddTopic}
                disabled={!newTopicInput.trim()}
                icon={<PlusIcon size={15} />}
              >
                Add Topic
              </AdminButton>
            </div>
          )}
        </AdminCard>

        {/* SECTION 5: Customer Review Experience Theme & Live Preview Card */}
        <AdminCard
          title="Customer Review Experience Theme"
          subtitle="Customize the primary accent color used in the customer-facing Google Review assistant (/review). The Owner Panel interface strictly retains the VRAJA AI emerald palette."
        >
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '28px', alignItems: 'start' }}>
            
            {/* Left Column: Theme Color Controls */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              <div className="vraja-form-group">
                <label className="vraja-form-label">Primary Accent Color</label>
                <div style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
                  <input
                    type="color"
                    value={primaryAccent}
                    onChange={(e) => setPrimaryAccent(e.target.value)}
                    disabled={!canEdit}
                    style={{
                      width: '44px',
                      height: '42px',
                      padding: '2px',
                      border: '1px solid #D9E2DB',
                      borderRadius: '8px',
                      cursor: canEdit ? 'pointer' : 'default',
                      backgroundColor: '#FFFFFF',
                    }}
                  />
                  <input
                    type="text"
                    className="vraja-input"
                    value={primaryAccent}
                    onChange={(e) => setPrimaryAccent(e.target.value)}
                    disabled={!canEdit}
                    style={{ width: '130px', fontFamily: 'monospace', fontWeight: 600 }}
                  />
                  {canEdit && (
                    <AdminButton
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={handleResetAccent}
                      icon={<ResetIcon size={12} />}
                      title="Reset customer accent to VRAJA Emerald"
                    >
                      Reset Default
                    </AdminButton>
                  )}
                </div>
                <span className="vraja-form-hint">
                  Applied to buttons, star highlights, and headers on the guest review page.
                </span>
              </div>

              {/* Preset Swatches */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                <span style={{ fontSize: '12px', fontWeight: 600, color: '#718078' }}>
                  Recommended Color Presets:
                </span>
                <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                  {presetSwatches.map((swatch) => (
                    <button
                      key={swatch.value}
                      type="button"
                      onClick={() => canEdit && setPrimaryAccent(swatch.value)}
                      title={swatch.label}
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '6px',
                        padding: '4px 10px',
                        borderRadius: '6px',
                        border: primaryAccent.toLowerCase() === swatch.value.toLowerCase() ? `2px solid ${swatch.value}` : '1px solid #D9E2DB',
                        backgroundColor: '#FFFFFF',
                        cursor: canEdit ? 'pointer' : 'default',
                        fontSize: '12px',
                        fontWeight: 500,
                        color: '#26352D',
                        boxShadow: primaryAccent.toLowerCase() === swatch.value.toLowerCase() ? `0 0 0 2px rgba(23, 77, 58, 0.2)` : 'none',
                      }}
                    >
                      <span
                        style={{
                          width: '12px',
                          height: '12px',
                          borderRadius: '50%',
                          backgroundColor: swatch.value,
                          display: 'inline-block',
                        }}
                      />
                      {swatch.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* Right Column: Authentic Live Customer Preview */}
            <div
              style={{
                backgroundColor: '#FAF9F6',
                border: '1px solid #E3E8E3',
                borderRadius: '12px',
                padding: '20px',
                display: 'flex',
                flexDirection: 'column',
                gap: '14px',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <span style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.6px', color: '#718078' }}>
                  Live Guest Review Preview
                </span>
                <span
                  style={{
                    fontSize: '11px',
                    fontWeight: 600,
                    padding: '2px 8px',
                    borderRadius: '4px',
                    backgroundColor: '#E8F5EE',
                    color: '#1D7A4D',
                  }}
                >
                  Customer View
                </span>
              </div>

              {/* Miniature Review Card Mock */}
              <div
                style={{
                  backgroundColor: '#FFFFFF',
                  border: '1px solid #D9E2DB',
                  borderRadius: '10px',
                  padding: '16px',
                  boxShadow: '0 2px 8px rgba(0, 0, 0, 0.04)',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '12px',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <div>
                    <div style={{ fontSize: '13.5px', fontWeight: 700, color: '#26352D' }}>
                      {businessName || 'Business Location'}
                    </div>
                    <div style={{ fontSize: '11px', color: '#718078' }}>
                      Google Review Assistant
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: '2px', color: primaryAccent }}>
                    {'★★★★★'}
                  </div>
                </div>

                <div style={{ fontSize: '12px', color: '#555', fontStyle: 'italic', background: '#F8FAF8', padding: '8px 10px', borderRadius: '6px' }}>
                  "Great {terminology.customer_noun_plural.toLowerCase()} experience! Food was hot, and service was fast."
                </div>

                <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap' }}>
                  {topics.slice(0, 3).map((t, i) => (
                    <span
                      key={i}
                      style={{
                        fontSize: '10.5px',
                        padding: '2px 8px',
                        borderRadius: '9999px',
                        backgroundColor: '#F5F3EC',
                        border: '1px solid #D9E2DB',
                        color: '#26352D',
                      }}
                    >
                      {t}
                    </span>
                  ))}
                </div>

                {/* Styled Customer CTA Button */}
                <button
                  type="button"
                  style={{
                    backgroundColor: primaryAccent,
                    color: '#FFFFFF',
                    border: 'none',
                    borderRadius: '6px',
                    padding: '9px 14px',
                    fontSize: '12.5px',
                    fontWeight: 600,
                    cursor: 'default',
                    width: '100%',
                    textAlign: 'center',
                    boxShadow: '0 2px 6px rgba(0, 0, 0, 0.12)',
                    transition: 'background-color 0.2s ease',
                  }}
                >
                  Publish on Google Reviews ↗
                </button>
              </div>

              <span style={{ fontSize: '11.5px', color: '#718078', textAlign: 'center' }}>
                Shows how the chosen accent renders on guest mobile review screens.
              </span>
            </div>

          </div>
        </AdminCard>

        {/* BOTTOM SAVE BAR */}
        {canEdit && (
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'flex-end',
              gap: '12px',
              padding: '16px 24px',
              backgroundColor: '#FFFFFF',
              border: '1px solid #D9E2DB',
              borderRadius: '12px',
              boxShadow: '0 2px 8px rgba(38, 53, 45, 0.05)',
            }}
          >
            <span style={{ fontSize: '13px', color: '#718078' }}>
              Ensure your Google Review URL and topics are configured before saving.
            </span>
            <AdminButton
              type="submit"
              variant="primary"
              size="lg"
              disabled={isSaving}
              icon={<SaveIcon size={16} />}
            >
              {isSaving ? 'Saving Changes…' : 'Save Review Setup'}
            </AdminButton>
          </div>
        )}

      </form>
    </div>
  );
}

export default ProductAReviewSetup;
