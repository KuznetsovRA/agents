#!/usr/bin/env python3
"""Self-check of lint_missing and rules_missing on a temporary dir: run python3 gate_test.py"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

GATE = str(Path(__file__).resolve().parent / "gate.py")
WARNINGS = ["a.ts:1 · no-ajax · use promisify", "a.ts:2 · no-ajax · use promisify", "a.ts:3 · naming · camelCase · or not",
            "a.ts:3 · prefix · is/has", "a.ts:4 · naming · camelCase"]
fails = []


def check(name, ok, got):
    if not ok:
        fails.append(f"{name}: {got!r}")


def gate(axes="B", **axis):
    for x in axes.split():
        Path(f"rs/axis-{x}.json").write_text(json.dumps({"candidates": [], **(axis if x == "B" else {})}))
    r = subprocess.run([sys.executable, GATE, "rs", "--axes", *axes.split()], capture_output=True, text=True)
    return json.loads(r.stdout.splitlines()[-1]) if r.returncode == 0 else r.stderr


def lint(rule, locations, quote="const first = 1;", line=1):
    return {"severity": "P2", "file": "a.ts", "line": line, "claim": rule, "rule_source": f"lint:{rule}",
            "evidence": {"quote": quote, "locations": locations}}


with tempfile.TemporaryDirectory() as repo:
    os.chdir(repo)
    Path("rs").mkdir()
    Path("a.ts").write_text("const first = 1;\nconst second = 2;\nconst third = 3;\nconst fourth = 4;\n")
    Path("rs/files.txt").write_text("a.ts\n")

    got = gate()
    check("no warnings file", got["lint_missing"] == [], got)

    Path("rs/lint-warnings.txt").write_text("".join(w + "\n" for w in WARNINGS))
    got = gate(dropped={"refuted": 5})
    check("a bare count settles nothing", got["lint_missing"] == WARNINGS, got)

    got = gate(candidates=[lint("no-ajax", ["a.ts:1", "a.ts:2"])],
               lint_refuted=[{"rule": "naming", "locations": ["a.ts:3-4"], "reason": "API field"}])
    check("reported and refuted are settled, another rule on the same line is not", got["lint_missing"] == [WARNINGS[3]], got)

    got = gate(candidates=[lint("no-ajax", [f"{os.path.realpath('a.ts')}:2"])])
    check("own line and an absolute path count", got["lint_missing"] == WARNINGS[2:], got)

    got = gate(candidates=[lint("no-ajax", ["a.ts:1", "a.ts:2"], quote="not in the file")])
    check("a dropped candidate settles nothing", got["lint_missing"] == WARNINGS, got)

    got = gate(lint_refuted=[{"rule": "naming", "locations": ["a.ts:3", "a.ts:4"], "reason": " "}])
    check("no reason, not refuted", got["lint_missing"] == WARNINGS, got)

    # two lint rules at one place merge into one finding
    got = gate(candidates=[lint("naming", ["a.ts:3", "a.ts:4"], "const third = 3;", 3), lint("prefix", ["a.ts:3"], "const third = 3;", 3)])
    check("merged twins settle both rules", (got["findings"], got["lint_missing"]) == (1, WARNINGS[:2]), got)

    sources = json.loads(Path("rs/gate.json").read_text())["findings"][0]["rule_source"]
    check("merged twins keep both rule ids", sources == "lint:naming, lint:prefix", sources)

    got = gate("A")
    check("not asked without B", got["lint_missing"] == [], got)

    Path("stub.md").write_text("# Rules live in AGENTS.md\n\n@AGENTS.md\n")
    Path("tiny.md").write_text("@AGENTS.md\n")
    Path("full.md").write_text("The first half is a long enough line\nThe second half is a long enough line\n")
    Path("rs/rule-files.txt").write_text("stub.md\ntiny.md\nfull.md\n")
    got = gate(rules_read=[{"file": "stub.md", "line": "# Rules live in AGENTS.md"},
                           {"file": "full.md", "line": "The first half is a long enough line"}])
    check("a stub is provable, a first-half line is no proof", got["rules_missing"] == ["full.md"], got)
    got = gate(rules_read=[])
    check("an unread stub is missing", got["rules_missing"] == ["stub.md", "full.md"], got)

print("\n".join(fails) or "ok")
sys.exit(bool(fails))
