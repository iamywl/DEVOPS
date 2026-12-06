// Local before/after load driver: one constant-arrival-rate step per invocation.
//   k6 run -e BASE=http://127.0.0.1:18080 -e RPS=1000 -e MODE=list|detail -e DUR=30 -e WARM=10 bench.js
import http from 'k6/http';
import { check } from 'k6';

const RPS = parseInt(__ENV.RPS || '500');
const DUR = parseInt(__ENV.DUR || '30');
const WARM = parseInt(__ENV.WARM || '10');
const BASE = __ENV.BASE || 'http://127.0.0.1:18080';
const MODE = __ENV.MODE || 'list';

export const options = {
  discardResponseBodies: false,
  summaryTrendStats: ['avg', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
  thresholds: {   // never-failing thresholds: they only make k6 export the phase:step sub-metrics
    'http_req_duration{phase:step}': ['max<1e9'],
    'http_reqs{phase:step}': ['count>=0'],
    'http_req_failed{phase:step}': ['rate<=1'],
    'dropped_iterations{phase:step}': ['count>=0'],
  },
  scenarios: {
    warm: { executor: 'constant-arrival-rate', rate: Math.min(RPS, 300), timeUnit: '1s', duration: WARM + 's',
            preAllocatedVUs: 100, maxVUs: 1000, exec: 'hit', tags: { phase: 'warm' } },
    step: { executor: 'constant-arrival-rate', rate: RPS, timeUnit: '1s', duration: DUR + 's', startTime: WARM + 's',
            preAllocatedVUs: Math.min(RPS, 1000), maxVUs: 4000, exec: 'hit', tags: { phase: 'step' } },
  },
};

export function setup() {
  const r = http.get(BASE + '/api/catalog/events');
  const j = r.json();
  return { ids: j.map((e) => e.id), listBytes: r.body.length, n: j.length };
}

export function hit(data) {
  const url = MODE === 'detail'
    ? BASE + '/api/catalog/events/' + data.ids[Math.floor(Math.random() * data.ids.length)]
    : BASE + '/api/catalog/events';
  const res = http.get(url, { headers: { Accept: 'application/json' } });
  check(res, { 'status 200': (r) => r.status === 200 });
}
