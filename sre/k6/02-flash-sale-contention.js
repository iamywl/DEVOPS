// 02-flash-sale-contention — 한정 재고에 N 명이 동시에 몰리는 선착순 (대기열 입장 -> 토큰 -> 주문)
//
// 시나리오: VUS 명이 t=0 에 동시에 대기열에 입장한다(per-vu-iterations, 1 VU = 1 사용자).
//   queue-service 는 이벤트당 기본 50명/초(ADMISSION_RATE)씩만 입장시키므로 VUS 명이 모두 입장하려면 약 VUS/50 초가 걸린다
//   -> 입장 속도가 곧 "신규 사용자 기준 주문 TPS 상한"이 된다(사전 분석 P3). 입장한 사용자는 BUYS_PER_VU 건을 사려고
//   매진(409 SOLD_OUT)이거나 MAX_ATTEMPTS 에 닿을 때까지 주문한다.
//   입장 토큰이 1회용이 아니고 5분간 재사용 가능(known-limitations 8)하다는 점을 이용한 수요 증폭이다 -> 보고서에 명시.
//   수요 = VUS x BUYS_PER_VU 가 STOCK 보다 커야 매진 경합이 생긴다(기본 500 x 3 = 1500 > 1000).
//
// 재시도 규칙(멱등성 계약): 429/503/5xx/네트워크 오류/409 IN_PROGRESS 는 "같은 Idempotency-Key" 로 재시도한다.
//   응답을 못 받은 키는 KEYLOG 로 남겨(console) 사후에 DB 상태와 대조한다(verify-invariants.sh --keys-file).
//
// 정합성 판정은 k6 가 아니라 종료 후 DB/원장 SQL 이 한다: sre/scripts/verify-invariants.sh
//   (Oversell=0, Duplicate Charge=0, Ledger Diff=0). k6 는 "클라이언트가 본 201 수" 만 넘긴다(--client-201).
//
// 목표값(DEVELOPMENT_PLAN §2) — "목표, 미검증": Write 500 ~ 1,000+ TPS (500+ 동시 VU).
//
// 환경변수: BASE_URL EVENT_ID SKU STOCK(래퍼용 표기; k6 는 쓰지 않음) VUS(500) BUYS_PER_VU(3) MAX_ATTEMPTS(20) QTY(1)
//           THINK_MS RETRY_SLEEP_MS ADMISSION_RATE(50) MAX_WAIT_SEC LOG_KEYS(errors) XFF_SPREAD
import { sleep } from 'k6';
import { C, baseOptions } from './lib/config.js';
import { enter, waitAdmission, buyLoop } from './lib/flow.js';
import { safeJson } from './lib/metrics.js';
import { makeSummary, count, val, orderWindow } from './lib/summary.js';

export const options = Object.assign(baseOptions(), {
  scenarios: {
    flash_sale: {
      executor: 'per-vu-iterations',
      vus: C.vus,
      iterations: 1,
      maxDuration: C.maxDuration,
    },
  },
  thresholds: {
    // --- 목표, 미검증 ---
    // 시험 전체 시간(입장 대기 포함) 기준 평균 TPS. 주문 구간만의 TPS 는 derived.tps_window 참고.
    ord_201: ['rate>=500'],
    // --- 가설 판정용 (known-limitations G1: 정상 주문이 게이트웨이에서 503 으로 거절되지 않아야 한다) ---
    ord_503_gw_fallback: ['count==0'],
    ord_503_other: ['count==0'],
    ord_429: ['count==0'],
    ord_neterr: ['count==0'],
    queue_not_admitted_vus: ['count==0'],
  },
});

export default function () {
  const vu = __VU;
  const userId = 'u-' + C.runId + '-' + vu; // [A-Za-z0-9_-]{1,64}
  // 1) 대기열 입장 (429 면 백오프 후 재입장)
  let ticketId = null;
  for (let i = 0; i < 20 && !ticketId; i++) {
    const r = enter(C.eventId, userId);
    if (r.status === 200) {
      const j = safeJson(r);
      ticketId = j && j.ticketId;
    } else {
      sleepJitter();
    }
  }
  if (!ticketId) return;
  // 2) 입장 대기 -> 토큰
  const adm = waitAdmission(C.eventId, ticketId, C.maxWaitSec);
  if (!adm.ok) return;
  // 3) 주문
  buyLoop(vu, userId, ticketId, adm.token);
}

function sleepJitter() {
  sleep(0.5 + Math.random());
}

export function handleSummary(data) {
  return makeSummary(
    '02-flash-sale-contention',
    data,
    {
      vus: C.vus,
      buys_per_vu: C.buysPerVu,
      max_attempts: C.maxAttempts,
      qty: C.qty,
      admission_rate_setting: C.admitRate,
      stock_setting: __ENV.STOCK || null,
      log_keys: C.logKeys,
    },
    (d) => {
      const win = orderWindow(d);
      const created = count(d, 'ord_201');
      const attempts =
        ['200', '201', '400', '402', '403', '404', '409', '422', '429', '500', '502', '503', '504'].reduce(
          (a, s) => a + count(d, 'ord_' + s),
          0
        ) +
        count(d, 'ord_other') +
        count(d, 'ord_neterr');
      return {
        client_201_created: created,
        client_paid_qty: created * C.qty,
        order_attempts: attempts,
        ord_409_soldout: count(d, 'ord_409_soldout'),
        ord_409_inprogress: count(d, 'ord_409_inprogress'),
        ord_402: count(d, 'ord_402'),
        ord_403: count(d, 'ord_403'),
        ord_429: count(d, 'ord_429'),
        ord_503_gw_fallback: count(d, 'ord_503_gw_fallback'),
        ord_503_inventory_unavailable: count(d, 'ord_503_inventory_unavailable'),
        ord_503_other: count(d, 'ord_503_other'),
        ord_neterr: count(d, 'ord_neterr'),
        order_window_s: win,
        tps_window: win ? created / win : null, // 주문 구간(첫~마지막 시도) 동안의 201/초
        attempts_per_s_window: win ? attempts / win : null,
        queue_wait_p50_ms: val(d, 'queue_wait_ms', 'med'),
        queue_wait_p95_ms: val(d, 'queue_wait_ms', 'p(95)'),
        queue_wait_max_ms: val(d, 'queue_wait_ms', 'max'),
        order_latency_p95_ms: val(d, 'order_latency_ms', 'p(95)'),
        order_latency_p99_ms: val(d, 'order_latency_ms', 'p(99)'),
        vus_admitted: count(d, 'queue_admitted_vus'),
        vus_not_admitted: count(d, 'queue_not_admitted_vus'),
        queue_enter_429: count(d, 'queue_enter_429'),
        queue_status_429: count(d, 'queue_status_429'),
      };
    }
  );
}
