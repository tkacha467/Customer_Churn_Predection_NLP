import { useEffect, useState } from 'react';
import { apiFetch } from '../../lib/api';
import { usePortalSession } from './PortalSessionContext';
import { TenantRecoveryFlow } from './TenantRecoveryFlow';
import RouteStatusPage from '../RouteStatusPage';
import { TurnstileChallenge } from '../common/TurnstileChallenge';

export function PortalAuthGate({ children, initialBusinessId = '', isTenantScoped = false }) {
  const {
    isLoading,
    isSigningIn,
    isAuthenticated,
    activeTenant,
    authError,
    setAuthError,
    challengeState,
    clearChallenge,
    login,
  } = usePortalSession();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [turnstileToken, setTurnstileToken] = useState('');
  const [tenantId, setTenantId] = useState(
    initialBusinessId && initialBusinessId !== 'default_business' ? initialBusinessId : ''
  );
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [branding, setBranding] = useState(null);
  const [tenantUnavailable, setTenantUnavailable] = useState(false);

  // Tenant Forgot Password state
  const [forgotMode, setForgotMode] = useState(false);
  const [resetNotice, setResetNotice] = useState('');

  useEffect(() => {
    const slug = (initialBusinessId || '').trim();
    if (!isTenantScoped || !slug) {
      setBranding(null);
      setTenantUnavailable(false);
      return;
    }
    let active = true;
    apiFetch(`/api/auth/tenant-branding/${encodeURIComponent(slug)}`)
      .then(async (r) => {
        if (!active) return;
        if (r.status === 404) {
          setTenantUnavailable(true);
          setBranding(null);
          return;
        }
        if (r.ok) {
          const data = await r.json();
          if (!active) return;
          if (data?.status && data.status !== 'active') {
            setTenantUnavailable(true);
            setBranding(null);
            return;
          }
          setBranding(data);
          setTenantUnavailable(false);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [initialBusinessId, isTenantScoped]);

  useEffect(() => {
    if (!isAuthenticated) return;
    const path = window.location.pathname.toLowerCase();
    const targetSlug = activeTenant?.slug || activeTenant?.id || initialBusinessId;
    if (
      targetSlug &&
      (/^\/b\/[^/]+\/login\/?$/.test(path) || path === '/login' || path === '/login/')
    ) {
      window.history.replaceState({}, '', `/b/${encodeURIComponent(targetSlug)}/dashboard`);
    }
  }, [isAuthenticated, activeTenant, initialBusinessId]);

  useEffect(() => {
    if (!challengeState.required) {
      setTurnstileToken('');
    }
  }, [challengeState.required, challengeState.resetNonce]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (isSigningIn) return;
    if (!password) {
      setAuthError('Please enter your password.');
      return;
    }
    if (challengeState.required && !turnstileToken) {
      setAuthError('Please complete the security verification check before signing in.');
      return;
    }
    await login({
      email: email.trim(),
      password,
      tenantId: tenantId.trim() || initialBusinessId,
      turnstileToken,
    });
  };

  if (isTenantScoped && tenantUnavailable && !isAuthenticated) {
    return (
      <RouteStatusPage
        variant="unavailable"
        identifier={initialBusinessId}
      />
    );
  }

  if (isLoading) {
    return (
      <div className="vajra-portal-loading-gate" role="status" aria-live="polite">
        <div className="vajra-portal-loading-card">
          <div className="vajra-portal-loading-emblem">
            <img src="/vajra-icon.png?v=2" alt="VAJRA AI" style={{ width: 44, height: 44, objectFit: 'contain', display: 'block' }} />
          </div>
          <div className="vajra-portal-spinner" />
          <h2 className="vajra-portal-loading-title">VAJRA AI</h2>
          <p className="vajra-portal-loading-sub">Verifying secure portal session...</p>
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return (
      <div className="vajra-portal-login-viewport">
        <div className="vajra-portal-login-card">
          <div className="vajra-portal-brand-badge">
            {branding?.logo_url ? (
              <img src={branding.logo_url} alt={branding.business_name} style={{ width: 28, height: 28, borderRadius: 6, objectFit: 'cover' }} />
            ) : (
              <img src="/vajra-icon.png?v=2" alt="VAJRA AI" style={{ width: 28, height: 28, objectFit: 'contain', display: 'block' }} />
            )}
            <span className="vajra-brand-name">{branding?.business_name || 'VAJRA AI'}</span>
            <span className="vajra-brand-pill">Powered by VAJRA Techworks</span>
          </div>

          <h1 className="vajra-portal-login-heading">
            {forgotMode ? 'Business Password Recovery' : 'Business Sign In'}
          </h1>
          <p className="vajra-portal-login-desc">
            {forgotMode
              ? 'Enter your registered business owner email to receive a six-digit recovery code.'
              : 'Access your unified client dashboard for Google Review Manager and Digital Business Card.'}
          </p>

          {forgotMode ? (
            <TenantRecoveryFlow
              initialBusinessId={tenantId || initialBusinessId}
              initialEmail={email}
              onBackToSignIn={() => setForgotMode(false)}
              onResetSuccess={(msg) => {
                setForgotMode(false);
                setResetNotice(msg);
                setPassword('');
              }}
            />
          ) : (
            <>
              {resetNotice && (
                <div
                  role="status"
                  style={{
                    padding: '0.75rem 0.9rem',
                    borderRadius: '10px',
                    background: '#ecfdf5',
                    border: '1px solid #a7f3d0',
                    color: '#065f46',
                    fontSize: '0.85rem',
                    marginBottom: '0.75rem',
                  }}
                >
                  {resetNotice}
                </div>
              )}
              {authError && (
                <div className="vajra-portal-login-alert" role="alert">
                  <span className="alert-icon">⚠️</span>
                  <span className="alert-text">{authError}</span>
                </div>
              )}

              <form onSubmit={handleSubmit} className="vajra-portal-login-form">
                <div className="vajra-portal-field">
                  <label htmlFor="portal-email">Account Email</label>
                  <input
                    id="portal-email"
                    required
                    type="email"
                    name="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="owner@restaurant.com"
                    autoComplete="username"
                    disabled={isSigningIn}
                  />
                  <span className="field-hint">
                    Use the email registered to your business account.
                  </span>
                </div>

                <div className="vajra-portal-field">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <label htmlFor="portal-password">Password</label>
                    <button
                      type="button"
                      className="advanced-toggle-btn"
                      onClick={() => {
                        setResetNotice('');
                        setAuthError('');
                        setTurnstileToken('');
                        clearChallenge();
                        setForgotMode(true);
                      }}
                    >
                      Forgot Password?
                    </button>
                  </div>
                  <div style={{ display: 'flex', gap: '0.5rem' }}>
                    <input
                      id="portal-password"
                      type={showPw ? 'text' : 'password'}
                      name="password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••••••"
                      autoComplete="current-password"
                      required
                      disabled={isSigningIn}
                      style={{ flex: 1 }}
                    />
                    <button
                      type="button"
                      className="advanced-toggle-btn"
                      onClick={() => setShowPw((v) => !v)}
                      aria-label={showPw ? 'Hide password' : 'Show password'}
                    >
                      {showPw ? 'Hide' : 'Show'}
                    </button>
                  </div>
                </div>

                <div className="vajra-portal-advanced-toggle">
                  <button
                    type="button"
                    className="advanced-toggle-btn"
                    onClick={() => setShowAdvanced((v) => !v)}
                  >
                    {showAdvanced ? '▴ Hide location settings' : '▾ Specific branch / business ID'}
                  </button>
                </div>

                {showAdvanced && (
                  <div className="vajra-portal-field">
                    <label htmlFor="portal-tenant-id">Business / Branch Identifier</label>
                    <input
                      id="portal-tenant-id"
                      type="text"
                      name="tenantId"
                      value={tenantId}
                      onChange={(e) => setTenantId(e.target.value)}
                      placeholder="e.g. your-business-slug"
                      disabled={isSigningIn}
                    />
                  </div>
                )}

                <TurnstileChallenge
                  required={challengeState.required}
                  siteKey={challengeState.siteKey}
                  action="owner_login"
                  resetNonce={challengeState.resetNonce}
                  disabled={isSigningIn}
                  onTokenChange={(token) => {
                    setTurnstileToken(token);
                    if (token) setAuthError('');
                  }}
                  onError={(msg) => setAuthError(msg)}
                  id="portal-turnstile-widget"
                />

                <button
                  type="submit"
                  className="vajra-portal-submit-btn"
                  disabled={isSigningIn}
                >
                  {isSigningIn ? (
                    <>
                      <span className="btn-spinner" />
                      <span>Signing In...</span>
                    </>
                  ) : (
                    'Sign In to Client Portal'
                  )}
                </button>
              </form>
            </>
          )}

          <div className="vajra-portal-security-footer" style={{ display: 'grid', gap: '0.35rem', textAlign: 'center' }}>
            <span>🔒 256-Bit TLS • Role Guarded • Factual Analytics</span>
            <span style={{ fontSize: '0.78rem' }}>
              Support: <a href="mailto:vajra.techworks@gmail.com">vajra.techworks@gmail.com</a>
            </span>
          </div>
        </div>
      </div>
    );
  }

  return children;
}

export default PortalAuthGate;
