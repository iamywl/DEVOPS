// 대기열 입장 -> 입장 토큰 -> 주문 의 실제 호출 순서 (infra/k8s/scripts/smoke.sh 절차 4~5 와 동일):
//   POST /api/queue/{eventId}/enter {userId}         -> {ticketId, rank}
//   GET  /api/queue/{eventId}/status?ticketId=       -> {rank, admitted, admissionToken?}   (입장 전까지 폴링)
//   POST /api/orders  헤더 Idempotency-Key, X-Admission-Token, 본문 {eventId, sku, quantity, amount, currency, userId}
import http from 'k6/http';
import { sleep } from 'k6';
import { Counter, Trend } from 'k6/metrics';
import { C, jsonHeaders } from './config.js';
import { makeStatusCounters, safeJson } from './metrics.js';

export const enterC = makeStatusCounters('queue_enter');
export const statusC = makeStatusCounters('queue_status');
export const orderC = makeStatusCounters('ord');
export const ord409Sold = new Counter('ord_409_soldout'); // 409 SOLD_OUT (정상 비즈니스 결과)
export const ord409Prog = new Counter('ord_409_inprogress'); // 409 REQUEST_IN_PROGRESS
export const ord503Gw = new Counter('ord_503_gw_fallback'); // 게이트웨이 서킷브레이커 fallback (UPSTREAM_UNAVAILABLE) — G1
export const ord503Svc = new Counter('ord_503_inventory_unavailable'); // 주문 서비스가 낸 503
export const ord503Other = new Counter('ord_503_other');
export const queueWait = new Trend('queue_wait_ms', true); // enter 호출 시작 ~ admitted 확인
export const orderLatency = new Trend('order_latency_ms', true); // POST /api/orders 응답시간(시도 단위)
export const orderTs = new Trend('order_ts_ms'); // 각 주문 시도의 epoch ms -> min/max 로 "주문 구간" 길이를 구해 구간 TPS 계산
export const admitted = new Counter('queue_admitted_vus');
export const notAdmitted = new Counter('queue_not_admitted_vus');

function sleepMs(ms) {
  sleep(ms / 1000);
}

export function enter(eventId, userId) {
  const res = http.post(C.base + '/api/queue/' + eventId + '/enter', JSON.stringify(userId ? { userId: userId } : {}), {
    headers: jsonHeaders(),
    tags: { name: 'queue_enter' },
    responseCallback: http.expectedStatuses(200),
  });
  enterC.count(res);
  return res;
}

// 입장할 때까지 폴링. 429(게이트웨이 속도 제한)는 백오프 후 재시도하고 카운트한다.
export function waitAdmission(eventId, ticketId, maxWaitSec) {
  const t0 = Date.now();
  const limit = (maxWaitSec || C.maxWaitSec) * 1000;
  let polls = 0;
  while (Date.now() - t0 < limit) {
    const res = http.get(C.base + '/api/queue/' + eventId + '/status?ticketId=' + ticketId, {
      headers: jsonHeaders(),
      tags: { name: 'queue_status' },
      responseCallback: http.expectedStatuses(200),
    });
    statusC.count(res);
    polls++;
    if (res.status === 200) {
      const j = safeJson(res);
      if (j && j.admitted && j.admissionToken) {
        const waited = Date.now() - t0;
        queueWait.add(waited);
        admitted.add(1);
        return { ok: true, token: j.admissionToken, waitedMs: waited, polls: polls };
      }
      // 내 앞 대기자 수 / 입장 속도 로 남은 시간을 추정해 그 절반만큼 쉰다(실제 프런트엔드의 폴링과 비슷, 폴링 폭주 방지)
      const rank = j && j.rank ? j.rank : 0;
      sleepMs(Math.min(3000, Math.max(500, (rank / C.admitRate) * 500)) + Math.random() * 300);
    } else if (res.status === 429) {
      sleepMs(500 + Math.random() * 1000);
    } else {
      sleepMs(1000);
    }
  }
  notAdmitted.add(1);
  return { ok: false, token: null, waitedMs: Date.now() - t0, polls: polls };
}

// 입장 자격이 이미 있는 티켓에서 새 토큰 받기(토큰 TTL 5분 — 장시간 시험용)
export function refreshToken(eventId, ticketId) {
  const res = http.get(C.base + '/api/queue/' + eventId + '/status?ticketId=' + ticketId, {
    headers: jsonHeaders(),
    tags: { name: 'queue_status' },
    responseCallback: http.expectedStatuses(200),
  });
  statusC.count(res);
  const j = res.status === 200 ? safeJson(res) : null;
  return j && j.admitted ? j.admissionToken : null;
}

// 결과 분류: created | soldout | inprogress | gw503 | svc503 | other503 | rate429 | payfail | mismatch | forbidden | neterr | other
export function placeOrder(token, eventId, sku, qty, userId, key) {
  const body = JSON.stringify({
    eventId: eventId,
    sku: sku,
    quantity: qty,
    amount: C.amount * qty,
    currency: C.currency,
    userId: userId,
  });
  const t0 = Date.now();
  const res = http.post(C.base + '/api/orders', body, {
    headers: jsonHeaders({ 'Idempotency-Key': key, 'X-Admission-Token': token }),
    tags: { name: 'order_create' },
    // 201/402/409 는 정상 비즈니스 결과 — 429/503/5xx 만 http_req_failed 로 센다
    responseCallback: http.expectedStatuses(201, 402, 409, 422),
    timeout: '35s',
  });
  orderTs.add(t0);
  orderLatency.add(res.timings.duration);
  orderC.count(res);
  let kind = 'other';
  const s = res.status;
  if (s === 201) kind = 'created';
  else if (s === 402) kind = 'payfail';
  else if (s === 403) kind = 'forbidden';
  else if (s === 422) kind = 'mismatch';
  else if (s === 429) kind = 'rate429';
  else if (s === 0) kind = 'neterr';
  else if (s === 409) {
    const j = safeJson(res);
    if (j && j.code === 'REQUEST_IN_PROGRESS') {
      ord409Prog.add(1);
      kind = 'inprogress';
    } else {
      ord409Sold.add(1);
      kind = 'soldout';
    }
  } else if (s === 503) {
    const j = safeJson(res);
    if (j && j.code === 'UPSTREAM_UNAVAILABLE') {
      ord503Gw.add(1);
      kind = 'gw503';
    } else if (j && j.code === 'INVENTORY_UNAVAILABLE') {
      ord503Svc.add(1);
      kind = 'svc503';
    } else {
      ord503Other.add(1);
      kind = 'other503';
    }
  }
  return { kind: kind, status: s, res: res };
}

// 같은 Idempotency-Key 로 재시도해야 하는(= 서버가 처리했는지 모르는/미처리인) 결과
export function isRetryable(kind) {
  return ['inprogress', 'gw503', 'svc503', 'other503', 'rate429', 'neterr', 'other'].indexOf(kind) >= 0;
}

export function logKey(kind, status, key, always) {
  if (C.logKeys === 'none') return;
  if (C.logKeys === 'errors' && !always && !isRetryable(kind)) return;
  console.log('KEYLOG ' + status + ' ' + kind + ' ' + key);
}

// 한 VU 가 (입장된 상태에서) 주문을 반복한다. 반환: {bought, attempts, soldOut}
export function buyLoop(vu, userId, ticketId, token0) {
  let token = token0;
  let tokenAt = Date.now();
  let bought = 0;
  let attempts = 0;
  let seq = 0;
  let soldOut = false;
  let key = 'k6-' + C.runId + '-' + vu + '-' + seq;
  let last = null;
  while (bought < C.buysPerVu && attempts < C.maxAttempts) {
    if (Date.now() - tokenAt > 240000) {
      const t = refreshToken(C.eventId, ticketId);
      if (t) token = t;
      tokenAt = Date.now();
    }
    attempts++;
    last = placeOrder(token, C.eventId, C.sku, C.qty, userId, key);
    logKey(last.kind, last.status, key, C.logKeys === 'all');
    if (last.kind === 'created') {
      bought++;
      seq++;
      key = 'k6-' + C.runId + '-' + vu + '-' + seq;
      last = null;
      if (C.thinkMs) sleepMs(C.thinkMs);
    } else if (last.kind === 'soldout') {
      soldOut = true;
      break;
    } else if (last.kind === 'payfail' || last.kind === 'mismatch') {
      seq++;
      key = 'k6-' + C.runId + '-' + vu + '-' + seq;
      last = null;
    } else if (last.kind === 'forbidden') {
      const t = refreshToken(C.eventId, ticketId); // 토큰 만료 가능성
      if (t) token = t;
      seq++;
      key = 'k6-' + C.runId + '-' + vu + '-' + seq;
      last = null;
    } else {
      // 재시도(같은 키)
      let wait = C.retrySleepMs;
      const ra = last.res.headers['Retry-After'];
      if (ra) wait = Math.max(wait, parseInt(ra, 10) * 1000);
      sleepMs(wait * (1 + Math.random() * 0.5));
    }
  }
  if (last && isRetryable(last.kind)) logKey('unresolved_' + last.kind, last.status, key, true); // 끝내 결과를 모른 키
  return { bought: bought, attempts: attempts, soldOut: soldOut };
}
