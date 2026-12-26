import { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { apiFetch } from '../lib/api';
import { formatAuthErrorResponse, parseChallengeResponse } from '../lib/turnstileChallenge';
import { useSessionGuard } from '../lib/useSessionGuard';
import { SessionExpirationModal } from './common/SessionExpirationModal';
import { TurnstileChallenge } from './common/TurnstileChallenge';
import { applyPlatformAdminBranding, PLATFORM_FAVICON_URL } from '../lib/browserBranding';
import AdminRecovery from './admin/AdminRecovery';
import AdminTemplateStudio from './admin/AdminTemplateStudio';
import AdminDigitalCardStudio from './admin/AdminDigitalCardStudio';
import SecurityShieldDashboard from './admin/SecurityShieldDashboard';
import BusinessLogoUploader from './admin/BusinessLogoUploader';
import EditTenantDrawer from './admin/EditTenantDrawer';
import {
  BuildingIcon,
  SparklesIcon,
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
  EyeIcon,
  EyeOffIcon,
} from './admin/AdminIcons';
import './admin/VajraAdmin.css';

const PACKAGE_OPTIONS = [
  { id: 'both', name: 'Full Suite', label: 'Full Suite (Reviews + Digital Card)', desc: 'Reviews + Digital Card', entitlements: ['review_manager', 'digital_card'], moduleText: 'Modules: review_manager, digital_card' },
  { id: 'review', name: 'Review System Only', label: 'Review System Only', desc: 'Review management', entitlements: ['review_manager'], moduleText: 'Module: review_manager' },
  { id: 'card', name: 'Digital Business Card Only', label: 'Digital Business Card Only', desc: 'Digital business card', entitlements: ['digital_card'], moduleText: 'Module: digital_card' },
];

const PLAN_PRICES_INR = {
  starter: 999,
  growth: 1699,
  'business-pro': 2199,
};

function computePreviewExpiry(startDateStr, billingCycle, durationDays) {
  if (!startDateStr) return '';
  const dt = new Date(`${startDateStr}T00:00:00+05:30`);
  if (Number.isNaN(dt.getTime())) return '';
  if (billingCycle === '6_months') {
    dt.setMonth(dt.getMonth() + 6);
  } else if (billingCycle === '12_months') {
    dt.setFullYear(dt.getFullYear() + 1);
  } else if (billingCycle === 'custom') {
    const days = Number(durationDays || 0);
    if (days < 1 || days > 3650) return 'Enter 1–3650 days';
    dt.setDate(dt.getDate() + days);
  } else {
    return '';
  }
  return dt.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'Asia/Kolkata' }) + ' (IST)';
}

const DEFAULT_ONBOARD_FORM = {
  tenant_id: '',
  business_name: '',
  owner_email: '',
  owner_password: '',
  owner_name: '',
  contact_phone: '',
  contact_email: '',
  package_type: 'both',
  plan_code: 'starter',
  billing_cycle: '12_months',
  start_date: '',
  duration_days: '',
  discount_amount: '0',
  payment_status: 'paid',
  payment_reference: '',
  send_welcome_email: true,
  category: 'Cafe',
  review_url: '',
  branch: '',
};

function formatOnboardingError(status, data) {
  if (status === 401) {
    return {
      message: 'Your session has expired. Please sign in again.',
      restorable: false,
      field: null,
    };
  }
  const code = data?.error_code || '';
  const field = data?.field || null;
  const restorable = Boolean(data?.restorable);
  const existingTenantId = data?.existing_tenant_id || '';
  switch (code) {
    case 'TENANT_ALREADY_EXISTS':
      return {
        message: 'A tenant with this identifier already exists.',
        suggestion: data?.suggested_action || (existingTenantId ? `Manage '${existingTenantId}' in the Tenant Directory or choose a different identifier.` : 'Choose a different tenant identifier.'),
        restorable: false,
        field: field || 'tenant_id',
      };
    case 'TENANT_REMOVED':
      return {
        message: 'This tenant was previously removed. Review the restoration options.',
        suggestion: data?.suggested_action || 'Open Removed Accounts to restore this tenant instead of creating a duplicate.',
        restorable: true,
        field: field || 'tenant_id',
      };
    case 'TENANT_SLUG_EXISTS':
      return {
        message: 'This public URL slug is already registered to another tenant.',
        suggestion: data?.suggested_action || 'Choose a different slug or tenant identifier.',
        restorable: false,
        field: field || 'slug',
      };
    case 'OWNER_EMAIL_EXISTS':
      return {
        message: 'This email address is already associated with an account.',
        suggestion: data?.suggested_action || 'Use a unique owner email address for this tenant.',
        restorable: false,
        field: field || 'owner_email',
      };
    case 'OWNER_ACCOUNT_ORPHANED':
      return {
        message: 'This email address is already associated with an unassigned account.',
        suggestion: data?.suggested_action || 'Use a different owner email address or resolve the existing account conflict.',
        restorable: false,
        field: field || 'owner_email',
      };
    case 'OWNER_ACCOUNT_REMOVED_TENANT':
      return {
        message: 'This email address belongs to a previously removed tenant. Review the restoration options.',
        suggestion: data?.suggested_action || 'Open Removed Accounts to restore the previous tenant or use a different email address.',
        restorable: true,
        field: field || 'owner_email',
      };
    case 'RESERVED_TENANT_SLUG':
    case 'INVALID_TENANT_SLUG':
    case 'INVALID_OWNER_EMAIL':
    case 'INVALID_SUBSCRIPTION_CONFIG':
    case 'INVALID_ENTITLEMENTS':
    case 'INVALID_BUSINESS_NAME':
    case 'INVALID_PROVISIONING_DATA':
      return {
        message: typeof data?.detail === 'string' ? data.detail : 'Please check the entered tenant details and try again.',
        suggestion: data?.suggested_action || '',
        restorable: false,
        field,
      };
    case 'PROVISIONING_CONFLICT':
      return {
        message: 'A tenant identifier, slug, or owner email conflict prevented provisioning.',
        suggestion: data?.suggested_action || 'Verify the tenant identifier and owner email are unique before retrying.',
        restorable: false,
        field,
      };
    default:
      if (status === 409) {
        return {
          message: typeof data?.detail === 'string' ? data.detail : 'A conflict prevented provisioning this tenant.',
          suggestion: '',
          restorable,
          field,
        };
      }
      if (status === 403) {
        return {
          message: 'You are not authorized to provision tenants. Please verify your Super Admin permissions.',
          suggestion: '',
          restorable: false,
          field: null,
        };
      }
      return {
        message: typeof data?.detail === 'string' ? data.detail : 'Tenant onboarding failed. Please try again.',
        suggestion: '',
        restorable: false,
        field,
      };
  }
}

export default function VajraAdmin({ onNavigateToOwner, onNavigateToCard, onNavigateToReview }) {
  // Session & Auth state
  const [authSession, setAuthSession] = useState(null);
  const [isCheckingSession, setIsCheckingSession] = useState(true);
  const [recovering, setRecovering] = useState(false);
  const [loginEmail, setLoginEmail] = useState('');
  const [loginPassword, setLoginPassword] = useState('');
  const [loginError, setLoginError] = useState('');
  const [isLoggingIn, setIsLoggingIn] = useState(false);
  const [challengeState, setChallengeState] = useState({ required: false, siteKey: '', resetNonce: 0 });
  const [turnstileToken, setTurnstileToken] = useState('');
  const adminLoginInFlightRef = useRef(false);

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
  const [editTenantId, setEditTenantId] = useState(null);
  const [confirmStatusTenant, setConfirmStatusTenant] = useState(null);
  const [removeModalTenant, setRemoveModalTenant] = useState(null);
  const [removeConfirmInput, setRemoveConfirmInput] = useState('');
  const [removeError, setRemoveError] = useState('');
  const [isRemoving, setIsRemoving] = useState(false);
  const [adminTab, setAdminTab] = useState('tenants'); // 'tenants' | 'studio' | 'card_studio' | 'security'
  const [studioTenantId, setStudioTenantId] = useState('');

  // Onboarding Modal state
  const [showOnboardModal, setShowOnboardModal] = useState(false);
  const [onboardForm, setOnboardForm] = useState({ ...DEFAULT_ONBOARD_FORM });
  const [lifecycleData, setLifecycleData] = useState(null);
  const [lifecycleMsg, setLifecycleMsg] = useState('');
  const [supRecForm, setSupRecForm] = useState({ admin_password: '', reason: '', replacement_email: '' });
  const [isOnboarding, setIsOnboarding] = useState(false);
  const onboardSubmitLockRef = useRef(false);
  const [onboardError, setOnboardError] = useState('');
  const [onboardErrorMeta, setOnboardErrorMeta] = useState(null);
  const [onboardFieldErrors, setOnboardFieldErrors] = useState({});
  const [onboardSuccess, setOnboardSuccess] = useState(null);
  const [showOnboardPassword, setShowOnboardPassword] = useState(false);
  const [onboardSlugTouched, setOnboardSlugTouched] = useState(false);
  const [stagedLogoFile, setStagedLogoFile] = useState(null);

  // Check auth session without triggering browser 401 console errors on signed-out load
  const verifySession = useCallback(async ({ silent = false } = {}) => {
    if (!silent) {
      setIsCheckingSession(true);
    }
    try {
      const res = await apiFetch('/api/auth/session-status?scope=admin');
      if (res.ok) {
        const data = await res.json();
        const isOk = Boolean(data?.authenticated);
        setAuthSession(isOk ? data : null);
        return isOk;
      } else {
        setAuthSession(null);
        return false;
      }
    } catch {
      if (!silent) {
        setAuthSession(null);
      }
      return false;
    } finally {
      if (!silent) {
        setIsCheckingSession(false);
      }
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
      } else if (res.status === 401) {
        setAuthSession(null);
        setTenants([]);
        setRemovedTenants([]);
        setLoginError('Your session has expired. Please sign in again.');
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
      } else if (res.status === 401) {
        setAuthSession(null);
        setTenants([]);
        setRemovedTenants([]);
        setLoginError('Your session has expired. Please sign in again.');
      }
    } catch {
      // ignore secondary network errors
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
    if (adminLoginInFlightRef.current) return;
    const trimmedToken = typeof turnstileToken === 'string' ? turnstileToken.trim() : '';
    if (challengeState.required && !trimmedToken) {
      setLoginError('Please complete the security verification check before signing in.');
      return;
    }

    adminLoginInFlightRef.current = true;
    setLoginError('');
    setIsLoggingIn(true);
    try {
      const payload = { email: loginEmail, password: loginPassword, session_scope: 'admin' };
      if (trimmedToken) {
        payload.turnstile_token = trimmedToken;
      }
      const res = await apiFetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setAuthSession(data);
        setLoginEmail('');
        setLoginPassword('');
        setTurnstileToken('');
        setChallengeState({ required: false, siteKey: '', resetNonce: 0 });
      } else {
        setTurnstileToken('');
        const challenge = parseChallengeResponse(res, data, import.meta.env?.VITE_TURNSTILE_SITE_KEY);
        if (challenge.isChallenge) {
          if (!challenge.siteKey) {
            setChallengeState({ required: false, siteKey: '', resetNonce: 0 });
          } else {
            setChallengeState((prev) => ({
              required: true,
              siteKey: challenge.siteKey,
              resetNonce: prev.resetNonce + 1,
            }));
          }
          setLoginError(challenge.message);
        } else {
          if (challengeState.required) {
            setChallengeState((prev) => ({ ...prev, resetNonce: prev.resetNonce + 1 }));
          }
          setLoginError(formatAuthErrorResponse(res, data, 'Login failed. Please check your credentials.'));
        }
      }
    } catch {
      setTurnstileToken('');
      if (challengeState.required) {
        setChallengeState((prev) => ({ ...prev, resetNonce: prev.resetNonce + 1 }));
      }
      setLoginError('Unable to connect to authentication service.');
    } finally {
      adminLoginInFlightRef.current = false;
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
    setTurnstileToken('');
    setChallengeState({ required: false, siteKey: '', resetNonce: 0 });
    adminNotifyLogout();
  };

  const handleAdminSessionExpired = useCallback((msg) => {
    setAuthSession(null);
    setTenants([]);
    setRemovedTenants([]);
    setTurnstileToken('');
    setChallengeState({ required: false, siteKey: '', resetNonce: 0 });
    setLoginError(msg || 'Your session has expired. Please sign in again.');
  }, []);

  const {
    showWarning: showAdminWarning,
    remainingSeconds: adminRemainingSeconds,
    isExtending: isAdminExtending,
    warningError: adminWarningError,
    staySignedIn: adminStaySignedIn,
    notifyLogout: adminNotifyLogout,
  } = useSessionGuard({
    scope: 'admin',
    isAuthenticated: Boolean(authSession?.user?.is_platform_admin),
    sessionPolicy: authSession?.session || null,
    onValidateServerSession: verifySession,
    onSessionExpired: handleAdminSessionExpired,
  });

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
    if (isOnboarding || onboardSubmitLockRef.current) return;
    setOnboardError('');
    setOnboardErrorMeta(null);
    setOnboardSuccess(null);

    const fieldErrors = {};
    const cleanName = onboardForm.business_name.trim();
    const cleanId = onboardForm.tenant_id.trim().toLowerCase();
    const cleanEmail = onboardForm.owner_email.trim().toLowerCase();
    const rawPass = onboardForm.owner_password || '';
    const cleanReviewUrl = onboardForm.review_url.trim();

    if (!cleanName) fieldErrors.business_name = 'Business name is required.';
    if (!cleanId || !/^[a-z0-9_-]+$/.test(cleanId)) {
      fieldErrors.tenant_id = 'Use lowercase letters, numbers, hyphens, or underscores only.';
    }
    if (!cleanEmail || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail)) {
      fieldErrors.owner_email = 'Enter a valid owner email address.';
    }
    if (rawPass && rawPass.length < 10) {
      fieldErrors.owner_password = 'Password must be at least 10 characters when provided (or leave blank to send an activation link).';
    }
    if (onboardForm.package_type !== 'card' && cleanReviewUrl) {
      try {
        const parsed = new URL(cleanReviewUrl);
        if (parsed.protocol !== 'https:') {
          fieldErrors.review_url = 'Google Review URL must start with https://.';
        }
      } catch {
        fieldErrors.review_url = 'Enter a valid Google Review URL (e.g. https://g.page/r/...).';
      }
    }

    if (Object.keys(fieldErrors).length > 0) {
      setOnboardFieldErrors(fieldErrors);
      return;
    }

    setOnboardFieldErrors({});
    onboardSubmitLockRef.current = true;
    setIsOnboarding(true);

    const chosenPkg = PACKAGE_OPTIONS.find((p) => p.id === onboardForm.package_type);
    const entitlements = chosenPkg ? chosenPkg.entitlements : ['review_manager', 'digital_card'];

    const payload = {
      tenant_id: cleanId,
      business_name: cleanName,
      owner_email: cleanEmail,
      owner_password: rawPass || undefined,
      owner_name: onboardForm.owner_name.trim() || undefined,
      contact_phone: onboardForm.contact_phone.trim() || undefined,
      contact_email: onboardForm.contact_email.trim() || undefined,
      plan_code: onboardForm.plan_code || 'starter',
      billing_cycle: onboardForm.billing_cycle || '12_months',
      duration_days: onboardForm.billing_cycle === 'custom' && onboardForm.duration_days ? Number(onboardForm.duration_days) : undefined,
      activated_at: onboardForm.start_date ? Math.floor(new Date(`${onboardForm.start_date}T00:00:00+05:30`).getTime() / 1000) : undefined,
      currency: 'INR',
      discount_amount: Number(onboardForm.discount_amount || 0) || 0,
      payment_reference: onboardForm.payment_reference?.trim() || '',
      payment_status: onboardForm.payment_status || 'paid',
      send_welcome_email: Boolean(onboardForm.send_welcome_email),
      category: onboardForm.category.trim() || 'Cafe',
      review_url: cleanReviewUrl || undefined,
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
        let logoWarning = '';
        if (stagedLogoFile) {
          try {
            const fd = new FormData();
            fd.append('file', stagedLogoFile);
            const logoRes = await apiFetch(
              `/api/platform/businesses/${encodeURIComponent(cleanId)}/shared-profile/logo`,
              { method: 'POST', body: fd }
            );
            if (!logoRes.ok) {
              logoWarning = ' Initial logo upload failed; you can upload it from Card Studio.';
            }
          } catch {
            logoWarning = ' Initial logo upload failed; you can upload it from Card Studio.';
          }
        }
        await Promise.all([fetchTenants(), fetchRemovedTenants()]);
        setOnboardForm({ ...DEFAULT_ONBOARD_FORM });
        setShowOnboardPassword(false);
        setOnboardSlugTouched(false);
        setStagedLogoFile(null);
        setOnboardError('');
        setOnboardErrorMeta(null);
        setOnboardSuccess(null);
        setShowOnboardModal(false);
        setActionMessage({
          type: 'success',
          text: `Tenant '${data.business_name || cleanName}' (${data.tenant_id || cleanId}) provisioned successfully.${logoWarning}`,
        });
      } else {
        const formatted = formatOnboardingError(res.status, data);
        setOnboardError(formatted.message);
        setOnboardErrorMeta(formatted);
        if (formatted.field && (formatted.field === 'tenant_id' || formatted.field === 'owner_email' || formatted.field === 'review_url' || formatted.field === 'business_name')) {
          setOnboardFieldErrors((prev) => ({ ...prev, [formatted.field]: formatted.message }));
        }
        if (res.status === 401) {
          setShowOnboardModal(false);
          setAuthSession(null);
          setTenants([]);
          setRemovedTenants([]);
          setLoginError('Your session has expired. Please sign in again.');
        }
      }
    } catch {
      setOnboardError('Network error during tenant onboarding. Your entries have been preserved.');
      setOnboardErrorMeta(null);
    } finally {
      onboardSubmitLockRef.current = false;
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
  useEffect(() => {
    applyPlatformAdminBranding();
  }, []);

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
            <img
              src="/vajra-icon.png?v=2"
              alt="VAJRA AI"
              className="admin-login-logo"
            />
            <h1>VAJRA Admin Panel</h1>
            <p className="admin-login-subtitle">VAJRA Administration • Internal tenant provisioning &amp; governance</p>
          </div>

          {recovering ? (
            <AdminRecovery onClose={() => setRecovering(false)} />
          ) : (
            <>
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
                    placeholder="Admin email"
                    className="admin-input"
                    autoComplete="email"
                    disabled={isLoggingIn}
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
                    disabled={isLoggingIn}
                  />
                </label>

                <TurnstileChallenge
                  required={challengeState.required}
                  siteKey={challengeState.siteKey}
                  action="owner_login"
                  resetNonce={challengeState.resetNonce}
                  disabled={isLoggingIn}
                  onTokenChange={(token) => {
                    setTurnstileToken(token);
                    if (token) setLoginError('');
                  }}
                  onError={(msg) => setLoginError(msg)}
                  id="admin-turnstile-widget"
                />

                <button
                  type="submit"
                  disabled={isLoggingIn}
                  className="vajra-btn vajra-btn-primary"
                >
                  {isLoggingIn ? 'Authenticating…' : 'Sign In to VAJRA Admin Panel'}
                </button>
                <button type="button" className="vajra-btn vajra-btn-secondary" disabled={isLoggingIn}
                  onClick={() => { setLoginPassword(''); setLoginError(''); setTurnstileToken(''); setChallengeState({ required: false, siteKey: '', resetNonce: 0 }); setRecovering(true); }}>
                  Forgot password?
                </button>
              </form>
            </>
          )}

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
          <div className="admin-brand-emblem" aria-hidden="true">
            <img src={PLATFORM_FAVICON_URL} alt="" width={22} height={22} style={{ display: 'block' }} />
          </div>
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
                setOnboardErrorMeta(null);
                setOnboardFieldErrors({});
                setOnboardSuccess(null);
                setShowOnboardPassword(false);
                setOnboardSlugTouched(false);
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
                <h2 style={{ margin: 0, fontSize: '18px', fontWeight: 700, color: 'var(--vajra-admin-text)' }}>
                  Removed Tenant Accounts ({removedTenants.length})
                </h2>
                <p style={{ margin: '4px 0 0', fontSize: '14px', color: 'var(--vajra-admin-text-muted)' }}>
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
                          <span style={{ fontSize: '13.5px', color: 'var(--vajra-admin-text)' }}>{removedDateStr}</span>
                        </td>
                        <td data-label="Removed By">
                          <span style={{ fontSize: '13.5px', color: 'var(--vajra-admin-text-muted)' }}>{rt.deleted_by || '—'}</span>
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
                            data-testid={`edit-tenant-${t.id}`}
                            onClick={() => setEditTenantId(t.id)}
                            title="Edit tenant business info, owner, plan, billing & security"
                          >
                            <span>Edit Tenant</span>
                          </button>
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
          <div className="admin-modal onboard-modal" role="dialog" aria-modal="true" aria-labelledby="onboard-modal-title" data-testid="onboard-tenant-modal" onClick={(e) => e.stopPropagation()}>
            <div className="admin-modal-header onboard-modal-header">
              <div className="onboard-header-title-wrap">
                <div className="onboard-header-icon" aria-hidden="true">
                  <BuildingIcon size={20} />
                </div>
                <div>
                  <h2 id="onboard-modal-title">Onboard New Tenant</h2>
                  <p className="admin-modal-sub">Create a customer workspace and configure product access.</p>
                </div>
              </div>
              <button
                type="button"
                className="admin-modal-close"
                aria-label="Close onboarding modal"
                data-testid="onboard-close-btn"
                onClick={() => setShowOnboardModal(false)}
                disabled={isOnboarding}
              >
                ×
              </button>
            </div>

            {onboardSuccess ? (
              <div className="onboard-modal-body">
                <div className="onboard-success-box" data-testid="onboard-success-box">
                  <div className="onboard-header-icon" style={{ margin: '0 auto 12px', width: 48, height: 48 }}>
                    <CheckCircleIcon size={24} />
                  </div>
                  <h3 style={{ margin: '0 0 6px', fontSize: '18px', color: 'var(--vajra-admin-text)' }}>
                    Tenant Provisioned Successfully
                  </h3>
                  <p style={{ margin: 0, fontSize: '13.5px', color: 'var(--vajra-admin-text-muted)' }}>
                    Workspace <code>{onboardSuccess.tenant_id}</code> (<strong>{onboardSuccess.business_name}</strong>) is ready.
                  </p>
                  <div className="onboard-details-summary">
                    <div><strong>Owner Email:</strong> {onboardSuccess.owner_email}</div>
                    <div><strong>Status:</strong> {onboardSuccess.status}</div>
                    <div><strong>Modules:</strong> {onboardSuccess.entitlements?.join(', ')}</div>
                  </div>
                </div>
                <div className="onboard-modal-footer">
                  <button
                    type="button"
                    className="vajra-btn vajra-btn-secondary"
                    onClick={() => {
                      setOnboardSuccess(null);
                      setOnboardFieldErrors({});
                    }}
                  >
                    Onboard Another Tenant
                  </button>
                  <button
                    type="button"
                    className="vajra-btn vajra-btn-primary"
                    onClick={() => {
                      setShowOnboardModal(false);
                      if (onNavigateToOwner) onNavigateToOwner(onboardSuccess.tenant_id);
                    }}
                  >
                    Open Owner Portal
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleOnboardSubmit} noValidate className="onboard-form-shell">
                <div className="onboard-modal-body">
                  {onboardError && (
                    <div className="admin-alert admin-alert-danger" role="alert" data-testid="onboard-api-error">
                      <div><strong>{onboardError}</strong></div>
                      {onboardErrorMeta?.suggestion && (
                        <div style={{ marginTop: '4px', fontSize: '0.88em', opacity: 0.92 }}>
                          {onboardErrorMeta.suggestion}
                        </div>
                      )}
                      {onboardErrorMeta?.restorable && (
                        <div style={{ marginTop: '8px' }}>
                          <button
                            type="button"
                            className="vajra-btn vajra-btn-sm vajra-btn-secondary"
                            data-testid="onboard-open-removed-btn"
                            onClick={() => {
                              setShowOnboardModal(false);
                              setShowRemovedView(true);
                              fetchRemovedTenants();
                            }}
                          >
                            Review Removed Accounts
                          </button>
                        </div>
                      )}
                    </div>
                  )}

                  {/* Section A — Business Information */}
                  <section className="onboard-section" aria-labelledby="onboard-sec-a">
                    <div className="onboard-section-head">
                      <h3 id="onboard-sec-a" className="onboard-section-title">A. Business Information</h3>
                      <span className="onboard-section-badge">Workspace Identity</span>
                    </div>

                    <div className="form-grid-2">
                      <label className="admin-form-group">
                        <span className="admin-label-text">Business Name *</span>
                        <input
                          type="text"
                          required
                          data-testid="onboard-business-name"
                          placeholder="e.g. Cafe De Paris"
                          value={onboardForm.business_name}
                          onChange={(e) => {
                            const val = e.target.value;
                            setOnboardForm((prev) => ({
                              ...prev,
                              business_name: val,
                              tenant_id: onboardSlugTouched
                                ? prev.tenant_id
                                : val.toLowerCase().trim().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, ''),
                            }));
                            if (onboardFieldErrors.business_name) {
                              setOnboardFieldErrors((p) => ({ ...p, business_name: '' }));
                            }
                          }}
                          className="admin-input"
                        />
                        {onboardFieldErrors.business_name && (
                          <span className="onboard-field-error" data-testid="err-business-name">{onboardFieldErrors.business_name}</span>
                        )}
                      </label>

                      <label className="admin-form-group">
                        <span className="admin-label-text">Tenant Identifier / Slug *</span>
                        <input
                          type="text"
                          required
                          data-testid="onboard-tenant-id"
                          pattern="^[a-zA-Z0-9_\-]+$"
                          placeholder="e.g. cafe-de-paris"
                          value={onboardForm.tenant_id}
                          onChange={(e) => {
                            setOnboardSlugTouched(true);
                            setOnboardForm((prev) => ({
                              ...prev,
                              tenant_id: e.target.value.toLowerCase().replace(/[^a-z0-9_-]/g, ''),
                            }));
                            if (onboardFieldErrors.tenant_id) {
                              setOnboardFieldErrors((p) => ({ ...p, tenant_id: '' }));
                            }
                          }}
                          className="admin-input"
                        />
                        <small className="admin-hint">Used in public URLs (e.g. /b/slug/card)</small>
                        {onboardFieldErrors.tenant_id && (
                          <span className="onboard-field-error" data-testid="err-tenant-id">{onboardFieldErrors.tenant_id}</span>
                        )}
                      </label>
                    </div>

                    <div className="form-grid-2">
                      <label className="admin-form-group">
                        <span className="admin-label-text">Category</span>
                        <input
                          type="text"
                          data-testid="onboard-category"
                          placeholder="Cafe, Restaurant, Salon, etc."
                          value={onboardForm.category}
                          onChange={(e) => setOnboardForm((prev) => ({ ...prev, category: e.target.value }))}
                          className="admin-input"
                        />
                      </label>

                      <label className="admin-form-group">
                        <span className="admin-label-text">Branch / Location (optional)</span>
                        <input
                          type="text"
                          data-testid="onboard-branch"
                          placeholder="Downtown, Westside, etc."
                          value={onboardForm.branch}
                          onChange={(e) => setOnboardForm((prev) => ({ ...prev, branch: e.target.value }))}
                          className="admin-input"
                        />
                      </label>
                    </div>

                    <div style={{ marginTop: '12px' }}>
                      <BusinessLogoUploader
                        stagedMode={true}
                        stagedFile={stagedLogoFile}
                        onStageFile={setStagedLogoFile}
                        disabled={isOnboarding}
                      />
                    </div>
                  </section>

                  {/* Section B — Owner Account */}
                  <section className="onboard-section" aria-labelledby="onboard-sec-b">
                    <div className="onboard-section-head">
                      <h3 id="onboard-sec-b" className="onboard-section-title">B. Owner Account</h3>
                      <span className="onboard-section-badge">Portal Credentials</span>
                    </div>

                    <div className="form-grid-2">
                      <label className="admin-form-group">
                        <span className="admin-label-text">Owner Email *</span>
                        <input
                          type="email"
                          required
                          data-testid="onboard-owner-email"
                          placeholder="owner@cafedeparis.com"
                          value={onboardForm.owner_email}
                          onChange={(e) => {
                            setOnboardForm((prev) => ({ ...prev, owner_email: e.target.value }));
                            if (onboardFieldErrors.owner_email) {
                              setOnboardFieldErrors((p) => ({ ...p, owner_email: '' }));
                            }
                          }}
                          className="admin-input"
                        />
                        {onboardFieldErrors.owner_email && (
                          <span className="onboard-field-error" data-testid="err-owner-email">{onboardFieldErrors.owner_email}</span>
                        )}
                      </label>

                      <div className="admin-form-group">
                        <label className="admin-label-text" htmlFor="onboard-owner-password">Owner Password (Optional — leave blank for Activation Email)</label>
                        <div className="onboard-password-wrap">
                          <input
                            id="onboard-owner-password"
                            type={showOnboardPassword ? 'text' : 'password'}
                            minLength={10}
                            data-testid="onboard-owner-password"
                            placeholder="Leave blank to send 24h activation link"
                            value={onboardForm.owner_password}
                            onChange={(e) => {
                              setOnboardForm((prev) => ({ ...prev, owner_password: e.target.value }));
                              if (onboardFieldErrors.owner_password) {
                                setOnboardFieldErrors((p) => ({ ...p, owner_password: '' }));
                              }
                            }}
                            className="admin-input onboard-password-input"
                          />
                          <button
                            type="button"
                            className="onboard-password-toggle"
                            data-testid="onboard-password-toggle"
                            aria-label={showOnboardPassword ? 'Hide password' : 'Show password'}
                            onClick={() => setShowOnboardPassword((v) => !v)}
                          >
                            {showOnboardPassword ? <EyeOffIcon size={16} /> : <EyeIcon size={16} />}
                          </button>
                        </div>
                        <small className="admin-hint">Leave blank to email a single-use 24h activation link, or enter ≥10 chars.</small>
                        {onboardFieldErrors.owner_password && (
                          <span className="onboard-field-error" data-testid="err-owner-password">{onboardFieldErrors.owner_password}</span>
                        )}
                      </div>

                      <div className="admin-form-group">
                        <label className="admin-label-text" htmlFor="onboard-plan">Subscription Plan</label>
                        <select
                          id="onboard-plan"
                          className="admin-input"
                          value={onboardForm.plan_code}
                          onChange={(e) => setOnboardForm((p) => ({ ...p, plan_code: e.target.value }))}
                        >
                          <option value="starter">Starter Plan (₹999/year)</option>
                          <option value="growth">Growth Plan (₹1,699/year)</option>
                          <option value="business-pro">Business Pro Plan (₹2,199/year)</option>
                        </select>
                      </div>

                      <div className="admin-form-group">
                        <label className="admin-label-text" htmlFor="onboard-cycle">Subscription Duration</label>
                        <select
                          id="onboard-cycle"
                          className="admin-input"
                          value={onboardForm.billing_cycle}
                          onChange={(e) => setOnboardForm((p) => ({ ...p, billing_cycle: e.target.value }))}
                        >
                          <option value="12_months">12 Months (Annual — Approved Pricing)</option>
                          <option value="6_months">6 Months (Authorized Custom Term)</option>
                          <option value="custom">Custom Duration (Days)</option>
                        </select>
                      </div>

                      {onboardForm.billing_cycle === 'custom' && (
                        <div className="admin-form-group">
                          <label className="admin-label-text" htmlFor="onboard-days">Custom Duration (Days)</label>
                          <input
                            id="onboard-days"
                            type="number"
                            min={1}
                            max={3650}
                            className="admin-input"
                            value={onboardForm.duration_days}
                            onChange={(e) => setOnboardForm((p) => ({ ...p, duration_days: e.target.value }))}
                          />
                        </div>
                      )}

                      <div className="admin-form-group">
                        <label className="admin-label-text" htmlFor="onboard-start-date">Subscription Start Date</label>
                        <input
                          id="onboard-start-date"
                          type="date"
                          className="admin-input"
                          value={onboardForm.start_date}
                          onChange={(e) => setOnboardForm((p) => ({ ...p, start_date: e.target.value }))}
                        />
                        {onboardForm.start_date && (
                          <small className="admin-hint">
                            Estimated Expiry: <strong>{computePreviewExpiry(onboardForm.start_date, onboardForm.billing_cycle, onboardForm.duration_days)}</strong>
                          </small>
                        )}
                      </div>

                      <div className="admin-form-group">
                        <label className="admin-label-text" htmlFor="onboard-discount">Discount (INR)</label>
                        <input
                          id="onboard-discount"
                          type="number"
                          min={0}
                          max={PLAN_PRICES_INR[onboardForm.plan_code] || 999}
                          step="1"
                          className="admin-input"
                          value={onboardForm.discount_amount}
                          onChange={(e) => setOnboardForm((p) => ({ ...p, discount_amount: e.target.value }))}
                        />
                        <small className="admin-hint">
                          Plan Price: ₹{(PLAN_PRICES_INR[onboardForm.plan_code] || 999).toLocaleString('en-IN')} &bull; Final Payable:{' '}
                          <strong>
                            ₹{Math.max(0, (PLAN_PRICES_INR[onboardForm.plan_code] || 999) - (Number(onboardForm.discount_amount || 0) || 0)).toLocaleString('en-IN')} INR
                          </strong>
                        </small>
                      </div>

                      <div className="admin-form-group">
                        <label className="admin-label-text" htmlFor="onboard-payment">Payment Confirmation</label>
                        <select
                          id="onboard-payment"
                          className="admin-input"
                          value={onboardForm.payment_status}
                          onChange={(e) => setOnboardForm((p) => ({ ...p, payment_status: e.target.value }))}
                        >
                          <option value="paid">Paid / Confirmed</option>
                          <option value="manual_confirmed">Manually Confirmed</option>
                          <option value="pending">Pending Payment (Do Not Auto-Activate)</option>
                        </select>
                      </div>

                      {onboardForm.payment_status !== 'pending' && (
                        <div className="admin-form-group">
                          <label className="admin-label-text" htmlFor="onboard-payment-ref">Payment Reference (Optional)</label>
                          <input
                            id="onboard-payment-ref"
                            type="text"
                            className="admin-input"
                            placeholder="UPI / Bank Ref / Transaction ID"
                            value={onboardForm.payment_reference}
                            onChange={(e) => setOnboardForm((p) => ({ ...p, payment_reference: e.target.value }))}
                          />
                        </div>
                      )}

                      <label className="admin-form-group" style={{ display: 'flex', alignItems: 'center', gap: '8px', flexDirection: 'row' }}>
                        <input
                          type="checkbox"
                          checked={onboardForm.send_welcome_email}
                          onChange={(e) => setOnboardForm((p) => ({ ...p, send_welcome_email: e.target.checked }))}
                        />
                        <span className="admin-label-text">Send Welcome &amp; Activation Email</span>
                      </label>
                    </div>
                  </section>

                  {/* Section C — Product Package */}
                  <section className="onboard-section" aria-labelledby="onboard-sec-c">
                    <div className="onboard-section-head">
                      <h3 id="onboard-sec-c" className="onboard-section-title">C. Product Package *</h3>
                      <span className="onboard-section-badge">Module Entitlements</span>
                    </div>

                    <div className="onboard-pkg-grid">
                      {PACKAGE_OPTIONS.map((pkg) => {
                        const isSelected = onboardForm.package_type === pkg.id;
                        const PkgIcon = pkg.id === 'both' ? LayersIcon : pkg.id === 'review' ? StarIcon : CardIcon;
                        return (
                          <label
                            key={pkg.id}
                            data-testid={`onboard-pkg-${pkg.id}`}
                            className={`onboard-pkg-card ${isSelected ? 'active' : ''}`}
                          >
                            <div className="onboard-pkg-top">
                              <span className="onboard-pkg-icon" aria-hidden="true">
                                <PkgIcon size={18} />
                              </span>
                              <input
                                type="radio"
                                name="package_type"
                                value={pkg.id}
                                checked={isSelected}
                                onChange={(e) => setOnboardForm((prev) => ({ ...prev, package_type: e.target.value }))}
                                className="onboard-pkg-radio"
                              />
                            </div>
                            <div>
                              <div className="onboard-pkg-name">{pkg.name}</div>
                              <div className="onboard-pkg-desc">{pkg.desc}</div>
                            </div>
                            <div className="onboard-pkg-modules">{pkg.moduleText}</div>
                          </label>
                        );
                      })}
                    </div>
                  </section>

                  {/* Optional Google Review Destination */}
                  {onboardForm.package_type !== 'card' && (
                    <section className="onboard-section" aria-labelledby="onboard-sec-d">
                      <div className="onboard-section-head">
                        <h3 id="onboard-sec-d" className="onboard-section-title">Optional Configuration</h3>
                        <span className="onboard-section-badge">Review Destination</span>
                      </div>

                      <label className="admin-form-group">
                        <span className="admin-label-text">Google Review Destination URL (optional)</span>
                        <input
                          type="url"
                          data-testid="onboard-review-url"
                          placeholder="https://g.page/r/..."
                          value={onboardForm.review_url}
                          onChange={(e) => {
                            setOnboardForm((prev) => ({ ...prev, review_url: e.target.value }));
                            if (onboardFieldErrors.review_url) {
                              setOnboardFieldErrors((p) => ({ ...p, review_url: '' }));
                            }
                          }}
                          className="admin-input"
                        />
                        <small className="admin-hint">All customers can choose to leave an honest public Google review regardless of their rating.</small>
                        {onboardFieldErrors.review_url && (
                          <span className="onboard-field-error" data-testid="err-review-url">{onboardFieldErrors.review_url}</span>
                        )}
                      </label>
                    </section>
                  )}
                </div>

                <div className="onboard-modal-footer">
                  <button
                    type="button"
                    className="vajra-btn vajra-btn-secondary"
                    data-testid="onboard-cancel-btn"
                    onClick={() => setShowOnboardModal(false)}
                    disabled={isOnboarding}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="vajra-btn vajra-btn-primary"
                    data-testid="onboard-submit-btn"
                    disabled={isOnboarding}
                    aria-busy={isOnboarding}
                    style={{ display: 'inline-flex', alignItems: 'center', gap: '8px' }}
                  >
                    {isOnboarding && (
                      <span
                        className="admin-spinner"
                        aria-hidden="true"
                        style={{ width: 14, height: 14, borderWidth: 2, display: 'inline-block', margin: 0 }}
                      />
                    )}
                    <span>{isOnboarding ? 'Provisioning Tenant…' : 'Provision Customer Tenant'}</span>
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

              <div style={{ marginTop: '14px', padding: '12px', borderRadius: '8px', border: '1px solid #e2e8f0', background: '#f8fafc' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                  <strong>Client Access, Subscription &amp; Account Security</strong>
                  <button
                    type="button"
                    className="vajra-btn vajra-btn-secondary"
                    onClick={async () => {
                      setLifecycleMsg('');
                      const r = await apiFetch(`/api/platform/tenants/${encodeURIComponent(selectedTenant.id)}/lifecycle`);
                      if (r.ok) setLifecycleData(await r.json());
                    }}
                  >
                    Load Access &amp; Subscription
                  </button>
                </div>
                {lifecycleMsg && <p role="status" style={{ color: '#047857', fontSize: '0.85rem' }}>{lifecycleMsg}</p>}
                {lifecycleData && lifecycleData.tenant_id === selectedTenant.id && (
                  <div style={{ display: 'grid', gap: '8px', fontSize: '0.85rem' }}>
                    <div><strong>Login URL:</strong> <code>{lifecycleData.urls.login_url}</code></div>
                    {lifecycleData.urls.review_url && <div><strong>Review URL:</strong> <code>{lifecycleData.urls.review_url}</code></div>}
                    {lifecycleData.urls.card_url && <div><strong>Card URL:</strong> <code>{lifecycleData.urls.card_url}</code></div>}
                    {lifecycleData.subscription && (
                      <div>
                        <strong>Subscription:</strong> {lifecycleData.subscription.plan_name} ({lifecycleData.subscription.status}) &bull; {lifecycleData.subscription.activation_date_str} → {lifecycleData.subscription.expiry_date_str} ({lifecycleData.subscription.remaining_days}d left)
                        <div style={{ marginTop: '4px', color: '#475569' }}>
                          <strong>Payment:</strong> {lifecycleData.subscription.payment_status}
                          {lifecycleData.subscription.final_amount != null && ` • ${lifecycleData.subscription.currency || 'INR'} ${Number(lifecycleData.subscription.final_amount).toLocaleString('en-IN')}`}
                          {lifecycleData.subscription.receipt_number && ` • Receipt: ${lifecycleData.subscription.receipt_number}`}
                          {lifecycleData.subscription.receipt_number && (
                            <>
                              {' '}
                              <a
                                href={`/api/platform/tenants/${encodeURIComponent(selectedTenant.id)}/subscriptions/${encodeURIComponent(lifecycleData.subscription.id)}/receipt`}
                                target="_blank"
                                rel="noopener noreferrer"
                                style={{ color: '#174D3A', fontWeight: 600, textDecoration: 'underline' }}
                              >
                                Download PDF Receipt
                              </a>
                            </>
                          )}
                        </div>
                      </div>
                    )}
                    {Array.isArray(lifecycleData.email_history) && lifecycleData.email_history.length > 0 && (
                      <div style={{ borderTop: '1px solid #e2e8f0', paddingTop: '8px' }}>
                        <strong>Email Outbox History ({lifecycleData.email_history.length})</strong>
                        <div style={{ display: 'grid', gap: '4px', marginTop: '4px' }}>
                          {lifecycleData.email_history.slice(0, 8).map((em) => (
                            <div key={em.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', fontSize: '0.8rem', padding: '4px 6px', background: '#fff', border: '1px solid #e2e8f0', borderRadius: '6px' }}>
                              <span>
                                <strong>{em.template_type}</strong> &rarr; {em.status} (attempts: {em.attempts})
                              </span>
                              {(em.status === 'failed' || em.status === 'pending') && (
                                <button
                                  type="button"
                                  className="vajra-btn vajra-btn-sm vajra-btn-secondary"
                                  onClick={async () => {
                                    const r = await apiFetch(`/api/platform/tenants/${encodeURIComponent(selectedTenant.id)}/outbox/${encodeURIComponent(em.id)}/resend`, { method: 'POST' });
                                    if (r.ok) {
                                      setLifecycleMsg(`Retry triggered for ${em.template_type}.`);
                                      const lr = await apiFetch(`/api/platform/tenants/${encodeURIComponent(selectedTenant.id)}/lifecycle`);
                                      if (lr.ok) setLifecycleData(await lr.json());
                                    } else {
                                      const err = await r.json().catch(() => ({}));
                                      setLifecycleMsg(err.detail || 'Retry unavailable for sensitive/already-sent item.');
                                    }
                                  }}
                                >
                                  Retry
                                </button>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                      <button type="button" className="vajra-btn vajra-btn-secondary" onClick={() => { navigator.clipboard?.writeText(lifecycleData.urls.login_url); setLifecycleMsg('Copied Client Login URL.'); }}>Copy Client Login URL</button>
                      <button type="button" className="vajra-btn vajra-btn-secondary" onClick={() => { const links = [lifecycleData.urls.review_url, lifecycleData.urls.card_url].filter(Boolean).join('\n'); navigator.clipboard?.writeText(links); setLifecycleMsg('Copied Public Product Links.'); }}>Copy Public Product Links</button>
                      <button type="button" className="vajra-btn vajra-btn-secondary" onClick={() => { const all = [lifecycleData.urls.login_url, lifecycleData.urls.review_url, lifecycleData.urls.card_url].filter(Boolean).join('\n'); navigator.clipboard?.writeText(all); setLifecycleMsg('Copied All Client Links.'); }}>Copy All Links</button>
                      <a className="vajra-btn vajra-btn-secondary" href={lifecycleData.urls.login_url} target="_blank" rel="noopener noreferrer">Open Client Login ↗</a>
                      <button
                        type="button"
                        className="vajra-btn vajra-btn-secondary"
                        onClick={async () => {
                          const r = await apiFetch(`/api/platform/tenants/${encodeURIComponent(selectedTenant.id)}/resend-activation`, { method: 'POST' });
                          setLifecycleMsg(r.ok ? 'Activation invitation resent.' : 'Failed to resend activation.');
                        }}
                      >
                        Resend Activation Invitation
                      </button>
                      <button
                        type="button"
                        className="vajra-btn vajra-btn-secondary"
                        onClick={async () => {
                          const r = await apiFetch(`/api/platform/tenants/${encodeURIComponent(selectedTenant.id)}/subscription/renew`, {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ billing_cycle: '12_months', action: 'renewed' }),
                          });
                          setLifecycleMsg(r.ok ? 'Subscription renewed for 12 months.' : 'Renewal failed.');
                        }}
                      >
                        Renew 12 Months
                      </button>
                    </div>
                    <details>
                      <summary style={{ cursor: 'pointer', fontWeight: 600 }}>Manual Support Account Recovery (Verified Email Change)</summary>
                      <div style={{ display: 'grid', gap: '6px', marginTop: '8px' }}>
                        <input type="email" placeholder="Verified replacement email" className="admin-input" value={supRecForm.replacement_email} onChange={(e) => setSupRecForm((p) => ({ ...p, replacement_email: e.target.value }))} />
                        <input type="text" placeholder="Support verification reason" className="admin-input" value={supRecForm.reason} onChange={(e) => setSupRecForm((p) => ({ ...p, reason: e.target.value }))} />
                        <input type="password" placeholder="Super Admin current password (reauth)" className="admin-input" value={supRecForm.admin_password} onChange={(e) => setSupRecForm((p) => ({ ...p, admin_password: e.target.value }))} />
                        <button
                          type="button"
                          className="vajra-btn vajra-btn-primary"
                          onClick={async () => {
                            const r = await apiFetch(`/api/platform/tenants/${encodeURIComponent(selectedTenant.id)}/manual-recovery`, {
                              method: 'POST',
                              headers: { 'Content-Type': 'application/json' },
                              body: JSON.stringify(supRecForm),
                            });
                            setLifecycleMsg(r.ok ? 'Manual recovery verification dispatched.' : 'Manual recovery failed.');
                          }}
                        >
                          Initiate Verified Recovery
                        </button>
                      </div>
                    </details>
                  </div>
                )}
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
      {editTenantId && (
        <EditTenantDrawer
          tenantId={editTenantId}
          onClose={() => setEditTenantId(null)}
          onUpdated={() => {
            fetchTenants();
            fetchRemovedTenants();
          }}
          onRequestToggleStatus={(target) => {
            setEditTenantId(null);
            setConfirmStatusTenant(target);
          }}
          onUpdateEntitlements={handleUpdateEntitlements}
        />
      )}
      <SessionExpirationModal
        isOpen={showAdminWarning}
        remainingSeconds={adminRemainingSeconds}
        isExtending={isAdminExtending}
        error={adminWarningError}
        onStaySignedIn={adminStaySignedIn}
        onSignOut={handleLogout}
      />
    </div>
  );
}
