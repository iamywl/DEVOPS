# 독자별 덱

| 파일 | 독자 | 목적 |
|---|---|---|
| `summary.py` | 비전공자·채용 담당 | 5분 안에 무엇을 했는지 안다 |
| `beginner.py` | 입문자 | 비유로 낱말을 익힌다 |
| `backend.py` | 백엔드 개발자 | 거래·중복·이벤트·배포를 코드와 잇는다 |
| `infra_operator.py` | 인프라 운영자 | 아는 장비를 새 기술에 잇는다 |
| `interview.py` | 면접 준비 | 질문에 먼저 답하고 근거로 확인한다 |
| `deep_backend.py` | 코드를 파고들 백엔드 개발자 | 상태 전이, 죽는 지점, 잠금, 디버깅 기록 |
| `deep_infra.py` | 설정을 파고들 인프라·플랫폼 운영자 | 자원 계산, 패킷 경로, 이중화 설정, 사고 기록 |
| `deep_data.py` | DBA·데이터 엔지니어 | 제약, 잠금, WAL, 백업, Redis·Kafka 설정 |
| `deep_sre.py` | SRE·관측 엔지니어 | SLO, 측정 방법의 타당성, 장애 실험, 판정 |
| `deep_security.py` | 보안·DevSecOps 엔지니어 | 위협 표, 공급망, 정책, 남은 구멍 |

```bash
python3 portfolio/story/decks/<이름>.py                              # DEVOPS_<이름>.pptx 를 만든다
python3 portfolio/deckfig/check.py portfolio/story/decks/*.pptx      # 조판 검사
portfolio/deckfig/render.sh <파일.pptx> <폴더> 80                    # 화면 확인
python3 portfolio/deckfig/contact_sheet.py <폴더> <출력 앞이름> 3    # 한눈에 보기
```

- 덱을 고친 뒤에는 `HUMAN/release.py new <덱> "<바뀐 점>"` 으로 다음 버전을 올린다. 덱마다 버전이 따로다([기록](../../../HUMAN/VERSIONS.md)).
- 심화 덱의 그림은 각 파일에 있다. 나머지 덱의 공용 사실과 그림은 `../slides_lib.py` 한 곳에만 둔다. 덱에서는 제목과 글만 독자에 맞게 바꾼다.
- 그림은 PPT 도형·표·화살표로 슬라이드 안에 바로 만든다. 그림 파일은 공식 아이콘만 쓴다.
- 글꼴은 Noto Sans KR(Google Slides 기본 제공), 본문은 14pt 이상이고 코드 발췌와 작은 표시글은 12pt 이상이다.
- `render.sh` 는 LibreOffice 와 `pdftoppm` 이 든 로컬 이미지를 쓴다(기본 `scratch-lo:1`, `LO_IMAGE` 로 바꾼다). Google Slides 의 화면 자체는 아니다.
