# §5 Audit toolkit

Part of `CLAUDE.md`'s reference: how this works now, with the invariants that
bit before. `§` numbers are CLAUDE.md's sections (its §7 lists the files);
bare numbers in parentheses are scenarios.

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
- **One change to every line** (77): the suite with ` # why` typed behind
  each command, its words in capitals, its options moved, each reply compared
  with the plain run (a reason stored as part of 830 values).
- **Lint at every scenario's end** (77): `!system lint` over every system the
  scenario leaves; a ❌ on a formula the scenario ran without trouble is a
  false finding.
- **Random menus, answered three ways** (77): random `ChoiceNeeded`s of many
  and split; the example must be a valid answer, and a pick written as text,
  as JSON and read back must be the same.
- **What the last PRs added and no scenario runs** (77): the coverage of the
  next entry cut to the lines `git diff -U0 <base>` calls new, grouped by
  function, each driven by hand (Tab over player data had never run). Take
  it again after an edit: it compares line numbers.
- **What no scenario runs** (63; 73 with Python 3.12's `sys.monitoring`,
  which costs little): the code blocks the suite never enters
  (`sys.settrace` per line, grouped by function), read and then driven with
  real commands.
- `pyflakes` after edits to error paths (catches NameErrors in except clauses).
