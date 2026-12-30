#!/usr/bin/env python3
"""Самопроверка state.py на граничных записях gate.json: находка без строки, без файла, неизвестный id.
Запуск из корня любого git-репо: python3 state_test.py"""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import state  # noqa: E402

top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip()
gate = {
    "findings": [
        {"id": "#1", "file": "README.md", "line": None, "claim": "файл без строки", "severity": "P2"},
        {"id": "#2", "claim": "без файла и строки", "severity": "P2", "evidence": {"locations": []}},
        {"id": "#3", "file": "README.md", "line": "1", "claim": "строка строкой", "severity": "P2"},
    ],
    "tickets": [],
    "design_notes": [{"id": "D1", "file": "README.md", "line": 3, "question": "заметка"}],
}

fails = []

no_line = state.gate_entry(gate, "#1", top)
if no_line["line"] is not None:
    fails.append(f"#1: line должен быть None, а {no_line['line']!r}")

no_file = state.gate_entry(gate, "#2", top)
if no_file["file"] is not None or no_file["line"] is not None:
    fails.append(f"#2: file/line должны быть None, а {no_file['file']!r}/{no_file['line']!r}")

if state.gate_entry(gate, "#3", top)["line"] != 1:
    fails.append("#3: строковый line не приведён к int")

if state.gate_entry(gate, "D1", top)["kind"] != "note":
    fails.append("D1: kind должен быть note")

try:
    state.gate_entry(gate, "TK1", top)
    fails.append("TK1: неизвестный id не остановил скрипт")
except SystemExit as e:
    if "#3 README.md:1" not in str(e):
        fails.append(f"TK1: в ошибке нет списка id для сверки по file:line: {e}")

with tempfile.TemporaryDirectory() as mr_dir:
    state.save(mr_dir, {"items": {
        "L1": {"origin": "local", "status": "open", "claim": "старый"},
        "L2": {"origin": "local", "status": "posted", "claim": "в MR"},
        "abc": {"origin": "gitlab", "status": "open", "claim": "тред человека"},
    }})
    state.cmd_restate(argparse.Namespace(mr_dir=mr_dir, id="L1", claim="новый"))
    if state.load(mr_dir)["items"]["L1"]["claim"] != "новый":
        fails.append("restate: L1 не получил новый текст")
    for key in ("L2", "abc"):
        try:
            state.cmd_restate(argparse.Namespace(mr_dir=mr_dir, id=key, claim="x"))
            fails.append(f"restate: {key} нельзя переписать")
        except SystemExit:
            pass

# an unconfirmed P0/P1 goes to the user, not to the fixer
with tempfile.TemporaryDirectory() as mr_dir:
    path = Path(mr_dir) / "gate.json"
    path.write_text(json.dumps({"findings": [
        {"id": "#1", "file": "README.md", "line": 1, "claim": "proven", "severity": "P1"},
        {"id": "#2", "file": "README.md", "line": 2, "claim": "doubtful", "severity": "P0", "unconfirmed": "no server config"},
        {"id": "#3", "file": "README.md", "line": 3, "claim": "back again", "severity": "P1", "unconfirmed": "no data"},
    ], "tickets": [], "design_notes": []}))
    fixed = {"origin": "local", "status": "fixed", "cat": None, "fixes": 1, "claim": "old", "file": "README.md", "line": 3}
    state.save(mr_dir, {"items": {"L1": fixed}, "next_l": 2, "round": 1})
    add = lambda rnd, *ids: state.cmd_add(argparse.Namespace(mr_dir=mr_dir, round=rnd, claim=None, gate=str(path), id=ids))  # noqa: E731
    got = add(2, "#2", "#3=L1")
    items = state.load(mr_dir)["items"]
    if got["parked"] != ["L2", "L1"] or got["reopened"] or got["counts"]["open"] or got["counts"]["forks"] != 2:
        fails.append(f"unconfirmed: not parked: {got}")
    if "no server config" not in items["L2"].get("question", ""):
        fails.append(f"unconfirmed: the reason is lost: {items['L2']}")
    if state.load(mr_dir).get("last_serious"):
        fails.append("unconfirmed: must not restart the minor streak")
    got = add(3, "#1")
    if got["parked"] or got["counts"]["open"] != 1 or state.load(mr_dir).get("last_serious") != 3:
        fails.append(f"a proven P1 must go to the fixer: {got}")

print("\n".join(fails) or "ok")
sys.exit(1 if fails else 0)
