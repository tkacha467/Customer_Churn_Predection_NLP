import { createContext, useContext, useState, useEffect, useCallback, useRef } from 'react';
import { apiFetch } from '../../lib/api';
import { formatAuthErrorResponse, parseChallengeResponse } from '../../lib/turnstileChallenge';
import { useSessionGuard } from '../../lib/useSessionGuard';
import { SessionExpirationModal } from '../common/SessionExpirationModal';

const PortalSessionContext = createContext(null);

export function usePortalSession() {
  const ctx = useContext(PortalSessionContext);
  if (!ctx) {
    throw new Error('usePortalSession must be used within a PortalSessionProvider');
  }
  return ctx;
}

export function PortalSessionProvider({ children, initialBusinessId = '' }) {
  const [isLoading, setIsLoading] = useState(true);
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [user, setUser] = useState(null);
  const [activeTenant, setActiveTenant] = useState(null);
  const [availableTenants, setAvailableTenants] = useState([]);
  const [sharedProfile, setSharedProfile] = useState(null);
  const [entitlements, setEntitlements] = useState([]);
  const [authError, setAuthError] = useState('');
  const [isSigningIn, setIsSigningIn] = useState(false);
  const [sessionPolicy, setSessionPolicy] = useState(null);
  const [challengeState, setChallengeState] = useState({ required: false, siteKey: '', resetNonce: 0 });
  const latestProfileReqRef = useRef(0);
  const loginInFlightRef = useRef(false);

  const clearChallenge = useCallback(() => {
    setChallengeState({ required: false, siteKey: '', resetNonce: 0 });
  }, []);

  /**
   * Intercepts 401 Unauthorized API responses across the portal.
   */
  const handleSessionExpired = useCallback((message = 'Your session has expired. Please sign in again.') => {
    setIsAuthenticated(false);
    setUser(null);
    setActiveTenant(null);
    setAvailableTenants([]);
    setSharedProfile(null);
    setEntitlements([]);
    setSessionPolicy(null);
    setChallengeState({ required: false, siteKey: '', resetNonce: 0 });
    setAuthError(message);
  }, []);

  /**
   * Stage 2: Fetches canonical shared profile & authoritative entitlements for the active tenant.
   * If the profile returns 404 (e.g. unmigrated or newly initialized bare tenant),
   * falls back safely to empty entitlements without throwing errors.
   */
  const loadSharedProfile = useCallback(async (tenantId) => {
    if (!tenantId) return null;
    const reqId = ++latestProfileReqRef.current;
    try {
      const res = await apiFetch(`/api/businesses/${encodeURIComponent(tenantId)}/shared-profile`);
      if (reqId !== latestProfileReqRef.current) return null;
      if (res.status === 401) {
        handleSessionExpired();
        return null;
      }
      if (res.ok) {
        const profile = await res.json();
        if (reqId !== latestProfileReqRef.current) return null;
        setSharedProfile(profile);
        const ents = Array.isArray(profile.entitlements) ? profile.entitlements : [];
        setEntitlements(ents);
        return profile;
      }
      // If shared profile doesn't exist yet, fall back safely
      setSharedProfile(null);
      setEntitlements([]);
      return null;
    } catch (err) {
      if (reqId !== latestProfileReqRef.current) return null;
      console.warn('[PortalSession] Failed to load shared profile for tenant:', tenantId, err);
      setSharedProfile(null);
      setEntitlements([]);
      return null;
    }
  }, [handleSessionExpired]);

  /**
   * Stage 1: Verifies session cookie against GET /api/auth/session.
   * On HTTP 200, proceeds to Stage 2 with active_tenant.id.
   * When options.silent is true, skips setting the full-screen isLoading gate so active
   * editor views stay mounted and preserve inline save notifications.
   */
  const checkSession = useCallback(async ({ silent = false } = {}) => {
    if (!silent) {
      setIsLoading(true);
    }
    setAuthError('');
    try {
      const res = await apiFetch('/api/auth/session-status?scope=owner');
      if (res.ok) {
        const data = await res.json();
        if (data.authenticated && data.user) {
          setIsAuthenticated(true);
          setUser(data.user);
          setActiveTenant(data.active_tenant || null);
          setAvailableTenants(data.available_tenants || []);
          setSessionPolicy(data.session || null);

          const currentTenantId = data.active_tenant?.id || initialBusinessId || '';
          if (currentTenantId) {
            await loadSharedProfile(currentTenantId);
          }
          return true;
        }
      }
      // Unauthenticated
      setIsAuthenticated(false);
      setUser(null);
      setActiveTenant(null);
      setAvailableTenants([]);
      setSharedProfile(null);
      setEntitlements([]);
      setSessionPolicy(null);
      return false;
    } catch (err) {
      console.warn('[PortalSession] Session verification error:', err);
      if (!silent) {
        setIsAuthenticated(false);
      }
      return false;
    } finally {
      if (!silent) {
        setIsLoading(false);
      }
    }
  }, [initialBusinessId, loadSharedProfile]);

  // Initial session check on mount
  useEffect(() => {
    checkSession();
  }, [checkSession]);

  /**
   * Handles user login via POST /api/auth/login.
   */
  const login = async ({ email = '', password = '', tenantId = '', turnstileToken = '' }) => {
    if (loginInFlightRef.current) {
      return { success: false, error: 'Sign-in already in progress.' };
    }
    const trimmedToken = typeof turnstileToken === 'string' ? turnstileToken.trim() : '';
    if (challengeState.required && !trimmedToken) {
      const msg = 'Please complete the security verification check before signing in.';
      setAuthError(msg);
      return { success: false, error: msg, challengeRequired: true };
    }

    loginInFlightRef.current = true;
    setIsSigningIn(true);
    setAuthError('');
    try {
      const payload = { password };
      if (email && email.trim()) payload.email = email.trim();
      const targetTenant = tenantId || initialBusinessId;
      if (targetTenant && targetTenant !== 'default_business') {
        payload.tenant_id = targetTenant.trim();
      }
      if (trimmedToken) {
        payload.turnstile_token = trimmedToken;
      }

      const res = await apiFetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        const challenge = parseChallengeResponse(res, errData, import.meta.env?.VITE_TURNSTILE_SITE_KEY);
        if (challenge.isChallenge) {
          if (!challenge.siteKey) {
            setChallengeState({ required: false, siteKey: '', resetNonce: 0 });
            setAuthError(challenge.message);
            return { success: false, error: challenge.message, challengeRequired: false };
          }
          setChallengeState((prev) => ({
            required: true,
            siteKey: challenge.siteKey,
            resetNonce: prev.resetNonce + 1,
          }));
          setAuthError(challenge.message);
          return { success: false, error: challenge.message, challengeRequired: true };
        }

        if (challengeState.required) {
          setChallengeState((prev) => ({ ...prev, resetNonce: prev.resetNonce + 1 }));
        }
        const msg = formatAuthErrorResponse(res, errData);
        setAuthError(msg);
        return { success: false, error: msg, status: res.status };
      }

      const data = await res.json();
      setChallengeState({ required: false, siteKey: '', resetNonce: 0 });
      setIsAuthenticated(true);
      setUser(data.user);
      setActiveTenant(data.active_tenant || null);
      setAvailableTenants(data.available_tenants || []);
      setSessionPolicy(data.session || null);

      const activeId = data.active_tenant?.id || payload.tenant_id || '';
      if (activeId) {
        await loadSharedProfile(activeId);
      }
      return { success: true };
    } catch {
      if (challengeState.required) {
        setChallengeState((prev) => ({ ...prev, resetNonce: prev.resetNonce + 1 }));
      }
      const msg = 'Network connection failed during sign-in.';
      setAuthError(msg);
      return { success: false, error: msg };
    } finally {
      loginInFlightRef.current = false;
      setIsSigningIn(false);
    }
  };

  /**
   * Handles user logout via POST /api/auth/logout.
   */
  const logout = async () => {
    try {
      await apiFetch('/api/auth/logout?scope=owner', { method: 'POST' });
    } catch (err) {
      console.warn('[PortalSession] Logout request failed:', err);
    } finally {
      setIsAuthenticated(false);
      setUser(null);
      setActiveTenant(null);
      setAvailableTenants([]);
      setSharedProfile(null);
      setEntitlements([]);
      setSessionPolicy(null);
      setChallengeState({ required: false, siteKey: '', resetNonce: 0 });
      setAuthError('');
      guardNotifyLogout();
    }
  };

  /**
   * Switches the active tenant for multi-tenant accounts via POST /api/auth/switch-tenant.
   */
  const switchTenant = async (newTenantId) => {
    if (!newTenantId || newTenantId === activeTenant?.id) return true;
    setIsLoading(true);
    try {
      const res = await apiFetch('/api/auth/switch-tenant', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tenant_id: newTenantId }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        setAuthError(err.detail || 'Failed to switch business.');
        return false;
      }

      const data = await res.json();
      setSharedProfile(null);
      setActiveTenant(data.active_tenant || null);
      setAvailableTenants(data.available_tenants || []);
      await loadSharedProfile(newTenantId);
      return true;
    } catch {
      setAuthError('Network error while switching business.');
      return false;
    } finally {
      setIsLoading(false);
    }
  };

  /**
   * Manually refreshes both session and shared profile.
   */
  const refreshSession = useCallback(async (options = {}) => {
    return checkSession(options);
  }, [checkSession]);

  /**
   * Helper to check specific module entitlement.
   */
  const hasEntitlement = useCallback((moduleKey) => {
    return entitlements.includes(moduleKey);
  }, [entitlements]);

  /**
   * Updates local shared profile state immediately after successful save.
   */
  const updateSharedProfileState = useCallback((updatedProfile) => {
    if (!updatedProfile) return;
    setSharedProfile(updatedProfile);
    if (Array.isArray(updatedProfile.entitlements)) {
      setEntitlements(updatedProfile.entitlements);
    }
    if (updatedProfile.display_name && activeTenant) {
      setActiveTenant((prev) => ({
        ...prev,
        business_name: updatedProfile.display_name,
      }));
    }
  }, [activeTenant]);

  const {
    showWarning,
    remainingSeconds,
    isExtending,
    warningError,
    staySignedIn,
    notifyLogout: guardNotifyLogout,
  } = useSessionGuard({
    scope: 'owner',
    isAuthenticated,
    sessionPolicy,
    onValidateServerSession: checkSession,
    onSessionExpired: handleSessionExpired,
  });

  const value = {
    isLoading,
    isSigningIn,
    isAuthenticated,
    user,
    activeTenant,
    availableTenants,
    sharedProfile,
    entitlements,
    authError,
    setAuthError,
    challengeState,
    clearChallenge,
    login,
    logout,
    switchTenant,
    refreshSession,
    handleSessionExpired,
    hasEntitlement,
    updateSharedProfileState,
  };

  return (
    <PortalSessionContext.Provider value={value}>
      {children}
      <SessionExpirationModal
        isOpen={showWarning}
        remainingSeconds={remainingSeconds}
        isExtending={isExtending}
        error={warningError}
        onStaySignedIn={staySignedIn}
        onSignOut={logout}
      />
    </PortalSessionContext.Provider>
  );
}

export default PortalSessionContext;
