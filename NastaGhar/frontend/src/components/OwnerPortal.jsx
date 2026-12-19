import { useState, useEffect, useMemo, useRef } from 'react';
import NastaGharRestaurantScene from './NastaGharRestaurantScene';
import { apiFetch } from '../lib/api';
import { useIndustryConfig } from './portal/useIndustryConfig';
import { isSafeGoogleUrl } from './CustomerReview';
import './admin/AdminDesignSystem.css';
import {
  AdminCard,
  AdminKpi,
  AdminButton,
  AdminInput,
  AdminSelect,
  StatusBadge,
  AdminBadge,
  AdminNotification,
  AdminBarChart,
} from './admin/common';

/**
 * VAJRA AI — Standardized Multi-Tenant Restaurant Owner Portal (Product A)
 * 
 * Invariants strictly enforced:
 * 1. Fixed 5-Section Standard: Home, Review Setup, Review Activity & Analytics, Private Feedback Inbox, Settings.
 * 2. Identical template for all restaurant clients (only tenant-specific data changes).
 * 3. Official VAJRA AI corporate palette: Warm Ivory (#F5F3EC), Deep Emerald (#174D3A), Muted Gold (#C6A66B), Forest Charcoal (#26352D), Pure White (#FFFFFF), Soft Sage (#DCE5DD).
 * 4. Internal-only QR generation: No QR generation/download controls exposed to clients.
 * 5. Data integrity: Accurate timezones, authentic event metrics, no synthetic footfall claims.
 */

export default function OwnerPortal({
  businessId = 'default_business',
  onPreviewCustomer = null
}) {
  // Session & Auth state
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [isCheckingSession, setIsCheckingSession] = useState(true);
  const [authSession, setAuthSession] = useState(null);
  const [ownerEmail, setOwnerEmail] = useState('');
  const [ownerPassword, setOwnerPassword] = useState('');
  const [authError, setAuthError] = useState('');
  const [isSigningIn, setIsSigningIn] = useState(false);
  const [challengeRequired, setChallengeRequired] = useState(false);
  const [turnstileSiteKey, setTurnstileSiteKey] = useState('');
  const [turnstileToken, setTurnstileToken] = useState('');
  const turnstileContainerRef = useRef(null);
  const turnstileWidgetIdRef = useRef(null);

  // Fixed 5-Section Navigation:
  // 1. 'home' (Home)
  // 2. 'setup' (Review Setup)
  // 3. 'activity' (Review Activity & Analytics)
  // 4. 'feedback' (Private Feedback Inbox)
  // 5. 'settings' (Settings)
  const [activeTab, setActiveTab] = useState('home');

  // Dynamic Multi-Industry Configuration Hook
  const {
    industryConfig,
    availableIndustries,
    updateIndustry,
  } = useIndustryConfig(businessId);

  const [selectedIndustry, setSelectedIndustry] = useState('restaurant');
  const [selectedSubcategory, setSelectedSubcategory] = useState('');

  // Sync state when canonical industry config loads
  useEffect(() => {
    if (industryConfig) {
      if (industryConfig.industry_id) setSelectedIndustry(industryConfig.industry_id);
      if (industryConfig.category) {
        setSelectedSubcategory(industryConfig.category);
        setCategory(industryConfig.category);
      }
      if (industryConfig.topics && industryConfig.topics.length > 0) {
        setTopics(industryConfig.topics);
      }
    }
  }, [industryConfig]);

  // Handle switching industry in setup
  const handleIndustryChange = (newIndustryId) => {
    setSelectedIndustry(newIndustryId);
    const indDef = availableIndustries.find((i) => i.id === newIndustryId);
    if (indDef) {
      const defaultSubcat = indDef.subcategories?.[0] || indDef.name;
      setSelectedSubcategory(defaultSubcat);
      setCategory(defaultSubcat);
    }
  };

  // Business config state
  const [businessName, setBusinessName] = useState('Restaurant Partner');
  const [ownerDisplayName, setOwnerDisplayName] = useState('');
  const [ownerNameMsg, setOwnerNameMsg] = useState({ type: '', text: '' });
  const [isSavingOwnerName, setIsSavingOwnerName] = useState(false);
  const [branch, setBranch] = useState('');
  const [category, setCategory] = useState('Hospitality & Dining');
  const [description, setDescription] = useState('Empowering your restaurant with authentic Google Reviews and proactive diner feedback.');
  const [googleReviewUrl, setGoogleReviewUrl] = useState('');
  const [topics, setTopics] = useState([
    'Food Quality', 'Taste & Flavour', 'Service', 'Cleanliness', 'Ambiance', 'Value for Money'
  ]);
  const [newTopicInput, setNewTopicInput] = useState('');
  const [primaryAccent, setPrimaryAccent] = useState('#174D3A');
  const [supportedLanguages, setSupportedLanguages] = useState(['english', 'hindi', 'gujarati']);

  // Setup / Save status
  const [isSaving, setIsSaving] = useState(false);
  const [saveSuccessMsg, setSaveSuccessMsg] = useState('');

  // Analytics state
  const [analytics, setAnalytics] = useState({
    total_generations: 0,
    google_clicks: 0,
    reviews_copied: 0,
    qr_scans: 0,
    conversion_rate_percent: 0,
    rating_overview: { average_rating: null, total_ratings: 0, distribution: {} },
    rating_distribution: {},
    sentiment_distribution: {},
    peak_usage_time: 'No data yet',
    busiest_day: 'No data yet',
    timezone: 'Asia/Kolkata',
    hourly_distribution: {},
    weekly_distribution: {},
    monthly_trends: {},
    seasonal_analysis: {},
    festival_analysis: [],
    calendar_heatmap: {},
    business_insights: [],
    private_tickets_summary: { total: 0, open: 0, resolved: 0, escalated: 0 },
    top_topics: [],
    recent_activity: []
  });
  const [isLoadingAnalytics, setIsLoadingAnalytics] = useState(false);

  // Private Feedback Inbox state
  const [privateTickets, setPrivateTickets] = useState([]);
  const [isLoadingTickets, setIsLoadingTickets] = useState(false);
  const [ticketFilter, setTicketFilter] = useState('all'); // 'all' | 'open' | 'escalated' | 'resolved'
  const [isUpdatingTicketId, setIsUpdatingTicketId] = useState(null);

  // Password Management state
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [passwordStatus, setPasswordStatus] = useState({ type: '', text: '' });
  const [isChangingPassword, setIsChangingPassword] = useState(false);
  const [accountSummary, setAccountSummary] = useState(null);

  useEffect(() => {
    if (activeTab !== 'settings') return;
    apiFetch('/api/auth/account-summary')
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d) setAccountSummary(d);
      })
      .catch(() => {});
  }, [activeTab]);

  // Check auth session
  useEffect(() => {
    let active = true;
    apiFetch('/api/auth/session-status')
      .then(async (res) => {
        if (!active) return;
        if (res.ok) {
          const data = await res.json();
          if (data.authenticated && data.user) {
            setAuthSession(data);
            setIsAuthenticated(true);
            return;
          }
        }
        setIsAuthenticated(false);
      })
      .catch(() => { if (active) setIsAuthenticated(false); })
      .finally(() => { if (active) setIsCheckingSession(false); });
    return () => { active = false; };
  }, []);

  // Cloudflare Turnstile explicit render effect
  useEffect(() => {
    if (!challengeRequired || !turnstileContainerRef.current) return;
    if (window.turnstile && turnstileSiteKey) {
      try {
        if (turnstileWidgetIdRef.current !== null) {
          window.turnstile.reset(turnstileWidgetIdRef.current);
        } else {
          turnstileWidgetIdRef.current = window.turnstile.render(turnstileContainerRef.current, {
            sitekey: turnstileSiteKey,
            action: 'owner_login',
            callback: (token) => {
              setTurnstileToken(token);
              setAuthError('');
            },
            'error-callback': () => {
              setAuthError('Verification check failed. Please refresh or retry.');
            },
            'expired-callback': () => {
              setTurnstileToken('');
              setAuthError('Verification expired. Please verify again.');
            },
          });
        }
      } catch (e) {
        console.warn('Turnstile render warning:', e);
      }
    }
  }, [challengeRequired, turnstileSiteKey]);

  const handleOwnerLogin = async (event) => {
    event.preventDefault();
    setAuthError('');
    setIsSigningIn(true);
    try {
      const payload = {
        password: ownerPassword,
        tenant_id: businessId !== 'default_business' ? businessId : undefined,
      };
      if (ownerEmail.trim()) {
        payload.email = ownerEmail.trim();
      }
      if (turnstileToken.trim()) {
        payload.turnstile_token = turnstileToken.trim();
      }
      const res = await apiFetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const error = await res.json().catch(() => ({}));
        const isChallenge = res.status === 403 && (
          res.headers.get('X-Challenge-Required') === 'true' ||
          error.detail === 'Security verification required.' ||
          (typeof error.detail === 'string' && error.detail.includes('Security verification'))
        );
        if (isChallenge) {
          const headerSiteKey = res.headers.get('X-Challenge-Site-Key');
          const envSiteKey = import.meta.env && import.meta.env.VITE_TURNSTILE_SITE_KEY;
          const isDev = Boolean(import.meta.env && (import.meta.env.DEV || import.meta.env.MODE === 'development'));
          const resolvedSiteKey = (headerSiteKey && headerSiteKey.trim()) || (envSiteKey && envSiteKey.trim()) || (isDev ? '1x00000000000000000000AA' : '');
          if (!resolvedSiteKey) {
            setChallengeRequired(false);
            throw new Error('Security verification configuration is missing. Please contact support.');
          }
          setChallengeRequired(true);
          setTurnstileSiteKey(resolvedSiteKey);
          throw new Error('Security verification required. Please complete the verification below.');
        }
        throw new Error(error.detail || 'Sign-in failed. Please check your credentials and try again.');
      }
      const data = await res.json();
      setOwnerPassword('');
      setTurnstileToken('');
      setChallengeRequired(false);
      setAuthSession(data);
      setIsAuthenticated(true);
    } catch (error) {
      setAuthError(error.message || 'Could not sign in. Check the API connection and try again.');
    } finally {
      setIsSigningIn(false);
    }
  };

  const handleOwnerLogout = async () => {
    try { await apiFetch('/api/auth/logout', { method: 'POST' }); }
    finally {
      setAuthSession(null);
      setIsAuthenticated(false);
    }
  };

  const handleSwitchTenant = async (tenantId) => {
    try {
      const res = await apiFetch('/api/auth/switch-tenant', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tenant_id: tenantId }),
      });
      if (res.ok) {
        const data = await res.json();
        setAuthSession(data);
        const url = new URL(window.location);
        url.searchParams.set('business_id', tenantId);
        window.history.pushState({}, '', url.toString());
        window.location.reload();
      }
    } catch (err) {
      console.error('Failed to switch business:', err);
    }
  };

  // Fetch business config
  const fetchConfig = async () => {
    try {
      const res = await apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/review-link`);
      if (res.status === 401) setIsAuthenticated(false);
      if (!res.ok) throw new Error('Could not load restaurant configuration');
      const data = await res.json();
      if (data.business_name) setBusinessName(data.business_name);
      if (data.branch) setBranch(data.branch);
      if (data.category) setCategory(data.category);
      if (data.description) setDescription(data.description);
      if (data.review_url) setGoogleReviewUrl(data.review_url);
      if (data.topics && data.topics.length > 0) setTopics(data.topics);
      if (data.primary_accent) setPrimaryAccent(data.primary_accent);
    } catch (err) {
      console.error('Failed fetching business config:', err);
    }
  };

  // Fetch authentic analytics scoped to tenant
  const fetchAnalytics = async () => {
    setIsLoadingAnalytics(true);
    try {
      const query = businessId ? `?business_id=${encodeURIComponent(businessId)}` : '';
      const res = await apiFetch(`/api/reviews/analytics${query}`);
      if (res.status === 401) setIsAuthenticated(false);
      if (!res.ok) throw new Error('Could not load restaurant activity');
      const data = await res.json();
      setAnalytics(data);
    } catch (err) {
      console.error('Failed fetching analytics:', err);
    } finally {
      setIsLoadingAnalytics(false);
    }
  };

  // Export analytics CSV
  const [isExportingCsv, setIsExportingCsv] = useState(false);
  const handleExportCsv = async () => {
    setIsExportingCsv(true);
    try {
      const query = businessId ? `?business_id=${encodeURIComponent(businessId)}` : '';
      const res = await apiFetch(`/api/reviews/analytics/export${query}`);
      if (res.status === 401) setIsAuthenticated(false);
      if (!res.ok) throw new Error('Failed to download analytics CSV');
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `analytics_${businessId || 'tenant'}_${new Date().toISOString().slice(0, 10)}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Failed exporting analytics CSV:', err);
      alert('Could not export analytics CSV. Please try again.');
    } finally {
      setIsExportingCsv(false);
    }
  };

  // Fetch private feedback tickets
  const fetchPrivateTickets = async () => {
    setIsLoadingTickets(true);
    try {
      const query = businessId ? `?business_id=${encodeURIComponent(businessId)}` : '';
      const res = await apiFetch(`/api/reviews/private-tickets${query}`);
      if (res.status === 401) setIsAuthenticated(false);
      if (res.ok) {
        const data = await res.json();
        setPrivateTickets(Array.isArray(data) ? data : []);
      }
    } catch (err) {
      console.error('Failed fetching private tickets:', err);
    } finally {
      setIsLoadingTickets(false);
    }
  };

  useEffect(() => {
    if (!isAuthenticated) return;
    fetchConfig();
    fetchAnalytics();
    fetchPrivateTickets();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [businessId, isAuthenticated]);

  // Save configuration
  const handleSaveConfig = async (e) => {
    if (e) e.preventDefault();
    setIsSaving(true);
    setSaveSuccessMsg('');

    try {
      const res = await apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/config`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          business_name: businessName,
          branch,
          category,
          description,
          google_review_url: googleReviewUrl,
          topics
        })
      });
      if (res.status === 401) setIsAuthenticated(false);
      if (res.status === 403) {
        const errJson = await res.json().catch(() => ({}));
        throw new Error(errJson.detail || 'Insufficient permissions: Owner role is required to modify setup.');
      }
      if (!res.ok) throw new Error('Could not save configuration');
      await res.json();

      // Persist durable canonical industry and topic settings
      await updateIndustry(selectedIndustry, selectedSubcategory, topics);

      setSaveSuccessMsg('✓ Business setup and industry configuration saved successfully!');
      setTimeout(() => setSaveSuccessMsg(''), 4000);
    } catch (err) {
      console.error('Error saving config:', err);
      alert(err.message || 'Could not save configuration. Please try again.');
    } finally {
      setIsSaving(false);
    }
  };

  // Add custom review topic
  const handleAddTopic = () => {
    const trimmed = newTopicInput.trim();
    if (trimmed && !topics.includes(trimmed)) {
      setTopics([...topics, trimmed]);
      setNewTopicInput('');
    }
  };

  // Reset topics to canonical industry defaults
  const handleApplyIndustryDefaults = () => {
    const indDef = availableIndustries.find((i) => i.id === selectedIndustry) || industryConfig;
    if (indDef?.default_topics?.length > 0) {
      const defaultLabels = indDef.default_topics.map((t) => (typeof t === 'string' ? t : t.label));
      setTopics(defaultLabels);
    }
  };

  // Remove topic
  const handleRemoveTopic = (t) => {
    setTopics(topics.filter(item => item !== t));
  };

  // Toggle supported languages
  const toggleLanguage = (langKey) => {
    if (supportedLanguages.includes(langKey)) {
      if (supportedLanguages.length === 1) return; // Prevent disabling all
      setSupportedLanguages(supportedLanguages.filter(l => l !== langKey));
    } else {
      setSupportedLanguages([...supportedLanguages, langKey]);
    }
  };

  // Update ticket status
  const handleUpdateTicketStatus = async (ticketId, newStatus) => {
    setIsUpdatingTicketId(ticketId);
    try {
      const res = await apiFetch(`/api/reviews/private-tickets/${encodeURIComponent(ticketId)}/status`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: newStatus }),
      });
      if (res.ok) {
        setPrivateTickets(prev =>
          prev.map(t => (t.ticket_id === ticketId ? { ...t, status: newStatus } : t))
        );
        fetchAnalytics();
      } else {
        const err = await res.json().catch(() => ({}));
        alert(err.detail || 'Could not update ticket status.');
      }
    } catch (err) {
      console.error('Failed updating ticket status:', err);
      alert('Network error updating ticket status.');
    } finally {
      setIsUpdatingTicketId(null);
    }
  };

  // Change password
  const handleChangePassword = async (e) => {
    e.preventDefault();
    setPasswordStatus({ type: '', text: '' });

    if (newPassword.trim().length < 12 || newPassword.length > 256) {
      setPasswordStatus({ type: 'error', text: 'New password must be 12 to 256 characters.' });
      return;
    }
    if (newPassword === currentPassword) {
      setPasswordStatus({ type: 'error', text: 'New password must be different from your current password.' });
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

  // Filtered tickets
  const filteredTickets = useMemo(() => {
    if (ticketFilter === 'all') return privateTickets;
    return privateTickets.filter(t => (t.status || 'OPEN').toLowerCase() === ticketFilter);
  }, [privateTickets, ticketFilter]);

  // Hourly distribution formatted for pure SVG chart
  const hourlyChartData = useMemo(() => {
    const dist = analytics.hourly_distribution || {};
    return Object.entries(dist).map(([hour, count]) => ({
      label: hour.split(':')[0],
      value: count,
    }));
  }, [analytics.hourly_distribution]);

  // ─── 0. SESSION LOADING SCREEN ─────────────────────────────────────────────
  if (isCheckingSession) {
    return (
      <div className="vajra-owner-login-canvas" role="status">
        <div style={{ textAlign: 'center', color: '#174D3A' }}>
          <div style={{ fontSize: '32px', marginBottom: '12px' }}>✨</div>
          <p style={{ fontWeight: 600, color: '#26352D' }}>Verifying restaurant manager credentials…</p>
        </div>
      </div>
    );
  }

  // ─── 1. UNAUTHENTICATED SIGN-IN SCREEN ─────────────────────────────────────
  if (!isAuthenticated) {
    return (
      <div className="vajra-owner-login-canvas">
        <div className="vajra-owner-login-box">
          <div style={{ textAlign: 'center' }}>
            <div
              style={{
                width: '48px',
                height: '48px',
                margin: '0 auto 12px auto',
                borderRadius: '10px',
                backgroundColor: '#174D3A',
                border: '1px solid #C6A66B',
                color: '#C6A66B',
                fontSize: '24px',
                fontWeight: 800,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                boxShadow: '0 4px 12px rgba(23,77,58,0.2)',
              }}
            >
              V
            </div>
            <h1 style={{ fontSize: '22px', fontWeight: 700, color: '#26352D', margin: '0 0 4px 0' }}>
              Restaurant Owner Portal
            </h1>
            <p style={{ fontSize: '13px', color: '#718078', margin: 0 }}>
              Sign in to manage your AI review assistant and guest feedback.
            </p>
          </div>

          {authError && (
            <AdminNotification
              type="error"
              message={authError}
            />
          )}

          <form onSubmit={handleOwnerLogin} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
            <AdminInput
              label="Account Email"
              id="owner-email"
              required
              type="email"
              value={ownerEmail}
              onChange={(e) => setOwnerEmail(e.target.value)}
              placeholder="owner@yourrestaurant.com"
              autoComplete="email"
            />

            <AdminInput
              label="Password"
              id="owner-password"
              type="password"
              value={ownerPassword}
              onChange={(e) => setOwnerPassword(e.target.value)}
              placeholder="••••••••••••"
              required
              autoComplete="current-password"
            />

            {challengeRequired && (
              <div style={{
                background: '#F8FAF9',
                border: '1px solid #DCE5DD',
                borderRadius: '8px',
                padding: '12px',
                display: 'flex',
                flexDirection: 'column',
                gap: '8px',
              }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '13px', fontWeight: 600, color: '#174D3A' }}>
                  <span>🛡️</span>
                  <span>Security Verification Required</span>
                </div>
                <div ref={turnstileContainerRef} id="turnstile-widget-container" style={{ minHeight: '65px' }} />
                {(!window.turnstile) && (
                  <AdminInput
                    label="Verification Token"
                    id="owner-turnstile-token"
                    type="text"
                    value={turnstileToken}
                    onChange={(e) => setTurnstileToken(e.target.value)}
                    placeholder="Enter verification token"
                  />
                )}
              </div>
            )}

            <AdminButton
              type="submit"
              variant="primary"
              disabled={isSigningIn}
              style={{ marginTop: '8px', height: '42px', fontSize: '14px' }}
            >
              {isSigningIn ? 'Signing in…' : 'Sign In to Owner Portal'}
            </AdminButton>
          </form>

          <div style={{ textAlign: 'center', fontSize: '12px', color: '#718078', borderTop: '1px solid #E3E8E3', paddingTop: '16px' }}>
            <span>🔒 Multi-tenant isolation verified • VAJRA AI Client Portal</span>
          </div>
        </div>
      </div>
    );
  }

  // ─── 2. AUTHENTICATED OWNER PORTAL (SHARED 5-SECTION TEMPLATE) ──────────────
  return (
    <div className="vajra-owner-shell">
      {/* Top Owner Header */}
      <header className="vajra-owner-topbar">
        <div className="vajra-owner-brand">
          <div className="vajra-owner-emblem">V</div>
          <div className="vajra-owner-titles">
            <div className="vajra-owner-title-row">
              <span className="vajra-owner-name">{businessName}</span>
              {branch && <span className="vajra-owner-branch-badge">{branch}</span>}
            </div>
            <span className="vajra-owner-subline">
              <span>{category}</span>
              <span>•</span>
              <span>Owner Portal</span>
            </span>
          </div>
        </div>

        <div className="vajra-owner-top-actions">
          {/* Tenant Switcher (when multiple businesses linked) */}
          {authSession?.available_tenants?.length > 1 && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ fontSize: '12px', color: '#718078', fontWeight: 600 }}>Location:</span>
              <AdminSelect
                value={authSession.active_tenant?.id || businessId}
                onChange={(e) => handleSwitchTenant(e.target.value)}
                options={authSession.available_tenants.map((t) => ({
                  value: t.id,
                  label: `${t.business_name} (${t.role})`,
                }))}
              />
            </div>
          )}

          {/* Membership Role Badge */}
          {authSession?.active_tenant?.role && (
            <AdminBadge variant="neutral">
              {authSession.active_tenant.role.toUpperCase()}
            </AdminBadge>
          )}

          {/* Preview Customer Experience Button */}
          {onPreviewCustomer && (
            <AdminButton
              variant="gold"
              size="sm"
              onClick={onPreviewCustomer}
              title="Experience the review flow as a dining guest"
            >
              👁️ Preview Guest Flow
            </AdminButton>
          )}

          {/* Sign Out Button */}
          <AdminButton
            variant="outline"
            size="sm"
            onClick={handleOwnerLogout}
          >
            Sign Out
          </AdminButton>
        </div>
      </header>

      {/* Standardized 5-Section Navigation Bar */}
      <nav className="vajra-owner-nav-bar" aria-label="Restaurant Owner Navigation">
        <button
          type="button"
          className={`vajra-owner-tab ${activeTab === 'home' ? 'active' : ''}`}
          onClick={() => setActiveTab('home')}
        >
          <span>🏠</span>
          <span>Home</span>
        </button>

        <button
          type="button"
          className={`vajra-owner-tab ${activeTab === 'setup' ? 'active' : ''}`}
          onClick={() => setActiveTab('setup')}
        >
          <span>⚙️</span>
          <span>Review Setup</span>
        </button>

        <button
          type="button"
          className={`vajra-owner-tab ${activeTab === 'activity' ? 'active' : ''}`}
          onClick={() => setActiveTab('activity')}
        >
          <span>📈</span>
          <span>Review Activity & Analytics</span>
        </button>

        <button
          type="button"
          className={`vajra-owner-tab ${activeTab === 'feedback' ? 'active' : ''}`}
          onClick={() => setActiveTab('feedback')}
        >
          <span>📥</span>
          <span>Private Feedback Inbox</span>
          {analytics?.private_tickets_summary?.open > 0 && (
            <span className="vajra-tab-counter-pill">
              {analytics.private_tickets_summary.open}
            </span>
          )}
        </button>

        <button
          type="button"
          className={`vajra-owner-tab ${activeTab === 'settings' ? 'active' : ''}`}
          onClick={() => setActiveTab('settings')}
        >
          <span>🔧</span>
          <span>Settings</span>
        </button>
      </nav>

      {/* Main Content Area */}
      <main className="vajra-owner-main">
        {/* ==================================================================
            SECTION 1: HOME
            ================================================================== */}
        {activeTab === 'home' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '22px' }}>
            {/* Welcome Hero Banner */}
            <div className="vajra-owner-hero">
              <div className="vajra-hero-info">
                <span className="vajra-hero-tag">Active Review Assistant</span>
                <h2 className="vajra-hero-heading">
                  {businessName} {branch && `(${branch})`}
                </h2>
                <p className="vajra-hero-desc">
                  {description || 'Empowering your restaurant with authentic Google Reviews and proactive diner feedback.'}
                </p>
              </div>

              <div className="vajra-hero-actions">
                <AdminButton
                  variant="primary"
                  onClick={() => setActiveTab('activity')}
                >
                  📊 Detailed Analytics
                </AdminButton>
                {onPreviewCustomer && (
                  <AdminButton
                    variant="outline"
                    onClick={onPreviewCustomer}
                  >
                    👁️ Test Diner Journey
                  </AdminButton>
                )}
              </div>
            </div>

            {/* Restaurant World Scene Container */}
            <AdminCard title="Dining Room Ambience & Assistant Context" subtitle="Visual preview of your dining environment">
              <NastaGharRestaurantScene compact={true} />
            </AdminCard>

            {/* Performance Statistics Grid */}
            <div>
              <div style={{ marginBottom: '12px', fontSize: '13px', fontWeight: 600, color: '#718078', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                Performance Statistics
              </div>
              <div className="vajra-kpi-grid">
                <AdminKpi
                  label="AI Review Generations"
                  value={analytics.total_generations || 0}
                  trend="Real-time"
                  trendDirection="positive"
                  subtext="Customer drafts synthesized"
                  icon={<span>⚡</span>}
                />

                <AdminKpi
                  label="Google Review Clicks"
                  value={analytics.google_clicks || 0}
                  trend={`${analytics.conversion_rate_percent || 0}%`}
                  trendDirection="positive"
                  subtext="Handoff journeys to Maps"
                  icon={<span>⭐</span>}
                  goldIcon
                />

                <AdminKpi
                  label="Customer Rating"
                  value={analytics.rating_overview?.average_rating != null ? `${analytics.rating_overview.average_rating}★` : '—'}
                  trend={`${analytics.rating_overview?.total_ratings || 0} ratings`}
                  trendDirection="neutral"
                  subtext="Average guest satisfaction score"
                  icon={<span>🌟</span>}
                />

                <AdminKpi
                  label="Private Feedback Inbox"
                  value={`${analytics.private_tickets_summary?.total || 0} Total`}
                  trend={`${analytics.private_tickets_summary?.open || 0} Open`}
                  trendDirection={analytics.private_tickets_summary?.open > 0 ? 'negative' : 'positive'}
                  subtext="Direct management feedback"
                  icon={<span>💬</span>}
                />
              </div>
            </div>

            {/* Operating Windows & Busiest Day */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '20px' }}>
              <AdminCard title="Peak Review Engagement Window" subtitle="Busiest interaction hour in local restaurant timezone">
                <div style={{ fontSize: '26px', fontWeight: 700, color: '#174D3A', margin: '8px 0' }}>
                  {analytics.peak_usage_time || 'No data yet'}
                </div>
                <p style={{ fontSize: '13px', color: '#718078', margin: 0 }}>
                  Peak digital review assistant engagement window calculated from authentic scan logs.
                </p>
              </AdminCard>

              <AdminCard title="Busiest Day of Week" subtitle="Day with the highest recorded guest review activity">
                <div style={{ fontSize: '26px', fontWeight: 700, color: '#C6A66B', margin: '8px 0' }}>
                  {analytics.busiest_day || 'No data yet'}
                </div>
                <p style={{ fontSize: '13px', color: '#718078', margin: 0 }}>
                  Day of the week with the greatest volume of customer review generations.
                </p>
              </AdminCard>

              <AdminCard title="Draft-to-Maps Conversion Rate" subtitle="Percentage of diners who clicked Google Review link">
                <div style={{ fontSize: '26px', fontWeight: 700, color: '#1D7A4D', margin: '8px 0' }}>
                  {analytics.conversion_rate_percent || 0}%
                </div>
                <p style={{ fontSize: '13px', color: '#718078', margin: 0 }}>
                  Diners who proceeded to the official Google Maps link after synthesizing a review draft.
                </p>
              </AdminCard>
            </div>

            {/* Key Business Insights */}
            {analytics.business_insights && analytics.business_insights.length > 0 && (
              <AdminCard
                title="Key Business Insights"
                subtitle="Factual operational conclusions derived strictly from customer review data"
              >
                <ul style={{ margin: 0, paddingLeft: '20px', color: '#26352D', lineHeight: '1.7', fontSize: '14px' }}>
                  {analytics.business_insights.map((insight, idx) => (
                    <li key={idx} style={{ marginBottom: '4px' }}>{insight}</li>
                  ))}
                </ul>
              </AdminCard>
            )}

            {/* Recent Customer Activity Timeline */}
            <AdminCard title="Recent Customer Activity" subtitle="Chronological timeline of latest dining review journeys">
              {analytics.recent_activity && analytics.recent_activity.length > 0 ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                  {analytics.recent_activity.map((entry, idx) => (
                    <div
                      key={idx}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: '12px',
                        padding: '10px 14px',
                        backgroundColor: '#FAF9F6',
                        borderRadius: '8px',
                        border: '1px solid #E3E8E3',
                        fontSize: '13.5px',
                        color: '#26352D',
                      }}
                    >
                      <span style={{ color: '#174D3A', fontSize: '12px' }}>●</span>
                      <span>{entry}</span>
                    </div>
                  ))}
                </div>
              ) : (
                <div style={{ padding: '24px', textAlign: 'center', color: '#718078', fontSize: '13.5px' }}>
                  No customer activity recorded yet. Preview the customer journey to record initial interactions.
                </div>
              )}
            </AdminCard>
          </div>
        )}

        {/* ==================================================================
            SECTION 2: REVIEW SETUP
            ================================================================== */}
        {activeTab === 'setup' && (
          <form onSubmit={handleSaveConfig} style={{ display: 'flex', flexDirection: 'column', gap: '22px' }}>
            <AdminCard
              title="Restaurant Profile & Branding"
              subtitle="Configure your restaurant profile, primary accent color, and Google Review URL"
              actions={
                <AdminButton
                  type="submit"
                  variant="primary"
                  disabled={isSaving}
                >
                  {isSaving ? 'Saving...' : '💾 Save Setup'}
                </AdminButton>
              }
            >
              {saveSuccessMsg && (
                <div style={{ marginBottom: '16px' }}>
                  <AdminNotification
                    type="success"
                    message={saveSuccessMsg}
                  />
                </div>
              )}

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '18px' }}>
                <AdminInput
                  label="Business Name"
                  id="setup-business-name"
                  value={businessName}
                  onChange={(e) => setBusinessName(e.target.value)}
                  required
                />

                <AdminInput
                  label="Branch / Location Name"
                  id="setup-branch"
                  value={branch}
                  onChange={(e) => setBranch(e.target.value)}
                  placeholder="e.g. Downtown, Jubilee Garden"
                />

                <div className="vajra-form-group">
                  <label className="vajra-form-label">Industry Classification</label>
                  <AdminSelect
                    value={selectedIndustry}
                    onChange={(e) => handleIndustryChange(e.target.value)}
                    options={availableIndustries.map((ind) => ({
                      value: ind.id,
                      label: `${ind.icon || '🏢'} ${ind.name}${ind.is_restricted ? ' (Restricted)' : ''}`
                    }))}
                  />
                  <span style={{ fontSize: '11.5px', color: '#718078', marginTop: '4px', display: 'block' }}>
                    Touchpoint: <strong>{industryConfig?.terminology?.touchpoint_label || 'Table Number'}</strong> • Customer: <strong>{industryConfig?.terminology?.customer_label || 'Customer'}</strong>
                  </span>
                </div>

                <div className="vajra-form-group">
                  <label className="vajra-form-label">Business Subcategory</label>
                  {availableIndustries.find((i) => i.id === selectedIndustry)?.subcategories?.length > 0 ? (
                    <AdminSelect
                      value={selectedSubcategory}
                      onChange={(e) => {
                        setSelectedSubcategory(e.target.value);
                        setCategory(e.target.value);
                      }}
                      options={
                        availableIndustries.find((i) => i.id === selectedIndustry).subcategories.map((sub) => ({
                          value: sub,
                          label: sub
                        }))
                      }
                    />
                  ) : (
                    <AdminInput
                      id="setup-category"
                      value={category}
                      onChange={(e) => {
                        setCategory(e.target.value);
                        setSelectedSubcategory(e.target.value);
                      }}
                      placeholder="e.g. Breakfast & Snacks, Artisanal Cafe"
                    />
                  )}
                </div>

                <div className="vajra-form-group">
                  <label className="vajra-form-label">Appearance &amp; Theme Control</label>
                  <div
                    style={{
                      padding: '10px 12px',
                      borderRadius: '8px',
                      border: '1px solid #E3E8E3',
                      backgroundColor: '#FAF9F6',
                      fontSize: '12.5px',
                      color: '#5F6F66',
                    }}
                  >
                    Theme colors and appearance ({primaryAccent}) are centrally managed by VAJRA AI Admin.
                  </div>
                </div>
              </div>

              <div style={{ marginTop: '16px' }} className="vajra-form-group">
                <label className="vajra-form-label">Restaurant Welcome Description</label>
                <textarea
                  rows={2}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="A short welcome note for your diners."
                  className="vajra-input"
                  style={{ height: 'auto', padding: '10px 12px', resize: 'vertical' }}
                />
              </div>

              {/* Google Review URL */}
              <div style={{ marginTop: '20px', paddingTop: '18px', borderTop: '1px solid #E3E8E3' }}>
                <AdminInput
                  label="Official Google Review URL / Place ID"
                  id="setup-review-url"
                  type="url"
                  value={googleReviewUrl}
                  onChange={(e) => setGoogleReviewUrl(e.target.value)}
                  placeholder="https://search.google.com/local/writereview?placeid=..."
                  helperText="Diners who approve their AI-crafted review draft will be redirected straight to this Google Maps review dialog."
                  required
                />

                {googleReviewUrl && isSafeGoogleUrl(googleReviewUrl) && (
                  <div style={{ marginTop: '8px' }}>
                    <a
                      href={googleReviewUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '4px',
                        fontSize: '13px',
                        fontWeight: 600,
                        color: '#174D3A',
                        textDecoration: 'none',
                      }}
                    >
                      ↗ Test Open Google Review Dialog in New Tab
                    </a>
                  </div>
                )}
              </div>
            </AdminCard>

            {/* Supported Languages */}
            <AdminCard
              title="Supported Review Languages"
              subtitle="Select which languages customers can synthesize reviews in"
            >
              <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
                {[
                  { key: 'english', label: '🇬🇧 English' },
                  { key: 'hindi', label: '🇮🇳 हिंदी (Hindi)' },
                  { key: 'gujarati', label: '🇮🇳 ગુજરાતી (Gujarati)' },
                ].map((l) => {
                  const isSelected = supportedLanguages.includes(l.key);
                  return (
                    <button
                      key={l.key}
                      type="button"
                      onClick={() => toggleLanguage(l.key)}
                      className={`vajra-btn ${isSelected ? 'vajra-btn-secondary' : 'vajra-btn-outline'}`}
                      style={isSelected ? { fontWeight: 700 } : undefined}
                    >
                      {l.label} {isSelected ? '✓' : ''}
                    </button>
                  );
                })}
              </div>
            </AdminCard>

            {/* Review Aspects & Keywords */}
            <AdminCard
              title="Review Highlights & Aspects"
              subtitle="Keywords that customers can tap when generating their review draft"
              actions={
                <AdminButton
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={handleApplyIndustryDefaults}
                  title="Load official industry default topics"
                >
                  📋 Apply Industry Defaults
                </AdminButton>
              }
            >
              <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '16px' }}>
                {topics.map((t, idx) => (
                  <span key={idx} className="vajra-aspect-tag">
                    <span>{t}</span>
                    <button
                      type="button"
                      className="vajra-aspect-remove-btn"
                      onClick={() => handleRemoveTopic(t)}
                      title={`Remove aspect ${t}`}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>

              <div style={{ display: 'flex', gap: '10px', maxWidth: '520px' }}>
                <AdminInput
                  placeholder="e.g. Masala Dosa, Filter Coffee, Quick Service"
                  value={newTopicInput}
                  onChange={(e) => setNewTopicInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      handleAddTopic();
                    }
                  }}
                  style={{ flex: 1 }}
                />
                <AdminButton
                  variant="secondary"
                  onClick={handleAddTopic}
                >
                  + Add Aspect
                </AdminButton>
              </div>
            </AdminCard>
          </form>
        )}

        {/* ==================================================================
            SECTION 3: REVIEW ACTIVITY & ANALYTICS
            ================================================================== */}
        {activeTab === 'activity' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '22px' }}>
            {/* Mandatory Data Integrity Disclaimer */}
            <div
              style={{
                backgroundColor: '#DCE5DD',
                border: '1px solid #BFE4CE',
                borderRadius: '10px',
                padding: '16px 20px',
                color: '#174D3A',
                fontSize: '13px',
                lineHeight: '1.55',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '4px', flexWrap: 'wrap', gap: '8px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontWeight: 700, fontSize: '13.5px' }}>
                  <span>ℹ️</span> Data Integrity & Metric Disclosure
                </div>
                <span style={{ fontSize: '12px', background: '#FFFFFF', padding: '2px 8px', borderRadius: '4px', fontWeight: 600 }}>
                  Timezone: {analytics.timezone || 'Asia/Kolkata'}
                </span>
              </div>
              <p style={{ margin: 0 }}>
                Review-system usage measures digital customer interactions with our AI review assistant and does <em>not</em> represent total restaurant dining footfall. Google Review link clicks represent customer journeys directed to Google Maps; Google does not provide an external webhook for verified published reviews without an active Google Business Profile API OAuth integration.
              </p>
            </div>

            {/* Core Metrics Overview */}
            <div className="vajra-kpi-grid">
              <AdminKpi
                label="QR Sessions Scanned"
                value={analytics.qr_scans || 0}
                trend="Digital assistant scans"
                trendDirection="neutral"
                icon={<span>📱</span>}
              />
              <AdminKpi
                label="AI Review Drafts Created"
                value={analytics.total_generations || 0}
                trend="Synthesized drafts"
                trendDirection="positive"
                icon={<span>⚡</span>}
              />
              <AdminKpi
                label="Google Review Link Clicks"
                value={analytics.google_clicks || 0}
                trend="Maps handoffs"
                trendDirection="positive"
                icon={<span>⭐</span>}
                goldIcon
              />
              <AdminKpi
                label="Draft-to-Maps Conversion"
                value={`${analytics.conversion_rate_percent || 0}%`}
                trend="Completion rate"
                trendDirection="positive"
                icon={<span>🎯</span>}
              />
            </div>

            {/* Hourly Usage Analysis (24-Hour Distribution) */}
            <AdminCard
              title="Hourly Usage Analysis (24-Hour Local Time)"
              subtitle={`Hourly breakdown in ${analytics.timezone || 'Asia/Kolkata'} • Peak window: ${analytics.peak_usage_time}`}
              actions={
                <div style={{ display: 'flex', gap: '8px' }}>
                  <AdminButton
                    variant="outline"
                    size="sm"
                    onClick={handleExportCsv}
                    disabled={isExportingCsv}
                  >
                    {isExportingCsv ? 'Exporting…' : '📥 Export CSV'}
                  </AdminButton>
                  <AdminButton
                    variant="outline"
                    size="sm"
                    onClick={fetchAnalytics}
                    disabled={isLoadingAnalytics}
                  >
                    {isLoadingAnalytics ? 'Refreshing…' : '🔄 Refresh Data'}
                  </AdminButton>
                </div>
              }
            >
              <AdminBarChart data={hourlyChartData} height={180} />
            </AdminCard>

            {/* Weekly Usage Analysis */}
            <AdminCard
              title="Weekly Usage Analysis"
              subtitle={`Day-by-day distribution identifying busiest day: ${analytics.busiest_day}`}
            >
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))', gap: '12px' }}>
                {Object.entries(analytics.weekly_distribution || {}).map(([day, count]) => {
                  const maxDayCount = Math.max(1, ...Object.values(analytics.weekly_distribution || {}));
                  const isBusiest = day === analytics.busiest_day && count > 0;

                  return (
                    <div
                      key={day}
                      style={{
                        backgroundColor: isBusiest ? '#DCE5DD' : '#FAF9F6',
                        border: `1px solid ${isBusiest ? '#174D3A' : '#E3E8E3'}`,
                        borderRadius: '8px',
                        padding: '12px',
                        textAlign: 'center',
                      }}
                    >
                      <span style={{ fontSize: '11px', color: '#718078', fontWeight: 600, textTransform: 'uppercase' }}>
                        {day.slice(0, 3)}
                      </span>
                      <strong style={{ fontSize: '20px', color: isBusiest ? '#174D3A' : '#26352D', display: 'block', margin: '4px 0' }}>
                        {count}
                      </strong>
                      <span style={{ fontSize: '11px', color: '#718078' }}>
                        {maxDayCount > 0 ? `${Math.round((count / maxDayCount) * 100)}% load` : '0%'}
                      </span>
                    </div>
                  );
                })}
              </div>
            </AdminCard>

            {/* Seasonal & Festival Comparisons */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '20px' }}>
              {/* Seasonal Analysis */}
              <AdminCard
                title="Seasonal Analysis"
                subtitle="Regional hospitality seasonal breakdown based on event timestamps"
              >
                <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                  {Object.entries(analytics.seasonal_analysis || {}).map(([season, count]) => {
                    const totalSeason = Math.max(1, Object.values(analytics.seasonal_analysis || {}).reduce((a, b) => a + b, 0));
                    const pct = Math.round((count / totalSeason) * 100);

                    return (
                      <div key={season} style={{ backgroundColor: '#FAF9F6', padding: '10px 14px', borderRadius: '8px', border: '1px solid #E3E8E3' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '13px', marginBottom: '6px' }}>
                          <span style={{ color: '#26352D', fontWeight: 600 }}>{season}</span>
                          <span style={{ color: '#718078' }}>{count} interactions ({pct}%)</span>
                        </div>
                        <div style={{ height: '6px', backgroundColor: '#E3E8E3', borderRadius: '3px', overflow: 'hidden' }}>
                          <div style={{ height: '100%', width: `${pct}%`, backgroundColor: '#174D3A', borderRadius: '3px' }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </AdminCard>

              {/* Festival Baseline Comparisons */}
              <AdminCard
                title="Festival & Occasion Comparisons"
                subtitle="Year-specific festival periods compared against baseline"
              >
                <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                  {(analytics.festival_analysis || []).map((fest, idx) => (
                    <div
                      key={idx}
                      style={{
                        backgroundColor: '#FAF9F6',
                        border: '1px solid #E3E8E3',
                        borderRadius: '8px',
                        padding: '12px',
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <strong style={{ color: '#26352D', fontSize: '13.5px' }}>{fest.festival} ({fest.year})</strong>
                        <span style={{ fontSize: '12px', color: '#174D3A', fontWeight: 700 }}>
                          {fest.event_count} events ({fest.daily_rate}/day)
                        </span>
                      </div>
                      <span style={{ fontSize: '11px', color: '#718078', display: 'block', marginTop: '2px' }}>
                        Period: {fest.period}
                      </span>
                      <span
                        style={{
                          fontSize: '11.5px',
                          color: fest.insufficient_historical_data ? '#718078' : '#1D7A4D',
                          display: 'block',
                          marginTop: '4px',
                        }}
                      >
                        {fest.insufficient_historical_data ? '⚠️ ' : '✓ '} {fest.notice}
                      </span>
                    </div>
                  ))}
                </div>
              </AdminCard>
            </div>

            {/* Customer Rating Distribution */}
            <AdminCard title="Customer Rating Distribution" subtitle="5★ down to 1★ review rating breakdown">
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: '14px' }}>
                {[5, 4, 3, 2, 1].map((stars) => {
                  const count = (analytics.rating_distribution || {})[String(stars)] || 0;
                  const total = analytics.rating_overview?.total_ratings || 1;
                  const pct = Math.round((count / total) * 100);

                  return (
                    <div
                      key={stars}
                      style={{
                        backgroundColor: '#FAF9F6',
                        border: '1px solid #E3E8E3',
                        borderRadius: '8px',
                        padding: '14px',
                        textAlign: 'center',
                      }}
                    >
                      <span style={{ color: '#C6A66B', fontSize: '14px', fontWeight: 700 }}>
                        {stars} ★
                      </span>
                      <strong style={{ display: 'block', fontSize: '22px', color: '#26352D', margin: '4px 0' }}>
                        {count}
                      </strong>
                      <span style={{ fontSize: '11.5px', color: '#718078' }}>
                        {pct}% of ratings
                      </span>
                    </div>
                  );
                })}
              </div>
            </AdminCard>
          </div>
        )}

        {/* ==================================================================
            SECTION 4: PRIVATE FEEDBACK INBOX
            ================================================================== */}
        {activeTab === 'feedback' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '22px' }}>
            <AdminCard
              title="Private Feedback Management Inbox"
              subtitle="Direct diner feedback, notes and complaints submitted to restaurant management"
              actions={
                <AdminButton
                  variant="outline"
                  size="sm"
                  onClick={fetchPrivateTickets}
                  disabled={isLoadingTickets}
                >
                  {isLoadingTickets ? 'Loading…' : '🔄 Refresh Inbox'}
                </AdminButton>
              }
            >
              {/* Filter Pills */}
              <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '20px' }}>
                {[
                  { id: 'all', label: 'All Tickets' },
                  { id: 'open', label: 'Open' },
                  { id: 'escalated', label: 'Escalated' },
                  { id: 'resolved', label: 'Resolved' },
                ].map((f) => {
                  const isActive = ticketFilter === f.id;
                  return (
                    <button
                      key={f.id}
                      type="button"
                      onClick={() => setTicketFilter(f.id)}
                      className={`vajra-btn ${isActive ? 'vajra-btn-secondary' : 'vajra-btn-outline'} vajra-btn-sm`}
                      style={isActive ? { fontWeight: 700 } : undefined}
                    >
                      {f.label}
                    </button>
                  );
                })}
              </div>

              {/* Tickets List */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
                {filteredTickets.length > 0 ? (
                  filteredTickets.map((ticket) => {
                    const st = (ticket.status || 'OPEN').toUpperCase();
                    const isUpdating = isUpdatingTicketId === ticket.ticket_id;

                    return (
                      <div key={ticket.ticket_id} className="vajra-ticket-card">
                        <div className="vajra-ticket-top">
                          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                            <strong style={{ color: '#26352D', fontSize: '14px' }}>{ticket.ticket_id}</strong>
                            <AdminBadge variant="neutral">
                              📍 {ticket.table_number ? `${industryConfig?.terminology?.touchpoint_label || 'Touchpoint'}: ${ticket.table_number}` : (industryConfig?.terminology?.customer_label ? `${industryConfig.terminology.customer_label} Feedback` : 'General Experience')}
                            </AdminBadge>
                            <span style={{ color: '#C6A66B', fontSize: '13px' }}>
                              {'★'.repeat(ticket.rating || 3)}
                            </span>
                          </div>

                          <StatusBadge status={st} />
                        </div>

                        <p className="vajra-ticket-quote">
                          "{ticket.diner_note || 'No detailed note provided.'}"
                        </p>

                        {ticket.aspects && ticket.aspects.length > 0 && (
                          <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                            {ticket.aspects.map((asp, idx) => (
                              <span
                                key={idx}
                                style={{
                                  fontSize: '11.5px',
                                  backgroundColor: '#EBEFEA',
                                  color: '#26352D',
                                  padding: '2px 8px',
                                  borderRadius: '4px',
                                }}
                              >
                                {asp}
                              </span>
                            ))}
                          </div>
                        )}

                        <div className="vajra-ticket-footer">
                          <span style={{ fontSize: '12px', color: '#718078' }}>
                            Guest Contact: <strong>{ticket.guest_contact || 'Anonymous'}</strong>
                          </span>

                          <div style={{ display: 'flex', gap: '8px' }}>
                            {st !== 'RESOLVED' && (
                              <AdminButton
                                variant="outline"
                                size="sm"
                                onClick={() => handleUpdateTicketStatus(ticket.ticket_id, 'RESOLVED')}
                                disabled={isUpdating}
                                style={{ color: '#1D7A4D' }}
                              >
                                ✓ Mark Resolved
                              </AdminButton>
                            )}
                            {st !== 'ESCALATED' && (
                              <AdminButton
                                variant="outline"
                                size="sm"
                                onClick={() => handleUpdateTicketStatus(ticket.ticket_id, 'ESCALATED')}
                                disabled={isUpdating}
                                style={{ color: '#B42318' }}
                              >
                                ⚠️ Escalate
                              </AdminButton>
                            )}
                            {st === 'RESOLVED' && (
                              <AdminButton
                                variant="outline"
                                size="sm"
                                onClick={() => handleUpdateTicketStatus(ticket.ticket_id, 'OPEN')}
                                disabled={isUpdating}
                              >
                                🔄 Re-open
                              </AdminButton>
                            )}
                          </div>
                        </div>
                      </div>
                    );
                  })
                ) : (
                  <div style={{ padding: '36px', textAlign: 'center', color: '#718078', fontSize: '13.5px' }}>
                    No private feedback tickets matching the "{ticketFilter}" filter.
                  </div>
                )}
              </div>
            </AdminCard>
          </div>
        )}

        {/* ==================================================================
            SECTION 5: SETTINGS
            ================================================================== */}
        {activeTab === 'settings' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '22px' }}>
            <AdminCard
              title="Restaurant Account & Identifier"
              subtitle="Tenant metadata and authorized membership credentials"
            >
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '16px' }}>
                <div style={{ backgroundColor: '#FAF9F6', padding: '14px', borderRadius: '8px', border: '1px solid #E3E8E3' }}>
                  <span style={{ fontSize: '11px', color: '#718078', textTransform: 'uppercase', fontWeight: 600 }}>
                    Tenant Identifier
                  </span>
                  <div style={{ fontSize: '16px', fontWeight: 700, color: '#26352D', marginTop: '4px' }}>
                    {businessId}
                  </div>
                </div>

                <div style={{ backgroundColor: '#FAF9F6', padding: '14px', borderRadius: '8px', border: '1px solid #E3E8E3' }}>
                  <span style={{ fontSize: '11px', color: '#718078', textTransform: 'uppercase', fontWeight: 600 }}>
                    Account Email
                  </span>
                  <div style={{ fontSize: '16px', fontWeight: 700, color: '#26352D', marginTop: '4px' }}>
                    {authSession?.user?.email || 'N/A'}
                  </div>
                </div>

                <div style={{ backgroundColor: '#FAF9F6', padding: '14px', borderRadius: '8px', border: '1px solid #E3E8E3' }}>
                  <span style={{ fontSize: '11px', color: '#718078', textTransform: 'uppercase', fontWeight: 600 }}>
                    Membership Role
                  </span>
                  <div style={{ fontSize: '16px', fontWeight: 700, color: '#174D3A', marginTop: '4px', textTransform: 'capitalize' }}>
                    {authSession?.active_tenant?.role || 'Manager'}
                  </div>
                </div>
              </div>

              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  const clean = (ownerDisplayName || authSession?.user?.display_name || '').trim();
                  if (!clean) return;
                  setIsSavingOwnerName(true);
                  setOwnerNameMsg({ type: '', text: '' });
                  try {
                    const res = await apiFetch('/api/auth/me', {
                      method: 'PATCH',
                      headers: { 'Content-Type': 'application/json' },
                      body: JSON.stringify({ display_name: clean }),
                    });
                    const data = await res.json().catch(() => ({}));
                    if (!res.ok) {
                      setOwnerNameMsg({ type: 'error', text: data.detail || 'Could not update display name.' });
                    } else {
                      setAuthSession((prev) => (prev ? { ...prev, user: { ...prev.user, display_name: data.display_name || clean } } : prev));
                      setOwnerNameMsg({ type: 'success', text: 'Owner display name updated.' });
                    }
                  } catch {
                    setOwnerNameMsg({ type: 'error', text: 'Network error updating display name.' });
                  } finally {
                    setIsSavingOwnerName(false);
                  }
                }}
                style={{ marginTop: '14px', display: 'flex', flexWrap: 'wrap', alignItems: 'flex-end', gap: '10px' }}
              >
                <label style={{ display: 'grid', gap: '4px', flex: '1 1 220px' }}>
                  <span style={{ fontSize: '11px', color: '#718078', textTransform: 'uppercase', fontWeight: 600 }}>Update Owner Name</span>
                  <input
                    type="text"
                    className="input-field"
                    value={ownerDisplayName !== '' ? ownerDisplayName : (authSession?.user?.display_name || '')}
                    onChange={(e) => setOwnerDisplayName(e.target.value)}
                    placeholder="Your display name"
                    maxLength={150}
                  />
                </label>
                <button type="submit" className="btn btn-secondary" disabled={isSavingOwnerName}>
                  {isSavingOwnerName ? 'Saving…' : 'Save Name'}
                </button>
                {ownerNameMsg.text && (
                  <span role="status" style={{ fontSize: '12.5px', color: ownerNameMsg.type === 'error' ? '#B42318' : '#1D7A4D', width: '100%' }}>
                    {ownerNameMsg.text}
                  </span>
                )}
              </form>

              {accountSummary?.subscription && (
                <div style={{ marginTop: '16px', display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '12px' }}>
                  <div style={{ backgroundColor: '#FAF9F6', padding: '12px', borderRadius: '8px', border: '1px solid #E3E8E3' }}>
                    <span style={{ fontSize: '11px', color: '#718078', textTransform: 'uppercase', fontWeight: 600 }}>Subscription Plan</span>
                    <div style={{ fontSize: '14px', fontWeight: 700, color: '#26352D', marginTop: '4px' }}>
                      {accountSummary.subscription.plan_name} ({accountSummary.subscription.status})
                    </div>
                  </div>
                  <div style={{ backgroundColor: '#FAF9F6', padding: '12px', borderRadius: '8px', border: '1px solid #E3E8E3' }}>
                    <span style={{ fontSize: '11px', color: '#718078', textTransform: 'uppercase', fontWeight: 600 }}>Activation / Expiry</span>
                    <div style={{ fontSize: '13px', fontWeight: 600, color: '#26352D', marginTop: '4px' }}>
                      {accountSummary.subscription.activation_date_str} → {accountSummary.subscription.expiry_date_str}
                    </div>
                  </div>
                  <div style={{ backgroundColor: '#FAF9F6', padding: '12px', borderRadius: '8px', border: '1px solid #E3E8E3' }}>
                    <span style={{ fontSize: '11px', color: '#718078', textTransform: 'uppercase', fontWeight: 600 }}>VAJRA Support</span>
                    <div style={{ fontSize: '13px', fontWeight: 600, color: '#0284c7', marginTop: '4px' }}>
                      <a href="mailto:vajra.techworks@gmail.com">vajra.techworks@gmail.com</a>
                    </div>
                  </div>
                  {accountSummary.subscription.receipt_number && accountSummary.subscription.id && (
                    <div style={{ backgroundColor: '#FAF9F6', padding: '12px', borderRadius: '8px', border: '1px solid #E3E8E3' }}>
                      <span style={{ fontSize: '11px', color: '#718078', textTransform: 'uppercase', fontWeight: 600 }}>Payment Receipt</span>
                      <div style={{ fontSize: '13px', fontWeight: 600, color: '#174D3A', marginTop: '4px' }}>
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
                </div>
              )}

              {onPreviewCustomer && (
                <div style={{ marginTop: '20px', paddingTop: '16px', borderTop: '1px solid #E3E8E3', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
                  <div>
                    <strong style={{ color: '#26352D' }}>Customer Experience Preview</strong>
                    <p style={{ margin: '2px 0 0 0', fontSize: '13px', color: '#718078' }}>
                      Preview what diners see when scanning your digital review assistant QR code.
                    </p>
                  </div>
                  <AdminButton
                    variant="secondary"
                    onClick={onPreviewCustomer}
                  >
                    Open Customer Preview ↗
                  </AdminButton>
                </div>
              )}
            </AdminCard>

            {/* Password Management */}
            <AdminCard
              title="Password Management"
              subtitle="Update your restaurant manager account password securely"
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
                  id="owner-current-password"
                  type="password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  required
                />

                <AdminInput
                  label="New Password (12–256 characters)"
                  id="owner-new-password"
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  required
                />
                <div style={{ fontSize: '12px', color: '#475569' }}>
                  Checklist: minimum 12 characters, different from current password, avoid common phrases.
                </div>

                <AdminInput
                  label="Confirm New Password"
                  id="owner-confirm-password"
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                />

                <div style={{ marginTop: '6px' }}>
                  <AdminButton
                    type="submit"
                    variant="primary"
                    disabled={isChangingPassword}
                  >
                    {isChangingPassword ? 'Updating Password…' : 'Update Password'}
                  </AdminButton>
                </div>
              </form>
            </AdminCard>
          </div>
        )}
      </main>
    </div>
  );
}
