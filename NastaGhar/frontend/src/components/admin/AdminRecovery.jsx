import { useEffect, useState } from 'react';
import { apiFetch } from '../../lib/api';

export default function AdminRecovery({ onClose }) {
  const [challenge, setChallenge] = useState('');
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);

  useEffect(() => {
    if (!retry) return;
    const timer = setTimeout(() => setRetry(retry - 1), 1000);
    return () => clearTimeout(timer);
  }, [retry]);

  async function submit(form) {
    if (busy) return;
    const reset = Boolean(form);
    setError('');
    const payload = {};
    if (reset) {
      const data = new FormData(form);
      if (data.get('password') !== data.get('confirm')) {
        setError('Passwords do not match.');
        return;
      }
      payload.challenge_id = challenge;
      payload.otp = data.get('otp');
      payload.new_password = data.get('password');
    }

    setBusy(true);
    try {
      const res = await apiFetch('/api/auth/admin/recovery/' + (reset ? 'reset' : 'request'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
        cache: 'no-store',
      });
      if (res.status === 429) {
        const seconds = Number(res.headers.get('Retry-After')) || 60;
        if (!reset) setRetry(seconds);
        setError('Too many requests. Try again in ' + seconds + ' seconds.');
      } else if (res.status === 400) {
        setError(
          reset
            ? 'Invalid or expired code. Request a new code after five failed attempts.'
            : 'Invalid recovery request. Please check your connection and try again.'
        );
      } else if (res.status === 403) {
        setError('Secure HTTPS connection and authorized origin are required.');
      } else if (res.status === 422) {
        setError(
          reset
            ? 'Enter six digits and a password of 12 to 256 characters.'
            : 'Invalid recovery request.'
        );
      } else if (res.status === 503 || res.status >= 500) {
        setError(
          reset
            ? 'Password recovery service is temporarily unavailable. Please try again later.'
            : 'Password recovery is unavailable or email delivery failed. Please try again later.'
        );
      } else if (!res.ok) {
        setError('Password recovery is unavailable. Please try again later.');
      } else if (reset) {
        form.reset();
        setDone(true);
      } else {
        const data = await res.json();
        if (!data.challenge_id) throw new Error();
        setChallenge(data.challenge_id);
        setRetry(60);
      }
    } catch {
      setError('Could not confirm the request. Check your connection and try again.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="admin-login-form">
      {done ? <p role="status">Password updated. All sessions have ended. Sign in again.</p> : (
        <>
          <p className="admin-login-subtitle" role="status">
            {challenge ? 'Check the registered Super Admin inbox. The latest code expires in five minutes.'
              : 'Send a reset code to the registered Super Admin inbox.'}
          </p>
          {error && <div className="admin-alert admin-alert-danger" role="alert">{error}</div>}
          {challenge && (
            <form key={challenge} className="admin-login-form" onSubmit={e => {
              e.preventDefault();
              submit(e.currentTarget);
            }}>
              <label className="admin-form-group">
                <span className="admin-label-text">Six-digit code</span>
                <input className="admin-input" name="otp" inputMode="numeric" pattern="[0-9]{6}"
                  maxLength={6} autoComplete="one-time-code" required />
              </label>
              {['password', 'confirm'].map(name => (
                <label className="admin-form-group" key={name}>
                  <span className="admin-label-text">{name === 'password' ? 'New password' : 'Confirm password'}</span>
                  <input type="password" name={name} className="admin-input" autoComplete="new-password"
                    placeholder="At least 12 characters" minLength={12} maxLength={256} required />
                </label>
              ))}
              <button type="submit" className="vajra-btn vajra-btn-primary" disabled={busy}>Reset password</button>
            </form>
          )}
          <button type="button" className="vajra-btn vajra-btn-secondary" disabled={busy || retry > 0}
            onClick={() => submit(null)}>
            {retry ? 'Send again in ' + retry + 's' : challenge ? 'Resend code' : 'Send reset code'}
          </button>
        </>
      )}
      <button type="button" className="vajra-btn vajra-btn-secondary" disabled={busy} onClick={onClose}>
        Back to sign in
      </button>
    </div>
  );
}
