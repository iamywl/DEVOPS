// 티켓 풀: setup() 에서 N 명을 입장시켜 두고, VU 들이 (입장 자격은 6시간 유지, 토큰은 5분 TTL — known-limitations 8) 재사용한다.
// 03/04/05 처럼 "대기열 자체가 아니라 그 뒤의 처리량" 을 잴 때 쓴다. 토큰 재사용은 실제 사용자 행동과 다르므로 보고서에 명시한다.
import http from 'k6/http';
import { sleep } from 'k6';
import { C, jsonHeaders } from './config.js';
import { enter, refreshToken } from './flow.js';
import { safeJson } from './metrics.js';

export function buildPool(eventId, n, tag) {
  const tickets = [];
  for (let i = 0; i < n; i++) {
    const userId = 'pool-' + C.runId + '-' + tag + '-' + i;
    let t = null;
    for (let a = 0; a < 20 && !t; a++) {
      const r = enter(eventId, userId);
      if (r.status === 200) {
        const j = safeJson(r);
        t = j && j.ticketId;
      } else {
        sleep(0.5 + Math.random());
      }
    }
    if (t) tickets.push({ ticketId: t, userId: userId, token: null });
    sleep(0.04); // 25 회/초 — 게이트웨이 queue 라우트 제한(IP 당 50 rps)보다 낮게
  }
  // 입장될 때까지 상태 조회 (한 번에 최대 40 건 batch, 라운드마다 1초 휴식)
  const deadline = Date.now() + 240000;
  while (Date.now() < deadline) {
    const pending = tickets.filter((x) => !x.token);
    if (pending.length === 0) break;
    const slice = pending.slice(0, 40);
    const reqs = slice.map((x) => [
      'GET',
      C.base + '/api/queue/' + eventId + '/status?ticketId=' + x.ticketId,
      null,
      { headers: jsonHeaders(), tags: { name: 'queue_status_setup' } },
    ]);
    const rs = http.batch(reqs);
    rs.forEach((res, i) => {
      if (res.status === 200) {
        const j = safeJson(res);
        if (j && j.admitted && j.admissionToken) slice[i].token = j.admissionToken;
      }
    });
    sleep(1);
  }
  return tickets.filter((x) => x.token);
}

// VU 단위 토큰 캐시 (VU 전역 상태 — 같은 VU 의 반복 사이에 유지된다)
const cache = {};
export function tokenFor(eventId, t) {
  const c = cache[t.ticketId];
  const now = Date.now();
  if (c && now - c.at < 240000) return c.token;
  const fresh = c ? refreshToken(eventId, t.ticketId) : t.token;
  cache[t.ticketId] = { token: fresh || (c && c.token) || t.token, at: now };
  return cache[t.ticketId].token;
}
