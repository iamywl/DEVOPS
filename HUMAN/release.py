#!/usr/bin/env python3
"""덱마다 v1, v2 … 로 버전을 매긴다. 이전 판은 HUMAN/versions/ 에 그대로 남는다.

    HUMAN/release.py list                          덱별 현재 버전
    HUMAN/release.py new <덱> "<바뀐 점>"          원본을 다음 버전으로 올린다
    HUMAN/release.py check                         최신본 = 최신 버전 = 원본인지 확인(다르면 종료 코드 1)

HUMAN/<덱>.pptx 는 언제나 최신본이고, HUMAN/versions/<덱>-vN.pptx 는 올린 뒤에 바꾸지 않는다.
기록은 HUMAN/versions/versions.json 에 있고 HUMAN/VERSIONS.md 는 거기서 만든다.
"""
import datetime
import hashlib
import json
import shutil
import sys
from pathlib import Path

from pptx import Presentation

H = Path(__file__).resolve().parent
ROOT, V = H.parent, H / "versions"
LOG = V / "versions.json"
S, R = "portfolio/story/", "portfolio/roles/DEVOPS_Portfolio_"
SRC = {
    "00-start-here": S + "DEVOPS_Story.pptx",
    "01-portfolio-overall": "portfolio/DEVOPS_Portfolio.pptx",
    "02-role-observability": R + "Observability.pptx",
    "03-role-devsecops": R + "DevSecOps.pptx",
    "04-role-sre": R + "SRE.pptx",
    "05-role-middleware": R + "Middleware.pptx",
    "06-textbook": "edudoc/slides/DEVOPS_edudoc.pptx",
    "07-tech-background": S + "DEVOPS_Stack_Background.pptx",
    "10-summary-5min": S + "decks/DEVOPS_summary.pptx",
    "11-beginner": S + "decks/DEVOPS_beginner.pptx",
    "12-backend": S + "decks/DEVOPS_backend.pptx",
    "13-infra-operator": S + "decks/DEVOPS_infra_operator.pptx",
    "14-interview": S + "decks/DEVOPS_interview.pptx",
    "20-deep-backend": S + "decks/DEVOPS_deep_backend.pptx",
    "21-deep-infra": S + "decks/DEVOPS_deep_infra.pptx",
    "22-deep-data": S + "decks/DEVOPS_deep_data.pptx",
    "23-deep-sre": S + "decks/DEVOPS_deep_sre.pptx",
    "24-deep-security": S + "decks/DEVOPS_deep_security.pptx",
}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load():
    return json.loads(LOG.read_text()) if LOG.exists() else {}


def write(log):
    V.mkdir(exist_ok=True)
    LOG.write_text(json.dumps(log, ensure_ascii=False, indent=1) + "\n")
    out = ["# 덱 버전 기록", "", "`HUMAN/release.py` 가 만든다. 직접 고치지 않는다. 덱마다 버전이 따로 올라간다.", "",
           "## 현재 버전", "", "| 덱 | 버전 | 장수 | 날짜 |", "|---|---|---|---|"]
    for k in sorted(log):
        e = log[k][-1]
        out.append(f"| [{k}](./{k}.pptx) | **v{e['v']}** | {e['slides']} | {e['date']} |")
    out += ["", "## 바뀐 점", ""]
    for k in sorted(log):
        out += [f"### {k}", "", "| 버전 | 날짜 | 장수 | 바뀐 점 |", "|---|---|---|---|"]
        out += [f"| [v{e['v']}](./versions/{k}-v{e['v']}.pptx) | {e['date']} | {e['slides']} | {e['note']} |" for e in reversed(log[k])] + [""]
    (H / "VERSIONS.md").write_text("\n".join(out).rstrip() + "\n")


def new(k, note, src=None, date=None):
    log, src = load(), src or ROOT / SRC[k]
    old = log.get(k, [])
    if old and old[-1]["sha256"] == sha(src):
        print(f"그대로 {k} v{old[-1]['v']}")
        return
    n = len(old) + 1
    dst = V / f"{k}-v{n}.pptx"
    assert not dst.exists(), f"이미 있는 버전: {dst}"
    V.mkdir(exist_ok=True)
    shutil.copyfile(src, dst)
    if src != H / f"{k}.pptx":
        shutil.copyfile(src, H / f"{k}.pptx")
    log.setdefault(k, []).append({"v": n, "date": date or datetime.date.today().isoformat(), "slides": len(Presentation(dst).slides),
                                  "note": note.replace("|", "/"), "sha256": sha(dst)})
    write(log)
    print(f"올림   {k} v{n}")


def check():
    rc, log = 0, load()
    for k in sorted(set(SRC) | set(log)):
        if k not in log:
            print(f"없음   {k}: 아직 올리지 않았다")
            rc = 1
            continue
        bad = [f"v{e['v']} 가 올린 뒤 바뀜" for e in log[k] if sha(V / f"{k}-v{e['v']}.pptx") != e["sha256"]]
        if sha(H / f"{k}.pptx") != log[k][-1]["sha256"]:
            bad.append("최신본이 최신 버전과 다름")
        if k in SRC and sha(ROOT / SRC[k]) != log[k][-1]["sha256"]:
            bad.append("원본이 바뀜: release.py new 로 올린다")
        print(("다름   " if bad else "OK     ") + f"{k} v{log[k][-1]['v']} " + ", ".join(bad))
        rc |= bool(bad)
    return rc


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["new"] and len(a) == 3 and a[1] in SRC:
        new(a[1], a[2])
    elif a == ["check"]:
        sys.exit(check())
    elif a == ["list"]:
        for k, e in sorted(load().items()):
            print(f"{k:24} v{e[-1]['v']}  {e[-1]['slides']}장  {e[-1]['date']}")
    else:
        sys.exit(__doc__)
