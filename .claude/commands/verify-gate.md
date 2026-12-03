---
description: Run all build, IaC, security, observability, and consistency verification checks for a Phase Gate.
argument-hint: <phase-number (0-6)>
---

# Verify Gate $ARGUMENTS

**Phase $ARGUMENTS**의 완료 기준(Gate $ARGUMENTS)을 실제 명령 실행으로 검증하십시오. 추정이나 생략은 허용되지 않습니다.

## 단계별 필수 검증 항목
- **Phase 0**: `tart list`, `kubectl get nodes` (platform/dev/staging/prod), 필수 CLI 버전, 클러스터별 CPU/RAM 여유량 실측
- **Phase 1**: `kubectl get cluster,pods,svc` (CloudNativePG, Redis Sentinel, Kafka KRaft), Primary/Replica 복제 및 토픽/DLQ 송수신 테스트
- **Phase 2**: `./gradlew test build`, 동시성 테스트(`Oversell=0`, `Duplicate=0`), `docker compose` 기동, `trivy image` CRITICAL 0건
- **Phase 3**: `terraform validate`, `ansible-playbook --syntax-check`, `kustomize build`, Gatekeeper 비준수 리소스 차단 실증, Cilium 비인가 Egress 차단 실증
- **Phase 4**: 단일 주문 요청의 `trace_id`로 Tempo Trace + Loki Log + Prometheus Metric + Scouter XLog + Hubble Flow 5-Pillar 교차 조회 확인
- **Phase 5**: `k6` 4종 부하 결과(`sre/reports/`), DB/원장 불변식 SQL 결과(`Oversell=0`, `LedgerDiff=0`), `Chaos Mesh` Failover MTTR 실측
- **Phase 6**: `portfolio/README.md` 앵커/파일 링크 0 오류, `marp --html --pdf` 페이지 오버플로우 0건, `PROGRESS.md` 실측치와 100% 일치

검증 완료 후 각 항목의 **PASS / FAIL**과 근거 명령 출력을 표로 정리하고 `PROGRESS.md`를 업데이트하십시오.
