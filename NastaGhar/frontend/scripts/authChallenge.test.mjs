import test from 'node:test';
import assert from 'node:assert/strict';
import { parseChallengeResponse } from '../src/components/auth/authChallenge.js';

function makeRes(status, headers = {}) {
  const h = new Headers(headers);
  return { status, headers: h };
}

test('parseChallengeResponse detects 403 X-Challenge-Required with site key', () => {
  const res = makeRes(403, {
    'X-Challenge-Required': 'true',
    'X-Challenge-Site-Key': '1x00000000000000000000AA',
  });
  const out = parseChallengeResponse(res, { detail: 'Security verification required.' });
  assert.equal(out.isChallenge, true);
  assert.equal(out.siteKey, '1x00000000000000000000AA');
});

test('parseChallengeResponse surfaces X-Challenge-Error on rejected/expired tokens', () => {
  const res = makeRes(403, {
    'X-Challenge-Required': 'true',
    'X-Challenge-Site-Key': '1x00000000000000000000AA',
    'X-Challenge-Error': 'challenge_rejected_timeout-or-duplicate',
  });
  const out = parseChallengeResponse(res, {
    detail: 'Security verification failed or expired. Please complete the challenge again.',
  });
  assert.equal(out.isChallenge, true);
  assert.equal(out.challengeError, 'challenge_rejected_timeout-or-duplicate');
});

test('parseChallengeResponse fails closed when site key is missing', () => {
  const res = makeRes(403, { 'X-Challenge-Required': 'true' });
  const out = parseChallengeResponse(res, { detail: 'Security verification required.' }, '');
  assert.equal(out.isChallenge, false);
  assert.match(out.message, /missing/i);
});

test('parseChallengeResponse ignores 401 and 429 responses', () => {
  assert.equal(parseChallengeResponse(makeRes(401), { detail: 'Invalid email or password' }).isChallenge, false);
  assert.equal(parseChallengeResponse(makeRes(429), { detail: 'Too many sign-in attempts' }).isChallenge, false);
});
