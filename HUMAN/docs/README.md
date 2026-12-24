# 프로젝트 문서 모음

> **이 프로젝트의 모든 문서를 여기서 찾는다.** 새로 쓴 참고 문서 14편은 이 폴더에 있고, 이미 있던 문서는 원래 자리에 둔 채 아래에 정리했다.

```mermaid
flowchart LR
  Q{"무엇이<br/>필요한가?"}
  Q -->|"처음 본다"| A["이야기 · 요약 · FAQ"]
  Q -->|"찾아본다"| B["이 폴더의<br/>참고 문서"]
  Q -->|"고장 났다"| C["증상으로 찾기<br/>런북"]
  Q -->|"깊이 판다"| D["전문가 심화 6편"]
  Q -->|"발표한다"| E["HUMAN 의 덱"]
  classDef new fill:#d5f5e3,stroke:#1e8449,color:#1f2933
  class B new
```

## 새로 쓴 참고 문서 (2026-12-24)

| 문서 | 이럴 때 본다 |
|---|---|
| [1. API 사용 설명서](./01-api.md) | 주문을 직접 호출한다. 오류 코드를 받고 다음에 할 일을 찾는다 |
| [2. 이벤트 설명서](./02-events.md) | Kafka 메시지의 내용, 재시도와 실패 처리를 본다 |
| [3. 데이터 구조](./03-data-model.md) | 표와 Redis 키를 찾는다. 스키마를 바꾼다 |
| [4. 상태 설명서](./04-states.md) | 이 주문, 결제, 예약의 상태가 정상인지 판단한다 |
| [5. 설정값 찾아보기](./05-configuration.md) | 시간, 한도, 파드 수를 바꾼다 |
| [6. 시험 안내서](./06-testing.md) | 고친 것을 어떤 시험으로 확인할지 고른다 |
| [7. 설계 결정 모음](./07-decisions.md) | 왜 이렇게 만들었고 무엇을 버렸는지 본다 |
| [8. 증상으로 문제 찾기](./08-symptoms.md) | 눈에 보이는 증상에서 기록과 런북을 찾는다 |
| [9. 자주 묻는 질문](./09-faq.md) | 처음 보는 사람이 묻는 것에 답한다 |
| [10. 서비스별 상세 설명](./10-services.md) | 서비스 하나의 처리 순서, 중요한 클래스, 고칠 때 지킬 것을 본다 |
| [11. 경보와 지표 사전](./11-alerts.md) | 울린 경보의 뜻과 첫 행동을 찾는다 |
| [12. Kafka 장애와 저장 공간](./12-kafka-and-storage.md) | 브로커가 죽거나 디스크, 메모리, 백업 저장소가 찼다 |
| [13. 처음부터 설치하기](./13-install.md) | 빈 맥에서 시작한다 |
| [14. 실제로 팔려면 남은 일](./14-to-production.md) | 실제 서비스까지 무엇이 남았는지 본다 |

## 처음 읽는 사람

| 문서 | 독자 |
|---|---|
| [이야기로 읽기](../../docs/guide/01-story.md) | 개발을 모르는 사람 |
| [3분 요약](../../docs/guide/02-summary.md) | 채용 담당자, 팀장 |
| [개발자 안내서](../../docs/guide/03-developer.md) | 코드를 처음 여는 개발자 |
| [운영자 안내서](../../docs/guide/04-operator.md) | 밤에 경보를 받은 당직자 |
| [손님 문의에 답하기](../../docs/guide/05-support.md) | 상담 담당자 |
| [돈과 장부](../../docs/guide/06-finance.md) | 회계 담당자, 감사인 |
| [기획자 안내서](../../docs/guide/07-planner.md) | 기획자, 공연 기획사 |

## 깊이 파는 사람

| 분야 | 심화 문서 | 원본 문서 |
|---|---|---|
| 거래와 결제 | [transactions](../../docs/guide/expert/transactions.md) | [`services/README.md`](../../services/README.md) |
| 데이터베이스 | [dba](../../docs/guide/expert/dba.md) | [`infra/data-ha/README.md`](../../infra/data-ha/README.md) |
| 플랫폼과 배포 | [platform](../../docs/guide/expert/platform.md) | [`infra/cluster`](../../infra/cluster/README.md) · [`infra/cicd`](../../infra/cicd/README.md) · [`infra/ops`](../../infra/ops/README.md) |
| 보안 | [security](../../docs/guide/expert/security.md) | [`secops/README.md`](../../secops/README.md) |
| 관측 | [observability](../../docs/guide/expert/observability.md) | [`observability/README.md`](../../observability/README.md) |
| 성능 | [performance](../../docs/guide/expert/performance.md) | [병목 분석](../../docs/performance/bottleneck-analysis.md) |

## 배우는 사람

[`edudoc/`](../../edudoc/README.md) 는 배경지식부터 설명하는 교재다.

[큰 그림](../../edudoc/01-big-picture.md) → [인프라](../../edudoc/02-infrastructure.md) → [데이터 계층](../../edudoc/03-data-layer.md) → [거래 패턴](../../edudoc/04-transaction-patterns.md) → [시험과 측정](../../edudoc/05-testing-and-measurement.md) → [문제 해결 사례](../../edudoc/06-troubleshooting-cases.md). 모르는 말은 [용어집](../../edudoc/07-glossary.md)에서 찾는다.

## 운영하는 사람

| 문서 | 내용 |
|---|---|
| [`HOWTOUSE.md`](../../HOWTOUSE.md) | 켜기, 끄기, 접속 주소, 배포 |
| [런북: 끊긴 주문](../../sre/runbooks/interrupted-orders.md) | 결제 도중 끊긴 주문 확인과 정리 |
| [런북: DB 주 서버 장애](../../sre/runbooks/cnpg-primary-failover.md) | PostgreSQL 이 넘어갈 때 |
| [런북: Redis 와 초과판매](../../sre/runbooks/redis-failover-oversell.md) | Redis 주 서버가 바뀔 때 |
| [런북: 게이트웨이 503](../../sre/runbooks/gateway-bulkhead-503.md) | 요청이 몰려 거절될 때 |
| [사고 기록: 맥이 잠든 날](../../sre/runbooks/2026-12-04-host-sleep.md) | 전체가 멈췄을 때 |
| [남은 문제](../../docs/open-issues.md) | 고치지 못한 것과 다음에 할 일 |
| [알려진 한계](../../docs/known-limitations.md) | 구조 때문에 생기는 한계와 조건 |

## 약속과 기록

| 문서 | 내용 |
|---|---|
| [`CONTRACTS.md`](../../CONTRACTS.md) · [플랫폼 계약](../../docs/platform-contract.md) | 이름, 포트, 토픽의 기준. 다른 문서와 다르면 이것이 맞다 |
| [`PROGRESS.md`](../../PROGRESS.md) | 단계별 판정과 측정값. 최신 상태 |
| [`DEVELOPMENT_PLAN.md`](../../DEVELOPMENT_PLAN.md) | 처음 세운 계획과 통과 기준 |
| [트러블슈팅](../../docs/troubleshooting/README.md) · [작은 문제](../../docs/troubleshooting/minor-and-process.md) | 겪은 문제 전부, 번호순 |
| [시험 결과](../../sre/reports/README.md) | 부하와 장애 시험의 원본 |
| 작업 일지 [12-04~05](../../docs/reports/worklog-2026-12-04_05.md) · [12-05~06](../../docs/reports/worklog-2026-12-05_06.md) · [12-23](../../docs/reports/worklog-2026-12-23.md) | 날짜별로 한 일 |

## 나머지 문서

위에서 고르지 못했을 때 본다. 기록이 여러 개인 곳은 폴더로 묶었다.

### 코드와 설정 옆의 설명서

| 문서 | 내용 |
|---|---|
| [저장소 첫 화면](../../README.md) · [길잡이](../../docs/guide/README.md) | 전체 소개, 역할별 안내 |
| 서비스별 README: [게이트웨이](../../services/edge-gateway/README.md) · [대기열](../../services/queue-service/README.md) · [조회](../../services/catalog-search-service/README.md) · [재고](../../services/inventory-lock-service/README.md) · [주문](../../services/order-payment-service/README.md) · [장부](../../services/settlement-ledger-service/README.md) · [감사](../../services/notification-audit-worker/README.md) · [공통 코드](../../services/common/README.md) | 서비스마다 한 쪽 |
| [`infra/k8s`](../../infra/k8s/README.md) | 쿠버네티스 매니페스트 |
| [Redis 복제본 최소 수](../../infra/data-ha/redis-min-replicas.md) | `min-replicas-to-write` 를 적용하기 전의 검토 기록 |
| [`sre/README.md`](../../sre/README.md) · [부하 생성기](../../sre/k8s/loadgen/README.md) · [런북 양식](../../sre/runbooks/TEMPLATE.md) | 부하와 장애 시험 방법 |

### 기록과 원본

| 폴더 | 내용 |
|---|---|
| [`sre/reports/`](../../sre/reports/) | 시험마다 따로 쓴 결과 |
| [`docs/evidence/`](../../docs/evidence/) | 명령 출력과 측정 원본 |
| [`docs/reports/debates/`](../../docs/reports/debates/) | 막혔을 때 한 토론(TS-129) |
| [`docs/discussion/`](../../docs/discussion/2026-12-22-stale-docs/README.md) | 낡은 문서를 정리한 논의. `snapshot/` 은 **옛 내용**이다 |
| [`HUMAN/reviews/`](../reviews/) · [`edudoc/reviews/`](../../edudoc/reviews/) · [교재 검토](../../edudoc/REVIEW.md) | 페르소나 검토 원문 |

### 자료를 만드는 데 쓰는 것

| 문서 | 내용 |
|---|---|
| [`portfolio/slides.md`](../../portfolio/slides.md) · [`portfolio/roles/`](../../portfolio/roles/) · [`portfolio/story/decks/`](../../portfolio/story/decks/README.md) · [`edudoc/slides/`](../../edudoc/slides/README.md) · [측정값을 채운 이력](../../portfolio/PHASE5-PLACEHOLDERS.md) | 덱의 원고 |
| [아이콘 출처](../../docs/assets/icons/SOURCES.md) | 출처와 라이선스 |
| [`CLAUDE.md`](../../CLAUDE.md) · [`.claude/`](../../.claude/) | AI 에이전트의 작업 규칙 |
| [`not-portfolio/`](../../not-portfolio/README.md) | 이 프로젝트와 별개인 자료(Git PR 강의) |

## 발표하는 사람

덱 19개는 [`HUMAN/README.md`](../README.md)에 독자별로 정리했고, 바뀐 이력은 [`VERSIONS.md`](../VERSIONS.md)에 있다. 포트폴리오 PDF 와 만드는 방법은 [`portfolio/README.md`](../../portfolio/README.md)를 본다.

## 이 폴더를 고칠 때

- **기존 문서를 여기로 옮기거나 복사하지 않는다.** 덱과 코드가 원래 경로를 가리키고, 사본은 곧 서로 달라진다.
- 1~5번과 10~11번은 코드에서 옮긴 것이다. API, 이벤트, 표, 설정, 클래스, 경보를 바꾸면 같은 커밋에서 고친다.
- 새 숫자는 원본 기록이 있는 것만 적는다.
