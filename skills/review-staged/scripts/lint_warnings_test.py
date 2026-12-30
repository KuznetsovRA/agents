#!/usr/bin/env python3
"""Self-check on a temporary git repo with fake eslint and stylelint: run python3 lint_warnings_test.py"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "mr-ready/scripts")]
from lint_warnings import added_lines  # noqa: E402
from run_checks import lint_command  # noqa: E402

SCRIPT, RUN_CHECKS = str(HERE / "lint_warnings.py"), str(HERE.parents[1] / "mr-ready/scripts/run_checks.py")
# warns on every line with `bad`, reports an error on every line with `err`, dies without JSON on a file named broken.*
FAKE = """#!{python}
import json, os, sys
args = sys.argv[1:]
assert "--quiet" not in args and "--fix" not in args and "--cache" not in args, args
out, files = args[args.index("-o") + 1], [a for a in args[args.index("-o") + 2:]]
if any("broken" in f for f in files):
    sys.exit("config error")
res = []
for f in files:
    ms = [{{"line": n, "{rule}": "r", "{text}": "msg", "severity": {warn} if "bad" in l else {err}}}
          for n, l in enumerate(open(f), 1) if "bad" in l or "err" in l]
    res.append({{"{path}": os.path.abspath(f), "{items}": ms}})
json.dump(res, open(out, "w"))
open(os.environ["RUNS"], "a").write("run\\n")
sys.exit(2 if any(m["severity"] == {err} for r in res for m in r["{items}"]) else 0)
"""
fails, exits = [], []


def check(name, ok, got):
    if not ok:
        fails.append(f"{name}: {got!r}")


def git(*args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          check=True, capture_output=True, text=True).stdout


def lint(checks):
    Path("rs/checks.txt").write_text(checks)
    c = subprocess.run([sys.executable, RUN_CHECKS, "rs/checks.txt", "rs"], capture_output=True, text=True)
    exits[:] = [json.loads(ln)["exit"] for ln in c.stdout.splitlines()]
    r = subprocess.run([sys.executable, SCRIPT, "rs"], capture_output=True, text=True)
    return r.returncode, json.loads(r.stdout), Path("rs/lint-warnings.txt").read_text().splitlines()


cmd = lint_command("/usr/bin/env -C web node_modules/.bin/eslint --quiet --cache --cache-strategy=content "
                   "--max-warnings 0 -f stylish --concurrency=auto {diff:main:ts:web}", "/o")
check("flags", cmd == "/usr/bin/env -C web node_modules/.bin/eslint -f json -o /o --max-warnings 0 --concurrency=auto '{diff:main:ts:web}'", cmd)
check("not a linter", lint_command("node_modules/.bin/tsc --noEmit", "/o") is None, "")

tricky = "--- a/x\n+++ b/x\n@@ -1 +1,2 @@\n-old\n+++ b/fake\n+new\n\\ No newline at end of file\n+++ w/y\n@@ -0,0 +5 @@\n+z\n"
got = added_lines(tricky, {"x", "y"})
check("added line that looks like a header", got == {"x": {1: "++ b/fake", 2: "new"}, "y": {5: "z"}}, got)

with tempfile.TemporaryDirectory() as repo:
    os.chdir(repo)
    git("init", "-q", "-b", "main")
    Path("web/node_modules/.bin").mkdir(parents=True)
    Path(".gitignore").write_text("node_modules\nrs\n")
    for name, keys in (("eslint", dict(rule="ruleId", text="message", warn=1, err=2, path="filePath", items="messages")),
                       ("stylelint", dict(rule="rule", text="text", warn='"warning"', err='"error"', path="source", items="warnings"))):
        tool = Path(f"web/node_modules/.bin/{name}")
        tool.write_text(FAKE.format(python=sys.executable, **keys))
        tool.chmod(0o755)
    Path("web/a.ts").write_text("bad old\nok\n")
    git("add", ".")
    git("commit", "-q", "-m", "base")
    git("checkout", "-q", "-b", "feature")
    Path("web/a.ts").write_text("bad old\nok\nbad new\nerr new\n")
    Path("web/b.css").write_text("bad css\n")
    git("add", ".")
    git("commit", "-q", "-m", "change")
    Path("rs").mkdir()
    os.environ["RUNS"] = os.path.abspath("rs/runs")
    Path("rs/diff").write_text(git("diff", "main..HEAD"))
    Path("rs/files.txt").write_text(git("diff", "main..HEAD", "--name-only"))

    es = "/usr/bin/env -C web node_modules/.bin/eslint --quiet {diff:main:ts:web}\n"
    css = "/usr/bin/env -C web node_modules/.bin/stylelint --quiet {diff:main:css:web}\n"
    code, summary, own = lint("# comment\n/bin/echo ok\n" + es + css)
    check("warnings on added lines", own == ["web/a.ts:3 · r · msg", "web/b.css:1 · r · msg"], own)
    check("one run per linter", Path("rs/runs").read_text() == "run\n" * 2, Path("rs/runs").read_text())
    check("errors keep the check red, warnings do not", exits == [0, 2, 0], exits)
    log = Path("rs/check-2.log").read_text()
    check("log holds the error only", "a.ts:4 · r · msg" in log and "a.ts:3" not in log, log)
    check("summary", (code, summary) == (0, {"own": 2, "old": 1, "moved": 0, "problems": []}), (code, summary))

    code, summary, own = lint("/usr/bin/env -C web node_modules/.bin/eslint {diff:main:vue:web}\n")
    check("no files is not a problem", (code, own) == (0, []), (code, summary))

    code, summary, _ = lint("yarn lint\n")
    check("no direct linter call", code == 1 and "no direct" in summary["problems"][0], summary)

    Path("web/broken.ts").write_text("x\n")
    code, summary, _ = lint(es)
    check("linter crashed", code == 1 and "config error" in summary["problems"][0], summary)
    Path("web/broken.ts").unlink()

    Path("web/a.ts").write_text("top\nbad old\nbad\nbad new\n")
    code, summary, own = lint(es)
    check("line differs on disk", (code, own, summary["moved"]) == (1, [], 2), (own, summary))

print("\n".join(fails) or "ok")
sys.exit(1 if fails else 0)
