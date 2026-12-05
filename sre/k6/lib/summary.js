// handleSummary 공통: JSON 요약을 SUMMARY_PATH 로 쓰고, 임계값 판정과 파생 지표를 함께 남긴다.
import { C } from './config.js';

export function val(data, name, stat) {
  const m = data.metrics[name];
  if (!m || !m.values) return null;
  return m.values[stat] === undefined ? null : m.values[stat];
}

export function count(data, name) {
  const v = val(data, name, 'count');
  return v === null ? 0 : v;
}

// order_ts_ms 의 min/max 로 "첫 주문 시도 ~ 마지막 주문 시도" 길이를 구해 구간 TPS 를 계산한다.
export function orderWindow(data) {
  const mn = val(data, 'order_ts_ms', 'min');
  const mx = val(data, 'order_ts_ms', 'max');
  if (mn === null || mx === null || mx <= mn) return null;
  return (mx - mn) / 1000;
}

export function makeSummary(test, data, extraMeta, derive) {
  const path = __ENV.SUMMARY_PATH || 'summary-' + test + '.json';
  const out = {
    test: test,
    meta: Object.assign(
      {
        base_url: C.base,
        run_id: C.runId,
        event_id: C.eventId,
        sku: C.sku,
        tls_verify: C.tlsVerify,
        xff_spread: C.xffSpread,
        test_run_duration_ms: data.state ? data.state.testRunDurationMs : null,
        // 클러스터 내부 분산 실행(sre/k8s/loadgen)에서만 채워진다. 호스트 실행에서는 null.
        pod_name: __ENV.POD_NAME || null,
        pod_ip: __ENV.POD_IP || null,
        node_name: __ENV.NODE_NAME || null,
        job_index: __ENV.JOB_COMPLETION_INDEX || null,
      },
      extraMeta || {}
    ),
    derived: derive ? derive(data) : {},
    thresholds: {},
    metrics: {},
  };
  Object.keys(data.metrics).forEach((name) => {
    const m = data.metrics[name];
    out.metrics[name] = { type: m.type, contains: m.contains, values: m.values };
    if (m.thresholds) {
      out.thresholds[name] = {};
      Object.keys(m.thresholds).forEach((expr) => {
        out.thresholds[name][expr] = m.thresholds[expr].ok ? 'PASS' : 'FAIL';
      });
    }
  });
  let txt = '\n== ' + test + ' ==\n';
  Object.keys(out.thresholds).forEach((n) => {
    Object.keys(out.thresholds[n]).forEach((e) => {
      txt += out.thresholds[n][e] + '  ' + n + '  ' + e + '\n';
    });
  });
  txt += 'derived: ' + JSON.stringify(out.derived) + '\n';
  txt += 'summary json: ' + path + '\n';
  // SUMMARY_STDOUT=1: 파드에는 파일을 꺼낼 길이 없으므로(읽기 전용 rootfs) 요약 JSON 을 한 줄로 stdout 에 낸다(kubectl logs 로 수거).
  if (__ENV.SUMMARY_STDOUT) txt += 'K6SUMMARY_JSON ' + JSON.stringify(out) + '\n';
  const res = { stdout: txt };
  res[path] = JSON.stringify(out, null, 2);
  return res;
}
