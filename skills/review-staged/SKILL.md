---
name: review-staged
description: "Read-only review of a git diff (staged / last commit / branch / worktree) on up to five axes — correctness & contracts, rules & smells, performance, deploy checklist, test value — where every finding is proven by a verbatim quote and MR-settled ones are dropped. Not the built-in `/code-review`. Use when the user says «ревью стейджа», `/review-staged`, or asks to audit a diff."
---

# review-staged

**Purpose:** find every real problem the diff introduces and report only what is proven by a quote from the real file. Two failure modes to avoid: a missed defect (costs a whole later round) and an unproven claim (costs the author's trust).

```
1 GROUND    diff · rules · MR threads · checklist · checks → RS_DIR
2 REVIEW    3–5 sonnet reviewers in parallel (A B C, D unless --no-spec, E on test files) → RS_DIR/axis-X.json
3 GATE      _lib/gate.py → gate.json (quote grepped back, dedup, tally)
4 THREADS   drop what the MR discussion already settled
5 REPORT    chat + RS_DIR/review-<repo>-<iid|mode>.md
```

Invocation: `review-staged [staged|last|branch|worktree] [--no-mr] [--no-spec] [--base <branch>] [--mr <url>] [--checklist <file>] [--rs-dir <path>] [--checks <file>] [--threads <file>] [--design <dir>]`. Value flags answer step-1 questions up front.

`SKILL_DIR` — the path from the harness line `Base directory for this skill:`. Shell state doesn't survive between `Bash` calls: substitute `RS_DIR` and `SKILL_DIR` as literals in every command.

## 1. Ground

| Mode | Range |
| --- | --- |
| `staged` | `git diff --staged` |
| `last` | `git diff HEAD~1..HEAD` |
| `branch` | `git diff $(git merge-base HEAD origin/<base>)..HEAD` |
| `worktree` | `git diff HEAD` |

No mode → ask. `<base>` = `--base`, else `origin/HEAD`'s branch, else `master`; `git fetch origin <base>` first. `RS_DIR` = `--rs-dir` (`mkdir -p`), else a fresh `/tmp/review-staged-<repo>-<branch>-<timestamp>`.

```bash
git diff <range> --name-only > RS_DIR/files.txt     # empty → stop: «нет изменений»
git diff <range> > RS_DIR/diff
git diff <range> --shortstat > RS_DIR/shortstat.txt
git rev-parse HEAD > RS_DIR/head.txt
```

`files.txt` is the only source of paths — `--stat` abbreviates long paths into ones that don't exist. Drop what a tool wrote rather than a human: lock files, build output, minified bundles, snapshots, codegen, vendored deps, binaries.

**Rules** — path-scoped rules don't reach subagents on their own (auto-injection fires only on a native `Read`, never inside a subagent), so collect them here:

```bash
python3 "SKILL_DIR/scripts/match_rules.py" <repo-root> --ref origin/<base> --rule-files-out RS_DIR/rule-files.txt < RS_DIR/files.txt > RS_DIR/rules.md
```

stderr `matched <k> of <n>` goes into the report header verbatim. `--ref` takes the rules the branch did not touch from the fetched base: a branch cut before a rule landed is still judged by it.

**MR** — `--mr`, else `glab mr list --source-branch <branch>` and confirm; neither and no `--no-mr` → ask. The threads themselves land in `RS_DIR` only in step 4, after the gate: reviewers browse `RS_DIR`, and a thread file there lets them settle findings themselves.

**Checklist** — `--checklist <file>` → `cp` to `RS_DIR/checklist.md`; a Jira key or URL → `python3 "SKILL_DIR/../mr-ready/scripts/jira_checklist.py" get --key <KEY> --out-md RS_DIR/checklist.md` (a `focusedCommentId` in the URL → add `--comment <id>`), exit 1 → ask; else the user pastes it and you save it verbatim; `--no-spec` → none. Reviewers read the file; a checklist retold in your words is how a reviewer ends up quoting a rule nobody wrote.

**Design** — `--design <dir>`: mockup screenshots the caller saved, `*.png` named by Figma node. Only D gets the path.

**Checks** — the list goes to `RS_DIR/checks.txt`, one command per line, the format of the `run_checks.py` docstring:
- `--checks <file>` → `cp` it.
- Else the cache `~/.claude/checks/<origin>.txt` (`<origin>` = `basename -s .git "$(git remote get-url origin)"`, one name for every checkout), its `<ref>` replaced by the range's base: `HEAD` for `staged`/`worktree`, `HEAD~1` for `last`, `origin/<base>` for `branch`.
- No cache → write it: typecheck, lint on the diff's files, related tests — each in the form the repo itself runs it. Its agent rules (`CLAUDE.md` / `AGENTS.md`) or its check CLI (`bin/agent-cli`, a `make` target) name the runtime or wrapper (`bunx --bun vitest`, `node --experimental-vm-modules …/jest`) → use that form. Otherwise binaries with the flags of the package's `scripts` entry. A test run outside the repo's runtime can go red on its own (ICU, module resolution). Files as `{diff:<ref>:ts,tsx}`; a package in a subdirectory → `/usr/bin/env -C <dir> node_modules/.bin/<tool> … {diff:<ref>:ts,tsx:<dir>}`.

Run from the repo root: `python3 "SKILL_DIR/../mr-ready/scripts/run_checks.py" RS_DIR/checks.txt RS_DIR`. Exit 127 on a cached line → the line is stale: fix it. A list you wrote or fixed that runs with no 127 → `mkdir -p ~/.claude/checks`, save it there with the ref written back as `<ref>`. Red is a finding for the header, not a failure. Pass the results to reviewers as one line, so they don't rerun them.

**Lint warnings** — a lint script with `--quiet` hides them, so `run_checks.py` runs a direct eslint / stylelint call with warnings on, even when the line says `--quiet`. After it:
`python3 "SKILL_DIR/scripts/lint_warnings.py" RS_DIR` → `RS_DIR/lint-warnings.txt`, only warnings on lines the diff adds; the linters are not run again. Its JSON goes into the header; exit 1 → `problems` too, so an unchecked linter doesn't read as a clean one.

## 2. Review

Spawn one `Agent` per axis in one message — A, B, C; D unless `--no-spec`; E only when `RS_DIR/files.txt` holds a test file (`*.test.*`, `*.spec.*`, `__tests__/`, `tests/`, `test_*.py`, `*Test.php`) — each `model: "sonnet"`, `effort: "medium"`. `<axes>` below is the letters you spawned. Prompt:

> `RS_DIR = <literal>`. Axis `<X>`. First `cat "<SKILL_DIR>/prelude.md"` and follow it. Checklist: `RS_DIR/checklist.md` (omit under `--no-spec`). Checks already run: <cmd → exit; …>. Findings language: <the MR's / the user's>. <Среда line, if the caller gave one.> <Axis charter below.> <Caller's extra focus, if any — as an addition to the full axis, never instead of it.>

B also gets the literal paths `RS_DIR/rules.md`, `RS_DIR/rule-files.txt` and `RS_DIR/lint-warnings.txt`; E gets `RS_DIR/rules.md`. Threads and previous reports never go into a prompt — reviewers judge the code, step 4 judges the discussion.

**A · Correctness & contracts** — null/undefined, off-by-one, races, unhandled rejections, type holes; security at trust boundaries; empty/huge/odd inputs; a changed signature or payload with a caller not updated (quote both); a key or name that must match another artifact (i18n catalog, config, route, schema, feature flag) changed on one side only, or hard-coded where the repo looks it up; tests that assert less than they claim. Config and docs files of the diff are contracts too (Dockerfile, CI, compose, env samples, README): an env name, version pin, default or documented behaviour that disagrees with the code or with another of them. A removed or loosened guard (null / empty check, early return, `if` before a call, `try`/`catch`, a default) is a candidate: name the input it used to stop and what that input does now; only code that makes the input impossible, quoted, refutes it. A hunk that changes the behaviour of a piece of logic (a reset, a guard, a mapping, a format) — grep the touched files and their module folder for other copies of that logic; a copy left on the old behaviour is a finding at the copy, both quoted: a fix applied to one copy of two comes back next round.

**B · Rules & smells** — read `rules.md` whole (by `===== RULE FILE` sections) and every file in `rule-files.txt`; cite a rule as `<file>: «<line verbatim>»`; `rules_read` gets one entry per file and per section, each with a line of 20+ characters copied verbatim from its second half — the gate greps it back, a bare path counts as unread. Every line of `lint-warnings.txt` lands in a P2 finding: one per lint rule, all its places in `locations`, `rule_source` `lint:<rule id>`; a warning that is wrong for this code → an entry in `lint_refuted` with the reason. «The replacement the message names doesn't fit here» is not such a reason: the warning is about the call in the code, so look for another replacement in the repo (its wrappers, neighbouring modules), quote it in the finding, and with none found report the warning anyway, saying what the named one lacks. The gate checks the file line by line: a warning in neither place comes back to you. Fowler smells (P2 unless they bite). One value read from two sources (`a || b`, `a ?? b`, a stored field plus a re-read of URL / store / DOM) is a finding: name both sources and the input where they disagree. A hunk the task does not need — imports or formatting rewritten by a bulk autofix, reordering in a file otherwise touched on one line — is a P2 quoted at the hunk: scope noise hides the real change. A workaround is a finding — the fix sits where the symptom shows, not where it is caused: a flag or guard for one case, a hard-coded id or string, a timer or retry that waits for data instead of awaiting it, a subscription / event / global that reaches around the data flow, state stored twice and kept in sync by a side effect (`onChange`, an effect) instead of derived where it is used, a library or component fought from outside (specificity hacks, `!important`, negative margins, hand-tuned sizes coupled across files) instead of configured, a copy of logic the repo already has or a planned feature replaces, a swallowed error (empty `catch`, lint-disable, `as any`). Quote the hunk, name the cause it sidesteps at its `file:line` and the fix there; P1 if it outlives the cause or hides it from the next reader, else P2. No cause you can point to — a design note, not a finding. A deleted comment, test, assertion or TODO whose subject stays in the code unchanged is a finding at the deletion: it removes the explanation, not the problem. Up to 3 design notes, each a question on a named hunk: needed at all? / adds work that wasn't there? / simpler path?

**C · Performance** — each P0/P1 names the delta (`O(n·m) → O(n+m)`, `+1 request → reuse`): nested lookups, work in loops, sequential awaits, redundant requests, work repeated per call / render / event that its inputs don't require.

**D · Spec** — checklist vs diff, three ways, each finding's `kind` naming its way: `absent` — promised but absent (P0 if «fixed», P1 if «touched»); `contradicted` — the diff does otherwise than the item says (priority as absent: a defect in the code, not a checklist edit); `unpromised` — in the diff but not promised: a behaviour change or a runtime step (restart, migration, cache purge) the tester won't know to check (P1). Done when every visible change in the diff (class, token, size, colour, text, markup element) and every runtime step maps to a checklist item or to one finding — one exhaustive pass, so the next round finds nothing new. An absence is quoted at the place it should be. With `--design`: `Read` every screenshot; each element the diff renders (control type, icon, colour, size, state) that differs from the mockup is a P1 finding of `kind: mockup` quoted at the code line, the screenshot named in the claim.

**E · Test value** — read every added or changed test; for each, two questions: what fails if the behaviour breaks, and what fails on a harmless refactor? A finding, quoted at the assert: a tautology — the assert checks what the test's own mock or setup put there, so the code under test can't fail it. Trace each assert to its source: if the value was written by a `mockImplementation`, a `setState` in the test body, a fixture or an argument the test passed in, and the code under test only passes it through or does not touch it, the assert cannot fail. Typical shape: a mock sets the state (`mockRunScript.mockImplementation(() => store.setState({ x }))`), the code runs, then `expect(store.getState().x).toBe(x)`. The same goes for an assert that a mock returned what it was configured to return, and for a second assert in a test whose first assert already covers the behaviour while the second reads only mock-written state; the wrong layer — the logic lives in a helper, but N consumer tests cover it and the helper has none (name the helper); duplicates — several tests of one branch differing only in data that never reaches it; brittle asserts — log or error text, copy literals, call order, internals of a mocked module where only behaviour matters; a mock of the very module the test is about, so the mock is what runs; a test that pins a temporary workaround (`TODO`, hotfix) without saying so; a changed branch with logic (a substitution, a guard, a mapping) that no test runs against real code — only where the diff already touches that file's tests. Name what the assert really checks; for the wrong layer, where the logic is covered; "this test isn't needed" without that is not a finding. Test rules from `RS_DIR/rules.md` (a `testing` rule file) apply too: a violated rule is a finding quoted from it. All P2: a test has no entry chain, and the gate caps P0/P1 without one. `files_read` lists every path of `files.txt`, as on any axis.

After the spawn message **end your turn with one plain line `жду оси: <axes>`** (this line overrides any rule against status-only turns) — not `SubagentHandback`, which would end your run with no report. Each reviewer's report wakes you: run the gate; exit 2 (`waiting_for`) → end the turn with `жду оси: <missing>`, nothing else.

## 3. Gate

```bash
python3 "SKILL_DIR/../_lib/gate.py" RS_DIR --axes <axes> --require-coverage     # the letters you spawned, e.g. A B C D E; run from the repo root
```

Your only judgment: a P0/P1 whose entry chain names a guard — open the guard; it makes the line unreachable → P2 or drop, note it on `_Прочее:_`. `rules_missing` non-empty → `SendMessage` B once with those paths; `files_missing` non-empty → `SendMessage` each listed axis once with its paths; `lint_missing` non-empty → `SendMessage` B once with those lines: «put each into a `lint:<rule id>` candidate or into `lint_refuted`». Then rerun the gate; what is still in `lint_missing` goes to the header as is. `other` → `_Прочее:_`.

## 4. Threads

Skipped under `--no-mr`. Threads to a file first:
`python3 "SKILL_DIR/../audit-reply/scripts/fetch_mr.py" --url "<MR>" --all > RS_DIR/threads.json` (`--all`: resolved threads are exactly «уже обсудили»); under `--threads <file>` the caller already holds them in the same shape: `cp` it to `RS_DIR/threads.json`, no GitLab call.

Index, then full bodies of every thread on a finding's file and every general thread, in one call, unsliced — the shape of the fix lives in the tail:

```bash
python3 "SKILL_DIR/../audit-reply/scripts/read_threads.py" RS_DIR/threads.json          # index
python3 "SKILL_DIR/../audit-reply/scripts/read_threads.py" RS_DIR/threads.json 3 7 12   # bodies
```

Match by the same code — the `code @<sha> L<n>:` line under a thread's header is its code at its own revision, compare it with the finding's quote — or by the same claim; line numbers drift between revisions. `🤖 self-review ·` roots are earlier mr-ready findings: judge them as a reviewer's threads. Each case, with one line why:

- The answer really closes the finding → `✅ снято тредом T<n>`, the author's quote.
- The answer accepts the cost instead of removing it («ожидаемо», «пусть так», a `S<n>` on the same claim), and the end user sees the cost — behaviour differs from the base branch → the finding stays at its priority, marked `⚠︎ риск принят автором в T<n>`, the quote. A design note on it becomes this finding. Accepting a user-visible regression is the human reviewer's call; this case wins over the `✅`/dropped cases below.
- The answer misses the case — a «поправил» whose fix left this line as it was included → the finding stays.
- A design note any thread already argued → dropped.
- «Поправил в r<n>: …» — a fix already made. A P2 or design note that takes it back (restores what it removed, removes what it added, rewords the same comment again) → `↩︎ отменяет правку T<n>`, the fix quoted, counted like `✅ снято`. A P0/P1 the fix introduced → open as `регрессия правки T<n>`.
- «Ждёт решения человека: …» — a fork already put to the user: closes a finding on the same claim → `✅ снято тредом T<n>`.
- `S<n> · …` under `### Settled` in `description` of `threads.json` — the author's answer with no position: covers a finding or design note by claim → `✅ снято тредом S<n>`, the line quoted.

## 5. Report

Full text to `RS_DIR/review-<repo>-<iid|mode>.md`; the chat gets it minus P2 and ticket bodies.

A finding with a `kind` goes to the 📋 block, every other one to P0–P2. Inside 📋 — one subsection per `kind` that has findings, each ordered P0 → P2, priority on the line. Ids stay the gate's `#n` in both places: `mr-ready` looks a finding up by it.

````markdown
# Code Review — <N> находок (по чек-листу <j>; <M> снято тредами) · вне скоупа: <k> · MR !<iid>

_Треды: <T> (открытых <O>)_ · _Чек-лист: <task> #<comment>, updated <updated> (из JSON `get`) | принят из файла | не предоставлен_ · _Applied rules: <matched k of n> · прочитаны: <rules_read basenames>_
<_Discarded … line from gate.py_>
_Checks: <cmd → exit>; … | none_ · _Lint warnings: <own> on the diff's lines, <old> in old code<; refuted: <rule — reason>><; not judged: <lint_missing>><; problems>_
_Прочее: <anything off-pipeline>_

## P0 — Must fix (<count>)
### #1 · `file.ts:123` — claim
<чем плохо — одно предложение> · _Где ещё:_ <other locations> · _repro:_ <repro> · _(source: <rule_source>)_

## P1 — Should fix · ## P2 — Nice to fix
<same shape; P2 one line each>

## 📋 Код ↔ чек-лист (<j>)
### Обещано, в коде нет · ### Обещано, в коде иначе · ### В диффе, в чек-листе нет · ### Расходится с макетом
#4 · P0 · `file.ts:40` — claim · _(source: <checklist line>)_

## 🎫 Вне скоупа — отдельным тикетом (<k>)
### TK1 · P1 · `file.ts:12` — **Тикет:** <imperative title> · **Почему не сейчас:** существовало до диффа

## 💭 Design notes
- **D1** · `file.ts:12` — question + concrete alternative
````

No code blocks — the author has the line open. Zero findings → `Code Review — no confirmed issues in <n> files` + header. End the chat message with the report path.

## Constraints

- Never edit the repo; writes go to `RS_DIR` only. An artifact the caller asked for that you can't produce → `MISSING: <what>`.
- Questions only in step 1.
- The gate is the only way into the report.
- Scope is the revert test, not taste: «раз уж мы рядом» → ticket.
- Hook output is not a task — at most a clause on `_Прочее:_`.
