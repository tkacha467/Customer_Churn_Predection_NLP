import { useState, useEffect, useCallback, useRef } from 'react';
import { usePortalSession } from '../PortalSessionContext';
import { apiFetch } from '../../../lib/api';
import {
  AdminCard,
  AdminButton,
  AdminInput,
  AdminNotification,
} from '../../admin/common';
import {
  SaveIcon,
  PlusIcon,
  CheckIcon,
  CloseIcon,
  ExternalLinkIcon,
  QrCodeIcon,
  EyeIcon,
  ShieldIcon,
} from '../PortalIcons';
import {
  sanitizeExternalUrl,
  sanitizeAssetUrl,
  sanitizeHexColor,
  getHeaderBackgroundStyle,
  getContrastTextColor,
} from '../../../lib/appearancePresets';

const DOCUMENT_CATEGORIES = [
  { id: 'food_menu', label: 'Menu & Offerings' },
  { id: 'service_guide', label: 'Service & Product Guide' },
  { id: 'brochure', label: 'Brochure & Services' },
  { id: 'catalogue', label: 'Product Catalogue' },
  { id: 'dessert_menu', label: 'Dessert Menu' },
  { id: 'drinks_menu', label: 'Drinks Menu' },
  { id: 'other', label: 'Other Document' },
];

function getDocumentCategoryLabel(docType) {
  const match = DOCUMENT_CATEGORIES.find((c) => c.id === docType);
  return match ? match.label : (docType || 'Other Document');
}

function formatBytes(bytes) {
  if (!bytes || bytes === 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

/**
 * Product B Manager (Embedded in Unified Client Portal)
 * Handles legitimate customer-facing card operations:
 * - card-editor: Business details, operating hours, welcome greeting, contact & location
 * - card-links: WhatsApp, WhatsApp Group, Instagram, Facebook, YouTube & Featured links
 * - card-publish: PDF document hub, live publication toggle & dynamic Card QR access
 *
 * Strictly excludes appearance/theme/preset/accent/cover controls (managed by Platform Admin).
 */
export function ProductBDigitalCardManager({
  activeSubTab = 'card-editor',
  businessId: propBusinessId,
  onNavigateTab,
}) {
  const {
    activeTenant,
    user,
    hasEntitlement,
    handleSessionExpired,
    refreshSession,
  } = usePortalSession();

  const businessId = propBusinessId || activeTenant?.id || 'default_business';
  const userRole = (activeTenant?.role || 'member').toLowerCase();
  const canEdit = userRole === 'owner' || !!user?.is_platform_admin;
  const hasReviewEntitlement = hasEntitlement('review_manager');

  const productBBase = (
    import.meta.env.VITE_PRODUCT_B_BASE_URL ||
    (typeof window !== 'undefined' && ['127.0.0.1', 'localhost'].includes(window.location.hostname)
      ? `${window.location.protocol}//${window.location.hostname}:5174`
      : window.location.origin)
  ).replace(/\/+$/, '');
  const canonicalCardUrl = `${productBBase}/b/${encodeURIComponent(businessId)}/card`;

  // Profile / Content state
  const [displayName, setDisplayName] = useState('');
  const [category, setCategory] = useState('');
  const [openingHours, setOpeningHours] = useState('');
  const [welcomeMessage, setWelcomeMessage] = useState('');
  const [tagline, setTagline] = useState('');
  const [phoneNumber, setPhoneNumber] = useState('');
  const [email, setEmail] = useState('');
  const [websiteUrl, setWebsiteUrl] = useState('');
  const [address, setAddress] = useState('');
  const [mapUrl, setMapUrl] = useState('');
  const [whatsappUrl, setWhatsappUrl] = useState('');
  const [whatsappGroupUrl, setWhatsappGroupUrl] = useState('');
  const [instagramUrl, setInstagramUrl] = useState('');
  const [facebookUrl, setFacebookUrl] = useState('');
  const [youtubeUrl, setYoutubeUrl] = useState('');
  const [customLinks, setCustomLinks] = useState([]);
  const [newLinkTitle, setNewLinkTitle] = useState('');
  const [newLinkUrl, setNewLinkUrl] = useState('');
  const [showReviewButton, setShowReviewButton] = useState(true);
  const [isPublished, setIsPublished] = useState(false);

  // Read-only server appearance state (for faithful live preview only — never sent on save)
  const [readOnlyAppearance, setReadOnlyAppearance] = useState({
    logo_path: '',
    cover_image_path: '',
    background_preset: 'default_navy',
    overlay_opacity: 0.75,
    primary_accent: '#078BFF',
  });

  // Document state
  const [documents, setDocuments] = useState([]);
  const [isLoadingDocs, setIsLoadingDocs] = useState(false);
  const [uploadFile, setUploadFile] = useState(null);
  const [uploadDisplayName, setUploadDisplayName] = useState('');
  const [uploadCategory, setUploadCategory] = useState('food_menu');
  const [uploadIsPublished, setUploadIsPublished] = useState(false);
  const [isUploadingDoc, setIsUploadingDoc] = useState(false);
  const [uploadError, setUploadError] = useState('');
  const [editingDocId, setEditingDocId] = useState(null);
  const [editDocName, setEditDocName] = useState('');
  const [editDocCategory, setEditDocCategory] = useState('food_menu');
  const fileInputRef = useRef(null);

  // QR state (Dynamic Product C gateway, read-only for card sharing)
  const [cardQrDataUrl, setCardQrDataUrl] = useState('');
  const [isLoadingQr, setIsLoadingQr] = useState(false);
  const [qrGatewayUrl, setQrGatewayUrl] = useState('');
  const [qrServiceError, setQrServiceError] = useState(false);
  const [copiedUrl, setCopiedUrl] = useState(false);
  const [failedLogoUrl, setFailedLogoUrl] = useState('');

  // UI feedback
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [saveSuccess, setSaveSuccess] = useState('');
  const [saveError, setSaveError] = useState('');

  const loadDocuments = useCallback(async () => {
    setIsLoadingDocs(true);
    try {
      const res = await apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/documents`);
      if (res.status === 401) {
        handleSessionExpired?.();
        return;
      }
      if (res.ok) {
        const docs = await res.json();
        setDocuments(Array.isArray(docs) ? docs : []);
      }
    } catch {
      // Keep existing state cleanly
    } finally {
      setIsLoadingDocs(false);
    }
  }, [businessId, handleSessionExpired]);

  const loadProfile = useCallback(async () => {
    setIsLoading(true);
    setSaveError('');
    try {
      const res = await apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/profile`);
      if (res.status === 401) {
        handleSessionExpired?.();
        return;
      }
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Could not load Digital Business Card settings.');
      }
      const p = await res.json();
      setDisplayName(p.display_name || '');
      setCategory(p.category || '');
      setOpeningHours(p.opening_hours || '');
      setWelcomeMessage(p.welcome_message || '');
      setTagline(p.tagline || '');
      setPhoneNumber(p.phone_number || '');
      setEmail(p.email || '');
      setWebsiteUrl(p.website_url || '');
      setAddress(p.address || '');
      setMapUrl(p.map_url || '');
      setWhatsappUrl(p.whatsapp_url || '');
      setWhatsappGroupUrl(p.whatsapp_group_url || '');
      setInstagramUrl(p.instagram_url || '');
      setFacebookUrl(p.facebook_url || '');
      setYoutubeUrl(p.youtube_url || '');
      setCustomLinks(Array.isArray(p.custom_links) ? p.custom_links : []);
      setShowReviewButton(p.show_review_button !== false);
      setIsPublished(Boolean(p.is_published));
      setReadOnlyAppearance({
        logo_path: p.logo_path || '',
        cover_image_path: p.cover_image_path || '',
        background_preset: p.background_preset || 'default_navy',
        overlay_opacity: typeof p.overlay_opacity === 'number' ? p.overlay_opacity : 0.75,
        primary_accent: p.primary_accent || '#078BFF',
      });
    } catch (err) {
      setSaveError(err.message || 'Failed to load Digital Business Card data.');
    } finally {
      setIsLoading(false);
    }
  }, [businessId, handleSessionExpired]);

  useEffect(() => {
    loadProfile();
    loadDocuments();
  }, [loadProfile, loadDocuments]);

  useEffect(() => {
    if (activeSubTab !== 'card-publish') return;
    let active = true;
    let objectUrlToRevoke = '';
    setIsLoadingQr(true);
    setQrServiceError(false);

    apiFetch(`/api/tenants/${encodeURIComponent(businessId)}/qr/card-asset?size=400`)
      .then(async (res) => {
        if (!active) return;
        if (!res.ok) throw new Error('QR gateway unavailable');
        const blob = await res.blob();
        const objectUrl = URL.createObjectURL(blob);
        objectUrlToRevoke = objectUrl;
        setCardQrDataUrl(objectUrl);

        apiFetch(`/api/tenants/${encodeURIComponent(businessId)}/qr/card-info`)
          .then(async (infoRes) => {
            if (infoRes.ok && active) {
              const info = await infoRes.json();
              if (info.redirect_url) setQrGatewayUrl(info.redirect_url);
            }
          })
          .catch(() => {});
      })
      .catch(() => {
        if (!active) return;
        setCardQrDataUrl('');
        setQrGatewayUrl('');
        setQrServiceError(true);
      })
      .finally(() => {
        if (active) setIsLoadingQr(false);
      });

    return () => {
      active = false;
      if (objectUrlToRevoke) URL.revokeObjectURL(objectUrlToRevoke);
    };
  }, [activeSubTab, businessId]);

  const handleSaveProfile = async (overridePublished = null) => {
    if (!canEdit) return;
    setIsSaving(true);
    setSaveSuccess('');
    setSaveError('');

    const targetPublished = overridePublished !== null ? overridePublished : isPublished;

    // Strictly omit appearance fields (background_preset, overlay_opacity, primary_accent, cover_image_path)
    const payload = {
      tagline: tagline.trim(),
      display_name: displayName.trim(),
      category: category.trim(),
      opening_hours: openingHours.trim(),
      welcome_message: welcomeMessage.trim(),
      email: email.trim(),
      phone_number: phoneNumber.trim(),
      website_url: websiteUrl.trim(),
      address: address.trim(),
      map_url: mapUrl.trim(),
      whatsapp_url: whatsappUrl.trim(),
      whatsapp_group_url: whatsappGroupUrl.trim(),
      instagram_url: instagramUrl.trim(),
      facebook_url: facebookUrl.trim(),
      youtube_url: youtubeUrl.trim(),
      custom_links: customLinks,
      show_review_button: Boolean(showReviewButton),
      is_published: Boolean(targetPublished),
    };

    try {
      const res = await apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/profile`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (res.status === 401) {
        handleSessionExpired?.();
        return;
      }

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Failed to save Digital Business Card changes.');
      }

      const updated = await res.json();
      setDisplayName(updated.display_name || '');
      setCategory(updated.category || '');
      setOpeningHours(updated.opening_hours || '');
      setWelcomeMessage(updated.welcome_message || '');
      setTagline(updated.tagline || '');
      setPhoneNumber(updated.phone_number || '');
      setEmail(updated.email || '');
      setWebsiteUrl(updated.website_url || '');
      setAddress(updated.address || '');
      setMapUrl(updated.map_url || '');
      setWhatsappUrl(updated.whatsapp_url || '');
      setWhatsappGroupUrl(updated.whatsapp_group_url || '');
      setInstagramUrl(updated.instagram_url || '');
      setFacebookUrl(updated.facebook_url || '');
      setYoutubeUrl(updated.youtube_url || '');
      setCustomLinks(Array.isArray(updated.custom_links) ? updated.custom_links : []);
      setShowReviewButton(updated.show_review_button !== false);
      setIsPublished(Boolean(updated.is_published));
      setSaveSuccess(
        overridePublished !== null
          ? overridePublished
            ? 'Digital Business Card is now published live.'
            : 'Digital Business Card is now unpublished (draft mode).'
          : 'Digital Business Card settings saved.'
      );
      refreshSession?.({ silent: true });
    } catch (err) {
      setSaveError(err.message || 'Could not save Digital Business Card settings.');
    } finally {
      setIsSaving(false);
    }
  };

  const handleAddCustomLink = () => {
    const title = newLinkTitle.trim();
    const url = sanitizeExternalUrl(newLinkUrl);
    if (!title) {
      setSaveError('Please enter a title for the featured link.');
      return;
    }
    if (!url) {
      setSaveError('Please enter a valid http(s) URL for the featured link.');
      return;
    }
    setSaveError('');
    setCustomLinks((prev) => [...prev, { title, url, icon: 'link' }]);
    setNewLinkTitle('');
    setNewLinkUrl('');
  };

  const handleRemoveCustomLink = (index) => {
    setCustomLinks((prev) => prev.filter((_, idx) => idx !== index));
  };

  const handleUploadDocument = async (e) => {
    e.preventDefault();
    if (!canEdit || !uploadFile) return;
    setUploadError('');
    setSaveError('');
    setIsUploadingDoc(true);

    const formData = new FormData();
    formData.append('file', uploadFile);
    formData.append('document_type', uploadCategory);
    formData.append('display_name', uploadDisplayName.trim() || uploadFile.name.replace(/\.pdf$/i, ''));
    formData.append('is_published', uploadIsPublished ? 'true' : 'false');

    try {
      const res = await apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/documents`, {
        method: 'POST',
        body: formData,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'PDF upload failed.');
      }
      const created = await res.json().catch(() => ({}));
      setUploadFile(null);
      setUploadDisplayName('');
      setUploadIsPublished(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
      await loadDocuments();
      setSaveSuccess(
        created?.is_published
          ? 'PDF document uploaded and published live on your Digital Card.'
          : 'PDF document uploaded as Private (Draft). Click Hidden -> Live when ready to expose publicly.'
      );
    } catch (err) {
      setUploadError(err.message || 'Could not upload PDF document.');
    } finally {
      setIsUploadingDoc(false);
    }
  };

  const handleToggleDocPublish = async (doc) => {
    if (!canEdit) return;
    try {
      const res = await apiFetch(
        `/api/businesses/${encodeURIComponent(businessId)}/documents/${encodeURIComponent(doc.id)}`,
        {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ is_published: !doc.is_published }),
        }
      );
      if (res.ok) {
        await loadDocuments();
      }
    } catch {
      setSaveError('Failed to update document visibility.');
    }
  };

  const handleSaveDocRename = async () => {
    if (!canEdit || !editingDocId || !editDocName.trim()) return;
    try {
      const res = await apiFetch(
        `/api/businesses/${encodeURIComponent(businessId)}/documents/${encodeURIComponent(editingDocId)}`,
        {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            display_name: editDocName.trim(),
            document_type: editDocCategory,
          }),
        }
      );
      if (res.ok) {
        setEditingDocId(null);
        await loadDocuments();
      }
    } catch {
      setSaveError('Failed to rename document.');
    }
  };

  const handleDeleteDoc = async (doc) => {
    if (!canEdit) return;
    if (!window.confirm(`Delete "${doc.display_name}"? This cannot be undone.`)) return;
    try {
      const res = await apiFetch(
        `/api/businesses/${encodeURIComponent(businessId)}/documents/${encodeURIComponent(doc.id)}`,
        { method: 'DELETE' }
      );
      if (res.ok) {
        await loadDocuments();
      }
    } catch {
      setSaveError('Failed to delete document.');
    }
  };

  const handleCopyCardUrl = () => {
    if (navigator.clipboard) {
      navigator.clipboard.writeText(canonicalCardUrl).then(() => {
        setCopiedUrl(true);
        setTimeout(() => setCopiedUrl(false), 2000);
      });
    }
  };

  const handleDownloadQrPng = () => {
    if (!cardQrDataUrl) return;
    const link = document.createElement('a');
    link.href = cardQrDataUrl;
    link.download = `${businessId}-digital-card-qr.png`;
    link.click();
  };

  const previewHeaderStyle = getHeaderBackgroundStyle(
    readOnlyAppearance.cover_image_path,
    readOnlyAppearance.background_preset,
    readOnlyAppearance.overlay_opacity
  );
  const previewAccent = sanitizeHexColor(readOnlyAppearance.primary_accent, '#078BFF');
  const previewAccentText = getContrastTextColor(previewAccent);
  const previewLogoUrl = sanitizeAssetUrl(readOnlyAppearance.logo_path);

  if (isLoading) {
    return (
      <div className="vajra-portal-view-container">
        <div className="vajra-loading-state">Loading Digital Business Card settings...</div>
      </div>
    );
  }

  return (
    <div className="vajra-portal-view-container" data-testid="product-b-manager">
      {/* Sub-navigation bar inside Product B workspace */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '12px',
          marginBottom: '18px',
        }}
      >
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          {[
            { id: 'card-editor', label: 'Card Details & Contact' },
            { id: 'card-links', label: 'Links & Social Channels' },
            { id: 'card-publish', label: 'Documents & Card Publish' },
          ].map((item) => (
            <AdminButton
              key={item.id}
              type="button"
              variant={activeSubTab === item.id ? 'primary' : 'outline'}
              size="sm"
              onClick={() => onNavigateTab?.(item.id)}
              data-testid={`product-b-subtab-${item.id}`}
            >
              {item.label}
            </AdminButton>
          ))}
        </div>

        <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
          <a
            href={canonicalCardUrl}
            target="_blank"
            rel="noopener noreferrer"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px',
              padding: '7px 12px',
              borderRadius: '8px',
              border: '1px solid #D9E2DB',
              backgroundColor: '#FFFFFF',
              color: '#174D3A',
              fontSize: '12.5px',
              fontWeight: 600,
              textDecoration: 'none',
            }}
          >
            <EyeIcon size={14} />
            <span>Open Live Card</span>
            <ExternalLinkIcon size={12} />
          </a>

          {canEdit && activeSubTab !== 'card-publish' && (
            <AdminButton
              type="button"
              variant="primary"
              size="sm"
              onClick={() => handleSaveProfile(null)}
              disabled={isSaving}
              icon={<SaveIcon size={14} />}
              data-testid="product-b-save-btn"
            >
              {isSaving ? 'Saving...' : 'Save Changes'}
            </AdminButton>
          )}
        </div>
      </div>

      {!canEdit && (
        <div style={{ marginBottom: '14px' }}>
          <AdminNotification
            type="warning"
            message={`Viewing with ${userRole.toUpperCase()} permissions. Only the Business Owner can modify Digital Business Card settings.`}
          />
        </div>
      )}

      {saveSuccess && (
        <div style={{ marginBottom: '14px' }} data-testid="product-b-save-success">
          <AdminNotification type="success" message={saveSuccess} />
        </div>
      )}

      {saveError && (
        <div style={{ marginBottom: '14px' }} data-testid="product-b-save-error">
          <AdminNotification type="error" message={saveError} />
        </div>
      )}

      {/* Split Layout: Main Form + Read-Only Live Card Preview */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'minmax(0, 1fr) 320px',
          gap: '20px',
          alignItems: 'start',
        }}
        className="vajra-card-manager-grid"
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: '18px', minWidth: 0 }}>
          {/* TAB 1: CARD DETAILS & CONTACT */}
          {activeSubTab === 'card-editor' && (
            <>
              <AdminCard
                title="Digital Card Identity & Presentation"
                subtitle="Configure the public title, trade category, hours, and welcome message shown on your Digital Business Card. Brand logo is managed under Business Profile."
              >
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '14px' }}>
                  <AdminInput
                    id="card-display-name"
                    label="Public Card Name"
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    disabled={!canEdit}
                    placeholder={activeTenant?.business_name || 'Your Business Name'}
                    maxLength={150}
                  />
                  <AdminInput
                    id="card-category"
                    label="Category / Specialty"
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    disabled={!canEdit}
                    placeholder="e.g. Artisanal Cafe, Legal Advisory"
                    maxLength={100}
                  />
                  <AdminInput
                    id="card-opening-hours"
                    label="Opening Hours"
                    value={openingHours}
                    onChange={(e) => setOpeningHours(e.target.value)}
                    disabled={!canEdit}
                    placeholder="e.g. Mon - Sun: 8:00 AM - 10:00 PM"
                    maxLength={150}
                  />
                  <AdminInput
                    id="card-tagline"
                    label="Short Tagline"
                    value={tagline}
                    onChange={(e) => setTagline(e.target.value)}
                    disabled={!canEdit}
                    placeholder="Used in vCard and header subline"
                    maxLength={250}
                  />
                </div>

                <div className="vajra-form-group" style={{ marginTop: '14px' }}>
                  <label htmlFor="card-welcome-msg" className="vajra-form-label">
                    Welcome Message
                  </label>
                  <textarea
                    id="card-welcome-msg"
                    className="vajra-textarea"
                    rows={3}
                    value={welcomeMessage}
                    onChange={(e) => setWelcomeMessage(e.target.value)}
                    disabled={!canEdit}
                    placeholder="Welcome! Tap any action below to call, message, or save our contact."
                    maxLength={1000}
                  />
                </div>

                <div
                  style={{
                    marginTop: '14px',
                    padding: '12px 14px',
                    borderRadius: '10px',
                    border: '1px solid #D9E2DB',
                    backgroundColor: '#FAF9F6',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: '12px',
                    flexWrap: 'wrap',
                  }}
                >
                  <div>
                    <div style={{ fontSize: '13px', fontWeight: 700, color: '#1F2933' }}>
                      Google Review Quick Action on Card
                    </div>
                    <div style={{ fontSize: '12px', color: '#5F6F66' }}>
                      {hasReviewEntitlement
                        ? 'Show or hide the Google Review button on your public Digital Business Card.'
                        : 'Requires Google Review Manager entitlement to display the review destination button.'}
                    </div>
                  </div>
                  <label style={{ display: 'inline-flex', alignItems: 'center', gap: '8px', cursor: canEdit ? 'pointer' : 'default' }}>
                    <input
                      type="checkbox"
                      checked={showReviewButton}
                      onChange={(e) => setShowReviewButton(e.target.checked)}
                      disabled={!canEdit}
                    />
                    <span style={{ fontSize: '13px', fontWeight: 600, color: '#174D3A' }}>
                      {showReviewButton ? 'Visible' : 'Hidden'}
                    </span>
                  </label>
                </div>

                <div
                  style={{
                    marginTop: '14px',
                    padding: '10px 14px',
                    borderRadius: '10px',
                    border: '1px dashed #CBD5E1',
                    backgroundColor: '#F8FAFC',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '10px',
                    fontSize: '12px',
                    color: '#475569',
                  }}
                >
                  <ShieldIcon size={15} />
                  <span>
                    Visual appearance (theme preset, cover image, overlay, and brand accent colors) is centrally managed by the VAJRA AI Admin team.
                  </span>
                </div>
              </AdminCard>

              <AdminCard
                title="Direct Contact & Directions"
                subtitle="Details powering 1-tap Call, Email, Website, vCard download, and Google Maps navigation."
              >
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '14px' }}>
                  <AdminInput
                    id="card-phone"
                    label="Business Phone Number"
                    type="tel"
                    value={phoneNumber}
                    onChange={(e) => setPhoneNumber(e.target.value)}
                    disabled={!canEdit}
                    placeholder="+91 98765 43210"
                    maxLength={25}
                  />
                  <AdminInput
                    id="card-email"
                    label="Official Email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    disabled={!canEdit}
                    placeholder="hello@yourbusiness.com"
                    maxLength={256}
                  />
                  <AdminInput
                    id="card-website"
                    label="Website URL"
                    type="url"
                    value={websiteUrl}
                    onChange={(e) => setWebsiteUrl(e.target.value)}
                    disabled={!canEdit}
                    placeholder="https://www.yourbusiness.com"
                    maxLength={500}
                  />
                  <AdminInput
                    id="card-map-url"
                    label="Google Maps Directions URL"
                    type="url"
                    value={mapUrl}
                    onChange={(e) => setMapUrl(e.target.value)}
                    disabled={!canEdit}
                    placeholder="https://maps.google.com/?q=..."
                    maxLength={2000}
                  />
                </div>

                <div className="vajra-form-group" style={{ marginTop: '14px' }}>
                  <label htmlFor="card-address" className="vajra-form-label">
                    Physical Street Address
                  </label>
                  <textarea
                    id="card-address"
                    className="vajra-textarea"
                    rows={2}
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    disabled={!canEdit}
                    placeholder="Shop 12, Main Market Road, City, State"
                    maxLength={500}
                  />
                </div>
              </AdminCard>
            </>
          )}

          {/* TAB 2: WHATSAPP, SOCIAL & FEATURED LINKS */}
          {activeSubTab === 'card-links' && (
            <>
              <AdminCard
                title="WhatsApp & Social Media Channels"
                subtitle="Leave any field empty to automatically hide that button from your public Digital Business Card."
              >
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '14px' }}>
                  <AdminInput
                    id="card-whatsapp"
                    label="WhatsApp Direct Chat URL"
                    value={whatsappUrl}
                    onChange={(e) => setWhatsappUrl(e.target.value)}
                    disabled={!canEdit}
                    placeholder="https://wa.me/919876543210"
                    maxLength={500}
                  />
                  <AdminInput
                    id="card-whatsapp-group"
                    label="WhatsApp Group / Community URL"
                    type="url"
                    value={whatsappGroupUrl}
                    onChange={(e) => setWhatsappGroupUrl(e.target.value)}
                    disabled={!canEdit}
                    placeholder="https://chat.whatsapp.com/..."
                    maxLength={500}
                  />
                  <AdminInput
                    id="card-instagram"
                    label="Instagram URL"
                    type="url"
                    value={instagramUrl}
                    onChange={(e) => setInstagramUrl(e.target.value)}
                    disabled={!canEdit}
                    placeholder="https://instagram.com/yourhandle"
                    maxLength={500}
                  />
                  <AdminInput
                    id="card-facebook"
                    label="Facebook URL"
                    type="url"
                    value={facebookUrl}
                    onChange={(e) => setFacebookUrl(e.target.value)}
                    disabled={!canEdit}
                    placeholder="https://facebook.com/yourpage"
                    maxLength={500}
                  />
                  <AdminInput
                    id="card-youtube"
                    label="YouTube URL"
                    type="url"
                    value={youtubeUrl}
                    onChange={(e) => setYoutubeUrl(e.target.value)}
                    disabled={!canEdit}
                    placeholder="https://youtube.com/@yourchannel"
                    maxLength={500}
                  />
                </div>
              </AdminCard>

              <AdminCard
                title="Featured Custom Links"
                subtitle="Add external booking links, delivery portals, or announcements displayed in the Featured Links list."
              >
                <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', marginBottom: '14px' }}>
                  {customLinks.length === 0 ? (
                    <div style={{ fontSize: '13px', color: '#718078', padding: '12px', border: '1px dashed #D9E2DB', borderRadius: '8px' }}>
                      No featured links configured yet.
                    </div>
                  ) : (
                    customLinks.map((link, idx) => (
                      <div
                        key={`${link.url}-${idx}`}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          gap: '10px',
                          padding: '10px 12px',
                          borderRadius: '8px',
                          border: '1px solid #E3E8E3',
                          backgroundColor: '#FFFFFF',
                        }}
                      >
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontSize: '13.5px', fontWeight: 700, color: '#1F2933' }}>
                            {link.title}
                          </div>
                          <div style={{ fontSize: '12px', color: '#5F6F66', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {link.url}
                          </div>
                        </div>
                        {canEdit && (
                          <button
                            type="button"
                            onClick={() => handleRemoveCustomLink(idx)}
                            aria-label={`Remove ${link.title}`}
                            style={{
                              border: '1px solid #FCA5A5',
                              backgroundColor: '#FEF2F2',
                              color: '#B91C1C',
                              borderRadius: '6px',
                              padding: '4px 8px',
                              cursor: 'pointer',
                            }}
                          >
                            <CloseIcon size={14} />
                          </button>
                        )}
                      </div>
                    ))
                  )}
                </div>

                {canEdit && (
                  <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'flex-end' }}>
                    <div style={{ flex: '1 1 180px' }}>
                      <AdminInput
                        id="new-custom-link-title"
                        label="Link Title"
                        value={newLinkTitle}
                        onChange={(e) => setNewLinkTitle(e.target.value)}
                        placeholder="e.g. Book a Table"
                        maxLength={50}
                      />
                    </div>
                    <div style={{ flex: '2 1 240px' }}>
                      <AdminInput
                        id="new-custom-link-url"
                        label="Destination URL"
                        type="url"
                        value={newLinkUrl}
                        onChange={(e) => setNewLinkUrl(e.target.value)}
                        placeholder="https://booking.yourbusiness.com"
                        maxLength={500}
                      />
                    </div>
                    <AdminButton
                      type="button"
                      variant="outline"
                      onClick={handleAddCustomLink}
                      icon={<PlusIcon size={14} />}
                      disabled={!newLinkTitle.trim() || !newLinkUrl.trim()}
                    >
                      Add Link
                    </AdminButton>
                  </div>
                )}
              </AdminCard>
            </>
          )}

          {/* TAB 3: PDF DOCUMENTS, PUBLISH STATUS & DYNAMIC CARD QR */}
          {activeSubTab === 'card-publish' && (
            <>
              <AdminCard
                title="Public Availability & Card QR Code"
                subtitle="Control whether customers can view your Digital Business Card and copy or download your managed Card QR."
              >
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: '14px',
                    flexWrap: 'wrap',
                    padding: '14px',
                    borderRadius: '10px',
                    backgroundColor: isPublished ? '#ECFDF5' : '#FEF3C7',
                    border: `1px solid ${isPublished ? '#A7F3D0' : '#FDE68A'}`,
                    marginBottom: '16px',
                  }}
                >
                  <div>
                    <div style={{ fontSize: '14px', fontWeight: 700, color: '#1F2933' }}>
                      Card Status: {isPublished ? 'Published Live' : 'Draft (Private)'}
                    </div>
                    <div style={{ fontSize: '12.5px', color: '#4B5563' }}>
                      {isPublished
                        ? 'Your Digital Business Card is active and accessible via link or QR scan.'
                        : 'Publish your card when you are ready for customers to view it.'}
                    </div>
                  </div>
                  {canEdit && (
                    <AdminButton
                      type="button"
                      variant={isPublished ? 'outline' : 'primary'}
                      onClick={() => handleSaveProfile(!isPublished)}
                      disabled={isSaving}
                      icon={<CheckIcon size={14} />}
                      data-testid="product-b-publish-toggle"
                    >
                      {isPublished ? 'Unpublish Card' : 'Publish Card Live'}
                    </AdminButton>
                  )}
                </div>

                <div style={{ marginBottom: '16px' }}>
                  <label className="vajra-form-label">Canonical Public Card URL</label>
                  <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                    <input
                      type="text"
                      readOnly
                      value={canonicalCardUrl}
                      className="vajra-input"
                      style={{ flex: '1 1 260px', fontFamily: 'monospace', fontSize: '12.5px' }}
                    />
                    <AdminButton type="button" variant="outline" size="sm" onClick={handleCopyCardUrl}>
                      {copiedUrl ? 'Copied' : 'Copy Link'}
                    </AdminButton>
                  </div>
                </div>

                <div style={{ paddingTop: '12px', borderTop: '1px solid #E5EAE6' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '10px', fontSize: '13px', fontWeight: 700, color: '#174D3A' }}>
                    <QrCodeIcon size={16} />
                    <span>Managed Product B Card QR</span>
                  </div>
                  {isLoadingQr ? (
                    <div style={{ fontSize: '13px', color: '#64748b' }}>Connecting to QR gateway...</div>
                  ) : cardQrDataUrl ? (
                    <div style={{ display: 'flex', gap: '16px', alignItems: 'center', flexWrap: 'wrap' }}>
                      <img
                        src={cardQrDataUrl}
                        alt={`Digital card QR for ${businessId}`}
                        style={{
                          width: '132px',
                          height: '132px',
                          borderRadius: '10px',
                          border: '1px solid #D9E2DB',
                          backgroundColor: '#FFFFFF',
                          padding: '6px',
                        }}
                      />
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                        <AdminButton type="button" variant="primary" size="sm" onClick={handleDownloadQrPng}>
                          Download Card QR PNG
                        </AdminButton>
                        {qrGatewayUrl && (
                          <span style={{ fontSize: '11.5px', color: '#5F6F66' }}>
                            Gateway: {qrGatewayUrl}
                          </span>
                        )}
                      </div>
                    </div>
                  ) : (
                    <AdminNotification
                      type="warning"
                      message={qrServiceError
                        ? 'Dynamic QR gateway is currently unreachable. Share the direct public card URL above.'
                        : 'QR asset unavailable.'}
                    />
                  )}
                </div>
              </AdminCard>

              <AdminCard
                title={`Digital Menus & PDF Documents (${documents.length})`}
                subtitle="Upload PDF menus, catalogs, or brochures for 1-tap customer viewing on your Digital Card."
              >
                {uploadError && (
                  <div style={{ marginBottom: '12px' }}>
                    <AdminNotification type="error" message={uploadError} />
                  </div>
                )}

                {canEdit && (
                  <form
                    onSubmit={handleUploadDocument}
                    style={{
                      padding: '14px',
                      borderRadius: '10px',
                      border: '1px solid #D9E2DB',
                      backgroundColor: '#FAF9F6',
                      marginBottom: '16px',
                      display: 'grid',
                      gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
                      gap: '12px',
                      alignItems: 'end',
                    }}
                  >
                    <div className="vajra-form-group" style={{ marginBottom: 0 }}>
                      <label htmlFor="doc-upload-file" className="vajra-form-label">Select PDF (Max 10 MiB)</label>
                      <input
                        id="doc-upload-file"
                        type="file"
                        accept="application/pdf"
                        ref={fileInputRef}
                        onChange={(e) => {
                          setUploadError('');
                          setUploadFile(e.target.files?.[0] || null);
                        }}
                        required
                      />
                    </div>
                    <div className="vajra-form-group" style={{ marginBottom: 0 }}>
                      <label htmlFor="doc-upload-category" className="vajra-form-label">Category</label>
                      <select
                        id="doc-upload-category"
                        className="vajra-input"
                        value={uploadCategory}
                        onChange={(e) => setUploadCategory(e.target.value)}
                      >
                        {DOCUMENT_CATEGORIES.map((cat) => (
                          <option key={cat.id} value={cat.id}>{cat.label}</option>
                        ))}
                      </select>
                    </div>
                    <AdminInput
                      id="doc-upload-name"
                      label="Display Title"
                      value={uploadDisplayName}
                      onChange={(e) => setUploadDisplayName(e.target.value)}
                      placeholder="e.g. Dining Menu 2026"
                      maxLength={100}
                    />
                    <label
                      htmlFor="doc-upload-publish"
                      style={{
                        gridColumn: '1 / -1',
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '8px',
                        fontSize: '12.5px',
                        fontWeight: 600,
                        color: '#1F2933',
                        cursor: 'pointer',
                      }}
                    >
                      <input
                        id="doc-upload-publish"
                        data-testid="doc-upload-publish-checkbox"
                        type="checkbox"
                        checked={uploadIsPublished}
                        onChange={(e) => setUploadIsPublished(e.target.checked)}
                      />
                      <span>Publish on public Digital Card immediately (leave unchecked to keep Private / Draft)</span>
                    </label>
                    <AdminButton
                      type="submit"
                      variant="primary"
                      disabled={isUploadingDoc || !uploadFile}
                    >
                      {isUploadingDoc ? 'Uploading...' : 'Upload PDF'}
                    </AdminButton>
                  </form>
                )}

                {isLoadingDocs ? (
                  <div style={{ fontSize: '13px', color: '#64748b' }}>Loading documents...</div>
                ) : documents.length === 0 ? (
                  <div style={{ fontSize: '13px', color: '#718078', padding: '14px', border: '1px dashed #D9E2DB', borderRadius: '8px' }}>
                    No PDF documents uploaded yet.
                  </div>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                    {documents.map((doc) => (
                      <div
                        key={doc.id}
                        data-testid="doc-list-item"
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          gap: '12px',
                          flexWrap: 'wrap',
                          padding: '12px',
                          borderRadius: '8px',
                          border: '1px solid #E3E8E3',
                          backgroundColor: '#FFFFFF',
                        }}
                      >
                        <div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                            <span style={{ fontSize: '13.5px', fontWeight: 700, color: '#1F2933' }}>
                              {doc.display_name}
                            </span>
                            <span
                              style={{
                                fontSize: '11px',
                                fontWeight: 700,
                                padding: '2px 8px',
                                borderRadius: '999px',
                                backgroundColor: doc.is_published ? '#DCFCE7' : '#FEF3C7',
                                color: doc.is_published ? '#166534' : '#92400E',
                              }}
                            >
                              {doc.is_published ? 'Public (Live)' : 'Private (Draft)'}
                            </span>
                          </div>
                          <div style={{ fontSize: '12px', color: '#5F6F66' }}>
                            {getDocumentCategoryLabel(doc.document_type)} ({doc.document_type}) &bull; {doc.original_filename} &bull; {formatBytes(doc.file_size_bytes)}
                          </div>
                        </div>
                        {canEdit && (
                          <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                            <AdminButton
                              type="button"
                              variant={doc.is_published ? 'primary' : 'outline'}
                              size="sm"
                              onClick={() => handleToggleDocPublish(doc)}
                            >
                              {doc.is_published ? 'Live' : 'Hidden'}
                            </AdminButton>
                            <AdminButton
                              type="button"
                              variant="outline"
                              size="sm"
                              onClick={() => {
                                setEditingDocId(doc.id);
                                setEditDocName(doc.display_name);
                                setEditDocCategory(
                                  DOCUMENT_CATEGORIES.some((c) => c.id === doc.document_type)
                                    ? doc.document_type
                                    : 'other'
                                );
                              }}
                            >
                              Rename
                            </AdminButton>
                            <AdminButton
                              type="button"
                              variant="outline"
                              size="sm"
                              onClick={() => handleDeleteDoc(doc)}
                            >
                              Delete
                            </AdminButton>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {editingDocId && (
                  <div
                    style={{
                      marginTop: '14px',
                      padding: '14px',
                      borderRadius: '10px',
                      border: '1px solid #174D3A',
                      backgroundColor: '#FAF9F6',
                    }}
                  >
                    <div style={{ fontSize: '13px', fontWeight: 700, marginBottom: '10px' }}>
                      Edit Document Details
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '10px', alignItems: 'end' }}>
                      <AdminInput
                        id="edit-doc-name"
                        label="Display Title"
                        value={editDocName}
                        onChange={(e) => setEditDocName(e.target.value)}
                        maxLength={100}
                      />
                      <div className="vajra-form-group" style={{ marginBottom: 0 }}>
                        <label htmlFor="edit-doc-category" className="vajra-form-label">Category</label>
                        <select
                          id="edit-doc-category"
                          className="vajra-input"
                          value={editDocCategory}
                          onChange={(e) => setEditDocCategory(e.target.value)}
                        >
                          {DOCUMENT_CATEGORIES.map((cat) => (
                            <option key={cat.id} value={cat.id}>{cat.label}</option>
                          ))}
                        </select>
                      </div>
                      <div style={{ display: 'flex', gap: '8px' }}>
                        <AdminButton type="button" variant="primary" size="sm" onClick={handleSaveDocRename}>
                          Save
                        </AdminButton>
                        <AdminButton type="button" variant="outline" size="sm" onClick={() => setEditingDocId(null)}>
                          Cancel
                        </AdminButton>
                      </div>
                    </div>
                  </div>
                )}
              </AdminCard>
            </>
          )}
        </div>

        {/* Sticky Read-Only Live Card Mockup */}
        <aside
          aria-label="Live digital business card preview"
          style={{
            position: 'sticky',
            top: '84px',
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
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              fontSize: '12px',
              fontWeight: 700,
              color: '#174D3A',
            }}
          >
            <span>Card Preview (Read-Only Theme)</span>
            <span style={{ fontSize: '11px', color: isPublished ? '#047857' : '#B45309' }}>
              {isPublished ? 'LIVE' : 'DRAFT'}
            </span>
          </div>

          <div style={{ padding: '20px 16px', textAlign: 'center', color: '#FFFFFF', ...previewHeaderStyle }}>
            {previewLogoUrl && failedLogoUrl !== previewLogoUrl ? (
              <img
                src={previewLogoUrl}
                alt="Business logo"
                onError={() => setFailedLogoUrl(previewLogoUrl)}
                style={{
                  width: '64px',
                  height: '64px',
                  borderRadius: '16px',
                  objectFit: 'cover',
                  border: `2px solid ${previewAccent}`,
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
                  border: `2px solid ${previewAccent}`,
                  backgroundColor: 'rgba(255,255,255,0.12)',
                  margin: '0 auto 10px',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: '22px',
                  fontWeight: 800,
                }}
              >
                {(displayName || activeTenant?.business_name || 'B').charAt(0).toUpperCase()}
              </div>
            )}
            <div style={{ fontSize: '16px', fontWeight: 700 }}>
              {displayName || activeTenant?.business_name || 'Your Business'}
            </div>
            {(category || openingHours) && (
              <div style={{ fontSize: '11.5px', opacity: 0.88, marginTop: '4px' }}>
                {[category, openingHours].filter(Boolean).join(' • ')}
              </div>
            )}
          </div>

          <div style={{ padding: '14px', display: 'flex', flexDirection: 'column', gap: '8px', fontSize: '12px' }}>
            {welcomeMessage && (
              <p style={{ margin: 0, color: '#475569', textAlign: 'center', lineHeight: 1.45 }}>
                {welcomeMessage}
              </p>
            )}
            <div
              style={{
                padding: '9px 12px',
                borderRadius: '8px',
                backgroundColor: previewAccent,
                color: previewAccentText,
                fontWeight: 700,
                textAlign: 'center',
              }}
            >
              Save Contact (vCard)
            </div>
            {phoneNumber && <div style={{ color: '#334155' }}>Phone: {phoneNumber}</div>}
            {whatsappUrl && <div style={{ color: '#334155' }}>WhatsApp Chat Enabled</div>}
            {whatsappGroupUrl && <div style={{ color: '#334155' }}>WhatsApp Group Enabled</div>}
            {websiteUrl && <div style={{ color: '#334155', wordBreak: 'break-word' }}>Website: {websiteUrl}</div>}
            {documents.some((d) => d.is_published) && (
              <div style={{ color: '#174D3A', fontWeight: 600 }}>
                {documents.filter((d) => d.is_published).length} Published PDF(s)
              </div>
            )}
            {customLinks.length > 0 && (
              <div style={{ color: '#174D3A', fontWeight: 600 }}>
                {customLinks.length} Featured Link(s)
              </div>
            )}
            <div style={{ paddingTop: '8px', borderTop: '1px solid #E5E7EB', textAlign: 'center', fontSize: '11px', color: '#64748B' }}>
              Powered by <strong>Vajra Tech</strong>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}

export default ProductBDigitalCardManager;
