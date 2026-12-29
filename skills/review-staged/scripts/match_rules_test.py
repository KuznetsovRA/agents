#!/usr/bin/env python3
"""Самопроверка --ref на временном git-репо: запуск python3 match_rules_test.py"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = str(Path(__file__).resolve().parent / "match_rules.py")
RULES = Path(".agents/rules")


def git(*args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True)


def rules(*args):
    r = subprocess.run([sys.executable, SCRIPT, ".", *args], input="a.ts\n", capture_output=True, text=True)
    return r.stdout, r.stderr


fails = []


def check(name, ok, got):
    if not ok:
        fails.append(f"{name}: {got!r}")


with tempfile.TemporaryDirectory() as repo:
    os.chdir(repo)
    git("init", "-q", "-b", "main")
    RULES.mkdir(parents=True)
    Path(".claude").mkdir()
    Path(".claude/rules").symlink_to("../.agents/rules")
    for name in ("same", "stale", "mine", "gone", "dropped"):
        (RULES / f"{name}.md").write_text(f"{name} old\n")
    git("add", ".")
    git("commit", "-q", "-m", "base")

    git("checkout", "-q", "-b", "feature")
    (RULES / "mine.md").write_text("mine branch\n")
    git("rm", "-q", str(RULES / "dropped.md"))
    git("commit", "-q", "-am", "branch")

    git("checkout", "-q", "main")
    (RULES / "stale.md").write_text("stale new\n")
    (RULES / "mine.md").write_text("mine upstream\n")
    (RULES / "added.md").write_text("added upstream\n")
    git("rm", "-q", str(RULES / "gone.md"))
    git("add", ".")
    git("commit", "-q", "-m", "upstream")
    git("checkout", "-q", "feature")

    out, err = rules("--ref", "main")
    for want in ("same old", "stale new", "mine branch", "added upstream", "RULE FILE: .claude/rules/added.md"):
        check(f"нет «{want}»", want in out, out)
    for extra in ("stale old", "mine upstream", "gone old", "dropped old"):
        check(f"лишнее «{extra}»", extra not in out, out)
    check("правило собрано один раз", err.startswith("matched 4 of 4"), err)

    out, _ = rules()
    check("без --ref — рабочая копия", "stale old" in out and "added" not in out, out)

    out, err = rules("--ref", "nope")
    check("нет ref — рабочая копия и предупреждение", "stale old" in out and "no merge-base" in err, err)

print("\n".join(fails) or "ok")
sys.exit(1 if fails else 0)
