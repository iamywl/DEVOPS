// 01-read-spike — catalog-search-service 조회 스파이크 (게이트웨이 경유 GET /api/catalog/events[/{id}])
//
// 무엇을 재나: 도착률(RPS)을 단계적으로 올려 RPS · p95/p99 · 상태코드별 분포(200/429/503)를 잰다.
// 캐시 적중률은 k6 가 볼 수 없다 -> 서비스 메트릭 catalog_cache_total{result=hit|miss} 의 시험 전/후 차이로 계산한다
//   (sre/scripts/cache-ratio.sh, run-load.sh 가 자동 호출).
//
// 목표값(DEVELOPMENT_PLAN.md §2) — "목표, 미검증". 아래 thresholds 는 목표 그대로이며 완화하지 않는다.
//   Read: 2,000 ~ 5,000+ RPS, p95 < 50ms, Cache Hit > 95%
//
// 주의(사전 분석 P1): 게이트웨이 Nginx 는 클라이언트 IP 당 100 r/s(burst 200), SCG catalog 라우트는 500 rps(burst 1000)
//   제한이다. 호스트 1대에서 보내면 한도 초과분은 429 로 돌아온다 -> 그 자체가 측정 결과다(ord/catalog_429 카운터).
//   "catalog-search 서비스 자체의 한계"를 재려면 sre/k8s/loadtest-overlay 를 적용한 뒤 실행해야 한다(승인 필요).
//
// 환경변수: BASE_URL, TLS_VERIFY, START_RPS(100) PEAK_RPS(2000) RAMP_S(60) HOLD_S(120) DOWN_S(15) WARM_S(30)
//           PRE_VUS(200) MAX_VUS(2000) DETAIL_PCT(20) XFF_SPREAD
import http from 'k6/http';
import { check } from 'k6';
import { Trend } from 'k6/metrics';
import { C, int, baseOptions, jsonHeaders } from './lib/config.js';
import { makeStatusCounters, safeJson } from './lib/metrics.js';
import { makeSummary, count, val } from './lib/summary.js';

const catalogC = makeStatusCounters('catalog');
const listLatency = new Trend('catalog_list_latency_ms', true);
const detailLatency = new Trend('catalog_detail_latency_ms', true);

const START = int('START_RPS', 100);
const PEAK = int('PEAK_RPS', 2000);
const WARM = int('WARM_S', 30);
const RAMP = int('RAMP_S', 60);
const HOLD = int('HOLD_S', 120);
const DOWN = int('DOWN_S', 15);
const DETAIL_PCT = int('DETAIL_PCT', 20);

export const options = Object.assign(baseOptions(), {
  scenarios: {
    read_spike: {
      executor: 'ramping-arrival-rate',
      startRate: START,
      timeUnit: '1s',
      preAllocatedVUs: int('PRE_VUS', 200),
      maxVUs: int('MAX_VUS', 2000),
      stages: [
        { target: START, duration: WARM + 's' }, // 워밍업(캐시 채움)
        { target: PEAK, duration: RAMP + 's' },
        { target: PEAK, duration: HOLD + 's' },
        { target: START, duration: DOWN + 's' },
      ],
    },
  },
  thresholds: {
    // --- 목표, 미검증 (DEVELOPMENT_PLAN §2) ---
    'http_req_duration{name:catalog_list}': ['p(95)<50'],
    'http_reqs{name:catalog_list}': ['rate>=2000'], // 시험 전체 시간 평균이라 램프/다운 구간이 포함됨 -> 유지 구간 RPS 는 derived.hold_rps 참고
    // --- 측정 타당성/가설 판정용(목표 아님) ---
    dropped_iterations: ['count==0'], // 0 이 아니면 부하 발생기(k6)/대상이 요청률을 못 따라간 것 -> 결과 해석 전에 먼저 본다
    catalog_429: ['count==0'], // 0 이 아니면 게이트웨이 속도 제한이 걸린 것(사전 분석 P1)
    catalog_503: ['count==0'],
  },
});

export function setup() {
  const res = http.get(C.base + '/api/catalog/events', { headers: jsonHeaders(), tags: { name: 'catalog_setup' } });
  let ids = [];
  const j = res.status === 200 ? safeJson(res) : null;
  if (j && j.length) {
    ids = j.map((e) => e.id || e.eventId).filter((x) => x).slice(0, 20);
  }
  if (ids.length === 0) ids = ['evt-1001']; // smoke.sh 의 기본 시드 공연
  return { ids: ids, setupStatus: res.status };
}

export default function (data) {
  let res;
  if (Math.random() * 100 < DETAIL_PCT) {
    const id = data.ids[Math.floor(Math.random() * data.ids.length)];
    res = http.get(C.base + '/api/catalog/events/' + id, {
      headers: jsonHeaders(),
      tags: { name: 'catalog_detail' },
      responseCallback: http.expectedStatuses(200),
    });
    detailLatency.add(res.timings.duration);
  } else {
    res = http.get(C.base + '/api/catalog/events', {
      headers: jsonHeaders(),
      tags: { name: 'catalog_list' },
      responseCallback: http.expectedStatuses(200),
    });
    listLatency.add(res.timings.duration);
  }
  catalogC.count(res);
  check(res, { 'status 200': (r) => r.status === 200 });
}

export function handleSummary(data) {
  return makeSummary(
    '01-read-spike',
    data,
    { start_rps: START, peak_rps: PEAK, warm_s: WARM, ramp_s: RAMP, hold_s: HOLD, down_s: DOWN, detail_pct: DETAIL_PCT },
    (d) => {
      const secs = d.state ? d.state.testRunDurationMs / 1000 : null;
      const total = count(d, 'http_reqs');
      const ok = count(d, 'catalog_200');
      return {
        total_requests: total,
        status_200: ok,
        status_429: count(d, 'catalog_429'),
        status_503: count(d, 'catalog_503'),
        status_other: count(d, 'catalog_other') + count(d, 'catalog_neterr'),
        avg_rps_whole_test: secs ? total / secs : null,
        // 유지(hold) 구간 RPS 는 시계열이 필요하다: run-load.sh 가 서버측 요청 카운터 차이(collect-snapshot)로 보강한다.
        hold_rps: null,
        list_p95_ms: val(d, 'http_req_duration{name:catalog_list}', 'p(95)'),
        list_p99_ms: val(d, 'http_req_duration{name:catalog_list}', 'p(99)'),
        dropped_iterations: count(d, 'dropped_iterations'),
      };
    }
  );
}
