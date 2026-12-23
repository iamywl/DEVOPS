# 런북: PostgreSQL primary 종료 후 쓰기 중단 27~33초 (E3)

> 이 런북의 약 20초는 2026-12-04 값이고, 첫 성공 요청을 보낸 때까지만 센 것이다. 첫 성공 응답까지 다시 세면 23.3~24.5초이고, 2026-12-23 재측정(주문 0.2.13)은 27.0~33.1초다. 클라이언트 재시도는 40초 이상으로 잡는다. [결과](../reports/e3-cnpg-kill-0.2.13/README.md)

| 항목 | 내용 |
|---|---|
| 발생 일시 / 실험 | 2026-12-04 16:45~16:50 KST · E3 · RUN `20261204T164509`, `...164751`, `...164933` |
| 원본 증거 | `sre/reports/e3-cnpg-kill/<run>/{mttr.json,probe-gw-order.tsv,state-cnpg.tsv,lostcheck.txt,timelines.txt}` |
| 연결된 알려진 한계 | 9 (CP 생존 조건), S2(분기: 재현 안 됨) |
| 영향 | 쓰기 MTTR 20.31 / 23.18 / 20.27 s, 읽기·대기열 무중단, 201 응답 148건 유실 0 |

## 1. 한눈에

```mermaid
flowchart LR
    S["증상\n주문 쓰기 503 x4~5\n20s"] --> C["원인\nprimary 종료 → CNPG 승격 ≈22s\n(성공 판정 후 rw 엔드포인트 전환)"]
    C --> F["해결\n자동(오퍼레이터)\n옛 primary 재조인 33~43s"]
    F --> P["재발방지\n쓰기 재시도 윈도우 ≥30s\n승격 시간 SLO 알람"]
```

## 2. 증상과 타임라인 (T0 기준 초)

```mermaid
sequenceDiagram
    participant P as 프로브(1Hz)
    participant C as CNPG
    Note over C: T0 primary 삭제
    P->>C: 쓰기 실패(첫 실패 0.15~1.32s, 3s 타임아웃)
    Note over C: 21.9~22.3s currentPrimary 변경 = rw 전환
    P->>C: 연속 5회 성공
    Note over C: 33~43s healthy 3/3
```

## 3. 원인

- 확인: `state-cnpg.tsv`, `mttr.json` 의 구간 값(승격 22.32/21.88/22.22). 20s 대 승격 지연 자체의 내부 단계(failover delay·promote)는 분해하지 않았다.

## 4. 해결

- 수동 조치 없음. 3회 모두 오퍼레이터가 복구. 유실 점검: `lostcheck.txt` 55/55, 46/46, 47/47. 복제 `streaming/quorum` x2.

## 5. 재발방지

- 쓰기 클라이언트 타임아웃/재시도를 승격 시간(~22s)보다 길게. 단 컨트롤 플레인이 죽은 상태의 승격 불가(한계 9)는 이 실험이 다루지 않는다.
