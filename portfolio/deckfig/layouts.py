"""갈래가 많은 그림의 배치. 글은 같은 이름의 .mmd 원본에서 옮겼다. 원본을 고치면 여기도 고친다."""
from .grid import Grid

D = {"dash": True}
LAYOUTS = {
    "s-arch": Grid(50, {
        "U": (0, 32.5, 11, 9, "사용자\nk6", "dark"), "GW": (20, 31, 19, 12, "게이트웨이\nNginx + Spring", ""), "SVC": (46, 30, 24, 14, "서비스 6개\n대기열 · 카탈로그 · 재고\n주문 · 정산 · 알림", ""),
        "DATA": (77, 29, 21, 16, "PostgreSQL\nRedis · Kafka\n각 3벌", "", "can"), "DEV": (20, 6, 18, 9, "같은 서비스 7개\n1벌씩, 먼저 배포", ""),
        "OPS": (46, 6, 24, 9, "배포 · 비밀\nArgoCD · 레지스트리 · Vault", ""), "OBS": (75, 6, 23, 9, "관측 · Prometheus\nLoki · Tempo", "")},
         [("U", "GW", "HTTPS", {"at": (14.5, 34.6)}), ("GW", "SVC"), ("SVC", "DATA"), ("OPS:l", "DEV:r", "배포", {**D, "at": (41.8, 8.3)}), ("OPS:b@.35", "SVC:t@.35", "배포", {**D, "at": (51.3, 21.6)}),
          ("SVC:t@.75", "OBS:b@.6", "신호", {**D, "mid": 21.6, "at": (67.2, 26.9)}), ("DEV:b", "OBS:b@.3", "신호", {**D, "mid": 18.4, "at": (34, 20.8)})],
         [(18, 24, 82, 25, "prod 클러스터 (VM 4대)", "blue"), (18, 0, 22, 17, "dev 클러스터 (VM 2대)", "green"), (43.5, 0, 56.5, 17, "platform 클러스터 (VM 3대)", "gray")]),
    "fig-04": Grid(34, {
        "SRC": (0, 1, 13, 11, "소스 · lint", ""), "BUILD": (17.4, 1, 13, 11, "build\n단위 35 PASS", ""), "TEST": (34.8, 1, 13, 11, "통합 시험\n23 PASS", ""), "IMG": (52.2, 1, 13, 11, "이미지\n7 PASS", ""),
        "TRIVY": (69.6, 1, 13, 11, "Trivy 검사\nCRITICAL 0?", "bad"), "STOP": (87, 1, 13, 11, "CRITICAL 14\npush · propose\n안 함 (의도)", "bad"),
        "ARGO": (0, 20, 15, 12, "ArgoCD\n수동 Sync", "off"), "GK": (20, 20, 19, 12, "위반 5/5 거부\nGK 4 · PSA 1\nCilium 18/18", ""), "RO": (44, 20, 15, 12, "카나리\n20→50→100%", ""), "AN": (64, 20, 14, 12, "분석\n통과?", "warn"),
        "RB": (84, 18, 16, 6.8, "자동 중단\n20.2~21.9초", "ok"), "PROMO": (84, 27, 16, 6.8, "승격\n87.4 · 93.8초", "ok")},
         [("SRC", "BUILD"), ("BUILD", "TEST"), ("TEST", "IMG"), ("IMG", "TRIVY"), ("TRIVY", "STOP", "실패", {"color": "C0392B", "at": (84.8, 4.6)}), ("TRIVY:b", "ARGO:t", "통과하면", {**D, "at": (42, 14.4)}),
          ("ARGO", "GK"), ("GK", "RO"), ("RO", "AN"), ("AN", "RB:l", "아니오", {"at": (80.8, 19.4)}), ("AN", "PROMO:l", "예", {"at": (80.6, 32.4)})]),
    "s-ts129-debate": Grid(60, {
        "A": (0, 9.75, 21, 12, "첫 가설\nJSON 변환이 CPU\n→ L1 캐시", "warn"), "B": (39, 9.75, 22, 12, "가설 기각 (TS-129)\n요청당 CPU 약 1.2 ms", "bad"),
        "C1": (68, 0, 32, 9.5, "backend\n에이전트 2개 약 1 ms (추정)", ""), "C2": (68, 11, 32, 9.5, "observability\n텔레메트리 15~35% (추정)", ""), "C3": (68, 22, 32, 9.5, "infra · 최소 6+6 제안\n램프 용량 · 연결 수명", ""),
        "R2": (0, 38, 24, 22, "2라운드 반론\ninfra 6+6 → 4+4\nbackend 비중 미측정\nobservability\n0.3~0.8 ms 추정", ""), "D": (28.5, 38, 19, 22, "결론\ndev A/B 로 분해\n잡음 초과 +\n15% 이상만 채택", "info"),
        "E": (52, 38, 26, 22, "dev 실측\n에이전트 끔: catalog\n−40.5%, gw −25.7%\n샘플러 · 로그 ·\n히스토그램: 효과 없음", "ok"), "F": (82.5, 38, 17.5, 22, "prod 적용\n2,000 RPS\n503\n37.28% → 0", "ok")},
         [("A", "B", "prod 응답 376 B\n503 7.04 → 13.84%", {"at": (30, 11.4), "fit": 17}), ("B", "C1:l"), ("B", "C2:l"), ("B", "C3:l"), ("C3:b", "R2:t", "각자 제안", {"mid": 35, "at": (48, 33)}), ("R2", "D"), ("D", "E"), ("E", "F")]),
    "fig-26": Grid(40, {
        "IMPL": (0, 5, 23, 10, "구현 에이전트\n코드 · 인프라 · 증빙", ""), "GV": (37, 2, 25, 16, "gate-verifier\n독립 재실행 · 읽기 전용", "dark"),
        "DONE": (75, 0, 25, 9, "메인 세션이 PROGRESS.md\n를 DONE 으로 갱신", "ok"), "FIX": (75, 11, 25, 9, "원인 수정 후 재검증 또는\n사용자 방침으로 이월", ""),
        "G2": (0, 29, 23.5, 11, "Gate 2 · 서킷브레이커 503\nTrivy 14\n→ 재검증 PASS (12-05)", "ok"), "G3": (25.5, 29, 23.5, 11, "Gate 3 · 계약 누락\nfail-open", "warn"),
        "G4": (51, 29, 23.5, 11, "Gate 4 · Tempo OOM\n트레이스 단절\n→ 재검증 PASS (12-05)", "ok"), "G5": (76.5, 29, 23.5, 11, "Gate 5 · 12-05, 12-06\n12-23 모두 FAIL\n(원래 목표 유지)", "bad")},
         [("IMPL", "GV", "완료 보고"), ("GV:r@.15625", "DONE:l", "ALL PASS"), ("GV:r@.84375", "FIX:l", "FAIL 있음"), ("FIX:b", "GV:b@.8", "", {"mid": 22.5}),
          ("G2:t", "GV:b@.4", "", {**D, "mid": 25.8}), ("G3:t", "GV:b@.4", "", {**D, "mid": 25.8}), ("G4:t", "GV:b@.4", "", {**D, "mid": 25.8}), ("G5:t", "GV:b@.4", "", {**D, "mid": 25.8})]),
    "s-gate5-causes": Grid(46, {
        "W": (2, 6, 26, 11, "쓰기 192.7 / 238.8 TPS\n목표 500~1,000", ""), "R": (39, 5, 29, 12.5, "읽기 (캐시 끔)\n2,000 RPS p95 47~189 ms\n3,500 RPS 503 13.78%", ""), "P": (80.5, 6, 18, 11, "HPA 연쇄\n7개 중 4개만 확장", ""),
        "W1": (1, 28, 15.2, 12.5, "차단기가 느린\n성공을 장애로 집계\n(고침, TS-135)", "ok"), "W3": (17.6, 28, 15.2, 12.5, "다음 병목은 맥 CPU\n(유휴 0~2%,\nTS-140)", "warn"), "H1": (34.2, 28, 15.2, 12.5, "생성기와 서버가\n한 호스트", "warn"),
        "R1": (50.8, 28, 15.2, 12.5, "요청당 CPU\n게이트웨이\nHPA max 8", "info"), "H2": (67.4, 28, 15.2, 12.5, "작업자 실수\nTS-127 · TS-130\n(이전 측정 무효)", "bad"), "P1": (84, 28, 15.2, 12.5, "부하를 올리면\n노드 메모리 고갈\n(TS-143)", "warn")},
         [("W:b", "W1:t", "", {"mid": 21}), ("W:b", "W3:t", "", {"mid": 21}), ("W:b", "H1:t@.35", "", {"mid": 21}), ("R:b", "H1:t@.65", "", {"mid": 23.8}), ("R:b", "R1:t", "", {"mid": 23.8}), ("R:b", "H2:t", "", {"mid": 23.8}), ("P:b@.61", "P1:t", "")],
         [(0, 0, 100, 18.6, "Gate 5 미달 항목 (목표 유지)", ""), (0, 26, 100, 20, "_원인 (측정으로 좁힌 것)", "")]),
    "r-dso-layers": Grid(44, {
        "CI": (2, 6.5, 28, 9, "CI pipeline.sh\nlint · build · test · image", ""), "TV": (2, 20.5, 28, 9, "Trivy\nCRITICAL 이면 중단", "bad"), "TF": (2, 34, 28, 8.5, "Terraform\nQuota · LimitRange · RBAC", ""),
        "PSA": (38, 6.5, 24, 7, "PodSecurity baseline", ""), "GK": (38, 18, 24, 14, "Gatekeeper\n3 템플릿 · 6 제약\n:latest · 라벨 · privileged", ""),
        "HUB": (70, 6.5, 28, 7, "Hubble DROPPED 관측", ""), "CNP": (70, 18, 28, 14, "CiliumNetworkPolicy\ndefault-deny +\nIngress/Egress 대칭", ""), "VLT": (70, 35.5, 28, 7, "Vault 동적 DB 자격증명", "")},
         [("CI:b", "TV:t"), ("TV", "GK"), ("PSA:b", "GK:t"), ("GK", "CNP"), ("CNP:t", "HUB:b"), ("CNP:b", "VLT:t", "", D)],
         [(0, 0, 32, 44, "빌드 · 공급망", "gray"), (36, 0, 28, 44, "admission (prod)", "blue"), (68, 0, 32, 44, "런타임", "green")]),
    "r-dso-gitops": Grid(38, {
        "DEV": (0, 2, 12, 9, "개발자", "dark"), "SNAP": (29, 1, 18, 11, "gitsnap\n클러스터 내부 Git", "", "can"), "ARGO": (61, 1, 17, 11, "ArgoCD\n수동 Sync", ""), "DEVC": (86, 1, 14, 11, "dev\nDeployment", ""),
        "GH": (0, 25, 12, 10, "GitHub", "off", "can"), "RO": (20, 25, 15, 10, "prod\nRollout", ""), "AN": (42, 24, 24, 12, "AnalysisRun\np95 ≤ 1.0초\n오류 ≤ 10%", "warn"),
        "PRO": (77, 20.5, 23, 7.6, "100% 승격\n87.4 / 93.8초", "ok"), "AB": (77, 30, 23, 7.6, "중단 · 롤백\n8.4~14.3초", "bad")},
         [("DEV", "SNAP", "build-snapshot.sh", {"fit": 17}), ("SNAP", "ARGO", "smart HTTP", {"fit": 13}), ("ARGO", "DEVC"), ("DEV:b", "GH:t", "Sync 안 함", D), ("ARGO:b", "RO:t", "", {"mid": 17.5}), ("RO", "AN"),
          ("AN", "PRO:l", "통과", {"at": (69, 22.3)}), ("AN", "AB:l", "실패", {"at": (69, 36.6)})]),
    "r-mw-ha": Grid(54, {
        "P1": (3, 15, 11, 9, "primary", "dark", "can"), "P2": (21, 11.8, 11, 7.4, "standby", "", "can"), "P3": (21, 20.2, 11, 7.4, "standby", "", "can"),
        "RM": (39, 15, 11, 9, "master", "dark"), "RR": (56, 12.5, 14, 14, "replica 2\nmin-replicas\n-to-write 1", ""), "SN": (39, 30, 31, 6, "sentinel 3 · quorum 2", ""),
        "K": (76.5, 15, 20.5, 19, "브로커 3 · RF3\nmin.insync\n.replicas 2", ""), "S3": (3, 46, 45, 8, "platform 의 백업 저장소 SeaweedFS (NodePort 30900)", "warn", "can")},
         [("P1", "P2:l"), ("P1", "P3:l"), ("RM", "RR"), ("SN:t@.17742", "RM:b", "", D), ("P1:b", "S3:t@.12222", "base backup · WAL 아카이브", {"at": (22, 42.8)})],
         [(0, 0, 100, 39.5, "prod 워커 3대 (hostname required anti-affinity: 같은 역할은 서로 다른 노드에)", "gray"), (1.5, 6, 32.5, 32, "PostgreSQL 17 · quorum 동기 복제", "blue"), (37, 6, 35, 32, "Redis Sentinel", "blue"), (75, 6, 23.5, 32, "Kafka KRaft · Strimzi", "blue")]),
    "r-obs-flow": Grid(56, {
        "CIL": (2, 6, 17, 8, "Cilium / Hubble", ""), "DATA": (2, 18, 17, 10, "데이터\nPG · Redis · Kafka", ""), "SVC": (2, 34, 17, 18, "서비스 7개\n지표 · JSON 로그\nOTel + Scouter", ""), "ALY": (25, 10, 13, 14, "Alloy\n지표 · 로그\n수집", "info"),
        "PROM": (53.5, 6, 15, 9, "Prometheus", "dark", "can"), "LOKI": (53.5, 19, 15, 9, "Loki", "dark", "can"), "OTEL": (53.5, 32, 14.5, 10, "OTel Collector\n표본 추출", ""), "TEMPO": (71.5, 32, 11, 10, "Tempo", "dark", "can"),
        "SCO": (53.5, 45, 15, 9, "Scouter", "dark", "can"), "AM": (85, 6, 13.5, 9, "AlertManager\n수신자 null", "warn"), "GRAF": (85, 19, 13.5, 9, "Grafana\n대시보드 5", "ok")},
         [("CIL", "ALY:l"), ("DATA", "ALY:l"), ("SVC:t", "ALY:b"), ("ALY", "PROM:l", "remote-write", {"mid": 40.7, "at": (45.9, 8.4)}), ("ALY", "LOKI:l", "push", {"mid": 40.7, "at": (45.9, 25.6)}), ("SVC:r@.16667", "OTEL:l", "OTLP", {"at": (45.9, 34.9)}),
          ("SVC:r@.86111", "SCO:l", "UDP/TCP", {"at": (45.9, 47.4)}), ("OTEL", "TEMPO"), ("PROM", "AM"), ("PROM:r@.8", "GRAF:l@.25", "", {"mid": 81}), ("LOKI", "GRAF:l"), ("TEMPO:r", "GRAF:b"), ("TEMPO:t", "PROM:r@.8", "", {**D})],
         [(0, 0, 39.5, 56, "dev / prod 클러스터", "blue"), (51.5, 0, 48.5, 56, "platform 클러스터 (고정 NodePort)", "gray")]),
    "r-obs-pillars": Grid(27, {
        "O": (35, 0, 30, 6.5, "주문 1건 (trace_id)", "dark"), "T": (0, 14, 18.4, 13, "Tempo\n5 서비스 49 스팬\nKafka 스팬 11\n한 trace", "ok"), "P": (20.4, 14, 18.4, 13, "Prometheus\nexemplar 로\ntrace 점프", "ok"),
        "S": (40.8, 14, 18.4, 13, "Scouter XLog\ntraceparent\n문자열 매칭", "ok"), "L": (61.2, 14, 18.4, 13, "Loki\ntrace_id 조회는\n부분 (edge 2줄)", "warn"), "H": (81.6, 14, 18.4, 13, "Hubble\n시간창 · 워크로드\n상관만 (L7 0)", "warn")},
         [("O:b", f"{k}:t", "", {"mid": 10}) for k in "TPSLH"]),
    "fig-27": Grid(26, {
        "A": (0, 0, 19.5, 26, "이전 · limit 768Mi\n힙 75% · CPU 1\n503 37.28%\ndropped 17,772\np95 중앙 2,630.6 ms\nOOM 1", "bad"),
        "B": (28, 0, 21, 26, "v1 · 힙 55% 적용 안 됨\n이미지 JDK_JAVA_OPTIONS\n(75%)가 우선 (TS-126)\n503 24.18%\ndropped 5,599\np95 중앙 5,863.3 ms\nOOM 2", "warn"),
        "C": (58.5, 0, 19, 26, "v2 · 힙 564Mi 적용\n503 7.04%\ndropped 0\np95 중앙 1,097.1 ms\nOOM 0", "ok"),
        "D": (81, 0, 19, 26, "다음 병목\ncatalog-search\nHPA 8/8\nCPU 166% / 70%\n게이트웨이의\ncatalog bulkhead\n가용 최소 0", "warn")},
         [("A", "B", "1차 수정\nlimit 1Gi\n힙 55%", {"fit": 8.6}), ("B", "C", "TS-126\nJDK 옵션\n덮어쓰기", {"fit": 9.6}), ("C", "D")]),
}
