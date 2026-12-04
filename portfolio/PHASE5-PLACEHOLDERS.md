# Phase 5 자리표시 목록 — 모든 자리 채움 (이력용)

> 상태: **16개 자리 모두 처리 완료**(2026-12-04). 값이 채워진 것은 6개(P5-03·04·05·07·10·12), 부분 2개(P5-06·14), 실행하지 않아 "미실행"으로 확정한 것은 P5-01·02·08·09·11·13·15, Gate 5(P5-16)는 독립 검증 미수행이다. 보고서에는 더 이상 `P5-` 표식이 없다.
> 원본: [`sre/reports/README.md`](../sre/reports/README.md). 아래 표는 "무엇을 어디에 채웠나"의 이력이다.

| ID | 처리 | 채운 값 / 상태 (출처) |
|---|---|---|
| P5-01 | 미실행 | 읽기 스파이크 `01-read-spike` 미실행 — RPS·p95 없음 |
| P5-02 | 미실행 | `cache-ratio.sh` 미실행 — 적중률 없음 |
| P5-03 | **채움** | 02: 201 985, TPS 12.15(목표 미달), 503(gw) 4,128 = 72%, 409 248, 429 352, 대기열 p95 11,041 ms ([`02-flash-sale/`](../sre/reports/02-flash-sale/)) |
| P5-04 | **채움** | 02: 초과판매 0 · 중복결제 0 · 장부차 0.00, I3/I4a/c/d FAIL(한계 5, 15건). E4d 만 초과판매 214 |
| P5-05 | **채움** | E3 x3: 쓰기 중단 20.31 / 23.18 / 20.27 s, 유실 0 ([`e3-cnpg-kill/`](../sre/reports/e3-cnpg-kill/)) |
| P5-06 | 부분 | E1 미실행 → MTTR 없음. 한계 5 는 부하에서 4~15건/실행 자연 발생(§3.3) |
| P5-07 | **채움** | E4d: 초과판매 214(재고 600 → PAID 814), 승격 T0+2.79 s. E4a 승격 없음, E4b +204 ([`e4-redis-kill/`](../sre/reports/e4-redis-kill/)) |
| P5-08 | 미실행 | E6 고립: NetworkChaos 미시험 |
| P5-09 | 미실행 | E5 Kafka 브로커 kill 미실행 |
| P5-10 | **채움** | 05: 503 은 동시 60 부터, 파드당 25 초과분 = 503, CB 는 증폭기(G1 확증) ([`05-gateway-burst/`](../sre/reports/05-gateway-burst/)) |
| P5-11 | 미실행 | 백업 restore 미실행 |
| P5-12 | **채움** | 런북 4건: bulkhead-503 · cnpg-primary-failover · redis-failover-oversell · 2026-12-04-host-sleep ([`sre/runbooks/`](../sre/runbooks/)) |
| P5-13 | 미실행 | E2 카나리 지연 주입 미실행 |
| P5-14 | 부분 | 부하·장애 전 구간 Tempo 재시작 0(최종 age 73m). 스팬률·`delete pod` 검증·주문 재조회 미수행 |
| P5-15 | 미실행 | HPA 연쇄(03)·soak(04)·PDB 미실행 (02 중 edge-gateway HPA 3→6 관찰만) |
| P5-16 | 미수행 | Gate 5 독립 검증(`/verify-gate 5`) 미수행 — 구현 측 `smoke.sh prod` 38 PASS, `verify.sh prod` 1건 FAIL(TS-056) |

## Phase 5 후 같이 고친 문장 (완료)

- Abstract · Figure 1 · §3.4 · Figure 17 을 결과 중심으로 교체, 추가 Figure 17a·17b·17c·25.
- TS-046 본문 완성 수치(9/15/20/34분, 유실 0, 수동 조치 4건)로 §4.6·Figure 24 갱신.
- Table 8 에 TS-047~057 추가, 심층 사례 §4.7(TS-054) 추가, Table 10·11·12·14 갱신.
