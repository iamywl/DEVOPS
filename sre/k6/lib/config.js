// 공통 설정 — 모든 값은 환경변수(k6 -e KEY=VAL 또는 sre/scripts/run-load.sh)로 덮어쓴다.
// 여기 있는 숫자는 "설정 기본값"이지 측정값이 아니다.
export function env(name, def) {
  const v = __ENV[name];
  return v === undefined || v === '' ? def : v;
}
export function int(name, def) {
  return parseInt(env(name, String(def)), 10);
}
export function bool(name, def) {
  return ['1', 'true', 'yes'].indexOf(String(env(name, def ? 'true' : 'false')).toLowerCase()) >= 0;
}

const RUN_ID = env('RUN_ID', 'manual'); // VU 마다 init 이 따로 실행되므로 시각 기반 기본값 금지 -> 래퍼가 반드시 주입

export const C = {
  // 대상: prod edge-gateway NodePort (HTTP 30880 / HTTPS 30843). 노드 IP 는 infra/cluster/.state/ips.env 의 prod-w1.
  // 처리량 시험은 TLS 종단 CPU 가 섞이지 않도록 HTTP 를 기본으로 한다(HTTPS 는 BASE_URL 로 지정).
  base: env('BASE_URL', 'http://192.168.67.33:30880'),
  tlsVerify: bool('TLS_VERIFY', false), // 게이트웨이 인증서가 자체 서명이라 기본 false. true 로 주면 검증한다.
  runId: RUN_ID,
  eventId: env('EVENT_ID', 'evt-k6-' + RUN_ID), // [A-Za-z0-9_-]{1,64}
  sku: env('SKU', 'VIP'),
  qty: int('QTY', 1), // 주문 1건 수량(최대 10)
  amount: Number(env('AMOUNT', '220000.00')),
  currency: 'KRW',
  vus: int('VUS', 500),
  admitRate: int('ADMISSION_RATE', 50), // queue-service 설정값(QUEUE_ADMISSION_RATE). 폴링 간격 추정에만 쓴다.
  maxWaitSec: int('MAX_WAIT_SEC', 180), // 입장 대기 상한
  buysPerVu: int('BUYS_PER_VU', 3), // VU 당 성공 구매 목표(수요 = VUS x BUYS_PER_VU 가 재고보다 커야 매진 경합이 생긴다)
  maxAttempts: int('MAX_ATTEMPTS', 20), // VU 당 주문 시도 상한(재시도 포함)
  thinkMs: int('THINK_MS', 0),
  retrySleepMs: int('RETRY_SLEEP_MS', 500),
  logKeys: env('LOG_KEYS', 'errors'), // none | errors | all  -> console 에 KEYLOG 줄로 남김(사후 정합성 대조용)
  xffSpread: bool('XFF_SPREAD', false), // true: VU 마다 다른 X-Forwarded-For (P2 결함 이용 — Nginx 가 XFF 를 덮어쓰는 버전에서는 효과 없음, known-limitations 13)
  maxDuration: env('MAX_DURATION', '10m'),
};

export function baseOptions() {
  return {
    insecureSkipTLSVerify: !C.tlsVerify,
    userAgent: 'k6-sre/1.0',
    summaryTrendStats: ['min', 'avg', 'med', 'p(90)', 'p(95)', 'p(99)', 'max', 'count'],
    batch: 300,
    batchPerHost: 300,
    discardResponseBodies: false,
  };
}

export function jsonHeaders(extra) {
  const h = { 'Content-Type': 'application/json' };
  if (C.xffSpread) {
    const v = __VU;
    h['X-Forwarded-For'] = '10.' + ((v >> 16) & 255) + '.' + ((v >> 8) & 255) + '.' + (v & 255);
  }
  if (extra) for (const k in extra) h[k] = extra[k];
  return h;
}

export function mkKey(vu, seq) {
  return 'k6-' + C.runId + '-' + vu + '-' + seq;
}
