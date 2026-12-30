#!/usr/bin/env python3
"""Run the repo checks listed in a file, one command per line, without a shell.

    cd <repo-root> && run_checks.py MR_DIR/checks.txt MR_DIR [--timeout 600]   # → MR_DIR/check-<n>.log

No shell — see _lib/run.py for why and for the line format.

Prints one JSON line per command: {"cmd", "exit", "log", "tail"} — `tail` (last 15 log lines)
only for a failed one. A `VAR=val` prefix in a line goes to the env; a tool that must run from a
nested workspace (its resolver keys off cwd) — `/usr/bin/env -C <dir> node_modules/.bin/<tool> …`.
Timeout → "exit": 124.
A direct eslint / stylelint call runs once with warnings on, whatever flags the line has: its JSON goes to
MR_DIR/check-<n>.json (review-staged/scripts/lint_warnings.py picks the diff's warnings from it), the log
gets the errors. Warnings don't change the exit code.
`jest --findRelatedTests` gets `--passWithNoTests` (no related tests = green).
Exit: 0 all green, 1 some red, 2 usage error / no commands.
"""

import json
import os
import shlex
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../_lib"))
from run import run  # noqa: E402


LINTERS = ("eslint", "stylelint")
# --quiet drops the warnings, a cache filled under it may lack them; a check must not edit the tree (--fix)
DROP = {"--quiet", "-q", "--fix", "--cache"}
DROP_WITH_VALUE = {"-f", "--format", "--formatter", "--custom-formatter", "-o", "--output-file",
                   "--cache-location", "--cache-strategy", "--cache-file"}


def lint_command(line, out):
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


def lint_messages(path):
    """eslint or stylelint JSON → (absolute file, line, rule, text, is_error)."""
    with open(path, encoding="utf-8") as fh:
        for res in json.load(fh):
            for m in res.get("messages") or res.get("warnings") or []:
                yield (res.get("filePath") or res.get("source") or "", m.get("line"), m.get("ruleId") or m.get("rule") or "-",
                       " ".join((m.get("message") or m.get("text") or "").split()), m.get("severity") in (2, "error"))


def run_lint(cmd, out, timeout):
    """→ (exit, log): the errors from the JSON, or the tool's own output when it wrote none."""
    if os.path.exists(out):
        os.remove(out)
    code, msg = run(cmd, timeout)
    try:
        errors = [f"{f}:{line} · {rule} · {text}\n" for f, line, rule, text, is_error in lint_messages(out) if is_error]
    except (OSError, ValueError):
        return code, msg
    # stylelint prints the JSON as well as writing it; without errors the reason of a red run is in the output
    return code, "".join(errors) or ("" if code == 0 else msg[-2000:])


def usage(msg):
    print(msg, file=sys.stderr)
    sys.exit(2)


def main():
    args, timeout = sys.argv[1:], 600
    if "--timeout" in args:
        i = args.index("--timeout")
        try:
            timeout = int(args[i + 1])
        except (IndexError, ValueError):
            usage("--timeout needs seconds")
        del args[i:i + 2]
    if len(args) != 2:
        usage(__doc__)
    listing, log_dir = args
    os.makedirs(log_dir, exist_ok=True)
    with open(listing, encoding="utf-8") as fh:
        cmds = [line.strip() for line in fh if line.strip() and not line.strip().startswith("#")]
    if not cmds:
        usage(f"no commands in {listing}")
    failed = False
    for i, cmd in enumerate(cmds, 1):
        log = f"{log_dir}/check-{i}.log"
        lint_json = os.path.abspath(f"{log_dir}/check-{i}.json")
        lint = lint_command(cmd, lint_json)
        with open(log, "w", encoding="utf-8") as out:
            code, msg = run_lint(lint, lint_json, timeout) if lint else run(cmd, timeout, stdout=out)
            out.write(msg)
        tail = []
        if code:
            failed = True
            with open(log, encoding="utf-8", errors="replace") as fh:
                tail = fh.read().splitlines()[-15:]
        print(json.dumps({"cmd": cmd, "exit": code, "log": log, "tail": tail}, ensure_ascii=False))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
