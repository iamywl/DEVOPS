# 27. 인프라 운영자 덱 검토 (VMware 10년차 운영자)

> AI 에이전트가 역할을 맡아 새 세션에서 읽었다. 실제 사람의 검토가 아니다. 쪽 번호는 고치기 전 덱 기준이다.


24쪽 이미지를 모두 보고 본문·발표자 노트를 원본과 대조했다. 원본과 어긋나거나 원본에 있는 사실이 빠진 것이 9건, 의견이 11건이다. 저장소 파일은 건드리지 않았다.

주소·포트(p.11), 경보 이름 7개와 규칙 수 63 = 43 + 20(p.19·20), 보관 기간(3일 / 72시간 / 24시간 / 14일), 런북 경로 5개, 장애 실험 수치(p.13·18·21), p.22 시간축 비례, VM 사양(p.8)은 원본과 일치했다.

## A. 확인된 오류와 누락 (원본과 대조)

**1. p.15 백업 시각이 9시간 틀렸다**
- 본문: "새벽 2시(DB 시각)에 전체를 뜨고". 노트: "시간대 설정은 따로 적혀 있지 않다."
- 근거: `infra/data-ha/overlays/prod/scheduled-backup.yaml:1` "매일 02:00(UTC) 베이스 백업", `infra/data-ha/README.md:81` "매일 02:00 UTC". 한국 시각으로 오전 11시다.
- 영향: 당직자가 새벽 2시에 백업을 찾고, 낮 11시의 백업 부하나 실패 경보는 예상하지 못한다.
- 교체: "매일 오전 11시(한국 시각, 설정은 02:00 UTC)에 전체를 뜨고". 노트의 해당 문장은 "시간대는 UTC 다(scheduled-backup.yaml 1행)"로 바꾼다.

**2. p.17 2단계와 p.16 주의 문구: `git diff` 로는 새 파일이 보이지 않는다**
- 본문: "git diff infra/k8s / 의도한 서비스만?", p.16 "커밋하지 않은 파일도 배포될 수 있으니 바뀐 줄을 꼭 본다".
- 근거: `infra/cicd/argocd/build-snapshot.sh:23` 이 `git ls-files --cached --others --exclude-standard` 로 추적하지 않는 파일까지 담는다. `git diff` 는 추적하지 않는 파일과 이미 stage 한 변경을 보여 주지 않는다.
- 교체: 2단계 캡션을 "git status --short infra/k8s 와 git diff HEAD infra/k8s / 새 파일도 배포된다"로 바꾼다. p.16 은 "커밋하지 않은 파일, 새로 만든 파일도 배포된다. git status 로 새 파일부터 본다".
- 참고: `CLAUDE.md` 의 현재 상태 문단도 `git diff infra/k8s` 만 적고 있다. 덱은 원본을 따랐지만 빈틈은 실제로 있다.

**3. p.10 "막힌 기록은 Hubble 로 본다"는 나중에 조회할 수 없다**
- 근거: `docs/troubleshooting/README.md:53` (TS-043, 링버퍼가 약 1분 만에 덮여 사후 조회 불가), `observability/README.md:108`, `:214`.
- 영향: 방화벽 운영자는 차단 로그가 남는다고 가정한다. 다음 날 찾으면 없다.
- 교체: "막힌 것은 Hubble 로 그 순간에만 볼 수 있다. 약 1분 뒤 덮이므로 재현하면서 본다(TS-043)".

**4. p.17 5단계 "verify.sh prod / 경보 목록"은 방금 바꾼 것을 확인하지 않는다**
- 근거: `infra/data-ha/scripts/verify.sh` 에는 `ticketing` 네임스페이스를 보는 줄이 없다. PG·Redis·Kafka 만 본다. 서비스 이미지를 바꾼 뒤 이 점검이 PASS 여도 배포가 됐다는 뜻이 아니다.
- 교체: "ArgoCD 가 Synced·Healthy / 파드의 이미지 버전 / 경보 목록". 한 줄 덧붙인다: "smoke.sh prod 는 그 좌석을 팔지 않을 때만(p.23)".

**5. p.24 "맥이 잠들었다 깸 → 2026-12-04-host-sleep.md"는 절차가 아니라 사고 기록이다**
- 근거: `docs/guide/04-operator.md` "가" 절은 먼저 `(cd infra/ops && ansible-playbook resume.yml)` 을 실행하라고 하고, 이 런북을 "그때의 기록"으로 링크한다. 런북 첫 표도 발생 일시와 증거 목록이다. `docs/open-issues.md` 5번도 "깨어난 뒤에는 resume.yml".
- 교체: 문서 칸을 "먼저 resume.yml (04-operator.md '가'). 경위는 2026-12-04-host-sleep.md"로 바꾼다.

**6. 맥 덮개를 닫지 말라는 말이 어디에도 없다 (p.2·23·24)**
- 근거: `HOWTOUSE.md` §2 와 §8-0 "덮개를 닫으면 VM 9대가 시계째 얼고…", `docs/open-issues.md` 5번. `caffeinate` 는 덮개 닫힘을 막지 못한다고 적혀 있다.
- 영향: 서버실 장비에 익숙한 사람이 가장 쉽게 저지를 사고인데, 덱에는 p.24 표의 "잠들었다 깸" 한 줄뿐이다.
- 교체: p.24 "하지 않는다"에 "맥 덮개 닫기, 전원 뽑기 → VM 9대가 시계째 멈춘다(복구에 34분 걸린 적이 있다)"를 넣는다. p.2 "아직 없는 것"에 "덮개를 닫아도 안 자게 하는 설정"을 넣는다.

**7. p.8 "하나뿐인 것 세 가지"는 원본보다 가볍다**
- 근거: `docs/guide/expert/platform.md` §7 표는 단일 장애 지점 네 가지를 적는다(Vault 키 파일 포함). 같은 문서의 인수인계 메모는 "etcd: 컨트롤 플레인이 하나인데 스냅샷 절차를 저장소에서 찾지 못했다"고 적는다. `HOWTOUSE.md` §8-2 는 `.state/`, kubeconfig, Vault 키가 "백업되어 있지 않다"고 적는다.
- 영향: prod cp 카드가 "멈춘다"까지만 말한다. VMware 운영자는 vCenter 처럼 다시 켜면 된다고 읽는다. 실제로는 cp 디스크를 잃으면 클러스터 설정을 복원할 백업이 없다.
- 교체: prod cp 카드에 "etcd 백업 절차가 없다. 이 VM 의 디스크를 잃으면 클러스터를 다시 만든다"를 넣는다. 맥 카드의 빈 자리에 "접속 파일과 Vault 키(.state/, kubeconfig/)도 사본이 없다. 지우면 들어갈 방법이 없다"를 넣는다.

**8. p.22 원인 문구가 집계와 다르다**
- 본문: "부하 생성기 44개도 같은 서버에서 돌았다".
- 근거: `sre/reports/03-hpa-node-memory/run-112247/aggregate.txt:9-11` 은 prod-w2 30개, w3 7개, w1 7개다.
- 교체: "부하 생성기 44개 중 30개가 w2 에 몰렸다". w2 가 먼저 찬 이유도 설명된다.
- 같은 쪽 피해 카드 "DB 3대가 차례로 재시작": `platform.md` §4.2 는 첫 1대가 이 시험 전(약 11:16~11:17, 추정)이라고 적는다. 노트에만 있다. 본문을 "DB 3대(1대는 시험 직전으로 추정)"로 바꾼다.

**9. p.13 "사본이 모두 없으면 쓰기가 멈춘다"가 노트에만 있다**
- 근거: `infra/data-ha/overlays/prod/patch-cnpg.yaml:27-32` (`number: 1`, `dataDurability: required`, 주석 "standby 가 2대 모두 사라지면 쓰기가 블록된다(의도)").
- 영향: Oracle 용어로는 Maximum Availability 가 아니라 Maximum Protection 에 가깝다. 당직자는 이 상태를 고장으로 보고 DB 를 건드릴 수 있다.
- 교체: 조심할 점에 "사본 2대가 모두 죽으면 주문이 전부 멈춘다. 설계대로이며(Data Guard 의 최대 보호 모드 격) 손으로 풀지 않는다"를 넣는다. 자리가 모자라면 "목표 30초는 3회 중 1회 넘었다"를 노트로 내린다.

## B. 의견 (옛 기술을 아는 사람에게 오해를 주는 비유, 첫날 밤에 필요한 것)

**10. p.8 "prod cp (vCenter 격 관리 서버)"는 위험을 낮춰 보이게 한다**
- vCenter 가 죽어도 vSphere HA 는 호스트의 에이전트로 동작한다. 여기서는 cp 가 죽으면 죽은 노드의 파드를 다른 노드에 다시 띄우지 못하고, 죽은 파드가 Service 대상에서 빠지지도 않는다(쿠버네티스 일반 동작, 이 저장소에서 시험하지 않음: `docs/known-limitations.md` 9절).
- 제안: "vCenter 와 HA 판단을 겸한다. 죽으면 다른 서버에 다시 띄우기와 풀에서 빼기도 멈춘다".

**11. p.23 5번 복원 훈련은 1~4번과 달리 운영에 쓰는 작업이다**
- `infra/ops/restore-drill.yml:36-38` 이 운영 DB 에 `pg_switch_wal()` 을 실행하고, `:57` 이 prod `data` 에 임시 DB 를 만든다. 메모리 확인(`:22-26`)은 워커가 모두 85% 이상일 때만 멈춘다.
- 제안: 5번 오른쪽을 "약 2분. prod 에 임시 DB 를 만들었다 지운다. 3번에 WAL·메모리 경보가 없을 때만"으로 바꾸고, 1~4번에 "읽기만" 표시를 붙인다.
- "운영 DB 와 값이 같다"는 주문이 들어오는 중이면 같지 않을 수 있다(`:87` 은 "적으면 실패"). "운영 DB 보다 적지 않다"가 정확하다.

**12. p.9 "그 서버가 죽으면 다른 서버 IP 로 바꿔 접속해야 한다"는 판매 API 에만 맞다**
- platform-w1(.28)은 레지스트리, 백업, 관측이 주소로 고정해 쓴다(`CONTRACTS.md` §4). 사람이 .29 로 화면을 열 수는 있어도 클러스터끼리의 연결은 돌아오지 않는다.
- 제안: "판매 API 는 .34, .35 로도 열린다. platform 의 .28 은 다른 클러스터가 주소로 박아 쓰므로 바꿔도 이미지 받기와 백업 보관은 멈춘다".

**13. p.3 대응표에 VM 스냅샷과 재부팅 습관에 대한 행이 없다**
- VMware 운영자는 변경 전에 스냅샷을 찍고, 문제가 나면 되돌리거나 재부팅한다. 노드 VM 하나만 옛 상태로 돌리면 etcd 와 DB 사본이 어긋난다(일반 지식, 이 저장소에서 시험 없음).
- 제안 행: "VM 스냅샷 · 재부팅 | 없음. Git 과 백업 복원 | VM 하나만 되돌리면 DB 사본이 어긋난다. 끄기와 켜기는 stop.sh 와 resume.yml 로만 한다".

**14. p.4 "대응이 깨지는 곳" 중 두 행은 Oracle 에서도 똑같다**
- "관리 서버(cp)가 살아 있어야 전환된다": Data Guard 자동 전환도 Observer 가 살아 있어야 한다. 차이는 Observer 격인 cp 가 1대이고 배포와 확장도 함께 맡는다는 점이다.
- "이미 맺은 연결은 끊긴다": TAF 나 Application Continuity 없이는 Oracle 도 같다. SCAN 은 RAC 의 것이라 Data Guard 의 역할 기반 서비스가 더 가까운 비유다.
- 제안: 첫 행 "Observer 격인 cp 가 1대뿐이고 배포·확장도 함께 맡는다". 둘째 행 왼쪽 "역할 기반 서비스 이름", 오른쪽 "TAF 같은 자동 재접속은 없다. 앱이 재시도한다".

**15. 첫날 밤에 필요한데 덱에 없는 것**
- 담당자 연락처: p.20·24 가 "담당자를 부른다"고 하는데 방법이 없다. `04-operator.md` 도 "당직을 넘길 때 연락 방법을 여기에 적어 둔다"로 비어 있다. 이 칸은 사용자만 채울 수 있다.
- 기본 조회 명령 세 줄(`kubectl --kubeconfig … get pods -A`, `describe pod`, `logs`): p.11 은 접속 파일 경로만 준다.
- Vault 주소(`https://192.168.67.28:30820`)와 "켜면 봉인 상태로 뜬다, resume.yml 이 푼다"(`HOWTOUSE.md` §2).
- 비밀번호 확인 위치: 노트에만 있다. p.11 하단 띠에 "비밀번호 확인 명령은 HOWTOUSE.md §3"을 넣는다.

**16. p.7 은 VMware 용어를 그대로 쓰면 더 빨리 읽힌다**
- requests 와 limits 는 vSphere 의 Reservation 과 Limit 에 대응한다. 스왑도 없다.
- 제안: 왼쪽 그림 제목 "파드 하나 (vSphere 의 Reservation 과 Limit)". 조심할 점 첫 문장 "벌루닝도 스왑도 없다".

**17. p.5 "진짜 컴퓨터 / 가짜 컴퓨터"는 이 독자에게 맞지 않는다**
- 입문 덱의 표현으로 보인다. VM 을 10년 다룬 사람에게는 "맥북 · 물리 호스트 1대(ESXi 격)", "VM 9대 · 게스트(쿠버네티스에서는 노드)"가 맞다.

## C. 조판

**18. p.6 왼쪽 작은 글 "YAML: 항상 3개가 떠 있어야 해"만 반말이다**
- "YAML: 항상 3개가 떠 있어야 한다"로 맞춘다.
- "맞춘다" 상자에서 아래 띠로 내려가는 선에 화살촉이 없어 도는 방향이 보이지 않는다. 내려가는 선에도 화살촉을 넣는다.

**19. 카드 아래쪽이 비어 있다 (p.2, p.8, p.24)**
- p.2 는 카드 세 개가 높이의 절반만 쓴다. p.8 은 "맥" 카드가 한 줄뿐이다. p.24 "하지 않는다" 카드는 아래 3분의 1이 비었다.
- 6·7·15번의 추가 문구를 이 자리에 넣으면 따로 고칠 필요가 없다.
- p.8 그림은 cp 막대에만 숫자가 없고 "숫자는 GB, cp 는 모두 3"이 떠 있다. cp 막대 안에 "cp 3"을 넣고 주석은 지운다.

**20. 두 줄 글의 줄 간격과 줄 나눔 (p.23, p.21)**
- p.23 3번 행 오른쪽 "Watchdog 은 늘 울린다. DLQ 경보는 옛 / 메시지일 수 있다"는 줄 간격이 좁고 "옛"에서 끊긴다. "Watchdog 은 늘 울린다 / DLQ 경보는 옛 메시지일 수 있다"로 줄을 지정한다.
- p.21 아래 상자는 세 항목이 2 + 1 로 나뉘고 둘째 줄에만 구분점이 없다. 한 줄에 하나씩 세 줄로 하거나, 첫 줄을 "아직 해 보지 않은 것"만 두고 둘째 줄에 세 항목을 "·" 로 잇는다.

## 검토에 쓴 파일

- 덱: `portfolio/story/decks/DEVOPS_infra_operator.pptx`
- 대조한 원본 (모두 `` 아래):
  - `CONTRACTS.md`, `HOWTOUSE.md`, `docs/platform-contract.md`
  - `docs/guide/04-operator.md`, `docs/guide/expert/platform.md`, `docs/open-issues.md`, `docs/known-limitations.md`, `docs/troubleshooting/README.md`
  - `infra/ops/README.md`, `infra/ops/restore-drill.yml`
  - `infra/data-ha/overlays/prod/scheduled-backup.yaml`, `patch-cnpg.yaml`, `infra/data-ha/README.md`, `infra/data-ha/scripts/verify.sh`
  - `infra/cicd/README.md`, `infra/cicd/argocd/build-snapshot.sh`
  - `infra/k8s/components/rollouts-canary/`
  - `observability/README.md`, `observability/rules/`
  - `secops/policies/`
  - `sre/reports/README.md`, `sre/reports/e3-cnpg-kill-0.2.13/`, `e7-refund-drill/`, `03-hpa-node-memory/run-112247/aggregate.txt`
  - `sre/runbooks/`
