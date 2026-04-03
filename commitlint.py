#!/usr/bin/env python3
"""commitlint - Git commit message linter and Conventional Commits validator.

Lint commit messages against Conventional Commits spec and best practices.

Usage:
    commitlint check "feat: add user auth"
    commitlint check "Fixed stuff"                  # warns on bad format
    commitlint log                                   # lint last 10 commits
    commitlint log --count 50                        # lint last 50
    commitlint stats                                 # commit type stats
    echo "fix(api): handle null response" | commitlint check -
"""
import argparse
import re
import subprocess
import sys
from collections import Counter

CC_RE = re.compile(
    r'^(?P<type>[a-z]+)'
    r'(?:\((?P<scope>[^)]+)\))?'
    r'(?P<breaking>!)?'
    r':\s+'
    r'(?P<desc>.+)$'
)

VALID_TYPES = {
    "feat": "New feature",
    "fix": "Bug fix",
    "docs": "Documentation",
    "style": "Formatting (no code change)",
    "refactor": "Code restructuring",
    "perf": "Performance improvement",
    "test": "Tests",
    "build": "Build system/deps",
    "ci": "CI configuration",
    "chore": "Maintenance",
    "revert": "Revert commit",
}


def lint_message(msg: str) -> list[dict]:
    """Lint a commit message, return list of issues."""
    issues = []
    lines = msg.strip().split('\n')
    subject = lines[0] if lines else ""

    if not subject:
        issues.append({"level": "error", "rule": "empty", "msg": "Empty commit message"})
        return issues

    # Length checks
    if len(subject) > 72:
        issues.append({"level": "warn", "rule": "subject-length",
                       "msg": f"Subject too long ({len(subject)}/72 chars)"})
    if len(subject) < 10:
        issues.append({"level": "warn", "rule": "subject-short",
                       "msg": f"Subject very short ({len(subject)} chars)"})

    # Conventional commits format
    m = CC_RE.match(subject)
    if m:
        ctype = m.group("type")
        desc = m.group("desc")

        if ctype not in VALID_TYPES:
            issues.append({"level": "warn", "rule": "type-unknown",
                          "msg": f"Unknown type '{ctype}'. Valid: {', '.join(sorted(VALID_TYPES))}"})

        if desc[0].isupper():
            issues.append({"level": "warn", "rule": "desc-case",
                          "msg": "Description should start lowercase"})

        if desc.endswith('.'):
            issues.append({"level": "warn", "rule": "desc-period",
                          "msg": "Description should not end with a period"})
    else:
        # Not conventional commits — check basic quality
        issues.append({"level": "info", "rule": "not-conventional",
                      "msg": "Not Conventional Commits format (type: description)"})

        if subject[0].islower():
            issues.append({"level": "warn", "rule": "capitalize",
                          "msg": "Subject should start with capital letter (if not using CC)"})

    # Body checks
    if len(lines) > 1 and lines[1].strip():
        issues.append({"level": "warn", "rule": "body-separator",
                      "msg": "Missing blank line between subject and body"})

    # Anti-patterns
    bad_subjects = ["fix", "update", "changes", "wip", "temp", "stuff", "misc", "asdf"]
    if subject.lower().strip().rstrip('.!') in bad_subjects:
        issues.append({"level": "error", "rule": "meaningless",
                      "msg": "Commit message is meaningless"})

    if subject.startswith("Merge branch") or subject.startswith("Merge pull request"):
        issues.append({"level": "info", "rule": "merge-commit", "msg": "Merge commit"})

    return issues


def format_issues(issues: list[dict]) -> str:
    icons = {"error": "❌", "warn": "⚠️ ", "info": "ℹ️ "}
    return "\n".join(f"  {icons[i['level']]} [{i['rule']}] {i['msg']}" for i in issues)


def cmd_check(args):
    msg = sys.stdin.read().strip() if args.message == "-" else args.message
    issues = lint_message(msg)

    subject = msg.split('\n')[0] if msg else "(empty)"
    print(f"  Message: {subject}")

    if not issues:
        print(f"  ✅ No issues found")
    else:
        errors = sum(1 for i in issues if i["level"] == "error")
        warns = sum(1 for i in issues if i["level"] == "warn")
        print(format_issues(issues))
        print(f"\n  {errors} errors, {warns} warnings")
        if errors:
            sys.exit(1)


def get_log(count: int) -> list[str]:
    """Get recent commit messages from git log."""
    try:
        result = subprocess.run(
            ["git", "log", f"-{count}", "--format=%s"],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode != 0:
            print(f"Error: Not a git repo or git not available", file=sys.stderr)
            sys.exit(1)
        return [l for l in result.stdout.strip().split('\n') if l]
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_log(args):
    messages = get_log(args.count)
    total_issues = 0
    for msg in messages:
        issues = lint_message(msg)
        if issues and any(i["level"] in ("error", "warn") for i in issues):
            total_issues += 1
            icon = "❌" if any(i["level"] == "error" for i in issues) else "⚠️ "
            print(f"  {icon} {msg[:60]}")
            for i in issues:
                if i["level"] in ("error", "warn"):
                    print(f"      [{i['rule']}] {i['msg']}")
        else:
            print(f"  ✅ {msg[:60]}")

    print(f"\n  {len(messages)} commits, {total_issues} with issues")


def cmd_stats(args):
    messages = get_log(args.count)
    types = Counter()
    conventional = 0

    for msg in messages:
        m = CC_RE.match(msg)
        if m:
            types[m.group("type")] += 1
            conventional += 1
        else:
            types["(non-cc)"] += 1

    print(f"  Commits: {len(messages)}")
    print(f"  Conventional: {conventional}/{len(messages)} ({conventional*100//max(len(messages),1)}%)")
    print()
    for t, count in types.most_common():
        desc = VALID_TYPES.get(t, "")
        bar = "█" * min(count, 40)
        print(f"  {t:>12s} {count:>3d} {bar} {desc}")


def main():
    parser = argparse.ArgumentParser(description="Git commit message linter")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check", help="Lint a commit message")
    p.add_argument("message", help="Message to lint (or - for stdin)")

    p = sub.add_parser("log", help="Lint recent commits")
    p.add_argument("--count", type=int, default=10)

    p = sub.add_parser("stats", help="Commit type statistics")
    p.add_argument("--count", type=int, default=100)

    args = parser.parse_args()
    {"check": cmd_check, "log": cmd_log, "stats": cmd_stats}[args.command](args)


if __name__ == "__main__":
    main()
