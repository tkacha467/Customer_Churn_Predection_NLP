import { useEffect, useState } from 'react';
import { apiFetch } from '../../lib/api';
import { usePortalSession } from './PortalSessionContext';

export function PortalAuthGate({ children, initialBusinessId = 'default_business' }) {
  const {
    isLoading,
    isSigningIn,
    isAuthenticated,
    activeTenant,
    authError,
    setAuthError,
    login,
  } = usePortalSession();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [tenantId, setTenantId] = useState(
    initialBusinessId !== 'default_business' ? initialBusinessId : ''
  );
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [branding, setBranding] = useState(null);

  // Tenant Forgot Password state
  const [forgotMode, setForgotMode] = useState(false);
  const [recEmail, setRecEmail] = useState('');
  const [recOtp, setRecOtp] = useState('');
  const [recPw, setRecPw] = useState('');
  const [recConfirm, setRecConfirm] = useState('');
  const [recBusy, setRecBusy] = useState(false);
  const [recMsg, setRecMsg] = useState('');
  const [recErr, setRecErr] = useState('');
  const [recStep, setRecStep] = useState('request'); // 'request' | 'reset' | 'done'
  const [recCooldown, setRecCooldown] = useState(0);

  useEffect(() => {
    const slug = (initialBusinessId || '').trim();
    if (!slug || slug === 'default_business') return;
    apiFetch(`/api/auth/tenant-branding/${encodeURIComponent(slug)}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data) setBranding(data);
      })
      .catch(() => {});
  }, [initialBusinessId]);

  useEffect(() => {
    if (!recCooldown) return;
    const t = setTimeout(() => setRecCooldown((c) => Math.max(0, c - 1)), 1000);
    return () => clearTimeout(t);
  }, [recCooldown]);

  useEffect(() => {
    if (!isAuthenticated) return;
    const path = window.location.pathname.toLowerCase();
    const targetSlug = activeTenant?.slug || activeTenant?.id || initialBusinessId;
    if (/^\/b\/[^/]+\/login\/?$/.test(path) && targetSlug) {
      window.history.replaceState({}, '', `/b/${encodeURIComponent(targetSlug)}/dashboard`);
    }
  }, [isAuthenticated, activeTenant, initialBusinessId]);

  const handleRecoveryRequest = async (e) => {
    e.preventDefault();
    setRecErr('');
    setRecMsg('');
    const slug = (tenantId || initialBusinessId || 'default_business').trim();
    setRecBusy(true);
    try {
      const res = await apiFetch('/api/auth/tenant/recovery/request', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tenant_slug: slug, email: recEmail.trim() }),
      });
      if (res.status === 429) {
        const sec = Number(res.headers.get('Retry-After')) || 60;
        setRecCooldown(sec);
        setRecErr(`Too many requests. Please wait ${sec} seconds.`);
        return;
      }
      const d = await res.json().catch(() => ({}));
      if (!res.ok) {
        setRecErr(d.detail || 'Password recovery is temporarily unavailable.');
        return;
      }
      setRecMsg(d.message || 'If the email address is registered with your business account, a password recovery code will be sent to your inbox.');
      setRecStep('reset');
      setRecCooldown(60);
    } catch {
      setRecErr('Could not reach recovery service. Please try again.');
    } finally {
      setRecBusy(false);
    }
  };

  const handleRecoveryReset = async (e) => {
    e.preventDefault();
    setRecErr('');
    if (recPw !== recConfirm) {
      setRecErr('Passwords do not match.');
      return;
    }
    const slug = (tenantId || initialBusinessId || 'default_business').trim();
    setRecBusy(true);
    try {
      const res = await apiFetch('/api/auth/tenant/recovery/reset', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          tenant_slug: slug,
          email: recEmail.trim(),
          otp: recOtp.trim(),
          new_password: recPw,
        }),
      });
      const d = await res.json().catch(() => ({}));
      if (!res.ok) {
        setRecErr(d.detail || 'Invalid or expired recovery code.');
        return;
      }
      setRecStep('done');
      setRecMsg('Password updated and previous sessions ended. Please sign in with your new password.');
    } catch {
      setRecErr('Could not reset password. Please try again.');
    } finally {
      setRecBusy(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!password) {
      setAuthError('Please enter your password.');
      return;
    }
    await login({
      email: email.trim(),
      password,
      tenantId: tenantId.trim() || initialBusinessId,
    });
  };

  if (isLoading) {
    return (
      <div className="vajra-portal-loading-gate" role="status" aria-live="polite">
        <div className="vajra-portal-loading-card">
          <div className="vajra-portal-loading-emblem">✨</div>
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
              <span className="vajra-brand-icon">✨</span>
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
            <div className="vajra-portal-login-form">
              {recErr && (
                <div className="vajra-portal-login-alert" role="alert">
                  <span className="alert-icon">⚠️</span>
                  <span className="alert-text">{recErr}</span>
                </div>
              )}
              {recMsg && (
                <div role="status" style={{ padding: '0.75rem', borderRadius: 8, background: '#ecfdf5', color: '#065f46', fontSize: '0.85rem' }}>
                  {recMsg}
                </div>
              )}

              {recStep === 'request' && (
                <form onSubmit={handleRecoveryRequest} className="vajra-portal-login-form">
                  <div className="vajra-portal-field">
                    <label htmlFor="rec-email">Registered Email</label>
                    <input id="rec-email" type="email" required value={recEmail} onChange={(e) => setRecEmail(e.target.value)} placeholder="owner@business.com" disabled={recBusy} />
                  </div>
                  <button type="submit" className="vajra-portal-submit-btn" disabled={recBusy}>
                    {recBusy ? 'Sending...' : 'Send Recovery Code'}
                  </button>
                </form>
              )}

              {recStep === 'reset' && (
                <form onSubmit={handleRecoveryReset} className="vajra-portal-login-form">
                  <div className="vajra-portal-field">
                    <label htmlFor="rec-otp">Six-Digit Code</label>
                    <input id="rec-otp" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} required value={recOtp} onChange={(e) => setRecOtp(e.target.value)} disabled={recBusy} />
                  </div>
                  <div className="vajra-portal-field">
                    <label htmlFor="rec-pw">New Password (min 12 characters)</label>
                    <input id="rec-pw" type="password" minLength={12} maxLength={256} required value={recPw} onChange={(e) => setRecPw(e.target.value)} disabled={recBusy} />
                  </div>
                  <div className="vajra-portal-field">
                    <label htmlFor="rec-confirm">Confirm Password</label>
                    <input id="rec-confirm" type="password" minLength={12} maxLength={256} required value={recConfirm} onChange={(e) => setRecConfirm(e.target.value)} disabled={recBusy} />
                  </div>
                  <button type="submit" className="vajra-portal-submit-btn" disabled={recBusy}>
                    {recBusy ? 'Resetting...' : 'Reset Password'}
                  </button>
                  <button type="button" className="advanced-toggle-btn" disabled={recBusy || recCooldown > 0} onClick={handleRecoveryRequest}>
                    {recCooldown > 0 ? `Resend code in ${recCooldown}s` : 'Resend code'}
                  </button>
                </form>
              )}

              <button
                type="button"
                className="advanced-toggle-btn"
                onClick={() => {
                  setForgotMode(false);
                  setRecStep('request');
                  setRecErr('');
                  setRecMsg('');
                }}
              >
                Back to Sign In
              </button>
            </div>
          ) : (
            <>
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
                  <label htmlFor="portal-password">Password</label>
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
                    >
                      {showPw ? 'Hide' : 'Show'}
                    </button>
                  </div>
                </div>

                <div className="vajra-portal-advanced-toggle" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <button
                    type="button"
                    className="advanced-toggle-btn"
                    onClick={() => setShowAdvanced((v) => !v)}
                  >
                    {showAdvanced ? '▴ Hide location settings' : '▾ Specific branch / business ID'}
                  </button>
                  <button
                    type="button"
                    className="advanced-toggle-btn"
                    onClick={() => setForgotMode(true)}
                  >
                    Forgot Password?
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
                      placeholder="e.g. nasta-ghar or cafe-alpha"
                      disabled={isSigningIn}
                    />
                  </div>
                )}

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
