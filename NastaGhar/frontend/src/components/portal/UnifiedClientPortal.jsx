import { useState, useEffect, useCallback } from 'react';
import { usePortalSession } from './PortalSessionContext';
import PortalSidebar from './PortalSidebar';
import PortalHeader from './PortalHeader';
import SharedBusinessProfileView from './SharedBusinessProfileView';
import { ProductADashboardOverview } from './product_a/ProductADashboardOverview';
import { ProductAReviewContent } from './product_a/ProductAReviewContent';
import { ProductAReviewAnalytics } from './product_a/ProductAReviewAnalytics';
import { ProductAPrivateInbox } from './product_a/ProductAPrivateInbox';
import { ProductBDashboardOverview } from './product_b/ProductBDashboardOverview';
import { ProductBDigitalCardManager } from './product_b/ProductBDigitalCardManager';
import { apiFetch } from '../../lib/api';
import { applyBusinessBrowserBranding } from '../../lib/browserBranding';
import {
  AdminCard,
  AdminButton,
  AdminInput,
  AdminNotification,
} from '../admin/common';
import './UnifiedPortal.css';

export function UnifiedClientPortal({
  onPreviewReview,
  onPreviewCard,
}) {
  const {
    user,
    activeTenant,
    sharedProfile,
    entitlements,
    hasEntitlement,
  } = usePortalSession();

  // Read initial active tab from URL query params
  const getInitialTab = () => {
    const params = new URLSearchParams(window.location.search);
    const tabParam = params.get('tab');
    if (tabParam) return tabParam.toLowerCase();
    return 'overview';
  };

  const [activeTab, setActiveTab] = useState(getInitialTab);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [guardNotice, setGuardNotice] = useState('');
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(() => {
    try {
      return localStorage.getItem('vajra_sidebar_collapsed') === 'true';
    } catch {
      return false;
    }
  });

  const handleToggleSidebar = useCallback(() => {
    setIsSidebarCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem('vajra_sidebar_collapsed', String(next));
      } catch {
        // Safe localStorage failure fallback
      }
      return next;
    });
  }, []);

  // Lock background scrolling when mobile navigation drawer is active
  useEffect(() => {
    if (mobileNavOpen) {
      document.body.style.overflow = 'hidden';
    } else {
      document.body.style.overflow = '';
    }
    return () => {
      document.body.style.overflow = '';
    };
  }, [mobileNavOpen]);

  // Password management state for Settings section
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [isChangingPassword, setIsChangingPassword] = useState(false);
  const [passwordStatus, setPasswordStatus] = useState({ type: '', text: '' });
  const [ownerNameInput, setOwnerNameInput] = useState('');
  const [ownerNameStatus, setOwnerNameStatus] = useState({ type: '', text: '' });
  const [isSavingOwnerName, setIsSavingOwnerName] = useState(false);
  const [newEmailInput, setNewEmailInput] = useState('');
  const [emailChangePassword, setEmailChangePassword] = useState('');
  const [emailChangeStatus, setEmailChangeStatus] = useState({ type: '', text: '' });
  const [isRequestingEmailChange, setIsRequestingEmailChange] = useState(false);
  const [accountSummary, setAccountSummary] = useState(null);

  useEffect(() => {
    if (activeTab !== 'settings') return;
    let cancelled = false;
    apiFetch('/api/auth/account-summary')
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!cancelled && data) setAccountSummary(data);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [activeTab]);

  // Synchronize tab changes to URL search params
  const handleSelectTab = useCallback((newTab, { preserveGuardNotice = false, replaceHistory = false } = {}) => {
    setActiveTab(newTab);
    if (!preserveGuardNotice) {
      setGuardNotice('');
    }

    const url = new URL(window.location.href);
    if (newTab === 'overview') {
      url.searchParams.delete('tab');
    } else {
      url.searchParams.set('tab', newTab);
    }
    if (replaceHistory) {
      window.history.replaceState({}, '', url.toString());
    } else {
      window.history.pushState({}, '', url.toString());
    }
  }, []);

  // Handle browser back/forward buttons
  useEffect(() => {
    const handlePopState = () => {
      setActiveTab(getInitialTab());
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  // Entitlement route guard: verify caller can view the selected tab
  useEffect(() => {
    const productATabs = ['reviews-setup', 'reviews-content', 'reviews-analytics', 'reviews-inbox'];
    const productBTabs = ['card-editor', 'card-links', 'card-publish'];

    if (productATabs.includes(activeTab) && !hasEntitlement('review_manager')) {
      setGuardNotice('Access denied: Google Review Manager is not enabled for this business.');
      handleSelectTab('overview', { preserveGuardNotice: true, replaceHistory: true });
    } else if (productBTabs.includes(activeTab) && !hasEntitlement('digital_card')) {
      setGuardNotice('Access denied: Digital Business Card is not enabled for this business.');
      handleSelectTab('overview', { preserveGuardNotice: true, replaceHistory: true });
    }
  }, [activeTab, hasEntitlement, handleSelectTab]);

  const businessName = sharedProfile?.display_name || activeTenant?.business_name || 'Business Portal';
  const branchName = sharedProfile?.branch_name || '';

  useEffect(() => {
    if (!activeTenant?.id) return;
    applyBusinessBrowserBranding({
      title: businessName,
      businessName,
      logoUrl: sharedProfile?.logo_url || '',
      accentColor: sharedProfile?.primary_accent || '#174F3D',
    });
  }, [activeTenant?.id, businessName, sharedProfile?.logo_url, sharedProfile?.primary_accent]);

  const renderContent = () => {
    // 0. Zero Entitlements State
    if (entitlements.length === 0) {
      return (
        <div className="vajra-portal-empty-card">
          <div className="empty-state-emblem">🔒</div>
          <h2 className="empty-state-title">No Active Product Modules</h2>
          <p className="empty-state-desc">
            Your business account <strong>{businessName}</strong> currently has no active product entitlements assigned.
          </p>
          <div className="empty-state-details">
            <div className="detail-item">
              <span className="detail-bullet">•</span>
              <span><strong>Google Review Manager (Product A)</strong> — Boost authentic customer reviews & private feedback.</span>
            </div>
            <div className="detail-item">
              <span className="detail-bullet">•</span>
              <span><strong>Digital Business Card (Product B)</strong> — NFC & QR interactive digital business identity.</span>
            </div>
          </div>
          <p className="empty-state-footer">
            Please contact your VAJRA AI representative or platform administrator to activate your product modules.
          </p>
        </div>
      );
    }

    // 1. Overview Tab (Product-aware: Review Manager overview, or Digital Card overview when only Product B is active)
    if (activeTab === 'overview') {
      if (hasEntitlement('review_manager')) {
        return (
          <ProductADashboardOverview
            businessId={activeTenant?.id}
            businessName={businessName}
            branchName={branchName}
            onNavigateTab={handleSelectTab}
          />
        );
      }
      return (
        <ProductBDashboardOverview
          businessId={activeTenant?.id}
          businessName={businessName}
          branchName={branchName}
          onNavigateTab={handleSelectTab}
        />
      );
    }

    // 2. Shared Profile (Wired in Phase 3.3)
    if (activeTab === 'profile') {
      return <SharedBusinessProfileView />;
    }

    // 3. Product A Views (Mounted in Phase 4)
    if (activeTab === 'reviews-setup') {
      if (!hasEntitlement('review_manager')) return null;
      const liveReviewUrl = `/review?business_id=${encodeURIComponent(activeTenant?.id || 'default_business')}`;
      return (
        <div className="vajra-portal-view-container" data-testid="review-setup-readonly-notice">
          <div className="vajra-view-header">
            <h1 className="vajra-view-title">Customer Review Experience Configuration</h1>
            <p className="vajra-view-subtitle">
              Centralized platform administration manages template and theme assignments.
            </p>
          </div>
          <AdminCard>
            <div style={{ padding: '24px 28px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 16 }}>
                <span style={{ fontSize: 28 }} aria-hidden="true">🛡️</span>
                <div>
                  <h3 style={{ margin: 0, fontSize: 18, color: 'var(--vajra-deep-emerald)', fontWeight: 700 }}>
                    Centrally Managed Template Architecture
                  </h3>
                  <span style={{ fontSize: 13, color: 'var(--vajra-forest-charcoal)', opacity: 0.8 }}>
                    Centralized Review Template Studio (Platform Admin Controlled)
                  </span>
                </div>
              </div>
              <p style={{ color: 'var(--vajra-forest-charcoal)', lineHeight: 1.6, fontSize: 14 }}>
                Review templates, styling themes, aspect keywords, and accent colors are assigned and managed centrally by VAJRA AI Platform Administrators in the Master Portal. Business owners cannot modify or override the assigned template.
              </p>
              <div style={{ marginTop: 20, display: 'flex', gap: 12, flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className="vajra-btn-primary"
                  onClick={() => onPreviewReview ? onPreviewReview(activeTenant?.id) : window.open(liveReviewUrl, '_blank')}
                  data-testid="preview-review-experience-btn"
                >
                  Preview Current Review Experience
                </button>
                <button
                  type="button"
                  className="vajra-btn-secondary"
                  onClick={() => handleSelectTab('overview')}
                  data-testid="return-to-overview-btn"
                >
                  Return to Dashboard Overview
                </button>
              </div>
            </div>
          </AdminCard>
        </div>
      );
    }
    if (activeTab === 'reviews-content') {
      if (!hasEntitlement('review_manager')) return null;
      return <ProductAReviewContent businessId={activeTenant?.id} />;
    }
    if (activeTab === 'reviews-analytics') {
      if (!hasEntitlement('review_manager')) return null;
      return <ProductAReviewAnalytics businessId={activeTenant?.id} />;
    }
    if (activeTab === 'reviews-inbox') {
      if (!hasEntitlement('review_manager')) return null;
      return <ProductAPrivateInbox businessId={activeTenant?.id} />;
    }

    // 4. Product B Views (Unified Client Portal Digital Business Card Manager)
    if (activeTab.startsWith('card-')) {
      if (!hasEntitlement('digital_card')) return null;
      return (
        <ProductBDigitalCardManager
          activeSubTab={activeTab}
          businessId={activeTenant?.id}
          onNavigateTab={handleSelectTab}
        />
      );
    }

    // 5. Settings Tab (Section 5 Standard)
    if (activeTab === 'settings') {
      const handleChangePassword = async (e) => {
        e.preventDefault();
        setPasswordStatus({ type: '', text: '' });

        if (newPassword.length < 8) {
          setPasswordStatus({ type: 'error', text: 'New password must be at least 8 characters long.' });
          return;
        }
        if (newPassword !== confirmPassword) {
          setPasswordStatus({ type: 'error', text: 'New password confirmation does not match.' });
          return;
        }

        setIsChangingPassword(true);
        try {
          const res = await apiFetch('/api/auth/change-password', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              current_password: currentPassword,
              new_password: newPassword,
            }),
          });
          const data = await res.json().catch(() => ({}));
          if (!res.ok) {
            throw new Error(data.detail || 'Failed to update password.');
          }
          setPasswordStatus({ type: 'success', text: '✓ Password updated successfully!' });
          setCurrentPassword('');
          setNewPassword('');
          setConfirmPassword('');
          setTimeout(() => setPasswordStatus({ type: '', text: '' }), 4000);
        } catch (err) {
          setPasswordStatus({ type: 'error', text: err.message || 'Error updating password.' });
        } finally {
          setIsChangingPassword(false);
        }
      };

      return (
        <div className="vajra-portal-view-container">
          <div className="vajra-view-header">
            <h1 className="vajra-view-title">Account Settings & Security</h1>
            <p className="vajra-view-subtitle">
              Manage credentials, authorized memberships, and canonical shared business profile.
            </p>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '22px' }}>
            {/* Account & Tenant Identity Card */}
            <AdminCard
              title="Business Account & Identity"
              subtitle="Tenant metadata and authorized membership credentials"
            >
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '16px' }}>
                <div style={{ backgroundColor: '#FAF9F6', padding: '14px', borderRadius: '8px', border: '1px solid #E3E8E3' }}>
                  <span style={{ fontSize: '11px', color: '#718078', textTransform: 'uppercase', fontWeight: 600 }}>
                    Tenant Identifier
                  </span>
                  <div style={{ fontSize: '16px', fontWeight: 700, color: '#26352D', marginTop: '4px' }}>
                    {activeTenant?.id || 'default_business'}
                  </div>
                </div>

                <div style={{ backgroundColor: '#FAF9F6', padding: '14px', borderRadius: '8px', border: '1px solid #E3E8E3' }}>
                  <span style={{ fontSize: '11px', color: '#718078', textTransform: 'uppercase', fontWeight: 600 }}>
                    Account Email
                  </span>
                  <div style={{ fontSize: '16px', fontWeight: 700, color: '#26352D', marginTop: '4px' }}>
                    {user?.email || 'N/A'}
                  </div>
                </div>

                <div style={{ backgroundColor: '#FAF9F6', padding: '14px', borderRadius: '8px', border: '1px solid #E3E8E3' }}>
                  <span style={{ fontSize: '11px', color: '#718078', textTransform: 'uppercase', fontWeight: 600 }}>
                    Membership Role
                  </span>
                  <div style={{ fontSize: '16px', fontWeight: 700, color: '#174D3A', marginTop: '4px', textTransform: 'capitalize' }}>
                    {activeTenant?.role || 'Member'}
                  </div>
                </div>
              </div>

              {onPreviewReview && hasEntitlement('review_manager') && (
                <div style={{ marginTop: '20px', paddingTop: '16px', borderTop: '1px solid #E3E8E3', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
                  <div>
                    <strong style={{ color: '#26352D' }}>Customer Review Experience Preview</strong>
                    <p style={{ margin: '2px 0 0 0', fontSize: '13px', color: '#718078' }}>
                      Preview the customer review flow as a diner would experience it.
                    </p>
                  </div>
                  <AdminButton
                    type="button"
                    variant="secondary"
                    onClick={onPreviewReview}
                  >
                    Open Review Flow Preview ↗
                  </AdminButton>
                </div>
              )}
            </AdminCard>

            {/* Shared Business Profile Navigation inside Settings */}
            <AdminCard
              title="Canonical Shared Business Profile"
              subtitle="Business name, branch location, contact details, operating hours, and logo"
              actions={
                <AdminButton
                  type="button"
                  variant="primary"
                  onClick={() => handleSelectTab('profile')}
                >
                  🏢 Open Shared Profile & Logo →
                </AdminButton>
              }
            >
              <p style={{ margin: 0, fontSize: '13.5px', color: '#718078', lineHeight: '1.6' }}>
                Your business profile defines the authoritative brand identity across all enabled VAJRA AI products.
                Any updates made to your name, contact details, opening hours, or logo automatically propagate across Product A and Product B.
              </p>
            </AdminCard>

            {/* Owner Name & Verified Email Self-Service */}
            <AdminCard
              title="Owner Profile & Verified Email"
              subtitle="Update your display name or request a verified registered email change"
            >
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  const clean = (ownerNameInput || user?.display_name || '').trim();
                  if (!clean) return;
                  setIsSavingOwnerName(true);
                  setOwnerNameStatus({ type: '', text: '' });
                  try {
                    const res = await apiFetch('/api/auth/me', {
                      method: 'PATCH',
                      headers: { 'Content-Type': 'application/json' },
                      body: JSON.stringify({ display_name: clean }),
                    });
                    const data = await res.json().catch(() => ({}));
                    if (!res.ok) setOwnerNameStatus({ type: 'error', text: data.detail || 'Could not update owner name.' });
                    else setOwnerNameStatus({ type: 'success', text: 'Owner display name updated.' });
                  } catch {
                    setOwnerNameStatus({ type: 'error', text: 'Network error updating owner name.' });
                  } finally {
                    setIsSavingOwnerName(false);
                  }
                }}
                style={{ maxWidth: '520px', display: 'flex', gap: '10px', alignItems: 'flex-end', flexWrap: 'wrap', marginBottom: '18px' }}
              >
                <div style={{ flex: '1 1 240px' }}>
                  <AdminInput
                    label="Owner Display Name"
                    id="portal-owner-display-name"
                    type="text"
                    value={ownerNameInput !== '' ? ownerNameInput : (user?.display_name || '')}
                    onChange={(e) => setOwnerNameInput(e.target.value)}
                    required
                  />
                </div>
                <AdminButton type="submit" variant="secondary" disabled={isSavingOwnerName}>
                  {isSavingOwnerName ? 'Saving…' : 'Save Name'}
                </AdminButton>
                {ownerNameStatus.text && (
                  <div style={{ width: '100%' }}>
                    <AdminNotification type={ownerNameStatus.type} message={ownerNameStatus.text} />
                  </div>
                )}
              </form>

              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  setIsRequestingEmailChange(true);
                  setEmailChangeStatus({ type: '', text: '' });
                  try {
                    const res = await apiFetch('/api/auth/email-change/request', {
                      method: 'POST',
                      headers: { 'Content-Type': 'application/json' },
                      body: JSON.stringify({
                        new_email: newEmailInput.trim(),
                        current_password: emailChangePassword,
                      }),
                    });
                    const data = await res.json().catch(() => ({}));
                    if (!res.ok) {
                      setEmailChangeStatus({ type: 'error', text: data.detail || 'Failed to initiate email change.' });
                    } else {
                      setEmailChangeStatus({ type: 'success', text: data.message || 'Verification link sent to your new email address.' });
                      setNewEmailInput('');
                      setEmailChangePassword('');
                    }
                  } catch {
                    setEmailChangeStatus({ type: 'error', text: 'Network error requesting email change.' });
                  } finally {
                    setIsRequestingEmailChange(false);
                  }
                }}
                style={{ maxWidth: '520px', display: 'flex', flexDirection: 'column', gap: '12px', paddingTop: '16px', borderTop: '1px solid #E3E8E3' }}
              >
                <strong style={{ fontSize: '13.5px', color: '#26352D' }}>Change Registered Email (Verification Required)</strong>
                {emailChangeStatus.text && <AdminNotification type={emailChangeStatus.type} message={emailChangeStatus.text} />}
                <AdminInput
                  label="New Registered Email"
                  id="portal-new-email"
                  type="email"
                  value={newEmailInput}
                  onChange={(e) => setNewEmailInput(e.target.value)}
                  placeholder="newowner@business.com"
                  required
                />
                <AdminInput
                  label="Current Password (Required to Authorize)"
                  id="portal-email-change-password"
                  type="password"
                  value={emailChangePassword}
                  onChange={(e) => setEmailChangePassword(e.target.value)}
                  required
                />
                <div>
                  <AdminButton type="submit" variant="secondary" disabled={isRequestingEmailChange}>
                    {isRequestingEmailChange ? 'Sending Verification…' : 'Send Email Verification'}
                  </AdminButton>
                </div>
              </form>
            </AdminCard>

            {/* Subscription, Billing & Receipt Download */}
            <AdminCard
              title="Subscription & Billing"
              subtitle="Purchased products, renewal dates, and PDF payment receipts"
            >
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '14px' }}>
                <div style={{ backgroundColor: '#FAF9F6', padding: '12px', borderRadius: '8px', border: '1px solid #E3E8E3' }}>
                  <span style={{ fontSize: '11px', color: '#718078', textTransform: 'uppercase', fontWeight: 600 }}>Purchased Products</span>
                  <div style={{ fontSize: '14px', fontWeight: 700, color: '#26352D', marginTop: '4px' }}>
                    {entitlements.length > 0 ? entitlements.map((e) => (e === 'review_manager' ? 'Review System' : 'Digital Business Card')).join(' + ') : 'Standard'}
                  </div>
                </div>
                {accountSummary?.subscription ? (
                  <>
                    <div style={{ backgroundColor: '#FAF9F6', padding: '12px', borderRadius: '8px', border: '1px solid #E3E8E3' }}>
                      <span style={{ fontSize: '11px', color: '#718078', textTransform: 'uppercase', fontWeight: 600 }}>Subscription Plan</span>
                      <div style={{ fontSize: '14px', fontWeight: 700, color: '#26352D', marginTop: '4px' }}>
                        {accountSummary.subscription.plan_name} ({accountSummary.subscription.status})
                      </div>
                    </div>
                    <div style={{ backgroundColor: '#FAF9F6', padding: '12px', borderRadius: '8px', border: '1px solid #E3E8E3' }}>
                      <span style={{ fontSize: '11px', color: '#718078', textTransform: 'uppercase', fontWeight: 600 }}>Start / Renewal Date</span>
                      <div style={{ fontSize: '13px', fontWeight: 600, color: '#26352D', marginTop: '4px' }}>
                        {accountSummary.subscription.activation_date_str} → {accountSummary.subscription.expiry_date_str}
                      </div>
                    </div>
                    {accountSummary.subscription.receipt_number && accountSummary.subscription.id && (
                      <div style={{ backgroundColor: '#FAF9F6', padding: '12px', borderRadius: '8px', border: '1px solid #E3E8E3' }}>
                        <span style={{ fontSize: '11px', color: '#718078', textTransform: 'uppercase', fontWeight: 600 }}>Payment Receipt</span>
                        <div style={{ fontSize: '13px', fontWeight: 600, marginTop: '4px' }}>
                          <a
                            href={`/api/subscriptions/${encodeURIComponent(accountSummary.subscription.id)}/receipt`}
                            target="_blank"
                            rel="noopener noreferrer"
                            style={{ color: '#174D3A', textDecoration: 'underline' }}
                          >
                            Download PDF ({accountSummary.subscription.receipt_number})
                          </a>
                        </div>
                      </div>
                    )}
                  </>
                ) : (
                  <div style={{ backgroundColor: '#FAF9F6', padding: '12px', borderRadius: '8px', border: '1px solid #E3E8E3' }}>
                    <span style={{ fontSize: '11px', color: '#718078', textTransform: 'uppercase', fontWeight: 600 }}>VAJRA Support</span>
                    <div style={{ fontSize: '13px', fontWeight: 600, marginTop: '4px' }}>
                      <a href="mailto:vajra.techworks@gmail.com" style={{ color: '#174D3A' }}>vajra.techworks@gmail.com</a>
                    </div>
                  </div>
                )}
              </div>
            </AdminCard>

            {/* Password Management Card */}
            <AdminCard
              title="Password Management"
              subtitle="Update your business account password securely"
            >
              {passwordStatus.text && (
                <div style={{ marginBottom: '16px' }}>
                  <AdminNotification
                    type={passwordStatus.type}
                    message={passwordStatus.text}
                  />
                </div>
              )}

              <form onSubmit={handleChangePassword} style={{ maxWidth: '520px', display: 'flex', flexDirection: 'column', gap: '14px' }}>
                <AdminInput
                  label="Current Password"
                  id="portal-current-password"
                  type="password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  required
                />

                <AdminInput
                  label="New Password (min 8 characters)"
                  id="portal-new-password"
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  required
                />

                <AdminInput
                  label="Confirm New Password"
                  id="portal-confirm-password"
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                />

                <div>
                  <AdminButton
                    type="submit"
                    variant="primary"
                    disabled={isChangingPassword}
                  >
                    {isChangingPassword ? 'Updating Password...' : '🔒 Change Password'}
                  </AdminButton>
                </div>
              </form>
            </AdminCard>
          </div>
        </div>
      );
    }

    return null;
  };

  return (
    <div className={`vajra-portal-shell ${isSidebarCollapsed ? 'sidebar-collapsed' : ''}`}>
      <PortalSidebar
        activeTab={activeTab}
        onSelectTab={handleSelectTab}
        isOpen={mobileNavOpen}
        onClose={() => setMobileNavOpen(false)}
        isCollapsed={isSidebarCollapsed}
        onToggleCollapse={handleToggleSidebar}
      />

      <div className="vajra-portal-main-wrapper">
        <PortalHeader
          activeTab={activeTab}
          onOpenMobileNav={() => setMobileNavOpen(true)}
          onPreviewReview={onPreviewReview}
          onPreviewCard={onPreviewCard}
        />

        {guardNotice && (
          <div className="vajra-portal-guard-banner" role="alert" data-testid="portal-guard-banner">
            <span className="banner-icon">ℹ️</span>
            <span className="banner-text" style={{ flex: 1 }}>{guardNotice}</span>
            <button
              type="button"
              onClick={() => setGuardNotice('')}
              aria-label="Dismiss access notice"
              data-testid="portal-guard-banner-dismiss"
              style={{
                background: 'transparent',
                border: 'none',
                color: 'inherit',
                cursor: 'pointer',
                fontWeight: 700,
                fontSize: '16px',
                lineHeight: 1,
                padding: '2px 6px',
              }}
            >
              ×
            </button>
          </div>
        )}

        <main className="vajra-portal-content" id="portal-main-content">
          {renderContent()}
        </main>

        <footer className="vajra-portal-footer">
          <div className="footer-left">
            <span><strong>VAJRA AI</strong> • Powered by Vajra Tech</span>
          </div>
          <div className="footer-right">
            <span>Factual Analytics • Tenant Guarded</span>
          </div>
        </footer>
      </div>
    </div>
  );
}

export default UnifiedClientPortal;
