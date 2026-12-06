import { useState, useEffect, useCallback } from 'react';
import { usePortalSession } from '../PortalSessionContext';
import { apiFetch } from '../../../lib/api';
import {
  CardStudioIcon,
  ExternalLinkIcon,
  ProfileIcon,
  SecurityIcon,
  ArrowRightIcon,
  QrCodeIcon,
  EyeIcon,
} from '../PortalIcons';

/**
 * Product B Overview Dashboard shown when a customer tenant is entitled to
 * Digital Business Card (without Review Manager), avoiding unauthorized Product A analytics calls.
 */
export function ProductBDashboardOverview({
  businessId: propBusinessId,
  businessName: propBusinessName,
  branchName: propBranchName,
  onNavigateTab,
}) {
  const {
    activeTenant,
    sharedProfile,
    handleSessionExpired,
  } = usePortalSession();

  const businessId = propBusinessId || activeTenant?.id || 'default_business';
  const businessName = propBusinessName || sharedProfile?.display_name || activeTenant?.business_name || 'Your Business';
  const branchName = propBranchName || sharedProfile?.branch_name || '';

  const productBBase = (
    import.meta.env.VITE_PRODUCT_B_BASE_URL ||
    (typeof window !== 'undefined' && ['127.0.0.1', 'localhost'].includes(window.location.hostname)
      ? `${window.location.protocol}//${window.location.hostname}:5174`
      : window.location.origin)
  ).replace(/\/+$/, '');
  const canonicalCardUrl = `${productBBase}/b/${encodeURIComponent(businessId)}/card`;

  const [profile, setProfile] = useState(null);
  const [docsCount, setDocsCount] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState(null);

  const loadSummary = useCallback(async () => {
    setIsLoading(true);
    setErrorMsg(null);
    try {
      const [pRes, dRes] = await Promise.all([
        apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/profile`),
        apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/documents`),
      ]);
      if (pRes.status === 401 || dRes.status === 401) {
        handleSessionExpired?.();
        return;
      }
      if (!pRes.ok || !dRes.ok) {
        setErrorMsg('Unable to load Digital Business Card summary. Please try again.');
        return;
      }
      setProfile(await pRes.json());
      const docs = await dRes.json();
      setDocsCount(Array.isArray(docs) ? docs.filter((d) => d.is_published).length : 0);
    } catch {
      setErrorMsg('Network error loading Digital Business Card summary. Please try again.');
    } finally {
      setIsLoading(false);
    }
  }, [businessId, handleSessionExpired]);

  useEffect(() => {
    loadSummary();
  }, [loadSummary]);

  const activeSocialCount = profile
    ? [
        profile.whatsapp_url,
        profile.whatsapp_group_url,
        profile.instagram_url,
        profile.facebook_url,
        profile.youtube_url,
        profile.website_url,
      ].filter(Boolean).length + (Array.isArray(profile.custom_links) ? profile.custom_links.length : 0)
    : 0;

  return (
    <div className="vraja-portal-view-container vraja-dashboard-overview" data-testid="product-b-overview">
      <div className="vraja-overview-header">
        <div className="vraja-overview-welcome">
          <h1 className="vraja-overview-title">
            Welcome back, {businessName}
          </h1>
          <p className="vraja-overview-subtitle">
            {branchName ? `${branchName} • ` : ''}
            Manage your Digital Business Card, links, and published PDF documents from one place.
          </p>
        </div>
        <a
          href={canonicalCardUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="vraja-header-preview-btn btn-card"
          style={{ textDecoration: 'none' }}
        >
          <EyeIcon size={14} />
          <span>Open Public Card</span>
          <ExternalLinkIcon size={12} />
        </a>
      </div>

      {isLoading ? (
        <div className="vraja-loading-state">Loading Digital Business Card overview...</div>
      ) : errorMsg ? (
        <div className="vraja-notification error" role="alert" style={{ marginBottom: '24px' }}>
          <span>{errorMsg}</span>
          <button
            type="button"
            className="vraja-btn-secondary"
            style={{ marginLeft: 12, padding: '4px 10px', fontSize: 12 }}
            onClick={loadSummary}
          >
            Retry
          </button>
        </div>
      ) : (
        <div className="vraja-kpi-grid" style={{ marginBottom: '24px' }}>
          <div className="vraja-kpi-card">
            <div className="vraja-kpi-label">Card Visibility</div>
            <div className="vraja-kpi-value" style={{ fontSize: '22px' }}>
              {profile?.is_published ? 'Published Live' : 'Private Draft'}
            </div>
            <div className="vraja-kpi-subtext">
              Controlled from Documents &amp; Card Publish
            </div>
          </div>

          <div className="vraja-kpi-card">
            <div className="vraja-kpi-label">Published PDFs</div>
            <div className="vraja-kpi-value">{docsCount}</div>
            <div className="vraja-kpi-subtext">Menus, catalogs, or brochures live on card</div>
          </div>

          <div className="vraja-kpi-card">
            <div className="vraja-kpi-label">Active Channels &amp; Links</div>
            <div className="vraja-kpi-value">{activeSocialCount}</div>
            <div className="vraja-kpi-subtext">WhatsApp, social profiles &amp; featured links</div>
          </div>
        </div>
      )}

      <div className="vraja-quick-actions-grid" data-testid="product-b-quick-actions">
        <button
          type="button"
          className="vraja-action-card"
          onClick={() => onNavigateTab?.('card-editor')}
        >
          <div className="vraja-action-card-header">
            <div className="vraja-action-icon-wrap" aria-hidden="true">
              <CardStudioIcon size={18} />
            </div>
            <span className="vraja-action-title">Card Details &amp; Contact</span>
          </div>
          <p className="vraja-action-desc">
            Update welcome greeting, opening hours, phone, email, and directions.
          </p>
          <span className="vraja-action-link">
            Edit Details <ArrowRightIcon size={14} />
          </span>
        </button>

        <button
          type="button"
          className="vraja-action-card"
          onClick={() => onNavigateTab?.('card-links')}
        >
          <div className="vraja-action-card-header">
            <div className="vraja-action-icon-wrap" aria-hidden="true">
              <ExternalLinkIcon size={18} />
            </div>
            <span className="vraja-action-title">Links &amp; Social Channels</span>
          </div>
          <p className="vraja-action-desc">
            Manage WhatsApp chat, community group invite, social profiles, and custom links.
          </p>
          <span className="vraja-action-link">
            Manage Links <ArrowRightIcon size={14} />
          </span>
        </button>

        <button
          type="button"
          className="vraja-action-card"
          onClick={() => onNavigateTab?.('card-publish')}
        >
          <div className="vraja-action-card-header">
            <div className="vraja-action-icon-wrap" aria-hidden="true">
              <QrCodeIcon size={18} />
            </div>
            <span className="vraja-action-title">Documents &amp; Card Publish</span>
          </div>
          <p className="vraja-action-desc">
            Upload PDF menus, publish your card live, and download your Card QR.
          </p>
          <span className="vraja-action-link">
            Manage Publishing <ArrowRightIcon size={14} />
          </span>
        </button>

        <button
          type="button"
          className="vraja-action-card"
          onClick={() => onNavigateTab?.('profile')}
        >
          <div className="vraja-action-card-header">
            <div className="vraja-action-icon-wrap" aria-hidden="true">
              <ProfileIcon size={18} />
            </div>
            <span className="vraja-action-title">Business Profile</span>
          </div>
          <p className="vraja-action-desc">
            Update canonical business name, category, branch, and logo.
          </p>
          <span className="vraja-action-link">
            Edit Profile <ArrowRightIcon size={14} />
          </span>
        </button>

        <button
          type="button"
          className="vraja-action-card"
          onClick={() => onNavigateTab?.('settings')}
        >
          <div className="vraja-action-card-header">
            <div className="vraja-action-icon-wrap" aria-hidden="true">
              <SecurityIcon size={18} />
            </div>
            <span className="vraja-action-title">Settings &amp; Security</span>
          </div>
          <p className="vraja-action-desc">
            Manage account credentials and tenant security settings.
          </p>
          <span className="vraja-action-link">
            Manage Settings <ArrowRightIcon size={14} />
          </span>
        </button>
      </div>
    </div>
  );
}

export default ProductBDashboardOverview;
