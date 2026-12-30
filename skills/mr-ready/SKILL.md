---
name: mr-ready
description: >
  Автономный цикл подготовки GitLab MR к ревью человеком: review-staged → audit-reply правит или
  отвечает → повтор, пока находок не останется. Используй, когда просят `/mr-ready`, «подготовь MR к ревью»,
  «make the MR ready for review».
---

# mr-ready

**Суть:** цикл, в котором независимые агенты доводят MR до состояния «можно мержить»: один ищет
проблемы, другой правит или обосновывает, ты — оркестратор — ведёшь стейт и решаешь, когда хватит. Ты
не ревьюишь и не правишь сам: независимость ревьюера от автора правки — весь смысл цикла.

```
0 GROUND   MR · стейт (единственное чтение MR) · база · контракт · макет · проверки · среда → один вопрос
─ раунд r (до 10 за запуск, только локально) ─
1 REVIEW   state.py threads → Agent → Skill segodnya-agents:review-staged --threads
2 TRIAGE   находки → state.py add
3 EXIT?    ready · только развилки · stuck · minor · cap
4 FIX      state.py threads → Agent → Skill segodnya-agents:audit-reply --threads → state.py fold
           раунд r0 + 9 (cap) кончается здесь: после fold — в шаг 3, без нового ревью
─────────
5 ASK      развилки + Jira → один AskUserQuestion · «Править» → шаг 4
6 SHIP     проверки → один push → mr_post.py publish → describe → отчёт
```

Вызов: `mr-ready [<MR url>] [--no-spec] [--settled <ссылка|файл>]`. Обычно в паре с `/goal` (два сообщения: сначала
`/goal …`, потом `/segodnya-agents:mr-ready`):

```
/goal mr-ready выдал финальный отчёт по MR. Чек-лист отгрузки: <ссылка>
```

Что считать готовым, решает скилл (шаг 3), не цель: цель только не даёт остановиться посреди цикла.

`SKILL_DIR` — из строки `Base directory for this skill:`. `MR_DIR` =
`$(git rev-parse --path-format=absolute --git-common-dir)/mr-ready/<iid>`, литералом в каждой команде: вне
коммитов, общий для worktree. MR_DIR живёт между запусками: повторный запуск продолжает со стейта.

## Роли и память

- Ревьюер и fixer — `general-purpose` с `model: "opus"` и `effort: "medium"`, новые на каждый раунд. Спросить
  пользователя они не могут: упёрлись → `MISSING: <что>`, спрашиваешь ты.
- Их отчёты, диффы и `threads*.json` в твой контекст не тянешь — только пути и строки ответа. Ответ
  субагента — гипотеза: факт, который уходит в тред или в чат, проверяешь сам командой.
- `MR_DIR/state.json` — память о находках: `L<n>` (свои), треды MR (импорт Ground), Settled, решения
  пользователя, журнал исправленного. Меняешь его только через `python3 "SKILL_DIR/scripts/state.py" …`
  (подкоманды — docstring скрипта). `MR_DIR/run.md` — параметры запуска: url, база,
  пути контракта, `checks:`, `Среда:`, `Макет:`, первый раунд запуска. После компакта или вопроса — перечитай
  `run.md` и `state.py show --mr-dir MR_DIR`.
- Решение или указание пользователя (эталон макета, какие проверки и когда, флаги push) — в момент, когда
  пришло: `state.py settle --mr-dir MR_DIR --text "<решение · почему>"`, указание — с префиксом `указание:`
  дословно. Оба промпта несут все `указание:` строкой `Указания пользователя:`.
- GitLab: треды и описание читает только `state.py init` в шаге 0, пишешь только в шаге 6. Треды, которые
  появились посреди цикла, подхватит следующий запуск.
- `MR_DIR/checklist.md` после шага 0 правит только fixer (`audit-reply`, пункт «Чек-лист»); ты и ревьюер
  его читаете.
- Можно: коммит (делает fixer), plain `push`, треды и ответы, описание MR. Нельзя: `--force`, `--amend`,
  `rebase`, `git add -A`, резолв тредов, assignee/labels/Draft.

## 0. Ground

1. **MR** — из вызова, иначе `glab mr list --source-branch <branch>`; нет → стоп. `glab mr view <iid> -F json`
   → `source_branch`, `target_branch`. Текущая ветка ≠ `source_branch` → вопрос.
2. **Стейт** — `python3 "SKILL_DIR/scripts/state.py" init --url "<url>" --mr-dir MR_DIR --fetch "SKILL_DIR/../audit-reply/scripts/fetch_mr.py"`.
   `resumed` — продолжаешь; `archived` — история
   переписана, начал с нуля, сообщи в отчёте.
3. **База** — `target_branch` (не обязательно master: ветки стоят стопкой). `git fetch origin <target>`.
4. **Контракт** — то, против чего решается, развилка ли правка. Не меняется до конца запуска, кроме
   правок чек-листа самим циклом.
   - Чек-лист → `MR_DIR/checklist.md` дословно. Файл уже есть (продолжение) — оставляешь: в нём правки
     прошлых раундов. Источник: `--no-spec` (нет) → ссылка в `/goal` или вызове → описание MR → вопрос. Jira
     `…/browse/<KEY>?focusedCommentId=<id>`:
     `python3 "SKILL_DIR/scripts/jira_checklist.py" get --key <KEY> --comment <id> --out-md MR_DIR/checklist.md --out-adf MR_DIR/checklist.adf.json`,
     затем `cp` в `checklist.orig.md` (база для `put`). exit 1 → `put` недоступен, чек-лист — `body` из REST v2.
   - ТЗ — ключ Jira из имени ветки или заголовка MR → `jira issue view <KEY> --plain > MR_DIR/spec.md`. Ключа нет → без ТЗ.
     Эпик — `fields.parent.key` из `jira issue view <KEY> --raw`; есть → дописываешь в `spec.md` раздел
     «Соседние задачи эпика»: `jira issue list -q 'parent = <EPIC>' --plain --columns key,summary,status >> MR_DIR/spec.md`.
     По нему ревьюер видит, какой экран или состояние из макета принадлежит другой задаче.
   - Settled — уже в стейте с прошлых запусков; плюс `--settled` или ссылка в `/goal` (читаешь как
     чек-лист) → `state.py settle`. Противоречие → в вопрос.
   - Макет — ссылки Figma из вызова, `/goal` или ТЗ → `SKILL_DIR/references/design.md`; ссылок нет — без
     макета. Есть опись компонентов → строка `Макет:` в `run.md` и в оба промпта: «эталон — компоненты из
     `MR_DIR/design/components/INDEX.md`, экран расходится с компонентом — верь компоненту; значения —
     `get_design_context` по узлу, узел — в находке».
5. **Проверки** → `MR_DIR/checks.txt`, команда на строку: typecheck, lint по файлам диффа, тесты по
   затронутой области — бинарями репо, плюс то, что требуют `CLAUDE.md` / `.claude/rules` проекта.
   Формат строки — docstring `scripts/run_checks.py`; файлы диффа — плейсхолдером
   `{diff:origin/<target>:ts,tsx}`, не списком: список устаревает на первом новом или удалённом файле. Инструмент
   резолвит конфиг от своей директории (подпроект монорепо) → `/usr/bin/env -C <dir> … {diff:origin/<target>:ts,tsx:<dir>}`.
   Each linter goes on its own line as a direct call (`…/.bin/eslint …`, `…/.bin/stylelint …`), not through a package
   script: `run_checks.py` then keeps the warnings too, and `review-staged` returns one on a diff line as an
   ordinary P2 finding. `review-staged` takes the project rules from `origin/<target>`.
   Прогони `run_checks.py` в `run_in_background` параллельно с пп. 6–7, итог — до вопроса: список должен
   запускаться и быть зелёным на HEAD (красное — уже находка, сообщи).
   Дифф меняет то, что исполняет не код репо (конфиг стороннего бинаря, манифест деплоя), или
   нужна своя поведенческая проверка → `SKILL_DIR/references/checks.md`.
6. **Среда** — где исполняется код диффа: рантайм, образ и шелл, флаги раннера, как правка доезжает до
   прода (сборка, рестарт, миграция, сброс кэша) → строка `Среда: …` в `run.md` и в оба промпта.
7. **Размер** — `git diff --shortstat origin/<target>...HEAD -- . ':!*.png' ':!*.jpg' ':!*.svg' ':!*lock*'`: вставки > 1000 → первый вопрос того же `AskUserQuestion` — разделить MR.
   Варианты: «Стек: независимые части параллельно от `<target>`, зависимые — цепочкой», «Параллельные ветки от `<target>`», «Оставить одним MR».
   Разделить → цикл не начинаешь: отчёт `blocked · разделение`, план частей — следующим шагом с пользователем.

Всё, что нужно спросить, — в **одном** `AskUserQuestion`. Нечего спрашивать — не спрашиваешь.
Раунды продолжают нумерацию стейта: первый раунд запуска `r0` = `round` из `state.py show` + 1 → `run.md`.

## 1. Review

`python3 "SKILL_DIR/scripts/state.py" threads --mr-dir MR_DIR --for review --out MR_DIR/threads-r<r>.json` → `since`.
Промпт ревьюера:

> Вызови `Skill segodnya-agents:review-staged` с аргументами `branch --base <target> --mr <url> --threads MR_DIR/threads-r<r>.json --checklist MR_DIR/checklist.md`
> (или `--no-spec`) `--rs-dir MR_DIR/rs-r<r> --checks MR_DIR/checks.txt` `--design MR_DIR/design` (если есть). Процедуру скилла — целиком, со
> всеми осями и гейтом. Вопросов не задавай — `MISSING: <что>`. Язык находок: <язык MR>. Среда: <строка>.
> Автор может коммитить параллельно, это не аномалия. Каждая ось — по всему `origin/<target>...HEAD`.
> <Макет: строка, если есть> <Указания пользователя: строка, если есть>
> <`since` не null:> Сверх этого: прошлый раунд правил коммиты `<since>..HEAD`;
> по каждой функции, которую они тронули, проверь каждый вид входа, не только исправленный.
> Ответь только: путь отчёта; по строке на каждую открытую запись `gate.json` (не `✅ снято тредом` и не `↩︎ отменяет правку`) —
> `<#n|TKn|Dn> · file:line · P? · суть`, с меткой `· чек-лист` для находки с `kind: unpromised`; `open: <число>`.
> id — ровно те, что стоят в `gate.json`: `state.py add` ищет запись по нему.

Приёмка: нет `MR_DIR/rs-r<r>/gate.json` → один `SendMessage` тому же ревьюеру.

## 2. Triage

По каждой строке ответа ревьюера, сверяясь с `state.py show` (`items` и `log`; совпадение — `file:line ±10` и та же суть):

- Совпала с записью стейта (`L<k>` или тред MR) → `'<id>=<её id>'`.
- Новая → `'<id>'`.

Метка `· чек-лист` идёт в стейт как любая находка: fixer закроет её пунктом чек-листа, код не тронет.
Все записи — одним вызовом:
`state.py add --mr-dir MR_DIR --round <r> --gate MR_DIR/rs-r<r>/gate.json --id '#1' '#3=L2' …`. Повтор
открытой записи скрипт пропускает, исправленную или отклонённую открывает снова, у треда MR с ждущим
«Поправил» — ставит развилку. `stuck` в ответе — две правки не закрыли, дальше решает человек.

## 3. Exit?

Счётчики — `counts` из ответа `state.py add` (или `show`).

- **`open` = 0** → `forks` > 0 → шаг 5. Иначе проверки: `MR_DIR/rs-r<r>/head.txt` совпадает с HEAD — итог
  из `_Checks:_` отчёта ревью, иначе сам `python3 "SKILL_DIR/scripts/run_checks.py" MR_DIR/checks.txt MR_DIR`
  из корня репо. Зелёные → шаг 6, `ready`; красные → `state.py add --mr-dir MR_DIR --claim "<команда> красная: <суть>" --round <r>`, шаг 4.
- **stuck** → набор находок раунда совпал с прошлым, а коммитов в r-1 не было: каждую открытую
  `state.py mark --mr-dir MR_DIR --id L<k> --cat stuck`. Одна `stuck` находка цикл не останавливает: она
  уходит ревьюеру, остальные правятся.
- **minor** → `counts.minor` (несколько раундов подряд без P0/P1 и красных проверок): открытые —
  `state.py mark … --cat minor` без fix.
- **cap** → `r = r0 + 9` после его шага 4: открытые — `state.py mark … --cat cap`. До шага 4 — шаг 4:
  находки последнего ревью правит fixer.
- Иначе → шаг 4.

После `mark` открытых не остаётся — дальше как при `open` = 0.

## 4. Fix

`git rev-parse HEAD > MR_DIR/head-r<r>.txt`;
`state.py threads --mr-dir MR_DIR --for fix --out MR_DIR/threads-fix-r<r>.json` — только то, что fixer'у
ещё править: открытые `L<n>` и треды MR, где последнее слово не за автором или стоит `решение: FIX`. Промпт fixer'а:

> Вызови `Skill segodnya-agents:audit-reply` с аргументами `<url> --auto --commit --base <target> --ar-dir MR_DIR/ar-r<r>
> --threads MR_DIR/threads-fix-r<r>.json --checks MR_DIR/checks.txt` `--checklist MR_DIR/checklist.md` `--spec MR_DIR/spec.md` (если есть).
> Вопросов не задавай — `MISSING: <что>`.
> `discuss.md` — на языке: <язык пользователя>. Среда: <строка>. Не пушь и не пости.
> Долгие прогоны (e2e, `--repeat-each`, полный набор тестов) — на переднем плане, `timeout` до 600000, и отчёт
> после них: прогон в фоне оставляет тебя ждать без отчёта.
> <есть `MR_DIR/design`:> Макет — скриншоты в `MR_DIR/design`; правка вида сверяется с ними.
> <Макет: строка, если есть> <Указания пользователя: строка, если есть>
> <в `show` есть `решение: FIX`:> Треды <id…>: решение пользователя — FIX, <его указание дословно>; триггеры DISCUSS к ним не применяй.
> <в system-reminder сессии есть атрибуция коммитов:> Сообщение каждого коммита кончается строкой: <строка атрибуции дословно>.
> Ответь только: коммиты (`hash · file:line · суть`), откаты (`file:line · причина`), правки чек-листа
> (`п.<n> · было → стало`), пути `replies.json` и `discuss.md`; указания пользователя, пришедшие по ходу, — дословно.

Итог раунда — из файлов, не из текста ответа:
`state.py fold --mr-dir MR_DIR --round <r> --replies MR_DIR/ar-r<r>/replies.json --discuss MR_DIR/ar-r<r>/discuss.md`.
`unknown` непуст → сверь id с `show`, развилку без строки в `discuss.md` ставишь сам:
`state.py park --mr-dir MR_DIR --id <id> --question "…"`. `unanswered` непуст — fixer пропустил треды: один `SendMessage` ему
с этими id, затем `fold` снова; опять пропуск → `park` с вопросом из ответа fixer'а. Коммиты — `git log <head-r<r>>..HEAD`.
`stale` — развилки, чей файл правили после ответа: `fold` вернул их fixer'у со старым ответом, следующий раунд
пересмотрит. Решение пользователя пришло, пока fixer работает → `decide` сразу и один `SendMessage` тому же
fixer'у: id, указание дословно, ответ — записью с этим id в тот же `replies.json`.
`r = r0 + 9` → шаг 3 (cap). Иначе `round: r+1` → шаг 1.

## 5. Ask

Задаёшь, когда в стейте остались только развилки (шаг 3). Один `AskUserQuestion`
(≤4 вопроса; больше — одинаковые рекомендации сводишь в «принять по рекомендации»):

- Развилка (`parked` из `show`): «Править / Ответить / Отложить до ревьюера», рекомендованный первым. Опция
  меняет поведение, которое ввёл прошлый тикет (`git log -S` / `git blame` по строкам опции, ссылка в тесте
  или коде), → до вопроса читаешь этот тикет и его чек-лист и называешь в описании опции тикет и кейс,
  который она меняет. `«вне контракта»` — рекомендация «Отложить»: расширять ТЗ или нет, решает пользователь.
  `REPLY против правила (<правило>)` — опция называет это правило дословно и довод fixer'а: без них
  пользователь не видит, о чём спор.
  Каждое утверждение о поведении кода в описании опции (из `discuss.md`, ответа fixer'а, отчёта ревью)
  подкреплено командой, которую ты запустил в этой сессии: строка кода, grep, прогон теста. Без команды —
  пометка «не проверено» в тексте опции.
  → `state.py decide --mr-dir MR_DIR --id <id> --choice fix|reply|defer [--text "…"]`. `--text` у `fix` —
  указание пользователя дословно; своё уточнение — вопросом пользователю. `--text` у `reply` — тело ответа
  на находку: `publish` постит его в тред MR, `describe` выводит ответ на `L<n>` в «Решения». Тело — текст пользователя, а без него — довод
  из варианта, который он выбрал (ответ fixer'а из `replies.json`), сверенный с фактами на момент решения.
- Чек-лист из Jira и `git diff --no-index MR_DIR/checklist.orig.md MR_DIR/checklist.md` непуст → в тот же
  вопрос «обновить комментарий Jira»:
  `jira_checklist.py put --key <KEY> --comment <id> --adf MR_DIR/checklist.adf.json --old MR_DIR/checklist.orig.md --new MR_DIR/checklist.md --dry-run`
  → план в чат; без `--dry-run` — только по явному «да».

Решение по оспоренному `S<n>` → `state.py settle` (добавить, `--replace S<n>`, `--drop S<n>`). Ответ fixer'а — не Settled: его судит ревьюер. Есть `fix` → шаг 4 тем же
`r`, затем раунды дальше; новая развилка после них — ещё один такой вопрос. Нет → шаг 6.

## 6. Ship

1. **Проверки** — зелёные на HEAD (шаг 3); не гонялись на этом HEAD → прогони.
2. **Push** — HEAD уже на `origin/<source_branch>` → пропускаешь. Иначе `git push origin HEAD` в
   `run_in_background`, лог в `MR_DIR` (pre-push хук идёт минуты). Итог — `git fetch origin <source_branch>`
   и сравнение с HEAD. Отказ → стоп, `blocked`, историю не чинить, шаг 6.3 не делаешь.
3. **Публикация** — сначала `mr_post.py publish … --dry-run`: тело каждого треда сверяешь с HEAD, часть, которую
   закрыли коммиты, убираешь через `state.py restate --mr-dir MR_DIR --id L<n> --claim "…"`. Затем
   `python3 "SKILL_DIR/scripts/mr_post.py" publish --url "<url>" --mr-dir MR_DIR`: ответы
   из очереди в треды MR, треды для `L<n>` категорий stuck, reverted, minor, cap, deferred. `skipped` — в треде
   новая реплика человека: подхватит следующий запуск. `failed` → проверь факт сам, затем `mr_post.py reply --discussion <id> --body-file …` или в отчёт «не запощено».
4. **Описание** — `Skill mattpocock-skills:pr` → `MR_DIR/summary.md`: из шаблона только `## Summary` и
   `## Merge Danger`, по `git log --oneline origin/<target>..HEAD` и `git diff origin/<target>...HEAD`.
   Evidence пропускаешь: проверки видны в пайплайне MR. Затем
   `state.py describe --mr-dir MR_DIR --summary-file MR_DIR/summary.md --out MR_DIR/describe.md` (дописывает
   `## Требует внимания` — находки, чей тред в п. 3 не запостился, и `## Решения` — из Settled) → `mr_post.py describe --url "<url>" --body-file MR_DIR/describe.md`.

Stop-хук отверг стоп-статус → `AskUserQuestion` «Продолжить раунды / Остаться на стопе (`/goal clear`)».

Отчёт в чат на языке пользователя; не `ready` → первой строкой причина и что решить человеку:

```markdown
# mr-ready — MR !<iid> · <ready | stuck | minor | cap | blocked>
Раундов: <r> · коммитов: <c> · push: <да | нет> · тредов: <t> · ответов: <k> · не запощено: <u>

## Открыто для ревьюера
- `file:line` — суть · <stuck / откатил: причина / minor / cap / отложено>
## Черновики тикетов
## Чек-лист
- п.<n>: было «…» → стало «…» (Jira: обновлено | не обновлено)
## Проверки
<команды, итог>

Отчёты раундов: <пути>
```

## Жёсткие рамки

- Язык: вопросы, отчёт, чат — язык пользователя; треды — язык MR; ответ человеку — язык его реплики.
