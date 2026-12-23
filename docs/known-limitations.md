# 알려진 한계 — 코드 대조로 찾은 것과 현재 상태

> **한 줄 결론**: 2026-12-04 `edudoc/` 검토에서 찾은 11건 중 **2·4·5·11 은 수정, 3 은 완화**됐고 **1·6·7·8·9·10 은 그대로 남아 있다.** 14(조회 캐시로 1~2초 늦음)는 감수하기로 했다. 2026-12-22 에 12(결제 금액 미대조)와 13(`X-Forwarded-For` 위조)을 추가했고 둘 다 0.2.9 로 **dev·prod 에 배포해 확인**했다.
>
> 상태 열은 2026-12-23 에 현재 코드와 기존 실측 기록을 대조한 것이다. 장애 주입 실험은 다시 돌리지 않았다. 각 절의 본문은 **발견 당시(2026-12-04) 기록**이라 줄 번호가 현재 코드와 다를 수 있다.

이 문서는 [`docs/troubleshooting/README.md`](./troubleshooting/README.md) 와 성격이 다르다.

| | 트러블슈팅 로그 (TS-NNN) | 이 문서 |
|---|---|---|
| 어떻게 찾았나 | 실행했더니 터졌다 | 코드를 읽고 대조했다 |
| 상태 | 대부분 수정 완료 | 항목별로 다름 — 아래 요약표의 상태 열 |
| 증거 | 실패 로그 → 통과 로그 | 코드 경로와 줄 번호 + 일부는 장애 주입 실험(각 절의 "실험 결과") |

## 왜 테스트가 못 잡았나

```mermaid
flowchart LR
    T["통합 테스트의 공통 조건\n저장소 1대, 죽지 않음\n서비스 1개씩, 프로세스 죽지 않음"] --> OK["그 조건 안에서는 불변식 성립\n(실행으로 확인)"]
    T -.->|"조건 밖"| G1["저장소가 교체되는 순간\n한계 2 · 3 · 9"]
    T -.->|"조건 밖"| G2["프로세스가 중간에 죽는 순간\n한계 4 · 5"]
    T -.->|"조건 밖"| G3["서비스와 서비스 사이\n한계 1 · 6 · 7"]
    T -.->|"조건 밖"| G4["시뮬레이션 부품 · 운영 정책\n한계 8 · 10 · 11"]
    style OK fill:#d5f5e3,stroke:#1e8449
    style G1 fill:#fadbd8,stroke:#c0392b
    style G2 fill:#fadbd8,stroke:#c0392b
    style G3 fill:#fadbd8,stroke:#c0392b
    style G4 fill:#fdebd0,stroke:#b9770e
```

**Figure L.1** — 테스트가 통과한 범위(초록)와, 그 바깥에서 코드 대조로 찾은 한계의 네 무리. 점선은 "테스트가 다루지 않는 영역"이다.

## 요약표

| # | 한 줄 요약 | 깨질 수 있는 약속 | 심각도(판단) | 상태(2026-12-23) |
|---|---|---|---|---|
| [1](#l1) | 대사가 장부 DB 안의 두 표만 비교해 **유실된 이벤트를 못 찾는다** | 장부 오차 0 | 높음 | 미수정 |
| [2](#l2) | Redis 페일오버 시 **응답한 재고 차감이 사라질 수 있고**, PG 에서 재고를 재구성하는 절차가 없다 | 초과판매 0 | 높음 | **수정** — PG 좌석 상한(TS-062·110), 재측정 초과판매 0 |
| [3](#l3) | Redis 에 `min-replicas-to-write` 가 없어 고립된 옛 주가 쓰기를 받는다 | 초과판매 0 | 중간 | **완화** — `min-replicas-to-write 1`(TS-123), 유실 창 약 10초는 남음 |
| [4](#l4) | 결제·확정이 최종 트랜잭션보다 먼저 실행되고, 고아가 된 `INITIATED`/`IN_PROGRESS` 를 정리하는 작업이 없다 | 중복결제 0, 주문 누락 | 높음 | **수정** — 재시도 때 환불, 재시도가 없으면 15분 뒤 자동 환불(주문 0.2.15, TS-146). 실제 결제사로는 미확인 |
| [5](#l5) | 확정 응답이 유실되면 **환불됐지만 좌석은 팔린 상태**로 남는다 | 재고 정합성 | 중간 | **수정** — 확정 취소 보상(TS-063), 재측정 잔존 0 |
| [6](#l6) | 서로 다른 토픽 사이의 이벤트 순서는 보장되지 않는다 | 수신 측 가정 | 낮음~중간 | 미수정 |
| [7](#l7) | 재시도→DLQ 경로는 3개 토픽뿐. 나머지 2개는 설정이 빠지면 조용히 버린다 | 감사 기록 완전성 | 낮음~중간 | 미수정 — K8s 는 env 로 보완 |
| [8](#l8) | 입장 토큰은 1회용이 아니고 입장 자격이 6시간 넘게 유지될 수 있다. `userId` 는 미인증 | 대기열 공정성 | 중간 | 미수정 |
| [9](#l9) | 컨트롤 플레인이 클러스터당 1대라 죽은 동안 PG 자동 승격이 안 된다 | 복구 시간 목표 | 중간 | 미수정 |
| [10](#l10) | 모의 결제기의 멱등성 근거가 프로세스 메모리 맵이다. 환불은 같은 주문의 다음 청구만 막는다 | 중복결제 0 (검증 불가) | 높음(운영 전 필수) | 미수정 (모의 부품) |
| [11](#l11) | Spring Framework 6.2.19 의 CRITICAL CVE 가 이미지당 2건 남아 있다 | CRITICAL 0 | 높음 | **수정** — Boot 4.0.10 / Framework 7.0.11(TS-066) |
| [12](#l12) | 결제 금액을 클라이언트가 정하고 서버가 가격과 대조하지 않았다 | 결제 금액 정확성 | 높음 | **수정** — dev·prod 0.2.9 확인 |
| [13](#l13) | K8s Nginx 가 `X-Forwarded-For` 를 덧붙여 IP 기준 요청 제한을 우회할 수 있었다 | 요청 제한 | 중간 | **수정** — dev·prod 확인 |
| [14](#l14) | 조회 응답이 보통 1~2초 늦을 수 있고, 캐시로 답한 요청은 추적과 카탈로그 지표에 남지 않는다 | 조회 최신성, 관측 | 낮음~중간 | 수용 — 1초 엣지 캐시의 대가(2026-12-23) |

심각도는 이 문서 작성자의 판단이며 측정값이 아니다.

---

<a id="l1"></a>

## 1. 대사는 유실된 이벤트를 찾지 못한다

**결론**: 매일 도는 대사가 비교하는 두 기록은 **둘 다 같은 `order.paid` 이벤트에서, 같은 트랜잭션으로** 만들어진다. 이벤트가 장부 서비스에 도착하지 않으면 양쪽 다 비어 있어 `MATCHED` 가 나온다.

- **근거**
  - 대사 SQL 이 읽는 표는 `order_paid_projection` 과 `ledger_posting` 뿐이다 — `services/settlement-ledger-service/src/main/java/com/devops/ticketing/ledger/ReconciliationService.java:34-43`, `:91-95`
  - 그 두 표는 한 트랜잭션에서 함께 쓰인다 — `LedgerPostingService.java:69-77` (`tx.execute` 안에서 projection → journal_entry → ledger_posting 순서로 INSERT)
- **영향**: Outbox 릴레이 미배달, 토픽 보관 기간(7일) 초과, 컨슈머가 건너뛴 이벤트 등으로 결제 완료 주문이 장부에 빠져도 대사는 "차이 0"을 보고한다. 대사가 잡는 것은 장부 DB 내부의 불일치(전표 일부 누락, 수동 조작)까지다.
- **고치려면**: 주문 서비스 DB 의 `PAID` 주문(권위 있는 원천)과 장부의 분개를 날짜 단위로 직접 대조하는 **교차 대사**를 추가한다. 서비스 간 DB 를 직접 읽지 않으려면 주문 서비스가 일별 합계(건수·금액)를 API 나 별도 이벤트로 내고 장부가 그것과 비교한다.

<a id="l2"></a>

## 2. Redis 페일오버 시 재고 차감이 사라질 수 있다

> **수정됨** — PG 의 좌석 버킷이 `CHECK (sold <= capacity)` 로 확정을 최종 방어하고, 초과분은 `CAPACITY_EXCEEDED` 로 거절·환불한다(`V2`·`V3` 마이그레이션, `ReservationService.confirm`). Redis 카운터 재구성(`rebuildStock`)도 추가됐다. 같은 조건의 E4d 재측정 2회: 재고 600 에 PAID 599 / 600, 초과판매 0(`sre/reports/README.md` §6). Redis 의 비동기 복제 유실 자체는 남아 있다.

**결론**: "초과판매 0"은 **Redis 가 응답한 쓰기를 잃지 않는 동안**에만 성립한다. 복제는 비동기이고 디스크 기록은 1초 간격이라, 주가 죽어 교체되면 직전 차감·예약이 사라지고 그만큼 재고가 되살아난다. **그래서 앱 0.2.0 부터 PostgreSQL 의 총좌석 상한이 초과분의 확정을 거절하고 환불한다**(TS-062, 같은 실험에서 초과판매 214 → 0). 아래 근거와 영향은 고치기 전(12-04, 앱 0.1.x) 기준이다.

- **근거 (수정 전)**
  - `appendonly yes` / `appendfsync everysec` — `infra/data-ha/base/redis/scripts/init.sh:16-17` (Redis 복제는 기본적으로 비동기이며 이를 바꾸는 설정이 없다)
  - PG 의 재고 표는 `total_quantity`, `sold_quantity` 각각 `>= 0` 검사만 있고 둘을 비교하는 제약이 없다 — `services/inventory-lock-service/src/main/resources/db/migration/V1__inventory_schema.sql:5-6`
  - 확정 경로는 `total_quantity` 를 0 으로 넣고 `sold_quantity` 만 더한다 — `ReservationService.java:86-87`
  - PG 기록으로 Redis 재고를 다시 세우는 코드가 없었다. 지금은 `ReservationService.rebuildStock` 이 있다
- **영향**: 페일오버 직전 약 1초 안에 성공 응답을 받은 예약 수만큼 초과판매가 가능하다. 실제 규모는 **미측정**(장애 주입 실험 필요).
- **고치려면**: ① 총 좌석 수를 PG 에 권위 있는 값으로 저장하고 `sold_quantity <= total_quantity` 제약으로 **확정 시점에 최종 방어**한다(초과분은 확정 실패 → 환불). ② 페일오버 감지 시 `남은 재고 = 총 좌석 − 확정 판매 − 살아 있는 예약` 으로 Redis 를 재구성하는 절차를 둔다. ③ 예약 응답 전에 `WAIT 1 <ms>` 로 복제 확인을 기다리는 방법도 있다(지연 증가와 맞바꾼다).
- **실험 결과(2026-12-04)**: **재현됨.** 재고 600·60 VU 에 master `pod-failure 45s` 를 부하 중 주입(Sentinel 승격 T0+2.79s) → PAID 814, **초과판매 214**, DB sold 826, 중복결제 0·장부차 0. 재고 3,000 실행은 보존식 +204(판매 한도는 안 넘음). 파드를 단순 kill 하면 7초 만에 복귀해 승격이 안 일어나 유실 없음. `sre/reports/README.md` 3.5, `sre/reports/e4-redis-kill/`. 메커니즘(복제 지연 가설)은 미확정.

<a id="l3"></a>

## 3. 고립된 옛 Redis 주가 쓰기를 받는다

> **완화됨** — `min-replicas-to-write=1`, `min-replicas-max-lag=10` 적용(`infra/data-ha/base/redis/kustomization.yaml`, TS-123). 쓰기 거부는 0.2.6 부터 503 으로 나간다. 고립 직후 약 10초 동안의 쓰기는 여전히 유실될 수 있다. 아래 "미실행" 이후 E6 을 실행해 수정 전 보존식 차이 +59 를 관측했다(TS-103).

**결론**: Sentinel 쿼럼은 "승격이 두 곳에서 일어나는 것"만 막는다. 네트워크에서 고립된 옛 주는 강등 사실을 모른 채 쓰기를 받아 성공으로 응답하고, 복구 시 그 쓰기는 버려진다.

- **근거**: `sentinel monitor … 2`(쿼럼 2) — `infra/data-ha/base/redis/scripts/init.sh:39`. `min-replicas-to-write` / `min-replicas-max-lag` 는 `infra/data-ha/` 전체에 없다(검색 결과 0건).
- **영향**: 분단 동안 옛 주에 붙어 있던 클라이언트의 재고 차감·대기열 등록이 유실된다(한계 2 와 같은 결과, 다른 원인).
- **고치려면**: `min-replicas-to-write 1` + `min-replicas-max-lag` 를 설정해 복제본이 안 보이면 쓰기를 거절하게 한다. 대가는 가용성이다(복제본 장애가 쓰기 중단으로 이어진다).
- **실험 결과(2026-12-04)**: 미실행(NetworkChaos 제외, D7).

<a id="l4"></a>

## 4. 결제·확정 후 저장 전에 죽은 주문을 정리하는 장치가 없다

> **수정됨(2026-12-23, 주문 0.2.15)** — 같은 키로 재시도하면 완료하거나 환불하고, 재시도가 없으면 정리 작업이 15분 뒤 환불하고 좌석을 돌려놓는다(`AbandonedOrderRecovery`, `OrderService.abandon`). prod 에서 서버를 죽여 끊긴 11건이 모두 정리됐다([E7](../sre/reports/e7-refund-drill/README.md)). **남은 것**: 0.2.13 이하가 만든 결제 기록은 키가 없어 고객이 재시도해야 정리된다. 실제 결제사의 취소는 확인하지 못했다. 아래는 고치기 전 기록이다.

**결론**: 실제 결제 호출과 예약 확정은 주문을 저장하는 최종 트랜잭션보다 **먼저** 실행된다. 그 사이에 프로세스가 죽으면 "돈은 나갔고 좌석은 확정됐는데 주문·이벤트는 없는" 상태가 남고, 복구는 **클라이언트가 같은 키로 재시도할 때만** 일어난다.

- **근거**
  - 순서: `payments` 에 `INITIATED` INSERT → `gateway.charge` → `inventory.confirm` → 그 뒤에야 최종 트랜잭션(`OrderService.java` 의 `execute` → `finish`)
  - 인계 조건은 "오래됐는가"뿐이다 — `IdempotencyStore.claim` (`locked_at` 비교로 `IN_PROGRESS` 를 넘겨받음)
  - `order-payment-service` 의 주기 작업은 `COMPLETED` 키의 보관 기간 정리 하나뿐이다(`IdempotencyStore.purgeOld`). `INITIATED` 결제나 오래된 `IN_PROGRESS` 키를 찾아 마무리·환불하는 작업은 없다
- **영향**: 재시도가 오지 않으면 결제된 주문이 영구 누락된다(그리고 한계 1 때문에 대사도 못 잡는다). 60초 인계는 "죽었는지"를 확인하지 않으므로 아주 느린 원래 요청과 인계받은 요청이 동시에 진행될 수 있다.
- **실제 발생(2026-12-23)**: 과부하로 파드가 죽은 시험에서 끊긴 주문 301건이 남았다. 같은 멱등키로 재시도하자 301건 모두 정상 완료됐다. 좌석이 남아 있을 때는 재시도로 복구된다는 것을 확인했지만, 자동으로 해 주는 작업은 당시 없었다(TS-143). 매진된 뒤의 재시도가 돈만 나간 채 `SOLD_OUT` 으로 끝나던 결함도 고쳤다(TS-146). 확정 뒤 10분이 지난 재시도는 재고 0.2.14 부터 안전하다(TS-139). 단, DB 저장이 24시간 넘게 실패하면 Redis 기록도 사라진다.
- **고치려면**: ① 일정 시간 넘은 `INITIATED` 결제를 결제사에 조회해 확정/환불하는 **정리 작업**을 둔다. ② 결제 호출 전에 "결제 시도 중" 상태를 주문과 함께 먼저 커밋해 고아를 식별 가능하게 한다. ③ 인계 시 원 소유자의 생존을 확인할 수 있게 주기적 갱신(heartbeat)을 둔다.

<a id="l5"></a>

## 5. 확정 응답이 유실되면 환불됐지만 좌석은 팔린 상태로 남는다

> **수정됨** — 환불 전에 예약 상태를 조회하고(`OrderService.execute`), `payment.failed` 보상이 확정된 예약도 취소한다(`ReservationService.compensate`). 재측정에서 I4d 는 E4d 2회 0 / 0, 02 3회 0 / 0 / 0(`sre/reports/README.md` §6).

**결론**: 재고 서비스에서 확정은 성공했는데 응답만 유실되면, 주문 서비스는 실패로 보고 환불과 `payment.failed` 를 내보낸다. 그러나 보상(`release.lua`)은 **이미 확정된 예약에는 아무것도 하지 않는다.**

- **근거**
  - 확정 호출이 `UnavailableException` 이면 환불 경로로 간다 — `OrderService.execute`
  - `release.lua` 는 만료 목록에서 `ZREM` 이 1을 돌려줄 때만 재고를 복원한다. 확정된 예약은 이미 그 목록에서 빠져 있다 — `services/inventory-lock-service/src/main/resources/lua/release.lua:5-10`
  - 같은 이유로 `sweep.lua` 의 회수 대상도 아니다
- **영향**: 초과판매의 반대(**미판매**). 돈은 돌려줬는데 좌석은 영구히 "판매됨"이다. 부수적으로 결제 행은 `REFUNDED` 가 아니라 `FAILED` 로 기록된다(당시 코드).
- **고치려면**: 보상 이벤트 수신 시 예약이 `CONFIRMED` 면 **확정 취소**(PG 판매 수량 감소 + Redis 재고 복원)를 수행하는 경로를 추가한다. 또는 확정 요청이 불확실하게 끝나면 환불 전에 예약 상태를 조회한다.
- **실험 결과(2026-12-04)**: **재현됨, 부하에서 자연 발생.** 05·02 계열 6회 실행 모두 `INVENTORY_CONFIRM_FAILED` 로 환불된 주문의 좌석이 확정된 채 남음(7/15/14/4/5/12건, I4d). 02(500 VU, 재고 1,000)에서 15건 = 1.5%. `sre/reports/README.md` 3.3.

<a id="l6"></a>

## 6. 서로 다른 토픽 사이의 순서는 보장되지 않는다

**결론**: `order.created` 와 `order.paid` 는 다른 토픽이라 키가 같아도 순서 보장이 없다. 같은 토픽 안에서도 릴레이의 발송 방식 때문에 실패 시 순서가 바뀔 수 있다.

- **근거**
  - 토픽이 다르다 — `services/common/src/main/java/com/devops/ticketing/common/event/Topics.java:7-8`
  - 릴레이는 묶음 전체를 먼저 `kafka.send` 로 내보낸 뒤 확인을 차례로 기다린다. i 번째가 실패해도 i+1 번째는 이미 들어갔을 수 있다 — `OutboxRelay.java:88-108`
  - `FOR UPDATE SKIP LOCKED` 로 여러 릴레이가 서로 다른 묶음을 동시에 보낸다(묶음 간 순서 없음)
- **영향**: "결제됨"이 "생성됨"보다 먼저 도착할 수 있다. 현재 수신자(감사 기록, 원장)는 이벤트를 독립적으로 처리해 직접적인 오류는 확인되지 않았지만, 순서를 가정하는 수신자가 추가되면 버그가 된다.
- **고치려면**: 수신 측이 순서에 의존하지 않게 만든다(현재 방침을 문서로 고정). 순서가 꼭 필요하면 한 주문의 이벤트를 한 토픽에 모으고, 릴레이를 "앞 확인 후 다음 발송"으로 바꾼다(처리량 감소).

<a id="l7"></a>

## 7. 재시도→DLQ 경로는 3개 토픽뿐이고, 나머지는 설정에 달려 있다

**결론**: `order.paid`, `payment.failed`, `ledger.posted` 만 재시도 토픽을 거쳐 DLQ 로 간다. `order.created`, `inventory.released` 는 `KAFKA_DLQ_ONLY_TOPICS` 가 설정돼 있으면 DLQ 로 직행하고, **설정이 비어 있으면(애플리케이션 기본값) 로그·카운터만 남기고 버린다.**

- **근거**
  - 재시도 가능 토픽 집합 — `Topics.java:17`
  - 라우팅 결정: 어느 집합에도 없으면 `null`(= 버림) — `services/common/src/main/java/com/devops/ticketing/common/kafka/RetryDlqSupport.java:29-38`
  - 기본값은 빈 문자열 — `services/notification-audit-worker/src/main/resources/application.yml:31-33`
  - 쿠버네티스 배포와 로컬 compose 는 값을 넣는다 — `infra/k8s/base/notification-audit-worker/deployment.yaml:46-47`, `services/docker-compose.local.yml:280`
- **영향**: 환경 변수 하나가 빠지면 감사 기록이 조용히 누락된다. 안전한 쪽이 기본값이 아니다.
- **고치려면**: 기본값을 `order.created,inventory.released` 로 바꿔 "설정을 빼먹어도 안전"하게 한다. 버림 카운터(`kafka.consumer.dropped`)에 경보를 건다.

<a id="l8"></a>

## 8. 입장 토큰은 1회용이 아니고, 입장 자격은 6시간 유지된다

**결론**: 토큰 TTL 5분은 "유출된 토큰 한 장"의 수명일 뿐이다. 한번 입장한 티켓은 그 공연에 마지막 입장이 있은 뒤 6시간까지(입장이 이어지면 계속 연장된다, `admit.lua:14`) 상태 조회 때마다 새 토큰을 받고, 토큰은 유효한 동안 여러 번 쓸 수 있다. 대기열 재진입 방지에 쓰는 `userId` 는 인증되지 않은 클라이언트 입력이다.

- **근거**
  - 게이트웨이는 서명·만료·공연 일치만 검사한다(사용 횟수 기록 없음) — `services/edge-gateway/src/main/java/com/devops/ticketing/gateway/AdmissionTokenFilter.java:76`
  - 입장 완료 집합의 수명은 코드에 고정된 `6 * 3600L` 초 — `services/queue-service/src/main/java/com/devops/ticketing/queue/AdmissionScheduler.java:39`
  - 입장 완료면 조회마다 새 토큰 발급 — `QueueService.java:30-33`
  - `userId` 는 요청 인자를 그대로 해시 키로 쓴다 — `services/queue-service/src/main/resources/lua/enter.lua:1-11`
- **영향**: 입장한 한 명이 그동안 계속 주문할 수 있고(요청 수 제한과 멱등 키에만 의존), `userId` 를 바꿔 가며 여러 번 줄 설 수 있다.
- **고치려면**: 주문 성공 시 티켓을 입장 완료 집합에서 제거(또는 사용 횟수 제한)하고, `userId` 를 인증 토큰(OIDC)에서 꺼내도록 게이트웨이에서 강제한다. 6시간은 설정값으로 빼서 공연별로 조정한다.

<a id="l9"></a>

## 9. 컨트롤 플레인이 1대라 죽은 동안 PostgreSQL 자동 승격이 안 된다

**결론**: PostgreSQL 승격은 CloudNativePG 오퍼레이터가 쿠버네티스 API 를 통해 수행한다. 컨트롤 플레인이 클러스터당 1대이므로, 그 VM 이 죽어 있는 동안에는 주가 죽어도 자동 승격이 일어나지 않는다.

- **근거**: 클러스터마다 `cp` 역할 노드가 1개 — `infra/cluster/clusters.conf:4,7,9`. (오퍼레이터가 API 서버에 의존한다는 것은 CloudNativePG 의 일반 동작에 근거한 판단이며 **이 클러스터에서 실험하지 않았다.**)
- **영향**: "CNPG Primary Failover MTTR < 30초" 목표는 컨트롤 플레인이 살아 있다는 조건에서만 의미가 있다. 컨트롤 플레인 VM 과 PG 주가 같은 시간대에 장애 나면 수동 개입이 필요하다.
- **고치려면**: 컨트롤 플레인을 3대(etcd 과반수)로 늘린다. 메모리는 6대 × 3GB = 18GB 추가(71 → 89GB)로 128GB 안에 들어오지만 vCPU 초과 할당이 2.25배 → 3배가 된다. 최소한 이 제약을 SLO 문서에 명시한다.
- **실험 결과(2026-12-04)**: 컨트롤 플레인이 살아있는 조건에서 primary 종료 3회: 쓰기 MTTR 23.3/24.5/24.0 s(첫 성공 응답까지, TS-144), 승격 ≈22s, RPO 0(201 응답 148건 전부 존재). CP 장애 조건은 미실행(D6).

<a id="l10"></a>

## 10. 모의 결제기의 멱등성은 프로세스 메모리에만 있다

**결론**: "같은 주문 번호의 결제 요청은 한 번만 청구된다"의 근거가 `ConcurrentHashMap` 이다. 프로세스가 재시작하거나 인스턴스가 둘이면 사라진다. 환불도 같은 주문의 다음 청구를 막는 표시일 뿐, 돈이 돌아갔다는 증거는 아니다.

- **근거**: `SIMULATION - NOT A REAL PAYMENT PROVIDER` 주석, `charges` 맵, `computeIfAbsent` 로 중복 청구 방지, `refund` 는 같은 주문의 다음 청구를 막기만 함(`MockPaymentGateway.java`) — 모두 `services/order-payment-service/src/main/java/com/devops/ticketing/order/`
- **영향**: 통합 테스트의 "결제 호출 1회"는 **주문 서비스가 결제기를 한 번만 불렀다**는 증거이지, 재시작·다중 인스턴스 상황에서 중복 청구가 없다는 증거가 아니다. 한계 4 의 인계 경합에서 중복 청구를 막아 주는 것은 실제 결제사의 멱등 키 지원이어야 한다.
- **고치려면**: 실제 결제사 연동 시 결제사의 멱등 키 API 에 주문 번호를 전달하고, 환불을 실제로 구현해 `REFUNDED` 상태를 기록한다. 그 전까지 "중복결제 0"은 **주문 서비스 내부 기록 기준**이라고 한정해 표현한다.

<a id="l11"></a>

## 11. Spring Framework 6.2.19 의 CRITICAL CVE 2건 (이미지당)

> **수정됨** — Spring Boot 4.0.10 / Framework 7.0.11 로 올려 서비스 이미지 7개 CRITICAL 0 · HIGH 0(TS-007, TS-066).

**결론**: 패치 가능한 라이브러리는 전부 올렸지만, Spring Framework 6.2 계열에는 수정 버전이 없어 CRITICAL 이 이미지마다 2건 남는다.

- **근거**: `docs/evidence/phase2/trivy/*.json` — 웹 서비스 6개는 `spring-webmvc` 의 `CVE-2026-47884`, `CVE-2026-47890`; `edge-gateway` 는 `spring-webflux` 의 `CVE-2026-47890`, `CVE-2026-47892`. `FixedVersion` 은 모두 `7.0.9`. 상세는 [TS-007](./troubleshooting/README.md).
- **영향**: "Trivy CRITICAL 0" 게이트 미충족. 각 CVE 가 이 서비스들의 실제 사용 경로에서 악용 가능한지는 **분석하지 않았다.**
- **고치려면**: Spring Boot 4.x(Framework 7) 로 마이그레이션한다(Spring Cloud Gateway·Redisson·Micrometer 호환성 확인 필요). 그 전에는 CVE 별 영향 분석(해당 기능 사용 여부)을 문서화하고, 무시 목록으로 숫자만 0 으로 만들지 않는다.

<a id="l12"></a>

## 12. 결제 금액을 클라이언트가 정한다 (2026-12-22 추가, 저장소 수정)

**결론**: 주문 API 는 요청 본문의 `amount` 를 그대로 결제했다. 이제 재고 서비스가 **좌석을 잡기 전에** 금액이 `단가 × 수량`(KRW)과 같은지 확인하고, 다르면 422 로 거절한다.

```mermaid
sequenceDiagram
    participant C as 클라이언트
    participant O as order-payment
    participant I as inventory-lock
    C->>O: POST /api/orders (amount)
    O->>I: 예약 요청 (amount, currency 포함)
    alt 금액 ≠ 단가 × 수량, 또는 단가 없음
        I-->>O: 422 PRICE_MISMATCH / PRICE_NOT_SET
        O-->>C: 422 (예약·결제·주문 없음, 멱등키 해제)
    else 일치
        I-->>O: 201 예약
        O->>O: 결제 → 확정 → 저장
        O-->>C: 201 PAID
    end
```

**Figure L.2** — 금액 확인은 예약보다 먼저라서 거절해도 되돌릴 것이 없다.

| 요청 (단가 220,000원) | 응답 | 재고 · 결제 |
|---|---|---|
| 1장에 0.01원 | 422 `PRICE_MISMATCH` | 변화 없음 |
| 2장에 1장 값 | 422 `PRICE_MISMATCH` | 변화 없음 |
| 통화 `VND` | 422 `PRICE_MISMATCH` | 변화 없음 |
| 단가 없는 상품 | 422 `PRICE_NOT_SET` | 변화 없음 |
| 1장에 220,000원 (첫 요청의 키 재사용) | 201 `PAID` | 재고 10 → 9, 결제 1건 |

- **측정**: 2026-12-22 로컬 Docker 에서 게이트웨이·대기열·주문·재고 서비스를 실제로 연결했다. 원문: [`orders.txt`](./evidence/price-xff-20261222/orders.txt). 이어서 dev 클러스터에서 전후를 비교했다. 0.2.7 은 1장 0.01원 주문을 `PAID` 로 처리했고([전](./evidence/price-xff-20261222/dev-before-0.2.7.txt)), 0.2.9 는 네 가지 모두 422 로 거절했다([후](./evidence/price-xff-20261222/dev-after-0.2.9.txt)). prod 0.2.9 에서도 네 가지 모두 422, 올바른 금액은 결제 1건이었다([prod](./evidence/price-xff-20261222/prod-after-0.2.9.txt)).
- **구현**: 단가는 재고 적재 API 의 `unitPrice` 로 받아 `item_price`(`V4__item_price.sql`)에 저장한다. 검사는 `ItemPrices.requireExact`.
- **배포할 때**: 두 서비스는 어느 쪽을 먼저 올려도 된다(구버전 주문 서비스는 금액을 보내지 않아 검사를 건너뛴다). 단, 둘 다 올라간 뒤에는 **단가 없이 적재한 기존 상품의 주문이 전부 거절**되므로 `unitPrice` 를 넣어 다시 적재해야 한다. 재적재는 판매 수량을 0 으로 되돌리므로 판매 중인 상품은 `item_price` 에 직접 넣는다.
- **남은 점**: 카탈로그 DB 의 표시 가격과 `item_price` 는 따로 관리되어 어긋날 수 있다(어긋나면 주문이 거절된다). 다른 파드에는 가격 변경이 최대 5초 늦게 반영된다.

<a id="l13"></a>

## 13. `X-Forwarded-For` 위조로 IP 기준 요청 제한 우회 (2026-12-22 추가, 저장소 수정)

**결론**: 게이트웨이는 `X-Forwarded-For` 의 첫 값을 요청 제한 키로 쓴다. 로컬 Nginx 는 이 헤더를 덮어썼지만 K8s Nginx 는 덧붙여서, 클라이언트가 보낸 값이 첫 값으로 남았다. K8s 설정도 `$remote_addr` 로 덮어쓰게 고쳤다.

```mermaid
flowchart LR
    C["클라이언트<br/>XFF: 1.2.3.4"] --> B["수정 전 (덧붙임)<br/>1.2.3.4, 실제 IP"] --> K1["제한 키 = 1.2.3.4<br/>요청마다 바꾸면 우회"]
    C --> A["수정 후 (덮어씀)<br/>실제 IP"] --> K2["제한 키 = 실제 IP"]
```

**Figure L.3** — 같은 위조 요청이 수정 전후에 만드는 제한 키.

| 요청 (8080 · 8443 동일) | 수정 전 업스트림이 받은 값 | 수정 후 |
|---|---|---|
| 헤더 없음 | `127.0.0.1` | `127.0.0.1` |
| `X-Forwarded-For: 1.2.3.4` | `1.2.3.4, 127.0.0.1` | `127.0.0.1` |

- **측정**: 2026-12-22 로컬 Docker, `nginx:1.28-alpine` 에 저장소의 `nginx.conf` 를 넣고 업스트림이 헤더를 그대로 돌려주게 했다. 이어서 게이트웨이 0.2.7 을 붙여 요청마다 다른 위조 헤더로 30회 보냈다(시험용 제한 1 r/s, burst 5): **수정 전 30건 모두 통과, 수정 후 5건 통과 · 25건 429**([`rate-limit.txt`](./evidence/price-xff-20261222/rate-limit.txt)). dev 클러스터에서는 운영 제한값(50 r/s, burst 100) 그대로 위조 헤더 180건을 약 0.5초에 보내 429 가 **0건 → 80건**이 됐다. prod 에서는 같은 180건 중 15건이 429 였다. 제한은 게이트웨이 파드마다 따로 세므로 4파드인 prod 는 전체 한도가 더 크다.
- **범위**: 카탈로그·대기열처럼 IP 를 키로 쓰는 라우트. Nginx 자체 제한(IP 당 100 r/s)은 `$binary_remote_addr` 기준이라 원래 우회되지 않았다.
- **부작용**: k6 의 `XFF_SPREAD` 옵션은 이 결함을 이용해 VU 별로 키를 나눴으므로 이제 효과가 없다. 부하 시험은 `sre/k8s/loadtest-overlay` 의 제한 상향을 쓴다. Nginx 앞에 다른 프록시를 두면 `real_ip` 설정이 필요하다.

---

<a id="l14"></a>
## 14. 엣지 캐시 때문에 조회가 보통 1~2초 늦고 관측에서 빠진다 (2026-12-23 추가, 수용)

**결론**: 읽기 목표를 맞추려고 Nginx 에 `/api/catalog/` 1초 캐시를 두었다. 실제 예약은 재고 서비스가 따로 확인하므로 초과판매로 이어지지 않지만, 화면의 정보가 잠시 옛값일 수 있다.

```mermaid
flowchart LR
  U["조회"] --> N{"Nginx 1초 캐시"}
  N -->|"있음"| R["바로 응답<br/>trace·카탈로그 지표 없음"]
  N -->|"없음"| G["게이트웨이 → 카탈로그<br/>지금처럼 관측됨"]
```

- **최신성**: Nginx 는 초 단위로 만료를 판단해 실제 수명이 보통 1~2초다. 갱신 요청이 늦어지면 그동안 옛 응답이 더 나갈 수 있다(`use_stale updating`, 설정에서 추론한 것이며 재지 않았다).
- **관측**: 캐시로 답한 요청은 trace 가 없고 카탈로그 SLO 에 들어가지 않는다. Nginx 로그의 `cache` 항목으로만 구분된다.
- **확장**: 카탈로그 HPA 가 실제 사용자 부하를 보지 못한다. 캐시가 비거나 조회 주소가 다양해지면 부하가 한꺼번에 카탈로그로 갈 수 있다.
- **요청 제한**: 캐시로 답한 요청은 게이트웨이의 IP 제한을 거치지 않는다. Nginx 자체 제한은 그대로 적용된다.

---

## 다음에 할 일 (제안)

1. (완료, 2026-12-23) 한계 12·13 의 수정본을 prod 에 배포하고 `smoke.sh prod` 38 PASS 를 확인했다.
2. 한계 1 의 "주문 DB ↔ 결제 ↔ 장부" 교차 대사를 추가한다. 한계 4 의 결제 정리 작업은 주문 0.2.15 로 끝났다([런북](../sre/runbooks/interrupted-orders.md)). 결제 없이 멈춘 `IN_PROGRESS` 키를 지우는 작업은 아직 없다.
3. 한계 7 은 기본값 한 줄 수정으로 끝난다.

---

## 배포 스모크에서 관찰 (2026-12-04, dev · prod 실제 배포)

한계 1~11 이 "코드를 읽고 찾은" 것이라면 아래는 **dev · prod 에 실제로 올려 보고 관찰한** 것이다. 배포를 막지 않아 고치지 않았다(배포를 막은 결함 3건은 [TS-017](./troubleshooting/README.md#ts-017--inventory-lock-service-가-sentinel-접속-설정에서-기동-실패) · [TS-018](./troubleshooting/README.md#ts-018--redisson-락이-연산마다-15초-블록--재고-확정-지연과-간헐-환불) 에서 고쳤다).

| # | 한 줄 요약 | 심각도(판단) |
|---|---|---|
| [O1](#o1) | `.retry`/`.dlq` 토픽을 두 컨슈머 그룹이 함께 읽어 **실패 레코드가 그룹 수만큼 복제**된다 | 중간 |
| [O2](#o2) | 기동 실패(`Application run failed`) 후에도 JVM 이 죽지 않아 파드가 3분간 `Running 0/1` | 낮음~중간 |
| [O3](#o3) | 재시도/DLQ 라우팅 로그가 **원인 예외를 남기지 않는다** | 낮음 |
| [O4](#o4) | Redisson 이 Sentinel 목록의 Service ClusterIP 를 센티널로 보고 `is down` 경고를 낸다 | 낮음 |
| [O5](#o5) | `verify.sh` 의 Kafka 라운드트립이 실행할 때마다 `order.paid` 에 비-Envelope 메시지를 남겨 DLQ 로 흘려보낸다 | 낮음 |

<a id="o1"></a>

### O1. 재시도·DLQ 토픽이 컨슈머 그룹 간에 공유되어 실패가 복제된다

- **증상**: 마커 메시지(비-Envelope) 때문에 `order.paid` 에서 실패하면 각 그룹(`settlement-ledger`, `notification-audit`)이 자기 몫을 `order.paid.retry` 로 보낸다. 그런데 **두 그룹 모두 `order.paid.retry` 를 구독**하므로 서로의 실패까지 받아 다시 실패하고 `order.paid.dlq` 로 보낸다.
- **근거(실측)**: dev — 마커 4건, `order.paid.retry` 끝 오프셋 합 **8** (= 4 × 2그룹), `order.paid.dlq` 합 **16** (= 8 × 2그룹). prod — 마커 3건, retry **6**, dlq **12**. 코드: `LedgerConsumer.onRetry` 와 `AuditConsumer.onRetry` 가 같은 토픽을 서로 다른 그룹으로 구독(`LedgerConsumer.java:21-24`), `RetryDlqSupport.java` 의 라우팅은 그룹을 구분하는 헤더/토픽 접미사를 쓰지 않는다.
- **재현**: `kubectl -n data exec kafka-main-dual-0 -c kafka -- /opt/kafka/bin/kafka-get-offsets.sh --bootstrap-server localhost:9092 --topic order.paid.dlq`
- **영향**: 정상 이벤트가 한 그룹에서만 일시 실패해도(예: DB 순단) 다른 그룹이 그 이벤트를 `retry` 에서 받아 **자기 몫이 이미 처리된 이벤트를 재처리**한다 — 멱등(`eventId`)이라 데이터는 안전하지만 불필요한 처리·DLQ 증가·알람 오탐이 생긴다. DLQ 건수를 장애 규모 지표로 쓰면 그룹 수만큼 부풀려 보인다.
- **고치려면**: 그룹별 retry/dlq 토픽(`order.paid.retry.<group>`)을 쓰거나, 레코드 헤더에 원 그룹을 실어 다른 그룹의 retry 리스너가 건너뛰게 한다.

<a id="o2"></a>

### O2. 기동 실패 후에도 JVM 이 살아 있다

- **증상/근거**: `inventory-lock-service:0.1.0` 을 쿠버네티스 env 로 로컬 실행 → 로그에 `Application run failed` 가 찍힌 뒤 30초가 지나도 컨테이너 상태 `running`(`docs/evidence/phase2/deploy/TS-017-jvm-stays-alive-after-startup-failure.txt`). 클러스터에서는 `Running 0/1`, startup probe 가 5초 × 36 = 3분 뒤에야 재시작(`restarts 1`).
- **원인(추정)**: OTel SDK 의 비-데몬 스레드(`BatchSpanProcessor_WorkerThread`)가 남아 JVM 종료를 막는다. 로그에 "appears to have started a thread named [BatchSpanProcessor_WorkerThread-1] but has failed to stop it" 가 있다.
- **영향**: 설정 오류가 `CrashLoopBackOff` 로 즉시 드러나지 않고 3분간 조용한 `0/1` 이 된다. 롤링 업데이트에서 새 파드가 이렇게 멈추면 `maxUnavailable: 0` 덕에 서비스는 유지되지만 원인 파악이 늦다.
- **고치려면**: 기동 실패 시 `System.exit` 하는 `SpringApplication` 리스너, 또는 startup probe 의 `failureThreshold` 를 줄인다.

<a id="o3"></a>

### O3. 재시도/DLQ 라우팅 로그에 원인 예외가 없다

- **근거**: `routing order.paid-3@0 to order.paid.retry after failure: …ListenerExecutionFailedException: Listener method '…' threw exception` — `RetryDlqSupport.java` 가 `ex.toString()` 만 찍어 래퍼 예외만 남고 `getCause()` 는 없다(`docs/evidence/phase2/deploy/marker-observation-prod-*.log`, 로그 레코드에 `stack_trace` 필드도 없음).
- **영향**: DLQ 로 간 이유(여기서는 `EventEnvelope.fromJson` 의 `IllegalArgumentException("malformed event envelope: …")` — 코드로 확인, 로그로는 확인 불가)를 로그만으로 알 수 없다.
- **고치려면**: `NestedExceptionUtils.getMostSpecificCause(ex)` 를 함께 기록.

<a id="o4"></a>

### O4. Sentinel 목록에 Service ClusterIP 가 센티널로 등록된다

- **근거**: `inventory-lock-service` 로그 `sentinel: redis://10.120.119.163:26379 is down`(dev, `10.120.119.163` = `redis-sentinel` Service ClusterIP). `REDIS_SENTINEL_NODES` 가 Service DNS 하나이고 `setCheckSentinelsList(false)` 라 해석된 ClusterIP 도 센티널 후보가 된다. 기능 영향은 관찰되지 않았다(Redisson 은 파드 IP 센티널 2개로 동작).
- **고치려면**: `REDIS_SENTINEL_NODES` 에 헤드리스 파드 DNS 3개(`redis-{0,1,2}.redis-headless.data.svc:26379`)를 나열.

<a id="o5"></a>

### O5. `verify.sh` 가 운영 토픽에 마커를 남긴다

- **근거**: `infra/data-ha/scripts/verify.sh` 의 라운드트립이 `order.paid` 에 `verify-gate1-<ts>-<pid>` 를 1건씩 쓴다. 컨슈머가 떠 있는 지금은 매 실행이 `retry`(×2그룹) → `dlq`(×4) 로 흘러 O1 의 건수를 부풀린다(이번 작업에서 Gate 1 후속 재검증으로 prod 1건, dev 1건이 추가됐다).
- **고치려면**: 라운드트립 전용 토픽(`verify.roundtrip`)을 따로 둔다.

## Gate 2 검증에서 관찰 (2026-12-04, 미수정)

### G1. 버스트에서 게이트웨이 서킷브레이커가 정상 주문을 거절한다

> **해결됨(2026-12-04)** — 원인은 반응형 Spring Cloud CircuitBreaker 의 기본 bulkhead(25)와 그 거절의 실패 집계였다. 한도 100·거절 무시로 수정, 게이트웨이 503 이 05 전 수준 0, 02 에서 4,128 → 526. 단 02 의 성공은 늘지 않았고(985 → 405) 병목이 재고 서비스로 이동했다. 결과: [`docs/performance/bottleneck-analysis.md` §4](./performance/bottleneck-analysis.md), TS-055.

**한 줄 결론**: 재고 20 에 동시 주문 60건을 보냈더니 35건이 주문 서비스에 닿지도 못하고 `503 UPSTREAM_UNAVAILABLE` 로 거절됐다. 정합성은 지켜졌지만(초과판매 0), 선착순 순간에 정상 요청이 버려지는 **가용성 결함**이다.

- **관측**: dev, 게이트웨이 `192.168.67.31:30880`, 서로 다른 `Idempotency-Key` 60건 동시 → 201×20, 409×5, 503×35. 게이트웨이 메트릭에서 서킷브레이커 `orders` 가 `not_permitted` 20, `failed` 15, 조회 시점 state `open`. `failed` 15건의 소요시간 합이 0.6ms 라 실제 다운스트림 호출이 아닌 것으로 보인다. 게이트웨이·주문 서비스 로그에 WARN/ERROR 없음.
- **원인**: **미확정.** 확인할 것 — SCG `CircuitBreaker` 필터가 409(매진) 응답을 실패로 세는지, `GatewayConfig.circuitBreakerDefaults` 의 윈도우·최소 호출 수 설정. 위치: `services/edge-gateway/src/main/resources/application.yml:63-67`, `GatewayConfig.java`.
- **영향**: Phase 5 부하 측정에서 Write TPS 가 서킷브레이커에 의해 깎여 보일 수 있다. 측정 시 503 비율을 반드시 함께 기록한다.
- **증빙**: `docs/evidence/phase2/gate2/concurrent-60/`
- **실험 결과(2026-12-04)**: **확증.** 파드당 동시 25 초과분이 503, 거절이 CB `failed` 로 집계돼 150 수준에서 OPEN. 02(500 VU)에서 503(gw) 4,128/5,737(72%). `sre/reports/05-gateway-burst/`, `sre/runbooks/gateway-bulkhead-503.md`.

### G2. Trivy CRITICAL 14건 (이미지당 2건) — Gate 2 기준 ③ 미충족

Spring Framework 6.2.19 의 `CVE-2026-47884`/`47890`(webmvc), `47890`/`47892`(webflux). Maven Central 기준 6.2.x 최신이 6.2.19 이고 수정은 7.0.9 뿐이라 Spring Boot 4.x 마이그레이션이 필요하다. `.trivyignore` 로 가리지 않았다.

### G3. dev 워커 CPU requests 82% (80% 기준 초과), limits 오버커밋

dev-w1 CPU limits 377%·메모리 limits 123%, prod 워커 메모리 limits 107~113%. 현재 사용량은 낮지만 동시 피크 시 OOM 위험. Phase 5 부하 시험 전에 overlay 조정 검토.


## 호스트 슬립 사고에서 관찰 (2026-12-04, 미수정 — TS-046~052)

### S1. 카탈로그 서비스가 Redis 페일오버 후 새 master 로 재연결하지 못한다

Sentinel `+switch-master`(redis-1 → redis-2) 후 오래된 카탈로그 파드 2개가 Redis 연결 없이 요청마다 `catalog_cache_total{result="redis_error"}`/`fallback` 을 올렸고(DB 우회로 200 유지), 파드를 재시작해야 정상화됐다. 같은 시기 inventory·queue 서비스는 새 master 에 연결돼 있었다. 원인(Lettuce Sentinel 토폴로지 갱신/타임아웃 설정)은 **미확정** — `services/` 는 이 작업에서 수정하지 않았다. 영향: 캐시 보호 상실 → 읽기 트래픽이 PG 로(`SLOCatalogLatencyBurnRateFast` 발화와 시기 일치, 인과 미확정). 위치: `services/catalog-search-service/.../cache/CacheAside.java`(`redis_error` 카운트·`loadBounded` 우회).
- **실험 결과(2026-12-04)**: 이번 두 차례 승격(b, d)에서는 **재현되지 않음** — catalog·queue·inventory 로그 모두 `Reconnected to redis-1` 이고 카탈로그 프로브 200 유지. 재현 안 됨은 해결을 뜻하지 않는다(표본 2회).

### S2. 호스트 슬립 후 CNPG 가 분기된 레플리카를 "healthy" 로 표시한다

TS-047. 오퍼레이터 status 는 ready 3/3 이었으나 `pg-main-3` 은 스트리밍하지 못했다. 앱 결함은 아니나 알림·`verify.sh` 의 `cnpg.replication.streaming` 검사만이 이를 드러낸다.
- **실험 결과(2026-12-04)**: E3 3회(정상 시계)에서는 분기 **재현되지 않음** — 매 회차 레플리카 2대 모두 `streaming/quorum`, healthy 3/3.

### S3. 재고 정합성 검증은 smoke 의 재고 재적재와 양립하지 않는다

`verify-invariants.sh --initial 100` 은 `orders` 누적 PAID(28건·56개)와 smoke 가 100 으로 재적재한 `inventory_item.sold_quantity`(2)를 비교해 `I4a`·`redis_conservation_delta` 가 FAIL 한다. 정합성 시험은 smoke 와 같은 이벤트·SKU 를 쓰지 말고 전용 이벤트로 해야 한다.
