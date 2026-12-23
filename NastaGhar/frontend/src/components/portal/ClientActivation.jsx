import { useEffect, useState } from 'react';
import { apiFetch } from '../../lib/api';

// In-memory per-pathname token cache so React StrictMode remounts or history.replaceState
// never lose an already-captured activation token while keeping it off disk/URL history.
const inMemoryTokenCache = new Map();

function extractTokenFromLocation() {
  if (typeof window === 'undefined') return '';
  const params = new URLSearchParams(window.location.search);
  const rawHash = window.location.hash.replace(/^#/, '');
  const hashParams = new URLSearchParams(rawHash);
  const extracted = params.get('token') || hashParams.get('token') || '';
  if (extracted) {
    inMemoryTokenCache.set(window.location.pathname, extracted);
    return extracted;
  }
  return inMemoryTokenCache.get(window.location.pathname) || '';
}

// Capture synchronously at module evaluation before any effect can strip the URL fragment.
extractTokenFromLocation();

export function ClientActivation({ slug, mode = 'activate' }) {
  const [token, setToken] = useState(() => extractTokenFromLocation());

  useEffect(() => {
    const syncToken = () => {
      const next = extractTokenFromLocation();
      if (next) {
        setToken(next);
        setError('');
      }
      if (window.location.search || window.location.hash) {
        window.history.replaceState({}, '', window.location.pathname);
      }
    };
    syncToken();
    let meta = document.querySelector('meta[name="referrer"]');
    if (!meta) {
      meta = document.createElement('meta');
      meta.setAttribute('name', 'referrer');
      document.head.appendChild(meta);
    }
    meta.setAttribute('content', 'no-referrer');
    window.addEventListener('hashchange', syncToken);
    return () => window.removeEventListener('hashchange', syncToken);
  }, []);

  const [branding, setBranding] = useState(null);
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(() =>
    !token
      ? 'Missing activation token. Please open the full activation link from your welcome email.'
      : ''
  );
  const [doneMessage, setDoneMessage] = useState('');

  useEffect(() => {
    if (!slug || slug === 'default_business') return;
    apiFetch(`/api/auth/tenant-branding/${encodeURIComponent(slug)}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data) setBranding(data);
      })
      .catch(() => {});
  }, [slug]);

  useEffect(() => {
    if (mode !== 'verify-email' || !token) return;
    setBusy(true);
    apiFetch('/api/auth/email-change/confirm', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token }),
    })
      .then(async (res) => {
        if (!res.ok) {
          const d = await res.json().catch(() => ({}));
          throw new Error(d.detail || 'Invalid or expired email verification link.');
        }
        setDoneMessage('Your registered business email address has been updated. Please sign in with your new email.');
      })
      .catch((err) => setError(err.message || 'Verification failed.'))
      .finally(() => setBusy(false));
  }, [mode, token]);

  const handleActivate = async (e) => {
    e.preventDefault();
    setError('');
    if (!token) {
      setError('Missing activation token. Open the activation link from your welcome email.');
      return;
    }
    if (password.trim().length < 12 || password.length > 256) {
      setError('Password must be 12 to 256 characters.');
      return;
    }
    if (password !== confirm) {
      setError('Passwords do not match.');
      return;
    }

    setBusy(true);
    try {
      const res = await apiFetch('/api/auth/activate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          token,
          new_password: password,
          tenant_slug: slug !== 'default_business' ? slug : undefined,
        }),
      });
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        setError(d.detail || 'Activation failed. The link may have expired or already been used.');
        return;
      }
      inMemoryTokenCache.delete(window.location.pathname);
      setDoneMessage('Account activated! Redirecting to your business login...');
      setTimeout(() => {
        window.location.assign(`/b/${encodeURIComponent(slug || 'default_business')}/login`);
      }, 1500);
    } catch {
      setError('Unable to reach activation service. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  const loginHref = `/b/${encodeURIComponent(slug || 'default_business')}/login`;

  return (
    <div className="vajra-portal-login-viewport">
      <div className="vajra-portal-login-card">
        <div className="vajra-portal-brand-badge">
          {branding?.logo_url ? (
            <img src={branding.logo_url} alt={branding.business_name} style={{ width: 28, height: 28, borderRadius: 6, objectFit: 'cover' }} />
          ) : (
            <img src="/vajra-icon.png?v=2" alt="VAJRA AI" style={{ width: 28, height: 28, objectFit: 'contain', display: 'block' }} />
          )}
          <span className="vajra-brand-name">{branding?.business_name || 'VAJRA Client Portal'}</span>
          <span className="vajra-brand-pill">Powered by VAJRA Techworks</span>
        </div>

        <h1 className="vajra-portal-login-heading">
          {mode === 'verify-email' ? 'Verify New Email' : 'Activate Your Business Account'}
        </h1>

        {error && (
          <div className="vajra-portal-login-alert" role="alert">
            <span className="alert-icon">⚠️</span>
            <span className="alert-text">{error}</span>
          </div>
        )}

        {doneMessage ? (
          <div style={{ display: 'grid', gap: '1rem' }}>
            <p role="status" style={{ color: '#047857', fontWeight: 600 }}>{doneMessage}</p>
            <a className="vajra-portal-submit-btn" href={loginHref} style={{ textAlign: 'center', textDecoration: 'none' }}>
              Continue to Business Login
            </a>
          </div>
        ) : mode === 'activate' ? (
          <form onSubmit={handleActivate} className="vajra-portal-login-form">
            <div className="vajra-portal-field">
              <label htmlFor="act-password">Create Password (min 12 characters)</label>
              <div style={{ display: 'flex', gap: '0.5rem' }}>
                <input
                  id="act-password"
                  type={showPw ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  minLength={12}
                  maxLength={256}
                  autoComplete="new-password"
                  required
                  disabled={busy}
                  style={{ flex: 1 }}
                />
                <button type="button" onClick={() => setShowPw((v) => !v)} className="advanced-toggle-btn">
                  {showPw ? 'Hide' : 'Show'}
                </button>
              </div>
              <span className="field-hint">
                Checklist: 12–256 characters, avoid common passwords, keep private.
              </span>
            </div>

            <div className="vajra-portal-field">
              <label htmlFor="act-confirm">Confirm Password</label>
              <input
                id="act-confirm"
                type={showPw ? 'text' : 'password'}
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                minLength={12}
                maxLength={256}
                autoComplete="new-password"
                required
                disabled={busy}
              />
            </div>

            <button type="submit" className="vajra-portal-submit-btn" disabled={busy || !token}>
              {busy ? 'Activating...' : 'Activate Account & Set Password'}
            </button>
          </form>
        ) : (
          <p role="status">Verifying your email address...</p>
        )}

        <p style={{ marginTop: '1rem', fontSize: '0.8rem', color: '#64748b', textAlign: 'center' }}>
          Need help? Contact <a href="mailto:vajra.techworks@gmail.com">vajra.techworks@gmail.com</a>
        </p>
      </div>
    </div>
  );
}
