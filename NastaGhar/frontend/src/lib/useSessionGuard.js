import { useCallback, useEffect, useRef, useState } from 'react';
import { apiFetch } from './api';

const CHANNEL_NAME = 'vajra_auth_sync';
const STORAGE_SYNC_KEY = 'vajra_auth_sync_event';
const ACTIVITY_THROTTLE_MS = 30_000;
const WALL_CLOCK_CHECK_MS = 5_000;

/**
 * Authoritative client-side session guard:
 * - Tracks genuine user interactions (keyboard, pointer/mouse, touch, scroll)
 * - Throttles activity heartbeats to POST /api/auth/activity
 * - Enforces wall-clock deadlines (survives laptop sleep/tab throttling)
 * - Re-validates server session on visibilitychange, focus, and pageshow (bfcache)
 * - Synchronizes warning extension and logout across open browser tabs
 */
export function useSessionGuard({
  scope = 'owner',
  isAuthenticated = false,
  sessionPolicy = null,
  onValidateServerSession,
  onSessionExpired,
}) {
  const [showWarning, setShowWarning] = useState(false);
  const [remainingSeconds, setRemainingSeconds] = useState(0);
  const [isExtending, setIsExtending] = useState(false);
  const [warningError, setWarningError] = useState('');

  const inactivityExpiresAtRef = useRef(0);
  const absoluteExpiresAtRef = useRef(0);
  const warningSecondsRef = useRef(60);
  const serverOffsetMsRef = useRef(0);
  const lastHeartbeatSentAtRef = useRef(0);
  const expiredTriggeredRef = useRef(false);
  const channelRef = useRef(null);

  const applySessionDeadlines = useCallback((policy) => {
    if (!policy) return;
    const nowMs = Date.now();
    if (typeof policy.server_time === 'number' && policy.server_time > 0) {
      serverOffsetMsRef.current = policy.server_time * 1000 - nowMs;
    }
    if (typeof policy.inactivity_expires_at === 'number') {
      inactivityExpiresAtRef.current = policy.inactivity_expires_at * 1000;
    }
    if (typeof policy.absolute_expires_at === 'number') {
      absoluteExpiresAtRef.current = policy.absolute_expires_at * 1000;
    }
    if (typeof policy.warning_seconds === 'number') {
      warningSecondsRef.current = policy.warning_seconds;
    }
    expiredTriggeredRef.current = false;
    setWarningError('');
  }, []);

  useEffect(() => {
    if (isAuthenticated && sessionPolicy) {
      applySessionDeadlines(sessionPolicy);
    } else if (!isAuthenticated) {
      inactivityExpiresAtRef.current = 0;
      absoluteExpiresAtRef.current = 0;
      setShowWarning(false);
      setRemainingSeconds(0);
      setWarningError('');
    }
  }, [isAuthenticated, sessionPolicy, applySessionDeadlines]);

  const broadcastSync = useCallback(
    (type, extra = {}) => {
      const payload = { scope, type, ts: Date.now(), ...extra };
      try {
        channelRef.current?.postMessage(payload);
      } catch {
        // Ignore BroadcastChannel errors
      }
      try {
        localStorage.setItem(STORAGE_SYNC_KEY, JSON.stringify(payload));
        localStorage.removeItem(STORAGE_SYNC_KEY);
      } catch {
        // Ignore storage errors
      }
    },
    [scope]
  );

  const triggerExpiration = useCallback(
    (broadcast = true) => {
      if (expiredTriggeredRef.current) return;
      expiredTriggeredRef.current = true;
      setShowWarning(false);
      setRemainingSeconds(0);
      if (broadcast) {
        broadcastSync('LOGOUT');
      }
      if (onSessionExpired) {
        onSessionExpired('Your session has expired. Please sign in again.');
      }
    },
    [broadcastSync, onSessionExpired]
  );

  // Cross-tab synchronization listener
  useEffect(() => {
    const handleSyncPayload = (payload) => {
      if (!payload || payload.scope !== scope) return;
      if (payload.type === 'LOGOUT') {
        if (isAuthenticated) {
          triggerExpiration(false);
        }
      } else if (payload.type === 'EXTENDED' && payload.session) {
        applySessionDeadlines(payload.session);
        setShowWarning(false);
      }
    };

    let bc = null;
    if (typeof BroadcastChannel !== 'undefined') {
      try {
        bc = new BroadcastChannel(CHANNEL_NAME);
        channelRef.current = bc;
        bc.onmessage = (event) => handleSyncPayload(event.data);
      } catch {
        bc = null;
      }
    }

    const onStorage = (event) => {
      if (event.key === STORAGE_SYNC_KEY && event.newValue) {
        try {
          handleSyncPayload(JSON.parse(event.newValue));
        } catch {
          // ignore malformed payload
        }
      }
    };
    window.addEventListener('storage', onStorage);

    return () => {
      window.removeEventListener('storage', onStorage);
      if (bc) {
        try {
          bc.close();
        } catch {
          // ignore
        }
      }
      channelRef.current = null;
    };
  }, [scope, isAuthenticated, triggerExpiration, applySessionDeadlines]);

  const checkWallClock = useCallback(() => {
    if (!isAuthenticated || !inactivityExpiresAtRef.current || !absoluteExpiresAtRef.current) return;
    const serverNowMs = Date.now() + serverOffsetMsRef.current;
    const effectiveDeadline = Math.min(inactivityExpiresAtRef.current, absoluteExpiresAtRef.current);
    const remMs = effectiveDeadline - serverNowMs;
    const remSec = Math.max(0, Math.ceil(remMs / 1000));

    if (remMs <= 0) {
      triggerExpiration(true);
      return;
    }

    if (remSec <= warningSecondsRef.current) {
      setRemainingSeconds(remSec);
      setShowWarning(true);
    } else {
      setShowWarning(false);
      setRemainingSeconds(remSec);
    }
  }, [isAuthenticated, triggerExpiration]);

  // Wall-clock interval (ticks every 1s when warning modal is open, else every 5s)
  useEffect(() => {
    if (!isAuthenticated) return;
    checkWallClock();
    const intervalMs = showWarning ? 1000 : WALL_CLOCK_CHECK_MS;
    const timer = setInterval(checkWallClock, intervalMs);
    return () => clearInterval(timer);
  }, [isAuthenticated, showWarning, checkWallClock]);

  // Resume / visibility / focus / bfcache validation
  useEffect(() => {
    if (!isAuthenticated) return;

    const revalidateOnResume = async () => {
      if (document.visibilityState === 'hidden') return;
      checkWallClock();
      if (expiredTriggeredRef.current) return;
      if (onValidateServerSession) {
        const ok = await onValidateServerSession({ silent: true });
        if (!ok) {
          triggerExpiration(true);
        }
      }
    };

    const onVisibility = () => {
      if (document.visibilityState === 'visible') {
        revalidateOnResume();
      }
    };
    const onPageShow = () => {
      revalidateOnResume();
    };
    const onFocus = () => {
      revalidateOnResume();
    };

    document.addEventListener('visibilitychange', onVisibility);
    window.addEventListener('pageshow', onPageShow);
    window.addEventListener('focus', onFocus);
    return () => {
      document.removeEventListener('visibilitychange', onVisibility);
      window.removeEventListener('pageshow', onPageShow);
      window.removeEventListener('focus', onFocus);
    };
  }, [isAuthenticated, checkWallClock, onValidateServerSession, triggerExpiration]);

  // Genuine user activity tracking (throttled)
  useEffect(() => {
    if (!isAuthenticated) return;

    const sendActivityHeartbeat = async () => {
      if (document.visibilityState !== 'visible') return;
      if (showWarning || expiredTriggeredRef.current) return;
      const now = Date.now();
      if (now - lastHeartbeatSentAtRef.current < ACTIVITY_THROTTLE_MS) return;
      lastHeartbeatSentAtRef.current = now;

      try {
        const res = await apiFetch(`/api/auth/activity?scope=${encodeURIComponent(scope)}`, {
          method: 'POST',
        });
        if (res.status === 401) {
          triggerExpiration(true);
          return;
        }
        if (res.ok) {
          const data = await res.json().catch(() => null);
          if (data?.session) {
            applySessionDeadlines(data.session);
          }
        }
      } catch {
        // Network error will be caught by next wall-clock/resume check
      }
    };

    const onUserInteraction = () => {
      sendActivityHeartbeat();
    };

    const events = ['keydown', 'mousedown', 'pointerdown', 'touchstart', 'scroll'];
    events.forEach((evt) => window.addEventListener(evt, onUserInteraction, { passive: true }));
    return () => {
      events.forEach((evt) => window.removeEventListener(evt, onUserInteraction));
    };
  }, [isAuthenticated, scope, showWarning, applySessionDeadlines, triggerExpiration]);

  const staySignedIn = useCallback(async () => {
    if (isExtending) return;
    setIsExtending(true);
    setWarningError('');
    try {
      const res = await apiFetch(`/api/auth/extend?scope=${encodeURIComponent(scope)}`, {
        method: 'POST',
      });
      if (res.status === 401) {
        triggerExpiration(true);
        return;
      }
      if (!res.ok) {
        setWarningError('Could not extend session. Please sign in again.');
        return;
      }
      const data = await res.json().catch(() => null);
      if (data?.session) {
        applySessionDeadlines(data.session);
        setShowWarning(false);
        broadcastSync('EXTENDED', { session: data.session });
      }
    } catch {
      setWarningError('Network error while extending session.');
    } finally {
      setIsExtending(false);
    }
  }, [isExtending, scope, applySessionDeadlines, broadcastSync, triggerExpiration]);

  const notifyLogout = useCallback(() => {
    setShowWarning(false);
    broadcastSync('LOGOUT');
  }, [broadcastSync]);

  return {
    showWarning,
    remainingSeconds,
    isExtending,
    warningError,
    staySignedIn,
    notifyLogout,
    applySessionDeadlines,
  };
}
