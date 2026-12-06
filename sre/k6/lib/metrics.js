import { Counter } from 'k6/metrics';

// HTTP 상태코드별 카운터. 201/409/403/429/503 을 각각 따로 센다(합쳐서 "실패" 로 뭉개지 않는다).
// 이름: <prefix>_<status>, 네트워크 오류/타임아웃(status 0) 은 <prefix>_neterr, 목록 밖 코드는 <prefix>_other.
const KNOWN = [200, 201, 202, 204, 400, 402, 403, 404, 409, 422, 429, 500, 502, 503, 504];

export function makeStatusCounters(prefix) {
  const byStatus = {};
  KNOWN.forEach((s) => {
    byStatus[s] = new Counter(prefix + '_' + s);
  });
  const other = new Counter(prefix + '_other');
  const neterr = new Counter(prefix + '_neterr');
  return {
    count(res) {
      const s = res.status;
      if (s === 0) neterr.add(1);
      else if (byStatus[s]) byStatus[s].add(1);
      else other.add(1);
    },
  };
}

export function safeJson(res) {
  try {
    return res.json();
  } catch (e) {
    return null;
  }
}
