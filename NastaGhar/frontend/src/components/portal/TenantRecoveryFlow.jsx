import { useEffect, useState } from 'react';
import { apiFetch } from '../../lib/api';

const OTP_TTL_MS = 5 * 60 * 1000;

export function TenantRecoveryFlow({
  initialBusinessId = 'default_business',
  initialEmail = '',
  onBackToSignIn,
  onResetSuccess,
}) {
  const [step, setStep] = useState('request'); // 'request' | 'verify' | 'reset'
  const [email, setEmail] = useState(initialEmail);
  const [tenantSlug, setTenantSlug] = useState(
    initialBusinessId && initialBusinessId !== 'default_business' ? initialBusinessId : ''
  );
  const [otp, setOtp] = useState('');
  const [resetToken, setResetToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showNewPw, setShowNewPw] = useState(false);
  const [showConfirmPw, setShowConfirmPw] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [resendCooldown, setResendCooldown] = useState(0);
  const [otpExpiresAt, setOtpExpiresAt] = useState(0);
  const [otpRemainingSec, setOtpRemainingSec] = useState(0);

  useEffect(() => {
    if (resendCooldown <= 0) return;
    const t = setTimeout(() => setResendCooldown((c) => Math.max(0, c - 1)), 1000);
    return () => clearTimeout(t);
  }, [resendCooldown]);

  useEffect(() => {
    if (step !== 'verify' || !otpExpiresAt) return;
    const update = () => {
      const rem = Math.max(0, Math.ceil((otpExpiresAt - Date.now()) / 1000));
      setOtpRemainingSec(rem);
    };
    update();
    const interval = setInterval(update, 1000);
    return () => clearInterval(interval);
  }, [step, otpExpiresAt]);

  const resolvedSlug = (tenantSlug || initialBusinessId || 'default_business').trim();

  const handleRequestOtp = async (e) => {
    if (e) e.preventDefault();
    setError('');
    setInfo('');
    if (!email.trim()) {
      setError('Please enter your registered email address.');
      return;
    }
    setBusy(true);
    try {
      const res = await apiFetch('/api/auth/tenant/recovery/request', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tenant_slug: resolvedSlug, email: email.trim() }),
      });
      if (res.status === 429) {
        const sec = Number(res.headers.get('Retry-After')) || 60;
        setResendCooldown(sec);
        setError(`Too many requests. Please wait ${sec} seconds.`);
        return;
      }
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setError(data.detail || 'Password recovery is temporarily unavailable.');
        return;
      }
      setInfo(
        data.message ||
          'If the email address is registered with your business account, a password recovery code will be sent to your inbox.'
      );
      setOtp('');
      setStep('verify');
      setResendCooldown(60);
      setOtpExpiresAt(Date.now() + OTP_TTL_MS);
    } catch {
      setError('Could not reach recovery service. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyOtp = async (e) => {
    e.preventDefault();
    setError('');
    const cleanOtp = otp.trim();
    if (!/^\d{6}$/.test(cleanOtp)) {
      setError('Enter a valid six-digit verification code.');
      return;
    }
    setBusy(true);
    try {
      const res = await apiFetch('/api/auth/tenant/recovery/verify', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          tenant_slug: resolvedSlug,
          email: email.trim(),
          otp: cleanOtp,
        }),
      });
      if (res.status === 429) {
        const sec = Number(res.headers.get('Retry-After')) || 60;
        setError(`Too many attempts. Please wait ${sec} seconds.`);
        return;
      }
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.reset_token) {
        setError(data.detail || 'Invalid or expired recovery code.');
        return;
      }
      setResetToken(data.reset_token);
      setInfo('Code verified. Create a new password for your business account.');
      setStep('reset');
    } catch {
      setError('Could not verify code. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  const handleResetPassword = async (e) => {
    e.preventDefault();
    setError('');
    if (newPassword.length < 12) {
      setError('Password must be at least 12 characters long.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }
    setBusy(true);
    try {
      const res = await apiFetch('/api/auth/tenant/recovery/reset', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          tenant_slug: resolvedSlug,
          email: email.trim(),
          reset_token: resetToken,
          new_password: newPassword,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setError(data.detail || 'Could not reset password. Please request a new code.');
        return;
      }
      if (onResetSuccess) {
        onResetSuccess('Password reset successfully. Please sign in with your new password.');
      }
    } catch {
      setError('Could not reset password. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  const formatCountdown = (sec) => {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  };

  return (
    <div className="vajra-portal-login-form">
      {error && (
        <div className="vajra-portal-login-alert" role="alert">
          <span className="alert-icon">⚠️</span>
          <span className="alert-text">{error}</span>
        </div>
      )}
      {info && (
        <div
          role="status"
          style={{
            padding: '0.75rem 0.9rem',
            borderRadius: '10px',
            background: '#ecfdf5',
            border: '1px solid #a7f3d0',
            color: '#065f46',
            fontSize: '0.85rem',
            lineHeight: 1.45,
          }}
        >
          {info}
        </div>
      )}

      {step === 'request' && (
        <form onSubmit={handleRequestOtp} className="vajra-portal-login-form">
          <div className="vajra-portal-field">
            <label htmlFor="rec-email">Registered Email</label>
            <input
              id="rec-email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="owner@business.com"
              disabled={busy}
            />
          </div>
          {(!initialBusinessId || initialBusinessId === 'default_business') && (
            <div className="vajra-portal-field">
              <label htmlFor="rec-tenant">Business / Branch Identifier (Optional)</label>
              <input
                id="rec-tenant"
                type="text"
                value={tenantSlug}
                onChange={(e) => setTenantSlug(e.target.value)}
                placeholder="e.g. nasta-ghar or cafe-alpha"
                disabled={busy}
              />
            </div>
          )}
          <button type="submit" className="vajra-portal-submit-btn" disabled={busy}>
            {busy ? 'Sending Code...' : 'Send Recovery Code'}
          </button>
        </form>
      )}

      {step === 'verify' && (
        <form onSubmit={handleVerifyOtp} className="vajra-portal-login-form">
          <div className="vajra-portal-field">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <label htmlFor="rec-otp">Six-Digit Verification Code</label>
              <span
                style={{
                  fontSize: '0.78rem',
                  fontWeight: 600,
                  color: otpRemainingSec > 60 ? '#0f5132' : '#b45309',
                }}
              >
                {otpRemainingSec > 0 ? `Expires in ${formatCountdown(otpRemainingSec)}` : 'Code expired'}
              </span>
            </div>
            <input
              id="rec-otp"
              inputMode="numeric"
              pattern="[0-9]{6}"
              maxLength={6}
              autoComplete="one-time-code"
              required
              placeholder="000000"
              value={otp}
              onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
              disabled={busy}
            />
          </div>
          <button
            type="submit"
            className="vajra-portal-submit-btn"
            disabled={busy || otpRemainingSec === 0}
          >
            {busy ? 'Verifying...' : 'Verify Code'}
          </button>
          <button
            type="button"
            className="advanced-toggle-btn"
            disabled={busy || resendCooldown > 0}
            onClick={() => handleRequestOtp(null)}
          >
            {resendCooldown > 0 ? `Resend code in ${resendCooldown}s` : 'Resend code'}
          </button>
        </form>
      )}

      {step === 'reset' && (
        <form onSubmit={handleResetPassword} className="vajra-portal-login-form">
          <div className="vajra-portal-field">
            <label htmlFor="rec-new-pw">New Password (min 12 characters)</label>
            <div style={{ display: 'flex', gap: '0.5rem' }}>
              <input
                id="rec-new-pw"
                type={showNewPw ? 'text' : 'password'}
                minLength={12}
                maxLength={256}
                autoComplete="new-password"
                required
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                disabled={busy}
                style={{ flex: 1 }}
              />
              <button
                type="button"
                className="advanced-toggle-btn"
                onClick={() => setShowNewPw((v) => !v)}
              >
                {showNewPw ? 'Hide' : 'Show'}
              </button>
            </div>
          </div>
          <div className="vajra-portal-field">
            <label htmlFor="rec-confirm-pw">Confirm New Password</label>
            <div style={{ display: 'flex', gap: '0.5rem' }}>
              <input
                id="rec-confirm-pw"
                type={showConfirmPw ? 'text' : 'password'}
                minLength={12}
                maxLength={256}
                autoComplete="new-password"
                required
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                disabled={busy}
                style={{ flex: 1 }}
              />
              <button
                type="button"
                className="advanced-toggle-btn"
                onClick={() => setShowConfirmPw((v) => !v)}
              >
                {showConfirmPw ? 'Hide' : 'Show'}
              </button>
            </div>
          </div>
          <button type="submit" className="vajra-portal-submit-btn" disabled={busy}>
            {busy ? 'Updating Password...' : 'Reset Password'}
          </button>
        </form>
      )}

      <button type="button" className="advanced-toggle-btn" disabled={busy} onClick={onBackToSignIn}>
        Back to Sign In
      </button>
    </div>
  );
}

export default TenantRecoveryFlow;
