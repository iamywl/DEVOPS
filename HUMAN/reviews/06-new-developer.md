# 1차 검토 — 새로 온 개발자

> AI 에이전트가 이 역할을 맡아 새 세션에서 읽고 쓴 의견이다. 실제 사람의 검토가 아니다. 대상은 고치기 전의 `docs/guide/03-developer.md` (2026-12-23)이고, 줄 번호도 그때 기준이다.

읽은 문서: `docs/guide/README.md` → `docs/guide/03-developer.md`. 코드는 열어서만 확인했고 빌드·테스트는 실행하지 않았다. 아래 경로는 `services/` 기준이다. 표의 클래스·메서드·파일은 모두 있고, 403/422/409/503/201/402 코드도 맞다. 틀린 것은 세부 서술이다.

## 1. 코드와 다른 서술
1. "402 … 받은 돈은 환불, 좌석은 복원"(39행) → 항상 복원하지는 않는다.
   - PostgreSQL 이 정원 초과로 확정을 거절하면(`CAPACITY_EXCEEDED`) 좌석을 일부러 돌려주지 않는다: `ReservationService.java:162-165`(`cancelConfirmed(…, false, "REJECTED")`), `cancel.lua:4`.
   - 복원은 402 응답 시점이 아니라 나중에 `payment.failed` 를 받아서 한다: `PaymentFailedConsumer.java:44,65`.
   - 맞는 문구: "402 PAYMENT_FAILED. 결제됐다면 환불하고, 잡아 둔 좌석은 잠시 뒤 이벤트로 복원(정원 초과로 거절된 경우는 제외)"
2. "`:inventory-lock-service:integrationTest` # 재고 동시성 테스트만"(81행 부근) → 이 모듈의 통합 테스트 클래스 4개가 모두 돈다(`InventoryConcurrencyIT`, `RedisFailoverFollowIT`, `RedisNoReplicasIT`, `ActuatorAndApiSmokeIT` 모두 `@Tag("integration")`, `build.gradle.kts:66-71`).
   - 맞는 문구: "재고 서비스 통합 테스트 전체(Docker 필요)". 동시성만이면 `--tests '*InventoryConcurrencyIT'` 를 붙인다(미실행).
3. "네 가지는 한 트랜잭션에 저장한다"(54행) → 매진이면 주문과 멱등키만 저장한다. 결제와 이벤트는 건너뛴다(`OrderService.java:176`). 결제 시작 행(`INITIATED`)은 그 전에 따로 커밋된다(`:117`).
   - 맞는 문구: "결제까지 간 주문은 네 가지를 한 트랜잭션에 저장한다. 매진은 주문과 멱등키만. 결제 시작 기록은 결제 전에 먼저 저장한다"
4. "토큰 검사, 요청 제한, 차단기 | `gateway/`"(표) → 자바 폴더만 보면 일부만 찾는다. 요청 제한 수치와 경로별 차단기 연결은 `edge-gateway/src/main/resources/application.yml:19-83`, 차단기 임계값은 `GatewayConfig.java:41-61`, 주문→재고 호출의 차단기·재시도는 `order/ResilienceConfig.java:21-47` 이다. 세 위치를 모두 적어야 한다.
5. "자바 경로의 앞부분은 …"(표 아래) → `resources/lua/` 에는 맞지 않는다. "리소스는 `services/<서비스>/src/main/resources/`" 를 덧붙인다.

## 2. 막힌 용어, 건너뛴 단계
1. "멱등키"(30행) → "클라이언트가 `Idempotency-Key` 헤더로 보내는 고유 번호. 없으면 400"(`OrderController.java:34-36`)
2. "입장 토큰"(28행) → "`queue-service` 가 발급하고 `X-Admission-Token` 헤더로 보낸다. 게이트웨이만 검사한다"
3. "`outbox` 표"(55행) → "보낼 이벤트를 주문과 같은 DB 트랜잭션으로 저장하는 표. 릴레이가 읽어 Kafka 로 보낸다"
4. "좌석 확정"(37행) → "좌석은 예약(기본 300초) → 결제 → 확정 순서다. 확정 전에 만료되면 402"
5. "소비자는 같은 메시지를 두 번 받아도…"(56행) → 방법이 없다. "`IdempotentConsumer.firstTime()` 을 업무 저장과 같은 트랜잭션에서 부른다"
6. "Redis Lua"(19행) → "Redis 안에서 끼어들기 없이 한 번에 실행되는 스크립트. 재고 확인과 차감을 묶는다"
7. "대사", "DLQ"(표) → "대사 = 두 기록을 맞춰 보는 일, DLQ = 재시도해도 실패한 메시지를 모으는 토픽". `edudoc/07-glossary.md` 링크를 이 문서에도 둔다.
8. "잠시 기다렸다가"(43행) → "최대 5초 기다린다. 60초 넘게 멈춘 요청은 다음 요청이 넘겨받는다"(`order-payment-service/src/main/resources/application.yml:45-47`)

## 3. 과제 "좌석 예약 만료 시간을 바꿔라"
**문서만으로는 못 찾았다.** 가장 가까운 행 "만료된 예약 회수 → `ExpirySweeper.java`" 는 회수 작업이고, 그 파일에는 만료 시간이 없다. 코드를 따라가서야 찾았다.
- 고칠 곳: `inventory-lock-service/src/main/resources/application.yml:49` `reservation-ttl: ${INVENTORY_RESERVATION_TTL:300s}`
- 쓰이는 길: `InventoryProperties.java:8` → `ReservationService.java:100` → `reserve.lua:19,24-25`
- `infra/` 에는 이 환경 변수를 덮어쓰는 곳이 없다. 기본값을 바꾸면 dev·prod 모두 바뀌고, 한쪽만 바꾸려면 오버레이에 환경 변수를 추가해야 한다.
- 함께 고칠 문서: `docs/platform-contract.md:142`, `services/inventory-lock-service/README.md:6`, `edudoc/04-transaction-patterns.md:242`, `edudoc/README.md:50`.
- 주의: 이미 잡힌 예약은 옛 만료 시각을 유지한다(`reserve.lua:19-23` 에서 저장). `InventoryConcurrencyIT.java:37` 은 3초로 덮어써서 기본값 변경을 검증하지 않는다.
- 빠진 것: "설정값은 어디서 바꾸나" 행. 제안: `| 시간·개수 같은 설정값(예약 만료 300초 등) | 각 서비스의 resources/application.yml, 환경별 값은 infra/k8s/overlays/ |`

## 4. 첫날에 도움이 될 내용
1. **설정 변경 예제 한 편**: 위 과제를 "yml → Properties → 사용처 → 테스트 → 계약 문서" 순서로 보여 준다.
2. **내 맥에서 주문 한 건 넣기**: `services/README.md` §6 은 기동과 공연 목록 조회까지만 있다. 재고 적재(`unitPrice` 필수) → 대기열 토큰 → 주문 → 201 확인까지의 `curl` 이 필요하다.
3. **더 작은 첫 과제**: "끊긴 주문 자동 정리"는 `docs/open-issues.md` 에 먼저 정할 것이 두 가지(주문 내용 저장, 재시도와의 경합) 남아 있어 첫 과제로 크다. 설정 변경이나 테스트 추가를 먼저 권한다.
