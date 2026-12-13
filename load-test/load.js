// Availability test through the PUBLIC front door (CloudFront), signed in as real users.
//   k6 run -e BASE_URL=https://xxxx.cloudfront.net load-test/load.js
//
// About 4 requests a second, which stays under the WAF limit of 2000 requests per 5 minutes per address.
// It mostly reads (/api/me, /api/history: authentication plus a database lookup) and sends only an
// occasional chat, so it measures the platform without burning the free model quota.
// Every failure prints a timestamp, so you can line the error window up with the node
// termination and the database failover.
//
// Pass criteria are written per event in docs/09-v2-build-day.md and read from the timestamps with
// scripts/failure-windows.sh. The k6 threshold below is only a loose sanity limit, because a database
// failover is EXPECTED to fail some requests for a short time. A 429 from the app's rate limit is not a failure.
import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE = __ENV.BASE_URL;
const USERS = 3; // sign-up is limited to 5 per hour per address, so reuse a few accounts
const JSON_HEADERS = { 'Content-Type': 'application/json' };

export const options = {
  scenarios: {
    steady: { executor: 'constant-vus', vus: 4, duration: __ENV.DURATION || '10m' },
  },
  thresholds: {
    http_req_failed: ['rate<0.30'],
    http_req_duration: ['p(95)<1500'],
  },
  setupTimeout: '60s',
};

export function setup() {
  const sessions = [];
  for (let i = 0; i < USERS; i++) {
    const email = `k6-load-${i}@example.com`; // fixed, so later runs log in instead of signing up again
    const body = JSON.stringify({ name: `k6 ${i}`, email, password: 'k6-load-test-password' });
    let res = http.post(`${BASE}/api/auth/signup`, body, { headers: JSON_HEADERS });
    if (res.status !== 201) {
      res = http.post(`${BASE}/api/auth/login`, body, { headers: JSON_HEADERS });
    }
    if (res.status !== 200 && res.status !== 201) {
      throw new Error(`could not sign in test user ${i}: ${res.status} ${res.body}. ` +
        'If sign-up was refused (429), this address has used its 5 sign-ups this hour (UTC): wait for the next hour ' +
        'and run again. The accounts are created once and reused after that.');
    }
    sessions.push(res.cookies['ada_session'][0].value);
  }
  return { sessions };
}

function get(path, jar, name) {
  const res = http.get(`${BASE}${path}`, { cookies: { ada_session: jar }, tags: { name } });
  const ok = check(res, { [`${name} is 200`]: (r) => r.status === 200 });
  if (!ok) console.error(`${new Date().toISOString()} FAIL ${name} status=${res.status}`);
  return res;
}

export default function (data) {
  const jar = data.sessions[(__VU - 1) % USERS];
  get('/api/me', jar, 'me');
  get('/api/history', jar, 'history');
  if (__ITER % 20 === 0) {
    const res = http.post(`${BASE}/api/chat`, JSON.stringify({ message: 'Quick check: say hi in three words.' }),
      { headers: JSON_HEADERS, cookies: { ada_session: jar }, tags: { name: 'chat' } });
    const ok = check(res, { 'chat is 200 or rate limited': (r) => r.status === 200 || r.status === 429 });
    if (!ok) console.error(`${new Date().toISOString()} FAIL chat status=${res.status}`);
  }
  sleep(2);
}
