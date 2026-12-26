import { useEffect, useRef, useState } from 'react';

const TURNSTILE_POLL_INTERVAL_MS = 100;
const TURNSTILE_LOAD_TIMEOUT_MS = 8000;

export function TurnstileChallenge({
  required = false,
  siteKey = '',
  action = 'login',
  resetNonce = 0,
  disabled = false,
  onTokenChange,
  onError,
  id = 'turnstile-widget-container',
}) {
  const containerRef = useRef(null);
  const widgetIdRef = useRef(null);
  const mountedResetNonceRef = useRef(resetNonce);
  const onTokenChangeRef = useRef(onTokenChange);
  const onErrorRef = useRef(onError);
  const [widgetLoadError, setWidgetLoadError] = useState('');
  const [retryCounter, setRetryCounter] = useState(0);

  useEffect(() => {
    onTokenChangeRef.current = onTokenChange;
  }, [onTokenChange]);

  useEffect(() => {
    onErrorRef.current = onError;
  }, [onError]);

  useEffect(() => {
    if (!required || !siteKey) {
      if (widgetIdRef.current !== null && window.turnstile?.remove) {
        try {
          window.turnstile.remove(widgetIdRef.current);
        } catch {
          // ignore cleanup failures
        }
        widgetIdRef.current = null;
      }
      setWidgetLoadError('');
      return undefined;
    }

    let cancelled = false;
    let pollTimer = null;
    const startedAt = Date.now();

    const removeWidget = () => {
      if (widgetIdRef.current !== null && window.turnstile?.remove) {
        try {
          window.turnstile.remove(widgetIdRef.current);
        } catch {
          // ignore cleanup failures
        }
        widgetIdRef.current = null;
      }
    };

    const mountWidget = () => {
      if (cancelled || !containerRef.current || !window.turnstile) return false;
      removeWidget();
      setWidgetLoadError('');
      try {
        widgetIdRef.current = window.turnstile.render(containerRef.current, {
          sitekey: siteKey,
          action,
          theme: 'light',
          callback: (token) => {
            if (cancelled) return;
            setWidgetLoadError('');
            onTokenChangeRef.current?.(typeof token === 'string' ? token : '');
          },
          'expired-callback': () => {
            if (cancelled) return;
            onTokenChangeRef.current?.('');
            onErrorRef.current?.('Security verification expired. Please complete it again.');
          },
          'timeout-callback': () => {
            if (cancelled) return;
            onTokenChangeRef.current?.('');
            onErrorRef.current?.('Security verification timed out. Please complete it again.');
          },
          'error-callback': () => {
            if (cancelled) return;
            onTokenChangeRef.current?.('');
            onErrorRef.current?.('Security verification failed. Please retry the check.');
          },
        });
        mountedResetNonceRef.current = resetNonce;
        return true;
      } catch {
        const msg = 'Unable to initialize security verification. Please retry.';
        setWidgetLoadError(msg);
        onTokenChangeRef.current?.('');
        onErrorRef.current?.(msg);
        return true;
      }
    };

    if (!mountWidget()) {
      pollTimer = window.setInterval(() => {
        if (cancelled) {
          window.clearInterval(pollTimer);
          return;
        }
        if (window.turnstile) {
          window.clearInterval(pollTimer);
          mountWidget();
          return;
        }
        if (Date.now() - startedAt >= TURNSTILE_LOAD_TIMEOUT_MS) {
          window.clearInterval(pollTimer);
          const msg = 'Security verification widget could not load. Please check your connection and retry.';
          setWidgetLoadError(msg);
          onTokenChangeRef.current?.('');
          onErrorRef.current?.(msg);
        }
      }, TURNSTILE_POLL_INTERVAL_MS);
    }

    return () => {
      cancelled = true;
      if (pollTimer !== null) {
        window.clearInterval(pollTimer);
      }
      removeWidget();
    };
  }, [required, siteKey, action, retryCounter]);

  useEffect(() => {
    if (!required) {
      mountedResetNonceRef.current = resetNonce;
      return;
    }
    if (resetNonce <= 0 || resetNonce === mountedResetNonceRef.current) return;
    mountedResetNonceRef.current = resetNonce;
    onTokenChangeRef.current?.('');
    if (widgetIdRef.current !== null && window.turnstile?.reset) {
      try {
        window.turnstile.reset(widgetIdRef.current);
      } catch {
        setRetryCounter((c) => c + 1);
      }
    }
  }, [required, resetNonce]);

  if (!required || !siteKey) {
    return null;
  }

  return (
    <div
      style={{
        background: '#F8FAF9',
        border: '1px solid #DCE5DD',
        borderRadius: '10px',
        padding: '0.75rem',
        display: 'flex',
        flexDirection: 'column',
        gap: '0.5rem',
        opacity: disabled ? 0.7 : 1,
      }}
    >
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '0.5rem',
          fontSize: '0.82rem',
          fontWeight: 600,
          color: '#174D3A',
        }}
      >
        <span>🛡️ Security Verification Required</span>
      </div>
      <div
        ref={containerRef}
        id={id}
        style={{
          minHeight: '65px',
          maxWidth: '100%',
          overflowX: 'auto',
        }}
      />
      {widgetLoadError && (
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '0.5rem',
            fontSize: '0.78rem',
            color: '#991b1b',
          }}
        >
          <span>{widgetLoadError}</span>
          <button
            type="button"
            disabled={disabled}
            onClick={() => {
              setWidgetLoadError('');
              setRetryCounter((c) => c + 1);
            }}
            style={{
              background: 'none',
              border: '1px solid #cbd5e1',
              borderRadius: '6px',
              padding: '0.25rem 0.5rem',
              fontSize: '0.75rem',
              cursor: disabled ? 'not-allowed' : 'pointer',
              color: '#1e293b',
              flexShrink: 0,
            }}
          >
            Retry
          </button>
        </div>
      )}
    </div>
  );
}

export default TurnstileChallenge;
