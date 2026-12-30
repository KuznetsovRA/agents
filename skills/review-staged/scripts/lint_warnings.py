#!/usr/bin/env python3
"""Pick the lint warnings on the lines the diff adds.

A lint script with `--quiet` prints errors only, and a reviewer told to skip what the linter catches
never mentions the rest: the warnings reach nobody. run_checks.py runs the linters with warnings on;
this reads its JSON, keeps the warnings on added lines and only counts the ones in old code.

    cd <repo-root> && lint_warnings.py RS_DIR   # after run_checks.py RS_DIR/checks.txt RS_DIR

Writes RS_DIR/lint-warnings.txt, one `file:line · rule · message` per warning, and prints one JSON line:
own — warnings on added lines, old — warnings elsewhere in the same files, moved — added lines whose
text on disk differs from the diff (not checked), problems — why the list may be incomplete.
Exit: 0 the list is complete, 1 see `problems`, 2 usage error.
"""

import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../mr-ready/scripts"))
from run_checks import lint_command, lint_messages  # noqa: E402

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


def main():
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    rs = sys.argv[1]

    def text_of(name):
        with open(os.path.join(rs, name), encoding="utf-8", errors="replace") as fh:
            return fh.read()

    added = added_lines(text_of("diff"), set(text_of("files.txt").splitlines()))
    # numbered the way run_checks.py numbers its logs
    cmds = [ln.strip() for ln in text_of("checks.txt").splitlines() if ln.strip() and not ln.strip().startswith("#")]
    root, found, problems, seen = os.path.realpath("."), set(), [], False
    for i, line in enumerate(cmds, 1):
        if not lint_command(line, ""):
            continue
        seen = True
        try:
            for path, num, rule, text, is_error in lint_messages(os.path.join(rs, f"check-{i}.json")):
                if not is_error:
                    found.add((os.path.relpath(os.path.realpath(path), root), num, rule, text))
        except (OSError, ValueError):
            log = text_of(f"check-{i}.log") if os.path.exists(os.path.join(rs, f"check-{i}.log")) else "run_checks.py has not run"
            if not log.startswith("skipped:"):
                problems.append(f"no JSON from `{line}`: {' '.join(log.split())[-200:]}")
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
