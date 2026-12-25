/**
 * Parse a backend login error response to determine whether a Cloudflare Turnstile
 * security challenge is required and extract its site key and error reason.
 */
export function parseChallengeResponse(res, errorBody, fallbackSiteKey = '') {
  const detail = typeof errorBody?.detail === 'string' ? errorBody.detail : '';
  const headerRequired = res?.headers?.get?.('X-Challenge-Required') === 'true';
  const isChallenge =
    res?.status === 403 &&
    (headerRequired ||
      detail === 'Security verification required.' ||
      detail.includes('Security verification'));

  if (!isChallenge) {
    return { isChallenge: false, siteKey: '', challengeError: '', message: detail };
  }

  const headerSiteKey = (res?.headers?.get?.('X-Challenge-Site-Key') || '').trim();
  const resolvedSiteKey = headerSiteKey || (fallbackSiteKey || '').trim();
  const challengeError = (res?.headers?.get?.('X-Challenge-Error') || '').trim();

  if (!resolvedSiteKey) {
    return {
      isChallenge: false,
      siteKey: '',
      challengeError: 'missing_site_key',
      message: 'Security verification configuration is missing. Please contact support.',
    };
  }

  return {
    isChallenge: true,
    siteKey: resolvedSiteKey,
    challengeError,
    message: detail || 'Security verification required. Please complete the verification below.',
  };
}
