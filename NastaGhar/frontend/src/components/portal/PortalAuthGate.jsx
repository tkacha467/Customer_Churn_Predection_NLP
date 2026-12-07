import { useState } from 'react';
import { usePortalSession } from './PortalSessionContext';

export function PortalAuthGate({ children, initialBusinessId = 'default_business' }) {
  const {
    isLoading,
    isSigningIn,
    isAuthenticated,
    authError,
    setAuthError,
    login,
  } = usePortalSession();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [tenantId, setTenantId] = useState(
    initialBusinessId !== 'default_business' ? initialBusinessId : ''
  );
  const [showAdvanced, setShowAdvanced] = useState(false);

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
            <span className="vajra-brand-icon">✨</span>
            <span className="vajra-brand-name">VAJRA AI</span>
            <span className="vajra-brand-pill">Client Portal</span>
          </div>

          <h1 className="vajra-portal-login-heading">Business Sign In</h1>
          <p className="vajra-portal-login-desc">
            Access your unified client dashboard for Google Review Manager and Digital Business Card.
          </p>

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
                type="email"
                name="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="owner@restaurant.com"
                autoComplete="username"
                disabled={isSigningIn}
              />
              <span className="field-hint">
                Multi-tenant accounts require email. Single-location owners can leave blank.
              </span>
            </div>

            <div className="vajra-portal-field">
              <label htmlFor="portal-password">Password</label>
              <input
                id="portal-password"
                type="password"
                name="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
                autoComplete="current-password"
                required
                disabled={isSigningIn}
              />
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

          <div className="vajra-portal-security-footer">
            <span>🔒 256-Bit TLS • Role Guarded • Factual Analytics</span>
          </div>
        </div>
      </div>
    );
  }

  return children;
}

export default PortalAuthGate;
