// 04-soak-gc — 낮고 일정한 부하를 오래 유지해 JVM Heap · G1 GC · HikariCP 가 안정적인지 본다.
//
// k6 가 하는 일: 일정 도착률(constant-arrival-rate)로 조회 85% / 대기열 입장 5% / 주문 10% 혼합 부하를 SOAK_DURATION 동안 유지.
// 안정성 판정은 시계열 관측이다 -> sre/scripts/collect-snapshot.sh --jvm 가 30초 간격으로 파드별
//   jvm_memory_used_bytes{area=heap}, jvm_gc_pause_seconds_{count,sum}, hikaricp_connections_{active,pending,max}, 컨테이너 재시작/OOMKilled 를 남긴다.
//   (Phase 4 의 Scouter/Prometheus 가 준비되면 같은 지표를 대시보드로도 확인한다 — 이 시험의 판정 근거는 원시 TSV.)
// 기본 길이는 짧다(5분, 래퍼 스모크용). 실제 soak 는 SOAK_DURATION=2h 처럼 늘려서 돌린다. 단, 주문 재고가 모자라지 않게
//   래퍼의 STOCK(기본 100000) >= SOAK_RPS x 10% x 초 를 확인한다.
//
// 환경변수: SOAK_RPS(50) SOAK_DURATION('5m') MIX_ORDER_PCT(10) MIX_QUEUE_PCT(5) POOL(50) PRE_VUS MAX_VUS
import http from 'k6/http';
import { C, int, env, baseOptions, jsonHeaders } from './lib/config.js';
import { makeStatusCounters } from './lib/metrics.js';
import { enter, placeOrder } from './lib/flow.js';
import { buildPool, tokenFor } from './lib/pool.js';
import { makeSummary, count, val } from './lib/summary.js';

const catalogC = makeStatusCounters('catalog');
const RPS = int('SOAK_RPS', 50);
const DUR = env('SOAK_DURATION', '5m');
const ORDER_PCT = int('MIX_ORDER_PCT', 10);
const QUEUE_PCT = int('MIX_QUEUE_PCT', 5);
const POOL = int('POOL', 50);

export const options = Object.assign(baseOptions(), {
  setupTimeout: '300s',
  scenarios: {
    soak: {
      executor: 'constant-arrival-rate',
      rate: RPS,
      timeUnit: '1s',
      duration: DUR,
      preAllocatedVUs: int('PRE_VUS', 100),
      maxVUs: int('MAX_VUS', 500),
    },
  },
  thresholds: {
    // 안정성 판정용 참고 임계 — DEVELOPMENT_PLAN §2 에 soak 수치 목표는 없다(임의로 만든 기준이 아님을 밝힘).
    // 목적: "부하를 못 따라가거나 에러가 늘면 즉시 드러나게" 하는 최소 안전망.
    dropped_iterations: ['count==0'],
    http_req_failed: ['rate<0.01'],
    'http_req_duration{name:catalog_list}': ['p(99)<500'],
    ord_503_gw_fallback: ['count==0'],
  },
});

export function setup() {
  return { pool: buildPool(C.eventId, POOL, 's') };
}

export default function (data) {
  const r = Math.random() * 100;
  if (r < ORDER_PCT && data.pool.length > 0) {
    const t = data.pool[(__VU - 1) % data.pool.length];
    placeOrder(tokenFor(C.eventId, t), C.eventId, C.sku, C.qty, t.userId, 'k6-' + C.runId + '-' + __VU + '-' + __ITER);
  } else if (r < ORDER_PCT + QUEUE_PCT) {
    enter(C.eventId + '-q', null);
  } else {
    const res = http.get(C.base + '/api/catalog/events', {
      headers: jsonHeaders(),
      tags: { name: 'catalog_list' },
      responseCallback: http.expectedStatuses(200),
    });
    catalogC.count(res);
  }
}

export function handleSummary(data) {
  return makeSummary('04-soak-gc', data, { soak_rps: RPS, soak_duration: DUR, mix_order_pct: ORDER_PCT, mix_queue_pct: QUEUE_PCT, pool: POOL }, (d) => ({
    total_requests: count(d, 'http_reqs'),
    ord_201: count(d, 'ord_201'),
    catalog_200: count(d, 'catalog_200'),
    catalog_429: count(d, 'catalog_429'),
    ord_429: count(d, 'ord_429'),
    ord_503_gw_fallback: count(d, 'ord_503_gw_fallback'),
    catalog_p99_ms: val(d, 'http_req_duration{name:catalog_list}', 'p(99)'),
    dropped_iterations: count(d, 'dropped_iterations'),
  }));
}
