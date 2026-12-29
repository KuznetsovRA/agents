#!/usr/bin/env python3
"""Collect lint warnings on the lines the diff adds.

A repo whose lint script runs with `--quiet` prints errors only, and a reviewer told to skip what the
linter catches never mentions the rest: the warnings reach nobody. This reruns the eslint / stylelint
lines of checks.txt without `--quiet` and keeps the warnings on added lines; the ones in old code are
only counted.

    cd <repo-root> && lint_warnings.py RS_DIR [--timeout 600]   # reads RS_DIR/diff, RS_DIR/checks.txt

Writes RS_DIR/lint-warnings.txt, one `file:line · rule · message` per warning, and prints one JSON line:
own — warnings on added lines, old — warnings elsewhere in the same files, moved — added lines whose
text on disk differs from the diff (not checked), problems — why the list may be incomplete.
Exit: 0 the list is complete, 1 see `problems`, 2 usage error.
"""

import json
import os
import re
import shlex
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../_lib"))
from run import run  # noqa: E402

LINTERS = ("eslint", "stylelint")
# --fix would edit the tree under review; a cache filled under --quiet may lack the warnings
DROP = {"--quiet", "-q", "--fix", "--cache"}
DROP_WITH_VALUE = {"-f", "--format", "--formatter", "--custom-formatter", "-o", "--output-file", "--max-warnings",
                   "--mw", "--cache-location", "--cache-strategy", "--cache-file"}
HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def added_lines(diff, files):
    """{path: {line number: text}} of the lines the diff adds. Hunk sizes are counted, so an added line
    that looks like a `+++` header stays a line."""
    out, path, old, new, num = {}, None, 0, 0, 0
    for raw in diff.split("\n"):
        if old > 0 or new > 0:
            if raw.startswith("+"):
                out.setdefault(path, {})[num] = raw[1:]
                new, num = new - 1, num + 1
            elif raw.startswith("-"):
                old -= 1
            elif not raw.startswith("\\"):
                old, new, num = old - 1, new - 1, num + 1
            continue
        m = HUNK.match(raw)
        if m:
            old, num, new = int(m[1] or 1), int(m[2]), int(m[3] or 1)
        elif raw.startswith("+++ "):
            path = raw[4:].rstrip("\t")
            # `b/` by default, `w/` / `i/` under diff.mnemonicPrefix, nothing under diff.noprefix
            path = path if path in files else path.partition("/")[2]
    return out


def json_command(line, out):
    """The same linter call with warnings on and JSON written to `out`; None — not a direct linter call."""
    argv = shlex.split(line)
    at = next((i for i, a in enumerate(argv) if os.path.basename(a) in LINTERS), None)
    if at is None:
        return None
    kept, skip = [], False
    for arg in argv[at + 1:]:
        if skip:
            skip = False
        elif arg in DROP_WITH_VALUE:
            skip = True
        elif arg not in DROP and arg.split("=")[0] not in DROP_WITH_VALUE:
            kept.append(arg)
    return shlex.join(argv[:at + 1] + ["-f", "json", "-o", out] + kept)


def warnings_of(results, root):
    """eslint and stylelint JSON → (path from the repo root, line, rule, message)."""
    for res in results:
        path = os.path.relpath(os.path.realpath(res.get("filePath") or res.get("source") or ""), root)
        for w in res.get("messages") or res.get("warnings") or []:
            if w.get("severity") in (1, "warning"):
                text = " ".join((w.get("message") or w.get("text") or "").split())
                yield path, w.get("line"), w.get("ruleId") or w.get("rule") or "-", text


def main():
    args, timeout = sys.argv[1:], 600
    if "--timeout" in args:
        i = args.index("--timeout")
        timeout = int(args[i + 1])
        del args[i:i + 2]
    if len(args) != 1:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    rs = args[0]

    def text_of(name):
        with open(os.path.join(rs, name), encoding="utf-8", errors="replace") as fh:
            return fh.read()

    files = set(text_of("files.txt").splitlines())
    added = added_lines(text_of("diff"), files)
    cmds = [ln.strip() for ln in text_of("checks.txt").splitlines() if ln.strip() and not ln.strip().startswith("#")]
    root, found, problems, seen = os.path.realpath("."), set(), [], False
    for line in cmds:
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "lint.json")
            cmd = json_command(line, out)
            if not cmd:
                continue
            seen = True
            code, log = run(cmd, timeout)
            if code == 0 and log.startswith("skipped:"):
                continue
            try:
                with open(out, encoding="utf-8") as fh:
                    found.update(warnings_of(json.load(fh), root))
            except (OSError, ValueError):
                problems.append(f"exit {code}, no JSON from `{line}`: {' '.join(log.split())[-200:]}")
    if not seen:
        problems.append("no direct eslint / stylelint line in checks.txt")

    own, old, moved = [], 0, set()
    for path, num, rule, text in sorted(found, key=lambda w: (w[0], w[1] or 0, w[2])):
        want = added.get(path, {}).get(num)
        if want is None:
            old += 1
            continue
        with open(path, encoding="utf-8", errors="replace", newline="") as fh:
            disk = fh.read().split("\n")
        if num > len(disk) or disk[num - 1] != want:
            moved.add((path, num))
            continue
        own.append(f"{path}:{num} · {rule} · {text}")
    with open(os.path.join(rs, "lint-warnings.txt"), "w", encoding="utf-8") as fh:
        fh.write("".join(ln + "\n" for ln in own))
    if moved:
        problems.append(f"{len(moved)} added lines differ on disk from the diff")
    print(json.dumps({"own": len(own), "old": old, "moved": len(moved), "problems": problems}, ensure_ascii=False))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
