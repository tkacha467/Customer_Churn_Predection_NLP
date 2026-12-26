/**
 * Helpers for parsing backend Turnstile challenge responses and auth errors
 * without storing or logging sensitive tokens.
 */

export function parseChallengeResponse(res, data = {}, envSiteKey = '') {
  const detail = typeof data?.detail === 'string' ? data.detail : '';
  const headerRequired = res?.headers?.get?.('X-Challenge-Required') === 'true';
  const isChallenge =
    res?.status === 403 &&
    (headerRequired ||
      detail === 'Security verification required.' ||
      detail.includes('Security verification'));

  if (!isChallenge) {
    return {
      isChallenge: false,
      siteKey: '',
      challengeError: '',
      message: '',
    };
  }

  const headerSiteKey = res?.headers?.get?.('X-Challenge-Site-Key')?.trim() || '';
  const fallbackSiteKey = typeof envSiteKey === 'string' ? envSiteKey.trim() : '';
  const siteKey = headerSiteKey || fallbackSiteKey;
  const challengeError = res?.headers?.get?.('X-Challenge-Error')?.trim() || '';

  if (!siteKey) {
    return {
      isChallenge: true,
      siteKey: '',
      challengeError,
      message: 'Security verification configuration is missing. Please contact support.',
    };
  }

  const defaultMsg = challengeError
    ? 'Security verification failed or expired. Please complete the challenge again.'
    : 'Security verification required. Please complete the security check below.';

  return {
    isChallenge: true,
    siteKey,
    challengeError,
    message: detail || defaultMsg,
  };
}

export function formatAuthErrorResponse(res, data = {}, fallback = 'Sign-in failed. Please verify your credentials.') {
  const detail = typeof data?.detail === 'string' ? data.detail.trim() : '';
  if (detail) return detail;

  if (res?.status === 429) {
    return 'Too many sign-in attempts. Please wait before trying again.';
  }
  if (res?.status === 503) {
    return 'Authentication service temporarily unavailable. Please try again shortly.';
  }
  return fallback;
}
