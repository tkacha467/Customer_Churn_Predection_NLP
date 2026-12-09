import { useState, useEffect, useCallback, useRef } from 'react';
import { apiFetch } from '../../lib/api';
import '../portal/UnifiedPortal.css';
import {
  AdminCard,
  AdminButton,
  AdminInput,
  AdminNotification,
} from './common';
import {
  BACKGROUND_PRESETS,
  ACCENT_PRESETS,
  sanitizeHexColor,
  sanitizeAssetUrl,
  getHeaderBackgroundStyle,
  getContrastTextColor,
} from '../../lib/appearancePresets';

/**
 * Master Platform Admin Component: Business Appearance Manager
 * Exclusively allows VAJRA AI Platform Admins to customize visual appearance,
 * background presets, cover photography, overlay intensity, and accent colors
 * for both Product A (Review Assistant) and Product B (Digital Business Card).
 */
export default function AdminBusinessAppearance({
  tenants = [],
  selectedBusinessId = '',
  onChangeBusinessId,
  onOpenTemplateStudio,
  onOpenCardPreview,
  onOpenReviewPreview,
}) {
  const activeTenantId = selectedBusinessId || tenants[0]?.id || 'default_business';

  const [appearance, setAppearance] = useState(null);
  const [reviewPrimaryAccent, setReviewPrimaryAccent] = useState('#f97316');
  const [cardPrimaryAccent, setCardPrimaryAccent] = useState('#078BFF');
  const [brandAccent, setBrandAccent] = useState('#174D3A');
  const [backgroundPreset, setBackgroundPreset] = useState('default_navy');
  const [overlayOpacity, setOverlayOpacity] = useState(0.75);
  const [coverImagePath, setCoverImagePath] = useState('');
  const [failedLogoUrl, setFailedLogoUrl] = useState('');

  const [isLoading, setIsLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [isUploadingCover, setIsUploadingCover] = useState(false);
  const [feedback, setFeedback] = useState({ type: '', text: '' });
  const coverInputRef = useRef(null);

  const loadAppearance = useCallback(async (tid) => {
    if (!tid) return;
    setIsLoading(true);
    setFeedback({ type: '', text: '' });
    try {
      const res = await apiFetch(`/api/platform/tenants/${encodeURIComponent(tid)}/appearance`);
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Could not load tenant appearance configuration.');
      }
      const data = await res.json();
      setAppearance(data);
      setReviewPrimaryAccent(data.review_primary_accent || '#f97316');
      setCardPrimaryAccent(data.card_primary_accent || '#078BFF');
      setBrandAccent(data.brand_accent || '#174D3A');
      setBackgroundPreset(data.background_preset || 'default_navy');
      setOverlayOpacity(typeof data.overlay_opacity === 'number' ? data.overlay_opacity : 0.75);
      setCoverImagePath(data.cover_image_path || '');
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Failed loading appearance settings.' });
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activeTenantId) {
      loadAppearance(activeTenantId);
    }
  }, [activeTenantId, loadAppearance]);

  const handleSaveAppearance = async (e) => {
    if (e) e.preventDefault();
    setIsSaving(true);
    setFeedback({ type: '', text: '' });

    try {
      const payload = {
        review_primary_accent: sanitizeHexColor(reviewPrimaryAccent, '#f97316'),
        card_primary_accent: sanitizeHexColor(cardPrimaryAccent, '#078BFF'),
        brand_accent: brandAccent ? sanitizeHexColor(brandAccent, '#174D3A') : null,
        background_preset: backgroundPreset || 'default_navy',
        overlay_opacity: Math.max(0, Math.min(1, Number(overlayOpacity))),
        cover_image_path: coverImagePath.trim(),
      };

      const res = await apiFetch(`/api/platform/tenants/${encodeURIComponent(activeTenantId)}/appearance`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Failed saving appearance settings.');
      }

      const updated = await res.json();
      setAppearance(updated);
      setReviewPrimaryAccent(updated.review_primary_accent || '#f97316');
      setCardPrimaryAccent(updated.card_primary_accent || '#078BFF');
      setBrandAccent(updated.brand_accent || '#174D3A');
      setBackgroundPreset(updated.background_preset || 'default_navy');
      setOverlayOpacity(typeof updated.overlay_opacity === 'number' ? updated.overlay_opacity : 0.75);
      setCoverImagePath(updated.cover_image_path || '');
      setFeedback({
        type: 'success',
        text: `Appearance saved & published live for ${updated.business_name} (${updated.tenant_id}).`,
      });
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Could not save appearance configuration.' });
    } finally {
      setIsSaving(false);
    }
  };

  const handleCoverUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setIsUploadingCover(true);
    setFeedback({ type: '', text: '' });

    const formData = new FormData();
    formData.append('file', file);

    try {
      const res = await apiFetch(`/api/platform/tenants/${encodeURIComponent(activeTenantId)}/card-cover`, {
        method: 'POST',
        body: formData,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Cover upload failed.');
      }
      const data = await res.json();
      setCoverImagePath(data.image_url || '');
      setFeedback({ type: 'success', text: 'Custom Digital Card cover photo uploaded and applied live.' });
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Failed uploading cover photo.' });
    } finally {
      setIsUploadingCover(false);
      if (coverInputRef.current) coverInputRef.current.value = '';
    }
  };

  const handleClearCover = async () => {
    setIsUploadingCover(true);
    setFeedback({ type: '', text: '' });
    try {
      const res = await apiFetch(`/api/platform/tenants/${encodeURIComponent(activeTenantId)}/card-cover`, {
        method: 'DELETE',
      });
      if (res.ok) {
        setCoverImagePath('');
        setFeedback({ type: 'success', text: 'Custom cover removed; using selected background preset.' });
      }
    } catch {
      setFeedback({ type: 'error', text: 'Failed removing cover image.' });
    } finally {
      setIsUploadingCover(false);
    }
  };

  const previewHeaderStyle = getHeaderBackgroundStyle(coverImagePath, backgroundPreset, overlayOpacity);
  const safeCardAccent = sanitizeHexColor(cardPrimaryAccent, '#078BFF');
  const safeLogoUrl = sanitizeAssetUrl(appearance?.logo_path || '');
  const entitlements = appearance?.entitlements || [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }} data-testid="admin-business-appearance">
      <AdminCard
        title="Master Platform Appearance Control"
        subtitle="Centralized visual theme, color accent, preset, overlay, and cover management for all businesses. Customers cannot edit appearance from the Client Portal."
      >
        <div style={{ display: 'flex', gap: '14px', flexWrap: 'wrap', alignItems: 'flex-end', justifyContent: 'space-between' }}>
          <div style={{ minWidth: 0, flex: '1 1 260px' }}>
            <label htmlFor="admin-appearance-tenant-select" className="vajra-form-label">
              Select Target Business Tenant
            </label>
            <select
              id="admin-appearance-tenant-select"
              className="vajra-select"
              style={{ width: '100%', maxWidth: '100%' }}
              value={activeTenantId}
              onChange={(e) => onChangeBusinessId?.(e.target.value)}
            >
              {tenants.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.business_name} ({t.id})
                </option>
              ))}
            </select>
          </div>

          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
            {entitlements.includes('review_manager') && onOpenTemplateStudio && (
              <AdminButton
                type="button"
                variant="outline"
                size="sm"
                onClick={() => onOpenTemplateStudio(activeTenantId)}
              >
                Open Review Template Studio →
              </AdminButton>
            )}
            {entitlements.includes('review_manager') && onOpenReviewPreview && (
              <AdminButton
                type="button"
                variant="outline"
                size="sm"
                onClick={() => onOpenReviewPreview(activeTenantId)}
              >
                Preview Review Flow ↗
              </AdminButton>
            )}
            {entitlements.includes('digital_card') && onOpenCardPreview && (
              <AdminButton
                type="button"
                variant="outline"
                size="sm"
                onClick={() => onOpenCardPreview(activeTenantId)}
              >
                Preview Digital Card ↗
              </AdminButton>
            )}
          </div>
        </div>
      </AdminCard>

      {feedback.text && (
        <AdminNotification type={feedback.type === 'error' ? 'error' : 'success'} message={feedback.text} />
      )}

      {isLoading ? (
        <div style={{ padding: '40px', textAlign: 'center', color: '#64748b' }}>
          Loading tenant appearance settings...
        </div>
      ) : (
        <form
          onSubmit={handleSaveAppearance}
          className="vajra-card-manager-grid"
          style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 330px', gap: '20px', alignItems: 'start' }}
        >
          <div style={{ display: 'flex', flexDirection: 'column', gap: '20px', minWidth: 0 }}>
            {/* Product B Card Appearance */}
            <AdminCard
              title="Product B — Digital Business Card Appearance"
              subtitle="Controls card background preset, custom hero cover photo, dark overlay intensity, and primary button accent."
            >
              <div style={{ marginBottom: '18px' }}>
                <div style={{ fontSize: '14px', fontWeight: 700, color: '#26352D', marginBottom: '10px' }}>
                  Curated Background Presets
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(175px, 1fr))', gap: '10px' }}>
                  {BACKGROUND_PRESETS.map((preset) => {
                    const isSelected = backgroundPreset === preset.id && !coverImagePath;
                    return (
                      <button
                        key={preset.id}
                        type="button"
                        data-testid={`admin-preset-${preset.id}`}
                        onClick={() => {
                          setBackgroundPreset(preset.id);
                          setCoverImagePath('');
                        }}
                        style={{
                          textAlign: 'left',
                          borderRadius: '10px',
                          border: isSelected ? '2px solid #174D3A' : '1px solid #D9E2DB',
                          backgroundColor: '#FFFFFF',
                          padding: '8px',
                          cursor: 'pointer',
                        }}
                      >
                        <div
                          style={{
                            height: '50px',
                            borderRadius: '6px',
                            background: preset.previewGradient,
                            marginBottom: '6px',
                          }}
                        />
                        <div style={{ fontSize: '13.5px', fontWeight: 700, color: '#1F2933' }}>
                          {preset.name}
                        </div>
                        <div style={{ fontSize: '12.5px', color: '#64748B' }}>
                          {preset.category}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Accent Colors */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '16px', marginBottom: '18px' }}>
                <div className="vajra-form-group">
                  <label htmlFor="admin-card-accent" className="vajra-form-label">
                    Digital Card Accent Color
                  </label>
                  <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                    <input
                      id="admin-card-accent-picker"
                      type="color"
                      value={sanitizeHexColor(cardPrimaryAccent, '#078BFF')}
                      onChange={(e) => setCardPrimaryAccent(e.target.value)}
                      style={{ width: '42px', height: '38px', padding: '2px', border: '1px solid #D9E2DB', borderRadius: '8px' }}
                    />
                    <input
                      id="admin-card-accent"
                      type="text"
                      className="vajra-input"
                      value={cardPrimaryAccent}
                      onChange={(e) => setCardPrimaryAccent(e.target.value)}
                      maxLength={7}
                      style={{ fontFamily: 'monospace', fontWeight: 600 }}
                    />
                  </div>
                  <div style={{ display: 'flex', gap: '6px', marginTop: '6px', flexWrap: 'wrap' }}>
                    {ACCENT_PRESETS.map((preset) => (
                      <button
                        key={preset.id}
                        type="button"
                        onClick={() => setCardPrimaryAccent(preset.hex)}
                        title={preset.label}
                        style={{
                          width: '22px',
                          height: '22px',
                          borderRadius: '50%',
                          backgroundColor: preset.hex,
                          border: cardPrimaryAccent.toUpperCase() === preset.hex ? '2px solid #0F172A' : '1px solid #FFFFFF',
                          cursor: 'pointer',
                        }}
                      />
                    ))}
                  </div>
                </div>

                <div className="vajra-form-group">
                  <label htmlFor="admin-review-accent" className="vajra-form-label">
                    Product A Review Assistant Accent
                  </label>
                  <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                    <input
                      id="admin-review-accent-picker"
                      type="color"
                      value={sanitizeHexColor(reviewPrimaryAccent, '#f97316')}
                      onChange={(e) => setReviewPrimaryAccent(e.target.value)}
                      style={{ width: '42px', height: '38px', padding: '2px', border: '1px solid #D9E2DB', borderRadius: '8px' }}
                    />
                    <input
                      id="admin-review-accent"
                      type="text"
                      className="vajra-input"
                      value={reviewPrimaryAccent}
                      onChange={(e) => setReviewPrimaryAccent(e.target.value)}
                      maxLength={7}
                      style={{ fontFamily: 'monospace', fontWeight: 600 }}
                    />
                  </div>
                </div>

                <div className="vajra-form-group">
                  <label htmlFor="admin-brand-accent" className="vajra-form-label">
                    Shared Brand Accent Token
                  </label>
                  <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                    <input
                      id="admin-brand-accent-picker"
                      type="color"
                      value={sanitizeHexColor(brandAccent, '#174D3A')}
                      onChange={(e) => setBrandAccent(e.target.value)}
                      style={{ width: '42px', height: '38px', padding: '2px', border: '1px solid #D9E2DB', borderRadius: '8px' }}
                    />
                    <input
                      id="admin-brand-accent"
                      type="text"
                      className="vajra-input"
                      value={brandAccent}
                      onChange={(e) => setBrandAccent(e.target.value)}
                      maxLength={7}
                      style={{ fontFamily: 'monospace', fontWeight: 600 }}
                    />
                  </div>
                </div>
              </div>

              {/* Overlay Intensity & Custom Cover */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '16px', marginBottom: '16px' }}>
                <div className="vajra-form-group">
                  <label htmlFor="admin-overlay-slider" className="vajra-form-label">
                    Dark Overlay Intensity ({Math.round(Number(overlayOpacity) * 100)}%)
                  </label>
                  <input
                    id="admin-overlay-slider"
                    type="range"
                    min="0"
                    max="0.95"
                    step="0.05"
                    value={overlayOpacity}
                    onChange={(e) => setOverlayOpacity(parseFloat(e.target.value))}
                  />
                </div>

                <div className="vajra-form-group">
                  <label htmlFor="admin-cover-upload" className="vajra-form-label">
                    Custom Card Cover Photography
                  </label>
                  <input
                    id="admin-cover-upload"
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    ref={coverInputRef}
                    onChange={handleCoverUpload}
                    disabled={isUploadingCover}
                    style={{
                      width: '100%',
                      padding: '8px 10px',
                      borderRadius: '8px',
                      border: '1px solid #D9E2DB',
                      backgroundColor: '#FFFFFF',
                      color: '#26352D',
                      fontSize: '14px',
                    }}
                  />
                  {coverImagePath && (
                    <div style={{ display: 'flex', gap: '8px', alignItems: 'center', marginTop: '6px' }}>
                      <AdminInput
                        id="admin-cover-url"
                        value={coverImagePath}
                        onChange={(e) => setCoverImagePath(e.target.value)}
                        placeholder="/api/businesses/.../images/cover_..."
                      />
                      <AdminButton type="button" variant="outline" size="sm" onClick={handleClearCover}>
                        Clear
                      </AdminButton>
                    </div>
                  )}
                </div>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
                <AdminButton
                  type="submit"
                  variant="primary"
                  disabled={isSaving}
                  data-testid="admin-save-appearance-btn"
                >
                  {isSaving ? 'Saving Appearance...' : 'Save & Publish Appearance'}
                </AdminButton>
              </div>
            </AdminCard>
          </div>

          {/* Live Appearance Preview */}
          <aside
            style={{
              position: 'sticky',
              top: '20px',
              borderRadius: '16px',
              border: '1px solid #D9E2DB',
              backgroundColor: '#FFFFFF',
              overflow: 'hidden',
              boxShadow: '0 8px 24px rgba(15, 23, 42, 0.08)',
            }}
          >
            <div
              style={{
                padding: '10px 14px',
                backgroundColor: '#F5F3EC',
                borderBottom: '1px solid #E5E7EB',
                fontSize: '13px',
                fontWeight: 700,
                color: '#174D3A',
              }}
            >
              Live Card Appearance Preview
            </div>

            <div style={{ padding: '24px 16px', textAlign: 'center', color: '#FFFFFF', ...previewHeaderStyle }}>
              {safeLogoUrl && failedLogoUrl !== safeLogoUrl ? (
                <img
                  src={safeLogoUrl}
                  alt="Tenant logo"
                  onError={() => setFailedLogoUrl(safeLogoUrl)}
                  style={{
                    width: '64px',
                    height: '64px',
                    borderRadius: '16px',
                    objectFit: 'cover',
                    border: `2px solid ${safeCardAccent}`,
                    margin: '0 auto 10px',
                    backgroundColor: '#FFFFFF',
                  }}
                />
              ) : (
                <div
                  style={{
                    width: '64px',
                    height: '64px',
                    borderRadius: '16px',
                    border: `2px solid ${safeCardAccent}`,
                    backgroundColor: 'rgba(255,255,255,0.14)',
                    margin: '0 auto 10px',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontSize: '22px',
                    fontWeight: 800,
                  }}
                >
                  {(appearance?.business_name || activeTenantId).charAt(0).toUpperCase()}
                </div>
              )}
              <div style={{ fontSize: '16px', fontWeight: 700 }}>
                {appearance?.business_name || activeTenantId}
              </div>
              <div style={{ fontSize: '11.5px', opacity: 0.85, marginTop: '4px' }}>
                Preset: {backgroundPreset || 'default_navy'}
              </div>
            </div>

            <div style={{ padding: '14px', display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '12px' }}>
              <div
                style={{
                  padding: '9px 12px',
                  borderRadius: '8px',
                  backgroundColor: safeCardAccent,
                  color: getContrastTextColor(safeCardAccent),
                  fontWeight: 700,
                  textAlign: 'center',
                }}
              >
                Digital Card Primary CTA ({safeCardAccent})
              </div>
              <div
                style={{
                  padding: '9px 12px',
                  borderRadius: '8px',
                  backgroundColor: sanitizeHexColor(reviewPrimaryAccent, '#f97316'),
                  color: getContrastTextColor(reviewPrimaryAccent),
                  fontWeight: 700,
                  textAlign: 'center',
                }}
              >
                Review Flow Accent ({sanitizeHexColor(reviewPrimaryAccent, '#f97316')})
              </div>
              <div style={{ textAlign: 'center', fontSize: '11px', color: '#64748B' }}>
                Powered by <strong>Vajra Tech</strong>
              </div>
            </div>
          </aside>
        </form>
      )}
    </div>
  );
}
