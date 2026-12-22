#!/usr/bin/env python3
"""PreToolUse guard for Edit/Write: allow only the agent's owned paths.

Usage (subagent frontmatter):
  command: "$CLAUDE_PROJECT_DIR"/.claude/hooks/guard-paths.py services/ docs/troubleshooting/

Arguments are path prefixes relative to the project root. Temp directories are
always allowed. Exit 2 blocks the tool call and returns stderr to the agent.
Anything the guard cannot parse is allowed (fail open): this is a guardrail
against drift, not a sandbox.
"""
import json
import os
import sys

ALWAYS_ALLOWED = ("/tmp/", "/private/tmp/", "/var/folders/", "/private/var/folders/")


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except Exception:
        return 0
    tool_input = event.get("tool_input") or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not path:
        return 0

    root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
    root = os.path.realpath(root)
    if not os.path.isabs(path):
        path = os.path.join(event.get("cwd") or root, path)
    target = os.path.realpath(path)

    if target.startswith(ALWAYS_ALLOWED):
        return 0
    for prefix in sys.argv[1:]:
        allowed = os.path.realpath(os.path.join(root, prefix))
        if target == allowed or target.startswith(allowed.rstrip("/") + "/"):
            return 0

    owned = ", ".join(sys.argv[1:]) or "(없음)"
    sys.stderr.write(
        f"차단: {target} 는 이 에이전트의 소유 경로 밖이다. 소유 경로: {owned}\n"
        "Bash 로 우회하지 말고, 필요한 변경을 보고서의 '다른 소유자에게 요청' 에 적어 메인 세션에 넘긴다.\n"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
