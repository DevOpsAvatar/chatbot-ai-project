// k6 run -e BASE_URL=https://xxxx.cloudfront.net load-test/load.js
import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  stages: [
    { duration: '30s', target: 20 },
    { duration: '2m', target: 50 },
    { duration: '30s', target: 0 },
  ],
  thresholds: { http_req_failed: ['rate<0.01'], http_req_duration: ['p(95)<800'] },
};

export default function () {
  const res = http.post(`${__ENV.BASE_URL}/api/chat`,
    JSON.stringify({ message: `hello ${__VU}-${__ITER}` }),
    { headers: { 'Content-Type': 'application/json' } });
  check(res, { 'status is 200': (r) => r.status === 200 });
  sleep(1);
}
