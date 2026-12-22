# 논의 기록 — 옛 체크아웃으로 쓴 문서가 `main` 에 머지된 건 (2026-12-22)

**결론**: 2026-12-22 에 작성한 문서 5개와 슬라이드 덱 22장은 12월 4일에 멈춘 로컬 체크아웃을 읽고 쓴 것이라 현재 `main` 과 맞지 않는다. `main` 에 머지됐다가(PR #2) 같은 날 되돌렸다(PR #3). 이 브랜치(`discussion`)는 그 경위, 무엇이 틀렸는지, 현재 코드로 다시 확인한 결과, 남은 결정을 기록한다.

> 이 문서의 "재확인" 은 현재 `main`(머지 커밋 `ec7477f`) 의 파일을 읽어 대조한 정적 확인이다. 클러스터는 꺼져 있어 런타임으로 재현하지 않았다.

---

## 1. 무슨 일이 있었나

```mermaid
sequenceDiagram
    autonumber
    participant L as 로컬 체크아웃
    participant O as origin/main
    Note over L: 2026-12-04 커밋 f71d95e 에서 멈춤<br/>(Phase 0~2 코드만 있는 상태)
    Note over O: 2026-12-06 PR #1 머지 (67e1cd9)<br/>Phase 0~6 진행, 앱 0.2.7
    L->>L: 12-22 fetch 없이 문서 5개 · 덱 22장 작성
    L->>O: 브랜치 docs/project-documentation 푸시 (fb45241)
    L->>O: PR #2 머지 (b053ad9) — 옛 상태 문서가 main 에 들어감
    Note over L,O: 머지 후 pull 된 main 을 보고 불일치 발견
    L->>O: PR #3 로 되돌림 (2ebffec → ec7477f)
    L->>O: 브랜치 discussion 에 경위 기록 (이 문서)
```

**Figure 1** — 원인은 한 가지다. 작업을 시작할 때 `git fetch` 로 원격 상태를 확인하지 않았다.

| 시각 (2026-12-22) | 일 | 커밋 / PR |
|---|---|---|
| 작업 시작 | 로컬 `main` = `f71d95e`(12-04). 원격은 이미 `67e1cd9`(12-06) | — |
| 문서 작성 | `docs/00`~`04` 5개, 슬라이드 덱 22장. 병렬 에이전트 4개가 옛 코드를 읽음 | — |
| 푸시 | `docs/project-documentation` | `fb45241` |
| 머지 | PR #2 → `main` | `b053ad9` |
| 발견 | 머지 후 `CLAUDE.md` · `PROGRESS.md` 가 바뀐 것을 보고 불일치 확인 | — |
| 되돌림 | PR #3 → `main`. 문서 5개만 삭제 | `2ebffec`, `ec7477f` |

사용자의 "별도 브랜치 파고" 지시는 PR #2 머지가 실행된 뒤에 도착해 그 머지에는 반영되지 못했다.

## 2. 무엇이 틀렸나

| 옛 문서와 덱이 말한 것 | 현재 `main` 의 실제 | 근거 |
|---|---|---|
| Phase 0~2 는 코드만 있고 실행한 적 없음 | Gate 0·1·2·3·4 PASS, VM 9대 구축 후 실측 | `PROGRESS.md` §1 |
| Phase 3~6 디렉토리가 없음 | `secops/`, `observability/`, `sre/`, `portfolio/` 존재 | 저장소 루트 |
| 성능 수치 전부 미측정 | k6 · Chaos 실측 완료. Gate 5 는 처리량 목표 미달로 FAIL | `README.md` "현재 상태" |
| 실행으로 확인된 것은 단위 테스트 35/35 뿐 | 단위 52 · 통합 98, 실패 0 | `README.md` "현재 상태" |
| Spring Boot 3.5.16 | Spring Boot 4.0.10, 앱 0.2.7 | `PROGRESS.md` §1 Phase 2 |
| 백업 스토어는 MinIO | SeaweedFS 로 교체 | `PROGRESS.md` §1 Phase 1 |
| 에이전트 6종 (architect 포함) | 실행 에이전트 6종 + 독립 검증 `gate-verifier` | `CLAUDE.md` §3 |
| 클러스터 4개 설명 | `core` 프로필 = platform · dev · prod 3개만 기동 | `PROGRESS.md` §1 Phase 0 |

## 3. 옛 문서의 취약점 지적을 현재 코드로 다시 확인한 결과

옛 리뷰는 39건(Critical 1 · High 9 · Medium 16 · Low 13)을 적었다. 그중 슬라이드에 올렸던 항목과 계획 불일치 항목 12건만 현재 코드로 다시 확인했다. **나머지 27건은 재확인하지 않았다.**

```mermaid
flowchart LR
    subgraph STILL["여전히 있음 (2건 재확인)"]
        A1["결제 금액을 클라이언트가 정함"]
        A4["X-Forwarded-For 첫 값으로 요청 제한"]
    end
    subgraph KNOWN["known-limitations.md 에 이미 기재 (4건)"]
        K8["입장 토큰 재사용 — #8"]
        K1["대사가 주문 DB 를 안 봄 — #1"]
        K5["확정 응답 유실 시 재고 손실 — #5"]
        K4["결제 후 크래시 정리 없음 — #4"]
    end
    subgraph FIXED["고쳐졌거나 바뀜 (6건)"]
        F1["Redis min-replicas-to-write"]
        F2["DB 커넥션 풀 합 > max_connections"]
        F3["prod 백업 리소스 namespace 누락"]
        F4["NetworkPolicy 0건"]
        F5["Kafka 평문만 있음"]
        F6["레지스트리 미정의"]
    end
```

**Figure 2** — 재확인한 12건의 분류.

| 옛 ID | 옛 지적 | 현재 상태 | 근거 (현재 `main`) |
|---|---|---|---|
| A-01 | 결제 금액을 클라이언트가 정하고 가격 대조 없음 | **여전히 있음.** `known-limitations.md` 요약표에 없음 | `services/order-payment-service/src/main/java/com/devops/ticketing/order/OrderRequest.java:16`, `OrderService.java:110-112` |
| A-04 | Nginx 가 XFF 를 덧붙이고 게이트웨이는 첫 값을 키로 씀 | **여전히 있음.** 설정 주석은 "Nginx 가 덮어쓴다"고 적었지만 K8s 용 설정은 덧붙인다 | `infra/k8s/base/edge-gateway/nginx.conf:66,90`, `services/edge-gateway/src/main/java/com/devops/ticketing/gateway/GatewayConfig.java:29-31`, `services/edge-gateway/src/main/resources/application.yml:101` |
| A-03 | 입장 토큰이 1회용이 아님 | 이미 기재됨 | `docs/known-limitations.md` #8 |
| B-04 | 대사가 원장 내부 기록끼리만 비교 | 이미 기재됨 (코드는 이번에 다시 읽지 않음) | `docs/known-limitations.md` #1 |
| B-02 | 확정 응답 유실 시 환불됐지만 좌석은 팔린 상태 | 이미 기재됨 (코드는 이번에 다시 읽지 않음) | `docs/known-limitations.md` #5 |
| B-03 | 결제 후 크래시 구간 정리 작업 없음 | 이미 기재됨 (코드는 이번에 다시 읽지 않음) | `docs/known-limitations.md` #4 |
| B-01 | Redis 에 `min-replicas-to-write` 없음 → 페일오버 초과판매 | **고쳐짐.** `min-replicas-to-write=1`, `max-lag=10` 적용(TS-123). README 는 Redis 장애 초과판매 214 → 0 으로 기록 | `infra/data-ha/redis-min-replicas.md:50`, `README.md` "현재 상태" |
| — | prod 쓰기 풀 합 209 > `max_connections` 200 | **고쳐짐.** 300 으로 상향, 풀 재산정(TS-121) | `infra/data-ha/overlays/prod/patch-cnpg.yaml:20`, `infra/data-ha/README.md:200-225` |
| — | prod `ObjectStore` · `ScheduledBackup` namespace 누락 | **고쳐짐.** overlay 에 `namespace: data`(TS-014) | `infra/data-ha/overlays/prod/kustomization.yaml:4-5` |
| C-01 | NetworkPolicy 0건 | **고쳐짐.** default-deny 와 서비스별 정책 존재 | `secops/policies/cilium/` |
| C-02 | Kafka 가 평문뿐 | **바뀜.** TLS 리스너 추가. 평문 내부 리스너도 남아 있음 | `infra/data-ha/base/kafka/kafka.yaml:19-24` |
| C-08 | `registry.local:5000` 을 만드는 코드 없음 | **바뀜.** 레지스트리는 platform 클러스터에 설치 | `README.md` Figure 1 |

`known-limitations.md` 의 #2 · #3(Redis 페일오버)은 "전부 미수정"이라고 적혀 있는데 TS-123 로 설정이 적용됐다. 그 문서를 갱신할지는 §5 의 결정 사항이다.

## 4. 이 브랜치에 담은 것

| 경로 | 내용 |
|---|---|
| [`README.md`](./README.md) | 이 문서 |
| [`snapshot/`](./snapshot/) | 되돌린 문서 5개 원문. 각 파일 맨 위에 "폐기된 스냅샷" 경고를 붙였다. 사실 근거로 쓰지 않는다 |

슬라이드 덱 22장은 저장소가 아니라 Claude 아티팩트에 있고, 같은 이유로 현재 상태와 맞지 않는다.

## 5. 남은 결정

| # | 질문 | 선택지 | 제안 |
|---|---|---|---|
| 1 | 문서 5개를 현재 상태로 다시 쓸 것인가 | (a) 전부 다시 쓴다 (b) 쓰지 않고 기존 문서로 대체한다 (c) 빠진 부분만 쓴다 | **(c).** 배경 지식 · 메커니즘 · 인프라는 [`edudoc/`](../../../edudoc/README.md) 7개 장이, 한계는 [`known-limitations.md`](../../known-limitations.md) 가, 결과는 [`portfolio/`](../../../portfolio/README.md) 가 이미 다룬다. 같은 내용을 두 벌 두면 어긋난다 |
| 2 | 결제 금액 대조 누락(A-01)과 XFF 요청 제한(A-04)을 어디에 기록할 것인가 | `known-limitations.md` 에 추가 / 바로 수정 | `known-limitations.md` 에 추가한 뒤 수정 여부 결정 |
| 3 | 옛 리뷰의 나머지 27건을 현재 코드로 재확인할 것인가 | 한다 / 하지 않는다 | 한다. 고쳐진 것이 섞여 있어 그대로는 쓸 수 없다 |
| 4 | 토스 스타일 덱을 현재 실측값으로 다시 만들 것인가 | 다시 만든다 / [`portfolio/slides.md`](../../../portfolio/slides.md) 29장으로 대체한다 | 사용자 결정 |
| 5 | `known-limitations.md` #2 · #3 을 TS-123 적용에 맞춰 갱신할 것인가 | 갱신 / 유지 | 갱신 |

**후속 (2026-12-22)**: 2번은 `known-limitations.md` #12(A-01)·#13(A-04)으로 기록하고 둘 다 수정해 0.2.9 로 dev·prod 에 배포했다(2026-12-22). 5번은 갱신했다. 1·3·4번은 남아 있다.

## 6. 재발 방지

- 문서 작업이나 조사를 시작하기 전에 `git fetch` 후 `git status -sb` 로 로컬이 원격보다 뒤처졌는지 확인한다.
- 저장소 전체를 설명하는 문서를 쓰기 전에 `PROGRESS.md` 의 날짜와 마지막 커밋 날짜를 오늘 날짜와 비교한다. 이번에는 18일 차이가 있었다.
- 문서 PR 도 머지 전에 대상 브랜치의 최신 상태와 대조한다.
