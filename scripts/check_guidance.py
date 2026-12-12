"""Enforce the repository's measured instruction budget and regression discipline."""

from __future__ import annotations

import argparse
from pathlib import Path, PurePosixPath
import re
import sys

BUDGET = 0
RESERVED = {
    "agents.md",
    "agents.override.md",
    "agent.md",
    "claude.md",
    "claude.local.md",
    "gemini.md",
    "qwen.md",
    "skill.md",
    "copilot-instructions.md",
    ".cursorrules",
    ".windsurfrules",
    ".clinerules",
    ".aider.conf.yml",
    "agent-instructions.md",
}
DIRECTORIES = {
    ".agents",
    ".cursor/rules",
    ".claude/commands",
    ".claude/skills",
    ".factory/skills",
    ".github/instructions",
    ".github/agents",
    ".github/skills",
    ".github/prompts",
    ".codex/skills",
    ".windsurf/rules",
    ".polagent/skills",
    ".clinerules",
}
PROSE = {".md", ".mdx", ".mdc", ".markdown", ".txt", ".rst"}
INTERNAL = {
    "docs/architecture",
    "docs/specs",
    "docs/verification",
    "docs/plans",
    "docs/superpowers",
    "docs/slices",
    "prps",
    ".factory/library",
    ".specify/memory",
}
RETIRED = set()


def guidance(path: str) -> bool:
    name = PurePosixPath(path.casefold())
    folders = "/" + str(name.parent) + "/"
    return (
        str(name) in RETIRED
        or name.name in RESERVED
        or name.name.endswith((".instructions.md", ".prompt.md", ".agent.md"))
        or any("/" + folder + "/" in folders for folder in DIRECTORIES)
        or (
            name.suffix in PROSE
            and (
                any("/" + folder + "/" in folders for folder in INTERNAL)
                or name.parent.as_posix() in {".claude", ".codex"}
                or (str(name).startswith("specs/") and name.stem not in {"handover", "record"})
                or (
                    len(name.parts) == 1
                    and re.search(r"(^|[-_])(architecture|spec)$", name.stem) is not None
                )
            )
        )
    )


def regressions(subjects: str, paths: list[str], added: str) -> bool:
    if not re.search(
        r"^(?:fix|bugfix|hotfix|revert)(?:\([^)]+\))?!?:|\bregression\b", subjects, re.I | re.M
    ):
        return True
    if not any(
        PurePosixPath(p).suffix
        in {".rs", ".go", ".py", ".ts", ".tsx", ".js", ".mjs", ".astro", ".sh"}
        for p in paths
    ):
        return True
    return bool(
        re.search(
            r"^\+[^+\n]*(?:\bassert\w*\b|\bexpect\(|\btest\(|\bit\(|\btest_\w+|"
            r"\bTest[A-Z]\w*|\bt\.(?:Fatalf?|Errorf?)\(|#\[(?:\w+::)?test\]|"
            r"\braise (?:ValueError|AssertionError|SystemExit)|\bthrow new Error\()",
            added,
            re.M,
        )
    )


def patch_checks(patch: str) -> tuple[list[str], list[str]]:
    changed: list[str] = []
    additions: list[str] = []
    checking = False
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            checking = False
        elif line.startswith("+++ b/"):
            path = line[6:].strip()
            changed.append(path)
            checking = (
                bool(
                    re.search(
                        r"(^|/)(tests?|__tests__|scripts|lint|checks?)/|[._](?:spec|test)\.|"
                        r"(^|/)test_|\.rs$|\.github/workflows/",
                        path,
                    )
                )
                and PurePosixPath(path).suffix not in PROSE
            )
        elif checking and line.startswith("+"):
            additions.append(line)
    return changed, additions


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--commits", type=Path)
    parser.add_argument("--patch", type=Path)
    args = parser.parse_args()
    paths = sys.stdin.buffer.read().decode("utf-8", "surrogateescape").split("\0")
    if not any(paths):
        parser.error("supply tracked and new paths with git ls-files -co --exclude-standard -z")
    items = [
        Path(p) for p in paths if p and guidance(p) and (Path(p).is_symlink() or Path(p).exists())
    ]
    size = sum(p.lstat().st_size for p in items)
    sys.stdout.write(f"Instruction files {len(items)}, bytes {size}/{BUDGET}\n")
    for item in items:
        sys.stdout.write(f"{item} ({item.lstat().st_size} bytes)\n")
    failed = size > BUDGET or bool(items and BUDGET == 0)
    if args.commits or args.patch:
        if not (args.commits and args.patch):
            parser.error("commit subjects and patch are both required")
        changed, additions = patch_checks(args.patch.read_text(errors="replace"))
        if not regressions(args.commits.read_text(errors="replace"), changed, "\n".join(additions)):
            sys.stderr.write("A fix needs an added regression assertion or executable check\n")
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
