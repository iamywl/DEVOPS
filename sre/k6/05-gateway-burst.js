// 05-gateway-burst — known-limitations G1 재현/반증: "버스트에서 게이트웨이 서킷브레이커가 정상 주문을 503 으로 거절한다"
//
// 관측(Gate 2): 재고 20 에 동시 주문 60건 -> 201x20, 409x5, 503x35 ; 게이트웨이 CB `orders` not_permitted 20, failed 15 (소요시간 합 0.6ms).
// 사전 분석의 가설(코드·메트릭 읽기만으로 세운 것, 미검증): 게이트웨이 파드의 resilience4j 에 라우트당 세마포어 bulkhead 가 있다
//   (읽기 전용 조회에서 resilience4j_bulkhead_max_allowed_concurrent_calls = 25 로 보임; 저장소에 설정 코드는 없음 = 라이브러리 기본값 추정).
//   동시 요청이 파드당 25 를 넘으면 BulkheadFullException 이 나고 이것이 CB 의 "실패" 로 집계되어(0.6ms 짜리 failed) 50% 를 넘으면 OPEN -> 10초간 전부 fallback 503.
// 반증/확증 방법: 동시성 수준을 바꿔가며(BURST_LEVELS) 서로 다른 티켓 N 개로 동시에 주문을 쏘고, 수준별 상태코드 분포를 본다.
//   - 가설이 맞다면 503 은 (게이트웨이 파드 수 x 25) 부근에서 시작해 수준이 오를수록 늘고, collect-snapshot 의 bulkhead 가용 수가 0 에 닿는다.
//   - 그렇지 않다면(예: 수준과 무관하게 일부 503) 다른 원인 — 원인 미확정으로 보고.
// 재고는 충분히 크게(래퍼 기본 100000) 적재해 매진(409)이 섞이지 않게 한다. 수준 사이에 CB 가 닫히도록 COOLDOWN_S(20) 만큼 쉰다.
// 요청 한 건마다 다른 티켓(= 다른 rate-limit 키)을 써서 티켓당 20rps 제한(429)이 섞이지 않게 한다.
//
// 환경변수: BURST_LEVELS("10,20,25,26,30,40,60,100,150") COOLDOWN_S(20) REPEAT(1) POOL(150)
import http from 'k6/http';
import { sleep } from 'k6';
import { C, int, env, baseOptions, jsonHeaders } from './lib/config.js';
import { orderC, ord409Sold, ord503Gw, ord503Svc, ord503Other, orderTs, orderLatency } from './lib/flow.js';
import { buildPool } from './lib/pool.js';
import { safeJson } from './lib/metrics.js';
import { makeSummary, count } from './lib/summary.js';

const LEVELS = env('BURST_LEVELS', '10,20,25,26,30,40,60,100,150').split(',').map((x) => parseInt(x, 10));
const COOL = int('COOLDOWN_S', 20);
const REPEAT = int('REPEAT', 1);
const POOL = Math.max(int('POOL', 150), Math.max.apply(null, LEVELS));

export const options = Object.assign(baseOptions(), {
  setupTimeout: '600s',
  scenarios: {
    burst: { executor: 'per-vu-iterations', vus: 1, iterations: 1, maxDuration: '30m' },
  },
  thresholds: {
    // G1 반증 기준: 재고가 충분하고 서비스가 정상이면 게이트웨이가 503 으로 거절하는 요청은 0 이어야 한다.
    ord_503_gw_fallback: ['count==0'],
    ord_503_other: ['count==0'],
    ord_429: ['count==0'],
  },
});

export function setup() {
  return { pool: buildPool(C.eventId, POOL, 'b') };
}

export default function (data) {
  const pool = data.pool;
  let seq = 0;
  LEVELS.forEach((level) => {
    for (let rep = 0; rep < REPEAT; rep++) {
      if (pool.length < level) {
        console.log('BURSTLEVEL ' + JSON.stringify({ level: level, error: 'pool too small', pool: pool.length }));
        continue;
      }
      const reqs = [];
      for (let i = 0; i < level; i++) {
        const t = pool[i];
        const key = 'k6-' + C.runId + '-b' + level + 'r' + rep + '-' + i + '-' + seq++;
        const body = JSON.stringify({
          eventId: C.eventId,
          sku: C.sku,
          quantity: C.qty,
          amount: C.amount * C.qty,
          currency: C.currency,
          userId: t.userId,
        });
        reqs.push([
          'POST',
          C.base + '/api/orders',
          body,
          {
            headers: jsonHeaders({ 'Idempotency-Key': key, 'X-Admission-Token': t.token }),
            tags: { name: 'order_create', level: String(level) },
            responseCallback: http.expectedStatuses(201, 402, 409, 422),
          },
        ]);
      }
      const t0 = Date.now();
      const rs = http.batch(reqs);
      const dist = {};
      rs.forEach((res) => {
        orderC.count(res);
        orderTs.add(t0);
        orderLatency.add(res.timings.duration);
        let k = String(res.status);
        if (res.status === 503) {
          const j = safeJson(res);
          const code = j && j.code;
          if (code === 'UPSTREAM_UNAVAILABLE') {
            ord503Gw.add(1);
            k = '503_gw_fallback';
          } else if (code === 'INVENTORY_UNAVAILABLE') {
            ord503Svc.add(1);
            k = '503_inventory';
          } else {
            ord503Other.add(1);
            k = '503_other';
          }
        } else if (res.status === 409) {
          ord409Sold.add(1);
        }
        dist[k] = (dist[k] || 0) + 1;
      });
      // 수준별 결과: 래퍼가 BURSTLEVEL 줄을 모아 burst-levels.jsonl 로 저장한다
      console.log('BURSTLEVEL ' + JSON.stringify({ level: level, rep: rep, started_ms: t0, wall_ms: Date.now() - t0, status: dist }));
      sleep(COOL);
    }
  });
}

export function handleSummary(data) {
  return makeSummary('05-gateway-burst', data, { levels: LEVELS, cooldown_s: COOL, repeat: REPEAT, pool: POOL }, (d) => ({
    ord_201: count(d, 'ord_201'),
    ord_429: count(d, 'ord_429'),
    ord_503_gw_fallback: count(d, 'ord_503_gw_fallback'),
    ord_503_inventory_unavailable: count(d, 'ord_503_inventory_unavailable'),
    ord_503_other: count(d, 'ord_503_other'),
    note: '수준별 분포는 console 의 BURSTLEVEL 줄(burst-levels.jsonl) 참고',
  }));
}
