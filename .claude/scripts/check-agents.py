#!/usr/bin/env python3
"""Lint .claude/agents, .claude/commands and .claude/shared against drift.

Run from anywhere:  .claude/scripts/check-agents.py
Exit 0 when clean, 1 when any finding is printed.

What it enforces, and why:
  1. Frontmatter is valid and `name` matches the file name.
  2. No deprecated names from CONTRACTS.md section 2 (the discarded draft).
  3. No volatile state (dates, app versions, gate verdicts): those live only in
     CLAUDE.md "현재 상태" and PROGRESS.md, so agent files cannot go stale.
  4. Every repo path written in backticks exists.
  5. Every agent points to the shared rules and carries its guard hook.
  6. Files stay short enough to be read in full.
"""
import os
import re
import sys

ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))
AGENTS = os.path.join(ROOT, ".claude", "agents")
OTHERS = [os.path.join(ROOT, ".claude", "commands"), os.path.join(ROOT, ".claude", "shared")]
MAX_LINES = 110

DEPRECATED = [
    (r"hyperscale", "옛 NS/라벨 `hyperscale`"),
    (r"order-tx-service", "옛 서비스 `order-tx-service`"),
    (r"settlement-worker", "옛 서비스 `settlement-worker`"),
    (r"cnpg-pg-(rw|ro)", "옛 PG 서비스명"),
    (r"redis-ha\b", "옛 Redis 서비스명"),
    (r"kafka-ha\b", "옛 Kafka 서비스명"),
    (r"(?<![\w/-])data-ha(?![\w/-])", "옛 NS `data-ha` (경로 `infra/data-ha/` 는 허용)"),
    (r"Middleware_Hello", "옛 기반 레포 이름"),
    (r"\b(Harbor|Jenkins)\b", "설치하지 않은 도구"),
    (r"4\s*(개|대)\s*(서비스|클러스터)", "옛 초안의 4개 서비스/클러스터"),
    (r"overlays/\{dev,\s*staging,\s*prod\}|\{platform,\s*dev,\s*staging,\s*prod\}", "staging 을 기동 대상으로 나열"),
]

VOLATILE = [
    (r"\b20\d\d-\d\d-\d\d\b(?![\w-]*(/|\.md))", "날짜 (상태는 CLAUDE.md/PROGRESS.md 에만)"),
    (r"(?<![\d.:/])\b0\.\d+\.\d+\b", "앱 버전 번호"),
    (r"Gate\s*\d[^|\n]{0,12}(PASS|FAIL)", "Gate 판정 결과"),
    (r"현재 상태\s*\(", "상태 스냅샷 절"),
    (r"다음 할 일", "할 일 목록 (PROGRESS.md 에 둔다)"),
]

PATH_ROOTS = (
    ".claude/", "docs/", "infra/", "services/", "secops/", "observability/", "sre/",
    "portfolio/", "edudoc/", "CLAUDE.md", "CONTRACTS.md", "PROGRESS.md",
    "DEVELOPMENT_PLAN.md", "HOWTOUSE.md", "README.md",
)

findings = []


def report(path, line_no, message):
    rel = os.path.relpath(path, ROOT)
    findings.append(f"{rel}:{line_no}: {message}")


def split_frontmatter(text):
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---\n", 4)
    if end < 0:
        return None, text
    return text[4:end], text[end + 5:]


def check_paths(path, lines):
    for no, line in lines:
        for token in re.findall(r"`([^`\n]+)`", line):
            candidate = token.strip().split()[0] if token.strip() else ""
            if not candidate.startswith(PATH_ROOTS):
                continue
            if re.search(r"[<>*{}$|]", candidate):
                candidate = re.split(r"[<>*{}$|]", candidate)[0]
                candidate = candidate.rsplit("/", 1)[0] if "/" in candidate else candidate
            candidate = candidate.rstrip(".,:;)")
            if candidate and not os.path.exists(os.path.join(ROOT, candidate)):
                report(path, no, f"없는 경로 `{candidate}`")


def check_patterns(path, lines, rules):
    for no, line in lines:
        for pattern, label in rules:
            if re.search(pattern, line):
                report(path, no, f"{label}: {line.strip()[:80]}")


def check_file(path, is_agent):
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    front, body = split_frontmatter(text)
    offset = text[: len(text) - len(body)].count("\n")
    lines = [(offset + i + 1, line) for i, line in enumerate(body.splitlines())]

    check_patterns(path, lines, DEPRECATED)
    check_patterns(path, lines, VOLATILE)
    check_paths(path, lines)
    if text.count("```") % 2:
        report(path, 1, "코드 펜스가 닫히지 않음")

    if not is_agent:
        return
    stem = os.path.splitext(os.path.basename(path))[0]
    if front is None:
        report(path, 1, "frontmatter 없음")
        return
    name = re.search(r"^name:\s*(\S+)\s*$", front, re.M)
    if not name or name.group(1) != stem:
        report(path, 1, f"frontmatter name 이 파일명 `{stem}` 과 다름")
    for field in ("description", "tools", "model"):
        if not re.search(rf"^{field}:", front, re.M):
            report(path, 1, f"frontmatter `{field}` 없음")
    check_patterns(path, [(1, front)], DEPRECATED)
    tools = re.search(r"^tools:\s*(.+)$", front, re.M)
    writable = bool(tools and re.search(r"\b(Write|Edit)\b", tools.group(1)))
    guard = "guard-paths.py" if writable else "guard-readonly-bash.py"
    if guard not in front:
        report(path, 1, f"frontmatter hooks 에 `{guard}` 없음")
    for hook in re.findall(r"\.claude/hooks/([\w.-]+)", front):
        hook_path = os.path.join(ROOT, ".claude", "hooks", hook)
        if not os.access(hook_path, os.X_OK):
            report(path, 1, f"훅 `{hook}` 이 없거나 실행 권한이 없음")
    if writable:
        for prefix in re.findall(r"guard-paths\.py\"?((?:\s+[\w./-]+)+)", front):
            for owned in prefix.split():
                if not os.path.exists(os.path.join(ROOT, owned)):
                    report(path, 1, f"소유 경로 `{owned}` 가 없음")
    if "shared/operating-rules.md" not in body:
        report(path, 1, "공통 규칙(.claude/shared/operating-rules.md) 참조 없음")
    total = text.count("\n") + 1
    if total > MAX_LINES:
        report(path, 1, f"{total}줄 — {MAX_LINES}줄을 넘음 (상태나 이력이 섞였는지 확인)")


def main():
    agents = sorted(f for f in os.listdir(AGENTS) if f.endswith(".md"))
    for name in agents:
        check_file(os.path.join(AGENTS, name), is_agent=True)
    for directory in OTHERS:
        if not os.path.isdir(directory):
            continue
        for name in sorted(os.listdir(directory)):
            if name.endswith(".md"):
                check_file(os.path.join(directory, name), is_agent=False)

    if findings:
        print("\n".join(findings))
        print(f"\nFAIL: {len(findings)}건")
        return 1
    print(f"OK: 에이전트 {len(agents)}개, 커맨드·공통 규칙 검사 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
