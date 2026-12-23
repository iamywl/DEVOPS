#!/usr/bin/env python3
"""portfolio/slides.md (Marp) 를 파싱해 DEVOPS_Portfolio.pptx 를 만든다.

같은 원본(slides.md)에서 PDF/HTML/PPTX 를 모두 만들어 내용이 갈라지지 않게 한다.
지원하는 slides.md 문법(이 덱에서 쓰는 것만):
  - 슬라이드 구분 `---`, 첫 프런트매터 무시
  - `# 제목`, `## 부제`, `> 결론(첫머리 요약)`
  - `![h:NNN](path)` 인라인 이미지, `![bg right:NN% fit](path)` 오른쪽 분할 이미지
  - 한 줄에 아이콘 여러 개(`alt~="icon"`) 는 아이콘 행으로 배치(뒤에 붙은 글은 그 아이콘의 이름)
  - 그림이 Mermaid(.mmd) 나 막대그래프면 PNG 대신 PPT 도형으로 그린다(portfolio/deckfig)
  - 마크다운 표, `- ` 목록, `<small>캡션</small>`, `<div class="ph">자리표시</div>`
실행: python3 portfolio/generate_ppt.py   (python-pptx 필요)
"""
import re
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
SRC = HERE / "slides.md"
OUT = HERE / "DEVOPS_Portfolio.pptx"

IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")


def strip_inline(t: str) -> str:
    """마크다운/HTML 인라인 표식을 걷어 낸다."""
    t = re.sub(r"<span[^>]*>|</span>|<small>|</small>", "", t)
    t = re.sub(r"\*\*(.+?)\*\*", "\x02\\1\x03", t)  # 굵은 글씨의 시작과 끝을 표시해 둔다(생성기가 풀어 쓴다)
    t = re.sub(r"`([^`]+)`", r"\1", t)
    return t.strip()


def parse_slides(text: str):
    # 프런트매터 제거
    m = re.match(r"^---\n.*?\n---\n", text, re.S)
    body = text[m.end():] if m else text
    chunks = re.split(r"\n---\n", "\n" + body)
    slides = []
    for ch in chunks:
        ch = re.sub(r"<!--.*?-->", "", ch, flags=re.S)
        lines = [l.rstrip() for l in ch.strip("\n").split("\n")]
        if not any(l.strip() for l in lines):
            continue
        sl = {"title": "", "sub": "", "lead": "", "images": [], "split": None,
              "icons": [], "table": [], "bullets": [], "caption": "", "ph": "", "paras": []}
        i = 0
        while i < len(lines):
            l = lines[i]
            if l.startswith("# "):
                sl["title"] = strip_inline(l[2:])
            elif l.startswith("## "):
                sl["sub"] = strip_inline(l[3:])
            elif l.startswith("> "):
                sl["lead"] = strip_inline(l[2:])
            elif l.startswith("|"):
                rows = []
                while i < len(lines) and lines[i].startswith("|"):
                    cells = [strip_inline(c) for c in lines[i].strip().strip("|").split("|")]
                    if not all(re.fullmatch(r":?-{2,}:?", c.strip()) for c in cells):
                        rows.append(cells)
                    i += 1
                sl["table"] = rows
                continue
            elif l.startswith("- "):
                sl["bullets"].append(strip_inline(l[2:]))
            elif l.startswith("<small>"):
                buf = l
                while "</small>" not in buf and i + 1 < len(lines):
                    i += 1
                    buf += " " + lines[i]
                sl["caption"] = strip_inline(buf)
            elif l.startswith('<div class="ph">'):
                sl["ph"] = strip_inline(re.sub(r"</?div[^>]*>", "", l))
            elif IMG_RE.search(l):
                imgs = IMG_RE.findall(l)
                if all("icon" in a for a, _ in imgs):
                    # [(그림, 바로 뒤의 이름)]
                    names = [strip_inline(t) for t in IMG_RE.split(l)[3::3]]
                    sl["icons"].append([(p, n) for (_, p), n in zip(imgs, names)])
                else:
                    for a, p in imgs:
                        if a.startswith("bg"):
                            sl["split"] = p
                        else:
                            sl["images"].append(p)
            elif l.strip():
                sl["paras"].append(strip_inline(l))
            i += 1
        slides.append(sl)
    return slides


def build():
    """배치는 직무별 덱과 같은 생성기(roles/generate_role_ppt.py)를 쓴다. 푸터는 slides.md 의 footer 값."""
    sys.path.insert(0, str(HERE / "roles"))
    import generate_role_ppt as g
    footer = re.search(r'^footer: "(.*)"$', SRC.read_text(encoding="utf-8"), re.M).group(1)
    missing = g.build(SRC, OUT, footer)
    for w in g.WARN:
        print("WARN", w, file=sys.stderr)
    return 1 if (missing or g.WARN) else 0


if __name__ == "__main__":
    sys.exit(build())
