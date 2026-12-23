# 배포 이미지 취약점 스캔 (2026-12-23)

**결론**: 지금 배포된 서비스 이미지 7개 모두 CRITICAL 0, HIGH 0 이다. MEDIUM 91건과 LOW 15건은 남아 있다.

- 대상: 맥의 Docker 에 있는 배포 태그 7개. 클러스터가 꺼진 상태에서 로컬 사본을 스캔했다.
- 명령: `trivy image --skip-db-update --skip-java-db-update --offline-scan --scanners vuln <이미지>`
- 취약점 DB: 2026-12-22 13:16 UTC 갱신본. 그 뒤에 공개된 취약점은 들어 있지 않다.
- Redis, PostgreSQL, Kafka 같은 외부 이미지는 이 스캔에 없다.
- 결과: [`summary.txt`](./summary.txt)
