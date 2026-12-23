# The formula index (#568) and what builds on it: agreed design

Status: design agreed with the user (every question below answered in
chat, mostly as recommended) and built: PR 1 (the registry, the
analysis, `!search`, delete warnings), PR 2 (a writer per slot,
rewriting renames, `!func rename`, `!var rename`, `replace=`) and PR 3
(`!system lint` over the whole registry with the argument, binding and
var-path typo checks, `!template usedby`, `refs all` / `resync all`,
descriptions on GM definitions); CLAUDE.md §7.25. §10.5 lists the choices
made while building PR 3. Read this whole file before touching any part of it. §11 lists
what the index can't see: every feature built on it inherits those
limits, and each one says so in its help and its replies.

The bundle:

- **#568 the index itself:** one registry of every place a formula is
  stored, and one analysis that reads each stored formula once and says
  what it refers to.
- Built on it: **#203** where-used search (`!search`), delete warnings,
  rename notes, then **#492** `!func rename` and rewriting renames,
  **#204** `!var rename`, **#493** replace across formulas, then the lints
  **#279** (var-path typos) and **#427** (arity and bindings).
- Riding along in the last PR: **#370** `!template usedby`, **#613**
  rolling out a partial's edit, **#273** descriptions on GM definitions.
- **Not built: #524 unused definitions** (user call). A name a formula
  builds at run time can't be followed (§4.5), so a definition used only
  that way would be reported unused, and a GM trusting the report could
  delete something still needed. The entry stays on the idea list with
  that reason.

## 1. Why

Today each consumer of stored formulas walks its own partial list:

- `!system lint` reads `_match_formula_slots` / `_system_formula_slots`
  (vtt_commands.py) and finds an unknown function by matching the
  compiler's error text.
- The rename notes (`_mentions_note`) search those slots for the exact
  text `'old'` / `"old"`, list up to 8 hits and rewrite nothing. A name
  built from pieces is missed without notice; `say('burn')` is a false
  hit.
- A prefab save finds the functions its contents call with a regex for
  `name(` (`prefab._used_funcs`, now `prefab.collect_definitions`).
- `!func remove` deletes a function its callers still use, silently.
- The formula-text hiding (`_FORMULA_FIELD_KEYS`) keeps a fourth list of
  where formulas live.

Slots missing from every list today: modifier value / condition, mount
slot condition / cost, colour formulas, `__death_condition` /
`__done_condition`, look and sprite-effect conditions, schedule bodies,
macros, aliases, templates, prefabs, zone `move_block`, status
`suspended_while` / `visibility_condition`, an action's `cooldown` and
`list_note`, zone actions.

## 2. Decisions (questions 1-19 as answered)

| # | Question | Answer |
|---|---|---|
| 1 | Split | Three PRs (§12). |
| 2 | Cache or on demand | On demand per query, with a parse memo keyed by formula text (§4.1). No dirty-marked cache until a query is measured slow. |
| 3 | What counts as a reference | Calls; function names passed to `map_with` / `filter_with` / `sort_by`; var paths through `entity[x]` and the var functions; quoted names in known argument positions, from a function → argument → kind table with a drift guard (§4.3). |
| 4 | Names built at run time | Follow the simple cases (§4.5), list every reference it can't follow with its location and line, report data values equal to the name as possible matches without rewriting them. Limits documented thoroughly (§11). |
| 5 | Formulas inside strings | Read inside `schedule` / `schedule_on` bodies, `watch_add`, the `passive_add` family and `cmd('...')`; command lines (in `cmd()`, macros, aliases) read for their `$()` pieces and formula arguments; results from text with `$1` holes marked uncertain (§4.6). |
| 6 | Scope | Default the channel's match (units, corpses, statuses, zones, tiles, items, held passives and watchers, its copies of the libraries); `system`, `templates`, `prefabs`, `server` widen it (§5). |
| 7 | Access | Hosts of the channel's match; administrators for `system` and `server`; refused in a team-view channel (§5). |
| 8 | Search command | `!search <text>`, modes `call:` / `var:` / `name:<kind>:`, hits with location, line number and line, rule `search_result_limit` (§6). |
| 9 | Deleting something in use | Every library delete refuses until `confirm`, naming the users; a system-level delete also names its matches' copies (§7). |
| 10 | What a rename rewrites | Known positions by character span; macro and alias lines by whole word, listed apart; other quoted text listed, left as written (§9). |
| 11 | Templates and prefabs on a rename | Listed by default; `templates=yes` rewrites the ones the caller may edit (old versions to the trash) (§9.4). |
| 12 | Formulas held on units | Rewritten through `write_var`, in the rename's undo step; partial-template marks behave as for any write (§9.3). |
| 13 | `!var rename` | Units, parts, corpses, default vars, clamp paths, var-list rules, formula paths by span; templates as in 11 (§9.6). |
| 14 | Replace | `!search <text> replace=<new>` previews, `confirm` applies, one undo step (§9.7). |
| 15 | #279 | A path is known when a default var, a unit / part / corpse, a template or any formula's write holds it (§10.1). |
| 16 | #427 | Arity from signatures; a table of the bindings each hook supplies, drift-guarded (§10.2). |
| 17 | #524 | Not built (above). |
| 18 | #370, #613 | As in their entries (§10.3). |
| 19 | #273 | Macros, aliases and tables become records; `describe` on the definition commands (§10.4). |

## 3. The slot registry

One generator, `formula_slots(scope)`, yields every stored formula of a
scope as a `Slot`:

- `where`: the label replies print (`` `gob` action `slash` body ``,
  ``status `burn` on_removed hook``, ``tile (3,4) on `deck` block``).
- `text`: the stored text.
- `mode`: `eval` (an expression) or `exec` (a program), or `command`
  for macro lines, alias expansions and `cmd()` strings (§4.6).
- `params`: the extra names the formula may read (a `!func`'s
  parameters, an action body's prepare locals, attribute roots).
- `action_mode`: as `_lint_one` takes it today (True, False, `"attr"`).
- `hook`: the hook or slot kind whose bindings it runs with (§10.2):
  `on_turn_start`, `action_body`, `block_condition`, `modifier_value`, ...
- `owner`: what holds it, for scope filtering and for writing it back:
  (`match`, id) with a unit / corpse / team / zone / tile / definition
  sub-owner, (`system`, name), (`template`, name), (`prefab`, name).
- `writer`: PR 2. The function that stores a new text through the
  owner's chokepoint (§9.2).

What it covers, by owner:

- **Match:** `!func`s; global, team, unit and default-copied passives
  (formula and condition) and held passives (items, statuses); unit
  actions of every kind (body, prepare, cost, affects, target_condition,
  condition, list_note, cooldown when a formula, reaction halves,
  condition, auto_when), seat actions, status actions, zone actions;
  watchers (match, per-unit, held by units, items, statuses, team data);
  status definitions (tick, hooks, `_unless` fields, suspended_while,
  visibility_condition, level entries, aura none); tile templates and
  tiles (hooks, block, opaque, grant_condition, looks conditions, effect
  conditions); zone definitions and zones (hooks, block, opaque,
  move_block, grant_condition, looks and effect conditions, actions);
  damage and healing steps; modifier records anywhere they are gathered
  (value, condition, priority when a formula); mount slots (condition,
  cost, death_effect); unit formula vars (`color` when a formula,
  `__death_condition`, `__done_condition`, the per-unit vehicle death
  effects, `looks` conditions, sprite-effect conditions); schedules
  (bodies); macros and aliases (command text); corpses' snapshots (the
  same unit slots, labelled as the corpse).
- **System:** formula rules; default passives; every library
  (`SYSTEM_LIBRARIES`) the same way as a match's copy; aliases, macros.
- **Templates and prefabs:** an entity template's unit slots as above
  (parts included), `on_spawn`; a partial's data walked for formula
  fields, `on_give`; a prefab's units, tiles, zones and carried
  definitions.

The unit-data walk is generic: a text value under a formula field key
(`_FORMULA_FIELD_KEYS`, which becomes the registry's own list) or inside
a `hooks` dict is a slot; a `modifiers` record's `value` / `condition`;
a `looks` entry's `condition`. Templates and prefabs reuse it on their
stored dicts.

Shared users after PR 1: the rename notes, `!search`, the delete
warnings and `prefab.collect_definitions`. `!system lint` keeps reading the
older generators' slots (their labels are unchanged inside the
registry) and moves to the whole registry in PR 3, with the bindings
table of §10.2: the slots the older generators never read (modifier
values, effect conditions, ...) run with bindings lint can't check
without that table. The formula-text
hiding keeps its key-based test (it judges a value by its path, not by
enumerating) and the registry's key list replaces `_FORMULA_FIELD_KEYS`,
so both read one list.

**The marker test** (the formula-text leak probe of CLAUDE.md §5 turned
into a kept check): a board with a distinct marker text in every slot
kind above; a test asserts `formula_slots` yields each marker exactly
once with the expected `where` and `mode`. A new place that stores
formulas without a registry entry fails it once its marker is added; the
checklist in CLAUDE.md §2 gains "a new formula slot: add it to the
registry and the marker test".

## 4. The analysis

### 4.1 Parsing

- The text is parsed as stored, after `normalize_body_source` (a chat
  body's literal `\n`), with Python's `ast` in the slot's mode. The
  engine's sugar parses as Python already (`+=`, `x[i]`, f-strings,
  `:=`, `return` at module level, `true` / `false` / `none` as names);
  the index reads it before the engine's transformers, so every span
  refers to the GM's text.
- **Spans** are character offsets into the stored text. `ast` gives
  line and column in UTF-8 bytes; the analysis converts per line (a
  name in a line holding `é` before it would otherwise be off).
- **Memo:** `(text, mode, action_mode)` → the analysis result, in a
  bounded dict (an owner limit, `formula_index_memo_entries`, default
  5000), process-wide. A thousand units from one template share their
  bodies' analysis. Results are immutable tuples, so sharing is safe.
- A text that doesn't parse gives an empty result with its syntax error;
  `!search` plain-text mode still finds text in it.

### 4.2 What one analysis records

- **Calls:** each `name(...)` with the name's span, its argument count
  and keywords (for #427), and whether the name is a built-in, a
  formula function of the scope, an action builtin or unknown.
- **Function names as values:** the function argument of `map_with`,
  `filter_with`, `sort_by` when it is a quoted name.
- **Var references:** `entity[X].a.b` reads and writes (an augmented
  assignment is both), with X classified as a literal unit id, a token
  (`self`, `this`, `current`, `parent`), a binding of the slot's hook, a
  local or loop variable, or a parameter; the var functions' path
  arguments (`var_get(e, 'a.b')`, `var_set`, `var_add`, `item_add`, ...,
  from the name table, kind `var_path`); `source.a.b` / `this_action.x`
  attribute chains in action mode (recorded as container paths, kind
  `source_path`); `match.a` / `match_var_get('a')` (match vars).
  The span covers the path text, for #204's rewrites.
- **Names:** quoted literals in known argument positions (§4.3) with
  their kind, value and span.
- **Locals and assignments** needed by §4.5.
- **Nested texts:** strings carrying formulas or commands (§4.6),
  analysed recursively with their offset into the outer text.

### 4.3 The name table

`formula.NAME_ARGS`: built-in function → {parameter: kind}, covering
every parameter that takes a name. The kinds:

`function`, `status`, `table`, `zone`, `zone_def`, `tile_template`,
`template`, `prefab`, `event`, `tag` (a tag or a tag filter), `macro`,
`watcher`, `schedule`, `map`, `team`, `group`, `action`, `var_path`,
`rule`, `passive`, `formula` (the argument is itself a formula text,
§4.6), `command` (a command line, §4.6).

The **drift guard** (import time, beside the ARG_SAFE / ARG_MUTATING
one): every match function whose signature has a parameter whose name
suggests a name (`status`, `name`, `template`, `table`, `zone`,
`definition`, `prefab`, `event`, `tag`, `macro`, `watcher`, `map`,
`team`, `group`, `action`, `path`, `formula`, `body`, `fn`, `func`,
`rule`, ...) must list it in `NAME_ARGS`, with `None` for one that
isn't a name of a stored thing (`say(..., name=value)`). A new function
can't ship unclassified.

### 4.4 Matching a query

- `call:<fn>` → calls of `fn` plus its quoted uses as a function value.
- `var:<path>` → var references whose path equals the query or lies
  under it (`var:inventory` finds `inventory.potion.amount`), any root
  kind; `var:<path>@<unit>` narrows to references whose X is that
  literal id or a token / binding (which can be any unit; marked so).
- `name:<kind>:<name>` → names of that kind with that value, plus
  references followed through §4.5, plus `call:` when the kind is
  `function`.
- Plain `<text>` → the text anywhere in a slot (case-sensitive; `i=`
  for insensitive), including text that doesn't parse.

### 4.5 Names built at run time (question 4)

**Followed:**

1. A local whose every assignment in the formula is a literal, or a
   conditional between literals (`which = 'burn' if hot else 'chill'`):
   each literal counts at its own span.
2. A list or dict of literals that is iterated, picked from or indexed
   (`for s in each(['burn', 'chill'])`, `pick([...])`, `[..][i]`).
3. `!func` parameters, one level at a time: when function `f` passes its
   parameter `p` to a position of kind K, `p` becomes a kind-K position
   of `f` for its callers, so `f(self, 'burn')` is a use of `burn`;
   repeated until nothing new turns up, so chains work. A parameter
   default (`p='burn'`) counts too.

A followed literal has a span, so PR 2's renames rewrite it. When that
local also reaches something else (`say(which)`), the rename report says
the text changed there too.

**Not followed, listed:** every remaining reference in a known position
whose value isn't one of the above: a var read, joined pieces, a
function's result, `args` / event payload / `incoming` values, a loop
over data. Each query, delete warning and rename report ends with a
section "references the index can't follow" (location and line, capped
like the hits) and a count.

**Possible matches in data:** unit, corpse, team, match, map, zone and
tile data values exactly equal to the queried name, listed as "possible"
(a var that holds the same word for another reason shows up too), never
rewritten. The engine's own status fields (`status_immune`,
`status_resist`, `__status_redirect`) keep being renamed as today.

### 4.6 Formulas and commands inside strings

- **Formula arguments** (kind `formula` in the name table): the body of
  `schedule` / `schedule_on`, `watch_add`'s condition and effect, the
  formula and condition of `passive_add` / `gpassive_add` /
  `team_passive_add`. A literal is analysed
  as a nested formula; a computed one is listed as unfollowed.
- **Command lines** (kind `command`: `cmd('...')`; macro lines; alias
  expansions): each `$()` piece is an expression; an `!eval` line's
  program is analysed as one; every other quoted argument that parses is
  analysed as a program (a quoted formula of `!passive add`, `!watch
  add`, ...); the words after `macro run`, `table roll`, `prefab stamp`,
  `template spawn` and `template give` name a macro, table, prefab or
  template. Any other whole-word mention of a queried name in command
  text is an uncertain hit (§6).
- **Holes:** text holding `$1`, `$@`, `${name}`, `$id` and the other
  macro / sweep tokens is analysed with each hole replaced by a
  placeholder name; every result from it is marked **uncertain** in
  replies, and PR 2 rewrites it only by whole word (question 10).

## 5. Scopes and access

- **Scope words** (questions 6, 7): none = the channel's match with
  everything it holds; `system` adds its system chain (rules, default
  passives, libraries, aliases, macros); `templates` / `prefabs` add the
  server libraries filtered through the caller's template viewer (§7.17
  of CLAUDE.md: private and creator-level templates the caller can't
  read stay out); `server` adds every match of the server. `match=<id>`
  names another match (needs host there, `require_target_host`).
- **Who:** hosts of the channel's match for the match scope; `system`
  and `server` need an administrator (or the `systems` capability);
  `templates` / `prefabs` need what reading those libraries needs.
- **Team-view channels:** refused outright (a host's reply there shows
  formula text and unit ids to the players reading it), with the usual
  note naming a channel without a team view.

## 6. `!search` (#203, PR 1)

```
!search <query> [i] [system] [templates] [prefabs] [server] [limit=<n>]
  <query>: <text> | call:<fn> | var:<path>[@<unit>] | name:<kind>:<name>
```

- A hit prints `where`, the line number and the line; how a name was
  found follows it: `(through a local)`, `(from a list)`, `(through a
  function's parameter)`, `(a parameter default)`, `(uncertain: command
  text)`; a var hit that writes ends with `(writes)` (a line reading and
  writing the path is one hit).
- Sections in order: hits; "possible matches in data" (name modes);
  "references the index can't follow" (name and call modes); each capped,
  with "(+N more)".
- `search_result_limit` (rule, default 50, int, ceiling 500): hits per
  section; `limit=` lowers it for one query.
- A host read: never an undo step, never journaled (`_JOURNAL_READS`),
  `READ_ONLY_SUBCOMMANDS` doesn't list it (players are refused).
- Tab completion of the mode words and kinds is not built yet (the
  query is a free slot).

## 7. Delete warnings (question 9, PR 1)

Each library delete that can leave references behind runs a `name:`
query over its scope first. When a certain reference uses the name
(followed references included; a whole-word mention in macro or alias
text is uncertain and only counted), the delete refuses with ❌ (a
strict batch stops), naming the users (capped by
`search_result_limit`), the uncertain mentions and the unfollowed
count, and `confirm` goes ahead; after a delete the reply counts the
uncertain and unfollowed references that may have used it. Hits inside
the entry's own definition (a function calling itself, a status's tick
naming the status) go with it and don't count:

- `!func remove`, `!status remove` (a definition), `!table remove`,
  `!macro remove`, `!zone def remove` (which already refuses for live
  zones; it gains formula users), `!tile def remove` (likewise),
  `!watch remove` (`watch_remove` callers), `!prefab remove`,
  `!template remove` (formula users; partial holders are §10.3).
- The `!system` forms judge the system's own formulas and name each
  match of the system whose own copy uses the entry (those matches keep
  their copy until `!match sync`, so their formulas don't break by the
  system's delete).
- A formula-driven delete (`watch_remove(name)` in a formula) isn't
  checked (it runs mid-game; the GM chose it).

## 8. Rename notes from the index (PR 1)

The renames that exist today (`!status rename`, `!zone rename`, `!zone
def rename`, `!tile def rename`, `!table rename`, `!macro rename`, their
`!system` forms, template and prefab renames) report through the index
in PR 1: the references in known positions (which PR 2 will rewrite),
the uncertain ones, the possible data matches and the unfollowed count.
`_mentions_note` goes; its hits are a subset of the index's, checked by
a differential over every rename the scenario suite runs (§13).

## 9. Rewriting (PR 2)

### 9.1 Span edits

A rewrite edits the stored text by span: the replacements of one slot
are applied right to left on the text as stored, so the rest of the GM's
text stays byte for byte (spacing, comments in the form of strings,
quotes of either kind kept: `'burn'` → `'scorch'`, `"burn"` →
`"scorch"`). The result is parsed again and analysed; a rewrite that
changes anything but the targeted spans is refused as an engine bug.

### 9.2 Writers

Each slot kind gets a writer through its owner's chokepoint: unit vars
through `write_var` (§9.3), status definitions through the definition
editors, tiles through `tile_touch` paths, zones through the zone
setters (`zone_changed`), library entries through
`system_library_write`, rules through `system_rule_write`, passives
through their records (`mark_changed`), schedules and watchers through
their stores. The serialization-cache and spatial checklist of CLAUDE.md
§2 applies to each.

### 9.3 Formulas held on units (question 12)

Rewritten through `write_var`, inside the rename's undo step. A formula
a unit has from a partial template is then marked as changed in the
marker (a value differing from the base), unless the template is
rewritten too (`templates=yes`): its value then equals the base again
and the mark clears ("back to the norm", §7.18). The rename report names
the units whose marks changed.

### 9.4 Templates and prefabs (question 11)

Listed by default: they are server-wide and may belong to a system whose
same-named function is another function. `templates=yes` (and
`prefabs=yes`) rewrite those the caller may edit (saver, capability or
administrator), each old version kept in the library trash, noted in
`!server audit`; one the caller can't edit stays listed. Their saved
data follows too (user call, after pass 59): the statuses, grants, zones
and tiles naming a renamed status, zone definition or tile template, and
the var a `!var rename` moves.

### 9.5 Renames

- **`!func rename <old> <new>`** (#492) and `!system func rename`: calls
  and function-value names rewritten by span, macro and alias lines by
  whole word (listed apart), other quoted mentions listed; refused when
  `new` is taken or reserved.
- **The existing renames** (status, zone, zone definition, tile
  template, table, macro, and their system forms) rewrite known
  positions as above, where today they only list.
- One undo step per match scope; a system rename is one `!system undo`
  step covering the system's own formulas.

### 9.6 `!var rename <old.path> <new.path>` (#204, question 13)

One undo step: every unit, part and corpse of the match (partial markers
record the move, as `rename_unit_vars` does for var-name rules); the
system's `default_entity_vars` and clamp paths when `system` is given
(an administrator), else the match's own clamps; entries of
`private_vars`, `team_private_vars` and the `entity_description_*_vars`
rules naming the path (system scope); formula var references with that
path rewritten by span. A computed path (`var_get(self, p)`) is listed
unfollowed. Refused when a unit already holds `new.path` under
`var_name_collision refuse`, following that rule otherwise. Templates as
in §9.4. An engine var (a VAR_NAME_RULES name) is refused, pointing at
the rule.

### 9.7 Replace (#493, question 14)

`!search <text> replace=<new> [scope words]` prints the preview (each
slot's line before and after); the same command with `confirm` applies
it as one undo step per match scope (one `!system undo` step for the
system scope). Plain text, every occurrence, refused when a changed
formula no longer parses (named). Templates and prefabs as in §9.4.

## 10. Lints and library bookkeeping (PR 3)

### 10.1 Var-path typos (#279)

`!system lint` gains a section: var reads (`entity[...]` paths, the var
functions' path arguments) whose path no source holds: not a default
var, not held by any unit / part / corpse of the system's matches, not
in any template readable to the caller, and not written by any formula
of the scope (a var made by a formula isn't a typo). Each is reported
with its slot and a close known path (`near_names`). Paths under a
container read with `get(..., default)` and reads guarded by `var_has`
in the same formula are skipped.

### 10.2 Arity and bindings (#427)

- **Arity:** calls of built-ins and `!func`s against their signatures
  (positional count, unknown keywords, missing required ones).
- **Bindings:** `formula.HOOK_BINDINGS`: hook / slot kind → the
  HOOK_CONTEXT names its fire sites supply. A name read in a slot whose
  hook never supplies it (`killer` in an `on_turn_start` passive) is
  reported. The table is written once; a regression-time check records,
  for every hook fired in the scenario suite, the extras actually passed
  and fails when they differ from the table.

### 10.3 `!template usedby` (#370) and rolling out an edit (#613)

- `!template usedby <partial>`: templates and prefabs referencing it
  (any reader of the partial); live units holding it, grouped by match,
  only to that match's host outside a team view.
- `!template refs all [partial]`: units of the channel's match whose
  copy differs from the library's current version, judged by a trial
  resync rolled back.
- `!template resync all <partial> [preview]`: resyncs them all or
  nothing, one undo step, each keeping its own changes as the one-unit
  form does; `preview` lists the paths each would change. Living units;
  corpses named.
- `!template remove` of a partial that live units hold refuses until
  `confirm`, naming them.

### 10.4 Descriptions on GM definitions (#273)

Macros, aliases and tables become records (`{body, description}`);
functions, watchers, tile templates and zone definitions gain a
`description` field. `describe <name> [<text> | -]` on `!func`,
`!macro`, `!alias`, `!table`, `!watch`, `!tile def`, `!zone def` and
their `!system` forms; at most 500 characters; lists show the first
line, `!help function` shows a `!func`'s. Promote, sync, import, export,
prefabs and the journal carry it.

### 10.5 Choices made while building PR 3

- **Typos need a near name.** A read whose path nothing holds or writes
  is reported only when a held path is close to it (`near_names`,
  75 %). A path close to nothing is more often a var a command, a
  payload or a hook makes, which the index can't see: over the
  scenario suite the unfiltered check reported 12 such reads, all of
  them deliberate or made by commands, and no near-name report was
  wrong.
- **Known paths** are the default vars, every unit, part and corpse of
  the system's matches, entity templates (their parts too), prefab
  units, a partial's data under any path (and under its own `path`
  metadata), the engine's var names, and any path a formula writes.
  A read guarded in the same formula (`var_has`, `var_get` with a
  default, the other soft readers) is left alone.
- **HOOK_BINDINGS** (formula.py) keys: each passive hook name, `event`,
  `tile:<hook>`, `zone:<hook>`, `status_tick`, `watcher`. The run under
  `FCS_BINDINGS_CHECK=1` records the extras every fire site passes and
  fails on a name the table lacks (63 kinds reached, 0 mismatches when
  it shipped); a kind the suite never reaches is listed.
- **Arity** reads each built-in's innermost signature through its
  `__wrapped__` chain, plus `map=` / `tag=` where the wrapper adds them;
  a function taking an `[x, y]` coordinate for a pair isn't held to its
  required count. A `!func` uses its parameters and defaults.
- **Lint scope:** `!system lint` now reads every slot whose `lint` flag
  is set (text under a formula key in a GM's own data is searched, never
  linted), so it also reports validation errors in modifier values,
  looks, colours and `__death_condition` that it skipped before.
- **`resync all`** judges each container by what a resync would write
  (`Match.resync_preview`, nothing changed) rather than by a trial
  resync rolled back: a trial would fire template hooks. The run itself
  is one rollback on any refusal.
- **Descriptions** of macros, aliases and tables are records only once
  described; an undescribed one stays its text, so files written before
  load unchanged. A tile template's and a zone definition's description
  is their data's `description` (the field their player descriptions
  already read): one description per definition.

## 11. Known limitations (documented in every feature's help)

The index reads stored text without running it. It cannot see:

1. **Names decided by game state:** a name read from a var
   (`status_apply(self, entity[self].element)`), built from pieces
   (`'bu' + 'rn'`, `fmt('{}_burn', x)`), returned by a function
   (`pick(statuses_with_tag('fire'))`), carried by `args`, an event
   payload or `incoming`, or produced by a loop over data. Listed as
   unfollowed; renames leave them; delete warnings can't name them.
2. **Names stored as data:** a unit var `element: 'burn'`, a table
   entry, a match var. Reported as possible matches only, never
   rewritten (a var holding the same word for another reason would be
   corrupted).
3. **Computed var paths:** `var_get(self, p)` with `p` built at run
   time; `!var rename` lists and leaves them.
4. **Function values not quoted:** `map_with(items, f)` where `f` is a
   local holding a name.
5. **Macro and alias text with holes:** results are uncertain; renames
   there are whole-word text edits, which can hit an unrelated word.
6. **Command lines outside the known forms:** a `cmd()` text whose
   command isn't a usage the splitter understands is searched as plain
   text only.
7. **Snapshots and the journal:** undo history, manual saves and the
   journal keep old text; an undo can bring back a formula naming the
   old name (the rename reply says so).
8. **Other systems' copies:** templates and prefabs are server-wide;
   unless rewritten (`templates=yes`) they keep old names.
9. **Formulas the engine evaluates from rules it ships** (the default
   death condition, the kill / revive effects) are rules like any other
   and are covered; formulas inside a file not loaded (another server,
   a saves-folder file not imported) are not.
10. **Unused definitions** aren't reported at all (#524, above): a
    definition every reference to which is built at run time would show
    as unused.

Where each limit shows:

- `!help search`, `!help func rename` (and the other renames), `!help
  var rename`, the lint section headers: one line naming the limits and
  pointing at the reply's unfollowed section.
- Every reply that judged references ends with the unfollowed count,
  also when it is 0 ("0 references the index can't follow").
- CLAUDE.md §7 (the subsystem reference) and §8 (known limitations).

## 12. Build order

1. **PR 1 (read-only), built:** the slot registry and marker test
   (scenario 1489); the analysis (§4) with the name table and its drift
   guard; `!search`; delete warnings; rename notes from the index; the
   prefab's used functions on the analysis.
2. **PR 2 (writes), built:** writers per slot kind; rewriting renames (#492 and
   the existing renames); `!var rename` (#204); replace (#493).
3. **PR 3:** #279, #427 (with `HOOK_BINDINGS` and its regression
   check), `!system lint` on the whole registry, #370, #613, #273.

## 13. Tests (each PR)

- The marker test (§3) and the name-table drift guard (§4.3).
- PR 1 scenarios: each query mode on a board holding formulas in many
  slot kinds; a run-time name followed through a local, a list and a
  `!func` parameter chain; an unfollowed reference listed; a possible
  data match; a delete refused then confirmed; scopes and the team-view
  refusal; a multi-tile unit with parts and a rider carrying formulas.
- A differential over the suite: on every rename the scenarios run, the
  index's hits include every `_mentions_note` hit (kept as a throwaway
  check while PR 1 is built).
- PR 2: rename then rename back gives every slot's text byte for byte;
  rewrites inside text with `é` and with both quote kinds; undo of a
  rename restores every slot; a partial-held formula's mark; templates
  rewritten and their trash entries.
- PR 3: each lint finding and a clean case; the bindings regression
  check; #613's all-or-nothing resync with a refusal part way.
