import { useState, useEffect, useCallback, useMemo } from 'react';
import { apiFetch } from '../lib/api';
import TemplateManager from './admin/TemplateManager';
import AdminTemplateStudio from './admin/AdminTemplateStudio';
import AdminDigitalCardStudio from './admin/AdminDigitalCardStudio';
import AdminBusinessAppearance from './admin/AdminBusinessAppearance';
import SecurityShieldDashboard from './admin/SecurityShieldDashboard';
import {
  BuildingIcon,
  SparklesIcon,
  PaletteIcon,
  LayersIcon,
  ShieldIcon,
  RefreshIcon,
  PlusIcon,
  SearchIcon,
  StarIcon,
  CardIcon,
  BriefcaseIcon,
  CheckCircleIcon,
  PauseCircleIcon,
  UserIcon,
  TrashIcon,
  RotateCcwIcon,
} from './admin/AdminIcons';
import './admin/VajraAdmin.css';

const PACKAGE_OPTIONS = [
  { id: 'both', label: 'Full Suite (Reviews + Digital Card)', entitlements: ['review_manager', 'digital_card'], icon: '🌟' },
  { id: 'review', label: 'Review System Only', entitlements: ['review_manager'], icon: '⭐' },
  { id: 'card', label: 'Digital Business Card Only', entitlements: ['digital_card'], icon: '🪪' },
];

export default function VrajaAdmin({ onNavigateToOwner, onNavigateToCard, onNavigateToReview }) {
  // Session & Auth state
  const [authSession, setAuthSession] = useState(null);
  const [isCheckingSession, setIsCheckingSession] = useState(true);
  const [loginEmail, setLoginEmail] = useState('');
  const [loginPassword, setLoginPassword] = useState('');
  const [loginError, setLoginError] = useState('');
  const [isLoggingIn, setIsLoggingIn] = useState(false);

  // Tenant list state
  const [tenants, setTenants] = useState([]);
  const [removedTenants, setRemovedTenants] = useState([]);
  const [isLoadingTenants, setIsLoadingTenants] = useState(false);
  const [isLoadingRemoved, setIsLoadingRemoved] = useState(false);
  const [showRemovedView, setShowRemovedView] = useState(false);
  const [tenantError, setTenantError] = useState('');

  // Filtering & Search
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all'); // all, active, suspended
  const [packageFilter, setPackageFilter] = useState('all'); // all, both, review, card

  // Action states (status/entitlement update)
  const [actionLoadingId, setActionLoadingId] = useState(null);
  const [actionMessage, setActionMessage] = useState({ type: '', text: '' });

  // Detail Modal / Drawer & Status / Removal Confirmation
  const [selectedTenant, setSelectedTenant] = useState(null);
  const [confirmStatusTenant, setConfirmStatusTenant] = useState(null);
  const [removeModalTenant, setRemoveModalTenant] = useState(null);
  const [removeConfirmInput, setRemoveConfirmInput] = useState('');
  const [removeError, setRemoveError] = useState('');
  const [isRemoving, setIsRemoving] = useState(false);
  const [adminTab, setAdminTab] = useState('tenants'); // 'tenants' | 'studio' | 'appearance' | 'templates' | 'security'
  const [studioTenantId, setStudioTenantId] = useState('');

  // Onboarding Modal state
  const [showOnboardModal, setShowOnboardModal] = useState(false);
  const [onboardForm, setOnboardForm] = useState({
    tenant_id: '',
    business_name: '',
    owner_email: '',
    owner_password: '',
    owner_name: '',
    package_type: 'both',
    category: 'Cafe',
    review_url: '',
    branch: '',
  });
  const [isOnboarding, setIsOnboarding] = useState(false);
  const [onboardError, setOnboardError] = useState('');
  const [onboardSuccess, setOnboardSuccess] = useState(null);

  // Check auth session without triggering browser 401 console errors on signed-out load
  const verifySession = useCallback(async () => {
    setIsCheckingSession(true);
    try {
      const res = await apiFetch('/api/auth/session-status?scope=admin');
      if (res.ok) {
        const data = await res.json();
        setAuthSession(data?.authenticated ? data : null);
      } else {
        setAuthSession(null);
      }
    } catch {
      setAuthSession(null);
    } finally {
      setIsCheckingSession(false);
    }
  }, []);

  useEffect(() => {
    verifySession();
  }, [verifySession]);

  // Load tenants when authenticated as platform admin
  const fetchTenants = useCallback(async () => {
    if (!authSession?.user?.is_platform_admin) return;
    setIsLoadingTenants(true);
    setTenantError('');
    try {
      const res = await apiFetch('/api/platform/tenants');
      if (res.ok) {
        const data = await res.json();
        setTenants(Array.isArray(data) ? data : []);
      } else {
        const err = await res.json().catch(() => ({}));
        setTenantError(err.detail || 'Failed to load tenants list.');
      }
    } catch {
      setTenantError('Network error while loading tenants list.');
    } finally {
      setIsLoadingTenants(false);
    }
  }, [authSession]);

  const fetchRemovedTenants = useCallback(async () => {
    if (!authSession?.user?.is_platform_admin) return;
    setIsLoadingRemoved(true);
    try {
      const res = await apiFetch('/api/platform/tenants/removed');
      if (res.ok) {
        const data = await res.json();
        setRemovedTenants(Array.isArray(data) ? data : []);
      }
    } catch {
      // ignore secondary list errors
    } finally {
      setIsLoadingRemoved(false);
    }
  }, [authSession]);

  useEffect(() => {
    if (authSession?.user?.is_platform_admin) {
      fetchTenants();
      fetchRemovedTenants();
    }
  }, [authSession, fetchTenants, fetchRemovedTenants]);

  // Handle Admin Login
  const handleLogin = async (e) => {
    e.preventDefault();
    setLoginError('');
    setIsLoggingIn(true);
    try {
      const res = await apiFetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: loginEmail, password: loginPassword, session_scope: 'admin' }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setAuthSession(data);
        setLoginEmail('');
        setLoginPassword('');
      } else {
        setLoginError(data.detail || 'Login failed. Please check your credentials.');
      }
    } catch {
      setLoginError('Unable to connect to authentication service.');
    } finally {
      setIsLoggingIn(false);
    }
  };

  // Handle Admin Logout (revoke only admin session unless non-admin Access Restricted screen clears owner session)
  const handleLogout = async () => {
    const logoutScope = authSession?.user?.is_platform_admin ? 'admin' : 'owner';
    try {
      await apiFetch(`/api/auth/logout?scope=${logoutScope}`, { method: 'POST' });
    } catch {
      // ignore
    }
    setAuthSession(null);
    setTenants([]);
    setRemovedTenants([]);
  };

  // Handle Soft-Delete (Remove Account) for suspended tenant
  const handleConfirmRemoveTenant = async (e) => {
    e.preventDefault();
    if (!removeModalTenant) return;
    const expectedId = removeModalTenant.id;
    if (removeConfirmInput.trim().toLowerCase() !== expectedId.toLowerCase()) {
      setRemoveError(`Please type "${expectedId}" exactly to confirm account removal.`);
      return;
    }

    setIsRemoving(true);
    setRemoveError('');
    setActionMessage({ type: '', text: '' });
    try {
      const res = await apiFetch(`/api/platform/tenants/${encodeURIComponent(expectedId)}/remove`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ confirm_tenant_id: removeConfirmInput.trim() }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setTenants((prev) => prev.filter((t) => t.id !== expectedId));
        if (selectedTenant?.id === expectedId) {
          setSelectedTenant(null);
        }
        setRemoveModalTenant(null);
        setRemoveConfirmInput('');
        await fetchRemovedTenants();
        setActionMessage({
          type: 'success',
          text: `Tenant '${expectedId}' removed from active operations. Historical records preserved in Removed Accounts.`,
        });
      } else {
        setRemoveError(data.detail || 'Failed to remove tenant account.');
        if (res.status === 401 || res.status === 403) {
          verifySession();
        }
      }
    } catch {
      setRemoveError('Network error while removing tenant account.');
    } finally {
      setIsRemoving(false);
    }
  };

  // Handle Restore Account (returns tenant in suspended state)
  const handleRestoreTenant = async (tenant) => {
    setActionLoadingId(tenant.id);
    setActionMessage({ type: '', text: '' });
    try {
      const res = await apiFetch(`/api/platform/tenants/${encodeURIComponent(tenant.id)}/restore`, {
        method: 'POST',
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        await Promise.all([fetchTenants(), fetchRemovedTenants()]);
        setActionMessage({
          type: 'success',
          text: `Tenant '${tenant.id}' restored in SUSPENDED state. Explicit reactivation is required before it can go live.`,
        });
      } else {
        setActionMessage({ type: 'error', text: data.detail || 'Failed to restore tenant account.' });
        if (res.status === 401 || res.status === 403) {
          verifySession();
        }
      }
    } catch {
      setActionMessage({ type: 'error', text: 'Network error while restoring tenant account.' });
    } finally {
      setActionLoadingId(null);
    }
  };

  // Handle Status Toggle (active <-> suspended)
  const handleToggleStatus = async (tenant) => {
    const nextStatus = tenant.status === 'active' ? 'suspended' : 'active';
    setActionLoadingId(tenant.id);
    setActionMessage({ type: '', text: '' });
    try {
      const res = await apiFetch(`/api/platform/tenants/${encodeURIComponent(tenant.id)}/status`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: nextStatus }),
      });
      if (res.ok) {
        setTenants((prev) =>
          prev.map((t) => (t.id === tenant.id ? { ...t, status: nextStatus } : t))
        );
        if (selectedTenant?.id === tenant.id) {
          setSelectedTenant((prev) => ({ ...prev, status: nextStatus }));
        }
        setActionMessage({
          type: 'success',
          text: `Tenant '${tenant.id}' status changed to ${nextStatus.toUpperCase()}. Immediate effect applied.`,
        });
      } else {
        const err = await res.json().catch(() => ({}));
        setActionMessage({ type: 'error', text: err.detail || 'Failed to update tenant status.' });
        if (res.status === 401 || res.status === 403) {
          verifySession();
        }
      }
    } catch {
      setActionMessage({ type: 'error', text: 'Network error updating tenant status.' });
    } finally {
      setActionLoadingId(null);
    }
  };

  // Handle Entitlement Package Update
  const handleUpdateEntitlements = async (tenant, targetEntitlements) => {
    setActionLoadingId(tenant.id);
    setActionMessage({ type: '', text: '' });
    try {
      const res = await apiFetch(`/api/platform/tenants/${encodeURIComponent(tenant.id)}/entitlements`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ entitlements: targetEntitlements }),
      });
      if (res.ok) {
        const updated = await res.json();
        setTenants((prev) =>
          prev.map((t) => (t.id === tenant.id ? { ...t, entitlements: updated.entitlements } : t))
        );
        if (selectedTenant?.id === tenant.id) {
          setSelectedTenant((prev) => ({ ...prev, entitlements: updated.entitlements }));
        }
        setActionMessage({
          type: 'success',
          text: `Updated entitlements for '${tenant.id}'. Active features: [${targetEntitlements.join(', ')}].`,
        });
      } else {
        const err = await res.json().catch(() => ({}));
        setActionMessage({ type: 'error', text: err.detail || 'Failed to update entitlements.' });
        if (res.status === 401 || res.status === 403) {
          verifySession();
        }
      }
    } catch {
      setActionMessage({ type: 'error', text: 'Network error updating entitlements.' });
    } finally {
      setActionLoadingId(null);
    }
  };

  // Fetch Tenant Admin Details
  const handleViewTenantDetails = async (tenantId) => {
    setActionMessage({ type: '', text: '' });
    try {
      const res = await apiFetch(`/api/platform/tenants/${encodeURIComponent(tenantId)}`);
      if (res.ok) {
        const data = await res.json();
        setSelectedTenant(data);
      } else {
        const err = await res.json().catch(() => ({}));
        setActionMessage({ type: 'error', text: err.detail || 'Failed to load tenant details.' });
      }
    } catch {
      setActionMessage({ type: 'error', text: 'Network error loading tenant details.' });
    }
  };

  // Handle Onboarding New Tenant
  const handleOnboardSubmit = async (e) => {
    e.preventDefault();
    setOnboardError('');
    setOnboardSuccess(null);
    setIsOnboarding(true);

    const chosenPkg = PACKAGE_OPTIONS.find((p) => p.id === onboardForm.package_type);
    const entitlements = chosenPkg ? chosenPkg.entitlements : ['review_manager', 'digital_card'];

    const payload = {
      tenant_id: onboardForm.tenant_id.trim().toLowerCase(),
      business_name: onboardForm.business_name.trim(),
      owner_email: onboardForm.owner_email.trim().toLowerCase(),
      owner_password: onboardForm.owner_password,
      owner_name: onboardForm.owner_name.trim() || undefined,
      category: onboardForm.category.trim() || 'Cafe',
      review_url: onboardForm.review_url.trim() || undefined,
      branch: onboardForm.branch.trim() || undefined,
      entitlements,
      status: 'active',
    };

    try {
      const res = await apiFetch('/api/platform/tenants', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setOnboardSuccess(data);
        fetchTenants();
        // Reset form
        setOnboardForm({
          tenant_id: '',
          business_name: '',
          owner_email: '',
          owner_password: '',
          owner_name: '',
          package_type: 'both',
          category: 'Cafe',
          review_url: '',
          branch: '',
        });
      } else {
        setOnboardError(data.detail || 'Tenant onboarding failed.');
      }
    } catch {
      setOnboardError('Network error during tenant onboarding.');
    } finally {
      setIsOnboarding(false);
    }
  };

  // Helper to categorize tenant package
  const getPackageKey = (ents) => {
    const list = Array.isArray(ents) ? ents : [];
    const hasRev = list.includes('review_manager');
    const hasCard = list.includes('digital_card');
    if (hasRev && hasCard) return 'both';
    if (hasRev) return 'review';
    if (hasCard) return 'card';
    return 'none';
  };

  // Filtered tenants calculation
  const filteredTenants = useMemo(() => {
    return tenants.filter((t) => {
      // Search match
      const q = searchQuery.toLowerCase().trim();
      const matchSearch =
        !q ||
        t.id?.toLowerCase().includes(q) ||
        t.business_name?.toLowerCase().includes(q) ||
        t.owner_email?.toLowerCase().includes(q);

      // Status match
      const matchStatus =
        statusFilter === 'all' || t.status === statusFilter;

      // Package match
      const pkgKey = getPackageKey(t.entitlements);
      const matchPackage =
        packageFilter === 'all' || pkgKey === packageFilter;

      return matchSearch && matchStatus && matchPackage;
    });
  }, [tenants, searchQuery, statusFilter, packageFilter]);

  // Overall metrics calculation
  const metrics = useMemo(() => {
    let active = 0;
    let suspended = 0;
    let both = 0;
    let reviewOnly = 0;
    let cardOnly = 0;

    tenants.forEach((t) => {
      if (t.status === 'active') active += 1;
      if (t.status === 'suspended') suspended += 1;
      const pkg = getPackageKey(t.entitlements);
      if (pkg === 'both') both += 1;
      else if (pkg === 'review') reviewOnly += 1;
      else if (pkg === 'card') cardOnly += 1;
    });

    return {
      total: tenants.length,
      active,
      suspended,
      both,
      reviewOnly,
      cardOnly,
    };
  }, [tenants]);

  // ─── LOADING SCREEN ────────────────────────────────────────────────────────
  if (isCheckingSession) {
    return (
      <div className="admin-loading-container" role="status">
        <div className="admin-spinner" />
        <p>Verifying platform administrative credentials…</p>
      </div>
    );
  }

  // ─── UNAUTHENTICATED SCREEN (ADMIN LOGIN) ───────────────────────────────────
  if (!authSession?.authenticated) {
    return (
      <div className="admin-login-layout">
        <div className="admin-login-card">
          <div className="admin-login-header">
            <span className="admin-shield-icon">🛡️</span>
            <h1>VAJRA Admin Panel</h1>
            <p className="admin-login-subtitle">VAJRA Administration • Internal tenant provisioning &amp; governance</p>
          </div>

          {loginError && (
            <div className="admin-alert admin-alert-danger" role="alert">
              ⚠️ {loginError}
            </div>
          )}

          <form onSubmit={handleLogin} className="admin-login-form">
            <label className="admin-form-group">
              <span className="admin-label-text">Platform Admin Email</span>
              <input
                type="email"
                required
                value={loginEmail}
                onChange={(e) => setLoginEmail(e.target.value)}
                placeholder="admin@platform.vraja"
                className="admin-input"
                autoComplete="email"
              />
            </label>

            <label className="admin-form-group">
              <span className="admin-label-text">Password</span>
              <input
                type="password"
                required
                value={loginPassword}
                onChange={(e) => setLoginPassword(e.target.value)}
                placeholder="••••••••••••"
                className="admin-input"
                autoComplete="current-password"
              />
            </label>

            <button
              type="submit"
              disabled={isLoggingIn}
              className="vajra-btn vajra-btn-primary"
            >
              {isLoggingIn ? 'Authenticating…' : 'Sign In to VAJRA Admin Panel'}
            </button>
          </form>

          <div className="admin-login-footer">
            <span>🔒 Restrictive platform access only. Unauthorized attempts are logged.</span>
          </div>
        </div>
      </div>
    );
  }

  // ─── 403 FORBIDDEN: AUTHENTICATED BUT NOT A PLATFORM ADMIN ─────────────────
  if (!authSession.user?.is_platform_admin) {
    return (
      <div className="admin-login-layout">
        <div className="admin-login-card admin-forbidden-card">
          <div className="admin-login-header">
            <span className="admin-shield-icon">🚫</span>
            <h1>Access Restricted</h1>
            <p className="admin-login-subtitle">
              Account <strong>{authSession.user.email}</strong> is not authorized for platform administration.
            </p>
          </div>
          <div className="admin-alert admin-alert-warning">
            This console is reserved strictly for authorized VAJRA AI platform operators. Tenant owners and staff cannot access internal administration tools.
          </div>
          <div className="admin-btn-row">
            <button
              type="button"
              className="vajra-btn vajra-btn-secondary"
              onClick={() => {
                if (onNavigateToOwner) onNavigateToOwner(authSession.active_tenant_id || 'default_business');
              }}
            >
              Go to Business Owner Portal
            </button>
            <button
              type="button"
              className="vajra-btn vajra-btn-ghost"
              onClick={handleLogout}
            >
              Sign Out
            </button>
          </div>
        </div>
      </div>
    );
  }

  // ─── AUTHORIZED PLATFORM ADMIN INTERFACE ───────────────────────────────────
  return (
    <div className="admin-root">
      {/* Top Navigation Bar */}
      <header className="admin-topbar">
        <div className="admin-brand">
          <div className="admin-brand-emblem" aria-hidden="true">V</div>
          <div>
            <h1 className="admin-brand-title">
              <span>VAJRA AI</span>
              <span className="admin-brand-slash">/</span>
              <span>Admin Panel</span>
            </h1>
            <span className="admin-brand-env">VAJRA Administration</span>
          </div>
        </div>

        <div className="admin-user-pill">
          <span className="admin-user-email" style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            <UserIcon size={15} />
            <span>{authSession.user.email}</span>
          </span>
          <span className="admin-badge-admin">Super Admin</span>
          <button
            type="button"
            className="vajra-btn vajra-btn-secondary"
            onClick={handleLogout}
            title="Sign out of VAJRA Admin Panel"
          >
            Sign Out
          </button>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="admin-main">
        {/* Action / Notification Banner */}
        {actionMessage.text && (
          <div className={`admin-notification admin-notification-${actionMessage.type}`} role="status">
            <span>{actionMessage.type === 'success' ? '✅' : '⚠️'} {actionMessage.text}</span>
            <button
              type="button"
              className="admin-notification-close"
              onClick={() => setActionMessage({ type: '', text: '' })}
            >
              ×
            </button>
          </div>
        )}

        {/* Navigation Tabs */}
        <div className="admin-nav-tabs" role="tablist" aria-label="VAJRA Admin Sections">
          <button
            type="button"
            className={`admin-nav-tab ${adminTab === 'tenants' ? 'active' : ''}`}
            onClick={() => setAdminTab('tenants')}
            role="tab"
            aria-selected={adminTab === 'tenants'}
          >
            <BuildingIcon size={16} />
            <span>Tenant Directory</span>
            <span className="admin-tab-count">{tenants.length}</span>
          </button>
          <button
            type="button"
            data-testid="admin-nav-tab-studio"
            className={`admin-nav-tab ${adminTab === 'studio' ? 'active' : ''}`}
            onClick={() => setAdminTab('studio')}
            role="tab"
            aria-selected={adminTab === 'studio'}
          >
            <SparklesIcon size={16} />
            <span>Template Studio</span>
          </button>
          <button
            type="button"
            data-testid="admin-nav-tab-card-studio"
            className={`admin-nav-tab ${adminTab === 'card_studio' ? 'active' : ''}`}
            onClick={() => setAdminTab('card_studio')}
            role="tab"
            aria-selected={adminTab === 'card_studio'}
          >
            <CardIcon size={16} />
            <span>Digital Card Studio</span>
          </button>
          <button
            type="button"
            data-testid="admin-nav-tab-appearance"
            className={`admin-nav-tab ${adminTab === 'appearance' ? 'active' : ''}`}
            onClick={() => setAdminTab('appearance')}
            role="tab"
            aria-selected={adminTab === 'appearance'}
          >
            <PaletteIcon size={16} />
            <span>Business Appearance</span>
          </button>
          <button
            type="button"
            className={`admin-nav-tab ${adminTab === 'templates' ? 'active' : ''}`}
            onClick={() => setAdminTab('templates')}
            role="tab"
            aria-selected={adminTab === 'templates'}
          >
            <LayersIcon size={16} />
            <span>Industry Templates &amp; Themes</span>
          </button>
          <button
            type="button"
            className={`admin-nav-tab ${adminTab === 'security' ? 'active' : ''}`}
            onClick={() => setAdminTab('security')}
            role="tab"
            aria-selected={adminTab === 'security'}
          >
            <ShieldIcon size={16} />
            <span>Security &amp; Alerts</span>
          </button>
        </div>

        {adminTab === 'security' ? (
          <SecurityShieldDashboard />
        ) : adminTab === 'studio' ? (
          <AdminTemplateStudio
            tenants={tenants}
            selectedBusinessId={studioTenantId}
            onChangeBusinessId={(tid) => setStudioTenantId(tid)}
            onStudioPublished={(tid, st) => {
              setActionMessage({
                type: 'success',
                text: `Published v${st?.published_version || 1} live for ${st?.business_name || tid}!`
              });
              fetchTenants();
            }}
            onOpenCustomerPreview={(tid) => onNavigateToReview && onNavigateToReview(tid)}
          />
        ) : adminTab === 'card_studio' ? (
          <AdminDigitalCardStudio
            tenants={tenants}
            selectedBusinessId={studioTenantId}
            onChangeBusinessId={(tid) => setStudioTenantId(tid)}
            onOpenCardPreview={(tid) => onNavigateToCard && onNavigateToCard(tid)}
          />
        ) : adminTab === 'appearance' ? (
          <AdminBusinessAppearance
            tenants={tenants}
            selectedBusinessId={studioTenantId}
            onChangeBusinessId={(tid) => setStudioTenantId(tid)}
            onOpenTemplateStudio={(tid) => {
              setStudioTenantId(tid);
              setAdminTab('studio');
            }}
            onOpenCardPreview={(tid) => onNavigateToCard && onNavigateToCard(tid)}
            onOpenReviewPreview={(tid) => onNavigateToReview && onNavigateToReview(tid)}
          />
        ) : adminTab === 'templates' ? (
          <TemplateManager
            tenants={tenants}
            onAssignmentSuccess={(tid, tpl) => {
              setActionMessage({
                type: 'success',
                text: `Template "${tpl.name}" successfully assigned to ${tid}!`
              });
              fetchTenants();
            }}
          />
        ) : (
          <>
        {/* Overview KPI Metrics */}
        <section className="admin-metrics-grid" aria-label="Platform Overview">
          <div className="admin-metric-card">
            <div className="admin-metric-top">
              <span className="metric-label">Total Tenants</span>
              <span className="admin-metric-icon" aria-hidden="true"><BuildingIcon size={16} /></span>
            </div>
            <span className="metric-value">{metrics.total}</span>
            <span className="metric-sub">Across all packages</span>
          </div>
          <div className="admin-metric-card metric-card-active">
            <div className="admin-metric-top">
              <span className="metric-label">Active Tenants</span>
              <span className="admin-metric-icon" aria-hidden="true"><CheckCircleIcon size={16} /></span>
            </div>
            <span className="metric-value">{metrics.active}</span>
            <span className="metric-sub">Operational &amp; accessible</span>
          </div>
          <div className="admin-metric-card metric-card-suspended">
            <div className="admin-metric-top">
              <span className="metric-label">Suspended</span>
              <span className="admin-metric-icon" aria-hidden="true"><PauseCircleIcon size={16} /></span>
            </div>
            <span className="metric-value">{metrics.suspended}</span>
            <span className="metric-sub">Blocked from dashboard &amp; public</span>
          </div>
          <div className="admin-metric-card metric-card-both">
            <div className="admin-metric-top">
              <span className="metric-label">Full Suite</span>
              <span className="admin-metric-icon" aria-hidden="true"><LayersIcon size={16} /></span>
            </div>
            <span className="metric-value">{metrics.both}</span>
            <span className="metric-sub">Reviews + Digital Card</span>
          </div>
          <div className="admin-metric-card metric-card-review">
            <div className="admin-metric-top">
              <span className="metric-label">Review Only</span>
              <span className="admin-metric-icon" aria-hidden="true"><StarIcon size={16} /></span>
            </div>
            <span className="metric-value">{metrics.reviewOnly}</span>
            <span className="metric-sub">Reviews &amp; private feedback</span>
          </div>
          <div className="admin-metric-card metric-card-card">
            <div className="admin-metric-top">
              <span className="metric-label">Card Only</span>
              <span className="admin-metric-icon" aria-hidden="true"><CardIcon size={16} /></span>
            </div>
            <span className="metric-value">{metrics.cardOnly}</span>
            <span className="metric-sub">Digital Business Card</span>
          </div>
        </section>

        {/* Tenant Management Header & Controls */}
        <div className="admin-table-header-row">
          <div className="admin-search-filter-group">
            <div className="admin-search-box">
              <span className="search-icon"><SearchIcon size={15} /></span>
              <input
                type="text"
                placeholder="Search by tenant ID, business name, or owner email…"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="admin-search-input"
              />
              {searchQuery && (
                <button
                  type="button"
                  className="search-clear-btn"
                  onClick={() => setSearchQuery('')}
                >
                  ×
                </button>
              )}
            </div>

            {/* Filter by Status */}
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="admin-select-filter"
              aria-label="Filter by Status"
            >
              <option value="all">All Statuses ({metrics.total})</option>
              <option value="active">Active Only ({metrics.active})</option>
              <option value="suspended">Suspended Only ({metrics.suspended})</option>
            </select>

            {/* Filter by Package */}
            <select
              value={packageFilter}
              onChange={(e) => setPackageFilter(e.target.value)}
              className="admin-select-filter"
              aria-label="Filter by Package"
            >
              <option value="all">All Packages</option>
              <option value="both">Full Suite (Reviews + Card)</option>
              <option value="review">Review System Only</option>
              <option value="card">Digital Card Only</option>
            </select>
          </div>

          <div className="admin-top-actions">
            <button
              type="button"
              className={`vajra-btn ${showRemovedView ? 'vajra-btn-primary' : 'vajra-btn-secondary'}`}
              data-testid="toggle-removed-accounts-btn"
              onClick={() => setShowRemovedView((prev) => !prev)}
              title="View and restore removed tenant accounts"
            >
              <TrashIcon size={16} />
              <span>Removed Accounts ({removedTenants.length})</span>
            </button>
            <button
              type="button"
              className="vajra-btn vajra-btn-secondary"
              onClick={() => {
                fetchTenants();
                fetchRemovedTenants();
              }}
              disabled={isLoadingTenants || isLoadingRemoved}
              title="Refresh tenant list"
            >
              <RefreshIcon size={16} />
              <span>{isLoadingTenants || isLoadingRemoved ? 'Refreshing…' : 'Refresh'}</span>
            </button>
            <button
              type="button"
              className="vajra-btn vajra-btn-primary"
              onClick={() => {
                setShowOnboardModal(true);
                setOnboardError('');
                setOnboardSuccess(null);
              }}
            >
              <PlusIcon size={16} />
              <span>Onboard New Tenant</span>
            </button>
          </div>
        </div>

        {/* Tenants Table or Removed Accounts Table */}
        {tenantError && (
          <div className="admin-alert admin-alert-danger" role="alert">
            ⚠️ {tenantError}
          </div>
        )}

        {showRemovedView ? (
          <div className="admin-table-container" data-testid="removed-accounts-section">
            <div style={{ padding: '16px 20px', borderBottom: '1px solid var(--vajra-admin-border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
              <div>
                <h2 style={{ margin: 0, fontSize: '16px', fontWeight: 700, color: 'var(--vajra-admin-text)' }}>
                  Removed Tenant Accounts ({removedTenants.length})
                </h2>
                <p style={{ margin: '4px 0 0', fontSize: '12.5px', color: 'var(--vajra-admin-text-muted)' }}>
                  Soft-deleted accounts are blocked from logins and public access while preserving historical analytics, reviews, and audit logs. Restoring an account returns it in a suspended state.
                </p>
              </div>
              <button
                type="button"
                className="vajra-btn vajra-btn-sm vajra-btn-secondary"
                onClick={() => setShowRemovedView(false)}
              >
                Back to Tenant Directory
              </button>
            </div>
            <table className="admin-table">
              <thead>
                <tr>
                  <th>Tenant ID &amp; Name</th>
                  <th>Owner Account</th>
                  <th>Removal Date</th>
                  <th>Removed By</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {isLoadingRemoved && removedTenants.length === 0 ? (
                  <tr>
                    <td colSpan="5" className="table-empty-cell">Loading removed accounts…</td>
                  </tr>
                ) : removedTenants.length === 0 ? (
                  <tr>
                    <td colSpan="5" className="table-empty-cell">No removed tenant accounts.</td>
                  </tr>
                ) : (
                  removedTenants.map((rt) => {
                    const isRestoring = actionLoadingId === rt.id;
                    const removedDateStr = rt.deleted_at
                      ? new Date(rt.deleted_at * 1000).toLocaleString()
                      : (rt.updated_at ? new Date(rt.updated_at * 1000).toLocaleString() : '—');
                    return (
                      <tr key={rt.id} className="tenant-row-suspended" data-testid={`removed-row-${rt.id}`}>
                        <td className="tenant-identity-col" data-label="Tenant ID & Name">
                          <div className="tenant-name-line">
                            <strong>{rt.business_name}</strong>
                            <span className="status-pill status-suspended">Removed</span>
                          </div>
                          <div className="tenant-id-line">
                            <code>{rt.id}</code>
                          </div>
                        </td>
                        <td className="tenant-owner-col" data-label="Owner Account">
                          {rt.owner_email ? (
                            <div className="owner-info">
                              <span className="owner-email" title={rt.owner_email}>{rt.owner_email}</span>
                              {rt.owner_name && <small>{rt.owner_name}</small>}
                            </div>
                          ) : (
                            <span className="text-muted">—</span>
                          )}
                        </td>
                        <td data-label="Removal Date">
                          <span style={{ fontSize: '12.5px', color: 'var(--vajra-admin-text)' }}>{removedDateStr}</span>
                        </td>
                        <td data-label="Removed By">
                          <span style={{ fontSize: '12.5px', color: 'var(--vajra-admin-text-muted)' }}>{rt.deleted_by || '—'}</span>
                        </td>
                        <td data-label="Actions">
                          <button
                            type="button"
                            className="vajra-btn vajra-btn-sm vajra-btn-secondary"
                            data-testid={`restore-account-${rt.id}`}
                            disabled={isRestoring}
                            onClick={() => handleRestoreTenant(rt)}
                            title="Restore account into suspended state"
                          >
                            <RotateCcwIcon size={14} />
                            <span>{isRestoring ? 'Restoring…' : 'Restore Account'}</span>
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        ) : (

        <div className="admin-table-container">
          <table className="admin-table">
            <colgroup>
              <col style={{ width: '19%' }} />
              <col style={{ width: '14%' }} />
              <col style={{ width: '11%' }} />
              <col style={{ width: '13%' }} />
              <col style={{ width: '21%' }} />
              <col style={{ width: '22%' }} />
            </colgroup>
            <thead>
              <tr>
                <th>Tenant ID & Name</th>
                <th>Owner Account</th>
                <th>Status</th>
                <th>Assigned Package</th>
                <th>Package Actions</th>
                <th>Quick Links & Tools</th>
              </tr>
            </thead>
            <tbody>
              {isLoadingTenants && tenants.length === 0 ? (
                <tr>
                  <td colSpan="6" className="admin-table-empty">
                    <div className="admin-spinner" />
                    <span>Loading tenants…</span>
                  </td>
                </tr>
              ) : filteredTenants.length === 0 ? (
                <tr>
                  <td colSpan="6" className="admin-table-empty">
                    <span>No tenants match your current search and filter criteria.</span>
                  </td>
                </tr>
              ) : (
                filteredTenants.map((t) => {
                  const pkgKey = getPackageKey(t.entitlements);
                  const isSuspended = t.status === 'suspended';
                  const isActive = t.status === 'active';
                  const isActionLoading = actionLoadingId === t.id;

                  return (
                    <tr key={t.id} className={isSuspended ? 'tenant-row-suspended' : ''}>
                      {/* Tenant Identity */}
                      <td className="tenant-id-col" data-label="Tenant ID & Name">
                        <div className="tenant-name-row">
                          <strong className="tenant-business-name">{t.business_name}</strong>
                          {t.category && <span className="tenant-category-tag">{t.category}</span>}
                        </div>
                        <div className="tenant-id-sub">
                          <code>{t.id}</code>
                          {t.branch && <span className="tenant-branch"> • {t.branch}</span>}
                        </div>
                      </td>

                      {/* Owner Account */}
                      <td className="tenant-owner-col" data-label="Owner Account">
                        <div className="owner-email" title={t.owner_email || ''}>{t.owner_email || '—'}</div>
                        {t.owner_name && <div className="owner-name-sub" title={t.owner_name}>{t.owner_name}</div>}
                      </td>

                      {/* Status & Toggle */}
                      <td className="tenant-status-col" data-label="Status">
                        <div className="tenant-status-stack">
                          <div className="status-badge-row">
                            <span className={`status-pill status-${t.status}`}>
                              {t.status === 'active' ? <CheckCircleIcon size={14} /> : <PauseCircleIcon size={14} />}
                              <span>{t.status === 'active' ? 'Active' : 'Suspended'}</span>
                            </span>
                          </div>
                          <button
                            type="button"
                            className={`vajra-btn vajra-btn-sm ${isSuspended ? 'vajra-btn-secondary' : 'vajra-btn-danger'}`}
                            disabled={isActionLoading}
                            onClick={() => setConfirmStatusTenant(t)}
                            title={isSuspended ? 'Reactivate tenant' : 'Suspend tenant'}
                          >
                            {isActionLoading ? 'Updating…' : isSuspended ? 'Reactivate' : 'Suspend'}
                          </button>
                        </div>
                      </td>

                      {/* Assigned Package Badge */}
                      <td className="tenant-pkg-col" data-label="Assigned Package">
                        {pkgKey === 'both' && (
                          <span className="pkg-badge pkg-badge-both">
                            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}><LayersIcon size={14} /> Full Suite</span>
                            <small>Reviews + Card</small>
                          </span>
                        )}
                        {pkgKey === 'review' && (
                          <span className="pkg-badge pkg-badge-review">
                            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}><StarIcon size={14} /> Review System</span>
                            <small>Reviews Only</small>
                          </span>
                        )}
                        {pkgKey === 'card' && (
                          <span className="pkg-badge pkg-badge-card">
                            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}><CardIcon size={14} /> Digital Card</span>
                            <small>Card Only</small>
                          </span>
                        )}
                        {pkgKey === 'none' && (
                          <span className="pkg-badge pkg-badge-none">
                            <span>No Entitlements</span>
                          </span>
                        )}
                      </td>

                      {/* Package Actions / Switcher */}
                      <td className="tenant-pkg-actions-col" data-label="Package Actions">
                        <div className="pkg-quick-buttons">
                          <button
                            type="button"
                            className={`vajra-btn vajra-btn-sm ${pkgKey === 'both' ? 'vajra-btn-selected' : 'vajra-btn-secondary'}`}
                            disabled={isActionLoading || pkgKey === 'both'}
                            onClick={() => handleUpdateEntitlements(t, ['review_manager', 'digital_card'])}
                            title="Assign Full Suite (Reviews + Digital Card)"
                          >
                            <LayersIcon size={14} />
                            <span>Both</span>
                          </button>
                          <button
                            type="button"
                            className={`vajra-btn vajra-btn-sm ${pkgKey === 'review' ? 'vajra-btn-selected' : 'vajra-btn-secondary'}`}
                            disabled={isActionLoading || pkgKey === 'review'}
                            onClick={() => handleUpdateEntitlements(t, ['review_manager'])}
                            title="Assign Review System Only"
                          >
                            <StarIcon size={14} />
                            <span>Reviews</span>
                          </button>
                          <button
                            type="button"
                            className={`vajra-btn vajra-btn-sm ${pkgKey === 'card' ? 'vajra-btn-selected' : 'vajra-btn-secondary'}`}
                            disabled={isActionLoading || pkgKey === 'card'}
                            onClick={() => handleUpdateEntitlements(t, ['digital_card'])}
                            title="Assign Digital Card Only"
                          >
                            <CardIcon size={14} />
                            <span>Card</span>
                          </button>
                        </div>
                      </td>

                      {/* Quick Links & Details */}
                      <td className="tenant-tools-col" data-label="Quick Links & Tools">
                        <div className="tenant-tools-row">
                          <button
                            type="button"
                            className="vajra-btn vajra-btn-sm vajra-btn-secondary"
                            onClick={() => handleViewTenantDetails(t.id)}
                            title="Inspect details and profile configuration"
                          >
                            <SearchIcon size={14} />
                            <span>Details</span>
                          </button>
                          {t.entitlements?.includes('review_manager') && (
                            <button
                              type="button"
                              className="vajra-btn vajra-btn-sm vajra-btn-secondary"
                              data-testid={`open-studio-${t.id}`}
                              onClick={() => {
                                setStudioTenantId(t.id);
                                setAdminTab('studio');
                              }}
                              title="Open Internal Template Studio for this client"
                            >
                              <SparklesIcon size={14} />
                              <span>Studio</span>
                            </button>
                          )}
                          {t.entitlements?.includes('review_manager') && (
                            <button
                              type="button"
                              className="vajra-btn vajra-btn-sm vajra-btn-secondary"
                              onClick={() => onNavigateToReview && onNavigateToReview(t.id)}
                              title="Open public review page"
                            >
                              <StarIcon size={14} />
                              <span>Reviews</span>
                            </button>
                          )}
                          {t.entitlements?.includes('digital_card') && (
                            <button
                              type="button"
                              className="vajra-btn vajra-btn-sm vajra-btn-secondary"
                              onClick={() => onNavigateToCard && onNavigateToCard(t.id)}
                              title="Open public digital business card"
                            >
                              <CardIcon size={14} />
                              <span>Card</span>
                            </button>
                          )}
                          <button
                            type="button"
                            className="vajra-btn vajra-btn-sm vajra-btn-portal"
                            onClick={() => onNavigateToOwner && onNavigateToOwner(t.id)}
                            title="Open Business Owner Portal"
                          >
                            <BriefcaseIcon size={14} />
                            <span>Portal</span>
                          </button>
                          <button
                            type="button"
                            className="vajra-btn vajra-btn-sm vajra-btn-danger"
                            data-testid={`remove-account-${t.id}`}
                            aria-label={`Remove Account ${t.id}`}
                            disabled={isActionLoading || isActive}
                            title={isActive ? 'Suspend this account before removing it.' : 'Remove Account'}
                            onClick={() => {
                              setRemoveModalTenant(t);
                              setRemoveConfirmInput('');
                              setRemoveError('');
                            }}
                          >
                            <TrashIcon size={14} />
                            <span>Remove</span>
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
        )}
        </>
        )}
      </main>

      {/* ─── ONBOARDING MODAL ──────────────────────────────────────────────── */}
      {showOnboardModal && (
        <div className="admin-modal-backdrop" onClick={() => !isOnboarding && setShowOnboardModal(false)}>
          <div className="admin-modal" onClick={(e) => e.stopPropagation()}>
            <div className="admin-modal-header">
              <div>
                <h2>Onboard New Tenant</h2>
                <p className="admin-modal-sub">Create a new customer tenant and assign their product package</p>
              </div>
              <button
                type="button"
                className="admin-modal-close"
                onClick={() => setShowOnboardModal(false)}
                disabled={isOnboarding}
              >
                ×
              </button>
            </div>

            {onboardSuccess ? (
              <div className="onboard-success-box">
                <div className="success-icon">🎉</div>
                <h3>Tenant Created Successfully!</h3>
                <p>
                  Tenant <code>{onboardSuccess.tenant_id}</code> (
                  <strong>{onboardSuccess.business_name}</strong>) has been provisioned.
                </p>
                <div className="onboard-details-summary">
                  <div><strong>Owner Email:</strong> {onboardSuccess.owner_email}</div>
                  <div><strong>Status:</strong> {onboardSuccess.status}</div>
                  <div><strong>Entitlements:</strong> {onboardSuccess.entitlements?.join(', ')}</div>
                </div>
                <div className="admin-btn-row">
                  <button
                    type="button"
                    className="admin-btn admin-btn-primary"
                    onClick={() => {
                      setShowOnboardModal(false);
                      if (onNavigateToOwner) onNavigateToOwner(onboardSuccess.tenant_id);
                    }}
                  >
                    Open Owner Portal
                  </button>
                  <button
                    type="button"
                    className="admin-btn admin-btn-secondary"
                    onClick={() => {
                      setOnboardSuccess(null);
                    }}
                  >
                    Onboard Another Tenant
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleOnboardSubmit} className="onboard-form">
                {onboardError && (
                  <div className="admin-alert admin-alert-danger" role="alert">
                    ⚠️ {onboardError}
                  </div>
                )}

                <div className="form-grid-2">
                  <label className="admin-form-group">
                    <span className="admin-label-text">Tenant Identifier (Slug) *</span>
                    <input
                      type="text"
                      required
                      pattern="^[a-zA-Z0-9_\-]+$"
                      title="Letters, numbers, underscores, and hyphens only"
                      placeholder="e.g. cafe-de-paris"
                      value={onboardForm.tenant_id}
                      onChange={(e) =>
                        setOnboardForm({ ...onboardForm, tenant_id: e.target.value.toLowerCase().replace(/[^a-z0-9_-]/g, '') })
                      }
                      className="admin-input"
                    />
                    <small className="admin-hint">Unique identifier used in URLs (/b/slug/card)</small>
                  </label>

                  <label className="admin-form-group">
                    <span className="admin-label-text">Business Name *</span>
                    <input
                      type="text"
                      required
                      placeholder="e.g. Cafe De Paris"
                      value={onboardForm.business_name}
                      onChange={(e) => setOnboardForm({ ...onboardForm, business_name: e.target.value })}
                      className="admin-input"
                    />
                  </label>
                </div>

                <div className="form-grid-2">
                  <label className="admin-form-group">
                    <span className="admin-label-text">Owner Email *</span>
                    <input
                      type="email"
                      required
                      placeholder="owner@cafedeparis.com"
                      value={onboardForm.owner_email}
                      onChange={(e) => setOnboardForm({ ...onboardForm, owner_email: e.target.value })}
                      className="admin-input"
                    />
                  </label>

                  <label className="admin-form-group">
                    <span className="admin-label-text">Owner Password * (min 10 chars)</span>
                    <input
                      type="password"
                      required
                      minLength={10}
                      placeholder="Minimum 10 characters"
                      value={onboardForm.owner_password}
                      onChange={(e) => setOnboardForm({ ...onboardForm, owner_password: e.target.value })}
                      className="admin-input"
                    />
                  </label>
                </div>

                {/* Product Packaging Selector */}
                <div className="admin-form-group">
                  <span className="admin-label-text">Assigned Product Package *</span>
                  <div className="package-selector-grid">
                    {PACKAGE_OPTIONS.map((pkg) => (
                      <label
                        key={pkg.id}
                        className={`pkg-select-option ${onboardForm.package_type === pkg.id ? 'pkg-select-active' : ''}`}
                      >
                        <input
                          type="radio"
                          name="package_type"
                          value={pkg.id}
                          checked={onboardForm.package_type === pkg.id}
                          onChange={(e) => setOnboardForm({ ...onboardForm, package_type: e.target.value })}
                          className="pkg-radio"
                        />
                        <div className="pkg-option-content">
                          <span className="pkg-opt-icon">{pkg.icon}</span>
                          <strong>{pkg.label}</strong>
                          <span className="pkg-opt-desc">
                            Modules: {pkg.entitlements.join(', ')}
                          </span>
                        </div>
                      </label>
                    ))}
                  </div>
                </div>

                <div className="form-grid-2">
                  <label className="admin-form-group">
                    <span className="admin-label-text">Category</span>
                    <input
                      type="text"
                      placeholder="Cafe, Restaurant, Salon, etc."
                      value={onboardForm.category}
                      onChange={(e) => setOnboardForm({ ...onboardForm, category: e.target.value })}
                      className="admin-input"
                    />
                  </label>

                  <label className="admin-form-group">
                    <span className="admin-label-text">Branch / Location (optional)</span>
                    <input
                      type="text"
                      placeholder="Downtown, Westside, etc."
                      value={onboardForm.branch}
                      onChange={(e) => setOnboardForm({ ...onboardForm, branch: e.target.value })}
                      className="admin-input"
                    />
                  </label>
                </div>

                {/* Review Destination URL (Optional if reviews enabled) */}
                {onboardForm.package_type !== 'card' && (
                  <label className="admin-form-group">
                    <span className="admin-label-text">Google Review Destination URL (optional)</span>
                    <input
                      type="url"
                      placeholder="https://g.page/r/..."
                      value={onboardForm.review_url}
                      onChange={(e) => setOnboardForm({ ...onboardForm, review_url: e.target.value })}
                      className="admin-input"
                    />
                    <small className="admin-hint">Where 4-5 star positive diners will be directed</small>
                  </label>
                )}

                <div className="admin-modal-footer">
                  <button
                    type="button"
                    className="admin-btn admin-btn-secondary"
                    onClick={() => setShowOnboardModal(false)}
                    disabled={isOnboarding}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="admin-btn admin-btn-primary"
                    disabled={isOnboarding}
                  >
                    {isOnboarding ? 'Provisioning Tenant…' : 'Provision Customer Tenant'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

      {/* ─── TENANT DETAILS DRAWER / MODAL ─────────────────────────────────── */}
      {selectedTenant && (
        <div className="admin-modal-backdrop" onClick={() => setSelectedTenant(null)}>
          <div className="admin-modal admin-detail-modal" onClick={(e) => e.stopPropagation()}>
            <div className="admin-modal-header">
              <div>
                <h2>{selectedTenant.business_name}</h2>
                <p className="admin-modal-sub">Tenant Identity: <code>{selectedTenant.id}</code></p>
              </div>
              <button
                type="button"
                className="admin-modal-close"
                onClick={() => setSelectedTenant(null)}
              >
                ×
              </button>
            </div>

            <div className="detail-modal-body">
              <div className="detail-section">
                <h3>Tenant Status & Entitlements</h3>
                <div className="detail-grid">
                  <div><strong>Status:</strong> <span className={`status-pill status-${selectedTenant.status}`}>{selectedTenant.status}</span></div>
                  <div><strong>Package:</strong> {selectedTenant.entitlements?.join(', ')}</div>
                  <div><strong>Category:</strong> {selectedTenant.category || 'None'}</div>
                  <div><strong>Branch:</strong> {selectedTenant.branch || 'None'}</div>
                  <div><strong>Custom Domain:</strong> {selectedTenant.domain || 'None configured'}</div>
                  <div><strong>Uploaded Documents:</strong> {selectedTenant.document_count || 0} PDF(s)</div>
                </div>
              </div>

              <div className="detail-section">
                <h3>Primary Owner</h3>
                <div className="detail-grid">
                  <div><strong>Email:</strong> {selectedTenant.owner_email || 'No owner assigned'}</div>
                  <div><strong>Name:</strong> {selectedTenant.owner_name || '—'}</div>
                  <div><strong>User ID:</strong> <code>{selectedTenant.owner_user_id || '—'}</code></div>
                </div>
              </div>

              {selectedTenant.profile && (
                <div className="detail-section">
                  <h3>Published Profile Card Info</h3>
                  <div className="detail-grid">
                    <div><strong>Tagline:</strong> {selectedTenant.profile.tagline || '—'}</div>
                    <div><strong>Phone:</strong> {selectedTenant.profile.phone || '—'}</div>
                    <div><strong>WhatsApp:</strong> {selectedTenant.profile.whatsapp || '—'}</div>
                    <div><strong>Website:</strong> {selectedTenant.profile.website || '—'}</div>
                    <div><strong>Address:</strong> {selectedTenant.profile.address || '—'}</div>
                    <div><strong>Card Review CTA:</strong> {selectedTenant.profile.enable_review_cta ? 'Enabled' : 'Disabled'}</div>
                  </div>
                </div>
              )}

              <div className="detail-modal-actions">
                <button
                  type="button"
                  className="admin-btn admin-btn-secondary"
                  onClick={() => setSelectedTenant(null)}
                >
                  Close
                </button>
                {selectedTenant.entitlements?.includes('review_manager') && (
                  <button
                    type="button"
                    className="admin-btn admin-btn-secondary"
                    data-testid="detail-modal-open-studio-btn"
                    onClick={() => {
                      setStudioTenantId(selectedTenant.id);
                      setSelectedTenant(null);
                      setAdminTab('studio');
                    }}
                  >
                    ✨ Template Studio
                  </button>
                )}
                <button
                  type="button"
                  className="admin-btn admin-btn-secondary"
                  data-testid="detail-modal-open-appearance-btn"
                  onClick={() => {
                    setStudioTenantId(selectedTenant.id);
                    setSelectedTenant(null);
                    setAdminTab('appearance');
                  }}
                >
                  🎨 Appearance Studio
                </button>
                {selectedTenant.entitlements?.includes('review_manager') && (
                  <button
                    type="button"
                    className="admin-btn admin-btn-outline"
                    onClick={() => {
                      if (onNavigateToReview) onNavigateToReview(selectedTenant.id);
                    }}
                  >
                    ⭐ Review Page
                  </button>
                )}
                {selectedTenant.entitlements?.includes('digital_card') && (
                  <button
                    type="button"
                    className="admin-btn admin-btn-outline"
                    onClick={() => {
                      if (onNavigateToCard) onNavigateToCard(selectedTenant.id);
                    }}
                  >
                    🪪 Digital Card
                  </button>
                )}
                <button
                  type="button"
                  className="admin-btn admin-btn-primary"
                  onClick={() => {
                    if (onNavigateToOwner) onNavigateToOwner(selectedTenant.id);
                  }}
                >
                  💼 Owner Portal
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
      {/* ─── SUSPEND / REACTIVATE CONFIRMATION MODAL ──────────────────────── */}
      {confirmStatusTenant && (
        <div className="admin-modal-backdrop" onClick={() => setConfirmStatusTenant(null)}>
          <div className="admin-modal admin-modal-confirm" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className="admin-modal-header">
              <div>
                <h2>{confirmStatusTenant.status === 'active' ? 'Suspend Tenant' : 'Reactivate Tenant'}</h2>
                <p className="admin-modal-sub">
                  {confirmStatusTenant.business_name} (<code>{confirmStatusTenant.id}</code>)
                </p>
              </div>
              <button
                type="button"
                className="admin-modal-close"
                onClick={() => setConfirmStatusTenant(null)}
                aria-label="Close confirmation dialog"
              >
                ×
              </button>
            </div>
            <p style={{ fontSize: '13.5px', lineHeight: 1.6, margin: 0 }}>
              {confirmStatusTenant.status === 'active'
                ? 'Suspending this tenant will immediately block access to its Owner Portal, public Review page, and Digital Business Card until reactivated.'
                : 'Reactivating this tenant will restore immediate access to its Owner Portal and enabled public endpoints.'}
            </p>
            <div className="admin-modal-footer">
              <button
                type="button"
                className="vajra-btn vajra-btn-secondary"
                onClick={() => setConfirmStatusTenant(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                className={`vajra-btn ${confirmStatusTenant.status === 'active' ? 'vajra-btn-danger' : 'vajra-btn-primary'}`}
                onClick={() => {
                  const target = confirmStatusTenant;
                  setConfirmStatusTenant(null);
                  handleToggleStatus(target);
                }}
              >
                {confirmStatusTenant.status === 'active' ? 'Confirm Suspend' : 'Confirm Reactivate'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ─── REMOVE ACCOUNT CONFIRMATION MODAL ────────────────────────────── */}
      {removeModalTenant && (
        <div className="admin-modal-backdrop" onClick={() => !isRemoving && setRemoveModalTenant(null)}>
          <div className="admin-modal admin-modal-confirm" role="dialog" aria-modal="true" data-testid="remove-account-modal" onClick={(e) => e.stopPropagation()}>
            <div className="admin-modal-header">
              <div>
                <h2>Remove Tenant Account</h2>
                <p className="admin-modal-sub">
                  Soft-delete suspended account from active operations
                </p>
              </div>
              <button
                type="button"
                className="admin-modal-close"
                onClick={() => !isRemoving && setRemoveModalTenant(null)}
                aria-label="Close removal dialog"
              >
                ×
              </button>
            </div>

            <div className="detail-section" style={{ marginBottom: '14px' }}>
              <div className="detail-grid">
                <div><strong>Business Name:</strong> {removeModalTenant.business_name}</div>
                <div><strong>Tenant ID:</strong> <code>{removeModalTenant.id}</code></div>
                <div><strong>Owner Email:</strong> {removeModalTenant.owner_email || 'No owner assigned'}</div>
                <div>
                  <strong>Current Status:</strong>{' '}
                  <span className="status-pill status-suspended">{removeModalTenant.status}</span>
                </div>
              </div>
            </div>

            <div className="admin-alert admin-alert-danger" role="alert" style={{ marginBottom: '14px' }}>
              This account is currently suspended and will be removed from normal operation. Owner logins and public access will remain blocked, while historical analytics, reviews, audit logs, and documents are preserved for audit and recovery.
            </div>

            <form onSubmit={handleConfirmRemoveTenant}>
              <label className="admin-form-group" style={{ marginBottom: '12px' }}>
                <span className="admin-label-text">
                  Type <code>{removeModalTenant.id}</code> to confirm account removal
                </span>
                <input
                  type="text"
                  className="admin-input"
                  data-testid="remove-confirm-input"
                  value={removeConfirmInput}
                  onChange={(e) => {
                    setRemoveConfirmInput(e.target.value);
                    if (removeError) setRemoveError('');
                  }}
                  placeholder={removeModalTenant.id}
                  autoFocus
                />
              </label>

              {removeError && (
                <div className="admin-alert admin-alert-danger" role="alert" style={{ marginBottom: '12px' }}>
                  {removeError}
                </div>
              )}

              <div className="admin-modal-footer">
                <button
                  type="button"
                  className="vajra-btn vajra-btn-secondary"
                  onClick={() => setRemoveModalTenant(null)}
                  disabled={isRemoving}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="vajra-btn vajra-btn-danger"
                  data-testid="confirm-account-removal-btn"
                  disabled={
                    isRemoving ||
                    removeConfirmInput.trim().toLowerCase() !== removeModalTenant.id.toLowerCase()
                  }
                >
                  <TrashIcon size={15} />
                  <span>{isRemoving ? 'Removing…' : 'Confirm Account Removal'}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
