import { useEffect, useRef } from 'react';

/**
 * Reusable Cloudflare Turnstile challenge widget.
 * Mounts only when `siteKey` is provided and never persists tokens outside memory.
 */
export function TurnstileChallenge({ siteKey, resetNonce = 0, onToken, onError }) {
  const containerRef = useRef(null);
  const widgetIdRef = useRef(null);
  const onTokenRef = useRef(onToken);
  const onErrorRef = useRef(onError);

  onTokenRef.current = onToken;
  onErrorRef.current = onError;

  useEffect(() => {
    if (!siteKey || !containerRef.current) return undefined;

    let cancelled = false;
    let pollTimer = null;

    const mountWidget = () => {
      if (cancelled || !containerRef.current || !window.turnstile) return false;
      if (widgetIdRef.current !== null) {
        try {
          window.turnstile.remove(widgetIdRef.current);
        } catch {
          // ignore cleanup failure
        }
        widgetIdRef.current = null;
      }
      widgetIdRef.current = window.turnstile.render(containerRef.current, {
        sitekey: siteKey,
        theme: 'auto',
        callback: (token) => {
          onTokenRef.current?.(token || '');
        },
        'expired-callback': () => {
          onTokenRef.current?.('');
          onErrorRef.current?.('Security verification expired. Please complete the challenge again.');
        },
        'error-callback': () => {
          onTokenRef.current?.('');
          onErrorRef.current?.('Security verification failed to load. Please retry.');
        },
      });
      return true;
    };

    if (!mountWidget()) {
      let attempts = 0;
      pollTimer = setInterval(() => {
        attempts += 1;
        if (mountWidget() || attempts >= 50) {
          clearInterval(pollTimer);
          pollTimer = null;
          if (!window.turnstile && attempts >= 50 && !cancelled) {
            onErrorRef.current?.('Security verification script is unavailable. Please refresh and try again.');
          }
        }
      }, 100);
    }

    return () => {
      cancelled = true;
      if (pollTimer) clearInterval(pollTimer);
      if (widgetIdRef.current !== null && window.turnstile) {
        try {
          window.turnstile.remove(widgetIdRef.current);
        } catch {
          // ignore cleanup failure
        }
        widgetIdRef.current = null;
      }
    };
  }, [siteKey]);

  useEffect(() => {
    if (resetNonce > 0 && widgetIdRef.current !== null && window.turnstile) {
      onTokenRef.current?.('');
      try {
        window.turnstile.reset(widgetIdRef.current);
      } catch {
        // ignore reset failure
      }
    }
  }, [resetNonce]);

  if (!siteKey) return null;

  return (
    <div style={{ margin: '0.5rem 0' }}>
      <div
        ref={containerRef}
        className="vajra-turnstile-container"
        style={{ minHeight: '65px', display: 'flex', justifyContent: 'center' }}
      />
    </div>
  );
}
