# Feature ideas

The open idea list, kept in the repo so it survives between sessions. Numbers
stay fixed so the user can pick by number; new ideas take the next free number
(the highest so far is #653). #264-#615 come from review passes by
another model; #264-#348 share their numbers with the GitHub issues filed for them. Items marked (§8) come from CLAUDE.md's deferred
list. #200-#255 come from the audit fork's review of three tabletop combat
systems built inside the bot (Solis Hunting Lodge 2, FCS1 and the New Combat
System); their background, the rule terms they use and the limits and costs
they cite (L1-L15, D1-D18) are in `docs/combat_systems_fit.md`, and every
"today" statement in them was checked on `836e3af`. When an idea ships in
full (everything its entry asks for or assumes), its number moves to
"Shipped" below and its entry is removed from the list; an idea shipped in
part keeps its entry, trimmed to what is still open. When the user strikes
or rejects one, it moves to "Off the list".

**Shipped:** #648 (private actions: an action its reader may not read lists as `???` with every detail `?` and answers by name as a missing one), #143 and #262 (team turns, `turn_mode team`: sides taking their turns, interrupting extra turns, done marks, `usable_actions`, `side_auto_end`; `docs/team_turns_design.md`; variants are #631), #556, #557 (arrivals: `spawn_block_mode` keeps spawns off cells that block them, `arrival_fires_enter_hooks` makes a unit landing and a zone or tile appearing fire the enter and stop hooks), #625, #340 (statuses: summed layers with layer tools and layer-aware writes, suppressed statuses), #311, #338, #526 (objects: zone targets, actions a zone grants the units in reach, player-facing zone and tile descriptions), #436, #364, #437, #438, #439 (objects and containers: store names for the container helpers, clamps on stores, private zone and tile data, zones answering events, status-carried auras), #586, #515, #359, #422 (damage and death lines: the real change and overkill, what killed, `{breakdown}`, grouped lines per action), #356, #308 (actor tag filters, own-turn actions), #561, #562, #597, #584, #598, #595 (one verb per meaning, nearest-form refusals, forgiving forms, `!tile clear` shapes), #452, #552, #455, #433 (selectors: `zone:` / `part_of:` / `riding:` / `sees:`, `where:` formulas, `!foreach cells:` sweeps, selector words in list targets), #604 (group teleport in formation: `!ent tp group:NAME`, `near=`, `group_tp`), #117, #404, #243, #463, #358, #516, #119 (lifetimes and successors for zones and tiles with `on_expire`, per-turn scratch vars, the passive error limit, zone owners, actions facing their target, `this_hook_unit` for one-shot hooks), #307, #22, #391, #10, #461 (action limits and turn flow: the action use log with `actions_used` and `count_use`, cooldowns kept in an action's own data through `this_action` and three gamerules, `end_turn()`, a passive's own data and condition; charges and once-per-turn limits composed from them), #398, #399, #400, #499, #466, #440 (approvals and table comfort: denial reasons, `!approve always`, `me`, `!again` swaps, expiring overrides, the match trash), #472, #288, #335, #264, #402 (map looks: default ground, sprite variants, zone outlines, looks by state), #392, #393, #394, #55, #458, #491 (formula twins of passive, reveal and part commands; passives and watchers switched off and on; repeating, turn-clock schedules with args), #367, #408, #486, #487, #366, #425, #426 (explain tools: `!turn why`, `!ent why`, `!status view`, `!clamp why`, `!status why`, `!mod list`, assert values), #534, #483, #484, #371 (warnings for undefined statuses and unusable engine-shaped data), #272 (default parameters for `!func`), #128 (as `!say to=<team>`), #442 (window prompts posted to the reactors' channels), #627 (spawn args and `on_spawn` code on entity templates), #411, #208, #412, #290 (behaviour a status, an item or a tile carries: status and item passives, status actions, tile grants), #624 (sprite effects: a layer of image effects from statuses, unit vars, equipment, team data, passives, tiles, zones and the engine's team / acting / corpse looks), #233, #114 (statuses: automatic durations with `duration_mode` / `duration_when`, a status's glyph and colour on the map), #387, #388, #390, #386, #489 (hooks: on_kill, on_part_destroyed, move_kind, unit-side zone and tile hooks, one passive on several hooks), #116, #267, #310, #309, #389 (statuses: `max_duration`, `if_source_lost`, ticks on the applier's clock, gain / loss / level lines, blocked applications), #349, #350, #351, #352, #353, #324, #431, #354 (the formula language: `-=`, unpacking, read subscripts, f-strings, type tests, `return`, `:=`, line numbers), #25 (the damage pipeline, with #235, #56 and #227's `source`), #235, #56, #3, #4, #15, #29, #41, #60, #67, #68, #69, #72, #74, #81, #94,
#99-#103, #106, #109, #110, #113, #125, #126 (as `!dry`), #132, #142, #165-#176,
#75, #93, #127, #130, #140, #179-#181, #183, #186-#188, #200-#202, #136, #205, #206, #216-#218, #222, #234, #232, #257, #258, #259, #230 (`!simulate`), #149 (with held, system and formula watchers), #90, #108 (with map-wide bundles), #242 (sizes, with body totals), #261 (the entity description: `!ent info` for players, `short` for the card), #70 (private vars, with team-private ones and private containers), #131 and #27 (the turn forecast, `!turn forecast` and `next_turns`, round mode and ATB), #224 (extra turns, `!turn grant` and `grant_turn`), #122 (`transform_keep_vars`, default the ATB bar), #215 (`say` / `print`, `say_to`, private lines, action `say_format`, `hook_output_lines`), #135 (`pending_request_expiry_seconds`), #221 (`default_passives_existing_units`, on by default), #89, #326, #269, #270, #271, #325 (formula helpers: `chance`, `exists` / `is_alive`, cell sets, `cell_toward` / `cell_behind`, `roll_dice`, dict helpers), #123, #134, #328, #266, #111, #282, #275, #59 and #124 (`!turn roll`, `initiative_reroll_each_round`), #395, #457, #460, #539, #540, #522, #396 (formula helpers: `teams` / `group_names`, `entities_in_cells`, `plural` / `ordinal` / `list_text`, `own_turns`, `fits_at`, `free_cells_near`, `corpse_cell` / `corpses_within`), #587, #590, #605, #610, #600, #434, #538, #453, #456 (destroyed parts marked, `!ent clone` without coordinates, `!zone copy`, table roll counts and `!roll <table>`, `!mount list` for the match, `!ent add` with vars, the empty turn order explained, `!find` aggregates, `!template list has=`), #535, #268, #329, #454 (corpses: read with `!ent info` / `get`, written and looted, dragged, swept with `!find dead` / `!foreach dead`), #104, #361, #253, #459, #362, #520 (dice pools, rerolls, Fate dice and d%; `roll_odds` / `roll_mean`; table roll adjustments, ranks and best / worst; sub-tables and dice in entries; `!table odds`; the action dice line), #154 (spatial indexes: units, zones and corpses by cell), #260 (tags, see
`docs/tags_design.md`), #40 and #164 (multiple and nested maps, see
`docs/multi_map_design.md`), #31 (zone definitions and tags, prefabs, see
`docs/zones_prefabs_design.md`), parts of #14, parts of #190 (Discord-role
capabilities `!server perms` and per-role `!host access ... role=`).

**Off the list:**
- Rejected: edge-aware boarding.
- Merged into another entry: #563 (layer-aware status writes, into #625), #517 (non-stacking modifier groups, into #640's stack groups, user design W41).
- Covered by what shipped: #6 (a map marker is a zone of a definition with a glyph, a legend, `expires_in` and a visibility condition), #462 (a one-shot passive is a condition on `this_passive` / `this_passive_unit` plus a formula setting it, scenario 1358), #23 (range, sight and relation are a `target_condition` reading the action's own data, scenario 1357), #287 (a list target's count limit is a `condition` on `len(target)`, scenario 1357), #247, #420, #421 (hp change lines, hp following max hp, spawn / despawn / mount / transform lines are global passives with `say()`, scenario 1358), #73 (a rest is a `!func` run by `!foreach`, scenario 1359), #35 (a preset is a parent system), #85 (`!history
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
- **#107 Line-of-effect areas.** A `los=True` option on `cells_in_burst` / `cells_in_cone` and `!map preview`, so an explosion stops at walls.
- **#112 Bar placeholders** for `entity_line_format` and #68: `{hp_bar}` (▰▰▰▱▱, width from a rule), and `{bar:mana:max_mana}` for any pair of vars.
- **#115 Hidden statuses** (shipped in part).
  - Shipped: `status_visibility_condition` and a status's own `visibility_condition` (`!status visibility`) keep a status out of a team view's unit lines, card, description, `!find status:` (`count` too) and `show:status`, and image overlays.
  - Open: a player's `$()` / `!assert` / read-only `!eval` still read every status (`status_has(boss, 'cursed')`), as formulas do. The private-vars treatment (`Match.private_view`) would run such reads with the hidden statuses left out.
- **#118 `zone_grow(name, n)` / `zone_shrink`, plus `!zone grow/shrink`.** Optionally stopped by block conditions; for spreading fire, expanding gas and a closing storm circle.
- **#120 `on_move_blocked` hook.** Fires on the mover when a walk, push, pull or swap is stopped, binding the blocker (a unit id or a cell) and the kind of move. It covers bump-to-attack, collision damage on knockback, and "you walk into the wall".
- **#121 Per-unit ATB threshold.** An override var for the `atb_threshold` rule.
- **#129 `!ent export <id>` / `!ent import <json>`.** A unit with its parts as JSON pasted in chat, to share between matches or bots without file access. Import goes through the template checks.
- **#133 `!map around=<eid> [r]`.** A one-off window centered on a unit; the channel camera stays where it is.

### New

- **#177 Player command rate limit.** A rule (with an owner ceiling) against command spam once the bot is public.
- **#178 `!owner maintenance on|off [message]`.** Refuses commands on every server while you update the bot, and tells users why.
- **#182 Match threads on Discord.** `!match new ... thread` creates a thread and binds the new match to it.
- **#184 Trail segment spacing above 1** (§8). `segment_spacing` works only in `path` follow mode today.
- **#185 Forced and reflected status transfer** (§8). A transfer that ignores resistance and immunity on the destination, and a "reflect" form that bounces a status back at its source.
- **#203 Where-used search.**
  - `!match search <text>` lists every stored formula and body containing the text, with its location: passives at every layer, unit actions, watchers, status ticks, tile and zone hooks and conditions, functions, aliases, macros, formula rules. `system=<name>` searches a system's rules and libraries.
  - The scanner exists: `_match_formula_slots` (vtt_commands.py:7217) already feeds `!system lint` and the "formulas still mention X" notes of the renames.
  - Host-only, since formulas name hidden units and vars.
  - Answers "which passive writes `stance`?" in a system with dozens of passives.
- **#204 `!var rename <old.path> <new.path>`.**
  - Renames a GM var on every unit, part and corpse of the match, plus `default_entity_vars` and clamp paths, in one undo step. Partial-template markers record the move, and the formulas still naming the old path are listed through #203's scanner, the way `!status rename` lists them.
  - Today statuses, zones, tables, macros and the engine's var-name rules can be renamed (`rename_status`, `_rename_entry`, `rename_unit_vars`). A GM's own var can't: renaming `stance` mid-campaign takes a `!foreach` over every unit plus hand edits of the defaults and clamps.
  - Open choice: templates in the server library get rewritten, or listed.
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
  - A GitHub Actions workflow running `python run_scenarios.py` and pyflakes on every push and PR. The repo has no `.github/` folder, so the regression runs only when a session runs it.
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
- **#251 Templates with formulas evaluated at spawn.**
  - A template var may hold `{"__spawn": "50 * level"}`, evaluated once at spawn against the template's other vars and a `level=` given to `!template spawn`.
  - The game need:
    - NCS races are written per level: "Hp: 50 * level, Stamina: 50 * level, Awareness: 50 + 10 per level";
    - FCS1 mounts list a "stat increase per upgrade".
  - One template per race then covers every level. Today it takes a template per level, or an `on_entity_spawned` passive that knows each race.
- **#254 Player shortcuts.**
  - `!me` shows the player's controlled unit, and `!act <action> [target]` runs one of its actions: `!act slash Hopper1` does what `!action hu1 slash ho1` does today.
  - Needs #28 (who controls what) and works best with #255.
- **#255 Targets by display name.**
  - `!action hu1 poke Hopper1` resolves a unique display name when no unit has that id; an ambiguous name lists the ids.
  - Players see names on the map and in `!list`; today only ids work ("Entity 'Hopper1' not found", `names.out`).
- **#256 GUI option: keep the picked map.** A GUI setting (a toolbar checkbox, remembered in `local_settings.json`) so a map picked in the GUI's map menu stays shown until changed, as `!map use` does. Today a pick lasts until the next turn change, like a Discord board's map buttons; the user found that fine for now.

- **#265 Facing follows movement.** A rule `move_sets_facing` (`off` / `walk` / `all`, with a per-unit override): a step turns the unit the way it stepped. Today a walk leaves facing alone, so a `side_hit` game needs `!ent face` after every move.
- **#273 Descriptions on GM definitions.** A `describe` subcommand on `!func`, `!macro`, `!alias`, `!table`, `!watch`, tile templates and zone definitions, shown in their lists and in `!help function`, and ready for the handbook export (#231).
- **#274 Spawn overrides.** `!template spawn orc 3 3 team=red vars.hp=20 name="Orc Chief"` and an `overrides=` dict on `summon_template`. Plain values; #251 covers formulas evaluated at spawn.
- **#277 Explain sight.** `!map los <from> <to> [for=<team>]` walks the line and names the first opaque cell, the condition that made it opaque, the fog range and the visibility condition's result. The sight twin of `!map cell ... for=`.
- **#278 Swallowed-error list.** `!match problems` (hosts) lists the fail-open conditions that errored: block, opaque, visibility, slot and grant conditions, with a count and the last error. Today each shows only where the GM happens to look.
- **#279 Lint for var-path typos.** `!system lint` reports `entity[...].<path>` reads and writes whose path no default var, template or unit holds. A typo in a fail-open block condition currently never blocks and never complains.
- **#280 `!history trace <eid> <path>`.** Walks the autosave diffs and lists each command where the var changed, old → new, with its author. Answers "why is hp 3?".
- **#281 Trace for any command.** `!dry trace <command ...>` gives the `!eval --trace` list (reads, writes, hook writes marked) for a whole action or turn.
- **#283 Send a saves file.** `!store send <name>` posts a file from the saves folder as a Discord attachment (admin or the `files` role). Exports written by `!store save`, `!history export` and `!match journal export` stay on the host's disk, out of a Discord admin's reach. Download only.
- **#284 Access explain.** `!host access check <command ...> [user=|role=]` reports the level that applies and which layer set it: read-only downgrade, elevated arg, per-player, per-role, match or system override.
- **#285 Turn card.** A rule `turn_start_card` (`none` / `card` / `actions`): the turn line is followed by the acting unit's card and its usable action names, as the channel's view sees them.
- **#286 Direction targets.** `target: direction` on an action: `!action hero breath up`, checked against `allow_diagonal_facing`, bound with `.dx` / `.dy`. Pairs with directional patterns (#219).
- **#289 Host handover.** `!host owner <user>`: the owner passes the match on; an administrator can do it for an owner who left the server.
- **#312 Unit-or-cell targets.** `target: entity_or_location`, for a spell cast at a creature or at a point.
- **#313 Relative directions.** `forward`, `back`, `left`, `right` in `!ent move`, `!ent push`, `!ent face` and `move_step`, read from the unit's facing. Pairs with #265.
- **#314 Thick lines.** `width=` on `cells_in_line`, the line searches and `!map preview line`, for beams and charges wider than one cell.
- **#318 Rule categories.** Each registry rule carries a category; `!help rules [category]` browses them. With 600+ rules the only route today is a word search.
- **#321 Per-server command prefix.** bot.py hardcodes `!`, which collides with other bots on a shared server.
- **#322 Storage warning.** Administrators get one line a day once the server passes an owner-set share of its limit. Today the first notice is a rolled-back command.
- **#323 `!help mine`.** The commands and subcommands open to the caller in this channel, judged by the gate with every override. Pairs with #284.
- **#327 Tag filter on passives.** `tag=<filter>` on global, team and default passives, tested natively before the formula runs, as `each` watchers already do. It saves a namespace build per unit per hook and removes the guard line from every body.
- **#330 Hit-location odds.** `!part odds <target> <x> <y> [aim=]` prints each part's chance from that position, the way `!roll odds` prints a distribution.
- **#331 Team rename.** `!team rename <old> <new>` moves unit team vars, team data, team passives, colours, POV bindings, reveals, fog memory, `actions_seen` and last actors in one undo step.
- **#333 Concept pages.** `!help topic <name>` for the ideas commands assume: turn models, access and approvals, privacy, tiles and zones, templates / partials / prefabs.
- **#334 Per-channel line detail.** `lines=all|results|none` on `!match bind`, a channel-level `hook_output_lines`, so a player channel shows results while the GM channel shows every ⚙️ line.
- **#355 Macro variables.** A `let name = $(expr)` line whose value later lines read as `$name`, plus `stop`. Today a macro parks intermediate values in match vars.
- **#357 Hook filters on zones and tiles.** A `filter` (tag filter) and, for an aura, a relation to its anchor, tested natively before the hook formula. The twin of #327.
- **#360 Live numbers in descriptions.** `{...}` placeholders in an action's, item's or status's `description`, filled from the holder's data at read time through the reader, so privacy applies ("Deals {source.damage} fire").
- **#363 Action sweeps queue behind a window.** An `!action` line of a batch or `!foreach` that meets an open reaction window waits in the reaction queue, as formula-started actions already do. Today the hold refuses it, so "every archer fires" stops after the first shot that opens a window.
- **#365 Explain a reaction.** `!react why <eid> [reaction]`: for the open or last window, why the unit was or wasn't offered each reaction (reacts_to, reacts_on, the condition's result or error, its mode, the per-window limit, self_trigger).
- **#368 Explain privacy.** `!ent privacy <eid> [path]`: the rule, unit list or container marker that makes a path private, and for which readers.
- **#369 What a step triggers.** `!map cell <x> <y> for=<eid>` also lists the tile and zone hooks that would fire for that unit entering or stopping there, by name, under formula_text_visibility.
- **#370 `!template usedby <partial>`.** The templates, prefabs and live units referencing a partial. Today that list appears only inside a rename or delete refusal.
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
- **#427 Lint for arity and bindings.** Stored formulas calling a function with the wrong number of arguments or an unknown keyword, or reading a binding their hook never supplies (`killer` in a turn-start passive). The twin of #279.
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
- **#485 `!why`.** After a ❌, `!why` gives the long form of the caller's last refusal: the check that refused, the rule or condition behind it and where to change it. Refusals stay one line; the detail is on request.
- **#488 Bracket access for statuses and corpses.** `status[self].burn.level -= 1`, `corpse[gob3].inventory`, and `rule.<name>` as a read. Extends #373 to the remaining stores.
- **#490 Query events.** `ask(name, payload, target=None)` fires the event's handlers and returns their values as a list. A system gets its own extension points ("does anything forbid this?", "bonus to hit from anyone"); `emit` returns nothing to its caller.
- **#492 `!func rename`.** Renames a function and rewrites its calls in every stored formula, listing what it changed. Statuses, zones, tables and macros rename this way; `!func` has def and list.
- **#493 Replace across formulas.** `replace=<new>` on #203's search, with a preview: one text swapped in every stored formula and body.
- **#494 Tag-filter blocking.** `block_tags` and `opaque_tags` on tiles, templates and zones (`"not (flying or swimming)"`), read natively against the mover's or viewer's tags. Water that stops non-swimmers needs a condition formula per tile type today.
- **#495 Summed zone grants.** A grant option `combine: highest | sum`: overlapping zones of one definition add their levels ("each fire you stand in adds a level"). Grants take the highest today.
- **#497 Target restrictions from statuses.** Status fields `must_target_source` and `cannot_target_source`, with a tag filter for the actions they cover and an `_unless` expression. Taunt, charm and fear, built on `__source`; the #234 fields restrict by action today, never by target.
- **#498 Confirm list.** A rule naming the commands that need `confirm` (ent remove, map delete, zone del), so a table picks its own safety level.
- **#500 Stepped macros.** `!macro step <name>` runs a macro's next line each call, the pointer saved with the match. A cue list for a scripted encounter: gates open, reinforcements arrive, the bridge falls.
- **#518 Reads of fog memory.** `team_explored(team, x, y)`, `explored_count(team, map=None)` and a host command `!match fog memory clear <team> [map=]` (an undo step). Today `team_sees_cell` answers about sight right now; explored memory is stored per map and drawn by the renderers, and no formula reads it and no command wipes it. The reads go through the map's explored row runs. Uses: "explore 80% of the cave" objectives, a room that springs its trap the first time anyone has seen it, amnesia effects.
- **#519 Manual dice.** `!action hero slash gob1 rolls=17,4` feeds the next `roll()` calls of that command with dice the table rolled by hand. Today `answer=` feeds `choose()` in order; dice always come from the match RNG. Each value replaces one die in the order the body rolls them and is checked against that die's size (a 17 for a d6 is refused); the reply marks them as supplied, and the journal records the command as typed, so a replay reproduces it. A rule `manual_rolls_access` (host default / all) decides who may use it. It also gives scenarios exact dice without seeding.
- **#521 Stamp part of a prefab.** `only=tiles,zones` on `!prefab stamp` and `stamp_prefab`, with the save's four words (units, tiles, zones, corpses). Today `only=` exists on `!prefab save` alone, so a saved fort always arrives with its defenders. An aura whose anchor unit is left out is left out too, with a note, as the save does.
- **#524 Unused definitions.** `!system lint <name> unused` lists what nothing refers to: functions never called, statuses no formula or template applies, tables never rolled, declared tags nothing carries, macros no alias or macro runs. Today lint reports broken formulas and undeclared tags, and dead definitions pile up unnoticed. It reuses the formula-slot scanner behind lint and the rename notes, over the system's libraries, its matches, templates and prefabs. The report is advice; it deletes nothing.
- **#525 What is the match waiting on.** `!match waiting` answers "why is nothing happening?" in one reply. Today `!match info` prints one line, and what holds play up lives in separate commands: an open reaction window and who still owes an answer, pending requests, a pause and its held commands, queued extra turns, schedules and reminders due at the next turn. One section per item present, each through the channel's view (a window's reactors as names the view may see, secret reminders for hosts in a channel without a team view). Players may read it.
- **#527 Seat requests.** `!join <team>` lets a player ask for a seat, approved by a host like any queued command (once #294 exists; only a host assigns seats then). The request goes into the approval queue and expires with it; `!leave` gives a seat up. A rule `open_seats` (off by default) lets players take a free seat without approval, for pickup games.
- **#528 Docstring drift guard.** An import-time check that each formula function's documented call form matches its real parameters. Today `!help function` and Tab completion read the call form from the docstring's first line and nothing ties it to the code, so a changed signature leaves the help wrong. It joins the existing drift guards: parse the first docstring line, compare names and count with `inspect.signature`, fail the build on a mismatch, with an allow-list for functions whose docstring shows several forms.
- **#537 Hints for common formula mistakes.** The errors a new GM hits first explain themselves. In probes `use_action(hero, 'x', 1)` answered "Unknown identifier 'hero'. Did you mean: 'other'?" and `a && b` "Syntax error: invalid syntax". A small table of recognised mistakes with their own hints: an unknown name that is a unit's id ("`hero` is a unit: write `'hero'` in quotes here, or `entity[hero]` to read its vars"); `&&`, `||`, `!x` ("use and, or, not"); `x++` / `x--` (the supported way to add one); a write to `entity[x].x` or `.y` ("move a unit with move_entity"); a mutating function inside `$()` (name it and point to `!eval`). The generic message stays for everything else.
- **#543 `!done` for seated players.** With team seats (#294), a player ends their own side's turn. Once seats exist, `!turn next` names no unit, so the "commands on your own side's units" rule doesn't reach it and ending a turn waits for a host. `!done` is `!turn next`, allowed when the acting unit belongs to the caller's seat and no reaction window is open; a rule switches it off for tables where the host paces the turns.
- **#544 Pending requests survive a restart.** The approval queue is saved with the match. In a probe a player's request showed in `!pending`, and after `!as restart` the reply was "No pending requests." Requests are saved the way held commands under a pause are, with their queue time, so expiry keeps running on the wall clock. On Discord the old Approve / Deny buttons are gone after a restart; the host notice (#503) or `!pending` lists the requests again.
- **#545 Boards survive a restart.** An auto-updating map board keeps updating after the bot restarts. Today `!map autoupdate` boards are runtime state, and after a restart each is a dead message until someone issues the command again. workspace.json keeps each board's channel, message id, map and options; the adapter re-attaches them lazily at that server's first command, and a board whose message was deleted is dropped quietly.
- **#546 Turn notices reach the acting side.** The turn line also appears in the channel of the team whose unit is up; today it prints where `!turn next` was typed. A rule `turn_notice_channels` (typed default / acting_team): the turn-start line is also posted to channels bound with the acting unit's team view, worded for that view, through the delivery path of #442's reaction prompts. No pings, as the adapter keeps it.
- **#547 A scenario from a journal.** `tools/journal_to_scenario.py <export file>` turns a recorded match into a scenario: the commands as typed, an `!as` switch wherever the author changes, the RNG seed, and `??` checks taken from a replay's replies. A bug met in live play leaves a journal (`!match journal export`), and writing the reproducing scenario is manual work today. The session recorder (#381) covers testing in the CLI; this covers what happened on Discord.
- **#550 Disguises that some teams see through.** A disguise can fool one team and be transparent to another. Today it shows to every viewer outside the unit's own team, so once the party identifies the mimic the GM has to drop it for everyone. The disguise dict gains `seen_through_by`, a list of teams that read the real unit, with `see_through(eid, team)` and `!ent identify <eid> <team>` to add one. Every "is this viewer fooled" question goes through one helper (`_effective_disguise`), which gains the test. Pairs with revealed private vars (#342): an Identify skill does both.
- **#553 Private passives.** `private=hosts` or `private=team` on any passive. In a probe a player's `!passive list gob` printed the goblin's `secret_trait` with its hook and formula, and `!ent info gob` listed "Passives: secret_trait", so a boss's hidden trait is readable from its first turn. The flag is saved on the passive; lists, the description's passives section and Tab leave a private passive out for readers who may not see it, through the private vars' reader. It still fires as normal, and its ⚙️ line follows `hook_output_lines` as today.
- **#555 Hides follow a parent's rename.** When a parent system renames a library entry, a child's hide of it is renamed with it. Today a child's hidden inherited entry is stored by name, so after `!system status rename` on the parent the hide keeps the old name and the renamed entry shows through (CLAUDE.md §8, "known limitation"). The rename already walks the inheriting systems to refresh their matches; it also rewrites the name in each one's `removed` list for that library, in one undo step with the rename.
- **#558 Context for `!mod show`.** `target=<eid>`, `attacker=<eid>`, `defender=<eid>` and `other=<eid or JSON>` on `!mod show` (and on `!mod list`, #425), passed to the fold exactly as `apply_mods` passes them. The view then shows what a real call computes, and a record that needs context it wasn't given is listed as "needs target" in place of an error.
- **#559 Shaped object definitions.** A zone definition says what shape its objects have: a 2×2 table, a 1×3 barricade. Today `zone_place(definition, x, y)` makes a one-cell zone; a larger object needs `zone_spawn(definition, cells)` with the cells at every use, or `!zone new` plus cell edits. A definition field `shape`, a list of offsets from the placed cell: `!zone place` and `zone_place` build the whole shape, turned by the `facing=` given (zones have a facing since #257), and refuse a shape leaving the map. Without `shape` a placement is one cell as today.
- **#560 A list of valid targets.** `!action hero slash targets` lists who the action can be used on right now; today a player finds out by trying, each wrong try a refusal. It runs the checks before the body (status immunity, the action's target tag filters, `target_condition`) against every unit the channel's view shows and prints those that pass, with the refusal reason for the rest on request. No dice, no costs, nothing changes. Complements the single-target check (#238) and the area preview (#292).
- **#583 Refusals carry a marker.** A refusal is a kind of reply the engine knows about, whatever its text. Today `_ErrorWatchCtx` decides that a line failed by checking whether the reply starts with ❌ or ❓ Unknown command, so a handler that forgets the emoji silently defeats strict batches, `!simulate` failure counts and the harness (four such replies were found and fixed, scenario 1168). Handlers refuse through one call (`ctx.refuse(text)`, or raising VTTError, which many already do); it adds the ❌ and sets a flag on the context. Strict batches, `!simulate`, the scenario harness and `!why` (#485) read the flag; a check at import or in the regression lists any handler that still sends a hand-written ❌.
- **#585 Replacing a container asks first.** A typed write that would destroy a container's contents says so before doing it. In a probe `!ent set_var hero inventory.potion.amount 2` then `!ent set_var hero inventory.potion 5` replaced the whole potion item with the number 5 and answered only "hero vars.inventory.potion = 5" (CLAUDE.md lists it as a known authoring trap). When `!ent set_var` / `set_vars` would replace a dict holding keys with a plain value (or delete it), the command refuses and names what would be lost ("inventory.potion holds 1 key: amount"), and `confirm` goes ahead. Formulas keep writing freely; this is for typed commands, where the mistake happens.
- **#588 Failures inside a batch or macro name their line.** When one line of several fails, the reply says which. Today a three-line macro whose second line failed printed "Damaged hero by 1. / ❌ Entity 'nobody' not found. / Damaged hero by 1.", and in a forty-line setup macro matching an error to its line by eye is slow. A failed line's reply is prefixed with its position and text: "❌ line 2 (`!ent hp nobody -1`): Entity 'nobody' not found." Successful lines stay as they are. The same for `!batch`, `!foreach` (with the unit it was on) and `!run` (with the file's line number).
- **#589 Arguments for `!run` files.** `!run setup.txt level=3 theme=ice` fills `$level` and `$theme` in the file. Today `!run <file>` takes a file name only, so one setup script on disk can't serve two encounters. The file's lines go through the macro substitution (`_macro_args`: positional, named, `${name:default}`) before they run; a `$name` with no argument given stays as written, as in macros, so `!foreach`'s `$id` keeps working inside a file.
- **#594 One shape grammar.** The shape words of `!map preview` (burst, cone, line, rect, and `from=<eid>` from #275) work wherever a command takes an area. Today each command has its own: `!zone fill lava 4 4 6 5` is a rectangle and nothing else, `!zone add lava rect 4 4 6 5` is refused, `!reveal_fog` uses `at <x> <y> <r>` and `around <eid> <r>`, and `!reveal_fog blue at 5 5` (radius forgotten) answered "coords/radius must be integers". One shared parser for a shape argument, used by `!map preview`, `!zone fill`, `!tile place_area` / `fill` and `!reveal_fog`; the old `!reveal_fog` spellings stay as aliases. Every shape goes through the builders the formulas use, so a previewed cone and a filled cone cover the same cells.
- **#599 Reacting to an action by name.** `reacts_to: "name:slash"` offers the reaction when the action called slash is used. Today `reacts_to` is a tag filter: a dodge written with `reacts_to: slash`, meaning the action's name, let the attack through with no window and `!react` said none was open (`!action info` does say "to actions tagged slash", so the data was read as designed; the mismatch is easy to make). `reacts_to` accepts `name:<action>` tokens beside tags, as status tokens tell a bare name from `tag:<x>`; a bare word matching no action tag anywhere in the match but an action's name gets a ⚠️ at write time suggesting the `name:` form.
- **#601 Hook results in plain words.** A ⚙️ line prints a hook's result the way the rest of the bot prints values. Today stepping a goblin into lava printed "⚙️ zone lava hook on_enter fired for gob → {'hp': 3}", a raw Python dict in a line players read. The result goes through the formatter replies already use: a dict as `hp 3`, a list joined with commas, a unit id as its name marker, None as nothing; the same for passive and status-hook lines.
- **#602 What ticks next.** `!status next <eid>` tells a player what their statuses will do at the coming turn boundaries. Today `!ent info` shows level and duration, and when each status acts is in the definition's `tick_when`, which players read only as raw JSON. A read-only listing, no formula run: per status, when it ticks relative to the unit's turn ("burn ×2: ticks at the end of your turn; 3 left") and whether it skips the turn, read through `status_field` (`tick_when`, `skips_turn`, level, duration; level entries count). Presented statuses under a disguise are used for a fooled viewer.
- **#603 `!help hook <name>`.** A help page per hook: when it fires, on whom, in what order, and which bindings it supplies. Today `!help` covers commands, rules, tags, sizes and functions; what `on_damage_taken` binds (attacker, defender, damage_taken, ...) or that `self` in a var hook is the unit whose turn it is lives in rule descriptions and the source. A table keyed by hook name, shown by `!help hook [name]` and searched by `!help find`; the same table the formula index needs to resolve names (#568, pitfall 5) and the binding lint needs (#427), with a drift guard against the fire sites.
- **#629 Turning a teleported formation.** `rotate=` / `flip=` on `!ent tp group:NAME` and `group_tp`, turning the group's shape and its members' facings the way a prefab stamp turns its contents (prefab.py `Turn`). Left out of #604 (user call).
- **#611 A default stash for transforms.** A transform always leaves a way back. Today `!ent transform gob hero` turned the goblin into a copy of the hero and stored nothing, since the stash path is optional, and `!ent revert gob` then answered "missing arguments": it needs the path, and none exists. A rule `transform_default_stash` names the path used when none is given (default `__forms`, a list so transforms still stack; empty turns it off); `!ent revert <id>` with no path takes the newest entry, and `!ent forms <id>` lists what a unit can revert.
- **#613 Rolling out a partial's edit.** After editing a partial template, one command shows who still has the old version and one updates them. Today `!template refs <unit>` reads one unit and `!template resync <unit>` updates one, and `!template delete sword_basic` went through while a unit still held a sword_basic, with no mention of it.
  - `!template refs all [partial]` lists the units of the channel's match whose copy differs from the library's current version.
  - `!template resync all <partial> [preview]` resyncs them as one undo step, all or nothing, each keeping its own changes as the single-unit form does.
  - `!template remove` names the live holders in loaded matches before it goes (the usedby listing of #370).

- **#617 Sums along a sight line.** `line_sum(a, b, path, map=)` (and `line_max`): adds up a tile or zone data field (`concealment`, `cover`) over the cells between two units or cells, on the walk `has_los` takes, the end cells left out. Stealth formulas need "how much is in the way" (#616); a `for` loop over `cells_in_line` with `tile_get` builds it today, but a visibility formula is an expression and runs per viewer per unit per render, so it needs a native, cell-budgeted read.
  - Open question: for a multi-tile body, the line between body centres, or the best line between any two covered cells (as sight already uses). Rec: centres, cheap and predictable; the best pair when a rule asks for it.
- **#619 Last known positions.** When a unit drops out of a team's view (hidden, undetected, out of fog range), the team keeps a "last seen" marker on its cell for `last_seen_turns` turns (0 = off): the unit's glyph greyed, or a rule glyph, with its name as that team last saw it. A `last_seen(team, eid)` read gives the cell and the turn. Stealth play reads it constantly; built on #6's team markers.
- **#620 Hit from the unseen** (composes today; an example scenario, no engine code). A global `on_damage_taken` passive (self = the unit hit), checked in a probe: `if attacker and not team_sees_entity(entity[self].team, attacker): say_to(entity[self].team, 'Something hits ' + entity[self].name + ' from the ' + direction_to(entity_center(self), entity_center(attacker)) + '!')` prints "Something hits Hero from the up_left!" in the defender's team channel while the attacker stays `someone`. With #6, a short-lived arrow marker on the defender's edge. A creature that decloaks when it attacks (the Umbra Cattus) removes its cloak status in its own `on_action_used` passive; one that stays cloaked doesn't. The scenario documents both, and whether the defender learns a distance band too is up to the formula.
- **#621 Blocked status grants.** A zone whose grant is blocked (immunity, resistance, blocked_by, a tag filter) fires neither on_status_blocked nor the blocked line (#389), since a grant is tried again at every settle and would fire per step. Firing once per unit per entry into the zone (an "immune to the fire zone" line when it steps in) needs a per-unit record of the blocked grants.
- **#623 Template hooks on corpses** (W22, on hold, user). on_template_applied / on_template_removed fire for living units only: a corpse write (`!ent delete_var <corpse>`, `var_move` off a body) fires no hook, and a hook firing there couldn't recalculate a corpse's stats (formulas reach a corpse only through `corpse_var` / `corpse_var_set` / `corpse_var_del`; `apply_mods` refuses a corpse id). An `on_revive` recalculation covers armor taken off a corpse meanwhile.
- **#636 Time value helpers** (W35, user request). A GM's clock parses `8h` and formats `Day 1 08:30` through `!func`s, and text can't be sliced. Proposed: a rule `time_units` (dict, default `{"d": 1440, "h": 60, "m": 1}`, a child system replaces it whole; `units=` per call), `split_units(n)` (`{'d': 1, 'h': 8, 'm': 30}`), `format_duration(n)` (`'1d 8h 30m'`, `0m` for zero), `parse_duration(text)` (a bare number is base units, an unknown suffix refused naming the known ones), all read-only with the table's size capped; `slice` takes text. Open: the rule's name and default (rec: as above); negative values (rec: formatted with a leading `-`, refused by the parser).
- **#643 `move_step` kinds and `can_step`** (W44, proposal, 4e fit check). `move_step` always walks: a push along a chosen path binds `move_kind` walk, checks `block_walk` and turns the unit each step, and testing a step fires its hooks. Proposed: `move_step(eid, dir, kind='walk')` with walk / push / pull / a new `slide` (a forced kind checks `block_push` and keeps the unit's facing, as push and pull do since L115), and a read-only `can_step(eid, dir, kind='walk')` judging the whole swept footprint without hooks. Open: the kinds (rec: those four); the block rule a slide checks (rec: `block_push`); `can_step` as its own ARG_SAFE function (rec: yes); "each square farther away" (rec: the GM's).
- **#650 Naming an action by its container** (W50, proposal). With every card a copy of its own, two copies in hand share an action name, and a copy is named only by its full path (`held.c1.actions.slash`). Proposed: `!action <eid> <word>` tries a full path, an action name, then a container path (`held.c1`), then a container's own key (`c1`), each when exactly one action sits directly in it; a key several containers hold gives the path menu, which prints the short form beside each path; `!action info` and `use_action` share the resolver. Open: precedence when a container key equals an action name (rec: the action name).
- **#651 Zero-die pools and `$()` inside a word** (W51, proposal, VtM fit check). A die count of 0 is refused (a V5 pool with Hunger at or above it), and a `$()` inside a dice word is refused. Proposed: `0dN` rolls nothing (`roll_dice` an empty list, a group adds 0, the line shows `0d10>=6 [] → 0 successes`); every `$()` in an argument is evaluated and its text put in its place (`$(pool)d10>=6f1`). Open: a `$()` result with spaces inside a word (rec: refused, naming the word); `0dN` as 0 in every group form, keep and explode included (rec: yes).
- **#652 Defaults on `zone_get`, `tile_get` and `status_get`** (W52, proposal), as `var_get`, `team_get`, `match_var_get`, `map_var_get` and `corpse_var` take. A path the reader can't see answers the default too. Open: whether the default answers a missing zone, cell data or status too (rec: a missing path or status; a missing zone stays refused).
- **#653 Group extra turns** (user question, at L122). Under team turns an extra turn goes to one unit (`grant_turn(<unit>)`) or to a whole team (`grant_turn('team:<t>')`); nothing gives one extra turn to a chosen handful of units that then act like a side for its length (in any order, any of them moving). The engine has the piece: an extra side turn already starts a side from an explicit unit list (`Match._start_side(units=, extra=True)`).
  - Proposed: `grant_turn(['a', 'b'])`, `grant_turn('group:<name>')` (the group's members when it starts), `!turn grant a,b` / `!turn grant group:<name>` queue ONE extra turn the listed units share: an extra side turn whose units are those (a queue entry `units:<a>,<b>` or `group:<name>`), run under the extra-turn rules (`extra_turn_passives`, `extra_turn_status_ticks`, `extra_turn_schedules`), interrupting the side under way as extra turns do; `!turn` and the forecast list it as "an extra turn for A, B"; done marks and side_auto_end end it once every unit of it is done; `current_id()` None and `this` refused while it runs, as in a side turn.
  - Settled (user): 1. unit and ATB turn modes get it too, run as a side for its length (`current_id()` None, `this` refused while it runs; a passive reading `this` fails there, so a system using group grants in unit mode writes its turn passives for it); 3. on_side_start / on_side_end don't fire for a group turn by default: a rule switches them on, and a passive's own setting (as `extra_turns=` does for on_turn_*) wins over the rule.
  - Settled (user): 2 and 5, a group turn always holds one team (mixed groups never: too many edge cases), so `current_team()` / `side_team` answer that team. A grant naming units of several teams is SPLIT into one group turn per team, queued in the order of each team's earliest unit in the grant: `red1, blue1, red2` queues red (red1, red2), then blue (blue1). Each teamless unit takes its own single extra turn at its place in that order (team mode makes it its own side). Separate grants stay separate entries in the queue (`red1`, then `blue1`, then `red2` as three grants run in that order).
  - Settled (user): 4. a listed unit dead or gone when the group turn starts is left out (as a single extra turn is lost); with none left the turn is skipped with a line. Every open question answered: ready to build.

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
  - Elevation (#37) is separate: that one is terrain height.
- **#141 User-defined commands.** `!cmd def <name> <usage> <body>` registers a command with named arguments, an access level and help text that runs an action or macro body. Players type `!attack goblin`, and the usage string feeds the stray-word check and Tab completion.
- **#144 Phase-based rounds.** A `round_phases` list (e.g. move, then act). `!turn next` cycles every unit through phase 1 before phase 2, with phase hooks.
- **#146 "What changed" view.** `!map changes` marks the units and cells that changed since the start of the current turn (or since you last looked), for players catching up on Discord.
- **#147 Image-map labels.** Optional HP bars, name labels and a row of status icons on sprites, each toggled by a rule.
- **#148 Live combat log channel.** Event-log lines posted as they happen to a channel bound as `log`, filtered by that channel's POV.
- **#150 Stacks that tick on their own** (user, after the status bundle: on the list, out of that bundle's scope). Each application of a status is its own stack with its own level, duration, data and `__source`, and the status's tick runs once per stack (`stack_id` / `stack_level` bound): an archer's bleed deals its 2 a turn and credits the archer, a knight's deals its 5 and credits the knight, each ending on its own timer, with `if_source_lost` and source-clock ticks (#310) per stack. Neither `layered` (the highest level acts, one data dict and one source) nor `layered_sum` (#625, shipped: one tick at the summed level) can do this; today it is a data list in the instance plus a per-entry loop in the tick, with kill credit routed by hand.
  - Also parked (user: skip for now): counting same-level stacks apart ("at 3 stacks of chill, freeze") and `max_stacks` with an overflow rule (replace the oldest / shortest, refuse).
  - Design notes carried from the first sketch: one instance per name holding a stack list, the instance's level and duration engine-kept; a counter inside a per-stack tick changes that stack only; a stack at 0 drops and the last removes the status (`expired`); hooks stay status-level with `stack_id` / `stack_event` bound; resistance per application, dispel removes all, transfer moves all, a grant owns one stack; `status_stacks(eid, name)`, `stack=<id>` on the status reads and writes, a `{stacks}` placeholder.
- **#151 Named selectors.** `!selector def enemies "team!=red hp>0"`, usable as `!foreach @enemies ; ...` and as `select('enemies')` in formulas.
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
- **#192 Optional var schemas.** A system can declare types and bounds (`mana: int, min 0`) and refuse writes of the wrong type. Today a string stored where a number belongs fails later and quietly inside a formula.
- **#193 Partial references in statuses and passives** (§8; you said "discuss after partial templates shipped"). Today only var subtrees can reference partials; statuses and passives stay owned by the template.
- **#194 Formula-aware Tab completion.** Inside a quoted formula (`!eval "...`, passive bodies, `!func def`) it completes function names, `entity[` ids and var paths.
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
- **#344 Status-held team change.** A status field `team_while`: the bearer counts as that team while it holds the status and returns on removal, the newest winning when two overlap. Charm and possession appear in all three of the group's combat systems; hooks that stash and restore the team by hand break on overlap.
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
- **#418 Slim CLAUDE.md.** Move §7's subsystem reference into `docs/reference/<subsystem>.md`, read when a task touches that subsystem, and keep philosophy, process, the map and the bug classes in CLAUDE.md. Every session reads its 4,471 lines before the first edit.
- **#443 Preview a system edit.** `preview` on `!system set` and the library editors: per match, what the edit would change (renamed vars, re-sorted orders, size sweeps, capped statuses). `!dry` refuses server-wide edits, and a system edit reaches every match at once.
- **#444 Pin a match's rules.** `!match pin system`: the match keeps a copy of its system chain and stops following live edits until `unpin`, the rule twin of `template_pinning`. A fight in progress stays as it began while the admin edits the system for the next one.
- **#445 Part actions on the body.** A body's `!action list` includes its living parts' actions (`via tail`), runnable through the body with `source` bound to the part; a destroyed part's actions drop out. Today the player has to know and type the part's id.
- **#446 Directional auras.** `shape=cone|front|rear arc=<deg>` and an offset on `!zone anchor`, re-stamped on moves and facing changes. A shield wall's front arc, a lighthouse beam, a guard's watched cone; an aura is a radius today.
- **#448 Player-facing lines audit.** Move the engine-worded lines that remain into format rules: turn skipped, turn passes, reaction window options, block refusals, move replies. Follows "when in doubt, gamerule".
- **#449 Persona lines on Discord.** With a rule on, `say()` lines about a unit post under the unit's display name and sprite through a channel webhook. For tables that roleplay in the same channel; it can serve as a built-in stand-in for Tupperbox.
- **#450 Compressed history and journal files.** Undo snapshots and journal segments written gzipped (JSON shrinks roughly tenfold). The storage layer writes plain JSON, and undo history is the largest share of a server's quota.
- **#478 Observer passives.** A unit's own passive with `watch=allies|enemies|any [within=<r>]` fires when the hook happens to another unit, with `self` the owner and `subject` that unit. "When an ally dies I gain rage" then lives in the unit; today a team or global passive has to find the holders. Indexed per hook name, so units without one cost nothing.
- **#479 Aura occlusion.** An option on anchored zones: the aura covers only the cells its anchor has a clear line to, so a bless aura or a torch stops at walls. Auras are stamped by radius alone today; #107 covers the burst builders.
- **#480 Simulate under other rules.** `rules=<rule>:<value>,...` on `!simulate` and `!dry` runs under temporary rule values, so a rule choice is compared by outcome before anyone edits the system.
- **#481 Personal aliases for commands.** `!my alias <name> <command ...>` per user, resolved before the gate and still gated. With the `me` token (#400) a player types `!slash gob1` on a phone instead of the full `!action`.
- **#482 RNG commitments.** `!match rng commit` publishes a hash of the seed, and `reveal` at the end lets players check through the journal replay that every roll came from it. For duels between the user's groups, where the host is also a player.
- **#501 Roster views.** Today `!list [full] [as=<team>]` (`_list_cmd_impl`) prints every visible unit in turn order through one format, `entity_line_format` (`_entity_line`); a multi-map match groups through `_roster_groups`. One format has to serve combat, inventory and initiative reading at once.
  - Surface: rule `roster_views` (view name → line format, a MERGE rule so a child system adds views to its parent's); `!list view=<name> [sort=<var path>[:desc]]`, the same two options on `!state`; rule `roster_default_view` (empty = `entity_line_format`).
  - Behaviour: a view's format takes every entity_line_format placeholder and passes the same validation (`_FORMAT_RULE_CHECKS`). `sort=` is a stable sort inside each group (map and team headings kept); a unit without a number at the path goes last; without `sort=` the order stays the turn order. The → marker, the part and mount suffixes and the Dead: section stay. Sorting reads through the command's VAR_READER, so a private var counts as missing for a reader who may not read it and the order reveals nothing. An unknown view is refused with the list of views.
  - Where: `_list_cmd_impl`, `_entity_line` (a format argument), `_roster_groups`, the `!state` handler, completion.py (a view slot).
  - Scenarios: a view changes the columns; `sort=hp:desc` with one unit lacking the var; a team-view channel sorting by a private var (order unchanged for hidden values); a two-map match keeps its headings; a 2×2 unit with a located part keeps its suffix.
  - Open question: whether a view may carry its own corpse line (`{line: ..., corpse: ...}`) or corpses always use `corpse_line_format`; the plain string form first is the recommendation.
- **#502 `in=<zone>` on spawns.** Today `!template spawn <name> <x> <y> [near=] [count=] [map=]`; count goes through `_spawn_many` (the free cells nearest (x, y), all or nothing). A random spot in a zone works for one unit through `$(random_free_cell(...))` and has no form for several distinct spots.
  - Surface: `!template spawn <name> in=<zone> [count=<n>] [fit=body|anchor]`, x and y left out.
  - Behaviour: each copy takes a random free cell where its whole body fits, drawn from `m.formula_rng()` (the journal's RNG positions cover it). `fit=body` (default): every body cell inside the zone; `fit=anchor`: the anchor inside and the body on the map. The zone's own map is the spawn map; a `map=` naming another is refused; an aura counts as a zone. All or nothing, worded like `_spawn_many`: "Only 1 of 3 ogre fit in zone north_gate; spawned none".
  - Where: the spawn branch of `!template`, `_spawn_many` (a cell-picker argument), `formula._random_free_cell` for the shared fit logic, the `annotate_sub("template", "spawn")` usage.
  - Scenarios: five 1×1 units in a 3×3 zone on five distinct cells inside it; a 2×2 body with count=2 in a 3×3 zone refused whole; `fit=anchor` lets the body overhang; a zone on another map than `map=`; a fixed `random_seed` gives the same cells twice.
  - Open question: a formula twin `summon_template_in(name, zone, count=1)`, recommended in the same PR for command-vs-formula parity.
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
- **#530 Question windows.** A body asks other units' players a question and waits: `ask_units(prompt, units, options)`. Today `choose()` asks only the player who ran the action, and reaction windows, the one place other players answer, are tied to reactions. The exchange stack that runs reaction windows gets a second window kind: the body stops at the call, each named unit's player answers with `!answer <eid> <option>`, the picks stay hidden from other teams until all are in (or the window expires with a default), and the body resumes with a dict of unit → answer, following the react-point machinery (the step re-runs from its start with the recorded answers). Uses: "each target drops prone or takes the damage", sealed bids, a defender choosing which part takes the hit. Open question: the default when a window expires (the first option, a named `default=`, or failing the action); a required `default=` is recommended.
- **#531 Rectangular bodies that turn.** A 3×1 cart facing right becomes 1×3 when it faces up. Today a footprint is fixed vars; in a probe a 3×1 unit faced up and kept its 3×1 body, and only a prefab stamp's rotation swaps width and height. A per-unit var `__turns_with_facing` and a rule for the default (off): a facing change between a horizontal and a vertical direction swaps the two footprint vars through the normal fit check, pivoting on a rule-chosen cell (anchor or centre); a turn that doesn't fit is refused naming the blocking cell. Located parts keep their offsets rotated, riders and auras re-stamp. The rectangle-only slice of #39. Open question: the pivot; the centre is recommended, which keeps a long body in place.
- **#564 Deep undo through the journal.** `!undo journal <n>` rewinds further back than the snapshots reach. Today command autosaves cover the last 10 turns (at most 500 commands); the journal usually holds far more, and the only use of it is an administrator replaying an exported file into a new match. The command rebuilds the state at journal entry n by replaying the current segment from its start up to that entry (the machinery `!match replay` has) and puts it in place as a restore does (rules from the system, bindings per `undo_channel_bindings_mode`, the queue carried). It asks for `confirm` with the entry's command and round, and snapshots the present first so the rewind itself can be undone. A divergence during the rebuild stops it and changes nothing.
- **#566 Unit identity beyond ids.** Every unit gets a hidden permanent uid, and the engine's own links check it. Today an id is the only identity, so a link by id latches onto whoever holds the id later (§8: a suspended aura resumes around a different unit reusing its old anchor's id). The uid comes from a saved match counter (so replays agree), stays with the corpse and the revived unit, and is fresh for a clone, a copy or a new unit under a reused id. Aura anchors, status `__source`, queued extra turns, schedules and reaction records store the uid beside the id and treat a mismatch as "that unit is gone"; `uid(eid)` reads it for GM data wanting the same guarantee. The foundation #209's tracked references need.
- **#567 Team vision kept between commands.** A team's sight set survives from one command to the next and is updated by what changed. Today vision is memoised for one render pass, so every board refresh after every command recomputes each viewing team's sight (§8 lists "vision caching beyond one render" under later). The unit index already announces every move, footprint change and removal to listeners; a per-team cache listens, and also drops on opacity changes (tile, zone and void edits) and fog rule changes. `FCS_SPATIAL_CHECK=1` compares every cached answer with a fresh computation, as for the other caches. Worth building only after measuring: first time a board refresh on a large fogged map with the benchmark suite (#347).
- **#614 What happens when.** `!match upcoming` lists the scheduled future in one place. Today the pieces live in separate commands (`!schedule list`, `!remind list`, the extra-turn queue in `!turn`), and temporary fog reveals have no listing at all. One timeline ordered by due turn or round: schedules, reminders, queued extra turns, reveals that expire, and zone and tile lifetimes once #117 exists, each line saying what and when ("round 4: sched_1", "in 2 turns: reminder 1"). Hosts see everything in a channel without a team view; players see the public reminders and their own team's reveals. The future-facing companion of `!match waiting` (#525).
- **#615 Maps from formulas.** `map_create(name, w, h)`, `map_create(name, prefab=...)` and `map_delete(name)`. Today the formula list has map reads (`maps`, `map_of`, `map_carrier`, `inner_maps`, `outer_map`) and map vars but no way to make or remove a map, so an action can move a unit to another map only if it already exists. The functions call what `!map new`, `!map new from=<prefab>` and `!map delete` call, with the same checks (`match_cell_limit`, name rules, `map_delete_mode`, the prefab's system test), and return the map's name, minted on a clash as zone names are. With the `__delete_when_empty` map var this gives instanced interiors: stepping through a portal creates the pocket room from a prefab, moves the party in, and the room disappears when the last unit leaves. Journal replays stay exact because a prefab read is already recorded with its command. W31 (user decisions): `map_create(name, w, h)` and `map_create(name, prefab=..., rotate=, flip=, team=)` and `map_delete(name)`, mutating, returning the (minted) name; `map` then comes off `action_cmd_allowlist` uses. In place of a per-command cap, a rule `max_maps_per_match` (default 100, owner ceiling) refuses `!map new`, `!map copy`, `map_create`, template spawns and prefab stamps past it (a spawn counts every map it would add first; a lowered limit keeps existing maps). Every cap's refusal names its rule. `map_nesting_depth` becomes a server rule (`!system set`, default 5, owner ceiling, today's 32 the starting ceiling) read by attach, moves and template saves / spawns.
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
- **#632 Turn reset between battles** (W29, user request, overworld fit check). Nothing clears the turn state when a battle ends: the next battle inherits the round, `round_acted`, the extra-turn queue, the side state and the pointer, and under `actions_need_own_turn` shopping and talking between battles wait for a turn nobody runs (only a match that has never had a turn lets every unit act).
  - Proposed: `!turn reset [quiet]` (host; an undo step; journaled) and `reset_turns()` (mutating) end the turn under way (its turn-end effects unless `quiet`), clear `round_acted`, extra turns and the side state, re-sort the order fully, and set a serialized `turns_idle`: every unit may act, `current_entity_id()` is None, `!turn` says no turn is under way; the next `!turn next` clears it and opens a new round. A `turns_reset` event goes out on the bus. `turns_elapsed` keeps counting.
  - Open: the round number after a reset (rec: it keeps counting; a "battle round 1" on screen is a match var); ATB bars (rec: left to a `turns_reset` handler); a reset while a reaction window is open (rec: refused, naming the window).
- **#633 Choice menus and action buttons on Discord** (W30, user request; the first slice of #42). A `choose()` without an answer refuses on Discord asking for `answer=` tokens, so a two-level dialogue is `!action hero talk elder "answer=the cave" answer=yes`.
  - Proposed: on a `needs_choice` refusal the adapter posts the prompt with a select menu of the options and `cancel`; a pick re-runs the original command with the answers so far plus the new one as a new top-level command (gate, lock, undo, journal), as `_SuggestView` runs its correction. A runtime map holds the pending command (a `custom_id` holds 100 characters). The author or a host picks; others get an ephemeral refusal. Past 25 options the menu pages; `choose_number` gets a modal checked against its bounds; a late pick runs against the board as it is then. `!action list <eid>` gets a button per usable action whose target is `none`.
  - Open: how long a menu lives (rec: `pending_request_expiry_seconds`); who sees it (rec: public, ephemeral when the action marks itself private).
- **#634 Bindings that follow their team** (W33, user request). A channel bound to a team's view stays on the old match after `transfer_entity` moves the team into another, until a host rebinds it.
  - Proposed: opt in per binding (`!match bind pov=party follow=team`) or by a rule `binding_follows_team`. After each top-level command, a following binding whose team has no living unit left in its match, and units in exactly one other match of the server, moves to that match with the same view, with one line in the channel; its autoupdate board moves too. The destination's `!match link` counts as its hosts' consent. Undo leaves the binding where it is; the next command's check moves it again.
  - Open: opting in per binding or by rule (rec: both); a team split across two matches (rec: the binding stays, the host decides). #182's match threads are the other route.
- **#635 Units outside the turn order** (W34, user request). A unit leaves the order only by dying or being removed; a `skips_turn` status keeps it in with a skip line, on_turn_skipped and turn ticks every round, too noisy for overworld NPCs or a party's members travelling as one token.
  - Proposed: a status field `outside_turn_order` (read through `status_field`, only while the status is active, whatever holds it): `_sorted_turn_ids` leaves the unit out as it leaves out a unit without initiative; the initiative var stays, so losing the status puts it back. No skip line, hook or tick; ATB's bar stands still. Gaining it while holding the turn works as a removal (`turn_vacated`); under team turns the unit leaves `side_units`; losing it joins as a new unit joins (`_side_joiners` under team turns). A rider outside the order still acts on its vehicle's turn. `!turn why` names the status. Composition: a `wandering` status applied by the party token's mount passives.
  - Open: the name (rec: `outside_turn_order`); whether such a unit may act under `actions_need_own_turn` (rec: as a unit without initiative today, and freely while #632's idle state holds); whether `!turn` names the units outside the order (rec: one line naming those the view sees).
- **#637 Pass and stop conditions** (W36, user request, 5e fit check). Who may pass through a unit is fixed per verb (a multi-step `!ent move` crosses every unit, a step-by-step walk and a push cross none), no formula reads the unit in the way, and terrain conditions judge crossed and final cells alike.
  - Proposed: two questions per covered cell, pass (may the mover cross it) and stop (may its final footprint cover it). Rules `unit_pass_condition` / `unit_stop_condition` (self = the mover, `other` = the occupant, the block conditions' bindings plus `move_kind`), defaults pass `True`, stop `False` (today's multi-step move), occupant overrides `__pass` / `__stop`. `__cell_stackable` becomes `__pass` + `__stop` plus a rule term. Terrain and corpses: `stop_block` data beside `block`, rules `tile_stop_condition` / `zone_stop_condition` / `corpse_stop_condition` (a chasm a jumper crosses). `move_step` judges each step as a stop; `move_path(eid, dirs)` walks a path in one call; reads `can_pass` / `can_stop`; `!map cell ... for=` names which condition refuses which question; #16 and #139 build on the same two questions. One evaluation per (mover, occupant) pair per move, cached.
  - Examples: 5e `is_same_team(self, other) or abs(size_rank difference) >= 2`; flyers over grounded units; enemies solid, allies passable; knockback through a swarm.
  - Open: 1. the split for terrain and corpses too (rec: yes, one model); 2. defaults (rec: today's); 3. `__cell_stackable` (rec: replaced); 4. overrides on the occupant only or the mover too (rec: occupant); 5. the `block_*` toggles (rec: folded into `move_kind` in a follow-up); 6. pushes and pulls judged by the same conditions (rec: yes); 7. a condition that fails to evaluate (rec: reads as its default, named by `!map cell ... for=`).
- **#638 Corner-to-corner lines** (W37, user request). Every line the engine walks joins two cell centres; cover and sight traced corner to corners (5e DMG, 4e, Pathfinder) need a hand-written routine.
  - Proposed (read-only helpers beside the centre-line ones): `segment_cells(x1, y1, x2, y2)` (points in cell units, halves are corners; clipped, charged, loopable), `cell_corners(x, y)`, `body_corners(eid)`, `corner_lines(a, b)` (the 16 segments), `corner_blocked(a, b, field=None, units=False)` (0 to 4 lines blocked from the best corner of a's space to the best square of b: 5e reads 0 none, 1-2 half, 3 three-quarters, 4 total), `has_los_corners(a, b, need='any')`.
  - Open: 1. a segment along an edge or through a lattice point (rec: per `los_corner_mode`); 2. multi-tile bodies (rec: every corner of the attacker's space, the best square of the target's); 3. what `corner_blocked` counts by default (rec: opaque cells; `field=` / `units=` add more); 4. the names; 5. a corner mode for the sight rules themselves (rec: later).
- **#639 Cone shapes** (W39, user: go ahead; L114). A cone is a pie slice from a cell centre with a round euclidean end; 5e's triangle needs a flat end and an origin on the caster's edge, and a multi-tile caster's cone from `aoe_origin` sits half a square off its body. (Shipped: L113, unrounded bearings; L114, the body standing on the origin cell left out of every cone, `include_origin=True` listing it.)
  - Proposed: one builder whose options `cells_in_cone`, `entities_in_cone`, `!map preview cone` and `!reveal_fog cone` share (and #594's grammar): `end` round (today) or flat (along the centreline at most `length`, across at most that times tan(half angle)); `from=<eid>` (`caster=` in formulas, `from` being a keyword) starts at the point where the centreline from the body's centre leaves the body and leaves the body out; `metric=` for round ends; rules `cone_end`, `cone_half_angle` (today 45), `cone_origin` (cell / edge). Against the exact half-covered rule over 14,675 squares the centre test differs by at most a corner square; #647 adds exact shares.
  - Open: 1. defaults as rules (rec: the three rules plus per-call keywords); 2. fractional origins between cells (rec: halves only); 3. coverage (settled by #647: the centre test stays the default); 4. a 5-10-5 metric (rec: shared, #641); 5. leaving the caster out of bursts and lines too (rec: cones only; Fireball covers its caster); 6. `end`'s default (rec: `round`).
- **#640 Typed modifier stacking** (W41, user design, settled; replaces #517's `stack_group` field). The fold sums every record (+2 where PF2e's typed bonuses give +1), and `list_mods` returns six fixed fields, so a GM's own fold can't read a record's `type`.
  - Settled: `list_mods` passes through every field a stored record holds (the known ones resolved, `value` as a number) plus its `key`. A rule `modifier_stack_groups` (in MERGE_RULES, merged by entry) maps a group name to `{tags, not_tags, pick}`; a record joins a group when its tags match the group's filter; records in no group fold as today. `pick` is `highest` / `lowest` (judged by the result: each candidate folded with the base and the ungrouped records only, so an add and an inc% compare by what they do) or an expression returning one of them (self = the owner, the call's roles bound). A record in two groups: groups pick in the rule's order, and a record one leaves out is gone for the next. No per-record group field; groups are defined in the rule alone. `!mod show` lists the records each group left out ("left out: group `enhancement`, highest").
  - Examples: 4e one group per bonus type, `highest`; PF2e a bonus tag keeping the highest and a penalty tag keeping the lowest per type.
- **#641 5-10-5 measuring and areas from an intersection** (W42, proposal, PF2e fit check). No metric counts diagonals 5-10-5 and bursts centre on a cell, so PF2e's distances, bursts (4, 12, 24, 44 squares), emanations and cones are `!func` loops.
  - Proposed: a metric `alternating` (max + min // 2 between nearest cells) wherever a metric is accepted, and a rule `default_distance_metric`; bursts and cones from a grid corner (half-cell coordinates, shared with #639); #16's diagonal-cost rule with an `alternating` mode.
  - Open: 1. the name (rec: `alternating`, alias `5-10-5`); 2. the diagonal count for movement (rec: a rule, default per move); 3. a corner origin (rec: half-cell coordinates); 4. reach's 10-ft exception (rec: left to the GM).
- **#642 Ending a move part way** (W43, proposal, Lancer fit check). No hook or rule can end a move part way: engagement and zones of control stop only a walk action that checks after each `move_step`, and `!ent move` walks the whole path.
  - Proposed: a rule `move_stop_condition` (expression, read after each step of every path move; self = the mover, `from_x` / `from_y`, `to_x` / `to_y`, `step`, `move_kind` bound; per-unit `__move_stop_condition`) and `stop_move(reason='')` for step and enter hooks (a snare tile). True ends the move on the cell just entered, where the stop and moved hooks fire; the reply says where it stopped. One check per step for the whole body; riders and segments stop with the mover.
  - Open: 1. a rule, a function or both (rec: both); 2. which moves read it (rec: every verb with a path, `move_kind` bound; tp and swap none); 3. when (rec: after each step, before #263's next-step window); 4. the reply (rec: `; stopped (<reason>)`); 5. a stop on a cell the mover may only cross (rec: back to the last cell it may end on); 6. #341's `sighting_stops_movement` (rec: folded in).
- **#644 Zone lifetimes on the owner's clock** (W45, user request). Zones count `expires_in` at the match's `lifetime_when`, so "until the end of your next turn" takes an owner hook per zone where a status has `source_turn_end` (#310).
  - Proposed: a zone data field `expires_when` (definitions copy it) taking the rule's words plus `owner_turn_start` / `owner_turn_end`; empty reads `lifetime_when`. A zone whose owner is unset or not in play (a dead owner's corpse under `zone_owner_lost keep` included) counts at `lifetime_when`.
  - Open: 1. the name (rec: `expires_when`); 2. tiles (rec: the same field with the rule's words); 3. a lost owner (rec: the rule's clock; `zone_owner_lost delete` removes such zones).
- **#645 One-at-a-time activation** (W46, proposal, Descent fit check). Team turns let a side's units act interleaved; Descent's heroes and monsters each finish before the next starts, composed today with a match var checked in every action's condition.
  - Proposed: a rule `side_activation` `free` (today) / `one_at_a_time`: the first action a unit of the acting side uses makes it the side's active unit; the others' typed actions are refused (`action_activation_message_format`) until it is done (a done mark, or meeting `unit_done_condition`). `active_unit()` and a `!turn` mark name it; `usable_actions` leaves the others' actions out. #631's alternating activation is this plus passing to the next side when the active unit is done.
  - Open: reactions don't start an activation (rec); meeting `unit_done_condition` releases the side as a done mark does (rec: yes).
- **#646 Zone name clashes** (W47, from the user's question on carried maps; none of the four ways approved yet, to discuss before building). Zone names are unique across a match, so every second copy is numbered (`gate2`, `hatch_deck2`, `cloud2`); `stamp_prefab` doesn't return the zones it made and `zone_names` takes no `owner=`, so formulas find most zones by a name another copy may hold. (`zone_names(map=)` working on one map shipped with L119.)
  - Ways: 1. zones on rebuilt carried maps take the carrier's prefix (with #509: `galleon2_helm`); 2. filters on the listings: `zone_names(tag=, definition=, map=, owner=)`, `owner=` on `zones_with_tag`, `zones_at`, `entity_zones`; 3. stamps under the caller's names: `stamp_prefab(..., prefix=)` / `!prefab stamp ... prefix=` naming each zone `<p>_<saved name>`, refused whole on a clash; 4. local names: each zone keeps the name it was saved or created under, and zone functions given `map=` resolve it on that map first.
  - Open: which ways (rec: 1-3; 4 only if formulas should never build a zone name); whether `zone_place` / `zone_spawn` with `owner=` name the zone after its owner (rec: no).
- **#647 Area coverage shares** (W48, user request, settled; needs #639). Area builders keep or drop whole cells, so a quarter-covered square takes a cone's full effect or none.
  - Settled: `cover=` on `cells_in_burst` / `cone` / `rect` / `line` returns `[cell, share]` pairs in the plain list's order, and `[eid, share]` on `entities_in_area` / `cone` / `rect`; the unit is the rule `area_cover_unit` (`percent` default, `fraction`), `cover='percent'|'fraction'` per call, `cover=True` the rule's. A multi-tile unit's share per rule `area_cover_body` / `cover_body=`: `body` (covered share of its area), `max` (its most covered cell), `sum` (shares added, past 100); region parts their region, located parts and segments their cell, glued parts and hidden riders skipped. `min_cover=` (in the call's unit; `'any'` for Savage Worlds templates) filters the plain lists; without it the centre test stays. Bursts with `cover=` are euclidean discs; cones take #639's options; rects exact; lines gain `width=` (plain lines too, the walk the default without it). Exact clipping per square, shares rounded to 2 decimals of a percent; read-only. `!map preview ... cover` shows tenths digits in text and opacity by share in images (renderer parity pass).
- **#649 Deaths at the end of an action** (W49, proposal, card combat fit check). Each packet settles its target's death at once, so two minions striking each other need a `death_condition` switch and a kill loop that loses the kill credit, and a spell's last words run mid-spell.
  - Proposed: a scope that holds every death check until it ends, keeping each packet's credit, then settles the held deaths in the order the units reached 0 (a unit healed above 0 meanwhile lives). Shapes: 1. an action field `deaths: end` (every death the body causes waits for the body's end, before the used-action line); 2. `deal_damage(..., hold=True)` (holds that packet's target to the end of the top-level body, or the command).
  - Open: which shape (rec: 1, with 2 for bodies holding only some blows); whether a unit held at 0 hp still deals damage and can be targeted inside the scope (rec: yes).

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
- **#37 Elevation.** Per-cell height, high-ground LOS, `height_diff`, and a link to #16's `move_cost`.
- **#38 Light and darkness.** Light sources with radii, per-cell light levels, darkvision; fog and visibility read them.
  - Today (W40, 5e fit check): fog is the viewer's radius, so a dark cell in range reads as seen and empty (`!map cell` answers "Nothing here." on a hidden goblin), a radius can't show lit cells far away and dark ones near, and light as an anchored zone passes walls.
  - Notes (user: add to this entry): light sources on units, tiles and zones (and templates / definitions) carry a radius per level (a torch: bright 4, dim 8), spreading by the sight walk so opaque cells stop it; ambient light per map (a map var) and on zones. An ordered list of level names (5e: dark, dim, bright); a cell takes the brightest light reaching it. Darkness sources as negative light with a strength (Daylight against Darkness by spell level). Senses per unit (darkvision one level brighter within range, blindsight, tremorsense, Devil's Sight, truesight): the engine supplies the light level, whether a viewer perceives it is data plus one formula rule (viewer, cell, level, distance) defaulting to today's radius. A lit cell is seen at any distance a line reaches (clipped, charged to `sight_check_limit`); a dark one only within a sense's range. Readers: fog and its memory, `can_see` / `team_sees_*` / `visible_entities`, the visibility conditions (a `light` binding), `!map cell` ("too dark to see"), `!map ent_sight`, `!find`, the POV filters. Functions `light_at`, `light_sources_at`, `perceives(eid, x, y)`. Dim cells shaded, dark cells in range drawn with their own glyph / sprite in both renderers. A light map per map, cached and rebuilt when a light carrier moves or a tile's opacity or light changes. Advantage, Perception, hiding and day / night cycles stay the GM's.
  - Open: 1. light levels (rec: a rule naming an ordered list, default dark / dim / bright); 2. senses (rec: a `senses` var plus the rule); 3. `self` when light meets an opacity condition (rec: the source unit, none for a tile or zone); 4. light against darkness (rec: by strength, ties to darkness); 5. a dark cell's look (rec: its own `dark_glyph` / `dark_sprite`); 6. ambient light (rec: map var and zones, the zone winning on its cells).
- **#39 Arbitrary and rotating footprints.** L-shaped and other non-rectangular bodies, and bodies that rotate with facing.
- **#42 Discord interactive layer.** Select menus for `choose()`, action buttons, slash commands, turn pings and timers. The first two have their own entry, #633 (W30).
- **#43 History replay.** Stepping through snapshots on a board, or an animated GIF of a session.
- **#158 Campaign roster.** Characters stored at the server level, checked into a match and back out with their state (hp, inventory, XP vars). One roster serves a whole campaign of matches; it builds on the template library.
  - From the combat systems:
    - Levels and rebirth: a character keeps its gear and perks while its race template changes (NCS: "you can switch your race with rebirth"), with #251 recomputing the stats.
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
- **#509 Prefabs and templates carry inner maps** (medium to large). Today `capture_prefab` leaves a map carrier out with a ⚠️, so a ship with decks is rebuilt by hand in every match. The corpse of a wrecked map vehicle already stores a map inside a record (`maps`, re-attached by a revive, §7.8), which is the shape to reuse.
  - Surface: no new command. `!prefab save` keeps carriers; `!template save` of a carrier keeps its maps; `stamp_prefab`, `!prefab stamp`, `!template spawn` and `summon_template` rebuild them.
  - Prefab shape: a `maps` entry per carried map: its size, tiles, zones, voids and map vars, the saved id of its vehicle, the units and corpses on it (entity entries at offsets), and its own carried maps, recursively. Fog memory and reveals stay out.
  - Stamping: each map is created under its saved name, or a minted one on a clash (`deck`, `deck2`), and attached to the new id of its vehicle. One id map covers the whole stamp; inner zones are minted on a clash too; stored `[x, y, map]` lists naming a saved map follow its new name (as `_rename_map_coords` does). `rotate=` and `flip=` turn the outer rectangle; inner maps keep their orientation. `match_cell_limit` over the summed area, the owner limit `map_nesting_depth` and the unit cap are checked before the first unit spawns; a failure leaves nothing (`_rollback_match`). `_collect_definitions` scans the inner maps, and `check_prefab` validates them (bounds, voids, a vehicle that exists in the prefab, no carrying loop).
  - Templates: an entity template of a carrier stores its maps' terrain, zones and map vars.
  - Scenarios: save and stamp a ship with one deck and two crew; stamp it twice (minted map and zone names); a ship whose deck holds a boat carrying a map of its own; a stamp over the cell limit refused whole; a ship template spawned twice; a rotated stamp.
  - W31 (user decisions, overworld fit check): carried maps are kept in templates, rebuilt as `<new unit id>_<role>` (`galleon2_deck`); a map's role (`Map.role`, saved; `!map attach <map> <unit> [as=<role>]`, default its name less the unit's `<id>_` prefix; attach adds no prefix) is read by `inner_map(eid, role)` and `map_role(map)`, so one action works on every ship. `!template save ... save_entities_inside=on|off` (rule `template_save_entities_inside`, default on) decides whether the units standing on the carried maps (and the maps they carry) are saved; their ids and links are remapped as a stamp remaps them. `!template spawn` (count= included), `summon_template`, `!ent clone` and `!template import` rebuild them; spawns check `map_nesting_depth` over the whole tree (stopping an `on_spawn` that spawns a galleon on its own deck) and #615's `max_maps_per_match`. Until it ships, `!template save` and `!ent clone` of a carrier name its maps as left out (built, scenario 1441).
  - Open (W47, #646): zones on rebuilt maps taking the carrier's prefix.
- **#568 Formula index.** One analysis layer that parses every stored formula once and answers questions about all of them: where a thing is used, what a rename must touch, what a delete would break.
  - Today: only function calls are checked when a formula is stored (`validate_formula` / `validate_program`); a name in quotes (status, table, zone, template, event, a function name passed to `map_with`) is plain text until the formula runs. After a rename, `_mentions_note` searches each slot for the exact text `'old'` or `"old"` and lists up to 8 hits in a ⚠️, leaving the formulas as written. Probe: after `!status rename burn scorch`, a passive doing `status_apply(self, 'burn')` was listed and now applies an undefined status; a passive building the name (`'bu' + 'rn'`) was missed without notice; `say('burn')` would be a false hit. `!func del` deletes a function its callers still use, silently (only `!system lint` reports it later). Lint finds unknown functions by pattern-matching the compiler's error text (`_system_lint`); a prefab save finds used functions with a regex for `name(` (`prefab._used_funcs`).
  - Design: an index over every formula slot of a match and of its system. Per distinct formula text it keeps the parse tree and what the formula references: var paths read and written (per unit expression), functions called, and names in known argument positions (statuses, tables, zones, definitions, templates, events, tags); each formula function's signature says which argument is which kind of name. A derived cache in the style of the spatial index: never saved, marked dirty per slot at the store chokepoints (`write_var`, the status / tile / zone writers, the library editors), rebuilt lazily, reset by `_rollback_match` and an undo restore, and compared with a fresh build under `FCS_SPATIAL_CHECK=1`. Queries carry a scope: this match, its system's libraries, the server's templates and prefabs.
  - Pitfalls the build must handle:
    - Slot coverage: `_match_formula_slots` was written for lint; the complete list is the formula-text leak probe's (§5), adding modifier value / condition, mount slot condition / cost, colour formulas, `__death_condition`, schedule bodies, formula rules, macros, aliases, templates, prefabs. One shared slot registry for lint, the leak probe and the index, with a test planting a marker in every slot.
    - Computed names: `status_apply(self, name_var)` can't be resolved; every query result states how many dynamic references it couldn't follow.
    - Formulas inside formulas: `schedule(2, "...")`, `watch_add(...)`, `cmd('...')` carry a formula or a command as a string; the index recurses into them.
    - Command text: macro and alias lines contain formulas with `$1` holes; indexed as text with holes, results from them marked less certain.
    - `entity[name]`: whether `name` is a unit id, a local or a binding depends on the slot (§4); the index needs a table of the bindings each hook supplies, written once and drift-guarded.
    - Rewrites keep the GM's text: edit the stored source by character spans from the tree, never regenerate text from the tree; spans are computed on the text as stored after `normalize_body_source`.
    - Size: each distinct text parsed once; a thousand units from one template share their bodies.
    - Copies: a match holds copies of its system's libraries; snapshots and the journal hold old text and stay untouched. A rename reports which scopes it changed and which still hold the old name.
    - Privacy: queries are host tools; output in a team-view channel goes through `formula_text_visibility` and the var reader.
  - Build order: the slot registry and the index, read-only; where-used (#203) on it, checked against `_mentions_note` on every rename in the scenario suite; delete warnings, then rewriting renames (#204, #492), then the lints (#279, #427, #524).
  - Open question: whether a delete of something still used is refused or warned; a warning with the list and a `confirm` is recommended.
  - Built together with it (user: the library bookkeeping bundle waits for the index): #203 where-used search, #492 `!func rename`, #370 `!template usedby`, #613 rolling out a partial's edit, #524 unused definitions, #273 descriptions on GM definitions. The answers proposed for them (not yet confirmed by the user):
    - Base: one slot registry for every place a formula lives, shared by lint, the leak probe, the rename notes and these commands; parsed on demand first, the cache later.
    - #203: plain text by default, plus `call:<fn>`, `var:<path>` and `quoted:<name>` modes from the parse; the channel's match with its units by default, `system`, `templates` and `prefabs` widening it; host only, hits capped.
    - #492: calls rewritten by span, the name in function-name positions (`map_with`, `filter_with`, `sort_by`) too, macro and alias lines as whole-word text rewrites listed apart, other quoted mentions in a ⚠️; `!func rename` covers the match, `!system func rename` the system; templates and prefabs (server-wide, maybe another system's same-named function) listed, left as written. `!func remove` of a called function refuses until `confirm`, naming the callers.
    - #524: a mention anywhere counts as a use (functions called or named, statuses quoted / held / granted, tables quoted or `@`-named, macros run, tile templates placed or used as ground, zone definitions used, declared tags carried); the header says runtime-built names can't be followed.
    - #273: macros, aliases and tables become records (`{body, description}`) so promote, sync, import and export carry the text; one text up to 500 characters, lists show its first line.
    - #370: templates and prefabs for anyone who may read the partial; living units, grouped by match, only to a host of that match outside a team view.
    - #613: "differs" = a trial resync (rolled back) would change the container; `resync all` all or nothing, one undo step, `preview` lists the paths; living units only, corpses named; `!template remove` of a partial units still hold refuses until `confirm`.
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

## Suggested groupings

- **Formula ergonomics:** #89, #194
- **Library bookkeeping, with the formula index:** #568, then #203, #492, #370, #613, #524, #273
- **Status bundle:** #114, #115, #150, #621
- **Zone bundle:** #117, #118, #119
- **Discord table play:** #128, #148, #182, then #28 and #198
- **Tactical combat:** #16 → #24 → #36
- **Automated hordes:** #16 → #17 → #630
- **Scaling before a public rollout:** #177, #178, #197

From the combat-systems review (docs/combat_systems_fit.md):

- **Hosting turn-based combat systems:** #28 → #36 slice → #24 + #22 + #23 (with #243, #234, #233) → #227 + #232 → #150 → #222 → #220, #224, #225, #229, #217, #218, #219, #228, #226
- **Status bundle for the three systems:** #233, #234, #232, #227, #150, #222
- **After the battle:** #239 → #240, #241; #158 with #251
- **Discord table comfort:** #247, #248, #254, #255, #244, #245
- **Behaviour kept in its data:** #200, #201
- **GM tooling:** #202, #203, #207, #211, #204, #231, #249, #250
- **Formula ergonomics:** #89, #194, #205, #210, #216, #217, #219, #228
- **Integrity of GM data:** #209, #210, #223
- **Before a public rollout:** #177, #178, #197, #206, #214
- **Onboarding:** #213, #202, #231

From the #264-#348 reviews:

- **Explaining the engine to a GM:** #277, #278, #279, #280, #281, #284, #300, #302, #318, #323, #333
- **Map looks:** #264, #288, #304, #335
- **Targeting:** #269, #270, #275, #286, #287, #291, #292, #312, #313, #314
- **Objects as zones:** #339
- **Action limits:** #307, #308, #24
- **Status order and lifetime:** #266, #296, #344
- **Private information:** #342, #343
- **Formula ergonomics (review):** #324, #325, #326, #272
- **Engine upkeep:** #346, #347, #348

From the #349-#385 review:

- **Explaining the engine:** #365, #366, #367, #368, #369, #370, #371
- **Formula language:** #349, #350, #351, #352, #353, #354, #373
- **Macros and sweeps:** #355, #363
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
- **Scaling and upkeep:** #417, #418

From the #419-#450 review (probed against the bot):

- **Rules and lines:** #419, #420, #421, #422, #448, #449
- **Explaining the engine:** #424, #425, #426, #427, #428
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
- **Formulas and hooks:** #488, #490, #491, #492, #493
- **Rules as data:** #494, #495, #497, #511
- **Table comfort:** #499, #500, #501, #503, #505
- **Building encounters:** #502, #504, #509
- **Looks:** #506
- **Bodies:** #508
- **Running a public bot:** #513

From the #515-#531 review:

- **Lines players read:** #515, #520
- **Actions and choices:** #516, #519, #529, #530
- **Modifiers:** #517
- **Fog:** #518
- **Building encounters:** #521, #522, #531
- **Hosting tools:** #524, #525, #527, #528

From the #534-#550 review:

- **First steps of a new GM:** #534, #537, #538
- **Reads:** #535, #539, #540, #550
- **Team-channel play:** #543, #546
- **Surviving a restart:** #544, #545
- **Test tooling:** #547

From the #552-#567 review (#555, #563, #566 and #567 answer items in CLAUDE.md §8):

- **Selectors and targets:** #552, #560
- **Modifiers:** #558
- **Privacy:** #553
- **Systems:** #555
- **Placement and hooks:** #559
- **Command wording:** #561, #562
- **Undo and identity:** #564, #566
- **Performance:** #567

From the #568-#570 review:

- **Formula tooling (one index under #203, #204, #279, #427, #492, #524):** #568
- **Resolution pipelines beyond damage and healing:** #570

From the #583-#590 review:

- **Command wording and safety:** #583, #584, #585, #588, #590
- **Lines players read:** #586, #587
- **Scripts:** #589

From the #594-#605 review:

- **Command wording:** #594, #595, #597, #598, #600
- **Reactions:** #599
- **Lines players read:** #601, #602
- **Explaining the engine:** #603
- **Moving and copying:** #604, #605

From the #610-#615 review:

- **Dice and tables:** #610
- **Transforms and templates:** #611, #613
- **The match at a glance:** #614
- **Maps from formulas:** #615

From the FCS3 stealth discussion:

- **Stealth and detection:** #6 (team markers) → #617 → #616, then #618, #619, #620; with #424, #435 and #277
