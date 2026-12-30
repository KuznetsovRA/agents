#!/usr/bin/env python3
"""P0/P1 findings → one verifier agent → its verdicts back into gate.json. Run from the repo root.

    verify.py prepare RS_DIR   # after the last gate.py run: RS_DIR/verify-input.json, prints {"verify": [ids]}
    verify.py apply RS_DIR     # RS_DIR/verify.json → gate.json

The gate proves that a quote exists, not that the conclusion drawn from it is right. verify.json:
[{"id": "#1", "verdict": "confirmed|refuted|unsettled", "reason": "…", "file": "…", "quote": "…"}].

- refuted — moves from `findings` to `refuted` in gate.json, only when `quote` is found in `file`: a refutation
  has to be proven like a finding.
- confirmed — stays as is.
- anything else (unsettled, no verdict, an unproven refutation) — stays with `unconfirmed: <reason>`: mr-ready
  asks the user about it instead of fixing it.

Ids don't change. `apply` prints {"confirmed", "refuted", "unconfirmed"}.
Exit: 0 done, 2 verify.json is missing — the verifier hasn't reported yet.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../_lib"))
from gate import find_line, probe, read  # noqa: E402

SERIOUS = ("P0", "P1")
# `}` or `return;` is in any file and proves nothing
QUOTE_MIN_LEN = 10


def load(rs, name):
    with open(os.path.join(rs, name), encoding="utf-8") as fh:
        return json.load(fh)


def save(rs, name, data):
    with open(os.path.join(rs, name), "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)


def text(v, key):
    return str(v.get(key) or "").strip()


def prepare(rs):
    serious = [f for f in load(rs, "gate.json")["findings"] if f["severity"] in SERIOUS]
    # a verdict left from an earlier run would be applied to other findings under the same ids
    if os.path.exists(os.path.join(rs, "verify.json")):
        os.remove(os.path.join(rs, "verify.json"))
    keys = ("id", "severity", "kind", "file", "line", "claim", "rule_source", "evidence")
    save(rs, "verify-input.json", [{k: f[k] for k in keys if f.get(k)} for f in serious])
    return {"verify": [f["id"] for f in serious]}


def judge(v):
    """→ (verdict, reason) as far as the verdict is proven."""
    verdict, reason = text(v, "verdict"), text(v, "reason")
    if verdict == "confirmed" and reason:
        return "confirmed", reason
    if verdict != "refuted":
        return "unconfirmed", reason or "no verdict"
    needle = probe(text(v, "quote"))
    if not reason or len(needle) < QUOTE_MIN_LEN or not find_line(read(text(v, "file")) or "", needle):
        return "unconfirmed", f"refutation without a quote from the code: {reason}"
    return "refuted", reason


def apply(rs):
    try:
        given = load(rs, "verify.json")
    except ValueError:
        given = []
    verdicts = {v.get("id"): v for v in given if isinstance(v, dict)} if isinstance(given, list) else {}
    g = load(rs, "gate.json")
    out = {"confirmed": [], "refuted": [], "unconfirmed": []}
    kept, refuted = [], g.get("refuted") or []
    for f in g["findings"]:
        if f["severity"] not in SERIOUS:
            kept.append(f)
            continue
        verdict, reason = judge(verdicts.get(f["id"], {}))
        f.pop("unconfirmed", None)
        if verdict == "refuted":
            v = verdicts[f["id"]]
            refuted.append({**f, "refuted": {"reason": reason, "file": v["file"], "quote": v["quote"]}})
        else:
            kept.append({**f, "unconfirmed": reason} if verdict == "unconfirmed" else f)
        out[verdict].append(f["id"] if verdict == "confirmed" else {"id": f["id"], "reason": reason})
    g["findings"], g["refuted"] = kept, refuted
    save(rs, "gate.json", g)
    return out


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("prepare", "apply"):
        sys.exit(__doc__)
    cmd, rs = sys.argv[1:]
    if cmd == "apply" and not os.path.exists(os.path.join(rs, "verify.json")):
        print(json.dumps({"waiting_for": "verify.json"}))
        sys.exit(2)
    print(json.dumps({"prepare": prepare, "apply": apply}[cmd](rs), ensure_ascii=False))


if __name__ == "__main__":
    main()
