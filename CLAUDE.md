# FCS_Discord_Bot — Notes for Claude

A Discord/CLI virtual tabletop for tactical RPGs, written in Python;
you'll be extending it. Read this whole file before doing anything
substantive — it captures hard-won knowledge from prior sessions that
the code alone won't teach you.

This file is the part every task needs. How each subsystem works is in
`docs/reference/`, one file per section, listed in §7. **Before you change,
audit or answer a question about a subsystem, read its file whole** (and
those of the subsystems it touches): most shipped bugs broke an invariant
written down there.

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
  `?file set` reads a number as a list index; `?file picture <path>`
  draws a small PNG (1813).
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
- **Edit forms** (#735): `?save <text>` submits the form the last `!edit`
  offered (`\n` a line break, 1808).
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
channels at once, lines sent through `/vtt` and its offers at a random
point of a line. A finding comes back with `run_discord.py <number> --seed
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

**The help pages** (`docs/help/`: commands, gamerules, functions; #700) are
written from the `!help` texts. After a change to a usage, a description, a
rule's `desc` or a formula function's docstring, run

```bash
python tools/make_reference.py
```

and commit the pages; `run_scenarios.py` fails while one is out of date.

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
cited in `docs/reference/` to match.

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
The intended differences are listed in §7.15.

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
  or a placeholder in `_TEXT_SLOTS` (elsewhere a ` # ` begins a reason)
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
- **`player_data.py`**: player data (#710, §7.1): the `player:<name>`
  stores, a command's writes waiting on its match, `settle`, `take_back`.
- **`prefab.py`**: prefabs (§7.19): `capture_prefab`, `check_prefab`, the
  `Turn` rotation / mirroring, `stamp_prefab` and its id / link remapping.
- **`reactions.py`**: the reaction exchange (#36, §7.23): `begin` (a
  typed action's prepare and before window), `open_window` / `available`
  (eligibility), `react_pick` / `react_pass` / `react_skip`, `resolve`
  (before halves, re-read, body, after window, after halves),
  `IncomingProxy`, `reactions_used`, `settle_expiry`.
- **`action_changes.py`**: `action_changes` records (#702, §7.6): which
  effects reach a unit's actions (`gather`), the changed action
  (`changed`), what a record got wrong (`record_problems`).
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
- **`editor.py`**: `!edit` (#735, §7.25): which stored text the typed words
  name, and the form a surface shows for it.
- **`tryout.py`**: `!system tryout` (§7.16): plays the channel's match in
  `!simulate`'s sandbox and reports the formulas that failed or never ran.
- **`working.py`**: `!eval show`: notes the values a formula computes and
  prints it worked out step by step (§7.7).
- **`completion.py`**: Tab completion for a typed line, shared by gui.py,
  cli.py (readline) and Discord's `/vtt`. It walks the typed words through the command's usage
  strings (`_usage_tails` / `_usage_tokens`, the stray-word check's
  tokenizer) and offers the literal words, `key=` options and names a
  placeholder takes (`_slot_names`: unit ids filtered by the channel's POV,
  templates, rules, var paths one segment at a time, ...). Read-only.
- **`sprite_files.py`**: `!sprite` (#698, §7.15): the pictures a server
  has, the ones its data asks for and lacks, the shared loaders.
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
  `offer_choice` / `offer_actions` (#633), `offer_editor` (`!edit`, #735),
  `post_picture` (`!sprite show`, #698), `post_text_file` (a long text asked
  for whole, `!system info <system> full`, §7.15),
  `retire_server_boards`, `post_to_channel` (a post to another channel of
  the server: a reaction window, §7.23), `send_approval` (a request with
  its buttons, `channel_key=` in the GM channel, §7.14), `in_channel` (this
  ctx posting elsewhere). The Discord adapter also routes `!<alias>`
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
- **`README.md`**, **`requirements.txt`**: what a newcomer and a host read.
  A change to how the bot is started, invited, configured or stored goes
  there too.
- **`docs/help/`**: the reference pages `tools/make_reference.py` writes
  (§2); never edited by hand.
- **`docs/reference/`**: how each subsystem works, one file per section (§7).
- **`docs/audit_history.md`**: the narratives of audit passes 2-77 — what was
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
  its known limitations (§11 there); built (§7.25).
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

### Servers, storage and files

Read `docs/reference/3-servers-storage-files.md` ("Server workspaces", "Role
capabilities", "Persistence: the data folder", "Startup and lazy servers",
"Disk access") before touching `storage.py`, `Workspaces`, an admin or
capability check, a wipe, a backup, or a command that reads or writes a file.
What every task meets:
- **One workspace per Discord server:** a `MatchManager` with its own systems,
  matches, saves folder and command lock. Nothing names another server's data.
- **Server-wide commands** (`!system` edits, `!store`, `!run`, `!server wipe`,
  ...) need an administrator or the role capability for them; hosting a match
  isn't enough (`_admin_required`, `_capability_needed`, checked in both
  `CommandRegistry.run` and `dispatch_no_snapshot`). A command naming another
  match goes through `require_target_host`.
- **One process, one event loop for every server:** anything whose cost
  follows a user's numbers is clipped to the map or charged to a limit rule,
  and a limit rule carries a ceiling (`"ceiling": True`) only the bot owner
  raises.
- **Every top-level command commits** (`persist_workspace` →
  `Storage.commit`): only changed files are rewritten, each by temp file and
  rename. A commit that grows past a size limit first cuts old versions and
  autosaves; when that can't make room, the server goes back to what is on disk.
- **Host files only through `saves_path`** (the server's saves folder, no
  `..`, absolute paths or links out of it), listed in `_admin_required`.

---

## 4. The formula sandbox

Read `docs/reference/4-formula-sandbox.md` before changing the language, a
validator, a namespace, a hint or a resource bound in `formula.py`. What every
task meets:
- **Two modes.** EXPRESSIONS (conditions, modifier values, watcher
  conditions, `$()` arguments) can't assign and only read. PROGRAMS (passives,
  ticks, watcher effects, `!func` bodies, status hooks, actions) can assign,
  and bind bare-name locals that live until the formula ends.
- **Banned:** `while`, comprehensions, `import`, `try`, `with`, `def` /
  `class`, slices, chained assignment, and `lambda` outside `map_with` /
  `filter_with` / `sort_by`. A `for` iterates only a loopable function
  (`range(...)`, `each(value)`, `entities_within(...)`, ...).
- **`entity[X].path`** reads and writes a unit's vars; a bare name that is no
  token, local or binding is a literal unit id. `x`, `y`, `name` and `map` are
  reserved paths.
- **Values are JSON only**, stored as deep copies with string keys.
  Coordinates are lists, `[x, y]` or `[x, y, map]`, 1-based.
- **Cost is bounded** by `formula_loop_limit`, `formula_size_limit`,
  `formula_cell_limit` and `sight_check_limit`; a new function charges the one
  that fits its work.
- **Action mode** adds `source.` / `args.` / `target.` by attribute and
  `cmd`, `fail`, `choose`, `choose_number`.
- **Bodies typed in chat** hold a literal backslash-n:
  `formula.normalize_body_source`.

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
  of a tagged message (`soft_breaks`, §7.11). See §7.14.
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

`docs/reference/5-audit-toolkit.md` describes some seventy harnesses that found
real bugs (chaos boards, leak and oracle detectors, differentials, fuzzers,
parity checks), with the passes that used them. Read it before an audit pass,
and when another part of this file names a harness (the POV leak detector, the
formula-text leak probe, the replay differential, the renderer parity). Three
are kept in the repo: `run_commands.py`, `run_discord.py`, `run_disk.py` (§2).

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
   limitations and follow-ups. Update the subsystem's file (§7)
   and §8 in the same PR.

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

Each file says how that part of the engine works NOW, with the invariants that
bit before. "§7.16" anywhere (this file, the code, the docs) means the file
whose name starts with `7.16-`. Rule details live in RULES_REGISTRY
descriptions; scenario ranges point at working examples. Standing direction
from the user: **more gamerules, fewer hardcodes**.

| Section | File in `docs/reference/` | Read it before touching |
|---|---|---|
| §7.1 | `7.1-units-vars-stores.md` | units, vars, `write_var`, var-name rules, ids, clamps, aliveness, var schemas, data warnings, stores (team / zone / map / match / player), container helpers, summons, clones, spatial indexes, shields |
| §7.2 | `7.2-passives-hooks-events.md` | passives (own, global, team, default, held), every hook and its bindings, hook chains and limits, template hooks, movement context, events, watchers, `say()` lines, schedules |
| §7.3 | `7.3-turns-rounds-atb.md` | turn order, rounds, extra and group turns, forecast, cooldown and tick clocks, ATB, team turns, scratch vars, pause, reminders |
| §7.4 | `7.4-statuses.md` | definitions and instances, stacking and layers, durations, ticks, resistance and immunity, team statuses, suppression, restrictions, taunt and fear, levels, looks, visibility |
| §7.5 | `7.5-modifiers.md` | modifier records, the fold, team records, stack groups |
| §7.6 | `7.6-actions-choices.md` | `run_action`, targets, conditions and refusals, tags, cooldowns, own-turn actions, choices and menus, dice lines, zone / status / rider actions |
| §7.7 | `7.7-command-scripting.md` | how a typed line is read, `$()`, batches, macros, `!run`, sweeps, `!find` and selectors, aliases, `!dry`, `!at`, `!simulate`, `!again`, reasons, forgiving forms, refusals and suggestions |
| §7.8 | `7.8-maps-geometry-movement.md` | maps and `map=`, nested and carried maps, voids, movement verbs, blocking, facing, sides and flanking, distance metrics, shapes, lines, cones, coverage |
| §7.9 | `7.9-multi-tile-bodies.md` | footprints and which cell counts for what |
| §7.10 | `7.10-parts-segments-mounts.md` | body parts (glued, located, region), turning, damage to parts, snakes, mounts, riders, wrecks |
| §7.11 | `7.11-death-corpses-transform.md` | death pipeline, kill credit, corpses, revive, transform, disguise, outcome |
| §7.12 | `7.12-zones-tiles-auras.md` | tiles, templates, ground, zones, definitions, lifetimes, owners, moving zones, auras, grants of statuses, draw layers |
| §7.13 | `7.13-vision-fog-los.md` | visibility conditions, fog, opacity, sight functions |
| §7.14 | `7.14-access-approvals-pov.md` | the access gate, overrides, approvals, hosts, team views and what they hide |
| §7.15 | `7.15-rendering.md` | text and image maps, viewport, boards, legends, colours, sprite effects, name sprites, looks; the intended text / image differences |
| §7.16 | `7.16-matches-systems-history.md` | matches, systems, inheritance, libraries, undo, journal, replay, rerun, dice and tables, transfers, serialization caches, crash log |
| §7.17 | `7.17-entity-templates.md` | saved units, folders, spawning, args and code, overrides, carried definitions, privacy |
| §7.18 | `7.18-partial-templates.md` | var subtrees, markers, tracking, resync, layers, change words, give args, pinning |
| §7.19 | `7.19-prefabs.md` | saved rectangles, stamping, turning, ids |
| §7.20 | `7.20-tags.md` | the one filter rule, unit / container / team / map / library tags, vocabulary |
| §7.21 | `7.21-sizes.md` | size numbers, categories, totals |
| §7.22 | `7.22-reading-a-unit.md` | `!ent info`, descriptions, var labels, private vars and data |
| §7.23 | `7.23-reactions.md` | exchanges, windows, picks, resolution |
| §7.24 | `7.24-damage-pipeline.md` | packets, steps, writes, lines, body-part shares, forecast |
| §7.25 | `7.25-formula-index.md` | slot registry, `!search`, delete warnings, rewriting renames, lints |

**Keeping it current:** a change in behaviour updates its subsystem's file in
the same PR, in the section's own words and place. This file changes only when
a design rule, a process step, a chokepoint, a bug class, an open question or a
line of the index above does (user direction: it holds the essentials, since
every request carries it). A text that only one subsystem needs goes into that
subsystem's file.

---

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
shipped, the regression count, what you're unsure of. Describe new behavior in
its subsystem's file (§7), keep this one to what every task needs, move
resolved items out of §8, and put long narratives (audit passes,
investigations) in `docs/audit_history.md` or the PR description.

The user is a great collaborator — clear about goals, decisive on design,
blunt about mistakes. Build that trust by being precise and
process-disciplined. The system is fun to work on.
