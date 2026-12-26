import test from 'node:test';
import assert from 'node:assert/strict';
import { formatAuthErrorResponse, parseChallengeResponse } from './turnstileChallenge.js';

function makeRes(status, headers = {}) {
  const map = new Map(Object.entries(headers).map(([k, v]) => [k.toLowerCase(), v]));
  return {
    status,
    headers: {
      get(name) {
        return map.get(String(name).toLowerCase()) ?? null;
      },
    },
  };
}

test('parseChallengeResponse detects 403 X-Challenge-Required with site key', () => {
  const res = makeRes(403, {
    'X-Challenge-Required': 'true',
    'X-Challenge-Site-Key': '1x00000000000000000000AA',
  });
  const parsed = parseChallengeResponse(res, { detail: 'Security verification required.' });
  assert.equal(parsed.isChallenge, true);
  assert.equal(parsed.siteKey, '1x00000000000000000000AA');
  assert.equal(parsed.challengeError, '');
  assert.equal(parsed.message, 'Security verification required.');
});

test('parseChallengeResponse detects X-Challenge-Error on invalid/expired/reused token', () => {
  const res = makeRes(403, {
    'X-Challenge-Required': 'true',
    'X-Challenge-Site-Key': '1x00000000000000000000AA',
    'X-Challenge-Error': 'timeout-or-duplicate',
  });
  const parsed = parseChallengeResponse(res, {
    detail: 'Security verification failed or expired. Please complete the challenge again.',
  });
  assert.equal(parsed.isChallenge, true);
  assert.equal(parsed.challengeError, 'timeout-or-duplicate');
  assert.match(parsed.message, /failed or expired/i);
});

test('parseChallengeResponse does not misclassify non-challenge 403 responses', () => {
  const res = makeRes(403, {});
  const parsed = parseChallengeResponse(res, { detail: 'No business access assigned to this account' });
  assert.equal(parsed.isChallenge, false);
  assert.equal(parsed.siteKey, '');
});

test('parseChallengeResponse flags missing site key cleanly', () => {
  const res = makeRes(403, { 'X-Challenge-Required': 'true' });
  const parsed = parseChallengeResponse(res, { detail: 'Security verification required.' }, '');
  assert.equal(parsed.isChallenge, true);
  assert.equal(parsed.siteKey, '');
  assert.match(parsed.message, /configuration is missing/i);
});

test('formatAuthErrorResponse handles 429 and 503 fallbacks', () => {
  assert.equal(
    formatAuthErrorResponse(makeRes(429), { detail: 'Too many sign-in attempts for this account. Please wait 30 seconds.' }),
    'Too many sign-in attempts for this account. Please wait 30 seconds.'
  );
  assert.match(formatAuthErrorResponse(makeRes(429), {}), /Too many sign-in attempts/i);
  assert.match(formatAuthErrorResponse(makeRes(503), {}), /temporarily unavailable/i);
});
