#!/usr/bin/env python3
"""Self-check of verify.py on a temporary dir: run python3 verify_test.py"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = str(Path(__file__).resolve().parent / "verify.py")
GUARD = "  if (!user.isAdmin) { return; }"
fails = []


def check(name, ok, got):
    if not ok:
        fails.append(f"{name}: {got!r}")


def run(cmd):
    r = subprocess.run([sys.executable, SCRIPT, cmd, "rs"], capture_output=True, text=True)
    return r.returncode, json.loads(r.stdout) if r.stdout.startswith("{") else r.stderr


def gate():
    return json.loads(Path("rs/gate.json").read_text())


def apply(verdicts, findings=None):
    """Fresh gate.json, then the verdicts → (printed answer, gate.json after)."""
    Path("rs/gate.json").write_text(json.dumps({"findings": findings or FINDINGS, "tickets": [], "design_notes": []}))
    Path("rs/verify.json").write_text(verdicts if isinstance(verdicts, str) else json.dumps(verdicts))
    return run("apply")[1], gate()


FINDINGS = [{"id": f"#{n}", "severity": sev, "file": "a.ts", "line": 1, "claim": f"c{n}", "axes": "A", "evidence": {"quote": "x"}}
            for n, sev in ((1, "P0"), (2, "P1"), (3, "P2"))]

with tempfile.TemporaryDirectory() as repo:
    os.chdir(repo)
    Path("rs").mkdir()
    Path("a.ts").write_text(f"function save() {{\n{GUARD}\n  write();\n}}\n")
    Path("rs/gate.json").write_text(json.dumps({"findings": FINDINGS, "tickets": [{"id": "TK1", "severity": "P0"}]}))
    Path("rs/verify.json").write_text("[]")

    code, got = run("prepare")
    given = json.loads(Path("rs/verify-input.json").read_text())
    check("only P0/P1 findings are handed over", got == {"verify": ["#1", "#2"]} and [f["id"] for f in given] == ["#1", "#2"], got)
    check("the verifier doesn't see the axis", "axes" not in given[0], given[0])
    check("a stale verdict is gone, apply waits", run("apply") == (2, {"waiting_for": "verify.json"}), run("apply"))

    refute = {"id": "#1", "verdict": "refuted", "reason": "guarded", "file": "a.ts", "quote": GUARD}
    got, g = apply([refute, {"id": "#2", "verdict": "confirmed", "reason": "input 0"}])
    check("refuted leaves, confirmed stays, ids don't move", [f["id"] for f in g["findings"]] == ["#2", "#3"], g)
    check("the proof is kept", g["refuted"][0]["refuted"]["quote"] == GUARD and g["refuted"][0]["claim"] == "c1", g["refuted"])
    check("answer", got == {"confirmed": ["#2"], "refuted": [{"id": "#1", "reason": "guarded"}], "unconfirmed": []}, got)
    check("confirmed carries no mark", "unconfirmed" not in g["findings"][0], g["findings"][0])
    check("a second apply changes nothing", run("apply")[0] == 0 and gate() == g, gate())

    for name, bad in {"invented quote": {**refute, "quote": "if (nothing) { return; }"}, "no file": {**refute, "file": ""},
                      "trivial quote": {**refute, "quote": "}"}, "no reason": {**refute, "reason": " "}}.items():
        got, g = apply([bad])
        check(f"{name}: not refuted", not g["refuted"] and g["findings"][0].get("unconfirmed"), g)

    for name, v in {"no verdicts": [], "broken JSON": "[{", "not a list": {"id": "#1"}, "confirmed without a reason": [{"id": "#1", "verdict": "confirmed"}],
                    "unsettled": [{"id": "#1", "verdict": "unsettled", "reason": "server config"}]}.items():
        got, g = apply(v)
        check(f"{name}: stays, unconfirmed", len(g["findings"]) == 3 and g["findings"][0].get("unconfirmed"), g)
        check(f"{name}: P2 is untouched", "unconfirmed" not in g["findings"][2], g["findings"][2])
    check("the reason survives", g["findings"][0]["unconfirmed"] == "server config", g["findings"][0])

print("\n".join(fails) or "ok")
sys.exit(bool(fails))
