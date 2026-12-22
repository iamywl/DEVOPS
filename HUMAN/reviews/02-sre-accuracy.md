# 02. 사실 검증 — 10년차 SRE '박준서'

## 총평

**숫자를 잘못 옮긴 곳은 거의 없다. 문제는 비교와 인과다.** 부하 비율·증감률·합계는 다시 계산해도 맞는다. 그러나 측정 조건이 다른 값을 "전→후"로 붙인 곳, 원본이 분리하지 못했다고 적은 효과를 특정 수정 덕으로 돌린 곳이 있다. 면접관이 원본을 열면 먼저 물을 곳은 아래 셋이다.

1. **카나리 롤백 "20.2~21.9 s → 8.4~14.3 s 로 줄였다" (S1)**: 시작점이 다르다. 0.1.x 도 카나리 Ready 부터 재면 9.0~10.2 s 라서 단축이라고 말할 근거가 없다.
2. **초과판매 214 → 0 의 공로 (S3)**: PG 총좌석 상한만 있던 0.2.0 에서 이미 0 이었다. `min-replicas` 는 그 뒤 0.2.6 에 들어갔다.
3. **읽기 503 37.28% → 7.04% (S4·S5)**: 두 실행의 VU 상한이 다르다. 같은 옵션 비교는 12-05 대 실행 d 하나뿐이다.

통합 덱에는 이미 끝난 일을 "미수행·미확인"으로 적은 곳이 3곳 있어 직무별 덱과 충돌한다(S6~S8).

## 대조한 범위

| 구분 | 내용 |
|---|---|
| 읽은 덱 | `portfolio/slides.md`, 직무별 덱 4개 전문. 에이전트 개편 PPTX 는 추출 텍스트(발표자 노트 포함) |
| 원본과 맞은 것 | Gate 표 · 읽기 01(12-05, v1, v2, 0.2.7 a·b, 합의안 b·c·d, 3,500) · HPA 03 · dev A/B · 쓰기 TPS · E1~E6 · PDB · 소크 · Trivy(0.1.x, 0.2.5) · 테스트 150 · 규칙 58 · 쿼리 107 · trace 40/40, 1,000/1,000, 54/6/0 · Tempo CSV · 연결 예산 · 파이프라인 301 s · 호스트 슬립 |
| 다시 계산한 것 | 503 비율 7개, L1 비율, dev A/B 감소율 4개, MTTR 평균과 차이, 카나리 Ready→복귀, PPTX 의 −37.6% 와 16줄·2,487자. 틀린 계산은 MTTR 차이 표현뿐(S19) |
| 현재 코드와 대조한 것 | prod overlay(HPA·메모리·태그), 게이트웨이 bulkhead, 재고 버킷 16, L1 TTL 1 s ±20%, Redisson 설정, 롤 한도, `max_connections` 300, Tomcat 11.0.29 |
| **확인하지 못한 것** | 클러스터 실시간 상태와 PromQL 재실행 · Gate 5 오후 재검증의 trace 60건 원본(PROGRESS 기록만 확인) · 캡처의 421.17 ms(이미지를 열지 않음) · PPTX 의 훅 시험 8건·27건(재실행하지 않음, `check-agents.py` 는 실행해 통과) · 그림은 PNG 3장과 mmd 일부만 확인 · 12-22 prod 0.2.9 배포(증빙 폴더에 prod 파일이 없고 PROGRESS §3-8-5 는 아직 "prod 0.2.7") |

기준 시점이 12-06 인 점, 통합 덱의 PR #1·Gate 6 표기는 따로 갱신한다고 해서 지적하지 않았다.

## 지적 표

`TS` = `docs/troubleshooting/README.md`, `SR` = `sre/reports/README.md`. 줄 번호는 검토 시점 작업본 기준이다.

| 번호 | 파일:줄 | 심각도 | 덱의 문장 | 근거 파일:줄의 실제 값 | 고칠 문구 |
|---|---|---|---|---|---|
| S1 | slides-devsecops.md:160, 162 · slides.md:168 | 높음 | "20.2~21.9 s 에서 8.4~14.3 s 로 줄였다" / "이전 0.1.x 는 20.2~21.9 s" | 시작점이 다르다. 0.1.x 는 **배포 시작(T0)→복귀**로 파드 기동 약 11~12 s 를 포함한다(`docs/evidence/phase3/cicd/drill-bad-run*-summary.json`, `infra/cicd/README.md`:72-80). 0.2.5 는 **Ready 뒤 주입→abort**다(SR:282-291). 0.1.x 5회를 Ready→복귀로 다시 재면 **9.0~10.2 s**. 불량 유형도 다르다(404 대 지연) | 제목 "카나리 자동 롤백 — 두 불량 유형 모두 목표 60 s 이내". 본문 "0.1.x(404): 배포→복귀 20.2~21.9 s. 0.2.5(지연): Ready 뒤 주입→abort 8.4~14.3 s. 시작점이 달라 단축으로 비교하지 않는다" |
| S2 | slides-sre.md:114, 116, 118 · slides-devsecops.md:162, 164 · slides.md:172 | 높음 | "최초 측정은 96.6 / 110.0 s … 판정식은 그대로, 분석 주기만 바꿨다(TS-073)" | 주기만 바뀐 것이 아니다. ① 주입 시점이 Running 직후→Ready 뒤로 바뀌었고 이전 값의 **약 51 s 는 파드 기동**이다(TS:723, 745, SR:300 "동일 조건 비교가 아니다") ② 8요청 동시, curl 타임아웃 3→2 s, progressDeadline 300→180 s 도 변경(TS:755-761) ③ 이전은 롤백 완료, 이후는 abort 시각(SR:282-291) | "임계값(p95·오류율·failureLimit·표본 8)은 그대로다. 분석 주기·동시 호출·curl 타임아웃을 줄였고 **주입 시점도 Ready 뒤로 옮겼다**. 이전 96.6/110.0 s 중 약 51 s 는 파드 기동이라 직접 비교하지 않는다" |
| S3 | slides-sre.md:218 · slides-middleware.md:95 · `r-mw-redis-chain.mmd` | 높음 | "PG 총좌석을 최종 권위로, SentinelSwitchGuard, min-replicas → 초과판매 214 → 0" / "원인은 비동기 복제와 '옛 master 에 확정 응답'이었다" | PG 상한만 있던 **0.2.0 에서 이미 0**(PAID 599/600 ×2, SR:171, TS:72). Guard 는 0.2.4 에서 **카운터 잔차** +346/347 을 없앤 수정이고(TS:1112), min-replicas 는 0.2.6 이라(PROGRESS:315) 0.2.5 의 0 에 기여할 수 없다. 214건의 메커니즘은 **미확정**(TS-054, SR:135). "옛 master 확정 응답"은 0.2.2 잔차에서 확인한 원인이다(TS:1066 이하) | "초과판매 214→0 은 PG 총좌석 상한(TS-062, 0.2.0)에서 달성. 이후 Guard(0.2.4)는 Redis 카운터 잔차를, min-replicas(0.2.6)는 고립된 옛 master 의 유실 창을 줄였다. 214건의 정확한 유실 경로는 미확정" |
| S4 | slides.md:210-214, 224-230 · slides-sre.md:130, 137 · slides-middleware.md:124, 130-136 · slides-devsecops.md:180-186 | 높음 | "503 37.28% → 7.04%, dropped 0 … 조건: 분산 25파드, 429 0, 조건마다 1회" | 기준은 VU 20/150, v1·v2 는 옵션 누락으로 **200/2,000**(`run-2000.console`:8, `run-2000-v2.console`:8, TS:1696). TS-130 이 "'같은 조건' 표기는 틀렸다"고 정정했다. 특히 dropped 17,772→0 은 VU 상한 차이가 섞였다. 미들웨어·DevSecOps 덱에는 이 단서가 아예 없다 | 표 아래 추가: "VU 상한이 다르다(기준 20/150, v1·v2 200/2,000, TS-130). v1·v2 쪽이 더 가혹한 조건이라 개선이 부풀려지지는 않았지만 dropped 는 비교하지 않는다. 같은 옵션 비교는 실행 d(503 0건·p95 90.2 ms)뿐" |
| S5 | slides-sre.md:178 · slides.md:287 | 높음 | "앞 세 값은 `--set` 없이 실행" | 차트의 첫 막대 37.28% 는 `--set PRE_VUS=20 MAX_VUS=150` 으로 **실행했다**(`01-read-spike-distributed/run-2000.console`:8). 옵션이 빠진 것은 7.04·13.84·3.56%. slides.md:287 은 바로 뒤 "12-05 와 d 는 `--set`" 과 모순된다 | "37.28%(12-05)와 0.00%(d)는 `--set PRE_VUS=20 MAX_VUS=150`. **가운데 세 값(7.04·13.84·3.56%)은 옵션 없이 VU 200/2,000**(TS-130)" |
| S6 | slides.md:402 | 높음 | "미수행 (Phase 3): … `data` NS 정책" | dev·prod 에 적용됐다(PROGRESS:16, `secops/README.md`:158). slides-devsecops.md:126, 216 은 "적용, PROGRESS 정정함"이라고 써서 덱끼리 충돌한다 | 목록에서 "`data` NS 정책" 삭제. `portfolio/README.md`:97, 268, 1059 도 같은 오류 |
| S7 | slides.md:127, 403 | 높음 | "0.2.x CI 파이프라인 전체 재실행 기록 **미확인**" | 0.2.7 dry-run 기록이 있다. lint·build·test·image·trivy·propose PASS, push 건너뜀, 301 s(`docs/evidence/phase5-0.2.7/pipeline.console` SUMMARY, PROGRESS:359). slides-devsecops.md:86-94 는 이를 싣고 있다 | "0.2.7 dry-run: push 를 뺀 전 단계 PASS(301 s, 12-06)". 403행에서 "0.2.x CI 전체 재실행" 삭제. slides-devsecops.md:86 의 "전 단계 PASS"도 "push 제외 전 단계 PASS"로 |
| S8 | slides.md:403 | 중간 | "미확인: 한계 5 의 0.2.x 재측정값" | 재측정했고 I4d **0**. 0.2.0 E4d 2회·02 3회(SR:173, 175, TS:73), 0.2.5 E4d 2회(SR:414). `docs/known-limitations.md` 요약표 5번도 "수정, 재측정 잔존 0" | 항목 삭제. 필요하면 "한계 5: TS-063 수정 후 재측정 잔존 0(E4d·02)" |
| S9 | slides-middleware.md:136 | 중간 | "이후 SCG 풀 max-life-time 60s, HPA min 4+4 적용으로 503 0, p95 90.2 ms" | 함께 적용한 Scouter 제외, catalog requests 500m·HPA 목표 50%, scaleUp 가속이 빠졌다. 원본은 "변경을 묶어서 적용했다. 어느 변경이 얼마나 기여했는지 분리 측정하지 않았다"(`01-read-spike-ts129/README.md`:26-33) | "이후 TS-129 묶음(Scouter 제외 · HPA min 4+4 와 scaleUp 가속 · catalog requests/목표 조정 · SCG 풀 수명)을 함께 적용해 503 0, p95 90.2 ms. 개별 기여는 분리하지 못했다" |
| S10 | slides.md:236, 242, 248 · slides-sre.md:143 · slides-middleware.md:177 | 중간 | "L1 … 2,000 RPS 503 7.04% → 13.84%", "prod 는 조건마다 1회" | 0.2.7 은 **2회**(13.84%, 3.56%)이고 7.04% 를 사이에 둔다. 같은 실행의 p95 는 1,097.1 → 833.1 ms 로 오히려 낮다(`01-read-spike-ts129/README.md`:15-16, `01-read-spike-0.2.7/README.md`:7-8). 503 만 쓰면 L1 이 악화시킨 것으로 읽힌다. "효과 없음"의 근거는 요청당 CPU 불변(약 1.2 ms)이다 | "0.2.7 두 번: 503 13.84%(파드 나이 3분)·3.56%(1시간), p95 833·469 ms. 잡음이 커서 503 으로는 L1 효과를 판정할 수 없다. 효과 없음의 근거는 요청당 CPU 약 1.2 ms 불변". 248행은 "0.2.6 1회, 0.2.7 2회" |
| S11 | slides.md:355 · slides-sre.md:230 | 중간 | "**3,500 RPS 결과는 없다.**" | 그 실행(12-06 오전)에만 맞다. 같은 날 12:43 에 유효 측정 503 7.71%·p95 1,048 ms 가 있다(PROGRESS:365). 같은 덱 slides.md:283, slides-sre.md:169 와 충돌해 보인다 | "**이 실행의 3,500 RPS 결과는 없다**(이후 12:43 에 1회 유효 측정, 503 7.71%)" |
| S12 | slides.md:262 · slides-sre.md:156 · slides-middleware.md:180 · slides-observability.md:165 | 중간 | "요청당 CPU 의 큰 몫은 에이전트" / "javaagent 임을 확인" / "기준선 잡음 0.002 / 0.040" | gateway 는 25.7% 다. dev 절대값은 prod 보다 훨씬 낮고(gateway 약 1.2 대 3.4 ms) 원본이 "prod 의 에이전트 몫을 이 표로 환산하면 안 된다"고 적었다. 기준선 3회의 잡음은 **0.009 / 0.068 ms** 로 덱 값보다 크다(`ts129-dev-ab-20261206/README.md`:9, 19, 63-64) | 제목 "dev A/B: 에이전트 둘의 몫은 catalog 40.5%, gateway 25.7%". 각주 "잡음 3회 기준 0.009/0.068 ms. dev 1파드·504 rps 의 비중이며 prod 로 환산하지 않는다" |
| S13 | slides.md:414 · slides-sre.md:262 · slides-middleware.md:236 | 중간 | "게이트웨이(요청당 CPU 약 3.4 ms, HPA max 8·노드 메모리 84%)가 3,500 RPS 의 한계" | 3.4 ms 는 TS-129 **적용 전**(에이전트 2개, 2,000 RPS 램프 중) 값이다(`docs/reports/debates/ts129-evidence.md`:17). max 8·84% 는 적용 후 3,500 RPS 값이라(`01-read-spike-ts129/README.md`:40-43) 다른 시점이 한 문장에 섞였다. 적용 후 요청당 CPU 는 기록을 찾지 못했다 | "3,500 RPS 에서 게이트웨이가 HPA max 8 에 닿고 노드 메모리가 84% 였다. 요청당 CPU 3.4 ms 는 TS-129 적용 전 값이라 다시 재야 한다" |
| S14 | slides-sre.md:206 · slides.md:293, 347 | 중간 | "HPA 연쇄: 부분(쓰기 계층 미확장) … 원인: 코드·구성" | 미확장의 원인은 **부하 구성(주문 비율 1%)**이다. 쓰기 계열은 12-05 분산 02 에서 inventory·order **3→8** 로 확장했다(`03-hpa-ts129/README.md`:27, PROGRESS:313). catalog 는 요청당 CPU 가 줄어 확장이 필요 없었다 | 원인 "시험 설계(주문 1%)". 실측 칸에 "쓰기 계열은 이 시험에서 미확장. 별도 02 분산 실행에서는 inventory·order 3→8 관측" |
| S15 | slides.md:210 · slides-sre.md:128, 134 · slides-middleware.md:126 | 중간 | "읽기 한계는 백엔드가 아니라 edge-gateway … 백엔드는 멀쩡했다" | 수정 전 단계의 진단이다. v2 의 남은 503 은 **catalog** 에서 났다(HPA max 8, CPU 166%/70%, bulkhead 가용 0, TS:1539). 기준 실행에서도 catalog CPU 는 최대 약 955m 였다(TS:1506). 이 전환이 덱에 없어 다음 장의 L1 시도가 뜬금없다 | 끝에 추가: "게이트웨이 수정 뒤 병목은 catalog(HPA max 8, CPU 166%/70%)로 옮겨 갔다. 그래서 다음에 catalog L1 을 시도했다" |
| S16 | 에이전트 개편 PPTX 6쪽 노트(본문도 같은 오해 소지) | 중간 | "문서 5개와 덱 22장이 main 에 머지됐다가 같은 날 되돌려진 일" | main 에 들어갔다 되돌려진 것은 **문서 5개뿐**. 덱 22장은 저장소가 아니라 Claude 아티팩트에 있다(`docs/discussion/2026-12-22-stale-docs/README.md`:35, 104) | "문서 5개 · 덱 22장 작성. **문서 5개가** PR #2 로 main 에 머지됐다가 같은 날 PR #3 으로 되돌려짐(덱은 저장소 밖)" |
| S17 | slides-middleware.md:114, 218, 224 | 중간 | "한도 100 = 주문 Tomcat 200 × 3 파드 ÷ 게이트웨이 최대 6 파드" / "고립된 옛 master 쓰기 유실 +59(3) … 코드·설정으로 닫히지 않았다" | 현재 prod 게이트웨이 max 는 **8**(`infra/k8s/overlays/prod/kustomization.yaml`:50)이라 8×100=800 > 600. 한도는 100 그대로이고 코드 주석도 6 기준이다(`GatewayConfig.java`:65-66). +59 는 0.2.0 값이고 이후 min-replicas 로 **완화**됐다(`docs/known-limitations.md` 요약표 3번) | "산정 당시 max 6 기준. 지금은 max 8 이라 최악 800 > 600, 재산정 필요" / "+59 는 0.2.0 측정. 0.2.6 에서 min-replicas 1/10 으로 완화, 유실 창 약 10 s 는 남음" |
| S18 | slides.md:85, 149, 342 · slides-sre.md:59 | 중간 | "PG primary MTTR / WAS: … 5.6~8.2 s", "쓰기 중단 … WAS kill(E1)은 5.59 s / 8.18 s" | 같은 지표가 아니다. PG 는 쓰기 프로브 **중단 시간**, WAS 는 Deployment **Ready 복귀 시간**이고 그동안 프로브는 모두 성공했다(SR:184). 0.2.0 에서 조건별 1회 | "WAS kill: Ready 복귀 5.59 s(유휴)·8.18 s(부하), 1 Hz 프로브 실패 0(0.2.0, 각 1회)". PG 쓰기 중단과 칸을 나눈다 |
| S19 | slides.md:149 · slides-sre.md:103, 251, 266 · slides-middleware.md:239 · `r-chart-e3-versions.png` 제목 | 낮음 | "0.2.7 이 3~4 s 길고" | 평균 21.25 → 25.31 s, 차이 **4.06 s**. 회차 순 차이는 4.05·1.10·7.02 s 라 "3~4 s"가 나오지 않는다. 원본 `e3-cnpg-kill-0.2.7/README.md`:3 의 표현을 옮긴 것 | "평균 약 4.1 s 길고(21.25 → 25.31 s, 각 3회) 이유는 조사하지 않았다" |
| S20 | slides.md:181 · slides-middleware.md:31, 83 | 낮음 | "주문 1건이 7개 서비스를 지나도 장부가 맞는다" | 주문 trace 는 **5개 서비스**다: gateway·order·inventory·settlement·notification(SR:388, PROGRESS:176). catalog 는 주문 경로에 없고 queue 는 앞선 입장 단계다(`fig-03.mmd`). slides.md:92, slides-observability.md:45 는 5개로 적었다 | "주문 1건이 5개 서비스를 지나도 장부가 맞는다" |
