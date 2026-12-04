# 기술 스택 아이콘 출처 (Provenance Manifest)

> **공식 자산 전용 규칙**: 이 디렉토리의 모든 로고/아이콘은 해당 프로젝트의 **공식 배포처**(CNCF artwork 저장소, 프로젝트 공식 브랜드/프레스 페이지, 프로젝트 공식 GitHub 조직 저장소)에서 **원본 그대로** 내려받은 파일이다.
> 다시 그린 유사 로고, 이모지, 서드파티 아이콘 팩(simple-icons, devicon, flaticon, iconify, svgrepo, wikimedia 재업로드 등)은 사용하지 않는다.
> 공식 자산을 확보하지 못한 기술은 대체물을 넣지 않고 하단 "미확보" 섹션에 기록한 뒤 텍스트 라벨로 표기한다.

- 수집일(retrieval date): **2026-12-04** (전 항목 동일)
- 원본 파일은 수정하지 않았다. `<name>.png`는 원본을 폭 256px로 래스터화한 사본이다 (SVG → `rsvg-convert 2.56.3 -w 256 -a`, PNG 원본 → `sips --resampleWidth 256`). 비율·색상 변경 없음, 배경 투명.
- 공식 SVG가 없는 3종(Redis, Tart, Scouter)은 공식 PNG를 `<name>-original.png`로 보관하고 `<name>.png`가 256px 사본이다.
- "라이선스/상표 고지" 열은 출처가 명시한 내용만 적었다. 확인하지 못한 경우 `not stated`로 표기했으며 추정하지 않았다.
- 모든 로고는 각 소유자의 상표다. 이 저장소에서는 "해당 기술을 사용했다"는 사실을 지칭하는 용도로만 쓰며, 후원·인증·제휴를 암시하지 않는다.

## 1. CNCF 프로젝트 (출처: `cncf/artwork`)

출처 소유자: Cloud Native Computing Foundation / The Linux Foundation — <https://github.com/cncf/artwork>
라이선스/상표 고지 (저장소 `LICENSE.md`): "All artwork in this repo is made available under the Linux Foundation trademark usage guidelines" (<https://www.linuxfoundation.org/trademark-usage/>). 마크 사용이 "The Linux Foundation or its projects are sponsoring or endorsing the product"를 암시해서는 안 된다.

| 기술 | 파일 | 출처 URL |
|---|---|---|
| Kubernetes | `kubernetes.svg` / `.png` | <https://raw.githubusercontent.com/cncf/artwork/main/projects/kubernetes/icon/color/kubernetes-icon-color.svg> |
| Cilium | `cilium.svg` / `.png` | <https://raw.githubusercontent.com/cncf/artwork/main/projects/cilium/icon/color/cilium_icon-color.svg> |
| containerd | `containerd.svg` / `.png` | <https://raw.githubusercontent.com/cncf/artwork/main/projects/containerd/icon/color/containerd-icon-color.svg> |
| Helm | `helm.svg` / `.png` | <https://raw.githubusercontent.com/cncf/artwork/main/projects/helm/icon/color/helm-icon-color.svg> |
| Prometheus | `prometheus.svg` / `.png` | <https://raw.githubusercontent.com/cncf/artwork/main/projects/prometheus/icon/color/prometheus-icon-color.svg> |
| OpenTelemetry | `opentelemetry.svg` / `.png` | <https://raw.githubusercontent.com/cncf/artwork/main/projects/opentelemetry/icon/color/opentelemetry-icon-color.svg> |
| Argo (CD / Rollouts 공용) | `argo.svg` / `.png` | <https://raw.githubusercontent.com/cncf/artwork/main/projects/argo/icon/color/argo-icon-color.svg> |
| Strimzi | `strimzi.svg` / `.png` | <https://raw.githubusercontent.com/cncf/artwork/main/projects/strimzi/icon/color/strimzi-icon-color.svg> |
| CloudNativePG | `cloudnativepg.svg` / `.png` | <https://raw.githubusercontent.com/cncf/artwork/main/projects/cloudnativepg/icon/color/cloudnativepg-icon-color.svg> |
| Open Policy Agent (Gatekeeper 표기에 공용) | `open-policy-agent.svg` / `.png` | <https://raw.githubusercontent.com/cncf/artwork/main/projects/open-policy-agent/icon/color/opa-icon-color.svg> |
| Chaos Mesh | `chaos-mesh.svg` / `.png` | <https://raw.githubusercontent.com/cncf/artwork/main/projects/chaosmesh/icon/color/chaosmesh-icon-color.svg> |

## 2. 프로젝트 공식 브랜드 페이지 / 공식 GitHub 조직

| 기술 | 파일 | 출처 URL | 출처 소유자 | 라이선스 / 상표 고지 (출처 명시 내용) |
|---|---|---|---|---|
| Grafana | `grafana.svg` / `.png` | <https://raw.githubusercontent.com/grafana/grafana/main/public/img/grafana_icon.svg> | Grafana Labs (공식 GitHub 조직 `grafana`) | not stated (로고 전용 고지를 찾지 못함. `grafana.com/legal/trademark-policy/`는 404) |
| Grafana Loki | `grafana-loki.svg` / `.png` | <https://grafana.com/static/img/logos/logo-loki.svg> | Grafana Labs (grafana.com) | not stated |
| Grafana Tempo | `grafana-tempo.svg` / `.png` | <https://grafana.com/static/assets/img/logos/grafana-tempo.svg> (<https://grafana.com/oss/tempo/> 에서 참조) | Grafana Labs (grafana.com) | not stated |
| Grafana k6 | `grafana-k6.svg` / `.png` | <https://raw.githubusercontent.com/grafana/k6/master/assets/logo.svg> | Grafana Labs (공식 GitHub 조직 `grafana`) | not stated |
| Apache Kafka | `apache-kafka.svg` / `.png` | <https://www.apache.org/logos/originals/kafka.svg> | The Apache Software Foundation (apache.org/logos) | ASF 상표 정책(<https://www.apache.org/foundation/marks/>): 프로젝트 로고는 프로젝트 사이트/apache.org로 연결하는 하이퍼링크 용도 외에는 서면 승인이 필요하다고 명시. 혼동을 일으키는 파생 로고 금지 |
| PostgreSQL | `postgresql.svg` / `.png` | <https://wiki.postgresql.org/images/a/a4/PostgreSQL_logo.3colors.svg> (<https://wiki.postgresql.org/wiki/Logo>) | PostgreSQL 프로젝트 공식 위키 (postgresql.org) | 상표 정책(<https://www.postgresql.org/about/policies/trademarks/>): "The marks should not be modified in any way without prior approval. They should not be presented with other trademarks or logos." 권장 고지문: "Postgres, PostgreSQL and the Slonik Logo are trademarks or registered trademarks of the PostgreSQL Community Association of Canada, and used with their permission." |
| Redis | `redis-original.png` (1028px) / `redis.png` | <https://redis.io/icon.png> | Redis Ltd. (redis.io 공식 사이트 아이콘) | Redis Trademark Policy(<https://redis.io/legal/trademark-policy/>): 정보 제공 맥락의 지칭 허용, 각 페이지에 "Redis is a registered trademark of Redis Ltd. Any rights therein are reserved to Redis Ltd." 고지 요구. 시각 아이덴티티 모방·굿즈 사용 금지 |
| Spring | `spring.svg` / `.png` | <https://spring.io/img/spring.svg> | Broadcom / Spring (spring.io) | Spring 상표 가이드라인(<https://spring.io/trademarks/>): "Use of any Spring Marks logo is reserved solely for use by Broadcom in its unaltered form." (워드마크 사용 허용이 로고 사용 허용을 뜻하지 않음) |
| Spring Boot | `spring-boot.svg` / `.png` | <https://spring.io/img/projects/spring-boot.svg> | Broadcom / Spring (spring.io) | 위와 동일 |
| Java (Eclipse Temurin) | `eclipse-temurin.svg` / `.png` | <https://raw.githubusercontent.com/adoptium/adoptium.net/main/public/images/projects/temurin-project.svg> | Eclipse Adoptium (공식 GitHub 조직 `adoptium`, adoptium.net 사이트 소스) | not stated (로고 스타일가이드 <https://adoptium.net/docs/logo-styleguide> 는 허가·변형 규칙을 명시하지 않음) |
| Gradle | `gradle.svg` / `.png` | <https://develocity.ai/assets/brand/gradle-build-tool/icons/icon-color.svg> (`gradle.com/brand` → `develocity.ai/brand` 리다이렉트, Gradle Build Tool 브랜드 섹션 자산) | Gradle, Inc. | 브랜드 페이지: "All permitted use of the Gradle Marks must respect our brand guidelines." 상표 가이드라인: <https://gradle.com/legal/gradle-trademark-usage-guidelines/> |
| Docker | `docker.svg` / `.png` | <https://www.docker.com/app/uploads/brand/logo/docker-mark-ether.svg> (<https://www.docker.com/company/newsroom/media-resources/> 에서 참조) | Docker, Inc. (docker.com) | 브랜드 가이드라인: 최소 높이 24px, 심볼 여백 최소 0.5x(x = 심볼 전체 폭), "Always use these color treatments exactly as provided", "Don't alter the mark". 상표 가이드라인: <https://www.docker.com/legal/trademark-guidelines/> |
| NGINX | `nginx.svg` / `.png` | <https://nginx.org/img/nginx_logo.svg> | NGINX / F5 (nginx.org) | not stated |
| Ansible | `ansible.svg` / `.png` | <https://raw.githubusercontent.com/ansible/logos/main/community-marks/Ansible-Community-Mark-Black.svg> | Ansible / Red Hat (공식 GitHub 조직 `ansible`, `ansible/logos`) | 저장소 README: 로고는 CC BY-SA 4.0 이며 상표. "Any use of the Ansible logos and marks without Ansible approval is prohibited." "A"는 항상 원 안에 있어야 함. 상세: `TRADEMARKS.md` |
| Terraform | `terraform.svg` / `.png` | <https://www.datocms-assets.com/2885/1776347329-hashicorp-product-logos.zip> 내부 `Product Logos/01-Terraform/Terraform/Terraform-LogoMark_onLight.svg` (<https://www.hashicorp.com/brand> 의 "Download assets") | HashiCorp (hashicorp.com 브랜드 페이지) | 브랜드 페이지: "Please don't modify these." "For product logos, the clear space should be equal to the height of the product logomark." HashiCorp 브랜드임이 분명하지 않으면 attributed 로고 사용 권고 |
| HashiCorp Vault | `vault.svg` / `.png` | 위 ZIP 내부 `Product Logos/06-Vault/Vault/Vault-LogoMark_onLight.svg` | HashiCorp (hashicorp.com 브랜드 페이지) | 위와 동일 |
| Trivy | `trivy.svg` / `.png` | <https://raw.githubusercontent.com/aquasecurity/trivy/main/brand/Trivy-OSS-Logo-Color-Stacked-RGB.svg> | Aqua Security (공식 GitHub 조직 `aquasecurity`, 저장소 `brand/` 디렉토리) | not stated |
| Tart | `tart-original.png` (565px) / `tart.png` | <https://raw.githubusercontent.com/cirruslabs/tart/main/docs/assets/images/TartLogo.png> | Cirrus Labs (공식 GitHub 조직 `cirruslabs`) | not stated |
| Ubuntu | `ubuntu.svg` / `.png` | <https://assets.ubuntu.com/v1/ff6a9a38-ubuntu-logo-2022.svg> (<https://design.ubuntu.com/brand> 에서 참조) | Canonical (ubuntu.com) | not stated (브랜드 페이지 본문에 사용 규칙이 명시되어 있지 않음) |
| MinIO | `minio.svg` / `.png` | <https://raw.githubusercontent.com/minio/minio/master/.github/logo.svg> | MinIO, Inc. (공식 GitHub 조직 `minio`) | <https://min.io/logo>: 로고 사용은 "governed by MinIO's Trademark Policy". 색 변경·왜곡·회전은 오용 사례로 제시 |
| Scouter APM | `scouter-original.png` (512px) / `scouter.png` | <https://raw.githubusercontent.com/scouter-project/scouter/master/scouter.client/gallery/512x512.png> | Scouter 프로젝트 (공식 GitHub 조직 `scouter-project`) | not stated |
| Testcontainers | `testcontainers.svg` / `.png` | <https://raw.githubusercontent.com/testcontainers/testcontainers-java/main/docs/logo.svg> | Testcontainers (공식 GitHub 조직 `testcontainers`) | not stated |
| GitHub | `github.svg` / `.png` | <https://brand.github.com/GitHub_Logos.zip> 내부 `GitHub Logos/SVG/GitHub_Invertocat_Black.svg` (<https://brand.github.com/foundations/logo>) | GitHub, Inc. (brand.github.com) | 브랜드 페이지: 로고 사용에 "prior written permission" 필요. 색·크기 변경이나 다른 단어/디자인 요소와의 결합 금지. Invertocat은 흰색·검정(일부 경우 회색·녹색)으로만 사용 |

## 3. 미확보 (텍스트 라벨로 표기)

완전히 미확보된 기술은 없다. 다만 아래 항목은 요청 사양과 차이가 있으므로 기록한다.

| 기술 | 상태 | 시도한 내용 |
|---|---|---|
| Redis (SVG) | 공식 **PNG만** 확보 | `redis.io/brand-guidelines` → `brand.redis.io`(Frontify) 리다이렉트가 TLS 인증서 불일치로 접속 불가. redis.io 정적 경로 추정 URL은 404. 공식 사이트 아이콘 `redis.io/icon.png`(현행 로고)를 사용. 공식 저장소 `redis/docs`의 `static/images/redis-cube.svg`는 구 로고(큐브)라 채택하지 않음 |
| Java (OpenJDK) | Eclipse Temurin으로 대체 (요청상 허용) | `openjdk.org`가 자동화 요청에 403 응답. `openjdk.org/images/openjdk.svg` 404 |
| Tart, Scouter APM (SVG) | 공식 **PNG만** 확보 | 각 공식 저장소 트리 전체를 조회했으나 로고 SVG 없음 |
| Gatekeeper | 전용 아이콘 없음 → OPA 아이콘 공용 | `cncf/artwork`의 `projects/` 아래에 gatekeeper 디렉토리 없음 |
| Harbor | 수집 대상 아님 | 요청에서 제외됨 |
