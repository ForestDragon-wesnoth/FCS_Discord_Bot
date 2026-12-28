# Feature ideas

The open idea list, kept in the repo so it survives between sessions. Numbers
stay fixed so the user can pick by number; new ideas take the next free number
(the highest so far is #735). #264-#615 come from review passes by
another model; #264-#348 share their numbers with the GitHub issues filed for them. #656-#687 are new ideas the
user picked from a list of 37; their "today" statements were tried or read in
the code on `e160e4d`. #688-#714 are the user's picks from a second list of 30,
their "today" statements tried or read on `5d21fcc`. #715-#735 are the user's picks
from a third list of 32, tried or read on `ff1c595`. Items marked (§8) come from CLAUDE.md's deferred
list. #200-#255 come from the audit fork's review of three tabletop combat
systems built inside the bot (Solis Hunting Lodge 2, FCS1 and the New Combat
System); their background, the rule terms they use and the limits and costs
they cite (L1-L15, D1-D18) are in `docs/combat_systems_fit.md`, and every
"today" statement in them was checked on `836e3af`. When an idea ships in
full (everything its entry asks for or assumes), its number moves to
"Shipped" below and its entry is removed from the list; an idea shipped in
part keeps its entry, trimmed to what is still open. When the user strikes
or rejects one, it moves to "Off the list".

**Shipped:** #418 (CLAUDE.md holds what every task needs; the subsystem reference is `docs/reference/`, one file per section), #656, #676 (`eval_at` runs formula texts kept under a container's `formulas` key; templates bring the functions, statuses, tables, zone definitions and tile templates they use, `definitions=` / `!template definitions`, prefabs carry tables too), #673 (layers: `!template give ... add` / `take`, `layers=` at a spawn, `max_layers`, change words `__add` / `__mul` / `__append` / `__prepend` / `__set`), #479, #446 (auras: `shape=cone` turning with its unit with `arc=` / `toward=`, `los` / `los=<kind>` keeping the cells a line of that kind reaches, redrawn after each command that changed the match up to the owner limit `aura_line_checks`; on `!zone anchor`, `zone_anchor` and status auras), #107, #594, #314, #118, #559 (areas: line kinds for `los=` (sight, move, `tag:<filter>`, `when:<expression>` and the `line_kinds` rule) on the area builders, line searches and sight reads; one shape grammar for every area command and `shape_cells()`; `width=` on the line searches; `zone_grow` / `zone_shrink`; shaped zone definitions turned by `facing=`), #497 (taunt and fear: `must_target_source` / `cannot_target_source` status fields with a tag filter of the actions they cover and an `_unless`, judged on unit targets at use, at reaction picks and at the re-read), #344 (status-held team change: `team_while` with `@source`, a home team kept while team statuses decide the team var, `team_priority`, `team_label` and the team line, `team_write_while_status` / `on_team_write` for direct writes, body parts locked to their body's team; with it statuses that end at their bearer's death, `on_death` / `status_default_on_death`), #274, #502 (spawning: `set.<path>=` overrides written before a template's unit spawns and `set=` on summon_template / summon_template_near / summon_template_in; `in=<zone>` spawns on random free spots of a zone with `fit=body|anchor`, and the formula twin summon_template_in), #528, #537, #194, #555, #192 (formula authoring: documented keywords compile to the code's parameters with an import-time guard on every documented call form, hints for the mistakes formulas from other languages bring, Tab completion inside formulas, a child system's hides and overrides following its parent's renames, optional var schemas with `var_schema_mode`), #583, #588, #355, #589, #500, #151 (scripting: refusals as a reply kind strict batches, `!simulate` and the harness read; a refused container line naming its position; macro `let` / `stop` / `fail`; `!run` files taking arguments and the macro language; stepped macros with `cue` lines; named selectors `@name` / `select()`), #568, #279, #427, #370, #613, #273 (the formula index's PR 3: `!system lint` over every stored formula with argument and hook-binding checks and var-path typos, `!template usedby`, `refs all` / `resync all`, live holders named before a partial's delete, descriptions on macros, aliases, tables, functions, watchers, tile templates and zone definitions; #524 not built), #492, #204, #493 (renames that rewrite the formulas naming the old name, `!func rename`, `!var rename`, `!search <text> replace=<new>`; #568 PR 2), #203 (where-used search: `!search` over every stored formula, macro, alias and table, with `call:` / `var:` / `name:<kind>:` modes built on the formula index, #568 PR 1), #509, #646 (carried maps in prefabs, templates and clones: map roles, `inner_map` / `map_role`, `template_save_entities_inside`, maps rebuilt as `<new id>_<role>` with their zones named after the carrier; `max_maps_per_match`; zone name clashes: `owner=` / `map=` listing filters, `stamp_prefab(prefix=)`), #640, #641, #638, #647 (typed modifier stacking with `modifier_stack_groups`; 5-10-5 measuring with `default_distance_metric` and corner-origin bursts; corner-to-corner lines and `corner_blocked`; exact area coverage shares with `cover=` / `min_cover=` and `!map preview ... cover`), #649, #634, #633 (deaths held to the end of an action; bindings following their team to another match; Discord choice menus and action buttons), #636, #651, #652 (time value helpers, `0dN` and `$()` inside a word, defaults on `zone_get` / `tile_get` / `status_get`), #653 (group extra turns: one extra turn a few units of one team share, in every turn mode), #639, #632, #644 (cone shapes with `end=` / `origin=` / `caster=` / `metric=` and the cone_end / cone_half_angle / cone_origin rules; `!turn reset` / `turn_reset()` between battles; zone and tile lifetimes on their own clock, `expires_when`, a zone's on its owner's turns), #648 (private actions: an action its reader may not read lists as `???` with every detail `?` and answers by name as a missing one), #143 and #262 (team turns, `turn_mode team`: sides taking their turns, interrupting extra turns, done marks, `usable_actions`, `side_auto_end`; `docs/team_turns_design.md`; variants are #631), #556, #557 (arrivals: `spawn_block_mode` keeps spawns off cells that block them, `arrival_fires_enter_hooks` makes a unit landing and a zone or tile appearing fire the enter and stop hooks), #625, #340 (statuses: summed layers with layer tools and layer-aware writes, suppressed statuses), #311, #338, #526 (objects: zone targets, actions a zone grants the units in reach, player-facing zone and tile descriptions), #436, #364, #437, #438, #439 (objects and containers: store names for the container helpers, clamps on stores, private zone and tile data, zones answering events, status-carried auras), #586, #515, #359, #422 (damage and death lines: the real change and overkill, what killed, `{breakdown}`, grouped lines per action), #356, #308 (actor tag filters, own-turn actions), #561, #562, #597, #584, #598, #595 (one verb per meaning, nearest-form refusals, forgiving forms, `!tile clear` shapes), #452, #552, #455, #433 (selectors: `zone:` / `part_of:` / `riding:` / `sees:`, `where:` formulas, `!foreach cells:` sweeps, selector words in list targets), #604 (group teleport in formation: `!ent tp group:NAME`, `near=`, `group_tp`), #117, #404, #243, #463, #358, #516, #119 (lifetimes and successors for zones and tiles with `on_expire`, per-turn scratch vars, the passive error limit, zone owners, actions facing their target, `this_hook_unit` for one-shot hooks), #307, #22, #391, #10, #461 (action limits and turn flow: the action use log with `actions_used` and `count_use`, cooldowns kept in an action's own data through `this_action` and three gamerules, `end_turn()`, a passive's own data and condition; charges and once-per-turn limits composed from them), #398, #399, #400, #499, #466, #440 (approvals and table comfort: denial reasons, `!approve always`, `me`, `!again` swaps, expiring overrides, the match trash), #472, #288, #335, #264, #402 (map looks: default ground, sprite variants, zone outlines, looks by state), #392, #393, #394, #55, #458, #491 (formula twins of passive, reveal and part commands; passives and watchers switched off and on; repeating, turn-clock schedules with args), #367, #408, #486, #487, #366, #425, #426 (explain tools: `!turn why`, `!ent why`, `!status view`, `!clamp why`, `!status why`, `!mod list`, assert values), #534, #483, #484, #371 (warnings for undefined statuses and unusable engine-shaped data), #272 (default parameters for `!func`), #128 (as `!say to=<team>`), #442 (window prompts posted to the reactors' channels), #627 (spawn args and `on_spawn` code on entity templates), #411, #208, #412, #290 (behaviour a status, an item or a tile carries: status and item passives, status actions, tile grants), #624 (sprite effects: a layer of image effects from statuses, unit vars, equipment, team data, passives, tiles, zones and the engine's team / acting / corpse looks), #233, #114 (statuses: automatic durations with `duration_mode` / `duration_when`, a status's glyph and colour on the map), #387, #388, #390, #386, #489 (hooks: on_kill, on_part_destroyed, move_kind, unit-side zone and tile hooks, one passive on several hooks), #116, #267, #310, #309, #389 (statuses: `max_duration`, `if_source_lost`, ticks on the applier's clock, gain / loss / level lines, blocked applications), #349, #350, #351, #352, #353, #324, #431, #354 (the formula language: `-=`, unpacking, read subscripts, f-strings, type tests, `return`, `:=`, line numbers), #25 (the damage pipeline, with #235, #56 and #227's `source`), #235, #56, #3, #4, #15, #29, #41, #60, #67, #68, #69, #72, #74, #81, #94,
#99-#103, #106, #109, #110, #113, #125, #126 (as `!dry`), #132, #142, #165-#176,
#75, #93, #127, #130, #140, #179-#181, #183, #186-#188, #200-#202, #136, #205, #206, #216-#218, #222, #234, #232, #257, #258, #259, #230 (`!simulate`), #149 (with held, system and formula watchers), #90, #108 (with map-wide bundles), #242 (sizes, with body totals), #261 (the entity description: `!ent info` for players, `short` for the card), #70 (private vars, with team-private ones and private containers), #131 and #27 (the turn forecast, `!turn forecast` and `next_turns`, round mode and ATB), #224 (extra turns, `!turn grant` and `grant_turn`), #122 (`transform_keep_vars`, default the ATB bar), #215 (`say` / `print`, `say_to`, private lines, action `say_format`, `hook_output_lines`), #135 (`pending_request_expiry_seconds`), #221 (`default_passives_existing_units`, on by default), #89, #326, #269, #270, #271, #325 (formula helpers: `chance`, `exists` / `is_alive`, cell sets, `cell_toward` / `cell_behind`, `roll_dice`, dict helpers), #123, #134, #328, #266, #111, #282, #275, #59 and #124 (`!turn roll`, `initiative_reroll_each_round`), #395, #457, #460, #539, #540, #522, #396 (formula helpers: `teams` / `group_names`, `entities_in_cells`, `plural` / `ordinal` / `list_text`, `own_turns`, `fits_at`, `free_cells_near`, `corpse_cell` / `corpses_within`), #587, #590, #605, #610, #600, #434, #538, #453, #456 (destroyed parts marked, `!ent clone` without coordinates, `!zone copy`, table roll counts and `!roll <table>`, `!mount list` for the match, `!ent add` with vars, the empty turn order explained, `!find` aggregates, `!template list has=`), #535, #268, #329, #454 (corpses: read with `!ent info` / `get`, written and looted, dragged, swept with `!find dead` / `!foreach dead`), #104, #361, #253, #459, #362, #520 (dice pools, rerolls, Fate dice and d%; `roll_odds` / `roll_mean`; table roll adjustments, ranks and best / worst; sub-tables and dice in entries; `!table odds`; the action dice line), #154 (spatial indexes: units, zones and corpses by cell), #260 (tags, see
`docs/tags_design.md`), #40 and #164 (multiple and nested maps, see
`docs/multi_map_design.md`), #31 (zone definitions and tags, prefabs, see
`docs/zones_prefabs_design.md`), parts of #14, parts of #190 (Discord-role
capabilities `!server perms` and per-role `!host access ... role=`).

**Off the list:**
- Rejected: edge-aware boarding.
- Proposed beside #656-#687 and left out by the user: letter coordinates (`C7`), team sketches on a board, practice copies of a match as one team sees it, emoji maps, matches across two Discord servers. The full army-list feature became #684's building blocks.
- Rejected beside #688-#714: plain-language commands, a language model turning a typed sentence into commands (user: too expensive per use; the bot is developed with language models and has to run on a normal computer without one).
- Left out beside #688-#714 (user): nightly copies of every match; charts of a var over the rounds or of `!simulate` results.
- Left out beside #715-#735 (user): distance counted in areas (cells are how the bot measures; `zone_route`, #662, gives the number of areas between two units where a system wants it); speech bubbles on the map; replying to a bot message as a command argument; long replies as pages with buttons (several messages are easier to copy); templates read from pasted stat blocks; a match exported as one web page (the bot is open source and has a local GUI); battles played to the end many times for win rates.
- Covered by what shipped, from the same list: several turns a round (a global `on_turn_end` passive with a condition and `grant_turn` puts a dragon's further turns after chosen units, most statuses don't tick on them); gamerules changed for a while (what a GM's own formulas read is a match var a schedule takes back; an engine rule is changed by an administrator, since an action body never acts as one, and #295 / #511 stay the per-match and per-map layers); rule packs switched per match (a rule of one's own, #715, read in the conditions of the pack's passives, statuses and damage steps).
- Left to formulas (user): a trade command. Any var could be traded, stats included, so the GM's action names what may change hands; the other player's yes comes with #530.
- Undecided beside #715-#735 (user: unsure for now): `it` and `them`, words for what a person's last command was about (`!foreach them ; ...` after a `!find`, `!ent face it left` after a spawn).
- Merged into another entry: #563 (layer-aware status writes, into #625), #517 (non-stacking modifier groups, into #640's stack groups, user design W41).
- Covered by what shipped: #251 (template values worked out at spawn: a `level` spawn arg and on_spawn code writing the stats from it, #627, scenario 1525), #129 (`!ent export` / `import`: `!template save` + `!template show` on one server, `!template import` + `!template spawn` on the other, scenario 1526), #6 (a map marker is a zone of a definition with a glyph, a legend, `expires_in` and a visibility condition), #462 (a one-shot passive is a condition on `this_passive` / `this_passive_unit` plus a formula setting it, scenario 1358), #23 (range, sight and relation are a `target_condition` reading the action's own data, scenario 1357), #287 (a list target's count limit is a `condition` on `len(target)`, scenario 1357), #247, #420, #421 (hp change lines, hp following max hp, spawn / despawn / mount / transform lines are global passives with `say()`, scenario 1358), #73 (a rest is a `!func` run by `!foreach`, scenario 1359), #35 (a preset is a parent system), #85 (`!history
  export` + `!history import` into a new match), #137 (a reach aura: a zone
  anchored to the unit, whose `on_enter` / `on_exit` hooks fire once per body
  crossing, `zone_anchor_of` naming the standing unit).
- Struck by the user: #57 (labelled rolls), #83 (a roll against a target), #105 (opposed rolls and success tiers compose from `roll()` and `band()`, scenario 1227), #7, #11 (summon lifetime: the summoning action
  gives the summon an expiring status whose on_removed hook despawns it,
  scenario 1089), #44, #45, #156, #145 (deployment phase: a player
  asks the host to place their unit, or the host opens `!ent tp` to them with
  a per-player access override), #163 and #199 (web viewer,
  networked GUI: the CLI / GUI test locally and Discord boards show the live
  map; a separate client matters only if Discord became unavailable).

## Small (a primitive, a rule, or a command)

### Still open

- **#14 Left-over follow-ups.** One item remains, marked "decide later" by you: configurable side names for the directional functions.
- **#66 `!redo`.** Keeps the snapshots an undo dropped until the next state-changing command, so an undo can be taken back.
  - Note: undo replaces the Match object, and the journal records undo as state. Redo snapshots have to be dropped by any state change on the match from any channel, approvals and watchers included, and a redo needs its own journal entry.
- **#71 Progress clocks.** `!clock add/tick` keeps named clocks, shown in the `!state` header, firing a `clock_filled` event when one fills.
- **#76 Named map points.** `@gate` works anywhere a command takes `x y`, and `point_x` / `point_y` read it in formulas.
- **#79 `!note add/list/remove`.** Per-match GM notes; pinned notes are visible to players and shown in `!state`.
- **#87 `line_walkable(eid, x, y)`.** Checks a straight-line walk for the unit's whole body, for charges and dashes.
- **#95 Vision radius through `apply_mods`,** so items and statuses can change sight.
- **#98 Turn-order markers in `!list`.** Marks units that will skip their next turn and units with no initiative.
- **#112 Bar placeholders** for `entity_line_format` and #68: `{hp_bar}` (▰▰▰▱▱, width from a rule), and `{bar:mana:max_mana}` for any pair of vars.
- **#115 Hidden statuses** (shipped in part).
  - Shipped: `status_visibility_condition` and a status's own `visibility_condition` (`!status visibility`) keep a status out of a team view's unit lines, card, description, `!find status:` (`count` too) and `show:status`, and image overlays.
  - Open: a player's `$()` / `!assert` / read-only `!eval` still read every status (`status_has(boss, 'cursed')`), as formulas do. The private-vars treatment (`Match.private_view`) would run such reads with the hidden statuses left out.
- **#120 `on_move_blocked` hook.** Fires on the mover when a walk, push, pull or swap is stopped, binding the blocker (a unit id or a cell) and the kind of move. It covers bump-to-attack, collision damage on knockback, and "you walk into the wall".
- **#121 Per-unit ATB threshold.** An override var for the `atb_threshold` rule.
- **#133 `!map around=<eid> [r]`.** A one-off window centered on a unit; the channel camera stays where it is.

### New

- **#177 Player command rate limit.** A rule (with an owner ceiling) against command spam once the bot is public.
- **#178 `!owner maintenance on|off [message]`.** Refuses commands on every server while you update the bot, and tells users why.
- **#182 Match threads on Discord.** `!match new ... thread` creates a thread and binds the new match to it.
- **#184 Trail segment spacing above 1** (§8). `segment_spacing` works only in `path` follow mode today.
- **#185 Forced and reflected status transfer** (§8). A transfer that ignores resistance and immunity on the destination, and a "reflect" form that bounces a status back at its source.
- **#207 `!hooks <eid> [when]`.**
  - One listing of everything that runs for a unit, per hook name, in the order the engine runs it: global passives, team passives, own passives, attached parts' own passives, status ticks at their `tick_when`, tile and zone hooks under its footprint, its schedules.
  - `!hooks <eid> fire <when> [key=value ...]` (hosts) fires one hook on the unit now. Inside `!dry` that becomes a test that keeps nothing.
  - Today those layers come from seven commands (`!passive list`, `!gpassive list`, `!team passive`, `!status info`, `!tile info`, `!zone hook list`, `!schedule`), and the order is written down only in `fire_hook`.
  - POV: host-only, or filtered to what `!passive list` shows a player today.
- **#212 `!look [eid] [r]`.**
  - A text answer to "what does my unit see": visible units with distance and compass direction (`goblin2: 3 NE, hostile`), tiles and zones with a `legend` label in range, corpses; POV-filtered through the `!find` helpers.
  - For phones, where Discord wraps an ASCII map, and for play-by-post (#198).
  - `!find near:<eid>:<r>` already lists the units, without directions, so this is a presentation shortcut and low priority.
- **#214 CI and kept audit harnesses.**
  - A GitHub Actions workflow running `python run_scenarios.py`, `python run_discord.py` (the Discord adapter on a fake server, kept since audit pass 60), `python run_disk.py` (the data folder on a failing disk, kept since pass 61), `python run_commands.py` (random commands made from the usage strings, kept since pass 66) and pyflakes on every push and PR. The repo has no `.github/` folder, so the checks run only when a session runs them.
  - The audit harnesses kept in the repo (`tools/audit/`: stateful chaos, POV leak and existence-oracle detectors, replay differential, renderer parity, suite-as-detector), with a short seeded chaos run in CI. CLAUDE.md §5 has each session rebuild them from descriptions; working copies live in this fork's `audit/doc2/harness/` and drift from main between passes.
  - The combat prototypes in `audit/combat/` can run in CI as well, as a check that real systems keep working.
- **#219 Directional patterns.**
  - `cells_in_pattern(x, y, dir, offsets)`: offsets written for a unit facing `right` are rotated to `up`, `down` and `left`, clipped to the map and charged to `formula_cell_limit` like the other builders. Example: `[[1,-1],[1,0],[1,1],[2,-1],[2,0],[2,1]]` is FCS1 Frost Blast, a rectangle 2 deep and 3 wide in front of the caster. `!map preview pattern` draws it.
  - Open choice: diagonal directions. Rotating a grid shape by 45° isn't exact, so a pattern could carry its own diagonal list, or diagonals could be refused.
  - The game need: FCS1's directional area attacks (docs/combat_systems_fit.md §0.2). Removes D9.
- **#220 Move context in block conditions.**
  - Bindings `final` (true on the last cell of a walk and on the landing cell of a teleport) and `move_kind` (`walk`, `tp`, `push`, `pull`, `swap`) in tile, zone and corpse block conditions.
  - FCS1's "units can walk over corpses but not stop on one" becomes `corpse_block_condition = final`. A moves-per-turn limit becomes `move_kind == 'walk' and moves_left <= 0`, which leaves knockback alone with no `current_id()` trick (the D3 trap).
  - The `block_<kind>` rules stay as the coarse switches.
- **#223 `summoner` binding in `on_entity_spawned`.**
  - The unit (or `None`) whose action, passive or tick summoned the new one. The engine also stores it on the summon (`summoned_by`, a tracked reference under #209), so rules can read it later:
    - "dismiss my summons when I die";
    - "an Alpha Wolf may have two wolves at a time" (NCS);
    - "a Bandit Ringleader can't summon while its last summon lives" (FCS1).
  - Removes L10; possession can then make a possessed unit's summons possessed in a hook (Solis, FCS1).
- **#225 `schedule_on` counting skipped turns.**
  - `schedule_on(eid, delay, body, name, count_skipped=False)`, or a rule. With it on, a stunned or charging unit's delayed effect counts the turns it skips, as status ticks already do.
  - Today the delay waits for turns the unit actually starts (L12), so a charged action built from a `skips_turn` status plus `schedule_on` never fires (`fcs1b.out`: still charging after four rounds).
- **#226 Units without positions (roster mode).**
  - `!ent add <id> <name> <hp>` with no `x y` places the unit on the first free cell of its side's row; `!map mode roster` makes `!map` and the Discord boards show the `!list` roster.
  - For NCS-style fights with no map. The grid stays underneath (the square grid is fundamental), so distance-based functions keep working if a GM wants front and back rows.
- **#228 Declared action arguments with defaults.**
  - An action may carry `args: {crit: 'no', hits: 1}`. Missing ones take the default, unknown ones are refused with the list, `!action info` shows them, and Tab completion offers them; `arg(name, default)` reads one in a body.
  - Today a missing `args.crit` raises (`out_test.out`) and a misspelled key is accepted silently (D12).
- **#229 Shared turn for a rider and its mount.**
  - A slot option `shared_turn`: the rider runs on the vehicle's turn the way an attached body part does (`_attached_tick_parts`), so its statuses tick and its turn passives run on the vehicle's turn, and the vehicle sorts at the pair's higher initiative.
  - The game need: FCS1's mount rules (the rider and mount "share turns" and use "the highest awareness between the units"). Removes D13.
- **#236 Short names for item actions.**
  - `!action hero potion.use` (the item's container name plus the action name) and `!action hero use potion` both reach `inventory.potion.actions.use`.
  - Today two items that both have an action called `use` make `!action hero use` ask for the full path, `inventory.potion.actions.use`, and `inventory.potion.use` is refused (`dupact.out`). Items in all three systems share action names (use, attack, block); the groups' old bot had `!use <item>`.
- **#237 Explicit repeat counts in list targets.**
  - `!action hero light gob*2`: a repeat asked for on purpose, kept apart from an accidental duplicate, which stays merged as the user decided (action.py:915).
  - The game need: attacks that hit the same target several times in one action. NCS light attacks hit twice and "can only hit the same target"; FCS1's Repeater Crossbow "can be used multiple times (including on different targets)", and its Machine Crossbow up to five times.
  - Today the action takes a count argument (`hits=2` in `ncs.txt`) and loops itself.
- **#238 Requirement previews for players.**
  - `!action hu1 melee ho1 check` reports what the action would refuse on (range, cost, cooldown, a forbidding status, not the unit's turn) and changes nothing.
  - It never reports outcomes: `!dry` restores the RNG position, so a full preview would show the roll that will actually happen, and a player could preview until the crit comes up. Outcome previews stay with hosts (`!simulate`).
- **#241 Fleeing as a state.**
  - `flee(eid)` takes a unit out of play into the match's fled list (kept for the report, able to come back), and fires `on_entity_fled`.
  - A rule `off_map_moves: refuse | flee`: with `flee`, a walk off the map's edge makes the unit flee. FCS1: "units can move off the map to flee the match". Solis: a unit "can choose to flee from combat if they are standing next to an edge of the map".
  - Today a walk off the edge is refused ("(1,0) outside 6x3", `names.out`), and the flee action in `solis2.txt` deletes the unit, so nothing remembers that it fled.
- **#244 Visible initiative roll-offs.**
  - `turnorder_tiebreaker roll`: ties are broken by a die roll shown in `!turn` ("Hunter1 and Hopper2 tied at 30: 14 against 6").
  - The game need: Solis duels ("they must each do a !roll 20, and whoever rolls higher takes priority"); FCS1 and NCS ("use !roll to determine who goes first"). Today `random_stable` breaks ties silently.
- **#245 Move take-back.**
  - A player may undo their own last move (`!undo move`) while no other command has run since and nothing random happened during the move, so a misclick on Discord costs nothing (as in Battle for Wesnoth).
  - Today undo is a host command over whole commands. Needs #28 to know whose move it was.
- **#246 Step relation helper.**
  - `step_relation(eid, x, y, from_eid)` returns `toward`, `away`, `sidestep` or `none` for a step from the unit's cell to (x, y), relative to another unit.
  - The game need: Solis dodges ("you can't dodge in the direction of the attacking enemy", some attacks "can't be sidestepped" or "can't be dodged backwards") and FCS1 Lance ("only moves towards the target count").
  - It composes today from two distance comparisons; it is a convenience, under the "simplify only what GMs repeat" rule.
- **#248 Roster after each action or turn.**
  - A rule `post_roster: never | action | turn` appends a compact roster to the reply: one `entity_line_format` line per unit, or one line for everyone (`roster_compact_format`).
  - The game need: Solis hosts post "Hawker 1 hp: 100/100, Hunter2 hp: 45/65, …" by hand after every action.
  - The map boards (`!map autoupdate`) already refresh themselves; the roster has no equivalent.
- **#250 A new match from a prepared one.**
  - `!match new <id> <name> <w> <h> from=<prepared>` copies the prepared match's definitions only: no units, round 1, a fresh RNG.
  - Today `!match clone` is the workaround (D15), and it also copies the units and the round (the test clone had "4 entities, round 2").
- **#254 Player shortcuts.**
  - `!me` shows the player's controlled unit, and `!act <action> [target]` runs one of its actions: `!act slash Hopper1` does what `!action hu1 slash ho1` does today.
  - Needs #28 (who controls what) and works best with #255.
- **#255 Targets by display name.**
  - `!action hu1 poke Hopper1` resolves a unique display name when no unit has that id; an ambiguous name lists the ids.
  - Players see names on the map and in `!list`; today only ids work ("Entity 'Hopper1' not found", `names.out`).
- **#256 GUI option: keep the picked map.** A GUI setting (a toolbar checkbox, remembered in `local_settings.json`) so a map picked in the GUI's map menu stays shown until changed, as `!map use` does. Today a pick lasts until the next turn change, like a Discord board's map buttons; the user found that fine for now.

- **#265 Facing follows movement.** A rule `move_sets_facing` (`off` / `walk` / `all`, with a per-unit override): a step turns the unit the way it stepped. Today a walk leaves facing alone, so a `side_hit` game needs `!ent face` after every move.
- **#277 Explain sight.** `!map los <from> <to> [for=<team>]` walks the line and names the first opaque cell, the condition that made it opaque, the fog range and the visibility condition's result. The sight twin of `!map cell ... for=`.
- **#278 Swallowed-error list.** `!match problems` (hosts) lists the fail-open conditions that errored: block, opaque, visibility, slot and grant conditions, with a count and the last error. Today each shows only where the GM happens to look.
- **#280 `!history trace <eid> <path>`.** Walks the autosave diffs and lists each command where the var changed, old → new, with its author. Answers "why is hp 3?".
- **#281 Trace for any command.** `!dry trace <command ...>` gives the `!eval --trace` list (reads, writes, hook writes marked) for a whole action or turn.
- **#283 Send a saves file.** `!store send <name>` posts a file from the saves folder as a Discord attachment (admin or the `files` role). Exports written by `!store save`, `!history export` and `!match journal export` stay on the host's disk, out of a Discord admin's reach. Download only.
- **#284 Access explain.** `!host access check <command ...> [user=|role=]` reports the level that applies and which layer set it: read-only downgrade, elevated arg, per-player, per-role, match or system override.
- **#285 Turn card.** A rule `turn_start_card` (`none` / `card` / `actions`): the turn line is followed by the acting unit's card and its usable action names, as the channel's view sees them.
- **#286 Direction targets.** `target: direction` on an action: `!action hero breath up`, checked against `allow_diagonal_facing`, bound with `.dx` / `.dy`. Pairs with directional patterns (#219).
- **#289 Host handover.** `!host owner <user>`: the owner passes the match on; an administrator can do it for an owner who left the server.
- **#312 Unit-or-cell targets.** `target: entity_or_location`, for a spell cast at a creature or at a point.
- **#313 Relative directions.** `forward`, `back`, `left`, `right` in `!ent move`, `!ent push`, `!ent face` and `move_step`, read from the unit's facing. Pairs with #265.
- **#318 Rule categories.** Each registry rule carries a category; `!help rules [category]` browses them. With 600+ rules the only route today is a word search.
- **#321 Per-server command prefix.** bot.py hardcodes `!`, which collides with other bots on a shared server.
- **#322 Storage warning.** Administrators get one line a day once the server passes an owner-set share of its limit. Today the first notice is a rolled-back command.
- **#323 `!help mine`.** The commands and subcommands open to the caller in this channel, judged by the gate with every override. Pairs with #284.
- **#327 Tag filter on passives.** `tag=<filter>` on global, team and default passives, tested natively before the formula runs, as `each` watchers already do. It saves a namespace build per unit per hook and removes the guard line from every body.
- **#330 Hit-location odds.** `!part odds <target> <x> <y> [aim=]` prints each part's chance from that position, the way `!roll odds` prints a distribution.
- **#331 Team rename.** `!team rename <old> <new>` moves unit team vars, team data, team passives, colours, POV bindings, reveals, fog memory, `actions_seen` and last actors in one undo step.
- **#333 Concept pages.** `!help topic <name>` for the ideas commands assume: turn models, access and approvals, privacy, tiles and zones, templates / partials / prefabs.
- **#334 Per-channel line detail.** `lines=all|results|none` on `!match bind`, a channel-level `hook_output_lines`, so a player channel shows results while the GM channel shows every ⚙️ line.
- **#357 Hook filters on zones and tiles.** A `filter` (tag filter) and, for an aura, a relation to its anchor, tested natively before the hook formula. The twin of #327.
- **#360 Live numbers in descriptions.** `{...}` placeholders in an action's, item's or status's `description`, filled from the holder's data at read time through the reader, so privacy applies ("Deals {source.damage} fire").
- **#363 Action sweeps queue behind a window.** An `!action` line of a batch or `!foreach` that meets an open reaction window waits in the reaction queue, as formula-started actions already do. Today the hold refuses it, so "every archer fires" stops after the first shot that opens a window.
- **#365 Explain a reaction.** `!react why <eid> [reaction]`: for the open or last window, why the unit was or wasn't offered each reaction (reacts_to, reacts_on, the condition's result or error, its mode, the per-window limit, self_trigger).
- **#368 Explain privacy.** `!ent privacy <eid> [path]`: the rule, unit list or container marker that makes a path private, and for which readers.
- **#369 What a step triggers.** `!map cell <x> <y> for=<eid>` also lists the tile and zone hooks that would fire for that unit entering or stopping there, by name, under formula_text_visibility.
- **#397 Turn-start position.** `turn_start_cell(eid)` and `cells_moved(eid)`, kept by the engine from the unit's turn start. For charge bonuses (FCS1 Lance counts tiles moved), "you may not end where you began" and disengage rules.
- **#401 Numbered display names.** A rule that numbers the display names of template spawns sharing a name ("Orc 2"). Ids are numbered already; the names players read on the map and roster stay identical, and #255 depends on unique names.
- **#403 Facing marker in images.** A rule drawing a small arrow on a sprite that has no per-facing variants. ASCII shows facing through the arrow glyph; such a sprite shows none.
- **#405 Header line format.** A rule `state_header_format` filling the `!state` / `!list` header from match vars (objective counters, weather, the round's phase).
- **#406 Team card.** `!team info <team>`: members, tags, passives, data, seats and colour in one card with a `team_info_format` rule.
- **#407 Describe a container.** `!ent item <eid> <path>`: what one item gives, namely its tags, actions, modifiers, watchers and resistances, through the reader. Today the pieces sit in `!action list`, `!mod show` and `!watch held`.
- **#409 Stamp remaps.** `remap=wall:ice_wall,orc:orc_elite` on `!prefab stamp` swaps tile templates, zone definitions or unit templates by name for one stamp. One layout serves several biomes or difficulty tiers.
- **#410 Scenario lint.** `run_scenarios.py --lint` lists scenarios with no `!assert` or `??`, prose showing ❌ without the allow marker, and checks placed after `Expected:` where nothing runs.
- **#419 Units that block passage.** A rule `unit_block_condition` (an expression with the mover as `self` and the standing unit as `other`, fail-open, empty by default). Today a walk passes through any unit and only the final cell has to be free: in a probe `a` at (1,1) walked two cells right through `b` at (2,1). "Enemies block, allies let you through" has no switch.
- **#424 Who sees this unit.** `!ent seenby <eid>`: per team, visible or hidden and why (own team, in range of which member, a reveal, line of sight, the visibility condition). Complements #277.
- **#428 Effective stats in cards.** A placeholder `{mod:<stat>[:<base var>]}` for the roster line, card and description, printing the value through `apply_mods`. Modifiers are pure queries, so the card shows raw vars and players never see the folded number.
- **#429 Preview a pending request.** `!pending <id> preview` runs the queued command under `!dry` as its requester and shows the replies and changes. `!dry` refuses approvals today, so a host approves blind.
- **#430 Sweep summaries.** A `summary` word on `!foreach` and `!batch`: one reply with the outcomes ("18 done, 2 refused" plus the refusals). A sweep posts a reply per line today, up to the message cap.
- **#432 Results from nested actions.** `action_result(key)` after `use_action` reads the nested body's locals (how much it dealt). Today `use_action` gives True, False or None.
- **#435 Reveal a unit.** `reveal_unit(team, eid, turns=None)` and `!reveal_fog <team> unit <eid>`: the unit shows to that team through fog while the reveal lasts and follows it as it moves. For a tracking dart or a hunter's mark.
- **#441 Sessions.** `!session start [name]` / `end` put marks in the event log and history; `!log session=` and `!history list session=` filter by them, and the recap (#34) can cover one session.
- **#451 Case-insensitive unit ids.** An optional gamerule (off by default): `Hero` and `HERO` resolve to `hero` when one unit matches. In a probe both were refused ("Entity 'Hero' not found"), and phone keyboards capitalise the first letter.
- **#464 Collapsed repeat lines.** Identical ⚠️ and ⚙️ lines in one reply fold into one with a count ("×12").
- **#465 Per-reaction modes.** `!react mode <eid> <reaction> ask|auto|never`: a player's standing order per reaction ("always dodge, ask about block"). `__reaction_mode` covers all of a unit's reactions at once, and `auto_when` belongs to the GM.
- **#467 Team display names.** Team data `name` printed by roster headings and turn lines and offered as `{team_name}`; the team var stays the id.
- **#468 Map on turn start.** A rule `post_map` (never / turn / move): the reply carries the map from the channel's view. Boards edit one pinned message; play-by-post wants a map per turn in the scrollback. The map twin of #248.
- **#469 Tag labels.** A vocabulary entry gains a label (text or emoji) used wherever lines print tags: "🔥 8" in a damage line.
- **#470 Distance units.** Rules for a unit label and scale, so `!dist` and previews print "15 ft"; formulas keep counting cells.
- **#471 Map hooks.** on_enter, on_exit and time hooks stored on a map: the cave applies Darkness to whoever enters. Today that is a global passive on on_entity_changed_map testing `to_map`.
- **#473 `!ent diff <id> since=turn|round|<save>`.** What changed on one unit since then. `!ent diff` compares two units, and #280 follows one path.
- **#474 Sight from elsewhere.** `!map ent_sight <eid> at=<x> <y>`: what the unit would see from that cell, for planning a move.
- **#475 Footprint previews.** `!map preview body <eid|template> <x> <y> [facing]`: the cells a body with its located parts and segments would cover there, and whether it fits.
- **#476 Bestiary cards.** `!template card <name>`: a template rendered through the entity description formats under the privacy rules, so players read a monster type the way they read a unit. `!template show` prints JSON.
- **#477 CLI batch mode.** `python cli.py --run <file>` runs a script and exits non-zero on a failed `!assert`. A GM keeping a ruleset's setup and tests in git gets CI for it.
- **#485 `!why`.** After a ❌, `!why` gives the long form of the caller's last refusal (a refusal is now a reply kind of its own, logic.Refusal, #583, so the dispatcher can keep the last one): the check that refused, the rule or condition behind it and where to change it. Refusals stay one line; the detail is on request.
- **#488 Bracket access for statuses and corpses.** `status[self].burn.level -= 1`, `corpse[gob3].inventory`, and `rule.<name>` as a read. Extends #373 to the remaining stores.
- **#490 Query events.** `ask(name, payload, target=None)` fires the event's handlers and returns their values as a list. A system gets its own extension points ("does anything forbid this?", "bonus to hit from anyone"); `emit` returns nothing to its caller.
- **#494 Tag-filter blocking.** `block_tags` and `opaque_tags` on tiles, templates and zones (`"not (flying or swimming)"`), read natively against the mover's or viewer's tags. Water that stops non-swimmers needs a condition formula per tile type today.
- **#495 Summed zone grants.** A grant option `combine: highest | sum`: overlapping zones of one definition add their levels ("each fire you stand in adds a level"). Grants take the highest today.
- **#498 Confirm list.** A rule naming the commands that need `confirm` (ent remove, map delete, zone del), so a table picks its own safety level.
- **#518 Reads of fog memory.** `team_explored(team, x, y)`, `explored_count(team, map=None)` and a host command `!match fog memory clear <team> [map=]` (an undo step). Today `team_sees_cell` answers about sight right now; explored memory is stored per map and drawn by the renderers, and no formula reads it and no command wipes it. The reads go through the map's explored row runs. Uses: "explore 80% of the cave" objectives, a room that springs its trap the first time anyone has seen it, amnesia effects.
- **#519 Manual dice.** `!action hero slash gob1 rolls=17,4` feeds the next `roll()` calls of that command with dice the table rolled by hand. Today `answer=` feeds `choose()` in order; dice always come from the match RNG. Each value replaces one die in the order the body rolls them and is checked against that die's size (a 17 for a d6 is refused); the reply marks them as supplied, and the journal records the command as typed, so a replay reproduces it. A rule `manual_rolls_access` (host default / all) decides who may use it. It also gives scenarios exact dice without seeding.
- **#521 Stamp part of a prefab.** `only=tiles,zones` on `!prefab stamp` and `stamp_prefab`, with the save's four words (units, tiles, zones, corpses). Today `only=` exists on `!prefab save` alone, so a saved fort always arrives with its defenders. An aura whose anchor unit is left out is left out too, with a note, as the save does.
- **#524 Unused definitions.** (Not built with the formula index, user call: a name a formula builds at run time can't be followed, so a definition used only that way would be reported unused and could be deleted while still needed; `docs/formula_index_design.md` §11.) `!system lint <name> unused` lists what nothing refers to: functions never called, statuses no formula or template applies, tables never rolled, declared tags nothing carries, macros no alias or macro runs. Today lint reports broken formulas and undeclared tags, and dead definitions pile up unnoticed. It reuses the formula-slot scanner behind lint and the rename notes, over the system's libraries, its matches, templates and prefabs. The report is advice; it deletes nothing.
- **#525 What is the match waiting on.** `!match waiting` answers "why is nothing happening?" in one reply. Today `!match info` prints one line, and what holds play up lives in separate commands: an open reaction window and who still owes an answer, pending requests, a pause and its held commands, queued extra turns, schedules and reminders due at the next turn. One section per item present, each through the channel's view (a window's reactors as names the view may see, secret reminders for hosts in a channel without a team view). Players may read it.
- **#527 Seat requests.** `!join <team>` lets a player ask for a seat, approved by a host like any queued command (once #294 exists; only a host assigns seats then). The request goes into the approval queue and expires with it; `!leave` gives a seat up. A rule `open_seats` (off by default) lets players take a free seat without approval, for pickup games.
- **#543 `!done` for seated players.** With team seats (#294), a player ends their own side's turn. Once seats exist, `!turn next` names no unit, so the "commands on your own side's units" rule doesn't reach it and ending a turn waits for a host. `!done` is `!turn next`, allowed when the acting unit belongs to the caller's seat and no reaction window is open; a rule switches it off for tables where the host paces the turns.
- **#544 Pending requests survive a restart.** The approval queue is saved with the match. In a probe a player's request showed in `!pending`, and after `!as restart` the reply was "No pending requests." Requests are saved the way held commands under a pause are, with their queue time, so expiry keeps running on the wall clock. On Discord the old Approve / Deny buttons are gone after a restart; the host notice (#503) or `!pending` lists the requests again.
- **#545 Boards survive a restart.** An auto-updating map board keeps updating after the bot restarts. Today `!map autoupdate` boards are runtime state, and after a restart each is a dead message until someone issues the command again. workspace.json keeps each board's channel, message id, map and options; the adapter re-attaches them lazily at that server's first command, and a board whose message was deleted is dropped quietly.
- **#546 Turn notices reach the acting side.** The turn line also appears in the channel of the team whose unit is up; today it prints where `!turn next` was typed. A rule `turn_notice_channels` (typed default / acting_team): the turn-start line is also posted to channels bound with the acting unit's team view, worded for that view, through the delivery path of #442's reaction prompts. No pings, as the adapter keeps it.
- **#547 A scenario from a journal.** `tools/journal_to_scenario.py <export file>` turns a recorded match into a scenario: the commands as typed, an `!as` switch wherever the author changes, the RNG seed, and `??` checks taken from a replay's replies. A bug met in live play leaves a journal (`!match journal export`), and writing the reproducing scenario is manual work today. The session recorder (#381) covers testing in the CLI; this covers what happened on Discord.
- **#550 Disguises that some teams see through.** A disguise can fool one team and be transparent to another. Today it shows to every viewer outside the unit's own team, so once the party identifies the mimic the GM has to drop it for everyone. The disguise dict gains `seen_through_by`, a list of teams that read the real unit, with `see_through(eid, team)` and `!ent identify <eid> <team>` to add one. Every "is this viewer fooled" question goes through one helper (`_effective_disguise`), which gains the test. Pairs with revealed private vars (#342): an Identify skill does both.
- **#553 Private passives.** `private=hosts` or `private=team` on any passive. In a probe a player's `!passive list gob` printed the goblin's `secret_trait` with its hook and formula, and `!ent info gob` listed "Passives: secret_trait", so a boss's hidden trait is readable from its first turn. The flag is saved on the passive; lists, the description's passives section and Tab leave a private passive out for readers who may not see it, through the private vars' reader. It still fires as normal, and its ⚙️ line follows `hook_output_lines` as today.
- **#558 Context for `!mod show`.** `target=<eid>`, `attacker=<eid>`, `defender=<eid>` and `other=<eid or JSON>` on `!mod show` (and on `!mod list`, #425), passed to the fold exactly as `apply_mods` passes them. The view then shows what a real call computes, and a record that needs context it wasn't given is listed as "needs target" in place of an error.
- **#560 A list of valid targets.** `!action hero slash targets` lists who the action can be used on right now; today a player finds out by trying, each wrong try a refusal. It runs the checks before the body (status immunity, the action's target tag filters, `target_condition`) against every unit the channel's view shows and prints those that pass, with the refusal reason for the rest on request. No dice, no costs, nothing changes. Complements the single-target check (#238) and the area preview (#292).
- **#585 Replacing a container asks first.** A typed write that would destroy a container's contents says so before doing it. In a probe `!ent set_var hero inventory.potion.amount 2` then `!ent set_var hero inventory.potion 5` replaced the whole potion item with the number 5 and answered only "hero vars.inventory.potion = 5" (CLAUDE.md lists it as a known authoring trap). When `!ent set_var` / `set_vars` would replace a dict holding keys with a plain value (or delete it), the command refuses and names what would be lost ("inventory.potion holds 1 key: amount"), and `confirm` goes ahead. Formulas keep writing freely; this is for typed commands, where the mistake happens.
- **#599 Reacting to an action by name.** `reacts_to: "name:slash"` offers the reaction when the action called slash is used. Today `reacts_to` is a tag filter: a dodge written with `reacts_to: slash`, meaning the action's name, let the attack through with no window and `!react` said none was open (`!action info` does say "to actions tagged slash", so the data was read as designed; the mismatch is easy to make). `reacts_to` accepts `name:<action>` tokens beside tags, as status tokens tell a bare name from `tag:<x>`; a bare word matching no action tag anywhere in the match but an action's name gets a ⚠️ at write time suggesting the `name:` form.
- **#601 Hook results in plain words.** A ⚙️ line prints a hook's result the way the rest of the bot prints values. Today stepping a goblin into lava printed "⚙️ zone lava hook on_enter fired for gob → {'hp': 3}", a raw Python dict in a line players read. The result goes through the formatter replies already use: a dict as `hp 3`, a list joined with commas, a unit id as its name marker, None as nothing; the same for passive and status-hook lines.
- **#602 What ticks next.** `!status next <eid>` tells a player what their statuses will do at the coming turn boundaries. Today `!ent info` shows level and duration, and when each status acts is in the definition's `tick_when`, which players read only as raw JSON. A read-only listing, no formula run: per status, when it ticks relative to the unit's turn ("burn ×2: ticks at the end of your turn; 3 left") and whether it skips the turn, read through `status_field` (`tick_when`, `skips_turn`, level, duration; level entries count). Presented statuses under a disguise are used for a fooled viewer.
- **#603 `!help hook <name>`.** A help page per hook: when it fires, on whom, in what order, and which bindings it supplies. Today `!help` covers commands, rules, tags, sizes and functions; what `on_damage_taken` binds (attacker, defender, damage_taken, ...) or that `self` in a var hook is the unit whose turn it is lives in rule descriptions and the source. A table keyed by hook name, shown by `!help hook [name]` and searched by `!help find`; the same table the formula index needs to resolve names (#568, pitfall 5) and the binding lint needs (#427), with a drift guard against the fire sites.
- **#629 Turning a teleported formation.** `rotate=` / `flip=` on `!ent tp group:NAME` and `group_tp`, turning the group's shape and its members' facings the way a prefab stamp turns its contents (prefab.py `Turn`). Left out of #604 (user call).
- **#611 A default stash for transforms.** A transform always leaves a way back. Today `!ent transform gob hero` turned the goblin into a copy of the hero and stored nothing, since the stash path is optional, and `!ent revert gob` then answered "missing arguments": it needs the path, and none exists. A rule `transform_default_stash` names the path used when none is given (default `__forms`, a list so transforms still stack; empty turns it off); `!ent revert <id>` with no path takes the newest entry, and `!ent forms <id>` lists what a unit can revert.

- **#617 Sums along a sight line.** `line_sum(a, b, path, map=)` (and `line_max`): adds up a tile or zone data field (`concealment`, `cover`) over the cells between two units or cells, on the walk `has_los` takes, the end cells left out. Stealth formulas need "how much is in the way" (#616); a `for` loop over `cells_in_line` with `tile_get` builds it today, but a visibility formula is an expression and runs per viewer per unit per render, so it needs a native, cell-budgeted read.
  - Open question: for a multi-tile body, the line between body centres, or the best line between any two covered cells (as sight already uses). Rec: centres, cheap and predictable; the best pair when a rule asks for it.
- **#619 Last known positions.** When a unit drops out of a team's view (hidden, undetected, out of fog range), the team keeps a "last seen" marker on its cell for `last_seen_turns` turns (0 = off): the unit's glyph greyed, or a rule glyph, with its name as that team last saw it. A `last_seen(team, eid)` read gives the cell and the turn. Stealth play reads it constantly; built on #6's team markers.
- **#620 Hit from the unseen** (composes today; an example scenario, no engine code). A global `on_damage_taken` passive (self = the unit hit), checked in a probe: `if attacker and not team_sees_entity(entity[self].team, attacker): say_to(entity[self].team, 'Something hits ' + entity[self].name + ' from the ' + direction_to(entity_center(self), entity_center(attacker)) + '!')` prints "Something hits Hero from the up_left!" in the defender's team channel while the attacker stays `someone`. With #6, a short-lived arrow marker on the defender's edge. A creature that decloaks when it attacks (the Umbra Cattus) removes its cloak status in its own `on_action_used` passive; one that stays cloaked doesn't. The scenario documents both, and whether the defender learns a distance band too is up to the formula.
- **#621 Blocked status grants.** A zone whose grant is blocked (immunity, resistance, blocked_by, a tag filter) fires neither on_status_blocked nor the blocked line (#389), since a grant is tried again at every settle and would fire per step. Firing once per unit per entry into the zone (an "immune to the fire zone" line when it steps in) needs a per-unit record of the blocked grants.
- **#623 Template hooks on corpses** (W22, on hold, user). on_template_applied / on_template_removed fire for living units only: a corpse write (`!ent delete_var <corpse>`, `var_move` off a body) fires no hook, and a hook firing there couldn't recalculate a corpse's stats (formulas reach a corpse only through `corpse_var` / `corpse_var_set` / `corpse_var_del`; `apply_mods` refuses a corpse id). An `on_revive` recalculation covers armor taken off a corpse meanwhile.
- **#643 `move_step` kinds and `can_step`** (W44, proposal, 4e fit check). `move_step` always walks: a push along a chosen path binds `move_kind` walk, checks `block_walk` and turns the unit each step, and testing a step fires its hooks. Proposed: `move_step(eid, dir, kind='walk')` with walk / push / pull / a new `slide` (a forced kind checks `block_push` and keeps the unit's facing, as push and pull do since L115), and a read-only `can_step(eid, dir, kind='walk')` judging the whole swept footprint without hooks. Open: the kinds (rec: those four); the block rule a slide checks (rec: `block_push`); `can_step` as its own ARG_SAFE function (rec: yes); "each square farther away" (rec: the GM's).
- **#650 Naming an action by its container** (W50, proposal). With every card a copy of its own, two copies in hand share an action name, and a copy is named only by its full path (`held.c1.actions.slash`). Proposed: `!action <eid> <word>` tries a full path, an action name, then a container path (`held.c1`), then a container's own key (`c1`), each when exactly one action sits directly in it; a key several containers hold gives the path menu, which prints the short form beside each path; `!action info` and `use_action` share the resolver. Open: precedence when a container key equals an action name (rec: the action name).
- **#654 Re-laying a shaped object when it turns** (bundle 8 Q17, user: a possible later addition). A zone placed from a definition with a `shape` (#559) keeps its cells when `!zone face` / `zone_face` turns it; today the reply warns and the GM places it again. Proposed: turning a zone whose definition holds a shape re-lays the shape around its placed cell (recorded at placement), refused whole when a turned cell is off the map, a void or blocked (the zone's move check), with the hooks a zone growing and shrinking fires on the units it newly covers or leaves (#118).
- **#657 Do-over.** `!retry [<word>=<new> ...]` undoes your last command and runs it again with the same dice, a word swapped if you typed the wrong target.
  - Today: `!again` after an undo repeats the undo, and a command typed again after an undo rolls new dice, since an undo leaves the RNG where it was.
  - Proposed: only while your command is still the match's newest step (else refused, naming the one after it); the RNG goes back to where it stood before the command; the swaps are `!again`'s; one undo step remains.
  - Open: 1. who may use it: a player who has seen the roll could pick a better target for it (rec: a host command like `!undo`, opened with an access override); 2. a `new_dice` word for hosts (rec: yes).
- **#658 Fixing a typo by editing the message** (Discord). Editing a message whose command was refused runs the corrected version; the adapter ignores edits today.
  - Proposed: for a message holding one command whose reply was a refusal (`logic.Refusal`, so nothing changed) or an unknown command, an edit by its author within `edited_command_minutes` (rule, default 5, 0 = off) runs the new text as a typed command and replaces the old ❌ reply. A message whose command ran is left alone.
  - Open: messages of several commands (rec: skipped at first; later the refused lines only).
- **#659 Commands from an attached text file** (Discord). A `.json` or `.txt` file sent with a command becomes its last argument.
  - Today a command is its message's text, which Discord caps, so a large template, prefab or macro can't be sent at all.
  - Proposed: for the commands ending in a raw text (`!template import`, `!prefab import`, `!macro set`, `!func def`, `!map shape`), plus `!run` and `!system import` where they take a saves file, with the capabilities they need now. UTF-8 text only, an owner limit on its size (rec: 256 KB), and the same checks as typed text. `?attach <file>` in the harness.
  - Images stay out: in-chat sprite uploads are rejected (CLAUDE.md §8). The upload twin of #283.
- **#660 Areas that spread.** `cells_spread(x, y, n, los='move', map=None)` gives the `n` cells nearest to a point that can be reached through open cells, going round corners: 20 cells of gas reach far down a corridor and stay a small blob in the open.
  - Today the area builders follow straight lines, and `zone_grow(..., blocked)` spreads ring by ring with no limit on the number of cells.
  - Proposed: a flood over the cells the line kind (#107) lets through, charged to `formula_cell_limit`; `steps=` caps the distance too; a `spread <x> <y> <n>` word in the shape grammar, so `!zone fill`, `!map preview` and `!tile place_area` take it.
  - Open: a last ring larger than what is left (rec: cut in row order, so the count holds and replays agree).
- **#661 Zones that move units.** A raft, lift or train takes along whoever stands on it, and a crushing wall shoves them.
  - Today `!zone move` leaves the units where they are.
  - Proposed: a zone field `moves_units` (the zone's own, else its definition's), read by `zone_move` / `zone_step`: `carry` moves every body standing on the zone by the same step (parts, riders and auras with it, `move_kind` `carried`, no enter / exit hooks of that zone); `push` shoves a unit the zone would newly cover one step ahead. A unit with no room stops the zone, after an `on_crushed` hook with `self` = that unit, which can kill it and let the zone through.
  - Open: a body partly on the platform (rec: carried when its anchor cell is on it); turning a platform (rec: left out, with #654).
- **#662 Zones as a network.** `zone_neighbors(zone, tag=None)` lists the zones touching a zone and `zone_route(a, b, tag=None)` the shortest chain of zones between two (empty when none): room-to-room distance, region maps, an overworld's provinces.
  - Today `zone_distance` measures from a unit to a zone, and nothing compares two zones.
  - Proposed: neighbours share an edge (`corners=True` counts diagonals); a zone's data `links: [vault]` adds a connection without contact (a tunnel, a sea route), also across maps; `tag=` keeps to rooms or roads. Charged by the cells read.
  - Open: links in both directions (rec: yes, unless written `{to: vault, one_way: true}`).
- **#663 The event log in formulas.** `events(type=None, since='round', unit=None, team=None)` lists matching event-log entries as dicts and `event_count(...)` counts them: "an ally died this round", "first blood", "damage dealt by blue this turn".
  - Today no formula reads the log, so each such rule needs a passive keeping its own counter.
  - Proposed: `since` takes `actions_used`'s words (own_turn / turn / round / ever, `round` refused under ATB). The log is undo state already. It only knows what the rules `event_log_enabled`, `event_log_events` and `event_log_retention` keep: a type switched off is refused by name, so a condition can't quietly read empty.
  - Open: `team=` needs the team at that moment on the entry (rec: stored when the entry is written, beside #376's viewers).
- **#664 Parts crossed by a shot.** `parts_on_line(eid, x1, y1, x2, y2)` lists what a line passes through inside one body, in order: the front armour, the engine, the rear plate.
  - Today a line search over a 3×2 body with a `front` region part names the body alone, and `hit_location` picks one part at random by weight.
  - Proposed: each entry `[part, cells]`, region and located parts by their cells and the body itself for cells no part covers; glued parts have no cells and stay out. With it `body_cell(eid, x, y)`, a cell's place in the body counted from its front left whichever way it faces, and `body_cell_at(eid, row, col)` back, so a hull can be stored per cell (`hull.2_1`).
  - Open: riders in a region seat (rec: listed, marked as riders). #37's part bands give the same question a vertical axis.
- **#665 Bouncing lines.** `cells_in_bounce(x, y, tx, ty, length, bounces=1, los='sight')` returns the ordered cells of a line that turns off what stops it: ricochets, lasers, mirrors.
  - Today `raycast` ends at the first blocked cell.
  - Proposed: the line leaves a blocking cell mirrored on the side it hit (straight back from a corner). `reflects: true` in tile or zone data marks what bounces it, anything else ends it; `bounce_all=True` bounces off every blocker. A `bounce` word in the shape grammar.
  - Open: whether the map's edge reflects (rec: no).
- **#666 Examples on functions.** `!func example <name> "dmg(2) == 4"` keeps checked examples with a function.
  - Shown in `!help function <name>`; run read-only by `!system lint`, after the function is redefined and after a rename; a failing one is named with its values, as `!assert` does. Stored with the function, so systems, exports and prefabs carry them.
  - Smaller than #155 (a whole macro of checks on a clone): one line next to what it documents.
  - Open: functions that roll (rec: an example may name a seed, `seed=5 "hit(3) == 17"`).
- **#667 Recording a macro.** `!macro record <name>`, type the commands, `!macro record stop` (or `cancel`).
  - The recorder's own commands in that channel run as usual and are kept in order; refused ones, reads and any undone again are left out. `!macro record heal hero=$1` writes `$1` wherever a recorded word is `hero`.
  - Runtime state per user and channel; the result is an ordinary macro with its author recorded, and the reply shows its body.
- **#668 Worn item sprites.** An equipped item's `worn_sprite` (per facing `worn_sprites`) is drawn on its wearer in images.
  - Today overlays come from statuses and the unit's `overlays` var.
  - Proposed: read from containers under an `overlay_sources` rule (default `equipped`, per-unit `__overlay_sources` / `_add`, as `sprite_effect_sources`), an overlay record with its own layer, opacity and effects; drawn under status overlays; hidden under a disguise that fools the view and, for a reader who may not read it, in a private container.
- **#669 Portraits.** A unit's `portrait` (a sprite key) shows on its Discord card.
  - `!ent info` posts the picture beside the text, with the team's colour; `say(..., portrait=True)` does the same for a spoken line; a disguise shows its own portrait or none. Files come from the sprites folder. Other surfaces print the text alone.
  - Open: a Discord embed with a thumbnail, or a plain attached image (rec: an embed when the text fits its limits, else the attachment). #449 posts lines under the unit's own name through a webhook; this keeps the bot's.
- **#670 Luck report.** `!log luck [<unit>|<player>]`: how far above or below average the dice have landed, with natural highs and lows.
  - Today `!roll` and an action's rolls leave no entry in the log.
  - Proposed: a saved tally per rolling unit and per user, each roll adding its count, its total minus `roll_mean(spec)` and its variance, so the report reads "Hero: 14 rolls, +9.5 over average". Forecasts, `!dry` and `!simulate` don't count. Units the view can't see and private rolls stay out of a player's report.
- **#671 GUI clicks fill the input.** Clicking a cell puts its coordinates in the input line at the cursor, clicking a unit its id.
  - Today a left-drag pans the canvas and a plain click does nothing.
  - Proposed: a press and release without a drag; with Shift the unit's cell, with Ctrl a right-hand card of the unit (`!ent info`) in the log. The click-to-cell mapping is what #687 paints with.

- **#688 Boards that return to the bottom** (Discord). A map or roster board that chat has scrolled away is posted again under the newest messages.
  - Today a board is one message (a roster board a set of them) edited in place for as long as it lives.
  - Proposed: a rule `board_repost_after` (messages since the board, 0 = off, the default). The adapter counts messages in the board's channel; once the count is reached, the next refresh posts the board anew and deletes the old messages. A pan or a browse stays an edit.
  - Open: whether bot replies count (rec: every message).
- **#689 A camera that follows a unit.** `!map follow <eid> | turn | off`, per channel.
  - Today `!map center hero` sets the window once: in a probe the hero walked 30 cells and the window stayed at the start.
  - Proposed: the window recentres when the unit's body comes within a margin of its edge; `turn` follows whoever is acting. A pan or `!map view` ends it. A unit the channel's view loses is no longer followed, so the camera gives nothing away. Kept beside `channel_views` (display state, no undo step).
- **#690 Connected areas.** `cells_connected(x, y, same='template')` and a shape word `connected <x> <y>`: every cell reachable from a point through its neighbours.
  - Today `cells:tag:water` takes every water cell of the map, two separate lakes included, and an irregular room takes several rectangles.
  - Proposed: `same='template'` spreads over cells of the same tile template (a paint bucket: `!tile fill connected 5 5 glyph ~`), `los=<kind>` through whatever a line kind (#107) lets pass (a room up to its walls: `!reveal_fog red connected 5 5`). Charged to `formula_cell_limit`. #660 is the same flood with a number of cells; build them together.
  - Open: whether cells touching only at a corner connect (rec: no, 4 neighbours).
- **#691 Group moves through tight places** (user: more ways to handle allies in each other's way are wanted, the shape is open; discuss before building).
  - Today a group keeps its shape while walking and moves all or nothing: in a probe a squad of three was refused at a one-cell gap because one member hit the wall ("Group 'sq' move aborted: member 'b' is blocked"). Members ignore each other; an ally outside the group blocks the cell a walk ends on.
  - Candidates, each a word on the move or a rule with a per-unit override:
    - `column`: the first member walks the path and each other member steps into the cells the one ahead leaves, as snake segments do.
    - `loose`: each member ends on the free cell nearest its place in the formation.
    - `swap`: a mover ending on an ally's cell changes places with it.
    - `yield`: an ally in the way steps to the nearest free cell and the mover goes on.
  - Related: #637 (who may pass through whom), #419, #643 (steps inside actions). `move_step` in a custom action should be able to use the same words.
- **#692 Choosing several options.** `choose_many(prompt, options, n, up_to=False)` returns a list.
  - Today `choose()` takes one: three targets are three menus, with the picked option taken out of the list by hand.
  - Proposed: one Discord menu that takes several picks (at most 25 options a page), `answer=a,b,c` typed; the replay, the journal and `private_choice` treat it as one answer. `up_to=True` accepts fewer, none included.
  - Open: the same option twice (rec: refused unless `repeat=True`, for three missiles at one target).
- **#693 Events between linked matches.** `emit(name, payload, match='arena2')` fires the event in a match that links the sender (`!match link`, the receiver's consent, as for `transfer_entity`).
  - Today units cross between linked matches and events don't: `emit()` takes no `match`.
  - Proposed: the receiver's global handlers and zones run on their own match, with `sender_match` bound; its own undo step ` (event from <src>)`, both journals recording a state, as a transfer does. No reply value comes back.
- **#694 Calls that may fail.** `attempt('<function>', ...)` runs a built-in or a `!func` and gives None on a refusal; only what that call changed is undone, and the program goes on.
  - Today a function that refuses inside an action (a full vehicle, no free cell, a missing slot) cancels the whole action (`use_action` answers False when the action it runs fails). The way around is testing first (`can_mount`, `fits_at`, ...).
  - Proposed: the inner rollback `use_action` has; `attempt_error()` gives the last refusal's text. Mutating, so refused in `$()`. `fail()` inside a `!func` counts as a refusal.
  - Open: a formula error such as a misspelt var (rec: still cancels the action, so mistakes stay visible).
- **#695 Show the working.** `!eval show "<expr>"` prints an expression step by step: `roll('1d20') + str + 2` → `14 + 3 + 2` → `19`.
  - Today `--trace` lists reads and writes, and a false `!assert` shows the values it compared.
  - Proposed: the values of calls, reads and names filled in, then each operation; a program shows its last expression and its locals. Read-only unless the formula writes, as `!eval`. Follows `formula_text_visibility`.
- **#696 Whole-map effects.** Sprite-effect records (#624) on a map, applied to the finished image: a night tint, a sepia flashback, a red alert.
  - Today effects act on a unit, tile, zone, corpse or overlay.
  - Proposed: `!map effect add | remove | list | clear` in the grammar the other effect commands share, stored in a map var named by a rule; conditions read match and map vars (`match.hour >= 20`). Outline and glow don't apply. Images only.
  - Open: coordinates and legend (rec: left clear).
- **#697 Accessible map images.** Line styles on outlines, and a text description on every posted map.
  - Today the default look tells teams apart by outline colour alone, and an outline record holds color, width and opacity; posted map images give Discord no description for screen readers.
  - Proposed: `style` on the `outline` effect (solid, dashed, dotted, double) and per team in `team_colors`; the description lists what the channel's view shows, from the scene model behind `!map scene list`, cut at Discord's limit.
- **#698 Sprite check.** `!sprite list [prefix]`, `!sprite show <name>`, `!sprite missing`.
  - Today a unit whose `sprite` names no file is stored without a word (probe: `no_such_picture`), and no command lists the pictures a server has.
  - Proposed: `list` covers the server's and the shared folder, `show` posts one, `missing` names every unit, tile, zone, status, template and rule of the match that asks for a picture the server lacks. `!system lint` lists the same for a system.
- **#699 Crash alerts.** `!owner alerts here | off`: each new crash posts one line in that channel (ref, server, match, command).
  - Today crashes wait in `!owner errors` until someone looks.
  - Proposed: the channel kept in bot_settings.json; the same crash again within an hour updates its line with a count. Failed disk saves count as crashes, as in the log.
- **#700 README and generated reference.** The repo has no README, no list of required packages and no install steps; the reference exists only inside the bot's `!help`.
  - Proposed: a README for hosting the bot, a `requirements.txt`, and `tools/make_reference.py` writing pages for every command, gamerule and formula function from the texts `!help` prints. A check in the suite refuses pages that are out of date.
- **#715 Your own gamerules.** A system declares a rule: a name, a type, a default, limits and a description, and the bot treats it like an engine rule.
  - Today `!system set default storm_strength 5` is refused as an unknown setting, so a ruleset's numbers end up in match vars or in formula text.
  - Proposed: `!system rule new <system> <name> <int|float|bool|text|formula> default=<v> [min=] [max=] [choices=] [desc="..."] | edit | rename | remove <system> <name>`. `!system set` / `unset`, `!help rule`, `!help find`, `!system rules` / `info` / `diff`, inheritance, export and `rule_get()` read it. A rename rewrites the formulas naming it (§7.25).
  - The user's condition: a reader always sees which kind a rule is. Custom rules are a library of their own (`custom_rules`), listed under a heading of their own and marked "custom rule of `<system>`" in every reply that names one; an engine rule's name is refused at creation.
  - A pack of rules (wounds, morale) switches on and off with a bool rule its passives, statuses and damage steps test in their conditions: a passive with `condition="rule_get(...)"` fires only while the rule is on (probe).
  - Open: 1. an engine rule added later under the same name (rec: loading keeps both, warns, and `rule_get` reads the custom one until it is renamed); 2. who may declare one (rec: whoever may edit the system).
- **#716 Rulebook data every match reads live.** A store on the system for what a rulebook prints as tables: damage type against armour, XP thresholds, prices.
  - Today default match vars are copied into new matches only: one added in a probe read as missing in the running match.
  - Proposed: `!system data set | unset | list | get <system> <path> [<value>]`, a merge store (a child system overrides single entries), `system_data(path, default=None)` in formulas, read live like the zone definitions and the vocabulary.
  - Open: 1. writes from formulas (rec: none, every match on the system shares it); 2. a match's own override (rec: later, with #295).
- **#717 Rules that do nothing here.** `!system lint` names changed rules another rule switches off: a `fog_glyph` with fog off on every map, an `atb_*` formula outside `turn_mode atb`, `team_turn_order` outside team turns.
  - Today lint reads formulas only (probe: "all clean" with `fog_glyph` set and fog off).
  - Proposed: a registry key `needs` (an expression over other rules) on the rules that have one, checked for existing names at import; `!help rule` prints it, and `!system set` adds one ℹ️ line when the rule just set has no effect yet.
- **#718 Renaming from formulas.** `set_name(eid, name)`: spawn code drawing each goblin's name from a table, a title earned with the fifth kill.
  - Today `entity[self].name = ...` is refused as a reserved path, only `!ent rename` renames, and `!template spawn` takes no `name=`.
  - Proposed: the function calls what `!ent rename` calls (length limit, one line); `name=` on `!template spawn` and the `summon_template` family, with `{n}` for the number under `count=`.
- **#719 Sharing out an amount.** `choose_split(prompt, options, total, each_max=None, exact=True)` returns `{option: amount}`: five missiles over three goblins, 20 healing over a party.
  - Today: one `choose_number` per target, the remainder worked out by hand.
  - Proposed: one Discord form (a form has five fields, more options go page by page), typed as `answer=gob1:3,gob2:2`, one answer for the replay and the journal, as #692's.
- **#720 Combined shapes in commands.** `burst 5 5 3 minus burst 5 5 1` is a ring, `plus` joins, `and` keeps the overlap.
  - Today formulas combine cell lists (`cells_minus`, `cells_union`, `cells_intersect`), and a command takes one shape (probe: "Unknown metric `minus`").
  - Proposed: in the shape grammar (#594), so `!tile fill`, `!zone fill`, `!map preview` and `shape_cells()` take it, read left to right.
- **#721 Reading the past.** `!at round 3 !list` runs a read-only command on the match as it stood then and changes nothing.
  - Today an older board shows only after an undo, or as a difference in `!history diff`.
  - Proposed: `!at <round <n>|turn <seq>|command <n>|save <name>> <command>`, the match built from the snapshot for that one command, only for commands the pause lets through (`READ_ONLY_SUBCOMMANDS`); the reply opens with the moment it shows.
  - Open: who may use it (rec: hosts first; a team view of the past needs the fog of that time, which the snapshot holds).
- **#722 Reasons on commands.** `!ent hp bob -5 # fell in a pit`: what follows ` # ` is a reason, kept with the command in the history, the undo preview, the journal and the event log.
  - Today it is refused as stray words; `!history note` labels only the latest snapshot.
  - Open: 1. commands whose last slot is free text or a formula, where `#` may be content (rec: no reason there); 2. showing it in a player's channel (rec: yes, the text was typed there).
- **#723 Percent amounts.** `!ent hp bob 50%`, `!ent hp bob -25%`, `!ent damage gob 10%`, `!ent heal gob 10%`. Each is refused today ("must be a whole number").
  - Open: 1. of the maximum or the current value (rec: the maximum); 2. rounding (rec: `damage_rounding` / `healing_rounding` there, `rounding_mode` for `!ent hp`).
- **#724 Aligned text tables.** `columns(rows, headers=None, align=None)` returns a table in a code block for `say()` lines, cards and macros; a list of lists or of dicts.
  - Today `fmt` pads to widths the GM works out.
- **#725 A players' window in the GUI.** A second window with one team's view for a TV or a shared screen, while the main one shows everything.
  - Today `gui.py` has one canvas, whose view the last `!map` set.
  - Proposed: a toolbar entry listing the match's teams; the window draws that team's scene (fog, hidden layers, coordinates), follows the active map, has its own zoom and is redrawn after each command. No input line and no log, so nothing a host reads reaches it.
- **#726 Questions while a template spawns.** `choose()` and the other choices work in on_spawn code: class, starting weapon, points to share (#719). Character creation as a few Discord menus.
  - Today the spawn is refused with the advice to type `answer=<value>`, which `!template spawn` then refuses too (probe).
  - Proposed: the choice replay of an action, around the spawn (a spawn already rolls back when its code fails); `answer=` on the command; in an action that summons, the questions join the action's own.
  - Open: 1. `count=5` (rec: asked per unit, `answer=` words in order); 2. a spawn nobody typed, from a hook or a schedule (rec: a `default=` on the choice, else the spawn is refused as today).
- **#734 History of one definition.** `!func history dmg` lists a function's earlier versions, `!func revert dmg 2` brings one back; the same for status and zone definitions, tables, macros, watchers and tile templates, on a match and on a system.
  - Today the way back to one function's old text is undoing everything done since: `!system undo` takes back server-wide edits newest first (probe: a table defined between two versions of `dmg` goes with them), and on a match `!undo`. A redefinition prints the old and new text once.
  - Proposed: the replaced record kept with its author and time, the newest n per definition (an owner limit, counted in the server's storage); `history <name> [<n>]` lists them or prints one beside the current text; `revert <name> [<n>]` stores the old version as a new edit through the ordinary `def` path, so it is undoable, journaled and checked. A rename keeps the history; a removed definition can be brought back while its versions last.
  - Open: 1. match copies as well as system ones (rec: both, the match's kept in its own state file apart from undo snapshots); 2. entity and partial templates, whose old versions already wait 24 hours for `!template restore` (rec: the same commands there later).
- **#735 Editing stored code in a form** (user: Discord and the local GUI both get it). `!func edit dmg` opens the body as it stands, with its real line breaks, to change and save.
  - Today `!func edit` is no command: the body is copied from `!func info`, its quotes fixed and the whole `!func def` sent again, or `!search <text> replace=<new>` changes every formula holding the text.
  - Proposed: one optional surface capability (`offer_editor`, beside `prompt_choice`), so every surface shares the command, the checks and the saving:
    - Discord: a reply with an Edit button (a form opens only from a click or a slash command), then a text box holding the body;
    - GUI: an editor window with the body, Save and Cancel, the syntax error shown under the text while it stays open;
    - CLI and the harness: the `def` line with the body, ready to change.
  - Saving runs the ordinary `def` path as the person who saves: access, undo step, journal. On Discord a refused text comes back with the error and an "Edit again" button that still holds it.
  - Where: functions, macros, tables, action bodies and conditions, passives, status and zone hooks, on_spawn code. The formula index's slot registry (§7.25) names each place and holds its writer, so one `!edit <kind>:<name>` can reach them all.
  - Open: 1. a body longer than Discord's text box, 4,000 characters (rec: refused there with the length; the GUI has no such limit); 2. the text changed by someone else since the form opened (rec: refused, both versions shown); 3. `!edit <kind>:<name>` or an `edit` on each command (rec: both, the second an alias).

## Medium (a subsystem slice)

### Still open

- **#16 Path cost, reachable cells and pathfinding.**
  - `path_cost(eid, x, y)` and `reachable_cells(eid, budget)`;
  - a per-tile `move_cost` field;
  - a diagonal-cost rule.
  - All of these are footprint-aware.
  - Built-in A* search under them (user): `find_path(eid, x, y, map=None, max_cost=None)` returns the anchor cells of the cheapest route (empty when none), the route a walk would take and the one #17 walks; `path_cost` is that route's cost and `reachable_cells` the same search run as a flood to a budget. A primitive a formula, action, command or scripted behaviour calls: the caller names the destination and the engine finds the route (CLAUDE.md §1).
  - Each step judged as a walk judges it: the whole body fits, block_walk with `self` = the mover and `move_dir` bound (a one-way door holds), occupancy (passing through allies an open question), voids off the map, diagonals per allow_diagonal_movement. No hooks fire while it plans.
  - Cost: each step charged against `formula_cell_limit` (cells expanded), so a search follows the map; the heuristic is the step metric times the cheapest step cost, so it stays admissible when `move_cost` is below 1.
  - Open questions (recommendation after each): a move cost computed by a formula per cell, or data only (data first, a formula rule later: a formula per expanded cell is the slow path); zones adding to a cell's cost (yes, a zone's `move_cost` data summed with the tile's); cross-map routes (no).
- **#17 `!ent move <id> to <x> <y>`.** Walks the route #16 computes step by step, firing every per-step hook. The GM or player invokes it; the engine only finds the path.
- **#18 Team relations matrix.** Allied / neutral / hostile between pairs of teams, feeding `is_hostile`, the relation filters and disguise checks.
  - Raised and parked by the user: the topic may need a proper team object (a `Team` class holding a team's data, stances and vision settings); today a team is the bare `team` var text plus `team_data`. Settle that first. Today: `is_hostile` = different teams, `ally` filter = `same_team`, `is_attackable` = hostile unless `friendlyfire`; fog vision, fog memory, reveals, `pov_own_team_visible`, disguises and `team_data_visibility own` compare one team name.
  - Open questions (my recommendation after each):
    1. Where a stance lives: each team's data under a checked key (`!team set red relations.blue ally`, checked in `team_set` like `tags`), or its own match field. Rec: team data.
    2. One-way or mutual: one-way (`is_hostile(a, b)` reads a's team's stance toward b's; allows a betrayal), plus `!team relation <a> <b> [<stance>] [mutual]`. Rec: one-way.
    3. Which stances: a fixed `ally` / `neutral` / `hostile`, a team's stance toward itself always "same team". Rec: fixed.
    4. Pairs with no entry: rule `team_default_relation` (default hostile, today's behaviour) and `teamless_relation` (default hostile).
    5. Predicates: `is_same_team` unchanged, `is_hostile` = stance hostile, new `is_ally` (same team or ally) and `team_relation(a, b)` (same / ally / neutral / hostile); the `ally` filter widens to allied teams, `same_team` stays strict, a new `neutral` filter. Open: should `ally` widen?
    6. Attackable: replace `friendlyfire` with a word-list rule `attackable_relations` (default `neutral,hostile`; friendly fire on = `same,ally,neutral,hostile`).
    7. Disguises: a word-list rule `disguise_seen_by` (default `same`, today's behaviour; `same,ally` widens it).
    8. `team_data_visibility` gains an `allies` mode; under `own` a team can't read another's stance toward it (a secret betrayal stays secret). Rec: yes.
    9. A `team_relation_changed` event on the bus (team, other, old, new)? A watcher composes it. Rec: no, unless wanted.
    10. Per-unit stances (a charmed unit hostile to its own team): left out, a charm changes the team var. Rec: defer.
- **#19 Shared vision between allied teams.** Allies see what each other sees under fog. Needs #18.
  - Parked with #18 (same note on a team object). Open questions:
    1. Who shares: a per-team list in team data, `shares_vision_with: [blue]` (red shows blue what red sees), plus a rule `allied_vision` (default on) sharing wherever the stance is ally. One-way, direct only (red -> blue -> green doesn't give green red's view).
    2. What's shared: current sight and active reveals. Fog memory: the receiver remembers what it sees through the shared view from then on, without inheriting the ally's older explored cells.
    3. Allied units and stealth: a sharing team's units show to the receiver like its own units, past `entity_visibility_condition`; a word-list rule `pov_always_visible` (default `same,vision`) replacing `pov_own_team_visible`.
    4. Formula reads: `team_sees_cell`, `team_sees_entity` and `map_seen_by` include shared vision, with `shared=False` for a team's own units only; `can_see` and `visible_entities` stay per unit.
- **#20 Vision cones.** A `fog_vision_arc` var combined with facing limits what a unit sees.
- **#21 Cover primitive.** `cover_between(a, b)` gives the fraction of the line between two units that is obstructed, footprint-aware.
- **#24 Action economy, what composition leaves.** Turn resources compose today (scenario 1357): a per-turn scratch mark (`this_turn`, #243) spent by an action's `cost` and shown by its `list_note`; per-turn use counts read `actions_used`; range, sight and relation are a `target_condition`; cooldowns shipped (#22). Open: walking spending a `moves` budget by rule (D3): each step of a walk on the unit's own turn takes one, a walk longer than what is left is refused before it starts, pushes and teleports never spend, and modifiers can raise the budget (Solis Agility, Slow).
- **#26 Ready / delay a turn.** `!turn delay <after_eid>` moves the current unit to act after another unit this round.
- **#28 Player-controlled units.** A `controllers` list on a unit; a player's commands on their own unit skip approval.
  - A sketch written against the combat systems (docs/combat_systems_fit.md):
    - A `controllers` list per unit (user ids; `!ent control <eid> <@player ...> | clear`). Saved with the unit, stripped from templates and transfers like other identity data.
    - Gate: a player's command whose unit argument they control skips approval when the command is on a `player_unit_commands` rule list (default: `action`, `ent move`, `ent face`, `mount`). Everything else still queues for approval.
    - `caller()` in formulas returns the typing user's id (None for the host's CLI); `controls(user, eid)` tests it. An action can then refuse "not your unit" by itself.
    - Possession: the status's add hook sets `controllers` from its data (#227 `data=`), and the removal hook restores them.
    - The per-player access overrides that shipped (`@<user id>` keys) remain for whole commands.
  - From the combat systems:
    - Temporary control: possession sets the unit's `controllers` for as long as it lasts and restores them on removal.
    - Summons follow their summoner's controllers (#223). FCS1: "summoned units are controlled by the user"; FCS1 Umbral Clone (a copy of the user, controlled by the user).
    - A `!ent control` listing for hosts; a spectator role that can read and never act (#190).
- **#30 ASCII map import.** A pasted text block plus a glyph → tile template (or unit template) legend builds a board.
- **#32 Procedural generation.** `noise(x, y, seed)` plus room and cave helpers that write tiles.
- **#33 Hidden rolls.** `!roll secret ...` shows the result to hosts only.
  - Formula rolls are hidden with `say(text, private=True)` (#215); this entry is the typed `!roll secret`.
- **#34 Session recap export.** The event log as markdown, filtered by POV, for posting a session summary.
- **#138 Tethers.** `tether(a, b, max_dist, mode=drag|block)` keeps two units within a distance, either dragging the follower along or refusing the move. For grapples, leashes, chained prisoners and harpoons.
- **#139 Movement layers.**
  - A per-unit `layer` (ground / air / burrow) with occupancy tracked per layer.
  - A flyer passes over a ground unit or shares its cell, and block conditions can read the layer.
  - Heights (#37, `docs/height_design.md` Q15) would cover flyers sharing a cell with ground units in a game with a vertical axis; a burrowing layer, and layers in a game without heights, stay here.
- **#141 User-defined commands.** `!cmd def <name> <usage> <body>` registers a command with named arguments, an access level and help text that runs an action or macro body. Players type `!attack goblin`, and the usage string feeds the stray-word check and Tab completion.
- **#144 Phase-based rounds.** A `round_phases` list (e.g. move, then act). `!turn next` cycles every unit through phase 1 before phase 2, with phase hooks.
- **#146 "What changed" view.** `!map changes` marks the units and cells that changed since the start of the current turn (or since you last looked), for players catching up on Discord.
- **#147 Image-map labels.** Optional HP bars, name labels and a row of status icons on sprites, each toggled by a rule.
- **#148 Live combat log channel.** Event-log lines posted as they happen to a channel bound as `log`, filtered by that channel's POV.
- **#150 Stacks that tick on their own** (user, after the status bundle: on the list, out of that bundle's scope). Each application of a status is its own stack with its own level, duration, data and `__source`, and the status's tick runs once per stack (`stack_id` / `stack_level` bound): an archer's bleed deals its 2 a turn and credits the archer, a knight's deals its 5 and credits the knight, each ending on its own timer, with `if_source_lost` and source-clock ticks (#310) per stack. Neither `layered` (the highest level acts, one data dict and one source) nor `layered_sum` (#625, shipped: one tick at the summed level) can do this; today it is a data list in the instance plus a per-entry loop in the tick, with kill credit routed by hand.
  - Also parked (user: skip for now): counting same-level stacks apart ("at 3 stacks of chill, freeze") and `max_stacks` with an overflow rule (replace the oldest / shortest, refuse).
  - Design notes carried from the first sketch: one instance per name holding a stack list, the instance's level and duration engine-kept; a counter inside a per-stack tick changes that stack only; a stack at 0 drops and the last removes the status (`expired`); hooks stay status-level with `stack_id` / `stack_event` bound; resistance per application, dispel removes all, transfer moves all, a grant owns one stack; `status_stacks(eid, name)`, `stack=<id>` on the status reads and writes, a `{stacks}` placeholder.
- **#152 Directional armor and coverage** (§8 combat layers). Per-part, per-side armor values and coverage %, with `armor_at(target, part, side)` and a mitigation helper the GM's damage formula calls. Primitives only.
- **#153 Vehicle follow-ups** (§8). Cover for riders inside a vehicle, a footprint per rider, and shared fuel or initiative between nested vehicles.
- **#155 GM test runner.** `!test <macro>` runs a macro full of `!assert` / `??` checks in a throwaway clone of the match and reports pass/fail. The scenario harness, for a GM's own rules.
- **#157 Edge-aware `side_hit`** (§8). For long bodies, the body edge an adjacent attacker touches decides the side hit.

### New

- **#631 Team turn variants** (later work from `docs/team_turns_design.md` §11). Alternating activation (Kill Team, Descent, Lancer): a side activates one unit, then play passes to the next side, until every unit has acted; a third `turn_mode` built on the done marks. Limited activations (user, chess-like): a side may use at most N units in its turn, then the turn ends (chess: 1); alternating activation is N = 1 plus the once-a-round rule, so design the two together. A ready vote for ending a side (each of the side's players marks ready).

- **#189 Game time.**
  - `time_per_turn` / `time_per_round` rules, `game_time()`, and `!time advance 8h`.
  - Schedules and status durations can key on game time, for torches burning out, 10-minute spells and travel between fights.
  - The engine only counts time; what it means stays with the GM.
- **#190 Spectators** (the role part shipped: `!server perms` capabilities and `!host access ... role=`).
  - A spectator binding: a read-only channel with a POV that refuses every state-changing command outright, without queuing it.
  - Capabilities are a fixed set for now (user call); custom capability sets per role are open.
- **#191 Tiled map import.** A Tiled JSON map becomes tiles through a GID → tile-template legend, and its object layer becomes template spawns. Sprite users can build maps in a real editor.
- **#193 Partial references in statuses and passives** (§8; you said "discuss after partial templates shipped"). Today only var subtrees can reference partials; statuses and passives stay owned by the template.
- **#195 Revive from a template** (§8). `revive(eid, template=...)` regrows lost parts and restores stats from a template.
- **#196 Deep-illusion disguise** (§8). Today a disguise changes only what outsiders see. This one also fools their targeting and queries (relation filters, `!find`, `nearest_entity`).
- **#209 Tracked unit references.**
  - A rule `unit_ref_paths` (var paths, `*` for any key: `pet, grappling, summoner, minions.*`) names vars that hold unit ids. The engine treats them like its own link fields:
    - removing the named unit clears the ref, and a list drops the entry;
    - a clone or copy remaps refs that point inside the copied subtree;
    - a template save stores them relative to the root, as part ids are;
    - a transfer strips refs to units left behind.
  - Probe on 836e3af: `hero.pet = summon(wolf)`, then `remove_entity(wolf)`, then a new, unrelated summon is minted `wolf` again, and `entity[entity[hero].pet].hp` reads the new wolf's 9. `!ent clone hero hero2` copies `pet = 'wolf'` too.
  - This is CLAUDE.md §5's dangling-relational-id class moved into GM data, where nothing guards it. A smaller first step: a `reuse_unit_ids` rule (off = a match never mints an id it has used before, as a corpse's id stays taken while the corpse lies).
  - Builds on it: #56 (status source), #138 (tethers), #223 (`summoned_by`), NCS Taunted (the taunter), FCS1 Grab (the carried unit).
- **#210 One coordinate grammar.**
  - Commands: every `<x> <y>` slot also takes one word `x,y` or `x,y,map`, and `@point` once #76 exists; `map=` stays.
  - Formulas: done in pass 46 (the document 2 pass 25 fixes, F21 / L15): every x, y pair takes a coordinate list in the x slot (`[x, y]` / `[x, y, map]`, `formula._coord_lists`), the summons take the map in the slot after the coordinates as `move_entity` and `summon_template` do, and `id_prefix` is keyword-only. Left: making every argument after the coordinates keyword-only (`summon_near(t, [3, 3, 'deck'], radius=2)`).
  - `!action ... map=<map>` names a location target's map since pass 46 (F22).
  - No command and no formula function takes arguments after its map slot: commands take `map=` anywhere, the spatial functions take `map` as a keyword, and the placement functions with a positional map slot have it last. So leaving the map out never needs a placeholder.
- **#211 Hook timing report.**
  - Each top-level command records the time spent in every passive, watcher, status tick, tile / zone hook and `!func` it ran (runtime-only, the last N commands per match). `!match perf [n]` lists the costliest by total and per-call time; `!owner perf` does the same across servers.
  - Document 2 timed an 18-deep `!func` recursion at 2.0 s, one `emit` at 5.4 s and a 60 s command (X4, X5). A GM whose bot stalls has no way to see which formula did it.
  - Pairs with #197: the work counter stops a runaway, this report names it.
- **#213 Starter systems.**
  - Two or three ready systems shipped with the bot as data, loadable on any server: status definitions, templates with actions, passives, tables, macros, a demo map.
  - Solis is a natural first one: its core is already built in `audit/combat/solis1.txt` and `solis2.txt`, and it is the smallest of the three systems.
  - The engine has no combat or inventory by design, so a new GM starts from an empty system. The scenarios show every piece on its own and none of them as a game. A starter system shows the composition, and doubles as a realistic board for the chaos harnesses.
  - Shape depends on #162 (system packs) or a bundled `!store load` save.
- **#227 Status application options.**
  - `source=` shipped with #25 (`status_source`, a tick's default attacker); `data=`, `cap=` and the definition fields stay open.
  - `status_apply(..., data=None, cap=None)`, and the same keys on `!status apply`:
    - `data` is merged into the instance before any add hook runs (L8: possession's new side, the taunter of a Taunted unit);
    - `cap` limits the resulting level for this application only (FCS1 weapons: "inflicts lvl 1 burn, can stack up to lvl 2"; the attack scales the cap by the attacker's damage buffs).
  - Definition fields:
    - `cancels: <token>` with `cancel_mode: remove_both | subtract` (Solis: a burn on a frozen unit removes the freeze and doesn't apply; FCS1: burn and freeze subtract levels and the remainder lands);
  - Removes D7 and most of D16. FCS1's "only on ≥ 1 damage" stays in the GM's attack, where the damage is known.
  - From the combat systems:
    - FCS1 "statuses from attacks only apply if the target takes at least 1 point of damage" as an `on_damage_only` flag that the GM's damage step reads.
- **#231 Rules handbook export.**
  - `!match handbook [file]` / `!system handbook <name> [file]` writes a Markdown file to the saves folder (or posts it in parts):
    - status definitions with a `description` data field, levels, ticks and stacking in words;
    - actions on templates with their descriptions, costs and ranges;
    - tables;
    - the rules that differ from the defaults.
  - The user's groups keep their rules as documents (like the three evaluated here) and implement them by hand; this shows the bot's actual version next to the document and keeps the two in step.
  - Reuses #202's function table for formulas it quotes.
- **#239 Kill credit and damage attribution.**
  - The `killer` binding on `on_death` shipped with #25; the per-pair tally stays open, with #240.
  - The engine keeps a per-match tally of damage dealt and taken per pair of units.
  - The game need: FCS1 rewards that depend on who killed whom.
    - A base human gains 40% of their stamina capacity per kill; Bloodthirst adds more.
    - Executioner refills its user after a kill.
    - "You only receive rewards for the enemies that actually get killed."
  - Today `on_death` binds no attacker (`dupact.out`: `attacker=None`). An action can credit itself by checking the target's hp after its hit; a kill by damage over time can't be credited.
- **#240 Battle report.**
  - `!match report`, and automatically after `declare_winner`: per unit damage dealt and taken, kills, statuses applied, turns taken, fled or dead.
  - A GM `report_formula` per unit adds the system's own lines: FCS1 XP (an enemy's XP value scaled by comparing the gear tier with the match tier), FCS1 loot rolls, Solis value points ("fleeing hunters won't get any value points").
  - Builds on #239 and #241.
- **#249 Definitions as text.**
  - `!match export defs` prints a match's definitions (status definitions, global and team passives, functions, tables, tile templates, watchers, macros, aliases) as one JSON block. `!match import defs <json>` loads them into another match, on any server, through the same checks as each command.
  - This is how `!template import` already moves units between servers, and a step toward #162 system packs without the packaging.

- **#291 Typed action arguments.** Builds on #228: `args: {dest: {type: location}, ally: {type: entity}}`, parsed, coerced and view-checked like the main target. For "throw an ally to a cell" and "swap two units". Today a second target is raw text with no existence or view check.
- **#292 Action area preview.** `!action <eid> <name> <target> preview` marks the cells and lists the units the action's `affects` gives for that target; nothing runs and no dice roll. Complements #238, which reports refusals.
- **#293 Timed entries in the turn order.** `!turn event add <name> <initiative> <formula> [once]`: a named entry that fires when the order reaches it, then the order moves on. For lair actions, "at initiative 10 the lava rises", reinforcement waves. It appears in the forecast; today the GM parks an invisible unit somewhere.
- **#294 Team seats.** `!team seat <team> <player ...>` assigns users to sides. A seated player's commands on their own side's units skip approval for the commands on a `seat_commands` rule list, and the turn line can name the side's players. A per-side cousin of #28's per-unit controllers, sharing its gate.
- **#295 Per-match rule layer.** `!match rule set <rule> <value>`: a last layer after the system chain, saved with the match, undoable, shown by `!help rule`. For "this one fight has friendly fire"; today that takes a child system per match.
- **#296 Conditional tags.** A system library `tag_rules` (`bloodied: "entity[self].hp * 2 <= entity[self].max_hp"`): a unit carries the tag while the expression holds, so every tag filter (action immunity, `!find tag:`, modifiers, step filters) reacts to state. Cost is one evaluation per rule per unit read, so it needs a per-command memo and an owner limit.
- **#297 Bags.** Tables drawn without replacement: `!table bag <name>`, `table_draw`, `table_left`, `table_reset`, on the match RNG, saved and undone with the match. For card initiative, loot decks and chit-pull activation.
- **#298 Campaign vars.** `!server var set|get|del|list` and `server_var_get` in formulas: values shared by every match of the server (a day counter, faction reputation). Reads go into the journal the way prefab reads do.
- **#299 Match archive.** `!match archive <id>` / `unarchive`: a finished match leaves memory and the lists, keeps its files and refuses commands until brought back.
- **#300 `!match doctor`.** The chaos harness's invariants run on the live match: dangling ids, units off the map or on voids, statuses without a definition, actions calling missing functions, units standing on cells that block them, the turn pointer. `fix` repairs the ones with a single right answer.
- **#301 Live turn-order board.** `!turn autoupdate`: a Discord message showing the turn order that refreshes as map boards do (`!list autoupdate` / `!state autoupdate` shipped as roster boards, W15).
- **#302 Recipe book.** `!help recipe [topic]`: the composed patterns (channeling, charge-up, summon lifetime, a reach-aura attack, corpse decay, a one-way door) as searchable entries, each backed by a scenario in the suite so it keeps working. It helps a GM by showing how to build common composite mechanics, the companion to the "compose it from primitives" rule.
- **#304 Neighbour-aware tile sprites.** A tile template's `sprite_auto: wall` picks `wall_<mask>` by which neighbours share the template, so walls and coasts join up. Graphics only.
- **#336 `!simulate compare`.** Two commands run on the same seeds, reported side by side with the difference. For balancing weapon A against weapon B.
- **#337 Seat bonuses.** A mount slot's `modifiers` and `grants_unit_tags` apply to its rider while seated (a gunner's seat, a howdah's cover). Slots carry actions today and nothing else.
- **#339 Destructible objects.** A zone with pool vars takes damage packets (`deal_damage` on a zone, steps and hooks included, an `on_destroyed` hook). Completes the object story with zone targets and zone actions (#311, #338, shipped); today a breakable door has to be a unit.
- **#341 Sighting events.** `on_unit_sighted` fires when a unit first enters a team's sight under fog, and a rule `sighting_stops_movement` ends a walk at that step, as Wesnoth does. Cost is a sight check per step, charged to `sight_check_limit`.
- **#342 Revealed private vars.** `reveal_var(eid, path, team)` / `!ent reveal`: that team reads the private var from then on, stored per unit like `actions_seen`. For Analyze and Identify skills.
- **#343 Banded display of private numbers.** A rule `private_var_bands` (`hp: healthy:75%, wounded:40%, critical`): a reader without access sees the band, as sizes show a category. Gives "bloodied" without exposing the number.
- **#346 Scenario coverage report.** `run_scenarios.py --coverage` lists the subcommands, rules and formula functions no scenario exercises. Points the next audit pass at untested code.
- **#347 Benchmark suite.** `tools/bench.py` times fixed boards (1,000 units on 150×150, 10,000 units) per command against a stored baseline and fails on a slowdown. Keeps the #197 gains from eroding.
- **#373 Bracket access for zones, teams and maps.** `zone[trap3].armed = false`, `team[red].gold += 5`, `map[deck].alarm`: the `entity[...]` syntax for the other stores, compiled onto their get / set functions. Pairs with the object ideas (#311, #338, #339).
- **#374 Initiative through modifiers.** A rule making the sort read `apply_mods` over the turn-order var, with a status change that alters it re-sorting as an initiative write does. Haste and slow become modifier records that end with their status; the twin of #95.
- **#375 Edge walls.** Tile data `walls: [up, right]`: thin walls on a cell's edges, blocking a step and sight across that edge from both sides. Today a one-way door through `move_dir` needs both cells authored, and sight has no edge concept.
- **#376 The event log records who saw each entry.** The teams able to see the unit when the entry was written, as `actions_seen` records them. It gives players a `!log` and is the base for the recap (#34), the log channel (#148) and "what changed" (#146). Today `!log` turns host-only once anything is hidden.
- **#377 Action forecast text.** An action field `forecast` (a read-only expression with the target bound) shown by `!action info <eid> <name> <target>`: "65% to hit, 8-14 fire". GM-authored and RNG-free, so players may read it while #238 keeps real outcomes with hosts. Uses #361.
- **#378 Command deadline.** An owner limit `command_time_limit_seconds`, tested at the points limits are already charged (loop iterations, cells, hook fires, macro steps); past it the command stops and rolls back with a note. A wall-clock stand-in for the deferred per-server work budget; a stopped command writes no journal entry, so replays stay consistent.
- **#379 Save format version.** Every file the storage layer writes carries a format number and loads run numbered migrations; the existing fix-ups (`LEGACY_IDS_OK`, `legacy_template_fixes`) become the first ones. For the public rollout.
- **#380 Reply snapshots.** `run_scenarios.py --snapshot` writes every scenario's full replies; `--diff` lists the replies a change altered. It catches drift no `??` asserts, and a PR can state "these 14 replies changed".
- **#381 Record a session as a scenario.** CLI `!as record <file>` writes the typed commands in scenario format with `??` lines taken from the observed replies. A bug found while testing after a merge becomes a scenario in one step.
- **#382 Parallel scenario runs.** `-j N`; scenarios already run in separate temp folders, and the suite runs twice per change (plain and under `FCS_SPATIAL_CHECK=1`).
- **#413 Restore one unit.** `!history restore <save> unit=<eid>` and `!undo command N unit=<eid>` put one unit's body back from a snapshot and leave the rest of the match alone. For a mistake noticed five commands late.
- **#414 Parameter sweeps in `!simulate`.** `vary=hero.str:10..20` runs n times per value and prints one row per value, for balance curves.
- **#415 Dormant maps.** A map var marks a map inactive: its units leave the turn order and their ticks and schedules pause until it wakes. The hold of a ship while the fight is on deck.
- **#416 Prefab anchors.** Named points inside a prefab (`anchors: {door_n: [3, 0]}`) and `align=door_n@x,y` on a stamp, so rooms snap together at their doors; `prefab_anchor(name, anchor)` reads one. Builds toward #32.
- **#417 Lazy matches.** A server loads each match on its first use; today a server's folder loads whole. Fits #197 and #299.
- **#443 Preview a system edit.** `preview` on `!system set` and the library editors: per match, what the edit would change (renamed vars, re-sorted orders, size sweeps, capped statuses). `!dry` refuses server-wide edits, and a system edit reaches every match at once.
- **#444 Pin a match's rules.** `!match pin system`: the match keeps a copy of its system chain and stops following live edits until `unpin`, the rule twin of `template_pinning`. A fight in progress stays as it began while the admin edits the system for the next one.
- **#445 Part actions on the body.** A body's `!action list` includes its living parts' actions (`via tail`), runnable through the body with `source` bound to the part; a destroyed part's actions drop out. Today the player has to know and type the part's id.
- **#448 Player-facing lines audit.** Move the engine-worded lines that remain into format rules: turn skipped, turn passes, reaction window options, block refusals, move replies. Follows "when in doubt, gamerule".
- **#449 Persona lines on Discord.** With a rule on, `say()` lines about a unit post under the unit's display name and sprite through a channel webhook. For tables that roleplay in the same channel; it can serve as a built-in stand-in for Tupperbox.
- **#450 Compressed history and journal files.** Undo snapshots and journal segments written gzipped (JSON shrinks roughly tenfold). The storage layer writes plain JSON, and undo history is the largest share of a server's quota.
- **#478 Observer passives.** A unit's own passive with `watch=allies|enemies|any [within=<r>]` fires when the hook happens to another unit, with `self` the owner and `subject` that unit. "When an ally dies I gain rage" then lives in the unit; today a team or global passive has to find the holders. Indexed per hook name, so units without one cost nothing.
- **#480 Simulate under other rules.** `rules=<rule>:<value>,...` on `!simulate` and `!dry` runs under temporary rule values, so a rule choice is compared by outcome before anyone edits the system.
- **#481 Personal aliases for commands.** `!my alias <name> <command ...>` per user, resolved before the gate and still gated. With the `me` token (#400) a player types `!slash gob1` on a phone instead of the full `!action`.
- **#482 RNG commitments.** `!match rng commit` publishes a hash of the seed, and `reveal` at the end lets players check through the journal replay that every roll came from it. For duels between the user's groups, where the host is also a player.
- **#501 Roster views.** Today `!list [full] [as=<team>]` (`_list_cmd_impl`) prints every visible unit in turn order through one format, `entity_line_format` (`_entity_line`); a multi-map match groups through `_roster_groups`. One format has to serve combat, inventory and initiative reading at once.
  - Surface: rule `roster_views` (view name → line format, a MERGE rule so a child system adds views to its parent's); `!list view=<name> [sort=<var path>[:desc]]`, the same two options on `!state`; rule `roster_default_view` (empty = `entity_line_format`).
  - Behaviour: a view's format takes every entity_line_format placeholder and passes the same validation (`_FORMAT_RULE_CHECKS`). `sort=` is a stable sort inside each group (map and team headings kept); a unit without a number at the path goes last; without `sort=` the order stays the turn order. The → marker, the part and mount suffixes and the Dead: section stay. Sorting reads through the command's VAR_READER, so a private var counts as missing for a reader who may not read it and the order reveals nothing. An unknown view is refused with the list of views.
  - Where: `_list_cmd_impl`, `_entity_line` (a format argument), `_roster_groups`, the `!state` handler, completion.py (a view slot).
  - Scenarios: a view changes the columns; `sort=hp:desc` with one unit lacking the var; a team-view channel sorting by a private var (order unchanged for hidden values); a two-map match keeps its headings; a 2×2 unit with a located part keeps its suffix.
  - Open question: whether a view may carry its own corpse line (`{line: ..., corpse: ...}`) or corpses always use `corpse_line_format`; the plain string form first is the recommendation.
- **#503 Pending notice for hosts.** Today a queued request is announced once, in the requester's channel; a host working elsewhere sees it only by typing `!pending`.
  - Surface: rule `pending_request_notice` (off / count / list, default count).
  - Behaviour: after a host's command on the match in a channel without a team view, the reply ends with "🕓 2 requests waiting (!pending)"; `list` adds each request's id, requester and command. It sits beside the held reminders in `CommandRegistry._run` with their test (`_acts_as_host`, `_view_pov(...) is None`, not `!as`). It shows once per change of the queue: a runtime dict keyed by (match, channel, host) remembers the ids shown, outside match state, undo and the journal, like the private-var reminder cooldown. `expire_pending_requests` runs first; `!pending`, `!approve`, `!deny` and `!cancel` print no notice.
  - Scenarios: a player queues from a team channel and the host's next command in the GM channel carries the notice once; a second host command carries none; a new request brings it back; `!as wait` past the expiry removes it; a host typing in a team-view channel gets none.
- **#504 Fork from the past.** Today `MatchManager.clone_match` copies the present state, resets owner / co-hosts, bindings, cameras, pending requests and pause, and gives the copy a fresh RNG seed, uid and an empty history.
  - Surface: `!match clone <new_id> [name] at=<save name | command:N | turn:N | round:N>`.
  - Behaviour: the snapshot is resolved the way `!history restore` and `!undo` resolve theirs, and its `Snapshot.state` becomes the copy's state. A snapshot has no rules, so the copy takes its rules from the source's current system through `apply_system_rules`, following `_restore_snapshot` (var-name sync, the stub-rules marker). Everything `clone_match` resets is reset; the source, its history and journal stay untouched. A missing or unreadable snapshot is refused with the reason.
  - Where: `clone_match` (a `state=` argument), the clone branch of `!match`, `_restore_snapshot` as the model; `_require_match_creator` already guards it.
  - Scenarios: save, play three turns, `!match clone fork at=start` gives a round-1 board while the source keeps its turn; `at=command:2`; an unknown save; the fork rolls from its own seed; a fork of a match with template pins keeps them.
- **#505 System glossary.** Tags have descriptions (`tag_vocabulary`), statuses and actions have description fields, and system terms ("bloodied", "standard action") have no home.
  - Surface: a `glossary` library in SYSTEM_LIBRARIES (term → text), read live like `tag_vocabulary` and `var_labels`; `!system glossary list|set|remove <system> [<term> <text ...>]` (administrator or the `systems` capability, modelled on `_system_labels`); `!help term [<word>]` for everyone, modelled on `_help_tag` (no word lists the terms of the channel's system).
  - Behaviour: lookup ignores case and a miss offers close names; `!help find` searches terms and texts; Tab completes terms (a term slot). Limits beside `VAR_LABEL_MAX`: a term up to 40 characters, a text of one line up to 500. Inheritance, hides, `!system unset glossary:<term>`, info / diff, server undo and the audit come with SYSTEM_LIBRARIES. The handbook export (#231) prints the glossary first.
  - Scenarios: set and read a term; a child system overrides one term and hides another; a player reads it in a channel with no match; an over-long text refused; `!system undo` takes an edit back.
- **#506 Sprite sheets.** Today `SpriteLoader.get(key)` loads `<key>.png` from the server's sprites folder, then the shared one (PNG only, `_safe_path`, cached by path and mtime, shrunk past `_SPRITE_MAX_SIDE`); each sprite is its own file.
  - Surface: a sprite key `sheet:<file>:<col>,<row>` (1-based) or `sheet:<file>:<name>`, wherever a sprite key goes.
  - Behaviour: a sidecar `<file>.sheet.json` holds `{"cell": [w, h], "margin": 0, "spacing": 0, "names": {"orc": [3, 2]}}`, a server-side file like the sprites. The loader caches the sheet and each cropped cell, refreshed when either file changes. A sheet keeps its full size under its own larger limit (the 2048 px shrink would move every cell); each cell obeys the normal one. A cell outside the sheet, a missing or malformed sidecar gives None and the renderer falls back to the glyph.
  - Where: `SpriteLoader` only; check that the places validating or printing keys (`!map scene list`, any key character check) accept `:` and `,`.
  - Testing: the harness can't see pixels, so a direct test builds a 2×2 sheet in a temp folder, renders through `render_scene_png` and compares the cell's pixels.
- **#508 Part-borne modifiers and tags.** Today `_raw_modifier_records` gathers from statuses, match vars, map vars, team data, the `modifiers` var and the `modifier_sources` roots, and `unit_tag_sources` passes tags from a root down to its parts. Nothing flows from a part up to its body, so a crippled leg needs hooks to slow the creature.
  - Surface: a part var `body_modifiers` (a bundle shaped like `modifiers`); a part var `body_tags` (a checked tag list, engine tags refused, like `grants_unit_tags`); a rider var `vehicle_modifiers`, with a slot field `rider_modifiers` (default true) to switch a seat off.
  - Behaviour: every living part of a root's subtree (hp above 0 or indestructible, the `__part_destroyed` latch clear) contributes its records sourced `part:<part id>.<key>` and its tags sourced `part:<id>`, to the root only. A destroyed part contributes nothing until healed above 0; a detached part stops; the read is live, no hook. `value` and `condition` run with self = the body root and `part` bound. A mounted rider (hidden ones included) contributes to its vehicle. `!mod show` lists them with their source, and `{tags_sourced}` names the part.
  - Where: `_raw_modifier_records`, `unit_tag_sources`, `checked_tag_vars`, `Match._children_index` for the body walk (a per-node subtree scan cost 12 s on a large board, X18).
  - Scenarios: a leg with `body_modifiers` speed +2, destroyed, then healed; a nested part (claw on an arm) reaching the root; a glued part and a region part; a detached part; a driver's `vehicle_modifiers` and a seat with `rider_modifiers: false`; a `body_tags` entry feeding `immune_to_actions_with_tag`.
  - Open question: self = the root with `part` bound (recommended), or self = the part.
- **#511 Per-map rule overrides.** Today gameplay rules are read as `self.rules.get(...)` with no map involved; display settings already have the pattern (`Match.map_setting(mp, setting)`: a map var, else the rule).
  - W32 (user request, overworld fit check: a world map and a battle map in one match move, act and die under one rule set): a map var named by `map_rules_var` (default `rules`) holding rule -> value; `!map rule set|unset|list [<rule> [<value>]] [map=]` (host, strict map resolution); `Match.map_rule(mp, key)` for a whitelist `MAP_OVERRIDABLE_RULES`, values checked by the rule's schema, a drift guard refusing `rules.get` of a whitelisted rule; `!help rule` and `!map cell ... for=` name a map override as the source; layers: system chain, match (#295), map. Whitelist: `allow_diagonal_movement`, `allow_diagonal_facing`, the `block_*` rules, `los_corner_mode`, `fog_los`, `fog_range_mode`, `friendlyfire`, the tile / zone / corpse block and opaque conditions, plus (this use) `actions_need_own_turn` (read on the actor's map) and `death_result` with `default_kill_function_effects` (read on the dying unit's map). Open: further rules (rec: these first, #16's move costs once built).
  - Surface: a map var holding rule → value, named by a new MAP_VAR_NAME_RULES entry (`map_rules_var`, default `rules`); `!map rule set|unset|list [<rule> [<value>]] [map=<map>]` (host, strict map resolution); a whitelist `MAP_OVERRIDABLE_RULES`.
  - Behaviour: `Match.map_rule(mp, key)` returns the map's value, else `self.rules[key]`, and every read site of a whitelisted rule moves to it (each has a map in scope). A value passes the rule's own schema check, a formula value its mode; a rule outside the whitelist is refused with the list. Layer order with #295: system chain, match layer, then the map. `!help rule` adds the map's value as a source line; `!map cell ... for=` names a map override when it decided the answer. A drift guard at import fails the build when a whitelisted rule is read through `rules.get`.
  - Scenarios: diagonal movement off on one map and on in the other, tried with a 2×2 body; `los_corner_mode` differing between a deck and the sea; a non-whitelisted rule refused; an invalid value refused; a map copy carrying its overrides; undo of `!map rule set`.
  - Open question: the first whitelist; the proposal is allow_diagonal_movement, allow_diagonal_facing, block_walk / tp / push / swap, los_corner_mode, fog_los, fog_range_mode, friendlyfire and the tile / zone / corpse block and opaque condition rules, adding others as games ask.
- **#513 Owner switch for a command.** Today a command found exploitable on a public bot stays reachable on every server until a redeploy.
  - Surface: `!owner disable <command> [<sub>] [server=<key>|all] [reason ...]`, `!owner enable <command> [<sub>] [server=...]`, `!owner disabled`.
  - Behaviour: stored in `data/bot_settings.json` beside the ceilings and owner limits, per server key or `*`, with the reason. Tested in both `CommandRegistry.run` and `dispatch_no_snapshot`, after alias resolution and next to the administrator check, so batch, macro, foreach and `!run` lines, action `cmd()` lines, approved requests and held commands all meet it. The refusal: "`!ent tp` is switched off by the bot owner (reason)." `owner`, `help` and `whoami` can't be disabled.
  - Scenarios: a disabled subcommand refused when typed, inside a batch, through an alias, through an action's `cmd()` and through an approved request; `server=` scoping with `!as server`; the switch surviving `!as restart`; enabling again.
  - Open questions: whether the bot owner bypasses it (recommended: no, the goal is to close the code path); whether `!match replay` runs an entry whose command is switched off (recommended: refuse it and report the entry); a twin for formula functions (`!owner disable function <name>`) for an exploit through `$()` or a formula, recommended as a follow-up.
- **#529 Unit and cell choices.** `choose_unit(prompt, ids)` and `choose_cell(prompt, cells)` beside `choose()`, which takes any list and matches the typed answer as text. `choose_unit` shows each option by the name the asker's view may read and accepts an id or that name. `choose_cell` accepts `x,y`, and on surfaces that draw maps marks the options with the preview highlight and numbers them. Both validate the answer and replay through `answer=` like `choose()`.
- **#530 Question windows.** A body asks other units' players a question and waits: `ask_units(prompt, units, options)`. Today `choose()` asks only the player who ran the action, and reaction windows, the one place other players answer, are tied to reactions. The exchange stack that runs reaction windows gets a second window kind: the body stops at the call, each named unit's player answers with `!answer <eid> <option>`, the picks stay hidden from other teams until all are in (or the window expires with a default), and the body resumes with a dict of unit → answer, following the react-point machinery (the step re-runs from its start with the recorded answers). Uses: "each target drops prone or takes the damage", sealed bids, a trade the other player accepts (the action naming what may change hands), a defender choosing which part takes the hit. Open question: the default when a window expires (the first option, a named `default=`, or failing the action); a required `default=` is recommended.
- **#531 Rectangular bodies that turn.** A 3×1 cart facing right becomes 1×3 when it faces up. Today a footprint is fixed vars; in a probe a 3×1 unit faced up and kept its 3×1 body, and only a prefab stamp's rotation swaps width and height. A per-unit var `__turns_with_facing` and a rule for the default (off): a facing change between a horizontal and a vertical direction swaps the two footprint vars through the normal fit check, pivoting on a rule-chosen cell (anchor or centre); a turn that doesn't fit is refused naming the blocking cell. Located parts keep their offsets rotated, riders and auras re-stamp. The rectangle-only slice of #39. Open question: the pivot; the centre is recommended, which keeps a long body in place.
- **#564 Deep undo through the journal.** `!undo journal <n>` rewinds further back than the snapshots reach. Today command autosaves cover the last 10 turns (at most 500 commands); the journal usually holds far more, and the only use of it is an administrator replaying an exported file into a new match. The command rebuilds the state at journal entry n by replaying the current segment from its start up to that entry (the machinery `!match replay` has) and puts it in place as a restore does (rules from the system, bindings per `undo_channel_bindings_mode`, the queue carried). It asks for `confirm` with the entry's command and round, and snapshots the present first so the rewind itself can be undone. A divergence during the rebuild stops it and changes nothing.
- **#566 Unit identity beyond ids.** Every unit gets a hidden permanent uid, and the engine's own links check it. Today an id is the only identity, so a link by id latches onto whoever holds the id later (§8: a suspended aura resumes around a different unit reusing its old anchor's id). The uid comes from a saved match counter (so replays agree), stays with the corpse and the revived unit, and is fresh for a clone, a copy or a new unit under a reused id. Aura anchors, status `__source`, queued extra turns, schedules and reaction records store the uid beside the id and treat a mismatch as "that unit is gone"; `uid(eid)` reads it for GM data wanting the same guarantee. The foundation #209's tracked references need.
- **#567 Team vision kept between commands.** A team's sight set survives from one command to the next and is updated by what changed. Today vision is memoised for one render pass, so every board refresh after every command recomputes each viewing team's sight (§8 lists "vision caching beyond one render" under later). The unit index already announces every move, footprint change and removal to listeners; a per-team cache listens, and also drops on opacity changes (tile, zone and void edits) and fog rule changes. `FCS_SPATIAL_CHECK=1` compares every cached answer with a fresh computation, as for the other caches. Worth building only after measuring: first time a board refresh on a large fogged map with the benchmark suite (#347).
- **#614 What happens when.** `!match upcoming` lists the scheduled future in one place. Today the pieces live in separate commands (`!schedule list`, `!remind list`, the extra-turn queue in `!turn`), and temporary fog reveals have no listing at all. One timeline ordered by due turn or round: schedules, reminders, queued extra turns, reveals that expire, and zone and tile lifetimes once #117 exists, each line saying what and when ("round 4: sched_1", "in 2 turns: reminder 1"). Hosts see everything in a channel without a team view; players see the public reminders and their own team's reveals. The future-facing companion of `!match waiting` (#525).
- **#615 Maps from formulas.** `map_create(name, w, h)`, `map_create(name, prefab=...)` and `map_delete(name)`. Today the formula list has map reads (`maps`, `map_of`, `map_carrier`, `inner_maps`, `outer_map`) and map vars but no way to make or remove a map, so an action can move a unit to another map only if it already exists. The functions call what `!map new`, `!map new from=<prefab>` and `!map delete` call, with the same checks (`match_cell_limit`, name rules, `map_delete_mode`, the prefab's system test), and return the map's name, minted on a clash as zone names are. With the `__delete_when_empty` map var this gives instanced interiors: stepping through a portal creates the pocket room from a prefab, moves the party in, and the room disappears when the last unit leaves. Journal replays stay exact because a prefab read is already recorded with its command. W31 (user decisions): `map_create(name, w, h)` and `map_create(name, prefab=..., rotate=, flip=, team=)` and `map_delete(name)`, mutating, returning the (minted) name; `map` then comes off `action_cmd_allowlist` uses. The rule `max_maps_per_match` (shipped with #509: `!map new`, `!map copy`, template spawns, clones and prefab stamps check it) must refuse `map_create` past it too. `map_nesting_depth` becomes a server rule (`!system set`, default 5, owner ceiling, today's 32 the starting ceiling) read by attach, moves and template saves / spawns.
- **#618 Noise.** Loud actions give away an approximate position, sharper the louder and the closer.
  - `make_noise(x, y, loudness, source=None, tags=None, map=None)` (mutating; an action body calls it, a gun loud, a crossbow quieter), `!noise <x> <y> <loudness> [source=]` for hosts.
  - Rule `noise_hearing_formula` (an expression read per listening unit: self = the listener, `noise_loudness`, `noise_distance`, `noise_source`, `noise_tags` bound): returns how well that unit hears it, 0 = not at all. A team takes its best listener.
  - What a team gets: a team-only marker (#6) of an area holding the source, a radius from `noise_area_formula` (louder and closer = smaller; 0 = the exact cell), centred on a point drawn with the match RNG so the true cell is inside but not at the centre (replays repeat it); a `say_to` line by `noise_message_format` ("🔊 gunfire to the NE, about 6 tiles"); the listener's `on_noise_heard` passive (`noise_cell`, `noise_radius` bound). The marker lasts `noise_marker_turns`.
  - Hearing never shows the unit: it stays undetected (#616) unless sight says otherwise. Repeated noises each leave their own area; narrowing them down is the players' job. Lines and markers follow the views like other team-only output.
  - Optional: an action field `noise` (an expression, the action's loudness, emitted after a successful body), keeping the loudness on the weapon ("what X does is stored in X").
  - Open question: whether a team hears its own units' noise (probably yes for allies' positions, no marker for its own).
- **#626 Name sprites for zones and tiles** (user, at the name sprites: out of that PR's scope). A zone or a tile without a sprite drawn in images as its name (a chest, a trap: a zone definition's or a tile template's name, or a `sprite_label`), as `entity_sprite_fallback name_text` draws units, with its own switch and colours. Today they keep their glyphs.
- **#628 Rows and columns inserted inside a map** (medium; FCS1's joke unit the E: "add 2 rows or columns anywhere (between existing rows/columns)"; user: skipped for now, the questions below open). `!map insert <rows|columns> <after> <n>` shifts every unit, tile, corpse, zone cell, fog-memory cell, reveal, camera view and snake trail var past that line by n; `!map remove <rows|columns> <from> <n>` cuts lines, with `map_resize_shrink_mode` (block / kill) for what stood there; formula twins (`map_insert(axis, after, n, map=None)` / `map_remove(axis, from, n, map=None)`, mutating, banned in `$()`), so an action body needs no `map` on action_cmd_allowlist. Today `!map resize` grows or cuts only at the edges its anchor names. Open questions, with the proposed answers:
  1. A multi-tile unit straddling the line on an insert: it moves with the side holding its anchor, its body covering new empty lines (proposed), or the insert is refused.
  2. On a remove, a unit whose anchor survives but whose body reaches into the removed lines would land on the cells pulled in from the far side: treated like a shrink (block refuses naming it, kill kills it; proposed).
  3. A zone spanning the line: it covers the new cells too, keeping its shape (proposed), or keeps only its old cells and splits with a gap. Auras re-stamp around their anchor either way.
  4. The new cells: ordinary ground, no tile data, never void, unexplored (as `!map resize` grows; proposed).
  5. The formula signatures above (proposed).
- **#635 Units outside the turn order** (W34, user request). A unit leaves the order only by dying or being removed; a `skips_turn` status keeps it in with a skip line, on_turn_skipped and turn ticks every round, too noisy for overworld NPCs or a party's members travelling as one token.
  - Proposed: a status field `outside_turn_order` (read through `status_field`, only while the status is active, whatever holds it): `_sorted_turn_ids` leaves the unit out as it leaves out a unit without initiative; the initiative var stays, so losing the status puts it back. No skip line, hook or tick; ATB's bar stands still. Gaining it while holding the turn works as a removal (`turn_vacated`); under team turns the unit leaves `side_units`; losing it joins as a new unit joins (`_side_joiners` under team turns). A rider outside the order still acts on its vehicle's turn. `!turn why` names the status. Composition: a `wandering` status applied by the party token's mount passives.
  - Open: the name (rec: `outside_turn_order`); whether such a unit may act under `actions_need_own_turn` (rec: as a unit without initiative today, and freely while #632's idle state holds); whether `!turn` names the units outside the order (rec: one line naming those the view sees).
- **#637 Pass and stop conditions** (W36, user request, 5e fit check). Who may pass through a unit is fixed per verb (a multi-step `!ent move` crosses every unit, a step-by-step walk and a push cross none), no formula reads the unit in the way, and terrain conditions judge crossed and final cells alike.
  - Proposed: two questions per covered cell, pass (may the mover cross it) and stop (may its final footprint cover it). Rules `unit_pass_condition` / `unit_stop_condition` (self = the mover, `other` = the occupant, the block conditions' bindings plus `move_kind`), defaults pass `True`, stop `False` (today's multi-step move), occupant overrides `__pass` / `__stop`. `__cell_stackable` becomes `__pass` + `__stop` plus a rule term. Terrain and corpses: `stop_block` data beside `block`, rules `tile_stop_condition` / `zone_stop_condition` / `corpse_stop_condition` (a chasm a jumper crosses). `move_step` judges each step as a stop; `move_path(eid, dirs)` walks a path in one call; reads `can_pass` / `can_stop`; `!map cell ... for=` names which condition refuses which question; #16 and #139 build on the same two questions. One evaluation per (mover, occupant) pair per move, cached.
  - Examples: 5e `is_same_team(self, other) or abs(size_rank difference) >= 2`; flyers over grounded units; enemies solid, allies passable; knockback through a swarm.
  - Open: 1. the split for terrain and corpses too (rec: yes, one model); 2. defaults (rec: today's); 3. `__cell_stackable` (rec: replaced); 4. overrides on the occupant only or the mover too (rec: occupant); 5. the `block_*` toggles (rec: folded into `move_kind` in a follow-up); 6. pushes and pulls judged by the same conditions (rec: yes); 7. a condition that fails to evaluate (rec: reads as its default, named by `!map cell ... for=`).
- **#642 Ending a move part way** (W43, proposal, Lancer fit check). No hook or rule can end a move part way: engagement and zones of control stop only a walk action that checks after each `move_step`, and `!ent move` walks the whole path.
  - Proposed: a rule `move_stop_condition` (expression, read after each step of every path move; self = the mover, `from_x` / `from_y`, `to_x` / `to_y`, `step`, `move_kind` bound; per-unit `__move_stop_condition`) and `stop_move(reason='')` for step and enter hooks (a snare tile). True ends the move on the cell just entered, where the stop and moved hooks fire; the reply says where it stopped. One check per step for the whole body; riders and segments stop with the mover.
  - Open: 1. a rule, a function or both (rec: both); 2. which moves read it (rec: every verb with a path, `move_kind` bound; tp and swap none); 3. when (rec: after each step, before #263's next-step window); 4. the reply (rec: `; stopped (<reason>)`); 5. a stop on a cell the mover may only cross (rec: back to the last cell it may end on); 6. #341's `sighting_stops_movement` (rec: folded in).
- **#645 One-at-a-time activation** (W46, proposal, Descent fit check). Team turns let a side's units act interleaved; Descent's heroes and monsters each finish before the next starts, composed today with a match var checked in every action's condition.
  - Proposed: a rule `side_activation` `free` (today) / `one_at_a_time`: the first action a unit of the acting side uses makes it the side's active unit; the others' typed actions are refused (`action_activation_message_format`) until it is done (a done mark, or meeting `unit_done_condition`). `active_unit()` and a `!turn` mark name it; `usable_actions` leaves the others' actions out. #631's alternating activation is this plus passing to the next side when the active unit is done.
  - Open: reactions don't start an activation (rec); meeting `unit_done_condition` releases the side as a done mark does (rec: yes).
- **#655 Ceilings and stacked floors in one cell** (user: a separate medium feature built on #37, after it). Several solid spans per cell for ceilings, upper floors, bridges, overhangs and tunnels, so a small building's floors share one map (separate maps, #40, stay the tool for large interiors).
  - Proposed (`docs/height_design.md` Q21): a cell's solid ground is a list `solids: [[bottom, top], ...]`, `elevation: 3` the shorthand for one span from below the map up to 3. The floor under a unit is the top of the highest span at or below its z + step-up height; a span above a unit is a ceiling: a body that would overlap it can't enter (a low tunnel stops a tall unit, a flyer can't rise through a roof); rays and sight stop inside any span. Drawing as #37's Q19 (the highest unit in a cell shown, the rest in the legend); `!map heights` lists a cell's spans.
  - #37 routes every floor lookup through one helper, so this changes one place.
- **#672 Linked effects.** What a spell creates (statuses, zones, tiles, summons, schedules, watchers) belongs to one effect and ends with it: concentration, sustained spells, dispelling, one shared duration.
  - Today it composes per spell: an `on_removed` hook on a "concentrating" status loops over `entities_with_status` and `status_source`, and over the zones the caster owns. Each spell that makes another kind of thing extends that loop, and a summon needs its own mark.
  - Proposed: `effect_start(name, owner=self, tags=None, data=None)` returns an id kept in `Match.effects` (saved, undo state); what the running program creates until `effect_close()` is recorded on it, and `effect_add(id, ...)` records something by hand. `effect_end(id)` takes each piece away through its usual path (a status with removed_by `effect`, a despawn, a zone or tile expiring) and emits `effect_ended`. A piece lost on its own leaves the effect; an effect with none left ends. Reads: `effects_of(owner, tag=)`, `effect_get / effect_set` for its data, `!effect list | info | end`.
  - Concentration stays with the GM: the action ends the caster's other effects tagged `concentration` before starting its own.
  - Open: 1. an action field `effect: {name, tags}` opening it around the whole body (rec: yes, beside the functions); 2. duration (rec: `expires_in` / `expires_when`, as zones have); 3. the owner dying or leaving (rec: `if_owner_lost` end / keep, default end); 4. a transferred unit's pieces (rec: they leave the effect).
- **#674 Portals.** A move, push or shot that enters one portal goes on from the linked one.
  - Today a teleporting `on_enter` hook ends the walk: 5 steps through one stopped after 2.
  - Proposed: a zone field `portal: <zone>` linking two zones of the same shape, cell to cell, on one map or two. A step onto a portal cell lands on its twin and the remaining steps go on, turned by the difference between the two zones' facings. `portal_lines: true` lets sight and line walks pass too. The exit and enter hooks of both sides fire with `move_kind` kept and a `through_portal` binding.
  - Open: 1. multi-tile bodies (rec: only when the whole body enters and fits at the twin; else the portal acts as ordinary ground); 2. distances (rec: ignore portals); 3. loops (rec: one hop per step, and the move-hook limits); 4. riders and snakes (rec: carried and re-laid as by a teleport).
- **#675 Zones that react to each other.** Fire ignites oil, water puts fire out, two clouds of one kind merge.
  - Today a zone's hooks answer to units, time, events and its own moves; laying fire over oil does nothing.
  - Proposed: a zone / definition hook `on_overlap`, fired on both zones when one newly covers cells of the other (made, placed, stamped, filled, grown, moved), with `other_zone` and `overlap_cells` bound, once per pair and change, through `run_in_hook_chain`. A definition field `merge_same: true` joins zones of one definition that meet into the older one.
  - Open: 1. auras re-stamping as their unit walks (rec: they fire too, behind a rule, off by default for cost); 2. a zone laid over a tile (rec: a tile hook `on_covered` with `zone_name`); 3. merged data (rec: the older zone's, with the longer `expires_in`).
- **#677 Sweeps over the template library.** `!foreach templates:tag:sword ; template set $id vars.damage 6`: one command per matching template or partial.
  - Today `!foreach` sweeps units, corpses and cells; library edits go one template at a time.
  - Proposed: `templates` and `prefabs` as a leading word with `!template list`'s filters (`tag:`, `kind:`, `by:`, `has:`, `folder:`, a name prefix), `$id`, `$kind` and `$folder` as tokens, the caller's edit rights checked per entry. A `preview` word lists each changed path, old → new, and writes nothing (`!dry` refuses library writes).
  - Open: taking a sweep back (rec: the reply names a sweep id and `!template restore sweep:<id>` puts the old versions back from the trash).
- **#678 Templates from a spreadsheet.** One row per weapon, item or monster, imported and exported as CSV.
  - Proposed: `!template import_csv <file> [kind=partial|entity] [base=<partial>] [folder=<f>] [preview]` from the saves folder or an attachment (#659). The header names `name` and var paths (`damage`, `modifiers.hit.value`, `tags`); values are read as `!ent set_var` reads them; an empty cell leaves the path out. All rows are checked before the first is written; a name already in the library is updated. `!template export_csv <file> <filters> columns=<path,...>` writes the same shape back, so a table can be edited in a spreadsheet and imported again.
  - Open: formula columns (rec: allowed under the known formula fields, checked as they are when typed).
- **#679 Custom boards.** A message with a GM's own text and live values that refreshes itself: objectives, a scoreboard, resources, whose turn it is.
  - Today the boards that update themselves are the map, the roster and the state.
  - Proposed: `!board def <name> "<text>"` (`{$(formula)}` pieces and `{unit.placeholder}`), `show | list | remove | rename`, `!board <name> autoupdate [on|off]` posting it through the roster boards' machinery. Read as a player of that channel reads (its team view, private vars, `formula_text_visibility`). A system library, so new matches bring theirs. Formula readings per refresh are bounded by an owner limit.
  - Covers much of #405 and #301, and is where #71's clocks would show.
  - Open: conditional lines (rec: the `{?key?}...{/?}` form the message formats have).
- **#680 Button panels** (Discord). GM-made buttons that run a macro, an action or any command as whoever clicks.
  - Proposed: `!panel def <name> "<title>" "<label>=<command>" ...`, `!panel post <name>`. A click runs its command as typed by the clicker, through the gate, the pause and the approval queue (`_run_as_click`), so `me` names the clicker's unit. At most 25 buttons; a system library. Other surfaces print the list, and the harness presses one with `?choose`.
  - Relates to #42 (slash commands, pings, timers remain there), #633's buttons for one unit's actions, and #545 for panels that survive a restart.
  - Open: a condition hiding or greying a button (rec: judged at the click, with a refusal, since a posted message can't differ per reader).
- **#681 Heat maps.** `!map heat "<formula>" [cells:<shape ...>] [min=] [max=]` colours each cell by a value: danger, cover, light, noise, how many enemies reach it.
  - Proposed: the formula runs per cell with `tile_x` / `tile_y` / `tile_map` bound, read-only, in the reader's view. Images draw a colour scale over the map; text maps print a digit 0-9 per cell; the reply names the highest and lowest cells. A cell giving None stays plain. Unseen cells are skipped under a team view.
  - Cost: about 2 ms per formula, so the window's cells only, up to an owner limit; past it the reply asks for a smaller shape.
- **#682 The last action on the map** (images). An arrow from the actor to each target, damage and healing numbers over the units, and the path of the last move.
  - Proposed: a rule `action_overlay` (off / actions / moves / all). The marks come from what the command did (its packets, statuses and moves, runtime only), last until the next action, and are filtered per view like the lines they repeat. Built as a scene layer of its own, so `!map scene list` prints them.
  - Relates to #146 (everything changed since the turn began) and #147 (standing labels and bars).
  - Open: text maps (rec: nothing drawn; the reply has the lines).
- **#683 Roll calls.** The GM asks several units for a check, each player presses Roll, and the answers arrive in one table a macro can read.
  - Proposed: `!rollcall <selector ...> "<formula>" [dc=<n>] [label=<text>] [into=<match var>]`. One prompt goes to each channel whose view holds one of the units (#442's post queue); a click rolls that unit's formula (`self` = the unit) on the match RNG and fills its row; the host's `!rollcall finish` rolls for the rest. `into=` stores `{unit: total}`, which the next `!macro step` reads.
  - Open: 1. who may press for a unit (rec: its controller or seat once #28 / #294 exist, until then a user whose `me` it is, or a host); 2. hidden results (rec: a `secret` word: each roller sees their own, hosts the table). #530's question windows ask from inside an action's body; the two should share their window.
- **#684 Saved unit lists** (user: help for army lists without hardcoding one). A named list of templates with counts, kept in the library, summed, checked and deployed by the GM's own formulas.
  - Composes today inside one match, checked in a probe: a match var `{"knight": 2, "archer": 3}`, a `!func` adding `template_data(n, 'vars.cost')` times the count, and `summon_template_in` per entry. Missing: a list that outlives its match, entries with spawn args or overrides, a check at the time it is written, and lists players keep themselves.
  - Proposed: a third library kind beside entity and partial templates, `{"kind": "list", "units": [{"template": "knight", "count": 2, "args": {}, "set": {}}], "data": {}}`, with the library's owners, folders, tags, notes and trash; a rename of a template follows into it and `usedby` names it.
    - `!template spawn <list> in=<zone> [set.team=red]` and `summon_template_in` deploy it whole or not at all.
    - `template_units(list)` (loopable) and `template_sum(list, path)` read it: `template_sum('red_army', 'vars.cost')`.
    - The engine knows no points: a system rule `template_list_check` (an expression, empty by default, the list bound) answers true or a text saying what is wrong, judged when a list is saved and when it is deployed.
  - Open: 1. players saving lists (rec: a rule, off by default; a player's list is theirs to edit, and only a host deploys it); 2. lists inside lists (rec: yes, for a squad in an army, bounded in depth); 3. a list growing from its result, survivors and wounds after a battle (rec: later, with #158).

- **#701 Groups with their own data** (user: useful for some systems; an operation names the group it works on, so a unit can be in any number of groups).
  - Today a group is a list of names. Shared ammo or morale lives in team data or is copied onto each member: `var_get('group:sq', 'ammo')` is an unknown unit, and `applies_to` knows team and team_others.
  - Proposed: a store `group:<name>` beside `team:`, `zone:`, `map:` and `match` for the container helpers, `!ent var_add` and clamps. Every read and write names its group, so two groups holding a var of the same name never mix, and no merged read exists. `groups_of(eid)` lists a unit's groups for a formula that has to pick.
  - What reaches members without naming a group: `modifiers` (source `group:<name>`), `grants_unit_tags`, passives and watchers, as a team's do. Two groups' records add up as records of any two sources do (stack groups, #640, narrow it).
  - Goes with the match: saved, undone, cloned, in prefabs with the group. An empty group keeps its data until removed.
  - Open: 1. data visibility under a team view (rec: `team_data_visibility`, by the members' team); 2. a group that dies out (rec: a `group_emptied` event, the data stays).
- **#702 Effects that change actions.** A status, item, team or group alters the actions a unit already has: flaming oil makes `melee` actions `fire`, a focus gives spells 2 more range, a silence doubles their cooldown.
  - Today a status's `action_tags` reach only the actions the status itself grants: in a probe `slash` stayed `melee` under a status with `action_tags fire`. Numbers change only where the action's body asks for them (`apply_mods`), so every body needs code for every item that might matter.
  - Proposed: `action_changes: {<id>: {filter, add_tags, remove_tags, set, condition, priority}}` in statuses (level entries too), under an `action_change_sources` roots rule (default `equipped`), and in team, group and match data. `filter` is a tag filter over the action's tags. `set` holds fields with the change words of template layers (`__add`, `__mul`, `__append`, `__set`). Worked out when an action is looked up, highest priority last, so restrictions, `!action info` (naming each source), cooldowns and reactions all see the changed action; the stored action stays as written.
  - Open: 1. changing the container's stats (`source.range`) as well as the action's own fields (rec: yes, a `source` part that acts on reads only); 2. whether an added tag can bring in further changes (rec: no, filters read the tags the action has by itself); 3. replacing or wrapping the body (rec: later).
- **#703 Conditions and costs on typed commands** (user: discuss before building; movement mostly runs through custom actions there).
  - Today access has four fixed levels (all, host, host_only, owner). A player allowed to type `!ent move` can move any distance.
  - Proposed: a rule `command_conditions` (`{"ent move": {"condition": "entity[unit].mp >= steps", "after": "entity[unit].mp -= steps"}}`), read for non-hosts after the gate, with the command's own values bound (`unit`, `steps`, `target`, ...). A false condition is a refusal with its own text.
  - Open: which commands offer values (rec: move, face, mount, action); whether it stays useful beside actions, which already carry conditions and costs.
- **#704 Partial sight blocking.** `opaque` as a share between 0 and 1: woods, smoke, tall grass, dirty water that sight enters and loses itself in.
  - Today a number is read as yes or no: in a probe one cell with `opaque 0.3` blocked a line completely.
  - Proposed: along a line the shares of the cells between viewer and target add up, and sight stops once they reach 1. With woods at 0.34 a unit is seen up to the third woods cell and hidden from the fourth on. Fog, `has_los`, `raycast`, `can_see`, auras with `los` and the line kinds follow; a condition may return a share. 1 and true stay a wall.
  - Open: 1. corners, where two cells flank the line (rec: the smaller share of the two, the permissive mode's reading); 2. a tile and a zone on one cell (rec: they add); 3. a `sight_strength` per viewer dividing the shares (rec: a var, default 1: thermal optics). #617 reads the same sums in formulas.
- **#705 Leaning around corners.** A unit beside a wall also looks from the free cells next to it.
  - Today sight starts from the cells a body covers.
  - Proposed: a rule `sight_lean` (off by default) and a per-unit override. A unit touching a cell that blocks sight adds the free orthogonal neighbours of its body as viewpoints, for fog and for `has_los(..., lean=True)`, `can_see`, `visible_entities`. A viewpoint has to be reachable: a wall between the unit and that cell rules it out.
  - Open: whether leaning exposes the unit to those it sees (rec: yes, mutual, with a rule to turn that off).
- **#706 Vars shared between units.** `!ent share <path> <eid> <eid> ...` / `var_share(path, ids)`: one value that several units read and write. Twin bosses with one hp pool, two heads with one mana pool, a crew on the ship's shield.
  - Today each sharer holds an `on_var_written` passive copying its value to every other, which works for a pair (scenario 1719). Each formula names all the other sharers, so a unit joining or leaving means editing every one, and clamps and max_hp have to be kept equal by hand.
  - Proposed: each unit keeps its copy, so every read works unchanged, and a write to one goes through to the others inside the same write: one damage packet, one line, hooks once per unit, then the death check for each. `!ent unshare`. Prefabs and templates carry a share inside one body or one save.
  - Open: 1. different clamps (rec: the tightest bound wins); 2. a sharer leaving (rec: the others keep the value) or copied (rec: the copy gets its own); 3. max_hp (rec: shared only when named).
- **#707 Stacks of units** (user: not decided; each member stays a true unit, and the turn belongs to the whole stack).
  - Today units with `__cell_stackable` can stand on one cell, each with its own turn, and a map shows one of them. A shared turn exists as an extra turn (`!turn grant group:<name>`, #653) and as a side's turn in team mode.
  - Sketch: a stack is a group (#701) whose members share a cell, move as one and hold one slot in the turn order. Each member keeps its hp, statuses, items and actions; ticks and turn hooks run for each, as they do for a side. The map draws one of them with a count, `!ent info <stack>` lists them, and `!ent split <stack> <n>` / `!ent merge <a> <b>` part and join. The group extra turn's machinery (`_start_side(units=)`) is a base for the shared turn.
  - Open: 1. an attack on the cell (the first member, a picked one, all of them); 2. members of different kinds, sizes or teams; 3. initiative (highest, lowest, the leader's); 4. a limit per cell; 5. a member that moves away alone during the stack's turn (rec: it leaves the stack and has acted). #229 (rider and mount) needs the same shared slot in the order.
- **#708 GM channel.** `!match bind gm`: a channel marked as the hosts' own.
  - Today a request is announced in the channel it was typed in; private lines and secret reminders wait until a host types in a channel without a team view; roster and state boards read as a player there, so private vars stay hidden.
  - Proposed: requests with their buttons, private lines, hook errors, watcher errors and secret reminders arrive in the GM channel at once, through the post queue reaction windows use. Its boards show private vars. Only hosts' commands run there. Covers #503 where a GM channel is bound.
  - Open: the original request message in the player's channel (rec: stays, without buttons once a GM channel exists).
- **#709 Private replies** (Discord; user: discuss before building). `!private <command>` posts a button only the typer can open; the reply appears to them alone.
  - Today a player reading a secret in a shared channel shows it to everyone. Discord allows a message for one person only as the answer to a click, hence the button; `private_choice` menus work that way.
  - Proposed: read commands only. Other surfaces print the reply as usual.
  - Open: which private vars it may show. A unit's own player should see more than the channel does, which needs #28 or #294 (who plays what).
- **#710 Player data.** A store `player:<name>` for what belongs to the person: hero points that outlive a character, a win count, preferences, notes.
  - Today data belongs to units, teams, zones, maps or the match.
  - Proposed: kept per server, addressed by user id and shown by name; the container helpers and `!player get | set | list` reach it; hosts write anything, a player their own `notes` without approval. Reads and writes go into the journal the way prefab reads do. `caller()` (#28) names who typed the command.
  - Open: 1. undo (rec: undoing a command takes back what it changed in player data); 2. two matches at once (rec: last write wins, `var_add` adds to the value as it is). Shares its server-level storage with #298.
- **#711 Handouts** (user: discuss before building). Letters, clues, briefings and pictures prepared ahead and given to a team, which can read them again.
  - Today `!say` posts a text once, and players scroll back to find it.
  - Proposed: `!handout def <name> "<text>" [sprite=] | give <name> <team|all> | take | list | show`, `handout_give(name, team)` for a chest or a zone. Given handouts are match state; the texts are a system library. A player's list holds what their channel's team was given.
  - Open: how it differs from pinned notes (#79) enough to be its own command.
- **#712 System test run.** `!system tryout [<n>]` uses every action of every unit on the channel's match against suitable targets, passes turns between, and puts everything back.
  - Today `!system lint` reads formulas without running them, so a mistake that depends on the board shows up in play.
  - Proposed: `!simulate`'s machinery, n actions within its owner limit, seeded; choices answered at random, reactions passed. The report lists each formula error once with the action and unit that led to it, refusals by reason, and the stored formulas that never ran (from the formula index's slots). A tool for finding mistakes: it judges nothing about balance.
  - Open: hooks no action reaches (rec: listed as never run, with `!hooks fire`, #207, as the way to try one).
- **#713 Guided lessons and setup** (user: may consider it).
  - Today a newcomer starts from `!help`.
  - Lessons: a list of steps, each a text and a condition that moves on once it holds ("Move your knight next to the goblin"), with a hint after a few wrong tries. The bot ships one for the basics; a system library holds a GM's own, so a ruleset can teach itself. `!lesson start | next | stop` on a scratch match.
  - Setup: `!start` on Discord opens a form for a name, a map size, a system and teams, then makes the match and binds the channel.
- **#727 Tab completion on Discord.** One slash command, `/vtt`, whose box offers what Tab offers in the CLI and the GUI: subcommands, unit ids, var paths, formula functions.
  - Today the adapter has no slash command, and Discord sends the bot nothing while a `!` message is being typed.
  - Proposed: `completion.py` answers Discord's autocomplete (at most 25 offers, each the whole line up to 100 characters) from the channel's match and view; the command then runs as the typed line would, through the lock, the gate and the journal. Takes the slash commands out of #42.
  - Open: 1. an answer is due within 3 seconds while a long command holds the server (rec: offer nothing then); 2. lines past 100 characters, Discord's limit for an offer (rec: complete the last word only while the line fits).
- **#728 Dice that effects can change.** A status, an item, a team or a rule changes the dice of rolls carrying a label: advantage on `attack`, ones rerolled, a minimum face, one die more, a d6 become a d8.
  - Today `roll('1d20', 'attack')` takes a label for the dice line, and modifiers change totals only, so a blessing that gives advantage needs code in every attack.
  - Proposed: records shaped like modifier records (`dice_changes: [{when: attack, op: advantage}]`) gathered from the places modifiers come from, folded once per roll in a fixed order; the dice line names what changed it (`1d20 [4, 17] → 17 (blessed)`); `roll_odds` / `roll_mean` read the changed dice.
  - Open: 1. whose changes apply (rec: `self`'s, `by=` for another unit's; a target's "attacks against me have disadvantage" as `against=`); 2. advantage beside disadvantage (rec: a rule, `cancel` as in 5e or `count`); 3. labels as tag filters (rec: yes).
- **#729 Routes** (user: may consider it). A named path on a map that units and zones follow: patrols, trains, escorts, a lava front.
  - Today every mover keeps its own list of points, its place in it and the code to follow it.
  - Proposed: `!route def <name> <x,y> ... [loop|bounce] | show | list | remove`, `route_step(who, name, n=1)` walking a unit or a zone toward the next point (the straight lines of a walk; #16's path once built) and keeping the place reached with the mover. `!map` draws a route for hosts.
  - Would serve #630 (scripted behaviours) and #661 (zones that carry units).
- **#730 Scrolling maps.** `!map shift left 1` and `map_shift(dx, dy, map=None, fill=None)` slide the ground under the units: chases, trains, rivers.
  - Today zones shift one at a time (`zone_shift`), and nothing shifts a map's tiles.
  - Proposed: tiles, zones, corpses, voids and fog memory move as one; the free edge is filled from a prefab (`fill=<prefab>`) or left as ground; units keep their cells, or move along when a filter names them (`carry='tag:scenery'`).
  - Open: 1. what goes over the edge (rec: tiles and zone cells drop, a corpse too, with a line; a carried unit stops the shift unless a rule removes it); 2. enter hooks for units the new ground slides under (rec: as an arriving tile's, `arrival_fires_enter_hooks`). Shares its cell mapping with #628.
- **#731 Friendly fire beyond on and off** (user, in place of temporary rules; design it together first). What decides that a unit may attack another becomes a condition.
  - Today `friendlyfire` (off / on) is read in one place, `is_attackable(a, b)`, and through it by the `attackable` relation filter: off, any other team; on, everyone but oneself. No action, status or unit can differ from the match.
  - Sketch: a rule `attackable_condition` (expression: `self` the attacker, `other` the target, `action_name` / `action_tags` inside an action), default `is_hostile(self, other)`; layers over it for a unit (a var), a status (a confused unit attacks anyone, a truce nobody) and an action (a fireball burns allies, an arrow spares them). A condition reading a match var makes a blood moon that ends by itself.
  - Open: 1. one condition with overrides, or a word list of relations as #18 question 6 proposes (rec: the condition, with #18's stances readable in it); 2. should the engine act on it, an action field `target_relation: attackable` refusing or dropping the rest (rec: yes, opt-in per action); 3. a share of the damage for allies, half say (rec: a damage step testing `is_same_team`, which works today).

## Large (arcs of several PRs)

### Still open

- **#36 Reaction framework.** Built (`docs/damage_reactions_design.md` §1-§9, CLAUDE.md §7.23) except what its §13 lists as still open: a GM-called `react_point()` (actions a formula starts are react points already), Discord buttons for the options (with #42).
  - From the combat systems:
    - Windows, in the order an attack resolves:
      - before the hit: NCS First Strike, FCS1 Preemptive Strike, Counterspell, Protect, Emergency Consumable;
      - on the hit: block, dodge, NCS Smokescreen;
      - after the hit: NCS Fiery Counter (a Fire Elemental hits back after being hit), FCS1's "One with the Rot" boon (adjacent attackers catch Umbral Rot), FCS1's spiked shield hurting a blocked melee attacker.
    - Limits:
      - one reaction per attack (NCS);
      - one reaction until the unit's own next turn (Solis);
      - a bypass flag (FCS1 Preemptive Strike "bypasses the reactionary limit").
      - Settled: counted with `reactions_used` in each reaction's condition (design §8), no limit rule.
    - Redirects: a reaction may change the pending hit's target (FCS1 Protect: swap places with the attacked ally and take the hit at half damage).
    - Multi-hit attacks offer one reaction per hit (NCS "blocking is done individually per incoming hit").
- **#37 Heights and 3D space** (user proposal; design agreed in `docs/height_design.md`, not scheduled: the user picks when to build it).
  - An optional system rule (off by default) adds a vertical axis over the square grid: continuous heights (no z grid), units as boxes with an altitude and a body height, a per-cell terrain elevation, zones with a vertical band, body parts as height bands.
  - 3D primitives: rays that stop at the first box, terrain or floor they meet (a miss aimed at the feet lands sooner), a ray turned by sideways and up / down angles (the GM rolls recoil and spread), units and cells near a ray (suppression along a burst's path, composed), spheres (airbursts), 3D distance, later gravity arcs.
  - Under the rule: flyers stacking over ground units, step heights and falls, sight and fog from eye height over terrain (high ground), areas with a height band, top-down rendering with altitude shown.
  - Settled: optional (`height_mode`); metric by default (`cell_size` 1, `length_unit` m; feet only for ports such as D&D); an absolute `z` and an `altitude` above the floor, two values (a plane flies level over a hill); sight lines never stop at units. z stored beside x / y, altitude derived (floor = the body's highest cell); units on the floor follow it and step up by themselves to a per-unit step-up height, higher rises block like walls (jumps compose); `set_z` / `set_altitude`; arrivals at floor + altitude; terrain edits carry units on the floor. Step-up value a var named by a rule, counted from z for airborne units too, `step_rise` in block conditions; walking off a ledge allowed by default, with `step_up_condition` / `step_down_condition` rules (per-unit overrides) to refuse a climb or a drop; no engine gravity (a GM passive lowers non-flyers). Also agreed: body height, terrain elevation and `opaque_top` (one solid column per cell; ceilings and stacked floors are #655), zone bands, part bands, points, rays, `ray_turn` (the GM rolls spread), near-ray searches, spheres, 3D distance, arcs, stacking, sight and fog from eye height, areas with a height band, rendering, corpses, riders' seat heights, segments, nested maps, prefabs, fog memory, seats on a mount (the rider's box above it) and in a vehicle (cut to the vehicle's top plus what is exposed), a four-PR order of the design file, each with a recommendation where one exists.
  - Later (user): a body whose cells each settle to their own floor (giant slimes); a default gravity system (a rule with a per-unit flight test).
  - Replaces the old entry (per-cell height, high-ground LOS, `height_diff`, a link to #16's `move_cost`).
- **#38 Light and darkness.** Light sources with radii, per-cell light levels, darkvision; fog and visibility read them.
  - Today (W40, 5e fit check): fog is the viewer's radius, so a dark cell in range reads as seen and empty (`!map cell` answers "Nothing here." on a hidden goblin), a radius can't show lit cells far away and dark ones near, and light as an anchored zone passes walls.
  - Notes (user: add to this entry): light sources on units, tiles and zones (and templates / definitions) carry a radius per level (a torch: bright 4, dim 8), spreading by the sight walk so opaque cells stop it; ambient light per map (a map var) and on zones. An ordered list of level names (5e: dark, dim, bright); a cell takes the brightest light reaching it. Darkness sources as negative light with a strength (Daylight against Darkness by spell level). Senses per unit (darkvision one level brighter within range, blindsight, tremorsense, Devil's Sight, truesight): the engine supplies the light level, whether a viewer perceives it is data plus one formula rule (viewer, cell, level, distance) defaulting to today's radius. A lit cell is seen at any distance a line reaches (clipped, charged to `sight_check_limit`); a dark one only within a sense's range. Readers: fog and its memory, `can_see` / `team_sees_*` / `visible_entities`, the visibility conditions (a `light` binding), `!map cell` ("too dark to see"), `!map ent_sight`, `!find`, the POV filters. Functions `light_at`, `light_sources_at`, `perceives(eid, x, y)`. Dim cells shaded, dark cells in range drawn with their own glyph / sprite in both renderers. A light map per map, cached and rebuilt when a light carrier moves or a tile's opacity or light changes. Advantage, Perception, hiding and day / night cycles stay the GM's.
  - Open: 1. light levels (rec: a rule naming an ordered list, default dark / dim / bright); 2. senses (rec: a `senses` var plus the rule); 3. `self` when light meets an opacity condition (rec: the source unit, none for a tile or zone); 4. light against darkness (rec: by strength, ties to darkness); 5. a dark cell's look (rec: its own `dark_glyph` / `dark_sprite`); 6. ambient light (rec: map var and zones, the zone winning on its cells).
- **#39 Arbitrary and rotating footprints.** L-shaped and other non-rectangular bodies, and bodies that rotate with facing.
- **#42 Discord interactive layer.** Select menus for `choose()`, action buttons, slash commands, turn pings and timers. The first two shipped as #633 (choice menus, `!action list` buttons); slash commands, pings and timers remain.
- **#43 History replay.** Stepping through snapshots on a board, or an animated GIF of a session.
- **#158 Campaign roster.** Characters stored at the server level, checked into a match and back out with their state (hp, inventory, XP vars). One roster serves a whole campaign of matches; it builds on the template library.
  - From the combat systems:
    - Levels and rebirth: a character keeps its gear and perks while its race template changes (NCS: "you can switch your race with rebirth"), with the race template's `level` arg and on_spawn code (#627) recomputing the stats.
    - Gear tiers per match: FCS1 compares a character's highest item tier with the match tier when computing XP; the roster can record tiers per character.
- **#159 Per-player fog.** Vision per user: each player sees only what their own units see. Today vision is per team and per channel. Needs #28's controllers, plus DMs or per-player channels.
- **#160 Simultaneous turns (WEGO).** Players queue orders, and the GM resolves them all at once in an order a rule decides.
- **#161 Undo tree.** History branches: redoing after a different command keeps both timelines, with `!history branches` to switch. #66 is the small linear version.
- **#162 System packs.**
  - A versioned file bundling a system (with its parent chain), its status definitions, templates, partials, macros and tables.
  - Servers can share a ruleset and upgrade it.
  - Per-server storage (#41) and system status definitions, tables and macros (#140) have shipped.

### New

- **#263 Movement-triggered reactions** (widened by W38, user request: legendary actions and movement reactions through window triggers beyond actions). A later trigger kind for #36's reactions: a unit's move (leaving or entering a reach, crossing a cell) opens a reaction window the way an action does, for opportunity attacks and overwatch. Left out of #36's first version (user call); a reach aura's `on_exit` hook calling `react_point` covers it until then.
  - W38 proposal: a reaction field `trigger`: `action` (today), `turn_end` (after the unit's on_turn_end hooks and ticks, before the advance), `turn_start` (after on_turn_start and its ticks, before anything acts), `move` (before each step of a move, once per step for the whole body); later `round_start` / `round_end`. The engine stops at the point and stores the rest (the turn advance, the remaining path) on the exchange as its continuation, run by the command that closes the window. Bindings `actor` (the unit whose turn ends or starts, or the mover), `trigger`; `move` adds `from_x` / `from_y`, `to_x` / `to_y`, `step`, `move_kind`, and a before half may stop the move (`incoming.stop = True`, Sentinel). Lair actions stay a placeholder unit (user). Conditions are read only for reactions whose trigger matches (`UnitFlags.REACTIONS`). `react_point()` then has one use left: a window inside a GM's hook.
  - Open: 1. the field (rec: `trigger`; `reacts_on` says whom an action affects); 2. the first slice (rec: `turn_end`, `turn_start`, `move`); 3. skipped turns (rec: they open windows); 4. team turns (rec: per unit inside the side's turn, plus `side_end` / `side_start`); 5. which moves (rec: every verb with `move_kind` bound, none for `!ent tp`); 6. a stop on a cell the mover may only cross (#637; rec: back to the last cell it may end on, else where it stands, with a ⚠️); 7. several windows in one command (rec: each holds in turn); 8. `!turn next` during a `turn_end` window (rec: held; `!react skip` closes it and runs the advance).

- **#197 Scaling.**
  - Shipped: the spatial indexes (#154: units, zones and corpses by cell) and servers loaded on first use and unloaded when idle (`server_idle_unload_hours`).
  - Left: the per-server CPU work budget (§8).
  - Also shipped: serialization caches (a command serializes what it changed), diff-based undo snapshots (rounds too, `autosave_round_snapshot_mode`) and journal `state` entries, a tile time-hook index and fog stamping for full renders (1,000 units on a filled 150×150: ~300 ms per command before, ~15 ms after).
  - Left besides the budget: a formula namespace cache (approved, deferred: CLAUDE.md §8 "Large match state").
  - Also shipped: the per-command size sweep, watcher check and zone-grant check read only what changed (~140 ms per command at 10,000 units before, ~1 ms after).
- **#198 Play-by-post mode.**
  - Turn deadlines and a ping to the active unit's player (needs #28).
  - A digest of what happened since your last turn (#146).
  - A deadline rule that skips the turn when time runs out; the unit does nothing, so this stays clear of AI.
  - For Discord tables that play over days.
- **#252 Derived vars** (W21 part 1, planned; when to build it is open, user: it needs a lot of testing; template hooks, W22, recalculate in the meantime).
  - A var declared as a formula (`max_hp := round(apply_mods(self, 'max_hp', 50 * level))`) whose value is computed when it is read; or (W21's shape) a system rule `derived_stats` keeping a stored var equal to its folded modifiers over a base path, written through write_var under a derivation scope as sizes are, its pool (hp) following per `cap` / `raise` / `ratio`, `restat(eid, full=False)`.
  - The game need: NCS multiplies HP bonuses from class, armor and items, and Solis Endurance raises max hp by a percentage. A derived max hp would need no recomputation when gear changes.
  - Open questions: cycles between derived vars; whether var hooks fire when a derived value changes; how saves and undo store them; the cost per read. This is a larger shift than the rest of the list, since modifiers are pure queries today by design.

- **#622 Loadout limits** (W21 part 4; the user: "we can come back to it slightly later"). A rule `loadout_limits` (merged entry by entry): name -> {field, roots, count, cap, mode}: the sum of `field` (times `count`) over the records under the roots against a cap; `warn` prints a ⚠️ after the write that passes it, `refuse` refuses that write. Proposed when it resumes: the cap a number or an expression (self = the unit, e.g. `apply_mods(self, 'weapon_slots', entity[self].base.weapon_slots)`), default mode `warn`, only a write that raises the total past the cap acts (a unit over the limit can still drop items), spawns and stamps only warn. One armor is a field `armor_slots: 1` with a cap of 1.
- **#306 Encounter library.** A saved bundle of a prefab, the watchers, macros, reminders and match vars that go with it, and a turn-order setup, stamped into a match in one command. Sits between prefabs (#31) and system packs (#162).
- **#348 Module split.** vtt_commands.py and logic.py are about 29,000 lines each; split them into packages by subsystem with pure moves. Every session reads less to find its way, and parallel PRs conflict less.
- **#385 Server isolation.** Each server's commands run in their own worker process, so one server's slow command no longer delays the others. Locks, storage and routing are per server already; this removes the shared event loop behind most of the limit rules and ceilings.
- **#570 Custom resolution pipelines.** The damage pipeline's machinery for kinds the GM declares: a to-hit bonus, a movement cost, a morale check.
  - Today: `damage.KINDS` holds two kinds, damage and healing. Each has a step library (`Match.damage_steps` / `healing_steps`, also system libraries), steps with side, order, filter and description (`normalize_step`, `ordered_steps`), the `step_` helpers reading `STEP_FRAME`, and `!damage explain`.
  - (The entry arrived cut off at this point; the design, surface and open questions are still to come.)
- **#616 Detection levels (stealth).** Whether a team sees a unit becomes three states, undetected / detected / visible, decided per observing unit by profile, concealment, distance and optics. Asked for FCS3 (PvP ambushes): "you know something is there, but not what".
  - Today: `entity_visibility_condition` is one yes / no per team (self = the unit, `pov_team`); it can't read WHICH of the team's units is looking, so distance from the observer, the observer's own stance and its optics can't enter it, and there is no middle state. Fog (vision radius, `fog_los`) decides cells, not units.
  - Design: a rule `detection_score_formula` (expression; self = the observed unit, `viewer` = the observing unit, `viewer_distance` bound) giving a number per pair; `detection_threshold` and `visibility_threshold` cut it into the three states, so detecting is easier than seeing. A team's state for a unit is the best over its living units (own units always visible; allied shared vision later). The GM's formula carries the factors: the unit's profile from its size (#242) and a stance var (prone, crouched), concealment from #617's `line_sum`, distance, the viewer's stance (a prone viewer sees less), optics as a viewer item whose modifier raises the score inside its arc (`relative_angle(viewer, self) <= 15`), big units harder to hide. `entity_visibility_condition` stays the hard gate (false = undetected whatever the score).
  - A detected unit is a contact: the map draws `contact_glyph` / `contact_sprite` (`?`), the roster lists `contact_line_format` ("Unknown contact at (5,7)"), no stats, no name, statuses or tags; lines that name it print `contact_name`. Built on the disguise path (a presented stand-in), so every read already routed through `presented_*` follows.
  - Cost: pairs of observers and units per view per render. A rule `detection_max_range` (ceiling) prefilters by the spatial index; results memoized per vision pass like fog stamping; the simple shapes read natively where they can.
  - Open questions (to settle before building):
    1. Can a team target or query a contact, and by what name? Its id names the unit outright. Option: per-team stand-in ids (`c1`, `c2`) stable while detected, accepted by `!action`, `!dist`, `!find`. Rec: stand-in ids.
    2. A contact's exact cell, or a blurred area like #618's noise? Rec: the cell (the map draws the `?` there); blur is #618's job.
    3. Does detection read per render (live) or settle at turn boundaries? Live is simplest and matches fog; turn-settled is cheaper and gives "you spot them at the start of your turn". Rec: live, with the memo.
    4. Interplay with fog: fog hides cells, detection hides units inside seen cells. A detected unit in a fogged cell: shown as a contact (sight beyond the fog radius through optics) or not? Rec: detection may reach past the fog radius only through `detection_max_range`.
  - Tools that grow with it: #424 (`!ent seenby` per state and per observer), #277 (explain sight with the score's parts), #435 (a reveal makes a unit visible), #619 (last known positions), #618 (noise), #620 (hits from the unseen).

- **#630 Scripted entity behaviours** (user; CLAUDE.md §1). Opt-in automation for units whose moves are obvious but numerous: a zombie horde is a hosting nightmare by hand, dozens of "walk toward the nearest living thing, bite it" moves a turn. A unit acts by itself only when it holds behaviours; a universal AI choosing among a unit's arbitrary actions stays banned.
  - Shape (user): a priority-ordered list of behaviours; each is tried in priority order, and one whose conditions match is attempted. Each behaviour names its condition and the action / move it takes, as data on the unit ("if X, do Y"): a melee enemy's "adjacent enemy → attack it, else walk toward the nearest one", a turret's "enemy in range and sight → shoot it".
  - Builds on actions and `use_action`, conditions, `find_path` (#16) and #17's walk.
  - Open questions (to settle before building; my recommendation after each):
    1. When the list runs: (a) by itself at the start of the unit's own turn, which then ends on its own, so one `!turn next` plays every automated unit in a row and stops at the next unit a person controls; or (b) only on a host command, `!auto run <unit|group|team>`. Rec: (a), with (b) also available; otherwise a 40-zombie horde is still 40 `!turn next` commands.
    2. What counts as success, and how many behaviours run per turn: a behaviour succeeds when its condition holds and its action isn't refused (out of range, on cooldown, no path); a refused one falls through to the next. After a success the turn ends, unless the behaviour is marked `continue` (a zombie's "walk toward the nearest enemy" continues, so its "bite the adjacent enemy" is tried in the same turn). A per-turn cap as a rule, in case a list keeps continuing. Rec: as described.
    3. How a behaviour picks its target: a `target` formula field (`nearest_entity(self, 'hostile')`, `lowest_var(...)`), read after the condition. Rec: yes; the choice stays in data the GM wrote.
    4. What a behaviour does: it calls an action by name; the walk is the GM's own "approach" action using `find_path` (#16) and #17's step-by-step walk. Rec: no built-in move kind, since the engine has no movement-points concept and a built-in move would have to invent one.
    5. Where behaviours live: on the unit (a `behaviours` var), and also from statuses and equipped items as held passives do (a "berserk" status adds its own behaviour); holding at least one is the opt-in. A per-unit switch (`!auto off <unit>`) pauses one unit without deleting its list. Rec: as described.
    6. Reaction windows: an automated action that opens a window for a person's units waits there, and the remaining automated turns go on after it's answered; automated units answer their own windows in auto mode. Rec: as described.
- **#685 Changing the past.** `!history amend <entry> insert|replace|drop [<command ...>]` changes one earlier command and plays the rest again: "we forgot the poison tick three turns ago".
  - Today the ways back are undoing everything since and typing it again, or fixing the numbers by hand. `!match rerun` already replays a whole journal from the match's creation.
  - Proposed: the match goes back to the state before that journal entry (the nearest snapshot or segment start, played forward), the change is made, and the later entries run again as their authors, as a rerun does. Without `confirm` it only reports: each later command that is refused now or ends differently, and the board's differences at the end. With it the new line replaces the old one, which is kept 24 hours as a rerun's is.
  - Limits: as far back as the journal reaches. An entry stored as a state (an undo, a restore, a resume, a transfer) can't be played again on another board; the amend stops before it and says so.
  - Open: 1. dice (rec: an inserted command rolls from its own seed and every later command keeps the dice it had, so one fix doesn't reroll the fight); 2. choices and reaction picks that no longer fit (rec: reported, the entry skipped); 3. server-wide edits in between (rec: the system as it is now, as in a rerun).
  - Deeper undo through the journal is #564; both need "state at entry n".
- **#686 Systems as source files.** A ruleset as a folder of readable text files, converted to a system file and back.
  - Today `!system export` writes one JSON file whose formulas are single escaped lines, so systems get generated by code (`docs/building_a_game_system.md`), and a diff between two versions is hard to read.
  - Proposed: one file per kind or per entry (rules, functions, statuses, tables, macros, zone and tile definitions, templates), formulas as real multi-line text. `python tools/system_files.py pack <folder>` / `unpack <file>` convert to and from the `fcs-system` format, and a round trip gives the same system. An import error names the file and line. `!system import` takes such a folder from the saves folder; the CLI and GUI can watch one and import it again when a file changes.
  - Open: 1. the format (rec: TOML, whose multi-line literal strings need no escaping and which Python reads itself; the writer is ours); 2. comments surviving a round trip (rec: kept in the source, lost by an unpack, so the folder is the original once a team works that way); 3. tests beside the source (rec: a scenario file per system, run by `run_scenarios.py`).
  - Relates to #249 (a match's definitions as text) and #162 (versioned packs).
- **#687 Map editor in the GUI.** Paint tiles, zones, voids and units with the mouse, then save the result as a prefab.
  - Today the GUI shows the map and takes typed commands; building a map means `!tile`, `!zone` and `!map shape` commands or an outside tool (#191 Tiled import, #30 ASCII import).
  - Proposed: an edit mode with a palette (the match's tile templates and zone definitions, the entity templates, void, eraser) and brush, line, rectangle and fill tools. Every stroke runs ordinary commands (`!tile place_area`, `!zone fill`, `!zone place`, `!template spawn`, `!map void`) as one undo step, so the editor holds no rules of its own. A selection saves as a prefab, and its JSON goes to a Discord server with `!prefab import`, by attachment (#659).
  - Builds on #671's click-to-cell mapping; panning moves to the middle button in edit mode.
  - Open: hooks while painting (rec: a spawn's hooks fire as they do for the command, and arrivals stay quiet unless `arrival_fires_enter_hooks` is on).

- **#714 Battles opened from a world map** (user: potentially useful). A meeting on a campaign map opens a battle with its own turn order, and its result comes back.
  - Today a world map and a battle map can be two maps of one match, which share one turn order and one round count; a second match is made and filled by hand (`!match new`, `!prefab stamp`, `!ent transfer`), and no formula makes one.
  - Proposed: `battle_open(prefab, units, x=, y=, on_end=)` makes a linked match from a prefab, moves the units in with their statuses and items and marks their place on the world map. `declare_winner` there sends the survivors back, removes the dead and emits `battle_ended` in the campaign match (winner, survivors, rounds); the battle match goes to the trash or an archive (#299).
  - Builds on links and `transfer_entity`, #693 (events between linked matches) and #634 (channels following their team). #306 (encounter library) would hold what a battle starts from.
  - Open: 1. a linked match, or a map with its own turn order inside the match (rec: the linked match, whose parts exist); 2. the campaign going on while a battle runs (rec: yes, the units there are away); 3. undo across both (rec: each match its own steps, as transfers do).
- **#732 Statuses on teams, maps, zones and the match** (user: could be useful later). A storm over a map for 3 rounds, a demoralised team, a burning door, with the levels, durations, ticks and hooks a unit's status has.
  - Today `status_apply('team:red', ...)` finds no such unit; a GM keeps a var, a schedule and a global passive for it, or an unseen unit.
  - Proposed: the same definitions on the stores container helpers already name (`team:`, `map:`, `zone:`, `match`), `self` bound to the store in ticks and hooks.
  - Open: 1. do the units under it hold the status (rec: no, they get its modifiers, tags and granted statuses); 2. whose clock (rec: rounds, or a named unit's turns as zones have).
- **#733 Separate turn orders in one match** (user: may consider it). The party splits up, and each map, or each group of units, runs its own order and rounds.
  - Today every map of a match shares one order. #415 lets a map sleep, and #714 opens a second match.
  - Open: 1. match-wide clocks and schedules (rec: a unit's durations follow its own order; match-wide ones a named main order); 2. what `!turn next` means in a channel (rec: the order of the map the channel shows); 3. two orders joining (rec: `!turn merge`, the newcomers placed by initiative).

## Suggested groupings

- **Formula ergonomics:** #89
- **Status bundle:** #114, #115, #150, #621
- **Zone bundle:** #117, #118, #119
- **Discord table play:** #128, #148, #182, then #28 and #198
- **Tactical combat:** #16 → #24 → #36
- **Automated hordes:** #16 → #17 → #630
- **Scaling before a public rollout:** #177, #178, #197

From the combat-systems review (docs/combat_systems_fit.md):

- **Hosting turn-based combat systems:** #28 → #36 slice → #24 + #22 + #23 (with #243, #234, #233) → #227 + #232 → #150 → #222 → #220, #224, #225, #229, #217, #218, #219, #228, #226
- **Status bundle for the three systems:** #233, #234, #232, #227, #150, #222
- **After the battle:** #239 → #240, #241; #158
- **Discord table comfort:** #247, #248, #254, #255, #244, #245
- **Behaviour kept in its data:** #200, #201
- **GM tooling:** #202, #203, #207, #211, #204, #231, #249, #250
- **Formula ergonomics:** #89, #205, #210, #216, #217, #219, #228
- **Integrity of GM data:** #209, #210, #223
- **Before a public rollout:** #177, #178, #197, #206, #214
- **Onboarding:** #213, #202, #231

From the #264-#348 reviews:

- **Explaining the engine to a GM:** #277, #278, #280, #281, #284, #300, #302, #318, #323, #333
- **Map looks:** #264, #288, #304, #335
- **Targeting:** #269, #270, #275, #286, #287, #291, #292, #312, #313, #314
- **Objects as zones:** #339
- **Action limits:** #307, #308, #24
- **Status order and lifetime:** #266, #296
- **Private information:** #342, #343
- **Formula ergonomics (review):** #324, #325, #326, #272
- **Engine upkeep:** #346, #347, #348

From the #349-#385 review:

- **Explaining the engine:** #365, #366, #367, #368, #369, #371
- **Formula language:** #349, #350, #351, #352, #353, #354, #373
- **Macros and sweeps:** #363
- **Actions and objects:** #356, #357, #358
- **Telling players the numbers:** #359, #360, #361, #362, #377
- **Turn order:** #374
- **Map geometry:** #375
- **Player-readable history:** #376
- **Before a public rollout:** #378, #379, #385
- **Test tooling:** #380, #381, #382, #410

From the #386-#418 review:

- **Hooks:** #119, #462, #120
- **Formula twins of commands:** #391, #392, #393, #394, #395, #396, #397
- **Approvals and players:** #398, #399, #400, #401
- **Looks and reads:** #402, #403, #404, #405, #406, #407, #408
- **Prefabs:** #409, #416
- **GM tooling:** #413, #414, #415
- **Scaling and upkeep:** #417

From the #419-#450 review (probed against the bot):

- **Rules and lines:** #419, #420, #421, #422, #448, #449
- **Explaining the engine:** #424, #425, #426, #428
- **Hosting tools:** #429, #430, #443, #444
- **Formulas and actions:** #431, #432, #433, #434, #435, #445
- **Objects and containers:** #446
- **Safety and bookkeeping:** #440, #441, #450
- **Team-channel play:** #442

From the #451-#482 review:

- **Selectors and sweeps:** #451, #452, #453, #454, #455, #456
- **Formula helpers:** #457, #458, #459, #460
- **Passives:** #461, #462, #463, #478
- **Table play:** #464, #465, #466, #467, #468, #469, #470, #481
- **Maps and reads:** #471, #472, #473, #474, #475, #476, #479
- **Tooling:** #477, #480, #482

From the #483-#513 review (#501 and later come with a build sketch and the open questions):

- **Catching silent mistakes:** #483, #484, #485, #498
- **Explain tools:** #486, #487
- **Formulas and hooks:** #488, #490
- **Rules as data:** #494, #495, #511
- **Table comfort:** #499, #501, #503, #505
- **Building encounters:** #504
- **Looks:** #506
- **Bodies:** #508
- **Running a public bot:** #513

From the #515-#531 review:

- **Lines players read:** #515, #520
- **Actions and choices:** #516, #519, #529, #530
- **Modifiers:** #517
- **Fog:** #518
- **Building encounters:** #521, #522, #531
- **Hosting tools:** #524, #525, #527

From the #534-#550 review:

- **First steps of a new GM:** #534, #538
- **Reads:** #535, #539, #540, #550
- **Team-channel play:** #543, #546
- **Surviving a restart:** #544, #545
- **Test tooling:** #547

From the #552-#567 review (#555, #563, #566 and #567 answer items in CLAUDE.md §8):

- **Selectors and targets:** #552, #560
- **Modifiers:** #558
- **Privacy:** #553
- **Placement and hooks:** #559
- **Command wording:** #561, #562
- **Undo and identity:** #564, #566
- **Performance:** #567

From the #568-#570 review:

- **Resolution pipelines beyond damage and healing:** #570

From the #583-#590 review:

- **Command wording and safety:** #584, #585, #590
- **Lines players read:** #586, #587

From the #594-#605 review:

- **Command wording:** #594, #595, #597, #598, #600
- **Reactions:** #599
- **Lines players read:** #601, #602
- **Explaining the engine:** #603
- **Moving and copying:** #604, #605

From the #610-#615 review:

- **Dice and tables:** #610
- **Transforms and templates:** #611
- **The match at a glance:** #614
- **Maps from formulas:** #615

From the FCS3 stealth discussion:

- **Stealth and detection:** #6 (team markers) → #617 → #616, then #618, #619, #620; with #424, #435 and #277

From the user's picks out of 37 new ideas (#656-#687):

- **Rules kept in data:** #666
- **Spells and objects:** #672, then #660, #661, #674, #675
- **The template library:** #677, #678, #684; with #659
- **Fixing mistakes at the table:** #657, #658, then #685; with #66 and #564
- **Discord table comfort:** #658, #659, #669, #679, #680, #683
- **Pictures:** #668, #669, #681, #682
- **Formula reads:** #662, #663, #664, #665
- **Building systems and maps outside the chat:** #686, #671 → #687

From the user's picks out of 30 new ideas (#688-#714):

- **Discord boards and channels:** #688, #708, #709; with #503 and #545
- **Pictures:** #696, #697, #698; with #689
- **Sight:** #704, #705; with #617 and #20
- **Rules kept in data:** #701, #702; then #707
- **Formula reads and calls:** #692, #694, #695, #690 (with #660)
- **Between matches:** #693 → #714
- **For whoever hosts the bot:** #699, #700, #712
- **To discuss first:** #691, #703, #707, #709, #711, #713

From the user's picks out of a third list of 32 (#715-#735):

- **Systems that carry their own rules:** #715, #716, #717, #734; with #295
- **Choices and dice:** #719, #726, #728; with #692
- **Typing and reading:** #720, #721, #722, #723, #724, #718
- **Surfaces:** #725, #727, #735
- **Maps in motion:** #730, #729; with #661 and #628
- **To design first:** #731 (with #18), #732, #733
