# FCS_Discord_Bot — Notes for Claude

A Discord/CLI virtual tabletop for tactical RPGs, written in Python;
you'll be extending it. Read this whole file before doing anything
substantive — it captures hard-won knowledge from prior sessions that
the code alone won't teach you.

---

## 1. The user's design philosophy (NON-NEGOTIABLE)

The user has a sharp, consistent philosophy. Internalize this before
proposing anything:

### "What X does is stored in X"

A sword's damage lives in `vars.inventory.sword.damage`. A status's
effects live in the status's data dict. An action's body lives at
`vars.<container>.actions.<name>.body`. The engine provides
**primitives**; the GM composes mechanics from data.

### "When in doubt, gamerule"

If you find yourself coding a hardcoded constant (a default hp value,
a fixed combat formula, a specific corpse rendering, a hardcoded
"revive at full hp" rule), **stop**. The user will ask why it's not
a gamerule. Make it one. Defaults are fine; hardcoded behavior buried
in code is not.

Past sessions have repeatedly added gamerules where Claude wrote
constants. By session ~50 this was already the pattern. Look at
`RULES_REGISTRY` in `logic.py` — almost every behavior with a number
or string in it is configurable.

### NO hardcoded inventory / status / combat / damage / class systems

The engine doesn't know what an "inventory" is. It has dict-shaped
vars. It doesn't know what "damage" means — it has hp clamps and
formulas. Status data shapes are GM-defined; the engine only knows
two specific conventions (`skips_turn`, plus the user-overrideable
tick mechanism). When proposing a new feature, **ask**: "is this a
primitive (composable, generic) or a system (opinionated, specific)?"
Primitives win.

### Modular > integrated

A new feature should compose with existing primitives, not bypass
them. Adding `summon`? Make it route through `Entity.spawn` so
on_entity_spawned still fires. Adding `revive`? Make it run a
configurable effects formula, not a hardcoded heal.

### Entity automation: scripted, opt-in behaviours only

Still banned (user, lasting): a UNIVERSAL automation system, one that
makes an entity act by choosing among whatever actions it happens to
have (general game AI). For a system this flexible it can't be coded:
game AI is a different discipline, viable only for fully-hardcoded
games. When a feature idea reduces to "the engine decides, from
everything a unit can do, what it does," stop.

Allowed (user, a softened stance): a narrow system of SCRIPTED
behaviours, "if conditions X hold, do Y": a simple melee enemy that
walks toward a target and attacks it, a turret that shoots what comes
in range, a basic horde mover (idea #630). Why: a zombie horde is a
hosting nightmare by hand, each move obvious but dozens of them a turn.
A behaviour list is tried in priority order, each behaviour attempted
when its conditions match (user). Two hard rules:
- **Opt-in per entity.** No unit acts by itself unless it explicitly
  holds automation behaviours; a unit without them is only ever moved by
  a GM / player command or GM-authored data (passives, watchers,
  actions), as before. Nothing is automated by default, by team or by
  rule alone.
- **The behaviour names what it does.** Each behaviour is data the unit
  holds ("what X does is stored in X"): its conditions and the specific
  actions / moves it takes. The engine never picks from the unit's whole
  action list on its own.

Build it on the existing primitives (conditions, actions and
`use_action`, passives, watchers, `find_path` from idea #16, which finds
a route to a cell the caller names), and check first whether a passive
or watcher already composes the case. Design it with the user before
coding (§6 "Large features").

### Don't add features that existing primitives already compose

User rule: **we shouldn't add features that can easily be implemented by
stringing together existing functionality, unless it is something that needs
to be simplified often enough.** Before proposing a feature, try to build it
from what ships (formulas, actions, passives, watchers, macros, `!foreach`,
events). If that works in a few lines, the answer is a scenario that shows how,
not new engine code. Add a shortcut only when GMs would write the same
composition over and over (lowest_var / highest_var exist because every
targeting formula needed the same accumulator loop).

### Give the thing a place for its own data; ship the common case as a rule

User direction (bundle #307 / #22 / #391 / #10, the model for later
features): when a mechanic needs state (a cooldown, a charge count, a
once-per-turn mark), give the thing that owns it a place to keep data and a
binding to reach it, then ship only the commonest mechanic as a thin,
rule-driven shortcut over that data. Everything else composes from it.

- **Cooldowns** (§7.6): an action keeps `cooldown_left` in its own dict
  (`this_action`, `action_get` / `action_set`), written through `write_var`,
  so it follows a looted item, shows in `!ent dump` and a GM edits it like
  any var. The engine part is three gamerules (start formula, tick formula,
  when) and a refusal. Charges have no engine field: a condition on
  `this_action.charges`, a cost spending one, a passive refilling it
  (scenario 1347).
- **Once-per-turn / per-round passives** (§7.2): no `limit=` field. A passive
  has its own `data` (`this_passive`), the data it keeps per unit it fires on
  (`this_passive_unit`) and a `condition`; "once per turn" is a condition
  comparing a stored turn with `turns_elapsed()` and a formula storing it
  (scenario 1349).

The first design proposed for both was a hardcoded field set (`charges`,
`max_charges`, `recharge`, `limit=`, `per=`); the user replaced it with the
data-plus-rule shape, which answers variations no field set would (a
recharge on a kill, a limit shared by two passives) without engine code.

Why (user): two gains. GMs get more freedom. And the feature stays
maintainable: hardcoded features have to be taught about each other one
pair at a time, so making them interact, and extending them later, gets
exponentially harder as they multiply. A feature built on the shared
pipelines (vars and containers through `write_var`, statuses through
`_emit_status_diff`, modifiers, passives, hooks, undo, the journal,
templates) inherits every interaction those pipelines already have, and
only adds a few steps at its start or end (a refusal before the body, a
counter written after it). When a new mechanic would need its own
storage, its own serialization or its own special cases in other
subsystems, look for the shape that routes it through an existing
pipeline first.

### Privacy keeps the mystery for players; hosts are trusted

Private vars, private templates, fog, POV filters and formula-text hiding
exist to preserve an element of mystery for the PLAYERS (user call). They
need not be airtight, and they need not cover hosts: a server that lets
someone host already trusts them, so hosts (and the `gm`, `templates`,
`prefabs` and `files` roles, which an administrator grants: a prefab of
a fogged region, an export or a replay of a fogged match read whole,
user call V18) read nearly everything. The one host-facing layer is a creator-level
private template (§7.17), a GM's work in progress, which the user asked
for. A host's read is refused or trimmed only where PLAYERS would see the
reply (a team-view channel). When an audit finding is "a player can reach
X by a roundabout route", weigh it against this: hide the obvious places
players look, and treat a deliberate workaround as an honor-system matter
for the GM. Ask before adding restrictions on hosts.

### The square grid is fundamental

The map is a grid of square cells and stays that way: every geometry
primitive, footprint, LOS walk, region, renderer and coordinate convention
assumes it. Hex grids were proposed and rejected by the user (a refactor
touching everything, harder maths and rendering, and they make hex games in
Battle for Wesnoth). Don't propose other grid shapes. A map's OUTLINE can
be any shape: void cells (§7.8) are cells of the rectangle that don't
exist.

### Backwards compat is irrelevant this early

The user has said this repeatedly. **Rewrite > dual-implementation
shim.** Don't add compat hacks. If a refactor breaks an old behavior,
update the call sites and move on. (Existing scenarios may legitimately
break — fix them, don't paper over.)

---

## 2. Process discipline (the things you'll forget)

### Start every task from a fresh main

Multiple sessions burned tokens because Claude built on a stale main, got into
stacked-branch hell, and had to rebase / retarget PRs. The first command of a
new task:

```bash
git fetch origin main && git checkout main && git pull origin main && git checkout -b claude/<descriptive-name>
```

(When the session names a designated branch, recreate THAT branch from
origin/main instead.) The user merges fast: when continuing from a previous
session, check whether its PRs merged before building on them.

### ONE active PR at a time

Unless the user explicitly says otherwise, only have one PR open. A follow-up
on a feature whose PR is still open goes on that PR's branch: add the commits,
push, and update the PR's title/body to cover the combined scope. If you had
started a second branch, close its PR and delete the branch. The user has
corrected this twice.

### Verify the PR is still open after every push

Pushing to a feature branch does NOT extend an already-merged PR: follow-up
commits land on a dead branch, show up nowhere, and the user only notices from
GitHub's "Compare & pull request" banner. After every push, check
`git fetch && git log origin/main` (or the PR state via the MCP tool). If it
merged, restart the branch from main and open a new PR.

### Run the regression after every meaningful change

```bash
python run_scenarios.py
```

Run it after every commit-worthy change and fix a break before adding more
code. How the harness works (`run_scenarios.py`, scenarios in
`test_sequences.txt`):

- **Format.** Every `SCENARIO N — title` header needs a BLANK LINE before it
  and a dashes line after it (a header missing the blank line used to be
  swallowed into the previous scenario's prose and never run; the harness now
  cross-checks header lines against what it parsed and refuses to run on a
  mismatch or a duplicate number). Only lines ABOVE a scenario's first
  `Expected:` run: a staged scenario labels intermediate prose `Result:`
  (see 13, 26). A command reaches the command layer AS TYPED in chat: a
  body's `\n` stays two characters (`run_scenarios.chat_text`);
  `FCS_REAL_LINES=1` gives real line breaks, as a multi-line message does.
  Run both after a change to how bodies are read.
- **What it flags.** A crash line (`💥 Unexpected error`, a hook's `💥 ...
  CRASHED`, the harness's own `💥 Uncaught` / `💥 shlex parse error` /
  `💥 ?file`; game text may hold 💥; the `💥 Unexpected error (ref N)` reply
  of `!as crash`, the error log's test hook, excepted) and "Syntax error"
  always; `❌ Runtime error:`,
  `❌ Unexpected error:`, an unknown subcommand ("isn't a valid command"),
  missing arguments ("is missing arguments"), a usage refusal (`❌ Usage:`)
  and stray words ("❌ Unexpected ... — usage:") unless the prose carries
  `HARNESS-ALLOWS-ERRORS`; a false `!assert "<formula>"` (`❌ Assertion
  failed`) and a missed `?? <text>` / `?! <text>` reply check
  (`?? <a> >> <b>`: the texts in that order; `❌ Expectation
  failed`) ALWAYS (only `HARNESS-ALLOWS-ASSERT-FAIL` opts out, for a scenario
  demonstrating a failing assert); a "Syntax error" line unless the prose
  carries `HARNESS-ALLOWS-SYNTAX-ERRORS` (a scenario showing a syntax
  error's wording, 1440); a reply whose first line starts with ❌ but was
  sent past `refuse()` (`💥 Unmarked refusal`, #583) ALWAYS. Before any
  scenario runs, it refuses to start while the code holds a `.send(` of a
  ❌ literal (`unmarked_send_sites`).
- **What it doesn't.** Anything else (the Discord adapter has its own check,
  below). A scenario "passes" with a `❌` reply
  that means the opposite of what it should, so new scenarios check their end
  state with `!assert` (see 597-608) and their reply wording with `??` / `?!`
  lines right after the command (see 633-645).
- **Reading replies.** `python run_scenarios.py --review N ...` prints every
  command's full reply next to the Expected prose; `-v` prints a transcript.
- **Damaged files:** `?file corrupt <path>` (cuts the end off) / `?file
  delete <path>` change a file of the scenario's server folder behind the
  storage layer's back (it rescans its usage), then `!as restart` shows
  what a load does with it (864-866). `?file set <path> <a.b.c> <json>` /
  `?file replace <path> "<old>" "<new>"` write a file in the shape an
  older build left it (868, 874); `?file list [dir]` / `?file show <path>`
  read the folder (1200); `?file copy|move <path> <path>` copy a file
  (a new modification time) or move a file or folder as an operator
  would (1203-1204); `?file write <path> <text>` writes a file (`\n` a
  line break: a `!run` file, a hand-made system file, 1221, 1224), and
  `?file set` reads a number as a list index.
- **Tab completion** is tested in scenarios too: `?tab "<text>"` replies with
  what Tab does at the end of the text (`→ '<line>'` and `candidates: ...`)
  in the scenario's workspace; check it with `??` / `?!` (738-739).
- **Chat messages of several lines:** `?message <text>` (`⏎` a line break)
  is cut into its commands as Discord and the GUI cut one
  (`vtt_commands.message_commands`); run_discord.py types it as one
  message (1715).
- **"Did you mean" offers** (W20): `?pick <name>` answers the last offer
  as a click would (runs the corrected command), `?pick no` drops it
  (1275).
- **Choice menus and action buttons** (#633): `?choose <option>` answers
  the last menu a choose() refusal offered (the command runs again with
  `answer=<option>` added), or presses an `!action list` button;
  `?choose cancel` drops it (1470).
- **Roster boards** (Discord-only in play): `?board list|state
  [reserve=<n>]` prints the messages a `!list` / `!state` autoupdate board
  in the scenario's channel would show now, `[message i/n, <chars>]`
  before each (1238-1240).
- **Isolation.** Each scenario gets its own temp data folder (real storage
  commits) and a temp saves folder; `!as restart` reloads everything from
  disk as a bot restart would.

**The Discord adapter** has its own check: after a change to
`discord_commands.py`, to a surface capability it implements (§3) or to
what a board shows, run

```bash
python run_discord.py
```

It types every scenario into a fake Discord server through the real
adapter and discord.py's own views (about a minute; needs `pip install
discord.py`, connects to nothing): boards on every match compared with a
fresh drawing after each command, random clicks (some too late, some
double), buttons that run out, posts the channel refuses, commands from two
channels at once. A finding comes back with `run_discord.py <number> --seed
<seed>`; `--images` draws image boards (Pillow, slow). It checks no reply
wording. `!as` lines and `?file` / `?pick` / `?choose` lines are played; a
view (`!as view`) becomes the channel's binding. When a fix can't show in a
scenario, make sure this script fails without it.

**The files on disk** have theirs: after a change to `storage.py`,
`match_history.py`, `journal.py`, or to what a match, system, template or
prefab saves, run

```bash
python run_disk.py
```

It plays every scenario on a data folder where some writes, renames and
deletes are refused or cut short, or the process stops at one, then loads
the folder afresh and compares it with memory (about a minute; nothing to
install). Between the scenario's commands it types disk-heavy ones
(templates, prefabs, undo, clones, reruns). A finding comes back with
`run_disk.py <number> --seed <seed>`; `-v` prints every failure. Try a few
seeds: a rare one takes several runs. A new command that writes a file goes
into its `_storage_command` pool.

**Any command at all** has a third: after a change to a command's handler or
usage string, to a rollback, an undo path or a hook's fire site, run

```bash
python run_commands.py
```

It types random commands made from the usage strings (72 boards of 120
commands, about a minute; nothing to install): names that exist, nonsense,
broken formulas, huge numbers, on a crowded board under some random rules,
with FCS_SPATIAL_CHECK=1. After each command: no crash, a ❌ left every
match, system, template and prefab as it was, the state survives JSON,
`!undo command 1` gives back the state before, 8 seconds at most. A finding
comes back with `run_commands.py <board> --seed <seed>`; `--only zone` types
one root's commands, `-v` prints every reply. Try a few seeds. It reaches a
new command by itself through its usage string; a new part of the board goes
into its `BOARD`, a name the engine reserves into `FREE_KEYS` (the keys it
tries in a `[key=value ...]` slot).

### Don't trust your own scenario expected-text

You'll write Expected prose from your mental model and sometimes be wrong (the
user has caught off-by-one round counts more than once). Run the scenarios and
read the actual replies before declaring done; the prose is documentation of
what shipped, so fix the prose when reality differs.

### How many scenarios per PR

The user enforces this (a prior session shipped many PRs with one scenario
each, which under-tested complex features):

- **Simple PR** (one small primitive, one rule): **1-2** scenarios.
- **Complex PR** (a subsystem, several sub-features or interacting knobs):
  **3+**, one per distinct behavior plus a failure/edge case.

Each scenario exercises a DIFFERENT facet, and at least one proves the feature
in REAL USE (a formula/action consuming the new primitive end-to-end), not
just that the setter runs. Follow-up tests for an older feature go right after
that feature's scenarios, renumbering the rest; update the scenario numbers
cited in this file to match.

### ALWAYS smoke-test new features on a multi-tile entity

Multi-tile / footprint entities and their cousins (body parts, riders,
anchored auras, segments) are the single biggest source of interaction bugs:
almost every audit fix traced back to code that assumed a 1×1, anchor-only
entity (anchor-only bounds or occupancy, sight cast from the anchor cell, a
hook or clock that skipped attached parts, a carry that moved the anchor but
not the footprint). **Any new feature is exercised at least once against a
multi-tile entity (`footprint_w`/`footprint_h` > 1, a body part, a rider or a
segment) before it's done** — a throwaway repro or a `-v` transcript is fine.
The questions: does it measure / membership-test by ANY covered cell? Does it
validate the WHOLE swept footprint? Does it carry the whole body on move? Is an
attached part included where it should be, and excluded where it shouldn't?

### Rendering changes need a GUI-vs-ASCII pass (user directive)

Text (`_render_ascii_impl`) and graphics (`_render_scene_impl` →
`sprite_render.SceneRenderer`) are two parallel renderers over the same
predicates, and they drift. After ANY change to what a map shows (a layer, a
visibility rule, a glyph / sprite / colour resolver, the viewport, a new kind
of placement), compare the two paths side by side and run the parity
harnesses (§5 "Audit toolkit") over random boards with multi-tile bodies,
region parts, riders, every facing, team views, hidden layers and viewports.
The intended differences are listed in §7 "Rendering".

### Every bug is in scope; multi-tile is where they cluster

The multi-tile emphasis says where bugs concentrate. Fix any defect you find,
whatever it touches (the shallow-copy undo corruption, for one, had nothing to
do with footprints). Two corollaries the user stated:
- **If a fix's intended behavior is ambiguous, ASK.** A wrong "fix" that
  drifts from intent is worse than a question.
- **If this file's wording was ambiguous about the behavior, amend it** as
  part of the fix.

### Checklists: when you add X, also do Y

Each of these was learned from a shipped bug.

- **A formula function:** add it to `_MATCH_FUNC_NAMES` AND the namespace
  builder (or `_ALLOWED_FUNCS` for a pure helper); classify it in
  `ARG_SAFE_MATCH_FUNCS` (reads / calculates) or `ARG_MUTATING_MATCH_FUNCS`
  (changes state — banned from `$()` args; when unsure, MUTATING). The
  module-load drift guard fails the build if you forget, but decide
  deliberately: a mis-classified mutator lets a player `$(kill(boss))`. Add a
  `$()` scenario: a read-only happy path and a security case proving a mutator
  is rejected and changes nothing (see 541-543). A mutator calls
  `match.surface_log(<log>)` so its hook output reaches chat. A function whose
  cost follows its arguments clips to the map or charges `formula_cell_limit`
  / `formula_loop_limit` / `sight_check_limit`. Loopable → `_LOOPABLE_FUNCS`.
  Exercise every new function: import-time checks prove only registration (a
  nonexistent helper name once hid in a function body). Its docstring is its
  `!help function` entry (`formula.function_reference`: first line the call
  form, then what it does; a wrapper in the namespace sets `__wrapped__`).
  Each documented call form must map onto the code's parameters by
  position and count (#528, `formula.doc_form_problems`, refused at
  import at the end of formula_index.py): a documented name that differs
  from the code's (`eid` for `eid_t`, `dir` for `direction`) is rewritten
  to it when a formula compiles (`formula.DOC_KEYWORDS`, `_DocKeywords`),
  so the form `!help` shows works with keywords too; a name that is
  another of the code's parameters at another place (the order differs),
  a Python keyword, or more arguments than the code takes is refused. A
  wrapper taking `*a, **k` that reads its own positional parameters
  declares them (`formula._declared`: `__positional__`, `__keywords__`),
  as the cone wrappers do; lint (`arity_specs` = `builtin_specs`) and Tab
  read the same names (1512).
  A parameter that names a stored thing (`name`, `path`, `template`,
  `body`, ... : `formula_index._AMBIGUOUS_PARAMS`) is classified in
  `formula_index.NAME_ARGS` (its kind, or None); the import-time drift
  guard refuses one left out (§7.25).
- **A new place that stores formulas** (a field holding a condition, a
  hook, a body): add it to the formula index's slot registry
  (`formula_index.match_slots` / `system_slots` / `walk_data`, or a key
  in `FIELD_MODES`) with a writer that stores through the place's own
  chokepoint (`write_var`, a zone / tile mark, `system_library_write`),
  and a marker for it to scenario 1489, so `!search`, lint, delete
  warnings, rewriting renames and `replace=` read and write it (§7.25).
- **A HOOK_CONTEXT binding:** `_who_arg` handles HOOK_CONTEXT_NAMES by set
  membership, so `entity[<binding>]` works automatically; check the binding is
  actually supplied in the fire site's extras, and add it to
  `formula.HOOK_BINDINGS` for every hook whose fire site passes it (a new
  hook or fire site gets its entry too); the regression under
  `FCS_BINDINGS_CHECK=1` fails on a name the table lacks (§7.25).
- **A gamerule:** schema keys — int rules carry `min` / `max` / `unlimited`
  (-1), str rules with fixed words carry `choices` (enum), formula-valued
  rules carry `"formula": "expression"|"program"`; a limit a server could
  raise high enough to stall the bot carries a ceiling (`"ceiling": True`,
  §3). Read it with the exact registry name (a typo'd `rules.get` returns the
  default forever). Schemas and defaults must be JSON (a system saves an
  overridden rule's schema; an import-time check refuses a `set`).
  Changing a rule mid-game must leave derived state consistent (switching
  `persist_undo_history` off once lost every snapshot already on disk). A
  rule that names an ENGINE var (hp, team, ...) goes in
  `logic.VAR_NAME_RULES` (§7.1; changing it renames that var on units); a
  rule that only SELECTS a var the GM keeps (`turnorder_tiebreak_var`)
  stays out, since changing it must rename nothing. A str rule whose value
  is a comma list of fixed words carries `"word_list"` (each word checked,
  `command_attribution`, `event_log_events`). A dict / list rule: decide whether a
  child system merges it entry by entry (`logic.MERGE_RULES`, §7.16) or
  replaces it whole; read a system's value with `mgr.system_value(s, key)`
  (it walks the inheritance chain), never from `s.settings`.
- **A serialized Match field:** `to_dict` / `from_dict` with deep copies on
  BOTH sides; a runtime-only field goes in `action._rollback_match`'s preserve
  list (`_check_rollback_fields` raises if a field is neither); decide whether
  undo restores it (`_NOT_UNDO_STATE`, `_restore_snapshot`) and whether
  `resize_grid` / `copy_entity` must shift or remap it.
- **A field or var that names another entity by id:** every path that copies
  or moves an entity across a boundary (corpse, clone, transfer/copy,
  transform, template save/spawn, revive) must remap or strip it (§5).
- **A command / subcommand:** an exact `annotate_sub` usage (the stray-word
  check and Tab completion read it; a NEW placeholder name goes in one
  of `completion.py`'s slot tables: `_FREE_SLOTS` for a number, text or
  a new name, `_ENTITY_SLOTS` for a unit, else a case in `_slot_names`
  listed in `_CASE_SLOTS`; the import-time drift guard
  (`completion._slot_drift`) refuses a placeholder no table decides, since
  one completed from the general name pool, L151); the verb table
  (#561: `remove` deletes a thing, `unset` a data key, `clear` empties,
  §7.7); alias spellings in `_SUB_ALIASES`, alias words deeper in the
  command in `_NESTED_ALIASES` (both applied by `_canonical_sub` before
  the access tables read the words, so a table names the canonical
  word); one that makes a thing: its word in `_CREATORS` / `_creating`; a
  last slot that is a formula: `_FORMULA_HEADS`, a sentence: `_SENTENCES`
  (§7.7); player-available reads
  in `READ_ONLY_SUBCOMMANDS[root]` (a two-word read form of a gated
  subcommand in `_READ_ONLY_FORMS`); a host-only READ in `_HOST_READS` (or a
  pause with `pause_affects_hosts` holds it); a read form of an elevated arg
  in `_ELEVATED_READ_FORMS`; anything touching server-wide state or host files
  in `_admin_required` (files via `saves_path`); naming another match →
  `require_target_host`; a raw (un-shlexed) tail → `split_command_args`;
  `int()` on user input wrapped to a clean ❌; an optional slot that takes
  any word refuses a word that doesn't fit; a body-accepting command calls
  `normalize_body_source`; a refusal goes through `refuse(ctx, text)`
  (`logic.Refusal`, a str subclass; ❌ added when missing) or raises
  VTTError (the dispatcher refuses with it): `!batch strict`, `!simulate`,
  journal reruns and the harness read the type, never the text (#583,
  1504). A helper that RETURNS refusal text returns a `Refusal`, and a
  caller that builds on it (`+`, `.format`, `.replace`, a join) wraps the
  result again: a plain str loses the marker. Output gathered from nested
  work (an action's buffered `cmd()` lines, the formula log, a reaction
  exchange's lines) goes out as `logic.Lines`: it may hold ❌ lines and is
  no refusal of the command.
- **A query that names or lists units:** run it through the POV helpers
  (`_query_eid`, `_pov_hides`) so a fogged player can't probe hidden units;
  that includes ids inside arguments (`near:<eid>` matched the visible units
  near a hidden one); re-run the POV leak detector and the existence-oracle
  detector (§5).
- **A read that prints formula text the GM wrote** (a body, hook,
  condition, passive, formula rule): print it through `logic.formula_text`
  (one text) or `_hide_formula_fields` (a dict / list view), so
  formula_text_visibility hides it (§7.14); re-run the formula-text leak
  probe (§5).
- **Anything iterating units and firing hooks:** re-check
  `eid in m.entities` after each hook (§5 "ghost firing").
- **A command whose effect on a match depends on more than that match**
  (its undo history, a file, another match, a runtime queue): add it to
  `_JOURNAL_STATE_ROOTS` / `_JOURNAL_STATE_SUBS`, so the command journal
  stores the state it left instead of a command a replay can't redo; a
  read of a server library journals don't carry goes through a recorded
  read instead (`logic.prefab_read`, §7.16). One that puts a whole match
  back (a restore, a rerun's undo) records it with `_journal_returned`; a
  crash after an approved request, `_journal_catch_up` (1582).
  Anything a match state names (a generated name, an id) comes from the
  match RNG or a saved counter, never `uuid` / the clock, or every replay
  of it diverges (`sched_<n>` came from uuid). Re-run the replay
  differential (§5).
- **A path that places units, zones or corpses in place** (a direct
  `e.x =` is fine, a direct `e.vars[...]` write of a footprint var, a
  zone's `cells` or a corpse record's `x` / `y` is not): mark the
  spatial index (`match._spatial.touch(eid)`, `mp.zone_touch(name)`,
  `mp.corpse_changed(cid)`, §7.1; lay and take corpses with
  `mp.lay_corpse` / `mp.take_corpse`) and run the regression under
  `FCS_SPATIAL_CHECK=1`.
- **A path that changes a unit, tile, zone, fog memory, a reveal or voids
  IN PLACE** (anything but a field assignment on an Entity, `write_var` /
  `remove_var` or `_emit_status_diff`: a direct `e.vars[...]` / `e.status`
  / `e.passives` edit, a write into a dict read from `mp.tiles` or
  `mp.zones`, a corpse edited where it lies): mark the serialization cache
  (`e.mark_changed()`, `mp.tile_touch(x, y)`, `mp.corpse_changed(cid)`,
  `mp.zone_changed(name)`, `mp.runs_changed(kind)`, §7.16 "Serialization
  caches") and run the regression under `FCS_SPATIAL_CHECK=1`, which
  compares every cached piece with a fresh build on every use.
- **A change to server-wide state outside the systems** (a file, the
  template library, a deleted match): call `audit_note(...)` so `!server
  audit` names it.

### Usage strings are authoritative (stray-word check)

The dispatcher refuses positional words past the end of a command's usage
string (`_stray_words_error`): `!ent remove a b` used to remove only `a`. It
refuses a `key=value` word no fitting form takes too (`_unknown_option`, pass
64: 200 forms dropped it), so an option a handler reads must stand in its
usage; a word in a required slot, free text or a formula slot is a value, and
a form with `key=value` / `<field>=<value>` takes any. Usage
grammar: `<x>` one word, `[...]` optional, `|` alternatives (an alternative LED
by a literal word applies only when that word is typed), `...` / `<x ...>` any
number more, `key=<v>` / `[key=value ...]` options (left to the handler). Inside a
`<a ... | b ...>` group, an alternative's first word followed by `<...>` is
its literal action (Tab completion reads `when` in `!system status <... |
when <system> ...>` as the word, though `when` also names a slot). A
wrong usage string refuses a valid command; the regression catches most. A
bare `|` stands only between whole `!...` forms: alternatives go inside `<...>`
or `[...]`, and one of several words is a group of its own (`<<text ...> |
->`; `<text ...|->` takes one word).

### Commit messages: dense, factual, no fluff

Match the existing messages on main: why the change was made, the mechanism,
known trade-offs. No "Closes #N", emoji or marketing language.

### MCP tools reconnect

`mcp__github__*` tools drop and reconnect often. After a notice that they're
back, load the schema with `ToolSearch` before calling
(`mcp__github__create_pull_request` / `update_pull_request` are the usual two).

---

## 3. Codebase map

### Files (with role)

- **`logic.py`**: the domain model — `Entity`, `Map`, `Match`,
  `MatchManager`, `Workspaces`, `Passive`, `ClampSpec`, `SpecialTileTemplate`,
  `FormulaFunction`, `GameSystem`, the store helpers (`_own_value`,
  `check_store_path`, `checked_unit_vars`, ...) and the template helpers.
  **`RULES_REGISTRY`** at the top is the single source of truth for every
  gamerule; its `desc` strings are the detailed documentation of each rule
  (searchable in play with `!help find <words>`), so this file names rules
  without repeating them. **`HOOK_NAMES`** is the registered event surface.
- **`formula.py`**: the sandboxed expression/program language (§4) and every
  formula function. `_MATCH_FUNC_NAMES` (match-bound) / `_ALLOWED_FUNCS` (pure)
  / `_LOOPABLE_FUNCS` / `ARG_SAFE_MATCH_FUNCS` / `ARG_MUTATING_MATCH_FUNCS`.
- **`vtt_commands.py`**: the command surface. `CommandRegistry` (every
  `!command` is a `@registry.command` handler; `annotate_sub` documents
  subcommands), the dispatcher and access gate, and the shared command-line
  splitter (`split_command_line` / `split_command_args`) every surface uses.
- **`action.py`**: actions — `Action`, `discover_actions`, the runtime
  bindings (`SourceProxy` / `ArgsProxy` / `Coord`), `run_action` (the
  transactional runner), `_rollback_match` (restores a match in place; also
  used by spawns, `!batch strict` and storage rollback), `_BufferCtx` +
  `_sync_dispatch` (the sync formula engine dispatching async commands).
- **`match_history.py`**: undo snapshots (round / turn / command / manual).
  `Snapshot.state` is `Match.to_dict(include_history=False)`, read lazily
  from disk once persisted; a turn or command autosave is stored as a diff
  against the autosave before it (§7.16 "Undo").
- **`storage.py`**: the data folder on disk (§3 "Persistence").
- **`journal.py`**: the per-match command journal (segments, entries, the
  state hash, the export bundle); recorded from `CommandRegistry._run`,
  replayed by `!match replay` (§7.16).
- **`prefab.py`**: prefabs (§7.19): `capture_prefab`, `check_prefab`, the
  `Turn` rotation / mirroring, `stamp_prefab` and its id / link remapping.
- **`reactions.py`**: the reaction exchange (#36, §7.23): `begin` (a
  typed action's prepare and before window), `open_window` / `available`
  (eligibility), `react_pick` / `react_pass` / `react_skip`, `resolve`
  (before halves, re-read, body, after window, after halves),
  `IncomingProxy`, `reactions_used`, `settle_expiry`.
- **`damage.py`**: the damage pipeline (#25, §7.24): `run_packet`
  (steps in two phases, pool totals, writes, statuses that break, the
  line, the log entry, records, body-part shares, hooks, forecast), the
  step libraries' order helpers, `ComponentProxy`, the `step_` helpers.
- **`formula_index.py`**: the formula index (#568, §7.25,
  `docs/formula_index_design.md`): the slot registry (every place a
  formula, macro, alias or table text is stored), the analysis
  (`analyze`: calls, var references, names in known argument positions
  through `NAME_ARGS`, names followed through locals, lists and `!func`
  parameters), the queries (`find`, `data_matches`), the rewrites
  (`plan_rename`, `plan_var_rename`, `plan_replace`, `apply_plan`) and
  the lints (`lint_slot`, `arity_specs`, `var_typo_findings`).
- **`completion.py`**: Tab completion for a typed line, shared by gui.py and
  cli.py (readline). It walks the typed words through the command's usage
  strings (`_usage_tails` / `_usage_tokens`, the stray-word check's
  tokenizer) and offers the literal words, `key=` options and names a
  placeholder takes (`_slot_names`: unit ids filtered by the channel's POV,
  templates, rules, var paths one segment at a time, ...). Read-only.
- **`sprite_render.py`**: the surface-agnostic Pillow renderer
  (`SpriteLoader`, `SceneRenderer`, `render_scene_png`, `fit_cell_size`).
- **Surfaces:** `bot.py` + `discord_commands.py` (Discord: per-server
  routing, approval / resume buttons, auto-update boards, image posts),
  `cli.py` (REPL), `gui.py` (tkinter canvas over the scene model),
    `run_scenarios.py` (the harness), `run_discord.py` (the scenarios through
  the Discord adapter on a fake server, §2), `run_disk.py` (the scenarios on
  a failing disk, §2), `run_commands.py` (random commands from the usage
  strings, §2). All of them are live code that features touch.
- **Surface capabilities are optional ctx attributes**, read with
  `getattr`, so the engine stays surface-agnostic and the harness exercises
  the fallback: `supports_color`, `viewport_capable`, `message_limit`,
  `auto_approve`, `post_scene_image`, `show_scene_view`, `set_autoupdate`,
  `set_roster_autoupdate`, `offer_resume`, `offer_confirm`, `prompt_choice`,
  `offer_choice` / `offer_actions` (#633),
  `retire_server_boards`, `post_to_channel` (a post to another channel of
  the server: a reaction window, §7.23). The Discord adapter also routes `!<alias>`
  through `on_command_error`, never pings (`AllowedMentions.none()`),
  splits long replies fence-aware (`vtt_commands.split_message`, at
  `MESSAGE_LIMIT`), and retires a board whose channel was unbound. A button click is answered first
  (`_ack_click`, D12: Discord refuses an answer after 3 s, and a click
  that waited behind another command used to drop its request); only then
  does it touch the queue, and a refused answer leaves everything as it
  was with one console line. A post the channel refuses (Missing
  Permissions) is no crash (`DiscordCtxWrapper._post`, D11): the command
  keeps its effect and the console names the channel once. Every post goes
  through it or falls back on it (boards, approval and resume requests, the adapter's own
  notices, `_notice`). The boards follow the matches: `_refresh_boards`
  redraws those of the command's match, of every other match the last
  commits changed (`mgr.matches_to_redraw`, filled by `persist_workspace`
  while a board is up) and of a match whose rules changed, and a board
  whose match is gone says so. A pan redraws every map of the channel (a
  map board and a state board share the camera), a board turned on again
  replaces the old one, and a click on a former board never takes the live
  one's place (`_BoardView._is_board`). A click that changes state outside a command
  (a held command's Cancel) runs under `vtt_commands.holding_click_change`
  (the lock, the journal, the commit). A menu can outlive an idle unload,
  so its click acts on `_live_mgr(mgr)`, the server's manager now. A
  question's buttons take one answer (`_first_answer`; a choice menu's
  `_claim`, which gives the menu back when the click came too late): a
  double click ran an undo or an action twice.
- **`test_sequences.txt`**: the scenarios (§2).
- **`docs/audit_history.md`**: the narratives of audit passes 2-76 — what was
  swept, verified clean, measured. Read the relevant passes before auditing
  an area again.
- **`docs/multi_map_design.md`**: the agreed design for multiple maps per
  match and nested maps (step 1 and 2a-2d built; §8).
- **`docs/zones_prefabs_design.md`**: the agreed design for zone
  definitions / tags and prefabs (#31; built, §7.12 and §7.19).
- **`docs/damage_reactions_design.md`**: the design of reactions (#36,
  agreed, built but for its §13 list, §7.23) and the damage pipeline (#25,
  agreed in §10, built, §7.24; §10.9 the choices made while building),
  which meet at `incoming`. Read it whole before touching
  either.
- **`docs/formula_index_design.md`**: the agreed design for the formula
  index (#568) and what builds on it (`!search`, delete warnings,
  rewriting renames, `!var rename`, the lints, #370 / #613 / #273), with
  its known limitations (§11 there); PR 1 of 3 built (§7.25).
- **`docs/team_turns_design.md`**: the agreed design for team turns
  (#143, with #262; built, §7.3 "Team turns"); its §11 variants are idea
  #631.
- **`docs/height_design.md`**: the agreed design for heights and 3D space
  (#37): an optional rule, continuous heights over the square grid
  (absolute z and a derived altitude), metric lengths, 3D rays, spheres
  and step heights. Not built and not scheduled: the user picks when;
  read it whole before starting.
- **`docs/tags_design.md`**: the agreed design for widening tags (#260):
  one filter rule, unit / corpse / container / team / map / library tags,
  the vocabulary (built, §7.20).
- **`docs/feature_ideas.md`**: the open, numbered feature-idea list the user
  picks from by number (shipped / struck items listed at its top). Check it
  before proposing a feature. When a feature ships in full (everything its
  entry asks for or assumes), add its number to "Shipped" and DELETE its
  entry in the same PR (user directive); a partly shipped one keeps its
  entry, trimmed to what is still open.
- **`docs/combat_systems_fit.md`**: three tabletop combat systems the user's
  group wrote (Solis, FCS1, NCS), what the bot can't do for them and what
  costs needless work; the background of ideas #200-#255.
- **`docs/building_a_game_system.md`**: how to build a full game system on
  the bot (generating it from code, data shapes, one attack pipeline,
  statuses and time, the engine timing a system works around, testing),
  from building, playing and auditing the Solis port. Read it before
  writing or auditing a system.

### The cross-cutting chokepoints (memorize these)

| Chokepoint | What flows through | What hooks in |
|---|---|---|
| `Entity.write_var` / `remove_var` | every var write / delete | store checks (vitals, reserved paths, footprint fit, partial-template markers), clamps, partial-template change tracking, var hooks (`on_var_*`), death checks (at the end of the outermost write: its unit, then every unit its hooks wrote) |
| `Match._emit_status_diff` | every status change | status hooks (`on_status_*`), death check |
| `CommandRegistry.run` → `_run_top` / `_run` | every typed `!command` | command lock, alias resolution, access / admin gate, pause, inline `$()`, undo snapshot, formula log sink, `CURRENT_WORKSPACE`, watcher poll, storage commit, `!system undo` step + `!server audit` entry (`_record_server_changes`), command journal (`_journal_command`, `_journal_before` / `_after`) |
| `dispatch_no_snapshot` | batch / run / macro / foreach lines, action `cmd()` | admin check, inline `$()`, `!assert` stop sentinel, no gate (reached only from an already-gated command) |
| `action.run_action` | every action | pre-state for rollback, `_action_depth`, choice replay, on_action_used / failed / on_target |
| `Match.summon_entity` / `Entity.spawn` | every dynamic creation | id minting, placement, `default_entity_vars`, `checked_unit_vars`, on_entity_spawned, summon budget |
| `Entity.remove` | every removal | part subtree, riders, auras, schedules, turn pointer (`turn_vacated`), on_entity_despawned |
| `Match._process_death` | every death | on_death, corpse vs delete, part death routing, turn rebuild, a map vehicle's occupants (`_map_vehicle_died`) |
| `Match.fire_entity_moved` | every completed move | part / aura / rider re-stamp, snake resettle, fog memory, on_map_vehicle_moved |
| `Match.surface_log` | log lines from formula-driven changes | the action buffer or the command's `FORMULA_LOG_SINK` |
| `Storage.commit` | after every top-level command | disk mirror, limits, autosave / old-template cuts, rollback |

Add cross-cutting features at these points, not at the call sites.

### Server workspaces (each Discord server is separate)

ONE bot process serves every Discord server it's in, and each server has its
own WORKSPACE: a `MatchManager` holding that server's GameSystems (rules,
`command_access`, default vars / passives / clamps, system aliases), matches,
channel pointers, saves folder and command lock. `logic.Workspaces` maps a
guild id to its manager, creating it (with a fresh `default` system built from
RULES_REGISTRY) on the server's first command (loading it from its data folder when it has
one, §3 "Startup and lazy servers"). The Discord adapter
(`discord_commands.wire_commands(bot, workspaces)`) routes every command,
alias, button click and board refresh by the guild the message came from, so
a match id, system name or save name only means something inside its own
server, and nothing can name another server's data. The CLI / GUI / harness
use the `local` workspace (`logic.LOCAL_WORKSPACE`); the CLI and the harness
switch workspaces with `!as server <key>` (scenarios 698-700).
- **DMs are refused** (`DM_REFUSAL`: make a one-person server instead) — a
  DM has no server to hold a workspace. An unknown `!word` in a DM is ignored.
- **Server-wide commands need a server administrator** — `!system` edits,
  `!defvar`/`!defpassive`/`!gclamp` edits, `!log format`, `!store`, `!run`,
  `!history export/import`, `!server wipe` (`vtt_commands._admin_required` + `ctx_is_admin`; Discord =
  the guild Administrator permission, CLI/GUI = always). They change state
  shared by every match of the server, and anyone can create and host a
  match, so a match host isn't enough. Checked in BOTH `CommandRegistry.run`
  and `dispatch_no_snapshot` (so batch/macro/foreach/`!run` lines and action
  `cmd()` can't wrap them), rejected outright (never queued), not overridable
  by `!host access` / `command_access`, and it skips the per-match gate once
  passed. Action bodies can't run them at all (`_BufferCtx` carries no admin
  flag — default-deny).
- **Role capabilities** (#190, user design; 1026-1029): `MatchManager.
  role_perms` (capability -> Discord role ids, saved in workspace.json,
  kept across `!server wipe`, its undo and `!store load`) gives a role's
  members one of the fixed `logic.CAPABILITIES` (user call, "for now"):
  `systems`, `templates`, `prefabs`, `host`, `gm`, `files`, `server`.
  `!server perms [list] | grant | revoke <capability> <role>` (edits
  administrator-only, recorded with `audit_note`, outside `!system
  undo`; anyone lists). A server administrator holds every one (so is a
  host of every match). `_capability_needed` maps each server-wide
  invocation to `admin` (only administrators: `!server audit / errors /
  perms` edits) or the capability whose holders may run it too, checked
  by `_caller_may` at both admin checks. `logic.caller_capabilities(ctx)`:
  all for an administrator, a fixed `capabilities` list when the context
  carries one (a held command, a journal replay's `auth[2]`, an action's
  `_BufferCtx`, which keeps only `MATCH_CAPABILITIES`), else from
  `ctx.role_ids` (Discord: the member's roles; CLI / harness `!as player
  <name> roles=a,b`). A journal entry also records the caller's role ids
  (`roles`), so a replay judges per-role access overrides as the caller
  met them. A held command runs at `!match resume` with its holder's
  authority as it is THEN (user call, G8): the surface's async
  `member_authority(user_id)` gives (administrator, role ids) now
  (Discord: the member, fetched if uncached; (False, ()) once they left;
  None when Discord can't say, and the authority recorded at the hold
  applies), and the capabilities follow the role map as it stands; the
  harness answers from the roles `!as player <name> roles=` last gave
  that name (1033). `files` covers `!store save`, `!run` and the
  exports; `!store load` replaces every match and system, so it needs
  `server` (user call, 1033). `templates` / `prefabs`: save without hosting and
  edit anyone's entries (`_template_may_save`, `_template_saver_ok`, a
  forced partial rename / delete), and read the library as a host
  outside a team view. `host`: once any role holds it, only its holders
  and administrators create matches (`_require_match_creator`: `!match
  new` / `clone`). `gm`: a host of every match (`caller_hosts`, behind
  `_acts_as_host`, the gate, `require_target_host`, the Discord buttons),
  never its owner; what a `gm` writes records no player author.
  Roles are kept by id: Discord's `resolve_role` takes a mention, id or
  name (`@everyone` too), `role_name` shows the current name (None =
  deleted; dropped at the next grant / revoke); a grant / revoke takes
  several roles, one per word, and the CLI's roles are single words.
  `!match replay` builds a match, so it passes `_require_match_creator`
  too (1031).
- **Commands that NAME another match** (`!match use/bind/rename/delete <id>`,
  `!ent copy/transfer <id> <dest>`) need host (delete: owner) of THAT match
  (`require_target_host`) — the access gate only checks the CHANNEL's match,
  and one server can run several matches with different hosts.
- **Bot owner.** `Workspaces.owner_ids` is read at startup from Discord
  (`bot.application_info()`: the application's owner, or its team's members);
  `ctx_is_bot_owner` (Discord sets `is_bot_owner`; CLI/GUI = always; default-
  deny elsewhere). Owner-only commands live under `!owner` (`!owner servers`
  lists every workspace, `!owner errors` the crash log, §7.16); `!whoami`
  shows the badge. Owner is NOT admin of
  every server: server-wide commands still need that server's Administrator.
- **System rules on load:** a system saved by an older build may name a
  gamerule that no longer exists — `GameSystem.from_dict` drops it with a
  console note; a parent link to a missing system or one closing a loop is
  dropped too (`MatchManager.check_system_links`). A gamerule the save lacks needs nothing: systems store only
  overrides, so it reads the RULES_REGISTRY default.
- `!system default server|channel` (the old `global` scope and the per-server
  default map are gone — a workspace is one server). `!match` / `!match list`
  are player-available: they list only this server's matches.
- STILL SHARED across servers: the process and its event loop. A slow command
  in one server delays every server, so anything whose cost follows a user's
  numbers needs a budget. The limit rules a server could raise high enough to
  stall everyone carry a CEILING (schema `"max"` + `"ceiling": True`; the bot
  owner changes it with `!owner ceiling`, kept in `logic.RULE_CEILINGS` and
  bot_settings.json; `_build_rules_dict` clamps values above it). Sight lines
  and area builders are CLIPPED to the map before they are walked
  (`Match._line_span`, `formula._clip_range` / `_bresenham_on_map`), so their
  cost follows the map, not the arguments. A NEW limit rule a server can set
  needs a ceiling; a NEW function whose cost follows its arguments needs
  clipping or a budget.

### Persistence: the data folder (storage.py)

Everything persists to `data/` (`storage.DATA_DIR_DEFAULT`, git-ignored),
one folder per server (`local` for the CLI / GUI):
`workspace.json` (channel pointers, default system, per-channel defaults),
`systems.json`, `system_history.json` (`!system undo` steps), `audit.json`
(`!server audit`), `matches/<id>.json`, `matches/<id>/history/`
(`index.json` + one `<sequence>.json` per undo snapshot),
`matches/<id>/journal/` (per segment `<n>.json` = its starting state and
`<n>.jsonl` = its entries, appended to; `Storage.write_journals` after each
commit, `_truncate_journal` on a rollback), `saves/`, `sprites/`, `templates/`
(entity and partial templates in folders, outside commits; `templates/.trash/`
= their replaced / edited / deleted versions, 24 h, under the folder each
was in; §7.17 "Folders"), `prefabs/` (the prefabs, the same way, with their
own `.trash/`, §7.19), `backups/` (a dated copy of
systems.json, workspace.json, system_history.json and audit.json, written
by each commit that changes one, `<stem>.<unix ms>.json`; kept for the
owner limits `server_backup_days` (7) and `server_backup_count` (200 per
file), pruned after each copy and hourly), `corrupt/`;
plus `data/bot_settings.json` (owner limits + rule ceilings), `data/errors.json`
(the crash log, §7.16) and
`data/.trash/` (wiped data, 24 h). Mechanics:
- **Commit after every top-level command** (`vtt_commands.persist_workspace`,
  called from `CommandRegistry.run` inside the command lock, also after a
  Discord pan click). `Storage.commit(mgr)` serializes every match and the
  workspace / systems and rewrites only files whose text changed (compared
  with `_written`, the text last written); removed matches / snapshots are
  deleted. Each file is atomic (temp + rename); no journal (user-accepted:
  a crash can leave two files of one command a command apart). New files
  are written before old ones are deleted (`_apply_plan`), systems.json
  first (a system that leaves, by a rename or an undone one, stays in it
  until the match files that named it are written:
  `_with_leaving_systems`), workspace.json after the matches, the history indexes last, so a
  stop between leaves extra files, never a match without its system (which
  locks the server), a channel showing a match that isn't there, or an index
  naming missing snapshots. A snapshot whose file is missing or
  unreadable leaves its history with a console note (at load, in a commit,
  across the `persist_undo_history` switch; `MatchHistory.discard`) instead
  of failing every commit; `commit_all` saves each server on its own.
- **A disk that refuses or a stop halfway** (pass 61): a commit that fails
  partway marks the files it was writing (`Storage._unsure`), which the
  next commit writes again even when their text looks unchanged; a file
  that can't be deleted is tried again (`_undeleted`, `_retry_removals`),
  since a removed match's file would bring the match back; a journal
  append cut short makes its segment be written anew before anything is
  appended (`Journal.torn`, also found at load: the torn entry alone is
  lost); a template write puts the new file in place before the old one
  leaves (the trash gets a copy); a load deletes half-written temp files
  (`_sweep_temp`; the trash's and those beside the server folders at
  startup, `_sweep_root`), and one the disk won't delete now goes with the
  next save (`logic.STRAY_TEMP_FILES`). A snapshot's file names its own
  base first, and a load believes it over the index
  (`Snapshot.follow_file`): a merge on prune rewrites the file before the
  index, and a stop between applied the merged diff to the wrong base
  (1581). A file that isn't there at load is recorded as unwritten
  (`_remember`), so the next save writes it (1582). `!match rerun` and
  `!match remove` are refused when the trash can't take the copy. The journal files follow the Journal OBJECT
  (`_jfiles`) and a snapshot without a `path` is always written, so a
  match taking over an id (a rerun, removed and made again in one
  command) keeps none of the other's files (1575). A crash reply names no
  host path (an OSError reads as its `strerror`).
- **Match files and snapshot files leave out `rules`** (`_disk_state`): it
  was 87% of an empty match file and is rebuilt from the system on every load
  / restore. A snapshot read back from disk therefore has no `rules`; the
  snapshot diff only compares rules when both sides have them.
- **Lazy history:** `Snapshot.state` is a property; a persisted snapshot
  drops its state from memory after the commit (`release_state`) and reads
  `path` on first use. `MatchHistory.index()` / `from_index()` are the disk
  shape. `persist_undo_history` (rule, default on) = history files written;
  off = memory only, files deleted (the commit that drops them first reads
  each released snapshot's state back into memory).
- **Limits** (`Storage._over_limit`): per server (default 1000 MB, the whole
  server folder) and global (20 GB, everything incl. trash), owner-set with
  `!owner limit`. A commit that GROWS past a limit first cuts the server's
  old template versions (`templates/.trash`), then each match's older
  command journal segment (a journal with one segment rolls over first: a
  new segment from the state now, the old one dropped), then its oldest
  autosaves (never manual saves) from matches with
  `storage_trim_autosaves` on (now OR at the last commit, so turning it off
  works over the limit); if that can't make room, `Storage.rollback` puts
  the server back to what's on disk — matches in place via
  `action._rollback_match`, history from the index — and the user is warned.
  A commit that doesn't grow is always allowed. The usage counter follows
  the disk: a commit adds its own files' delta, `write_journals` the
  journal bytes it writes or deletes (the limit check counts both).
  `!store save` / `!history
  export` check room first (`check_room`) and are refused if over.
  `!server storage` lists the server's use by part, largest first
  (`Storage.server_breakdown`: each match and its undo history, templates,
  old template versions, saves, sprites, corrupt files, workspace / systems).
- **Startup and lazy servers** (#197, 1070-1071):
  `storage.open_workspaces()` (bot.py, cli.py, gui.py) reads no server
  (`Storage.open`: crash log, trash purge, usage counters). A server's
  folder loads on its first use (`Workspaces.load` / `get` ->
  `Storage.load_on_demand`; `find` loads one only when its folder exists,
  for the Discord alias lookup; `peek` never loads); a file that fails to
  load moves to `corrupt/` with a console note and the rest loads;
  unknown gamerules in systems are dropped. `Workspaces.items()` lists the
  LOADED servers only (`!owner servers` adds the ones on disk as "not
  loaded"). `persist_workspace` runs `Workspaces.sweep_idle` at most
  hourly: a server unused for the owner limit `server_idle_unload_hours`
  (12, 0 = never) is written (`commit_all_one`; a locked one writes
  nothing) and dropped (`unload`), unless `unload_blocker` names a reason:
  a command running on it, an approval request waiting (runtime-only;
  expired ones are dropped first, L53), a
  surface guard (`Workspaces.unload_guards`, each returning its reason:
  Discord keeps a server with a live auto-update board, the GUI the local
  workspace it holds). A server whose write fails stays loaded, the
  error goes to the crash log once and the sweep goes on (W11: it raised
  out of another server's command). `!as idle <hours>` (CLI / harness) moves every
  loaded server's last use back and sweeps. `!as restart` loads again the
  servers that were loaded. Data of servers the bot left is kept. On
  shutdown `commit_all` writes the loaded servers once more.
- **Lost systems** (`Storage._settle_lost_systems`): a match whose system
  didn't load (systems.json unreadable or gone) keeps its system name and
  units untouched. If every such match's file carries a copy of its
  system chain (the `system_load_failure` rule `match_backup`: `_match_text`
  adds `system_backup` to the file), the load rebuilds those systems from
  them (the newest file wins a name, default pointers restored); otherwise
  the server is LOCKED (`MatchManager.recovery`, runtime): every command
  but `!server recover`, `!server backups`, `!help` and `!as` is refused
  (`_runs_while_locked`), and nothing is saved (commit, journals,
  commit_all), so the files on disk stay what a recovery works from.
  `!server recover` (admin) shows the reason, the matches and the options:
  `backup <n>` restores a dated systems.json copy, `accept [confirm]`
  moves the uncovered matches to the default system; both rebuild what the
  match backups cover; the journal of each match a recovery moves records
  its new chain as a `systems` entry, and a replayed `state` entry takes
  its stored system when the replay has it (J18, 1142). After a lock or rebuild the next commit rewrites
  systems.json and workspace.json (864-865). Without a systems.json that
  loaded, `default` is the registry's stand-in (most servers customize
  it), so its matches count as lost too and aren't renamed at load; a
  match backup replaces the stand-in (869).
- **Saved data from older builds loads** (`LEGACY_IDS_OK`, set while
  saved units are read): legacy ids, a clamp bound that is neither a
  number nor a var path (dropped with a console note, the clamp too when
  no bound is left), a var under a now-reserved name (`map`) in a
  template file (`legacy_template_fixes`) or on a match's unit or corpse
  (at match load), moved to `<name>_old` with a console note, a numeric
  team (read as text at match load, corpses too). A refusal added for new input must
  not move old files to `corrupt/` (868). What a load changes reaches the
  command journals: a template it fixed as a `template` entry, a match
  whose loaded state differs from its journal's last hash as a `state`
  entry (`(loaded from disk)`, `Storage._journal_load_changes`), and one
  whose systems are others than its journal's last (a wipe undone after
  its system was edited, 1621) as a `systems` entry, so a replay goes on
  from what the server holds.
- **Backups** (`!server backups [file] | restore <n>`, admin): each file's
  copies numbered on their own, newest first; `restore <n>` puts
  systems.json copy n back through `_restore_systems` (refused if a match's
  system isn't in it), an ordinary `!system undo` step (863); a copy equal
  to the systems now is refused, and the listing marks such copies (874).
  The two logs (system_history.json, audit.json) keep only their newest
  owner limit `server_backup_log_count` (3) copies: they grow with every
  edit and are copied whole. The other
  files' copies are for an operator to copy back by hand. A commit over the
  limit cuts the oldest copies after old template versions, keeping each
  file's newest unless this commit writes a new one.
- **Server name file:** each Discord server's folder (named by its
  numeric id) holds `0 server - <name>.txt` (`storage.server_label_file`:
  characters no file system takes become `_`), whose first lines give the
  server's name and id (the name cut to `SERVER_LABEL_NAME_BYTES`
  encoded bytes, W12, 1237; a name is recorded once tried, so a failing
  write warns once). The server's trash folder (`data/.trash/<key>/`)
  gets the same file (`_write_label`: at a wipe and with every label
  write, W13; its readers skip names that aren't a stamp).
  `Storage.label_server` writes it at bot startup
  for every server with a folder (`_label_servers`, an on_ready listener
  in discord_commands.py) and after a commit whose `mgr.guild_name`
  differs from the name last written (a new server's first save, a rename
  seen since startup); a new name replaces the old file. Loads ignore it,
  wipes leave it, `local` has none; `!owner servers` / `!owner storage`
  read it (`label_on_disk`) for a server not in memory. `!as servername
  <name>` (CLI / harness) plays the startup step; the harness's `?file
  list [dir]` / `?file show <path>` read the folder (1200-1201).
- **A replaced manager doesn't save:** `persist_workspace` skips a manager
  its workspace no longer holds (after `!as restart`, the old one's state
  would overwrite what was loaded).
- **cli.py / gui.py persist only when asked (user call).** They read
  `local_settings.json` beside the code (`storage.load_local_settings`;
  created on first start with `"match_persistence": false` and a `_comment`
  list explaining it — JSON has no comments; git-ignored; the key was
  `persistence` until templates shipped, an old file's key still works with
  a rename warning). One switch for both.
  Off = `open_workspaces(persist=False)`: `Storage.persist` False makes
  load_all load no match / system / workspace data and every commit a
  no-op, so each session starts empty; whatever is in data/local is IGNORED
  AND LEFT ON DISK (turning it back on loads it). Entity TEMPLATES ignore
  the switch (user call): always written as saved and loaded at start.
  Manual saves still go to data/local/saves and data/local/sprites is still
  searched. `!server wipe` is refused
  (`NO_PERSIST_WIPE`: it would act on the ignored disk state); `!as restart`
  gives an empty session. A startup warning (`local_persistence_note`) is
  printed by both and shown in the GUI log. The Discord bot always persists;
  the harness uses its own temp Storage (persist on).
- **`!server wipe matches|all`** (admin; refused inside batch / macro / alias
  / action / `!again`: `_SERVER_TYPED_ONLY`): prints a phrase, accepted from the
  same admin in the same channel within 2 minutes (case / spaces ignored);
  `Storage.move_to_trash` (a move the disk refuses puts back what was moved:
  nothing wiped, and an undo refused partway leaves the data in the trash;
  an undo moves systems.json back first); channels then point at no match and Discord boards
  are retired (`retire_server_boards`). `!server wipe undo` restores the
  newest trash entry within 24 h, refused while anything made since exists
  (`_wipe_blockers` lists it, prefabs and any change of `default` included)
  or, for a matches-only wipe, a system its matches need is gone
  (`_wipe_lost_systems`; 1616). `!server storage` shows use vs limit.
- **Tests:** the scenario harness gives every scenario its own temp data
  folder, so every command runs through the real commit / rollback; `!as
  restart` (CLI / harness, `storage.reload_workspaces`) reloads everything
  from disk as a bot restart would — use it to prove something persists.
- Undo history disk growth is a tracked concern (§8 "Deferred").

### Disk access is confined to the server's saves folder

Every command that reads or writes a host file — `!store save/load`, `!run`,
`!history export/import` — goes through `vtt_commands.saves_path(name, mgr,
write=)`, which resolves plain relative names (subfolders allowed) inside the
workspace's folder (`server_saves_dir`: with storage `data/<guild id>/saves/`;
without it `SAVES_DIR` for `local` and `SAVES_DIR/servers/<guild id>/` for a
Discord server, so one server's `!store load` can't read another's files)
and refuses `..`, absolute paths,
drive letters and anything whose realpath (symlinks included) leaves the
folder. Replies show `saves/<name>`, never the host's absolute path. Before
this, `!run 1bot_token.txt` echoed the bot token back line by line ("Unknown
command `<token>`") to ANY user, and `!store save` could overwrite any file.
`saves/` is git-ignored. The scenario harness points `SAVES_DIR` at a temp
folder for the run (never touch a real campaign folder). If you add a new
file-touching command, use `saves_path` AND list it in `_admin_required`.

---

---

## 4. The formula sandbox — what you can and can't do

**Allowed AST nodes** (`_ALLOWED_NODES`): Module, Expression, Expr, Assign,
If, Pass, For, Tuple, BinOp, UnaryOp, BoolOp, IfExp, Compare, Call, keyword,
Attribute, Dict, List, Name, Constant, Load, Store, arithmetic and comparison
operators (incl. In/NotIn), And, Or, NamedExpr; Break / Continue only inside a `for`
body; Lambda only as the function argument of `map_with` / `filter_with` /
`sort_by` (`_HOF_FUNCS`: one plain parameter, an expression body validated
like any formula, never assignable or storable). **Banned:** Lambda
anywhere else, While, comprehensions, Import, Try, With, class/function
defs, chained Assign (`a = b = 1`), slices. A
Call's function must be a bare Name.

**Sugar** (bundle A, user design; `formula._SugarTransformer`, run at the
end of `_refuse_engine_names`, so every parse path and every check sees
the core forms; the engine's helper names are `_ENGINE_HELPER_NAMES`):
- `T op= V` (#349) becomes `T = T op V` for every assignable target (a
  local, `entity[x].path`, `match.path`, an action binding's attribute);
  an `entity[...]` index that isn't a name or a constant is bound once
  to the engine temp `__aug` (`:=`), so `entity[pick(u)].hp -= 5` hits
  one unit. A var the unit lacks is refused, as any read is (user call).
- `x[i]` / `d['key']` (#351) becomes `__index(x, i)`: a list index
  (negative from the end), a dict key, a character, a `Coord`'s x / y; a
  miss is refused naming it (user call; `get(x, k, default)` is the soft
  read); a slice is refused. A key after it reads the dict the index gave
  (`match.cards[card].cost`, `entity[self].bag[0].name`; 1736).
- `T[i].n = v`, `T[i] += v` (user call, 1745-1746) write there
  (`_indexed_target`: the place before the first index, and the steps
  after it). Into a var, a match var or a binding's data, `T = __at([i,
  'n'], v)`: the writer (`_place_write`) puts dict keys onto the path
  (`match.cards[c].cost = 3` writes `cards.<c>.cost`, so var hooks, clamps
  and template tracking see that path) and writes a list whole with its
  item replaced. Into a local, `xs = __put(xs, [i], v)`: a changed copy,
  so another name for the list keeps the old one. On a binding
  (`this_action['charges'] -= 1`, `components[0].amount = 5`),
  `__bind_put`: the write by attribute. An index past the end is refused;
  one worked out in place (`xs[roll('1d3')] += 1`) is worked out once
  (`_AUG_TMPS`).
- f"..." (#352) becomes `__fstr(...)` with `__fval(value, spec)` per
  field: the spec is fmt()'s `_FMT_SPEC` (alignment, sign, width up to 3
  digits, precision up to 2, a type; user call: number and alignment
  only), checked at compile; `!r` / `!a` / `=` and a computed spec are
  refused; the text is held to formula_size_limit.
- `return [value]` (#324) becomes `__return(value)`, which raises
  `_ReturnSignal` (a BaseException) to where the program runs:
  `eval_program` (its result; the trailing expression is skipped,
  `locals_out` still filled) and a `!func` call (its value). In action
  mode (actions, reaction halves, damage steps) a bare `return` ends it
  as a success, `return <value>` too with a ⚠️ that the value isn't used
  (`FormulaEngine._returned`), and `return fail` is rewritten to
  `fail()` (user call: the return-shaped fail, rolled back). In an
  expression `return` can't parse; the refusal says it belongs in a
  program (`_RETURN_IN_EXPRESSION`, also for `$()` and a watcher
  condition).
- Unpacking (#350): `a, b = value` binds plain locals in a program
  (the entity transformer refuses any other unpacking target).
- `name := value` (#431, user call: expressions and programs): a local
  in a program; in an expression (a condition, `$()`) a name for that
  evaluation only, collected like a local (`_collect_action_locals`, for
  expressions too in `_prepare`), so it can't take a function's or a
  binding's name and a `$()` stays read-only.
- `x is None`, `x is not None`, `is True` / `is False` read as `==` / `!=`
  (1753); any other `is` is refused with the `==` to write.
- Type tests `is_number` (True isn't one), `is_text`, `is_list`,
  `is_dict` (#353, pure).
- **Line numbers** (#354): a runtime error of a multi-line program or
  `!func` body ends with "(line n: <the line, quoted>)" ("(in <f>,
  line n: ...)" for a function), the deepest line of that body in the traceback
  (`_line_note`, `_noted`: added once, so the innermost body's line
  wins); only `(line n)` while formula text is hidden from the caller.
  A syntax error names its line too, and when a reserved word caused it
  the word and the way around it (`formula.keyword_hint`,
  `_syntax_error_text`); `!func` refuses a keyword parameter, and a var
  path segment that is a keyword (`def`) is stored with a ⚠️ naming
  `var_get` (L118, 1440): only on a var a GM types (`!ent set_var` /
  `set_vars` outside an action's `cmd()`, `!defvar`, `!template import`
  / `set`), once per match (system, template) for each path while the
  bot runs (`vtt_commands._keyword_lines`, `mgr._kw_warned`, user call
  L124, 1483); formula writes, gives and spawns say nothing.

**Hints** (#537, `formula.mistake_hints` / `_hinted`, applied where a
formula compiles: `_prepare`, `eval_program`, a `!func` body): an error
caused by a mistake formulas from other languages bring ends with a 💡
naming the fix: `&&` / `||` / `!x`, `x++` / `x--`, `a ? b : c` and `=` in
a condition (syntax errors), `null` / `undefined` / `nil` and a unit id
written bare (unknown identifier; a unit of the match, else of any match
of the command's server, that the command's view sees, 1567), `.length` and `hero.hp` (attribute access).
String literals are blanked first (`_code_only`); no hint while formula
text is hidden from the reader (a hint quotes the formula). A write to
`.x` / `.y` and a changing function in `$()` name the fix in their own
message. `!system lint` shows the same hints for stored formulas
(1513-1514). Refused Python names what to write (`_DISALLOWED_HINTS`,
`_METHOD_HINTS`: `is None`, comprehensions, `while`, `x.upper()`, `1d6`,
an inline `else`; `_TYPED_SIGNS`: `≥`, `×`, `−`, `²`), in a program's
assignments too, and a call with the wrong arguments names its call form
(`_runtime_msg` / `_call_form`; 1623-1624), as does the refusal of an
argument of the wrong kind (`_BAD_ARG_RE`: its `name(...)` becomes the
form). Two units given to a cell function (`_UNITS_FORM`) and an empty id
used as a unit (`_no_unit_hint`: cell_entity() gives '' when nobody is
there) name the fix (1690). A function that doesn't exist is answered from
`_FUNC_REFS` (the names people try, `apply_status`, `neighbors`, `random`,
`d20` -> the call to write; checked at import, so a new function under one of
those names drops the entry), else by `near_functions` (the same words in
another order, then spelling; 1708). A read of a var the unit lacks names the
unit (when the command's view sees it) and the var it has under a close name,
else the read with a default (`_missing_var_hint`, from `_read_of` on the
error); `=>`, `<>`, `if x then`, `{ }`, `let x =`, `50%`, `self.hp`, a bare
`hp` / `me` / `TRUE`, a function used as a value, text + a number, a call
argument without quotes have theirs, and a reserved word after a dot reads
`get(source, 'yield')` or `var_get(self, 'stats.def')` (1709). `$()` and
`!assert` take the hints through `eval_typed`; a condition read per unit goes
without (it would compare the unit's var names on every failure). The line
note stands before the hint (`_noted`).

**Garbage.** An evaluation leaves a few thousand objects in cycles;
formula.py raises Python's collection threshold to 10,000 at import, since
the default rescanned the namespaces of every nested formula several times
per evaluation (63: two thirds of a nested chain's time).

**One namespace dict.** A formula runs with its namespace as globals AND
locals (`exec(code, ns)`, `ns["__builtins__"] = {}`), so a lambda body
resolves names (`__read`, action locals, a `!func`'s parameters) where its
formula does. A local or loop variable named with a leading `__` is
refused (`_check_binding_name`): binding `__builtins__` or `__read` would
replace the engine's. Any formula naming the engine's own `__` helpers
(`__read`, `__write`, ...) is refused at compile (`_refuse_engine_names`,
every parse path), and a `!func` can't take such a name (809). The same
pass rewrites lowercase `true` / `false` / `none` to the constants
(`LOWERCASE_CONSTANTS`, as commands and rules spell them), so those three
can't name a local, loop variable, lambda parameter, `!func`, parameter
or unit (825).

**Two modes.** EXPRESSION formulas (conditions: block / opaque / visibility /
alive / death conditions, watcher conditions, slot conditions, modifier
values, `$()` args) can't assign. PROGRAMS (passives, ticks, watcher effects,
`!func` bodies, status hooks, actions) can, and every program binds
bare-name LOCALS (`dealt = base - armor`; `_collect_program_locals`
pre-collects them as known params, `_EntityAccessTransformer(locals_ok=)`):
a local lives until the formula ends and is never stored (a `!func` call
runs in its own namespace copy), and can't take the name of a function
(built-in or the match's `!func`s), a hook / action binding, an entity
token, `match`, `entity` or a `__` name (886). A rule's schema says which
(`"formula": "expression"|"program"`), and `!system set` validates it
(a rule in `formula.RULE_ATTR_ROOTS`, the action list note, reads
`source.x` / `args.x` as an action does).

**Reads change nothing** (#4 of the Solis / FCS1 requests, 1312): while
a read command runs (`vtt_commands._guarded_read`: what `_settles_nothing`
calls a read, plus `!map` / `!list` / `!state` / `!find` / `!dist` /
`!log` / `!whoami` without an elevated word; never `!dry`, `!simulate`
or a damage / healing `explain`, which run writes and put them back),
`formula.READ_ONLY_EVAL` holds its root and the namespace builder
replaces every ARG_MUTATING function (map_with / filter_with / sort_by
aside: what they call is guarded) and the var writers with a refusal
(`_read_only_namespace`, keeping docstrings for `!help`). A condition,
visibility formula or note that writes fails as a formula error there:
a player's `!action list` once ran a writing `!func` and made undo steps
and journal entries in their name. Discord board refreshes, roster boards
and GUI redraws hold READ_ONLY_EVAL too (L70: a look condition's write
landed after the command's commit). Every EXPRESSION formula reads only
(L67, user call): `FormulaEngine.eval_expression` runs under
READ_ONLY_EVAL (value `formula.EXPRESSION_READ`, its own refusal text)
unless the caller passes `writes=True` (the engine's own call of a
writer, `!status counter`); conditions, rule formulas, looks, watcher
conditions and what a `!func` they call would write are refused there.
`!eval` runs a program and still writes.

**Identifier surfaces** resolved at runtime: `_ALLOWED_FUNCS` (pure helpers),
`_MATCH_FUNC_NAMES` (match-bound), `HOOK_CONTEXT_NAMES` (bindings a fire site
supplies in EvalCtx.extras: actor, target, args, changed_key, pov_team,
tile_x, corpse_id, vehicle, slot, skip_status, event_name, ...),
`_ENTITY_TOKEN_NAMES` (self / this / current, and `parent` for a body part;
`this` / `current` are the unit whose turn it is, `self` the unit the
formula is about, never falling back to the turn unit: unbound in a
tile's or zone's time hook, a targetless event's handlers and a plain
`!eval`, and `parent` is `self`'s body only, 1422; bare or in `entity[...]`,
None for a unit that is no part, 1637),
`known_funcs` (the match's `!func`s), `known_params` (loop variables, and
the locals of every program).

**`entity[X].path`** reads and writes entity vars. X is a literal id, a token,
a known param, an action binding or any HOOK_CONTEXT name; any OTHER bare Name
is read as a LITERAL id (`entity[foo]` = the unit with id "foo"). A name the
program assigns anywhere is its local from the first line, so `entity[b]`
reads the local `b` (before its assignment: "`b` is used before it is
assigned", naming `entity['b']` when a unit `b` exists). The path side
has reserved names (`logic.RESERVED_VAR_PATHS`): `x`, `y` and `name` read the
unit's position / display name, and nothing can be written at or under them.

**Loops.** `for v in <call>` iterates only a `_LOOPABLE_FUNCS` function
(`entities_within`, `parts`, `range`, `each`, `keys`, `team_members`, ...);
`range(...)` gives counted loops and `each(value)` iterates a list or a dict's
keys. `break` / `continue` work inside a loop body. A loop over
anything else is refused leading with the usual fix (`for x in
each(...)`) and pointing at `!help functions loopable` (Y10). Iterations are bounded by
`formula_loop_limit`, which the higher-order helpers charge per item
(`map_with(items, f)`, `filter_with`, `sort_by(items, f, desc=False)`; `f` is
a `!func` name or a lambda; banned in `$()`, since a `!func` may write).

**Maps.** A coordinate on another map is `[x, y, map]`; unit-less spatial
functions take `map=` (§7.8 "Maps in formulas").

**Values.** Coordinates are LISTS (`[3, 3]`): built-in results are listified
(`_listify`), a tuple literal compiles to a list, stored tuples become lists;
read them with `coord_x` / `coord_y` or `get(c, 0)`. A coordinate goes
wherever a function takes an x / y pair (`formula._coord_lists`, every
built-in with `x, y` / `x1, y1` / `from_x, from_y` / `origin_x,
origin_y` parameters): `[x, y]` fills both, an `[x, y, map]` cell's map
goes to the function's map slot, and a function without one (it works
on its unit's or zone's map) refuses a cell on another map, a cell given
by keyword (`x=[2, 2, 'deck']`) judged the same way (1703); a call that
fails with a map's name among its plain arguments says where a map
goes (877). `get(container, key)`
reads a list index / dict key / dotted path (subscripts are banned). Stored
values are deep copies with string dict keys (`_own_value`), and only JSON
values (numbers, text, bools, None, lists, dicts) can be stored. A float
within 1e-9 of a whole number counts as that number wherever the engine
rounds (`logic.near_whole`: vitals, sizes, `whole_number`, damage rounding,
`floor` / `ceil` / `int`): 100 * 0.57 is 56.99999999999999 to Python, and
57% of 100 took 56 hp (1630).

**Resource bounds.** `_ArithGuardTransformer` rewrites `** * + %` into bounded
helpers before every compile (huge ints, huge strings / lists refused;
`formula_size_limit`); a formula is also charged for every list value it
builds (`range`, `each`, list `*` in full; a list `+` the values it adds
plus 1/100 of those it copies, so collecting n items one at a time costs
about n + n²/200, 872) against 10 x
`formula_size_limit`, so a `$()` list of `range()` calls or `map_with` over
ranges stops early; geometry builders charge `formula_cell_limit`, sight
lines `_check_line_budget`; `!func` recursion has its own limit, and each
`!func` call counts as a step of `formula_loop_limit` (user call: a function
calling itself twice ran 2^depth times), as one action starts at most
`action_chain_limit` (500) others (§7.6; 1636). One bot
process serves every server, so a formula's cost must follow the map, never
its arguments.

**Action mode** (`action_mode=True`) adds: `source.<path>`, `args.<key>`, `target.x` etc. (any bare-Name root)
pass through to runtime attribute resolution (a dotted chain reads and
writes inside a dict: `source.stats.range`, `this_action.cfg.left -= 1`,
`args.opts.bonus`; `__attr` / `__set_attr`, `formula._attr_read`; pass 69,
1673) — Python dunders (`__x__`) are
rejected there, engine dunder vars (`__follows`) are fine, and a name with
ONE leading underscore (`_x`) is refused in every passthrough (F25, 1381:
`source._entity`, `this_action._match`, `this_passive._m`, `incoming._m`
reached the live Match past every store check; a GM key of that shape is
read with `get(x, '_key')`, SourceProxy / StatusSourceProxy take
`proxy_get`); `for x in target`
when target is a list; the builtins `cmd`, `fail`, `choose`, `choose_number`.
What a formula reads by attribute (`source`, `args`, `this_action`,
`this_passive`, `incoming`, a damage component) is a `logic.DataProxy`:
`get(incoming, 'hit', False)` and `args['n']` read a key (`proxy_get`);
handed whole to a function or stored, it is the dict it stands for
(`whole()`; `formula._proxy_dict` in the wrapper of every built-in, but
`get` and `eval_at`, which take the live one, `_PROXY_ARG_FUNCS`; a new
proxy class subclasses it; 1682). A location target (`Coord`) equals, is
found in a list and is counted as its [x, y] (1675).

**Body sources** from chat contain a literal backslash-n.
`formula.normalize_body_source` turns it into a line break, but not inside a
string literal (`say('a\nb')`, a program handed to schedule(): the escape
stays; `body_text_map`). The commands call it, and so does the engine wherever
a formula compiles, so a body stored in a unit's data without it runs too
(1624-1625). It also drops the backticks around a formula written as code
(all of it inside `` `...` `` or a ``` block, `formula.code_range`; `code=False`
for a text that is no formula), which `body_text_map` maps for the formula
index (1639).

**Formulas kept in data** (#656, user design, 1647-1651): texts under a
container's `formulas` key (`logic.FORMULAS_KEY`), the shape `actions` and
`passives` have; a text anywhere else never runs. `eval_at(owner, path,
default=, **args)` runs one: `eval_at('hero', 'equipped.sword.to_hit',
target='gob')` leaves `formulas` out of the path; `owner` is a unit, a
store (`zone:` / `team:` / `map:` / `match`) or `source` / `this_action` in
an action (`eval_at(source, 'to_hit')`), `'status:burn.x'` a status the
unit holds (through its definition and level entries); corpses are out. An
entry is a text, taking any named argument, or `{"params": "target,
bonus=0", "body": "..."}` (`logic.stored_formula`). Inside it `self` is
the unit (the caller's for a store or a source), `source` the container
(`action.sub_source`, `StoreSourceProxy`). It runs as a `!func` call does
(`_run_body`, shared: `return`, "(in <label>, line n)", the recursion
limit, a step of formula_loop_limit), compiled once per text and argument
names (`_STORED_CODE`). It may write where its caller may (an action, a
passive, a hook) and is refused in `$()`; under a read (a condition, a
list note) its writes are refused, through its proxies too
(`_ReadOnlyAttrs`). Only a host writes under a `formulas` var, as under
`actions`: the check reads the path, a whole JSON value's keys
(`_dict_keys`) and the destination of `!ent var_move|var_copy`.
Descriptions leave the key out; formula_text_visibility hides its texts;
a text that can't compile gets a data warning.

**Runtime guards** (all restored in `finally`): `_var_event_depth` (var-hook
recursion), `_event_depth` / `_event_stack` (the event bus), `_action_depth`
(also suspends per-command snapshots), `_death_processing` (with
`_dying_ids`, `_death_depth` and the held checks of §7.11),
`_alive_eval_depth`, `MatchManager._macro_depth`, `_summon_count` (per-command
summon budget).

---

## 5. Bug classes, traps and the audit toolkit

Every class below shipped at least once and was fixed in an audit pass
(details per pass in `docs/audit_history.md`). Check new code against them.

### Bug classes

- **Aliasing (shared mutable objects).** A snapshot, a stored value or a
  loaded match that shares a dict / list with live state gets corrupted by a
  later in-place write: undo restored mutated values, a second restore of the
  same snapshot differed, `entity[a].inv = entity[b].inv` made two units share
  one inventory. Rules: `to_dict` AND `from_dict` deep-copy every nested field
  (vars, statuses, tiles, zones, turn_order, rules, ...); every store goes
  through `_own_value`. When live state looks right but a restored one
  doesn't, suspect aliasing before the writer. Also: an undo / restore REPLACES
  the Match object in `mgr.matches`, so re-fetch it after one. The flip side
  since the serialization caches (§7.16): `Match.to_dict` SHARES each unit's,
  tile's and zone's serialized dict with every state built since (undo
  snapshots, rollback states, diffs), so nothing may change a state in place;
  a reader that edits takes a copy (`jcopy`; `from_dict` copies), and
  `FCS_SPATIAL_CHECK=1` raises when a shared piece changed.
- **Ghost firing (a unit removed mid-operation).** A hook or tick that kills
  or removes the unit, after which the code keeps acting on it: own passives
  firing after a global handler removed the unit, the remaining statuses of a
  unit killed by its first tick, a mover walking on after a lava tile killed
  it, a damage share routed to a part the cascade already removed, a reply
  looking up a unit that just died (💥). Rule: after any hook-firing call,
  re-check `eid in m.entities` before touching the unit again; guard
  `self._match is not None` after a mutation that can trigger death.
- **An operation whose hooks decide it** (63). A hook fired in the middle of
  a move, a mount, a copy, a transform or a removal can move, seat, resize
  or remove the unit, its vehicle or its body, put something on its cell,
  or change the map. Whatever the operation read before the hook is stale:
  take a mark before (`Match.move_mark`), read the plan again after
  (`_validate_placement`, `_check_swap_fits`, `_map_move_plan`), end where
  the hook left things, and reply with the end state.
- **A refusal that changed something** (63). A command that answers ❌ leaves
  the match as it was: check every argument (options, ids, paths) before
  the first write, or run the rest under `Match._undone_if_refused`. A
  `setdefault` before a check leaves an empty entry behind.
- **`"" in "+-"` is True.** `tok[:1] in "+-"` accepts an empty token; use a
  tuple.
- **Dangling relational ids.** Units reference each other by bare id
  (`part_of`, `mounted_on` / `mount_slot`, `__follows`, a zone's `anchor`,
  schedules). An id is the engine's only identity, so a stale one silently
  latches onto whatever later takes that id. Every path that copies or moves
  a unit across a boundary (corpse, clone, transfer / copy, transform, template
  save / spawn, revive) remaps or strips these; removing a unit removes its
  part subtree and closes snake chains.
- **Anchor-only assumptions.** See §2 "smoke-test on a multi-tile entity".
- **Round-keyed logic under ATB.** ATB disables rounds (`round_number` stays
  1), so anything windowed or expiring by round silently never advances.
  Key durations on `turns_elapsed` (counts in both turn models) or record
  which clock a deadline used.
- **Work that follows user numbers.** One process serves every server: a
  loop, rectangle, line, repeat or recursion sized by an argument stalls the
  whole bot. Clip to the map while building (`_grid_box`, `_line_span`,
  `_clip_range`), charge a limit rule, give the rule a ceiling. A runaway must
  also count iterations that dispatch nothing (an empty nested `repeat` once
  bypassed `macro_step_limit`).
- **Indirect recursion.** `!macro run` inside a macro, a `!run` file running
  itself, `!again` inside a batch rerunning its container, an alias of `again`:
  each recursed to Python's stack limit. Each indirection has a depth guard or
  a refusal.
- **Silent fallbacks.** A typo'd mode read as the default (a misspelled
  metric became Chebyshev, an unknown damage mode split by weight), an unknown
  `key=` option or a stray word dropped, a rule value stored unchecked, a
  rule defined but read nowhere. Refuse unknown words, validate rule values
  (schema min / max / choices / formula), and make fail-open conditions
  report their errors where a GM looks (`!map cell ... for=`).
- **Dropped output.** A Match method returns its hook log and the caller
  threw it away, so passives fired silently (the action hooks did until pass
  64). Formula mutators call
  `surface_log`; command handlers append the log of every write they make.
  A dropped log loses more now: death lines, packet lines and what a hook
  said travel in it (§7.2 "Output").
- **Rollback / undo vs runtime state.** `_rollback_match` copies serialized
  state back and preserves an explicit list of runtime fields (event stack,
  summon budget, pending requests, held commands, undo history, ...); a
  stale list once wiped live emit frames and all undo history on any failed
  action. A flag saved under another key while set
  (`action._SERIALIZED_FLAGS`: the deferred re-sort, the skipped ATB
  turn, the watcher backlog) is STATE: it comes from the pre-state, never
  from the preserve list (a `!simulate` past a round end cleared a pending
  re-sort for good, 1157); the drift guard checks both ways. A rollback
  can run in the MIDDLE of an engine operation that goes on afterwards
  (`damage_forecast`, a failing `use_action` in a movement hook), so a
  unit or map present on both sides keeps its OBJECT with the restored
  state inside (a walk's later steps moved an object no longer in the
  match, 1158); a unit the rolled-back run removed still comes back as a
  new object. `_restore_snapshot` carries the approval queue and held commands,
  keeps live bindings per `undo_channel_bindings_mode`, keeps `paused`, the
  RNG (seed, position, live generator) and the command journal, and
  re-copies `rules` from the system.
- **Discord concurrency.** Each message is its own asyncio task and handlers
  await their replies, so commands interleaved: one command's changes landed
  in another's undo step. `CommandRegistry.run` holds a per-server lock
  (re-entrant within a task via `_HOLDS_COMMAND_LOCK`). Per-command state
  lives in context variables (`FORMULA_LOG_SINK`, `CURRENT_WORKSPACE`,
  `_RUN_DEPTH`, `_AGAIN_ACTIVE`), never in a per-match list another task
  could drain. Rendering in a worker thread gets a scene built on the loop
  (`scene_for_png`) and only draws pixels.
- **POV leaks.** Any reply naming units, positions, vars or events can leak
  what a fogged team shouldn't see: listings, `!ent info`, `!dist`, `!find`,
  diffs, logs, camera centering, corpses lying in a cell, the second line
  of a tagged message (`soft_breaks`, §7.11). See §7 "Access, POV".
- **Type-blind equality.** Python's `==` takes 1, 1.0 and True (0, 0.0,
  False) for one value, and the engine reads them differently: a type
  change compared with `==` was no undo step, no journal entry, no var
  hook and no diff line (J17). Decide "did it change" on stored data with
  `logic.same_value` (library entries: `same_entry`).
- **Non-string joins.** `", ".join(...)` / an `re.sub` replacement fed a
  number from a var (a numeric team, an int dict key) 💥'd. `str()` values
  from vars before joining.
- **Rule objects read as values.** `GameSystem.settings` holds `Rule`
  objects; `isinstance(s.settings.get(k), dict)` is never true, so a rename
  that followed default vars that way did nothing (pass 64). Read
  `mgr.system_value`, or `.value` of the system's own rule.
- **A `__` key another subsystem uses.** A template's layers were first
  stored under `__layers`, the key a layered status keeps its own in, and a
  transform dropped every status's layers. Search the code for a key before
  giving it a meaning (`STATUS_LAYERS_KEY`, `TEMPLATE_LAYERS`).
- **Function-local imports shadow module names.** `from formula import
  FormulaError` deep inside a handler makes `FormulaError` local to the
  WHOLE function, so an earlier `except FormulaError` raised
  UnboundLocalError. Import at module level (an `as` alias is safe).
- **Non-JSON values.** A `type` object reached via a dunder, or a function
  used as a value, stored in a var made the match unsaveable. Stores refuse
  anything but JSON values; action mode rejects dunder attributes.

### Other traps

- **Action `cmd()` and async.** The formula engine is synchronous and a real
  Discord `send()` awaits; `_BufferCtx` collects output during the body and
  the top-level `run_action` flushes it afterwards. Don't drive coroutines
  with `.send(None)`.
- **Harness-author mistakes that looked like engine bugs:** `!ent damage`
  runs a damage packet (steps, lines, hooks) while `!ent hp x -5` is a
  silent write (a bare `!ent hp x 5` SETS 5); `!passive add`
  takes `target=` / `scope=` BEFORE the quoted formula; `!ent move <id> <n>
  <dir>` (count first) but `!ent push <id> <dir> [n]`; the default soft clamp
  caps hp at max_hp, which defaults to the spawn hp; spawning onto an occupied
  cell fails (so a later mount has no rider); transform needs a CAPTURED
  statblock; coordinates are 1-based; `nearest_entity` takes the relation
  SECOND, `entities_within` FOURTH. Write probes to a FILE: `bash -c "python
  -c ..."` mangles nested quotes.

### Do audits yourself

User directive: for correctness / interaction audits, do the work directly —
read the subsystems end to end, trace the cross-cutting paths, write numeric
and behavioral assertion harnesses. Survey subagents on weaker models
reported "clean" while the bugs that mattered came from by-hand work, and
their findings were ~30% false positives. More results per pass beats cheaper
passes. Use subagents only for mechanical, local lookups, and verify every
claim an agent makes against the code before acting on it or repeating it.
The freshest code is the highest-yield target.

**Reports from another LLM.** The user sometimes runs a separate,
read-only LLM for bug-finding passes and forwards its findings. Treat each
finding as a bug report: reproduce it (a probe or a scenario) against
current main before fixing, say which findings didn't reproduce and why,
and ask the user when a finding is a design question rather than a defect.
Fix confirmed ones like any bug (scenario, regression, the relevant
harness from the toolkit below).

### Audit toolkit

Throwaway harnesses that found real bugs; rebuild them from these
descriptions (pass numbers point at `docs/audit_history.md`):

- **Stateful chaos** (28, 30): ~70 command shapes on a rich board (multi-tile,
  parts, segments, mounts, auras, statuses, fog, two matches, host + a
  red-POV player, undo with bindings, transfers, ATB toggling, disguises),
  asserting after EVERY step: no dangling ids, coordinates in bounds,
  turn cursor in range, guards / vision memo / event stack at rest, JSON round
  trip idempotent, manual saves intact. Wrap every handler to print the
  traceback of a non-VTTError. HOSTILE mode adds lethal global passives, lava
  tiles and killing zones.
- **POV leak detector** (30, 33): a fogged board with distinctively named
  hidden things (part, hidden rider, corpse, action, status, schedule, zone,
  tile, team data); every root × subcommand (`registry._help`) × an argument
  pool run as a red-POV player; replies grepped for the hidden names, values
  and cells after stripping echoes of the typed args. Include list KINDS
  (`commands`, `turns`) in the pool.
- **Formula-text leak probe** (950): a board with a marker string in
  every place a GM stores a formula (functions, unit / global / team /
  default passives, status ticks / hooks / `_unless`, watchers, actions,
  tile and zone hooks and block / opaque, macros, schedules, formula
  rules, system libraries, templates, prefabs, aliases); every root x
  read subcommand x an argument pool run as a player under
  `formula_text_visibility host`; any marker in a reply is a leak (alias
  expansions excepted, by design). Include paths one key below a formula
  (a modifier record's `value`, a hook name) and `!find` selectors.
- **Existence-oracle detector** (41): the same board; each command run twice
  as the player, once naming a hidden unit (as an arg, `near:<id>:60`,
  `for=<id>`, `to=<id>`, `<id>.hp`) and once naming a nonexistent id; any
  reply difference after swapping the names is an oracle (the grep detector
  misses a reply that names no secret but behaves differently).
- **Formula-function fuzzer** (30): every function × wrong-typed /
  missing-entity / wrong-arity args under a 1 s SIGALRM; flag raw Python
  messages after "Runtime error:".
- **Command fuzzer** (30): every root × subcommand × junk / ids / numbers /
  paths / `$()` as host (~100k runs), flag 💥 / Runtime / timeouts; point
  `vtt_commands.SAVES_DIR` at a temp dir first.
- **Huge-number timing fuzzer** (34): 10⁹ / -10⁹ in every numeric position of
  every command and every state-changing function, under SIGALRM.
- **Replay differential** (journal): run every scenario, export each
  match's journal, replay it into a fresh workspace, compare the final
  state hash and the replay's own divergence report (808/808 journals
  matched when it shipped; pass 56: all but three of 1545, each changing
  an owner limit mid-scenario, which the journal doesn't carry). Pair it
  with a memory-equals-disk check of
  the journals, system_history.json and audit.json after every command.
- **Reload differential** (34, 35): the same random commands on a live
  manager and on a save/load copy taken mid-game, comparing every reply and
  the full state each step (exclude the runtime-only queues).
- **Spatial index check** (#154): the regression under
  `FCS_SPATIAL_CHECK=1` (every lookup compared with a scan), plus a
  harness wrapping `CommandRegistry.run` that compares the unit, zone
  and corpse indexes of every match with a full scan after EVERY command
  of every scenario (0 differences when it shipped; it reports dozens
  with the marking stubbed out). The same switch checks the serialization
  caches (§7.16): every cached unit, tile, zone and cell-run piece against
  a fresh build and the copy taken when it was made, and `state_text`
  against `json.dumps`.
- **Diff undo model** (#197): random commands (moves, hp, tiles, zones,
  kills, revives, spawns, removals, undos of each kind, `!dry`, `!batch
  strict`, manual saves, restarts) under random retention rules; a hash of
  every snapshot's state (plus unit, tile and zone order) recorded when it
  was taken, compared with the state read back through its diff chain
  after every command (81,790 reads, 0 differences when it shipped; a
  stubbed-out merge fails at once). Pair it with a direct test of
  `compose_state_diffs` on random add / remove / re-add sequences, which
  the game rarely produces (a broken unit order fails it).
- **Memory-equals-disk chaos** (storage work): reload the data folder into
  fresh workspaces after every command and compare every match, history index
  and snapshot state, channel pointers and systems.
- **Command-vs-formula parity** (35): each operation as `!command` and as its
  formula function on identical boards; compare end states. Kept as a table
  of (command, formula) pairs, it also gives the chaos harness its moves
  (60).
- **Grant property** (60): random applications, countdowns, zone entries and
  exits and grant edits in every stack mode; after leaving, the status
  equals the one of a unit the zone never touched.
- **Layer properties** (#673): random partials and layers with change
  words; random adds, takes, writes, deletes, library edits and resyncs on a
  container. A resync with an unchanged library changes nothing, a save
  materializes to the same values, a layer added and taken off leaves the
  values as they were, a refusal changes nothing, and a forced rename or
  delete, or a `!var rename templates=yes`, leaves every template making
  what it made.
- **Library rewrite property** (60): random nested templates before and
  after a `templates=yes` rename; each expands to what it did, with the name
  or path moved.
- **Fake Discord** (60): kept in the repo as `run_discord.py` (§2). Extend it
  there when the adapter gains a button, a form or a kind of post.
- **Model-based undo** (30): random mutations + `undo command N`, checking each
  lands on the state recorded N commands back, under several retention caps.
- **Template round-trip fuzzers** (37): random writes / deletes / gives /
  detaches / copies on nested partial containers, asserting that the saved
  file form materializes back to the unit's data, and that a resync after a
  random library edit equals the pre-edit save re-materialized; plus
  save → spawn → save idempotence on random multi-tile units with parts.
- **Store fuzzer** (36): every read-only function's result written into a var,
  then JSON round trip and equality.
- **Stray-word detector** (36): every scenario command re-run with an extra
  word; report replies that aren't errors and don't mention it.
- **Renderer parity** (graphics passes): per-cell ownership (ASCII glyph vs
  top scene placement), pixel parity (glyph pixels where ASCII shows a
  non-`.`, fog where it shows the fog glyph), windowed render == crop of the
  full render.
- **Registry-vs-code checks** (28): every literal `rules.get("X")` exists in
  RULES_REGISTRY; every `_MATCH_FUNC_NAMES` entry is registered and callable;
  the ARG_SAFE / ARG_MUTATING sets partition the match functions.
- **Statistics for RNG primitives** (28): sample thousands of
  `hit_location` / `roll_table` picks and compare to the weights.
- **The suite as a detector** (31): list every `❌` / `⚠️` reply and every
  "X → Y" figure in the Expected prose and check each against its scenario;
  scenarios that pass while testing nothing hide real bugs.
- **Rule-change chaos** (40): the stateful chaos harness plus random
  `!system set` of any rule to any valid value mid-game; disk == memory
  checked after every step (caught persist_undo_history losing snapshots).
- **Rule-value fuzzer** (40): every rule x each enum choice / bool / int
  bound / formula / junk value, then a fixed suite touching every subsystem;
  flag 💥 / Runtime and "saving to disk failed" printed to the console.
- **Big-map timing** (40): per-command time after whole-map tiles, reveals
  and explored fog on 500x500, and far-off coordinates (10⁹) in every
  placement search.
- **Disk faults** (61): kept in the repo as `run_disk.py` (§2).
- **Commands from the usage strings** (63, 66): kept in the repo as
  `run_commands.py` (§2).
- **Journal in step** (61): after every command of every scenario, each
  match's state hash equals the one its journal recorded last
  (`Journal.last_state_hash`); a command that changes the match after its
  entry is written, or outside any, shows at once.
- **Twins** (61): two ways of saying the same thing must play the same.
  Team turns with a side per unit against unit turns; a status field in
  the definition, a level entry and an instance; a zone's own fields and
  its definition's; one passive as own / global / team / item / status.
- **Forecast differential** (61): `turn_forecast(n)` on random boards
  (grants, groups, jumps, stuns, team changes) against the n turns that
  follow, in every turn mode.
- **Servers interleaved** (61): three scenarios at once in one process,
  yielding at every send, each reply compared with the scenario alone.
- **Recombination and number mutation** (61): a scenario's board plus
  random commands of other scenarios with their ids swapped; every
  scenario with its numbers replaced by huge, negative or odd ones.
- **What the suite never touches** (64): the gamerules no scenario sets, the
  formula functions none calls and the usage forms none types (each listed by
  a short script over the registry and test_sequences.txt), typed by hand and
  their replies read. A dozen bugs in 400 commands.
- **Unknown options** (64): each command form once more with ` zzz=1`, in a
  fork; a reply that neither refuses nor mentions it is a dropped option.
- **Two worlds** (64): two boards that differ only in what a view can't see;
  the same commands from that view must give the same replies.
- **Server play** (64): random work over several matches, systems, libraries,
  wipes, saves and restarts, with links, pointers, disk == memory and a journal
  replay checked; each scenario's match rerun and replayed `as=` another id on
  the same server, everything else on it unchanged.
- **System round trips** (64): `!system export ... full` into an empty server,
  and `!system undo` after random server-wide edits; both compare whole.
- **Commands named in texts** (61): every `` `!command` `` in the code's
  strings and the docs parsed against the registry's usage strings.
- **Board symmetry** (62): a random board (walls, blocking tiles, voids,
  multi-tile bodies, region parts, seats, auras) and its twin turned or
  mirrored, built by commands; every spatial formula and movement command
  on both must give turned answers, and a turned prefab stamp the twin.
  Leave out what a tie decides by row and even bodies' centre cells.
- **Oracles from the docs** (62): modifier folds, resistance folds and
  damage packets written again from the rule texts, compared with the
  engine on random data; one shape text through shape_cells, `!zone fill`,
  `!map preview`, `!reveal_fog`, `!foreach` and `!tile clear`.
- **Odd names** (62): every unit's name gets a suffix (`{hp}`, backticks,
  `$id`, a line break, the marker characters, ...); with it taken out,
  every reply of the suite reads as before.
- **Commands that change nothing, between every two** (62): `!store save`
  + `load`, a manual save restored, a map or system renamed there and
  back.
- **Suite on another board** (62): a second empty map in each match
  (`map=main` added where asked), and 800 filler units, zones and tiles
  beside the scenario's own, timing each command.
- **Hash seeds** (62): replies and states equal under two values of
  PYTHONHASHSEED (nothing follows a set's order).
- **Soak** (62): one match for thousands of commands, watching what grows.
- **Usage drift** (doc 2, W3): after every commit + journal write of every
  scenario, the server's usage counter equals its folder's bytes on disk.
- **A docstring is a claim** (65): each formula function's documented
  example and wording typed as an expression with the value it promises.
- **Predicate against act** (65): after each command of every scenario, each
  question a formula answers (`fits_at`, `cell_blocked`, `can_mount`,
  `status_apply_block_reason`, `damage_forecast`, `has_los`, ...) compared
  with doing the thing on a copy (43,000 pairs).
- **Replies against the board** (65): every "`x` at (3,4)" and "hp 7/10" a
  reply prints compared with the match after the command.
- **Old build against new** (65): main's build and the branch run every
  scenario main has under fixed seeds, comparing state and reply after each
  command and reading every group of differences; and the data folders
  main's build saved loaded and their journals replayed in the new one. Each
  difference is a fix meant or a bug.
- **What a rollback leaves behind** (65): each command under `!dry` and in a
  strict batch that fails, comparing the data folder, the manager's
  attributes and the matches' runtime fields before and after.
- **Time jumps** (65): random server work with the clock moved hours on
  between commands (trash, expiries, idle unloads), the usage counter
  compared with the folder.
- **Whole-suite variants** (58, 59, 65: on a child system, with `\n` typed
  as in chat, with capitalised subcommands): every scenario run again with its
  commands changed, replies compared or crashes looked for: each command
  under `!dry` / `!simulate` (nothing may change), under `!batch strict`
  and in a nested batch (same reply and state), after a restart (same),
  undone for real and redone (`!undo command 1` gives the state before),
  under 20 random rule values, with every unit made 2x2, and typed by a
  player with every command opened. Set the overrides on the match directly
  (60 `!host access` commands per scenario cost more than the scenario).
  Pass 71 added: formula arguments by keyword (every documented name, every
  parameter), each plain argument as `$('...')`, typed cells in their three
  spellings, the native condition shortcuts off.
- **One odd value, every route** (71): the same bad value (a two-character
  glyph, a text where a number goes, a derived var, a broken formula)
  written to a unit, a status, a zone and a tile through each command and
  function that can store it, the answers side by side in a table: the
  route that takes what the others refuse is the bug. Half of pass 71's
  store fixes.
- **Reads sweep** (71): at each scenario's end, every read command and
  every read-only function over the names on the board: no crash, no state
  change, nothing slow (160,000 reads).
- **Metamorphic checks** (58): at each scenario's end, `!match clone`,
  export / import, prefab save + stamp, template save + spawn, `!map copy`
  and a rename there and back, each compared with the original.
- **Round trips and leftovers** (59): clone, copy to another match,
  transform + revert and resize + back on every unit of every scenario;
  and removing each unit, zone, map or status, then scanning the state for
  its name.
- **Command crash fuzzer over argument COUNTS** (59): the pool runs
  above always typed something after a subcommand; the crashes left were
  the bare ones (`!status action`, `!zone map=main`). Draw 0-5 words.
- **Hostile hooks** (63): one rich board; every command that moves, seats,
  copies, kills or reshapes something x every hook it fires (passives,
  tile and zone hooks, action programs, reactions, damage steps, status
  ticks, death effects) x a body that interferes (kill, remove, teleport,
  mount, attach, transform, transfer, resize, delete the map...); after
  each: links, seats, overlaps, cells off the map, stale auras, turn order,
  runtime guards at rest, a JSON round trip, nothing changed under a ❌, 8 s
  per case.
- **Stall tests** (63): each hook kind with a body that sets the same hook
  off twice; every one must end in a few seconds.
- **Commands from the usage grammar** (63): derive random commands from
  `completion._grammar` with real names, clear words (`-`, `none`), empty
  text and odd values in the placeholders, under random rules and
  `FCS_SPATIAL_CHECK=1`. After each: no crash, a ❌ leaves every match,
  system and template as it was, the state survives a JSON round trip,
  `!undo command 1` gives back the state before. Its first 150,000
  commands found a dozen bugs that pools of loose words had missed.
- **Rule texts as promises** (73): every gamerule's description and allowed
  values read, each claim played.
- **Options first** (73): every scenario command with its options moved in
  front of the first needed word, replies compared (625 differences at first,
  30 after the fix, each a clean refusal).
- **The window and the prompt for real** (73): every scenario typed into
  gui.py's window under Xvfb (`python3.12` with python3-tk and
  python3-pil.imagetk; simpledialog answered by a stub), looking for render
  errors and callback tracebacks; cli.py in a pty with Tab, Ctrl+R, choices
  and pasted blocks.
- **A known game, ported** (73): a fifth-edition skirmish, a deck-builder and
  a push-and-telegraph game written from memory with the features a GM would
  reach for; each found refusals no scenario showed.
- **Two maps, every function** (73): on a match with several maps, a
  function that asks for `map=` must take it.
- **A look into the next command** (74): after each command a forked child
  runs a command that changes nothing (all but that must stay as it was), or
  `!undo command 1` (the state before, and later undos never go forward);
  over the suite and over `run_commands.py`'s random boards.
- **Journal in step, whole suite** (61, 74): it is what found the approved
  command a failed strict batch left recorded.
- **Suggestions typed back** (76): every `!command` a reply names in
  backticks, typed in a fork right then: a suggestion that is refused is the
  bug (`!turn roll <id>` with no roll formula set).
- **Twice, and in the other order** (76): each setter typed a second time
  (nothing may change), and each neighbouring pair of a definition command
  and another swapped: differences left are what is copied when it is placed.
- **What no scenario runs** (63; 73 with Python 3.12's `sys.monitoring`,
  which costs little): the code blocks the suite never enters
  (`sys.settrace` per line, grouped by function), read and then driven with
  real commands.
- `pyflakes` after edits to error paths (catches NameErrors in except clauses).

---

## 6. Working with the user

### Designing a new feature

1. Fresh branch from main (§2).
2. **Ask the design questions before coding** (below).
3. Find the chokepoints / primitives you'll extend (§3) and read the
   surrounding 50-100 lines, so your code matches the local conventions
   (comment density, helper naming, error message wording).
4. Land a change of 300+ lines in small commits, each passing the regression.
5. Scenarios: the happy path AND a failure / edge case for each new behavior,
   with `!assert` / `??` checks (§2).
6. Run the harness, read the replies (`--review`), write assertion scripts
   for hp deltas, var values and error messages, and do the multi-tile smoke
   test.
7. Dense commit message; push; open the PR with a summary, the mechanism, the
   new surface, a test plan with the regression count, and notes on known
   limitations and follow-ups. Update this file (§7, §8) in the same PR.

### Asking questions

The user has said it explicitly: more questions beat an implementation that
drifted from intent. If a feature is ambiguous in shape, signature, behavior,
edge cases, naming or scope, ask. They answer fast and read good questions as
care; they're unhappy having to ask "why does this do X instead of Y?" after a
merge. Skip questions whose answer is obviously settled.

- **Every question in PLAIN PROSE, never the `AskUserQuestion`
  questionnaire** (directive, restated more than once, last for bounded
  design choices too): number the questions, give the options and a
  recommendation for each, and let the user answer in their own words.
- **Read free-text answers fully:** they often add requirements beyond the
  options (the template version trash came that way). Confirm the full list
  before building when an answer reshaped the plan.

**Ordering questions against the work** (directive — the user checks in only
occasionally, so a question asked mid-work idles the session until they
return):
- **Bugfix / audit passes:** fix everything with a clear answer FIRST and
  keep the open questions in a list. Go on finding and fixing the clear bugs
  until at least 5 questions have piled up, then return with them all
  together (user directive: a return with one question at a time costs them
  a visit each).
- **Features:** as many questions as possible UPFRONT, then build everything
  certain, and save questions that come up during the work for the end. Ask
  mid-way only when the answer blocks development or testing.
- **Large features** (a subsystem spanning several PRs, like multiple maps):
  settle about 95% of the design in discussion BEFORE any code, written
  down in a design doc (`docs/multi_map_design.md` is the model), then build
  from it. The user prefers this over many questions mid-implementation:
  the multi-map build needed only three follow-up questions, each about a
  gap the doc hadn't reached.

### Building a game system

When the task is a full game system (a ruleset written as rules, functions,
statuses, templates and actions), read `docs/building_a_game_system.md`
first: it lists the bugs a system build meets and the defaults for what a
rules text leaves open.

### Communicating

- **Short, direct messages** with content over ceremony. Lead with the
  regression count ("722/722") and the most important behavioral change.
- **Never claim something works without verifying it.** The user catches
  sloppy work. Scenario prose states the observed behavior, never a guess.
- **Imperfect first attempts are fine when flagged.** Say what needs
  follow-up and which questions are open.
- **The user merges within minutes** and asks for the next thing; sync main
  before new work. They test after merging (not production code yet), so
  bugs they find arrive with the next request.
- **Scope grows in flight** — the user expects you to adapt. Keep each PR
  internally consistent and say when a follow-up would be cleaner as its own
  PR.

---

## 7. Subsystem reference

How each part of the engine works NOW, with the invariants that bit before.
Rule details live in RULES_REGISTRY descriptions; scenario ranges point at
working examples. Standing direction from the user: **more gamerules, fewer
hardcodes**.

### 7.1 Units, vars and stores

- **Units** (`Entity`): id (immutable — `!ent rename` changes only the display
  name), name, x / y (1-based), facing, vars, status, passives, clamps, plus
  the protected link fields `part_of` / `mounted_on` / `mount_slot`. Vital
  vars hp / max_hp / initiative (names from `hp_var` / `max_hp_var` /
  `turnorder_var`).
- **Var-name rules** (`VAR_NAME_RULES`: hp / max_hp / turnorder / team /
  part_name / footprint width + height / atb_charge / disguise /
  fog_vision_radius / overlay / map_vehicle_death_effect /
  map_vehicle_wreck / mount_death_effect / tags / size_num / size_text /
  size_total `_var`; each value one plain var name, an
  identifier that isn't a keyword, x / y / name or `__`-prefixed,
  `check_var_name_rule`): each unit remembers the names it uses
  (protected `Entity.var_names`, saved with it, its corpse and its
  templates). `Match.sync_var_names` / `rename_unit_vars` move a unit's vars
  to the names its match's rules give, all at once (no var hooks, clamps'
  paths and bounds follow, a partial marker records the move), at
  `Entity.spawn` (templates, summons, copies, revives from other names),
  in `apply_statblock` (a form captured under other names) and wherever a
  match's rules are rebuilt (`MatchManager.apply_system_rules`: a system
  edit, load, undo / restore, store load; corpses too). A var already under
  the new name follows `var_name_collision` (tracked default / existing /
  refuse; refuse pre-checks every unit and corpse and changes nothing).
  `!system set` of such a rule (`_rename_system_var`) also renames the
  system's default_clamps / default_entity_vars and the engine formula
  rules still in their default text (death_condition, the kill / revive
  effects, atb_charge_formula; a GM's own formulas are left as written),
  and refuses a name another var rule already uses (741-742).
- **`Entity.write_var` / `remove_var`** are the only way to change vars:
  vital vars are coerced to finite whole numbers or refused, the team var
  is stored as text (`team_text`: 1, 1.0 and "1" are one team, true is
  "true"; a list / dict refused, nothing nests under it; also in
  `checked_unit_vars`), nothing nests
  under a vital, vitals can't be deleted (`allow_protected` only for the
  property setters), reserved paths (x / y / name) are refused, a footprint
  write must fit (`check_body_fits`), then clamps, var hooks and the death
  check run. Wholesale var sets (spawn, summon / part / segment templates,
  transform) run `checked_unit_vars` instead.
- **Every store** (unit vars, team data, match vars, tiles, zones, statuses)
  goes through `_own_value` (deep copy, string dict keys, JSON values only),
  `check_store_path` (no empty path segment) and `check_no_value_ancestor`
  (no `k.x` while k = 5). Status number fields (level, duration) via
  `checked_status_value`. A stored value is bounded: nesting depth
  `STORE_DEPTH_LIMIT`, total items `STORE_SIZE_LIMIT`, integer digits
  `STORE_INT_DIGITS` (a value past them couldn't be saved or printed).
- **Unit ids** follow `ID_RE`; `RESERVED_IDS` (self / this / current /
  parent / me / match) and ids `entity[X]` would read as something else
  (`unreachable_id`: hook and action bindings such as target / actor /
  rider, Python keywords, True / None) are refused at creation
  (`Entity.__post_init__`) and as template names; `mint_entity_id` skips
  them. A digits-only id works: `entity[123]` reads unit "123". Ids that
  aren't identifiers (`orc-1`) are read with `entity['orc-1']`. Counters
  go on through `logic.numbered_id(base, n)`: `orc2`, and `mk2_2` for a
  base ending in a digit (user call: `mk22` read as a copy of `mk`; a
  digits-only base keeps the plain counter, since `entity[2_2]` is the
  number 22), at every site that numbers ids: `mint_entity_id` (summons,
  template spawns, parts), `!ent clone` with several copies, prefab
  stamps, zone names (1553).
- **`default_entity_vars`** (`!defvar`) fills MISSING vars at spawn, before
  vital validation; `!ent add` / template values win. With
  `default_vars_existing_units` on (default; user call, 1747-1748) a new
  default, or one given another value, also fills the units, parts and
  corpses in play that lack the var (`Match.sync_default_vars`, last in
  `apply_system_rules(sync_defaults=True)`, as default passives, §7.2):
  through write_var with var hooks silent (`VAR_HOOKS_SILENT`), clamps and
  template tracking off, a unit that can't take it (no room for a
  footprint, a var schema) named in the reply. A value a unit holds stays,
  the old default's too, and removing a default takes no var away: a var's
  value is play state (0 mana may be mana spent). A path taking over a
  removed path's value in one edit is a rename (`!var rename ... system`)
  and fills nothing.
- **Var schemas** (#192, 1518-1520): the system library `var_schemas`
  (`!system schema list|set|remove <system> <var_path> <type>
  [choices=] [min=] [max=]`; read live, never copied into a match, like
  var_labels) says what a unit var holds when it exists: `number`, `int`
  (5.0 stored as 5), `text` (choices), `bool`, `list`, `dict`, `unit`,
  `any`; `min` / `max` a number or a var path read from the unit (or
  from inside the value being written). Paths are dotted with `*` for one
  segment, or `*.<key>` at any depth (`logic.SchemaSet`, `schema_check`).
  Engine vars (VAR_NAME_RULES' names) and x / y / name / map take none.
  `Match.schema_checked` holds a write to it per the rule
  `var_schema_mode` (refuse default / warn / off): `Entity.write_var`
  (after the store checks and the clamps, so a clamp can bring a value
  within the schema; 1630), `Entity.spawn` (not a revive: a schema added
  since changes nothing), `apply_statblock` (transform),
  `corpse_var_set`, and `_library_schema_check` for template / prefab
  saves and imports (the channel's system; a `unit` schema takes any text
  there). `Match.var_schema_set` compiles the chain's schemas once per
  state of it (`mgr._schema_cache`, keyed by each layer's dict identity,
  size and hides; None when there are none: a write costs a chain walk).
  A schema edit's reply and `!system lint` name the values in play that
  break one (`Match.schema_violations`, any mode). Team, match, map, zone
  and tile data aren't covered (user call, for now).
- **Clamps** (entity + system `default_clamps`, `!clamp` / `!gclamp`; a
  bound is a number or a var path wherever a clamp arrives, `ClampSpec`): hard
  always clamps; soft engages only when a write crosses from the legal side
  and stays dormant past the bound; max applied before min. The default soft
  clamp caps hp at max_hp. `!clamp why <eid> <path>` (host read,
  `Match.clamp_why`, #487) names the clamp in force (the unit's own
  shadowing the system's), each bound's value and whether the value is
  within, dormant past a soft bound or past a hard one (1335).
- **Aliveness:** `alive_condition` rule (empty = hp > 0 or indestructible);
  the death PIPELINE uses `death_condition` (+ per-unit `__death_condition`,
  `death_condition_mode`). A condition of the shape `entity[self].<path>
  <op> <number>` over a stored number (the default death condition,
  typical grant and per-unit / held watcher conditions) is read natively
  (`logic._simple_var_test`) instead of building a formula namespace,
  which costs ~2 ms (X15); anything else runs the formula, including a
  number with leading zeros or leading whitespace, which the formula
  engine refuses (L42). `exists(eid)` is true for any unit in the match (a
  destroyed body part too; a corpse is `has_corpse`), `is_alive(eid)`
  follows `alive_condition` (1172). `!ent why <id>` (host read,
  `Match.alive_why`, #408; a corpse too) names the vitals, the aliveness
  test, the death condition with its source and value, a part's destroyed
  latch and the death result (1335). A unit made at its death condition
  dies at the end of `Entity.spawn` on every route (a copy of a sized
  unit, sizes off, a clone, snapshot or transfer of a unit a `deaths:
  end` action just hit; a revive aside), its death held with the others
  under a hold (L133, user call, 1486).
- **Data warnings** (#483, #484, #371; rule `data_warnings`, default on,
  1337): `write_var` surfaces `Match.data_write_warnings`: a `__` key one
  close name away from an engine var (`ENGINE_UNIT_VAR_KEYS`, through
  `near_names`; a GM's own `__` key says nothing), and values the engine
  can't use (an action's `target` / `reacts_on`, a modifier's `op`, a
  seat's `capacity`, a shield's `amount` / `priority` under the
  temp_hp_sources roots; malformed values only, never a missing field;
  stored snapshots skipped). A unit arriving (`Entity.spawn`, a partial
  given) with formulas calling a `!func` the match lacks is named with
  each formula's path (`arrival_notes`, `unit_formula_texts`,
  `formula.unknown_calls`). An action formula that can't compile is named
  when it is written, when a unit arrives with it and when a template or a
  default var holding it is stored (`formula_index.stored_problem` /
  `broken_slots`, `ACTION_FIELD_MODES`; 1624); an action or stored formula
  written on a unit that calls a function the match lacks is named too
  (1690). A direction written to a `facing` var is answered with `!ent
  face`. Each is tagged as a line about the unit, so a
  team view that can't see it drops it, and said once per command
  (`logic.WARNED_ONCE` / `warn_once(key)`, a set `_run_top` gives each
  outer command). A footprint side that isn't a whole number of 1 or more is
  named too. Zone and tile data (71, 1705): `Match.cell_data_problem` (a
  block / opaque / move_block formula with an error, an `expires_in` that
  isn't a number, an `expires_into` the match lacks, a tile hook that
  doesn't exist or can't run) behind the commands' own warnings
  (`_cell_data_warning`, whatever the rule says) and, under the rule, a
  formula's tile_set / zone_set (`surface_cell_data`, a private line).
  `status_immune` written as a value per status, `status_resist` as a plain
  value and a `passives` entry at the top of a unit's vars (never run) are
  named too (73, 1730). A typed `1` / `true` in a program field (an action's
  body / before / after / prepare, a held passive's or watcher's formula, a
  `formulas` entry) is kept as its text (`vtt_commands._program_field`); an
  action's `cost` isn't one, GMs keep numbers under it.
- **New vars are held to write_var's checks** (71, 1704): a var given
  before its unit is in play goes through `logic.checked_new_var` (reserved
  paths, partial markers, nesting under a vital / team / size number, the
  derived size pair, tags, glyphs, sprite effects, held passives; `!ent add
  key=`, `!defvar add`, spawn overrides, a corpse's `corpse_var_set`), a
  template's through `check_template_looks` (`!template set` / `import`).
  A NEW route that stores a unit's vars calls one of them. Formula summon /
  transform dicts stay lenient on glyphs and effects: they carry stored
  snapshots.
- **Commands:** `!ent` add / remove / rename / info / dump / diff / set_var /
  set_vars / unset_var / hp / init / tp / move / push / pull / swap / face /
  kill / revive / clone / copy / transfer / transform / revert / status /
  group / action / store_entity_into_var. `!ent info <id>` is the
  player-facing description, `!ent info <id> short` the card (§7.22).
  `!ent add ... [key=value ...]` gives the unit starting vars (a dotted
  key nests), set before it spawns like a template's values (no var
  hooks; a vital given in its place and as `key=` refused; `facing=left`
  turns the unit, 1767); a unit added
  without an initiative is named in the reply as outside the turn order,
  and `!turn next` on an empty order names the units outside it and the
  ways in (`_no_turn_order_text`; #434, #538, 1192).
  A `group:<name>` form runs per member, a member's refusal a ⚠️ line;
  when every member refuses it ends with a ❌ line, so a strict batch
  stops (L55).
  `!ent hp` SETS by default (`5`, `=-3`, `max`, `$(...)`);
  a leading sign changes (`+5` heals, `-5` damages); one `write_var`, hook
  output and deaths reported (633-634, 647). `!ent set_vars <id> k=v ...` is
  one all-or-nothing undo step (684); the unit's death check runs once,
  after every var is written (`_death_check_deferred_ids`), and a rollback
  drops the lines its writes surfaced. `!ent set_var` coerces only lowercase
  `true` / `false` to bools and keeps `inf` / `nan` as text. A value that is
  a whole JSON object or list is stored as data (user call, 1638), here and
  wherever a command stores a typed value (`_parse_scalar(token, field)`:
  spawn vars, team / match / map / zone / tile / status data, default vars,
  template edits), with or without quotes around the JSON (`_json_span` keeps
  an unquoted one as one word); a formula field (`FIELD_MODES`) keeps its
  text, and a word that looks like a JSON object or list and isn't one is
  stored as text with a ⚠️ naming why and the list to type. A list or a dict
  typed the way replies print it (`['sword', 3]`, `{'open': True}`) is data
  too (`logic.typed_data`, every typed JSON value goes through it; 1763);
  under a `formulas` key only a record of params / body / description is
  data, anything else the formula's text.
  `!ent get <id> <path>` (a player read) prints one var or subtree (a dict
  as JSON) through the channel's view and the reader (§7.22): a private
  var reads as missing, and for a non-host `__` keys read as missing and
  leave subtrees. `!ent var_add <id> <path> <n>` / `var_move` / `var_copy
  <id> <path> <dest id> <dest path>` are the typed container helpers
  (undo steps; a player's go to the approval queue) (1178).
- **Stores** (#436, user design, 1404): a store name stands where a unit
  id goes in the container helpers (`var_add`, `var_move`, `var_copy`,
  `item_add` / `item_consume`, `var_sum_field`, `var_keys`, `var_sum`,
  `var_clear`, and the single-value readers `var_get`, `var_has`,
  `var_count`, `var_has_key`, `var_max_key` / `var_min_key`,
  `var_pick_random` through `formula._other_end`, a corpse's id too, a
  store's `__clamps` not counted, 1446; `!ent
  var_add|var_move|var_copy|clear_var`, either end of a move or copy):
  `team:<t>` (team data), `zone:<name>` (a zone's data),
  `map:<name>` (map vars), `match` (match vars; `match` is a RESERVED_IDS
  entry). Tiles aren't stores. `logic.parse_store_ref`,
  `Match.store_root / store_read / store_write / store_delete` (the
  store's own writer: `team_set`, `Map.zone_set_path`,
  `match_var_write`, `map_var_write`); formula.py reaches either kind
  through its "end" helpers (`_var_end`, `_end_read`, `_end_write`,
  `_end_delete`; a corpse is the third kind). Store writes fire no var
  hooks; a missing zone or map is refused, a team store is made on its
  first write. `vtt_commands._ent_store_end` checks the view (a zone the
  view can't see, a team's data under team_data_visibility). `!ent
  store_entity_into_var` takes a store too (a bench of creatures in team
  data), and Tab completes store names and their paths
  (`completion._STORE_SLOTS`, 1764).
- **Store clamps** (#364, 1405): each store keeps its own clamps:
  `__clamps` (`STORE_CLAMPS_KEY`, `store_clamp_key_error`: no other write
  may touch it) in team data and map vars, a `clamps` field on a zone
  (plus its definition's, read live, the zone's own path winning; `!zone
  def clamp <d> <path> ... | remove <path> | list`), `Match.clamps` for
  the match (saved). `!clamp add|remove|list <store> ...`
  (`_clamp_store`); every store write applies them
  (`Match._store_clamped`, `_apply_clamp` with the store's root, so a
  bound path such as `max=max_hp` reads the same store). The writers
  report the stored value (`!team set`, `!zone set`, team_add).
- **Container helpers** (the engine has no inventory concept): `var_add`,
  `var_move` (looting), `var_copy`, `var_sum_field`, `item_add` /
  `item_consume` (drops the container at 0; `amount_field` rule; an item held
  as a plain number, `inv.seeds = 5`, is its own count, 1710; `var_move`
  onto its own path is a no-op, into its own subtree refused), `var_keys`,
  `var_sum`, `var_clear`, `get`, `keys` / `values` / `index_of` / `unique`
  (547-548, 685-686); list surgery: `take` / `drop` / `slice` (0-based,
  negative counts from the end), `remove_at` / `insert_at` (new lists),
  `reverse`, `flatten` (one level), `zip` (pure, loopable, charged to the
  list budget, 887). keys / values / each / len / pick / shuffle /
  roll_table skip a partial template's `__template` marker
  (`formula._data_items`), as var_keys skips every `__` key. Dict helpers
  (pure, each returning a new dict, 1174): `merge(a, b, ...)` (shallow,
  later wins), `items(d)` (loopable [key, value] pairs), `with_key(d, k,
  v)`, `without_key(d, k)`. Authoring notes: in an item's action `source.<path>` is
  the ITEM's container and `entity[self]` the HOLDER; dict keys are unique, so
  identical items stack through an amount field; `!ent set_var hero
  inventory.potion 99` replaces the whole item dict.
- **`!ent clone`** copies the whole part subtree, strips mount links, refuses
  a body part, and is all-or-nothing (`_rollback_match` on any refusal).
  A clone is a new unit: it has no unit history (`UNIT_HISTORY_KEYS`: the
  actions seen, its passives' per-unit data) and none of the statuses a
  zone, tile or item holds on the source (`drop_zone_held`; where it
  stands and what it carries grant it its own, 1559). A copy (a clone, a
  template spawn, a summon) whose arrival hook moves it gets its parts
  around where it stands then, and none once a hook removed it; a segment
  whose leader a hook removed follows the next one ahead (`live_follow`);
  the replies name a unit gone or dead on arrival (`_stands_at`, 1595).
  Without coordinates (#590) each copy lands on the anchor nearest the
  source's body centre where its whole body fits, clear of the source
  (`_clone_spot`: `_nearest_fit_cell`, the dismount search, ties by row,
  its `fits` test placing the copy's located parts at their offsets, K4,
  1234);
  `count=<n>` copies (at most summon_event_limit), `near=<r>` bounds the
  search (1188).
- **Summons** (`Match.summon_entity`): `summon(template, x, y)` /
  `summon_near(..., radius)` / `summon_from(path, ...)` turn an entity-shaped
  dict into a unit (id minted from its name, footprint placement, parts /
  segments keys, on_entity_spawned), bounded per command by
  `summon_event_limit` (free-cell searches walk only the on-map cells of
  each Chebyshev ring, `_ring_radii` / `_ring_cells`); `entity_snapshot(eid)` and `!ent
  store_entity_into_var` make such a dict (identity and links stripped:
  id, x, y, `part_of`, `mounted_on`, `mount_slot`; a summon also drops
  `__follows`, so a snapshot of a rider or a segment summons a free unit);
  `remove_entity` despawns. A snapshot (`capture_statblock`, also the
  transform stash and a transform into a live unit's form) holds the
  whole part subtree, segments included, at offsets from the anchor, so
  a summon or transform rebuilds the body around the new unit
  (`_apply_statblock_parts`; a part id under the unit's follows the new
  unit's, another is kept or minted anew, 830). Server templates (§7.17)
  build on the same
  path. Every summon function returns the new unit's id (`stamp_prefab`
  the new top-level ids), so an action acts on what it summoned; a summon
  with a lifetime is a status the action applies, whose on_removed hook
  despawns it when `removed_by == 'expired'` (1089; idea #11 struck).
- **Occupancy:** one unit per cell, except units with the `__cell_stackable`
  var; `cell_entity` names the blocker, `entities_at` everyone covering a cell.
- **Spatial indexes** (#154, 1067-1069): `UnitIndex` (`Match._spatial`,
  runtime-only) files every unit by map, anchor and footprint: cell ->
  ids, bodies over `SPATIAL_BIG_AREA` (64) cells as rectangles, region
  parts tested live. Pure geometry: callers judge alive / stackable /
  glued / mounted on the few units of a cell. `cell_occupant`,
  `entities_at`, the area and line searches (`_alive_at`, `_occupants`),
  `entities_in_zone` and `entities_within` (a box around the body) read
  it. It stays current by marking: `Entity.__setattr__` for the fields in
  `_PLACE_FIELDS` (x, y, map, vars, _match, the link fields), the raw var
  writers `_set_path` / `_del_path`, and the part mode switches; a new
  footprint var name, map size, map list or entities dict object rebuilds
  it; `_rollback_match` resets it. A NEW code path that moves a unit or
  changes its footprint in place without these (a direct `e.vars[...]`
  write of a footprint var) must call `match._spatial.touch(eid)`.
  `Map._zone_ix` (cell -> zone names) refiles a zone on `Map.zone_touch`,
  which every change of a zone's cells or existence calls (a new site
  must too); a replaced `zones` dict rebuilds it. `Map._corpse_ix`
  (`CorpseIndex`: cell -> corpse ids, held part id -> corpse) is built
  from the corpse store `Map.corpses` (a `CorpseTable`, unit id -> record
  with its `x` / `y`) and refiles each corpse the store marks (set,
  removed, `corpse_changed`); `all_corpses`, `corpse_ids_at` and
  `Match.id_taken` (spawn and `mint_entity_id` test one id) read it.
  `UnitFlags` (`Match._uflags`) caches per unit whether its own data
  holds `watchers` and whether a status carries a zone grant's marker,
  for `has_watchers` / `_grants_present`; it and the size sweep listen
  to the same marks (`UnitIndex.listeners`) plus `UnitIndex.notify`
  (`_emit_status_diff`, a wholesale `status` set, a part's old body).
  `Map._zone_index` also files the zones with grants of their own and the
  zones by definition (the grant edits and `def` changes call
  `zone_touch`).
  `FCS_SPATIAL_CHECK=1` makes every lookup compare itself with the old
  scan and raise (`SpatialCheckError`), and runs the full size sweep after
  the narrowed one: run the regression under it after touching any of
  these paths (§5).
- **Unit cap:** `max_entities_per_match` (-1 = none, the default) bounds
  the units a match holds (parts and segments count, corpses don't):
  `Match.check_unit_room` at `Entity.spawn`, and whole bodies are checked
  before their first unit spawns (`_body_count`: `summon_entity`,
  `spawn_template`, a revive with its stored parts, a transform's growth,
  `copy_entity` into the destination, `_apply_statblock_parts`), so no body
  arrives without its parts (891).
- **Shields / temp hp:** named absorb pools under the roots in
  `temp_hp_sources` (default `shields`; per-unit `__temp_hp_sources`), each
  `{amount, priority, tags, not_tags}` or a number (`tags` a tag filter,
  §7.20). `absorb_damage(eid, n, tags)` drains matching pools highest
  priority first and returns what
  penetrates (the GM applies it to hp); `shield_total`. Decay is GM-composed
  (440).

### 7.2 Passives, hooks, events, watchers

- **Passives** (`Passive`, `!passive` per unit, `!gpassive` global, `!team
  passive` per team, `default_entity_passives`): `when` is a HOOK_NAMES entry
  or `event:<name>`. Every fire site runs `Match._ordered_passives(target,
  pred)` (via `_run_ordered`): the global, the target's team and its own
  passives in one list, highest `priority` first (`Passive.priority`, any
  finite number, default 0; `priority=` on every passive add, `!passive /
  !gpassive / !team passive / !defpassive priority`), ties in the old order
  (globals, team, own, each as added). An own passive is skipped once its
  unit is gone (ghost firing, §5) (882); once a passive removes or kills
  the hook's unit, the rest of that hook's passives, global and team
  ones too, don't run on it, while a hook fired for a unit already gone
  (on_death, a despawn) still reaches its globals (937). A passive's or
  status hook's lines (`fired on <unit>`, its result or error) are tagged
  as lines about the unit it fired on (`logic._hook_line_tag`: where it
  stands, else its corpse's cell), so a channel whose view can't see it
  drops them (987); a tile's or zone's hook lines (`fired for <unit>`)
  the same way (`Match._hook_lines_about`, 1159), and also carry a
  STATUS_HIDE_RE marker naming the team views that can't see the zone or
  the cell (`seen=`, V38). A unit gone from the match (`Match._gone_units`:
  its name, cell and map when it left, runtime) is judged in name markers,
  dice rolls and group pieces by its corpse, else by that cell, and named
  by that name (V37, L79). The reply filter runs inside a vision pass per
  match (X33: 20 s at 4000 units before).
- **Several hooks per passive** (#489, 1268-1269): `when` may list hooks
  joined by commas (`on_turn_start,on_revive`), on every passive add;
  `logic.passive_hooks` checks the list (an empty word, a hook twice, or
  on_var_written beside a var event it already covers is refused) and the
  Passive keeps it as `hooks` (`when` stays the joined text, so saves keep
  one string). Every fire site matches with `Passive.fires_on(hook)`
  (never `p.when ==`); `fire_hook` binds `hook_name` for every hook, so
  the body tells which fired, and a multi-hook passive's fired / error
  line names that hook. A target is one path taken as written, so one
  with a `*` is refused (`logic.watched_path_problem`; a clamp's path too;
  1663). Listed and removed once; target / scope apply to
  its var hooks (`Passive.var_hooks`), and an add giving either to hooks
  that have no path is refused (`logic.check_path_hook`, 1669).
- **Template hooks** (W22, user design, 1279-1281): `on_template_applied`
  / `on_template_removed` fire when a partial template's live marker lands
  on a unit or leaves it, one event per marker (`template_marker_list`),
  applied outermost first, removed innermost first, with `template_name`,
  `template_path` (the container, '' = vars root), `applied_by` /
  `removed_by` and the container as `new_value` / `old_value`; target= /
  scope= filter the path (`PATH_HOOKS`, `Passive.var_hooks`).
  `Match.template_change` compares the old and new markers by path and
  name (write_var / remove_var walk only when either side is a dict). The
  route is `logic.TEMPLATE_ROUTE` (`template_route` / `template_routed`,
  the outermost wins; `_outside_derivation` clears it for a hook's own
  writes): give (removed + applied even for the same template), spawn
  (template spawns, summon_template), summon, clone, copy (var_copy,
  `!ent copy`), move (var_move: applied at the destination, removed at
  the source), stamp, add and take (a layer, §7.18), write (removed_by
  replace), delete, resync (both,
  for every marker; its own writes quiet), transform / replace / revert
  (the two forms compared once the new body stands, the stash left out).
  `Entity.spawn` fires applied for the partials the unit arrived with
  (taken before on_entity_spawned: a hook's give reports itself once,
  #7), after its held grants settle (#8: the hooks read the statuses an
  item or class holds, as after a give; 1316). A write or delete that
  settles held grants passes on their lines before what its template
  hooks surface (`_surface_mark` / `_take_surfaced`, L59, 1324); a revive
  (REVIVING) and a transfer (`TEMPLATE_QUIET`) fire nothing, nor do a
  death, a despawn and a detach (user calls). Corpses fire nothing (on
  hold, idea #623). They share var_hook_recursion_limit.
- **Held passives** (#411, #208, user design, 1298-1300): passive
  records kept in data, `passives: {<id>: {when, formula, priority,
  target, scope, extra_turns}}` (`logic.PASSIVES_KEY`,
  `held_passive_spec`), fire as the bearer's own while it holds them: a
  status's (`status_field`, so instance key, definition, level entries
  merged by id; fired whatever the status's visibility) and an item's
  (`passives` under the `passive_sources` roots, default `equipped`,
  per-unit `__passive_sources` / `_add`; the vars root never counts).
  `Match.held_passive_entries` lists them (source `status:<name>` in
  gain order, then item container paths in var order, each with the
  problem that keeps a broken one from running), `held_passives` gives
  Passive objects cached in `_held_passive_cache` (runtime, rollback
  preserve list) carrying `held = (source, status)`;
  `_ordered_passives` takes them as kind `held` after own (ties: global,
  team, own, status, item), skipped once the unit is gone. Bindings
  `passive_source` (the status name or the container path) and
  `passive_status` (the status name, else None); `status_name` /
  `status_level` were taken by a hook binding and a function.
  `UnitFlags.HELD_PASSIVES` marks units whose sources hold `passives`.
  Reading is lenient; a raw write is refused only for a value that can't
  run (`held_passive_write_problem` in write_var: an unknown hook, a
  formula that doesn't parse, a bad scope / priority), so a record can
  be built a field at a time. `!status passive <name> add | remove |
  list | clear` (and `!status level <n> passives ...`, `!system status
  passive`); `!passive list` shows held passives under their source
  through the channel's view (`_held_passive_entries_seen`), `!passive
  remove` refuses one, naming where it lives; lint and prefab checks
  read them.
- **Default passives** (`default_entity_passives`, `!defpassive`): copied
  onto every unit at `Entity.spawn` (`_apply_default_passives`). With
  `default_passives_existing_units` on (default; #221, user call, 1091-1092)
  a change of the list also reaches the units already in play:
  `MatchManager.apply_system_rules(m, sync_defaults=True)` diffs the old
  and new lists (`Match.sync_default_passives`): an added id goes onto every
  unit, part and corpse body lacking it, a removed or changed one comes
  off / is replaced where the copy still equals the old default (a unit's
  own passive under the id, or a copy edited on the unit, stays); nothing
  fires. `sync_defaults` is passed where the systems themselves changed
  (`refresh_match_rules`, `!system undo` / backup restore through
  `_switch_systems`, a replayed `systems` entry, a crash rollback
  under a kept system edit), never by a load or an undo restore, whose
  units already followed the rules they rebuild.
- **Switching passives off** (#55, 1330): `Passive.enabled` (saved only
  when off); `fires_on` is False while off, so every fire site skips it.
  `!passive | !gpassive | !team passive | !defpassive enable|disable <id
  | all>` (a default passive's change reaches the copies still equal to
  it, the sync reply counting them as updated), listings mark `(off)`; a
  held passive's record takes `enabled: false` (switched in its record,
  `!passive enable` refuses it naming where it lives). Formulas
  `passive_enable(eid, id|'all', on=True)`, `gpassive_enable`,
  `team_passive_enable`, and the twins `passive_add(eid, id, when,
  formula, priority=, target=, scope=, extra_turns=)` / `passive_remove`,
  `gpassive_add` / `_remove`, `team_passive_add` / `_remove` (#394,
  mutating). A silencing status is two hooks calling passive_enable.
- **Passive conditions and data** (#461, #10, 1349-1350): a passive's
  `condition` (`condition=` on every passive add, `!passive / !gpassive /
  !team passive / !defpassive condition`, a held record's `condition`) is an
  expression read before its formula with the same bindings; false skips
  the run with no line (`hook_output` kind `skip`), and the shape
  `entity[self].<path> <op> <number>` is read without the formula engine
  (`_simple_var_test`). A passive's own `data` (`Passive.data`, saved when
  non-empty; `!passive ... data <id> [<path> [<value> | -]]`) is
  `this_passive` in its formulas: one dict for every unit it fires on (a
  held item passive's lives in its record's `data`, written through
  write_var; a status's passive's in each bearer's instance under
  `passive_data.<id>`, `STATUS_PASSIVE_DATA_KEY`). `this_passive_unit` is
  the data it keeps for the unit it fires on (`Entity.passive_data`, keyed
  by `passive_unit_key`: `own:` / `global:` / `team:` / `item:<path>:` /
  `status:<name>:` + id; unit history in UNIT_HISTORY_KEYS, so templates,
  statblocks, snapshots, prefabs, clones and copies leave it out). Both are
  `PassiveDataProxy` / `PassiveUnitProxy` (logic.py), bound through
  `eval_program(action_bindings=, attr_roots=PASSIVE_DATA_ROOTS)`; a
  non-action program may assign an attribute of an attr root (the
  transformer's passthrough). `get(this_passive, key, default)` reads with
  a default (`formula._get` calls a proxy's `proxy_get`). Reads and writes
  from outside: `passive_get(owner, id, key, default=None, unit=None)` /
  `passive_set(owner, id, key, value, unit=None)` (owner a unit id,
  `global`, `team:<t>`). A default passive's copy whose data changed still
  counts as its default when the defaults sync, and an updated copy keeps
  its data (`sync_default_passives`' `bare`). Lint reads the formula and
  the condition with the two roots (`_passive_slots`).
- **Passive error limit** (#463, 1354): `passive_error_limit` (10, 0 =
  off) counts a passive's failed runs in a row in its own data under
  `__errors` (`logic.passive_error_tally`, from `_run_passive_line`; a
  global passive counts all its units together; a run that works resets
  it, a skipped one leaves it). At the limit `_passive_switch_off` sets
  `enabled` false where it lives (own / global / team: the Passive; an
  item's: its record through write_var; a status's: the instance takes a
  copy of the status's `passives` with that record off, so later
  definition edits no longer reach that bearer's copy) and the error line
  gains a ⚠️ naming how to switch it on. The count is written in place
  with no var hook or status event (`passive_data_write(quiet=True)`, L64:
  a failing on_var_written item passive saw its own count as a write); the
  held-passive cache keys `enabled` with the record's other fields
  (`HELD_PASSIVE_FIELDS`). A failing passive's own say() lines read before
  its FAILED line, a status tick's before its countdown (`_surface_mark`).
- **Var hooks** (`on_var_*`, `on_var_written`, `on_var_write_attempt`): run
  bottom-up for subtree writes; `self` is the unit whose var was written
  (`this` / `current` the unit whose turn it is), and the
  extras carry changed_key / old_value / new_value / intended_value /
  was_clamped. Status hooks bind `self` = the affected unit. Recursion capped
  by `var_hook_recursion_limit` (default 64: past about 170 levels Python's
  stack, raised to 3000 frames by formula.py, runs out first, and `_run_passive` turns that RecursionError into
  a ⚠️ ending the chain, no crash entry, X22); `var_hook_warning_verbosity`
  (off / minimal / detailed). The hooks an engine write or spawn fires run
  outside the engine's own scopes (`_outside_derivation` resets
  SIZE_DERIVING, TEMPLATE_TRACK_OFF and PLACEMENT_IGNORE): a resync's hooks'
  writes are tracked, a stamped rider's spawn hooks can't place a unit on
  its vehicle (S15, S17, 1020).
  A write inside a hook runs no death check in the middle of the chain:
  `Match.note_hook_write` records its unit with its kill credit, and
  `settle_hook_deaths` runs the checks when the outermost write ends (after
  the outer unit's own), also after the template hooks of a spawn, a resync
  and a transform; an hp change a hook makes on another unit is an
  `hp_change` log entry (1719: a raw hp write in a thorns or twin passive
  left its victim standing alive below 0 hp until its next change).
- **Turn / round hooks** fire for the acting unit; its attached parts fire
  only their OWN passives (`own_only_targets`). Movement hooks per footprint
  cell (`fire_footprint_tile_*` / `fire_footprint_zone_*`) plus
  `on_entity_step` per step; a hook that moves units again nests at most
  `move_hook_recursion_limit` deep, and one chain (an outermost move and
  every move its hooks set off) makes at most `move_hook_event_limit`
  (500) moves with hooks (`move_hook_level`, counted in
  `fire_entity_moved`; past either, moves fire no hooks, with one ⚠️ per
  limit per chain in the reply and on the console; re-stamps always run;
  each `transfer_entity` hop counts for depth) (875). Lifecycle: on_entity_spawned,
  on_entity_despawned (every non-death removal, fired BEFORE the unit
  leaves; `Entity.remove(despawn=)` returns its log), on_death / on_revive,
  on_entity_moved, on_entity_changed_map, on_map_vehicle_moved / on_map_vehicle_death (§7.8), on_mounted / on_dismounted, on_turn_skipped (`skip_status`), on_kill, on_part_destroyed, on_zone_* / on_tile_* (below), on_status_*,
  on_action_used / on_action_failed / on_action_used_on_target (their lines
  surface, and an action they start counts toward action_recursion_limit:
  `action.fire_action_hook`, 1613).
- **Movement context** (#390, #386, 1266-1267): `logic.MOVE_KIND`,
  set by each moving verb for its own extent (`_move_kind` decorator:
  `Entity.tp` tp, `move_dirs` / `move_group_dirs` walk, `push_entity` /
  `pull_entity` push / pull (their inner walk passes `move_kind=`),
  `swap_entities` swap, `move_to_map` map, `_zone_step_once` zone, a
  rider ejected by its vehicle's fate or carried into a zone by its
  moving vehicle (`carry_riders`, §7.10) carried, a unit boarding `mount`
  and getting off `dismount` (§7.10), a landing unit `arrive`
  (#557); a redirected driver keeps
  the kind), is bound as `move_kind` in on_entity_moved / on_entity_step,
  the tile and zone hooks and the unit-side hooks. `fire_tile_hook` /
  `fire_zone_hook` wrap `_fire_tile_hook` / `_fire_zone_hook`: after a
  tile's on_enter / on_exit / on_stop (per cell) and a zone's boundary
  on_enter / on_exit / on_stop (once per body crossing, a moving zone
  too) they fire the unit's own `on_tile_entered|exited|stopped` /
  `on_zone_entered|exited|stopped` passives (`UNIT_TILE_HOOKS` /
  `UNIT_ZONE_HOOKS`, `_unit_side_hook`, which returns at once when no
  passive listens), whether or not the tile or zone holds a hook;
  bindings tile_x / tile_y / tile_map, zone_name / zone_map (tags are
  read with `zone_tags()` / `tile_tags()`, functions of those names).
- **Arrival hooks** (#557, user design, 1420-1421): rule
  `arrival_fires_enter_hooks` (off). On, a unit landing fires what a
  teleport landing there would (`Match.fire_arrival_hooks`: tile on_enter
  / on_stop per body cell, zone on_enter / on_stop once per body and
  on_cell_enter / on_cell_stop per cell, the unit-side passives; move_kind
  `arrive`; glued and region parts and hidden riders fire nothing, a
  located part or segment its own cells), after on_entity_spawned.
  `Entity.spawn` records its unit in `logic.ARRIVALS` right after it joins
  `entities`; `held_arrivals(out)` (module level, `_holds_arrivals` on
  `Entity.spawn`, `summon_entity`, `spawn_template`, `revive_corpse`,
  `copy_entity`; the clone loop, a prefab stamp before `prefab_stamped`,
  a template spawn after its on_spawn code) fires them once the outermost
  body-building call ends without an error; `_quiet_arrivals` on
  `apply_statblock` drops a transform's new parts. A zone appearing over
  units (`zone_cover_before` / `zone_appeared`, `zone_made` for a new one:
  `Match.zone_add_cell` / `zone_fill_rect`, `anchor_zone` (a status aura's
  holder enters its own aura), `!zone place`, `zone_place`, `zone_spawn`,
  `!zone copy`, expires_into, a stamp's zones) fires on_enter (when it
  covered none of the unit) and on_cell_enter per cell gained, then on a
  unit it didn't cover on_stop / on_cell_stop, `zone_created` bound; a
  tile placed under a unit (`place_tile_template`, `!tile set ...
  _template`, tile_set) fires its on_enter / on_stop there (`tile_appeared`,
  `tile_created`). move_kind is None in both; units whose own arrival is
  still held are skipped. An aura's re-stamps, `zone_shift`, a stamp's
  tiles and a transform stay quiet.
- **Hook chains** (63, 1598): the recursion limits bound how deep hooks
  nest; `hook_chain_limit` (1000, ceiling) bounds how many one hook sets
  off in all: a passive writing the var it watches twice doubles at every
  level and froze the bot. `logic.run_in_hook_chain` runs every hook's
  formula (passives, status hooks, events, tile / zone hooks, damage steps,
  vehicles' and carried maps' death effects, a formula's `kill()`): the
  first of a chain is free, each one set off inside it counts, and past the
  limit they don't run, with one ⚠️ in the reply and on the console. Hooks
  one after another are chains of their own. A NEW fire site goes through
  it.
- **Exits once** (63, 1592): a tile's on_exit and a zone's on_exit /
  on_cell_exit (and the unit-side passives) don't fire again for a unit
  whose exit of that cell or zone is under way (`logic.EXITS_UNDER_WAY`): a
  hook that moves the leaving unit set itself off 16 times.
- **Event bus:** `emit(name, payload, target, zone=None)` / `!emit ...
  [zone=<zone>]`. Global handlers
  fire ONCE (self = target, else unbound: `self` never falls back to the
  turn unit, `this` is that unit, 1422); a directed event also
  fires the target's team + own handlers. Zones answer too (#438, 1407):
  a zone's or its definition's `event:<name>` hook (`is_zone_hook`,
  `!zone hook` / `!zone def hook`; emit() returns the handlers that ran,
  `Match.event_handlers_run`, 1619) fires once per emit after the
  passives, maps in order and zones in creation order (a zone deleted
  meanwhile skipped), self = the target else unbound,
  `zone_name` / `event_name` bound (`_fire_zone_hook(extra=)`); `zone=`
  fires that zone alone. Payload via `event_get` /
  `event_has`; `event_name` binding; `event_recursion_limit`.
  `declare_winner` emits `match_outcome` (winner / reason / round) — the bus
  was chosen because `fire_hook` runs globals once PER TARGET unit
  (437-439, 568).
- **Watchers** (`!watch`, `Match.watchers`): an expression condition +
  program effect, EDGE-triggered (false → true), polled after each
  top-level command settles and re-checked until a pass fires nothing
  new (a chain settles in the command that started it and shares its
  undo step), at most `watcher_chain_limit` passes (a ⚠️ when it stops a
  loop; the rest of the chain waits for the next command that CHANGES the
  match, `_watcher_backlog`: a read doesn't run it, and `!match replay`
  doesn't poll); `once` removes after firing; `last` serialized; a malformed
  condition reads as not met (427-428, 826). Switching off (#55, 1331):
  `!watch enable|disable <name|all>` / `watcher_enable(name, on=True)`
  set a match watcher's `enabled` (`Match.set_watcher_enabled`; `!watch
  list` shows off); off, the poll skips it, and on again it re-arms
  (`add_watcher`, `spent` kept), so a condition already true waits for
  the next false → true edge (user call). A held watcher's `enabled:
  false` skips it and keeps no state (switched on, its unit is first seen
  without firing); a value that isn't a bool is named by `!watch held`.
  `Match.add_watcher` arms one
  (its condition read and recorded, so one already true fires next time).
  **Per-unit** (#149, `each`, 975-976): the condition is read for every
  living unit (body parts too; `tag=<filter>` narrows, checked before the
  formula) with self = the unit, each unit's edge in the watcher's `units`;
  a unit read for the first time (a summon, a revive, present at add) is
  recorded without firing, a dead or removed one drops out; `once` removes
  the watcher after its first unit (effects run in turn order), `once_each`
  lets each unit fire once (`spent`). **Held** (977-979): a `watchers` dict
  (`logic.WATCHERS_KEY`, name -> {condition, effect, once}) on the unit,
  in containers under the `watcher_sources` roots (default `equipped`,
  per-unit `__watcher_sources` / `_add`, as modifiers), in a status
  (`status_field`: instance data, definition, level entries) or in its
  team's data (`Match.held_watchers`, each with its source label and
  `watcher_spec_problem`); read with self = the holder, `watcher_name` /
  `watcher_source` bound (an item's path: `item_consume(self,
  watcher_source)`); edge state in `Match.watcher_state` (json [holder,
  source, name] -> last / spent; serialized, undone), never in the vars,
  so a reading writes nothing on the unit; `once` = once per holder. One
  pass records every edge first, then runs effects (match watchers, then
  held, units in turn order, skipping a unit gone or dead since its
  reading). The per-unit readings (one ordered list: each watchers' units,
  then held) share the owner limit `watcher_unit_checks` (2000, ~1 ms
  each); past it a poll reads the window after the last poll's
  (`Match.watcher_cursor`, saved, undone) and the rest keep their state
  with a ⚠️, so every reading comes round (X17; a replay under another
  limit can differ). A held watcher whose item or status an earlier
  effect of the poll removed doesn't run (L41). What a watcher held by or
  read for a unit prints (its effect's lines, its error note) is tagged
  as a line about that unit (`logic.SURFACE_UNIT_TAG`, applied by
  `surface_log`; `Match.unit_tag` / `tag_lines`), so a channel whose view
  hides it drops them, and `!watch show` lists only units the view shows
  (V14, 986-987). Polled when
  `Match.has_watchers()` (any watcher, stored state or a unit holding
  one; the units whose own data holds one come from `UnitFlags`, §7.1,
  a status definition or team data holding one is read live, 1072). A system's `watchers` library (`!system watch`, 980) arms its
  entries in each new match (`watcher_definition` / `watcher_add_args`);
  `!match sync watchers` re-arms changed ones. Formulas `watch_add` /
  `watch_remove` (mutating), `watch_exists`, `watchers_of(eid)` (981).
  `!watch held <eid>` lists a unit's watchers, broken entries named (982);
  `!system lint` reads held, team, status and library watchers.
- **Output:** every formula-driven change hands its log to
  `Match.surface_log` (action buffer, else the command's `FORMULA_LOG_SINK`),
  shown at the end of the command in order (651); an action's buffered
  lines go out as one reply (one Discord message). What a hook prints
  stands right under its own fired line (user call, 1697): each fire site
  (passives, tile / zone hooks, status ticks, schedules, death effects)
  takes a mark (`_surface_mark`) before the run and returns its lines with
  what was surfaced since (`Match.said_with`; a failure comes after what was
  said before it). A ⚠️ line a reply holds several times (one per step of a
  walk) prints once, where it first stood, with `(×N)` (`_folded_warnings`,
  1765, 1773). The
  engine's own lines (a death, a revive, a packet, a
  unit put down) are in the returned log too, where they happened: a
  death's line before its on_death hooks, a packet's before what its writes
  set off. A NEW fire site does the same, and a new engine line goes into
  the log it belongs to.
- **Player-facing lines** (#215, user design, 1083-1088): `say(text, ...,
  about=, private=False, name=value)` and `print` (the same function)
  and `say_to(team, text, ...)`, mutating (refused in `$()`: a player's
  argument could forge lines). Fields as `fmt()`; in a text without a
  {0}-style field the positional values follow it, spaces between, as
  Python's print (user call, 1570: they were dropped). A field without an argument reads
  the formula's own name: a local, what its action or hook binds
  (`{target}`, `{killer}`), a `!func`'s parameter (`_formula_scope`, 1735),
  else a unit's id (`{ogre}`, as `!say` reads it).
  A field may hold a formula when the text is written out in the call
  (`say('{self} reaches level {entity[self].lvl}!')`, fmt() too, `{self.hp}`
  for `{entity[self].hp}`; 1762), or in either half of a conditional text
  (`say('...' if x else '...')`: `_lazy_fields` works out only the half
  picked). fail(), log(), choose(), choose_number() and declare_winner() fill
  the same fields (`_FILLED_TEXT_FUNCS`, `_fill_text`; a word in braces that
  names nothing stays as typed there; 1766).
  `formula.parse_formula` turns it into a named argument of the call before
  any check runs, so the `$()` test, compile checks, lint, `!search` and
  the renames read it as a formula. Every parse of a formula that looks at
  its calls or names goes through `parse_formula`, never a bare
  `ast.parse`: a mutator in a text's braces would slip past the check.
  A value that is a unit
  or corpse id becomes a name marker (`Match.say_name`, `logic.SAY_NAME_RE`;
  `Match.names_unit` says which texts are ids: a unit, a corpse, a body
  part a corpse holds, a unit this command removed, 1688) which the reply filter (`vtt_commands._filter_unit_lines`)
  prints as the channel's view sees the unit: its disguise's name to a
  view it fools, `say_hidden_unit_name` (`someone`) to a view that can't
  see it. `Match.say`: a line is tagged with `about` (default the
  formula's `self`; a unit tag as death lines carry, dropped where the
  view can't see the unit; `about=None` = `SAY_OPEN_MARK`, every view;
  `logic.line_has_tag` keeps a held watcher's or a grant's
  SURFACE_UNIT_TAG off lines that carry one); a public line is also an
  event-log `say` entry (`say_plain_text`: names as they were). A
  say_to() line (`SAY_TEAM_RE` marker) shows only to that team's view
  and a host in a channel without one; no log entry. Private lines
  (`Match.private_lines`) show when `SAY_HOST_VIEW` (set per command in
  `CommandRegistry._run`: the caller is a host or administrator reading
  a channel without a team view); else they wait in `Match.held_says`
  (saved, undo state, at most `HELD_SAY_MAX`) and end the reply of the
  next such command, with the secret reminders. An action's `say_format`
  (`Action.say_format`, `action.say_format_text`, after a successful run,
  about the actor; `!action info` shows it under `Says:`) fills the body's
  locals (`eval_program(locals_out=)`), `{self}` / `{target}` (lists
  joined with commas, a location as its cell), `{<unit>.name}` /
  `.<var path>` (`{entity[self].lvl}` too, `action._unit_fields`; through
  the command's VAR_READER; a disguise's decoys
  aren't read, only the name is per view; a corpse's vars through its
  reader; `.x` / `.y` / `.map` of a unit, corpse or cell) and
  `{args.<key>}`; cells print `(x,y)`, unknown placeholders nothing (1631). The rule `hook_output_lines` (all /
  with_result / none; `logic.hook_output`) decides which `⚙️ ... fired`
  lines passives, status definition hooks and tile / zone hooks print (a
  tile or zone hook now shows `→ value` too); errors always show, under
  `none` as private lines (passives, hooks, ticks, watcher effects).
  `held_says` is undo state but out of the journal hash
  (`journal.HASH_IGNORED`): a CLI `!as view` preview, which the journal
  doesn't record, decides where a private line goes.
- **Schedules:** `schedule(delay, ...)` (round-based; raises under ATB),
  `schedule_on(eid, ...)` (turn-based), `cancel_schedule`; a removed unit's
  schedules go with it. Read with `schedules_of(eid=None)` (names, loopable)
  and `schedule_left(name)` (turns / rounds left, None when gone) (766).
  `every=<n>` repeats (re-armed before its body runs, so a body cancelling
  its own name stops it; `_rearm_schedule`), `times=<n>` bounds the
  firings (needs every=; `times_left`), on `schedule`, `schedule_on` and
  `!schedule round|turn|turns` (#458). `clock='turns'` (#491; `!schedule
  turns <delay> ...`) is a match-level schedule on the turn clock
  (`turns_elapsed`, kind `clock`, `fire_turn`, fired in `_begin_turn` by
  `fire_scheduled_clock`), working under ATB, where the round clock is
  refused. `args={...}` (JSON, stored with the entry) reaches the body as
  `args.<key>` / `get(args, k)` (a missing key reads None;
  `eval_program(attr_roots=)`), so a match-level body names a unit with
  `entity[args.unit]`; a match-level body naming `self` is stored with a
  ⚠️ (`schedule_self_note`: it fails when it runs) (1332). A unit's turn
  schedules travel with `!ent transfer` / `transfer_entity` (copy_entity's
  move; a name the destination holds is minted anew; 1402).

### 7.3 Turns, rounds and ATB

- **`!turn why [<eid>]`** (#367, a player read through the view and the
  var reader, 1334; `Match.turn_why`): a unit's slot, whether it acted
  this round, its initiative and direction, its team's grouping score,
  the units it ties with (within its team under grouping) and how the
  tiebreak var and tiebreaker settle it, the change policy, queued extra
  turns and skipping statuses; under ATB the bar, rate and threshold.
- **Numbered names** (user call, 1718): numbers in a name or an id count as
  numbers wherever names are sorted (`logic.name_key`, `by_name`): goblin,
  goblin2, goblin10, in the turn order's name / id tiebreak, ATB ties,
  distance ties in formulas, the order zones' hooks fire on a cell, lists,
  `!find sort:` and Tab. New code that sorts names uses them; files and
  state keep plain order.
- **Turn order:** sorted by `turnorder_var` per the `turnorder_*` rules
  (direction, `turnorder_tiebreak_var` / `_direction` (a GM var such as
  `dex` or `stats.agi`; a unit without a number there goes after), then
  tiebreaker incl. `random_stable`, team grouping, change policy
  live / deferred; under team grouping the tiebreak var also orders
  tied team slots, read on each team's leading member, and a slot against
  a teamless unit, user call, 960). A write to the tiebreak var and a changed
  `turnorder_*` rule (`apply_system_rules`) re-sort it like an initiative
  write (770). Before the first `!turn next` the pointer sits at
  the top of the order, and every change re-sorts at once (no round to
  defer).
- **A turn's start** runs, whoever starts it (`!turn next`, `!turn set`,
  ATB, an extra turn, a side): the scratch reset, on_turn_start passives,
  turn_start ticks, tile then zone hooks, turn schedules; its end: ticks,
  tile and zone hooks, on_turn_end passives (1577). A line saying a turn
  was skipped names each view the statuses it sees (`Match.skip_note`),
  as the forecast and `!turn why` do (`skips_seen`; 1578).
- **One turn a round** (user call, T3; 1037-1041):
  `turnorder_change_policy` is `live` (default) or `deferred`;
  `immediate` (a re-sort with no memory: a unit crossing the pointer
  gained or lost a turn) and `once_per_round` (a pointer-forward scan
  that sent a unit raised past the acting unit to the end of the round)
  were dropped (user call). Round-based matches
  (`Match._one_turn_a_round`, all but ATB) keep `Match.round_acted`
  (serialized, undo state, cleared at each wrap): the units that had
  their turn this round (started one, were skipped, or got it from
  `!turn set` / `quiet`). `_advance_index` goes to `_next_due_index`
  and wraps only when everyone has acted; `_skip_to_eligible` passes
  over an acted unit. Under `live` (`_live_turns`) the order is
  re-sorted on every change and the next turn is the FIRST unit of it
  that hasn't acted, so a haste / slow on a unit still to act, a unit
  raised past the acting one and a joiner all act this round by
  initiative among the units left, and a unit `!turn set` jumped over
  acts next; a removed actor's turn (`turn_vacated` same / wrap) goes the
  same way (`_advance_index` in next_turn, `_start_current_turn` and the
  skip loop). Under `deferred` it is the first after the pointer, else
  the first before it, so units `!turn set` jumped over act after the
  units ahead (user call: jumping over is a mechanic some games want; a
  "jump, then jump back" belongs to extra turns, #224). An extra turn
  (below) leaves `round_acted` alone; `set_turn` gives the turn whatever
  the memory says. A unit that leaves for good (a despawn, a death
  without a corpse) leaves the memory, so a later unit under its id acts
  this round; a corpse keeps its place, as a revive is the same unit.
  Switching ATB off starts a fresh memory holding the unit whose turn it
  is (user calls, L52, 1147). A saved enum rule value this build lacks is dropped at load
  (`GameSystem.from_dict`, a console note), so the default applies.
- **A round's opening re-sorts** (L116, user call, 1450): an initiative
  change before the round's first turn begins (its on_round_start hooks,
  ticks and schedules: a card deal, a per-round roll) re-sorts at once
  under `deferred` too (`_mark_turn_order_dirty`: nobody in `round_acted`),
  and when the start hooks changed the order the round opens at its top
  (`Match._round_start_resorted`, in the round-1 path, the wrap and team
  turns, where `round_side_order` is taken again).
- **Extra turns granted at a round's end** (L122, user call, 1451): the
  wrap is two halves, `_close_round` (the round-end line, on_round_end,
  round_end ticks, tile / zone round-end hooks) and `_open_round` (round
  memory cleared, the round number, reroll, re-sort, on_round_start,
  scratch reset, ticks, schedules). `!turn next`'s regular advance
  (`_advance_index(may_close=True)`; team `_start_next_side` on a wrap
  before any side passed) leaves the round CLOSING when the queue holds
  extra turns then (`Match.round_closing`, saved, undo state): they run
  as the old round (`round_number()`, `this_round` unchanged), extra
  turns they grant too, and the new round opens once the queue drains; a
  `!turn set` / set_side during them opens it first.
- **Joining and leaving under `deferred`** (user call, 1038, 1040): a
  structural rebuild mid-round (`_rebuild_turn_order` without `full`:
  spawn, revive, death, removal, transform) only drops the gone and
  places the new (`Match._place_joiners`): after the turn's slot,
  before the first unit still to act that the full sort puts after it.
  The slot is the acting unit's; after the acting unit's removal
  (`turn_vacated` same) the slot's new holder, which a joiner can take;
  with `wrap`, the end. An order left out of its sorted form sets
  `_turn_order_dirty`, saved with the match (`turn_order_dirty`), so the
  wrap re-sorts it with `full=True` ("🔄 turn order re-sorted at round
  end.") after a restart too.
- **Turn forecast** (#131 / #27, user design, 1042-1045): `!turn
  forecast [n]` (players read it) and `next_turns(n=None)` (read-only,
  loopable, sees every unit) over `Match.turn_forecast`: the turn under
  way, then n upcoming turns as the rules would run them from the board
  as it stands (no initiative change, no unit joining or leaving): under
  `live` the units still to act in sorted order, under `deferred` the
  frozen order (pointer forward, then units `!turn set` jumped over),
  then each later round (`_sorted_turn_ids(round)` where the wrap would
  re-sort: a pending change, or `random_stable`, re-sorted per round).
  Queued extra turns follow the turn under way, or before the first turn
  the first unit no skips_turn status passes over; a unit the round rests
  on (every unit skippable) is listed again in its round, as the next
  `!turn next` skips it again (L54). Default length: to the end of the next round (round 1 before the first
  turn); at most the owner limit `turn_forecast_limit` (100). The rest of
  the round is read in one pass over the order and stops at n (X24: a
  scan from the top per turn cost the order's length squared). Under ATB
  (`_atb_forecast`) n is required and the bars are extended at their
  rates now, resetting by the threshold; every ATB forecast carries an
  estimate warning (user call), plus a note when atb_reset_formula is
  custom. Queued extra turns are listed as they would start now
  (`_forecast_queue`: a group split by team, the dead left out), and a
  side or group is marked skipped when skips_turn statuses hold every
  unit of it (1578). Rules: `turn_forecast_skips` (next default / all / none: which
  turns of a unit holding a skips_turn status are marked skipped;
  next_turns leaves marked turns out), `turn_forecast_hidden_units`
  (omit default / text, with `turn_forecast_hidden_text`: a turn the
  channel's view can't see; the numbers count only lines shown, and under
  `omit` n counts the turns the view shows, V23, 1144),
  `turn_forecast_line_format`. A random-board differential of forecast
  against the turns that followed (both policies, every tiebreaker, team
  grouping, joins, removals of the actor, `!turn set`, ATB) matched
  1500 / 1500.
- **`random_stable` reshuffles each round:** the round wrap re-sorts the
  order when a change is pending OR the tiebreaker is `random_stable`
  (`_reshuffles_each_round`), after `round_number` goes up, so ties use
  the new round's seed (before, a round kept the last order until
  something changed it).
- **Extra turns** (#224, user design, 1046-1052): `!turn grant <id>
  [n] | list | clear [id]` (an undo step, `_SNAPSHOT_SUBS`) and the
  formulas `grant_turn(eid, n=1)` / `clear_extra_turns(eid=None)`
  (mutating) queue turns in `Match.extra_turns` (saved, undo state; at
  most the owner limit `extra_turn_queue_limit`); `extra_turn_queue()`
  reads it. After the turn under way ends (before the first turn, after
  the first), `next_turn` / `_atb_next_turn` run the queue
  (`_start_extra_turn`) before the regular advance: `Match.extra_turn`
  names the unit taking one ("" once it left, `Entity.remove` scrubs the
  queue), `current_entity_id()` returns it, the regular pointer stays on
  the unit whose turn ended (a `turn_vacated` marker waits for the
  advance after the extra turns), `round_acted` is untouched (the
  unit's regular turn stays; one granted during its own turn acts twice
  in a row), under ATB no bar moves, and `turns_elapsed` / the turn
  autosave advance as for any turn. Any living unit may take one, in
  the turn order or not; a glued or region part outside it is refused
  (`extra_turn_problem`). What fires (`_extra_turn_phase`): on_turn_*
  passives where `Passive.extra_turns` (saved when set;
  `extra_turns=on|off` on every passive add, `!passive / !gpassive /
  !defpassive / !team passive extra_turns`) else the rule
  `extra_turn_passives` (default on) says so (`fire_hook(passive_filter=)`),
  tile / zone turn hooks under that rule, status ticks per the status's
  `extra_turn_ticks` (`status_field`) else `extra_turn_status_ticks`
  (off; `fire_status_tick` filters while `extra_turn` is set), turn
  schedules under `extra_turn_schedules` (off). Attached parts ride
  along. Every formula reads the `extra_turn` binding (a
  HOOK_CONTEXT_NAMES entry defaulting to whether an extra turn is under
  way). `extra_turn_skippable` (on): a skips_turn status costs the extra
  turn (on_turn_skipped, the extra-ticking statuses tick; the code
  comment recommends `extra_turn_ticks` on stuns). A skip by a status
  with a turn tick (`_has_turn_tick`) that didn't run there adds a ⚠️
  naming it and how to make it tick, unless `extra_turn_skip_warning`
  (on) is off. A unit dead or gone
  loses its queued turns; one dying or removed at or during its extra
  turn hands play back to the order. `!turn set` ends an extra turn
  under way and keeps the queue. The reply line is
  `extra_turn_message_format` (the hidden-unit line still applies); bare
  `!turn`, `!turn grant list` (a player read, `_READ_ONLY_FORMS`) and the forecast (entries marked `extra`,
  shown "(extra)", included in next_turns) show the queue through the
  channel's view; `!match info`, `!list` and the history diff name the
  extra turn's unit as the current one.
- **`end_turn()`** (#391, user design: a formula, no action field; 1348,
  1350) sets `Match.end_turn_pending` (saved, undo state, so a failed
  action's rollback drops it). `vtt_commands._settle_end_turn` runs after
  each command and each batch / macro / sweep line (beside
  `_close_unanswered_window`, and after a watcher poll that fired), when no
  action is running and no reaction exchange is on the stack or queued: it
  passes the turn as `!turn next` (`_turn_next_text`, shared) under a
  `⏭ end_turn():` line. A turn change whose hooks ask again passes again,
  at most the turn order's length + 1 times per command, then a ⚠️. Ending
  only the acting unit's turn is `if current_id() == self: end_turn()`.
- **Per-turn scratch vars** (#243, user design, 1355): rules
  `turn_scratch_var` (`this_turn`), `last_turn_scratch_var` (`last_turn`),
  `round_scratch_var` (`this_round`), the GM's own vars (outside
  VAR_NAME_RULES: changing a rule renames nothing; empty = off).
  `Match._reset_turn_scratch(eid)` at a unit's own turn start, before its
  on_turn_start (three sites: `_start_current_turn`, the round-mode skip
  loop, `_atb_start_next`, plus `set_turn`): the unit's and its attached
  parts' this_turn is copied into last_turn (only when last_turn exists)
  and emptied; skipped turns count, extra turns don't.
  `_reset_round_scratch` empties every unit's this_round at each round
  start (before on_round_start; never under ATB). Only a dict or list the
  unit holds is touched; nothing is created (`!defvar add this_turn {}`:
  `_parse_scalar` reads `{}` / `[]` as empty containers).
- **`!turn set <id>`** (`Match.set_turn`) is a turn change: the acting
  unit's turn ends (turn_end hooks, ticks), <id>'s starts (turn_start,
  schedules, the turn autosave); under ATB <id>'s bar resets as if it had
  filled; before the first turn it starts round 1 at <id>, whatever the
  round's start re-sorts and though a skips_turn status holds it (1577).
  A unit that
  dies to its own turn-start effects passes the turn on as under `!turn
  next` (`_pass_dead_turn`; ATB `_atb_start_next`), and the reply names
  whoever holds it (`_turn_now_line`, 1270). `!turn set
  <id> quiet` only moves the pointer (53, 827).
- **`!turn next`** (`Match.next_turn`): turn-end hooks / ticks → advance (round
  wrap fires round hooks, ticks, `round_start_message_format` line) → skip
  units whose statuses carry `skips_turn` (each skip fires on_turn_skipped
  and the unit's turn_start / turn_end status ticks, as under ATB, so a stun
  counting down on its own turns wears off; `_skip_to_eligible` tracks the
  ids it has seen, so removals mid-pass can't over- or under-run it; a
  unit met again before every unit was seen opens a new round inside the
  pass and is skipped again, T9, 1144). When
  every unit is skipped, whole rounds keep passing until one can act, up to
  `skip_all_round_limit`, stopping early once a round changes no status
  (permanent stuns) → `_start_current_turn`. The reply prints hook
  output first and the `turn_start_message_format` line last (unit
  placeholders, `{id}` by default (L56: `{short_id}`, the first 8
  characters, named nothing a command takes), `{round}`;
  `turn_start_hidden_message_format`
  for a unit the channel's view can't see; empty = no line) (770).
- **Removal and death mid-turn:** removing the current unit sets
  `turn_vacated`, so the next `!turn next` starts the successor without
  skipping it; a unit that dies to its own turn-start effects passes the turn
  on at once (bounded by the order size). Every path that can empty the
  order returns cleanly. Until then every read (`!turn`, `!list`,
  current_id(), turn_index(), the bold unit of a map) points at the unit
  that goes next (`Match.pointed_index`, 1761): once the last unit of the
  order left, `active_index` itself waits at the top, on a unit that may
  have had its turn.
- **A destroyed body part** with its own initiative leaves the turn order
  and loses its queued extra turns (`Match._leave_turns`, shared with
  `Entity.remove`); a heal above 0 rebuilds the order with it (T10, 1144).
- **A match built from a state without rules** (a load, an undo restore:
  files leave rules out) carries `_rules_stub`, so `apply_system_rules`
  compares no turn-order rules for it (T11: every restart marked the order
  changed under `deferred`); a real turn-order rule change puts its
  deferred note on the edit's reply (1145).
- **Attached parts ride the parent's clock** (`_attached_tick_parts`): their
  statuses tick, turn/round own-passives fire and turn schedules run on the
  parent's turn; a part with its own initiative has its own turn instead.
- **Status ticks** (`fire_status_tick`): per status, the definition's `tick`
  at its `tick_when`, else the global `status_tick_formula` at
  `status_tick_when` (default never): a status without a definition, and
  a defined one without a tick of its own while it has a duration (user
  call, Y2: one defined for its data never counted down; a permanent one
  stays untouched; `_own_tick`, `_timed_status`, 1215); stops for a unit
  removed mid-tick.
  Order (`Match.status_tick_order`): highest `tick_priority` first
  (`status_field`, so an instance key or a level entry sets it; `!status
  tick_priority <name> <n|->`), ties in the order the unit gained them
  (1176).
- **Round lines and initiative rolls** (1175): `match_start_message_format`
  prints before the first round (`next_turn`'s first turn; ATB's first
  turn), `round_end_message_format` at each wrap before the on_round_end
  hooks (`logic.round_message_line`; both empty by default).
  `initiative_roll_formula` (expression, self = the unit) gives `!turn roll
  [<id> ...] [selector ...]` (unit ids, a unit outside the order
  included, and the `!find` grammar with `@name` selectors and the
  query's ⚠️ notes, a player's read through the channel's view; default
  the turn order; the count names only units that view shows, 1567; an
  undo step; `!ent add` names `!turn roll <id>` for a unit added without
  initiative, L117; with nobody in the order it rolls every living unit,
  `_outside_turn_order`, 1623) its numbers through `Match.roll_initiative`: a result that isn't a
  whole number keeps the old value with a ⚠️ tagged as about the unit.
  `initiative_reroll_each_round` rolls every unit in the order before
  round 1 and after each wrap, then re-sorts (`_round_initiative_reroll`).
- **ATB** (`turn_mode atb`, system-wide; `turn_mode` unit / atb replaced the `atb_enabled` switch): no rounds; each turn goes to the unit
  whose charge bar (`atb_charge_var`, rate `atb_charge_formula`) fills
  soonest (ties: higher rate, then id; rate ≤ 0 can't act); reset via
  `atb_reset_formula` (default subtract `atb_threshold`). A skipped unit's
  turn still elapses (ticks fire, action surface doesn't). `round_number()`,
  `turn_index()` and `schedule()` RAISE under ATB. A picked unit that a var
  hook on its own bar killed or removed is passed over and the pick runs
  again (`_atb_select`, 1597). A one-time warning lists
  dormant round logic. A transform keeps the bar (`transform_keep_vars`
  defaults to `@atb_charge`, §7.11).
  Prims `atb_threshold()` / `atb_rate(eid)` (524-527).
- **Team turns** (`turn_mode team`, `docs/team_turns_design.md`, built,
  1422-1428; variants: idea #631): a side is a team (units by their body root's
  team, `Match.side_of`: `t:<team>`, `u:<id>` for a teamless unit, a side
  of its own). The turn order stays a unit list sorted with team grouping
  (`none` reads as highest_per_team; `team_turn_order` names sides that go
  first); `_side_order` reads the sides off it. State (saved, undo):
  `side_key`, `side_units` (the units taking the side's turn),
  `side_skipped` (held by skips_turn), `round_sides`, `round_side_order`
  (`deferred` freezes the side order at the round's start; units always
  re-sort at once). `_team_next_turn`: `_end_side` (turn_end ticks and
  cooldowns over the side, tile / zone on_turn_end once, on_turn_end for
  units not skipped, on_side_end), extra turns, `_start_next_side`
  (`_next_side_key`, `_wrap_round` shared with `_advance_index`,
  `_start_side`: on_side_start, scratch reset, on_turn_skipped,
  on_turn_start, turn_start ticks, tile / zone hooks once, schedules, all
  step by step across the side in the team's order; a side none of whose
  units can act passes at once, bounded by skip_all_round_limit; the turn
  rests on a passing side only once EVERY side has passed with no status
  changing, and a skipped unit's turn counts as begun (1576)). Under
  `deferred` a round goes on from the side that had its turn last, so a
  side `!turn set` jumped over acts after the sides ahead
  (`_round_sides_ahead`). A side
  turn is one turn (`turns_elapsed`, the autosave; `_note_actor` counts
  each unit's own turn). `team_switch_turns` once (a unit takes one side
  turn a round, `round_acted`) / side; `_side_joiners` (from the rebuild)
  lets a unit joining the acting side act at once (joiners, user
  design, 1456: under `side_joiner_turn_start`, off by default, the join
  runs the side's turn start for it, `_joiner_turn_start`: scratch reset
  and own_turns count by the rule alone, on_turn_start passives filtered
  by `Passive.joiners` (`joiners=on|off` on every passive add, `!passive
  / !gpassive / !team passive / !defpassive joiners`, held records too)
  else the rule, turn_start ticks via `fire_status_tick(units=,
  joiner=True)` filtered by a status's `joiner_ticks` else the rule,
  cooldowns by the rule; `joined_turn` binding from `logic.JOINED_TURN`);
  under `once` a unit
  switched away finishes the turn it started with (user call, L100, 1449;
  `!turn` lists it under the acting side as "finishing this turn, now on
  <side>"); a side emptied in its
  turn sets `end_turn_pending` (`_leave_turns`). `turn_units()` (fire_status_tick
  targets, side_units()) is the turn's units in every mode.
  `current_entity_id()` is None while a side acts; `this` / `current` /
  current_id() refuse there (`formula._TEAM_THIS_TEXT`). Hooks
  `on_side_start` / `on_side_end` (global and the side's team passives,
  `_fire_side_hook`, self unbound); binding `side_team`, functions
  `current_team()`, `side_units()`. `!turn` lists sides, `!turn set
  <team|unit>` (`set_side`), `!turn forecast` / next_turns list sides
  (`_side_forecast`, a side the view sees none of left out), `!turn why`
  adds `side_why`, `side_start_message_format`. Step 4: `acts_on_turn`
  (own-turn actions) accepts any unit taking the side's turn but a skipped
  one (`_acts_with`); turn_index() refuses. Extra turns INTERRUPT the side
  (user call): `vtt_commands._settle_extra_turns` (from the end_turn()
  settle point, after each command, no action or exchange running) calls
  `Match.interrupt_for_extra_turn`: the side waits in `suspended_side`,
  the queue runs (a unit's extra turn: `this` is the unit again; a
  `team:<t>` entry, `grant_turn('team:<t>')` / `!turn grant team:<t>`, an
  extra side turn: `extra_side`, under the extra-turn rules, not the
  side's turn of the round), and `!turn next` after the last one resumes
  the side (`_resume_side`: no hooks, no turn boundary; the extra turns
  count in turns_elapsed). `in_extra_turn()` feeds the `extra_turn`
  binding and the tick filter. `!turn set` ends a waiting side too. A
  turn_mode change into or out of team clears the side state
  (`apply_system_rules`). Step 5: `side_done` (saved, undo; cleared at a
  side's start and end, kept across an interruption) holds the units
  marked done (`!turn done <unit> [off]`, `end_turn(<unit>)`,
  `Match.mark_done`): `action.done_refusal` refuses their typed actions
  (reason `done`, `action_done_message_format`; a part of a done body
  too). `unit_done_condition` (rule; a unit's `__done_condition`) only
  describes: `Match.unit_done` / unit_done(), `!turn` marks it.
  `usable_actions(eid, tag=)` (`action.usable_actions`): the actions a
  unit could start now judged without a target (done mark, cooldown,
  own-turn check, condition, forbids, actor tags). `side_auto_end`
  (default off): `_settle_end_turn` passes the side (`⏭ side_auto_end:`)
  once `Match.side_all_done` (skipped and marked units count; condition
  readings capped by the owner limit `done_condition_checks`, 200), only
  after a command that changed the match (a read passes nothing). When
  every side has been seen done at its start and a round has opened, it
  stops there with a ⚠️ and records `Match.side_auto_end_stalled` (the
  turns_elapsed, saved, undo state): later commands pass nothing until a
  side the turn sits on has a unit that isn't done; a host's `!turn next`
  moves one side and the stall follows (L107, user call, 1429); never during an extra turn or an interruption. A unit
  joining the acting side (`_side_joiners`) held by skips_turn is
  skipped there (L108); a side its units all left ends at the next
  settle (L100); bare `this` / `current` refuse while a side acts (L104).
  A done mark refuses typed actions only: a done unit still reacts (user
  call; a system limits reactions with a condition such as `not
  unit_done(self)`). Under side_auto_end a done mark also ends an extra
  turn (its unit done, `_side_auto_end_due`) and an extra side turn (its
  side all done), passing as `!turn next` would (user call, 1444).
  Team audit fixes: 1429-1432.
- **Group extra turns** (#653, user design, 1457-1459): `!turn grant
  a,b,c [n]` / `!turn grant group:<name>` / `grant_turn(['a', 'b'])` /
  `grant_turn('group:<name>')` queue ONE extra turn the units share, in
  every turn mode, run as an extra side turn (`Match.extra_group`, saved,
  undo state; `_start_side(units=, extra=True)` without moving the
  regular pointer, `_end_side` clears it). Queue entries
  `units:<a>,<b>` (`GROUP_TURN_PREFIX`) and `group:<name>`
  (`GROUP_NAME_PREFIX`, its members when it starts). A group turn holds
  one team (user call: no mixing): `_group_pieces` splits a grant per
  team in the order of each team's first unit (`red1,blue1,red2` ->
  red1 + red2, then blue1); a unit alone (teamless, its team's only one
  in the grant, or the last one left of a group when its turn starts)
  takes a plain extra turn (user call, 1741); separate grants stay separate
  entries. At its start the units still alive are split again (a team
  changed meanwhile); a unit removed or killed leaves its entries
  (`_queue_without`, also `clear_extra_turns(eid)`), and an entry left
  with none is lost with a line (`_leave_turns`); a member leaving mid-
  turn leaves `side_units`, the last one ends it (end_turn_pending).
  While one runs, `current_entity_id()` is None, `this` /
  `current_id()` refuse (`formula._team_side_acts`), `turn_units()` /
  side_units() name the units, `current_team()` their team,
  `acts_on_turn` admits any of them, done marks and side_auto_end work
  (`_side_auto_end_due`), extra-turn rules decide what fires;
  on_side_start / on_side_end fire per `group_turn_side_hooks` (off) or
  a passive's `group_turns` (`group_turns=on|off` on every passive add,
  `!passive / !gpassive / !team passive / !defpassive group_turns`,
  held records). In team mode it interrupts the side like any extra turn;
  `_side_joiners` never adds to it. Lines: `group_turn_message_format`;
  `!turn`, `!turn grant list`, the forecast and `!match info` name the
  units through the view (`_extra_entry_label`); next_turns /
  extra_turn_queue() show the raw entries. Outside team mode a rules
  refresh, an undo and a load keep a group turn's side state
  (`apply_system_rules` clears it only without `extra_group`; L125), and
  a turn_mode switch ends the group turn with the side state. A unit's
  extra turn starts with no done marks (`_start_extra_turn`, L126); a
  unit leaving a side's turn leaves `side_done` too (L153), and when the
  last unit taking turns leaves, the side state clears and `!turn next`
  says no unit takes turns (`_clear_side_state`, L137; 1475).
- **Turn reset** (#632, user design, 1454): `!turn reset [quiet]` (an
  undo step, `_SNAPSHOT_SUBS`) / `turn_reset(quiet=False)` (mutating)
  through `Match.reset_turns`: the turn under way ends (turn-end effects
  unless quiet; a side's, a suspended side's, an extra turn's), then
  round_acted, extra turns, the side state, round_closing,
  end_turn_pending, the side_auto_end stall and turn_vacated clear, the
  order re-sorts fully and `round_started` goes False: the match idles
  as before a first turn (`acts_on_turn` lets every unit act), and the
  next `!turn next` opens the next round (round_number + 1, user call:
  it keeps counting; turns_elapsed doesn't move). It emits
  `turns_reset` (payload round, quiet); under ATB the bars are that
  handler's (user call), and a reset that changed no unit's charge bar
  ends with a ⚠️. Refused while a reaction window is open.
- **`Match.turns_elapsed`**: serialized count of turn boundaries in both
  models (`_begin_turn`); `turns_elapsed()`; the clock for ATB-safe expiry
  (reveals record which clock they used) (566-567).
- **Own turns** (#539, 1183): `Match.own_turn_counts` (unit -> [begun,
  acted], saved, undo state; `_count_own_turn` from `_note_actor`, the
  round-mode skip loop and a skipped extra turn); `own_turns(eid,
  acted=False)`. A turn a skips_turn status passes over counts as begun
  only; extra turns count. A revive keeps the count (`logic.REVIVING`
  around `revive_corpse`); any other spawn under the id, or a unit
  leaving for good, starts it again.
- **Pause:** `!match pause [reason]` refuses players' state-changing
  commands; `pause_affects_hosts` holds hosts' commands until `!match
  resume` runs them (`resume drop` discards); held commands are saved with
  the match (`paused.held`), so a restart keeps them; never an undo step;
  `!dry` runs during a pause (637-638, 822), as does every read (`_HOST_READS`,
  `_host_read_form` for a read form of a changing subcommand, 1671). A held
  command records its holder's admin / bot-owner flags (and capabilities, roles; the resume
  reads the holder's current ones where the surface can, §3 "Role
  capabilities", G8) and runs at the resume as the holder
  (`_HolderCtx`, COMMAND_USER: handler checks and the log judge and name
  the holder, G7); `!match use / new / bind / unbind / clone` and `!map
  use` aren't held (`_pause_control`, L39) (988). Whether a command
  "changes the match" is judged by its own level as well as the level
  after `!host access` / `command_access` overrides: a command an
  override opened to players is still refused to them while paused, and
  held for a host under `pause_affects_hosts` (it read as a read, so the
  pause stopped neither; 1163).
- **Reminders** (`!remind [secret] <n> <text> | list | remove <id>`;
  `Match.reminders` / `reminder_seq` / `held_reminders`, saved, undo
  state): due at `turns_elapsed` + n, fired by `_begin_turn`
  (`_fire_reminders`). A public one's line (`reminder_message_format`)
  goes out through `surface_log` with the turn output; a secret one waits
  in `held_reminders` and ends the reply of the next command a host runs
  on the match in a channel without a team POV (a POV-bound channel is
  one players read; `CommandRegistry._run`, after the handler, inside that
  command's undo step; `!as` doesn't count). `!remind list` shows the
  secret ones only to a host in such a channel (893, 903).

### 7.4 Statuses

- **Instances** live in `entity.status[name]` (level, duration, any data);
  raw editing via `!ent status`. **Definitions** (`Match.status_definitions`,
  `!status def/tick/when/stack/maxlevel/data/tags/removes/blockedby/sprite/
  drop/list/info`; a system holds its own, `!system status`, copied into a
  new match, §7.16) describe a status ONCE; an instance resolves behaviour from
  the definition of the same name. Duration decrement and self-removal live
  in the GM's tick formula; the engine forces no decay (390-391).
- **Definition hooks** (`!status hook <name> <on_added|on_removed|on_changed|on_blocked>
  [formula]`, the definition's `hooks`; `logic.STATUS_DEF_HOOKS`): run by
  `fire_status_event` after the on_status_* passives, self = the bearer,
  while the unit exists. Removal hooks (passives too) bind `removed_by`:
  `dispel`, `transfer`, `removes` (another status's `removes`), `zone`
  (a granting zone let go, §7.12), `transform` (§7.11), `source` (its
  applier lost, #267), `team` (a direct team write, #344), `death` (its
  bearer died, `on_death`), `expired`
  (a counter reached 0, or the status's own tick removed it:
  `logic.STATUS_TICKING`) or `removed`; `_emit_status_diff(removed_by=)`
  carries a caller's cause (884). The formula status functions surface
  the hook output they set off. A hook that changes a status fires hooks
  again: `fire_status_event` counts the nesting (`_status_event_depth`)
  and past `status_hook_recursion_limit` (32) the rest of the chain fires
  no status hooks, with one ⚠️ (900).
- **Undefined statuses** (#534, rule `status_definition_mode` off / warn
  (default) / refuse, 1336): `Match.undefined_status` from `apply_status`,
  `Entity.spawn` (a unit arriving with one; refused before placement) and
  the grant editors (`_grant_edit` / `_tile_template_grant_edit` with
  `_defined_statuses`): warn adds a ⚠️ once per status per command
  naming a close defined name (`near_names`), tagged as a line about the
  unit; refuse refuses the application, the spawn or the grant edit (a
  live zone grant of an undefined status already stored is skipped).
  Units already holding one are left alone.
- **Explaining a status** (host reads, 1335): `!status view <eid> <name>`
  (#486) lists each effective field with its origin (instance, a level
  entry, the definition, the rule); `!status why <eid> <name>` (#366,
  `Match.grant_why`) lists every zone, tile and item granting it, whether
  each covers the unit, its condition's result, a part redirect /
  immunity, and whether it applies.
- **Applying** (`apply_status` / `status_apply` / `!status apply`): stacking
  from the definition's `stack`, else `status_default_stack` (layered,
  the default / refresh / add_level / extend / replace / none; refresh
  keeps the level and only lengthens the duration, user call). `max_level` is a hard ceiling on
  every write of a level: applications (`_cap_status_level`), every status
  change through `_emit_status_diff` (`_cap_live_status`: status_set,
  counters, `!ent status set` report the stored value), statuses a spawn /
  summon / transform brings (`_cap_unit_status_levels`); lowering it with
  `!status maxlevel` lowers live instances as status changes (740).
- **Layers** (user design, 1058-1061): the `layered` mode (the
  default; `refresh` is its primitive sibling, which keeps the level).
  Each application is a (level, duration) layer; the instance keeps the front of them (`logic.status_layer_front`: per level its
  longest duration, a lower level only while it outlasts every higher
  one; None = permanent, the longest), in `STATUS_LAYERS_KEY`
  (`__layers`, `[[level, duration], ...]` highest level first) only while
  there are two or more, and its own `level` / `duration` are the first
  layer's level and the longest duration (`write_status_layers`). So burn
  3 for 2 plus burn 1 for 5, either order, is level 3 for 2 turns, then
  level 1 for 3 more; a re-application never shortens (a lower, shorter
  one adds nothing). An application without a level is at the level
  shown, without a duration it lasts as long as the status does now; a
  permanent status keeps its permanent layer (L38), so a timed higher
  application runs out back to it. A countdown on `duration`
  (`status_counter_add`, `!status counter add`: `Match.tick_status_layers`)
  ticks every layer, drops those reaching 0 (the level falls, one status
  change), and removes the status (`expired`) with the last.
  `refresh` and `add_level` only lengthen the duration (`replace` is the
  one mode that shortens). A transfer applies each layer as its own
  application (#625). A layered
  application with a level passes resistance like add_level
  (`_resistance_applies`), so each layer arrives resisted; refresh sets
  no level, so resistance doesn't touch it.
- **Summed layers** (#625, user design, 1413-1415): `layered_sum` keeps
  every application as its own layer, oldest first, never merged, in
  `STATUS_SUM_LAYERS_KEY` (`__sum_layers`, kept while two or more, or one
  whose level max_level caps; `write_sum_layers`); the instance shows the
  sum of the levels held to max_level (the layers stay whole) and the
  longest duration; at most the owner limit `status_layer_limit` (500)
  layers are kept, the oldest dropped (X37). An application without a level adds one at the
  definition's `level` data, else 1 (`_layer_default_level`), without a
  duration as long as the status lasts now; resistance per application
  (`_resistance_applies` answers yes), max_duration per layer at its own
  level. `logic.stored_status_layers(inst)` -> (kind, layers) reads either
  kind; `Match.status_layers` / `status_layer_kind`.
- **Writes onto layers** (`Match._settle_layers`, from `_cap_status_dict`
  on every status change; 1414): a level write (status_set, `!ent status
  set`, a counter on the level) moves the top layer (`layered`) or the
  newest (`layered_sum`) by the difference from what the layers showed
  (`_shift_layer_level`: a layer at 0 drops, the rest of a reduction
  carries on; under layered_sum the difference is from the uncapped
  total); a duration write sets the longest layer and trims the others
  (`_set_longest_duration`); a layered front is rebuilt and every layer
  capped. The layers follow the status's mode (`status_stack_mode`):
  `layered` -> `layered_sum` keeps every layer, back merges through the
  front, any other mode collapses them to what they show; `!status
  stack` and `!match sync statuses` convert live instances at once
  (`recap_status`), a rule change at the next status change. A zone
  grant's level change acts on its own layer (`_grant_layer_level`: the
  layer at the level it last gave, a permanent one first). One
  application's own mode, `stack=` on status_apply / status_force /
  `!status apply|force` (`STACK_OVERRIDE_MODES`, the one-layer modes;
  `_stack_on_layers`): extend lengthens every layer, add_level raises the
  top / newest, refresh and replace act on the layer at the applied
  level, else that one.
- **Layer tools** (#625, 1414): `!status layers <eid> <name>` (a player
  read through the view: the unit through `_query_eid`, the status
  through `visible_statuses(presented_statuses)`), `!status layer set
  <eid> <name> <n> [level=] [duration=<n|permanent>] | remove ...`
  (1-based, as listed) and `status_layer_set(eid, name, i, level=None,
  duration=None)` / `status_layer_remove(eid, name, i)` (0-based,
  negative from the end; mutating), all through `Match.edit_status_layer`
  (one status change; the last layer removed removes the status).
  Reads: `status_layers(eid, name)` (loopable; one pair without layers,
  [] without the status), the `{layers}` placeholder (layered: `level 3
  for 2, then level 1 for 3 more`; layered_sum: `2 for 1 turn, 1 for 3
  turns`, `status_layers_text`), the `!status apply` / `counter` replies.
- **Suppressed statuses** (#340, user design, 1416-1417): a status whose
  definition or level entry holds `suspended_while` (an expression, self
  = the bearer, status_name bound; a failure reads false with one ⚠️) or
  `suspended_by` (status tokens matched against the bearer's other
  statuses) is suppressed while either holds (`!status suspended_while |
  suspended_by <name> [... | -]`; none may name itself). The judgement
  is stored on the instance (`STATUS_SUPPRESSED_KEY`, `__suppressed`;
  saved, undone, stripped by `without_zone_grants`) by
  `Match.judge_suppression`: at each status change on the unit (end of
  `_emit_status_diff`, before the aura sync), after each command that
  changed the match (`_settle_after`, while a definition holds a
  trigger) and fully after any `!status` definition edit
  (`_status_def_sub`); nested requests from the hooks it fires ask for
  another pass (`_supp_judging` / `_supp_dirty`, ZONE_GRANT_PASSES);
  formula reads are bounded by the owner limit `suppression_checks`. A
  flip (`_flip_suppression`) prints `status_suppressed|resumed_message_format`
  (or the status's `suppressed_message` / `resumed_message`; not quieted
  by a command acting on the unit's other statuses) and fires
  on_status_suppressed / on_status_resumed (definition hooks on_suppressed
  / on_resumed). While suppressed the status stays (status_has true,
  `status_active(eid, name)` false, `{suppressed}` in status lines) and
  gives nothing: every reader skips it (`logic.status_suppressed`,
  `active_statuses`): modifiers, action restrictions, granted tags,
  resistance / immunity records, held passives (listed with the reason as
  their problem) and watchers, its actions (`discover_actions`), its aura
  zone, skips_turn, its tick and its look (glyph, colour, overlays,
  sprite effects), and it counts for no other status (L97, user call,
  1443): `suspended_by` and `blocked_by` match active statuses only
  (`_statuses_matching_tokens(active=True)`; a flip re-judges the unit,
  so chains settle in passes, ZONE_GRANT_PASSES bounding a cycle), and a
  status that arrives suppressed runs no `removes` (nor later, when it
  resumes). Its duration: `suppressed_countdown` counts / pauses
  (`status_field`, else `status_default_suppressed_countdown`, counts):
  under counts an automatic duration goes on and a manual one loses 1
  where its tick would have run; under pauses neither moves.
- **Rename / copy:** `!status rename` (`Match.rename_status`: the
  definition, live instances on units, parts and corpses (their parts
  too), other definitions' `removes` / `blocked_by` / `suspended_by` and
  the immunities and resistances they (and level entries, and instances)
  hold, `status_immune` / `status_resist` / `__status_immune` /
  `__status_redirect` and item `grants` anywhere in units' vars, tracked
  for partial templates, zone and tile grants, its aura zone's mark, the
  data its passives and held watchers keep, the action log; no status
  hooks; formulas naming it are rewritten, §7.25; 1555). A zone
  definition's or tile template's rename follows `expires_into` too.
  `!status copy`. Zones, tables
  and macros rename the same way (`_rename_entry`); `!macro copy`,
  `!tile def copy`, `!passive copy <eid> <pid> <dest> [new_pid]` (767).
- **A nested write** into an instance (`status_set(e, s, 'aura.radius', 3)`,
  `!ent status set`, `source.a.b =` in its action) whose top field only the
  definition or a level entry holds starts from what they give
  (`Match.status_path_write`; an instance's key wins whole, so the write
  alone dropped the rest); a zone's or status's action data (`action_write`)
  and a tile on the map's ground (`Match.tile_write`) the same way (1674).
- **Prims:** `status_level` / `status_duration` (#90, 983: 0 when the
  unit lacks the status, so no guard; a level-less status reads 1, a
  permanent one's duration None; read through the level entries),
  `status_apply` / `status_force` / `status_get` / `status_set` /
  `status_has` / `status_tags` / `status_has_tag` / `statuses_with_tag` /
  `status_resist_of` / `is_status_immune` / counters / dispel / transfer.
  `status_apply` / `status_force` return whether the status landed (user
  call, 1635; `apply_status(refused=)` collects why not).
- **Tags and tokens:** a definition's `tags`; a token is a bare name or
  `tag:<x>` (so a status name can't start with `tag:` or hold a comma,
  `check_status_name`) (`_status_token_matches`), used by `removes` / `blocked_by`
  (checked before stacking), immunity, resistance and dispel.
- **Resistance / immunity** are source-gated like modifiers:
  `status_resist_sources` (default `equipped`, per-unit replace / add vars)
  plus innate `status_immune` / `status_resist` vars, plus every status
  the unit holds (#232: its `status_resist` / `status_immune` through
  `status_field`, so instance data, the definition and its level entries;
  `_gather_resist_records` tags each with its source). A `status_resist`
  entry is a number (flat `sub`; negative = a flat weakness), a record
  `{op: sub|mul|div, value, priority}` or a list (`logic.resist_records`;
  unusable ones skipped). `Match.resist_fold(eid, name, base)`:
  `status_resist_stack` picks per op (sum: everything stacks, factors
  multiply; max: strongest per op; first), records fold highest
  `priority` + `status_resist_op_priority` offset first (default flat
  before percentile), rounded ONCE at the end (application `rounding=` >
  the definition's `resist_rounding` > `status_resist_rounding`, default
  floor); a result below 1 doesn't apply. A record that would take the
  running total past `RESIST_TOTAL_MAX` (1e15) or to infinity is skipped
  with a warning (E6: two `mul` 1e200 records crashed every application). It changes the LEVEL (only when
  an application sets one, `_resistance_applies`) or the DURATION (when
  one is given) per the definition's `resist_affects` (level default /
  duration / both). A status never grants itself resistance or immunity
  (user call): naming itself is refused at every write
  (`check_status_self_grant`: `!status data`, `!status level`, `!ent
  status set`, status_set, zone grant data), a matching `tag:` token or
  loaded data is skipped with a ⚠️. `status_force` / `!status force`
  ignores resistance, weakness and immunity (blocked_by and the part
  rules still apply). `status_apply_block_reason` explains a refusal,
  also for a unit already holding the status; `!status resist <eid>
  <name> [level] [duration=] [rounding=]` shows the fold step by step;
  reads `status_resisted(eid, name, level=1, duration=None, rounding=None)`,
  `status_resist_of` (the flat total), `is_status_immune` (449-452,
  496-497, 968-970).
- **Body parts:** `part_status_immune` / `part_status_redirect` rules (per-part
  `__status_immune` / `__status_redirect`) run first in apply_status.
- **Counters:** `status_counter_add/set` (`!status counter`) on any numeric
  field; the status is removed at ≤ 0 (durations and charges alike). A
  counter on a text field is refused. A status with no `duration` is
  permanent (shown as ∞, user call): `status_counter_add` on its duration
  and an application with a duration under every stack mode leave it so
  (the add returns None; `add_level` still adds its level; L38, user
  call, 683, 992); `status_counter_set` gives it one (960).
- **max_duration** (#116, 1258): a definition's `max_duration` (`!status
  maxduration <name> <n|->`; a level entry may set its own) caps every
  stored duration as max_level caps the level: `Match._cap_status_dict`
  (called by `_cap_live_status` on every status change, by apply_status
  before its no-change test, by `_cap_unit_status_levels` for statuses a
  unit arrives with), each layer at its own level (`settle_status_layers`'
  `dur_cap`; a layered application caps its layer before merging, so a
  capped layer can't push a lower one out of the front). A permanent
  status stays permanent (user call); lowering the cap shortens live
  instances (`recap_status`, also after a level entry's edit).
- **Statuses that end with their source** (#267, 1259): `if_source_lost`
  keep / remove (`status_field`; `!status if_source_lost`, else the rule
  `status_default_if_source_lost`, keep; user's name for GM clarity). The
  source is the instance's `__source` (#227, the latest applier, user
  call). Lost = dies (any death, a destroyed body part though it stays)
  or leaves (despawn, transfer): `Entity.remove` scrubs the key of kept
  ones and, on a despawn, ends the others (`end_sourced_statuses`,
  removed_by `source`); a death ends them in `_process_death_one` after
  its guard (the pairs taken before the removal), a destroyed part in
  `_process_part_death`. A revive brings nothing back. A status applied
  with a source already lost (a destroyed body part as `source=`) ends at
  once under remove (`apply_status`, 1401).
- **Team statuses** (#344, user design, 1527-1531): a status's
  `team_while` (`status_field`: instance key, definition, level entry;
  `!status team_while <name> <team|@source|->`) makes its bearer count as
  that team while it holds it; `@source` is the team its source had when
  it landed (`_stamp_team_status` stores it as `__source_team`, user call:
  a caster charmed later doesn't drag its victims along). Three layers
  (user call): the HOME team (`__home_team`, `HOME_TEAM_KEY`, kept only
  while the unit holds a team status, suppressed ones included; an
  `_ENGINE_STATE_VARS` entry; a write or delete of it, `set.` spawn
  overrides too, is refused naming the team var, `home_team_write_error`,
  pass 56), the team statuses, and the EFFECTIVE team
  in the team var: the active (not suppressed) team status with the
  highest `team_priority` (default 0), ties by the latest application
  (`__team_at`, a per-unit counter `apply_status` stamps on every
  application that lands, so a recast is the newest; user call), else the
  home team. `Match.sync_unit_team` writes the team var through
  write_var under `TEAM_DERIVING` (hooks, turn order and team turns
  follow as for any team write), from `_emit_status_diff`,
  `_flip_suppression`, `Entity.spawn`, `apply_statblock` (a transform
  keeps the home team) and `_status_def_sub` (`sync_all_teams`); a nested
  request settles again (`_team_syncing` / `_team_dirty`, runtime). A
  DIRECT write of the team var (any write outside TEAM_DERIVING:
  set_var, a formula, `set.team=` / a prefab's `team=` through
  `spawn_team_write`) sets the home team too (user call), then per
  `on_team_write` (status field) else the rule `team_write_while_status`:
  keep (default; the status keeps deciding, a ⚠️ naming it) or remove
  (removed_by `team`) (`Match.direct_team_write`, from write_var /
  remove_var). Reads: `home_team(eid)` (units, parts, corpses),
  `{home_team}`, `{team_status}` (the rule `team_status_line_format` with
  the status's `team_label` while a team status decides, else `{team}`;
  the default `!ent info` / description vitals use it), both plain for a
  view that can't see the deciding status. Parts: their team var follows
  the body root's (`sync_part_team(s)`, at spawn, attach, a body's team
  write); a direct write on a part is refused naming the root, `!part
  add|segment ... team=` refused before the part is made, `team_while` on a
  part a ⚠️; a detached part keeps the team it had as its home.
- **Statuses that end at death** (user call, 1530): `on_death` keep /
  remove (`status_field`; `!status on_death`), else the rule
  `status_default_on_death` (keep). `_process_death_one` removes the
  `remove` ones from the unit and its body parts after the on_death
  passives (which still read them), before the corpse is made
  (`_end_statuses_at_death`: removed_by `death`, on_removed hooks fire,
  the loss line quiet), so a charm set to remove lets the corpse lie on
  its home team. A destroyed limb keeps its statuses.
- **Ticks on the applier's clock** (#310, 1260): tick_when
  `source_turn_start` / `source_turn_end` (`SOURCE_TICK_WHENS`, a
  definition or level entry). `fire_status_tick` at a turn phase adds a
  source pass (only while some definition uses them,
  `_source_clock_defined`): every unit outside the turn's units holding
  such a status whose source (`_tick_source`: `__source` while not lost,
  `status_source_lost`) is among them, in turn order. Without a source,
  applied by the bearer, or once the source is lost, it ticks on the
  bearer's own turn at that phase (user call). Plain counting: duration 1
  applied during the caster's turn ends at that turn's end (user call:
  "until the end of your next turn" is duration 2). Skipped turns tick
  as the bearer's do; extra turns follow the status's extra_turn_ticks.
  The source pass (`only` in `fire_status_tick`) runs source-clock ticks
  and countdowns only (`Match._clock_matches`): it ran plain ticks of
  statuses the acting unit had applied too, 2 a round (1287).
- **Automatic durations** (#233, user design, 1285-1287): a status's
  `duration_mode` (`status_field`; `!status duration_mode <name>
  <manual|auto|->`), else the rule `status_default_duration_mode`
  (manual, user call), decides whether the engine counts its duration
  down. Under auto, `fire_status_tick` calls `Match.count_down_status`
  after the tick formula, at `Match.status_duration_when` (`!status
  duration_when`; default its tick time: the definition's tick_when, the
  status_tick_when rule for a status that rule ticks, else turn_end):
  the counter path (every layer, a permanent status kept, removed_by
  expired). "Until your next turn" is duration 1 at turn_start,
  source_turn_start the caster's (no `expires` field, user call). Skipped
  turns count down, extra turns per extra_turn_ticks;
  `_source_clock_defined` and `_has_turn_tick` read `duration_when` too.
  `_has_round_logic` compared status tick times with hook names and never
  listed a round status tick in ATB's warning (fixed with it).
- **Status lines** (#309, 1261-1262): `Match.status_line(kind, ...)`
  from `_emit_status_diff`: gained / lost / changed (a level change only)
  through `status_gained|lost|changed_message_format`, replaced per status
  by `gained_message` / `lost_message` / `changed_message` (`status_field`;
  `!status message <name> <kind> [<format> | none | -]`, "" = no line),
  all under the switch `status_change_lines` (default on, user call: GMs
  wanting their own turn it off and compose on_status_* passives with
  say()). Placeholders: the unit message ones plus {status}, {level},
  {old_level}, {duration}, {level_text}, {duration_text}, {source},
  {removed_by}, {block_reason}; the name is a say() marker. A line is a
  unit line, and when some team view may not read it (the status's
  visibility condition, a disguise fooling it; judged when it is made,
  over `_line_teams`) it carries a `STATUS_HIDE_RE` marker naming those
  teams, which `_filter_unit_lines` drops. A transform's swap runs under
  `STATUS_LINES_QUIET` (it prints its own lines), and a `transform`
  removal prints none. The `!status` commands (apply, force, counter,
  dispel, transfer) and `!ent status` report their change in their reply,
  so the lines of the (unit, status) they act on stay quiet
  (`STATUS_LINES_SKIP`, `vtt_commands._quiet_status_lines`; user call);
  what their hooks change elsewhere still prints. A status's line comes
  before what its own hooks surface (`_surface_mark` /
  `_take_surfaced` move those lines after it, #9, 1316: `A gains calm.`
  from fear's on_removed read before `A loses fear.`).
- **Blocked applications** (#389, 1263): `apply_status` reports a refusal
  through `Match.status_blocked` (the blocked line, then on_status_blocked
  passives and a definition's `on_blocked` hook, bound `block_reason`
  (`STATUS_BLOCK_REASONS`: immune, resisted, blocked_by, tag,
  part_immune), `status_applier`, `status_level_tried`,
  `status_duration_tried`). A zone's grant passes `report_block=False`
  (user call: not yet supported for grants, tried at every settle; idea
  #621).
- **Dispel / transfer:** `status_dispel(eid, token, max)` (token-only, no
  undispellable guard, user call); `status_transfer(from, to, name)` removes
  from the source unconditionally and re-applies on the destination through
  apply_status — resistible, consumed on rejection, and the moved instance
  keeps its custom data (`seed_data`) (528-529, 683). It answers whether the
  destination took an application; `!status transfer` names why it didn't
  stick and refuses a status the source lacks or a move onto itself (1728).
- **Action restrictions** (#234, `logic.ACTION_RESTRICTION_FIELDS`):
  `forbids_actions_with_tag` / `forbids_actions_with_name` (the bearer
  can't use such actions) and `immune_to_actions_with_tag` /
  `immune_to_actions_with_name` (such actions can't target the bearer or
  its parts), each with a `<field>_unless` expression lifting only that
  list while true (self = the bearer; actor, action_name, action_tags,
  target, status_name bound; a formula that fails keeps the restriction
  and the refusal names the error). `!status <field> <name> [words]`
  (`-` clears), `!status <field>_unless <name> [formula]`; an instance
  holding the key replaces the definition's (`Match.status_field`, the
  one read path, level entries included).
  Innate or equipment restrictions are a permanent status. Checked in
  `run_action` (§7.6); `!system lint` covers the formulas.
- **Taunt and fear** (#497, user design, 1532-1535):
  `must_target_source` / `cannot_target_source`
  (`logic.ACTION_SOURCE_FIELDS`, through `status_field`: instance,
  definition, level entries), each a tag filter of the actions it
  covers (`true` / `all` = every action, `action_source_covers`) with a
  `<field>_unless` expression as above (`target` the unit or list the
  action names; `STATUS_UNLESS_FIELDS` is every field with an
  `_unless`). The rule's other end is the status's `__source`
  (`Match.target_source_rules`): a status with none, or whose source
  died, left or is a destroyed part, restricts nothing, and one landing
  without a source warns (`_source_rule_note`). A unit counts as the
  source when its body root is the source's (`is_target_source`: a
  dragon's tail is the dragon). Read on the actor, its body root and a
  mount action's rider and vehicle (`action_forbid_units`), for
  `entity` / `entity_list` targets only (a reaction's own target too):
  under `cannot` a single target that is a source is refused and a list
  drops it (refused when none is left); under `must` a single target
  must be a source and a list must keep one, any one source satisfying
  every must. `!status must_target_source|cannot_target_source <name>
  [<filter ...> | true | -]` and their `_unless`, level fields too.
- **Statuses that carry behaviour** (#411, #412, 1298-1302): a
  definition's (instance's, level entry's) `passives` fire as the
  bearer's own (§7.2 "Held passives") and its `actions` are the
  bearer's while it holds the status (§7.6 "Status actions"); its
  `action_tags` reach those actions. `!status passive`, `!status action
  <name> list | remove <a> | <a> <field> <value ...>` (formula fields
  taken whole, `_ACTION_FORMULA_FIELDS`; a record that can't be read as
  an action yet is stored with a ⚠️), `!status action_tags`; all three
  as level fields (`_LEVEL_FIELD_SUBS`).
- **Per-level data** (#259, 965-967): a definition's `levels` dict holds
  entries keyed `3` (that level) or `3+` (that level and up), read LIVE
  (user call, "for now") at the instance's level (`Match.status_level`,
  1 when unset): `status_def_view(name, level)` is the definition's fields
  with the matching entries layered on (`logic.matching_level_entries`:
  `N+` by ascending N, then the exact entry; `merge_layer`: dicts merge
  key by key, anything else, lists included, replaces), and an
  instance's own key wins over all of it (user call: a GM who wants the
  level to win doesn't set the instance key; definition `data` is copied
  into instances, so per-level values go in entries). Reads through it:
  `status_field` (the #234 lists and `_unless`, grants_unit_tags), the
  tick and tick_when, `display` (its placeholders read the entries too,
  `vtt_commands._statuses_text`), the overlay sprite, the
  cannot_affect_units_with_tag check (at the existing level, else the
  applied one), modifiers (`status_level_data(name, level)` gives the
  layered entries and which spec last set each key; an entry's bundle
  adds records sourced `status:<name>@<spec>.<key>`, a record the
  instance holds under the same key wins), and status_get /
  status_has_path for a field the instance lacks, and the engine's own
  readers (user call, S14, 1006): the counters (`status_counter_add` /
  `set` start from the view's value and write the result into the
  instance, whose key then wins), the stacking modes' duration, a
  transfer's duration, the turn skip (`skips_turn` through
  `status_field`) and the application reply. Entries can't set
  `STATUS_LEVEL_EXCLUDED` (stack, max_level, tags, removes, blocked_by,
  hooks, data, level: how a status arrives or what kind it is). `!status
  level <name> list | <level> remove | <level> unset <field> | <level>
  <field> <value ...>` (and `!system status level`): a known field runs
  its own `!status` subcommand on a scratch definition holding the entry
  (`_LEVEL_FIELD_SUBS`, same validation), anything else is a data path.
  `status_level_data(eid, name, level=None)` reads what the entries give.
  Lint, promote warnings and the formula-text hiding cover level ticks
  and `_unless`; prefabs check carried entries
  (`prefab._check_status_definition`).
- **Display:** status sprite overlays (§7.13); the `{statuses}` roster
  placeholder (`vtt_commands._statuses_text`, in the default
  entity_line_format after a ` | ` and in entity_info_format): each status
  through its definition's `display` format (`!status display`) else the
  `status_line_format` rule (`burn level 2 (3 turns)`), its instance
  fields as placeholders plus `{turns_word}` and `{stacked}` (the level
  above 1, so the default shows no `level 1`, L58) (885, 1246). Levels
  read as words wherever a status shows (user call: `×5` read as a
  multiplier): `{level_text}` is ` level 5`, the layers `level 3 for 2,
  then level 1 for 3 more`.
- **Map look** (#114, user design, 1288-1289): a status's `glyph` (one
  column, `glyph_problem`), `color` (a colour, §7.15 "Colours", with
  its `ascii_color`) and
  `display_priority` (`status_field`; `!status glyph <name>
  <glyph|clear>` (`-` is a glyph), `!status color`, `!status
  display_priority`). `Match.status_look(e, pov)`: among the statuses the
  view sees, the highest priority holding a glyph and, apart, the highest
  holding a colour (a tie: the status gained first); none under a
  disguise fooling the view. `entity_glyph` / `entity_color` put it
  before the unit's own (user call: over its custom glyph too), so ASCII,
  the image scene (a glyph-drawn unit, the outline) and the GUI agree;
  `legend_label_entity` appends the statuses ("Ogre (stun, burn)").
  `entity_has_custom_glyph` ignores it (a region part doesn't start
  drawing over its parent). A status's sprite effects (#624, `!status
  effect`) are in §7.15.
- **Visibility** (user request, 1246): which team views see a status is
  its own `visibility_condition` (`logic.STATUS_VISIBILITY_FIELD`,
  `status_field`: instance key, definition, level entries; `!status
  visibility <name> [formula]`) else the `status_visibility_condition`
  rule (expression; self = the bearer, status_name, pov_team; corpse_id /
  corpse_team on a corpse; empty = shown, a failing formula shows it).
  `Match.status_visible_to` / `visible_statuses`, applied in
  `presented_statuses` (a disguise's decoys are shown as they are), so the
  placeholders, the description, `!find status:` and `show:status`
  (`_fmt_status_names(e, pov)`), `!simulate`'s report and the image
  overlays (`entity_overlays`) follow it; corpse lines,
  descriptions and `!find dead status:` use the command's view
  (`command_pov`). Formulas see every status. Lint, promote and the
  formula-text hiding read the conditions (`_status_level_formulas`,
  `_FORMULA_FIELD_KEYS`).

### 7.5 Modifiers (derived stats)

- Base stats stay plain vars; a modifier is a data record `{stat, op, value,
  tags, not_tags, priority, condition, grants_tags}` aggregated live by
  `_raw_modifier_records` from status instances, a unit's `modifiers` var,
  scanned roots (`modifier_sources`, default `equipped`; per-unit
  `__modifier_sources` / `__modifier_sources_add`), team data (`team:<t>`),
  the match vars (`match`, every unit) and the unit's map's vars
  (`map:<name>`, the units on that map; #108, 984-985).
  A bundle is a list or a dict of named records.
- `value` / `condition` may be formulas with `self` = owner plus the call's
  `target` / `attacker` / `defender` / `other`.
- **Fold** (`apply_modifiers`): effective priority = priority + per-op offset
  (`modifier_op_priority`), same-op combine within a tier (add sum, inc% sum,
  more% product, set last, min floor, max cap), HIGHEST tier first (the
  engine-wide priority rule: passives run and shield pools drain highest
  priority first too; the default op offsets run add 500 … max 0, so the
  default order stays add, inc%, more%, set, min, max, 407, 883),
  `modifier_op_order` breaks ties; `modifier_stat_caps` clamps the result.
  An unknown op folds as add; `!mod show` names it, and so does every
  command that stores one (`logic.modifier_op_problem`, with the op meant:
  `more` -> `more%`; on units through data_write_warnings, elsewhere
  `vtt_commands._modifier_lines`, 1764).
- **Team records** (W21 part 3, 1284): a record a unit holds (its
  statuses', its `modifiers` var's, its modifier_sources containers')
  with `applies_to: team` reaches every living unit of its team
  (`e.team`), `team_others` all of them but the holder, `self` (default)
  only the holder; an unknown word is named and left out
  (`gather_modifiers`). Teammates' records come last in
  `_raw_modifier_records` (now (record, source, holder) triples, source
  `<holder>:<path>`), read from `_team_record_holders` (UnitFlags
  `TEAM_RECORDS` units plus holders of a status whose definition holds
  `applies_to`). A record's value / condition binds `record_holder` (the
  holding unit; None for match / map / team data) beside `self` (the unit
  whose stat folds). A dead holder's records stop.
- **Stack groups** (#640, 1463): the MERGE rule `modifier_stack_groups`
  (`!system modgroup list|set|remove <system> ...`: name -> {tags,
  not_tags, pick}) folds the records whose tags match a group to one
  record (pick highest / lowest, judged by the folded result, or an
  expression over `stack_candidates` / `stack_base` naming the kept
  record); groups pick in the rule's order (`Match.stack_group_picks`,
  `_fold_modifier_list`), and `!mod show` lists what each group left
  out. `list_mods` passes every field a record holds plus its `key`. A
  record's `tags` also gate it against the query (open question at the
  end of the #640 PR). A record joins groups by its tags read as its gate
  reads them (`Match._stack_tags`: a list, or text split on commas and
  spaces); a record tagged by an expression joins none, and `!mod show`
  says so (L144, user call, 1486).
- A whole result is a whole number (`logic.whole_number`: `13.0` broke a
  dice text built from it; 1623).
- Pure query: the engine never applies modifiers; the GM threads
  `apply_mods(...)` / `list_mods(...)` through their own formulas. `!mod show
  <eid> <stat> [base] [tag ...]` (399-400, 406-408, 480) also lists records
  left out for an unreadable condition / value / priority. A non-finite base
  or folded result (stacked more% overflow) is refused with a warning naming
  the records (user call). `!mod list <eid>` (a player read, #425, 1334)
  lists every record the unit gathers by stat with its source.

### 7.6 Actions and choices

- **Actions** are data at `vars.<container>.actions.<name>` (`target` type:
  entity / location / entity_list / location_list / none / corpse /
  corpse_list; `body` program). `discover_actions` walks containers
  (`action_container_mode` / `_paths`); mount slots add their own (§7.10).
  `!action <eid> <name> [target] [k=v ...] [answer=...]`, `use_action`,
  `has_action`. A list target lists each unit / cell / corpse once: a repeat
  is merged with a ⚠️ (user call: to act on one twice, run the action
  twice; `dedupe_targets`). A location target must be on the map and is a `Coord`
  (`.x` / `.y` / `.map`) that stores as [x, y] and prints as `(x,y)` (in
  fmt() / say() text and the event log, 1162); a typed `map=<map>` names
  the map of a location / location_list target's cells (the actor's by
  default; not an action arg there, 880); `use_action` coerces its target to
  the action's type the way `!action` parses it (`action.coerce_target`:
  [x, y] → location, ids checked, lists non-empty). An action holding
  `direction_target: true` (W17, user design: opt-in, a `location`
  target only) also takes a direction word and an optional count
  (`!action ogre dash left 2`, `!react hero dodge right`,
  `use_action(u, 'dash', 'right 3')`): the cell that many steps from the
  acting unit's ANCHOR, for a multi-tile body where its anchor shifts to
  (`action._direction_cell`; diagonals per allow_diagonal_movement; a
  reaction counts from the reacting unit); without the field a direction
  word is refused naming it (1251). An action holding `default_arg:
  <key>` (user design, 1305-1307) takes the words after its target
  that hold no `=` as that arg (`action.parse_args_tokens(tokens,
  default_arg)`, from `!action` and `!react`): joined with spaces in
  order, one word converted like a `key=value` value; the key given
  both ways is refused. `_default_arg_field` names in `!action info` a
  key that isn't a plain identifier, `answer`, `map` on a location
  target, or any key on an `entity_list` / `corpse_list` target (which
  takes every bare word); such an action refuses bare words as before.
  `parse_moves(text)` (pure, list-charged, capped at
  formula_size_limit) reads the `!ent move` grammar into one full
  direction name per step (`logic.parse_move_words`, the parser both
  `!ent move` forms use), so a sprint is `!action hero sprint 2 right
  up` walked with `move_step`. A successful
  `!action` (and a resolved exchange) ends with the
  `action_used_message_format` line (`Match.action_used_line`: {actor},
  {action}, {target} as the checks left it, a cell as (x,y), lists joined;
  {actor_name} / {target_name} as say() markers, so a view reads names
  as it sees each unit (the default uses these, V25); the actor's own
  placeholders; empty = no line;
  1148; an exchange stores a cell as [x, y, map, named] and reads it back
  with `target_from_json` for the line, 1153).
- **`run_action`** is transactional: pre-state captured, body run,
  `fail()` / an exception rolls the match back in place
  (`_rollback_match`: serialized state restored, runtime fields and undo
  history preserved). A failing NESTED action rolls back only its own
  effects (check `use_action`'s result to abort the outer one). An
  exception after the acting unit died or left since the body began (a
  reaction it provoked killed it, a tile it walked onto; L61, user
  call, 1325-1326) ends the action there as a SUCCESS: nothing rolls
  back, the `action_actor_gone_message_format` line says why it stopped
  (tagged with the unit's cell at the start), no say_format line, and
  on_action_used fires only while the unit is still in the match; a
  fail() still rolls everything back.
  `action_recursion_limit` bounds how deep actions nest, `action_chain_limit`
  how many one top-level action starts in all (`action.ACTION_RUNS`; past it
  the whole action is refused and rolled back, 1636). `cmd('...')` dispatches
  commands on
  `action_cmd_allowlist` (default `ent`) through `_BufferCtx`, which carries
  the channel and identity of the command that ran the action
  (`_BufferCtx.for_ctx`), so target-host checks (`!ent transfer` / `copy`)
  apply; action bodies can't run admin commands (no admin flag), and save
  a template only where `template` is allowlisted and the runner may save.
  A `cmd()` or `transfer_entity` that can change another match snapshots
  the other matches first for every enclosing action level
  (`_CROSS_LEVELS`), so a failed outer action restores them too (812, 818,
  856). Writing under an `actions` var needs a host (`!ent set_var` /
  `set_vars` / `unset_var`), so a player can't author an action body.
- **The use log** (#307, 1345, 1347): `Match.action_log` (saved, undo
  state, the newest `action.ACTION_LOG_MAX` 2000) gets an entry {unit,
  name, path, tags, turn, round, outcome} when an action runs to its end
  (`run_action`'s success tail: typed, use_action, a body's nested action;
  `use_unit` records a rider's seat action on the rider), and when reactions
  cancel it and it pays (`cancelled_action_cost pay`, `reactions._cancelled`,
  outcome `cancelled`); a refunded or failed action records nothing, and a
  reaction's half (`run_action(reaction_half=True)`) is reactions_used's.
  `count_use(on)` in the action's own programs overrides that for the log
  alone (`action.ACTION_USE_STATE`; an exchange carries it from the
  prepare's run in `ex["count_use"]`). Reads `actions_used(eid,
  since='own_turn', tag=, name=, path=)` / `actions_used_list` (since:
  own_turn / turn / round / ever); writes `actions_used_add` /
  `actions_used_remove`. A new unit under an id (not a revive) starts with
  no uses: `Entity.spawn` drops the id's action and reaction log entries
  and any user's focus on it (`Match.forget_unit_history`, L66, L72).
- **An action's own data** (#22, 1346-1347): `this_action` (an
  `ActionDataProxy`, bound in every program of the action, its conditions,
  list note and a reaction's condition) reads and writes the action's
  dict: `write_var` at its full path for an action in vars (a seat action's
  dict is on its vehicle), a status change of the instance's
  `action_data.<action>` for a status's action (`STATUS_ACTION_DATA_KEY`;
  reads fall back to the definition's action). From outside:
  `action_get(eid, name, key, default=None, path=None)`, `action_set`,
  `action_var_path` (`find_unit_action`: own, status and seat actions; a
  shared name needs `path=`).
- **Cooldowns** (#22, user design, 1346-1347, 1350): an action's `cooldown`
  (a number, or an expression with self = the actor; `_cooldown_field`).
  On success (and a paid cancel) `start_cooldown` writes `cooldown_left`
  (the rule `action_cooldown_start_formula`, binding `cooldown`) and
  `cooldown_started` (turns_elapsed). `run_action` refuses an action whose
  `cooldown_left` is above 0 (reason `cooldown`,
  `action_cooldown_message_format`), a reaction on cooldown isn't offered
  (`reactions._reaction_open`), and a reaction starts its cooldown on its
  first half. `fire_status_tick` at the `action_cooldown_when` phase
  (turn_end default, turn_start, never) calls `tick_cooldowns` for the
  turn's units (attached parts ride the body's clock; a vehicle outside
  the turn order counts on its riders' turns; skipped turns count, extra
  turns don't): each action above 0 takes `action_cooldown_tick_formula`
  (binding `cooldown_left`), skipped in the turn the cooldown started, so
  `cooldown: n` keeps it unusable for the holder's next n own turns; under
  `turn_start` the first own turn start after the use is skipped instead,
  and its stamp cleared (L65). `cooldown_started` (`logic.COOLDOWN_STAMP_KEY`)
  is the match's clock: copies, transfers, templates and prefabs strip it
  (`strip_cooldown_stamps`, L73). A cooldown past `COOLDOWN_MAX` (1e9)
  turns starts none, with a ⚠️.
  `action_cooldown_tags` (default `cooldown`) are added to every action
  with a cooldown (other than a plain 0) at discovery (source `rule action_cooldown_tags`), an
  ordinary tag a status can forbid. The two formula rules lint as
  expressions with their names (`vtt_commands._ATTR_EXPRESSION_RULES`,
  `formula.RULE_ATTR_ROOTS`).
  `!action list` shows the turns left (` ⏳ 2 more turns`), `!action info` a
  `Cooldown:` line (`_action_cooldown_note`, 1752).
- **Facing the target** (#516, user call: on by default, a list in
  order; 1356): `action_faces_target` (default on) or an action's
  `faces_target` (wins). `run_action` turns the actor at the start of
  each attempt, before its first program (`action.face_action_targets`):
  after the checks, so a typed action with reactions turns during its
  prepare-only run, before the window opens; a choice replay turns
  again; a failure rolls it back with everything else; a cancel keeps it.
  Toward each target in turn (ends facing the last), a cell or a corpse's
  cell, a unit's body centre; skipped: another map, the actor's own body,
  `none` targets, a resolving body (`skip_checks`) and reaction halves. A
  glued part turns the body it turns with (§7.10 "Turning"; up to the first
  part that keeps its own facing) and ends facing the target itself; one
  with `__turns_with_body` false, a region part and a located part turn
  alone (1590).
- **Action tags** (#234, 916-918): an action's own `tags` stay with
  it; a container's `action_tags` (any dict above the action: the vars
  root, an item, an `actions` dict, a mount slot) reach every action
  below it; `exclude_inherited_action_tags` (`all` / `*` or a list) on
  an action or a container cuts tags arriving from above, for everything
  at and below it. Discovery carries the (tag, source) chain down the
  walk (`action._inherit_tags`); `Action.tags` is own first, then each
  container nearest first, with `tag_sources` and `tag_problems` (a field
  that isn't a tag list: only its usable words count, `!action info`
  names it). `!action info` lists the tags and their sources, `!action
  list` marks forbidden actions (🚫 status on unit). The body, the
  on_action_* passives and the `_unless` formulas bind `action_tags`;
  reads `action_tags_of(eid, name)`, `action_forbidden_by(eid, name)`,
  `immune_to_action(target, tags, name=None, actor=None)` (for bodies
  that pick their own victims, e.g. from a location).
- **Restrictions** (`_restriction_refusal`, in `run_action` before the
  body, so `!action`, `use_action` and rider actions all pass it): the
  status fields of §7.4 on the actor, its body root and, for a mount
  action, the rider and vehicle with their roots
  (`Match.action_forbid_units`) forbid it; those on an entity target and
  its body root (`action_immune_units`) make it immune. A refusal is a
  clean fail (`forbidden` / `immune`, on_action_failed fires, use_action
  returns False) worded by `action_forbidden_message_format` /
  `action_immune_message_format`; an entity_list target drops its immune
  units with a ⚠️ naming each, refused only when none is left. Corpse
  targets aren't checked for immunity (§8). Then the action's
  `target_requires_tags` / `target_refuses_tags` filters (§7.20) against
  the target's tags, a corpse's included (reason `target_tags`,
  `action_target_tags_message_format`, list targets drop the misfits the
  same way; a filter that doesn't parse refuses every target and `!action
  info` names it). A target its `target_condition` turns down is refused
  in the action's `target_condition_message` when it has one (filled as
  condition_message plus {target}, `action.target_condition_text`; a
  reaction's pick and halves too, #10, 1317). Every expression of an
  action (condition, target_condition, affects, cooldown, list note) reads
  the names its body does: `source`, `args`, `this_action`, `source_zone`
  by attribute (`action.expression_bindings`), actor / action_name /
  action_tags / action_path / vehicle / rider / slot
  (`expression_extras`), so a gun's reach is `source.range`. Both refusal
  messages and say_format fill `{source.<path>}` through the reader
  (`source_field`; one the body used up prints as it was at the start) and `{source_zone}` (1665-1666), and `{self.<path>}` /
  `{target.<path>}` as say_format does (`_format_values`); every
  action_*_message_format takes the acting unit's placeholders beside its
  own (`Match.actor_message`, 1683). `run_action` reads the
  checks in order on what the last kept: `_restriction_refusal`, then
  the target_condition (it was skipped once a list had dropped an
  immune unit), then taunt and fear (§7.4, `action.
  target_source_check` via `_target_source_refusal`: reason
  `target_source`, `action_target_source_message_format` with {source}
  a say() name marker, {rule}, {kind}). A reaction pick (`!react`, an
  auto pick) is judged too (`reactions.source_refusal`, a list refused
  whole), and the re-read drops a target the actor may no longer hit,
  or every target when it must hit a source it no longer names, so a
  reaction frightening the attacker cancels its attack. `!action list`
  marks a steered action with 🎯, `!action info` with `Targets:`
  (`_action_source_note`).
- **Actor tag filters** (#356, 1369): `actor_requires_tags` /
  `actor_refuses_tags` (tag filters, §7.20) read against the ACTING
  unit's tags (`unit_tags`: own, granted, its body root's, engine tags),
  checked in `_restriction_refusal` after the forbid lists (reason
  `actor_tags`, `action_actor_tags_message_format`, `action.
  actor_tag_lines`); a reaction whose reacting unit fails them isn't
  offered (`reactions._reaction_open`). `!action info` shows "Actor must
  match / can't match", `!action list` marks the action.
- **Own-turn actions** (#308, user design, 1370-1371): the rule
  `actions_need_own_turn` (off), or an action's `own_turn` (true / false,
  wins either way; `action.needs_own_turn`), refuses an action used off
  its unit's turn (reason `own_turn`, `action_own_turn_message_format`,
  in `run_action` after the cooldown check). It judges TYPED actions only:
  a typed `!action` / `!ent action` (`action.TYPED_ACTION`, set by
  `_run_action_dispatch`, carried by an exchange as `ex["typed"]` so a
  body resolved later by `!react` keeps it) and the use_action calls its
  own programs make (`formula.ACTION_PROGRAM`); reaction halves, passives,
  hooks, watchers and `!eval` act any time. `Match.acts_on_turn`: before
  the first turn every unit may act; then the turn's unit (an extra turn
  too), a body part on its body's turn, a rider on its vehicle's turn, a
  vehicle on any rider's turn (a vehicle outside the turn order acts on
  its riders'). No host bypass (user call). `!action info` names the
  setting and its source.
- **Destroyed parts** (user design, 1637): an action of a body part that
  lies destroyed (`__part_destroyed`), or a rider's from a seat on one, is
  refused, typed or by use_action (reason `destroyed`,
  `action_destroyed_part_message_format`, `action.destroyed_actor`), unless
  the rule `destroyed_parts_act` (off) or the part's
  `__acts_when_destroyed` says otherwise. An action whose part a reaction
  destroyed before it resolved is cancelled (`_body_phase`; `ex["part_down"]`
  marks one that began destroyed). What the destruction's own hooks start
  may still act (`logic.PARTS_DYING`: on_death, on_part_destroyed). Lists
  mark such actions, `usable_actions` leaves them out; reactions need a
  living unit anyway.
- **List notes and refusals** (W23, the Solis / FCS1 request, 1311-1313):
  the rule `action_list_note` (an expression; empty = none) or an
  action's `list_note` (replacing it; "" = no note) gives a note at the
  end of each action's `!action list` line (after the description,
  before 🚫) and as `Now:` in `!action info`: `action.action_list_note`,
  self = the acting unit (a seat action's per mount_action_actor, with
  vehicle / rider / slot), `source`, action_name / action_tags /
  action_path, `target` None, `args` empty; a text or a list joined with
  ` · `, cut at `LIST_NOTE_MAX` (200). It only reads: a call to a
  mutating function is refused when the rule is set and named as an
  action problem in the field (`formula.note_write_problem`), and
  READ_ONLY_EVAL fails any write while it runs ("(note failed)", the
  error for a host without a team view). Shown where the action shows,
  never on a disguise fooling the view, to other teams' views per
  `action_list_note_visibility` (own: the unit's team's view and a host
  without one; all). The list prints an unmet condition's refusal
  filled (`action_condition_text`, {target} empty), `!action info` it
  and `Met now:`.
- **Choices:** `choose(prompt, options)` / `choose_number(prompt, lo, hi)`
  replay the body: on an unanswered choice the attempt rolls back and re-runs
  with answers replayed in order (`answer=` tokens, else the surface's
  `prompt_choice`; the harness must pre-supply; answers the body never asks
  for are named in a ⚠️, user call). Per attempt the RNG, output
  buffer and summon budget are reset, so side effects before a choice apply
  once. `cancel` aborts; `action_choice_limit` bounds an action's
  choices, answers typed up front included (394-395, 1683). A top-level
  action refused (a choice left unanswered, a fail(), an error) puts the
  RNG back where it stood before (`action._restore_rng`, L121), so the
  retry sees the same options and rolls; the needs_choice refusal lists
  the options (1440).
- **Typed action arguments** (`action.coerce_args_token`): a number, true /
  false, a whole JSON list or object as data (as every stored value, 1638),
  else text (`nan` and `inf` are words) (1682). A program error of an
  action reads `❌ action `x`: Runtime error: ...` everywhere.
- **Choice menus** (#633, 1470): a typed `!action` refused for a choice
  (`needs_choice`; `_obtain_answer` leaves the ChoiceNeeded on the ctx as
  `choice_needed`) is offered through the surface's `offer_choice`:
  Discord posts a select menu of the options (25 a page, ◀ ▶), a number
  form for choose_number, and Cancel (`_ChoiceView`, living
  pending_request_expiry_seconds); the user of the action or a host
  picks, and the pick runs the command again with `answer=<pick>` added
  as a typed command (`_run_as_click`). An action's `private_choice:
  true` posts a button only its user opens (`_PrivateChoiceView`: the
  menu is the click's reply, shown to the clicker alone). `!action list`
  offers a button per usable action that takes no target
  (`offer_actions`, `_ActionButtonsView`; past 25 a line names the rest).
  A choice left unanswered is a question (L146): `_finish_action_fail`
  ends a `needs_choice` quietly (no on_action_failed, no log entry, so no
  undo step or journal entry), and a cancelled choice (`answer=cancel`, a
  prompt's cancel) the same way (user call, 1485); where a menu is
  offered it comes alone; without one a private_choice action's refusal
  names its prompt and no option (L145). An approved request's run
  (L130, user call, 1485) offers its menu too: `run_approved_request`
  sets `APPROVED_REQUEST` (approver, requester, channel, the run's
  depth), and the menu (`offer_choice(..., approval=)`) is the
  requester's, posted in their channel (`DiscordCtxWrapper._channel_of`);
  its pick runs under `MENU_APPROVAL` (that exact command, which
  `_gate_decision` lets through) and `APPROVED_BY`, so the requester's
  pick isn't queued again and the next choice of the action carries the
  approval; a replay sets MENU_APPROVAL for an entry with `approved_by`.
  A button or menu (a "did you mean" pick too) acts on the match it was
  posted for (`_run_as_click` under `_channel_pointed_at`, the harness's
  `?choose` too) and refuses once that match is gone (L134). A private_choice action's answers stay
  out of the undo labels other readers see (L145, user call, 1488): the
  dispatch marks the command (`PRIVATE_ANSWER_CMD`), its undo step keeps
  a second label with `answer=???` (`Snapshot.hidden_label`, saved with
  the snapshot), and `Snapshot.shown_label` gives it while
  `logic.LABEL_ANSWERS_HIDDEN` holds (set in `_run`: the caller's
  VAR_READER isn't None, so a player or a host in a team view): `!history
  list`, the undo previews, the undo reply and the bare `!undo` question.
  Other actions' answers stay readable. A cancel word
  cancels only when no option is named so (`action._cancels`), and an
  option whose type matches the typed text wins (`_match_option`: `'1'`
  picks `'1'` from [1, '1']). Discord: one answer per menu (`_claim`,
  set before the first await, L147), the number form's label within 45
  characters, the range first (L148), and a prompt cut to fit (1482).
- **Dice line** (#520, 1231): `roll()` / `roll_dice()` take `label=`
  and note (label, spec, total) in `formula.DICE_LOG`, which `run_action`
  sets to a fresh list per attempt (a choose() replay or a failed attempt
  drops its rolls; a nested action collects its own) and a damage
  forecast sets to None. After success (and after a prepare-only run)
  `Match.action_dice_line` builds the line per `action_dice_line` (off /
  on / labelled), `action_dice_line_format` and `action_dice_roll_format`,
  surfaced tagged as about the actor (`unit_tag`), so a view that can't
  see it drops it; each reaction half is its own run_action, so its line
  is about the reacting unit (user call). Each roll also notes the unit
  whose formula made it (its `self`, bound when the namespace is built,
  V27, user call, 1247); a roll by another unit than the actor (a hook on
  a target) is a `logic.DICE_ROLL_RE` marker in the line, and the reply
  filter keeps the rolls of units (or corpses) the channel's view sees
  (`join_dice_rolls`, `_dice_roll_shown`), dropping a line left with none.
  The actor's own rolls stay, one per target its body hit.
- **Zone targets** (#311, user design, 1410): target types `zone` /
  `zone_list` take zone names (`parse_target(missing_zone=)`, the view
  through `vtt_commands._query_zone`, a hidden zone in the two-sided
  wording; `coerce_target` for use_action). The runner binds each as an
  `action.ZoneTarget` (`zone_targets`): a `str` subclass (so zone
  functions and store names take it, a var stores it as text through
  `store_value`, deep copies keep the match reference) with `.name`,
  `.cells`, `.map`, `.def`, `.owner` read live. target_requires /
  refuses_tags read the zone's tags (`_target_tag_lines` kind `zone`),
  target_condition binds it by attribute, the actor turns toward the
  zone's cell nearest its body, the action-used line and say_format print
  the name; immunity doesn't apply.
- **Zone-granted actions** (#338, user design, 1411): a zone's or
  definition's `actions` (`ZONE_ACTION_FIELDS`, `zone_action_fields`,
  persisted with the zone and in `normalize_zone_def`; `Match.zone_actions`
  merges the definition's, live, under the zone's own by name),
  `action_reach` (Chebyshev from any body cell to any zone cell, default
  `ZONE_ACTION_REACH_DEFAULT` 1; an action's own `reach` wins) and
  `action_tags`. `discover_actions` adds `zone_actions_offered`: each zone
  on the unit's map holding actions (`zones_with_actions`) whose view the
  unit's body team sees, for a living unit that isn't a glued part or a
  hidden rider; container `zone:<name>` (`ZONE_SOURCE_PREFIX`,
  `zone_of_action`). `source` is `ZoneSourceProxy` (the zone's data,
  written through `store_write`, so store clamps apply), `source_zone`
  names it (an `_ACTION_BINDING_NAMES` entry), a `zone` target defaults to
  it. `action_value` / `action_write` keep the action's data in the
  zone's data under `action_data.<action>`; `start_cooldown` records
  `cooldown_user`, and `tick_cooldowns` counts a zone action down on that
  unit's turns, or on every turn when that unit is dead or gone or none is
  recorded (a prefab stamp records the stamped unit's new id, or nobody
  when the unit wasn't in the rectangle; 1563). `!action <u> <a> zone=<name>` picks among zones in reach
  (two refused, naming them). `!zone action <name> list | remove | reach |
  tags | <action> <field> <value>` (`_zone_action_edit`), `!zone def
  action`, `!system zone action`. Reactions held by zones aren't offered.
- **Rider actions:** a rider gets its slot's actions, those of containers
  inside the slot (`slots.gunner.turret.actions.fire`, 1631), plus the
  vehicle's actions whose `allowed_slots` list its slot; `mount_action_actor` decides
  who is `source`; `vehicle` / `rider` / `slot` are always bound. A rider's
  own action and the vehicle's can stand at one path (`actions.dodge`): they
  are told apart by identity, never by path; the bare path is the rider's
  own and `<vehicle>:<path>` names the vehicle's (`action.action_by_path`,
  `action_menu_path`; `!action`, `!action info`, `!react`, Tab; 1731).
  use_action takes a full path when two items share a name
  (`formula._one_action`, 1732).
- **Status actions** (#412, 1301-1302): `discover_actions` adds each
  held status's `actions` (`status_field`, level entries included) with
  container `status:<name>` and path `status:<name>.actions.<a>`
  (`STATUS_SOURCE_PREFIX`), so `!action <eid> <a>` and `use_action` find
  them by name; reactions included (`reactions._status_reaction_holders`
  adds their holders to the candidates). `source` is a
  `StatusSourceProxy` (`action.make_source`): reads the instance's
  field, else the definition view at its level; a write goes through
  `_emit_status_diff` like status_set (max_level, hooks, lines). The
  status's `action_tags` reach them as a container's. Under a team
  view a status action shows only where the status does
  (`Match.action_visible` through `status_visible_to`).
- **Composed patterns** (no engine feature needed): channeled actions break on
  move / damage through passives (442); charge-up attacks count turns in a
  var (443); armor-limited penetration loops `entities_on_los` with an
  accumulator (393).

### 7.7 Command scripting

- **Inline `$()` args** (#651: also inside a word, `$(pool)d10>=6f1`, each
  piece one word, a result with spaces refused naming the word; `_dollar_spans`;
  L129, user call, 1484: an argument with whitespace OUTSIDE its `$()`
  pieces (a quoted body, a sentence, a format rule) is kept as typed, so
  a stored formula's `$()` runs when it runs; one that is a `$()` whole is
  evaluated; `\$(` is an escaped `$(` (kept by the splitter, its backslash
  dropped by `resolve_arg_token`), and `answer_token` escapes a menu
  pick's or journal answer's text):
  any command arg `$(...)` is evaluated as a READ-ONLY
  expression after the access gate (`raw_args=True` commands — eval, batch,
  run, foreach, macro, ent — resolve their own). `validate_arg_safe` allows
  only `ARG_SAFE_FUNC_NAMES` (no mutators, no `!func`s); a result with spaces
  stays one argument, and a list or a dict is typed as JSON, so a command
  stores it as data (`_stringify`, 1664). `inline_args_access` = host refuses players' `$()`
  (fog matches: formulas see everything) (539-543, 549-550). The command
  line splitter keeps an unquoted `$(...)`'s inner text as typed
  (`_split_words` / `_dollar_end`: `$(len('abc'))` lost its quotes to
  shlex, #11, 1317).
- **A command typed as one quoted text** (`!batch "ent hp hero 5" ; "turn
  next"`, `!dry "..."`) is the command inside the quotes
  (`_unquoted_line`, 1601).
- **`!batch a ; b ; ...`** = one undo step; `!batch strict` stops at the first
  refusal (#583) and undoes the lines before it (every match restored in place, created
  matches removed, deleted ones restored as the original object even when
  a line made a new match under the id, pointers and rules restored;
  bot-wide settings are not; a line that crashes undoes like a ❌, as does
  an unknown command (`_ErrorWatchCtx`: a typo'd line used to be skipped
  and the lines after it ran), and a
  deleted match comes back with its history, saves and journal, and a request
  an undone line approved or denied waits in the queue again, 1628) (692-693,
  816, 1167). A macro that stops on an error inside a batch or a sweep is
  that line's refusal (`_IN_SCRIPT`), and the next lines run unless the
  batch is strict (1556). A dispatched line may keep its `!` (`dispatch_no_snapshot`
  strips it): the line splitter drops it only for a typed batch / sweep
  with a `;`, so a one-line `!batch !ent ...` and a batch or sweep under
  `!dry` / `!simulate` answered "Unknown command `!ent`" (1167). **`!run <file>
  [args ...]`** reads a saves-folder file (admin) as a macro body (#589,
  1507): `$1` / `$name` / `${name:default}` from the arguments (a `$name`
  with no argument stays as written), `if` / `repeat` / `let` / `stop` /
  `fail`, the step budget shared with the macros it runs; a quote left open
  continues on the next lines not starting with `!`, joined with `\n` as
  the GUI and Discord join a body typed over lines (`quote_unclosed`; the
  CLI's `...` prompt continues one the same way; Y10, 1221); an unclosed
  quote or block refuses the file before anything runs. Both nest
  within `macro_recursion_limit`.
- **Code marks** (user call, 1639): on every surface a ``` block outside
  quotes is one argument, its text as typed (quotes, line breaks; the
  language word, blank lines around it and common indentation dropped), and
  an inline `` `code` `` word keeps its inner text and its backticks (a text
  may want them; a formula drops them, §4 "Body sources")
  (`_split_words` / `_code_span`; `_split_semicolons` cuts nothing inside
  one). A line that leaves a block open goes on up to the closing ```, blank,
  `#` and `!` lines included, on Discord, in the GUI and `!run` files when
  the block closes later (`in_fence`), in the CLI until it does.
- **Text as people type it** (71, 1699): a `'` after a letter or digit is an
  apostrophe and opens no quote (`_apostrophe`; `f'...'` aside); a call or an
  index typed without quotes around the formula keeps the quotes inside its
  brackets (`_formula_span`: `!eval say('hi')`); the tail of a command that
  takes a sentence is kept as typed (`_TEXT_HEADS`, from `_SENTENCES`: say,
  log add, remind, match pause, deny, history note, describe, template notes;
  and `_LABELS`, of one line: legend, status message / team_label; add a new
  free-text command to one of them), as is a
  `!macro set` body (`_RAW_MACRO_TAIL`), whose lines split on `;` outside
  quotes. completion.py's splitter follows the same rules. `!func def <name>
  "<body>"` defines a function without parameters. A macro line that leaves a
  quote open goes on over the next ones to where it closes
  (`_quoted_over_lines`, 1706), and `\n` in a sentence is a line break
  (`_typed_text`: say, log add, remind, the pause / deny / win reasons, 1707).
- **Formulas that can only fail** (76, 1769): a command that stored a formula
  which compiles and will still fail ends with a ⚠️ (`_stored_formula_notes`):
  a call with arguments its function doesn't take, a local only ever added
  to (`counts[u] = 1` with no `counts = {}`; not in action programs, which
  start with their prepare's locals). The validators every store runs
  through record what they checked (`formula.note_stored`,
  STORED_FORMULAS: since the last reply, and before it, so a refused line's
  are dropped), and `formula_index.stored_notes` judges them with the lint's
  rules when the command ends (nothing is said where formula text is hidden
  from the caller). A store that validates another way calls
  note_stored itself.
- **JSON in single quotes** may hold a `'` in its texts (`_quoted_json`,
  1771): the quote ends where the JSON does.
- **Formulas typed without quotes** (user call, 1714): a command whose last
  slot is a formula takes it as typed, its own quotes included, as one
  argument (`_formula_tail` over `_FORMULA_HEADS`, what stands before the
  formula per root; completion.py refuses to import while a usage string
  ends in a formula no head finds, so a new one is added there), with the
  command's options before or after it (`_FORMULA_END_KEYS`). Also: a
  `set_var` / `data` value whose path names a formula field, a formula or
  free-text rule of `!system set`. A quoted formula reads as before
  (`_starts_quoted`; `'a' + x` is unquoted). `!assert` takes a quoted message
  after it (`_assert_words`); `!func def total a + b` has no parameters
  (`_func_params_end`). `!watch add` takes two formulas and keeps its
  quotes. Tab completes in them. Checked over the suite: 6,397 of 6,440
  quoted formulas split the same without their quotes (the rest are
  `!assert` with two texts, or a formula that is itself one quoted text).
- **Chat lines that go on with a command** (user call, 1715):
  `message_commands` cuts a Discord message or a GUI block into commands.
  The lines after a command that don't start with `!` go on with it when it
  is left open (a ``` block, a shape mask, an import's JSON, a quote), when
  it ends in a sentence typed without quotes (`_text_goes_on`: blank lines
  make paragraphs; a history note joins them with a space; a text rule's
  value too) or in an unquoted formula (`_formula_goes_on`: the most lines
  that read as one formula with it; lines that are code with a mistake
  (`_LIKE_CODE`) belong to it, so the refusal names the mistake; a remark
  (`gg, nice`, `_holds_remark`) stays out). Any other line stands alone.
  The lines under a bare `!macro set <name>`, a bare `!batch` and a batch or
  sweep ending in `;` are its lines (`_script_goes_on`); under a macro whose
  body began on the first line only those that read as macro lines
  (`_macro_line`, 1751). When the first line under a bare `!macro set` /
  `!batch` starts with `!`, every line up to a blank one is its line, the
  `!` taken off (`_bare_script`, 1760); so are the `!` lines right under a
  sweep that names no command and a bare `!dry` or `!simulate <n>`
  (`_TRIAL_HEAD`; they ran for real), and
  the ones inside a macro's `if` / `repeat` up to its `end` (`_open_block`;
  1768). A quoted line with a `;` of its own (a sweep inside a batch or
  another sweep) stays one line (`_nested_line`; `$id` behind its `;` is the
  inner sweep's, `_sweep_line`). `!if` / `!repeat` / `!let` alone are
  answered as macro lines (`_CROSS_REFS`).
- **`!find` words as typed** (72, 1711): `_find_tokens` turns the words of
  `!find`, `!foreach`, `!selector def`, `!turn roll` and `find:"..."` into
  one word per predicate before they are parsed: `hp > 5` joined, a comma or
  `and` between two left out, `"team=red hp>5"` taken apart, `name=Big Ogre`
  kept together; a new command taking `!find` words calls it. `id=` compares
  a unit's (a corpse's) id unless it holds a var of that name, so `!foreach
  id=a|b ; ...` sweeps named units, which a stray-word refusal of several ids
  points to (`_with_units_note`). A word that is no predicate says what it
  could be (`_find_word_hint`), an empty result that capitals count
  (`_case_notes`). A gamerule typed by one of its words lists the rules
  holding it (`logic.near_rules`, 1712).
- **Typed cells** (user call, 1640): `(3,4)`, `(3, 4)`, `[3, 4]` and `3,4`
  are two words wherever the command's usage takes `<x> <y>` (a shape
  too): `_typed_cells`, before `_slot_keywords`, reads the usage forms
  (`_CellReading`) and splits the fewest cells that make a form fit, so a
  name or a value of that shape stays one word. A new coordinate slot is
  written `<x> <y>` / `<x1> <y1>` / `<dx> <dy>` in the usage string to get
  this. Action targets do the same (`action._spread_cells`), and `origin=`.
- **Positions of refused lines** (#588, 1505): a container running more
  than one line passes each line a `_PosCtx`, which puts the line's place
  before a refusal's first line (`Refusal.at`, `where` outermost first):
  `line N (`!cmd`)` for a batch, `` `unit` [line N] `` for a sweep (a cell
  `(x,y)` for a cell sweep), `macro `m` line N` (the body line, `!macro
  show` numbers them), `` `file` line N `` (the file's line). Nested
  containers chain, only the innermost showing its command.
- **Lines of `!batch` / `!foreach` are gated** (`_GATE_LINES`, checked in
  `dispatch_no_snapshot`): each typed line passes the per-match gate as its
  caller, so an access override opening the container opens only the
  container; a macro body, action `cmd()` lines and an approved request
  aren't gated again. Nested batch / foreach runs (`_run_container`) count
  toward `macro_recursion_limit` with macro runs, and the nested runs of
  one top-level container share `macro_step_limit` (one step per nested
  run: a sweep rerunning itself per unit fans out); either limit is
  reported once and the rest of the nested runs stop quietly (818).
- **Macros** (`!macro set/run/list/show/remove`): `$1..$N`, `$@`, `$#` (the
  current `repeat` iteration) (single-pass substitution); a `$N` past the
  args given becomes empty text, with no refusal (user call): an optional
  arg is tested with `if "$3" != ""`, and a line that needed it fails after
  the earlier lines ran; `${N:default}` / `${name:default}` give defaults,
  and a `key=value` run arg is NAMED when the body uses `$key` / `${key...}`
  (`_macro_args`; otherwise it stays positional, user call), while a `$name`
  with no such arg is left as written (so `!foreach`'s `$id` inside a macro
  works); control flow `if / elif / else / repeat / end`
  with read-only conditions (a negative `repeat` count is refused);
  `macro_repeat_limit`, `macro_step_limit` (counts
  dispatches AND loop iterations, shared by nested runs through
  `mgr._macro_budget`), `macro_recursion_limit`; an `if` whose condition
  can't be read stops the macro (`!macro set`, `!system macro set` and lint
  name a control line that can't run whatever it is given,
  `_macro_formula_problems`; 1679), as does a `repeat` whose count can't be
  read or is negative (pass 57: it skipped the block and ran on); one
  undo step
  (425-426, 544-546, 555-556, 817). The interpreter (`_parse_macro`,
  `_exec_macro`, `_run_script`, a `_Script` per run) reads (line, text)
  pairs, shared with `!run`. `let <name> = <formula>` (#355, 1506; read-only
  like an `if`; `$( ... )` written around a `let`, `if` / `elif` or
  `repeat` formula or pieces of it reads as parentheses, a `$(` inside a
  string literal staying text, `_strip_dollar`, 1552) is read once where it stands
  and pasted as text into later lines as `$name` / `${name}` (`_let_text`:
  text as is, lists and dicts one word, formula literals), shadowing a
  named arg, unseen by a nested macro run; an `if`, `repeat` or `let`
  formula also reads it by its bare name (`if got == 'gold'`, where `$got`
  pastes the word gold; `_let_value`, a function's or a binding's name
  excepted; 1772); `stop [text]` ends the macro,
  `fail [text]` ends it as a refusal naming its line. A line that is a
  command may start with `!` (`!stop` runs an alias of that name).
  **Stepped macros** (#500, 1508-1509): `!macro step <name> [args] | status
  | reset | <n>` (`_macro_step`): `cue <title>` lines (top level only) cut
  the body into steps, else each top-level line or block is one (a `let`
  runs with the next, `_macro_steps_of`); `Match.macro_steps` (saved, undo
  state) keeps the next index and the `let` values; a step ending in
  `fail` (or a failed `!assert`) stays next, `stop` finishes the list,
  `!macro set` / remove / rename reset / drop / move the pointer. Each macro records its author
  (`Match.macro_authors`); a body a non-host wrote runs its lines gated as
  the runner, like a typed batch (855). A non-host can't replace, rename
  or remove a macro a host wrote (or one with no recorded author), and
  `!macro list` / `show` mark a macro a non-host wrote (871). Aliases and
  `!func`s record their author the same way (`alias_authors` /
  `func_authors`, `vtt_commands._AUTHORED`): a non-host can't change a
  host's, and listings mark a player's (878).
- **`!foreach <selector> ; <cmd> [; <cmd> ...]`**: the `!find` selector
  grammar; `$id $name $x $y $team $map $i $n` substituted single-pass; targets
  resolved before any command runs; one undo step. Host-gated, EXCEPT that a
  sweep whose every inner command is player-available downgrades to `all`
  (`_foreach_read_only`, default-deny: aliases, `$` in the command position,
  self-dispatching commands and elevated args keep it gated). A non-host's
  sweep skips units their POV can't see, and so does a host's in a
  channel with a team view unless pov_host_names_hidden (1402)
  (486-490, 557-558, 564-565).
- **Named selectors** (#151, 1510-1511): `Match.selectors` (name -> `!find`
  words, text or {body, description}; a system library, copied into new
  matches, `!match sync selectors`, `!system selector`), edited with
  `!selector def|list|show|describe|remove|rename` (`check_selector_text`
  refuses listing words, `cells:`, `dead` / `all` and a selector naming
  itself). The text is stored with each word quoted only where it must
  be (`selector_text`: a `where:` formula as `where:"..."` when it holds
  no `"` or `\`) and read back with `!find`'s splitter (`selector_split`;
  a quoted first word was taken as a command root and crashed, pass 56).
  A `where:` failing inside `@name` is named in the query's ⚠️ with the
  selector (`_NamedSet.preds`). `@name` is a `!find` word (kind `named`; `!@name`, `|`
  alternatives) in `!find`, `!foreach` and list targets
  (`action.selector_word`): `_bind_find_named` reads the selector's words
  once per query through the query's view as a sub-query (`_NamedSet`:
  units at once, corpses on first need), refusing a missing name, a loop
  (`_NAMED_SELECTORS`) and nesting past `SELECTOR_NESTING_LIMIT` (8).
  `select(name, dead=False)` (ARG_SAFE, loopable; `select_ids` through a
  `_FormulaQueryCtx`: no view) gives a formula the ids. The formula index
  reads selector text (mode `selector`: `@name` refs, `where:` formulas)
  and `@name` words in command text (certain on `find` / `foreach` /
  `action` / `react` / `ent` / `selector` lines); a rename rewrites only
  `@old` words and `select('old')` there (no bare-word pass).
- **`!find`** selectors: `var<op>value`, `status:`, `group:`, `action:`,
  `map:`, `near:<eid>:<r>` (a unit the query POV can't see reads as
  missing; only its map), `within:<x>:<y>:<r>` (on one map, §7.8), a
  leading `!` negates, `|`
  alternatives (an alternative that doesn't parse reuses the previous kind and
  key); `show:<csv>` (incl. `status`), `sort:<var>[:desc]`, `count`, `ids`
  (536-538, 631, 694-695); a leading `dead` searches the corpses
  (`_find_match_corpse` over the snapshot: vars through the reader,
  statuses, tags, its `groups`, size category; `near:` / `within:` from
  every cell of the body; `action:` refused), `all` the units then the
  corpses, and `!foreach dead|all ; ...` sweeps them with `$id $x $y`
  where a corpse lies (#454, 1198-1199); `sum:` / `avg:` / `min:` / `max:<var>` print
  the count and the total over the matches holding a finite number there,
  read through the query view and the var reader (#453, 1193).
  Words naming another thing (#452, 1364) resolve once per query in
  `_bind_find_refs` (beside `_bind_find_chains`): `zone:<name>` (units
  with a cell in it, `entities_in_zone`; a corpse by its body's cells; a
  zone the query view can't see reads as missing), `part_of:<eid>` (the
  whole part subtree, destroyed parts included), `riding:<eid>[:<slot>]`
  (direct riders; an unknown seat refused), `sees:<eid>` (range, LOS and
  stealth, `unit_sees_unit`; a non-host under a team view asks only about
  its own team's units, as `!map ent_sight`); on corpses only `zone:`
  matches. `where:"<expr>"` (#552, 1365): a read-only expression
  (`_check_where_formula`: the `$()` test), self = the candidate (a
  corpse's id), read in `_selector_view` (the reader's `private_view`,
  secret rules hidden as in `$()`), refused to a non-host under
  `inline_args_access host`; words holding it move last, each reading
  counts against the owner limit `selector_formula_checks` (2000) and past
  it the query is refused (`_WhereState`); one budget per QUERY (X32,
  `_query_budget`): the readings of all its `where:` words together, and
  one formula_cell_limit of cells shared by every area builder they call
  (`formula.QUERY_CELL_BUDGET`, charged by `_cell_budget`) and every
  `sees:` sight line; since X34 the budget covers the whole COMMAND
  (`_QUERY_COMMAND`, set in `_run_top`: a sweep's or batch's queries
  share it) plus a work counter `formula.QUERY_WORK` charged by the list
  budget (1439); a runtime error is no match,
  counted in one ⚠️, and a comparison whose value names a var the units
  hold (`hp<max_hp`) ends with a ⚠️ naming `where:` (`_selector_notes`);
  `var:hp>5` is the comparison `hp>5`.
  A `|` inside a `where:` formula is formula text.
- **Cell sweeps** (#455, 1366): `!foreach cells:<x1>:<y1>:<x2>:<y2> |
  cells:zone:<name> | cells:tag:<filter> | cells:all | cells:free ; ...`
  (`_select_cells`, `_foreach_cells`): words AND, `!` takes cells away
  (one plain word needed), `map:<name>` picks the map, else a zone word's
  (a zone on another map is refused), else the channel's; `tag:` reads
  `tile_tags` (template and ground included), `free` no `cell_occupant`
  the view sees; the smallest plain word is enumerated, the others
  tested; a view sees only its cells. Tokens `$x $y $map $i $n`; `$id` /
  `$name` / `$team`, unit words and `dead` / `all` are refused; refused
  past formula_cell_limit cells or macro_step_limit commands (cells x
  commands).
- **Selectors as list targets** (#433, 1367-1368): `action.parse_target(...,
  select=)`; an entity_list / corpse_list target takes `!find` kind words
  (`action.selector_word`, `SELECTOR_KINDS`: never an id, ids hold no
  `:`) and `find:"<words>"` (comparisons included; a bare `team=blue`
  stays an action arg), a location_list target `cells:` words.
  `vtt_commands._target_selector` reads them through the channel's view
  for everyone (a host too, unless pov_host_names_hidden), the words AND
  together, typed ids first, matches merged after them without the
  duplicate warning; a selector matching nothing is refused when no id was
  typed, else a ⚠️. `!action` and `!react` pass it.
- **One verb per meaning** (#561, user design, 1376): `remove` deletes a
  thing (a unit, zone, template, match, map, definition, folder, level
  entry, hook), `unset` deletes a data key (`!ent unset_var`, `!zone
  unset`, `!tile unset`, `!match var unset`, `!map var unset`, `!status
  level <n> <l> unset <field>`, `!ent status <id> unset`, `unset_data` of
  tile / zone definitions), `clear` empties; `cancel`, `ungrant`, `!match
  resume drop` and `!system unset` keep their words. `del` / `delete` /
  `drop` / `rm` are aliases of `remove` (`_SUB_ALIASES`), of `unset` where
  the command only deletes data (`!tile del`, `!map var del`), and the old
  nested words (`delete_var`, `del-data`, `del-hook`, `del-status`, a level
  entry's `drop` / `del`, `folder delete`) still run (`_NESTED_ALIASES`).
  `_canonical_sub` rewrites both right after alias resolution in `_run`
  and `dispatch_no_snapshot`, so handlers, usage strings and the access
  tables (ELEVATED_ARGS, `_LIBRARY_EDITS`, the journal tables) see one
  word. A zone's single cells are `!zone cell add | remove <name> <x>
  <y>` (`!zone add` stays the short add); `!zone remove <name>` deletes
  the zone.
- **Words for making a thing** (user call, 1717): `new`, `create`, `make`,
  `add`, `def`, `define`, `set` (`_CREATE_WORDS`) are aliases of a command's
  own creating word (`_CREATORS`, `_NESTED_ALIASES` for `tile def`, the
  system libraries, `team passive`, `zone hook`, ...), unless the word is a
  subcommand there or means something else (`!ent set`, `!match set`,
  `!status add <unit> <status>`: `_CROSS_REFS` points on; `!status add burn`
  defines). `!tile def set` / `!zone def set` write data. The tail readers
  look for the canonical words, so `split_command_args` and
  `_formula_tail` read the line through `_canonical_tail`; the args keep the
  words typed (undo labels, the journal). A map can't take one of these
  names (`MAP_RESERVED_NAMES`, asserted). `!help ent new` reads as `!help
  ent add`.
- **Refusals that point somewhere** (#562, #597, 1375): a stray-word or
  missing-argument refusal shows the one or two usage forms closest to the
  words typed (`_rank_forms`: the form's literal words typed, then a form
  the words fit) and "the closest of N forms; `!help ...` lists all"; when
  the typed words fill a form in another order (`_reordered`) it names that
  order, and a typed top-level command offers it as a pick
  (`offer_suggestions`, the W20 offer; batch / macro lines only name it).
  An unknown subcommand gets the closest subcommands by spelling and, from
  the hand-written `_CROSS_REFS` table (a one-word entry answers an unknown
  root: `!attack` -> `!action`, `_root_cross_ref`; 1680), the command that does what the
  word suggests (`!ent teleport` → `!ent tp`); the stray refusal of a real
  subcommand carries the table's pointer too (`!status remove hero burn`
  → `!ent status hero remove burn`). A second word that is no subcommand
  there (`!tile def wall`, `!tile def glyph wall #`) is answered the same
  way, naming `new` or the data command (`_names_second_word`); a usage
  that is one long form shows its closest alternatives (`_LONG_FORM`).
  `show` and `info` stand for each other where a command has one of them
  (1669, 1671). `_CROSS_REFS` also holds `(root, "*")`
  entries for a word no subcommand is close to and tips for a command typed
  without its arguments, and a channel without a match names the ids to
  `!match use` (`_no_match_text`; 1701).
- **Forgiving forms** (#584, #598, user picks, 1373-1374): `!ent move` /
  `!ent push` take count and direction in either order (`logic.
  parse_move_words`: a count before a direction wins, a count ending the
  move or a comma group counts the direction before it); passive options
  (`target=`, `scope=`, `priority=`, `extra_turns=`, `condition=`) on
  either side of the formula; `!macro set` splits a one-line body on `;`
  (`_macro_body_lines`, the rest of the line kept from a `batch` /
  `foreach` piece on); a bare `!ent status <id>` lists; a bare `!undo`
  asks yes / no for `!undo command 1` (`offer_confirm` with a `("command",
  seq)` stamp, `undo_offer_stale`; else `prompt_choice`; elsewhere it names
  the command; `_undo_turns_back` says where the turn goes, 1740).
  `!tile fill <template> <shape>` runs as `place_area`; an option given to a
  command that only makes a thing (`!tile def new water glyph=~`) is answered
  with the command that sets it (`_set_after_text`). `_slot_keywords`: an optional single-word slot of the one
  usage form the words pick (`[level]`) may be given as `level=2`, never a
  key the form takes as an option itself or a literal flag
  (`_FLAG_WORDS`); a later slot named while an earlier one stays empty, or
  a slot given both ways, is refused. A command with several forms (71,
  1700): the forms whose fixed words fit the typed ones and that have the
  slot are the candidates (`_fixed_words_fit`, `_named_slots`), then the one
  whose slot comes next (`_slot_comes_next`), and a flag word after it stays
  in its place (`!undo command N=1 confirm`, `!dist a b metric=manhattan`).
  `!status apply|force` read `level=`
  and `duration=` themselves, each usable alone (1374). `!zone hook <name> <when> <formula>`
  / `!tile hook <x> <y> <when> <formula>` set a hook without `add` (the
  bare name / cell lists them); `!mount <rider> <vehicle>` takes a
  vehicle's only seat; `!prefab save <name>` without a rectangle saves the
  whole map. **`path=value` pairs** (74, 1750): where a usage form ends in
  `<path|key|field> <value>`, pairs write each value, all or nothing
  (`_pair_writes` reads them off the usage string, `_run_pairs` runs them
  under one reply; `$()` per value; what a server-wide write stored before a
  refusal stays and is said); a new command with such a form takes them by
  itself. Spaces around each `=` are read too, a quoted value keeps its own
  `=`, and `mana += 5` is answered with the `!ent var_add` that adds
  (`_add_to_path`, 1760). Two or more pairs behind a path are written under
  it (`!ent set_var ogre actions.hit target=entity body="..."`), and `!tile
  def new wall glyph=# block=true` (zone definitions, statuses, a system's
  too) makes the thing, then sets each field through its own subcommand, any
  other key as data (`_new_with_fields`; a key a letter away from a field's
  is refused; 1771). `!zone new [<name>] <x> <y> | <shape>` makes the
  zone on those cells; `!tile fill <template> <cells>` and `!tile place
  <template>` with two corners run as `place_area` (1759). `!ent damage |
  heal` read `attacker=` / `giver=` as `from=` (1765). `!ent clone <id>` mints the copy's id, `!ent pull <id> <unit>`
  pulls toward the nearest cell of that unit's body, `!ent revert <id>` takes
  the one form stored (`_form_stashes`; 1756), `!status apply <unit> <status>
  level 2 duration 3` reads the keys as words (`_canonical_sub`, 1757).
- **Forms typed another way** (73): `_typed_form` rewrites a line's text
  before anything splits it: `!func def dbl(x) x * 2` (`_plain_signature`),
  a `where:` formula without quotes (`_quoted_where`: the longest text that
  parses), spaces around a data write's `=`, a damage step's side or `before
  x` as plain words, `!schedule add round ...` (1720-1721, 1724, 1733),
  `!func def play u, card <body>` (`_spaced_params`, 1763).
  Options typed before the words a command needs go behind them
  (`_options_behind`, before `_typed_cells`; `!gclamp add max=100 mana`
  clamped a var called `max=100`), and a word with an `=` can't name a new
  table, macro, alias, status, watcher, passive, clamp or tile template
  (`_option_as_name`, `_NEW_NAME_AT`; 1722). A rule holding a comma list takes
  a JSON list (`logic._listed_words`). `!alias def` keeps the rest of the line
  as typed, as `!macro set` does (`_RAW_COMMAND_TAILS`, 1734).
- **Command twins of formula functions** (W18, user picks, 1272-1274):
  `!ent clear_var` (var_clear), `!say [to=<team>] <text>` (say / say_to:
  posted here and, through the R5 post queue `mgr._window_posts`, to every
  other bound channel, `to=` only that team's; `{<unit id>}` names a unit
  as each view sees it; a public line is a `say` log entry), `!log add`
  (log()), `!ent spawn_from_var` (summon_from), `!ent damage ...
  spread[=<mode>] [fragments=] [origin=<x,y> radius=]` (damage_spread),
  `!ent hit_location` (side_hit + hit_location), `!dist <a> <b> side
  [flank=<c>]`, `!map raycast` (cells or units) and `!map random [free] [rect|zone=]
  [for=] [fit=]` (host-elevated, reserved map names), `!find` / `!foreach`
  `chain:<eid>:<count>[:<jump>]` (chain_targets in chain order;
  `formula.QUERY_HIDDEN` keeps the bounce off units the query view hides).
  The function-backed forms call the function through `_call_function`,
  all or nothing as `!eval`.
- **"Did you mean"** (W20, user design, 1275): a refusal naming an action
  the unit lacks (`logic.DidYouMean` from `!action` / `!react`, carrying
  the candidates) or a unit id no unit holds (the lookups' NotFound
  wordings, `_UNIT_MISS_RES`) offers the names at least
  `suggestion_similarity` % close (difflib, default 75, 0 = off), at most
  3; ids equal apart from digits (and a minted `_<n>` counter,
  `logic._digitless`) never suggest each other; unit candidates
  are what the channel's view shows (`_refuse_with_suggestions`). A name in
  other capitals and the id of the unit shown under the typed name (`Big
  Orc` for `orc_3`, `_ids_shown_as`) come first, and a pick also replaces
  the word inside `near:<id>:<r>` or `for=<id>` (`_swapped_word`; 1701). A
  handler that catches a VTTError refuses with `_refuse_ex(ctx, ex)`, which
  passes a missing unit on to the offer. A missing unit whose corpse the
  view sees is answered with where it lies (`_corpse_note`, 1726). A typed
  top-level command on a surface with `offer_suggestions` asks the typer
  (Discord `_SuggestView` buttons + No, only the typer; the CLI / GUI
  prompt queues the pick, `ctx.queued`; the harness `?pick <name>|no`);
  the pick runs as a typed command. Batch / macro / sweep / action lines,
  an approval and a replay get the names as text.
- **`!assert [--as eid] "<expr>" [msg]`**: read-only; a failure raises
  `AssertionStop`, and batch / run / foreach / macro stop on the `ASSERT_STOP`
  sentinel; in an action, `cmd('assert ...')` fails the action (601-603).
  A formula with spaces typed without quotes is refused (`_FORMULA_GLUE`:
  only its first word was checked, the rest read as the message, so it
  passed).
  A false assert names the part that was false and the values it read
  (`_assert_detail`, #426, 1334).
- **`!dry <command ...>`** (hosts only) runs a command, shows its replies and
  the diff of the channel's match, then restores every match
  (`_snapshot_all_matches` / `_restore_all_matches`, the `!batch strict`
  machinery) and each match's RNG state. `_DRY_ACTIVE` makes
  `dispatch_no_snapshot` refuse, also inside a batch / macro / foreach it
  runs, what a match rollback can't undo (`_dry_refusal`): server-wide
  edits, files, template writes, undo / history (kept across a rollback),
  approvals, `!match remove/pause/resume`, a nested `!dry` (768), and the
  forms of a match command that reach past it (`_dry_reaches_out`: `!var
  rename ... system`, a rename with `templates=yes`, a confirmed `!search
  ... replace=` over the system or a library). No choice menu or action
  button is posted from a dry run, a simulation or a strict batch
  (`_may_offer`: its click would act for real later; the refusal lists the
  options), and a warning said once is due again after the run is put
  back (1556). Before
  it lists the changes a dry run settles sizes and zone grants, polls the
  watchers (their lines print with the command's; grants settle again
  when one fired) and sweeps `__delete_when_empty` maps, as the command
  itself would (1165).
- **`!simulate <n> [seed=] [steps=] [until=] [tally= ...] [units=] [vars=]
  <command ...>`** (#230, hosts only, 971-974) runs a command n times on
  `!dry`'s machinery (`_DRY_ACTIVE` holds the root, `"dry"` or
  `"simulate"`, so the same refusals apply and neither runs inside the
  other) and reports the channel's match: per unit the vars that changed
  as distributions (a number as its change, mean / min / max; a unit gone
  without a corpse is its own bucket), deaths / revives / removals, the
  cell it ended on, statuses gained (with level) and lost, units spawned,
  and the runs with a ❌ reply (`_sim_report`). Each run rolls from its
  own generator (`<seed>/<run>/<match>`; `seed=` reproduces, else a fresh
  seed named in the report), replies go to `_SimCtx` (no prompts or
  boards), its formula log is dropped, and after each step it settles
  zone grants, fires watchers and resets the summon budget, as a top-level
  command would; then every match is restored and, at the end, each
  match's RNG and history numbering. `steps=k` repeats the command per
  run; `until=` (read-only, after each step) ends a run, and a winner
  `declare_winner` set is tallied: a scripted fight is a macro playing
  one turn. `tally=` (read-only) records a value per run. The steps of all
  runs share the owner limit `simulate_step_limit` (1000); a run it cuts
  is left out with a ⚠️. Runs yield the event loop between them. A run
  with a ❌ or an unknown-command reply counts as failed. Reaction
  windows (user call): `reactions=stop` (default) ends a run at a window
  that waits for answers, the action unresolved, and the report counts
  those runs; `reactions=pass` closes each such window after the step as
  if its units had passed (`_sim_pass_windows`, at most
  `_SIM_WINDOW_PASSES` per step), with a note. Units in auto mode react
  either way, and a batch or macro can answer with `!react` lines (1169). A run
  puts back only the matches it reached (`logic.MATCHES_TOUCHED`:
  `MatchManager.get`, `copy_entity`, `require_target_host`) plus any
  deleted or replaced; every match goes back once at the end (X16).
  The report reads the board as the caller may (V21, 1035): units and
  corpses the query view hides are left out (a run ending with a unit out
  of sight shows only that), vars through the reader (private ones out,
  a disguise's decoys), and `until=` / `tally=` run in the reader's
  `private_view`. A run in which `tally=` can't be read (its unit died) is an
  outcome of its own; it is refused only when no run could read it (1729).
- **`!again`** reruns the caller's last top-level command in the channel
  (runtime-only `mgr._last_commands`; never records `again` / `as` / clicks;
  refused inside dispatch_no_snapshot; always player-available) (639, 646).
  `!again <word>=<new> ...` (#499, 1340) swaps an argument equal to the
  word, or the value of a `key=<word>` argument (`_again_swapped`; a swap
  matching nothing is refused), and the remembered command stays the one
  typed (user call), so `!again gob1=gob2`, `!again gob1=gob3` work from
  one attack. Every swap is read from the command as typed, so `a=b b=a`
  trades two units, and `7=9` swaps a number (1727).
- **Aliases** (`!alias`, per match; system aliases via `!system alias`)
  resolve BEFORE the access gate; an alias can't take a command's name
  (refused at def / promote, ignored if saved). Command roots, aliases and
  subcommands are case-insensitive (`!Ent`, on Discord too; `_lowered_sub`),
  and a line typed on a phone or pasted reads as meant: non-breaking spaces,
  `—as` for `--as`, `–1` for `-1` outside quotes (`_PASTED_SPACES`,
  `_typed_dash`; 1626). `!func` defines formula functions
  (`formula_function_recursion_limit`; the value is the trailing
  expression, and a body ending on an if / elif / else returns the
  trailing value of the branch that ran: `_branch_results` stores it in
  `_FN_RESULT` after the checks, Y5, 1217); parameters may carry
  defaults (`!func def g a,b=0,c='x' ...`, `logic.parse_func_params`:
  values only, a plain word read as text since the command line drops
  quotes, none after a parameter without one; `FormulaFunction.defaults`,
  saved only when set) and calls may name them (`g(1, c='y')`; an
  unknown keyword, a parameter given twice, a missing one or too many
  arguments refused cleanly; #2, 1314). `!eval [--as eid]` runs a formula,
  all or nothing like an action (user call): refused part-way, its writes
  are taken back, other matches too (`_eval_all_or_nothing`, 247, 960;
  a program `formula.program_is_read_only` passes, the `$()` test over
  its calls with only bare-local assignments, runs without that
  serialization and its refusal doesn't claim to have changed nothing,
  X13);
  `!eval --trace ...` lists, in order, the formula's own `entity[x]` /
  `match.` reads (`FormulaEngine.trace_reads`, so engine-side checks such
  as the death condition stay out) and every var write / delete the eval
  caused, hook writes marked ↳ by `_var_event_depth` (`logic.VAR_TRACE`,
  `record_trace` in `write_var` / `remove_var` and the match-var writers;
  at most 1000 entries, 60 shown) (894).

### 7.8 Geometry, movement and blocking

- **Maps** (`Map`; `docs/multi_map_design.md`, steps 1-2d built): a match
  holds its grids in `Match.maps` (name -> Map, in creation order, saved
  as `map_order` since files sort keys; a new match has one, `main`,
  `DEFAULT_MAP_NAME`). A Map is the grid alone: size, tiles, zones (stored
  per map), fog memory (`explored`), reveals and map vars, with the
  methods that need nothing else (`in_bounds`, `tile_*`, `zone_*`,
  `zones_at`, `to_dict` / `from_dict`). Units stay in the match's one pool
  and name their map in `Entity.map` (set by `spawn(..., map_name=)`;
  parts, segments, revived corpses and clones take their parent's /
  corpse's / source's map). Match code that needs units takes the Map it
  works on: `mp` params, resolved by `map_of(e)` (a unit's map),
  `get_map(name)` (None = the only map; a match with several refuses,
  so a call site that forgot its map fails loudly instead of using the
  wrong one), `_map_for(mp, e)` (given, else the unit's, else the only
  one). Occupancy, sight, fog, blocking, hooks and rendering all filter
  units by map; a team sees a map only through its units on it. Corpses:
  `find_corpse(id)` -> (x, y, corpse, map) on any map, `all_corpses(mp)`
  one map, `every_corpse()` all of them. Templates, statblocks and summon
  snapshots strip `map` like x / y. Formulas: §7.8 "Maps in formulas".
- **Maps in formulas** (step 2b): the unit-less spatial functions
  (`formula._MAP_ARG_FUNCS`: tile_*, cell_entity, entities_at / in_* /
  on_los, cells_in_*, free_cell_near, in_bounds, grid_width / height,
  has_los, can_see, team_sees_cell, cell_blocked, clip_cells, ...) take
  `map=`: a map name, `view` (the command channel's map, through the
  `logic.COMMAND_VIEW` context var `_run_top` sets; refused outside a
  command) or `@<unit>` (that unit's map; `map_of(unit)` reads the same).
  The call runs on that map (`_map_stack`, read by `_cur_map()`).
  Without it a formula uses its hook's map (tile_map / zone_map), else the
  match's only map; on a match with several it refuses, naming them (no
  fallback on `self`). A cell result on a map other than the formula's
  own is `[x, y, map]` (`_tag_cells`). `random_cell` / `random_free_cell`
  also take a list or `all` (one pick across those maps, every cell
  equally likely, always `[x, y, map]`; a zone names its own map).
  Summons (`summon*`, `summon_template*`), `move_entity(eid, x, y,
  map=)` / `move_entity(eid, coord)` and `transfer_entity` take the map
  in the slot after the coordinates (after the radius for the `_near`
  forms; `summon`'s id prefix only as `id_prefix=`, 877); a summon defaults to
  the hook's map, else `self`'s, else the only one; `move_entity` to
  another map is a cross-map move (returns `[x, y, map]`; a passenger is
  refused and a driver moves its vehicle, as `!ent tp`, 872). `coord_x` /
  `coord_y` read triples, `coord_map` names the map (None for a pair);
  `nearest_cell` / `face_toward` / `clip_cells` honour a triple's map;
  across maps `can_see` / `has_los` are False and `nearest_cell` None;
  the coordinate wrapper answers no relation for cells on two maps (or a
  cell on another map than the function's unit / zone):
  `formula._CROSS_MAP_NO_RELATION` (distance / angle / direction_to None,
  has_los / occupies / cell_in_zone False, the line searches []); the
  writers and reads with no such answer refuse; an untagged pair is on
  map= or the formula's own map (936). A
  location target is a `Coord` with `.map` (the actor's, or a triple's
  map via `use_action`; stored as `[x, y, map]` only when it isn't the
  actor's); a body passes `target` whole to a move or a summon, since
  `target.x, target.y` drop its map. `entity_center`, `aoe_origin` and
  `footprint_cells` give `[x, y, map]` for a unit on another map, as
  `corpse_at`. `maps()` (loopable), `map_var_get / set / del / keys / has`
  (dotted paths on a map's vars, `map=` or the context map; a setting var
  takes what its command stores, `logic.map_setting_value`). `map` is a
  reserved var path like x / y / name: `entity[x].map` reads the unit's
  map and no var can take the name (831-836).
- **Map management** (`!map new <name> <w> <h> | list | delete | rename |
  copy | use | var`, `_map_manage`): names follow `check_map_name`; the
  `!map` subcommand words plus all / view / clear / full / none are
  reserved (`MAP_RESERVED_NAMES`, drift-guarded), so `!map <name>`
  renders that map. `match_cell_limit` (ceiling) bounds the summed area
  (new, copy, a growing resize). `delete` follows `map_delete_mode`
  (refuse lists the units; kill kills them in id order, then drops tiles,
  zones, corpses, fog and channel state naming the map, and from wreck
  records; a carrier dying on a map being deleted ejects no one onto it);
  the last map can't go, nor one whose deletion would destroy every other
  map (`_maps_lost_with`; maps destroyed with it are named). `rename` rewrites every stored `[x, y, map]` list naming it
  (`_rename_map_coords`: unit vars, corpses, match vars, team data, tiles,
  zones). `copy` takes size, tiles (no corpses), zones and map vars,
  renaming each zone `<zone>_<new>` and leaving auras with their units.
  Zone names are unique across the match (`Match.zone_map`, `find_zone`
  and the zone wrappers find a zone's map by name; creating one needs a
  map on a match with several) (782-785).
- **Map vars and settings:** `!map var set|get|del|list` (free-form,
  dotted). Every per-map display setting IS a map var: fog, fog memory,
  background (+ mode), borders (+ colour, opacity), hidden layers, named
  by `MAP_VAR_NAME_RULES` (`map_fog_var`, ...); a map without the var
  reads the old rule live (`fog_enabled_by_default`, `show_borders`, ...,
  `Match.map_setting`). Each map remembers its var names (`Map.var_names`,
  stamped at creation by `fill_default_map_vars`); a rule change moves
  the var on every map (`sync_map_var_names`, `var_name_collision`;
  `_rename_system_map_var` refuses a shared name or, under refuse, a taken
  one, and moves the `default_map_vars` key). `default_map_vars` (MERGE
  rule, `!defvar map`) fills a NEW map's missing vars (786-788).
- **Which map a command means** (`vtt_commands._resolve_maps`): `map=`
  (a name, `a,b`, `all`, `view`) > the unit the command names > the only
  map > the channel's map (`Match.channel_map`: `!map use <name>`, else
  the followed map). `strict` callers (tile edits, zone creation,
  `!reveal_fog`, setting writes, `!ent add`, `!template spawn`) refuse the
  channel's map with the map list and syntax, `!map use` included (user
  call: a host who forgot it would edit the wrong map); `map=view` names
  it on purpose. `many` callers fan out (`_fan_out`: one run per map
  under `Map <name>:`, a map's ❌ doesn't stop the rest); placements take
  one map. Replies name the map on a multi-map match (`_on_map`); so do
  `!ent info` (`{map_shown}` in entity_info_format) and `!ent dump`
  (789).
- **Following** (`Match.followed_map`): each turn start records the actor
  per team and for the omniscient view (`last_actors`, saved); a board
  follows only a map the team has seen (else its first listed map), there
  where that unit stands now, else its last map (a cross-map move
  updates the record), else before any turn the team's first unit, else
  the first map. `channel_maps` (`!map use`) and `channel_views` (cameras,
  per map) are per channel display state: no undo step, kept live across
  an undo (`UNDO_IGNORED`), so a player's pans can't fill the undo window;
  the journal still records a `!map use` (`JOURNAL_IGNORED` leaves
  channel_maps in), since `map=view` and strict edits read it (790, 815).
- **Unseen and hidden maps** (step 2c): a team has seen a map when fog
  is off there, or it has a living unit (root body's team), a reveal or
  fog memory there (`Match.map_seen_by`; an omniscient view sees all).
  An unseen map shows per its `unseen` setting (map var named by
  `map_unseen_var`, `!map unseen <mode>|default`), else the
  `unseen_map_display` rule: `show` (renders, all fog), `blank_named`
  (blank board naming it), `blank_unnamed` (default; listed and counted
  as `unseen_map_unnamed_label`, naming it refused), `hidden` (not
  listed, not counted, not nameable) (`map_display`, `listed_maps`,
  `map_named_for`, `map_label`, `map_heading` "map `x` (2 of 3)"). A
  blank board is `map_blank_text` (`unseen_map_message_format`): ASCII
  renders the text alone, `render_scene` returns a scene with `blank`,
  which `SceneRenderer` draws as that text (parity). Reads under a team
  view (`_resolve_maps` when not strict, `!map <name>`, `!map use`,
  `!find map:`, completion) refuse a map the view may not name with the
  same two-sided wording as a missing one (`_map_for_view` /
  `_no_such_map`); so do `!map remove / rename / copy / attach / detach /
  shape` for a non-host an access override opened them to (L142, 1480),
  and a zone on such a map is hidden from the view (`zone_visible_to`,
  L139); a refusal of a map edit naming the units in its way names those
  the view sees and counts the rest (`Match.units_named_text`, L140);
  host-only strict edits state the facts. `!map list`
  under a view lists what it may know of, "not seen yet" rows without
  size; the omniscient list names each map's unseen mode. Boards: a
  Discord board browses maps (◀ ▶, a select menu past 5 maps, the 25
  around the shown map plus ◀ ▶ past 25,
  `_BoardView`; `_board_map` keeps the browsed map until `turns_elapsed`
  changes); the GUI has a "Map:" dropdown with the same rule, shown
  whenever a match is (`1. main (8x6)`: a size only for a map the view
  has seen; `GuiApp._update_map_pick`); the CLI uses `!map <name>`
  (837-838, 841).
- **Nested maps** (step 3, 844-848): `!map attach <map> <unit>` /
  `!map detach <map>` (host) make a unit carry a map (`Map.vehicle`,
  saved; a unit may carry several; a body part can't). A map can't be
  attached to a unit standing on it or inside it, and a move
  (`move_to_map`, `check_map_nesting`) can't put a carrier inside itself;
  nesting is bounded by the owner limit `map_nesting_depth` (default 4).
  Helpers `maps_carried_by`, `outer_map_of`, `map_depth`, `maps_inside`;
  formulas `map_carrier(map)`, `inner_maps(eid)` (loopable),
  `outer_map(map)`. Inner maps are ordinary maps otherwise (lists,
  boards, unseen rules, `map=`); `!map list` says "carried by `x`" (or "in the wreck of `x`") only
  when the view can see x. Boarding is composed (an action in, a hatch
  tile out; `!help map attach`). `on_map_vehicle_moved` fires from
  `fire_entity_moved` for the units on every map the moved body carries
  (`map_vehicle` bound, the inner map as `context_map`), and for the
  maps nested deeper inside those whose `nested_vehicle_moves` setting is
  on (map var named by `map_nested_vehicle_moves_var`, else the rule,
  default on; a map set off stops the chain, `_vehicle_move_maps`, 862).
  A carrier's
  death (`Match._map_vehicle_died`, after `_process_death` leaves its
  guard): per occupant in turn order the death effect (`__map_vehicle_
  death_effect` > the vehicle's var named by `map_vehicle_death_effect_var`
  > the rule) and `on_map_vehicle_death`, then the survivors are ejected
  around the vehicle's body (`_eject_spot` / `_nearest_fit_cell`, which
  skip cells that block the unit for tp; no room = stays, ⚠️), then
  `map_vehicle_death_map` (`__map_vehicle_death_map`): destroy kills the
  rest and drops the map, the corpses this death made ejected or lost
  per `map_vehicle_corpses` and those already lying there per
  `map_vehicle_existing_corpses` (both default eject, per-unit
  `__`-prefixed overrides); wreck keeps it and every corpse on it, records it in the corpse
  (`maps`, a revive re-attaches it) and runs the wreck formula
  (`map_vehicle_wreck_var` / `_formula`) with the wreck as its map. A
  despawn ejects and detaches (`_release_inner_maps`, from
  `Entity.remove`); transfers and copies of a carrier to another match
  are refused (carried maps don't cross matches yet). The map var
  `__delete_when_empty` deletes a map of its own once no unit is on it
  (swept after each top-level command, `sweep_empty_maps`). A walk ends
  where a hook put the walker (`move_dirs`, `move_group_dirs`).
- **Map roles and carried maps in libraries** (#509, 1471-1474): a
  carried map has a role on its carrier (`Map.role`, saved; a wreck keeps
  it for the revive), set by `!map attach <map> <unit> [as=<role>]`
  (default the name less the unit's `<id>_` prefix, `map_role_for`; one
  map per role and carrier), read by `inner_map(eid, role)` and
  `map_role(map)`. Prefabs, entity templates and `!ent clone` carry the
  maps their units carry as RECORDS (prefab.py `capture_map_record`: the
  saved name, role, vehicle id, size, map vars with `map_var_names`
  differing from the defaults, and the whole map's contents in the
  prefab level shape, `capture_area`, the maps its units carry nested);
  fog memory and reveals stay out. A template's outermost records name
  `@root` as vehicle and a zone named `<unit>_<x>` as `@root_<x>`
  (`Match.carried_map_records`); the rule `template_save_entities_inside`
  (on; `!template save ... save_entities_inside=`) decides whether units,
  corpses and nested maps go too, for clones as well. A stamp, spawn or
  clone plans first (`plan_records`: the inner units' ids from one id
  map, each map named `<new vehicle id>_<role>` (numbered when taken), a
  refusal past the `name_length_limit` rule (user call: refuse, never
  shorten; §7.16 "Matches"), and
  `max_maps_per_match`, `match_cell_limit`, `map_nesting_depth` over
  the whole tree), follows stored `[x, y, map]` values to the new names
  (`remap_map_coords`, all at once), and rebuilds each map once its
  vehicle stands (`build_record`: voids, vars moved to the match's setting
  names by `Match.settle_map_vars`, tiles, corpses, units, zones named
  after the carrier by `inner_zone_base`), outermost first, inside the
  operation's rollback. Inner maps keep their orientation under
  `rotate=` / `flip=`. `max_maps_per_match` (100, ceiling) also bounds
  `!map new` / `!map copy`. Transform stashes, `entity_snapshot` /
  `summon_from` and a wreck corpse's maps in a prefab carry no maps (user
  call, for now). Copies (1479): ids a stamp, a carrier's
  template spawn or a clone planned stay out of id minting while it runs
  (`Match.planned_ids`, `_planned_ids`; L132: a summon in an
  on_entity_spawned hook took one and refused the whole copy); each
  carried map is held to the match's max_grid_dimension (`plan_records`,
  and `!map copy` in `copy_map`; L135); a carried map's zone with no cells
  is kept (`capture_area(whole_map=True)`, L150), as is a zone owned by
  a saved corpse (its owner follows the corpse's new id); a rider hidden
  inside its vehicle is measured by the vehicle (`prefab._hidden_rider`,
  and `_validate_placement` checks only its anchor; L152); capture notes
  carry no ⚠️ of their own, each caller adds one.
- **Roster on several maps:** `!list` / `!state` group units by map then
  team, or team then map (`roster_map_grouping`; teams in order of first
  turn, the team a disguise shows), corpses by map (`_roster_groups`); a
  one-map match lists as before (840).
- **Cross-map moves** (`Match.move_to_map`, `!ent tp <id> <x> <y>
  [<map>]`): the whole carried body (`carried_body`: parts, riders,
  segments resettled behind the head, located parts at their anchor
  offset) and its auras move; all or nothing (footprint and every located
  part must fit). Exit hooks on the old map, enter / stop on the new,
  `on_entity_moved` (`from_map` / `to_map`, equal for an ordinary move),
  then `on_entity_changed_map`. `!ent add` / `!ent clone` / `!template
  spawn` take `map=` (791, 793).
- **Queries:** units on different maps have no distance (`!dist`
  refuses); `!find` / `!foreach` take a `map:<name>` selector, `near:`
  matches only the reference's map, `within:` reads its cell on the
  `map:` word's map else the channel's (`_bind_find_maps`); `!foreach`
  substitutes `$map` (792). Death / revive line tags carry the map
  (`UNIT_LINE_TAG` `<match>|<unit>|<x>|<y>|<map>`).
- **Grid:** square cells, 1-based; `max_grid_dimension` (default 500, owner
  ceiling) checked on create and resize. `!map resize <w> <h> [anchor]`
  shifts everything coordinate-bearing by the anchor's offset (units, tiles,
  corpses, zones, fog memory and reveals, camera views, snake trail vars);
  a shrink that pushes units off follows `map_resize_shrink_mode` (block /
  kill, looping until nothing is off-grid).
- **Void cells** (user design, 1053-1057): a map's rectangle can hold
  cells that don't exist (`Map.voids`, saved as row runs only when
  non-empty), so a map takes any shape; the grid stays square cells.
  `Map.in_bounds` is False on a void, so everything gated by it
  (placement, walks, pushes, teleports, footprints, tile / zone writes,
  zone fills, aura stamps, ring searches `_ring_cells`, random cells, the
  area builders via the third item of their `bounds`, `line_cells`
  listings) treats a void as off the map; `Map.in_rect` keeps the
  rectangle for coordinates, rulers, resize, prefab corners and the cell
  limits (`match_cell_limit` counts the rectangle). Refusals name a void
  as one (`Map.off_text`; a body grown onto one too, L53). `Match.set_voids(mp, target, confirm)` is the
  one edit: units on a cell turning void follow `map_void_occupied_mode`
  (refuse / kill, the resize kill loop), and dropping tile data,
  corpses, zone cells or a kill needs `confirm` (NeedsConfirm listing
  them); fog memory and reveals there drop silently; no cell left is
  refused. Resize shifts voids with the anchor (grown cells are
  ordinary); `!map copy` carries them. Sight: `cell_opaque` reads a void
  per `void_blocks_sight` (map var named by `map_void_blocks_sight_var`,
  else the rule; default off: sight passes over a void). Distance stays
  geometric; a diagonal step between two void corners is allowed (user
  call: corners never block a step). Commands: `!map void list | add |
  remove <x> <y> | rect | line | remove all [confirm]` (`list` is a
  player read, refused to a team view under void_under_fog fog, where
  `!map cell` answers an unseen void as any unseen cell), `!map
  shape <map> <mask> [confirm]`, `!map new <name> shape=<mask>`; a mask
  is one character per cell, a space a void (`_parse_shape_mask`: rows on
  lines or `/`-separated, a ``` fence dropped), kept as typed by
  `split_command_args` (`_RAW_SHAPE_TAIL`) and by the Discord / GUI line
  grouping (`shape_command`) and the CLI (`import_unfinished` with an
  open fence). Formulas `is_void`, `void_cells` (loopable), `void_add(x,
  y, confirm=False)` / `void_remove` (mutating, zone grants settle). Removing
  voids re-stamps the map's auras (1646).
- **Movement verbs:** `!ent tp` / `move` (count first, `allow_diagonal_movement`)
  / `push` / `pull` / `swap`, group moves (`group:<name>`,
  `mount_group_move_mode`), formula `move_entity` / `move_step` (a real
  one-step walk) / push / pull / swap. Every verb validates the WHOLE swept
  footprint and the final footprint (`_validate_placement`,
  `_occupancy_ignore` for the mover's own body / segments / group), fires
  per-cell hooks and on_entity_step, stops when the mover dies, and
  redirects a mounted driver to its vehicle (`_mount_move_redirect`; a
  passenger is refused; a glued or region part can't move by itself, the
  refusal names its root, `Match.body_root`). `!ent swap` checks the two
  new footprints against each other. The raw `move_to` and spawns are
  never gated. A forced move (push, pull: `logic.FORCED_MOVE_KINDS`, read
  from MOVE_KIND in `move_dirs`) keeps the unit's facing; a walk turns it
  each step; a formula turns a pushed unit with set_facing (user call,
  L115, 1445). A pull (`pull_entity`) steers by the body's side nearest the
  point, each axis its body spans the point on needing no step, and stops
  once the body covers it (1583).
- **A move ends where its hooks leave the unit** (63, 1592): once a hook of a
  move under way killed, moved, seated or attached the mover (`move_mark`
  before, `move_settled` after), the rest of the move and of its hooks
  don't run. The exit hooks run before the unit leaves, so the plan is read
  again after them: a landing cell taken meanwhile, a swap partner gone, a
  destination map deleted end the move with a `🛑 ... stays at` line. The
  replies say where the unit really is.
- **Walks that stop short** (pass 56, user call, 1549): a walk checks the
  cells it ends on before its first step; its hooks may then drop a unit
  there. `move_dirs` (and each member of `move_group_dirs`, one watch for
  the whole group) commits its steps in `Entity._walk_steps` under a
  watch on the unit index (`Match.walk_watch`: a listener set, plus the
  index and entities objects, so a rollback's rebuild counts too). A
  touched unit that isn't the walker or carried by it (`_carried_by`:
  a rider or part at any depth) and stands on the walk's end cells
  (`walk_end_cells`: the footprint at the end, a snake's segments where
  they would end, every position ahead for a push or a pull; tested
  against every unit touched since the watch began when they change: a
  new group member, a walk cut short) makes the next step check again
  (`walk_stop_short`): a taken end (the footprint, a snake's segments as
  they would trail, `_snake_trail_positions`) stops the walk at the
  furthest position short of it where the body fits, else where it
  stands; a push or a pull (`forced`) stops in front of the first unit
  in its path, as its own check does. A `🛑` line names the cell and the
  unit (`walk_stop_line`, tagged as about the walker; ⚠️ when no cell had
  room), the stop and moved hooks fire where it stopped, and `taken=`
  gives the steps taken (`!ent move` / push / pull replies). A walk
  whose hooks move nothing onto those cells costs what it did (a
  140-step walk past 2,000 units with a hook writing another unit each
  step: same time). A listener set leaves `listeners` by identity
  (`walk_watch_end`): `list.remove` took the size sweep's empty set.
  A hook that changes the walker's footprint (pass 57, 1550) makes the
  next step judge the rest of the path for the new body
  (`walk_stop_short(rejudge=<block mode>)`: each position on the map,
  clear of units and not blocking that mode), so a body grown mid-walk
  stops before a unit, the map's edge or a blocking tile.
- **Group teleport** (#604, user design, 1360-1363): `!ent tp group:NAME
  <x> <y> [<map>] [near=<r>]` / `group_tp(group, x, y, map=None,
  near=None)` (mutating; returns [id, x, y(, map)] per member) through
  `Match.teleport_group`. The top-left corner of the box around the
  movers' bodies lands on the cell (user call: no lead member), each
  keeping its offset. `_group_movers` (shared with the group walk) drops
  riders per `mount_group_move_mode` and glued / region parts whose body
  is a member (refused alone); a snake segment of a member head, and on
  another map anything a member carries (`carried_body`), goes with it;
  members standing on two maps are refused; on another map a part alone
  is refused. All or nothing: every mover's cells (on another map its
  located parts' too, and room for its segments) on the map, clear of
  units that stay (the movers' bodies ignored; on the same map a located
  part that isn't a member stays and counts) and not tp-blocked; the
  refusal names each member and why (`occupied_text`). `near=` searches
  Chebyshev rings for the nearest corner where everyone fits (ties by
  row, column), cells tested charged to `formula_cell_limit`. Commit per
  mover in group order: same map `_group_tp_one` (Entity.tp's hook
  order, the landing re-checked), another map `move_to_map`; a hook that
  leaves no room for a later mover rolls the whole teleport back
  (`_rollback_match` + history rewind). `near=` on a single unit is
  refused. Rotate / flip: idea #629.
- **Blocking:** a cell blocks a mover when its tile or a covering zone or a
  corpse evaluates truthy: tile `block` data > template > `tile_block_condition`;
  zone `block` data > `zone_block_condition`; `corpse_block_condition`
  (bindings corpse_id / corpse_team). Expressions with `self` = mover, or bare
  bools; FAIL-OPEN (a broken or unreadable condition doesn't block — give
  gating vars a `!defvar` default). `block_walk/tp/push/swap` rules: walk /
  tp / swap raise `Blocked`, push / pull stop before the wall. `!map cell
  <x> <y> for=<eid>` explains a cell, naming conditions that failed.
  `cell_blocks` (raw), `_check_block(mode)`, prim `cell_blocked`.
- **Arriving on a blocking cell** (#556, user design, 1418-1419): rule
  `spawn_block_mode` ignore (default: occupancy only) / refuse / nearest.
  `Entity.spawn` judges the body's cells as a teleport does
  (`Match.arrival_blocked_cell`, block_tp, every cell and a located part's;
  a glued or region part and a rider arriving mounted never) with `self` = the arriving unit, registered for the
  check by `Match.arriving(e)` (in `entities`, on no map, so no index or
  geometry meets it). refuse raises `Blocked` (`Occupied` inside a revive,
  so revive_blocked_mode decides: refuse keeps the corpse, nearest
  searches past blocking cells); nearest moves the spawn to
  `_nearest_fit_cell` (which skips tp-blocking cells) with a ⚠️ naming
  both cells. The searching forms (`_find_free_cell_near`: summon_near,
  count=) pass over blocking cells unless ignore; a clone without
  coordinates always did (`_clone_spot`). Every creation path goes through spawn: `!ent add`, summons,
  template spawns, clones, `copy_entity` arrivals, prefab stamps; a stamp
  sets `SPAWN_NO_RELOCATE` and, under refuse or nearest, refuses whole
  naming the blocked units (`prefab._spawn_each`). A located part or a
  segment never moves aside: blocked, it is refused (a summon names the
  part it couldn't make, a clone or copy refuses whole). A clone or copy whose
  root moved lays its located parts (and a copy its snake trail) from
  where the root landed. Replies print where the unit stands (`e.x` /
  `e.y`), never the typed cell. A body's located parts are judged with
  it (`logic.SPAWN_BODY_PARTS`, set by summon_entity / spawn_template:
  `_body_parts_blocked` / `_body_parts_fit`, so `nearest` finds a spot
  where the whole body fits, and a Blocked part re-raises from
  `_apply_statblock_parts`, L96, 1433). A template or clone of a map
  carrier keeps its carried maps (#509, 1441, §7.8).
- **Facing:** `!ent face <id> <dir|cw|ccw|toward ...>`, `set_facing`,
  `face_toward` all via `set_entity_facing` (`allow_diagonal_facing`;
  re-seats region-slot riders). `facing_toward` is angle-based from the body
  centre; `direction_to` snaps by the signs of dx / dy — (5, 1) is `right`
  for one and `down_right` for the other (613-614). New units face per
  `spawn_face_toward_center` / `spawn_default_facing`; template spawns and
  restored parts keep their saved facing. A body's glued and region parts
  turn with it (§7.10 "Turning"): every facing change of a unit in play goes
  through `Match.turn_unit` (set_entity_facing, a walk's steps), which turns
  them; a raw `e.facing =` is for restores, a body before its parts.
- **Teams and relations:** a unit's team is the `team_var` var, stored and
  read as text (`team_text`, §7.1; None / "" = no team). `relation`
  arguments filter any / hostile / ally / same_team / attackable
  (`is_hostile`; `is_attackable` honours `friendlyfire`). The team var
  holds the EFFECTIVE team: a status's `team_while` can decide it, the
  unit's own team waiting as its home team (§7.4 "Team statuses"). A
  body part's team var always equals its body root's (#344, user call:
  parts are locked to the main body's team).
- **Directional sides:** `relative_angle`, `relative_side`, `side_hit(target,
  x, y[, sides, corner_arc])` (`front` / `back` / `left_side` /
  `right_side`, plus diagonal corners when `sides=8`, each corner spanning
  `directional_corner_arc`°), `directional_get(eid, base, x, y)`,
  `facing_of`. Multi-tile targets use the box hitbox (`side_hit_hitbox_mode`):
  the bearing is scaled by the footprint half-extents (434-436).
- **Flanking:** `flanking_angle` (bearings from the target's centre at least
  `flanking_min_angle` apart, box-scaled), `flanking_line` (the segment
  between the two flankers crosses opposite sides / corners of the target's
  body, exact arithmetic), `flanking` per `flanking_mode` (687-688).
- **5-10-5 measuring** (#641, 1464): metric `alternating` (aliases
  `alternating_distance`, `5-10-5`: max + min // 2, `logic.metric_gap`
  behind `_rect_gap`) in distance, the body gap, auras, cone round ends
  and `!dist`; the rule `default_distance_metric` (square_radius) is the
  metric of calls naming none (the namespace's `_dm` wrappers: distance,
  cells_in_burst, entities_within, nearest_entity, entities_in_area,
  corpses_within, entity_distance, zone_distance, chain_targets; `!dist`,
  `near:` / `within:`, `!zone anchor` and `!map preview burst` through
  `vtt_commands._default_metric`, L131, 1478); fog keeps
  fog_range_mode. `cells_in_burst` takes an origin on a grid line (x.5,
  `_half_coord`): each cell counts the squares to that line (PF2e
  bursts from a corner: 4 / 12 / 24 / 44 squares).
- **Corner-to-corner lines** (#638, 1465): `logic.segment_pieces` walks a
  segment between two points in doubled cell units (exact), listing the
  cells it crosses and the pairs it only runs along or past;
  `Match.corner_line_blocked` judges one line under los_corner_mode (the
  two bodies and off-map cells never block); `Match.corner_blocked` takes
  the best corner of a's space against the best square of b (0-4 lines
  blocked, charged to formula_cell_limit). Formulas `segment_cells`
  (`touch=`, `map=`), `cell_corners`, `body_corners`, `corner_lines`
  (one cell a side), `corner_blocked(a, b, field=, units=)`,
  `has_los_corners(a, b, need=any|all|n)`.
- **Line kinds** (#107, user design, 1536-1537): `los=` names what stops
  a line: true / `sight` (opacity, the viewer's conditions), `move` (a
  cell blocking a walk for the caster, `_check_block` walk; a void
  stops it), `tag:<filter>` (a cell whose tile, template, ground or a
  covering zone has matching tags), `when:<expression>` (read once per
  cell per call, self = the caster, tile_x / tile_y / tile_map bound;
  an error refuses the call) or a name from the system rule
  `line_kinds` (MERGE dict, `!system linekind list|set|remove`,
  `logic.line_kind_problem`: a word, no built-in name, a base form, not
  another kind). `logic.parse_los_spec`, `Match.line_kind_spec` /
  `line_blocker(spec, caster, mp)` (a memoized per-cell test, None for
  sight's off words). Every kind walks `_los_stop` (its `blocks=`) with
  the corner rule of los_corner_mode; units never stop a line (the
  rejected `block_entities`). `Match.los_keep` keeps an area's cells a
  line reaches: from each body cell of the caster when the area starts
  in its body (any one is enough), else from the origin; a half-cell
  origin walks `corner_line_blocked`; the cell that stops a line is
  reached; charged to sight_check_limit. `los_line_prefix` cuts a thin
  line at its blocker, traced between the line's own ends (a cell list
  leaves out a void or off-map end, 1587). On `cells_in_burst` / `cells_in_line` /
  `cells_in_cone` (with `caster=`), `entities_in_area` /
  `entities_in_cone` (a unit counts when a line reaches one of its cells
  in the area), `has_los` / `raycast` / `first_opaque` /
  `entities_on_los` / `entities_in_line_until`, auras (`anchor_los`,
  §7.12 "Shaped and occluded auras"), and the shape grammar's
  `los` word. A rect takes none (no centre).
- **Shapes** (#594, 1538): one grammar for every area command
  (`vtt_commands._shape_split` / `_shape_cells`, `SHAPE_HELP`): `rect`,
  `burst` (a point, or `from=<eid>` from the whole body), `cone`, `line`
  (`width=`), `cells:` words, options `los` / `los=<kind>`,
  `min_cover=`, `metric=`, `end=`, `origin=`. Read by `!map preview`,
  `!zone fill / add / cell remove`, `!tile place_area / fill / clear`,
  `!reveal_fog` (`at` / `around` stay as spellings) and `!map void
  add|remove`; two bare numbers are a cell and four a rectangle's corners in
  every one of them, `shape_cells` and `!zone new` included (1759).
  `_preview_cells` builds the
  geometry (its `info` out-dict gives `_shape_los` the origin, caster and
  a line's order). `shape_cells(text, map=)` (ARG_SAFE, loopable,
  `vtt_commands.shape_cells_text` through `_FormulaQueryCtx`: no view).
  On `!tile place_area` a data key named like a shape option is read as
  the option.
- **Wide line searches** (#314, 1539, 1579; a strip is charged for the
  cells of its own columns, never its bounding box; only cells holding a
  unit get a line, charged to sight_check_limit): `width=` on
  `entities_in_line_ignorelos` / `entities_on_los` /
  `entities_in_line_until` searches the strip `cells_in_line(width=)`
  covers (`_search_cells`, near->far), each strip cell judged by its own
  line from the start cell (a thin `entities_in_line_until` stops at the
  first blocked cell, a strip skips it).
- **Coverage shares** (#647, 1466-1467): exact clipping of each square
  (formula.py `_poly_clip`, `_poly_disc_area`: a tangent edge counts as
  outside). `cover=` (True for the rule `area_cover_unit`, 'percent' to 2
  decimals, 'fraction' to 4) on cells_in_burst / cone / rect / line gives
  [cell, share] in the plain order, `min_cover=` (that unit, or 'any')
  filters either form. Bursts are euclidean discs, radius r + 0.5 from a
  cell's centre, r from a grid line; cones reach length + 0.5 from a cell
  origin, length from an edge, a round end a disc / square / diamond
  (alternating refused); lines take `width=` (a strip from the start
  cell's edge to the end cell's far edge; the centre test without
  cover). entities_in_area / cone / rect take cover= / min_cover= /
  cover_body= (rule `area_cover_body`: body / max / sum). `!map preview
  ... cover` marks each cell with its tenths digit (the preview glyph when
  whole) and draws one image highlight group per opacity
  (`preview_share_glyph` / `_opacity`; only the most opaque group in the
  legend); a probe over 300 random shapes matched text and image.
- **Distance and areas:** distance to a body = NEAREST footprint cell
  (`entity_gap_distance`, `cell_entity_distance`, `_rect_gap`); metrics
  square_radius (Chebyshev, default) / manhattan / euclidean — an unknown
  metric is refused. `entities_within`, `nearest_entity` (relation SECOND),
  `entities_in_area/cone/rect/zone`, `cells_in_*`, `chain_targets` (relation
  judged against the ORIGIN; every candidate a link examines is a step of
  formula_loop_limit, and with a max_jump each link reads only the units
  the cell index finds near the last, X26), `entity_distance`, `nearest_cell`,
  `free_cell_near`, `random_cell`, `random_free_cell(..., fit=body|center|any|
  anchor)`, `entities_at`, `cell_entity`, `grid_width/height`, `in_bounds`;
  `entities_in_cells(cells, relation=None, tag=None, of=None)` (the units
  on any cell of a cell list, relation judged against `of`, default self;
  #457), `free_cells_near(x, y, radius, eid=None, fit='body')` (every
  anchor a body fits, in free_cell_near's ring order; #522),
  `fits_at(eid, x, y, mode='tp')` (`Match.body_fits_at`: the footprint on
  the map, free and not blocking `mode`; on another map the located parts
  at their offsets too, as `move_to_map` carries them; a same-map move
  leaves them standing, so the unit's own located parts are in the way
  there, as for a teleport, 1631; #540) (1181, 1184-1185).
  Cones (L114, #639, user calls, 1447, 1453): the cone's source body
  (`Match.cone_source(mp, x, y, caster)`: the occupant of the origin
  cell, or `caster=` / `from=<eid>`, its body root and parts on the map,
  with the root's footprint rectangle) is left out of `cells_in_cone`,
  `entities_in_cone`, `!map preview cone` and `!reveal_fog cone`, so a
  multi-tile caster's cone never lists it; `include_origin=True` lists
  the origin cell and those cells. Bursts and lines keep their source.
  Shape options (formula keywords; `key=` on both commands, the
  command's `from=` the caster): `end=round|flat` (a cell within the
  length by `metric=`, euclidean by default, or at most the length along
  the centreline: a triangle), `origin=cell|edge` (`formula.
  cone_edge_origin`: where the centreline from the body's centre leaves
  the body, snapped to half cells, user call), half_angle; unset, the
  rules `cone_end`, `cone_half_angle`, `cone_origin` (formula wrapper
  `_cone_call`, command helper `_cone_cells_cmd`). 5e's cone: flat,
  26.57, edge. A cell centre is tested (#647 adds exact shares). A flat
  cone of 89 degrees or wider has no side bound a box could hold, so it
  reaches the map's edge, the plain and cover forms alike (L143, user
  call, 1486).
  Membership in an area = ANY covered cell. Every area search (burst,
  rect, cone, line, zone, `!find near:` / `within:`) leaves out glued
  parts and riders hidden in a vehicle (`formula._alive_at` /
  `_occupants`; 933). Every line is the sight walk (`logic.line_cells`:
  cells_in_line, `!map preview line`, `!reveal_fog line`, `!tile line`,
  has_los, the line searches; 935). Builders are clipped to the map
  and charged to `formula_cell_limit` (`!map preview` under
  `void_under_fog fog` marks and counts a void the view can't see like
  the fog around it, V24, 1146). Cell sets (pure, 1173): `cells_union`
  (each cell once, first met first), `cells_minus(a, *others)`,
  `cells_intersect(a, *others)` (a cell naming its map is its own cell);
  `cell_toward(x, y, dir, n=1)` (pure); `cell_behind(target, origin)`
  (origin a unit, read as its whole body, or a cell; the cell past the
  target's body on the far side, straight across while the two share a row
  or a column (the shared one nearest the unit's middle; user call, 1742),
  past the opposite corner otherwise, None off the map or from inside the
  body). `!map preview burst from=<eid> <r>` measures from
  every cell of the body (`_body_burst_cells`). `!dist` and `!map preview
  <burst|cone|line|rect>` show the same geometry. Block conditions also
  see the step (`move_dir`, §7.12 "Facing").

### 7.9 Multi-tile bodies

- A unit covers a W×H rectangle anchored at its TOP-LEFT cell; W / H are vars
  named by `footprint_width_var` / `footprint_height_var` (absent or < 1 =
  1). A write that grows the body must fit (`check_body_fits`: newly covered
  cells on-grid and free); a side reads as at most grid side + 1
  (`_cap_footprint`).
- Core: `entity_footprint`, `entity_cells` (row-major, [0] = anchor; region
  parts return their region), `entity_occupies`, `cell_occupant`. Policies
  (user calls, hardcoded): distance = nearest cell; membership (fog, AoE,
  zones, lines) = any cell; outward vision = union of every cell's sight.
  A region part is measured by its own cells: `Match.body_rects` (one
  rectangle per row run of its region) behind entity_gap_distance /
  cell_entity_distance, `entity_occupies` tests its cells, `body_center`
  (the region cell nearest its box's centre) behind entity_center /
  aoe_origin; it never is a cell's occupant (its parent is) (934).
  A GLUED part has no cells of its own: every read of where it stands uses
  the body it sits on (user call, 1632; `Match.body_cells` =
  `entity_cells(unglued_body(e))`: zones, areas, sight, centre, footprint_*,
  occupies, corners); only the engine's own occupancy and hook code reads
  its anchor.
- Movement hooks fire per covered cell (a 2×2 crossing a fire band burns once
  per fire cell). A large corpse keeps one id; its cells derive from its
  stored footprint vars. Prims: `footprint_width/height`, `footprint_cells`,
  `occupies`, `entity_center` (floored), `aoe_origin` (`aoe_origin_mode`)
  (382-386).

### 7.10 Body parts, segments and mounts

- **Parts** are real units with the protected `part_of` field; a parent's
  parts are derived by scanning (`parts`, `part`, `has_part`, `part_of`,
  `entity_part_subtree` BFS parents-first). `parent` token. Created by
  templates (`parts` key, `{role: part}` or a list; a part loop is
  refused) or `!part
  add/attach/detach/remove/glue/locate/region/segment/list/info`. `attach`
  refuses a loop, a map carrier, a snake segment, a snake head with
  segments and a rider (a corpse's kept rider too), makes the unit a GLUED
  part (a located or region part of another body, or a detached unit
  still carrying the var, loses that mode: it used to share the parent's
  cell as a second occupant, 1154) and
  re-stamps the unit's auras, riders and parts; `remove` takes body
  parts only (`!ent remove` removes a unit); a loaded loop is cut and a
  map a part carries freed. A living detached part steps to the nearest
  free cell; detach and locate carry the part's own auras, glued parts and
  riders. `glue` / `region` refuse a snake segment. A group move leaves
  out a glued / region part whose body is in the group and refuses one
  whose body isn't (873).
- **Kinds:** GLUED (mirrors the parent's anchor, skipped by occupancy, render,
  vision, enumerators, roster unless `roster_glued_parts` / `__roster_show`),
  LOCATED (`__part_located`: own cell, renders, occupies, targetable),
  REGION (`__part_region`: a facing-aware region of the parent's footprint —
  front / back / left / right / center / all / corners; a side no cell lies
  on, as the front of a body one cell deep, is the cells reaching furthest
  toward it, `region_cells_of`, 1584; drawn over the parent
  only with a custom glyph, `part_custom_glyph_priority`). 0/0 parts are
  indestructible pass-throughs (`is_indestructible`; the rule
  part_indestructible_default is about parts alone).
- **Turning** (user call, 1588-1590): a glued or region part starts out
  facing the way its body does (made, attached, or glued / put on a region
  from a cell of its own: `_face_like_body`, `Entity.bind`) and turns by the
  same amount as it, nested parts too, so a turret keeps its aim relative to
  its tank; the rule `parts_turn_with_body` (default on), a part's
  `__turns_with_body` winning (false = a turret that holds its aim, true = a
  located part that turns along) (`Match.part_turns_with_body`). A form's
  parts keep their facing relative to the form's unit
  (`_apply_statblock_parts(facing=)`: a transform keeps the unit's own
  facing, a summon faces as any new unit; a form naming no facing reads as
  facing up). `!ent face group:` turns bodies before their parts and, for
  cw / ccw, a part once (`Match.facing_order`). A bearing on or from a glued
  part (side_hit, flanking, face_toward: `body_box`) measures the body it
  sits on (`Match.unglued_body`), as its aura does, and so do distances to
  and from it (`body_rects`, nearest_cell, `burst from=`; user call, 1591).
  **Riders turn the same way** (user call, 1694): a rider boards facing as
  its vehicle does (`_face_like_mount`) and turns by the same amount, per
  its `__turns_with_mount` > the seat's `turns_with_mount` > the rule
  `riders_turn_with_mount` (default on) (`Match.rider_turns_with_mount`;
  `turn_unit` walks parts and riders, `_turns_with`); its own turn (`!ent
  face`, its attack) leaves the vehicle, and a switch of seats or a
  dismount turns nobody.
- **Damage:** a damage packet on a part (deal_damage, `damage_part(part,
  n)`, `damage_spread`, `!ent damage`) sends a share to main (§7.24
  "Body parts": `damage_to_main_percent`, `to_main_cap` (none / max_hp /
  remaining_hp / absolute:<n ≥ 0> — a typo is refused), the share modes),
  `vital`, `indestructible`; a raw hp write never does. Nor does a formula's
  hp write destroy a part (it stands at 0 hp), but the command `!ent hp`
  does (`_part_hp_gone`; user call, 1693). A destroyed part lingers dead, fires
  on_death once (`__part_destroyed` latch, cleared by any heal above 0) and
  kills the parent if vital. The unit placeholders give `{state}`
  (`destroyed`, else empty) and `destroyed` for `{?destroyed?}...{/?}`
  (a GM var of either name wins), used by the default
  entity_description_part_format and body_part_entity_line_suffix
  (#587, 1187). Negative amounts are refused.
  `damage_spread(target, total[, mode, fragments, origin, radius])` divides
  a total across parts (`aoe_default_mode`: weighted by `aoe_weight` /
  hit_weights, uniform, fragment × `aoe_fragment_count`, main_only;
  largest-remainder) and skips parts a cascade removed; a blast (`origin`,
  `radius`) that reaches neither the body nor a part deals 0 (user call,
  1636). Property searches
  (`entities_with_status` / `_var`) include parts; spatial ones skip glued
  parts. `hit_location(target,
  x, y[, aim, aim_weight, aim_bonus, mode])`: TWO modes, weighted
  (`hit_weights.<side>`) and uniform; aiming is the separate `aim` arg (that
  part's weight × aim_weight + aim_bonus) (396-417, 467).
- **Lifecycle:** parent death snapshots the whole subtree into the corpse and
  revive restores it (displaced located parts go to the nearest free cell
  with ⚠️, dropped only when nothing fits). Removing a unit removes its
  subtree. Killing a part is limb destruction, never a corpse. Detach makes a
  free unit. Parts share the parent's turn clock (§7.3). Formula twins
  (#393, mutating, 1333): `part_attach(part, parent)`, `part_detach(part)`
  (returns the cell it stands on), `part_remove(part)`.
- **Snake segments:** located parts with `__segment` + `__follows` (the one
  ahead); `snake_segments(head)`. Follow `segment_follow_mode` (trail /
  path + `segment_spacing`; head override `__segment_follow`); a teleport
  re-lays the body (`_resettle_snake`: straight behind the head where the
  cells are free and on the map, else bending toward the nearest free
  cells, a ⚠️ for a segment with nowhere to go); `segment_self_collision`.
  A walk checks the whole body's final cells: a segment that would end on
  another unit's cell refuses the move (single and group moves,
  `_check_snake_trail`; the head may still pass over units, 829).
  After the head moves, the body is laid first, then each segment
  carries its riders and anchored auras (`_restamp_segments`) and the
  parts glued to it follow (879). Segments go on the head only (a segment of a segment would branch).
  `segment_death_mode` (none default / solid / cascade / split, with
  `segment_split_head_template`, set as a JSON object) when a segment is destroyed;
  `segment_removal_mode` (close default / cascade / split / death) when a GM
  despawns one (`despawn_entity`); internal removals close the chain
  (`_splice_out_segment`). A promoted head never acts by itself (418-422,
  592).
- **Riders on a wreck** (user design, 1642-1645): a rider kept on its dead
  vehicle (`mount_on_vehicle_death keep`) keeps its link to the corpse, and
  `mount_on_wreck` (`__mount_on_wreck` of the rider > the seat's `on_wreck`
  > the vehicle's `__mount_on_wreck` > the rule; `Match.wreck_mode`) says
  how it sits there. **seated** (default): still aboard
  (`Entity.is_aboard` = `is_mounted` or `Match.sits_on_wreck`; is_mounted
  alone means a LIVING vehicle, so code that reads the vehicle uses it and
  code asking "is it off the ground, does something else move it" uses
  is_aboard): every movement verb refuses it until it dismounts (around
  the wreck's body, `_drop_cell`), a seat without a region hides it, it
  blocks no cell, and a dragged wreck (`corpse_move`: `_wreck_drag_plan`
  checks, `_wreck_dragged` carries) takes it and what it carries along, to
  another map too, with a carried rider's zone hooks. **free**: a unit on
  the ground where its seat was; its first completed move
  (`fire_entity_moved`), boarding something, or the wreck dragged from
  under it ends the link (on_dismounted). Either way a revive has it aboard
  again, seat actions and steering need a living vehicle, and nobody boards
  a wreck. A corpse write that takes the seat (`_wreck_seats_gone`, with the
  living vehicle's line, 1672) or the
  corpse going for good (`corpses_gone`, given the records taken) puts it
  down on the ground there. The formulas is_mounted / mount_of / slot_of
  answer for a seated one (mount_of a corpse's id), `riders(<corpse>)` lists
  the linked ones, `!mount list` the wrecks. A vehicle that died in the
  middle of a move keeps its riders where it died (`seats`). A body part
  destroyed as a limb stays a unit: its riders ride on as before.
- **Mounts:** a vehicle is any unit with a seat: a record in its `slots` var
  (`vehicle_slots`; a plain value there, a caster's `slots.lvl1 = 2`, is the
  GM's own, 1737); a slot has
  `capacity`, `cost` (formula), `condition` (formula, fail-open), `region`
  (where the rider is drawn and targeted; none = hidden inside; several
  riders spread over its cells front to back and from the vehicle's left,
  so each keeps its place as it turns, `rider_cell`, 1584),
  `controls_movement`, `actions`. Links are the protected `mounted_on` /
  `mount_slot` fields; occupancy derived (`vehicle_riders`, `slot_occupants`).
  Moving the vehicle carries riders, nested (`_restamp_riders_for`); a
  driver's own move moves the rig. A rider standing on the vehicle's cells
  (a seat with a region, riders of riders too) gets the ZONE hooks of
  where it is carried (pass 56, user call: as a zone moving or growing
  over it does), move_kind `carried`: each moving verb (a walk per step,
  a teleport, a swap, a move to another map, group walks and teleports)
  takes `Match.carried_rider_cells` before the move and calls
  `carry_riders` after the vehicle's own hooks (exit, enter, and stop
  when the move ends); a walk carries the riders each step (they waited
  at the start cell until it ended). Tile hooks stay the vehicle's (the
  ground is under the mount; 1548). Hidden riders are off the ground,
  unrendered, unseen and grant no vision (`hidden_rider_grants_vision`),
  and so is what they carry (`Entity.is_hidden_rider` walks up the
  carrying chain: a hidden passenger's glued and region parts, a unit
  seated on them whatever its seat reads; a located part keeps its own
  cell; 1560). A hidden rider's own size counts for nothing outside
  (`Match.standing_cells`: a map resize and a void edit look at the
  vehicle's cells, 1561).
  A vehicle's death (`Match._mount_vehicle_died`, after `_process_death`
  leaves its guard, before the map-vehicle handling): per rider in turn
  order the death effect (`__mount_death_effect` > the slot's
  `death_effect` > the vehicle's var named by `mount_death_effect_var` >
  the `mount_death_effect` rule) and `on_mount_vehicle_death` (`vehicle`,
  `slot` bound; until its fate is settled, `FATES_PENDING`, a hook that
  moves a rider throws it clear), then its fate, eject / kill / keep (`__mount_on_vehicle_
  death` > the slot's `on_vehicle_death` > the vehicle's
  `__mount_on_vehicle_death` > the `mount_on_vehicle_death` rule; an
  invalid value is skipped with a ⚠️; keep needs a corpse, else eject).
  A body part with seats (a howdah, a train car) runs the same rules
  when its creature dies (collected before the part subtree's removal,
  run after the death) and when it is destroyed as a limb (keep holds:
  the dead limb stays in the match) (867).
  A removal without death (despawn, transfer, transform eject) ejects
  with no effects (`_release_riders`). Ejection (`_eject_rider`) takes
  the cell around the vehicle's body nearest its centre (`_eject_spot`)
  and fires on_dismounted then on_entity_moved, so a rider carries its
  own riders (814, 849-851), and prints `put_down_message_format`
  (`_put_down_line`: the unit where it stands afterwards, {vehicle},
  {slot}, {map}, {from_map}; about the unit, so a view that can't see it
  drops it; none when the landing killed it; also a unit off a carried map,
  `_eject_from_maps`; 1695); a vehicle's riders don't block its own
  placement; dismount takes the free cell nearest the vehicle's centre
  (rings outward, ties by y then x), and a typed cell must be free for a
  rider hidden inside too (`_validate_placement(standing=)`). Riders
  sharing a seat are placed anew when one of them gets on or off or the
  vehicle's `slots` change (`_reseat_others`, `_body_reshaped`), with the
  zone hooks of a carried rider. A boarding hook that throws the rider off,
  moves it or removes the vehicle leaves no link: the reply tells the end
  state, `mount()` / `switch_slot()` answer whether it sits there, and
  `slot_capacity` / `slot_free` refuse a slot the vehicle lacks
  (1593-1594). **Boarding leaves the ground, getting off enters it** (user
  call, 1633): `mount_entity` first fires the exit hooks of the rider's
  cells (tile on_exit per cell, zone exits; `_leave_the_ground`), reads the
  seat again, then the seat's zone hooks and on_mounted (`_took_seat`);
  `_land_from_seat` (dismount, ejections) fires zone exit, tile enter /
  stop, zone enter / stop, then on_entity_moved, each only while the unit
  stays there; move_kind `mount` / `dismount`, `carried` for an ejection by
  the vehicle's fate. A write that takes a slot away (`_seats_gone`, after
  the var hooks of a write or delete under `slots`) puts its riders down
  beside the vehicle with a line (user call, 1634); a dead rider revives
  unmounted; transform re-checks a mounted rider's slot (and a vehicle's
  riders) per `transform_rider_mismatch_mode`. Boarding legality is the GM's
  call through slot conditions — a built-in boarding range was REJECTED.
  `!mount <rider> <vehicle> <slot> | dismount | switch | list | info`
  (`!mount list` without a vehicle: every vehicle and its riders, through
  the view, #600, 1191); prims
  mount / dismount / switch_slot / riders / slot_riders / can_mount / ...
  (458-461, 465-466, 503-506, 682).

### 7.11 Death, corpses, revive, transform, disguise

- **Death and revive lines:** every death (any source, a destroyed body
  part too) and revive prints `death_message_format` /
  `revive_message_format` (`Match._announce`, placeholders incl. vars;
  empty = silent; the caller puts it in its log, before what the death or
  revive sets off). The line carries an invisible tag
  (`logic.UNIT_LINE_TAG`: match, unit, cell); `CommandRegistry._run_top`
  wraps the reply context in `_UnitLineCtx`, which drops a tagged line the
  channel's view can't see (the unit, its corpse, or the cell when
  deleted) and strips the tag from the rest. Turn-start deaths read
  "⏭ The turn passes ..." with the death line pulled in before it
  (`_pull_surfaced`). A new line about one unit should be tagged the same
  way, its text through `logic.soft_breaks`: the filter reads a reply line
  by line, so a format of two lines showed the second to every view, and a
  marker across a break showed its own text; a marked line's breaks travel
  as SOFT_BREAK until the filter has judged it whole (1585). A unit's name
  is stored without the marker characters (`display_name_text`).
  Turn-flow lines name no unit (769). A death line names what killed
  (#515, 1378): `Match.kill_credit(eid)` gives (killer, source), the
  dealer and source of the packet whose death check runs
  (`PACKET_KILLER` = (match, target, dealer, source); its target or its
  body), else inside an action's programs the acting unit and
  `action:<path>` (`action.ACTION_ORIGIN`: a body's own hp write credits
  its actor as kill() does, user call), never a unit for its own death;
  a dealer that died since (a drained chain) stays the killer. Held
  death checks keep that credit (`_death_recheck`). `death_line_extra`
  fills `{killer}` (a say() name marker), `{cause}` (`cause_label`: a
  status's / action's / zone's name, a tile's template else "the tile at
  (x,y)", a GM's own source text; nothing for a host's `command`) and
  `{killed_by}` ("Hero's fireball", "burn", "Hero"; the default line
  `died (Hero's fireball)`). on_death, on_kill and on_part_destroyed bind
  `death_cause` (the raw source). A cause a team view can't see (a status
hidden from it on the dying unit, a zone or tile it can't see, an action
of an actor it can't see; `Match.cause_hidden_teams`) reads `…` there
(`Hero's …`, `someone's …`; V35): the pieces are `view_piece`s, the `…`
one `only=True` (`VIEW_PIECE_ONLY`: not for a channel without a team
view), and a packet line's `{source}` is left out the same way
(`damage._source_text`). A kill a death's hooks make outside any action
(and a dealer-less packet there) is credited to that death's killer
(`logic.DEATH_KILLER`, set around the death's pipeline and its riders'
and carried maps' handling; L71). Message and log conditionals nest
  (`_MSG_COND_RE` / `_TMPL_COND_RE` read the innermost first).
- **Death** (`_process_death`): `death_result` (corpse / delete, per-unit
  `__death_result`); a corpse is a record in its map's corpse store
  (`Map.corpses[<id>]`: `x` / `y` its anchor cell, the unit's snapshot as
  `entity`, mount links stripped, its parts, groups, wrecked maps),
  apart from the tile data (user call, `docs/terrain_design.md` §2), so
  no tile edit touches it. An id names one unit, alive or dead, across
  the match (user call): a corpse's id and the ids of the parts it holds
  stay taken until the corpse is gone (revived, or dropped with its cell
  or map, `remove_corpse(id)` / `!ent remove <id>`), so a revive always
  gets the id back (334-335, 955). A revive puts the corpse
  back when the unit can't be placed (`revive_blocked_mode`: refuse,
  default, or nearest = the free cell nearest the body that fits all of
  it, searched like a dismount, located parts keeping their offsets, the
  reply naming the cell, 828) and rebuilds the turn order once the unit
  is alive; the corpse records the groups of the body and its parts
  (`groups`) and a revive rejoins those that still exist, for the units
  it restored only (a part whose id was taken meanwhile is named in a ⚠️)
  (814, 820, 824). The revived body and its parts face as the corpse
  did (a spawn would turn them the spawn_face_toward_center way, moving
  region parts and seats; 1155). `kill` /
  `revive` run `default_kill_function_effects` /
  `default_revive_function_effects`; a kill whose effects already brought
  a death (and maybe a revive by a vehicle-death effect) runs no second
  death (873). One death per unit: while a unit's death pipeline runs
  (`Match._dying_ids`, runtime) a `kill()` of it does nothing and answers
  True, so two units that kill each other in on_death, or `kill(self)`
  there, die once each (1156). **Deaths set off by a death** (user call,
  1160): while a death runs, `_death_processing` holds every unit's
  automatic death check; a check held for ANOTHER unit is recorded
  (`Match._death_recheck`, with the damage packet's kill credit) and run
  when the outermost `_process_death` has finished its whole pipeline
  (`_drain_held_deaths`: riders, carried maps and grants first), one
  unit after another in the order they were hit, each death adding the
  units it brought down. So an on_death passive that deals lethal damage
  kills (a barrel chain), in sequence, nesting nothing; `killer` is the
  packet's dealer. At most `death_chain_limit` (200, ceiling) deaths
  follow one death, then one ⚠️ names the units left at their death
  condition (they die at their next change). `kill()` inside on_death
  still kills at once, nested; inside the unit's own
  default_kill_function_effects it does nothing more (`KILL_EFFECTS_OF`,
  1598). A kill an action's programs make (`kill()`,
  `cmd('ent kill')`) is credited to the acting unit (`kill_entity` sets
  PACKET_KILLER from `action.ACTION_ORIGIN` when no packet holds it), so
  on_death binds `killer` for it too; a host's `!ent kill` has none.
  **on_kill** (#387, 1264) fires on the killer (own, team, global
  passives) at the end of `_process_death_one`, `victim` / `killer`
  bound; not for a killer gone by then or killing itself. on_kill passives
  nest at most `kill_hook_recursion_limit` (16, ceiling) deep, then the
  deaths go on without them, one ⚠️ (L71: revive-and-kill ran to Python's
  limit). A failing default_kill_function_effects /
  default_revive_function_effects is named in a ⚠️ and the kill / revive
  goes on (L82).
  **on_part_destroyed** (#388, 1265) fires on the body root from
  `_process_part_death` (not in a cascade), before a vital part's kill,
  with `destroyed_part`, `part_parent`, `killer` (`part` is a function,
  so the binding has another name). Prims: has_corpse, corpse_at,
  corpse_cell (None without a corpse), corpses_within(x, y, n, mode)
  (nearest body cell, #396, 1186), all_corpses, corpse_var / corpse_has,
  corpse_status_has / _get / _names; corpse / corpse_list action targets.
- **Deaths held to the end of an action** (#649, 1468): an action's
  `deaths: end` (else `now`) holds every automatic death check its
  programs cause (`Match._death_hold_all`), and `deal_damage(...,
  hold=True)` holds its target to the end of the top-level action, or of
  the command (`_death_hold_targets`, released in run_action's top-level
  exit and `vtt_commands._settle_after`). `check_death` records a unit
  that reaches its condition under a hold (`_hold_death`, the first kill
  credit) in `_death_hold_queue`; `settle_held_deaths` runs the free ones
  in that order with their credit, before the used line, re-reading the
  condition (a unit healed past it lives). A held unit still deals
  damage, can be hit and healed (damage.py lets a packet reach it).
  Runtime; a rollback puts the queue and the held targets back as they
  stood (`Match.hold_mark` / `hold_rewind`: run_action, a damage
  forecast, a reaction step; L138: a rolled-back hit kept its kill
  credit), `Entity.remove` drops its id, a watcher's hold ends after the
  watcher poll with the command that ran it (`vtt_commands._release_holds`,
  also in `!dry`, `!simulate` and a replayed `systems` entry; L128: it
  outlived the command, and copies taken between kept the unit at 0 hp
  with no hold), and a hold on the unit whose turn is starting settles
  there (`_settle_turn_start_hold`), so its death line comes before the
  pass line (1477). Body parts and explicit kills aren't held.
- **Working with corpses** (#535, #268, #329, #454; user calls; 1195-1199):
  `!ent info` / `info short` / `get` take a corpse's id
  (`_query_unit_or_corpse`; a corpse the view can't see reads like a
  missing unit, word for word): the description renders
  `corpse_description_sections` (`CORPSE_DESCRIPTION_SECTIONS`, default
  header, vitals, statuses, data, parts), the header from
  `corpse_description_header_format`, the rest from the unit's section
  formats over the snapshot (`_corpse_description`,
  `_corpse_read_context`; vars through `corpse_reader_vars`). Writes
  (`Match.corpse_var_set` / `corpse_var_del`; `!ent set_var` /
  `unset_var`, `var_add`, `clear_var`, `var_move` / `var_copy` with either
  end a corpse,
  `corpse_var_set` / `corpse_var_del`): store checks only (whole-number
  vitals that can't be deleted, text team, checked tags, no reserved or
  derived size var, a footprint still on the map), no clamps, var hooks
  or death check; each write lays a NEW record, so earlier states keep
  theirs. A write under a partial template's marker is recorded in it
  as a living unit's is (`_track_corpse_write`, S7, 1233). Moves
  (`Match.corpse_move`, `!ent tp <corpse> x y [map]`,
  `corpse_move(eid, x, y, map=)`): the body on the map and off voids,
  units and corpses don't block, another map takes it along (not into a
  map it holds as a wreck); the stored located parts and snake segments
  keep their offsets and the trail vars move too, a part landing off the
  map refusing the drag (R3, 1232; a revive displaced by
  `revive_blocked_mode nearest` shifts the trail the same way); no tile
  or zone hook fires (§8) but those of the riders seated on a wreck, which
  go along (§7.10). The
  non-host pre-check of `!ent` lets these subcommands
  (`_ENT_CORPSE_SUBS`) name a visible corpse (`_typed_corpse` for the
  writes: a host reaches any).
- **`!corpse`** (W18, user design, 1271): shorthands over the corpse forms,
  each running the existing command with the `!ent` subcommand names
  (`corpse_cmd`): `list` (`!find dead`, the channel's map or `map=`),
  `info` / `get` / `set_var` / `unset_var` / `tp` / `var_move` (the
  destination path defaulting to the source's) / `revive`, `remove <id>
  ...` (several, one undo step), `clear [map=]` (every corpse the view sees
  on the map). A living unit's id is refused; Tab offers corpses.
- **Transform** (`!ent transform <id> <ref> [stash]`, `transform` /
  `revert`; `!ent replace`, `replace_form`; the form is a var path, a living
  unit or a server template's name the caller may read, 1770): swaps name, vars, passives,
  clamps and the part subtree; keeps id, position, facing, team, turn slot
  (having none included: a unit of no team or no initiative takes neither
  from the form, 1686) and the unit's own segment linkage; hp per `transform_hp_mode` (percent
  / keep / full); the vars `transform_keep_vars` (default `@atb_charge`:
  an `@<rule>` entry is the var a VAR_NAME_RULES rule names, so it
  follows a rename) and the unit's `__transform_keep_vars` list (which
  survives too) name keep the unit's values
  (`Match.transform_keep_paths`; the stash records which of them the unit
  held, `TRANSFORM_KEPT_KEY`, so one it lacks at the revert was used up and
  stays gone, user call, 1692; a partial's marker records both); the old
  statblock is stashed at
  a caller-chosen var path, so transforms stack. New vars are checked
  before the old parts go (481-483, 586); a refusal after that (a stash
  path that can't hold the old form, riders put down for a form that
  doesn't stand) puts the match back (`Match._undone_if_refused`, 1600).
- **Statuses across a transform** (user design, 1062-1065;
  `Match._transform_status_swap`, after the new body stands): two
  flavors, recorded in the stash (`TRANSFORM_MODE_KEY`). `transform`
  (merge) keeps the unit's statuses and adds the form's: a new one is
  added (on_added; marked `TRANSFORM_FORM_KEY` = the stash path), one
  the unit holds takes the form's as an application through its stack
  mode (one per layer it holds, as in a transfer, 1562), resistance
  skipped; an old one the new form is immune to goes,
  whatever its `on_transform` says (user call).
  `replace` keeps only the form's (a zone's status stays: the zone
  decides). A status's `on_transform` (`status_field`: instance key,
  definition, level entries; `!status on_transform`) keep overrides the
  flavor (never immunity), drop goes on every transform. The reply (and
  a formula's log) gets a line per unit, tagged as about it: kept /
  gained / stacked / lost (with the reason). Leaving
  statuses fire on_removed with removed_by `transform`. Reverting a
  merge takes back the statuses marked with its stash path and adds
  nothing from the stash; reverting a replace restores the stash's as a
  replace. A body part on a part-name path both forms share
  (`Match._part_paths`: part_name var, else the name, under the parent's
  path; duplicates paired in order) passes its statuses to the new part
  through the same swap; parts unique to either form keep their own.
  `on_transformed` fires on the unit at the end (`transform_kind`
  transform / replace / revert).
- **Disguise** (`disguise_var`): `{name, glyph, glyphs, color, vars}` shown
  to viewers outside the unit's team (maps, roster, `!ent info`, `!find`
  rows); mechanics always read the real unit; overlays hidden under a
  disguise (484-485). Its `status` dict stands in for the real statuses
  (`Match.presented_statuses`: roster, `!ent info`, `!find status:`, and
  the tags statuses grant; none without the key), and a var-name rule
  rename moves its `vars` decoys too (`rename_unit_vars`); `!ent info`'s
  HP / Team read the decoy of the var behind them (940, 942). A fooled
  viewer's card and description read no real var past the fixed
  placeholders and no passives; the description shows the disguise's
  `description`, decoy vars and the decoy actions in its `vars` (also for
  `!action list` / `info`, `!find action:`), never parts. Action discovery
  skips the disguise var: a decoy's actions are no actions of the unit
  (1011).
- **Outcome:** `declare_winner` / `!match win`, `match_winner()`,
  `match_over()`; win conditions are composed (watchers, on_death passives),
  never configured.

### 7.12 Zones, tiles and auras

- **Default ground** (#472, user design, 1342): the map var named by
  `map_ground_var` (`!map ground <template|none>`, MAP_VAR_NAME_RULES,
  so `default_map_vars` can set it) names a tile template that every cell
  whose data names no template reads as its template (`Match.cell_template`
  / `from_ground` / `ground_template`), as if placed there: look (both
  renderers draw `ground_cells`, the window's only, `_tile_render_items`),
  block, opaque, tags, grants (`_desired_tile_grants`, `_grants_present`)
  and movement hooks (`fire_tile_hook`); `tile_get` / `tile_has` read its
  data under the cell's own, `tile_template_of` names it and
  `tiles_with_tag` lists its bare cells (1687). Turn and round hooks are left out (user call:
  every cell would fire each turn; known limitation): a template holding
  one is refused as ground (`time_hooks_of`), one added later never fires
  from it. A template rename follows into the ground var; deleting the
  template clears it. A render reads the ground name once per map
  (`ground_name` under the looks memo), builds each cell's look sources
  once for glyph, colour, sprite and effects (`tile_render_look`), and
  reads the ground cells' shared look once (`_ground_share`: unless a
  `looks` condition needs the formula engine, which may read tile_x /
  tile_y; a colour formula and sprite variants stay per cell, and the
  text map's colour note names the ground); it skips the per-cell
  `tile_visible_to` for every tile when nothing can hide one
  (`_all_tiles_visible`: an omniscient view, or no fog on the map and an
  empty tile_visibility_condition). A full render of a 500x500 ground
  map: text ~0.45 s (3.5 s with data-test `looks` before), image scene
  ~0.75 s (3.7 s before); a 28x28 window 0.02 s.
- **Sprite variants** (#288, 1343): `sprite_variants` (a list or {key:
  weight}, `sprite_variants_problem`) on tile data, a template, a zone or a
  definition; `_facing_sprite` picks one per cell (`sprite_variant`: a
  blake2s hash of map, x, y) after the per-facing sprites, before the
  plain sprite. `!tile variants`, `!tile def variants`, `!zone variants`,
  `!zone def variants`.
- **Zone outlines** (#335, 1343): a zone's (or its definition's) `draw:
  outline` (a ZONE_LOOK_FIELD; `!zone draw`, `!zone def draw`) shows it on
  its edge cells only (`Match.zone_draw_cells`, with the sides facing
  outside), the scene placement carrying `edges`, which
  `SceneRenderer._draw_edges` draws as lines in the zone's colour,
  `zone_outline_width` percent of a cell thick.
- **Tiles:** per-cell data (`!tile set/place/line/fill/copy/...`), templates
  (`!tile def` per match, `!system tile` per system, §7.16), precedence instance > template > rule for
  glyph / color / sprite / block / opaque; tile hooks (on_enter / on_exit /
  on_stop / time hooks; a turn or round reads only the tiles that can hold
  a time hook, `Map.hook_cells`: own hooks or a template, kept by the
  serialization cache's marks, `TileDict.also`, 1080). Formulas place a template with `tile_place(template,
  x, y, data=None)` (`!tile place`: replaces the cell's data,
  `data` overrides fields; mutating) and read it back with
  `tile_template_of(x, y)` (892). `!tile clear <x> <y> | <shape ...> |
  all [confirm]` (#595, 1372) clears the data of a cell or a shape's cells
  (§7.8 "Shapes": a rect, burst, cone, line or `cells:` words,
  `_select_cells` as `!foreach` sweeps them); `all` without `confirm`
  only counts. `!tile def rename` takes the placed tiles
  along (`Match.rename_tile_template`); deleting a used template needs
  `confirm` and detaches them (`_template` cleared, their data stays, so
  a later template of the name takes none of them over;
  `undefine_tile_template`, user call, 188). A placement's overrides are
  held to what `!tile set` takes, a dotted path nesting in the template's
  data (`checked_tile_fields`, `placed_tile_data`, which `!tile
  place_random` runs before it draws dice; 1702). A stamp detaches the same
  way a tile or zone naming a template / definition the match lacks, with
  a note, and `_template` tile data names only a template the match holds
  (Z1+, 955).
- **Facing** (#257, 928-931): a tile's facing is its `facing` data, else
  `up`, a zone's its `facing` field, else `up`; most never set one.
  MATERIALIZED (user call: facing is a default or a value of the thing
  itself, like a unit's hp / x / y / facing): a placement copies the
  template's facing with its data, a zone made from a definition
  (`create_zone_from_def`, `setdef` when it has none) copies the
  definition's, and a later `!tile def face` / `!zone def face` reaches
  existing ones only through reapply (`Match.zone_look` never reads a
  definition's facing). `Match.checked_facing` (shared with units:
  cw / ccw, diagonals need allow_diagonal_facing) behind `!tile face` /
  `face_area`, `!tile def face`, `!system tile face`, `!zone face`, `!zone
  def face`, placement `facing=`, `!tile set ... facing` and tile_set
  (`tile_data_value`); `checked_facing_data` makes any stored tile
  `facing` a canonical direction. Reads `tile_facing(x, y, map=)`,
  `zone_facing(zone)`; writers `tile_face` / `zone_face` (mutating). Hooks
  call `tile_facing(tile_x, tile_y)` / `zone_facing(zone_name)` (a binding
  of the same name would hide the function). Looks: `glyphs.<facing>` /
  `sprites.<facing>` (tile data, template data, zone and definition
  fields; `!zone glyph|sprite <name> <v> [<facing>]`) before the plain
  glyph / sprite, own before template / definition (`_facing_glyph`,
  `_facing_sprite`); a missing facing sprite is mirrored per the
  `sprite_mirror` data (tile, template; zone data, definition data) else
  the rule (`_mirror_axes`); no facing-arrow fallback. Block conditions
  (tile / zone / corpse) bind `move_dir` and `from_x` / `from_y` for a step
  (`cell_blocks(step=)`, passed by walks, pushes, pulls, group moves; None
  for a teleport, swap or placement), so a one-way door is `move_dir !=
  tile_facing(tile_x, tile_y)`; `!map cell ... for= dir=` and
  `cell_blocked(..., dir=)` judge a step. A rotated / flipped prefab stamp
  turns each stamped tile's and zone's facing (`prefab._turn_facing`).
- **Reapply** (#258, 932): `!tile def reapply <t> [reset] [map=]`
  (`Match.reapply_tile_template`, every map by default) and `!zone def
  reapply <d> [reset]` (`reapply_zone_definition`): the template's /
  definition's data keys overwrite the tile's / zone's same keys, the
  others stay; `reset` makes the data a copy. A zone definition pushes its facing too (a tile's is data).
  Hooks, the other look fields and tags are live already. `!match sync
  tiles|zones|all [name] reapply` syncs then reapplies; `!system zone` has
  no reapply (a system's definitions have no zones).
- **Zones:** named cell sets (`!zone ...`; names and definition names
  take id characters, `check_zone_name`): data, hooks (boundary + per-cell
  + time), dedicated glyph / color / sprite / legend fields (every look
  field, `looks` and `sprite_effects` included, saved through
  `logic.zone_draw_fields`: a new one goes there, 1554), `zone_shift`,
  `zone_*` prims, `zone_distance`; `create_zone` / `delete_zone` in
  formulas. create_zone, zone_add_cell and zone_fill make a zone on the map
  `map=` names, else the formula's (a hook's own), and refuse a `map=` that
  isn't an existing zone's (`_new_zone_map`, 1725). entities_in_zone / cell_in_zone / in_zone / zone_has /
  zone_size answer empty for a missing zone with a ⚠️ once per command
  (`_known_zone`, user call); zone_exists is the silent test (946).
- **Ground and objects** (user design, `docs/terrain_design.md`): a tile
  is the ground of its cell (per-cell state, identified by its cell,
  never moves); anything standing on the ground (a trap, a chest, a
  fire) is a zone, usually a one-cell zone of a definition: `!zone place
  <def> <x> <y> [name=]` / `zone_place(def, x, y)`, named like unit ids
  (1152). Rule of thumb for GMs (user call): **ground is a tile, anything
  standing on the ground is a zone** — walls, floors, water, mud, lava,
  pits, conveyors, a fixed one-way door are tiles; traps, chests, loot,
  fire, landmines, an openable door, a buzzsaw are zones. `!help tile` /
  `!help zone` carry it (`vtt_commands._TILES_OR_ZONES`), and the
  commands that make either point there (`_TILES_OR_ZONES_POINTER`). The
  scenarios follow it: object examples are zones (185, 186, 320, 456,
  624, 845), tile-machinery ones use ground themes (lava, acid, mud).
- **Draw layer** (1152): zones and tiles draw by one number in both
  renderers: a zone's `sprite_layer` (a ZONE_LOOK_FIELD, its own else its
  definition's, `!zone layer` / `!zone def layer`) else
  `sprite_layer_zone` (25), a tile's `sprite_layer` data else
  `sprite_layer_tile` (50) (`Match.zone_draw_layer` /
  `tile_draw_layer`), a cell showing the map's default ground its ground
  template's `sprite_layer` else `sprite_layer_ground` (10, under zones,
  user call: a trap on the ground was hidden; 1716); a cell whose own data
  gives it a look (`_OWN_LOOK_KEYS`) is a tile. Text maps show each cell's highest layer; a tie
  goes to a tile, then to the zone made later (the scene's stable sort;
  every saved form keeps the zones in the order they were made, undo diffs
  and prefabs too, 1586);
  a colour without a glyph tints the cell when it is the highest colour
  there. A parity harness (3,000 random boards, 38,764 cells) matched, and
  again with ground layers (1,500 boards, 28,425 drawn cells).
- **Shorthands** (user call, 1716): `!tile def` / `!system tile` `glyph`,
  `sprite` (`[<facing>]`), `color` (`[ascii=]`), `legend`, `layer`, `block`,
  `opaque` set those fields of the template's data (`_TILE_DEF_SHORTS`,
  `_tile_def_short`), as `!zone def` has them; `!zone def` / `!system zone`
  `block` and `opaque` too.
- **Lifetimes** (#117, #404, user design: rounds by default; 1351): a
  zone's or tile's data number `expires_in` (`LIFETIME_KEY`, copied in
  from a definition / template like other data) counts down at
  `lifetime_when` (round_end default, round_start, turn_end, turn_start,
  never) by `lifetime_tick_formula` (binding `expires_in`, RULE_ATTR_ROOTS),
  in `Match.tick_lifetimes`, called at the end of `fire_zone_time_hooks`
  (so at every time-hook moment; under ATB the round words never count;
  `_has_round_logic` names it). Tiles are read from the hook index
  (`_tile_hook_rec`'s 4th field, `expires`). At 0 or less: `expire_zone`
  / `expire_tile` fire `on_expire` (ZONE_HOOK_NAMES / TILE_HOOK_NAMES,
  self unbound; a tile without a template doesn't read the ground's),
  then unless the hook removed it or set expires_in above 0, the zone is
  deleted / the tile's data cleared, and `expires_into` (#404) makes a
  zone of that definition on the same cells (the owner carried) or places
  that tile template; what the expired ones granted ends at once, before
  the next turn begins (1685). Counting is plain: 1 placed in a round ends at that
  round's end. A tick formula of the shape `expires_in - <n>` (the
  default) is worked out without the formula engine (`_LIFETIME_FAST`);
  any other reads at most the owner limit `lifetime_formula_checks`
  (2000) zones and tiles per countdown, the rest keeping their count with
  a ⚠️ (X29: 40,000 tiles took 75 s a round end); the next countdown
  starts after the last one read (`Match.lifetime_cursor`, saved, L83),
  so every lifetime comes round. `expires_when` (#644, user picks,
  1455; `LIFETIME_WHEN_KEY`, copied in like other data, checked at the
  write by `checked_lifetime_when`) gives a zone or tile its own clock:
  the lifetime_when words, and on a zone `owner_turn_start` /
  `owner_turn_end` (counted when its owner is among `turn_units()`, or
  is a body part without initiative riding them, `_attached_tick_parts`,
  L127; an owner lost reads the rule's clock). `tick_lifetimes` runs at every
  time-hook moment while some zone or counting tile holds the field
  (`_lifetime_clocks_held`).
- **Zone owners** (#358, 1352): a zone's `owner` (`ZONE_OWNER_KEY`, a
  unit id, saved; `!zone owner <name> [<unit> | -]`, `owner=` on `!zone
  place` / `zone_place` / `zone_spawn`, `zone_set_owner` mutating,
  `zone_owner` ARG_SAFE). A packet a zone hook deals defaults its dealer
  to the owner while it is in play (`formula._packet_defaults`), so kill
  credit, on_damage_dealt and attacker steps follow. `Entity.remove` calls
  `_release_owned_zones(id, corpse_kept)` per `zone_owner_lost`: keep
  (default; kept while the owner's corpse holds the id, cleared when it
  leaves for good), clear, delete. `Match.zone_owner` reads None once no
  unit or corpse holds the id, and `Entity.spawn` outside a revive clears
  any zone still naming the new unit's id (`_forget_stale_owner`), so a
  later unit never inherits one. Prefabs carry an owner only with its
  unit and remap it at the stamp (`check_prefab` refuses a stranger).
- **Per-unit hook data** (#119, user pick (a), 1353): tile and zone hooks
  fired for a unit bind `this_hook_unit` (a `HookUnitProxy` over the
  unit's `Entity.passive_data` under `hook_unit_key`: `tile:<map>:<x>,<y>`
  / `zone:<name>`), so a snare goes off once per unit; once per trap is
  the zone's own data. It is a HOOK_CONTEXT name and a
  `formula._ANY_MODE_WRITE_ROOTS` entry (writable by attribute in any
  program, so every hook validator accepts it); elsewhere it is
  `_UNBOUND_HOOK_UNIT`, which refuses. The keys move with a resize, a map
  rename and a zone rename, and go with a deleted zone
  (`Match.rekey_hook_unit_data`, L63).
- **Growing and shrinking zones** (#118, 1540): `Match.zone_resize(name,
  n, metric, grow=, blocked=)` (`!zone grow <name> [n] [metric=]
  [blocked]`, `!zone shrink <name> [n] [metric=]`, formulas `zone_grow`
  / `zone_shrink`, mutating, grants settle): grow adds every on-map cell
  within n of the zone (offsets around its edge cells, `metric_gap`, the
  metric else default_distance_metric); `blocked` grows ring by ring (8
  neighbours under square_radius / alternating, 4 under manhattan /
  euclidean) and skips the cells the zone's move check refuses
  (`move_block`, else zone_move_block_condition, from_x / from_y /
  move_dir bound); shrink removes every cell within n of its outside
  (off-map and void cells count). `_zone_resize_hooks`: grow fires
  on_enter (once a body), on_cell_enter, on_stop, on_cell_stop on the
  units it newly covers, shrink on_cell_exit then on_exit, with
  `zone_moved` False and `zone_resized` `grow` / `shrink` (a
  HOOK_CONTEXT name, in the zone hooks' HOOK_BINDINGS and the unit-side
  zone passives); an aura or status aura refused; charged to
  formula_cell_limit.
- **Shaped objects** (#559, 1541): a zone definition's `shape`
  (`logic.ZONE_SHAPE_KEY`, `checked_zone_shape`: distinct [dx, dy]
  offsets holding [0, 0], at most ZONE_SHAPE_MAX; `<w>x<h>` the
  rectangle from its top-left; `!zone def shape`, `!system zone shape`,
  prefab definitions checked) is the cells a placed zone covers when it
  faces up. `Match.place_zone_def` (`!zone place ... facing=`,
  `zone_place(..., facing=)`) turns it by facing= (else the definition's
  facing; `turn_zone_shape`: a quarter clockwise per step, so 3x1 runs
  right facing up, down facing right, left facing down, up facing left;
  a diagonal refused) and refuses the placement whole when a cell is off
  the map or a void. Turning a placed shape (`!zone face`) leaves its
  cells, with a ⚠️ (re-laying it is idea #654).
- **Moving zones** (1149-1151): `Match.zone_move(name, dx, dy)` jumps,
  `zone_step(name, dir, n, face=)` walks a cell at a time (`!zone move
  <name> <dx> <dy> | <dir> [n] [face]`, formulas `zone_move` /
  `zone_step` / `zone_can_move`); a zone moves whole, and a cell it would
  newly cover off the map, on a void or blocked (`zone_move_problem`: its
  `move_block` data, else its definition's, else the rule
  `zone_move_block_condition`, fail-open, self = the acting unit) stops
  it; at most the map's longer side in steps; an aura is refused (it
  follows its anchor). Each move or step (`_zone_step_once`) fires, per
  unit it moves onto or off (`_zone_cover`: alive, no glued part or
  hidden rider, by footprint cell, units in turn order), the hooks a
  unit walking would get: on_exit once when the body leaves the zone,
  on_cell_exit per cell lost, on_enter once when it enters, on_cell_enter
  per cell gained, with the binding `zone_moved` True (False for a
  walking unit); then the zone's `on_moved` (`zone_dx`, `zone_dy`,
  `move_dir`, `zone_covered`); after the move or the last step, on_stop /
  on_cell_stop on the units the call newly covered (`_zone_stop_hooks`).
  Every hook re-checks the zone and the unit (ghost firing). The moves
  count in the move-hook chain (`move_hook_level`, the recursion and
  event limits). `zone_shift` stays the clipping, hook-free translate; it
  and `zone_add_cell` / `zone_remove_cell` / `zone_fill` refuse an aura, as
  their commands do (`Match.aura_cells_refusal`, 1574).
- **`!zone copy <name> [<new_name>] [<dx> <dy>] [map=]`** (#605, 1189): a
  new zone with the source's cells moved (off-map ones dropped; none left
  refused), data, hooks, look, tags, grants and `def`; an aura's anchor
  stays with the original. No name mints one (`mint_zone_name`).
- **Zone time hooks** read an index (`Map.zone_hook_names`: zone -> its
  own hook names, kept by `ZoneTable.also`, which `zone_changed` /
  `zone_touch` and every `!zone` command mark) plus the zones of a
  definition holding the hook (`_zones_by_def`), so a turn costs the
  zones with hooks, not every zone; `FCS_SPATIAL_CHECK` compares both.
- **Zone definitions** (`docs/zones_prefabs_design.md` §1-§4; `!zone def`,
  `Match.zone_definitions`, `normalize_zone_def`, a system library): a kind
  of zone described once, the tile-template pattern (user call, for
  consistency between the two map features with definitions). A zone
  naming one (its `def` field: `!zone new [<name>] def=<d>`, `!zone
  setdef`, `zone_spawn`) reads the definition's hooks, look fields
  (`ZONE_LOOK_FIELDS`: glyph, color, sprite, legend) and tags LIVE, its own
  value winning (`Match.zone_hook_source`, `zone_look`, `zone_tags`; every
  hook-firing site, both renderers and the legend go through them); its
  data is COPIED in when the zone is made, and `block` / `opaque` read
  through to the definition's data when the zone's data lacks them
  (`zone_data_spec`, as a tile reads its template's). A zone without a
  name taken from a definition gets one minted like unit ids
  (`Match.mint_zone_name`: `poison_cloud`, `poison_cloud2`; `fire2`,
  `fire2_2`). Rename takes
  the zones along; deleting a used definition needs `confirm` (the
  warning names the zones and `!undo command`) and detaches them (`def`
  cleared, their own data stays), so a later definition of the name takes
  none of them over (user call, Z1, 904). `!zone info` shows what a zone
  takes from its definition (`from_def`) (904-906).
- **Tags** on zones and tiles (`normalize_tags`, `check_tag`): a zone's are
  its definition's plus its own (`!zone tags`, `!zone def tags`), a
  tile's its template's (a `SpecialTileTemplate.tags` field, read live,
  never copied into data) plus its own `tags` data (`!tile tags`, `!tile
  def tags`). Reads: `zone_tags`, `zone_has_tag`, `zones_with_tag(tag,
  map=)`, `zone_def_of`, `tile_tags`, `tile_has_tag`, `tiles_with_tag`, and
  `tag=` / `definition=` filters on `zones_at`, `entity_zones`,
  `zone_names` (`def` is a Python keyword), `tag=` / `def=` on `!zone
  list`; `owner=` on `zone_names`, `zones_at`, `entity_zones` and
  `zones_with_tag`, `map=` on `zone_names` (#646, 1452). `zone_spawn(definition, cells, map=None, name=None)` (mutating)
  makes a zone of a definition (905, 907).
- **Auras:** a zone anchored to a unit (`!zone anchor <name> <eid> [radius]
  [metric]`): cells re-stamped around every footprint cell when the anchor
  moves or its footprint var changes (`_body_reshaped`, which also re-seats
  riders), without firing the aura's own enter/exit. The command reads
  its unit through `_resolve_eid` (tokens, and the channel's view for a
  non-host an override opened it to, 1166). On anchor loss
  `anchored_zone_on_anchor_loss`: delete / freeze / suspend (cells cleared,
  binding kept, resumes on revive or a part heal). An aura anchored to a
  glued part rings the body it sits on, the nearest ancestor that isn't
  glued (user call, 1442; `_stamp_anchored_zone`), and re-stamps when
  that body reshapes (`_restamp_region_parts`). The binding is by id, so
  a suspended aura also resumes around a LATER unit that reuses the id
  (left as-is) (388-389, 519-520).
- **Shaped and occluded auras** (#446, #479, user design, 1542-1545):
  the zone fields `logic.AURA_FIELDS` (anchor, anchor_radius,
  anchor_metric, anchor_los, anchor_shape, anchor_arc, anchor_toward;
  reserved keys, saved by `Map._zone_to_dict`, cleared together by
  unanchor, freeze and `!zone copy`). `!zone anchor <name> <eid>
  [radius] [metric] [los] [los=<kind>] [shape=<burst|cone>] [arc=<deg>]
  [toward=<front|back|left|right>]`, `zone_anchor(..., los=, shape=,
  arc=, toward=)`, a status aura's `los` / `shape` / `arc` / `toward`
  (`status_aura_spec`; `!status aura`, level entries, `!system status
  aura`). `checked_aura_shape`: burst takes no arc / toward; a cone an
  arc above 0 and at most 360 (default 90) and a side (default front).
  `_stamp_anchored_zone` builds a burst as before or, for a cone
  (`_aura_cone_cells`), `formula._cells_in_cone` from the body's box
  edge (origin edge, round end, the aura's metric, the body left out)
  toward the side of the anchor's own facing (a turret's cone points where
  the turret does); then with anchor_los keeps the cells a line of
  that kind (#107) reaches from the body (`_aura_los_cells` ->
  `los_keep`, the anchor as caster). A kind that can't be read (a
  line_kinds entry gone, a `when:` error, sight_check_limit) draws the
  whole shape with one ⚠️ per command (fail-open); `checked_aura_los`
  refuses an unknown kind or a `when:` naming an unknown function when
  it is set. A stamp touches the zone only when its cells changed
  (returns whether). Redraws: a move or reshape (as before), a facing
  change (`Entity.__setattr__` on `facing` -> `Match._unit_turned`: the
  cone auras of the unit and its glued / region parts,
  `_turn_followers`), and for an anchor_los aura once after each command
  that changed the match (`Match.redraw_los_auras` in `_settle_after`
  before the grants settle, also per `!dry` / `!simulate` step), at most
  the owner limit `aura_line_checks` lines (20000; 0 = only on move /
  turn / reshape), the rest waiting with a ⚠️ and going first next time
  (`Match.aura_cursor`, saved, undo state). Every redraw is quiet. The
  formula index reads a `when:` line kind in an aura, a status aura
  (definition and level entries) and the line_kinds rule
  (`formula_index._los_slot`: the slot holds the expression, the writer
  puts `when:` back).
- **Status auras** (#439, user design, 1408-1409): a status's `aura`
  field `{definition, radius, metric}` (`status_field`, so level entries
  and an instance set their own, 1580; `!status aura <name> <zone_def> [radius=] [metric=] |
  <name> -`, a level field too; `status_aura_spec`) gives every living
  unit holding it a zone of that definition anchored to it (an aura
  around its whole body), owned by it (#358), named in the instance as
  `__aura` (`STATUS_AURA_KEY`) and marked on the zone as `status_aura:
  {unit, status}` (`ZONE_STATUS_AURA_KEY`). `Match.sync_status_auras`
  reconciles both sides: a holder without its zone (or with one out of
  date: another unit's, another map, another definition) gets a new one;
  a changed radius or metric re-stamps; a marked zone nobody holds is
  deleted. Run from `_emit_status_diff` when either side of the change
  carries the field, `Entity.spawn` (after held grants), `Entity.remove`
  (deaths too) and the end of each command that changed the match
  (`_settle_after`, when `status_auras_possible`), one sync at a time per
  match (`AURA_SYNCING`: a nested call asks the running one for another
  pass, at most ZONE_GRANT_PASSES). A missing definition is a ⚠️ when the
  status arrives (not from the end-of-command sweep). Statblocks,
  templates and prefabs strip `__aura` (`without_zone_grants`); a prefab
  leaves the aura zones out and carries the zone definitions a carried
  status's aura names (`prefab._names_in_data`); `!zone copy` drops
  the mark. The zone follows its status, so `!zone rename | remove |
  anchor | unanchor | shift | cell | fill` and the formula twins
  (`delete_zone`, `zone_add_cell`, ...) refuse it naming the status and
  its holder (`Match.status_aura_refusal`, L87, user call). On a level
  entry `aura -` stores None: no aura at that level; `unset aura`
  deletes the entry's field so the definition's applies (1442).
- **Status-granting zones** (#136, 961-964): a zone's / definition's
  `grants` (status -> {level, data, linger}; `!zone grant | ungrant |
  grant_condition | grant_bodies`, the same under `!zone def` and `!system
  zone`; `zone_grant` / `zone_ungrant` / `zone_grants`), read live from the
  definition (a zone's own grant of a status replaces it; its own
  condition / bodies setting win; `zone_grants_of`, `zone_grant_setting`).
  `Match.sync_zone_grants` computes who should hold what and diffs it
  against the instances' `__zone_grant` marker (the zones holding it;
  `__zone_linger` the turns it lingers): it applies through `apply_status`
  (definition data + grant data as `seed_data`; stacking, immunity,
  resistance, blocked_by, hooks; a part's redirected status skipped),
  removes with removed_by `zone`, or with linger leaves the status with a
  `duration` (the linger of the zone it held the status from, the one
  whose level it took: `_grant_source`, user call, L42) and `__zone_lingering` (counted down by the GM's tick; a zone
  covering it again takes it back). A status without the marker is the
  unit's own: never taken over or removed. **What is applied beside a
  grant is the unit's own** (user call, 1568-1569): while a grant holds a
  status (or its linger runs), the instance also keeps what the unit would
  hold without it, `ZONE_OWN_KEY` (`__zone_own`: level, duration, layers,
  the data that part came with; `ZONE_LEVEL_KEY` the grant's own level).
  `apply_status` stacks an application onto both
  (`_stack_application`, the one stacking step), countdowns
  (`tick_own_part`, from counters, automatic durations and layer ticks),
  direct writes (`_emit_status_diff(written=True)`,
  `_own_follows_write`) and layer edits act on both, and
  `_compose_grant` rebuilds the shown status from the grant's part and
  the own one when the grant changes. A grant letting go leaves the own
  part (`status_without_grant`: a status change, no removal), as do a
  clone, snapshot, template, transfer and corpse; `if_source_lost`
  remove and a `replace` transform take only the own part
  (`drop_own_part`). Property checked over 2,800 random sequences in
  every stack mode: leaving gives what the same commands give a unit the
  zone never touched. A held grant follows its zones (L40, user call, 992): the instance
  records what they give (`ZONE_SPEC_KEY`: the highest level among them
  and that zone's data, `_grant_spec`), and when that changes (a walk
  into a higher zone, a grant edit) `_update_zone_grant` sets the level
  (resistance under every stack mode, E7, and max_level apply) and the data, dropping the keys the
  last grant's data set, as one status change. Who:
  `grant_bodies` / `zone_status_grant_bodies` (root: the body root once
  when any cell of the body, located / region parts included, is inside;
  all: every unit with a cell inside, glued parts following their unit),
  alive and not a hidden rider, then `grant_condition` (expression, self
  = the unit, zone_name / zone_map bound; failing = not met, one ⚠️ per
  zone per command, not in a team-view channel). When: `fire_entity_step`
  and `fire_entity_moved` (after the re-stamps, before the passives; for
  the moved body only, `grant_scope`, or every unit when the body anchors
  an aura: a condition costs a formula namespace, ~2 ms, per unit), the
  formula functions in `formula._GRANT_SETTLE_FUNCS` (zone edits, summons,
  kill / revive, mounts, ...), the end of `_process_death`, a change of
  the bodies rule (`apply_system_rules`, so a replayed systems entry
  settles too), and after each top-level command that changed the match
  (`CommandRegistry._run`, before the undo step is recorded; a read
  doesn't settle, so it never becomes an undo step). A sync running asks
  nested ones for another pass (`_grant_syncing` / `_grant_dirty`), at
  most `ZONE_GRANT_PASSES` (8), then a ⚠️. A body anchoring a granting
  aura syncs per step the bodies the aura covers or held its grant
  (`grant_scope`, X15). After a watcher poll that ran an effect the
  grants settle again (a condition the effect changed lands in the same
  command); a read without an undo pre-state (`_settles_nothing`) doesn't
  settle; the end-of-command sync reports its own crash (E6). Lines a
  grant settling on a unit prints are tagged as lines about it (V14). A
  unit copied or transferred to another match leaves its zone-held
  statuses behind and the destination's zones settle on it (L40, 991).
  **Held grants** (W21 part 2, user design, 1282-1283): a container
  under the `status_grant_sources` roots (default `equipped`, per-unit
  `__status_grant_sources` / `_add`) holding `grants: {<status>: {level,
  data, linger}}` holds those statuses through the same machinery: its
  source in the instance's ZONE_GRANT_KEY list is `item:<path>`
  (`HELD_GRANT_PREFIX`; `Match._grant_entry` reads a zone's or an item's
  grant), `_desired_zone_grants` adds the units `UnitFlags.HELD_GRANTS`
  marks (`held_status_grants`; alive units, hidden riders included), the
  highest level among zones and items wins, the last source letting go
  removes it (removed_by `grant`, `zone` when only zones held it). A
  write or delete under a grant source root touching `grants`
  (`held_grant_write`) settles that unit at once, before the template
  hooks, so a setup hook reads the status; a dispelled held status comes
  back at the next settle (user call). `status_held_by(eid, status)`
  (ARG_SAFE) names the holders. A death strips the zone's
  statuses before the corpse snapshot; statblocks, templates and prefabs
  leave them out (`without_zone_grants`); `!zone rename` and `!status
  rename` follow. When to use one over enter / exit hooks is in `!help
  zone grant`.
  **Tile grants** (#290, user design, 1303-1304): a tile template's
  `grants` / `grant_condition` / `grant_bodies` (`SpecialTileTemplate.
  grants`, `grant_settings`; read live) and a tile's own data of those
  names (a status's own entry replacing the template's) grant statuses
  to the units standing on the tile through the same machinery:
  `_desired_tile_grants` per granting cell (`Map.grant_cells`, memoized
  in `_grant_cells_memo` beside the tile hook index), source
  `tile:<map>:<x>,<y>` (`TILE_GRANT_PREFIX`, `tile_grant_source`), the
  condition binding tile_x / tile_y / tile_map; the highest level among
  zones, items and tiles wins; removed_by `tile` when only tiles held it.
  `!tile grant | ungrant | grant_condition | grant_bodies <x> <y> ...`,
  the same under `!tile def` and `!system tile`; `!status rename` renames
  tile and template grants; lint and prefab checks read them.

### 7.13 Vision, fog and line of sight

- **Visibility conditions** (expressions; empty = visible; a broken one shows
  everything): `entity_visibility_condition` (`self`, `pov_team`),
  `tile_visibility_condition` (`tile_x` / `tile_y`), `zone_visibility_condition`
  (`zone_name`), `corpse_visibility_condition` (`corpse_id`, `corpse_team`,
  no `self`).
  All through `Match._visibility_visible`; `entity_visible_to` etc. Your own
  team's units (root body's team) are always visible to you while
  `pov_own_team_visible` is on (`own_team_unit`).
- **Own corpses** (V39): `corpse_visible_to` shows a corpse whose team
  (at death) is the view's while `pov_own_team_visible` is on, past fog
  and corpse_visibility_condition.
- **Fog** (per map: the `fog` map var, `!match fog on|off [map=]`, §7.8;
  `Match.fog_on(mp)`): a team sees
  the union of cells within each alive member's `fog_vision_radius` var
  (metric `fog_range_mode`), from every footprint cell. With `fog_los` the
  fog also needs a clear line. Memory (`!match fog memory on|off`,
  the map's `explored`, `fog_memory_mode` full / terrain). `!reveal_fog <team>
  ...` adds reveals (`all`, `at`, `rect`, `around`, `cone <x> <y> <dir>
  <len> [half_angle]`, `line <x1> <y1> <x2> <y2>`: the cells_in_*
  builders), optionally temporary (`turns=N`, keyed to whichever clock
  advances); formulas `reveal_cells(team, cells, turns=None, map=)` (a
  cell list, `[x, y, map]` cells grouped per map) and `reveal_clear(team)`
  (#392, mutating, 1333). Everything funnels through `_fog_team_sees`; renders
  memoize it for one pass (`_vision_memo`, `_team_vision_index`); without
  `fog_los`, a pass asking about more than `_VISION_STAMP_AFTER` (256)
  cells for one team stamps each member's sight area once into a cell set
  (#197; `FCS_SPATIAL_CHECK=1` compares every stamped answer with the
  member test). Explored cells and reveals are
  saved as row runs `[y, x_from, x_to]` (`_cells_to_runs`): a whole-map
  reveal as one pair per cell cost every command ~0.6 s per save.
- **Opacity / LOS:** `tile_opaque_condition` / `zone_opaque_condition` (`self`
  = viewer), per-cell `opaque` data; FAIL-TRANSPARENT. `has_los`,
  `raycast` (where a beam lands), `first_opaque` all walk ONE corner-aware
  path (`_los_stop`; `los_corner_mode` permissive / strict / open), symmetric,
  clipped to the map; the viewer's cell and the target's own opacity never
  block — a unit standing ON the first opaque cell is seen / hit (user call:
  intended). `entities_on_los` (strictly between, sight-aware),
  `entities_in_line_ignorelos`, `entities_in_line_until` (cap). Entities never
  block sight in fog; the GM composes body blocking in actions. Each takes
  `los=` (a line kind, §7.8 "Line kinds") and the line searches `width=`.
- **Sight prims:** `can_see`, `team_sees_cell`, `team_sees_entity` (range AND
  los; `_rangeonly` / `_losonly` variants; all ignore the fog toggles),
  `visible_entities(eid[, relation])` (minus units the stealth rule hides
  from the viewer's team), `!map ent_sight <eid>` (cells one unit sees; a
  player may ask about their own team's units). Costs charged to
  `formula_cell_limit` / `sight_check_limit` (690-691, 701-703).

### 7.14 Access, approvals and POV

- **Identity:** `ctx_user` / `ctx_user_name`; the CLI and harness switch it
  with `!as host|player <name>|owner`. Admin (`ctx_is_admin`: Discord
  Administrator; CLI / GUI always) and bot owner (`ctx_is_bot_owner`) are
  separate tiers (§3).
- **The gate** (`_gate_decision` / `_effective_access`): per command
  `access=` all / host (default; a player's command is QUEUED for approval) /
  host_only / owner. Downgrades: `READ_ONLY_SUBCOMMANDS[root]` (per root),
  `READ_ONLY_BARE_ROOTS`, the read-only `!foreach`. Upgrades: `ELEVATED_ARGS`
  (`full`, `resize`, settings...) except the read forms in
  `_ELEVATED_READ_FORMS`. Overrides: `Match.access_overrides` (`!host access`,
  per match, kept out of `rules` so a refresh can't wipe it) beat the
  `command_access` rule (`!system access`, per system). Per-player
  overrides (`!host access ... user=<player>`) live in the same dict as
  `@<user id> <key>`, per-role ones (`!host access ... role=<role>`)
  as `@&<role id> <key>` (773, 1029). Precedence (user call): a precise
  `name sub` key in any of the three match layers beats a bare `name`
  key in all of them; for one key the player's layer comes first, then
  the most open level among the caller's roles (`_ACCESS_OPENNESS`),
  then the match-wide key; the system rule last, precise first. No-op without an
  active match, identity or owner — hence the separate admin and
  target-host checks.
- **Approval queue:** `Match.add_pending_request` (runtime-only; carried
  across undo); `!pending` / `!approve` / `!deny` / `!cancel`, Discord
  buttons (`3` names request `r3`, `_request_id`). A request records its wall-clock `queued_at` and expires after
  `pending_request_expiry_seconds` (default 3600, -1 = never; #135, 1090):
  lazily, wherever the queue is read or resolved
  (`Match.expire_pending_requests`, the commands above, `!whoami`, a new
  request, the buttons), judged by the rule's value then; an expired one is
  dropped and named (`_expired_lines`, `_expired_refusal`). The Discord
  buttons last as long as the request and the message says when it
  expired. `!as wait <seconds>` (CLI / harness) ages every request. Approved commands run with the approver's authority in the
  requester's channel against the request's match (`run_approved_request`,
  `_channel_pointed_at`), credited to the requester (L58, user call:
  `_RequesterChannelCtx.credited_to` -> COMMAND_USER; `logic.APPROVED_BY`
  names the approver as `approved_by` on the event-log entries, the
  journal entry and a deferred exchange, and in the undo step's `by`,
  `attribution_text`: "ana (approved by cli)"; a replay sets it from the
  entry, 1250). A bare `!undo` is queued as `!undo command 1`, naming the
  command it takes back (`req["note"]`; the question it asks went to nobody
  once approved), and an undo that counts back from now is refused when the
  newest command / turn / round is another than when it was asked
  (`_undo_scope`, `_undo_stamp`, `req["counts_from"]`; 1754). `!whoami` lists
  what the access overrides open to the caller and close (`_opened_lines`,
  1755). A request records the `turns_elapsed` it was
  asked on, and a `!turn next` approved on a later turn is refused (it
  would end that turn; L57, 1245). A request whose command an open reaction
  window holds stays queued (`approval_waits`: `!approve`, `!approve
  all` and the Discord button answer why it waits and use nothing up;
  1164). `!deny <id|all> [reason ...]` (#398, 1338) also tells the
  requester: a line naming the command, the request, the host and the
  reason goes to the requester's channel through the R5 post queue
  (`_deny_notice`, `mgr._window_posts`), or is the reply when the host
  denies from that channel. `!approve <id|all> always` (#399) runs the
  request, then stores the per-player override `@<user> <command sub>` =
  all (`_always_key`: the subcommand when the first word is one, an
  elevated word (`map full`, X31) like one, else the command;
  `_approve_always`), journaled as a stored state of its own
  (`_journal_outside`), since no command of the journal replays it. Who
  may: the rule `approve_always_access` (hosts default, owner, off; user
  call: any host, switchable off).
- **Expiring overrides** (#466, 1339): `!host access set <cmd> <level>
  [once] [turns=<n>] [until=round_end]` stores the limit in
  `Match.access_limits` (full key -> {turn: the turns_elapsed it ends at,
  round: the round it lasts through, once}, undo state). `_override_hit`
  (the one override lookup, used by `_effective_access`) skips an override
  past its limit (`Match.override_live`); `prune_access_overrides` drops
  them at each turn boundary and in `list`. `once`: a non-host the
  override let through spends it only when the command changed the match
  by the undo test (user call: a refusal or a read keeps it); `_run_body`
  takes the state before and pops it after the undo step, so undoing the
  command brings it back. `until=round_end` is refused under ATB.
- **`me`** (#400, 1340): `!ent focus [<unit> | clear]` (a player read
  through the view) sets the caller's unit in `Match.unit_focus` (user id
  -> unit id, per user per match, user call "for now"; saved, outside undo
  like `channel_maps`, journaled: JOURNAL_IGNORED leaves it in).
  `logic.resolve_me` reads `logic.ME_USER` (set in `CommandRegistry._run`
  from `ctx.me_user` else the caller: an approved request's ctx carries
  the requester's id, so an approved `!ent move me` moves the requester's
  focus; a journal entry records `me` when it differs from its `uid`, and
  replays set it) in `_resolve_eid`, action targets
  (`_resolve_eid_for_action`) and `!ent`'s first unit slot. `me` is a
  RESERVED_IDS entry; formulas keep `self`. A focus drops when its unit
  leaves for good (`Match.forget_unit_focus`) and when a new unit takes the
  id; `!ent focus` names a focused corpse (L72).
- **Hosts:** `Match.owner` + `cohosts` (`!host add/remove/list`, owner
  only), plus every holder of the `gm` capability (§3 "Role
  capabilities"; `caller_hosts`). A check on the caller's host authority
  goes through `caller_hosts` / `_acts_as_host`, never `m.is_host(user)`.
  Pause (§7.3).
- **A team's name a slip away** (73, 1739): `!match bind pov=`, `!as view`
  and `!reveal_fog` name the team meant when nobody is on the one typed
  (`Match.team_slip`), and a unit put on `Red` beside a `red` gets a data
  warning; a bind without `pov=` keeps the view it had and says so.
- **POV:** a channel's view is its binding's `pov` (`!match bind pov=<team>`;
  absent = omniscient; the words for it, `omniscient`, `all`, `full`, and
  `none`, `off`, `gm`, ... unless a unit is on a team so named, are
  `_open_view`'s for `pov=`, `!as view` and `as=`, 1772), or a CLI `!as view` preview, or a host's one-off
  `as=<team>` (`_view_pov`). `full` forces omniscient (host).
  `pov_filters_queries` (default on): under a team view `_query_eid` makes a
  hidden unit read exactly like a missing one (two-sided wording: "Could
  not find a unit named `x`. Either it does not exist, or this channel
  currently does not have permission to view it."; an omniscient view
  keeps "Entity 'x' not found.", 839) and listings skip it
  (`_pov_hides`) across `!ent info` (and every unit an `!ent` subcommand
  opened to a non-host names: diff, store_entity_into_var and transform
  name a second one; a strict `map=` follows the view's naming rule for a
  non-host), `!action` (actor and targets; a corpse target and `!ent
  revive` through `_query_corpse`, 870), `!dist`, `!find`, `!foreach`, `!turn`,
  `!map center/cell`, `!part`, `!mount`, `!action`, `!passive`, `!clamp`,
  `!mod`, `!schedule`, `!tile info`, `!map cell` (corpses too).
  Every unit id a NON-HOST's typed command names (any root an override
  opened: `!part info`, `!status`, `!turn set`, `!mount`, `!template
  give`, ...) reads through the view in `_resolve_eid`
  (`_TYPED_UNIT_VIEW`, set by `_run` / `dispatch_no_snapshot`, None
  inside an action body; `view=False` for a caller that also takes other
  words). A HOST's command still reaches a hidden unit (user call: a host
  may reveal on purpose; `!ent dump` / `diff` show everything); with the
  `host_reveal_warning` rule on (default off) it ends with a ⚠️ naming the
  hidden units it named (`_HOST_REVEALS`). The reads that answer a hidden
  unit like a missing one (`_query_eid`, `_query_unit_or_corpse`: `!action`,
  `!ent info`, ...) refuse it to a host too, unless
  `pov_host_names_hidden` (rule, default off; a match var of that name, a
  bool, overrides it, `_host_names_hidden`; W16, user call, 1248) lets a
  host ACT with a hidden unit from the players' channel (`!action` /
  `!react`: `_query_eid(read=False)`); the replies still pass through the
  channel's view (the action-used line names it `someone`). Reads stay
  refused there with a note that the rule opens actions only (V28, user
  call: their reply would show the unit to the players), on a missing
  unit too, so the note is no oracle. A glued part shows while the
  body it sits on shows (`_pov_hides`) (939). Whole-board reads (`!history diff`, `!log`, `!history list <kind>`, undo
  preview) are host-only while anything is hidden
  (`_whole_board_read_blocked`); a host's in a channel with a team view
  is refused while the match holds private vars, since players read the
  channel (`_host_private_read_refusal`: `!log`, `!history diff` / list
  kinds, undo preview, `!match journal`, `!dry`'s change list; 1032). `team_data_visibility` (own / all / host)
  filters `!team list/get`. `formula_text_visibility` (all / host, user
  call): under `host` a caller who is neither an administrator nor a host
  of the channel's match reads every GM formula as `(hidden)` (names,
  triggers and signatures stay): `_run` sets `logic.FORMULA_TEXT_HIDDEN`
  (`_formula_text_hidden`; the rule from the channel's match, else its
  default system; also around the `$()` resolution, the end-of-command
  settling and the watcher poll, V15; a grant condition's failure and a
  watcher's effect error then print without their text) and the reads print
  through `formula_text` / `_hide_formula_fields` (`_FORMULA_FIELD_KEYS`,
  `hooks` entries, `<field>_unless`): `!func`, `!help function`, passive
  lists / info, `!state`, `!status info`, `!action info`, `!schedule
  list`, `!tile info`, `!zone info`, tile / zone hook lists, `!template
  show` / `diff`, and the FORMULA_RULES (`!help rule`, `!system info` /
  `diff`, a history diff, `rule_get` in `$()`), the raw reads (`!ent
  dump`, `!find ... show:`, `!team get`, `!defvar list`, `!map cell`,
  `!mount info`, match / map var lists, the rules whose value holds formulas
  (`logic.FORMULA_HOLDING_RULES`, 1620); `_hide_formula_at` for one value,
  a modifier record's `value` included; a path is judged inside its
  parents, so `modifiers.m1.value` and `gear.hooks.on_x` read hidden like
  their parent, V26), `!find` selectors, `sort:` and aggregates (a
  formula text hidden from the caller reads as missing; `show:` prints it
  `(hidden)`), the history list (a formula
  command's label cut after its subcommand, `logic.formula_label`) and
  an action's or modifier's formula error. The keys that hold a formula
  are the formula index's (`formula_index.FIELD_MODES`, with `when:` line
  kinds, an action's `cooldown` and the look rules' JSON:
  `_hide_rule_fields`), so a new field reads hidden once it has its slot
  (1558). A `$()` argument still reads
  any stored value; `inline_args_access host` closes it. Alias
  expansions and macro bodies are command lines, left readable
  (949-950, 953).
  `inline_args_access` closes the `$()` route
  (579-580, 593). Map names a view may not know stay out of `!match info`,
  `!match fog`, the "name a map" refusals (`Match.maps_text` through the
  `COMMAND_POV` context) and the tagged map lines (855).

### 7.15 Rendering

- **ASCII** (`render_ascii` → `_render_ascii_impl`): layers zones and
  tiles by draw layer (§7.12; by default zones under tiles) < units < fog; glyphs (`glyphs.<facing>` > `glyph` > facing arrow; one
  character one column wide, `logic.glyph_problem`: an emoji or a CJK
  character is two columns and is refused where a glyph is stored, Y8),
  colours (`color` var — a colour (below) or a formula with
  self = the unit, falling through when it fails or gives no colour,
  shared by both renderers via `entity_color` (772) — > `team_colors` /
  a palette-named team;
  ANSI only when `ctx.supports_color`, one code per run), legend
  (`map_legend_by_default`, `!map legend`, `legend=`; each thing names
  itself through a `legend` value — a unit's var, a tile's data or its
  template's, a zone's field (`!zone legend`), a disguise's key, a
  corpse's snapshot var: `false` leaves it out, a text replaces the label;
  `Match.legend_label_*`, shared by both renderers; a disguised unit's
  label comes only from the disguise; a `legend` var the reader may not
  read labels nothing, the name stands in (L50; Discord boards render as
  a player of their channel reads, its team or none, `_apply_board`, L51); both legends are built from what
  the view actually draws, so nothing hidden, fogged or invisible to the
  POV is ever listed) (781), coordinate rulers
  (`map_coords`, `!map coords`, stacked column digits), hidden layers (`!map
  layer`, `hide=`), preview / sight marks (`preview_glyph`), viewport.
- **Viewport** (`viewport_width/height` 28, `viewport_mode` auto = only
  surfaces with `viewport_capable`): per-channel camera `Match.channel_views`
  (`!map pan/center/view`). Discord fits a 2000-char message by dropping
  rulers, then colour, then legend; one reply takes at most
  `reply_message_cap` messages, then a cut note, and one command at most
  `command_message_cap` (20, owner ceiling 1000, W14) in all (a sweep,
  batch or macro posts a reply per line), then one note counting the rest
  (`flush_dropped`). Under `cut_output_attachment` (default on, W14, user
  call) the reply's cut note carries the whole reply as `reply.txt` and
  the command's note its whole output as `output.txt`
  (`DiscordCtxWrapper._cut_file`, ANSI codes stripped): kept on Discord
  only, counted against the server's storage limit when posted and held
  to the server's upload size (`guild.filesize_limit`), else the note
  says why it isn't attached. Commands run from the
  Approve / Resume buttons use the same adapter (`_InteractionCtx` is a
  `DiscordCtxWrapper`); a pan click is acknowledged before it waits for
  the command lock.
- **Graphics:** `render_scene` (→ `_render_scene_impl`, parallel to the ASCII
  path over the same predicates) emits a declarative model; the engine never
  loads an image. Sprite keys mirror glyphs (`sprite` / `sprites.<facing>`,
  `sprite_mirror` fills missing facings, `fallback_sprite`), tile / zone /
  corpse sprites, background (per-map var, `!map background`; else
  `background_sprite` default `ground_default` and `background_mode`,
  placed on the whole grid), fog (`fog_sprite` default `fog_default`,
  `fog_opacity`), borders (per-map vars, `!map border`; else
  `show_borders`; per-tile overrides), `sprite_mode` (stretch default / single /
  tile), z-layers (`sprite_layer_*`, per-item `sprite_layer`), overlays
  (status definition / instance `sprite`, the `overlays` var), corpse look
  (`corpse_sprite(s)` > `corpse_default_sprite` > the living sprite drawn
  with `corpse_sprite_effects`), team colour as an outline (the
  `team_sprite_effects` rule), sprite effects (below), colour-only cells
  (`tint_fill_opacity`), legend, rulers, highlights (`preview_color` /
  `preview_opacity`). `sprite_render.SceneRenderer` draws it; glyphs outside
  ASCII use a font that has them (`fonts/` folders, then system fonts). A
  placement builds only the window's part of its body plus an outline
  margin (`_draw_placement`; the stretch glyph fallback draws at most
  `_GLYPH_DRAW_MAX` px), so a render costs the window, never a body's whole
  area. Legend labels are cut at `_LEGEND_LABEL_MAX` characters, then by
  halving; the legend widens a map narrower than one column.
  `SpriteLoader` re-reads a sprite whose file appeared or changed (path +
  mtime) and keeps PNGs at most `_SPRITE_MAX_SIDE` px.
- **Surfaces:** `!map image`, `!map mode text|image|default` (plain `!map`
  and the map board post an image; `Match.render_mode` "" follows the rule
  `map_render_mode`, so a system sets it for its matches,
  `Match.map_render_mode_now`; a match saved by an older build carries an
  explicit `text`), `!map autoupdate` boards (Discord, runtime-only), roster
  boards (below), `!map scene [list]` (textual model), gui.py (canvas; zoom / pan local to the GUI;
  the map, the log and the input are panes of one vertical `PanedWindow`
  (`GuiApp._panes`): dragging the bar between two resizes them, and a
  window resize stretches only the map, so the log and the input keep the
  height they were dragged to; the Ctrl+R search bar opens inside the
  input's pane).
- **Roster boards** (W15, user design, 1238-1240): `!list autoupdate
  [on|off] [reserve=<n>]` and `!state autoupdate ...` (host-gated, as
  `!map autoupdate`; Discord-only, runtime-only) post a set of messages
  once and edit them after every command: `reserve=` else the rule
  `autoupdate_reserved_messages` (5, ceiling 20; a state board needs 2),
  since a board can't post more later. `vtt_commands.
  autoupdate_board_text` builds the text as a PLAYER of the channel reads
  `!list` (the channel's team view, `VarReader(host=False)`, formula text
  hidden under `formula_text_visibility host`), whoever turned it on;
  `autoupdate_board_messages` packs it from the top
  (`split_message`), the unused messages showing
  `autoupdate_reserved_text` (`{kind}`), text past the last one cut with
  a note naming `reserve=` and the rule. A state board is the summary
  (`_match_top_text`) and the roster, then the map in the message after
  the text (`None` in the packing; drawn by `_apply_board(kind="state")`
  with its own pan / browse buttons, `_BoardView.kind`), so the map moves
  down as the roster grows. The adapter (`_roster_boards`, keyed by
  channel and kind) edits only the messages whose text changed, retires
  a board on unbind or `!server wipe` (first message noted, the rest
  deleted), replaces an old board of the kind when turned on again, and
  keeps the server loaded while one is up.
- **Input editing** (gui.py and cli.py; a typed answer to a list of choices
  is the option it spells before the one it numbers,
  `completion.picked_option`): Tab completes (`completion.py`;
  bash-style, a second Tab lists the choices), Up / Down recall this
  session's commands (GUI: only on the input's first / last line, so they
  still move through a multi-line block; an unsent draft comes back past
  the newest), Ctrl+R reverse search (GUI: a bar above the input, Enter
  takes the match for editing, Esc restores the draft, clicking away takes
  the match; the bar is packed before the input row, so it takes its
  height in the input's pane, I1), and in the GUI Esc clears the input and
  Ctrl+L the log; the
  first / last line is a screen ROW, so Up / Down still move through a long
  wrapped line; keypad Enter runs like Enter. A line whose quote is still
  open continues on the next line not starting with `!` (a multi-line
  body; `quote_unclosed`, Discord too), joined with `\n`. History is per session (user
  call); the CLI keeps answers to choose() prompts out of it. Completion
  under a team view offers only what that view's queries show: unit ids,
  their teams, actions, statuses and mount slots of visible units; the
  `!ent` forms that take a corpse (`_ENT_CORPSE_SUBS`) offer the corpses
  the view sees and their vars (L56, 1236). Inside a formula (#194,
  `completion._formula_complete`, 1515-1516): an open quote whose usage
  slot takes one (`_FORMULA_SLOTS`: formula / expr / expression / body /
  condition, a watcher's effect, a `condition=` / `until=` / `tally=`
  option, a formula rule's value; a macro body is command text) or an
  unclosed `$(` anywhere completes the formula under the cursor: built-in
  functions and `!func`s (`name(`; inside `$(` only those allowed there),
  unit ids after `entity[` (`id].`, through the view), that unit's var
  paths through the reader, match vars after `match.` (outside a team
  view), keyword names inside a call's parentheses (`dir=`, the
  documented names, #528), the names the slot's hook binds
  (`formula.HOOK_BINDINGS`: `<when>` of a passive, `tile:` / `zone:` of a
  hook, `watcher`, `status_tick`), a `!func`'s parameters. Nothing inside
  a string literal. A candidate ending in `(` or `[` takes no space.
  The slots naming a file to read (`!store load`, `!run`, `!history
  import`, `!match replay`, `!system import`) offer the saves folder's
  files, subfolders included, to a caller with `files`.
  The CLI gets all of it from readline where the terminal has one.
  Sprites come from `sprites/` and per-server `data/<server>/sprites/`
  (server-side only — there is NO in-chat upload, deliberately).
- **Acting unit** (`active_unit_highlight`, default OFF (user call), once
  a turn has started): `Match.active_display_unit` picks the unit drawn for
  the actor (its body for a glued part or a region part without a glyph,
  its vehicle for a hidden rider; none when the view can't see it, where a
  team sees its own units, hidden riders included, as the turn line does,
  902). ASCII
  makes its shown cells bold (`1;` in the ANSI run code) or, without
  colour, adds `active_unit_line_format` under the map; the scene marks its
  placements `active` and adds the `active_unit_sprite_effects` records to
  them (default an outline in `team_light`, white without a team colour,
  ringed around the team outline; `{}` = images mark nothing), sprites and
  glyphs alike; `!map scene list` names the acting placement (895, 1295).
- **Sprite effects** (#624, user design, 1293-1297): records that change
  how a picture is drawn in images (`logic.SPRITE_EFFECT_FIELDS`: tint,
  blend (multiply / screen / overlay / add / subtract / difference /
  lighten / darken), hue, saturation, greyscale, brightness, contrast,
  invert, opacity, flip, rotate, scale, outline, glow), each `{effect,
  <fields>, priority, group, condition}`; a bundle is a list or a dict of
  named records (one record alone too). Colours: the grammar below, or
  `team` / `team_light` (the placement's colour,
  `fallback` when it has none; the renderer resolves them).
  `check_sprite_effect` checks a record (`partial` for a raw var write
  building one field at a time, `check_effect_write` in write_var).
  Sources of a unit (`Match.entity_effect_items`, in order): its statuses'
  `sprite_effects` (`status_field`, so level entries merge by name; status
  visibility applies), its effects var (`sprite_effects_var`, a
  VAR_NAME_RULES entry), `sprite_effects` bundles under the
  `sprite_effect_sources` roots (`__sprite_effect_sources` / `_add`), its
  team data's, then the passives on it (`Passive.sprite_effects`, saved;
  global / team / own / default by priority); under a disguise fooling the
  view only the disguise's own key and the global passives'. Vars read
  through the command's reader, so a private path doesn't draw.
  `entity_sprite_effects` adds the `team_sprite_effects` rule's records
  (`picture_only`: a glyph-drawn unit skips them) and, for the acting
  placement, `active_unit_sprite_effects`; `corpse_sprite_effects` gives a
  corpse drawn with its living sprite its `effects` and any corpse's glyph
  its `glyph_effects`; tiles and zones merge their template's /
  definition's bundle with their own by name (`merged_effect_bundle`; a
  name set to null hides an inherited one); a status's `overlay_effects`
  and an `overlays` var record's `effects` act on that overlay. The three
  look rules hold JSON text (`_check_effects_rule`). `_read_effects` reads
  each condition (expression; self = the unit, `pov_team`, tile_x / tile_y
  / zone_name / zone_map / corpse_id bound, `data` the thing's data as in
  its `looks`, 1668; failing = left out, named through
  `EFFECT_PROBLEMS` under `!map scene list`; `EFFECT_READING` stops a
  condition reading effects from reading conditions again) and
  `settle_effects` orders them: highest priority first, ties as gathered,
  one record per `group`. `SceneRenderer._apply_effects` applies the
  picture effects in order to the source picture (sprite, name sprite, a
  glyph cell, or a stretch body's whole glyph drawn first), then
  `_edge_rings` draws outline / glow rings around the built body, each
  outside the ones before it (inward from the body's border where the
  shape fills it); a glow's outer halo goes under the picture. The legend
  swatch draws a placement's effects but the acting mark. Commands: the
  `effect` grammar (`edit_effects`, `effect_usage`: add / remove / list /
  clear, `hide` on a tile or zone) on `!ent`, `!status` (and `level ...
  sprite_effects`, `overlay_effect`), `!passive` / `!gpassive` / `!team
  passive` / `!defpassive`, `!zone`, `!zone def`, `!tile`, `!tile def`,
  `!system effect <system> team|active|corpse`; `!help effects`;
  `sprite_effects_of(eid)` (read, loopable; the acting mark left out).
  Prefabs and system imports check carried bundles.
- **Name sprites** (user design, 1290-1292): `entity_sprite_fallback`
  (glyph default / `name_text`; a unit's `sprite_fallback` var wins)
  draws a unit without a sprite of its own as its name in images: the
  order is its own sprite (a disguise's first), the name sprite,
  `fallback_sprite`, the glyph (`Match.entity_sprite(fallback=False)`,
  `_emit_entity_placement`). `Match.entity_name_text` gives the scene
  placement `label` / `label_color` / `label_bg`: the `sprite_label` var
  else the display name (a disguise fooling the view: its own
  `sprite_label`, else its name; a private `sprite_label` reads as unset
  through the reader), each word a line, a hand-written `\n` (a newline
  or the two characters) breaking there only (`logic.name_text_lines`),
  cut to `NAME_TEXT_MAX`; colours from `sprite_label_color` /
  `sprite_label_background_color` else the rules `name_text_color`
  (white) / `name_text_background_color` (black), a colour (below,
  `color_ok`; a bad var falls back to the rule, a bad
  rule value is refused). A corpse lies as its name (`corpse_name_text`,
  its frozen vars), greyed. `SceneRenderer.name_text_image` makes the
  picture (the largest font every line fits, at least `_NAME_TEXT_MIN`
  of the short side, then cut with "..."; cached in `_NAME_TEXT_CACHE`)
  when the placement has no loaded sprite, at the body's shape for a
  stretch body (capped at `_GLYPH_DRAW_MAX`), and it is drawn as a
  sprite: tint, outline, opacity, the legend swatch (`_LEGEND_LOOK`
  carries the label). A region part draws over its parent only with its
  own sprite or glyph, as before. `!map scene list` prints `name text
  '<lines / joined>' (<colour> on <background>)`. Line shaping (user
  design, 1292; images only, all off by default): `name_text_split_after`
  / `name_text_split_min_length` cut a one-word line longer than the
  minimum every n characters (`logic.name_text_split`; a line holding a
  space stays whole), both times a stretched body's width while
  `name_text_split_scales_with_width` (on); `Match._name_text_fit` applies
  them per placement, so `!map scene list` shows the cut lines.
  `name_text_per_line_size` marks the placement `label_fit: per_line`
  ("a size per line" in the scene list): `_per_line_sizes` gives each line
  the largest size its width allows, then one ceiling, the largest whose
  capped sizes stack within the height, limits the lines that could grow
  past it (the widest keep their size, the short ones share what is
  left). A unit's `sprite_label_per_line_size`, `sprite_label_split_after`
  (0 = never cut), `sprite_label_split_min_length` and
  `sprite_label_split_scales_with_width` vars override each rule for it
  (read with `sprite_label`: the disguise's to a view it fools, through
  the reader; a value of the wrong kind is ignored). Zones and tiles: idea
  #626.
- **Colours** (W27, user design, 1327-1329): one grammar everywhere a
  colour is stored (`logic.color_ok` / `color_rgb`, text
  `COLOR_GRAMMAR_TEXT`): a text colour name (`TEXT_COLORS`, the 16 the
  text map has), a CSS name (`CSS_COLORS`), `#rgb` / `#rrggbb` or an
  [r, g, b] list (typed `[255,128,0]`, `vtt_commands._colour_word`).
  Images draw it as given (`scene_color`: a text name stays, anything
  else becomes `#rrggbb` in the scene; `sprite_render._rgb` reads lists
  too). The text map shows the thing's `ascii_color` when that is a text
  colour name, else the colour's own name, else the NEAREST text colour
  (`nearest_text_color`: by hue, since RGB distance sent purple and teal
  to gray; a grey by brightness to black / gray / white, a pale light
  colour to its bright_* name; `logic.text_color_for`, user call: both). `ascii_color` stands beside each colour: a unit's var, a
  disguise's key, a status's field (`!status color <name> <c>
  ascii=<name>`), a tile's data or its template's, a zone's look field
  (`!zone color ... ascii=`, `!zone def color ... ascii=`), a team's
  `team_colors` value `{color, ascii}` (`!map teamcolor <team> <c>
  ascii=<name>`). A coloured text render (`render_ascii` with colorize)
  collects what it approximated in `TEXT_COLOR_NOTES` and ends with one
  ⚠️ line naming them (`text_color_warning`, at most 8) while the rule
  `ascii_color_warnings` (default on) holds; only what the view draws is
  named, by the name the view reads. Outline and glow rings are drawn
  after the picture effects (`_edge_rings` on the built body), so no
  tint, greyscale, hue or invert reaches a team outline. `!as color
  on|off` (CLI / harness) colours a context's text maps.
- **Intended ASCII / graphics differences:** corpses and overlays are
  graphics-only; a multi-tile body follows `sprite_mode`; colour-only cells
  are a translucent fill; a unit's colour is an outline around its sprite;
  the image legend lists every look in the window (ASCII only top-layer
  glyphs); a unit under `entity_sprite_fallback name_text` is its name in
  images and its glyph in ASCII; layer order follows `sprite_layer_*`; the acting unit is bold
  (or named under a plain map) in ASCII and outlined in images; sprite
  effects are images only; a void
  cell is `void_glyph` (a space) in ASCII and nothing in images (no
  ground, border or fog; `void_sprite` when set), and under
  `void_under_fog fog` a void the view can't see is fog in both (the
  scene leaves it out of `voids`). Everything else must agree
  (§2 parity pass) (530-535, 711-717). Sprite variants (#288) are images
  only; an outlined zone (#335) shows on the same edge cells in both, its
  sides drawn as lines in images. A random-board parity harness over
  ground, outlines, looks (units, tiles, zones) and windows matched 1500 /
  1500 (28,222 drawn cells).
- **Looks by state** (#264, #402, user design, 1344): a `looks` list
  (`logic.LOOK_FIELDS`: glyph, glyphs, sprite, sprites, sprite_variants,
  color, ascii_color, legend; each entry with an optional `condition`) on
  a unit (its var), tile data and a tile template's data, a zone and a
  zone definition (own first). Per field the first entry whose condition
  holds and sets it decides (user call), as a look source before the
  thing's own fields (`unit_looks` / `tile_looks` / `zone_looks` ->
  `Match.look_overlay`); for units after a status look, and under a
  disguise fooling the view only the disguise's own `looks`. A condition
  is true / false, or an expression (self = the unit; tile_x / tile_y /
  tile_map or zone_name / zone_map bound; `data` = the thing's data, its
  template's / definition's under it, a unit's vars, read by attribute,
  `LookData`); `data.<path> <op> <literal>` (`look_data_test`) and
  `entity[self].<var> <op> <number>` (`_simple_var_test`) skip the formula
  engine. A render runs under `Match.looks_pass(viewport, mp)`
  (`_looks_memo`, runtime, rollback-preserved): each thing read once,
  nothing outside the window, only tiles whose data or template holds
  `looks`, and at most the owner limit `look_condition_reads` (2000)
  formula conditions; past it the rest keep their base look and the
  render ends with `LOOKS_OVER_NOTE` (a scene's `notes`). Edited with
  `!ent looks`, `!tile looks`, `!tile def looks`, `!zone looks`, `!zone
  def looks` (`check_looks`, conditions validated; the JSON list is a raw
  tail, `_RAW_LOOKS_TAIL`).

### 7.16 Matches, history and the table

- **Matches:** `!match new/use/list/info/bind/unbind/channels/rename/delete/
  clone/fog/pause/resume/var/win/outcome/hosts`. `!match clone <new_id>`
  copies everything but bindings, cameras, pending requests and history; the
  cloner owns the copy, co-hosts and access overrides carry, and when a
  co-host clones the original owner becomes a co-host. Ids follow `ID_RE`
  (the id characters, at most the `name_length_limit` rule's length,
  default 40, owner ceiling 100; user call, 1487): `NAME_LENGTH_LIMIT`
  holds the channel's value for the command (`_name_limit_for` in
  `_run_top`), a load reads up to the ceiling (`Storage.load_server`),
  and a name that exists (a template, prefab or folder named in a lookup,
  `check_id(known=)`, `known_library_name`) resolves whatever the rule
  says now; unit ids are held to it only when chosen (`id=`, a clone's
  base); refusals name the rule (`name_limit_text`).
  An id that becomes a file or folder name (match, template, save, server
  key) also passes `logic.is_file_id`, which refuses Windows device names
  (`CON`, `NUL`, `COM1`, ...) the bot could not write on Windows; a match
  id differing from an existing one only by case is refused
  (`_check_match_id_case`: one file on Windows / macOS).
- **Match trash** (#440, 1341): `!match remove <id>` first refuses with
  what goes (`_match_delete_preview`: units, maps, undo snapshots, journal
  entries, bound channels; a ❌, so a strict batch stops), `confirm`
  deletes. The match is kept 24 h with its undo history
  (`to_dict(include_history=True)`) and journal: a file in the server's
  trash under `deleted_matches/` (`_match_trash_keep`, the rerun trash's
  pattern; `!server wipe undo` ignores it), in memory with persistence
  off. `!match trash` (a player read) lists them newest first, numbering
  copies of one id; kept copies (deleted and rerun matches) count toward
  the server's own limit (`Storage.kept_usage`, user call X30): a commit or
  a template save needing room cuts the oldest first (`_room_by_kept`),
  `!server storage` lists them, and a copy that can't fit isn't kept
  (1403); `!match restore <id> [n]` (its owner or an
  administrator) brings one back unbound (user call), refused while an id
  is taken or its system is gone. Kept copies (deleted and rerun matches)
  go through `Storage.keep_trash_copy`: compact JSON, counted in the
  trash's usage at once, no copy past the global limit (a note says so),
  and `purge_trash` walks `deleted_matches/` and `reruns/` (X30). A copy
  read back (`!match restore`, `!match rerun undo`) goes only once the match
  it gave is saved, one made by a deletion or rerun that was rolled back goes
  too (`_kept_copy`, `_settle_kept_copies`, `Storage.drop_kept_copy`): under
  `!dry` or a failed strict batch the only copy was lost (1627).
- **Systems and rules:** a `GameSystem` holds rule overrides, tile
  templates, functions, aliases, default vars / passives / clamps. A match
  copies its system's rules into `match.rules` at creation and on every
  `refresh_match_rules` (any `!system set` / `!system access`, which also
  refreshes the matches of every system inheriting from it); per-match
  settings that must survive a refresh live in their own fields
  (`access_overrides`, `render_mode`, `map_coords`, ...; per-map
  settings are map vars, §7.8). Rules are left out of match files on
  disk and rebuilt from the system on load / restore.
- **System inheritance** (user design: live link, everything inherited,
  per-entry merge, refuse deleting a parent, multi-level, hiding allowed):
  `GameSystem.parent` names the system it inherits from; its `settings` and
  libraries hold only its OWN layer. `MatchManager.system_chain` (root
  first), `system_value(s, key)` (nearest own value up the chain, else the
  registry default; the MERGE_RULES — command_access, default_entity_vars,
  event_log_format by key, default_clamps by path, default_entity_passives
  by id — merge every layer over the parent's instead, a root's own value
  replacing the default as before), `system_value_source`,
  `system_library(s, kind)` (each of `SYSTEM_LIBRARIES`,
  copied into a NEW match at creation as before). Editors write an
  effective value back through `system_rule_write` /
  `system_library_write`, which store only the entries that differ from the
  inherited ones plus `GameSystem.removed` for inherited entries taken
  away (an entry equal to the inherited one isn't stored, so a later parent
  edit still reaches it; a plain rule set on a child is stored even when
  equal, pinning it — user call: a child system is a list of changes to
  its parent, so a rule the GM set deliberately stays set, while partial
  templates aim at consistency with their base). Commands: `!system new <name> [parent=]`, `!system
  parent <name> <sys|none>` (none writes the inherited values into its own
  layer; a loop and a chain past the owner limit `system_chain_depth`
  (`logic.OWNER_LIMITS`, set with `!owner ceiling`, default 8) are refused),
  `!system unset <name> <rule|rule:entry|library:name>`, `!system info`
  grouping each rule under its source, `!system list` naming parents.
  Deleting a system others inherit from is refused. A var-name rule renamed
  on a parent moves the units of every inheriting system's matches and
  renames their clamps / default vars (`_inheritors`); a child's own engine
  formula equal to its parent's after a rename is dropped (753-756). A
  library entry renamed on a parent (`!system status|zone|tile|func|table|
  macro|alias|selector rename`) is followed by every system inheriting
  from it (#555, `MatchManager.follow_library_rename`, `_child_renames`,
  1517): a hide of the old name hides the new one, the child's own
  override moves to the new name, and a child already holding its own
  entry under the new name keeps both (the reply says so); one `!system
  undo` step with the rename. The rename also follows into the system's
  other libraries (a zone definition's grants, another status's `removes`,
  `expires_into`, ...: `MatchManager.system_rename_refs`, for each
  inheriting system too; 1555).
- **System libraries** (`SYSTEM_LIBRARIES`: aliases, tile templates, named
  selectors (#151),
  formula functions, status definitions, tables, macros, zone
  definitions, watchers, plus `tag_vocabulary`, `var_labels` and
  `var_schemas` (#192), read live and never copied into a match):
  `!system alias|tile|func|status|table|macro|zone <action> <system> ...` edit
  them with the grammar of `!alias` / `!tile def` / `!func` / `!status` /
  `!table` / `!macro` (action first, like alias), through the effective
  library (editing an inherited entry makes it the child's own whole
  entry; deleting one hides it). `!system status` / `!system zone` run the
  definition subcommands of `!status` / `!zone def` (`_status_def_sub` /
  `_zone_def_sub`, shared with the match command) on a scratch match
  holding the system's effective library (`_system_scratch`) and write it
  back. They reach NEW matches only
  (copied at creation, user call; a system macro has no author, so it runs
  as a host's: promoting a macro a player wrote needs `trust`, after a
  refusal naming the author and showing the body, 941); `!match sync <aliases|tiles|funcs|statuses|tables|macros|
  zones> [name] | all` copies the system's effective entries over a live match's
  (match-only entries kept, an undo step; a synced status definition
  re-caps live instances like `!status maxlevel`), and `!system <lib>
  promote <system> <name>` copies one from the channel's match into the
  system.
  Formulas a system stores (rules, tile hooks / block / opaque, function
  bodies, status ticks / hooks) go through `_system_formula_warning`: a
  disallowed construct is refused, a call to an unknown function is
  stored with a ⚠️ (a match may define it later; a promote counts only the
  system's library) (757-759, 896-899).
- **System defaults by name** (Y10, 1220): `!system defpassive|defvar
  [map|match]|clamp <action> <system> ...` run the handlers of
  `!defpassive` / `!defvar` / `!gclamp` (`_defpassive_on`, `_defvar_on`,
  `_gclamp_on`, routed by `_system_defaults`) on a named system, so a
  setup needs no match; a default passive may call the system's own
  `!func`s. Without a match the match forms refuse naming them
  (`_defaults_match`).
- **System files** (Y10, user design, 1223-1224): `!system export
  <system> <file> [chain=require|include|flatten] [templates=...]
  [prefabs=...] [full] [overwrite]` (`files` capability) writes
  `{"format": "fcs-system", "version": 1, "system", "chain", "requires",
  "systems": [root first], "templates": [{name, folder, data}],
  "prefabs": [...]}`, each system's settings as values only. chain:
  require (default; the file names the parent the import needs),
  include (the ancestors too), flatten (`_flat_system_dict`, what
  `!system parent <s> none` would leave). templates= / prefabs= none
  (default) / all / used (`_library_pick`: quoted names and `!template
  spawn|give` / `!prefab stamp` / `from=` words in the systems' strings,
  prefabs saved under them, then every partial they and the prefabs'
  units reference, `_with_partials`) / a name list; `full` = include +
  used + used; templates the caller can't read stay out. `!system import
  <file> [as=<name>] [mode=replace|merge]` (`systems` capability, plus
  `files`, and `templates` / `prefabs` when it carries them) checks
  every rule value as `!system set` would (`_checked_rule_value`; an
  unknown rule dropped with a note; a list / dict rule must hold that
  kind, each default passive and clamp is checked as `!defpassive add` /
  `!gclamp add` would store it and each event_log_format entry is text,
  S9), each parent present without a loop
  or a chain past the owner limit, and every template / prefab
  (`check_template` against the server's library plus the file's,
  `check_prefab`, the saver checks) and every library entry as its
  editor checks it (`_check_imported_libraries`: prefab's checkers for
  tile templates, functions (a body required, S9) and status / zone
  definitions, `check_table_text`, aliases starting with a real command, tags,
  watchers, var labels, steps; then every formula through
  `_system_formula_slots`, the slot list `!system lint` reads too, a call
  to an undefined function allowed; S8, 1244) before changing anything; then the
  systems go in through `_switch_systems` (all or nothing, every match
  re-applies its rules: units take the var names they give; size rule
  problems put it back), one `!system undo` step; then the templates
  (partials first) and prefabs through `_store_template` /
  `_store_prefab` (a name already here replaced in place, its old
  version in the trash), noted in the audit. merge (`_merged_system`):
  the file's rules and library entries win, the server's others stay, a
  hide the file's own entry undoes goes; replace: the file's system.
  `as=` renames the file's system only.
- **System tooling:** `!system rename` (`MatchManager.rename_system`: the
  matches on it, children's parent links, server / channel defaults follow,
  and the prefabs saved under it, `_prefabs_follow_system`; the undo step
  keeps the command's `renames`, so `!system undo` moves them back, and an
  import `as=` gives the file's prefabs the new name, 1662;
  `system_name` survives `_rollback_match` and `_restore_snapshot` keeps
  the live one, since undo snapshots still name the old system), `!system
  describe` (`GameSystem.description`, own, not inherited), `!system diff
  <a> <b>` (effective rules and library entries, with each rule's source;
  open to players), `!system lint <name>` (admin: every formula the system
  and its matches store — formula rules, default passives, library tile
  hooks / block / opaque / functions / status ticks and hooks, and per
  match its functions,
  passives, unit actions, watchers, status ticks, tile and zone hooks and
  conditions; an unknown function at system level is a ⚠️), `!help rule
  <rule>` (description, allowed values, default, value on this channel's
  match and in the system chain with its source), `!match sync ... diff`
  (what a sync would change) (760-762).
- **Match vars:** `!match var`, `match_var_get` / `match_var_set` /
  `match_var_del`; `default_match_vars` (MERGE rule, `!defvar match
  add|remove|list`, `logic.fill_default_vars`) fills a NEW match's missing
  vars (1177). **Groups:** `!ent group`, `group:<name>` selectors and
  group moves; `group_names()`. `teams()` lists the teams in play: living
  units' root teams in the order they first act, then teams only corpses
  or team data name, by name (#395, 1180).
- **Attribution:** each command snapshot records who ran it
  (`Snapshot.by`) and each event-log entry its command's author
  (`logic.COMMAND_USER`, set in `_run_top`); `command_attribution` (words
  history / log / diff) picks where it shows. `!log [n] type= who= round=
  by=` filters (n ≥ 1; an unknown type is refused) (771, 822).
- **Roster text:** `entity_line_format` (ends with `{statuses}` by
  default), `entity_info_format` (`{statuses}`, §7.4),
  `corpse_line_format`, `body_part_entity_line_suffix`,
  `mount_entity_line_suffix`, `show_corpses_in_entity_list`; `{placeholder}`
  templates over vars. Event log: `!log`, `event_log_*` rules, `log()`;
  part_destroyed, segment_severed, watcher_fired and winner_declared are
  recorded only when `event_log_events` lists them (1670).
- **Transfers and undo:** `!ent transfer` is one undo step per match: the
  source's command step and an `(arrival from <src>)` step on the
  destination; undoing either changes only its own match, and the
  transfer and both undos say so (`_TRANSFER_UNDO_NOTE`,
  `_is_transfer_label`) (824). `!ent copy|transfer ... map=<map>` names
  the destination's map (`MatchManager.copy_entity(dest_map=)`); an id
  the destination can't create (a legacy id) is remapped like a
  collision (`rider` -> `rider_2`, 874). The unit arrives facing as it
  stood (a spawn would turn it), without its unit history (1559). A batch, macro or `!run` file
  whose lines run on another match (`!match use` inside it) gives that
  match its own undo step, labelled with the command, and its watcher
  poll at the end of the command (`_OTHER_MATCH_PRE`, the pre-state taken
  before its first line, `_note_other_match` in `dispatch_no_snapshot`;
  S18, 1021).
- **Links and transfer_entity** (step 2d): `transfer_entity(eid, match,
  x=None, y=None, map=None)` (mutating; a coordinate works as x) moves a
  unit with its whole body into another match of the server, but only one
  that accepts the sender: a host of the DESTINATION runs `!match link
  <sender>` (`Match.links`, saved; `!match unlink`, `!match links`, which
  players may read; deleting a match removes it from every list, and an
  undo can't bring back a link to a deleted match), so a
  player's move onto a portal tile can send units without a host, and one
  table can't push units into another's match. The destination records
  its own `transfer_entity <eid> (arrival from <src>)` undo step; the
  sender's command step gets ` [transfer_entity]` (`MATCHES_SENT_UNITS`),
  so undoing either says it changes one side only. Inside an action the
  other matches are saved first (`logic.CROSS_MATCH_GUARD`, set by
  `run_action`), so a failed action restores the destination too. The
  command journals as state (`logic.JOURNAL_AS_STATE`); `!match link` and
  `!match remove` are journal state commands too (842-843). Each match has
  a `uid` (new for a clone, kept by a restore); a link stores the uid it
  was made to (`link_stamps`, `MatchManager.link_trusts`), so an undo or a
  replay can't extend trust to a later match under a freed id; `!match
  links` marks a stale link (854).
- **Bindings that follow their team** (#634, 1469): `!match bind
  pov=<team> follow=team|off|default` (the binding's `follow`) or the rule
  `binding_follows_team` (read on the binding's match). After each
  top-level command (`_follow_team_bindings`, after the command's journal
  entries and the server-wide record; the matches it moves a binding
  between leave `_journal_handled`, so the storage commit stores what
  moved as their state, `_journal_outside`), a following binding whose team (body teams) has no living unit
  left in its match, and living units in exactly one other match that
  links this one (`link_trusts`: its hosts' consent), is bound there with
  the same view and label, the channel's active match moves with it, and
  one line goes to the channel (posted there from another channel, R5).
  A team split across two matches stays; undo leaves it where it is.
- **Saves files** (`!store save`, `!history export`, `!match journal
  export`) refuse to replace an existing file unless `overwrite` is given
  (`_check_overwrite`; `overwrite` in the file name's place is refused)
  (824).
- **Whole-server saves:** `!store save/load <name>` (admin or a role with
  `files` for a save, `server` for a load; saves folder;
  load is all-or-nothing); `!history export/import` (a snapshot from another
  match restores only the board: the match keeps its id, name, hosts and
  system, and the units take its var names).
- **Serialization caches** (#197, 1079): `Match.to_dict` builds a state
  from cached pieces, shared (never changed in place, §5 "Aliasing"): each
  unit's `Entity.ser_dict` (rebuilt after `mark_changed`: any field set,
  `_set_path` / `_del_path`, `_emit_status_diff`, and the direct engine
  edits of vars, passives, clamps, statuses and `actions_seen`), each
  map's `ser_tiles` (per cell; `Map.tiles` is a `TileDict`, which records
  the cells set, replaced, removed or handed out by `setdefault`, and a
  write into a tile's dict calls `tile_touch`), `ser_corpses` (per corpse;
  `Map.corpses` is a `CorpseTable`; `corpse_changed`), `ser_zones`
  (per zone; `Map.zones` is a `ZoneTable`; `zone_touch` / `zone_changed`;
  every `!zone` command re-serializes the channel match's zones) and the
  row runs of fog memory, reveals and voids (`runs_changed`). A command
  that changed one unit serializes that unit, an unchanged piece compares
  by identity (`same_value`), and `logic.state_text` builds the save
  file's text and the journal hash's from each piece's cached text
  (`Entity._txt`, `Map._ptxt`), the same text `json.dumps` gives. `jcopy`
  is the copier for stored values (JSON shapes; anything else goes to
  `copy.deepcopy`). Measured on 1,000 units on a filled 150x150: `!eval 1`
  257 -> 10 ms, `!ent hp` 306 -> 18 ms.
- A snapshot names whose turn it holds: the unit, or the side / group under
  team and group turns (`Snapshot.side`, 1681).
- **Undo** (`match_history.py`): autosaves per round (`autosave_round_retention`),
  turn (`autosave_turn_retention_rounds`, under ATB `_turns`), command
  (`autosave_command_retention_turns` / `_max`), manual (`!history save`).
  `!undo turn|round|command [N] [confirm|preview]`, `!undo to round X`,
  `!history list/diff/restore/delete/export/import`; big undos ask for
  `confirm` past the `undo_confirmation_*` thresholds. A restore re-copies
  rules from the system, drops command snapshots past it, carries pending
  requests / held commands / `paused`, and handles channel bindings per
  `undo_channel_bindings_mode` (keep / revert / confirm, `bindings=`
  override). `!history diff <a> [<b>]` compares a snapshot with another, or with the
  board as it stands (`now`, the default; a manual save by its bare name;
  1727). The diff (`_format_snapshot_diff`) reports positions, vars,
  statuses, names, links, tiles, zones, groups, match vars, team data, the
  turn and "other changes" (a secret rule's value is `(hidden)` to
  non-hosts, `_diff_rule_text`). The RNG's seed and position are saved with
  the match but aren't undo state: an undo keeps rolling from the live
  position. A rollback (`!dry`, `!batch strict`, a failed action) rewinds
  the history to a mark taken before it (`MatchHistory.mark` / `rewind`):
  autosaves of turns that never happened go, autosaves pruned meanwhile
  come back (816). `!alias`, `!table`, `!turn next` (user call, 1743) and
  `!turn set` are undo steps. A command's snapshot stands before the turn
  and round autosaves the command itself makes (`begin_command` in
  `_run_body`; `record_turn` records it first, `settle_command` drops it
  when nothing changed, `_note_other_match` does the same for the other
  matches of a batch), so undoing the command takes them along and undoing
  to a turn's start keeps the `!turn next` before it; recorded last, an undo
  of `!turn set` kept the undone turn's autosave and the next `!undo turn 1`
  jumped forward (1744). A crash's rollback rewinds the history too. An
  action that was refused leaves its line in the event log and is no step
  (`_changed_for_undo`), nor does it spend a `once` access override
  (1684). Nor is a step: a channel binding while an undo keeps bindings, or a
  read that only handed out held reminders and private lines (1749).
  Storage (#197): a manual save and a chain's first autosave hold the
  full state; every other autosave a diff against the autosave before it
  by sequence (`state_diff`: top-level fields whole, units by id, maps by
  name, tiles by cell, zones by name, the event log as entries appended and
  trimmed, `"o"` the order of the units, or of a map's zones, when some
  came or went), a full one at
  least every `autosave_full_snapshot_interval` (100, owner ceiling 1000);
  a round autosave is a diff too unless `autosave_round_snapshot_mode` is
  `full` (user call: diff by default, round retention unlimited). A
  snapshot rebuilds its state through the chain (`Snapshot.state`, cached
  until the commit releases it). Pruning or cutting one in the middle
  merges its diff into the next (`MatchHistory._relink`,
  `compose_state_diffs`); a pruned full one that later diffs build on stays
  unlisted in `hidden_bases` until none does (so a prune at the head of a
  chain writes no new full state). A lost or unreadable file drops the
  snapshots building on it (`discard`). Files: `<seq>.json` holds the index
  entry plus `state` or `diff` (`base` = the sequence it builds on); the
  commit rewrites a snapshot whose `base` changed. Defaults kept: turns of
  the last 10 rounds (ATB: 60 turns), commands of the last 10 turns (at
  most 500). A board of 1,000 units on a filled 150x150 kept 70.7 MB of
  undo files over 6 rounds before diffs (1075-1078).
  A command undo's reply names the command by its round where the
  board's history is withheld from the channel (L49); `!history import`
  never replaces a save under a name it picked (`<name>-2`), and one
  named with `as` says it replaced the old one (1036); it takes the next
  sequence of the match's counter and is stored whole (W10, 1141: the
  export's own number replaced the match's snapshot of that number).
  `!history note <text|->` labels the newest snapshot (`Snapshot.note`,
  saved in the history index, one line of at most `HISTORY_NOTE_MAX`);
  `!history list` and the undo previews show it (1177). An `!undo turn
  N` / `round N` whose restore point equals the board now (the start of
  the turn under way, nothing changed since) says so and offers the step
  before, yes / no (`_undo_changes_nothing`, `_offer_further`; user
  design, T13, 1235): Discord asks with Yes / No buttons
  (`offer_confirm`, `_ConfirmView`: only the asker answers, Yes runs
  `!undo <kind> <N+1> confirm` as a typed command, refused once
  `turns_elapsed` differs from the `stamp` taken when it asked, since the
  count is relative to that turn, L58), the CLI and GUI ask
  inline (`prompt_choice`; yes restores N+1 in the same command), other
  surfaces name the command. A round's autosave is taken as its first
  turn begins (T12, user call): `_begin_turn` records it with the turn
  autosave of that moment (`record_turn(with_round=)`, the round's
  sequence first, so undoing to that turn keeps it), once per round per
  `Match.round_saved` (saved, undo state; a file without it reads its
  round number), so a restore shows that unit's turn under way and
  `!turn next` goes on to the next unit.
- **Team data:** `!team set/get/add/list/clear/passive`, `team_get/set/add`
  (`team_add` refuses a non-number; `!team clear <team> [path]` takes a
  dotted path and refuses a team with nothing to clear);
  a `modifiers` bundle applies to every member.
- **Dice and tables:** (#651: `0dN` rolls nothing, worth 0, in every form)
  one parser (`formula._parse_dice`: `_dice_terms`
  splits on + / - except after a comparison, `_DiceGroup` per group) behind
  rolling (`roll_detail`) and odds (`dice_distribution`). A group is `NdM`
  (`dF` Fate dice -1 / 0 / +1, `d%` a d100) with suffixes in any order:
  explode `!`, keep `kh<n>` / `kl<n>` (n ≥ 1), reroll `r<n>` / `r<op><n>`
  until it misses (several join; drawn straight from the faces left, so a
  d1000000 costs one draw) or `ro...` once (not both kinds), a success
  test `<op><n>` (the group is worth the dice meeting it, a flat modifier
  adds to the count; under it each roll of an exploding chain is a die)
  and after it `f<n>` failures taking one off each (#104, 1225). Refused:
  keep with a success test, exploding Fate dice, a reroll of every face, a
  repeated suffix. Only an exploding die's first face is rerolled. `!roll`,
  `!roll odds` (exact distributions; the target is a word of its own, `2d6
  >= 8` or `2d6 >=8`, a comparison joined to the dice counts successes,
  1226); `!roll none, none, crit` (a comma list picks one item,
  `item:weight` weighted, through `roll_table_pick`) and a leading `<n>x`
  repeating any roll, at most `roll_repeat_limit` (owner ceiling) (888);
  `roll_odds(spec, op, n, percent=False)` (a fraction) and
  `roll_mean(spec)` (#361, pure, no RNG); `dice_distribution` counts a
  group's faces and an exploding chain's entries before building them,
  and every odds call of one top-level command shares one budget
  (`formula.ODDS_BUDGET`, set in `_run_top`, `_ODDS_MAX_STEPS`; X28, 1242); `roll_table` (finite weights,
  keyed entries), `band` (ranges may be negative; an unreadable or
  backwards band is refused; success tiers compose from it, #105 struck,
  1227), `pick` / `shuffle`; `roll_dice(spec, all=False, label=None)`
  (the kept dice as a list, every die rolled with `all=True`, flat
  modifiers left out; `roll_detail(dice_out=)`) and `chance(percent)`
  (1172).
- **Named tables** (`Match.tables`, name -> text; `!table def | roll |
  odds | rank | list | show | remove | rename`, `!system table`): the text
  is the spec, optionally ending ` rank=a,b` (everything after the last
  ` rank=`, so a ranked entry may hold spaces, L57; the entries best first,
  `split_table_rank` / `table_text`; entries left out follow in the order
  written, the fallback when there is no rank, user call; `!table rank`
  writes it). An entry `@<table>` rolls that table when picked and
  `{<dice>}` in an entry's text is replaced by a roll (#459,
  `roll_named_table`); a table naming itself and dice that don't parse are
  refused at def (`check_table_text`, a missing sub-table a note), a
  longer loop stops at `table_nesting_limit` (8, ceiling) with a ⚠️ and
  keeps the picked entry. A roll's `remove=entry:n,...` / `add=` change
  weights for that roll (unknown entries refused), `best=<n>` /
  `worst=<n>` roll the top table n times and keep one by the rank (#253,
  `table_adjustments`, `adjusted_entries`, which sum repeated keys; a
  plain roll keeps the pairs as written, so seeded rolls stay as they
  were). `table_roll(name, n=None, remove=None, add=None, best=None,
  worst=None, path=False)` (path: the tables an `@` entry led to, then the
  final text), `!table roll <name> [n] [...]`, `!roll [<n>x] <table>
  [...]` (`_table_roll_opts`, `_table_roll_reply`; #610, 1190, 1228-1229).
  `!table odds <name> [...]` (a player read, #362, `table_odds_rows`):
  each entry's chance, a sub-table's entries under it with their overall
  chance (entries of one level naming the same sub-table one row, a path
  ending "(back to `t`)" at a table it already passed through, at most
  `table_odds_row_limit` rows, then a note; X27, 1241), best / worst from the rank (P(best = i) = W_i^n - W_(i+1)^n,
  W_i the chance of i or worse; 1230). All use
  `Match.formula_rng()`: a `logic.CountingRandom` seeded with the
  `random_seed` rule when set, else the match's own `rng_seed` (made at
  creation, fresh for a clone), counting the 32-bit words drawn
  (`rng_pos`, saved, so a reload resumes the sequence). The sequence runs
  in epochs of `RNG_EPOCH` words (epoch k re-seeds with `<seed>#<k>`), so
  `advance` reaches any position by skipping at most one epoch. `!match
  rng [set <seed> [<pos>]]` (seed `auto` = a fresh one; host only: the
  seed predicts every roll; not an undo step, and `!dry` refuses it);
  `!dry` restores the RNG it used (777, 804). `random_seed` is a SECRET
  rule (`SECRET_RULES`): its value is hidden from players in `!help rule`,
  `!system info` / `diff` and `rule_get` inside `$()` (805).
- **Server-wide undo and audit:** every typed command that changes
  `MatchManager.server_state()` (every system and the default-system
  pointers) is one step on the server's stack (`system_history`, the state
  before it plus each match's system then, owner limit
  `system_undo_steps`); `!system history [n]` / `!system undo [n]
  [preview|confirm]` (admin) put every system back and re-apply rules to
  every match, so units move back to the var names those rules give
  (refused whole under var_name_collision refuse, or while a match uses a
  system that didn't exist then; a match follows a system rename back by
  its recorded system). `!store load` / `!server wipe` replace the server
  and clear the stack. `!server audit [n]` (admin, owner limit
  `audit_log_entries`) lists who changed what server-wide: each such
  command's system diff (`_server_state_diff`) plus its `audit_note`s
  (files, templates, deleted matches) (774-776).
- **Journal `state` entries are diffs** (#197): `Journal.add_state` stores
  a match state as a diff (`match_history.state_diff`) against the newest
  segment's last stored state (`stored_state`: its start's, then each
  `state` entry's in turn; cached), whole only when the segment has none;
  a replay rebuilds each in turn (`journal.entry_state`), so a segment is
  read from its start.
- **Command journal** (`journal.py`, rule `command_journal_limit`, -1 =
  the owner's ceiling, 0 = off): per match, segments of a starting state
  (match state, its system chain, the server's templates) plus entries:
  `cmd` (a command that changed the match per the undo test, as typed —
  `$()` unevaluated — with author, channel, RNG [seed, before, after] and
  the state hash after it, watchers included; the reads in
  `_JOURNAL_READS` skip the journal's before-check; an `!approve`d / `!again`
  command is recorded as the command that ran, not the wrapper, via
  `_JOURNALED_IN`; interactive choice answers become `answer=` tokens; the
  author's admin / owner flags as `auth`, and a replay runs the entry with
  the lower of those and the replayer's; a failed strict batch takes the
  entries its undone lines wrote out again (`Journal.mark` / `rewind`, what
  the server keeps stays recorded, 1758); the prefab library reads it
  made as `prefabs`: `logic.prefab_read` / `prefab_read_names` record
  into `PREFAB_READS`, which `_run` keeps set through the watcher poll,
  each prefab and the name list stored once per segment and then by
  hash, a replay skipping a replayed `!prefab` library write (J15),
  `journal.prefab_reads`; a replay reads them through `PREFAB_REPLAY`,
  947),
  `state` (undo, history restore, `!run`, `!ent transfer`, `!match resume`,
  a command one of whose batch / macro / foreach lines or action `cmd()`
  lines is one of those or a `match use` / `match bind`
  (`_JOURNAL_STATE_LINES`, 1617; `_JOURNAL_AS_STATE`, set in
  `dispatch_no_snapshot`), a command that read one prefab twice and
  found it changed between, or a change made from a channel showing
  another match, found from the
  storage commit's `last_changed`), `systems` (the chain after a
  server-wide edit, when it differs from the last recorded, with the
  command's channel `ch` and `here`: whether that channel showed the
  match; a replay of a `here` entry runs the command's settling after
  the rules, `_replay_system_settle`: an unanswered window, end_turn() /
  side_auto_end, `_settle_after` judged against the state before the
  edit, the watcher poll, held deaths, with the dice where the entry's
  `rng` says they stood, 1609; pass 56: a side the edit passed
  was lost), `template`
  (every library save / rename / delete). `!history save / note / delete /
  import` are always journaled; a resume's entry holds the commands it ran
  (`held`), an `!approve ... always` its override (`override`), for a rerun
  (1611). A journal starts before a
  match's first command (`_journal_before`) or when the match is created;
  a full segment starts the next from the state then and the one before is
  dropped. `!match journal [n]` (host only), `!match journal export
  <file>` (admin) writes the bundle; `!match replay <file> [upto=N]
  [as=<id>] [verbose]` (admin) builds the systems (replacing same-named
  ones no match here uses), templates and match, then runs each entry as
  a top-level command (`_ReplayCtx`: the author's identity and channel, no
  prompts, replies collected, a fresh partial cache per entry) with the
  RNG restored, and reports the first
  entry whose state hash differs; the rebuilt match takes the recording as
  its journal (`_REPLAYING`) (778-780), a new uid while the recorded match
  is on the server too, and no link to a match this server lacks
  (`_drop_dead_links`, as after an undo or a restore). Under `as=<id>` the
  recording's own id in its `!match` commands means the new match (1612). A
  replay and a rerun put every other match and the channel pointers back
  (`_one_match_only`). Known limitation (user call,
  pass 56): the owner limits (`!owner ceiling`, bot-wide: watcher_unit_checks,
  status_layer_limit, selector_formula_checks, lifetime_formula_checks,
  aura_line_checks, ...) are no part of a journal, so a replay of a match
  whose play met a limit changed since, or one replayed on another bot,
  can stop matching where that limit cut the work.
- **`!match rerun [<id>]`** (W19, user design, 1276): a match rebuilt
  from the CURRENT system and templates (`!match new` from the journal's
  creation state: name, size, system, owner, co-hosts, dice seed, uid),
  then every journal entry run as its author in its channel with the RNG
  restored before it (the replay's `_ReplayCtx` and authority rule); a
  `state` entry runs as its command (an undo lands on the rebuilt history);
  systems / template entries skipped; commands naming another match
  (`_RERUN_OTHER_MATCH`) and lines that write a library, the systems or a
  file (`_rerun_refusal`, 1610) reported and skipped; the report lists
  entries that now refuse. Refused when the journal doesn't reach the
  creation (reason `created`, segment 1) or the match began holding
  anything (`_rerun_start_extras`). The pause, queue, bindings, cameras and
  focuses carry over (`_rerun_live`, 1611). The old
  match is replaced after the run and kept 24 h (`reruns/` in the server
  trash, memory without persistence): `!match rerun undo` restores its
  state and journal. The rerun is no undo step (`_RERUN_FRESH`).
  A var-name rule (VAR_NAME_RULES, MAP_VAR_NAME_RULES) whose value
  differs from the one the journal's starting system chain recorded is
  named in a ⚠️ (`_rerun_var_name_changes`, 1402).
  `_rerun_handover`: the new history numbers on from the old sequence and
  the journal files are rewritten (a reused sequence or segment number
  read or appended to the old match's files).
- **Formula reference:** `formula.function_reference()` (built once from a
  throwaway match's namespace) gives every function's signature (the call
  forms its docstring opens with, `_doc_call_forms`, else the code's
  parameters), docstring and kind (reads / changes the match, pure; loopable; allowed in `$()`).
  `!help function <name>` shows one (a close-name suggestion when unknown;
  a match `!func` shows its parameters and body), `!help functions
  [reads|changes|pure|loopable]` lists them, `!help find` searches them, and
  Tab completes the names (`function` slot) (889, 901). The functions an
  action's programs alone have are in it with kind `action`
  (`_ACTION_BUILTIN_DOCS`, which must name every `_ACTION_BUILTINS` entry).
- **Crash log** (`logic.CrashLog`, `Workspaces.crashes`, bot-wide, saved in
  `data/errors.json` by `Storage.attach_crash_log`; memory only with match
  persistence off): an exception a command handler didn't expect, a passive,
  tile / zone hook or status tick that CRASHED, and a failed disk save each
  record an entry (`crash_ref` / `CrashLog.record`: time, server, match,
  user, the command as typed from the `CRASH_CONTEXT` `_run_top` sets, the
  traceback with file names only, absolute paths in the message cut to
  `…/<last part>`) and the reply names it (`💥 Unexpected
  error (ref N)`, `CRASHED (ref N)`). Refs count bot-wide past the owner
  limit `error_log_entries` (200); one server keeps at most
  `error_log_server_entries` (50) of them; a disk that keeps failing is
  one entry counting its repeats until a save works
  (`mgr._save_failure_ref`); a bad `next_ref` counts on from the highest
  kept ref. A crash rolls back the channel's match (its rules re-applied
  from its system as it stands) and the reply names what stays: other
  matches the command reached and server-wide edits (W9, 989); a request
  the command approved goes back in the queue, and with command
  autosaves and the journal both off the reply says the changes stay
  (1004). `!owner
  errors [n] | show <ref> | clear`
  (every server), `!server errors [n] | show <ref>` (admin, own server). `!as
  crash [text]` (CLI / harness) raises one on purpose (890).
- **Time values** (#636, 1462): the rule `time_units` (`d:1440,h:60,m:1`,
  `logic.parse_time_units`: letters, whole sizes, a size-1 base) behind
  `split_units(n)`, `format_duration(n)` (a negative with a leading `-`)
  and `parse_duration(text)` (`'1d 8h 30m'`, negatives refused); `slice`
  takes text.
- **Defaults on reads** (#652, 1460): `zone_get` / `tile_get` /
  `status_get` take a default for a missing path (and a missing status);
  a missing zone or unit is still refused.
- **Other:** `!help find <words>` (commands, subcommands, rules and formula functions),
  `!whoami`, `!log` (event log rules), `!state`, `!list`, `!dist`, string
  helpers (`upper` ... `fmt`, a safe field parser; `plural(n, word,
  plural=None)`, `ordinal(n)`, `list_text(items, word='and')`, #460,
  1182), list helpers (`sum`,
  `sorted`, `any`, `all`, `count`), `lowest_var` / `highest_var`.

### 7.17 Entity templates

- **What:** a server library (`MatchManager.templates`,
  `data/<server>/templates/<name>.json`) of units saved without identity
  (`Match.capture_template`): name, vars incl. current hp, statuses,
  passives, clamps, facing, the part subtree, the var names it was saved
  with (`var_names`: a spawn under other names renames). No id / x / y / links; part
  ids, `part_of` and `__follows` relative to `TEMPLATE_ROOT` (`@root_head`);
  part positions and snake trail vars as anchor offsets. `check_template`
  validates every write and load (vitals, reserved names, facing, status
  numbers, part links, passives with a hook `when` and a `formula`, clamps;
  a passive's id / a clamp's path default to its key); a summon-style
  `{role: part}` dict is accepted, each a direct part named
  `<unit>_<role>` at its x / y offset like a listed one.
- **Name = id prefix** (user call, "for now"): template `guardsman` spawns
  `guardsman`, `guardsman2`, ... with parts `guardsman2_head` (`mk2`,
  `mk2_2`, ... for a name ending in a digit, §7.1). A chosen
  id (W24, 1319): `!template spawn ... id=<id>`, `summon_template(...,
  id=)` / `summon_template_near(..., id=)` (`summon_entity(exact_id=)`,
  `logic.checked_new_unit_id`: an id word, not reserved, not taken by a
  unit or a corpse; refused beside `count=`); its parts' ids follow it.
- **Spawn** (`Match.spawn_template`): summon_entity, saved facing restored,
  parts through `_apply_statblock_parts` (which also keeps each part's
  stored facing), then the carried maps (`maps`, #509: the unit's id is
  picked first so their names and limits are settled before anything
  spawns, §7.8); all-or-nothing.
- **Commands:** `!template save <unit> [name]` (host of the channel's match
  or admin; needs an identity), `spawn <name> <x> <y> [near=]`, `list`,
  `show <name> [path] [compact] [part=]`, `import <name> <json>` (create or
  replace — the text-editor route), `set` / `unset <name> <path> [part=]`
  (fields name / vars / status / passives / clamps / facing), `part remove`,
  `rename`, `copy`, `delete`, `trash [name]`, `restore <name> [n]`. Changing
  or deleting a template needs its saver (`saved_by`) or an admin; an
  admin's edit keeps the saver; a copy is the copier's. Reads are open to
  everyone (user call), through private vars (user call, 1024-1025): the
  template reader (`_template_reader`: the channel match's VAR_READER,
  else non-host unless an admin) reads `show` / `diff` / `list` / `trash`
  and `template_data` in `$()` (the view's `Match._view_reader`) without
  the private vars of the channel's rules and the template's own lists
  (`logic.reader_template`, the derived size pair too), and a non-host's
  `show` / `diff` open with a note saying so. A host in a team-view
  channel gets a note on every template read there (`_template_read_note`:
  list, show, diff, tags, trash, and a missing template's refusal, whether
  or not it exists, so it is no oracle); it clears the cooldown
  reminder's mark for that command. `!template private <name>
  [on|off|hosts|creator]` (saver / admin; the `private` key,
  `TEMPLATE_PRIVATE_KEY`: true = hosts level, `"creator"`; library
  metadata kept at its level by a re-save and an import, stripped at
  spawn) makes a template private. Who reads one is the command's
  `logic.TemplateViewer` (`_template_viewer`; None = an administrator
  outside a team view, reads all; `logic.template_hidden`): hosts level,
  whoever `_template_reader` reads everything for (a host or a
  `templates` / `gm` holder outside a team view); creator level (user
  call, 1034), only its saver and administrators, outside a team view
  (other hosts and the `templates` / `gm` roles don't, and their edits
  and restores answer as for a missing template). What those others may
  do with one by name is the rule `creator_template_use` (user call,
  V20; `_usable_template`, the reference check in `_store_template`):
  `none` (default), spawn / give / copy / a new reference answer as for
  a missing template; `use`, they spawn, give and reference it without
  reading it, and a copy is refused. A mutating `!eval` runs with the
  command's viewer (`match._view_templates`), so `summon_template*` and
  `give_template` follow the rule there too (V22, 1034). Formulas the
  engine runs (action bodies, passives, hooks, watchers) read and use the
  whole library, units another host builds from one under `use` show its
  vars to that host, and a public template the creator built on a
  creator-level partial expands it for anyone who spawns it (user calls,
  in the rule's description). To anyone else it
  reads as missing in list / show / diff / tags / trash, template_names /
  has_template / template_data and Tab (`_readable_template`,
  `completion._readable_template_names`), and in the edits and restore
  (`_require_saver` answers as for a missing one unless, at hosts level,
  the caller is its saver or may edit it). The dispatcher sets
  `logic.TEMPLATE_VIEWER` beside VAR_READER; `Match.private_view` records
  it as `_view_templates`, which the formula library reads use (the
  engine's own formulas read everything). A reference to it from a
  public template reads, for such a reader, as `(private)`
  (`logic.mask_private_refs`, `PRIVATE_REF_TEXT`: raw JSON, summaries,
  `template_of`) and resolves to nothing (`logic.private_templates_hidden
  (viewer)`: `Match._template_library` / `partial_data` give its data as
  empty, pins unread, with a fresh partial cache; around list / show /
  diff / tags and `template_data`) (V19, 1030). A JSON import over a
  private template keeps its level unless the JSON says `"private"`.
  The hidden set and the reader's library view are built once per
  command and viewer, in the command's partial cache, which every
  library write clears (X23: a scan per partial resolution made a
  player's `!template list` quadratic, 13 s at 4,000 templates). Writing
  onto the name of a template the caller can't read (import, copy, save,
  rename) answers "The name is taken" (V20).
- **Notes** (Y10, 1222): `template_notes` (`logic.TEMPLATE_NOTES_KEY`,
  text up to `TEMPLATE_NOTES_MAX`, `checked_template_notes`) on an entity
  or partial template, library metadata in `_TEMPLATE_LIBRARY_KEYS` (never
  copied into a unit), kept by a re-save and an import without the
  field; `!template notes <name> [<text ...> | -]` (a library edit),
  printed by `show` above the JSON and by `list` (first line, cut at
  `_NOTE_LIST_CHARS`). Everyone reading the template reads its notes.
- **Storage:** written when saved, outside commit / rollback / undo, loaded
  at start even with match persistence off. Every replace or delete keeps the
  old version in `templates/.trash/` for 24 h, counted toward the server
  limit and cut first when room is needed (`write_template` makes room
  BEFORE moving anything; a forced partial rename / delete that rewrites
  several dependents reserves room for all of them first,
  `_reserve_template_room`, so it is refused whole or done whole).
  `!server wipe all` trashes templates and prefabs.
- **Folders** (user design, 1202-1204): both libraries (templates,
  prefabs) keep their entries in folders, organization only: a name
  is unique across a library's folders (user call), so references,
  spawns, stamps, formulas and journals name an entry alone. A folder
  is up to `LIBRARY_FOLDER_DEPTH` (4) lower-case id words joined by `/`
  (`logic.check_library_folder`; `/` or `-` = the top level). The
  layout is `MatchManager.library_folders` (lib -> name -> folder, top
  level unrecorded) and `library_dirs` (every folder, empty ones
  included), mirrored on disk by storage.py (`template_file(mgr, name,
  lib, folder)`, `folder_dir`; its methods change the disk only and the
  callers keep the records: `lib_set_folder`, `_lib_renamed`,
  `_lib_removed`). `folder=` on save / import (a word before the JSON,
  `_import_folder`) / copy (default the source's folder; a copy over
  an existing entry stays where it is, `_copy_folder`); writing a name
  into another folder than the one it lives in is refused
  (`_lib_place`; "The name is taken" when the caller can't read it);
  a save without `folder=` replaces it in place. `move <name>
  <folder>` (its saver / the capability), `folders [<folder>]` (a
  player read: counts with and without subfolders), `folder
  new|remove|rename` (`_library_folder_sub`, shared by `!template` and
  `!prefab`; delete only an empty folder, rename moves everything inside
  and needs the right to move each). `list folder=<f>` keeps a folder and
  its subfolders, rows grouped under folder headings (`_lib_grouped`).
  A folder holding only templates the caller can't read is left out of
  `folders`, refused by `list folder=` and Tab like a missing one
  (`_lib_folder_known`). The trash mirrors the folders
  (`.trash/<folder>/<stamp>-<name>.json`, `trash_folder`): a restore puts
  a version back where the entry is, else where it was. Rule
  `delete_empty_library_folders` (default off, user call): on, a folder
  emptied by a delete, move, rename or a subfolder's delete goes with its
  emptied parents (`_lib_prune`; a directory holding an operator's own
  file stays). Load (`Storage._scan_library`) walks the folders: a
  directory whose name the library can't use is skipped with a note (its
  files stay on disk, unloaded); a name found in two folders loads from
  the copy changed last and the others move to corrupt/ with a note and
  an error-log entry (`_record_load_problem`, user call). Prefabs lived
  in templates/prefabs/ before: a server without prefabs/ gets the files
  there that read as prefabs moved over before the templates load
  (`_migrate_prefabs`).
- **Raw JSON tail:** `split_command_line` / `split_command_args` keep
  `template import <name> <rest>` whole (```json fence or single quotes
  dropped) on every surface; a multi-line import is one command on Discord,
  in the GUI (non-`!` lines after a `!template import` line join it, blank
  lines skipped) and in the CLI (`_read_continuation`: `...` lines until
  the JSON's brackets or ``` fence close, or a blank line; recalled as one
  history line).
  The same splitter runs on every line inside `!batch` / `!foreach` (cut at
  a `;` standing alone or ending a word, outside quotes, `_split_semicolons`;
  1679), macro run lines,
  action `cmd()` and alias expansions, so an import's JSON survives them,
  and a one-line `!batch` / `!dry` / `!simulate` keeps it too (1556); a
  `!run` file continues an import over the next lines while its JSON is open
  (`import_unfinished`, shared with the CLI). Discord groups a message's
  lines like the GUI (`vtt_commands.message_commands`), so an import
  anywhere in a pasted batch keeps its JSON lines.
- **Spawn args and code** (#627, 1320-1322): an entity template's
  library metadata `args` (as a partial's give args; no arg may take
  `!template spawn`'s own words, `logic.TEMPLATE_SPAWN_WORDS`) and
  `on_spawn` (a program, `_check_template_code`, shared with on_give;
  `_check_template_spawn`), both in `_TEMPLATE_LIBRARY_KEYS`, so no
  unit holds them; kept by a re-save over the template. `!template spawn
  ... [key=value ...]` (words other than near / count / map / id) and
  `summon_template*(..., args=)` go through `action.template_spawn`: the
  args checked first (`template_args_filled`, shared with the give),
  then `place()` spawns (one unit, or `_spawn_many`'s count), then each
  new unit runs on_spawn through `run_action` (self = the unit, `args`,
  `template_name`; finish=False, skip_checks, quiet_fail); a fail() or
  an error rolls the whole spawn back (`_rollback_match` + history
  rewind), and the lines its spawn hooks surfaced go with it, as do
  those of a `count=` placement that doesn't fit (`_surface_mark` /
  `_take_surfaced`, L60, 1323). The formula returns None on a fail() and surfaces `❌ spawn
  ...`. A transform, prefab stamp or part runs no code. `!template arg`
  edits either kind's args, `!template on_spawn` the code; lint reads
  it; Tab offers a template's declared args after `!template spawn|give
  <name>`. A per-level creature is one template: a `level` arg and
  on_spawn code writing the stats from it (#251 composed, 1525); a unit
  passes to another server as `!template show` JSON taken by `!template
  import` there (#129 composed, 1526).
- **Layers at a spawn** (#673, 1657): `layers=elite,burning` lays partials
  on the whole unit (§7.18 "Layers").
- **Spawn overrides** (#274, user picks, 1521-1522): `!template spawn
  ... set.<path>=<value>` (a dot, so no arg name clashes; `$()` read,
  `_parse_scalar` values) and `set=` on summon_template /
  summon_template_near / summon_template_in: `Match.apply_spawn_overrides`
  on summon_entity's probe, after `sync_var_names` (paths are in the
  match's var names) and before the placement search (a footprint
  override is placed as such), so no var hook fires and
  on_entity_spawned, the death check, turn order and spawn facing read
  the overridden values; `set.name` is the display name, `set.facing` the
  unit's facing (1767). Each path gets
  write_var's path checks (reserved paths, partial markers, nesting
  under a vital / team / size number, the derived size vars, tags,
  glyphs, sprite effects, held passives), the whole vars the spawn's own
  (vitals, team, var schemas); `track_template_change` records a path
  under a partial's marker, so a save keeps it. Every copy of count=,
  the root unit only.
- **Spawns in a zone** (#502, 1523-1524): `!template spawn <name>
  in=<zone> [fit=body|anchor] [count=]` (x and y left out; near=
  refused, map= only the zone's map; Tab offers the view's zones, and
  `in=` / `fit=` only while no cell is typed, `set.` for the overrides) and
  `summon_template_in(name, zone, count=1, fit='body', args=, set=,
  id=)` (the list of ids): `Match.zone_spawn_picker` gives
  summon_entity a `pick` choosing a random anchor (match RNG) among
  `free_anchors_in_area` of the zone's cells (an aura's too) for the
  unit about to spawn, its located parts tested at their offsets
  (`SPAWN_BODY_PARTS`, `_body_parts_fit(blocks=)`, block tests only
  under spawn_block_mode refuse / nearest; `fit` holds the unit's own
  body); all or nothing through `_spawn_many` ("Only n of
  m ... fit in zone"). `in` / `fit` joined TEMPLATE_SPAWN_WORDS; an
  older file declaring an arg of such a name loads with it moved to
  `<name>_old` (`legacy_template_fixes`).
- **Formulas:** `summon_template` / `summon_template_near` /
  `summon_template_in` (mutating),
  `has_template` / `template_names` / `template_data(name, path='')`
  (read-only; the template resolved through `Match.expand_template`, the
  same expansion `show ... expanded` prints), via `CURRENT_WORKSPACE`
  (718-726, 764).
- **Definitions it brings** (#676, user design, 1652-1654): library
  metadata `definitions` (`TEMPLATE_DEFINITIONS_KEY`, the shape and the
  checks of a prefab's: `prefab.check_definitions`), set by `!template
  save ... definitions=<used|all|none>`, else the rule
  `template_save_definitions` (used; as a prefab, what the match's system
  lacks or holds differently). A partial carries its own, and whatever is
  built on it brings them (`Match.carried_definitions`, the outer copy
  winning a name). A spawn, a give (with or without on_give), a resync and
  a formula's summon add the missing ones to the match
  (`bring_definitions`; a refused give takes them away again,
  `drop_definitions`); one the match holds differently stays the match's,
  with one ⚠️ per match and template while the bot runs. Both lines are
  private lines (`brought_lines`: a host outside a team view). The copies
  are from the save: `!template definitions <name> [refresh [used|all] |
  clear]` lists them compared with the channel's match (a player read;
  private templates left out), takes them again (a definition this match
  lacks keeps the carried copy) or drops them; an import without the
  field drops them. The formula index reads them (`definition_slots`), and
  a rename with `templates=yes` moves the entry with what names it.
- **Tooling:** `!template list [kind=] [by=] [has=<path>] [prefix]` (has=:
  the expanded vars, a partial's data, hold the path as the reader reads
  them, `_template_has_path`, #456, 1194); `!template diff
  <name> <other | unit=<id>>` (leaf paths of the expanded forms, parts
  compared by their relative id; the unit form is host-only, as it shows
  all its vars); `!template spawn ... count=N` (N copies on the free cells
  nearest the target that fit their bodies, within `near=` if given, all or
  nothing: `_spawn_many`) (763-764).

### 7.18 Partial templates

Reusable var subtrees (an `axe_common` item, an `orc_base` statblock) in the
same library and namespace as entity templates: `{"kind": "partial",
"data": {...}}`; same permissions and version trash (727-734).
- **Two forms** (documented at `TEMPLATE_MARKER` in logic.py). FILE form, in
  templates: `{"__template": "axe_common", "damage": 8, "__removed":
  ["flavor"]}`: the partial's name, the changed values as plain keys (nested
  plain dicts merge key by key, into a missing key too; anything else,
  lists included, replaces) and deleted paths as tombstones. Removals apply
  FIRST, so a path both removed and set is replaced whole (how a dict the
  unit wrote itself is saved). LIVE form, on units: the full data plus
  `"__template": {"name", "overrides", "removed"}`. A partial may reference
  another (`axe_common` extends `weapon_base`); an entity template's `vars`
  may (`vars.__template` = whole-unit inheritance), and so may its parts'
  vars. A partial records the var names its data was written in
  (`var_names`, at save and import); used as a unit's whole vars its
  top-level keys move to the unit's names (`Match._rename_root_partial`,
  in materialization and `_container_base` at the root; user call, S9,
  742). A partial built on another is resolved in its own names: the
  inner layer moves from the inner partial's `var_names` to the outer's
  before the outer layer goes on (`_resolve`), a pin keeps the names its
  data was written in (`partial_var_names`), a force delete writes a
  dependent whose whole vars referenced the partial in the dependent's
  names, and a move onto a name the data already holds follows
  `var_name_collision` (S9+, 990). Refs must name partials; self-references and cycles are refused at
  save / import (`check_template_refs`); resolution charges
  `partial_template_depth_limit` and `partial_template_size_limit` (a node
  budget per materialization, owner ceiling: nested references multiply).
- **Inherited containers:** a container that comes WITH a partial (orc_base's
  axe) has `"inherited": true` and starts with empty lists; its base is what
  the enclosing partial holds there (`Match._container_base`), so the
  partial's own values (orc_base setting the axe's damage) are base, and an
  edit of orc_base reaches the unit on resync / save. One copied out of its
  context (var_copy, looting, a detached parent) is re-measured by value
  against its own partial (`rebase_written` in write_var, `_rebase`).
- **Materialized, never linked:** spawn / summon / apply_statblock turn file
  refs into live data (`Match.template_materialize`; `resolve_partial`
  cached per command in `PARTIAL_CACHE`, keyed by server, match, pinning and
  name; any template command and any undo clears it). Library edits reach a
  unit only through `!template resync` (or a save and respawn).
- **Tracking** (`Match.track_template_change`, called by write_var /
  remove_var): the path goes into the NEAREST marker above it (a delete
  into `removed`); a value equal to the container's base at that moment
  takes it off ("back to the norm"), as does restoring a removed key; a
  listed parent leaves only when its whole subtree matches; a container the
  base lacks that a delete leaves behind is recorded. Engine writes through
  write_var (hp, ATB) count; engine-kept vars set directly
  (`_ENGINE_STATE_VARS`: snake links, located / region parts, the
  destroyed latch) are written by every save and kept by a whole-vars
  resync, as are vitals and default vars. `__template` / `__removed` are
  reserved var names; values bound for vars can't hold a FILE-form ref or a
  malformed marker (`check_live_markers`).
- **Saving** (`capture_template` / `capture_partial` → `template_file_form`
  → `_dematerialize`): from the markers alone, so a save means the same
  whatever the library later holds: the recorded paths with the current
  values, the recorded removals, and each inherited container's own
  deviations as plain keys; a container whose partial is gone is written in
  full without the ref, with a ⚠️ note. Storing a template (save / import /
  copy / restore / set) expands it under the size limit and checks the
  expanded result (a reserved var reached through a partial is refused
  then, not at spawn); an entity template can't replace a partial other
  templates reference.
- **Commands:** `!template save <unit> [name] path=<var.path>` (`.` = all
  vars) saves a partial; `give <partial> <unit> <path>`; `show ... expanded`
  (resolved against the library, pins ignored, nothing pinned); `resync
  <unit> [path]` (all or nothing, tracking off while it writes; an
  inherited container rebuilds from its enclosing partial; no path = the
  vars root or each outermost marked container); `detach <unit> [path]`
  (plain data, recorded in the enclosing marker so a save keeps it);
  `refs <unit>` (host-only like `!ent dump`). `delete` / `rename` of a
  referenced partial need `force` and an administrator: rename rewrites
  the refs in dependent templates (live markers keep the old name until
  resynced or saved; a rename that would close a cycle is refused before
  anything moves); delete writes the partial's own layer into each
  dependent (keeping a ref it holds itself), or the resolved data when the
  two layers don't combine ("Change words" below). Formulas:
  `give_template(eid, path, name)` (mutating), `template_of(eid, path='')`
  (read-only); `var_keys` hides `__` keys, `!ent dump` shows them.
- **Layers** (#673, user design, 1655-1661; the forms at `TEMPLATE_MARKER`
  in logic.py): several partials on one container (`sword` + `flaming`), in
  the order added, a later one on top. FILE form `"__template": ["sword",
  {"damage": 7}, "flaming"]`: the base, then layers; a dict is a layer
  written out (the container's own changes made before the next named layer
  went on, `__removed` included). LIVE form: the marker's `layers`, the same
  list without the base; an inherited container's starts with the
  `base_layers` it came with, and a save writes the unit's own ones beside
  its changes as `__template_layers` (also allowed on a partial's whole data:
  layers under its own values). `!template give <partial> <unit> [path] add`
  / `give_template(..., add=True)` (`Match.add_layer`) lays one on the
  container as it stands: the unit's own changes the layer touches move
  under it (`_split_changes`), the rest stay on top. `!template take <unit>
  <path> <partial>` / `take_template(eid, path, name)` (`take_layer`) takes
  the topmost one of that name off and puts back what the rebuilt container
  holds at the paths it touched (`_copy_path`), so library edits elsewhere
  wait for a resync; the base stays. A partial's `max_layers` (metadata,
  default 1, `!template max_layers`) bounds how often one container takes
  it. A container not built from a partial takes the values for good, with
  an ℹ️ (user call). Whole units take layers only at a spawn (`layers=a,b`
  on `!template spawn`, `layers=` on the summon_template functions,
  `Match.layered_template`), under what `set.` writes. A layer whose
  `on_give` code runs reads `template_add` and passes it on
  (`give_template(self, template_path, template_name, add=template_add)`),
  so an affix refuses what it doesn't fit with fail(). Reads:
  `template_layers(eid, path)`; `refs`, `usedby`, `refs all` and `resync`
  count every named layer.
- **Change words** (#673, user design): a value in a partial's data (or in a
  layer, or beside a `__template`) that says how to change the one below it:
  `{"__add": n}`, `{"__mul": f}` (a whole number stays whole, rounded down;
  an added fraction is kept), `{"__append": x}` / `{"__prepend": x}` (a list
  or a text), `{"__set": {...}}` (replaces a dict whole, where a plain dict
  merges). `__mul` with nothing below leaves nothing, the others their own
  value. They are worked out when a layer is laid (`_Change` / `_Whole`
  while a partial is resolved as a layer, `keep=True`; `_settle_changes`
  ends them), so a unit only ever holds results; a wrong kind of value
  refuses the layer. Lists can't hold one. A forced delete of a partial
  writes its data into what is built on it so that each makes what it made
  (`_same_template`; a partial used as a layer keeps its changes waiting,
  through `Match.layer_tree`), refused naming the template it can't do that
  for; a forced rename checks every dependent against the library as it will
  be before anything moves (`_check_library_change`) and stores inner
  partials first.
- **Give args and code** (user design, 1308-1310): a partial's library
  metadata `path` (its default var path), `args` (name -> {default,
  type number / text / bool / unit / any, description}; no default =
  required; `logic.checked_template_args`) and `on_give` (a program,
  checked in action mode with calls to unseen `!func`s allowed;
  `_check_template_give`), never copied into a unit, kept by a re-save.
  `!template give <partial> <unit> [path] [key=value ...]` and
  `give_template(eid, path, name, args=None)` (path None = the default)
  go through `action.template_give`: `template_give_prepare` resolves
  the path and checks the args (`logic.template_give_args`: undeclared,
  mistyped or missing refused; a unit arg names a unit), then a template
  with `on_give` runs it through `run_action` (a synthetic Action on the
  receiving unit, finish=False, skip_checks, `quiet_fail`: no
  on_action_failed or log entry) with bindings `args`, `template_path`
  (the name the template hooks use; `path` would have taken a common
  local's name), `template_name` and `giver` (HOOK_CONTEXT;
  `action.current_giver`: the acting unit of an action body, inside an
  on_give its give's giver). The code builds the container with
  give_template(self, template_path, template_name): a template in
  `GIVING_TEMPLATES` (its own code running) builds plainly with no arg
  check. Without on_give a give builds plainly. A partial built inside
  another template, a spawn, a resync or a copy runs no code. `!template
  path | arg | on_give` edit them (library edits), `!system lint` reads
  the code against the system's functions.
- **Pinning** (`template_pinning`, default off): `Match.template_pins`
  (`{name: {data, turn}}`, serialized, in undo snapshots, kept by `!match
  clone`; a transferred unit resolves against its new match) —
  `partial_data` pins a partial on its first use while the rule is on;
  off = pins kept, unused. `!match templates [refresh [name]]` lists them
  (with whether the library differs) or drops them; a save in a pinning
  match notes refs whose library copy differs, and writes a container whose
  partial is only pinned (gone from the library) in full, with a ⚠️
  (`_SAVING_TO_LIBRARY`: the library can't hold a reference to it).

### 7.19 Prefabs

A saved rectangle of one map stamped into a match (`prefab.py`; the agreed
design is `docs/zones_prefabs_design.md` §5-§9) (908-915).
- **Shape** (documented at the top of prefab.py): size, the system it was
  saved under, `definitions_all`, the var names of the footprint and team
  rules, tile data, corpses, zones (cells relative, an aura's `anchor` a
  saved id), units (entity dicts at 0-based offsets, parts and riders as
  their own entries, links by saved ids, vars in the partial-template FILE
  form), groups and the `definitions` it carries.
- **Saving** (`capture_prefab`, `!prefab save <name> <x1> <y1> <x2> <y2>
  [map=] [only=units,tiles,zones,corpses] [definitions=all]`, a host of
  the channel's match or an admin): a body (parts, riders, segments) is
  saved whole or left out with a ⚠️; a unit carrying a map is saved with
  it (a `maps` record, §7.8 "Map roles and carried maps"); a zone is
  clipped to the rectangle; an aura goes only with its anchor; a corpse
  holding a wrecked map loses the map.
  Definitions (`collect_definitions`, shared with templates, §7.17): the
  tile templates, status and zone definitions, `!func`s and tables its
  contents use that the system lacks or holds differently; all of them
  with `definitions=all`. Used: named by the data's own fields
  (`_names_in_data`: a tile's `_template`, a zone's `def`, statuses held
  and granted, `expires_into`, removes / blocked_by / suspended_by, an
  aura's definition, the partials it is built on) or by a stored text
  (`_names_in_text`: calls, names in known argument positions, a status
  quoted anywhere, a table's `@sub`), each definition found read in turn
  until nothing new turns up (944). `check_prefab` (import and
  load) reads corpse bodies and parts as units, refuses part_of /
  mounted_on / `__follows` loops and checks carried status definitions
  (stack, tick_when, max_level, hooks, tag filters) and zone definitions
  (943; `_check_zone_definition`: grant condition, effects, looks, shape,
  which `!system import` runs too, 1565; a tile template's looks the same
  way). A rider kept on a wreck (§7.10) is saved with its link when the
  corpse is saved too (`mounted_on` then names a corpse of the prefab) and
  stamped aboard the copy, else standing on its own, with a note.
- **Stamping** (`stamp_prefab`, `!prefab stamp <name> <x> <y> [map=]
  [mode=] [rotate=] [flip=] [team=] [confirm]`, a host command): refused
  unless the match's system is the prefab's or inherits from it
  (`system_allows`; `definitions=all` goes anywhere); the turned rectangle
  must fit the map. `mode=` (default rule `prefab_stamp_mode`): overlay /
  keep (prefab tiles win / existing tiles win; a unit where another stands
  refuses the whole stamp naming the blockers' roots) or replace (clears
  the rectangle: units covering a cell despawned whole, tile data, corpses,
  zone cells but an aura's, which follow its anchor (1599); the first run
  lists what goes and raises `NeedsConfirm`).
  All or nothing (`_rollback_match`). Missing definitions are added; one
  the match holds differently stays the match's, with a ⚠️.
- **Turning** (`Turn`): flip first, then clockwise quarter turns; cells,
  rectangles, facings (two steps per 90°), footprint W / H swap, snake
  trail vars. GM data keeps its directional words.
- **Ids:** a saved id is kept while the match has it free, else minted
  from it without its counter (`orc3` -> `orc`, `orc2`; `mk2_3` -> `mk2`,
  `mk2_2`; `_id_base`, which can't tell a name's own digit from a counter,
  so a taken `mk2` stamps as `mk`); a part named
  `<root>_<x>` follows its root's new id; ids a replace removes are free.
  `part_of`, `mounted_on`, `__follows` and aura anchors are remapped; GM
  vars holding ids stay as written. A zone name clash mints a new name
  (`mint_zone_name`, named in the reply); groups join existing ones;
  `team=` sets every stamped unit's team. `prefix=` (#646, 1452) names
  each stamped zone `<prefix>_<saved name>` and refuses the whole stamp
  when such a name is taken.
- **Spawning** (`_spawn_units`): parents and vehicles first through
  `Entity.spawn` (on_entity_spawned fires; no tile enter / stop hooks);
  riders spawn mounted, their vehicle ignored for occupancy through the
  context var `logic.PLACEMENT_IGNORE`; the saved facing is set after the
  spawn (the spawn-facing rule would replace it); a rider of a rider
  ignores the whole rig (`_rig_ids`, 1557), and a var a `unit` schema
  holds may name a unit of the same stamp that arrives later
  (`_schema_unit_known`). Then a `prefab_stamped`
  event (prefab, x, y, map, units, zones).
- **Journal:** journals carry no prefab library; a command reading it
  (a stamp, `!map new from=`, `prefab_names`, `prefab_size`) is a `cmd`
  entry carrying what it read (§7.16, 947).
- **Library** (`MatchManager.prefabs`, `prefabs/[<folder>/]<name>.json`,
  its own namespace, folders (§7.17 "Folders") and trash;
  `storage.library_dir`, the template file helpers' `lib=`): `show <name> [text|image]` (rendered through a scratch
  match, the channel match's render mode by default, plus a contents
  summary), `list`, `import <name> <json>`, `rename`, `copy`, `delete`,
  `trash`, `restore`; edits need the saver or an admin, reads are open.
  Size limits cut old prefab versions with old template versions;
  `!server storage` lists both. Renaming or deleting a partial names the
  prefabs whose units reference it.
- **Voids:** a prefab records the void cells of its rectangle (`voids`,
  offsets; `check_prefab` refuses content on one and a prefab with no
  cell). A stamp with `carve` (default: replace mode; `!map new from=`
  and `!prefab show` too) gives the rectangle the prefab's shape
  (`set_voids` after the clearing); overlay / keep keep the map's shape
  and refuse a tile, corpse, zone cell or unit landing on a void
  (`_check_void_landing`, the placement pre-check).
- **Elsewhere:** `!map new <name> from=<prefab> [rotate=] [flip=] [team=]`
  makes a map the turned prefab's size and stamps it; `!dry !prefab stamp`
  previews a stamp. Formulas: `stamp_prefab(name, x, y, map=, mode=,
  rotate=, flip=, team=, confirm=False)` (mutating, returns the new
  top-level ids), `prefab_names()` (loopable), `prefab_size(name)`.

### 7.20 Tags

The design is `docs/tags_design.md` (built, PRs 1-3) (919-927).
- **Filters** (`logic.check_tag_filter`, `tag_filter_matches`): a list
  (or comma / space text) means ANY of its tags; text holding `and` /
  `or` / `not` or a parenthesis is an expression (`not` > `and` > `or`,
  parsed once and cached, `_parse_tag_expression`; `and` / `or` chains
  are one flat node, nesting at most `TAG_EXPRESSION_DEPTH` (32) deep and
  `TAG_EXPRESSION_TOKENS` (256) words, 938). `check_tag` refuses
  those three words, parentheses, brackets and double quotes as tags. Pure `tags_match(tags,
  filter)`. EVERY tag field reads one: zone / tile reads and `tag=`
  filters, `!zone list tag=`, the status tag reads, status `tag:` tokens
  (`tag:(fire and magic)`, a bare `tag:fire` one tag; `!status
  removes/blockedby` split tokens outside parentheses,
  `_split_status_tokens`), the #234 restriction lists, modifier and
  shield `tags` (`Match._record_tags_ok`: no tags = always; was "all of"
  before PR 2, user call; `not_tags` stays "none of"; a modifier whose
  filter doesn't parse is left out and `!mod show` names it).
- **Containers** (§4): a var container's own `tags` are the item's;
  `inner_tags` reach every container below (the vars root's too, never
  the container itself); `exclude_inherited_tags` (`all` / `*` or a
  list) cuts what arrives from above, for that container and below
  (`Match.container_tag_sources`: own, then nearest first). Not action
  tags, not the holder's (only `grants_unit_tags` reaches the holder).
  Reads `container_tags(eid, path)`, `container_has_tag`,
  `containers_with_tag(eid, filter, root=None)` (paths, action dicts and
  `__` keys skipped).
- **Teams and maps** (§5): team data `tags` (the team's own, engine
  words allowed; `grants_unit_tags` is what members carry), checked in
  `team_set`; `team_tags`, `team_has_tag`. A map's tags are the map var
  named by `map_tags_var` (a MAP_VAR_NAME_RULES setting, checked by
  `map_setting_value`); `map_tags(map=None)`, `map_has_tag`,
  `maps_with_tag`; units don't take them.
- **Unit tags** (`Match.unit_tag_sources` / `unit_tags`, `(tag, source)`
  each once): own (the var named by `tags_var`, a VAR_NAME_RULES entry,
  stored as a checked list), then `grants_unit_tags` of the unit's
  statuses (`status_field`: an instance key replaces the definition's),
  of containers under the `unit_tag_sources` roots (default `equipped`,
  per-unit `__unit_tag_sources` / `_add`), of its team's data, then a
  part's root's own and granted tags, then the ENGINE tags derived live
  (`logic.ENGINE_TAGS`: part, segment, rider, vehicle, map_carrier;
  `corpse` on corpses). Writes refuse engine tags and malformed words in
  the tags var and every `grants_unit_tags` (`checked_tag_vars` in
  write_var / checked_unit_vars, `team_set`, `!status grants_unit_tags`);
  reads skip what isn't usable (`_read_tags`). A disguise's `vars` can
  present decoy tags (`unit_tags(e, pov_team)`, read by `!find`).
  Corpses: `corpse_tag_sources` from the snapshot plus `corpse`.
- **Reads:** `unit_tags`, `unit_has_tag(eid, filter)`,
  `units_with_tag(filter, map=None)` (alive units, parts included),
  `corpse_tags`; `tag=` on the unit searches (`formula._TAG_ARG_FUNCS`,
  wrapped by `_with_tag`; `nearest_entity` filters before choosing);
  `!find` / `!foreach` `tag:<filter>` (an expression quoted); roster
  placeholders `{tags}` / `{tags_sourced}` (the default
  entity_info_format lists the sources).
- **Statuses:** `cannot_affect_units_with_tag` (a filter; `!status
  cannot_affect_units_with_tag`): `apply_status` refuses a unit whose tags
  match (`status_tag_block`, named by `status_apply_block_reason`); a
  forced application ignores it, like immunity.
- **Library tags** (§6): an entity template's tags are its saved unit's
  tags var (`_template_tags`, partial references resolved; the var named
  by its `var_names` else the rule); a partial's and a prefab's are a
  `tags` metadata field (engine words allowed, `checked_tag_list(...,
  engine_ok=True)` in check_template / check_prefab), never copied into
  units. `!template tags` / `!prefab tags <name> [<tag ...> | -]` (no
  words shows, `-` clears; on an entity template it writes the tags var);
  a re-save over a partial / prefab keeps its tags; `!template list` /
  `!prefab list` take `tag=<filter>` and show the tags (924-925).
- **Vocabulary** (§7): the system library `tag_vocabulary` (tag ->
  description; in SYSTEM_LIBRARIES, so inheritance, hides, `!system
  unset`, info / diff, server undo and audit come with it) is read LIVE,
  never copied into a match (absent from the create / sync / scratch
  lists). `!system tags <list|add|remove> <sys> ...` (admin; engine tags
  refused). `!help tag [<tag>]` and the `tag` / `filter` completion slots
  read the channel's system (its match's, else the channel's default).
  Rule `tag_vocabulary_mode` off / warn: under warn `_run_top` sets
  `logic.STORED_TAGS` (only when a system of the server warns) and the
  store chokepoints record the tags of each tag field a write CHANGES
  (`note_stored_tags` / `written_tag_words` over `TAG_FIELD_KEYS` and the
  `tag:` tokens of the status token keys; engine tags skipped):
  `write_var`, `team_set`, map tag writes (`!map var set`,
  `map_var_set`, `set_map_setting`), `Map.tile_set_path` /
  `zone_set_path`, `!zone tags`, tile template tags, the status / zone
  definition editors (`_status_def_sub` / `_zone_def_sub` wrap a
  before / after diff), `_store_template` / `_store_prefab`. Each records
  under the system judging it (a match's own, a scratch match's, None =
  the command's channel system); the command ends with one ⚠️ per system
  naming the undeclared ones, except in a channel with a team POV (a
  hook may have written them on a unit the view hides). Spawns, summons,
  stamps and restores copy
  stored data and record nothing. `!system lint` lists undeclared tags
  with where they are once the vocabulary is non-empty
  (`_lint_undeclared_tags`: libraries, the system's matches, its
  prefabs) (926-927).

### 7.21 Sizes

#242 (993-998, 999-1002, 1005, 1007). One number per unit, a per-system scale of categories,
and a total per body.
- **Vars:** the GM writes `size_num` (rule `size_num_var`); the engine
  keeps `size_total` and `size_text` (`size_total_var` / `size_text_var`)
  on each BODY ROOT only, derived, written through write_var under the
  `logic.SIZE_DERIVING` context var (so on_var_* hooks fire on them) and
  refused to any other write or delete. The hooks such a write fires run
  outside that scope (`_outside_derivation`): their own writes are
  tracked for partial templates, refused on the derived vars and
  re-derive; `sync_body_size` re-reads the root after each store (at
  most `SIZE_SYNC_PASSES`, then a ⚠️), so the pair ends consistent
  (S15). A body syncs once at a time (`Match._size_syncing`): the sync a
  hook's write sets off for a body already syncing returns, and the
  running one re-reads (X22: each nested level looped on its own and a
  bumping hook hung the bot, 1017). A root without a number reads
  `size_default` (100) plus `size_default_per_extra_tile` (0) per
  footprint cell past the first, live, never stored in size_num.
- **Writes** (`Match.checked_size_value`, in write_var and at spawn,
  with sizes off too): a number of at most `SIZE_LIMIT` (1e15) either way
  (`size_number_ok`; an int past the float range used to crash, E8),
  floored unless `size_decimals`; a category name stores
  per `size_name_write` (refuse / lowest_size: its start, the first
  category 1 / average_size: the middle, the first category half the
  second's start, the last its start); a value landing outside the first
  category becomes the second start - 1 with negatives allowed, else is
  refused. A negative is refused while `size_allow_negative` is off;
  turning it off leaves stored negatives, turning `size_decimals` off
  leaves fractions (the reply and `!system lint` list them, lint also a
  `size_num` holding text). The overrides take only their words
  (`__size_total_mode` body / sum / max, `__size_parts_inherit` a bool).
  A template or prefab unit must hold a size number (`check_size_var`):
  a category name is the spawning system's. The derived vars take no
  clamp (user call, S15: `derived_clamp_error` in `!clamp add`, `!gclamp
  add`, template and prefab checks, and `_effective_clamp` ignores one
  saved earlier); a clamp on `size_num` bounds the size instead.
- **Scale** (`size_categories`, `parse_size_scale`, checked by
  `_FORMAT_RULE_CHECKS`): `tiny, small:25, medium:75, large:150,
  huge:300, colossal:800`; the first category takes no start, starts rise
  strictly. While `size_decimals` is off, a start between whole sizes
  (`small:25.5`) is refused, as is turning decimals off under such a
  scale (user call, L43). While negatives are off, a scale whose first category holds
  only negatives and a negative `size_default` /
  `size_default_per_extra_tile` (both bounded by SIZE_LIMIT) are
  refused, for the system and every system inheriting from it, after any
  `!system set`, `unset` or `parent` (`_size_rule_problems`, the change
  undone, L44).
- **Totals** (`Match.size_info`): `size_total_mode` (per root
  `__size_total_mode`) body = the root's own number, sum = plus every
  living part's own number (unsized parts add 0; `sync_body_size` warns
  when the unsized set grows), max = the largest. Under body / max an
  unsized part's own size is the root's (`size_parts_inherit`, per root
  `__size_parts_inherit`). A part answers reads with its creature's total.
  The `sum` warning names at most `SIZE_WARN_NAMES` parts and comes from
  a write or a rule change only: the sweeps (after a command, an undo, a
  load) record the unsized parts silently.
- **When it derives:** after any write / delete of size_num, a footprint
  var, the two override vars or a body part's hp (a death or heal) on any
  unit of the body (`_size_trigger`, then `sync_body_size`), at an attach
  or detach, at spawn, after each command that changed the match
  (`sync_touched_sizes` in `vtt_commands._settle_after` beside the
  zone-grant sync, also per `!dry` / `!simulate` step: the bodies of the
  units the unit index marked since the last sweep, a part's old body
  through `notify` when its `part_of` or `_match` changes; the first sweep
  of a match object, a load or an undo's, is the full `sync_all_sizes`;
  #197, 1074) and in every other match the
  command reached (`MATCHES_TOUCHED`, S16), and on a change of any size or
  footprint rule (`apply_system_rules`, the full sweep, corpses too). Body walks use a children index
  built in one pass (`Match._children_index`; `entity_part_subtree` scans
  every unit per node: a 300-part body on 2,300 units cost 12 s per
  `!find`, X18 / X19).
  Corpses keep the total they died with; their category follows the scale
  (`_settle_corpse_size`: at the corpse's making, since a death in the
  middle of a derivation stores the total before the category, and in
  every full sweep).
  `size_enabled` off removes the derived vars from units (size_num stays a
  plain var) and every size function, selector and `!help size` refuses.
- **Reads:** `size_of(x, own=False)`, `size_class`, `size_is(x, cat)`,
  `size_at_least`, `size_at_most`, `size_rank` (0 = first),
  `size_steps(a, b)`, `size_range(cat)` ([start, next start), None at the
  open ends), `size_categories()` (loopable); x is a unit, a corpse id or a
  number, a category argument a name or a number. `!find` / `!foreach`
  `size:<cat>[+|-]` (the live total, or a decoy's); roster `{size}` /
  `{size_class}`; `!help size [<unit>|<number>]`. A disguise's `vars` may
  present a decoy size_total or size_text: `presented_vars` presents
  them as a pair (a decoy total's category; a decoy category's number
  as writing that category stores it per `size_name_write`, none under
  `refuse`, user call), so the selector, `show:`, `size_text=`, the
  placeholders and `!help size` agree (V16, 1002, 1007). Templates save the derived vars (engine-kept, like the snake
  links) and a spawn derives them again.

### 7.22 Reading a unit: line, description, dump

Three tiers (user design, 1008-1016): the info line (entity_line_format in
`!list` / `!state`; entity_info_format in `!ent info <id> short`) is the
unit's state at a glance; the description (`!ent info <id>`,
`vtt_commands._entity_description`) is what a player reads about it; `!ent
dump` is the raw data for the GM.
- **Sections:** `entity_description_sections` (a word list of
  `logic.DESCRIPTION_SECTIONS`: header, vitals, size, statuses, tags, data,
  actions, passives, parts, mount) orders them, each rendered by its
  `entity_description_<section>_format` rule (entity_info_format's
  placeholders; the list sections take `{items}`, one
  `entity_description_status_format` / `_action_format` / `_part_format`
  line each; the status line's `{turns_word}` is `turn` for a duration
  of 1, L57). A section with nothing to show is left out. The header shows
  the unit's `description` var, a status its definition's `description`
  data (level entries layered), an action its `description`. The mount
  section names the vehicle a rider rides (`_riding_format`, the
  vehicle's placeholders + `{slot}`) and a vehicle's riders
  (`_rider_format`), each as the viewer sees that unit; a rider the view
  can't see (hidden inside) isn't listed.
- **Data:** the unit's vars as an indented list (`_description_vars` /
  `_description_tree`: a dict of plain values on one line, a dict's
  `description` after its key, plain lists joined, bools yes / no), cut at
  `entity_description_line_limit` (default -1, none; a unit stored in a
  var reads as its name, a transform's stash is left out,
  `_stored_units_named`, 1663; a cut ends with a
  bullet naming `!ent get`, `_description_cut`: as a plain line Discord
  ran it into the next header). `__` keys and `actions` dicts never
  show; `entity_description_shown_vars` (paths, empty = all) is the
  whitelist, `entity_description_hidden_vars` the blacklist (paths,
  `*.<key>` at any depth, `@engine` = every var a VAR_NAME_RULES rule names
  for the unit; its default also hides look and structure keys). Formula
  fields go through `_hide_formula_fields`.
- **Actions:** the unit's own and, for a rider, its seat's (`via`).
  `entity_description_action_visibility` (all / allies / used) applies under
  a team view (`_query_pov`) to the description, `!action list` / `info`,
  `!find action:` and Tab (`_visible_actions`, `Match.action_visible`):
  the view's own team's units (body root's team, `Match.body_team`) always
  show theirs; `allies` shows other units none, `used` those the view's
  team has seen used (`Entity.actions_seen[team]`, user call: per team). A restricted `!action list` answers "No actions
  of `x` that this channel's view can see." whether the unit has any.
- **`Entity.actions_seen`:** team -> full action paths, in order of first
  use (at most `ACTIONS_USED_MAX` per team), recorded on the unit HOLDING
  the action (`Action.holder`, set by discover_actions; a vehicle for a
  seat action) after the body succeeds, before the hooks, for each team
  in `Match.teams_seeing(actor)` when the body began (every unit's body
  team, team-data teams and channel POVs, that is the actor's own team or
  sees it, `entity_visible_to`); a failed outer action or an undo takes it
  back (it is serialized state). Saved only when non-empty.
  Unit history (`logic.UNIT_HISTORY_KEYS`): templates, statblocks, summon
  snapshots, prefabs, clones and copies / transfers into another match
  strip it; a corpse keeps it. `!ent dump` lists it.
- **Var labels** (user design, 1013): the system library `var_labels`
  (`!system labels list|set|remove`; system-only, read live like
  tag_vocabulary, `vtt_commands._var_labels`) maps a dotted var path or a
  bare key (any depth) to a label; a path entry wins
  (`logic.var_label_for`); no `__` key, one line of at most
  `VAR_LABEL_MAX` characters (`var_label_problem`). Shown only while
  `var_labels_enabled` (default off) and only in player-facing tiers: the
  description's keys (`_description_tree`) and the dict keys a placeholder
  prints in the card, roster and corpse lines (`_render_template(...,
  labels)`). GM reads (`!ent dump`, `!find show:`, formulas, selectors)
  keep the keys; values are never relabelled.
- **Private vars** (#70, user design, 1014-1016): rules `private_vars`
  (hosts only) and `team_private_vars` (hosts and the unit's own team's
  view) take var paths and `*.<key>` (any depth); a unit adds its own in
  `__private_vars` / `__team_private_vars`, and a container holding
  `__private_container` yes / true / private (or `team`) is private whole
  (`logic.privacy_spec`, `path_privacy`, `redact_vars`; a path both name
  is private). The reader of a command is `logic.VAR_READER`
  (`vtt_commands._var_reader`, set in `_run` and around the `$()`
  resolution): None = everything (a host or an administrator outside a
  team view), else a `VarReader(team, host)` (a player anywhere, a host in
  a channel with a team view). Player-facing reads go through it: the
  card, roster, corpse and turn lines and the description
  (`_entity_template_context` merges `Match.reader_vars`; a placeholder or
  conditional naming a hidden path prints `private_var_text`, `?`, whether
  or not the unit holds it, via the `_PRIVATE_CTX` predicate; the fixed
  hp / max_hp / initiative / team / size placeholders too), death /
  revive lines (`_announce`), `!part list`'s hp, `!find` / `!foreach`
  (`_entity_path_value`, `size:`), `$()` / `!assert` / a read-only `!eval`
  (`Match.private_view`: the vars of every unit and corpse holding
  something private swapped for the redacted copy while the read-only
  formula runs; `privacy_applies` decides, walking without copying, and
  `logic.PRIVATE_SCAN` memoizes per top-level command which units need a
  copy and the copy itself, dropped by a write to the unit or a replaced
  vars dict, X21), Tab var paths, and a disguise's decoys (judged
  with the real unit's lists too). A list's dicts are read like the dicts
  around them (`*.<key>` and a container flag hide there too; an item's
  index is a path segment). While anything on the match is private
  (`_match_has_private`), `!log` and the `!history` reads are host-only
  for a reader, as under fog (`_whole_board_read_blocked`, V17, 1018).
  Both rules are SECRET_RULES: their entries name what is hidden.
  What a private container gives the unit follows
  `private_container_effects` (user call, V17, 1022): `show` (default)
  lists its modifiers and granted tags with private_var_text in place of
  the path, and its actions as PRIVATE ACTIONS (#648, user call, 1448):
  an action whose path the reader may not read lists as
  `private_action_name_text` (`???`) with target, path and tags
  private_var_text, no description, 🚫 or note, after the readable ones
  (`_visible_actions(private_too=True)` in `!action list` and the
  description); named (`!action info`, a player's `!action`, `!find
  action:`, Tab) it answers as a missing action. A readable action's
  condition runs in the reader's `private_view` (`_condition_in_view`):
  failing there on a match holding something private reads "Met now:
  unknown to this view" and no 🚫. `hide` leaves them out of
  the description, `!action list` / `info`, `!find action:` / `tag:`,
  the tag placeholders, Tab and `!mod show` (gathered and folded in the
  reader's view); helpers `_path_private`, `_effects_hidden`,
  `_reader_tag_pairs`. A private size number follows
  `private_size_display` (user call, 1023): `category` (default) shows
  the category and hides the numbers (`{size}` `?`, size_of None,
  size_class / size_is / size_rank / size_at_least on a name answering
  from the category), `hide` hides the category too, `show` exempts the
  size number from privacy (`privacy_spec` drops it). Judged per body on
  the root and its parts (`Match.size_hidden`); `reader_vars`,
  `private_view` (its `_view_size_hidden`, read by the size functions)
  and `corpse_reader_vars` drop the derived pair to match. The lists
  and the flag never show. `!ent dump`, `!ent info <id> full` (hosts) and
  every formula the engine runs (passives, action bodies with their
  `cmd()` lines: `run_action` clears VAR_READER around the body, L45,
  1019; watchers, a mutating `!eval`) read everything. A host's command in a team-view
  channel that withheld something (`PRIVATE_WITHHELD`) ends with the
  `private_var_host_reminder` (default on), at most once per
  `private_var_reminder_cooldown` minutes (10) per host and channel
  (runtime, wall clock: a reply, never match state).
  **Zone and tile descriptions** (#526, user design, 1412): `!zone info
  <name>`, `!tile info <x> <y>` and `!map cell <x> <y>` describe for
  everyone (`_zone_description`, `_tile_description`,
  `_map_cell_described`); a host adds `full` for the raw form (on `!map
  cell` an elevated word; `for=` / `dir=` keep the block report). Rules
  `zone_description_format` / `tile_description_format` (placeholders
  name, description, tags, actions, owner, def, cells, data; a tile's
  name / description read its own data, then its template's or the
  ground's) and `zone|tile_description_shown_data` /
  `_hidden_data` (`_description_data`: paths, `*.<key>`; `__` keys and
  `actions` never show; the default hides hooks, look and bookkeeping
  keys). The data goes through `reader_data` first.
  **Private zone and tile data** (#437, 1406): rules `private_zone_data`
  and `private_tile_data` (hosts only) and `team_private_zone_data`
  (hosts and the view of the zone owner's team, `Match.zone_data_team`),
  the private_vars path syntax, plus `__private_container` inside the
  data (`data_privacy_spec`, `Match.reader_data` / `data_path_hidden`).
  Covered: `!zone info`, `!zone list` keys, `!map cell`, `!tile info`,
  `!zone def info` / `!tile def info` data, and the zone / tile functions
  under a reader (`zone_get` / `has` / `keys`, `tile_get` / `has` /
  `keys`: a hidden path reads as missing, through `match._view_reader`).
  All three are SECRET_RULES and count for `_match_has_private`.
  Scope (user call): private vars hide the obvious where players expect
  to look; they needn't be airtight. A player working around them (a
  mutating `!eval` through an access override, a clamp's path in `!clamp
  list`) is an honor-system matter for the GM, not a leak to close.

---

### 7.23 Reactions

#36 (`reactions.py`, design `docs/damage_reactions_design.md`, its §13
lists what isn't built; 1093-1122).
- **Action fields** (`Action`, parsed in `action.py`): `prepare` (program,
  run when the action is used; its locals become `incoming` and the
  body's starting locals, `eval_program(locals_in=)`), `cost` (program,
  run right before the body, in the same transaction), `affects`
  (expression, `target` a location's cell; default the unit targets),
  `target_condition` (expression, self = actor, `target` one target: a
  unit, or a location target's cell, #540; a reaction's is bound as its
  halves are, below), `condition` on an action
  that isn't a reaction (a precondition, Y4: an expression judged in
  `run_action` before prepare and the status checks, self = actor,
  `source` / `args` by attribute, `target` as typed; refusal reason
  `condition`, worded by the action's `condition_message` else
  `action_condition_message_format`, `action_condition_text`; `!action
  list` marks an unmet one through `action_condition_ok` with no target,
  1216),
  `cancelled_action_cost` (refund / pay). A body run without the
  exchange (no unit holds a reaction, no prepare) still reads `affected`
  (`run_action` evaluates `_affects` when a program names it; a failing
  `affects` refuses with reason `affects`; R4, 1243); `affects` reads its
  `args` as `args.at` or `get(args, 'at')` (#5, 1315). `run_action(steps=,
  preset_locals=, prepare_out=, body_out=, finish=, skip_checks=,
  extra_bindings=, fail_out=, target_out=)` runs any of the programs as
  one transaction (`prepared=`: called inside the prepare's run, where
  `_prepare` judges `affects`, so a refusal there takes back what the
  prepare did; 1676). `fail(...)` takes the word `refund` (`REFUND`, a
  binding; `ActionFail.refund`).
- **A reaction** is an action holding `before` and / or `after`
  (`ReactionSpec`: reacts_to, reacts_on target / any, condition,
  after_on, priority / before_priority / after_priority, self_trigger,
  reaction_on_cancel, auto_when, reactable; `cancels` detected from the before
  half's text, `detects_cancel`). A bool `condition` / `auto_when` (a
  `set_var ... true`) reads as always / never; both read `source` (the
  reaction's container, through `mount_routing`, as the halves do;
  `eval_expression(attr_bindings=)`, Y7). `reacts_on: any` without a
  condition and an unparseable `reacts_to` are never offered (named in
  `!action info`); `reacts_to: true`, `all`, `any` or `*`
  (`EVERY_ACTION_WORDS`, which must_target_source / cannot_target_source take
  too) means every action (1730, 1757). A reaction without a body can't be used by `!action`
  or use_action; it is refused before an exchange takes a number
  (`reactions._body_less`), so the refusal changes nothing (L54).
  `UnitFlags.REACTIONS` indexes the units whose vars hold one; a rider is
  offered its seat's reactions (a vehicle isn't offered its seats').
  A reaction's `target_condition` (user call, after pass 78, 1278;
  `reactions.reaction_target_check`) is read with the halves' bindings:
  self = the reacting unit (mount_routing's), `reaction_target` /
  `reaction_args` its own, the incoming action's `actor` / `target` /
  `args` / `action_name` / `action_tags` / `affected`, its read-only
  `incoming` copy and `source`. `!react` judges it at the pick: a
  refused target (a list refused whole) records nothing and the window
  stays open; an auto pick it refuses isn't made; each half judges it
  again before running (a list keeps the targets that pass, a ⚠️ naming
  the rest), so run_action skips its own check there.
- **Exchanges** (dicts, JSON): `Match.reaction_stack` (the top is the
  open window; `Match.reaction_exchange` is a property reading it) and
  `Match.reaction_queue`, saved, undo state; `reaction_seq`,
  `reaction_log` (the newest `REACTION_LOG_MAX` uses), `own_turn_at`
  (per unit, turns_elapsed at its latest own turn), all serialized;
  `_reaction_opened` runtime, rollback-preserved. A typed `!action` /
  `!ent action` begins one (`_run_action_dispatch` -> `reactions.begin`,
  when a unit holds a reaction or the action has a prepare; not while a
  window is open). Copies of `incoming` per affected unit plus `""` (the
  action's); a reactor reads its own, else a part's it covers
  (`reactions_cover_parts`), else the one affected unit's when exactly
  one is, else `""` (`copy_key`). `IncomingProxy(m, seq, key, writable,
  uid)` reads through the match each time (a failed half rolls the
  exchange back), a key nobody set reads None, writable in before halves
  and the body only. In a reaction's formulas `actor`, `target`, `args`,
  `action_name`, `action_tags` are the incoming action's; its own are
  `reaction_target` / `reaction_args` (`_ACTION_BINDING_NAMES`).
  `incoming_of(eid)` and `redirect(old, new)` are action builtins. A
  redirect onto a unit already affected lists it once and merges the two
  copies (`_merged_copy`: what a before half changed on either stays), and
  one onto a unit another redirect took out puts it back among the targets
  unless it avoided the action (1629).
  `incoming_of(x).k` is an attribute chain the transformer passes
  through; `affected` is loopable in action mode.
- **Actions a formula starts** (`formula.use_action` ->
  `reactions.formula_use`, user calls): plain (`_plain_use`, an ℹ️
  `unoffered_note` naming why) when no unit holds a reaction, the
  starting half's reaction isn't `reactable`, the depth (`REACT_ORIGIN`:
  a half of an exchange at depth d starts actions at d + 1) is past
  `reaction_depth_limit`, or a formula runs inside an action outside any
  step. Inside a step (`REACT_STEP`, set by `_run_step` around a half,
  the body or a cancelled action's cost) it is a REACT POINT
  (`_point_use`): the action resolves inline (`_Env(inline=True)`) with
  the picks recorded for its index in the step (`step.counter`); a
  window with no record raises `action.ReactPointNeeded` (a
  BaseException, through the formula engine and `run_action`, each level
  rolling back what it changed, other matches too); `_run_step` puts the
  match back to the step's start, pushes the child exchange (`point`:
  parent seq, index, `by`) and records `suspended` (step key, RNG
  position at its start, records) on the parent. When the child's
  window closes `_drive` moves its picks into the parent's records
  (`_record_child`) and advances the parent, re-running the step from
  its start with the RNG set back. A child window's options are those
  read when it opened (`units[uid].options`). Outside any action (a
  passive, a watcher, `!eval`) the action begins at once or waits in
  the queue (`_queue_use`, at most `reaction_queue_limit` waiting, a
  ceiling rule; past it use_action is refused with a line, X25) and
  use_action gives None. `COMMAND_CTX` (set in `_run_top`) gives such a
  formula its reply context. A nested action's own fail() in its
  prepare or body prints `❌ action <name>: ...` once
  (`reactions._fail_line`; the engine refusals use_action words itself
  stay as they are, Y6). An exchange whose actor leaves for good
  (`Entity.remove`, a transfer) is marked `actor_gone`: it doesn't
  resolve, and the window names "a departed unit" (H2: a unit added
  under the id answered with its own action). A queued action whose unit,
  action or every target is gone when its turn comes opens no window
  (`_overtaken`: nobody can answer for an attack on a dead unit, 1629).
- **Windows:** `open_window` fixes the units (candidates in turn order,
  `__reaction_mode` / `reaction_mode` ask / auto / never; auto picks at
  once: a reaction with no target of its own, or one taking one unit,
  which gets the incoming action's actor, user call; the conditions are
  read again after each auto pick, so a limit on `reactions_picked` holds
  for them too). A unit the acting
  unit's body team can't see (`entity_visible_to`; `_unseen_by_side`) is
  offered per `__reactions_while_hidden` / `reactions_while_hidden`
  (`hidden_mode`; user call, L54, 1219): all (default), affected (only
  reactions to actions directly affecting it: no bystander reaction,
  `_hidden_bystander`) or none. `!react set <eid> [mode=] [hidden=]`
  (works with no window open; `default` drops the var) shows or sets
  both; each option line is
  tagged with its unit (`m.unit_tag`) and names units with say() markers,
  so a team view drops the units it can't see. A unit is done when it
  passes, reaches `__reactions_per_window` / the rule, or has nothing
  left (`_refresh_done`, re-reading conditions); the command closing the
  window resolves it in that command. Holds (`_reaction_held`, refused
  before the queue in `_run_body` and for every line
  `dispatch_no_snapshot` runs: batch, macro, foreach, `!run`, `!dry`,
  `!simulate`; never a `cmd()` line of an action that is running,
  `_action_depth`, since the halves and the body resolve inside one;
  1161): `!action`,
  `!ent move / push / pull / swap / action`, `!turn next / set / grant`.
  Host tools run during a window (`!ent tp`, `!ent damage`, `!ent kill`,
  `!zone move`: user call, a zone moved mid-window fires its hooks before
  the pending action resolves).
  A command that leaves nobody to answer the window (its last undecided
  unit died, left the match or lost its reaction to a host edit, a hook or
  a watcher's effect) closes it, and the pending action resolves in that
  command (user call; `reactions.close_unanswered`, called after the
  handler in `_run_body` and `dispatch_no_snapshot` and after a watcher
  poll that fired, never for a read or inside an action body; 1170).
  Expiry (`settle_expiry`, at the start of the next command on the match
  but `!as`) journals the command as state; `!as wait` ages windows.
  Posting (R5, user call: option b, 1249): when a window opens
  (`_announce`), `_note_team_posts` records on the manager
  (`mgr._window_posts`, runtime) the window's listing for every channel
  bound with the team view of a unit still to answer, other than the
  channel it opened in; the outermost command posts them at its end
  (`_post_window_elsewhere`), each filtered by its channel's view
  (`_ChannelCtx`), through the surface's `post_to_channel` (Discord: the
  guild's channel, failures one console line; the CLI, GUI and harness
  print `📨 to <channel>`; replays and `!simulate` have none). A rollback
  (`_restore_all_matches`: `!dry`, `!batch strict`) drops the posts. A
  player's `!react` still needs approval unless an access override opens
  it. The exchange records its author (`ex["by"]`), and its body runs
  under it (`COMMAND_USER`), so the action's log entries name who started
  it whoever's answer closed the window (L57, 1249). `!as channel <key>`
  (CLI / harness) types into another channel.
- **Forecast line** (W28, 1403): under a before window's heading, per
  unit whose `incoming` copy holds a forecast (damage_taken /
  healing_received), `reaction_window_incoming_format` (default `{name}:
  {incoming} if nobody reacts.`; {damage}, {healing}, {incoming}; empty =
  none), tagged as about the unit (`reactions._incoming_lines`, in
  `_open` and `window_text`).
- **Resolution** (`_advance`, phases before -> before_run -> body ->
  after_open -> after -> after_run -> done, so a paused step resumes
  where it stopped; `_drive` runs the stack, then the queue): picks
  ordered (`_ordered`: effective priority, tiebreak); per pick: refund on
  cancel per its `reaction_on_cancel` / the rule, the condition read
  again, the half (`_half`) run through `run_action` with a synthetic
  Action (`body` = the half, `cost` on the paying half, `finish` only on
  the first half, so on_action_used fires once) and recorded
  (`_record_use`) on success; `_check_cancel` after each. Then `_reread`
  (once: targets re-checked: immunity, target tags, target_condition;
  `affects` again; newcomers get a copy of `""`), the cancelled path
  (`_cancelled`: `cancelled_action_cost`, on_action_failed reason
  `cancelled`; also when every unit target the action named dropped
  out, `cancel_reason`, user call, L54, 1108, 1218) or the body (`_body_phase`: one affected unit's copy as
  preset locals, else `""`; the locals the body changed go into every
  copy, all of them into `""`, so an after half reads what its own before
  half set, 1631;
  `fail(refund)` rolls back to the state at resolution start in this
  drive, `_Env.start`, and marks every pick refunded; after a pause it
  can't, and says so). After window for after-only reactions of units
  reached (`_reached`: first affected, affected, dropped) and bystanders,
  `after_on` against `unit_outcome` (a dropped unit sees cancelled); then
  `_after_run` runs continuations and after-only picks. Every step
  re-fetches the exchange by seq (`_ex`) after a `run_action` (a
  rollback replaces it). A half, a cost or a body whose formula ERRORS
  (not a fail()) fails that step like a fail(): the `run()` closures
  turn the VTTError into a failed result. Left to propagate, the exchange
  stayed at that step with its window open and nobody to answer, and
  every `!react skip` ran the broken formula again (1171).
- **`reactions_used(eid, since='own_turn', tag=None)`** (ARG_SAFE):
  own_turn / round (refused under ATB) / turn / action (`reaction_seq`) /
  ever. **`reactions_picked(eid, tag=None)`** (ARG_SAFE, W25, 1318): the
  unit's picks for the action whose windows are open (before and after,
  refunded / skipped / failed left out; a pick records its reaction's
  `tags`); while the action resolves, a pick's condition judged again
  counts only the picks that ran before it (`reactions.PICKS_RESOLVING`,
  set by `_reopen`), so `reactions_picked(self, tag='lim') == 0` in each
  limited reaction's condition is a one-per-attack limit the offers, the
  picks and the resolution all keep. `reactions_picked_list(eid,
  tag=None)` (ARG_SAFE, loopable) gives the same picks' reaction names
  in pick order (`reactions_picked` is its length).
- **`pass`** (W26, 1318): a refused `!react` pick names `pass` among its
  choices and offers it as a did-you-mean (`pass.`); a reaction named
  `pass` (`action.REACTION_RESERVED_NAMES`) is never offered, its
  problem named in `!action info`.

### 7.24 The damage pipeline

#25 (`damage.py`, design `docs/damage_reactions_design.md` §10; built
in full: 1123-1139).
- **Packets** (`damage.run_packet(m, kind, target, damage, pool=, tags=,
  packet_tags=, dealer=, source=, forecast=, trace=)`, kind `damage` or
  `healing`, `KINDS` holds every per-kind name): components `{amount,
  pool, tags}` (`build_components`; a number makes one; a pool is a var
  path or `@<var rule>`, default the `*_default_pool` rule). A
  component's filter tags are its tags, the packet's and `pool:<var>`
  (`filter_tags`; `pool:` is a reserved prefix no tag may take,
  `check_component_tag`).
- **Steps** (`Match.damage_steps` / `healing_steps`, name -> `{side,
  formula, filter?, description?, order}`, `normalize_step`; system
  libraries in SYSTEM_LIBRARIES, copied into new matches, `!match sync
  damage|healing`): two phases, the first side's steps (attacker / giver)
  then the second's (defender / receiver), each by `order` then name
  (`ordered_steps`; `place_order` / `renumber` keep orders 10, 20, ...).
  A step runs on the components its filter matches (none: the
  `*_step_default_filter` rule, `not true_damage` / `not true_healing`);
  a first-side step is skipped when the packet has no dealer. Formulas
  run in ACTION MODE (`c.amount = ...` on `ComponentProxy`), extras
  `attacker` / `defender` (healing: `healing_giver` / `healing_receiver`;
  `healer` would have made a common unit id unusable), `*_source`,
  `*_tags`, `components` (matched, editable), `*_components` (all,
  read-only); `self` = the step's side's unit. The `step_` helpers
  (`damage.step_*`, bound in formula.py) read `STEP_FRAME` and refuse
  outside a step; `step_reduce` takes n off the matched components as a
  whole. A step that errors is skipped with a ⚠️, its component edits
  undone (its match writes stay, as a failed passive's).
- **Writes** (`_write_pools`): per pool the sum, floored by
  `*_component_floor` (number or `none`), rounded once by `*_rounding`
  (`pool_totals`); a pool the unit lacks is dropped; each pool written
  once through write_var with the unit's death check deferred
  (`_death_check_deferred_ids`) to one check after the last; a packet on
  several pools asks each write first (`Match.check_pool_write`), so one a
  var schema refuses does nothing at all (it left the unit standing at
  0 hp, 1630); an
  indestructible unit's hp var isn't written. Records: `Match.
  damage_records[eid]` (`damage_taken` / `damage_dealt` / `healing_received`
  / `healing_given`, `packet_record`), saved, undo state, dropped in
  `Entity.remove`.
- **After the writes** (`_write_pools`, then `run_packet`): the target's
  statuses that break on damage (`_break_statuses`, #235: a status field
  `removed_on_damage` true, or `break_at_damage: N` counting
  `damage_counted` in the instance, both narrowed by `damage_filter`;
  `counted_damage` = per pool the damage taken times the matching share
  of its positive components; removed_by `damage`), the packet's line
  (`*_message_format`, `Match.render_unit_message`: unit placeholders,
  `{amounts}`, `{damage_taken.<pool>}`, `{components}`, `{attacker}` as a
  say() name marker, `{?key?}...{/?}`; the real change (#586, 1377:
  `_effective` per pool after the writes, from the value before each
  write: damage that takes a pool below the rule `damage_overkill_floor`
  (0; `none` = only a clamp) or that a clamp stopped is `surplus`, the
  rest `effective`; healing's surplus is what a clamp stopped; an
  indestructible unit's hp takes nothing) as `{effective}` (damage as
  amounts_text, healing naming each pool by its var: "9 hp"),
  `{surplus}` (total, empty at 0) and the flat keys `{effective.<pool>}`
  / `{surplus.<pool>}` (`render_unit_message` reads a flat dotted extra
  key first); default lines "takes 10 damage (90 overkill)", "recovers
  9 hp (41 over)", the event-log entries and packet records carry them;
  `{breakdown}` (#359, 1379: kept only when the format names it and
  `damage_breakdown_visibility` / `healing_breakdown_visibility` isn't
  none: the starting components, each step that changed the total, the
  pools' total, from the steps' trace; the text or a whole
  `{?breakdown?}...{/?}` section wrapped in a `logic.VIEW_PIECE_RE`
  marker kept for channels without a team view (`hosts`), plus the
  target's and dealer's body teams (`own`), unwrapped for `all`;
  `_filter_unit_lines` reads the channel's own view, whatever
  pov_filters_queries says); tagged as a line about the target;
  `quiet` skips it; a call's `message=` replaces the format for that
  packet, "" none: deal_damage / heal / damage_part / damage_spread,
  `!ent damage|heal ... message=`, refused beside `quiet`; so a lethal
  hit's own line prints before what its death prints, with no forecast,
  1277), the event-log entry (`damage` / `healing`; the hp
  writes run under `logic.PACKET_WRITE`, so write_var logs no
  `hp_change`, which a raw hp write logs), the records, a body part's
  share, then the hooks (`_fire_hooks`): `on_damage_taken` on the target,
  then `on_damage_dealt` on the dealer (`on_healing_received` /
  `on_healing_given`), extras `hook_extras` (damage_taken / damage_lost
  per pool, components as dicts), firing on 0 too. The target's death
  check is held (`_death_check_deferred_ids`, run_packet around
  `_packet`) from the first step through all of it, the steps' and the
  hooks' own writes to the target included (L54: a step writing hp 0
  killed at once), and runs ONCE after
  the hooks under `logic.PACKET_KILLER`, so on_death binds `killer`
  (`Match.kill_credit`: the target or its body); then a body part at 0
  hp is destroyed. So on a killing blow the hooks see the defender in
  the match at 0 hp, and one that heals it saves it (user call: on_damage
  passives often prevent a death); a hook that mustn't act on a lethal
  hit tests the defender's hp (1139). A step that removes its defender
  ends the packet (`skipped` "gone", a note). Packets dealt from the hooks nest
  `Match._damage_hook_depth` deep, past `damage_hook_recursion_limit`
  (16, ceiling) no hooks, one ⚠️ per chain. A step that deals damage sets
  its packet's steps off the same way: nested that deep, the packet's
  steps are passed over with a ⚠️ (`damage.STEP_DEPTH`; 1598; it had no
  limit); a tag on the packet the step deals and a filter without it stop
  it at once.
- **Grouped lines** (#422, 1380): `damage_line_grouping` per_packet
  (default) / per_action. Under per_action `run_action` sets
  `damage.GROUP_FRAME` around each attempt's programs (`group_begin` /
  `group_end`); a packet the action's own programs deal
  (`formula.ACTION_PROGRAM` set, no damage step running, no damage-hook
  nesting; never one with `message=` or `quiet`) is counted
  (`_group_add`: per target per pool, hits merged) instead of printing,
  the first of a kind leaving a placeholder in the surfaced lines, which
  `group_end` replaces with one line per kind
  (`damage_group_message_format` / `healing_group_message_format`:
  {actor}, {action}, {targets}, {count}; each target a
  `*_group_target_format` piece: {name}, {effective}, {total},
  {surplus}, {hits}), so the deaths it caused read after it. A piece is
  a `logic.GROUP_PIECE_RE` marker the reply filter keeps only for views
  that see its unit (say() names resolved first), joined with commas; a
  line left with none is dropped. Passives, hooks and steps keep their
  own lines; a nested action groups its own. The line is a
  `logic.UNIT_CHOICE_RE` marker holding two renderings, for a view that
  sees the actor and for one that doesn't ({actor} the hidden-unit text,
  its placeholders and {action} empty), the pieces once after it
  (GROUP_TARGETS_OPEN) and `{count}` the pieces the view keeps
  (GROUP_COUNT_MARK; V36). A GM format's marker characters are stripped
  (`_MARKER_CHARS`), and message conditionals nest to any depth.
- **Body parts** (design §10.5): a packet on a part (also `damage_part`,
  `damage_spread`, which route through it) plans the share BEFORE writing
  (`_plan_share`, so a bad knob refuses the hit; worked in exact
  fractions, H4): per component above 0 in a pool the part holds (a
  dropped pool sends nothing and leaves the cap's base, H3),
  the part's `damage_to_main_percent` var (a number or a dict of tag
  filter -> percent with `default`) else
  `part_damage_to_main_percent_default`; healing: the part's
  `heal_to_main_percent`, else `part_heal_to_main_percent_default` when
  it is a number, else the damage lookup (`same`; an explicit heal
  percent wins, user call),
  the damage share capped as a whole by `to_main_cap` from the part's hp
  before the hit; tagged `true_damage` / `true_healing` under
  `part_*_share_mode` `true`. The part's hp stops at 0; then the share
  goes to the parent as its own packet (packet tag `part_share`, same
  dealer and source, `_send_share`), and after the part's hooks a part
  at 0 hp is destroyed (`_process_part_death` under PACKET_KILLER). A destroyed part still
  takes packets while its body lives. The share rounds by
  `damage_rounding` (rounding_mode is transform's alone now).
- **Status source** (#227): `apply_status(..., source=)` stores the
  applier in the instance (`STATUS_SOURCE_KEY` `__source`; a `none`
  stack mode changes nothing), `status_apply` / `status_force` default it
  to the running action's actor (`action.ACTION_ORIGIN`), `!status apply
  ... source=`; `Match.status_source` reads it while that unit is in the
  match. `Entity.remove` scrubs it from every unit's statuses;
  `without_zone_grants` (statblocks, templates, prefabs, copies) and
  corpses strip it. A status tick's packet takes it as its default
  attacker.
- **Forecast**: steps run, then `_rollback_match`, history rewind and the
  RNG position put back; no writes, no records. The lines the steps and
  their hooks print go to a throwaway buffer and log sink (H1). In a `prepare`
  (`reactions._prepare` sets `damage.PREPARE_FORECAST`) it records per
  target `damage_raw` / `damage_taken` (healing_raw / healing_received),
  summed, and the RNG position of the first one; `_new_exchange` puts them
  in the targets' `incoming` copies (read `incoming.damage_taken.hp`:
  `reactions.IncomingDict` reads keys as attributes) and keeps
  `forecast_rng`; `_body_phase` sets the RNG there before the body (the
  dice rewind) and after it never leaves it behind where it was. A step's
  `incoming` is the packet target's own copy of the exchange whose body
  runs (`damage.PACKET_EXCHANGE`; a body part's the action affects
  reaching its body), else None (`copy_key(bystander=False)`: a splash
  beside the target read the target's copy, #6, 1315).
- **Defaults** (formula.py `_packet_defaults`): a status tick (`status:<n>`),
  a zone hook, a tile hook, else, inside the action's own programs
  (`formula.ACTION_PROGRAM`), `action.ACTION_ORIGIN` (set by run_action
  around its programs: the actor and `action:<path>`; a reaction's half is
  its own action, so the reacting unit). A passive or hook firing while an
  action runs names no source of its own (L80).
- **Surface**: `deal_damage`, `heal`, `damage_forecast`,
  `healing_forecast` (mutating), `last_damage(eid, taken|dealt)`,
  `last_healing(eid, received|given)` (read), `step_*` (mutating);
  `!ent damage` / `!ent heal` (`_ent_packet`), `!damage` / `!healing`
  (`!heal` is a common alias name; `_packet_root`: `step add | edit |
  move | rename | remove | list | info`, `explain` and `last` host-only
  reads), `!system damage|healing` (`_system_steps`), `!status
  removed_on_damage | break_at_damage | damage_filter` (level entries
  too), `status_source(eid, name)` (read). `!ent hp` stays a silent
  write (an `hp_change` log entry, no hooks).

### 7.25 The formula index

#568 (`formula_index.py`, design `docs/formula_index_design.md`, built
in three PRs: the registry with a writer per slot, the analysis,
`!search` with `replace=`, delete warnings, rewriting renames, `!func
rename`, `!var rename`, the lints, `!template usedby` / `refs all` /
`resync all`, descriptions on GM definitions; 1489-1503).
- **Slot registry:** `match_slots(m)`, `system_slots(mgr, s)` (the default
  vars rules of `logic.DEFAULT_VAR_RULES` and the look rules' JSON too, pass
  64),
  `template_slots(name, tpl, setter)`, `prefab_slots(name, pf, setter)`
  yield `Slot`s (where, text, mode eval / exec / command / table /
  selector, params,
  action_mode, lint, func_params, func_name, `write`). `write(text)`
  stores a new text through the place's own path: a unit's var through
  `write_var` (no hooks for the text itself: an `actions` / `passives`
  var is GM data), a Passive / FormulaFunction object replaced, a status
  instance with `mark_changed`, a tile with `tile_touch`, a zone with
  `zone_changed`, a corpse as a new record, team / map / match data
  through their writers, a system's rule or library entry through
  `system_rule_write` / `system_library_write` (an inherited entry
  rewritten becomes the child's own), a template or prefab into the
  working copy the caller stores. A slot without a writer (None) is
  listed as left as written. `_system_formula_slots` is the narrower list
  an import checks (carried maps of a
  template or prefab through `_saved_area_slots`, a corpse's parts through
  `corpse_slots`, 1573); `walk_data` reads data anywhere: actions, held
  passives and watchers outside the scanned roots, modifier records, looks and sprite-effect conditions,
  mount seats, hooks, `formulas` dicts (`formula_entry_slots`, #656),
  `__death_condition` / `__done_condition`, colour
  formulas, status instances, corpses, team / match / map data,
  schedules, macros, aliases, tables. Text under a formula field key
  (`FIELD_MODES`) outside a record is searched with `lint=False` (a GM's
  own data may use the word).
  Data in file form goes through `walk_file_data`: a value under `__set`
  reads as the value, a text added to a formula field (`{"__append":
  "..."}`) is a slot of its own, searched and rewritten, not linted; the
  layers written out in a marker are walked first, so a rewrite of one is
  in place before the container's values are compared with it.
- **Command text** also reads a macro's control lines (`_CONTROL_LINE_RE`)
  and a selector's comparisons (`_SELECTOR_CMP_RE`) as references, so
  search, delete warnings and `!var rename` follow them; the var functions'
  paths on a store named by an expression, a local or a move's destination
  are the store's, never a unit's (1678). A hook that runs for no unit
  (a zone's or tile's turn / round hooks, `on_expire`, a side's hooks)
  naming `self` gets a ⚠️ when stored and in lint (`selfless_note`, 1680).
- **Analysis** (`analyze(text, mode, params, func_params)`, memoized by
  text, `MEMO_LIMIT`): parses the stored text after
  `normalize_body_source` and maps spans back to the stored text
  (`_Text`: UTF-8 columns, the two-character `\n`). Records calls
  (`Call`), names in known argument positions (`Ref`, from `NAME_ARGS`:
  built-in -> {param: kind}, `_PARAM_DEFAULT_KIND` for map / team / tag
  / definition, drift-guarded at import by `name_table_drift`), var
  references (`VarRef`: `entity[X].path`, the var functions' path
  arguments with the root the first argument names, `match.` and
  `source.` / `this_action.` chains), user calls (`UserCall`, for
  following names through `!func` parameters) and what it can't follow
  (`Unfollowed`: a var read, pieces, a function's result, a payload).
  Followed (§4.5 of the design): a local assigned only literals or a
  conditional between them, a list of literals iterated / picked /
  indexed, a `!func` parameter (its kinds propagate to callers and
  through chains, `func_param_kinds`, with parameter defaults). Formula
  arguments (`schedule` bodies, `watch_add`, `passive_add` and twins)
  and `cmd()` texts are analysed nested; command text (macros, aliases,
  `cmd()`) is read for `$()` pieces, `!eval` programs and quoted
  arguments that parse, plus `macro run` / `table roll` / `prefab stamp`
  / `template spawn|give` words; holes (`$1`, `${x}`, `$id`) make a
  line's results uncertain. Tables: `@<table>` entries.
- **`!search <query> [i] [system] [templates] [prefabs] [server]
  [limit=<n>]`** (host_only, no undo step): `<text>` / `call:<fn>` /
  `var:<path>[@<unit>]` / `name:<kind>:<name>`; sections: hits (with
  how a name was found: through a local, a list, a function's
  parameter, a parameter default, uncertain command text), possible
  matches in data (values or keys equal to the name, `data_matches`),
  references the index can't follow (always counted for call / var /
  name). Rule `search_result_limit` (50, ceiling 500). `system` /
  `server` need an administrator or `systems`; refused in a team-view
  channel.
- **Copies:** `!status copy`, `!zone def copy` and `!tile def copy` name
  the copy's formulas that still name the first one and act on it
  (`_fi_copy_note`, 1689).
- **Delete warnings:** `!func`, `!status`, `!table`, `!macro`, `!watch`
  remove, `!tile def remove`, `!zone def remove`, `!template remove`,
  `!prefab remove` and the `!system func|status|zone|tile|table|macro|
  watch remove` forms refuse (❌) while stored formulas certainly use
  the entry (`_fi_still_used`, hits inside the entry's own definition
  left out), naming them; `confirm` deletes anyway (`_confirm_word`,
  with the #562 pointer for a stray word). Templates and prefabs are
  judged server-wide; a system delete judges the system's formulas and
  names its matches whose own copy uses the entry (they keep it until
  `!match sync`). After a delete, uncertain mentions and unfollowed
  references are counted (`_fi_unfollowed_note`). A system's delete and
  rename also read, and a rename rewrites, what the systems inheriting the
  entry add of their own (`_fi_heirs`, 1625).
- **Rewriting renames** (design §9; `_rename_rewrite`, every rename
  that had a note: `!status`, `!zone`, `!zone def`, `!tile def`,
  `!table`, `!macro`, `!map` rename and the `!system` forms;
  `formula_index.plan_rename` / `apply_plan`): the certain hits are
  rewritten by span, quotes kept (`_literal_edit`: a mention whose text
  isn't exactly the quoted name is left), a function's parameter default
  naming it too; command text (macros, aliases) as a whole word, listed
  apart; each result compiled before it is stored (`rewrite_problem`). The reply lists what
  was rewritten, what was left as written (a quoted mention outside a
  known position, text that can't be written), data values equal to the
  old name (possible matches, never rewritten) and the unfollowed count.
  `templates=yes` also rewrites the server templates and prefabs the
  caller may edit (old versions to the trash), before the match, so a
  unit's copy of a rewritten partial reads as back to the norm and a
  journal replay (template entries first) agrees; else they are listed. A
  system rename names the matches keeping their own copies until
  `!match sync`; a rewrite of a system rule refreshes its matches' rules.
  A differential over the suite's 23 renames found every hit the old
  quoted-text scan found. A rename of a status, zone definition or tile
  template also names the server templates and prefabs whose saved data
  (statuses, grants, immunities, zones, tiles) holds the old name
  (`_library_data_naming`; a prefab carrying its own definition isn't
  listed; 1564), and `templates=yes` moves it there (user call, 1571:
  `_SavedNamesMove` over `_saved_bodies` / `_saved_areas`, carried maps
  and a prefab's own definitions included). `_fi_rewrite_library(data=)`
  reads every entry first, then stores, partials before what is built on
  them; one that can't be stored is listed and the rest go on. A journal
  replay or rerun leaves the libraries alone (`_ReplayCtx.is_replay`).
- **`!template rename` / `!prefab rename`** list the stored formulas and
  command texts of the whole server that still name the old one, left as
  written (`_fi_renamed_note`, 1664). `formulas=yes` (user call, 1696; an
  administrator or `systems`, as `!search ... server`) rewrites them
  (`_fi_server_follow`): every match (an undo step each), every system,
  parents first (one `!system undo` step), the library entries the caller
  may edit; a bare word in a macro stays, since units are named after their
  template. The channel's match journals it as a state; another match the
  command changed gets its state before the `systems` entry
  (`mgr._journal_touched`, 1698).
- **`!func rename <name> <new_name> [templates=yes]`** (#492, 1493) and
  `!system func rename <system> <name> <new_name>`: calls, the name
  handed to map_with / filter_with / sort_by, a recursive call, macro
  `eval` lines; refused onto an existing or built-in name; the author
  record moves.
- **`!var rename <path> <new_path> [system] [templates=yes]`** (#204,
  1494-1495, `var_cmd`): every unit, part and corpse of the match, one
  undo step, silent (`_var_rename_units`: no var hooks; clamps follow,
  a partial marker records the move, corpses through new records), a
  unit already holding the new path per `var_name_collision` (refuse
  refuses the whole rename), each moved value held to the var schemas
  (refused whole, 1551); the unit path lists naming it follow
  (`_UNIT_PATH_LISTS`: `__private_vars`, `__team_private_vars`,
  `__transform_keep_vars`, every `__<rule>` / `__<rule>_add` of the
  `var_roots` rules), and a corpse's stored parts are renamed with it.
  Formulas: `entity[...]` paths at or under
  the old one and the var functions' literal paths (`plan_var_rename`;
  store and `source.` roots left alone), whole words in command text;
  computed paths counted. `system` (`systems` capability) also renames
  the system's default vars, default clamps and the rules naming var
  paths (`_VAR_LIST_RULES`: private_vars / team_private_vars, the
  description var lists, transform_keep_vars, action_container_paths,
  turnorder_tiebreak_var, the `var_roots` sources rules), its var
  schemas (their bounds too) and var labels (`_var_rename_system`, then
  `refresh_match_rules`), else names them (a private var renamed
  without them is public until they follow). Saved templates / prefabs
  whose units hold the old path are named (`_library_vars_holding`), and
  `templates=yes` moves the var there (user call, 1572, `_SavedVarsMove`:
  each saved unit read whole against the library as it was, moved with
  its marker's tracking, saved again as what differs). A partial's data
  moves where its place is known (`_partial_var_homes`: a unit's whole
  vars, or its `path`); any other is named. A unit or template that
  removed the var keeps it removed (`_removal_moved`). The library goes
  first, as a journal replay meets it. Refused: an engine var (named with
  its rule), x / y / name / map, a `__` key, a new path inside the old, a
  new path under a var holding a plain value (1572: it was replaced by a
  dict).
- **`!search <text> replace=<new> [confirm]`** (#493, 1496-1497,
  `_search_replace`, `plan_replace`): plain text, every occurrence, in
  the search's scope (the match, `system`, `templates`, `prefabs`,
  `server`); without `confirm` a preview of each changed line before and
  after, with it the rewrite: one undo step per match (the channel's
  through `_snapshot_by_args`, every other through `_note_other_match`),
  one `!system undo` step for the system, templates / prefabs to the
  trash. A rewrite that wouldn't compile as its slot runs it
  (`formula_index.compile_problem` / `rewrite_problem`: the slot's mode,
  parameters and action mode through `FormulaEngine._prepare`, a
  command's `$()` pieces and `!eval` bodies; only when the old text
  compiled, else only parsing is judged) is left and named (pass 57,
  1552: `replace=__read` stored formulas the engine refuses); the
  renames judge their rewrites the same way.
  Refused: `call:` / `var:` / `name:` queries (the renames), `i`,
  `confirm` alone, a replacement equal to the text.
- **`eval_at` paths** (#656): a literal one is a var path standing at
  `<container>.formulas.<name>` (`formula_path`, `VarRef.form`), so `var:`
  finds it and `!var rename` moves it, written without `formulas` as
  before; the status in a `'status:<name>.x'` path is a status name.
- **Carried definitions** (`prefab.collect_definitions`, §7.17) read calls,
  function values, table names and definitions named in known positions
  from the analysis (a regex for text that doesn't parse).
- **`!system lint`** (PR 3, 1498-1499, `_system_lint`) reads every
  slot of `system_slots` and `match_slots` whose `lint` flag holds:
  validation as before (`_lint_one`), plus `formula_index.lint_slot`:
  ARGUMENTS (`arity_specs`: each built-in's innermost signature through
  its `__wrapped__` chain, `map=` / `tag=` where the wrapper adds them,
  a coordinate pair not held to the required count; a `!func`'s
  parameters and defaults) and BINDINGS (`Analysis.names`: bare
  HOOK_CONTEXT names a slot reads, against `formula.HOOK_BINDINGS` for
  the slot's `hooks`; `ALWAYS_BOUND` names skipped). Slot `hooks` keys:
  a passive hook name (`passive_binding_kinds` splits a comma list),
  `event`, `tile:<hook>`, `zone:<hook>`, `status_tick`, `watcher`.
  `HOOK_BINDINGS` is checked against the fire sites by the regression
  under `FCS_BINDINGS_CHECK=1` (`logic.note_bindings` records the extras
  `_run_passive_line`, the tile / zone hook fire sites and
  `_run_status_tick` pass; `run_scenarios._bindings_check` fails on a
  name the table lacks and lists kinds the suite never reaches).
  VAR-PATH TYPOS (#279, `var_typo_findings`, `_lint_var_typos`): a read
  of `entity[...].<path>` or a var function's literal path that no unit,
  part, corpse, default var, template, prefab unit or partial holds and
  no formula writes, reported only when a held path is close
  (`near_names`, 75 %); soft reads (`var_has`, `var_get` with a default,
  `_SOFT_VAR_READS`) and `__` keys are left alone (user call: no
  report without a near name, which would flag the vars commands and
  payloads make).
- **`!template usedby <partial>`** (#370, 1500, `_usedby_text`):
  templates and prefabs built on it, directly or through another
  partial (`_partial_closure`), and for a host outside a team view the
  units and corpses holding it in the matches they host, a corpse's
  stored parts included (`_live_holders`, `_held_partials`); a player
  read. `!template refs
  all [<partial>]` (#613, host read) lists the units of the channel's
  match whose copy a resync would change (`Match.resync_preview`: what
  `resync_container` would write, through `_resync_target`, compared
  leaf by leaf, nothing written, no hooks), corpses named apart.
  `!template resync all <partial> [preview]` rebuilds every living
  unit's outermost container holding the partial (or one built on it)
  whose copy differs, all or nothing (`_rollback_match` on a refusal
  naming the unit), one undo step. `!template remove` of a partial
  units or corpses in play hold is refused until `confirm`, naming them
  (after the formula-use refusal, before the `force` one).
- **Descriptions** (#273, 1502-1503): `describe <name> [<text ...> | -]`
  on `!macro`, `!alias`, `!table`, `!func`, `!watch`, `!tile def`,
  `!zone def`, `!status` (1765) and the `!system
  alias|table|macro|func|watch|tile|zone|status` forms (`_describe_field`,
  `_describe_entry`); at most
  `logic.DESCRIPTION_MAX` (500) characters (`checked_description`);
  lists show the first line (`_description_tail`), `show` / `info` /
  `!help function` all of it. A macro, alias or table entry is its text,
  or `{body, description}` once described (`logic.entry_body`,
  `entry_description`, `make_entry`, `with_body`, `entry_from_json`;
  every reader of the text goes through `entry_body`, the table
  functions through `entry_bodies`); `FormulaFunction.description`;
  a watcher's `description` key (`watcher_definition`, `add_watcher`
  keeps the replaced one's); a tile template's, a zone definition's and a
  status's is their data's `description` (a bearer described after it got
  the status shows it too). Redefining keeps it; promote, sync,
  new matches, export / import (checked as the editors check it),
  prefabs and the journal carry it with the entry.

## 8. Open questions, planned work, deferred and rejected ideas

Check here before proposing a feature: it may be planned, deferred or
rejected already. Update this section in the PR that resolves an item.

### Undecided (ask before changing)

- **Partial references in status instances and passives** (user: discuss
  after partial templates shipped): today only var subtrees reference
  partials; statuses and passives stay template-owned.
- **Approved commands and POV:** an approved player command runs in the
  requester's channel, so its output (including hook lines naming units that
  POV can't see) shows there. On hold at the user's request.
- **Aura id reuse:** a suspended aura resumes around a later unit that takes
  the old anchor's id (§7.12). Distinguishing them needs an identity concept
  beyond ids (idea #566).
- **Path-mode snake transfer:** segments overlap early in `path` mode, so
  transferring a fresh snake can fail with "cell occupied".
- **Snake overlapping its own head:** the head passes through its own body
  by default (`segment_self_collision` off), so a segment can share the
  head's cell; a template spawn, revive or transform then puts that segment
  on the nearest free cell with a ⚠️. Whether spawns should recreate the
  overlap is open.

- **Modifier tags doing two jobs (#640)** (user: not sure yet, decide
  later): a modifier record's `tags` both gate it against the query's
  tags (a record with tags applies only to queries carrying a matching
  tag) and pick its `modifier_stack_groups` group, so a typed bonus
  (`tags: deflection`) applies only to queries that pass `deflection`.
  Proposed: a separate field (`stack_tags`) that picks the group and
  never gates.
- **Corpse targets and immunity:** `corpse` / `corpse_list` action
  targets skip the immune_to_actions_* check (a corpse's statuses are a
  snapshot; a dead flyer can be looted in melee). Kept for now, a known
  topic of debate (user: write it down).

- **W21 part 1 and part 4** (user): fully derived stats are planned
  (idea #252, when is open); loadout limits come back slightly later
  (idea #622, the proposed answers in it). Template hooks on corpses are
  on hold (idea #623).

- **Template hooks on stored snapshots** (user: discuss later): a unit
  snapshot stored in a var (`!ent store_entity_into_var`, or
  `entity_snapshot` written with a var set) carries its partial
  templates' markers, so the write fires on_template_applied for each of
  them on the unit holding the var. Passives filtered with target= /
  scope= to their own containers (`class`, `equipped`) ignore it; a
  passive with no target sees it.

- **What the formula index can't see** (user: document thoroughly; the
  full list is `docs/formula_index_design.md` §11): names built at run
  time (read from a var, joined from pieces, a function's result, a
  payload, a loop over data), names kept as data (reported as possible
  matches, never rewritten), computed var paths, function names held in
  a local, macro / alias text with holes (uncertain), undo history and
  the journal (old text), and unloaded files. #524 (unused definitions)
  is not built for this reason. A rename rewrites only the certain hits;
  every reply counts what it left and couldn't follow.

- **Dragged corpses fire no hooks** (user: a known limitation; code it
  when a game system needs it): `corpse_move` / `!ent tp <corpse>` cross
  tiles and zones without their enter / exit / stop hooks.

- **Ground has no turn or round hooks** (user: document it as a known
  limitation): a map's default ground (#472) gives its cells everything a
  placed template does but its time hooks; a GM needing them places the
  template with `!tile fill`.

- **Large match state, what is left** (user: discuss later): the
  serialization caches, diff undo and diff journal entries (#197, §7.16)
  made a command's serialization follow what it changed. Still
  whole-match: every journal segment header (the state and a copy of the
  template library); an undo's restore (`from_dict` of the whole match,
  then one cold encode). Every formula evaluation builds its namespace
  (~0.8 ms; only the `entity[self].<path> <op> <number>` shape skips it):
  a cache was approved (#197) and deferred to its own PR, because the
  builder holds per-evaluation state a shared namespace would leak between
  nested evaluations (the `map=` stack, the list budget, the once-per-
  command zone warnings, the RNG captured at build, the loop counter, the
  `!func`s and limit rules read at build); it needs that state moved to a
  per-evaluation frame and a differential harness over every function.

### Ask between tasks

Design questions the user wants raised when no other task is in flight
(not in the middle of a feature or a bugfix pass). Raise one, with its
options and a recommendation, when a task has just finished and the user
hasn't named the next.

- **Live vs materialized definition fields** (user, at #136: "for now
  live, but later we should discuss what is live and materialized"): a
  zone reads its definition's hooks, look fields, tags and grants live,
  while data and facing are copied in when the zone is made (`reapply`
  pushes them later); tile templates split the same way, and a status
  definition copies its `data` while its level entries (#259, also
  "live for now") are read live. Discuss which fields belong on which
  side, and whether a GM should choose per field.

- **#95 / #374 vision radius and initiative through formulas** (user,
  at this bundle: "save that question/discussion for later"): proposed
  `vision_radius_formula` (binding `radius`) and
  `turnorder_value_formula` (binding `value`), and whether a status
  change re-sorts the order at once while the latter isn't the default
  (else only at round end).

### Deferred (the user wants these tracked)

- **Per-server CPU work budget** (revisit before any public rollout; X4
  folded in here by the user; the pass 43 report's X4 measured the doubling case: a `!func`, event handler
  or action calling itself twice runs 2^depth times within its depth
  limit, `f(20)` 5.9 s; pass 45 bounded the move-hook case, a hook
  making two moves per level, with `move_hook_event_limit`; macros and nested batch / foreach runs now share
  macro_step_limit, the rest wait for this budget): the
  per-call limits multiply — 10,000 loop iterations × a 1,000-cell line on a
  500×500 map is still ~7 s of a frozen bot for every server. Preferred
  shape: a deterministic work counter charged per cell walked, loop
  iteration, macro step, summon and event, per server, owner-set. Needs
  careful decisions about compromises and abuse.
- **Undo history disk growth:** autosaves are diffs (#197, §7.16), a
  full state every `autosave_full_snapshot_interval`. Cell lookups read the spatial indexes (§7.1), fogged reads
  one team vision index per pass (`Match.vision_pass`), so neither costs
  cells x units; the size sweep, the watcher check and the zone-grant
  check read only what changed (#197), so a command on a board of 10,000
  units costs ~1 ms past its own work.
- **Combat layers:** armor (coverage %, directional, damage-type AR vs ARP),
  the to-hit roll (accuracy / evasion / suppression, separate from
  hit_location), AP / FP / ARC action economy (the damage pipeline,
  #25, and reactions are built, §7.23-§7.24), fancier revive (regrow from a template). Interactive Discord
  menus for `choose()` (Discord relies on `answer=` tokens today).
- **Decide later (user):** configurable side NAMES for directional prims;
  per-damage-type `to_main_percent`.
- **Multiple maps per match (#40) and nested maps (#164):** designed with
  the user over a long discussion; the agreed decisions, deferred points, build
  order and test requirements (20+ scenarios) are in
  `docs/multi_map_design.md`. Read it whole before touching either; ask
  before deviating from it. Built: step 1 (the Map model), step 2a
  (management, map vars, command map resolution, following, cross-map
  moves), step 2b (formulas), step 2c (unseen / hidden maps, board
  browsing, roster grouping; §7.8), step 2d (`transfer_entity`,
  `!match link`; §7.16) and step 3 (nested maps, §7.8). The design doc's
  §11 lists what stays deferred (vision between nested maps, ...).
- **Later:** graphics mouse select / drag and
  animation ("foreseeable future"); a per-entity ATB threshold; arbitrary /
  L-shaped footprints and footprint rotation; per-rider footprints inside a
  vehicle, shared vehicle fuel / initiative, positional cover for riders;
  `trail` segment spacing > 1; more modifier context roles; heights and 3D
  space (#37, `docs/height_design.md`, design agreed, not scheduled); vision
  caching beyond one render (idea #567); a targeting-fooling "deep
  illusion" disguise; a force / reflect status transfer.
- **Not interested yet:** branching (tree-shaped) snake bodies.

### Rejected (don't propose again)

- A universal entity AI that picks from any unit's available actions (§1;
  scripted, opt-in per-entity behaviours are allowed).
- Hex or other non-square grids (§1).
- A built-in boarding range or "mount only from an adjacent cell" rule (slot
  conditions and the GM's actions decide).
- In-chat sprite uploads (while self-hosted; revisit only with validation,
  quotas and sandboxing).
- A `block_entities` flag on sight lines ("a tiny body shouldn't block a shot
  over it" — the GM composes it).
- An "undispellable" status guard (keep such effects outside the token).
- A built-in objectives table (win conditions are composed).
- Plain-language commands, or anything else that calls a language model or a
  paid service while the bot runs (user: language models develop the bot;
  running it takes a normal computer and nothing else).
- Live-linked partial templates (materialize instead).
- An `on_facing_changed` hook; the minimap; struck idea-list items small #7,
  medium #156, large #45 (translation).

---

## 9. Final advice

Read this whole file before your first edit; the codebase has patterns, so
match them. When you finish a task, give a short, factual summary: what
shipped, the regression count, what you're unsure of. Keep this file a
reference of how things work NOW: describe new behavior in §7, move resolved
items out of §8, and put long narratives (audit passes, investigations) in
`docs/audit_history.md` or the PR description.

The user is a great collaborator — clear about goals, decisive on design,
blunt about mistakes. Build that trust by being precise and
process-disciplined. The system is fun to work on.
