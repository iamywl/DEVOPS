# 심화 — 보안 (방어 관점)

> 대상: 보안 엔지니어. 2026-12-23 의 저장소를 읽고 썼다. VM 은 꺼져 있어 클러스터의 실제 상태는 다시 확인하지 못했다. 같은 날 게이트웨이·주문·장부 앱을 맥에서만 띄워 경로 검사 세 가지를 확인했다(§4). 배포 버전과 Gate 판정은 [`PROGRESS.md`](../../../PROGRESS.md) 를 본다. 비밀값은 싣지 않는다.

## 1. 결론

- **가장 큰 빈틈은 앱 계층이다. 사용자 인증이 없다.** 주문 앞의 입장 토큰 검사를 건너뛰던 결함은 게이트웨이 0.2.13 을 배포해 막았다([TS-147](../../troubleshooting/README.md)).
- 주문 조회와 장부 대사 조회는 **인증 없이 외부에 열려 있다**. 장부 대사는 날짜만 알면 하루 매출 합계를 주고, 불일치가 있는 날에는 주문 번호도 함께 준다. 그 번호는 주문 조회의 입력이 된다.
- 네트워크는 비교적 단단하다. `ticketing`·`data` 는 양방향 기본 차단이고 차단을 Hubble 로 확인했다. 다만 Kafka 와 Redis Sentinel 에는 인증이 없고, 서비스 사이에는 신원 확인이 없다.
- **Vault 는 시연까지만 했다.** 서비스가 쓰는 비밀값은 모두 K8s Secret 이고, etcd 암호화 설정은 저장소에 없다.
- 이미지는 스캔하지만 서명하지 않는다. 레지스트리는 평문 HTTP 에 인증이 없어, 스캔한 이미지와 실행되는 이미지가 같다는 보장이 없다.

## 2. 신뢰 경계와 자산

```mermaid
flowchart TB
  U["클라이언트 (미인증)"] -->|"B1: TLS 30843<br/>또는 평문 30880"| E["edge-gateway<br/>Nginx + SCG"]
  E -->|"B2: 평문 HTTP"| S["서비스 6개"]
  S -->|"B3: 비밀번호<br/>Kafka 는 인증 없음"| D["data NS<br/>PG · Redis · Kafka"]
  D -->|"B4: 평문 HTTP"| P["platform<br/>백업 · 로그 · 레지스트리"]
  H["운영자 맥<br/>kubeconfig · Vault 키"] -->|"B5: 관리자 권한"| P
```

| 자산 | 있는 곳 | 뚫리면 |
|---|---|---|
| 주문·결제·장부, 재고 | PG, Redis | 구매 이력 노출, 금액·재고 조작. 초과판매는 PG 좌석 상한이 마지막 방어다 |
| HMAC 키, DB·Redis 비밀번호 | K8s Secret → 환경 변수 | 토큰 위조, DB 직접 접근 |
| 이미지와 배포 권한 | 레지스트리, ArgoCD | 임의 코드 실행 |
| Vault unseal 키·root 토큰, kubeconfig | 운영자 맥 | 세 클러스터 전부 |
| PG 백업 | platform 의 백업 저장소(암호화 없음) | 전체 DB 노출 |

| STRIDE | 있는 통제 | 남은 빈틈 |
|---|---|---|
| S 위장 | 입장 토큰 HMAC, `X-Forwarded-For` 덮어쓰기 | 로그인 없음, `userId` 자기 신고, 서비스 간 신원 없음 |
| T 변조 | 서버의 금액 대조, DB 제약, 불변 태그 관례 | Kafka 무인증, 레지스트리 무인증, 서명 없음 |
| R 부인 | 감사 토픽, 복식부기, 접근 로그 | 행위자를 인증하지 않아 기록이 사람을 가리키지 못한다. K8s API 감사 정책도 저장소에 없음 |
| I 노출 | NetworkPolicy, 관리 포트 분리 | 무인증 조회 2종, 로그의 `ticketId`, 평문 구간 |
| D 거부 | Nginx·SCG 이중 요청 제한, 차단기, 쿼터 | Nginx 는 IP 기준이라 분산 요청에 약하다. SCG 는 토큰이 확인된 주문을 티켓 기준으로 세고, Redis 장애 때 열린다 |
| E 권한 상승 | 비루트, `drop: ALL`, PSA, Gatekeeper | `restricted` 미강제, 배포 권한이 있으면 Secret 도 읽을 수 있다(§3.4) |

## 3. 핵심 설계와 근거

### 3.1 입장 토큰

```mermaid
sequenceDiagram
  participant C as 클라이언트
  participant Q as queue-service
  participant G as edge-gateway
  participant O as order-payment
  C->>Q: enter(userId: 자기 신고)
  Q-->>C: ticketId
  C->>Q: status(ticketId)
  Q-->>C: 입장이면 토큰(5분)
  C->>G: POST 주문 + 토큰
  G->>G: 서명 → 만료 → 공연 일치
  G->>O: 전달 (주문은 토큰을 보지 않음)
```

**암호 처리는 맞다.** 인코딩된 페이로드에 HMAC-SHA256 을 걸고, 상수 시간으로 비교하고, 서명을 확인한 뒤에만 내용을 해석한다([`AdmissionToken.java`](../../../services/common/src/main/java/com/devops/ticketing/common/security/AdmissionToken.java)`:66-75`). 알고리즘을 토큰에서 고르지 않으므로 JWT 의 `alg` 혼동이 없다. `k8s` 프로필은 키가 없으면 기동하지 않는다([`application-k8s.yml`](../../../services/edge-gateway/src/main/resources/application-k8s.yml)`:11`).

**부족한 점은 토큰을 둘러싼 설계다.**

| 빈틈 | 근거 | 결과 |
|---|---|---|
| **경로 해석이 라우터와 다름** | [`AdmissionTokenFilter.java`](../../../services/edge-gateway/src/main/java/com/devops/ticketing/gateway/AdmissionTokenFilter.java) 의 0.2.12 까지. 필터가 주문이 아니라고 본 요청을 라우터는 주문으로 보냈다 | 토큰 검사 우회. 대기열이 통제로서 의미를 잃는다. **0.2.13 을 배포해 막았다(TS-147)** |
| 주문 서비스가 다시 확인하지 않음 | 게이트웨이가 넣는 `X-Ticket-Id` 를 읽는 코드가 없다([`OrderController.java`](../../../services/order-payment-service/src/main/java/com/devops/ticketing/order/OrderController.java)`:31-43`) | 게이트웨이 한 곳이 틀리면 끝이다 |
| 1회용이 아님 | 사용 기록이 없다. 입장 상태면 조회마다 새 토큰을 준다([`QueueService.java`](../../../services/queue-service/src/main/java/com/devops/ticketing/queue/QueueService.java)`:31-33`) | 한 번 입장으로 여러 번 주문 |
| 자격이 6시간보다 길 수 있음 | TTL 이 공연 단위 집합에 걸리고 입장이 있을 때마다 갱신된다([`admit.lua`](../../../services/queue-service/src/main/resources/lua/admit.lua)`:14`, 6시간은 `AdmissionScheduler.java:39`) | 입장이 이어지는 동안 먼저 들어온 티켓도 만료되지 않는다 |
| `userId` 미인증 | 같은 `userId` 로 들어오면 **기존 `ticketId` 를 돌려준다**([`enter.lua`](../../../services/queue-service/src/main/resources/lua/enter.lua)`:6-12`) | 이름을 바꿔 여러 번 서는 것뿐 아니라, 남의 `userId` 를 알면 그 자리를 쓸 수 있다 |
| `ticketId` 가 로그에 남음 | 상태 조회는 쿼리 문자열로 받고, Nginx 는 `$request_uri` 를 기록한다([`nginx.conf`](../../../infra/k8s/base/edge-gateway/nginx.conf)`:26`). 로그는 인증 없는 Loki 로 간다([`loki-values.yaml`](../../../observability/platform/loki-values.yaml)`:4`) | `ticketId` 는 토큰을 받는 자격이므로 로그 열람자가 입장 자격을 얻는다 |
| 키 교체 절차 없음 | 토큰에 키 식별자가 없고 검증 키가 하나다 | 교체하면 발급된 토큰이 한꺼번에 무효가 된다 |

일부는 [known-limitations 8](../../known-limitations.md#l8) 에 있다. 경로 비교, 자리 가로채기, TTL 갱신, 로그 노출은 이 문서에서 더한 것이다.

### 3.2 인증 없는 조회와 내부 경로

어느 모듈의 Gradle 파일에도 Spring Security 가 없고, 게이트웨이의 전역 필터는 주문 생성만 검사한다. 라우트 4개는 [`application.yml`](../../../services/edge-gateway/src/main/resources/application.yml)`:19-83` 에 있다.

| 외부 경로 | 인증 | 나가는 정보 | 판단 |
|---|---|---|---|
| `GET /api/catalog/**` | 없음 | 공연 정보 | 공개가 맞다 |
| `/api/queue/**` | 없음 | 순번, 토큰 | `ticketId` 가 자격 증명 역할 |
| `GET /api/orders/{id}` | **없음** | `userId`, 상품, 금액, 상태([`OrderService.java`](../../../services/order-payment-service/src/main/java/com/devops/ticketing/order/OrderService.java)) | **소유자 확인 없음(IDOR)** |
| `GET /api/ledger/reconciliation` | **없음** | 하루 주문 수, 차변·대변 합계, 어긋난 주문([`ReconciliationService.java`](../../../services/settlement-ledger-service/src/main/java/com/devops/ticketing/ledger/ReconciliationService.java)`:29-31`) | **외부에 둘 이유가 없다** |

- **주문 번호는 비밀로 볼 수 없다.** 무작위가 아니라 멱등 키에서 계산한 UUID v3 다(`OrderService.orderIdFor`). 서버는 멱등 키의 길이와 문자만 본다. 클라이언트가 추측하기 쉬운 키를 쓰면 주문 번호도 추측된다.
- **조회에 토큰이 필요 없다는 것은 의도된 동작이다.** `getOrderDoesNotRequireAdmissionToken` 이 이를 고정한다([테스트](../../../services/edge-gateway/src/test/java/com/devops/ticketing/gateway/AdmissionTokenFilterTest.java)). 입장 토큰은 인증 수단이 아니므로 여기에 붙일 것은 사용자 인증이다.

**`/internal` 은 "라우트를 만들지 않음" 으로 막는다.** 게이트웨이에 해당 라우트가 없어 404 다. 다만 일부 변형 표기는 게이트웨이를 지나 장부 서비스가 404 로 막았으므로, 게이트웨이만으로 지키는 경계가 아니다. 뒤에 있는 방어는 서비스마다 다르다.
- `/internal/inventory/**`: 정책이 `order-payment-service` 만 허용한다([`14-inventory-lock-service.yaml`](../../../secops/policies/cilium/14-inventory-lock-service.yaml)`:17-23`). 게이트웨이도 못 간다.
- `/internal/ledger/reconcile`: **2차 방어가 없다.** 공개 API 와 같은 8080 포트이고, 정책은 게이트웨이에 포트 전체를 연다([`16-settlement-ledger-service.yaml`](../../../secops/policies/cilium/16-settlement-ledger-service.yaml)`:17-23`). 라우트 한 줄이 잘못되면 열린다.

### 3.3 네트워크 정책

- **기본 차단**: `ticketing` 과 `data` 의 모든 파드에 양방향 빈 규칙을 걸고([`00-default-deny-all.yaml`](../../../secops/policies/cilium/00-default-deny-all.yaml)`:13-18`), 서비스별로 상대와 포트를 연다. 보내는 쪽과 받는 쪽을 쌍으로 선언한다.
- **침해 확산을 줄인다**: 게이트웨이는 PG·Kafka·재고 API 로 갈 수 없고, 일반 인터넷으로 나가는 길이 없다. 외부 주소는 관측 수집기 한 곳만 열려 있다([`30-…observability.yaml`](../../../observability/policies/30-ticketing-egress-to-platform-observability.yaml)`:19-27`).
- **L7 규칙은 카탈로그에만 있다**(GET 만 허용). 주문과 장부는 L4 까지다.
- **빈틈 1, Kafka.** 9092 리스너는 TLS 도 인증도 없다([`kafka.yaml`](../../../infra/data-ha/base/kafka/kafka.yaml)`:16-20`). Strimzi 가 만드는 NetworkPolicy 가 9092 를 모든 소스에 열고, Cilium 정책과 합집합이 된다([secops §4-1](../../../secops/README.md) 의 기록, 실물은 확인하지 못함). 다른 네임스페이스의 파드가 결제 이벤트를 위조할 수 있다는 뜻이다(추론, 시험하지 않음).
- **빈틈 2, DNS.** `kube-dns` 로 가는 질의는 모든 이름을 허용한다([`32-ticketing-dns-visibility.yaml`](../../../observability/policies/32-ticketing-dns-visibility.yaml)`:25-27`). DNS 를 통한 정보 유출은 막지 못하고 관측만 한다.
- **빈틈 3, 범위.** `platform` 클러스터의 네임스페이스에는 저장소에 정책이 없다. Loki, Prometheus(원격 쓰기 포함), 레지스트리가 인증 설정 없이 NodePort 로 열려 있다.

### 3.4 입장 통제: PSA 와 Gatekeeper

| 층 | 막는 것 | 범위 |
|---|---|---|
| 파이프라인 lint | 태그, 라벨, `runAsNonRoot`, requests/limits, 프로브 | 이 파이프라인을 거친 매니페스트만 |
| PSA `baseline` | privileged, hostPath, hostNetwork 등 | `ticketing`, `data` ([`namespaces.yaml`](../../../infra/data-ha/namespaces/namespaces.yaml)) |
| Gatekeeper `deny` | `:latest`, 라벨 누락, privileged | **prod `ticketing` 만.** `data` 는 `dryrun` |

- Pod 를 직접 만들면 PSA 가 거부한다. Deployment 로 만들면 PSA 는 경고만 하고 Gatekeeper 가 거부한다([TS-024](../../troubleshooting/README.md)). 거부 메시지까지 봐야 어느 통제가 동작했는지 알 수 있다.
- 웹훅은 fail-open 이다([`values.yaml`](../../../secops/policies/gatekeeper/values.yaml)`:8-10`). 장애 중에는 정책이 빠지고 60초 주기 감사가 나중에 찾는다. PSA 는 API 서버에 내장돼 있어 이때도 남는다.
- **강제되지 않는 것**: `runAsNonRoot`, `readOnlyRootFilesystem`, `drop: ALL`, 허용 레지스트리, digest 고정. 매니페스트에는 앞의 셋이 있지만([`deployment.yaml`](../../../infra/k8s/base/edge-gateway/deployment.yaml)`:115-124`), 빼도 클러스터가 막지 않는다. PSA 를 `restricted` 로 올리면 비루트와 capability 는 해결된다.
- **RBAC**: ArgoCD 계정은 Secret 을 직접 읽지 못한다. 그러나 `ticketing` 에 Deployment 를 만들 수 있으므로([`target-cluster-rbac.yaml`](../../../infra/cicd/argocd/target-cluster-rbac.yaml)`:42-44`) Secret 을 마운트한 파드를 띄워 간접으로 읽을 수 있다. 쿠버네티스의 일반 성질이며, 배포 권한은 Secret 읽기 권한으로 보고 관리해야 한다.

### 3.5 이미지와 공급망

- **빌드와 스캔**: 서비스 이미지는 빌드 중에 아무것도 내려받지 않는다([`Dockerfile`](../../../services/edge-gateway/Dockerfile)`:13`). 다만 기본 이미지의 무결성은 무인증 레지스트리를 믿는 데 기댄다. 파이프라인은 CRITICAL 이 하나라도 있으면 push 전에 멈춘다([`pipeline.sh`](../../../infra/cicd/pipeline.sh)`:111-122`). 기준이 CRITICAL 이라 HIGH 는 통과한다.
- **스캔 밖 이미지**: 파이프라인은 서비스 7개만 본다. `nginx-edge`, `nginx-prometheus-exporter`, `curl` 과 `data` 의 PG·Redis·Kafka 이미지는 빠진다. 외부 트래픽을 처음 받는 Nginx 가 여기에 든다. [TS-027](../../troubleshooting/README.md) 은 클러스터 안의 Trivy Operator 가 이 사각지대를 찾은 사례다. 파이프라인의 대상은 그 뒤에도 7개 그대로다.
- **무결성**: 레지스트리는 평문·무인증이고 삭제도 켜져 있다([`registry.yaml`](../../../infra/cicd/registry/registry.yaml)`:1-2, 55-58, 86-90`). 배포는 digest 가 아니라 태그를 쓴다. 이 망에 닿는 사람은 같은 태그를 바꿔 올릴 수 있고, 그 태그를 아직 받지 않은 노드는 바뀐 이미지를 검증 없이 실행한다.
- 서명, SBOM, 출처 증명은 없다. SBOM 과 설정 감사는 자원 때문에 껐다([`trivy/values.yaml`](../../../secops/trivy/values.yaml)`:8-13`). GitHub Actions 워크플로는 수동 실행용 초안이다.

### 3.6 비밀값이 실제로 있는 곳

```mermaid
flowchart TB
  G["create-secrets.sh<br/>openssl rand"] --> K["K8s Secret<br/>data · ticketing"]
  K --> A["서비스 7개<br/>환경 변수"]
  V["Vault (platform)"] --> T["dev PG 의 catalog DB<br/>1시간짜리 계정"]
  T --> X["시연 스크립트만 사용"]
  V -. "연결 안 됨" .-> A
```

| 항목 | 실제 상태 |
|---|---|
| DB·Redis 비밀번호, HMAC 키 | 무작위로 만들어 K8s Secret 에만 둔다. 이미 있으면 유지하므로 **자동 교체는 없다**([`create-secrets.sh`](../../../infra/data-ha/scripts/create-secrets.sh)`:22-31, 62-79`) |
| 앱 전달 방식 | 환경 변수([`deployment.yaml`](../../../infra/k8s/base/edge-gateway/deployment.yaml)`:75-84`). 파일 마운트보다 프로세스 정보와 덤프로 새기 쉽고, 바꾸려면 재시작해야 한다. DB 계정은 서비스마다 따로지만 Redis 는 네 서비스가 비밀번호 하나를 같이 쓴다 |
| Vault | dev 의 `catalog` DB 하나에 `rw`/`ro` 역할([`configure.sh`](../../../secops/vault/scripts/configure.sh)`:9, 60-66`). Injector 는 껐다([`values.yaml`](../../../secops/vault/values.yaml)`:7-8`). **서비스 매니페스트에 Vault 참조가 없다** |
| Vault 운영 | unseal 키 조각과 root 토큰이 운영자 맥의 파일 하나(0600, Git 제외)에 있다. 감사 로그는 stdout 으로만 나가고, 수집기는 dev·prod 의 `ticketing`·`data` 만 모아([`alloy-logs.alloy`](../../../observability/workload/alloy-logs.alloy)`:7-11`) Loki 에 남지 않는다 |
| etcd | kubeadm 템플릿에 `EncryptionConfiguration` 이 없다([템플릿](../../../infra/cluster/ansible/roles/control_plane/templates/kubeadm-config.yaml.j2)`:17-32`). 쿠버네티스 기본값이면 base64 상태로 저장된다 |

### 3.7 구간별 암호화

| 구간 | 전송 암호화 | 근거 |
|---|---|---|
| 클라이언트 → 게이트웨이 | 30843 은 TLS 1.2/1.3(자체 서명). **30880 은 평문이고 HTTPS 로 돌리지 않는다** | `nginx.conf:52-58, 111-162` |
| 게이트웨이 → 서비스 → 재고 | **평문 HTTP**, mTLS 없음 | `deployment.yaml:85-92` |
| 노드 사이 파드 트래픽 | **설정 없음**(VXLAN, WireGuard·IPsec 값 없음) | [`cilium-common.yaml`](../../../infra/cluster/helm-values/cilium-common.yaml)`:3-5` |
| 서비스 → PG | JDBC URL 에 `sslmode` 가 없다. 드라이버 기본값 `prefer` 라 TLS 를 시도하되 인증서는 검증하지 않는다(일반 지식, 실제 연결은 확인하지 못함) | 각 `deployment.yaml` 의 `DB_URL` |
| 서비스 → Redis · Kafka | **평문** | [`init.sh`](../../../infra/data-ha/base/redis/scripts/init.sh)`:12`, `kafka.yaml:17-20` |
| PG 백업, 로그 → platform | **평문 HTTP**. 백업 파일 암호화 설정도 없음 | [`backup-objectstore.yaml`](../../../infra/data-ha/overlays/prod/backup-objectstore.yaml) 의 `endpointURL`, `alloy-logs.alloy:107-111` |
| 호스트 → Vault, Vault → dev PG | TLS. 뒤쪽은 `sslmode=require` 로 인증서 검증 없음 | `configure.sh:50` |

## 4. 실측값

| 항목 | 결과 | 조건 · 원본 |
|---|---|---|
| 토큰 없음 / 잘못된 토큰 | 둘 다 403 | prod `smoke.sh`, 2026-12-23, 각 1건 · [원본](../../evidence/gate5-20261223/smoke-prod-final.txt) |
| **입장 토큰 검사** | 고치기 전 코드는 토큰 없는 요청 일부를 주문 서비스로 보냈다. 고친 코드는 시험한 표기 6종을 모두 막는다 | 로컬, 2026-12-23. 실제 라우트를 거치는 통합 테스트. 그날 밤 dev·prod 에서 우회 표기 2가지가 0.2.12 는 400(주문 서비스까지 도달), 0.2.13 은 403 인 것을 확인했다. **주문 완료까지는 확인하지 않음** |
| 장부: 공개 대사 조회 / `/internal` 호출 | 무인증 200 / 404. 상위 경로 표기 3종은 게이트웨이를 지났고 **서비스의 라우팅이** 404 로 막았다 | 같은 로컬 환경, 빈 DB, 각 1회 |
| Redis 없이 켠 게이트웨이 | 요청이 제한 없이 통과(fail-open). 앞의 Nginx 제한은 Redis 와 무관하다 | 같은 로컬 환경 |
| 금액 조작 4종 · 위조 `X-Forwarded-For` 180건 | 모두 422 · 31건 429 | prod 0.2.11, 2026-12-23, 1회. 제한은 파드마다 따로 센다 · [원본](../../evidence/gate5-20261223/prod-abuse-0.2.11.txt) |
| NetworkPolicy | 허용·차단 18항목 PASS, Hubble `DROPPED` 확인 | prod, 2026-12-04 · [원본](../../evidence/phase3/secops/netpol-verify-prod.log) |
| Gatekeeper | 위반 매니페스트 거부, 정상 1종 통과 | prod, 2026-12-04 · [원본](../../evidence/phase3/secops/gatekeeper-admission-tests.log) |
| 서비스 이미지 7개 | CRITICAL 0 · HIGH 0 · MEDIUM 91 | 배포 태그 기준, 2026-12-23 · [원본](../../evidence/image-scan-20261223/summary.txt) |
| 현재 prod 태그 7개 재스캔 | CRITICAL 0 · HIGH 0 | 게이트웨이 0.2.13 · 주문 0.2.15 · 재고 0.2.14 포함, 2026-12-24. 취약점 목록은 2026-12-22 기준 · [원본](../../evidence/trivy-current-20261224/scan.txt) |
| `nginx-edge` | CRITICAL 0 · HIGH 26 (수정판 있는 것만 세면 10) | 2026-12-05 · [TS-091](../../troubleshooting/README.md) |
| Vault 동적 계정 | 발급 → 접속 → 폐기 후 접속 실패 | dev, 2026-12-04 · [원본](../../evidence/phase3/secops/vault-demo.log) |

12-04 의 정책·Gatekeeper 시험은 그 뒤 버전에서 같은 범위로 다시 돌린 기록을 찾지 못했다.

## 5. 버린 대안과 이유

- **Istio STRICT mTLS**: 기반 스택에 없고 사이드카 메모리 부담이 있다. 오버헤드는 재지 않았다([secops §8](../../../secops/README.md)).
- **Keycloak OIDC**: IdP 메모리와 앱 변경이 필요하다(같은 절). 그 결과 `userId` 가 미인증으로 남았다.
- **서비스의 Vault 연동**: 앱이 파일에서 자격 증명을 읽게 바꾸고 클러스터 사이 인증을 먼저 설계해야 한다(같은 절).
- **Gatekeeper `Fail`**: 재기동이 잦은 환경에서 웹훅이 죽으면 파드 생성이 막혀 복구가 순환한다(TS-093).

## 6. 위험 순위와 고치는 순서

| 순위 | 위험 | 고치는 법 | 확인 방법 |
|---|---|---|---|
| **1** | 장부 대사 공개 | 게이트웨이의 `ledger` 라우트를 없애거나 관리자 인증 뒤로 옮긴다. `smoke.sh` 와 `verify-invariants.sh` 가 이 경로를 쓰므로 점검 경로를 먼저 옮긴다 | 외부 404 |
| **2** | 주문 조회에 소유자 확인 없음, 미인증 `userId` | OIDC 를 게이트웨이에서 검증하고 `userId` 를 토큰에서 꺼낸다. 조회에 소유자 조건을 건다 | 다른 사용자로 조회하면 404 |
| **3** | 토큰 검사 우회 | **고쳐서 배포했다(0.2.13).** 라우트로 판정한다. 남은 일은 Nginx 의 비정규 경로 거부와 주문 서비스의 토큰 재검증이다 | 표기 변형 시험(단위·통합), prod 에서 표기 8가지 확인 |
| **4** | 레지스트리 변조 | 인증과 TLS, digest 고정, 서명 검증 순서. Gatekeeper 에 허용 레지스트리 제약을 더한다 | 서명 없는 이미지 거부 |
| **5** | 운영자 맥의 관리자 자격 | unseal 키를 나눠 보관하고 root 토큰을 폐기한다. 사람마다 기한이 짧은 자격을 준다 | 맥의 파일만으로 봉인 해제 불가 |
| **6** | Kafka·Sentinel 무인증 | Strimzi User Operator 와 브로커 권한 검사를 켠 뒤 9093 mTLS + `KafkaUser`, 9092 제거. Sentinel 에 비밀번호 | 다른 네임스페이스에서 9092 차단 |
| 7 | 토큰 재사용, 로그의 `ticketId` | 주문 때 티켓(또는 토큰 ID)의 사용을 원자적으로 기록하고 이미 쓴 것은 거부한다. 입장 집합에서 지우는 것만으로는 이미 받은 토큰이 최대 5분 남는다. `ticketId` 는 헤더로 옮기고 로그에서 가린다 | 같은 토큰의 두 번째 주문 403 |
| 8 | 정적 비밀값, 평문 구간 | etcd 암호화 → 교체 절차 → Vault 연동. HMAC 은 키 식별자를 넣어 두 키를 같이 받는다. 30880 은 HTTPS 로 돌리고 노드 사이는 WireGuard 로 | 무중단 교체 1회. 암호화는 성능 영향을 먼저 잰다 |
| 9 | 강제 범위 | PSA `restricted`, 사이드카 스캔, 감사 로그 수집 | `audit` 위반 0 확인 뒤 올린다 |

순위는 작성자의 판단이다. 외부에서 바로 닿는지와 돈·개인정보에 닿는지를 먼저 봤다. 3위는 0.2.13 으로 배포했고, Nginx 의 비정규 경로 거부와 주문 서비스의 재검증이 남았다. mTLS 를 먼저 넣지 않는 이유는 1~3위가 모두 **정상 연결로 들어오는 요청**이라 전송 암호화로 막히지 않기 때문이다.

**하지 않은 것**: 침투 시험, WAF·봇 차단, 사용자 인증, 서비스 간 mTLS, 이미지 서명, SBOM, 저장 암호화, 비밀값 자동 교체, K8s API 감사 정책, 런타임 탐지.

## 7. 전문가가 물을 질문

1. **입장 토큰이 있는데 왜 인증이 아닌가?** "줄을 통과했다" 만 증명한다. 담긴 값은 공연, 티켓, 만료이고 사용자가 없다. 티켓도 미인증 요청에 발급된다.
2. **경로 우회의 근본 원인은?** 판정하는 곳과 라우팅하는 곳이 경로를 다르게 해석한다. 문자 하나를 막기보다 라우팅 결과를 기준으로 판정하고, 기본값을 "검사함" 으로 바꿔야 한다. 이번 수정은 주문 라우트만 닫았다. 다른 이름의 라우트로 주문 서비스를 열면 검사가 빠지므로 기본 거부는 아직 아니다.
3. **게이트웨이가 침해되면 어디까지 가나?** Redis·Sentinel, 큐·주문·장부의 8080 포트 전체, 카탈로그의 GET 이다. HMAC 키, Redis 비밀번호, TLS 개인키도 있어 토큰을 만들 수 있고 재고 카운터를 건드릴 수 있다. 초과판매는 PG 좌석 상한이 막는다. PG 와 Kafka 로 바로 가는 길은 없다.
4. **Gatekeeper 가 fail-open 인데 괜찮은가?** 이 환경에서는 타당한 선택이다. 운영이라면 복제본을 늘리고 시스템 네임스페이스를 뺀 뒤 `ticketing` 만 `Fail` 로 두는 편이 낫다.
5. **Vault 를 쓴다고 말할 수 있나?** "dev DB 하나로 동적 계정의 발급과 폐기를 실증했다" 까지만 맞다. 운영 비밀값은 K8s Secret 이다.
