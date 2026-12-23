// 03-hpa-cascade — 단계적 부하 증가로 HPA 연쇄 확장을 유도하고 PDB/가용성을 본다.
//
// HPA 는 전부 CPU 평균 사용률 70%(requests 250m/200m 기준) 대상이다 (infra/k8s/base/*/hpa.yaml, prod overlay 가 minReplicas 를 3 으로 올림):
//   edge-gateway 3..6 · queue-service 3..10 · catalog-search-service 3..8(Rollout) · inventory-lock 3..8 · order-payment 3..8
//   scaleUp: stabilization 0s, 30초마다 최대 100% 증가 / scaleDown: stabilization 300s, 60초에 1파드
//   (옛 에이전트 정의의 "2->4" 는 prod 실제 값이 아니다 — prod 의 시작 replicas 는 3.)
// 트래픽 구성(단계마다 RPS 증가): 조회(catalog) + 대기열 입장(queue) + 주문(order-payment/inventory) 혼합 -> 게이트웨이 -> 각 서비스 순으로 CPU 가 오른다.
//   * 주문은 setup() 에서 입장시켜 둔 티켓 풀의 토큰을 재사용한다(known-limitations 8 — 재사용 가능한 점을 이용, 보고서에 명시).
//   * 주문 재고는 래퍼가 충분히 크게(기본 100000) 적재한다. 목적은 정합성이 아니라 CPU 부하이므로 매진을 피한다.
//
// HPA/Pod/PDB 상태는 k6 가 못 본다 -> sre/scripts/collect-snapshot.sh 가 15초 간격으로 hpa.tsv / pdb.tsv / pods.tsv 에 남긴다.
// 판정 방법(래퍼 후처리): hpa.tsv 에서 서비스별 desired/current 의 최대값과 "처음 desired > min 이 된 시각 - 단계 시작 시각".
//
// MIX_MISS_PCT: 조회 중 쿼리 문자열을 매번 다르게 해 엣지 nginx 1초 캐시를 통과시키는 비율(기본 0 = 이전 실행과 동일). TS-135 캐시 뒤에서도 catalog 에 부하를 싣기 위한 값.
// 환경변수: STEPS("200,500,1000,1500,2000" 단계별 RPS) STEP_S(90) COOL_S(120) MIX_ORDER_PCT(10) MIX_QUEUE_PCT(5) POOL(100)
//           PRE_VUS(300) MAX_VUS(3000) BASE_URL XFF_SPREAD
import http from 'k6/http';
import { C, int, env, baseOptions, jsonHeaders } from './lib/config.js';
import { makeStatusCounters } from './lib/metrics.js';
import { enter, placeOrder } from './lib/flow.js';
import { buildPool, tokenFor } from './lib/pool.js';
import { makeSummary, count } from './lib/summary.js';

const catalogC = makeStatusCounters('catalog');

const STEPS = env('STEPS', '200,500,1000,1500,2000').split(',').map((x) => parseInt(x, 10));
const STEP_S = int('STEP_S', 90);
const COOL_S = int('COOL_S', 120);
// 단계별 비율: 쉼표로 여러 값을 주면 단계마다 바뀐다(마지막 값 유지). 예) 조회 폭주 -> 대기열 입장 -> 주문
const pcts = (k, d) => env(k, d).split(',').map((x) => parseInt(x, 10));
const ORDER_PCT = pcts('MIX_ORDER_PCT', '10');
const QUEUE_PCT = pcts('MIX_QUEUE_PCT', '5');
const at = (a, i) => a[Math.min(i, a.length - 1)];
const MISS_PCT = int('MIX_MISS_PCT', 0);
const POOL = int('POOL', 100);

const stages = [];
STEPS.forEach((rps) => {
  stages.push({ target: rps, duration: '20s' }); // 단계 진입 램프
  stages.push({ target: rps, duration: Math.max(STEP_S - 20, 10) + 's' }); // 단계 유지
});
stages.push({ target: STEPS[0], duration: '10s' });
stages.push({ target: STEPS[0], duration: COOL_S + 's' }); // 냉각 구간: scaleDown 은 안정화 300s 라 이 구간에서 다 내려가지 않을 수 있다

export const options = Object.assign(baseOptions(), {
  setupTimeout: '300s',
  scenarios: {
    hpa_cascade: {
      executor: 'ramping-arrival-rate',
      startRate: STEPS[0],
      timeUnit: '1s',
      preAllocatedVUs: int('PRE_VUS', 300),
      maxVUs: int('MAX_VUS', 3000),
      stages: stages,
    },
  },
  thresholds: {
    // 측정 타당성/가설 판정용 (목표 아님)
    dropped_iterations: ['count==0'],
    ord_503_gw_fallback: ['count==0'],
    ord_429: ['count==0'],
    catalog_429: ['count==0'],
    catalog_503: ['count==0'],
  },
});

export function setup() {
  const pool = buildPool(C.eventId, POOL, 'p');
  return { pool: pool, t0: Date.now() };
}

export default function (data) {
  const step = Math.floor((Date.now() - data.t0) / 1000 / STEP_S);
  const orderPct = at(ORDER_PCT, step);
  const queuePct = at(QUEUE_PCT, step);
  const r = Math.random() * 100;
  if (r < orderPct && data.pool.length > 0) {
    const t = data.pool[(__VU - 1) % data.pool.length];
    const key = 'k6-' + C.runId + '-' + __VU + '-' + __ITER;
    placeOrder(tokenFor(C.eventId, t), C.eventId, C.sku, C.qty, t.userId, key);
  } else if (r < orderPct + queuePct) {
    enter(C.eventId + '-q', null); // 별도 이벤트의 대기열에 쌓는다(입장 풀과 섞지 않음)
  } else {
    const bust = Math.random() * 100 < MISS_PCT ? '?u=' + C.runId + '-' + __VU + '-' + __ITER : '';
    const res = http.get(C.base + '/api/catalog/events' + bust, {
      headers: jsonHeaders(),
      tags: { name: 'catalog_list' },
      responseCallback: http.expectedStatuses(200),
    });
    catalogC.count(res);
  }
}

export function handleSummary(data) {
  return makeSummary(
    '03-hpa-cascade',
    data,
    { steps_rps: STEPS, step_s: STEP_S, cool_s: COOL_S, mix_order_pct: ORDER_PCT, mix_queue_pct: QUEUE_PCT, mix_miss_pct: MISS_PCT, pool: POOL },
    (d) => ({
      total_requests: count(d, 'http_reqs'),
      ord_201: count(d, 'ord_201'),
      ord_409: count(d, 'ord_409_soldout'),
      ord_429: count(d, 'ord_429'),
      ord_503_gw_fallback: count(d, 'ord_503_gw_fallback'),
      catalog_200: count(d, 'catalog_200'),
      catalog_429: count(d, 'catalog_429'),
      catalog_503: count(d, 'catalog_503'),
      queue_enter_200: count(d, 'queue_enter_200'),
      queue_enter_429: count(d, 'queue_enter_429'),
      dropped_iterations: count(d, 'dropped_iterations'),
    })
  );
}
