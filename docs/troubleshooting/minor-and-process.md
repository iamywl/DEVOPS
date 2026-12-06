# 번호 없는 문제들 — 사전 준비·작업 방식·검증에서 나온 것

> **한 줄 결론**: [`README.md`](./README.md) 의 TS 번호 항목은 "코드·인프라를 실제로 돌리다 터진 것"만 담는다. 그 밖에 겪은 문제 — 시작 전 준비, 작업 방식의 실수, 검증자가 찾아낸 지적 — 는 TS 번호가 없어 빠져 있었다. 2026-12-04 사용자 질문("겪은 트러블슈팅 다 기록돼 있나?")을 계기로 여기에 모았다.

## A. 사전 준비에서 막힌 것

| ID | 문제 | 원인 | 조치 |
|---|---|---|---|
| A-1 | **설계 문서가 둘로 갈라져 있었다.** 로컬 미커밋 문서는 "4개 서비스 + `IaC_apple_sillicon` 클러스터 재사용", 원격 `main` 은 "7개 서비스 + 자체 Tart 클러스터". 게다가 재사용 대상 VM 은 호스트에 존재하지 않았다. `PROGRESS.md` 는 fast-forward 때 병합 충돌 | 로컬 문서 수정(12-03 17:10)과 원격 구현(12-04 09:07, 다른 환경에서 작성)이 서로를 모른 채 진행됨 | 로컬 변경을 패치로 백업 → stash → fast-forward → pop. 사용자에게 물어 **원격 7서비스 구현을 기준으로 확정**, `CONTRACTS.md` 를 진입점 + 옛 이름 매핑표로 재작성 |
| A-2 | Docker 데몬이 꺼져 있었다 | Docker Desktop 미실행 | `open -a Docker` 후 `docker info` 폴링 |
| A-3 | **JDK 21 이 없었다**(호스트 기본 24.0.1). Gradle toolchain 은 21 을 요구하고 자동 내려받기 플러그인이 없음 | `settings.gradle.kts` 에 toolchain resolver 미설정 | `brew install openjdk@21`, Gradle 에 `-Porg.gradle.java.installations.paths=/opt/homebrew/opt/openjdk@21` |
| A-4 | `k6` 미설치 | — | `brew install k6` (v2.4.0) |
| A-5 | `kubectl` 클라이언트 v1.32.1 ↔ 서버 v1.35.11 (3 minor 차이, 지원 범위 ±1 밖) | 호스트 kubectl 이 오래됨 | **미조치.** Gate 0 이 지적. 지금까지 이 차이로 생긴 문제는 관찰되지 않았다 |
| A-6 | `shellcheck` 미설치 → 스크립트는 `bash -n` 구문 검사만 | — | **미조치** |

## B. 작업 방식의 실수 (도구·절차)

| ID | 문제 | 무슨 일이 있었나 | 고친 것 |
|---|---|---|---|
| B-1 | **실패를 성공으로 보고할 뻔함** | 클러스터 구축 1차 실행을 감싼 명령이 내부 실패(`EXIT=2`)와 무관하게 종료코드 0 을 돌려줘 "완료"로 표시됨. 로그 끝을 읽고서야 실패를 확인 | 이후 실행은 종료코드를 그대로 전파하고 로그 끝에 `PIPELINE_EXIT=` 기록 (TS-003 부수 발견) |
| B-2 | `lib.sh` 를 zsh 에서 source | `BASH_SOURCE` 가 비어 SSH 키 경로가 `infra/.state/` 로 잘못 계산 → `Permission denied (publickey)` | `bash -c '. scripts/lib.sh; ssh_node …'` 로 실행. 이후 모든 에이전트 지시문에 명시 |
| B-3 | **실패 증빙을 덮어씀** | TS-002 의 근거였던 테스트 리포트 XML(`Failed to construct kafka producer` 59회)이 이후 통과한 실행에 덮어써져 원본이 없다. TS-017 의 파드 로그도 파드 교체로 유실(로컬 재현으로 대체) | 실패한 실행은 로그를 `-FAILED` 이름으로 즉시 복사. 리포트 디렉토리째 보관하지 않은 것이 결함이었다 |
| B-4 | Trivy 첫 스캔이 5분 타임아웃 뒤 빈 출력 | `--quiet` 로 오류를 가린 채 실행해 원인을 못 봄. **원인 미확정**(취약점 DB 최초 다운로드로 추정). 오류를 파일로 받도록 바꿔 재실행하자 성공 | 오류 스트림을 숨기지 않는다 |
| B-5 | **병렬 에이전트끼리 서로를 망가뜨림** | Phase 3 에서 보안 에이전트의 `default-deny` 가 GitOps 에이전트의 카나리 분석 Job 을 약 7분간 차단 | 양쪽이 TS-021/TS-036 으로 기록. 같은 클러스터를 건드리는 작업은 병렬화하지 않는다 |
| B-6 | 에이전트의 가짜 측정값·규칙 위반 | 측정 스크립트가 이전 리비전을 읽어 "0.2초 롤백" 3회(TS-034), 같은 태그로 다른 이미지 재푸시(TS-033), 검증 스크립트가 PASS 인데 무효(TS-025) | 전부 에이전트가 스스로 발견해 기록·수정. Gate 3 검증자가 수정과 거짓 실행본 분리를 확인 |
| B-7 | 계약에 없던 값을 내가 정함 | `registry.local:5000` 이 실체가 없어 레지스트리 위치를 임의로 정했고(TS-008), 그 값도 VIP 차단으로 다시 바뀜(TS-011). 백업 스토어는 에이전트가 SeaweedFS 로 교체(TS-013) | 결정은 `CONTRACTS.md` 에 반영하고 사용자에게 보고 |

## C. 독립 검증(Gate)이 찾아낸 지적 — TS 가 아닌 곳에 기록된 것

| Gate | 지적 | 기록 위치 | 상태 |
|---|---|---|---|
| 0 | kubectl 버전 차이, `shellcheck` 없음, 컨트롤 플레인 메모리 33~40% | [`PROGRESS.md`](../../PROGRESS.md) §2 | 미조치 |
| 1 | 백업 사이드카 requests/limits 누락, `part-of` 라벨 불일치, 토픽 수 11 → 실제 13, 계약 문서의 MinIO 표기 | `PROGRESS.md` Phase 1 비고 | 해결 (Kafka 파드 라벨만 예외, TS-016) |
| 2 | **Trivy CRITICAL 14건 → Gate 2 FAIL**, 게이트웨이 서킷브레이커가 버스트에서 정상 주문 35/60 을 503 으로 거절, dev 워커 CPU requests 82% | [`docs/known-limitations.md`](../known-limitations.md) G1~G3 | **미해결** (개발 단계로 이월) |
| 3 | 계약 문서에 포트 30532·30080 누락, Gatekeeper 웹훅 fail-open, nginx·curl 이미지 CRITICAL | `CONTRACTS.md` §4, TS-027 | 문서는 해결, 나머지 미해결 |

## D. 문서 검토에서 나온 내 문서의 오류

교재(`edudoc/`)를 페르소나 3인이 검토해 61건을 지적했다. 그중 사실 오류(대사가 편지 유실을 잡는다고 쓴 것, Sentinel 이 "주는 항상 하나"를 보장한다고 쓴 것 등)는 [`edudoc/REVIEW.md`](../../edudoc/REVIEW.md) 와 [`edudoc/reviews/`](../../edudoc/reviews/) 에 지적·반영 내역이 있다. 코드 대조에서 드러난 설계 한계는 [`docs/known-limitations.md`](../known-limitations.md).

## 기록의 한계

- TS-028, TS-029 는 **결번**이다(병렬 에이전트에게 번호 대역을 나눠 줬고 한쪽이 대역을 다 쓰지 않았다).
- 에이전트가 작업 중 겪고 보고하지 않은 문제가 있을 수 있다. 각 에이전트에게 "만난 문제는 전부 기록"을 지시했고 검증자가 스팟 체크했지만, 전수 확인은 아니다.
