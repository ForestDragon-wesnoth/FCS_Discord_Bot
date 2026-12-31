<!-- Written by tools/make_reference.py from the bot's own help texts. Edit those, then run the script. -->
# Commands

72 commands, as `!help <command>` describes them. In a usage, `<x>` is a word you fill in, `[...]` may be left out, `|` separates alternatives and `...` means any number more.

[!action](#action) · [!again](#again) · [!alias](#alias) · [!approve](#approve) · [!as](#as) · [!assert](#assert) · [!at](#at) · [!batch](#batch) · [!cancel](#cancel) · [!clamp](#clamp) · [!corpse](#corpse) · [!damage](#damage) · [!defpassive](#defpassive) · [!defvar](#defvar) · [!deny](#deny) · [!dist](#dist) · [!dry](#dry) · [!edit](#edit) · [!emit](#emit) · [!ent](#ent) · [!eval](#eval) · [!find](#find) · [!foreach](#foreach) · [!func](#func) · [!gclamp](#gclamp) · [!gpassive](#gpassive) · [!healing](#healing) · [!help](#help) · [!history](#history) · [!host](#host) · [!list](#list) · [!log](#log) · [!macro](#macro) · [!map](#map) · [!match](#match) · [!match_toplevel](#match_toplevel) · [!mod](#mod) · [!mount](#mount) · [!owner](#owner) · [!part](#part) · [!passive](#passive) · [!pending](#pending) · [!player](#player) · [!prefab](#prefab) · [!react](#react) · [!redo](#redo) · [!remind](#remind) · [!retry](#retry) · [!reveal_fog](#reveal_fog) · [!roll](#roll) · [!run](#run) · [!say](#say) · [!schedule](#schedule) · [!search](#search) · [!selector](#selector) · [!server](#server) · [!simulate](#simulate) · [!sprite](#sprite) · [!state](#state) · [!status](#status) · [!store](#store) · [!system](#system) · [!table](#table) · [!team](#team) · [!template](#template) · [!tile](#tile) · [!turn](#turn) · [!undo](#undo) · [!var](#var) · [!watch](#watch) · [!whoami](#whoami) · [!zone](#zone)

## !action

`!action <eid> <name> [target...] [k=v ...] | !action list <eid> | !action info <eid> <name>`

Invoke an action discovered anywhere in `<eid>`'s vars tree, or introspect with `list` / `info`. Actions are dicts at any path ending in `actions.<name>` with a `body` (a formula program), optional `description`, and optional `target` (entity/location/entity_list/location_list/corpse/corpse_list/zone/zone_list/none; a zone target, #311, binds `target.name`, `.cells`, `.map`, `.def`, `.owner` and the zone functions take it whole). The leading tokens after the action name are the target (shape depends on the action's declared type); any `key=value` tokens after that go into the `args` dict the body can read; a location / location_list target takes `map=<map>` for the map its cells are on (default the actor's map; `target.map` in the body). On a clean `fail(reason, msg)` the runner rolls back and replies `❌ action <name>: [<reason>] <msg>`; on a successful run, `on_action_used` + per-target `on_action_used_on_target` fire. `<eid>` accepts `self`/`this`/`current`. When two actions share a name the handler shows a numbered disambiguation menu — re-issue with the full path. An action's tags are its own `tags` plus the `action_tags` of every container above it, minus what an `exclude_inherited_action_tags` (`all` or tags) cuts; statuses forbid actions or make their bearer immune by tag or name (`!status forbids_actions_with_tag`, ...), checked before the body. `info` lists the tags, `list` marks what is forbidden now. Reactions (#36): an action may carry `prepare` (run when it is used; its locals become `incoming` and the body's starting locals), `cost` (run with the body), `affects` (the units it affects, default its unit targets) and `target_condition` (which targets it takes: `entity_distance(self, target) <= source.range`); `source` is the action's container in all of them; an action with a `before` and / or `after` half is a reaction, offered in the window a typed action opens (see `!react`).

- `!action edit <place ...>`  
  Open a stored text in an editor: `!edit action <place ...>` (`!help edit`).
- `!action info <eid> <name>`  
  Full detail for one action on `<eid>` — path, container, target type, description, and the body source. Accepts a bare name (with disambiguation menu on collision) or a full vars path.
- `!action list <eid>`  
  Enumerate every discoverable action on `<eid>` — one line per action with its target type, container path, and description. Respects the action_container\_\* rules the same way the invocation path does.

## !again

`!again [<word>=<new> ...]`

Run the command you last typed in this channel again — e.g. after `!ent move hero 2 right`, `!again` moves another 2. `<word>=<new>` swaps an argument (#499): after `!action gob1 slash hero`, `!again gob1=gob2` makes gob2 slash the hero. A swap replaces an argument that is exactly the word, and the value of a `key=<word>` argument, never text inside one; a swap that matches nothing is refused. The remembered command stays the one you typed, so the next `!again gob1=gob3` swaps from it again. It goes through the same host approval and pause rules as typing it. Remembered per user and channel while the bot runs; `!again` itself (and the CLI's `!as`) is never the remembered command. Only works typed on its own (an alias of it counts): inside a batch, macro, foreach or action it would rerun the command containing it.

## !alias

`!alias <def|remove|list|info|describe> ...`

Per-match command aliases. `!alias def dmg "ent hp this"` makes `!dmg -5` expand to `!ent hp this -5` on this match. Aliases are shorthand only — expansion is one-shot (an alias cannot resolve to another alias) and the expansion's first token must be a real registered command. Aliases are stored on the match (not the system) and persist through save/load. Subcommands: def, del, list, info, describe.

- `!alias def <name> <expansion ...>`  
  Define (or overwrite) an alias on the active match. `<name>` is the new command word; `<expansion>` is the command line it expands to (its first token MUST be an existing registered command — aliases can shadow built-ins but can't chain into each other). Any args you pass to the alias are appended to the expansion. Example: `!alias def dmg "ent hp this"` then `!dmg -5` runs `!ent hp this -5`.
- `!alias describe <name> [<text ...> | -]`  
  Read, set (`<text>`) or clear (`-`) an alias's description (#273, at most 500 characters): `!alias list` shows its first line, `!alias info` all of it.
- `!alias edit <place ...>`  
  Open a stored text in an editor: `!edit alias <place ...>` (`!help edit`).
- `!alias info <name>`  
  Show an alias's full expansion.
- `!alias list`  
  List all aliases defined on the active match, with their expansions.
- `!alias remove <name>`  
  Delete an alias from the active match.

## !approve

`!approve <id|all> [always]`

Approve a pending player command and run it now (with host authority). `!approve all` runs every queued request in order. The command executes exactly as the player typed it, against this match. `always` (#399) also lets that player run the same command and subcommand without approval from now on: a per-player access override (`!host access list` shows it, `!host access clear <cmd> user=<player>` takes it back). Host-only.

## !as

`!as host | !as owner | !as player [<name>] [roles=<role,...>] | !as view <team|omniscient|clear> | !as channel <key> | !as color <on|off> | !as server [<key>|local] | !as servername <name ...> | !as restart | !as idle <hours> | !as wait <seconds> | !as crash [<text ...>] | !as <identity>`

Switch your previewing identity OR point-of-view. CLI-only (on Discord both come from your account / the channel, so this is inert). IDENTITY: `!as owner`/`!as host` restores the owner identity 'cli'; `!as player [name]` becomes a player for previewing (the CLI has no host-approval infrastructure, so the command still runs — identity here is for seeing the game AS that player, not for gating). POV (visibility preview, a SEPARATE axis from identity): `!as view <team>` renders !state/!map/!list as that team sees them; `!as view omniscient` forces the full view; `!as view clear` drops the override and falls back to the channel's bound POV. SERVER (CLI / test harness): `!as server <key>` moves you into another server's workspace — its own systems, matches and saves, as on Discord where each server is separate; `!as server local` (or bare) returns. `!as servername <name>` gives this server the name Discord would, as the bot's startup reads it: the workspace takes the name and its data folder's name file (`0 server - <name>.txt`) is written. `!as restart` reloads every server from the data folder, as a bot restart would (unsaved runtime state — pending requests, `!again` — is gone). `!as idle <hours>` moves every loaded server's last command that many hours back and runs the idle sweep (server_idle_unload_hours): the servers it unloads load again on their next command. `!as wait <seconds>` makes every pending approval request that much older (pending_request_expiry_seconds). `!as channel <key>` types into another channel (`CLI` is the usual one), as on Discord: what a channel bound with `pov=` receives. `!as crash [text]` raises an error no command expects (a test hook for the error log, `!owner errors`). Bare `!as` reports your identity and your effective POV.

## !assert

`!assert [--as <eid>] "<formula>" [message ...]`

Check that a READ-ONLY formula is true — for testing macros, batches and setups. True: `✅ Assertion passed`. False (or a formula that can't be evaluated): a failure reply with the value it got and your optional message — and inside a `!batch`, `!run` file, `!foreach` sweep or `!macro`, the remaining lines don't run (the stop carries up through nested ones). A failed assert inside an action's `cmd()` fails the action (rolled back). The formula follows the inline `$()` rule: expressions only, no state-changing functions, no `!func`s. `--as <eid>` binds `self`. Host-gated like `!eval` (it reads every unit's real vars).

## !at

`!at <round <n> | turn <n> | command <n> | save <name>> <command ...>`

Run a command that reads on this channel's match as it stood at a moment of its undo history, and change nothing: `!at round 3 map`, `!at turn -1 ent info ogre`, `!at save before_boss list`. The moment: the start of round n, a turn or a command by the number `!history list turns` / `!history list commands` shows (a command snapshot is the match right before that command), or a manual save by its name; `-1` is the last snapshot of its kind, `-2` the one before it, as `!undo turn 2` counts. The reply opens with the moment it shows. Everything of the board is that moment's: units, tiles, the fog and what each team had seen, whose turn it was; the game system's rules, the hosts and this channel's view are today's. Reads only: the listings and maps, `!ent info` / `dump`, `!find`, `!dist`, `!log`, `!assert`, `!eval` (its writes are refused), and a `!batch` or `!foreach` of them. Hosts only unless `!host access` opens it; a player then reads what this channel's view shows of that moment.

## !batch

`!batch [strict] <cmd1> <args...> ; <cmd2> <args...> ; ...`

Run multiple commands as a single undo unit. The whole batch produces one history entry, so one `!history undo command` rolls back the entire sequence. Subcommands are separated by a bare `;` token (a literal semicolon argument would be quoted: `";"`). If a subcommand fails with an `❌ ...` error the batch continues with the next subcommand — the rollback is still one-shot because the outer snapshot was taken before any of them ran. `!batch strict ...` is all-or-nothing: the first line whose reply carries a ❌ stops the batch and undoes the lines before it (every match goes back to how it was, matches the batch created are removed, channels point where they did). Server-wide settings a line changed (`!system`, `!defvar`, ...) are not undone.

## !cancel

`!cancel [<request id> | all]`

Withdraw your own command that's waiting for host approval: `!cancel r3`, `!cancel all`, or a bare `!cancel` for your most recent one. Only your own requests — a host clears anyone's with `!deny`.

## !clamp

`!clamp <add|remove|list|why> ...`

Manage entity-scoped clamps. Entity clamps override system-level default_clamps on the same path. See `!clamp add` for full syntax.

- `!clamp add <eid> <path> [max=N|varpath] [min=N|varpath] [mode=soft|hard]`  
  Add an entity-level clamp. &lt;path> is the var being clamped (e.g. 'hp' or 'inventory.gold.coins'). At least one of max/min required; each can be a numeric literal (e.g. max=100) or a var path string (e.g. max=max_hp) that resolves dynamically at write time. Mode defaults to 'soft' (engages only when crossing the bound from the legal side); 'hard' always enforces. Entity-level clamps completely override system-level clamps on the same path. In the unit's place a STORE (#364): `team:<t>` (team data), `group:<name>` (a group's), `zone:<name>` (a zone's data; its definition's clamps, `!zone def clamp`, apply too, the zone's own winning), `map:<name>` (map vars) or `match` (match vars): a shared mana pool stops at 0, a door's `hp` at its own `max_hp` (a bound path is read in the same store). Applied at every write of the store (commands, formulas, the container helpers).
- `!clamp list [eid]`  
  List entity-level clamps for one entity (if eid given) or all, with the stores' clamps (#364) the channel may read; a store (`team:<t>`, `group:<name>`, `zone:<name>`, `map:<name>`, `match`) lists its own and, for a zone, its definition's.
- `!clamp remove <eid> <path>`  
  Remove an entity-level clamp, or a store's own (`team:<t>`, `group:<name>`, `zone:<name>`, `map:<name>`, `match`). Aliases: del, rm.
- `!clamp why <eid> <path>`  
  #487 (hosts): the clamp on a unit's var: whether it is the unit's own (`!clamp`, shadowing the system's) or the system's default (`!gclamp`), each bound's value now (a var path that is missing or not a number is no bound), the value and whether a soft clamp is dormant.

## !corpse

`!corpse list [map=<map>|all] | !corpse info <id> [short] | !corpse get <id> <path> | !corpse set_var <id> <path> <value> | !corpse unset_var <id> <path> | !corpse tp <id> <x> <y> [<map>] | !corpse var_move <id> <path> <dest_id> [<dest_path>] | !corpse revive <id> | !corpse remove <id> [<id> ...] | !corpse clear [map=<map>|all]`

Shorthands for the commands that act on corpses (W18): each form runs the `!ent` or `!find` form it is named after, so its checks, replies and undo are that command's. `list` = `!find dead` (the channel's map, `map=<map>` or `map=all`); `info` / `get` / `set_var` / `unset_var` / `tp` / `var_move` / `revive` = the `!ent` subcommand of that name on a corpse (`var_move` without a destination path keeps the source's path); `remove` takes several corpses at once; `clear` removes every corpse on the channel's map (`map=<map>`, `map=all`). Every form names a corpse: a living unit's id is refused. `list`, `info` and `get` are player reads.

- `!corpse clear [map=<map>|all]`  
  Remove every corpse on the channel's map (`map=<map>`, `map=all`) that the channel's view sees, one undo step: `!foreach dead ; ent remove $id` in one command.
- `!corpse get <id> <path>`  
  One var of a corpse, as `!ent get`.
- `!corpse info <id> [short]`  
  A corpse's description (`short`: its card), as `!ent info`.
- `!corpse list [map=<map>|all]`  
  The corpses on the channel's map (`map=<map>`, `map=all`), as `!find dead` lists them.
- `!corpse remove <id> [<id> ...]`  
  Remove one or more corpses (their ids are free again), one undo step.
- `!corpse revive <id>`  
  Revive the unit a corpse holds, as `!ent revive`.
- `!corpse set_var <id> <path> <value>`  
  Write a corpse's var, as `!ent set_var` (store checks only: no clamps, hooks or death check).
- `!corpse tp <id> <x> <y> [<map>]`  
  Drag a corpse to a cell, as `!ent tp` (its stored parts keep their offsets; no tile or zone hooks). Riders sitting on a wreck go along (mount_on_wreck).
- `!corpse unset_var <id> <path>`  
  Delete a corpse's var, as `!ent unset_var`.
- `!corpse var_move <id> <path> <dest_id> [<dest_path>]`  
  Move a var or a subtree off a corpse onto a unit or another corpse, as `!ent var_move`; without a destination path it lands at the same path.

## !damage

`!damage <step|explain|last> ...`

The damage pipeline (#25): a packet of components {amount, pool, tags} runs through the match's ordered damage steps, every attacker step then every defender step, and each pool is lowered once (`deal_damage`, `!ent damage`). Bare `!damage` lists the steps. See docs/damage_reactions_design.md §10.

- `!damage explain <attacker | -> <target> <amount> [pool=<var>] [tags=<a,b>] [packet_tags=<a,b>]`  
  Run a damage packet as a forecast (nothing changes) and list each step: the components before and after it, steps skipped (no match) or failed, the raw and the taken amounts per pool. Names steps and filters, never formula text. Hosts only.
- `!damage last <unit> [dealt]`  
  The last damage packet the unit took (`dealt`: the last one it dealt), as saved with the match: who, the source, the components after the steps, the amounts per pool. Hosts only.
- `!damage step <list | info <name> | add <name> [side=<side>] [filter=<tags>] [before=<step> | after=<step>] [desc=<text>] <formula> | edit <name> [side=<side>] [filter=<tags>|-] [desc=<text>|-] [before=<step> | after=<step>] [<formula>] | move <name> <before=<step> | after=<step>> | rename <name> <new_name> | remove <name>>`  
  The match's damage steps, in run order: every first-side step, then every second-side one (sides attacker / defender; default the second). A step runs once per packet on the components its tag filter matches (their tags, the packet's tags and `pool:<var>`; no filter = the damage_step_default_filter rule). Its formula edits them: `for c in components: c.amount = c.amount * 2`, or the step\_ functions (step_scale, step_add, step_reduce, step_mods, step_move, step_new, step_drop, step_total). `before=` / `after=` place it among its side's steps; `edit` changes what it names (`filter=-` clears). The system's steps (`!system damage`) are copied into each new match; `!match sync damage` takes them later.

## !defpassive

`!defpassive <add|remove|list> ...`

Manage the active match's game-system `default_entity_passives` rule — passive specs copied onto EVERY entity at creation (via !ent add, summon, or revive). While default_passives_existing_units is on (default) each change also reaches the units and corpses already in the system's matches: an added default goes onto those lacking its id, a removed or changed one comes off / is replaced where the unit's copy still equals it. Removable from an individual entity afterward and not re-enforced. The passive analog of !gclamp for default_clamps; edits persist on the GameSystem and apply to every match using it.

- `!defpassive add <id> <when> [target=PATH] [scope=exact|children|deep] [priority=<n>] [extra_turns=on|off] [joiners=on|off] [group_turns=on|off] [condition=<expr>] "<formula>"`  
  Add a default passive to the game system: it is copied onto every entity at creation (add / summon / revive), applied before on_entity_spawned fires. Same id/when/target/scope/formula syntax as !passive add but without the &lt;entity_id> (it's not bound to one entity). &lt;when> must be a hook name (see !defpassive hooks), or several joined by commas. Also put on the units already in the system's matches that lack the id, while default_passives_existing_units is on (default). Removable per-entity afterward; not re-enforced.
- `!defpassive condition <id> [<expression ...> | -]`  
  #461: an expression read before the passive's formula, with the same bindings (this_passive and this_passive_unit too); false skips the run without a line. No expression shows it, `-` clears it. A change reaches the copies already on units that still equal the default (their data aside).
- `!defpassive data <id> [<path> [<value ...> | -]]`  
  #10: the passive's own data (`this_passive` in its formulas, passive_get / passive_set), shared by every unit it fires on; the data it keeps per unit is `this_passive_unit`. No path shows the data, a path alone one value, `<path> <value>` writes it (a JSON list / dict, or a word as `!ent set_var` reads it), `<path> -` deletes it. A change reaches the copies already on units that still equal the default (their data aside).
- `!defpassive disable <id|all>`  
  #55: switch a default passive (its copies on units follow, as for any edit of the default) off (`all` = every one). A disabled passive stays listed (marked `(off)`) and saved and fires on nothing; the formulas passive_enable / gpassive_enable / team_passive_enable do the same.
- `!defpassive effect <passive_id> add <name> <effect> [<field>=<value> ...] | !defpassive effect <passive_id> remove <name> | !defpassive effect <passive_id> list | !defpassive effect <passive_id> clear`  
  #624: sprite effects (`!help effects`) drawn in images on every unit the passive is on while it is there (copied with it onto every unit). Same grammar as `!ent effect`; a condition reads with self = the unit.
- `!defpassive enable <id|all>`  
  #55: switch a default passive (its copies on units follow, as for any edit of the default) on (`all` = every one). A disabled passive stays listed (marked `(off)`) and saved and fires on nothing; the formulas passive_enable / gpassive_enable / team_passive_enable do the same.
- `!defpassive extra_turns <id> <on|off|default>`  
  Whether this passive fires on an extra turn's on_turn_start / on_turn_end (#224): on, off, or default (the extra_turn_passives rule decides). Reaches the copies already on units that still equal the default (default_passives_existing_units), and units created from now on.
- `!defpassive group_turns <id> <on|off|default>`  
  Whether this passive's on_side_start / on_side_end fire for a group extra turn (#653): on, off, or default (the group_turn_side_hooks rule decides). Reaches the copies already on units that still equal the default (default_passives_existing_units), and units created from now on.
- `!defpassive hooks`  
  List the available passive hook names.
- `!defpassive joiners <id> <on|off|default>`  
  Whether this passive's on_turn_start fires for a unit joining the acting side mid-turn (team turns): on, off, or default (the side_joiner_turn_start rule decides). Reaches the copies already on units that still equal the default (default_passives_existing_units), and units created from now on.
- `!defpassive list`  
  List the default entity passives for the active match's game system.
- `!defpassive priority <id> <n>`  
  Set a default passive's priority (higher runs first within one hook firing; default 0). Reaches the copies already on units that still equal the default (default_passives_existing_units), and units created from now on.
- `!defpassive remove <id>`  
  Remove a default passive from the game system: it stops reaching new entities, and while default_passives_existing_units is on (default) it comes off the units and corpses whose copy still equals it (a copy edited on the unit stays). Aliases: del, rm.

## !defvar

`!defvar <add|remove|list|map|match> ...`

Manage the active match's game-system `default_entity_vars` rule — var defaults applied to EVERY entity at creation (!ent add, summon, revive), filling only vars the entity doesn't already have. Applied before vital-var validation, so a default can even supply a required var like hp. The var analog of !defpassive / !gclamp; edits persist on the GameSystem and refresh live matches. Values coerce like !ent set_var (true/false -> bool, then int, float, else string); dotted paths nest.

- `!defvar add <path> <value>`  
  Set a default var on the game system: copied onto every entity at creation (add / summon / revive) that lacks it, before vital-var validation, and onto the units and corpses already here that lack it (default_vars_existing_units, on by default; no var hooks fire). Value coerces like !ent set_var (true/false -> bool, int, float, else string; quote for spaces). Dotted &lt;path> nests (e.g. inventory.gold). Re-adding overwrites the default.
- `!defvar list`  
  List the default entity vars for the active match's game system.
- `!defvar map <add <path> <value> | remove <path> | list>`  
  The default MAP vars (the default_map_vars rule): every new map (`!map new`, `!map copy`, a new match's first map) gets the ones it lacks. A GM's own map data (darkness, gravity) lives here; the settings vars (fog, background, ...) read their rule live when a map hasn't set them, so they need no default.
- `!defvar match <add <path> <value> | remove <path> | list>`  
  The default MATCH vars (the default_match_vars rule): every new match starts with the ones it lacks (a day counter, the weather, a score). Matches made earlier keep their vars.
- `!defvar remove <path>`  
  Remove a default var from the game system (stops filling it in; units that hold the var keep it, `!foreach all ; ent unset_var $id <path>` takes it off them). Aliases: del, rm.

## !deny

`!deny <id|all> [reason ...]`

Reject a pending player command without running it. `!deny all` clears the whole queue. Words after the id are the reason (#398). The requester's channel gets a line saying the request was denied, with the reason when one is given (the reply is that line when you deny from their channel). Host-only.

## !dist

`!dist <a> <b> [metric] [los] [side] [flank=<unit>] | !dist <eid> <x> <y> [metric] [los] | !dist <x1> <y1> <x2> <y2> [metric] [los] [map=<map>]`

Measure distance between two entities, an entity and a cell, or two cells (footprint-aware nearest-cell gap). Forms: `!dist <a> <b>` (two entity ids), `!dist <eid> <x> <y>` (entity to a cell), `!dist <x1> <y1> <x2> <y2>` (two cells). Optional trailing `metric` (square_radius/chebyshev, manhattan, euclidean, alternating / 5-10-5; default the default_distance_metric rule) and `los` (also report whether line of sight is clear between them, anchor to anchor). Between two units, `side` adds which side of the second the first strikes from (side_hit: front, back, left_side, right_side, by its facing) and `flank=<unit>` whether the first and that unit flank the second (flanking, by flanking_mode), for a backstab or a flank ruling (W18). Read-only.

## !dry

`!dry <command ...>`

Run a command to see what it would do, then put everything back: its replies and hook output show, followed by the changes it made to this channel's match, and then every match is rolled back (the RNG position too, so a seeded match rolls the same afterwards). Works with any match command, `!action`, `!macro run`, `!batch` and `!foreach` included. Refused, also inside a batch or macro it runs: server-wide edits, files, the template library (spawn, give, resync, detach and reads are fine), undo / history, approvals, `!match remove/pause/resume`. Hosts only.

## !edit

`!edit <place ...> [system=<name>] [template=<name>] [was=<mark>] [text=<text>]`

Open one stored text to change it: a function's body, a macro, a table, an action's body or condition, a passive, a status, zone or tile hook, a watcher's formula. `<place ...>` names it with the words `!search` lists it under: `!edit func:dmg`, `!edit action:hero.slash`, `!edit hero slash target_condition`, `!edit status burn tick`; several places fitting are listed. `!func edit dmg` and `edit` on the other commands (`!zone def edit <name>`, `!system func edit <system> <name>`, `!template edit <name> ...`) do the same. Discord shows an Edit button that opens a form (4,000 characters at most), the GUI an editor window, the console the command that stores the text. `text=` stores a new text there (everything after it), an undo step like any edit; a text that doesn't compile is refused and kept for another try. `was=` is the mark of the text it was opened on: when that changed meanwhile the save is refused and both versions are shown. `system=<name>` edits a game system's own text, `template=<name>` a server template's (its on_spawn code, its actions).

## !emit

`!emit <name> [to=<eid>] [zone=<zone>] [key=value ...]`

Fire a custom EVENT on the event bus. Every passive subscribed via `when` = `event:<name>` runs: global passives fire once; passing `to=<eid>` ALSO fires that entity's team, group and own handlers (self = the target) — a directed event. Any other `key=value` pairs form the event PAYLOAD, readable inside a handler with event_get(key[, default]) / event_has(key); the handler also sees `event_name`. Subscribe a handler with `!passive add <eid> <pid> event:<name> "<formula>"` (or !gpassive / !team passive / !ent group passive). The same event fires from formulas via emit(name, payload, target). Decouples cause from effect — the GM's extensible hook surface. Zones answer events too (#438): a zone (or zone definition) holding an `event:<name>` hook (`!zone hook <zone> event:<name> "<formula>"`) fires once per emit, after the passives, with zone_name / zone_map / event_name bound and self = the target (else unbound; `this` is the turn unit): a lever emits `lever_pulled` and the door's own hook opens it. `zone=<zone>` fires that zone's hook alone.

## !ent

`!ent <subcommand> ...`

Manage entities in the active match, lots of available sub-commands. Note: &lt;id> parameter also accepts 'this' or 'current', to target the entity whose turn it is right now

- `!ent action <id> <name> [target...] [k=v ...]`  
  Alias form for `!action <id> <name> [...]` — invokes a discovered action on `<id>`. See `!help action` for the full body language and target/args semantics.
- `!ent add <id> <name> <hp> <x> <y> [init] [map=<map>] [key=value ...]`  
  Create and place a new entity; optional initiative. On a match with several maps name the map with `map=<name>`. `key=value` words give it starting vars (`team=red speed=2`, a dotted key nesting: `stats.str=3`), set before it arrives like a template's values; `facing=left` turns it. Without an initiative the unit stands outside the turn order, and the reply says so.
- `!ent clear_var <id> <path>`  
  Empty a container var and keep it as `{}` (an emptied inventory still exists), the command twin of var_clear; each removed key fires on_var_removed as a delete does. `!ent unset_var` removes the container itself.
- `!ent clone <id> [<new_id>] [<x> <y> ...] [count=<n>] [near=<r>] [map=<map>]`  
  Without &lt;new_id> the copies get ids of their own (`orc2`, `orc3`). Copy &lt;id> to one or more cells. Without coordinates the copy lands on the free cell nearest &lt;id>'s body where its whole body fits (as a dismount: rings outward); `count=<n>` makes n copies that way (ids &lt;new_id>1, &lt;new_id>2, ..., or orc2_1, orc2_2, ... for a &lt;new_id> ending in a digit), `near=<r>` keeps them within r cells of the source, all or nothing. With a single x y pair, the copy gets id &lt;new_id> (the original behavior). With multiple pairs, one copy is made per cell with auto-numbered ids &lt;new_id>1, &lt;new_id>2, ... — e.g. `!ent clone goblin mob 5 5 6 6 7 7` drops three goblins. All-or-nothing: every target cell must be free and every generated id unused, or nothing is cloned.
- `!ent copy <id> <dest_match> [x y] [map=<map>]`  
  Copy a unit, with its whole body-part subtree, into another match of this server (you need host of both); the original stays. It lands on its own cell unless x y say otherwise; ids taken there get a suffix, mount links are dropped, and the destination's var names apply. All-or-nothing.
- `!ent damage <id> <amount> [spread|spread=<mode>] [fragments=<k>] [origin=<x,y>] [radius=<r>] [pool=<var>] [tags=<a,b>] [packet_tags=<a,b>] [from=<unit>] [quiet] [message=<format>]`  
  Deal damage through the damage pipeline (#25): the match's damage steps run (attacker steps, then defender steps), then each pool is lowered once and the unit's death is checked. The amount may be a share of the pool's maximum: `10%`. `pool=` picks the var (default: damage_default_pool, the hp var), `tags=` the component's types, `packet_tags=` the hit's, `from=` the attacker. `!ent hp` stays a plain write that fires nothing of the pipeline. `spread` (W18, damage_spread) divides the amount across the unit's body parts, each share a packet on its part: `spread=<mode>` picks weighted / uniform / fragment / main_only (default aoe_default_mode), `fragments=` the fragment count, `origin=<x,y> radius=<r>` only the parts near a blast point; the reply says how much reached the unit itself. `quiet` prints no packet line; `message=<format>` prints this line in place of damage_message_format (its placeholders, quoted when it has spaces; `message=` alone prints none).
- `!ent diff <a> <b>`  
  Compare two units: name, position, facing, body-part / mount links, every var (nested ones by dotted path), statuses, passives and clamps. Only differences are listed — e.g. an instance against the unit it was cloned from. Host-only (it shows vars like `!ent dump`). Read-only.
- `!ent dump <id>`  
  Show ALL state stored on an entity (raw, template-free): every attribute, full vars JSON, all passives. Useful for debugging.
- `!ent effect <id> add <name> <effect> [<field>=<value> ...] | !ent effect <id> remove <name> | !ent effect <id> list | !ent effect <id> clear`  
  A unit's own sprite effects (#624, `!help effects`), drawn in images: `add glow glow color=gold width=6` (a colour is a name, #rrggbb or r,g,b; `condition="<expression>"` draws it only while true, self = the unit), `remove`, `list`, `clear`. They live in the var the sprite_effects_var rule names, so a passive or an action can write them too. Its statuses, equipped items, team data and passives add theirs.
- `!ent face <id> <dir|cw|ccw> | !ent face <id> toward <eid> | !ent face <id> toward <x> <y>`  
  Set or rotate facing. &lt;dir> accepts the same direction aliases as !ent move (cardinals always; diagonals only when 'allow_diagonal_facing' is enabled). Use 'cw'/'clockwise' or 'ccw'/'counterclockwise' to rotate one step — 90° in cardinal-only systems, 45° when diagonal facing is enabled. `toward <eid>` / `toward <x> <y>` turns the unit to face a unit or a cell, measured from the centre of its body (nearest of 8 directions, or the dominant axis when diagonal facing is off). The body parts sitting on the unit (glued and region parts) turn by the same amount, so a turret keeps its aim relative to its tank (parts_turn_with_body; a part's `__turns_with_body` var overrides it). Its riders turn along the same way (riders_turn_with_mount; a rider's `__turns_with_mount` var or its seat's `turns_with_mount` overrides it).
- `!ent focus [<unit> | clear]`  
  Your unit on this match (#400): after `!ent focus hero`, `me` names `hero` wherever one of your commands takes a unit (`!action me slash gob1`, `!ent info me`, `!ent move me 2 right`). Kept per player and match, across channels; `!ent focus` shows it, `clear` drops it. Anyone may set their own, through the channel's view; the commands that use `me` pass the usual approval. No undo step.
- `!ent get <id> <path>`  
  Read one var or subtree of a unit (`!ent get hero inventory.potion`), a player read: the channel's view decides which units it names, private vars read as missing, a disguise shows its decoys, and engine keys (`__...`) are a host's (`!ent dump` shows everything).
- `!ent group <list | info <group> | new <name> | add <group> <eid ...> | remove <group> <eid ...> | delete <group> | set <group> <path> <value> | get <group> [<path>] | unset <group> <path>> | !ent group passive add <group> <passive_id> <when> [target=PATH] [scope=exact|children|deep] [priority=<n>] [extra_turns=on|off] [joiners=on|off] [group_turns=on|off] [condition=<expr>] <formula ...> | !ent group passive list <group> | !ent group passive remove <group> <passive_id> | !ent group passive <enable | disable> <group> <passive_id | all> | !ent group passive priority <group> <passive_id> <n> | !ent group passive condition <group> <passive_id> [<expression ...> | -] | !ent group passive data <group> <passive_id> [<path> [<value ...> | -]] | !ent group passive <extra_turns | joiners | group_turns> <group> <passive_id> <on|off|default> | !ent group passive effect <group> <passive_id> add <name> <effect> [<field>=<value> ...] | !ent group passive effect <group> <passive_id> remove <name> | !ent group passive effect <group> <passive_id> list | !ent group passive effect <group> <passive_id> clear`  
  Manage named entity groups in the active match. An entity can belong to any number of groups; group membership is stored separately from entity vars. Once a group exists, most !ent subcommands accept `group:NAME` as the target to fan out across all members (`!ent hp group:swarm +10` heals everyone). !ent move on a group is atomic — if any member can't complete the move, nobody moves; fellow group members are treated as transparent during path validation. Actions: `list` (all groups), `info <name>` (members of one group), `new <name>` (create an empty group), `add <name> <eid> [eid ...]` (add entities), `remove <name> <eid> [eid ...]` (remove entities; aliases rm/del), `delete <name>` (drop the group with its data and passives; members are unaffected).  
A group holds data of its own (#701): `set <group> <path> <value>` / `get <group> [path]` / `unset <group> <path>`, and formulas and the container commands name it `group:<name>` (`var_get('group:sq', 'ammo')`, `!ent var_add group:sq ammo -1`, `!clamp add group:sq ammo min=0`). `modifiers`, `grants_unit_tags`, `watchers` and `sprite_effects` in it reach every member, as a team's do, and `passive add ...` gives every member a passive (self = the member). The last member leaving fires the event `group_emptied` (payload `group`); the data stays until the group is deleted. Who may read it: team_data_visibility, by the members' teams.
- `!ent heal <id> <amount> [pool=<var>] [tags=<a,b>] [packet_tags=<a,b>] [from=<unit>] [quiet] [message=<format>]`  
  Heal through the healing pipeline (#25): the match's healing steps run (giver steps, then receiver steps), then each pool is raised once. Options as `!ent damage`.
- `!ent hit_location <target> <x> <y> [aim=<part>] [mode=<mode>]`  
  Roll which body part of `<target>` a hit coming from (x, y) lands on (W18, hit_location): the side it strikes and each part's hit_weights decide; `aim=` raises a part's odds, `mode=` weighted or uniform. Changes nothing but the dice.
- `!ent hp <id> <n | =n | +n | -n | n% | max> [bypass_clamp=yes]`  
  Set or change HP. A plain number SETS it (`!ent hp hero 20`), as do `max` (the unit's max_hp) and `=n` (the way to set a negative value). `50%` is that share of max_hp (rounding_mode), set or, signed (`-25%`), changed by. A leading sign CHANGES it: `+5` heals, `-5` damages; a computed change is `-$(expr)` / `+$(expr)`, while a bare `$(expr)` sets. Clamps, var hooks and death apply as for any hp write; the reply names the final hp when a clamp or a death changed the result. A body part brought to 0 is destroyed, as by damage (a formula's write of its hp leaves it standing). Optional bypass_clamp=yes skips the clamps (overheal).
- `!ent info <id> [short] [full]`  
  Describe a unit for players: its vitals, size, statuses, tags, readable vars, actions, passives and parts, per the entity_description\_\* rules (`!help find entity_description`). `short` shows the short card (the entity_info_format rule), the unit's state at a glance. A disguise presents its own statblock to a fooled viewer. Private vars (private_vars, team_private_vars) show only to hosts outside a team-view channel; `full` (hosts) shows them anywhere. For everything stored on the unit, raw, use !ent dump (hosts).
- `!ent init <id> <n>`  
  Set (or update) entity initiative to a fixed value.
- `!ent kill <id>`  
  Unconditionally kill &lt;id>, bypassing the death CONDITION. Runs the 'default_kill_function_effects' rule then the death pipeline (on_death, corpse-or-delete per 'death_result', turn-order rebuild). Command equivalent of the kill() formula primitive.
- `!ent looks <id> [<json> | -]`  
  Looks by state (#264): a list of entries `{"condition": ..., "glyph": ..., "color": ...}` (fields glyph, glyphs, sprite, sprites, color, ascii_color, legend) stored in the unit's `looks` var. Each field comes from the first entry whose condition holds and sets it, over the unit's own look (a status's look still comes first): `[{"condition": "entity[self].hp < entity[self].max_hp / 2", "color": "red"}]` shows a bloodied unit. A condition is an expression (self = the unit, `data` its vars by attribute) or true / false; `entity[self].<var> <op> <number>` and `data.<key> <op> <value>` read with no formula engine, anything else counts toward the owner limit look_condition_reads per render. Under a disguise fooling the view only the disguise's own `looks` are read. No words shows the list, `-` clears it.
- `!ent move <id|group:NAME> <dir[,dir...]> | !ent move <id|group:NAME> <n> <dir> [<n> <dir> ...]`  
  Stepwise move; final cell must be free. Directions: up/down/left/right (aliases u/d/l/r, n/s/w/e). Diagonals up_left/up_right/down_left/down_right (aliases ul/ur/dl/dr, nw/ne/sw/se, or hyphen/no-separator variants like 'up-left' / 'upleft') are only accepted when the system rule 'allow_diagonal_movement' is True. With a `group:NAME` target, every member moves through the same sequence atomically: fellow members are invisible to the occupancy check (so a marching group doesn't trip on its own footprint), and if any member would leave the grid or hit a non-member obstacle, NO entity moves.
- `!ent pull <id> <x> <y> [n] | !ent pull <id> <entity_id> [n]`  
  Forced movement TOWARD a point: drag &lt;id> up to n cells (default 1) toward (x,y), stopping at the first wall/occupied cell or once its body covers (x,y). The point-directed twin of !ent push — the heading recomputes each step, from the side of the body nearest the point, so the path curves toward (x,y). Honors 'allow_diagonal_movement'. Walks cell by cell, firing per-step tile hooks. Command equivalent of the pull_entity() formula primitive.
- `!ent push <id> <dir> [n]`  
  Forced movement: shove &lt;id> up to n cells (default 1) in &lt;dir>, stopping at the first wall or occupied cell. Honors 'allow_diagonal_movement'. Walks cell by cell, firing per-step tile hooks — the command equivalent of the push_entity() formula primitive.
- `!ent remove <id>`  
  Remove a unit from the match, or the corpse of a dead one (its id is free again once the corpse is gone). Alt aliases: del, rm.
- `!ent rename <id> <new_name>`  
  Rename an entity.
- `!ent replace <id> <template_ref> [stash_path]`  
  `!ent transform` with the form's statuses only: the unit's own statuses go (on_removed fires, removed_by `transform`), except those whose `on_transform` is keep and those a zone holds (the zone decides). Everything else as `!ent transform`; `on_transformed` fires with transform_kind `replace`.
- `!ent revert <id> [<stash_path>]`  
  Without &lt;stash_path>, the one form the unit keeps. Restore `<id>`'s statblock from a snapshot previously stashed at vars.&lt;stash_path> by `!ent transform` or `!ent replace`. After a transform the statuses that came with the form go and the rest stay (the stash's aren't re-added); after a replace the stash's statuses come back as a replace would bring them. Kept vars and `on_transform` apply as for a transform; `on_transformed` fires with transform_kind `revert`. HP carries per the `transform_hp_mode` rule. The stash var is consumed.
- `!ent revive <corpse_id>`  
  Resurrect a stored corpse by its id: respawns the entity at the corpse tile, runs 'default_revive_function_effects', fires on_revive. The id is a CORPSE id (see `!list` Dead: section), not a live entity. Command equivalent of the revive() formula primitive.
- `!ent set_var <id> <key> <value> [bypass_clamp=yes]`  
  Set a value in the entity's vars. &lt;key> supports dotted paths (e.g. '!ent set_var adventurer inventory.sword.damage 10' creates inventory/sword sub-dicts as needed); value auto-coerces int/float/string, and a JSON object or list is stored as data (`!ent set_var horse slots {"back": {"capacity": 2}}`). Fires `on_var_created` for any newly-created path levels and `on_var_changed` if the value differs from before. The catch-all `on_var_written` also fires alongside each. Optional bypass_clamp=yes skips clamp evaluation for this write — use for overheal effects or deliberate GM overrides.
- `!ent set_vars <id> [key=value ...] [bypass_clamp=yes]`  
  Set several vars in one command and one undo entry: `!ent set_vars hero hp=20 mana=5 inventory.gold=12`. Values coerce like set_var; quote one with spaces (note="hello world"); a value may be a $() formula. Applied in order and all-or-nothing: if any write is refused, nothing is set. Accepts `group:NAME`.
- `!ent share <<path[,path]> <eid> <eid ...> | list [<eid>]>`  
  Several units hold a var as one: `!ent share hp,max_hp ann bob` makes one pool of the twins' hp, `!ent share ammo.shells gun crew` one ammo box. A change on any of them (damage, a formula, a command) is a change on all, and each one's own hooks run for it. The tightest of their clamps holds, each read on its own unit: name `max_hp` too when the maximum is one as well. It starts at the value of the first unit named that has one. Naming a unit that already shares it adds the others to its share. A unit that leaves the match leaves the share, the others keep the value; a revive joins it again. A blast over several sharers takes from the pool for each (rule shared_pool_hits). A clone, template or prefab keeps the shares between the units it holds, among the copies. What the engine keeps for each unit (its team, body, size, seats) isn't shared. `list` shows the shares; formulas: var_share(path, ids), var_sharers(eid, path).
- `!ent spawn_from_var <holder> <path> <x> <y> [map=<map>] [id_prefix=<prefix>]`  
  Bring a unit stored in a var onto the map (W18, the command twin of summon_from and the reverse of `!ent store_entity_into_var`): the unit-shaped dict at `<holder>`'s `<path>` becomes a new unit at (x, y), which must be free with room for its whole body. on_entity_spawned fires and the summon budget applies, as for any summon; the stored dict stays where it is.
- `!ent status <id> <add <name> | remove <name> | info <name> | set <name> <path> <value> | unset <name> <path> | clear | list>`  
  Manage an entity's statuses. Each status name maps to its own data dict — the 'what X does is stored in X' design rule. Actions: `add <name>` (idempotent, empty data), `remove <name>` (drop the whole status), `clear` (wipe all), `list` (names + field summary), `info <name>` (pretty-print one), `set <name> <path> <value>` (write a field — dotted path, value parses true/false/int/float/str), `del <name> <path>` (remove a field, pruning empty parent dicts). The engine recognizes ONE convention: `skips_turn: true` on any active status causes the bearer's turn to be skipped (see SCENARIO 240). All other data is GM-defined — auto-decay etc. is configured via the status_tick_when / status_tick_formula rules.
- `!ent store_entity_into_var <src_id> <dest_id|store> <dest_path>`  
  Snapshot `<src_id>` into a summon-ready template dict (id and position stripped) and store it at `<dest_id>`'s vars.&lt;dest_path> (or in a store: `team:red`, `zone:pit`, `map:main`, `match`). The ergonomic way to build a summon blueprint: configure a real entity, then capture it into the summoner's vars (or a tile via formulas). Afterwards a formula can instantiate copies with `summon_from('<dest_path>', x, y)` (template on `self`) or `summon(var_get('<dest_id>','<dest_path>'), x, y)`. Alias: `store_entity`.
- `!ent swap <id1> <id2>`  
  Atomically exchange the positions of two entities (bypasses the occupancy check, since they occupy each other's cells). Fires on_exit/on_enter/on_stop and on_entity_moved for both. Command equivalent of the swap_entities() formula primitive.
- `!ent tp <id|group:NAME> <x> <y> [<map>] [map=<map>] [near=<r>]`  
  Teleport entity to an absolute cell (requires free cell). A map name (or `map=<name>`) moves it to that map with its whole body (parts, riders, segments, auras); the hooks see from_map / to_map and on_entity_changed_map fires. A `group:NAME` target (#604) keeps the group's shape: the top-left corner of the box around its members' bodies lands on the cell and each member keeps its offset. All or nothing: a member that would land off the map, on a unit that stays or on a tp-blocked cell refuses the whole teleport, naming each such member; `near=<r>` instead takes the nearest corner within r cells where everyone fits. Members ignore each other's cells; riders and body parts follow the group-walk rules (mount_group_move_mode); the members must stand on one map. Formula: group_tp(group, x, y).
- `!ent transfer <id> <dest_match> [x y] [map=<map>]`  
  Like `!ent copy`, but the unit LEAVES this match (removed, not killed): it moves to the other match with its parts.
- `!ent transform <id> <template_ref> [stash_path]`  
  Polymorph `<id>` into a statblock template — swaps name, vars (incl. actions + footprint), passives, clamps and body parts, while KEEPING the entity's id, position, facing, team, turn-order slot and statuses. `<template_ref>` is a dotted var path on the entity (store one with `store_entity_into_var`, then transform into it), a live entity id to snapshot, or one of the server's templates (`!ent transform hero wolf was`). Statuses: the unit keeps its own and gains the form's (one it already holds takes the form's as an application through its stack mode, resistance skipped); one the new form is immune to goes. A status's `on_transform` (`!status on_transform`) keep / drop overrides that, immunity excepted. The reply lists the statuses kept, gained, stacked and lost. A body part on the same part-name path in both forms passes its statuses to the new part the same way. Vars named by the `transform_keep_vars` rule or the unit's `__transform_keep_vars` list keep their values. HP carries per the `transform_hp_mode` rule (default: preserve %). Pass `[stash_path]` to save the pre-transform statblock at vars.&lt;stash_path> so `!ent revert` can restore it — stash paths are ordinary vars, so transforms stack. `on_transformed` fires (transform_kind `transform`). `!ent replace` keeps only the form's statuses.
- `!ent unset_var <id> <key>`  
  Delete a variable from e.vars and fire `on_var_removed` for every level of the removed subtree (bottom-up: leaves first). Supports dotted keys for nested dicts. **Vital variables** (HP/MaxHP/initiative equivalents defined by the game system) are protected and cannot be deleted. To remove without firing events, use !ent unset_var_silent.
- `!ent unset_var_silent <id> <key>`  
  Escape hatch: remove a variable WITHOUT firing any var hooks. Use sparingly — passives watching the path won't observe the removal. Useful for cleanup operations where cascading effects would be unwanted (e.g. resetting an entity between scenarios). Vital variables are still protected from deletion.
- `!ent unshare <path[,path] | all> <eid ...>`  
  Take units out of a shared var (`!ent share`), or out of every one they share (`all`). Each keeps the value it holds now; the others go on sharing. Formula: var_unshare(path, ids).
- `!ent var_add <id> <path> <n>`  
  Add n to a number var (`-n` subtracts), making it n when absent: the command twin of var_add. A player's goes to the approval queue like any write.
- `!ent var_copy <id> <path> <dest_id> <dest_path>`  
  Copy a var or a whole subtree to another unit or path and keep the source, the command twin of var_copy.
- `!ent var_move <id> <path> <dest_id> <dest_path>`  
  Move a var or a whole subtree to another unit or path (hand an item over: `!ent var_move hero inventory.potion ally inventory.potion`), the command twin of var_move. The source goes; var hooks fire on both units.
- `!ent why <id>`  
  #408 (hosts): why a unit counts as alive or not and what would kill it: the alive_condition rule or the built-in test and its result, its hp, the death condition it is judged by (the rule, its own `__death_condition`, the mode) and its result now, indestructibility and why, a body part's destroyed latch, a death check held by a death under way, and what its death leaves.

## !eval

`!eval [--trace] [--as <eid>] "<formula>" | !eval show [--as <eid>] "<formula>" | !eval [--trace] --as-passive <eid> <pid>`

Evaluate a formula against the active match (for testing). `this` = current-turn entity. By default `self` is unbound; pass `--as <eid>` as the first two args to bind `self` (and entity[self]) to that entity, so you can test passive bodies interactively. Or pass `--as-passive <eid> <pid>` to look up an existing passive's formula and run it with `self` bound to `<eid>` — checks the entity's passives first, then global passives. Supports assignments and multi-statement bodies; if the source ends with an expression, its value is returned. Quotes around the formula are optional, here and in every command that ends in a formula: without them it is taken as typed. `--trace` (first) lists what the formula did, in order: each `entity[x].path` / `match.path` / `zone[x].path` (and the other stores') read with its value, and every var write and delete the eval caused (old → new), including those made through functions and by the passives they set off (marked ↳). `!eval show "<formula>"` works it out step by step: `roll('1d20') + str + 2`, `14 + 3 + 2`, `19`; of a program, its last line and its locals.

## !find

`!find [dead|all] <predicate> [<predicate> ...] [show:<csv>] [sort:<var>] [sum|avg|min|max:<var> ...] [count|ids]`

Query entities by AND-ed predicates. A leading `!` negates a predicate (`!status:stunned`; `!team=red` also matches units with no team, `team!=red` needs one) and `|` gives alternatives, any of which may match (`team=red|team=green`); an alternative that isn't a predicate on its own reuses the previous one's key: `team=red|green`, `status:burn|poison`. `!` covers the whole word: `!team=red|green` = on neither team. Predicate forms: `var=value`, `var!=value`, `var<value`, `var<=value`, `var>value`, `var>=value` for vars (`name=Goblin` for the name, `id=gob|gob2` for unit ids; `hp > 5` with spaces, and a comma or `and` between two, read the same); `status:NAME` for a status flag; `group:NAME` for group membership; `action:NAME` for discoverable-action availability; `tag:<filter>` for the units whose tags match a tag filter (`tag:undead`, `tag:animal,beast` = either, a quoted expression `"tag:(animal and not undead)"`); `size:<category>` for the units whose body's total size is in that category (`size:large+` = large or above, `size:medium-` = medium or below); `map:NAME` for the units on a map; `near:<eid>:<radius>` (units on that unit's map) and `within:<x>:<y>:<radius>` (on the map a `map:` word names, else this channel's map) for spatial range (footprint-aware nearest-cell, Chebyshev). Dotted var paths walk nested dicts (`inventory.sword.damage>5`). DISPLAY: `show:<csv>` appends chosen var values to each row (`show:hp,mp`) — the special column `status` (or `statuses`) lists the entity's STATUSES instead of a var, annotated `name(level)` above level 1; `sort:<var>` orders the results by a var (append `:desc` for descending, e.g. `sort:hp:desc`) — both read dotted paths. Example: `!find team=red hp<20 status:bleeding near:boss:3 show:hp sort:hp` lists every red-team entity below 20 HP that is bleeding AND within 3 cells of `boss`, showing each one's hp, lowest first. OUTPUT: a bare `count` prints only the number of matches; a bare `ids` prints the matching ids space-separated, ready to paste into another command (`!find team=red ids`). A leading `dead` searches the corpses instead (their snapshot's vars, statuses, tags, groups; `near:` / `within:` from every cell of the body; `action:` refused), `all` the units then the corpses. `sum:<var>`, `avg:<var>`, `min:<var>` and `max:<var>` print the count and that total over the matches' numbers instead (`!find team=red sum:hp`; text and missing vars are left out). `chain:<eid>:<count>[:<max_jump>]` (W18, chain_targets) matches the units a chain-lightning bounce from `<eid>` reaches, each the nearest to the link before within max_jump cells, listed (and swept by `!foreach`) in chain order: `!foreach chain:mage:4:3 ; ent damage $id 5`. A chain bounces only through units the channel's view sees. `zone:NAME` matches the units with a cell in the zone (a corpse: a cell of its body), `part_of:<eid>` the unit's body parts (parts of parts too, destroyed ones included), `riding:<eid>` the units mounted on it (`riding:<eid>:<slot>` one seat), `sees:<eid>` the units it sees (range, line of sight, stealth; under a team view only your own team's units may be asked about). `where:"<formula>"` matches where a read-only expression holds with self = the unit (a corpse: its id, read with corpse_var): `!find where:"entity[self].hp * 2 <= entity[self].max_hp"`. It reads private vars as missing, is host-only under `inline_args_access host`, is read after the other words and at most selector_formula_checks times (an owner limit); a unit it fails on is no match, named in a ⚠️.

## !foreach

`!foreach [dead|all] <predicate> [<predicate> ...] ; <command> [; <command> ...]`

Run one or more commands for every entity matching a `!find` selector. The selector (same predicates as `!find`: `var=value`, `status:NAME`, `group:NAME`, `action:NAME`, `near:<eid>:<radius>`, `within:<x>:<y>:<radius>`) comes before the first bare `;`; a leading `dead` sweeps the corpses (`$id` the corpse's id, `$x $y` where it lies), `all` the units then the corpses. After it, one OR MORE commands (separated by further bare `;`) run once per matching entity, all commands for one entity before moving to the next. Per-entity tokens substituted in each command: `$id`, `$name`, `$x`, `$y`, `$team` (the entity's team), `$map` (its map), `$i` (1-based index in the matched set), `$n` (total match count). Matches are resolved BEFORE any command runs, so mutating the board mid-loop won't change the target set. The whole sweep is ONE undo entry; a per-entity `❌` is reported and the loop continues. Example: `!foreach team=red near:boss:2 ; ent damage $id 5 ; ent set_var $id hit $i`. ACCESS is derived from CONTENT: a sweep whose every inner command is read-only (`!foreach team=red ; ent info $id`) is player-available, since it carries no more authority than running those commands one at a time; if ANY inner command mutates, the whole sweep is host-gated and a player's invocation queues for approval as usual. The check is default-deny — an alias, a `$`-token in the command/subcommand position, or a nested `batch`/`run`/`macro`/`eval`/`foreach` all count as mutating, so spell read-only commands out. CELL SWEEPS: `cells:` words sweep cells instead of units, `$x $y $map $i $n` substituted: `cells:<x1>:<y1>:<x2>:<y2>`, `cells:zone:<name>`, `cells:tag:<filter>` (the tile's tags), `cells:all`, `cells:free` (no unit stands there); they AND together, `!` takes one away, and `map:<name>` picks the map (else a zone word's, else this channel's): `!foreach cells:zone:gas cells:free ; zone place fire $x $y`. A cell sweep takes no unit words and no `$id`; at most formula_cell_limit cells and macro_step_limit commands.

## !func

`!func <def|remove|list|info|describe|rename> ...`

Define reusable formula functions callable by name from any formula on the active match. A function has a name, an ordered list of parameters, and a body (a full formula program — statements plus an optional trailing expression whose value is the return value). Inside the body, parameters are bound as plain identifiers and entity[self]/entity[this] resolve against the CALLER's context (functions are inline macros, not isolated frames). Functions may call other functions and recurse (bounded by the formula_function_recursion_limit rule). Subcommands: def, del, list, info, describe, rename.

- `!func def <name> <params> <body>`  
  Define (or overwrite) a formula function. `<params>` is a single token: comma-separated parameter names (e.g. `raw,armor`), or one of `-` / `none` / empty-string for no parameters (a body alone, `!func def coin "chance(50)"`, has none either). `<body>` is the rest of the line — a formula program whose trailing expression (if any) is the return value; a body ending on an if / elif / else returns the trailing value of the branch that ran, and `return value` ends the body with that value anywhere. Example: `!func def mitigated raw,armor "max(raw - armor, 0)"` then call it from any formula as `mitigated(entity[self].atk, 3)`. The body is validated at definition time; parameters and the function's own name (for recursion) are in scope. Redefining an existing name overwrites it.
- `!func describe <name> [<text ...> | -]`  
  Read, set (`<text>`) or clear (`-`) what a function does in your words (#273, at most 500 characters): `!func list` shows its first line, `!func info` and `!help function <name>` all of it. Redefining the function keeps it.
- `!func edit <place ...>`  
  Open a stored text in an editor: `!edit function <place ...>` (`!help edit`).
- `!func history <name> [<n>]`  
  The earlier versions of a formula function, newest first, each with the edit that replaced it, who made it and when; with a number, that version in full beside the definition as it stands. A command that changes or removes one keeps the version it replaced (an undo too), up to definition_history_limit.
- `!func info <name>`  
  Show a formula function's full signature and body.
- `!func list`  
  List all formula functions on the active match with their signatures and a body snippet. Use `!func info <name>` for the full body.
- `!func remove <name> [confirm]`  
  Delete a formula function. While stored formulas of the match still call it (or hand its name to map_with / filter_with / sort_by), the delete is refused naming them, and `confirm` deletes it anyway (they then fail at their next run). Calls the formula index can't follow (a name built at run time) are counted after the delete.
- `!func rename <name> <new_name> [templates=yes]`  
  Rename a formula function and rewrite its calls in every stored formula of the match (the formula index, #492): calls, its name handed to map_with / filter_with / sort_by, its own recursive calls; whole words in macro and alias text are rewritten and listed apart. Quoted mentions elsewhere and calls the index can't follow (a name built at run time) are listed and left as written. Server templates and prefabs naming it are listed; `templates=yes` rewrites those you may edit (old versions go to the trash). One undo step.
- `!func revert <name> [<n>]`  
  Bring back an earlier version of a formula function (`!func history <name>` numbers them; the newest one without a number), a removed one too. The version it replaces is kept in its place; an undo step.

## !gclamp

`!gclamp <add|remove|list> ...`

Manage system-level default clamps (stored in the active match's game system's `default_clamps` rule). Apply to every entity in matches using this system. See `!gclamp add` for full syntax.

- `!gclamp add <path> [max=N|varpath] [min=N|varpath] [mode=soft|hard]`  
  Add a system-level default clamp (persists on the GameSystem; applies to every entity in matches using this system). Syntax identical to !clamp add but without the &lt;eid> argument.
- `!gclamp list`  
  List default clamps for the active match's game system.
- `!gclamp remove <path>`  
  Remove a system-level default clamp. Aliases: del, rm.

## !gpassive

`!gpassive <subcommand> ...`

Manage global (match-level) passives. Each global passive fires once per entity in turn order on each matching hook event — `self` = the entity being iterated, `this` = current-turn entity.

- `!gpassive add <passive_id> <when> [target=PATH] [scope=exact|children|deep] [priority=<n>] [extra_turns=on|off] [joiners=on|off] [group_turns=on|off] [condition=<expr>] "<formula>"`  
  Add a global passive. Fires once per entity in turn order on the given hook (or hooks, joined by commas: `on_turn_start,on_revive`). Inside the formula: `self` = the entity being iterated, `this` = current-turn entity. For VAR HOOKS (on_var\_\*) target+scope filter which events fire this passive: target=PATH (e.g. `inventory` or `inventory.sword`; empty=root); scope=exact (fires only on exactly this path), children (one segment deeper), or deep (this path or any descendant). Defaults: target=root, scope=deep (catches every var-event).
- `!gpassive condition <passive_id> [<expression ...> | -]`  
  #461: an expression read before the passive's formula, with the same bindings (this_passive and this_passive_unit too); false skips the run without a line. No expression shows it, `-` clears it.
- `!gpassive data <passive_id> [<path> [<value ...> | -]]`  
  #10: the passive's own data (`this_passive` in its formulas, passive_get / passive_set), shared by every unit it fires on; the data it keeps per unit is `this_passive_unit`. No path shows the data, a path alone one value, `<path> <value>` writes it (a JSON list / dict, or a word as `!ent set_var` reads it), `<path> -` deletes it.
- `!gpassive disable <passive_id|all>`  
  #55: switch a global passive off (`all` = every one). A disabled passive stays listed (marked `(off)`) and saved and fires on nothing; the formulas passive_enable / gpassive_enable / team_passive_enable do the same.
- `!gpassive edit <place ...>`  
  Open a stored text in an editor: `!edit global <place ...>` (`!help edit`).
- `!gpassive effect <passive_id> add <name> <effect> [<field>=<value> ...] | !gpassive effect <passive_id> remove <name> | !gpassive effect <passive_id> list | !gpassive effect <passive_id> clear`  
  #624: sprite effects (`!help effects`) drawn in images on every unit the passive is on while it is there (a global passive: every unit). Same grammar as `!ent effect`; a condition reads with self = the unit.
- `!gpassive enable <passive_id|all>`  
  #55: switch a global passive on (`all` = every one). A disabled passive stays listed (marked `(off)`) and saved and fires on nothing; the formulas passive_enable / gpassive_enable / team_passive_enable do the same.
- `!gpassive extra_turns <passive_id> <on|off|default>`  
  Whether this passive fires on an extra turn's on_turn_start / on_turn_end (#224): on, off, or default (the extra_turn_passives rule decides).
- `!gpassive group_turns <passive_id> <on|off|default>`  
  Whether this passive's on_side_start / on_side_end fire for a group extra turn (#653): on, off, or default (the group_turn_side_hooks rule decides).
- `!gpassive hooks`  
  List the available passive hook names.
- `!gpassive info <passive_id>`  
  Show full info (hook + formula source) for a global passive.
- `!gpassive joiners <passive_id> <on|off|default>`  
  Whether this passive's on_turn_start fires for a unit joining the acting side mid-turn (team turns): on, off, or default (the side_joiner_turn_start rule decides).
- `!gpassive list`  
  List all global passives in the active match.
- `!gpassive priority <passive_id> <n>`  
  Set a global passive's priority (higher runs first within one hook firing, across global, team and own passives; default 0).
- `!gpassive remove <passive_id>`  
  Remove a global passive. Aliases: del, rm.

## !healing

`!healing <step|explain|last> ...`

The healing pipeline (#25), the damage pipeline's twin: giver steps, then receiver steps, then each pool raised once (`heal`, `!ent heal`). Bare `!healing` lists the steps.

- `!healing explain <giver | -> <target> <amount> [pool=<var>] [tags=<a,b>] [packet_tags=<a,b>]`  
  Run a healing packet as a forecast (nothing changes) and list each step: the components before and after it, steps skipped (no match) or failed, the raw and the taken amounts per pool. Names steps and filters, never formula text. Hosts only.
- `!healing last <unit> [given]`  
  The last healing packet the unit took (`given`: the last one it given), as saved with the match: who, the source, the components after the steps, the amounts per pool. Hosts only.
- `!healing step <list | info <name> | add <name> [side=<side>] [filter=<tags>] [before=<step> | after=<step>] [desc=<text>] <formula> | edit <name> [side=<side>] [filter=<tags>|-] [desc=<text>|-] [before=<step> | after=<step>] [<formula>] | move <name> <before=<step> | after=<step>> | rename <name> <new_name> | remove <name>>`  
  The match's healing steps, in run order: every first-side step, then every second-side one (sides giver / receiver; default the second). A step runs once per packet on the components its tag filter matches (their tags, the packet's tags and `pool:<var>`; no filter = the healing_step_default_filter rule). Its formula edits them: `for c in components: c.amount = c.amount * 2`, or the step\_ functions (step_scale, step_add, step_reduce, step_mods, step_move, step_new, step_drop, step_total). `before=` / `after=` place it among its side's steps; `edit` changes what it names (`filter=-` clears). The system's steps (`!system healing`) are copied into each new match; `!match sync healing` takes them later.

## !help

`!help [command [sub]] | !help find <word> [word ...] | !help rule <rule ...> | !help tag [<tag>] | !help size [<unit>|<number>] | !help effects | !help function <function> | !help functions [reads|changes|pure|loopable]`

Show command usage. Try `!help ent` or `!help ent move`. `!help find <word> [word ...]` searches every command, subcommand, formula function and gamerule (name and description, all words must match) and shows each matching rule's current value on this match. `!help tag [tag]` shows a tag's description from the tag vocabulary of this channel's game system (`!system tags`), or lists the declared tags. `!help size` shows this match's size categories with their ranges, `!help size <unit>` a unit's own and total size and what makes up the total, `!help size <number>` the category of a number. `!help effects` lists the sprite effects (#624) and their fields. `!help rule <rule>` shows one gamerule in full: description, allowed values, default, its value on this channel's match and the system in the inheritance chain that sets it. `!help function <name>` shows a formula function's signature, description and whether it reads or changes the match, works in `$()` and can be looped over (or one of this match's `!func`s); `!help functions [kind]` lists them. (`!help find` alone is the help for the `!find` command.)

## !history

`!history <list|save|note|delete|restore|undo|export|import|diff> ...`

Per-match save &amp; undo system. Three flavors of autosave are taken automatically — round-start (after on_round_start hooks), turn-start (after on_turn_start hooks), and pre-command (before each mutating command). Plus manual saves (`!history save <name>`) which never auto-prune. Retention and confirmation thresholds are set on the active game system via the `autosave_*` and `undo_confirmation_*` rules.

- `!history diff <selector_a> [<selector_b>]`  
  Compare two snapshots, or a snapshot with the board as it stands (`now`, also what a left-out second one means), and report entity-level changes. Selectors use the same syntax as `!history export`: manual:&lt;name> (or the name alone), round:&lt;N>, turn:&lt;seq>, command:&lt;seq>, latest:&lt;kind>. The diff is direction-aware (`a -> b`) so swapping the arguments inverts adds and removes.
- `!history export <selector> <path> [overwrite]`  
  Write one snapshot to a JSON file. Selectors: manual:&lt;name>, round:&lt;N>, turn:&lt;seq>, command:&lt;seq>, latest:round, latest:turn, latest:command.
- `!history import <path> [as <name>]`  
  Read a snapshot JSON and add it to manual saves on the active match. `as <name>` overrides the imported label; otherwise the snapshot's existing label is used. The imported snapshot is always categorized as manual regardless of its original kind.
- `!history list [rounds|turns|commands|manual]`  
  Without an argument: one-line summary of each save category. With a category argument: detailed listing of that category.
- `!history note <text ...>`  
  Label the latest snapshot (an autosave or a manual save) with a note, one line: `!history list` and the undo previews show it beside the snapshot, so a later undo knows what it goes back to ("before the dragon fight"). A new note replaces the old one; `-` clears it.
- `!history remove <name>`  
  Drop a manual save by name.
- `!history restore <name> [confirm] [bindings=keep|revert] | !history restore <name> unit=<eid> [here] [preview]`  
  Replace the active match state with the named manual save's state. Always requires `confirm` because the autosaves taken after the manual save's point will be erased. Channel bindings follow the undo_channel_bindings_mode rule unless `bindings=` overrides it. `unit=<eid>` brings back one unit and its body parts and leaves the rest of the match as it is (see `!help undo`).
- `!history save <name>`  
  Create or overwrite a named manual save bookmarked at the current state. Manual saves never auto-prune; delete them explicitly with `!history remove <name>`.
- `!history undo turn [N] [confirm|preview] [bindings=<keep|revert>] [unit=<eid>] [here] | !history undo round [N] [confirm|preview] [bindings=<keep|revert>] [unit=<eid>] [here] | !history undo command [N] [confirm|preview] [bindings=<keep|revert>] [unit=<eid>] [here] | !history undo to round <X> [confirm|preview] [bindings=<keep|revert>] [unit=<eid>] [here]`  
  Roll the match back to an earlier autosave. Add `preview` to see the changes the undo would make (a diff from now to that save) without restoring anything. N defaults to 1 for the turn/round/command forms; `undo to round X` jumps directly to that round's start. Confirmation thresholds are configurable via the undo_confirmation\_\* rules. Channel bindings follow the undo_channel_bindings_mode rule; add `bindings=keep` or `bindings=revert` to override it for one undo. `unit=<eid>` takes one unit back instead of the match (see `!help undo`).

## !host

`!host <add|remove|list|access> ...`

Manage the active match's host list. The match's CREATOR is its owner — full command privileges and the sole manager of this list. `add <user>` appoints a co-host (same command privileges, but they can't manage hosts); `remove <user>` revokes one; `list` shows everyone. On Discord, `<user>` is a mention or user id; at the CLI it's any string identity (see `!as`). Non-host commands against the match are held for host approval (see `!approve` / `!deny`).

- `!host access <set <cmd> <level> [once] | clear <cmd> | list> [user=<player>] [role=<role>] [turns=<n>] [until=round_end]`  
  Per-match overrides of the command-access gate (owner only). With `user=<mention or id>` an override applies to that player only and wins over the match-wide ones: `!host access set ent all user=@bob` lets bob run `!ent` without approval while everyone else still needs it. Stored by user id, so a nickname change keeps it. `role=<mention, id or name>` makes it apply to that role's members, after a player's own override and before the match-wide ones; a member of several such roles gets the most open level. Stored by role id, so renaming the role keeps it. `set <cmd> <level>` keys on a command ("find") or command+sub ("ent dump"); levels: all / host / host_only / owner. Tighten a normally-free read so it needs host approval in a fog-of-war / invisibility match, or loosen a gated one. These override the system command_access rule and survive rule refreshes. `clear <cmd>` removes one; `list` shows them all. An override set can run out (#466): `turns=<n>` after n turn changes, `until=round_end` at the end of this round (not under ATB), `once` after the first command it lets a non-host run that changes the match (a refused command or a read doesn't spend it): `!host access set "ent tp" all once user=@bob`.
- `!host add <user>`  
  Appoint a co-host (owner only). On Discord pass a mention or id.
- `!host list`  
  Show the match owner and co-hosts.
- `!host remove <user>`  
  Revoke a co-host (owner only). The owner can't be removed.

## !list

`!list [full] [as=<team>]`

List entities (turn order) from this channel's POV, plus a Dead: section of corpses when show_corpses_in_entity_list is enabled. `!list full` (host-gated) ignores visibility; `as=<team>` (host-only) previews what that team sees.

- `!list autoupdate [on|off] [reserve=<n>]`  
  Discord: a board of this roster that refreshes itself after every change, read as the channel's players read `!list`. It posts its messages once (`reserve=`, else the rule autoupdate_reserved_messages) and fills them from the top.

## !log

`!log [n] [type=<t,...>] [who=<unit>] [round=<n|a-b>] [by=<user>] | !log add <text ...> | !log clear | !log format [<type> [<template>]]`

Show the active match's event log (the combat log). `!log` or `!log <n>` shows the most recent n entries (default 20), rendered via each event type's template; `type=` (a comma list), `who=` (a unit's id or name), `round=` (N or A-B) and `by=` (who ran the command) filter them, and an entry names who ran its command when the command_attribution rule includes `log`. `!log clear` empties it. `!log format` lists the per-type templates; `!log format <type> <template>` overrides one (placeholder syntax like entity_line_format); `!log format <type>` resets it to the built-in default. What gets recorded is governed by the event_log_enabled / event_log_events / event_log_retention rules.

- `!log add <text ...>`  
  Write an entry of your own into the event log (a ruling, a note: `!log add the bridge collapsed`), as log() does from a formula: the `custom` type, shown by `!log`. Nothing is posted.
- `!log clear`  
  Empty the active match's event log.
- `!log format [<type> [<template>]]`  
  List the per-type render templates, or override/reset one. `!log format` lists; `!log format <type> <template>` sets an override (persists on the game system); `!log format <type>` resets it to the built-in default.

## !macro

`!macro <set|run|step|list|show|describe|remove|rename|copy> ...`

Reusable named command sequences (a step up from !batch/!run). `set <name> <commands>` stores a macro — commands separated by `\n`; lines may use $1/$2/... and $@ for run-time args (a `$N` past the args given becomes empty text; test an optional one with `if "$3" != ""`), `${2:5}` for an arg with a default (used when it is missing or empty), and named args: a body that uses `$count` (or `${count:3}`) takes `count=<value>` from the run line (a `key=value` token the body never names stays positional; a `$name` with no such arg is left as written). CONTROL FLOW: a line `if <formula>` / `elif <formula>` / `else` / `end` branches on a READ-ONLY formula (truthy = run the block); `repeat <count>` / `end` loops a block `count` times (count is a read-only formula too), with `$#` = the current 1-based iteration. Blocks nest. `let <name> = <formula>` (read-only; a `$( )` around it is accepted) sets a value later lines read as `$name` / `${name}` (it shadows a named arg; a nested `!macro run` doesn't see it); `stop [text]` ends the macro (printing the text), `fail [text]` ends it as a refusal, so an enclosing strict batch stops. `run <name> [args...]` substitutes the args and runs the macro as ONE undo entry (leading `!` optional; blank / `#` lines skipped; a line that is a command, not a directive, may start with `!`: `!stop` runs an alias named stop). A refused line names its position (`❌ macro `m` line 2 (`!ent hp x 5`): ...`; `show` numbers the lines). `step <name> [args ...]` runs the next step of a cue list: each `cue <title>` line starts a step (without cue lines each top-level line or block is one), the pointer and the `let` values saved with the match; `step <name> status` shows the next step, `reset` / `<n>` move the pointer, a step that fails stays next, `stop` finishes the list, and `set` starts it again. Loops are capped by macro_repeat_limit / macro_step_limit. Also: list / show &lt;name> / describe &lt;name> [&lt;text> | -] / remove &lt;name>. Per-match, serialized.

- `!macro copy <name> <new_name>`  
  Copy a macro under a new name, to make a variant.
- `!macro describe <name> [<text ...> | -]`  
  Say in words what a macro does; `-` clears it.
- `!macro edit <place ...>`  
  Open a stored text in an editor: `!edit macro <place ...>` (`!help edit`).
- `!macro history <name> [<n>]`  
  The earlier versions of a macro, newest first, each with the edit that replaced it, who made it and when; with a number, that version in full beside the definition as it stands. A command that changes or removes one keeps the version it replaced (an undo too), up to definition_history_limit.
- `!macro list`  
  The macros of this match.
- `!macro remove <name> [confirm]`  
  Delete a macro.
- `!macro rename <name> <new_name> [templates=yes]`  
  Rename a macro. Other macros and aliases running it (`macro run old`) are rewritten; what could only be guessed is listed and left. `templates=yes` rewrites the server's templates and prefabs too.
- `!macro revert <name> [<n>]`  
  Bring back an earlier version of a macro (`!macro history <name>` numbers them; the newest one without a number), a removed one too. The version it replaces is kept in its place; an undo step.
- `!macro run <name> [args ...]`  
  Run a macro with its arguments, as one undo step.
- `!macro set <name> <body ...>`  
  Store commands under a name, one a line, with `$1`, `$name`, `if`, `repeat`, `let` (`!help macro` has them all).
- `!macro show <name>`  
  One macro's lines, numbered.
- `!macro step <name> [status | reset | <n> | args ...]`  
  Run the next step of a macro used as a cue list; `status` shows it, `reset` or a number moves the pointer.

## !map

`!map [full] [as=<team>] [hide=<layers>] [legend=on|off] [coords=on|off] [map=<map>] | !map cell <x> <y> [for=<eid>] | !map preview <burst|cone|line|rect> ... | !map ent_sight <eid> | !map pan <dir> [n] | !map center <eid|x y> | !map view <x y|reset> | !map legend on|off | !map resize <w> <h> [anchor] | !map color on|off | !map teamcolor <team> <color> [ascii=<name>] [style=<style>]|clear|list | !map colors`

Render the ASCII map for the active match, from this channel's POV. On large maps a per-channel VIEWPORT shows a window you pan: `!map pan <up|down|left|right> [n]` (exact n tiles), `!map center <eid>` or `!map center <x> <y>` (camera to an entity/coord), `!map view <x> <y>` / `!map view reset` (set/clear the top-left). The viewport engages when either grid dimension exceeds viewport_width/height (default 28), on Discord by default (viewport_mode rule). `!map legend on|off` toggles a glyph→meaning key under the map. `!map preview burst|cone|line|rect ...` (a point is `x y` or a unit's id, read at its aoe_origin cell; `burst from=<eid> <r>` measures from the unit's whole body, as unit distances do) shows the cells an area shape would cover (marked with the preview_glyph rule's character on cells without a unit; graphics surfaces draw translucent squares above units, colour/opacity from the preview_color / preview_opacity rules or `color=` / `opacity=`) and lists the visible units inside — nothing happens to them. `!map ent_sight <eid>` marks the cells that unit sees right now (range + line of sight from its whole body, like can_see) and lists the units it sees; under a team POV players may ask about their own team's units only. `!map full` (host-gated) forces the omniscient view; `as=<team>` (host-only) previews what that team sees (`as=omniscient` = everything), without binding a channel. `!map cell <x> <y>` describes one cell as players read it (#526: its units, the tile's and each zone's description, its corpses); `!map cell <x> <y> full` (host-gated) reports everything at one cell the channel can see — units, tile data, zones, corpses, and where its movement / sight block settings come from; `for=<eid>` adds whether the cell blocks that unit (hidden layers are left out), and `dir=<dir>` judges it for a step entering the cell that way (the block conditions' move_dir / from_x / from_y: a one-way door). `!map resize <w> <h> [anchor]` (host-gated) changes the grid size. `!map color on|off` / `!map teamcolor <team> <color> [ascii=<name>] [style=solid|dashed|dotted|double]` (clear/list; `style=`: how images draw the team's outlines, so teams tell apart without colour) / `!map colors` control colors (a colour is a text or CSS colour name, #rrggbb / #rgb or [r, g, b]; images draw it as it is, the text map as its `ascii=` / `ascii_color` name or the nearest text colour). GRAPHICS: `!map background <key> [stretch|tile|center]` / `clear` (host-gated) sets the map's background sprite (a map var); `!map scene` prints a textual summary of the graphics render model; `!map image [full]` posts a rendered PNG of the scene (Discord-only surface hook; `full` host-gated). `!map border on|off` / `color <name>` / `opacity <0-100>` / `clear` (host-gated) overrides the grid-line border rules for one map, in its map vars (borders draw above the ground, below tiles/entities). MAPS: `!map new|list|delete|rename|copy|use`; `!map attach <map> <eid>` makes a unit carry a map (a map vehicle: a ship's deck, a building's interior), `!map detach <map>` frees it; `!map var set|get|del|list` keeps free-form data per map, host-gated like `!match var` (the setting vars — fog, fog memory, background, borders, hidden layers — take the same values as their commands). `!map mode text|image` (host-gated) sets the per-match default render mode — `image` makes a plain `!map` and the auto-update board render graphically on Discord (text surfaces fall back to ASCII). Sprites are a parallel layer for gui.py / Discord image attachments — ASCII is unaffected.

- `!map attach <map> <eid> [as=<role>]`  
  Make a unit carry a map (a map vehicle: a ship's decks, a building's interior; a unit may carry several). `as=<role>` (#509) names the map's role on the unit (`deck`, `hold`), default the map's name less the unit's `<id>_` prefix; a template or prefab rebuilds the map as `<new unit id>_<role>`, and `inner_map(eid, role)` finds it on any copy. The map moves with it (on_map_vehicle_moved fires for its units), its units are ejected beside it when it leaves, and its death follows map_vehicle_death_map. Boarding is yours to compose: give units a `board` action that checks the distance and calls `move_entity(self, x, y, map=get(inner_maps(target), 0))`, and put a hatch tile on the inner map whose on_enter moves the unit back out: `move_entity(self, free_cell_near(entity[map_carrier()].x, entity[map_carrier()].y, 2, self, map=outer_map()))`. Nesting depth is the owner's map_nesting_depth limit.
- `!map autoupdate [on|off]`  
  Keep a board in this channel that redraws after every command (Discord).
- `!map background <key|clear> [stretch|tile|center] [map=<map>]`  
  Set the picture behind the map, stretched, tiled or centred; `clear` puts back the default.
- `!map border <on | off | clear | color <name> | opacity <0-100>> [map=<map>]`  
  Draw the grid lines of one map or leave them out, with their colour and opacity; `clear` follows the rules again.
- `!map cell <x> <y> [full] [for=<eid>] [dir=<dir>] [as=<team>] [map=<map>]`  
  Describe one cell as players read it: its units, the ground's and each zone's description, its corpses. `full` adds the tile data and what blocks movement and sight there (hosts); `for=<eid>` says whether it blocks that unit, `dir=<dir>` for a step entering that way.
- `!map center <eid | <x> <y>> [map=<map>]`  
  Move this channel's view of a large map to a unit or a cell.
- `!map color <on|off>`  
  Colour the text map of this match, on surfaces that show colour.
- `!map colors`  
  List the colour names, with the text colour each one gives.
- `!map coords [on|off|clear]`  
  Number the rows and columns of this match's maps; `clear` follows the rule again.
- `!map copy <map> <new_map>`  
  Copy a map's ground, zones and vars to a new map; units and corpses stay behind.
- `!map detach <map>`  
  Make a carried map a map of its own again.
- `!map effect add <name> <effect> [<field>=<value> ...] [map=<map>] | !map effect remove <name> [map=<map>] | !map effect list [map=<map>] | !map effect clear [map=<map>]`  
  Sprite effects on the whole picture of a map, colours only (`!map effect add dusk tint color=#000080 strength=40`); `!help effects` lists them.
- `!map ent_sight <eid> [color=<r,g,b>] [opacity=<0-100>]`  
  Mark the cells a unit sees now and list the units it sees. Under a team view players may ask about their own team's units.
- `!map follow [<eid> | turn | off]`  
  Keep this channel's view on one unit, or on whoever has the turn (`turn`); `off` stops it.
- `!map ground [<template> | none] [map=<map>]`  
  Give every cell of the map a default ground, a tile template (its look, blocks, data and step hooks); a tile placed on a cell covers it.
- `!map image [full] [as=<team>] [hide=<layers>] [coords=on|off] [legend=on|off] [map=<map>]`  
  Post the board as an image (Discord). `full` shows everything (hosts), `as=<team>` what that team sees.
- `!map layer <list | <name> <on|off>> [map=<map>]`  
  Hide a layer of the map (zones, tiles, entities, fog) for everyone, or show it again.
- `!map legend <on|off>`  
  Show a key of the glyphs under this match's maps.
- `!map list`  
  The maps of the match with their sizes and units.
- `!map mode [text|image|default]`  
  Whether a plain `!map` and the auto-updating board are text or an image in this match.
- `!map new <new_map> <w> <h> | !map new <new_map> from=<prefab> [rotate=<deg>] [flip=<h|v>] [team=<team>] | !map new <new_map> shape=<mask ...>`  
  Add a map to the match: empty, from a prefab, or drawn as a mask of rows (`shape=`: rows parted by `/` or line breaks, a space for a cell that doesn't exist).
- `!map pan <dir> [n] [map=<map>]`  
  Move this channel's view of a large map by n cells.
- `!map preview <shape ...> [cover] [los] [los=<kind>] [min_cover=<n|any>] [from=<eid>] [width=<n>] [end=<round|flat>] [origin=<cell|edge>] [metric=<metric>] [color=<color>] [opacity=<0-100>] [map=<map>]`  
  Show the cells an area shape covers and the visible units inside it; nothing happens to them. The options are those of the shape functions (`cover`, `los`, `min_cover=`, `end=`, ...).
- `!map random [free] [<x1> <y1> <x2> <y2>] [zone=<name>] [for=<eid>] [fit=<mode>] [map=<map>]`  
  Pick a random cell of the map, of a rectangle or of a zone; `free` only cells where a unit (or `for=`'s whole body, as `fit=` asks) can stand.
- `!map raycast <x1> <y1> <x2> <y2> [for=<eid>] [map=<map>] | !map raycast <<eid> <other_eid> | <eid> <x2> <y2> | <x1> <y1> <other_eid>> [for=<eid>] [map=<map>]`  
  Follow a sight line between two cells or units and say where it is stopped, and by what. `for=<eid>` judges the blockers for that unit.
- `!map remove <map>`  
  Delete a map; its units have to leave first.
- `!map rename <map> <new_map> [templates=yes]`  
  Rename a map; the formulas and links naming it follow.
- `!map resize <w> <h> [anchor] [map=<map>]`  
  Change the size of the map. The anchor (`top-left` unless given, `center`, `bottom-right`, ...) is the part that stays; the map_resize_shrink_mode rule says what happens to units a smaller map would cut off.
- `!map scene [full] [list | describe] [as=<team>] [hide=<layers>] [coords=on|off] [legend=on|off] [map=<map>]`  
  Print what the image renderer would draw, as text: the layers, or with `describe` a description of the board in words.
- `!map shape <map> <mask ...>`  
  Give a map the shape a mask draws, laid from its top-left cell: one character per cell, a space for a void, any other character a cell; cells past a short row or below the last row are void. Rows go on their own lines (in a ``` block on Discord, so the spaces stay) or, on one line, between `/`. Add `confirm` after the mask when the reshape drops something (as `!map void add`). `!map new <name> shape=<mask>` makes a map the mask's size.
- `!map shift <dir> [<n>] [fill=<prefab>] [carry=<selector>] [map=<map>]`  
  Scroll the ground, zones and corpses of the map by n cells while the units keep their places on the screen. `fill=<prefab>` stamps the edge that comes in, `carry=<selector>` takes units along with the ground.
- `!map teamcolor <list | clear <team> | <team> <color> [ascii=<name>] [style=solid|dashed|dotted|double]>`  
  The colour of a team, with its text colour (`ascii=`) and the line style of its outlines (`style=`); `list` shows them, `clear` drops one.
- `!map unseen [show | blank_named | blank_unnamed | hidden | default] [map=<map>]`  
  What a team view shows of a map it sees nothing of: the map, a blank board with or without its name, or nothing at all.
- `!map use [<map> | clear]`  
  Choose the map this channel's commands act on when they name none; `clear` goes back to the usual choice.
- `!map var <set <path> <value> | get <path> | unset <path> | list> [map=<map>]`  
  Free-form data of a map (hosts), read in formulas as `map_var_get(path)`; `list` shows it.
- `!map view <reset | <x> <y>> [map=<map>]`  
  Put the top-left corner of this channel's view at a cell; `reset` goes back to the start.
- `!map void <list | add <x> <y> | add <shape ...> | remove <x> <y> | remove <shape ...> | remove all> [confirm] [map=<map>]`  
  Void cells: cells of the map's rectangle that don't exist, so a map can take any shape. Nothing stands, moves, lies or is placed there, area and line searches leave them out, and they draw as void_glyph / void_sprite. `list` draws the shape (`.` a cell, a space a void; players read it unless void_under_fog hides voids). `add` / `remove` a cell, a `rect` or a `line`; `remove all` clears them. A unit on a cell turning void follows map_void_occupied_mode (refuse, or kill); dropping tile data, corpses or zone cells there, or a kill, needs `confirm`. Sight crosses a void unless void_blocks_sight (or the map var of that name) is on. Formulas: is_void, void_cells, void_add, void_remove.

## !match

`!match <subcommand> ...`

List matches, create one, or switch the active match for this channel.

- `!match bind [<id>] [gm|gm=off] [label=<text>] [pov=<team|omniscient>] [follow=team|off|default]`  
  `follow=team` (#634) moves the binding with its view's team: once the team has no living unit left in this match and living units in exactly one other match that links this one, the channel is bound there with the same view (`off` stays, `default` reads the binding_follows_team rule). Bind THIS channel to a match (defaults to the active one) and make it active here. Multiple channels can bind one match, uncapped — e.g. a host channel plus a players channel, or one channel per team. The optional label is free-form text. `pov=<team>` sets the channel's point-of-view team: !state / !map / !list then render only what that team can see (per the entity_visibility_condition rule). `pov=omniscient` (the default) clears it — the channel sees everything, which is what a host channel wants.
- `!match channels [<id>]`  
  List every channel bound to a match, with labels.
- `!match clone <new_id> [name ...]`  
  Duplicate this channel's match under a new id — prepare an encounter once, run it as many times as you like. The copy gets the whole board and game state (entities, map, statuses, rules, macros, watchers, the turn, the log) and shares nothing with the original. You become its owner (the original's owner, if that's someone else, becomes a co-host); co-hosts and per-match access overrides are copied; channel bindings, the undo history and pending requests start empty. Name defaults to '&lt;name> (copy)'. This channel keeps showing the original — `!match use <new_id>` switches.
- `!match fog [on|off] [map=<name>] | !match fog memory [on|off] [map=<name>]`  
  Toggle fog of war (bare form shows state). Each map has its own switches, map vars named by map_fog_var / map_fog_memory_var; a map that never set one reads fog_enabled_by_default / fog_memory_enabled_by_default live. On a match with several maps name the map(s): `map=<name>`, `map=a,b` or `map=all`. When on, a channel rendering from a team POV (`!match bind pov=`) only sees what its team can: cells within vision range (fog_vision_radius_var, fog_range_mode) of any alive member; unseen cells show fog_glyph and anything in them is hidden. `!match fog memory on` keeps explored cells revealed after the team leaves vision (fog_memory_mode controls whether remembered cells show everything or terrain-only); off (default) resets to current vision. Host channels (omniscient) and `!… full` bypass.
- `!match hosts [<id>]`  
  Show a match's owner and co-hosts.
- `!match info`  
  Summary of this channel's match: system, grid, round (or turns elapsed under ATB), whose turn it is, fog, owner.
- `!match journal [n] | !match journal export <file> [overwrite]`  
  The match's command journal, newest first (default the last 15): every command that changed it, with who ran it and when, plus stored states (an undo or history restore, a `!run` file, a change made from another channel), edits to its systems and the server's templates. `export <file>` writes it, with the state, systems and templates it starts from, to the saves folder for `!match replay` (administrators). Hosts only; its size is the command_journal_limit rule.
- `!match link <id>`  
  Let formulas in match &lt;id> send units into THIS match with transfer_entity (a portal tile's hook, an action) and fire events here with emit(name, payload, match=) (a bell rung in one match heard in the other). The destination opts in, so a table can't push units into another's match. Saved with this match; `!match unlink <id>` revokes it, `!match links` lists them. `!ent transfer` keeps its own check (a host of both matches).
- `!match links`  
  The matches whose formulas may send units into this one.
- `!match list`  
  List every match (same as a bare `!match`).
- `!match new <id> <name> <w> <h> [<system> | system=<name> | --system <name>]`  
  Create a match on the server's default game system, or on the one named last (`!match new m1 Duel 12 10 fantasy`).
- `!match outcome`  
  Show the declared winner and reason, if any.
- `!match pause [reason ...]`  
  Pause the table (a break, a rules question, the GM setting up). While paused, non-hosts' commands that change the match are refused — read-only commands still work. Hosts keep playing unless the pause_affects_hosts rule is on: then a host's changing command is held and the bot asks to unpause. Shown in `!match info` and `!whoami`; survives a save, and an undo leaves it alone.
- `!match remove <id> [confirm]`  
  Delete a match by id (its owner). The first run lists what goes (units, maps, undo snapshots, journal entries, bound channels); `confirm` deletes it. A deleted match stays in the server's trash for 24 hours with its undo history and journal (#440): `!match trash` lists them, `!match restore <id>` brings one back.
- `!match rename <id> <new_name>`  
  Rename a selected match.
- `!match replay <file> [upto=N] [as=<id>] [verbose]`  
  Rebuild a match from a journal export: its systems and templates (refused when this server holds different versions — replay on a fresh server), its starting state, then each entry in order, every command run as its author in its channel with the RNG where it was. `upto=N` stops after entry N; `as=` names the new match; `verbose` shows every replayed command's replies. Reports the first entry after which the state differs from the recording. Administrators only.
- `!match rerun [<id>] | !match rerun undo [<id>]`  
  Rebuild a match from the CURRENT system and templates and run its journal again (W19): a new match with the same id, name, size, system, owner and dice seed, then every command the journal recorded, each as its author in its channel, with the dice where the recording had them, so a crit stays a crit when a fix changed an earlier command's roll count. An undo, history restore, `!run` file or resume runs again as the command it was (the rebuilt undo history makes `!undo command 2` land on the same step; a `!run` file is read as it is now). Recorded system and template changes are skipped (the current versions are the point), as are commands that need another match (reported). Every entry runs; the report lists by number each command that now refuses. The old match is replaced only once the rebuild has run, and kept 24 hours: `!match rerun undo` puts it back (its state and journal; its undo history is gone). Needs the journal from the match's creation (command_journal_limit). A host of the match.
- `!match restore <id> [n]`  
  Bring back a match deleted in the last 24 hours (#440), with its undo history and journal, bound to no channel (`!match use <id>` / `!match bind`). Its owner or an administrator may; refused while another match holds the id or its game system is gone. When the trash holds several matches deleted under one id, `n` picks one, 1 = the newest (`!match trash` numbers them).
- `!match resume [drop]`  
  Unpause the table. Commands hosts typed while paused (pause_affects_hosts) then run in order, as one undo entry; `drop` discards them instead.
- `!match rng [set <seed> [<pos>]]`  
  Show the seed this match rolls from and how far into its sequence it is (32-bit words drawn), or set the match's own seed (`auto` = a fresh one) and optionally a position, so the next rolls are the ones that seed gives from there. Every match has its own seed unless the system sets random_seed. Hosts only (the seed predicts every roll); not an undo step.
- `!match sync <aliases|tiles|funcs|statuses|tables|macros|zones|watchers|damage|healing|selectors> [name] [reapply] [diff] | !match sync all [reapply] [diff]`  
  Copy the GameSystem's aliases, tile templates, formula functions, status definitions, tables, macros, zone definitions, watchers, damage / healing steps or named selectors (its own and inherited ones; one by name, or all) over this match's. A system's libraries reach only matches created after an edit by themselves; this brings a live match up to date. Entries only the match has are kept; undo reverts it. A synced status definition with a lower max_level lowers live instances. A trailing `diff` shows what would change and changes nothing. `reapply` (tiles, zones, all) then pushes each synced tile template's / zone definition's data to the tiles / zones made from it, as `!tile def reapply` / `!zone def reapply` do. The other way: `!system <alias|tile|func|status|table|macro|zone> promote`.
- `!match templates [refresh [name]]`  
  The partial templates this match pinned (template_pinning: a copy taken on first use, so later library edits don't reach this match), and whether the library's version differs. `refresh` drops every pin (or one), so the next use pins the library's current version; undo restores dropped pins.
- `!match trash`  
  The matches deleted in the last 24 hours, newest first, with who owned each and when it goes for good.
- `!match unbind [<id>]`  
  Unbind THIS channel from a match (defaults to the active one).
- `!match unlink <id>`  
  Stop accepting the units and events formulas in match &lt;id> send here.
- `!match use <id>`  
  Set the current channel's active match.
- `!match var <set <path> <value> | get <path> | unset <path> | list>`  
  Match-level scratchpad vars on the active match — global GM state (alarm_level, objective_progress, weather, ...) that belongs to the match, not any entity. Dotted paths supported. The command twin of the reserved `match.<path>` formula root and the match_var\_\* formula functions. Values parse as int → float → str; quote multi-word string values (`!match var set note "red alert"`). Match vars do NOT fire var hooks.
- `!match win <clear | <winner> [reason ...]>`  
  Declare the match's winner (a team or unit name) with an optional reason, or `clear` the outcome. Fires the `match_outcome` event (winner / reason / round).

## !match_toplevel

`!match_toplevel`

Show active match summary (name/id/round number).

## !mod

`!mod show <eid> <stat> [base] [tag ...] | !mod list <eid>`

Inspect a derived/effective stat — the active modifiers and, given a numeric base, the folded result. Modifiers are NOT edited here: they live in their sources (a status's `modifiers`, an equipped item's `modifiers`, the entity's direct `modifiers` slot, its team data, the match vars for every unit, a map's vars for the units on that map) and are set with `!ent set_var`, status data, `!team set`, `!match var set` or `!map var set`. The engine combines them via the apply_mods / list_mods formula primitives; this is the readout. Context-dependent modifiers (condition reads target/attacker/etc.) only show when their condition resolves without that context.

- `!mod list <eid>`  
  Every modifier a unit has, with where it comes from.
- `!mod show <eid> <stat> [base] [tag ...]`  
  Work a stat out for a unit: each modifier that reaches it, and with a base the result. The tags stand for the query's own.

## !mount

`!mount <rider> <vehicle> [<slot>] | !mount dismount <rider> [x y] | !mount switch <rider> <slot> | !mount list [<vehicle>] | !mount info <vehicle> [slot]`

Mounts / vehicles. `!mount <rider> <vehicle>` alone takes a vehicle's only slot (#598). A VEHICLE is any entity with a `slots` var; a slot is a dict at `slots.<name>` with optional `capacity` (numeric budget, default 1), `cost` (per-rider formula consuming it, default 1; self = rider, `vehicle` bound), `condition` (valid-rider formula gate), `region` (a facing-relative footprint region — front/back/left_side/right_side/center/all — the rider shows &amp; is targeted at; absent = hidden inside), `controls_movement` (true = an occupant drives the whole rig), `actions` (a slot-scoped action bundle), and for the vehicle's death `death_effect` (a program run on the slot's riders, see mount_death_effect_var), `on_vehicle_death` (eject / kill / keep, see mount_on_vehicle_death) and `on_wreck` (seated / free: how a kept rider sits on the wreck, see mount_on_wreck). A rider faces the way its vehicle does when it boards and turns with it; `turns_with_mount` (true / false) on a slot overrides riders_turn_with_mount for it. Define slots with `!ent set_var <vehicle> slots.<name>.<field> <value>`. `<rider> <vehicle> <slot>` boards (validated: capacity + condition + no cycle). A driver's own move steers the vehicle; a plain passenger can't self-move (it's carried — dismount first). `dismount <rider> [x y]` disembarks (off a wreck too); `switch <rider> <slot>` changes slot. `list`/`info` inspect (player-available). Riders are carried on every vehicle move and don't block the ground.

- `!mount dismount <rider> [x y]`  
  Disembark a rider to (x,y) or the nearest free cell.
- `!mount info <vehicle> [slot]`  
  Detail one slot (or all) of a vehicle.
- `!mount list [<vehicle>]`  
  Show a vehicle's slots, capacity, and occupants; with no vehicle, every vehicle of the match and who rides it, one line each.
- `!mount switch <rider> <slot>`  
  Move a mounted rider to another slot of the same vehicle.

## !owner

`!owner <servers|limit|storage|ceiling|errors> ...`

Bot-owner tools (the owner of the bot's Discord application, or its team). `!owner servers` lists every server workspace; `!owner limit` / `!owner storage` show and set the storage limits and disk use; `!owner ceiling` caps the limit rules servers may set. Everyone else is refused.

- `!owner alerts [here|off]`  
  Post each new crash of any server in this channel as it happens (`here`), one line with its ref, server, match and command; the same crash again within the owner limit `crash_alert_repeat_minutes` (60) counts up on its line. `off` stops it; alone, says where they go. Failed disk saves count as crashes, as in `!owner errors`.
- `!owner ceiling [<rule> <value|reset>]`  
  Show or set the highest value a server may give a limit rule (formula_cell_limit, macro limits, max_grid_dimension, ...). Every server shares one process, so these stop one server's settings from stalling the bot for the others.
- `!owner errors [<n>] | !owner errors show <ref> | !owner errors clear`  
  The bot's error log, every server: the newest crashes (default 10) with the ref number their `Unexpected error (ref N)` reply named, who ran what, and the error; `show <ref>` adds the traceback; `clear` empties it. A passive or hook that CRASHED is logged too. The log keeps error_log_entries crashes (`!owner ceiling`).
- `!owner limit [<global|default|<server>> <MB|reset>]`  
  Show or set the storage limits: the whole bot's (`global`), every server's (`default`), or one server's. Sizes in megabytes; `reset` goes back to the default (1000 MB a server, 20 GB in all).
- `!owner servers`  
  List every server workspace with its match and system counts.
- `!owner storage [<server>]`  
  How much disk each server uses, measured fresh, against its limit; the total includes the wipe trash.

## !part

`!part <add|segment|attach|detach|locate|region|glue|remove|list|info> ...`

Body parts for locational damage. A part is a REAL entity attached to a parent (it gets hp/vars/statuses/passives/death for free) and by default rides on the parent's cell, hidden from the map roster. Damage routes via the damage_part formula primitive (HD2 'damage to main' model — see the part_damage_to_main_percent_default and part_to_main_cap_default rules + per-part damage_to_main_percent / to_main_cap / vital vars); WHERE a hit lands via hit_location. Config lives in the part's vars (set with `!ent set_var <part> ...`); destroy effects are passives on the part (`!passive add <part> <pid> on_death ...`). A 0/0 part is an indestructible passthrough zone (head/chest). `locate` gives a part its OWN cell (a turret you can flank separately) — it then renders/occupies/is-targetable; `glue` snaps it back to the parent. `segment` appends a SNAKE body segment that follows the head along the chain (see the segment\_\* rules: follow mode, self-collision, and the death/sever mode — solid / cascade / split). A glued or region part faces the way its body does when it is added and turns with it by the same amount (parts_turn_with_body; a part's `__turns_with_body` var overrides it); `!ent face <part>` aims it by itself. Subcommands: add &lt;parent> &lt;part_id> &lt;name> &lt;hp> &lt;maxhp> [k=v ...]; segment &lt;head> &lt;seg_id> &lt;name> &lt;hp> &lt;maxhp> [k=v ...]; attach &lt;parent> &lt;part_id>; detach &lt;part_id>; locate &lt;part_id> &lt;x> &lt;y>; glue &lt;part_id>; remove &lt;part_id>; list &lt;parent>; info &lt;part_id>.

- `!part add <parent> <part_id> <name> <hp> [maxhp] [key=value ...]`  
  Give a unit a body part, a unit of its own standing on the body's cell until it is located.
- `!part attach <parent> <part_id>`  
  Make a unit on the board a part of another.
- `!part detach <part_id>`  
  Make a part a unit of its own again.
- `!part glue <part_id>`  
  Put a located or region part back on the body's own cell.
- `!part info <part_id>`  
  One part: its body, its place, how its damage reaches the body.
- `!part list <parent>`  
  The parts of a unit.
- `!part locate <part_id> <x> <y>`  
  Give a part a cell of its own, where it can be targeted and flanked.
- `!part region <part_id> <region>`  
  Lay a part over some of the body's cells, a rectangle or list of offsets, turning with the body.
- `!part remove <part_id>`  
  Delete a part.
- `!part segment <head> <seg_id> <name> <hp> [maxhp] [key=value ...]`  
  Append a segment to a snake: it follows the head along the chain.

## !passive

`!passive <subcommand> ...`

Manage entity-level passives. Each passive fires its formula when the given hook triggers for the owning entity (or, for on_round\_\*, for every entity in turn order).

- `!passive add <entity_id> <passive_id> <when> [target=PATH] [scope=exact|children|deep] [priority=<n>] [extra_turns=on|off] [joiners=on|off] [group_turns=on|off] [condition=<expr>] "<formula>"`  
  Attach a passive to an entity. &lt;when> must be one of the hook names (see `!passive hooks`), or several joined by commas (`on_turn_start,on_revive`: one passive, listed and removed once; `hook_name` tells which fired). Formula is run as a program when the hook fires; inside it, `self` = the owning entity, `this` = current-turn entity. Quote the formula to preserve spaces. For VAR HOOKS (on_var\_\*) target+scope filter which events fire this passive: target=PATH (e.g. `inventory` or `inventory.sword`; empty=root); scope=exact (only this exact path), children (one segment deeper), or deep (this path or any descendant). Defaults: target=root, scope=deep (catches every var-event on the entity). Inside a var-hook formula you also have access to: changed_key, old_value, new_value, hook_name. extra_turns=on|off decides whether an on_turn\_\* passive fires on extra turns (#224; default: the extra_turn_passives rule).
- `!passive condition <entity_id> <passive_id> [<expression ...> | -]`  
  #461: an expression read before the passive's formula, with the same bindings (this_passive and this_passive_unit too); false skips the run without a line. No expression shows it, `-` clears it.
- `!passive copy <eid> <pid> <dest_eid> [new_pid]`  
  Give another unit its own copy of a unit's passive (same hook, formula, target and scope), under the same id or `new_pid`.
- `!passive data <entity_id> <passive_id> [<path> [<value ...> | -]]`  
  #10: the passive's own data (`this_passive` in its formulas, passive_get / passive_set), shared by every unit it fires on; the data it keeps per unit is `this_passive_unit`. No path shows the data, a path alone one value, `<path> <value>` writes it (a JSON list / dict, or a word as `!ent set_var` reads it), `<path> -` deletes it.
- `!passive disable <entity_id> <passive_id|all>`  
  #55: switch the unit's own passive (a status's or item's held one: set `enabled` in its record) off (`all` = every one). A disabled passive stays listed (marked `(off)`) and saved and fires on nothing; the formulas passive_enable / gpassive_enable / team_passive_enable do the same.
- `!passive edit <place ...>`  
  Open a stored text in an editor: `!edit passive <place ...>` (`!help edit`).
- `!passive effect <entity_id> <passive_id> add <name> <effect> [<field>=<value> ...] | !passive effect <entity_id> <passive_id> remove <name> | !passive effect <entity_id> <passive_id> list | !passive effect <entity_id> <passive_id> clear`  
  #624: sprite effects (`!help effects`) drawn in images on every unit the passive is on while it is there. Same grammar as `!ent effect`; a condition reads with self = the unit.
- `!passive enable <entity_id> <passive_id|all>`  
  #55: switch the unit's own passive (a status's or item's held one: set `enabled` in its record) on (`all` = every one). A disabled passive stays listed (marked `(off)`) and saved and fires on nothing; the formulas passive_enable / gpassive_enable / team_passive_enable do the same.
- `!passive extra_turns <entity_id> <passive_id> <on|off|default>`  
  Whether this passive fires on an extra turn's on_turn_start / on_turn_end (#224): on, off, or default (the extra_turn_passives rule decides).
- `!passive group_turns <entity_id> <passive_id> <on|off|default>`  
  Whether this passive's on_side_start / on_side_end fire for a group extra turn (#653): on, off, or default (the group_turn_side_hooks rule decides).
- `!passive hooks`  
  List the available passive hook names.
- `!passive info <entity_id> <passive_id>`  
  Show full info (hook + formula source) for a single passive.
- `!passive joiners <entity_id> <passive_id> <on|off|default>`  
  Whether this passive's on_turn_start fires for a unit joining the acting side mid-turn (team turns): on, off, or default (the side_joiner_turn_start rule decides).
- `!passive list [entity_id]`  
  List passives on a specific entity, or across all entities in the match.
- `!passive priority <entity_id> <passive_id> <n>`  
  Set a passive's priority. Within one hook firing, passives run highest priority first, across global, team and the unit's own passives; equal priorities keep the order globals, team, own (each in the order added). Default 0; any number.
- `!passive remove <entity_id> <passive_id>`  
  Remove a passive from an entity. Aliases: del, rm.

## !pending

`!pending`

List the active match's pending approval requests — player commands awaiting a host's go-ahead. Each shows an id, the requester, the command and the time left before it expires (pending_request_expiry_seconds; expired ones are dropped and named). Approve with `!approve <id>` or reject with `!deny <id>`. Host-only.

## !player

`!player <get|set|add|unset|list|new|remove> ...`

What belongs to a person and outlives their characters and matches (hero points, a win count, preferences, notes), kept for the whole server. A player is named by the name shown, an @mention, the user id, or `me`. Formulas reach the same data with the var functions: `var_get('player:ana', 'hero_points', 0)`, `var_add('player:me', 'wins', 1)`, `player:me` being whoever typed the command. Hosts read and write everyone's; players read their own (player_data_visibility) and write the paths player_own_paths names (`notes`) without a host's approval. Undoing a command takes back what it changed here.

- `!player add <player> <path> <number>`  
  Add to a number (0 when unset).
- `!player get [<player>] [<path>]`  
  A player's data (your own without a name), or one value of it.
- `!player list [<path>]`  
  Every player whose data you may read, or one value of each, the highest number first: `!player list wins`.
- `!player new <name ...>`  
  Start a record for someone who hasn't typed a command since the bot started: an @mention, or a name (a person at a table played from one screen).
- `!player remove <player>`  
  Delete a player's record with everything in it.
- `!player set <player> <path> <value ...>`  
  Write a value (a number, `true`, JSON, else text): `!player set ana hero_points 3`. The record is made with the first write. A player writes their own `notes` (player_own_paths, up to player_own_limit characters) without a host's approval: `!player set me notes owes Bram 20 gold`.
- `!player unset <player> <path>`  
  Delete one value.

## !prefab

`!prefab <save|stamp|show|list|tags|import|rename|copy|delete|trash|restore|move|folders|folder> ...`

Prefabs: a saved rectangle of one map (its units with their parts and riders, tile data, zones and corpses), stamped into any match at an offset, turned and mirrored if you like: a dungeon room, a camp, a ship. This server's library, beside the templates (its own names). `save` needs a host of this channel's match or an administrator; replacing, renaming or deleting one needs its saver or an administrator; reading is open to everyone. A prefab records the game system it was made for and stamps on that system or one inheriting from it (`definitions=all` at save time lifts that), carrying the match-level definitions its contents use (tile templates, status and zone definitions, functions). See docs/zones_prefabs_design.md.

- `!prefab copy <name> <new_name> [folder=<folder>]`  
  Save a copy under another name; you are the copy's saver.
- `!prefab folder <new|remove|rename> <folder> [<new_folder>]`  
  Make a folder, delete an empty one, or rename one (its prefabs and subfolders go along). Empty folders stay unless delete_empty_library_folders is on.
- `!prefab folders [<folder>]`  
  The prefab folders (or one and its subfolders) with how many prefabs each holds.
- `!prefab import <name> [folder=<folder>] <json ...>`  
  Save pasted JSON as a prefab, or replace one with JSON edited elsewhere (the rest of the line is the JSON; a ```json fence is fine). It is checked like a save.
- `!prefab list [tag=<filter>] [folder=<folder>] [prefix]`  
  This server's prefabs: tag= keeps those whose tags match a tag filter (a list = any of them, or an expression), a prefix those whose name starts with it.
- `!prefab move <name> <folder>`  
  Move a prefab into another folder (`/` = the top level); its saver or an administrator.
- `!prefab remove <name> [confirm]`  
  Remove a prefab (its saver or an administrator); it is kept 24 hours (`del` / `delete` / `drop` / `rm` too).
- `!prefab rename <name> <new_name> [formulas=yes]`  
  Rename a prefab (its saver or an administrator). Stored formulas and macros naming it are listed; `formulas=yes` (an administrator or a `systems` holder) rewrites them in every match (an undo step in each), every system (one `!system undo` step) and the templates and prefabs you may edit.
- `!prefab restore <name> [n]`  
  Bring back an old version (#1 = the newest); the current one, if any, goes to the trash.
- `!prefab save <name> [<x1> <y1> <x2> <y2>] [map=<map>] [only=<kinds>] [definitions=all] [folder=<folder>]`  
  Save the rectangle (x1,y1)-(x2,y2) of this channel's map (or map=) as a prefab: the units whose whole body (parts and riders included) lies inside it, the tile data, the corpses, and the zones' cells inside it (an aura only with its anchor). A body reaching past the edge is left out with a ⚠️; a unit carrying a map brings it. `only=` keeps some kinds (units,tiles,zones,corpses); `definitions=all` stores every definition the contents use, so it stamps on any game system. Needs a host of this channel's match or an administrator.
- `!prefab show <name> [text|image]`  
  Show a prefab as a map (text, or an image where the channel's match draws images; `text` / `image` choose) with its size, contents and the definitions it carries.
- `!prefab stamp <name> <x> <y> [map=<map>] [mode=<mode>] [rotate=<deg>] [flip=<h|v>] [team=<team>] [prefix=<word>] [confirm]`  
  Stamp a prefab with its top-left cell at (x, y) (map= on a match with several maps): new ids are minted, links between its units kept, zones whose name is taken get a fresh one. `mode=` (default: the prefab_stamp_mode rule): overlay (its tile data replaces the cells' own), keep (existing tile data wins); in both a unit landing on another refuses the stamp; replace clears the rectangle first, listing what goes until you add `confirm`. `rotate=90|180|270` (clockwise) and `flip=h|v` turn it (facings, footprints and part offsets follow); `team=` sets every stamped unit's team. Units fire on_entity_spawned; then the event `prefab_stamped` (payload prefab, x, y, map, units, zones). One undo step.
- `!prefab tags <name> [<tag ...> | -]`  
  A prefab's library tags (what `list tag=` matches; stamped units don't take them). No tags shows them, `-` clears them. Its saver or an administrator.
- `!prefab trash [name]`  
  Replaced and deleted prefab versions from the last 24 hours (cut first when the server nears its storage limit).

## !react

`!react | !react <eid> <reaction> [target...] [k=v ...] | !react <eid> pass | !react skip | !react set <eid> [mode=<mode>] [hidden=<mode>]`

Answer the open reaction window (#36): an action someone can react to waits until every unit offered a reaction picks or passes. Bare `!react` shows the window: the action, the picks so far and each unit's options. `!react <eid> <reaction> ...` picks one (its own target and `k=v` args follow, as for `!action`; the reaction reads them as `reaction_target` / `reaction_args`, while `target`, `args` and `actor` are the incoming action's). A unit picks up to reactions_per_window. `pass` ends a unit's answers; `skip` (a host) closes the window for everyone, keeping what was picked. The command that closes a window runs it: the before halves, the action, then the after window. `!react set <eid>` shows or sets how a unit answers windows (`mode=` ask / auto / never, the reaction_mode rule) and what it is offered while the acting side can't see it (`hidden=` all / affected / none, the reactions_while_hidden rule); `default` goes back to the rule. See `!help action` and docs/damage_reactions_design.md.

- `!react set <eid> [mode=<mode>] [hidden=<mode>]`  
  Show or set how a unit answers reaction windows (mode= ask / auto / never) and what it is offered while the acting side can't see it (hidden= all / affected / none); default = the rule.
- `!react skip`  
  (A host) close the open reaction window for every unit still to answer; what was picked runs.

## !redo

`!redo [N] [preview]`

Take back the last undo (#66): the match, its autosaves and the player data are as they were before it. An undo of three commands is one step, so one `!redo` returns all three; `!redo 2` takes back two undos. A `!history restore` counts as an undo. It works until something changes the match, after a restart too (redo_steps says how many are kept; 0 = none). `preview` shows what it would change without doing it. The dice go on from where they are, as after an undo.

## !remind

`!remind <n> <text ...> | !remind secret <n> <text ...> | !remind list | !remind remove <id>`

A note for later: `!remind 3 the bridge collapses` prints its text (reminder_message_format) in the reply of the command that passes the 3rd turn from now. Turns count every unit's turn (turns_elapsed), so it works under ATB too. `secret` makes it a host note: it shows only in a host's reply in a channel without a team POV, waiting for the next command a host runs on the match there when the turn passes elsewhere (a player's turn, a POV-bound channel). `list` shows what is pending (players, and hosts in a POV-bound channel, see the public ones), `remove <id>` drops one. Saved with the match; an undo step.

## !retry

`!retry [<word>=<new> ...] [new_dice]`

Take back the match's newest command and run it again with the same dice (#657), a word of it swapped: after `!action gob1 slash hero`, `!retry hero=orc` slashes the orc with the rolls the hero got. A swap replaces an argument that is exactly the word, or the value of a `key=<word>` argument, as `!again`'s does; `answer=<option>` gives a choice another answer. `new_dice` rolls fresh. Reads typed since (`!map`) don't matter. A host may retry a player's newest command, which runs again as theirs; a player retries their own only, with a host's approval as for `!undo`. When the corrected command is refused, the match is as it was before the `!retry`. It leaves one undo step: `!undo command 1` goes back to before the command. Only works typed on its own, and on commands run since the bot started.

## !reveal_fog

`!reveal_fog <team> <all | at <x> <y> <r> | rect <x1> <y1> <x2> <y2> | around <eid> <r> | cone <x> <y> <dir> <length> [half_angle] [los] [end=<round|flat>] [origin=<cell|edge>] [metric=<m>] [from=<eid>] | line <x1> <y1> <x2> <y2> [los] [width=<n>] | <shape ...> | clear> [turns=N] [map=<map>] | !reveal_fog list`

Reveal fogged cells to a TEAM independent of unit vision (a scout ping / clairvoyance / GM reveal). A revealed cell shows terrain AND live entities. Forms: `all` (whole map), `at <x> <y> <r>` (Chebyshev disc), `rect <x1> <y1> <x2> <y2>`, `around <eid> <r>` (disc around an entity's footprint), `cone <x> <y> <dir> <length> [half_angle]` (the cells_in_cone area, half angle 45 by default), `line <x1> <y1> <x2> <y2>` (the cells_in_line cells), any other shape (#594: a burst, `cells:` words, `los` to keep what a line of sight reaches; `!help map preview` lists them), `clear` (drop the team's reveals). Optional `turns=N` makes it TEMPORARY (expires after N rounds); omit for a permanent reveal. `!reveal_fog list` shows active reveals. Host-gated. Only meaningful with fog on; bypassed by omniscient views.

## !roll

`!roll [<n>x] <dice_or_list ...> | !roll odds <dice> [<op> <n>]`

Roll dice and show the total plus the individual dice. Uses the same notation as the roll() formula primitive: `NdM` (N optional; `dF` Fate dice worth -1 / 0 / +1, `d%` a d100), with optional `+`/`-` modifiers, `!` to explode (a max-face die rerolls and adds), `kh<n>`/`kl<n>` to keep the highest/lowest n (`2d20kh1` = advantage, `2d20kl1` = disadvantage), `r<n>` to reroll a die showing n until it shows something else (`r<3`, `r1r2`; `ro1` rerolls once), a comparison to count successes (`6d10>=8` is the number of dice showing 8 or more; a flat modifier adds to the count) and after it `f<n>` for failures that take one off each (`6d10>=8f1`). Examples: `!roll 2d6+3`, `!roll d20`, `!roll 4d6kh3`, `!roll 10d6!`, `!roll 4dF+1`, `!roll 2d6r1`. Replay-safe via the match's random_seed rule (a seeded match rolls reproducibly). Read-only — rolling never mutates the match. `!roll odds` works out probabilities instead of rolling (see `!help roll odds`). A comma-separated list picks one item: `!roll none, none, minicrit, crit`, and `item:weight` weights an item like a table (`none:3, crit`). A word that isn't dice and names a table of the match (`!table def`) rolls that table (`!roll loot`, with `!table roll`'s `remove=` / `add=` / `best=` / `worst=`). A leading `<n>x` rolls n times (`!roll 6x 4d6kh3`, `!roll 2x none, crit`; at most the roll_repeat_limit rule).

- `!roll odds <dice> [<op> <n>]`  
  The exact chance of a roll: `!roll odds 2d6 >= 8` → 41.67% (5/12). Operators: >= &lt;= > &lt; = !=, written apart from the dice (a comparison joined to them counts successes: `!roll odds 6d10>=8 >= 3` is the chance of 3 or more successes). Without a comparison it shows the range, the average and (up to 40 possible totals) the whole distribution. Same dice notation as `!roll`; exploding dice give a near-exact figure (≈), and a group that both explodes and keeps dice isn't supported. Very large expressions are refused. Read-only.

## !run

`!run <path> [args ...]`

Read a file of commands (one per line, leading `!` optional, blank lines and `#`-prefixed comment lines ignored; a quote left open continues on the next lines that don't start with `!`, joined as a body's line breaks) and run them as a single batch — same one-snapshot undo semantics as `!batch`. The file is a script in the macro language (#589): `!run setup.txt 3 theme=ice` fills `$1`, `$theme`, `${name:default}` as `!macro run` does (a `$name` with no argument stays as written), and its lines may use `if` / `elif` / `else` / `repeat` / `end`, `let`, `stop` and `fail` (`!help macro`). A refused line names its file line (`❌ `setup.txt` line 4 (...): ...`). Useful for replaying a saved sequence of setup commands at the start of a match.

## !say

`!say [to=<team>] <text ...>`

Narrate a line to the players (W18), the command twin of say() / say_to(). `!say <text>` posts it here and in every other channel bound to the match, and records it in the event log (a `say` entry); `!say to=<team> <text>` posts it only to the channels bound with that team's view (and here when this channel shows it), unlogged: from the GM's channel, a fog game's private word to one side. `{<unit id>}` in the text prints that unit's name as each channel's view sees it (a disguise's name to a team it fools, someone to a view that can't see it). In a message of several lines the lines after it that don't start with `!` are part of the text.

## !schedule

`!schedule <list | cancel <name> | round <delay> [every=<n>] [times=<k>] <body> | turns <delay> [every=<n>] [times=<k>] <body> | turn <eid> <delay> [every=<n>] [times=<k>] <body>>`

Manage scheduled / delayed effects on the active match. `round <delay> <body>` queues a MATCH-level body to run at round-start &lt;delay> rounds from now (no `self` bound). `turn <eid> <delay> <body>` queues an ENTITY-attached body to run at &lt;eid>'s turn-start after &lt;delay> of its turns (`self`=&lt;eid>, dropped if it dies). `turns <delay> <body>` queues a match-level body on the turn clock: it runs as a turn begins &lt;delay> turns from now, any unit's turn, ATB too (#491). `every=<n>` fires it again every n rounds / turns until cancelled, `times=<k>` stops after k firings (#458). `list` shows pending; `cancel <name>` removes by name. Command twin of the schedule() / schedule_on() / cancel_schedule() formula primitives. Use \n in a body for multiple statements.

- `!schedule cancel <name>`  
  Cancel every pending scheduled effect with this name. Aliases: del, rm.
- `!schedule list`  
  List pending scheduled effects (name, target, when, body).
- `!schedule round <delay> [every=<n>] [times=<k>] <body>`  
  Queue a MATCH-level effect: &lt;body> runs at round-start &lt;delay> rounds from now (delay>=1). No `self` bound — use explicit ids or `this`. Twin of the schedule() formula primitive.
- `!schedule turn <eid> <delay> [every=<n>] [times=<k>] <body>`  
  Queue an ENTITY-attached effect: &lt;body> runs at &lt;eid>'s turn-start after &lt;delay> of its turns (delay>=1), with `self`= &lt;eid>. Dropped if the entity dies/despawns first. `every=<n>` repeats it every n of its turns, `times=<k>` stops after k firings. Twin of the schedule_on() formula primitive.
- `!schedule turns <delay> [every=<n>] [times=<k>] <body>`  
  #491: queue a MATCH-level effect on the turn clock: &lt;body> runs as a turn begins &lt;delay> turns from now (every unit's turns count, ATB too). No `self` bound (a ⚠️ says so when the body names it): `current` is the unit whose turn began. Twin of schedule(..., clock='turns').

## !search

`!search <query> [i] [system] [templates] [prefabs] [server] [limit=<n>] [replace=<new> [confirm]]`

Where stored formulas use something (#203, the formula index). `<query>` is `<text>`, `call:<fn>`, `var:<path>[@<unit>]` or `name:<kind>:<name>`, searched in every formula, macro, alias and table of the channel's match (units, corpses, statuses, zones, tiles, items, passives, watchers, actions, schedules, the match's copies of the libraries). `<text>`: the text anywhere (`i` ignores case; quote text with spaces). `call:<fn>`: calls of a function and its name handed to map_with / filter_with / sort_by. `var:<path>`: `entity[...]` reads and writes of a var path and the var functions' path arguments (`@<unit>` narrows to one unit's id). `name:<kind>:<name>`: a status, table, zone, zone_def, tile_template, template, prefab, event, tag, macro, watcher, schedule, map, team, group, action, rule or passive named in a known argument position, followed through a local assigned only literals, a list of literals and a `!func`'s parameter; plus data values equal to the name (possible matches). `system` adds the channel system's rules and libraries, `templates` / `prefabs` the server libraries you may read, `server` every match (`system` and `server` need an administrator). Each section lists at most the search_result_limit rule's lines. Hosts only; refused in a channel showing a team's view. The index reads formulas as stored: a name built at run time, read from data or passed in (`args`, an event payload) can't be followed; those are listed as references it can't follow. See docs/formula_index_design.md §11.

## !selector

`!selector <def|list|show|describe|remove|rename> ...`

Named selectors (#151): `!find` words stored under a name, used as `@<name>` wherever `!find` words go (`!find @enemies hp<5`, `!foreach @enemies ; ...`, a list target `!action hero volley @enemies`; `!@enemies` negates it, and it ANDs with the other words). `def <name> <words ...>` stores them (a word holding spaces quoted, as `!find` takes it; a selector may use another `@name`, nesting at most 8 deep, never itself); `list`, `show <name>`, `describe <name> [<text ...> | -]`, `remove <name> [confirm]` (refused while stored formulas use it), `rename <name> <new_name>` (rewrites `@name` and select('name') where it is used). A command reads one through the channel's view, as `!find` does; a formula reads `select(name, dead=False)`: every unit it matches. `!find dead @x` applies its words to corpses. Per match, serialized; a system holds its own (`!system selector`), copied into new matches.

- `!selector def <name> <words ...>`  
  Store `!find` words under a name, used as `@<name>`.
- `!selector describe <name> [<text ...> | -]`  
  Say in words what a selector picks; `-` clears it.
- `!selector edit <place ...>`  
  Open a stored text in an editor: `!edit selector <place ...>` (`!help edit`).
- `!selector list`  
  The named selectors of this match.
- `!selector remove <name> [confirm]`  
  Delete a selector.
- `!selector rename <name> <new_name> [templates=yes]`  
  Rename a selector, and `@<name>` where it is used.
- `!selector show <name>`  
  One selector's words.

## !server

`!server <wipe|storage|audit|errors|backups|recover|perms> ...`

This server's data. `!server storage` shows how much disk it uses against its limit. `!server wipe matches|all` (server administrators) deletes every match — `all` also resets the game systems to a fresh `default` and empties the saves folder and the entity templates and the player data; sprites are kept. It asks you to type a confirmation phrase naming the server within 2 minutes; the wiped data is kept 24 hours, and `!server wipe undo` brings it back. Only runs typed on its own. `!server perms` lists which roles hold which capabilities (administrators grant and revoke them).

- `!server audit [n]`  
  Who changed what server-wide, newest first (default the last 15): system edits and their undo, default vars / passives / clamps, log formats, `!store save/load`, `!run`, `!history export/import`, wipes and their undo, template saves / edits / renames / deletes, deleted matches. Administrators only; the bot owner sets how many entries a server keeps (audit_log_entries).
- `!server backups [[file] | restore <n>]`  
  The dated copies of this server's critical files (systems, workspace, player data, system undo history, audit log), taken each time one changes and kept for the days the bot owner sets (server_backup_days, server_backup_count), numbered per file, newest first. `restore <n>` puts systems.json copy n back, re-applying rules to every match (one `!system undo` step); the other files can be copied back by hand. Administrators only.
- `!server errors [<n>] | !server errors show <ref>`  
  This server's crashes from the bot's error log, newest first (default 10): the ref an `Unexpected error (ref N)` reply named, who ran what, the error; `show <ref>` adds the traceback, to pass on to the bot's owner. Administrators only.
- `!server perms [list] | !server perms grant <capability> <role ...> | !server perms revoke <capability> <role ...>`  
  Which Discord roles hold which capabilities on this server (#190): `systems`: edit the game systems and their defaults (`!system` edits, `!defvar`, `!defpassive`, `!gclamp`, `!log format`); `templates`: save, import, edit and delete entity and partial templates, other people's included; `prefabs`: save, import, edit and delete prefabs, other people's included; `host`: create matches (`!match new`, `!match clone`); once a role holds it, only its members and administrators can; `gm`: act as a host of every match on the server (not as its owner: deleting it, `!host add` and the like stay the owner's); `files`: read and write the server's saves folder (`!store save`, `!run`, `!history export / import`, `!match replay`, `!match journal export`); `server`: `!server wipe`, `!server backups`, `!server recover`, `!store load` (it replaces every match and system). A server administrator holds every one. `grant` / `revoke` (administrators) take role mentions, ids or names, one role per word (quote a name with a space); roles are kept by id, so a renamed role keeps its capabilities, and one deleted from the server drops out at the next grant or revoke. Anyone can list them. Changes show in `!server audit`.
- `!server recover [backup <n> | accept [confirm]]`  
  Unlock a server locked because systems.json failed to load and some match had no backup of its system (system_load_failure). Bare: why, which matches, the options. `backup <n>` restores a dated copy of systems.json (`!server backups`); `accept` moves the matches to the default system (their units' vars take its names), after a preview. Matches whose files carry a backup are rebuilt from it either way. Administrators only.
- `!server storage`  
  This server's disk use against its storage limit, broken down largest first: each match and its undo history, templates, old template versions, saves, sprites, corrupt files and the workspace / systems files.
- `!server wipe <matches | all | confirm <phrase ...> | undo>`  
  Delete the server's matches (`all`: also systems, saves and templates) after a typed confirmation; `undo` within 24 hours.

## !simulate

`!simulate <n> [seed=<text>] [steps=<n>] [until=<formula>] [tally=<formula> ...] [units=<ids>] [vars=<paths>] [reactions=<mode>] <command ...>`

Run a command n times, each time on a throwaway copy of every match with its own random rolls, and report what the runs did on this channel's match: each var that changed as a distribution (`ogre.hp: -15 ×80%, -23 ×20%; mean -16.6 (min -23, max -15)`), how often each unit died, the statuses gained and lost, the units spawned, and the ❌ replies. Nothing is kept: every match and its RNG are put back. `seed=` makes the runs reproducible (without it a fresh seed is picked and named in the report). `steps=<k>` runs the command k times per run (three rounds of attacks); `until=<formula>` (read-only, checked after each step) ends a run early and reports how many steps it took, for scripted fights where the command is a macro playing one turn (`steps=` then caps the run, default 100); a winner declared with `declare_winner` is tallied. `tally=<formula>` (read-only, any number of them) records a value at the end of each run. `units=` / `vars=` (comma lists) narrow the report. Status hooks, passives and watchers run as in a real command; choices need `answer=` tokens. `reactions=stop` (default): a run whose action opens a reaction window that waits for answers ends there, the action unresolved, and the report counts those runs; `reactions=pass`: the units still to answer pass, so the action resolves (units whose reaction mode is auto react either way; a batch or macro can answer with its own `!react` lines). Refused for what `!dry` refuses. The steps of all runs together are capped by the owner limit simulate_step_limit. Hosts only.

## !sprite

`!sprite <list [<prefix>] [limit=<n>] | show <picture> | missing>`

The pictures this server has (#698): PNG files in its own sprites folder and in the shared one, each named by its path without `.png` (`mobs/orc`). `list [<prefix>]` names them, the server's own marked `*`. `show <picture>` posts one and says what in the channel's match asks for it. `missing` names every picture the match asks for that the server lacks, with the places asking (units, their statuses, corpses, tiles, zones, definitions, map backgrounds, the picture rules, the unit templates you may read) and the closest names; such a thing is drawn as its glyph. `!system lint <system>` lists the same for a system. The bot's operator puts the files there. Hosts only; `missing` is refused in a channel showing a team's view.

- `!sprite list [<prefix>] [limit=<n>]`  
  Names the server's pictures, its own marked `*`.
- `!sprite missing`  
  Every picture the match asks for that the server lacks.
- `!sprite show <picture>`  
  Posts a picture and says what in the match asks for it.

## !state

`!state [full]`

Show match summary, entities, and map from this channel's POV. `!state full` (host-gated) forces the omniscient view.

- `!state autoupdate [on|off] [reserve=<n>]`  
  Discord: a board of `!state` (summary, roster, map) that refreshes itself after every change, read as the channel's players read it. It posts its messages once (`reserve=`, else the rule autoupdate_reserved_messages, at least 2: the map takes one) and fills them from the top.

## !status

`!status <def|remove|rename|copy|tick|hook|display|message|visibility|when|stack|maxlevel|maxduration|tick_priority|data|tags|removes|blockedby|forbids_actions_with_tag|forbids_actions_with_name|immune_to_actions_with_tag|immune_to_actions_with_name|forbids_actions_with_tag_unless|forbids_actions_with_name_unless|immune_to_actions_with_tag_unless|immune_to_actions_with_name_unless|must_target_source|cannot_target_source|must_target_source_unless|cannot_target_source_unless|grants_unit_tags|cannot_affect_units_with_tag|resist|resist_affects|resist_rounding|on_transform|if_source_lost|team_while|team_priority|team_label|on_team_write|on_death|removed_on_damage|break_at_damage|damage_filter|counter|dispel|transfer|sprite|level|list|info|apply|force> ...`

Status DEFINITIONS — self-describing statuses. Define a status once (its per-tick effect, when it ticks, how it stacks, its max level, default data); applying it to entities instantiates from the definition. A status instance on an entity resolves its behavior from the definition of the SAME name. `tick` is a formula run at the definition's `when` (default turn_end) with self=the bearer and status_name bound — it's where the DoT/regen effect AND any duration decrement / self-removal live (auto-decay is deliberately not built in). Apply with `!status apply <eid> <name> [level] [duration]` (or the status_apply formula primitive), which honors the definition's stack mode (else the status_default_stack rule) AND the target's resistance/immunity. `force` is the same but IGNORES resistance/immunity (the level/increment lands regardless; cross-status blocks still apply). Raw per-entity instance editing stays on `!ent status`. `dispel <eid> <token> [count]` removes statuses matching a name / `tag:<x>` / CSV (no undispellable guard); `transfer <from> <to> <name>` moves a status to another entity, re-applying through the destination's resistance/stacking (a resistible move). `sprite <name> <key|clear> [opacity=<n>] [tint=<name>] [layer=<n>]` sets a graphics OVERLAY drawn over afflicted entities (e.g. a burning overlay; default layer 150, above entities). `hook <name> <on_added|on_removed|on_changed|on_blocked|on_suppressed|on_resumed> <formula>` stores what the status does when it arrives, leaves or changes on a unit (self = the bearer; status_name, old_value, new_value and, on removal, removed_by: expired / dispel / transfer / removes / zone / transform / damage / source / team / death / removed), or when an application doesn't land (on_blocked: block_reason, status_applier, status_level_tried, status_duration_tried; not for a zone's grant), run after the on_status\_\* passives; no formula clears it. `message <name> <gained|lost|changed|blocked|suppressed|resumed> [<format ...> | none | -]` replaces the status\_\*\_message_format line for this status (`none` = no line for it, `-` = the rule's again). `if_source_lost <name> <keep|remove|->` ends it when the unit that applied it dies or leaves. `maxduration <name> <n|->` caps every duration of the status (applications, counters, writes, each layer at its own level; a level entry may set its own `max_duration`); permanent ones stay permanent, and lowering it shortens live instances. `display <name> <format>` sets how the status shows in the `{statuses}` roster placeholder (its fields are placeholders, as in the status_line_format rule); no format clears it. `visibility <name> <formula>` decides which team views see the status (in the unit lines, the description, `!find status:` and image overlays; self = the bearer, status_name and pov_team bound), replacing the status_visibility_condition rule for it; no formula clears it. `forbids_actions_with_tag|forbids_actions_with_name <name> <words>` forbid the bearer actions with those tags / names, `immune_to_actions_with_tag|immune_to_actions_with_name` keep such actions off it; `must_target_source|cannot_target_source <name> <filter|true>` make the bearer's actions target, or keep them off, the unit that applied the status (taunt, fear); each takes a `<field>_unless <name> <formula>` lifting it while true. Subcommands: def, remove, rename, copy, tick, hook, display, when, stack, maxlevel, maxduration, tick_priority, data, tags, removes, blockedby, the action restrictions, list, info, apply, force, dispel, transfer, sprite.

- `!status action <name> <list | remove <action> | <action> <field> <value ...>>`  
  #412: actions the status grants. While a unit holds it they are the unit's actions (`!action ogre frenzy`), listed at `status:<name>.actions.<action>`, with `source` = the status instance (`source.charges -= 1` writes it as status_set does). A field takes the rest of the line (`body`, `prepare`, `before`, ... whole; a JSON list or object for `tags`; else one value): `!status action rage frenzy target entity`, `!status action rage frenzy body "deal_damage(target, 6)"`. Reactions count (`before` / `after`). A team view that can't see the status doesn't list its actions. Level entries add or replace actions by name (`!status level rage 3+ actions frenzy body ...`).
- `!status action_tags <name> [<tag ...> | -]`  
  #412: tags every action the status grants carries, as a container's `action_tags` reach its actions (a status's own `tags` don't).
- `!status apply <eid> <name> [level] [duration] [level=<n>] [duration=<n>] [rounding=<floor|ceil|round>] [source=<unit>] [stack=<refresh|add_level|extend|replace|none>]`  
  Give a unit a status as its definition says: resistance, immunity, blocks and stacking count.
- `!status aura <name> <zone_def|-> [radius=<n>] [metric=<m>] [los] [los=<kind>] [shape=<burst|cone>] [arc=<deg>] [toward=<front|back|left|right>]`  
  #439: every unit holding the status carries a zone of the definition anchored to it (an aura around each of its body cells, radius 0 = the body; metric square_radius, manhattan or euclidean), owned by the holder. Made when the status arrives (applied, a spawn or revive holding it), re-stamped when a level entry changes the radius, deleted when the status ends or the holder dies. `-` removes the field. A level entry may set its own (`!status level <name> <n> aura ...`); there `-` means no aura at that level, and `unset aura` removes the entry's field so the definition's applies. `shape=cone` (#446) points the aura from the holder's body toward a side of it (`toward=`, default front), `arc=` degrees wide (default 90), turning as the holder turns; `los` / `los=<kind>` (#479) keeps only the cells a line of that kind reaches from the holder's body (the line kinds of `los=`), redrawn after each command that changed the match.
- `!status blockedby <name> <tokens ...>`  
  Statuses (names or `tag:<tag>`) that keep this one from landing.
- `!status break_at_damage <name> <n|->`  
  #235: the damage its bearer takes while it holds the status adds up in the instance's `damage_counted` (a display can show `{damage_counted}`), and the status goes once that reaches n (removed_by `damage`; a charged action broken by 100 damage). Narrowed by `!status damage_filter`.
- `!status cannot_affect_units_with_tag <name> [<filter ...>]`  
  A tag filter: status `<name>` can't be applied to a unit whose tags match it (fear on `mindless`; a list = any of them, or an expression `mindless or construct`). Checked with immunity, so a forced application ignores it. `-` or no filter clears it.
- `!status cannot_target_source <name> [<filter ...> | true]`  
  Taunt and fear (#497): while the bearer holds status `<name>`, its actions whose tags match the filter (`true` = every action) can't target the unit that applied the status: a single unit target is refused, a list drops it. Only `entity` / `entity_list` targets are judged, a reaction's own target included; any part of the source's body counts as the source. A status with no source, or whose source died or left, restricts nothing. `-` or no filter clears it.
- `!status cannot_target_source_unless <name> [<formula ...>]`  
  An expression that lifts `cannot_target_source` while true: self = the bearer; actor, action_name, action_tags, target (the unit or list the action names) and status_name bound (`status_source(self, status_name)` reads the source). A formula that fails keeps the rule and the refusal names the error. No formula clears it.
- `!status color <name> <colour|-> [ascii=<name>]`  
  #114: a colour (`!map colors`) for its bearer on the map while it holds the status, over the unit's own `color` and its team's (in images the unit's outline). `ascii=<name>` picks the text map's colour (else the nearest text colour, W27). Of several, the highest `display_priority` shows; picked apart from the glyph. `-` clears both.
- `!status copy <name> <new_name>`  
  Copy a status definition under a new name, to make a variant.
- `!status counter <eid> <name> <add|set> <value> [field]`  
  Add to a number of a unit's status, or set it: its duration, or the field named.
- `!status damage_filter <name> [<filter ...>]`  
  A tag filter on what damage counts toward removed_on_damage and break_at_damage: a component counts when its filter tags (its tags, the packet's, `pool:<var>`) match (`pool:hp`, `physical and not true_damage`). Each pool's damage taken counts by the share of its components that match. `-` or none clears it.
- `!status data <name> <path> <value>`  
  A default value every new instance starts with.
- `!status def <name> [key=value ...]`  
  Define a status, or change the options of one (`when=`, `stack=`, `tick=`, ...); any other `key=value`, or `data={"dmg": 1}` for several at once, is its default data.
- `!status describe <name> [<text ...> | -]`  
  What a status does, in your words, read by players in the description of every unit holding it (`!ent info`), in `!status list` (the first line) and `!status info`. No text shows it, `-` clears it. It is the definition's data `description`.
- `!status dispel <eid> <token> [count]`  
  Take statuses matching a name, `tag:<tag>` or a comma list off a unit, at most `count` of them.
- `!status display <name> [<format ...>]`  
  How the status shows in a unit's line, its fields as `{placeholders}`; without a format the rule's line again.
- `!status display_priority <name> <n|->`  
  #114: which status's glyph / colour a unit shows when it holds several: the highest number (default 0; a tie goes to the status gained first). `-` clears.
- `!status duration_mode <name> <manual|auto|->`  
  #233: who counts the status's duration down. `manual`: the GM's tick formula (`status_counter_add(self, status_name, -1)`), or nothing. `auto`: the engine takes 1 off at its `duration_when` (`!status duration_when`; default when it ticks), after the tick formula, and removes it at 0 (removed_by `expired`); every layer counts down, a permanent status stays. `-` goes back to the status_default_duration_mode rule. An instance's own key and level entries override the definition's.
- `!status duration_when <name> <turn_end|turn_start|round_start|round_end|source_turn_start|source_turn_end|never|->`  
  #233: when an automatic duration (`duration_mode auto`) counts down, apart from when the status ticks. 'Until your next turn' is duration 1 with `turn_start`; 'until the caster's next turn' `source_turn_start` (the applier's clock, as for ticks). `-` goes back to the default: the status's tick_when, else the status_tick_when rule for a status that rule ticks, else turn_end.
- `!status edit <place ...>`  
  Open a stored text in an editor: `!edit status <place ...>` (`!help edit`).
- `!status effect <name> add <name> <effect> [<field>=<value> ...] | !status effect <name> remove <name> | !status effect <name> list | !status effect <name> clear`  
  #624: sprite effects the status draws on its bearer in images while the view sees it (`!help effects`): `!status effect frozen add ice tint color=cyan strength=60`, `remove`, `list`, `clear`. A level entry adds or replaces records by name (`!status level frozen 3+ sprite_effects add ...`); an instance's own `sprite_effects` key replaces the definition's.
- `!status forbids_actions_with_name <name> [<name ...>]`  
  Set the action names of status `<name>`: its bearer can't use actions with one of them. `-` or no names clears it. A status instance holding `forbids_actions_with_name` replaces this list.
- `!status forbids_actions_with_name_unless <name> [<formula ...>]`  
  An expression that lifts `forbids_actions_with_name` while true: self = the bearer; actor, action_name, action_tags, target and status_name bound. A formula that fails keeps the restriction and the refusal names the error. No formula clears it.
- `!status forbids_actions_with_tag <name> [<tag ...>]`  
  Set the action tags of status `<name>`: its bearer can't use actions with one of them. `-` or no tags clears it. A status instance holding `forbids_actions_with_tag` replaces this list.
- `!status forbids_actions_with_tag_unless <name> [<formula ...>]`  
  An expression that lifts `forbids_actions_with_tag` while true: self = the bearer; actor, action_name, action_tags, target and status_name bound. A formula that fails keeps the restriction and the refusal names the error. No formula clears it.
- `!status force <eid> <name> [level] [duration] [level=<n>] [duration=<n>] [source=<unit>] [stack=<refresh|add_level|extend|replace|none>]`  
  Give a unit a status past its resistance and immunity; blocks by other statuses still count.
- `!status glyph <name> <glyph|clear>`  
  #114: one character shown on the map in place of its bearer's own glyph while it holds the status (a stunned unit as `z`); in images it is the glyph a unit without a sprite is drawn with. Of several statuses with a glyph, the highest `display_priority` shows (a tie: the one gained first). Hidden under a disguise and from a view the status's visibility hides it from; the legend reads `orc (stunned)`. An instance key and level entries override it. `clear` clears (`-` is a glyph).
- `!status grants_unit_tags <name> [<tag ...>]`  
  The tags a unit carries while it bears status `<name>` (a `zombified` status makes it `undead`). `-` or no tags clears it; an instance holding the key replaces the definition's list. Engine tags (corpse, part, segment, rider, vehicle, map_carrier) are refused.
- `!status history <name> [<n>]`  
  The earlier versions of a status, newest first, each with the edit that replaced it, who made it and when; with a number, that version in full beside the definition as it stands. A command that changes or removes one keeps the version it replaced (an undo too), up to definition_history_limit.
- `!status hook <name> <on_added|on_removed|on_changed|on_blocked|on_suppressed|on_resumed> [<formula ...> | -]`  
  A formula for the moment the status lands, leaves, changes or is blocked, suppressed or resumed (self = the bearer).
- `!status if_source_lost <name> <keep|remove|->`  
  #267: what the status does when the unit that applied it (its source, `status_source`) dies, is destroyed as a body part or leaves the match: `keep` leaves it, `remove` removes it (removed_by `source`; taunts, grapples, concentration). `-` goes back to the status_default_if_source_lost rule. An instance's own key and level entries override the definition's. A status records only its latest applier.
- `!status immune_to_actions_with_name <name> [<name ...>]`  
  Set the action names of status `<name>`: actions with one of them can't target its bearer (or the bearer's parts; an entity_list target drops it). `-` or no names clears it. A status instance holding `immune_to_actions_with_name` replaces this list.
- `!status immune_to_actions_with_name_unless <name> [<formula ...>]`  
  An expression that lifts `immune_to_actions_with_name` while true: self = the bearer; actor, action_name, action_tags, target and status_name bound. A formula that fails keeps the restriction and the refusal names the error. No formula clears it.
- `!status immune_to_actions_with_tag <name> [<tag ...>]`  
  Set the action tags of status `<name>`: actions with one of them can't target its bearer (or the bearer's parts; an entity_list target drops it). `-` or no tags clears it. A status instance holding `immune_to_actions_with_tag` replaces this list.
- `!status immune_to_actions_with_tag_unless <name> [<formula ...>]`  
  An expression that lifts `immune_to_actions_with_tag` while true: self = the bearer; actor, action_name, action_tags, target and status_name bound. A formula that fails keeps the restriction and the refusal names the error. No formula clears it.
- `!status info <name>`  
  One definition with every setting.
- `!status layer <set <eid> <name> <n> [level=<n>] [duration=<n|permanent>] | remove <eid> <name> <n>>`  
  Edit one layer of a status (#625), numbered as `!status layers` lists them: `set` changes its level and / or duration, `remove` takes it away (the last one removes the status). A layered front is rebuilt, so a layer another dominates drops. Formulas: status_layer_set / status_layer_remove (0-based).
- `!status layers <eid> <name>`  
  A status's layers, numbered (#625): under the layered stack mode highest level first, under layered_sum oldest first (the levels summed); a status without layers shows its one. Players read it through the channel's view.
- `!status level <name> list | !status level <name> <level> remove | !status level <name> <level> unset <field> | !status level <name> <level> <field> <value ...>`  
  Per-level data (#259): an entry for an exact level (`3`) or a level and up (`3+`) holding fields that apply while an instance is at that level, read live: the definition's fields, then each matching `N+` entry by ascending N, then the exact entry, a later one's key replacing an earlier one's (a dict merges key by key, a list replaces whole: restate a list to extend it), and an instance's own key wins over all of them. Fields: tick, tick_when (or when), display, sprite, the action restriction lists and their `_unless`, grants_unit_tags, cannot_affect_units_with_tag (each edited as its `!status` subcommand does), `modifiers.<key>.<field>` (records added under the instance's own; a record the instance holds under the same key wins), and any other field as data that status_get / status_has_path and `{statuses}` placeholders read when the instance lacks it. Not stack, max_level, tags, removes, blocked_by, hooks or data: they decide how a status arrives or what kind it is. Example (a freeze that forbids sprint and rest, and dodge too from level 3): `!status level freeze 1+ forbids_actions_with_name sprint rest`, `!status level freeze 3+ forbids_actions_with_name sprint rest dodge`. `del <field>` removes a field (a dotted path), `drop` the entry, `list` shows them; status_level_data(eid, name, level=None) reads what the entries give.
- `!status list`  
  The status definitions of this match.
- `!status maxduration <name> <n|->`  
  The longest duration it can have; `-` for no limit.
- `!status maxlevel <name> <n>`  
  The highest level it can reach; 0 for no limit.
- `!status message <name> <gained|lost|changed|blocked|suppressed|resumed> [<format ...>|none|-]`  
  The log line for one thing that happens to the status; `none` for no line, `-` for the rule's again.
- `!status must_target_source <name> [<filter ...> | true]`  
  Taunt and fear (#497): while the bearer holds status `<name>`, its actions whose tags match the filter (`true` = every action) must target the unit that applied the status: a single unit target must be it, a list must include it. Only `entity` / `entity_list` targets are judged, a reaction's own target included; any part of the source's body counts as the source. A status with no source, or whose source died or left, restricts nothing. `-` or no filter clears it.
- `!status must_target_source_unless <name> [<formula ...>]`  
  An expression that lifts `must_target_source` while true: self = the bearer; actor, action_name, action_tags, target (the unit or list the action names) and status_name bound (`status_source(self, status_name)` reads the source). A formula that fails keeps the rule and the refusal names the error. No formula clears it.
- `!status on_death <name> <keep|remove|->`  
  What the status does when its bearer dies: `keep` leaves it on the corpse (a revive brings it back), `remove` takes it off after the on_death passives, before the corpse is made (removed_by `death`; its on_removed hooks fire, no loss line). `-` = the status_default_on_death rule. An instance key or a level entry sets it too.
- `!status on_team_write <name> <keep|remove|->`  
  #344: what a direct write of the team (`!ent set_var u team red`, a formula's `entity[u].team = ...`) does to the status: `keep` (it keeps deciding the team; the write sets the home team, with a ⚠️), `remove` (it goes, removed_by `team`). `-` = the team_write_while_status rule.
- `!status on_transform <name> <keep|drop|->`  
  What a transform does with this status: `keep` = it survives every transform, replace and revert (a new form immune to it still takes it), `drop` = every one of them takes it (on_removed fires, removed_by `transform`). `-` goes back to the flavor's default: `!ent transform` keeps it unless the new form is immune, `!ent replace` drops it. An instance's own `on_transform` key and level entries (`!status level`) override the definition's.
- `!status overlay_effect <name> add <name> <effect> [<field>=<value> ...] | !status overlay_effect <name> remove <name> | !status overlay_effect <name> list | !status overlay_effect <name> clear`  
  #624: sprite effects on the status's overlay sprite (`!status sprite`), with the same grammar as `!status effect`: a flame overlay flipped, a shield overlay at half opacity.
- `!status passive <name> <add <passive_id> <when> [target=PATH] [scope=exact|children|deep] [priority=<n>] [extra_turns=on|off] [joiners=on|off] [group_turns=on|off] [condition=<expr>] "<formula>" | remove <passive_id> | list | clear>`  
  #411: passives the status holds. While a unit holds the status they fire as the unit's own (self = the bearer, globals / team / own / held by priority), with `passive_source` = `status:<name>` and `passive_status` = the status bound: `!status passive thorns add spike on_damage_taken "deal_damage(attacker, 2)"`. A level entry adds or replaces passives by id (`!status level thorns 3+ passives add ...`); an instance's own `passives` key replaces the definition's. `!passive list <unit>` lists them under the status.
- `!status remove <name> [confirm]`  
  Delete a status definition; units holding the status keep it without its behaviour.
- `!status removed_on_damage <name> <on|off>`  
  #235: on = its bearer taking damage removes the status (removed_by `damage`; sleep, a shutdown). Damage is a damage packet's amount taken above 0 (deal_damage, `!ent damage`; a raw `!ent hp` doesn't count), narrowed by `!status damage_filter`. Heals never touch it.
- `!status removes <name> <tokens ...>`  
  Statuses (names or `tag:<tag>`) this one takes off a unit when it lands.
- `!status rename <name> <new_name> [templates=yes]`  
  Rename a status definition with its live instances (units, body parts, corpses) and the references naming it: other definitions' removes / blocked_by and status_immune / status_resist / \__status_immune / \__status_redirect anywhere in units' vars (equipped items too). No status hooks fire. Formulas and macros naming it are rewritten; what could only be guessed is listed and left. Server templates and prefabs keep the old name (listed) unless `templates=yes` rewrites them too.
- `!status resist <eid> <name> [level] [duration=<n>] [rounding=<floor|ceil|round>]`  
  Show what an application of `<name>` at `[level]` (default 1) would land at on the unit, step by step (#232): each matching status_resist record (flat `sub`, percentile `mul` / `div`, weakness as a negative flat or a factor above 1) with its token, priority and source (innate, an equipped root, a status the unit holds), in the order they fold (status_resist_op_priority), then the rounding. Immunity says so. Records: `status_resist: {freeze: 1}` is flat 1; `{freeze: {op: mul, value: 0.5}}` halves; a list holds several. They come from the unit's own status_resist / status_immune vars, those under the status_resist_sources roots, and every status it holds (its instance data, else its definition at its level; never to itself). status_resisted(...) reads the same in a formula.
- `!status resist_affects <name> <level|duration|both|->`  
  What resistance and weakness change on this status (#232): its level (default), its duration (for a status whose level doesn't matter: flat resistance takes turns off, a factor scales it) or both. A result below 1 doesn't apply; a status with no duration has none to change. Level entries (`!status level`) can set it per level.
- `!status resist_rounding <name> <floor|ceil|round|->`  
  How this status's resisted level or duration rounds, over the status_resist_rounding rule (#232); an application's `rounding=` overrides it in turn. `-` goes back to the rule.
- `!status revert <name> [<n>]`  
  Bring back an earlier version of a status (`!status history <name>` numbers them; the newest one without a number), a removed one too. The version it replaces is kept in its place; an undo step.
- `!status sprite <name> <key|clear> [opacity=<n>] [tint=<color>] [layer=<n>]`  
  A picture drawn over units that have the status, with its opacity, tint and layer.
- `!status stack <name> <layered|layered_sum|refresh|add_level|extend|replace|none>`  
  What a second application does: another layer, a refreshed or longer duration, a higher level, a replacement, or nothing.
- `!status suppressed_countdown <name> <counts|pauses|->`  
  Whether its duration goes on counting while it is suppressed.
- `!status suspended_by <name> [<tokens ...>|-]`  
  Statuses (names or `tag:<tag>`) that suppress this one while the bearer has them.
- `!status suspended_while <name> [<formula ...>|-]`  
  A condition that suppresses the status on its bearer while true: it stays, and does nothing.
- `!status tags <name> <csv ...>`  
  Its tags, comma-separated: what dispels, immunities and `tag:` filters match.
- `!status team_label <name> <<text ...> | ->`  
  #344: what the team line calls the effect while the status decides the unit's team: charmed, mind-controlled, possessed, bribed (default: the status's name). The line is the team_status_line_format rule (`!ent info`, `{team_status}`).
- `!status team_priority <name> <n|->`  
  #344: among the team statuses a unit holds, the highest decides its team (default 0); ties go to the latest application. A possession at 10 holds against a charm cast later at 0. An instance key or a level entry sets it too.
- `!status team_while <name> <team|@source|->`  
  #344: while a unit holds the status it counts as that team (charm, possession, bribery): its team var holds the effective team, so relations, POV, fog, the turn order and team turns follow, and `home_team(eid)` reads its own. `@source` = the team its source (the applier) has when it lands. Of several team statuses the highest `team_priority` decides, ties by the latest application; a suppressed one gives no team. When the last goes, the unit returns to its home team. A direct write of the team sets the home team (`on_team_write` / the team_write_while_status rule say what it does to the status). A body part's team follows its body's, so on a part it does nothing.
- `!status tick <name> <<formula ...> | ->`  
  The formula the status runs at its `when`, self = the bearer; `-` clears it.
- `!status tick_priority <name> <n|->`  
  The order a unit's statuses tick in when several tick at the same moment: highest first, as passives run (any number, default 0; ties keep the order the unit gained them). So regeneration at 10 ticks before poison at 0 whichever came first. A level entry or the instance can hold its own. `-` goes back to 0.
- `!status transfer <from> <to> <name>`  
  Move a status from one unit to another, through the receiver's resistance and stacking.
- `!status view <eid> <name>`  
  #486 (hosts): a status a unit holds, field by field as it reads now at the instance's level, each with its origin: the instance, a level entry (which one) or the definition; the engine fields still on their rule's default are named last.
- `!status visibility <name> [<formula ...> | -]`  
  A condition deciding which team views see the status (pov_team bound); `-` follows the rule again.
- `!status when <name> <turn_end|turn_start|round_start|round_end|source_turn_start|source_turn_end|never>`  
  When it ticks: a moment of the bearer's turn, of the round, or of the turn of the unit that applied it.
- `!status why <eid> <name>`  
  #366 (hosts): why a unit holds a status from a grant, or doesn't: the instance now (its own, held by which grants, lingering), then every zone, tile under its body and item that grants the status, each with whether it reaches the unit (the bodies rule, its grant_condition's result or error) and the level it gives, then what the application would meet (a part redirect or immunity, immunity, blocked_by, full resistance).

## !store

`!store save <name> | !store load <name>`

Save/load this server's matches, game systems and channel bindings (files in the server's own saves folder; server administrators only).

- `!store load <name>`  
  Load matches, game systems and channel bindings from a JSON file in this server's saves folder, REPLACING the server's current matches and systems (server administrators). Gamerules the save lacks take their defaults; ones that no longer exist are dropped.
- `!store save <name> [include_history=yes] [overwrite]`  
  Save this server's matches, game systems and channel bindings to a JSON file in its saves folder (plain names only; server administrators); saved templates, prefabs and player data aren't in it. Each server has its own folder. By default excludes per-match autosave history (which can be large); pass `include_history=yes` to bundle the round/turn/command/manual saves for full campaign backup.

## !system

`!system <subcommand> ...`

Manage this server's GameSystems and defaults (server/channel). Every server has its own systems, starting with its own `default`.

- `!system access <system> <set <key> <level> | clear <key> | list>`  
  Edit a GameSystem's command_access rule — the SYSTEM-WIDE default access policy inherited by every match on the system (command_access is a dict rule, so `!system set` can't touch it). `set <key> <level>` keys on a command ("find") or command+sub ("ent dump"); levels: all / host / host_only / owner. Refreshes live matches. This is the BASELINE — per-match `!host access` overrides take precedence and survive this refresh. Use it for a system whose matches should default to fog-of-war read restrictions; use `!host access` for one match.
- `!system alias <list <system> | info <system> <name> | def <system> <name> <expansion ...> | describe <system> <name> [<text ...> | -] | remove <system> <name> | promote <system> <name>>`  
  Manage a GameSystem's alias library. Aliases are copied into every NEW match created under this system (same inherit-at-create pattern as tile templates and formula functions); a live match takes the system's with `!match sync aliases`. Forms: `def <sys> <name> <expansion>`, `del <sys> <name>`, `list <sys>`, `info <sys> <name>`, `promote <sys> <name>` (copy the channel's match's alias into the system). The expansion's first token must be a real registered command (no alias chains).
- `!system clamp <add <system> <path> [max=N|varpath] [min=N|varpath] [mode=soft|hard] | remove <system> <path> | list <system>>`  
  A system's default clamps (default_clamps) by name, with the grammar of `!gclamp` and no match needed.
- `!system damage <list <system> | info <system> <name> | add <system> <name> ... | edit <system> <name> ... | move <system> <name> ... | rename <system> <name> <new_name> | remove <system> <name> | promote <system> <name>>`  
  A GameSystem's damage steps, with the grammar of `!damage step` (the system name after the action). Copied into every NEW match on the system; a live match takes them with `!match sync damage`. `promote <sys> <name>` copies one from the channel's match.
- `!system data <set <system> <path> <value ...> | unset <system> <path ...> | get <system> <path> | list <system> [<path>] | private <system> <path> [on|off]>`  
  Rulebook data (#716): what a rulebook prints as tables (damage type against armour, XP thresholds, prices), kept on the system. `set <sys> armor.plate.slash 3` stores a value at a dotted path; a JSON object (`{"slash": 3, "stab": 1}`) stores one entry per value, a list is one value. Formulas read it with `system_data('armor.plate.slash')`, a group as a dict; they can't change it. Read live: an edit reaches every match on the system at once. A child system inherits it entry by entry. Everyone may read it; `private <sys> <path>` hides a path and what stands under it from players.
- `!system default <server|channel> <name>`  
  Set the GameSystem new matches use: this server's default, or this channel's own.
- `!system defpassive <add <system> <id> <when> [target=PATH] [scope=exact|children|deep] [priority=<n>] [extra_turns=on|off] [joiners=on|off] [group_turns=on|off] [condition=<expr>] <formula ...> | remove <system> <id> | extra_turns <system> <id> <on|off|default> | joiners <system> <id> <on|off|default> | group_turns <system> <id> <on|off|default> | enable <system> <id|all> | disable <system> <id|all> | priority <system> <id> <n> | list <system> | hooks <system>>`  
  A system's default passives (default_entity_passives) by name, with the grammar of `!defpassive` and no match needed: a setup file edits a system before any match uses it. A formula may call the system's own `!func`s.
- `!system defvar [map|match] <add <system> <path> <value> | remove <system> <path> | list <system>>`  
  A system's default unit vars (default_entity_vars), or with `map` / `match` its default map / match vars, by name, with the grammar of `!defvar` and no match needed.
- `!system describe <name> <text ...>`  
  Set a GameSystem's description (shown in `!system list` and `!system info`); `-` clears it. Each system's own, not inherited.
- `!system diff <name> <other>`  
  The gamerules and library entries (aliases, tile templates, formula functions, status definitions, tables, macros) whose effective values differ between two systems, each rule with where its value comes from (own, inherited from a named system, or the engine default).
- `!system effect <system> team add <name> <effect> [<field>=<value> ...] | !system effect <system> team remove <name> | !system effect <system> team list | !system effect <system> team clear | !system effect <system> active add <name> <effect> [<field>=<value> ...] | !system effect <system> active remove <name> | !system effect <system> active list | !system effect <system> active clear | !system effect <system> corpse add <name> <effect> [<field>=<value> ...] | !system effect <system> corpse remove <name> | !system effect <system> corpse list | !system effect <system> corpse clear`  
  #624: edit one of the engine's sprite-effect looks with the `!ent effect` grammar: `team` (team_sprite_effects: every unit drawn as a picture; an outline in its colour by default), `active` (active_unit_sprite_effects: the acting unit, with active_unit_highlight on) or `corpse` (corpse_sprite_effects: a corpse drawn with its living sprite). The rule's JSON is rewritten and the system's matches refresh. `!help effects`.
- `!system export <system> <file> [chain=require|include|flatten] [templates=none|used|all|<a,b>] [prefabs=none|used|all|<a,b>] [full] [overwrite]`  
  Write a system to a saves file `!system import` reads back, on this server or another. A system with a parent: `chain=require` (default) writes it alone and the import needs a system of the parent's name, `include` writes its ancestors too, `flatten` writes it as a root holding every value it inherits. `templates=` / `prefabs=`: none (default), all, used (those its formulas, macros and aliases name, prefabs saved under it, and every partial they reference) or a list of names. `full` = chain=include templates=used prefabs=used. A server administrator or the `files` capability.
- `!system func <list <system> | info <system> <name> | history <system> <name> [<n>] | revert <system> <name> [<n>] | def <system> <name> <params> <body ...> | describe <system> <name> [<text ...> | -] | remove <system> <name> [confirm] | rename <system> <name> <new_name> [templates=yes] | promote <system> <name>>`  
  Manage a GameSystem's formula function library with the grammar of `!func` (`def <sys> <name> <params> <body>`, params one token: `a,b` or `-`). Copied into every NEW match on the system (and the systems inheriting from it); a live match takes it with `!match sync funcs`. `promote <sys> <name>` copies a function from the channel's match into the system. Editing an inherited function makes it this system's own; deleting one hides it (`!system unset <sys> formula_functions:<name>` brings it back).
- `!system healing <list <system> | info <system> <name> | add <system> <name> ... | edit <system> <name> ... | move <system> <name> ... | rename <system> <name> <new_name> | remove <system> <name> | promote <system> <name>>`  
  A GameSystem's healing steps, with the grammar of `!healing step` (the system name after the action). Copied into every NEW match on the system; a live match takes them with `!match sync healing`. `promote <sys> <name>` copies one from the channel's match.
- `!system history [n]`  
  The server-wide edits `!system undo` can take back (system rules, libraries, defaults, `!defvar` / `!defpassive` / `!gclamp`, log formats, default-system pointers), newest first, with who ran each and when. Administrators only.
- `!system import <file> [as=<name>] [mode=replace|merge]`  
  Install the system file `!system export` wrote: each system in it is created, or one of the same name `replace`d (default: it becomes the file's) or `merge`d (the file's rules and library entries win, the server's others stay). `as=` names the file's system on this server (its ancestors keep their names). Matches on it take its rules at once; its libraries reach new matches (`!match sync all` brings them to a live one). Templates and prefabs in the file are saved, one of the same name replaced (the old version kept 24 hours). One `!system undo` step for the systems. Needs the `systems` and `files` capabilities (and `templates` / `prefabs` when the file carries them).
- `!system info <name> [full]`  
  What a GameSystem changes: the rules it and the systems it inherits from set (value, default, what the rule is about), its custom rules and its libraries. `full` adds the rules left at their defaults and every whole description, as a text file (attached on Discord, a window in the GUI).
- `!system labels <list <system> | set <system> <var_path> <label ...> | remove <system> <var_path ...>>`  
  Player-facing var labels: `set <sys> <var_path> <label>` makes players read the label in place of the var's key. A dotted path (`stats.str`) labels that var; a bare key (`damage`) labels the key at any depth, and a path label wins over a key label. Labels show only while the var_labels_enabled rule is on, and only in player reads: the description's data section (`!ent info`) and a dict's keys printed by a placeholder of the short card or roster line; `!ent dump`, `!find show:`, formulas and selectors keep the keys. Values are shown as stored. Read live from the system (a match takes no copy); a child system inherits its parent's labels, and removing an inherited one hides it (`!system unset <sys> var_labels:<path>` brings it back).
- `!system linekind <list <system> | set <system> <name> <spec ...> | remove <system> <name ...>>`  
  Line kinds (#107): the line_kinds rule. `set <sys> <name> <kind>` names what stops a line of that kind: `sight` (opacity), `move` (what blocks a walk), `tag:<filter>` (a cell whose tile, or a zone covering it, has tags matching the filter) or `when:<expression>` (true = the cell stops the line; self = the caster, tile_x / tile_y / tile_map bound). `los=<name>` then picks it on the area builders, the line searches, has_los / raycast / first_opaque and in shapes: `radiation tag:lead` passes a thin wall and stops at the lead one. A child system inherits its parent's kinds entry by entry.
- `!system lint <name>`  
  Check every formula a system and its matches store at once: formula rules, default passives, the system's tile hooks, functions and status ticks / hooks, and in each match its functions, passives (global, team, unit), unit actions, watchers, status ticks, tile and zone hooks and block / opaque conditions. Each was checked when stored, but a later edit (a deleted function, a rule changed on a parent) can leave formulas that fail at use, many of them silently. A call to a function the system's library lacks is a ⚠️ at system level (a match may define it); anything else is a ❌. Administrators only: it lists every match's units.
- `!system list`  
  List existing GameSystems.
- `!system macro <list <system> | info <system> <name> | show <system> <name> | history <system> <name> [<n>] | revert <system> <name> [<n>] | set <system> <name> <body ...> | describe <system> <name> [<text ...> | -] | rename <system> <name> <new_name> [templates=yes] | copy <system> <name> <new_name> | remove <system> <name> [confirm] | promote <system> <name> [trust]>`  
  Manage a GameSystem's macros with the grammar of `!macro` (the system name after the action). Copied into every NEW match on the system (and the systems inheriting from it); a live match takes them with `!match sync macros`. `promote <sys> <name>` copies one from the channel's match into the system. Editing an inherited entry makes it this system's own; deleting one hides it (`!system unset <sys> macros:<name>` brings it back). A system macro has no author, so it runs as a host's: promoting a macro a player wrote needs `trust` after the name.
- `!system modgroup <list <system> | set <system> <name> [pick=<highest|lowest|expr>] [tags=<filter>] [not_tags=<filter>] | remove <system> <name ...>>`  
  Typed modifier stacking (#640): the modifier_stack_groups rule. `set <sys> <name> pick=highest|lowest|<expr> tags=<filter> [not_tags=<filter>]` makes the modifier records whose tags match one group, of which apply_mods keeps one: the highest or lowest by the result it gives (folded with the base and the records in no group), or the one an expression returns (a record, its key or its index; `stack_candidates` holds the records, each with its `result`, `stack_base` the base). Groups pick in the order they were made; a record one leaves out is gone for the next. `!mod show <unit> <stat> <base>` lists what each group left out. A child system inherits its parent's groups entry by entry.
- `!system new <name> [parent=<system>]`  
  Create a GameSystem, optionally inheriting from another: a child holds only its own overrides and reads everything else (rules, structured rules, aliases, tile templates, formula functions, status definitions, tables, macros) live from its parent chain.
- `!system parent <name> <parent|none>`  
  Make a GameSystem inherit from another, or with `none` stand on its own (the values it inherited become its own, so nothing changes). A loop is refused, and a chain longer than the bot owner's system_chain_depth. Its matches and those of the systems inheriting from it refresh.
- `!system remove <name>`  
  Delete a GameSystem (aliases: del/remove/rm). Guarded: the system must exist, at least one system must remain, it can't be the global default (reassign that first), no other system may inherit from it (`!system parent`), and no live match may still be bound to it (rebind/delete those matches first). Per-server/channel default pointers at the deleted system are scrubbed and fall back to the global default.
- `!system rename <name> <new_name>`  
  Rename a GameSystem. Its matches, the systems inheriting from it and the server / channel defaults follow; undo snapshots that still name the old system restore onto the renamed one.
- `!system rule <new <system> <name> <type> default=<value> [min=<n>] [max=<n>] [choices=<a,b>] [params=<params>] [desc=<text>] | edit <system> <name> <option=value ...> | list <system> | show <system> <name> | rename <system> <name> <new_name> [templates=yes] | remove <system> <name> [confirm]>`  
  Custom gamerules (#715), declared by the system itself: `new <sys> <name> <int|float|bool|text|formula> default=<value>` with `min=` / `max=` for a number, `choices=a,b` for a text, `params=target,bonus=0` for a formula and `desc=`. From then on `!system set <sys> <name> <value>`, `!system unset`, `!help rule`, `!help find`, `!system rules` / `info` / `diff`, a child system and an export treat it like an engine rule, and every reply names it as a custom rule of its system. Formulas read it with `rule_get('<name>')`, a formula rule runs with `rule_eval('<name>', target=...)`; the engine itself does nothing with it. Read live: an edit reaches every match on the system at once. `rename` rewrites the formulas naming it on the system and its matches; `remove` refuses while some still do. An engine rule's name can't be taken. To set or read any rule: `!system set`, `!help rule <rule>`.
- `!system rules [<system>] [full]`  
  The rules the system (else the channel's) changes from the engine's defaults, and its custom rules. `full` gives every rule with its description, type and default as a text file (attached on Discord, a window in the GUI).
- `!system schema <list <system> | set <system> <var_path> <type> [choices=<a,b>] [min=<n|path>] [max=<n|path>] | remove <system> <var_path ...>>`  
  Optional var schemas (#192): `set <sys> <var_path> <type>` says what a unit var holds when it exists. Types: `number`, `int` (5.0 is stored as 5), `text` (with `choices=a,b,c`), `bool`, `list`, `dict`, `unit` (text naming a unit or corpse when written), `any`; `min=` / `max=` bound a number (a number or a var path read from the unit: `max=max_mana`). A path is dotted, `*` standing for one segment (`inventory.*.amount`), or `*.<key>` for that key at any depth. Checked on every unit, body part and corpse var write, on spawn, summon and transform, and on template and prefab saves and imports, per the var_schema_mode rule (refuse / warn / off). A missing var is fine. Engine vars (hp, team, footprint, ...) take no schema. A schema over existing data changes nothing: the reply and `!system lint` name the units it breaks. Read live from the system (a match takes no copy); a child system inherits its parent's schemas, and removing an inherited one hides it (`!system unset <sys> var_schemas:<path>` brings it back). Team, match, map, zone and tile data aren't covered.
- `!system selector <list <system> | info <system> <name> | show <system> <name> | def <system> <name> <words ...> | describe <system> <name> [<text ...> | -] | rename <system> <name> <new_name> [templates=yes] | copy <system> <name> <new_name> | remove <system> <name> [confirm] | promote <system> <name>>`  
  Manage a GameSystem's named selectors with the grammar of `!selector` (the system name after the action). Copied into every NEW match on the system (and the systems inheriting from it); a live match takes them with `!match sync selectors`. `promote <sys> <name>` copies one from the channel's match into the system. Editing an inherited entry makes it this system's own; deleting one hides it (`!system unset <sys> selectors:<name>` brings it back).
- `!system set <name> <key> <value>`  
  Change a GameSystem setting (booleans/int auto-coerced). Use "" to clear a string rule.
- `!system status <list <system> | info <system> <name> | history <system> <name> [<n>] | revert <system> <name> [<n>] | def <system> <name> | rename <system> <name> <new_name> [templates=yes] | copy <system> <name> <new_name> | tick <system> <name> <<formula ...> | -> | hook <system> <name> <on_added|on_removed|on_changed|on_blocked|on_suppressed|on_resumed> [<formula ...> | -] | message <system> <name> <gained|lost|changed|blocked|suppressed|resumed> [<format ...>|none|-] | display <system> <name> [<format ...>] | visibility <system> <name> [<formula ...> | -] | when <system> <name> <turn_end|turn_start|round_start|round_end|source_turn_start|source_turn_end|never> | sprite <system> <name> <key|clear> [opacity=<n>] [tint=<color>] [layer=<n>] | stack <system> <name> <layered|layered_sum|refresh|add_level|extend|replace|none> | maxlevel <system> <name> <n> | maxduration <system> <name> <n|-> | data <system> <name> <path> <value> | describe <system> <name> [<text ...> | -] | tick_priority <system> <name> <n|-> | resist_affects <system> <name> <level|duration|both|-> | resist_rounding <system> <name> <floor|ceil|round|-> | on_transform <system> <name> <keep|drop|-> | if_source_lost <system> <name> <keep|remove|-> | team_while <system> <name> <team|@source|-> | aura <system> <name> <zone_def> [radius=<n>] [metric=<m>] [los] [los=<kind>] [shape=<burst|cone>] [arc=<deg>] [toward=<front|back|left|right>] | aura <system> <name> - | team_priority <system> <name> <n|-> | team_label <system> <name> <<text ...> | -> | on_team_write <system> <name> <keep|remove|-> | on_death <system> <name> <keep|remove|-> | removed_on_damage <system> <name> <on|off> | break_at_damage <system> <name> <n|-> | damage_filter <system> <name> [<filter ...>] | level <system> <name> list | level <system> <name> <level> remove | level <system> <name> <level> unset <field> | level <system> <name> <level> <field> <value ...> | tags <system> <name> <csv ...> | removes <system> <name> <tokens ...> | blockedby <system> <name> <tokens ...> | forbids_actions_with_tag <system> <name> [<tag ...>] | forbids_actions_with_name <system> <name> [<name ...>] | immune_to_actions_with_tag <system> <name> [<tag ...>] | immune_to_actions_with_name <system> <name> [<name ...>] | forbids_actions_with_tag_unless <system> <name> [<formula ...> | -] | forbids_actions_with_name_unless <system> <name> [<formula ...> | -] | immune_to_actions_with_tag_unless <system> <name> [<formula ...> | -] | immune_to_actions_with_name_unless <system> <name> [<formula ...> | -] | must_target_source <system> <name> [<filter ...> | true] | cannot_target_source <system> <name> [<filter ...> | true] | must_target_source_unless <system> <name> [<formula ...> | -] | cannot_target_source_unless <system> <name> [<formula ...> | -] | grants_unit_tags <system> <name> [<tag ...>] | cannot_affect_units_with_tag <system> <name> [<filter ...>] | glyph <system> <name> <glyph|clear> | color <system> <name> <colour|-> [ascii=<name>] | display_priority <system> <name> <n|-> | duration_mode <system> <name> <manual|auto|-> | duration_when <system> <name> <turn_end|turn_start|round_start|round_end|source_turn_start|source_turn_end|never|-> | effect <system> <name> add <name> <effect> [<field>=<value> ...] | effect <system> <name> remove <name> | effect <system> <name> list | effect <system> <name> clear | overlay_effect <system> <name> add <name> <effect> [<field>=<value> ...] | overlay_effect <system> <name> remove <name> | overlay_effect <system> <name> list | overlay_effect <system> <name> clear | action <system> <name> list | action <system> <name> remove <action> | action <system> <name> <action> <field> <value ...> | passive <system> <name> add <passive_id> <when> [target=PATH] [scope=exact|children|deep] [priority=<n>] [extra_turns=on|off] [joiners=on|off] [group_turns=on|off] [condition=<expr>] "<formula>" | passive <system> <name> remove <passive_id> | passive <system> <name> list | passive <system> <name> clear | action_tags <system> <name> [<tag ...> | -] | remove <system> <name> [confirm] | promote <system> <name>>`  
  Manage a GameSystem's status definitions with the grammar of `!status` (every definition subcommand, the system name after the action). Copied into every NEW match on the system (and the systems inheriting from it); a live match takes them with `!match sync statuses`. `promote <sys> <name>` copies a definition from the channel's match into the system. Editing an inherited definition makes it this system's own; deleting one hides it (`!system unset <sys> status_definitions:<name>` brings it back). A tick or hook calling a function the system doesn't define is stored with a ⚠️.
- `!system table <list <system> | info <system> <name> | show <system> <name> | history <system> <name> [<n>] | revert <system> <name> [<n>] | def <system> <name> <spec ...> | describe <system> <name> [<text ...> | -] | rename <system> <name> <new_name> [templates=yes] | copy <system> <name> <new_name> | remove <system> <name> [confirm] | promote <system> <name> | rank <system> <name> [<entries> | -]>`  
  Manage a GameSystem's named dice tables with the grammar of `!table` (the system name after the action). Copied into every NEW match on the system (and the systems inheriting from it); a live match takes them with `!match sync tables`. `promote <sys> <name>` copies one from the channel's match into the system. Editing an inherited entry makes it this system's own; deleting one hides it (`!system unset <sys> tables:<name>` brings it back).
- `!system tags <list <system> | add <system> <tag> [<description ...>] | remove <system> <tag ...>>`  
  A GameSystem's tag vocabulary: the tags its game uses, each with a description (`add <sys> <tag> [description]`; adding a declared tag again replaces its description). It explains and warns, never refuses: `!help tag <tag>` and Tab completion show the declared tags, `!system lint` lists tags its matches store that it doesn't declare, and with the tag_vocabulary_mode rule at `warn` a command storing an undeclared tag ends with a ⚠️. Read live from the system (a match takes no copy); a child system inherits its parent's entries, and removing an inherited one hides it (`!system unset <sys> tag_vocabulary:<tag>` brings it back). Engine tags (corpse, part, segment, rider, vehicle, map_carrier) are declared by the engine.
- `!system tile <list <system> | info <system> <name> | history <system> <name> [<n>] | revert <system> <name> [<n>] | new <system> <name> | data <system> <name> <path> <value> | glyph <system> <name> <char|-> [<facing>] | sprite <system> <name> <key|-> [<facing>] | color <system> <name> <color|-> [ascii=<name>] | legend <system> <name> <text ...> | layer <system> <name> <n|-> | block <system> <name> <<formula ...> | -> | opaque <system> <name> <<formula ...> | -> | describe <system> <name> [<text ...> | -] | unset_data <system> <name> <path> | hook <system> <name> <when> <formula ...> | remove_hook <system> <name> <when> | tags <system> <name> <tag ...> | face <system> <name> <dir|-> | grant <system> <name> <status> [level=<n>] [linger=<n>] [<key>=<value> ...] | ungrant <system> <name> <status> | grant_condition <system> <name> [<formula ...> | -] | grant_bodies <system> <name> <root|all|-> | rename <system> <name> <new_name> [templates=yes] | copy <system> <name> <new_name> | remove <system> <name> [confirm] | promote <system> <name>>`  
  Manage a GameSystem's tile template library with the grammar of `!tile def` (data fields and hook formulas). Like aliases, the library is copied into every NEW match on the system (and the systems inheriting from it); a live match takes it with `!match sync tiles`. `promote <sys> <name>` copies a template from the channel's match into the system. Editing an inherited template makes it this system's own; deleting one hides it (`!system unset <sys> tile_templates:<name>` brings it back). A hook calling a function the system doesn't define is stored with a ⚠️.
- `!system tryout [<n>] [seed=<text>] [full]`  
  Play the channel's match to find mistakes only play shows, then put everything back: every unit uses its actions on suitable targets (n uses, default 100, up to the owner limit simulate_step_limit), turns pass between, and the board starts over when a side is gone. Choices are answered at random and reaction windows passed. The report names each formula that failed once with the use that led to it, the refusals by reason, the actions nothing on the board fits, and the match's stored formulas that never ran (`full` lists every one). `seed=` repeats a play. It says nothing about balance; `!system lint` reads the formulas without running them. Hosts only.
- `!system undo [n] [preview|confirm]`  
  Put every system and the default-system pointers back as they were before the newest n (default 1) server-wide edits, and re-apply the rules to every match (units take the var names those rules give). More than one step asks for `confirm`; `preview` lists the changes. Refused while a match uses a system that didn't exist then. `!store load` and `!server wipe` clear this history. Administrators only; the bot owner sets how many steps a server keeps (system_undo_steps).
- `!system unset <name> <rule|rule:entry|library:name>`  
  Drop a GameSystem's own value so the inherited one (or the engine default) shows through: a whole rule, one entry of a merged rule (`default_entity_vars:mana`, `command_access:find`, `default_clamps:hp`, `default_entity_passives:<id>`, `event_log_format:<type>`), or one library entry (`aliases:dmg`, `tile_templates:fire`, `formula_functions:crit`, `status_definitions:burn`, `tables:loot`, `macros:setup`) it overrides or hides.
- `!system watch <list <system> | show <system> <name> | info <system> <name> | history <system> <name> [<n>] | revert <system> <name> [<n>] | add <system> <name> <condition> <effect> [once | once_each] [each] [tag=<filter>] | describe <system> <name> [<text ...> | -] | remove <system> <name> [confirm] | promote <system> <name>>`  
  A GameSystem's watchers, with the options of `!watch add` (the system name after the action): every NEW match on the system (and the systems inheriting from it) starts with them armed; a live match takes them with `!match sync watchers` (which re-arms the ones it changes). `promote <sys> <name>` copies one from the channel's match. Editing an inherited watcher makes it this system's own; deleting one hides it (`!system unset <sys> watchers:<name>` brings it back). A formula calling a function the system doesn't define is stored with a ⚠️.
- `!system zone <list <system> | info <system> <name> | history <system> <name> [<n>] | revert <system> <name> [<n>] | new <system> <name> | data <system> <name> <path> <value> | describe <system> <name> [<text ...> | -] | unset_data <system> <name> <path> | hook <system> <name> <when> <formula ...> | remove_hook <system> <name> <when> | glyph <system> <name> <char|-> [<facing>] | color <system> <name> <color|-> [ascii=<name>] | sprite <system> <name> <key|-> [<facing>] | effect <system> <name> add <name> <effect> [<field>=<value> ...] | effect <system> <name> remove <name> | effect <system> <name> list | effect <system> <name> clear | face <system> <name> <dir|-> | layer <system> <name> <n|-> | block <system> <name> <<formula ...> | -> | opaque <system> <name> <<formula ...> | -> | shape <system> <name> [<offsets-json> | <w>x<h> | -] | looks <system> <name> [<json> | -] | variants <system> <name> [<sprite ...> | -] | draw <system> <name> [fill | outline | -] | legend <system> <name> <text ...> | tags <system> <name> <tag ...> | clamp <system> <name> <path> [max=N|varpath] [min=N|varpath] [mode=soft|hard] | clamp <system> <name> remove <path> | clamp <system> <name> list | action <system> <name> list | action <system> <name> remove <action> | action <system> <name> reach <n|-> | action <system> <name> tags <<tag ...> | -> | action <system> <name> <action> <field> <value ...> | grant <system> <name> <status> [level=<n>] [linger=<n>] [<key>=<value> ...] | ungrant <system> <name> <status> | grant_condition <system> <name> [<formula ...> | -] | grant_bodies <system> <name> <root|all|-> | rename <system> <name> <new_name> [templates=yes] | copy <system> <name> <new_name> | remove <system> <name> [confirm] | promote <system> <name>>`  
  Manage a GameSystem's zone definitions with the grammar of `!zone def` (the system name after the action). Copied into every NEW match on the system (and the systems inheriting from it); a live match takes them with `!match sync zones`. `promote <sys> <name>` copies a definition from the channel's match into the system. Editing an inherited definition makes it this system's own; deleting one hides it (`!system unset <sys> zone_definitions:<name>` brings it back). A hook calling a function the system doesn't define is stored with a ⚠️.

## !table

`!table <def|roll|odds|rank|list|show|describe|remove|rename> ...`

Named random tables (Match.tables): store a weighted table once and roll it by name. `def <name> <key:weight,...>` defines a table (the spec is the same `key:weight` CSV as roll_table; weight optional, default 1). An entry `@<table>` rolls that table when picked, and `{2d6}` inside an entry's text becomes a roll of the dice (`{2d6} gold`); a table can't name itself, and a longer loop stops at table_nesting_limit. `roll <name> [n]` rolls it n times on the match RNG; `remove=none:2` / `add=crit:1` change entries' weights for that roll, and `best=<n>` / `worst=<n>` roll n times and keep the best / worst by the table's rank. `rank <name> <a,b,...>` stores that order, best first (entries it leaves out follow in the order written; `-` clears it; with no rank the order written is the order), also written as ` rank=a,b` at the end of a `def`. `odds <name> [...]` lists each entry's chance, a sub-table's entries under it with their overall chance. `list` / `show <name>` / `remove <name>` / `rename`. Formulas: `table_roll(name, ...)`. The named companion to inline `roll_table(...)`; per-match, serialized.

- `!table def <name> <spec ...>`  
  Define a table, or replace one: entries with weights (`gold:3, @gems, {2d6} silver`).
- `!table describe <name> [<text ...> | -]`  
  Say in words what a table is for; `-` clears it.
- `!table edit <place ...>`  
  Open a stored text in an editor: `!edit table <place ...>` (`!help edit`).
- `!table history <name> [<n>]`  
  The earlier versions of a table, newest first, each with the edit that replaced it, who made it and when; with a number, that version in full beside the definition as it stands. A command that changes or removes one keeps the version it replaced (an undo too), up to definition_history_limit.
- `!table list`  
  The tables of this match.
- `!table odds <name> [remove=<entry:n,...>] [add=<entry:n,...>] [best=<n> | worst=<n>]`  
  The chance of each entry, those of tables inside it included.
- `!table rank <name> [<entries> | -]`  
  The order `best=` / `worst=` judge by, best entry first; `-` goes back to the order written.
- `!table remove <name> [confirm]`  
  Delete a table.
- `!table rename <name> <new_name> [templates=yes]`  
  Rename a named table. Formulas (`table_roll('old')`), macros and other tables naming it are rewritten; what could only be guessed is listed and left. `templates=yes` rewrites the server's templates and prefabs too.
- `!table revert <name> [<n>]`  
  Bring back an earlier version of a table (`!table history <name>` numbers them; the newest one without a number), a removed one too. The version it replaces is kept in its place; an undo step.
- `!table roll <name> [n] [remove=<entry:n,...>] [add=<entry:n,...>] [best=<n> | worst=<n>]`  
  Roll on a table, n times if asked; `remove=` / `add=` change weights for this roll, `best=` / `worst=` keep one of several by its rank.
- `!table show <name>`  
  One table's entries.

## !team

`!team <set|get|add|list|clear|passive> ...`

Team-level shared state. `set <team> <path> <value>` / `get <team> <path>` / `add <team> <path> <delta>` manage a team's resource pool (command points, morale, ...) — read in formulas via team_get / team_set / team_add. A `modifiers` bundle in a team's data auto-applies to every member (set with `!team set <team> modifiers.<name>.<field> ...`). `passive add <team> <pid> <when> <formula>` adds a team-scoped passive that fires for any member (self = the member). Also: list [team] / clear &lt;team> [path] / passive list|remove. Serialized.

- `!team add <team> <path> <delta>`  
  Add to a number in a team's data.
- `!team clear <team> [path]`  
  Drop a team's data, or one value of it.
- `!team get <team> [<path>]`  
  Read a team's data, or one value of it.
- `!team list [team]`  
  The teams that have data, or one team's.
- `!team passive <add <team> <pid> <when> [target=PATH] [scope=exact|children|deep] [priority=<n>] [extra_turns=on|off] [joiners=on|off] [group_turns=on|off] [condition=<expr>] <formula ...> | remove <team> <pid> | list <team> | priority <team> <pid> <n> | extra_turns <team> <pid> <on|off|default> | joiners <team> <pid> <on|off|default> | group_turns <team> <pid> <on|off|default> | condition <team> <pid> [<expr ...> | -] | data <team> <pid> [<path> [<value ...> | -]] | enable <team> <pid|all> | disable <team> <pid|all> | effect <team> <pid> <add <name> <effect> [<field>=<value> ...] | remove <name> | list | clear>>`  
  Passives every member of a team has (self = the member): add, remove, list, and their settings.
- `!team set <team> <path> <value>`  
  Set a value in a team's data (command points, morale).

## !template

`!template <save|spawn|give|take|list|diff|show|import|set|unset|tags|private|notes|path|arg|on_give|on_spawn|definitions|max_layers|part|rename|copy|delete|trash|restore|resync|detach|refs|usedby|move|folders|folder> ...`

This server's library of saved templates, shared by all its matches and kept on disk (even when the CLI / GUI don't keep matches). An ENTITY template is a unit as JSON — vars (current hp included), statuses, passives, clamps, facing and its body-part tree — without an id or position; its NAME is the id spawned units take (`guardsman`, `guardsman2`, ...; `mk2`, `mk2_2`, ... for a name ending in a digit). A PARTIAL template is a reusable container (an `axe_common` item, an `orc_base` statblock) that units and templates reference: a unit holds a full copy plus a record of what it changed, and saving the unit stores only those changes. `save <unit> [name] [path=<var.path>]`, `spawn`, `give <partial> <unit> [path] [key=value ...]`, `path` / `arg` / `on_give` (what a give does), `arg` / `on_spawn` (what a spawn does), `list`, `show <name> [path] [compact] [expanded] [part=]`, `import <name> <json>`, `set` / `unset`, `tags`, `part remove`, `rename`, `copy`, `delete`, `trash` / `restore`, `resync <unit> [path]`, `detach <unit> [path]`, `refs <unit>`, `move`, `folders`, `folder new|remove|rename` (folders organize the library; a name is unique across them). Only whoever saved a template, or a server administrator, can change or delete it. Formulas: summon_template / summon_template_near / summon_template_in / give_template / has_template / template_names / template_of. Edit a template with `!template set` / `unset` (add `part=<part>` for a body part) and `!template part remove`, or replace it whole: `!template show <name> compact`, change the JSON in any editor, and `!template import` it under the same name. A replaced, edited or deleted version is kept 24 hours (`!template trash`, `!template restore`).

- `!template arg <name> <list | add <arg> [default=<value>] [type=<number|text|bool|unit|any>] [description=<text>] | remove <arg>>`  
  The args a partial template's give takes (`!template give <name> <unit> amount=4`), read by its on_give code as `args.<arg>`, or an entity template's spawn (`!template spawn <name> <x> <y> level=2`, summon_template(..., args=)), read by its on_spawn code; a spawn arg can't take near / count / map / id / in / fit / layers / answer / name. An arg without a default must be given; naming an arg the template doesn't declare, or a value of the wrong type, is refused. Its saver or an administrator.
- `!template copy <name> <new_name> [folder=<folder>]`  
  Save a copy under another name; you are the copy's saver.
- `!template definitions <name> [refresh [used|all] | clear]`  
  The functions, statuses, tables, zone definitions and tile templates a template brings (#676), its own and those of the partials it is built on, each compared with this channel's match. A spawn, a give or a summon adds the ones a match lacks; one the match holds differently stays the match's. The copies are from when the template was saved: `refresh` takes them again from this channel's match (used: what its system lacks or holds differently; all: every one), `clear` drops them. Editing them is for its saver or an administrator.
- `!template detach <unit> [path]`  
  Stop tracking a container (`.` / none = the vars root) as built from a partial: it stays as plain data.
- `!template diff <name> <other | unit=<id>>`  
  The paths where two templates differ, or a template and a unit of this channel's match (host only, it shows the unit's vars), with every partial reference resolved on both sides.
- `!template folder <new|remove|rename> <folder> [<new_folder>]`  
  Make a folder, delete an empty one, or rename one (its templates and subfolders go along; you need to be able to move each). A folder is up to 4 levels of lower-case words joined by `/`. Empty folders stay unless delete_empty_library_folders is on.
- `!template folders [<folder>]`  
  The library's folders (or one and its subfolders) with how many templates each holds. `!template list folder=<folder>` lists them.
- `!template give <partial> <unit> [path] [add] [answer=<pick> ...] [key=value ...]`  
  Build a partial template into a unit's var path (replacing what is there); the unit's own changes to it are recorded from then on. The path defaults to the template's own (`!template path`); key=value words are the args the template declares (`!template arg`). A template with on_give code (`!template on_give`) runs it for the give, one transaction a fail() refuses whole; the code builds the container with give_template(self, template_path, template_name), so it can add to a stack the unit holds; it may ask (choose()), `answer=<pick>` words answering ahead. With `add` (#673) the partial goes on the container already there as a layer: a flaming sword, an enchanted flaming sword. Later layers lie on top; a plain value replaces, and in a partial's data `{"__add": 2}`, `{"__mul": 1.5}` (a whole number stays whole, rounded down), `{"__append": ["fire"]}` and `{"__prepend": "Flaming "}` change the one below, and `{"__set": {...}}` replaces a dict whole. `!template take` takes it off again. A container that isn't built from a partial takes the values for good. In a file: `"__template": ["sword", "flaming"]`; its on_give code passes `add=template_add`.
- `!template import <name> [folder=<folder>] <json ...>`  
  Save pasted JSON as a template, or replace one with JSON edited anywhere (the rest of the line is the JSON; a ```json fence is fine). A partial is {"kind": "partial", "data": {...}}. It is checked like any template.
- `!template list [kind=<entity|partial>] [by=<user>] [tag=<filter>] [has=<var.path>] [folder=<folder>] [prefix]`  
  This server's saved templates; kind= keeps entity or partial templates, by= those a user saved, has= those whose vars (a partial's data), expanded, hold that dotted path (`has=actions.bite`), tag= those whose tags match a tag filter (a list = any of them, or an expression such as `"undead and not boss"`), a prefix those whose name starts with it.
- `!template max_layers <partial> [<n>]`  
  How many times a partial may lie on one container (#673), 1 by default; no number shows it. Its saver or an administrator.
- `!template move <name> <folder>`  
  Move a template into another folder (`/` = the top level); its saver or an administrator. A folder only organizes the library: the name, and everything that names it, stays the same.
- `!template notes <name> [<text ...> | -]`  
  Notes for whoever uses the template (what it is for, how to spawn or give it): library metadata on an entity or a partial template, the `template_notes` field of its JSON, never copied into a unit. `!template show` prints them, `!template list` their first line. No text shows them, `-` clears them; `\n` starts a new line. Everyone who reads the template reads its notes (make it private to keep them from players). Its saver or an administrator; a re-save and an import without the field keep them.
- `!template on_give <name> [<formula> | -]`  
  The code a give of this partial template runs, like an action body on the unit receiving it (one transaction, fail() refuses and changes nothing): bindings self, args, template_path, template_name and giver (the acting unit when an action gave it). It builds the container itself with give_template(self, template_path, template_name), which from inside its own code builds it plainly. It runs for `!template give` and give_template, never when the partial is built inside another template, a spawn, a resync or a copy. No formula shows it, `-` clears it.
- `!template on_spawn <name> [<formula> | -]`  
  The code a spawn of this entity template runs on each new unit, after it stands on the map, like an action body on it (self = the new unit; bindings args and template_name). One transaction with the spawn: a fail() or an error takes every unit of the spawn back (count= too). It runs for `!template spawn`, summon_template and summon_template_near, never for a transform, a prefab stamp or a body part. No formula shows it, `-` clears it.
- `!template part remove <name> <part>`  
  Remove a body part from a template, with the parts attached under it; a snake segment behind it follows the next one ahead.
- `!template path <name> [<path> | -]`  
  A partial template's default var path, where a give without a path puts it (`ammo.frost`). No path shows it, `-` clears it. Its saver or an administrator.
- `!template private <name> [on|off|hosts|creator]`  
  A template only some may read: to anyone else it reads as missing (`!template list` / `show` / `diff` / `tags` / `trash`, and template_names / has_template / template_data in `$()`), and a public template's reference to it reads `(private)`. `on` / `hosts`: only hosts (a secret boss's statblock kept from its players); `creator`: only its saver and server administrators, other hosts and the `templates` role included (work in progress, a surprise for the other GMs). In a channel with a team view everyone reads as a player. No word shows the level. Its saver or an administrator; a re-save keeps it.
- `!template refs <unit> | !template refs all [<partial>]`  
  Which of a unit's containers are built from partial templates, and what the unit changed in each. `all [<partial>]` (#613) lists the units of this match whose copy a resync would change (the library's version differs from the one they were built from), with the var paths, judged without changing anything.
- `!template remove <name> [force] [confirm]`  
  Delete a template (its saver or a server administrator); it is kept 24 hours. A partial other templates reference needs `force` (an administrator), which writes its contents into them in place of the reference. While stored formulas anywhere on the server name it (summon_template, give_template, ...), or units in play hold a partial (#613), the delete is refused naming them, and `confirm` deletes it anyway.
- `!template rename <name> <new_name> [force] [formulas=yes]`  
  Rename a template (new spawns take the new name). A partial other templates reference needs `force` (an administrator or a `templates` holder), which updates those references. Stored formulas and macros naming it are listed; `formulas=yes` (an administrator or a `systems` holder) rewrites them in every match (an undo step in each), every system (one `!system undo` step) and the templates and prefabs you may edit.
- `!template restore <name> [n]`  
  Bring back an old version (#1 = the newest); the current one, if any, goes to the trash.
- `!template resync <unit> [path] | !template resync all <partial> [preview]`  
  Rebuild a unit's container (`.` = all its vars; none = every one) from its partial template as the match sees it now, keeping the unit's own changes. `all <partial>` (#613) rebuilds every living unit's container built from that partial (or a partial built on it) whose copy differs, all or nothing, as one undo step; `preview` lists the var paths each would change. Corpses are named and left as they are.
- `!template save <unit> [name] [path=<var.path>] [folder=<folder>] [save_entities_inside=<on|off>] [definitions=<used|all|none>]`  
  Save a unit (and its body parts) as an entity template; the name defaults to the unit's id. The maps it carries (#509) are saved with it and rebuilt at each spawn as `<new id>_<role>`; save_entities_inside= (default the template_save_entities_inside rule, on) says whether the units, corpses and maps on them go too. The functions, statuses, tables, zone definitions and tile templates it uses go with it (#676) and are added to a match that lacks them: definitions=used (those the match's system lacks or holds differently), all, or none (default the template_save_definitions rule). With path=, save that container (`inventory.axe`, or `.` for all its vars) as a PARTIAL template, named after its last key by default. Needs a host of this channel's match. Saving over an existing template replaces it (its saver or an administrator), where it is. folder= saves it into a folder (`monsters/undead`; made if new); a name is unique across folders, so naming another folder than the one it is in is refused (`!template move`).
- `!template set <name> <path> <value> [part=<part>]`  
  Set one field of a template: `vars.hp 40`, `name Guard`, `facing left`, `status.burn.level 2`, a partial's `damage 8`; part= edits a body part. The result is checked like an import.
- `!template show <name> [path] [compact] [expanded] [part=<part>]`  
  A template's JSON, or one field of it (`vars`, `vars.hp`; a partial's paths start inside its data); `part=` shows a body part; `compact` prints one line, easier to copy into an editor; `expanded` adds the result with every partial reference resolved. To a non-host (and a host in a channel with a team view) the private vars of private_vars / team_private_vars and the template's own lists are left out, as from a unit (#70).
- `!template spawn <name> [<x> <y>] [in=<zone>] [fit=body|anchor] [near=<radius>] [count=<n>] [map=<map>] [id=<id>] [name=<name>] [layers=<partial,...>] [set.<path>=<value> ...] [answer=<pick> ...] [key=value ...]`  
  Spawn an entity template at a cell (near=: the nearest free cell within the radius), or with `in=<zone>` (x and y left out) on a random free spot of the zone, from the match's dice: fit=body (default) keeps the whole body inside the zone, fit=anchor only its top-left cell (the rest on the map); the zone's map is the spawn's. Its id is the template name, numbered when taken, or the id= given (refused when taken; its parts' ids follow it). count= spawns that many on the free cells nearest the cell that fit their bodies (within near= if given), or on that many random spots of the zone: all or nothing, the reply says how many fit when they don't all. `set.<path>=<value>` words override the template's values for this spawn (`set.team=red set.hp=20`; `name="Orc Chief"` (or `set.name=`) is the display name, `{n}` in it the copy's number under count=, `set.facing` its facing, any other path a var): written before the unit spawns, as the template's own values are (no var hooks), on every copy of count=, the unit itself (never its parts). `layers=elite,burning` (#673) lays partial templates on the whole unit in order, under what `set.` writes: an elite's `{"__mul": 2}` doubles the template's hp. Other key=value words are the args the template declares (`!template arg`); a template with on_spawn code (`!template on_spawn`) runs it on each new unit, one transaction with the spawn that a fail() refuses whole. The code may ask, as an action's body does (choose() and its family: a class, a starting weapon, points to share): a menu asks where the surface has one, `answer=<pick>` words answer ahead in the order of the questions, the copies of count= one after the other. One template can cover a creature at every level: a `level` arg and on_spawn code writing the stats from it (`entity[self].max_hp = 50 * args.level`). To pass a unit to another match or bot as JSON: `!template save <unit> <name>` and `!template show <name>` there, `!template import <name> <json>` and `!template spawn` here.
- `!template tags <name> [<tag ...> | -]`  
  A template's library tags (what `list tag=` matches): an entity template's are its unit's tags var (this writes that var, so spawned units carry them), a partial's a `tags` field of its own (units built from it don't take them). No tags shows them, `-` clears them. Its saver or an administrator.
- `!template take <unit> <path> <partial>`  
  Take a layer off a container (#673, `!template give ... add`): what it changed goes back to what lies below it, and the unit's own changes stay. The partial the container is built from can't be taken off.
- `!template trash [name]`  
  Replaced, edited and deleted template versions from the last 24 hours (cut first when the server nears its storage limit).
- `!template unset <name> <path> [part=<part>]`  
  Remove one field of a template (or of a body part with part=).
- `!template usedby <partial>`  
  What uses a partial (#370): the templates and prefabs built on it (directly or through another partial), and, for a host outside a team view, the units and corpses holding it in the matches they host. Formulas naming it: `!search name:template:<name> server`.

## !tile

`!tile <set|line|fill|fill_pattern|copy|unset|info|list|clear|face|face_area|def|place|place_area|place_random|find|hook|test|tags> ...`

The ground of each cell. A tile is that cell's own free-form data dict: set nested keys with `set`, read them with `info`, drop them with `del` (formulas: tile_get, tile_has, tile_set). Its data gives it a look (`glyph`, `color`, `sprite`), `block` / `opaque` conditions, hooks for units stepping on it and for turn and round times (`!tile hook`), tags and a facing; a tile template (`!tile def`) describes a kind of ground once, placed with `!tile place`.  
**Tiles or zones.** Ground is a tile; anything standing on the ground is a zone. Walls, floors, water, mud, lava, pits, a conveyor belt, a fixed one-way door: tiles. A trap, a chest, loot on the floor, a fire, a landmine, a door that opens, a buzzsaw: zones, usually one-cell zones of a zone definition (`!zone def`, then `!zone place <definition> <x> <y>`). A tile is its cell: one per cell, never moving, each cell keeping its own state (a wall of tiles loses one segment at a time). A zone is a named thing: any number share a cell, one spans several cells, and it moves (`!zone move`) with its hooks firing for the units it moves onto.

- `!tile clear <x> <y> | !tile clear <shape ...> | !tile clear all [confirm] [map=<map>]`  
  #595: clear the tile data (template, hooks, every field) of one cell or of a shape's cells (#594: a rect, burst, cone, line, or the cells `cells:` words name: `cells:zone:gas`, `cells:tag:lava`, as `!foreach` reads them; `!help map preview` lists the shapes). `all` clears every tile of the map, and needs the trailing `confirm`: without it the command reports how many tiles would be cleared.
- `!tile copy <x1> <y1> <x2> <y2> [move] [map=<map>]`  
  Copy one cell's tile data — template link, glyph, block / opaque, hooks, every field — onto another cell, replacing what was there. `move` also clears the source.
- `!tile def new <name> [key=value ...] | !tile def data <name> <path> <value> | !tile def glyph <name> <char|-> [<facing>] | !tile def sprite <name> <key|-> [<facing>] | !tile def color <name> <color|-> [ascii=<name>] | !tile def legend <name> <text ...> | !tile def layer <name> <n|-> | !tile def block <name> <<formula ...> | -> | !tile def opaque <name> <<formula ...> | -> | !tile def describe <name> [<text ...> | -] | !tile def unset_data <name> <path> | !tile def hook <name> <when> <formula> | !tile def remove_hook <name> <when> | !tile def remove <name> [confirm] | !tile def list | !tile def info <name> | !tile def copy <name> <new_name> | !tile def rename <name> <new_name> [templates=yes] | !tile def history <name> [<n>] | !tile def revert <name> [<n>] | !tile def tags <name> <tag ...> | !tile def looks <name> [<json> | -] | !tile def variants <name> [<sprite ...> | -] | !tile def effect <name> add <name> <effect> [<field>=<value> ...] | !tile def effect <name> remove <name> | !tile def effect <name> list | !tile def effect <name> clear | !tile def face <name> <dir|-> | !tile def reapply <name> [reset] [map=<map>] | !tile def grant <name> <status> [level=<n>] [linger=<n>] [<key>=<value> ...] | !tile def ungrant <name> <status> | !tile def grant_condition <name> [<formula ...> | -] | !tile def grant_bodies <name> <root|all|->`  
  Manage reusable tile templates. A template defines a kind of ground (e.g. `lava`, `mud`, `stone_floor`) with default data fields and hook formulas. `glyph`, `color`, `sprite`, `legend`, `layer`, `block` (true, or a formula) and `opaque` set those fields of its data: `!tile def block wall true`; `new` takes them, and any other data, as `key=value` or `data={"cost": 2}`. Place instances at coordinates with `!tile place`. Template data is deep-copied into each instance at placement (per-instance edits don't propagate), while template hooks are looked up live at fire time (template hook edits propagate to all placed instances); so are its `tags` (`tags <name> <tag ...>`, `-` clears), which a placed tile carries with its own `tags` data (tile_has_tag, tiles_with_tag). `face` sets the template's facing, copied into the tiles placed from it like its data (#257). `reapply` pushes the template's data to its placed tiles on every map (or map=): its keys overwrite theirs, their other keys stay; `reset` makes each tile's data a copy of the template's again. `rename` takes the placed tiles along. Deleting a template that still has placed instances requires the trailing `confirm` token and detaches them: they keep their data, lose the template's hooks, look and tags, and stop naming it (`!undo command` brings it back). Ground or object? See `!help tile`.
- `!tile effect <x> <y> add <name> <effect> [<field>=<value> ...] | !tile effect <x> <y> remove <name> | !tile effect <x> <y> hide <name> | !tile effect <x> <y> list | !tile effect <x> <y> clear [map=<map>]`  
  #624: the tile's own sprite effects in images (`!help effects`), merged with its template's by name: a record of the same name replaces the template's, `hide <name>` takes one of the template's away on this tile. `!tile def effect <template> ...` gives every tile of a template its effects. A condition reads with tile_x / tile_y bound and the tile's data as `data` (`data.lit`).
- `!tile face <x> <y> <dir|cw|ccw|-> [map=<map>]`  
  Turn the tile at (x, y) to a direction, or one step with cw / ccw (diagonals need allow_diagonal_facing): its `facing` data. `-` drops it, so the tile faces up. A tile placed from a template copies the template's facing with its data. Most tiles never need one; it is for directional terrain (a conveyor, an arrow trap, a one-way door): tile_facing reads it, `glyphs.<facing>` / `sprites.<facing>` data draws it, block conditions compare it with move_dir, a rotated prefab stamp turns it.
- `!tile face_area <x1> <y1> <x2> <y2> <dir|cw|ccw|-> [map=<map>]`  
  `!tile face` on every cell of a rectangle (a conveyor belt); cw / ccw turn each tile from its own facing, `-` drops their facings.
- `!tile fill <<x> <y> | <x1> <y1> <x2> <y2> | <shape ...>> <path> <value> [map=<map>]`  
  Set one tile value on every cell of a cell, a rectangle or another shape.
- `!tile fill_pattern <x> <y> <legend> <row> [<row> ...] [map=<map>]`  
  Paint a multi-row ASCII stencil with the top-left at (x, y). `legend` maps single characters to templates, comma-separated: `"#=wall,~=water"`. Each following row string places one template per character at (x + column, y + row). Characters NOT in the legend are skipped (left untouched) — conventionally '.' is used to punch holes. Example: `!tile fill_pattern 2 2 "#=wall,~=water" "##~" "#.~" "~~~"` paints a 3x3 block. All-or-nothing: every legend template must exist and every non-skip cell must be in-bounds before any tile is placed.
- `!tile find <template> [map=<map>]`  
  List every coordinate where a tile was placed from the named template (via `!tile place` or `!tile place_area`). Coordinates are sorted in (x, y) order. Useful for auditing 'where are all the fires?' after bulk placements, or for confirming a template deletion really cleaned up. Returns an empty-list ack when zero instances exist; errors loudly if the template name isn't defined (treated as a typo since a missing-name search trivially has zero results).
- `!tile grant <x> <y> <status> [level=<n>] [linger=<n>] [<key>=<value> ...] [map=<map>]`  
  #290: the tile grants a status to the units standing on it, through the zone grants' machinery (`!help zone grant`): it goes on when a body steps on, comes off (or lingers) when the last granting tile, zone or item lets go (removed_by `tile` when only tiles held it), the highest level among them wins. A tile template's grants (`!tile def grant`) reach every tile placed from it, read live; the tile's own grant of a status replaces its template's. Terrain bonuses: a forest gives cover.
- `!tile grant_bodies <x> <y> <root|all|-> [map=<map>]`  
  #290: who standing on the tile gets its grants: `root` (the body root once, when any cell of the body is on it), `all` (every unit with a cell on it), `-` (its template's, else the zone_status_grant_bodies rule).
- `!tile grant_condition <x> <y> [<formula ...> | -] [map=<map>]`  
  #290: an expression a unit must meet for the tile's grants (self = the unit; tile_x, tile_y, tile_map bound); a failing one reads as not met. Its own, else its template's.
- `!tile hook add <x> <y> <when> <formula> [map=<map>] | !tile hook remove <x> <y> <when> [map=<map>] | !tile hook list <x> <y> [map=<map>] | !tile hook <x> <y> [<when> <formula>] [map=<map>]`  
  Per-tile ad-hoc hook formulas (#598: `!tile hook <x> <y> <when> <formula>` sets one without `add`, `!tile hook <x> <y>` lists). The same `when` values as tile templates (on_enter / on_exit / on_stop, the time hooks, and on_expire when the tile's `expires_in` runs out, #117) — see `!tile def` for the firing-time semantics. Ad-hoc hooks override the template's hook for that one `when` if the tile was placed from a template; on instances without a template they ARE the only behavior. Reach for templates first when the same behavior recurs at multiple coordinates; reach for !tile hook when a single tile needs unique behavior.
- `!tile info <x> <y> [full] [map=<map>]`  
  #526: describe one tile as players read it: tile_description_format over its name, description, tags and data (its template's, or the map's ground's, name and description under its own; the private paths and tile_description_hidden_data left out). `full` (hosts) shows its raw data as JSON.
- `!tile line <x1> <y1> <x2> <y2> <path> <value> [map=<map>]`  
  Set one tile value on every cell of a line.
- `!tile list [map=<map>]`  
  List every tile that has data, one per line, with its top-level feature names. For the full nested data dump, use !tile info on a specific coordinate.
- `!tile looks <x> <y> [<json> | -] [map=<map>]`  
  Looks by state for one tile (#402): a list of `{condition, glyph, glyphs, sprite, sprites, color, ascii_color, legend}` entries in its data, read before its template's `looks` (`!tile def looks`). Each field comes from the first entry whose condition holds and sets it. The condition reads the tile's data (its template's filling what it lacks) as `data`: `data.open == true` is read with no formula engine; any other expression (tile_x / tile_y / tile_map bound) counts toward look_condition_reads. Only tiles holding looks, or whose template holds them, read conditions, and only inside the rendered window. No words shows, `-` clears.
- `!tile place <template> <x> <y> [key=value ...] [map=<map>]`  
  Instantiate a defined template at (x, y), discarding any tile data already there. The instance starts as a deep copy of the template's data with `_template` set to the template name. Optional `key=value` tokens after the coords override individual fields on this instance (e.g. `!tile place lava 3 3 burn_damage=20` to make this lava burn hotter without redefining the template). Ground or object? See `!help tile`.
- `!tile place_area <template> <<x> <y> | <x1> <y1> <x2> <y2> | <shape ...>> [key=value ...] [map=<map>]`  
  Bulk-fill the inclusive rectangle between (x1,y1) and (x2,y2) with placements of &lt;template>, or a shape's cells (#594; `!help map preview` lists the shapes; a data key named like a shape option, from= metric= end= origin= width= los= min_cover=, is read as the option). Corners may be given in any order. Existing tile data inside the rectangle is replaced — this is the multi-cell version of `!tile place` and has the same single-cell replace semantics. Optional `key=value` overrides apply to EVERY placed instance (e.g. `!tile place_area lava 1 1 5 5 burn_damage=10` paints a 5x5 block of hotter-than-default lava). All-or-nothing: if any corner is off-grid the command fails without placing anything.
- `!tile place_random <template> <count> [key=value ...] [map=<map>]`  
  Scatter `count` instances of a template across random EMPTY cells (cells with no existing tile data; entity-occupied cells are still eligible since tiles and entities coexist). All-or-nothing: if fewer than `count` empty cells exist, nothing is placed and the command reports how many were available. Optional `key=value` overrides apply to every placed instance, same as `!tile place`. The chosen cells are echoed so you can see where they landed.
- `!tile set <x> <y> <path> <value> [map=<map>]`  
  Set tile (x,y).path = value, creating intermediate dicts. Path uses dotted notation: `lava.burn_damage` sets the burn_damage key inside the lava feature. Value is parsed as int → float → string (use quotes for strings with spaces). Ground or object? See `!help tile`.
- `!tile tags <x> <y> <tag ...> [map=<map>]`  
  Set a tile's own tags (its `tags` data; `-` clears them). A tile's tags are its template's (`!tile def tags`) plus these; formulas test them with tile_has_tag / tiles_with_tag.
- `!tile test <x> <y> <hook_name> [--as <eid>] [map=<map>]`  
  Fire a tile's hook manually without requiring an entity transit. Pure debugging UX: verify a hook formula works (or test fire-while-you-edit) without spawning a phantom entity and teleporting it. `hook_name` is one of on_enter / on_exit / on_stop / on_round_start / on_round_end / on_turn_start / on_turn_end. `--as <eid>` binds `self` to that entity for the fire (same surface as !eval --as); omit it for hooks that don't reference self. Reports the hook's own log line if one fires, or 'no hook to fire' if the tile has no hook of that name registered.
- `!tile ungrant <x> <y> <status> [map=<map>]`  
  #290: the tile stops granting a status of its own.
- `!tile unset <x> <y> [<path>] [map=<map>]`  
  Delete one path from a tile (e.g. `lava.spreads`) or drop the entire tile entry if no path is given. Parent dicts that go empty as a result are pruned automatically — the sparse-dict invariant means !tile list never shows no-op coords.
- `!tile variants <x> <y> [<sprite ...> | <sprite:weight ...> | -] [map=<map>]`  
  Sprite variants for one tile (#288): each cell draws one of the sprites, picked by a hash of its map and cell, so the pick stays the same between renders and restarts; `grass1:3 grass2:1` weights them. A per-facing sprite (`sprites.<facing>`) wins; the plain `sprite` is used where no variant is set. Images only. `!tile def variants` sets them on a template (the tiles placed from it copy them, and ground cells read them).

## !turn

`!turn | !turn next`

See/advance/set/etc. turns

- `!turn done <id> [off]`  
  Under turn_mode team: unit &lt;id>, taking the side's turn, is done for it: its typed actions are refused until the turn ends (`off` takes the mark back). end_turn(&lt;id>) marks it from a formula. Done units show in `!turn`; side_auto_end passes the turn once every unit is done (a unit_done_condition counts too).
- `!turn forecast [n]`  
  The coming turns as the rules would run them from the board as it stands: the turn under way, then the next [n] turns (default: to the end of the next round; under ATB a number is needed), with round breaks. It follows turnorder_change_policy (live: the units still to act by initiative; deferred: this round's frozen order) and assumes no initiative changes and no unit joining or leaving. A unit holding a skips_turn status is marked per turn_forecast_skips; a unit this channel's view can't see is left out or shown as turn_forecast_hidden_text (turn_forecast_hidden_units). Under ATB it extends the charge bars at their rates now, an estimate. The formula function next_turns gives the ids.
- `!turn grant <<id> [n] | list | clear [id]>`  
  Extra turns: give unit &lt;id> [n] (default 1) extra turns. They run right after the turn under way ends (before the first turn, after the first), queued in grant order, then play goes on where the order was: the unit's regular turn this round stays (a unit granted one during its own turn acts twice in a row), and under ATB no charge bar moves. Any living unit can take one, in the turn order or not (not a glued or region body part outside it). What fires follows extra_turn_passives (a passive's own `extra_turns`), extra_turn_status_ticks (a status's `extra_turn_ticks`), extra_turn_schedules and extra_turn_skippable; formulas read the `extra_turn` binding; the turn's line is extra_turn_message_format. A unit that dies or leaves loses its turns; `!turn set` keeps the queue. `list` shows the queue, `clear [id]` empties it (of &lt;id> only). The formula grant_turn(eid, n=1) grants from an action. Group extra turns (#653): `!turn grant a,b,c` (or `group:<name>`, its members when the turn starts) gives the units ONE extra turn they share, run as a side's turn: any of them acts, in any order, and `!turn next` ends it. A group turn holds one team: a grant naming several is split into one group turn per team, in the order of each team's first unit (`red1,blue1,red2` -> red1 + red2, then blue1); a teamless unit, or a team's only unit, takes a unit's extra turn. While one runs no single unit holds the turn (current_id() / `this` refuse, side_units() names them); a unit gone or dead by then is left out. on_side_start / on_side_end fire per group_turn_side_hooks (a passive's `group_turns`); the line is group_turn_message_format.
- `!turn next`  
  Advance to the next entity's turn. When the cycle wraps (every entity has acted), increments the match's round_number and fires on_round_end / on_round_start hooks. Under turn_mode team it passes to the next side: the side turn under way ends (its units' turn-end effects, on_side_end) and the next side's starts (on_side_start, its units' turn-start effects). An undo step of its own: `!undo command 1` right after it gives the turn back.
- `!turn reset [quiet]`  
  End the battle's turns (#632): the turn under way ends (its turn-end effects run unless `quiet`), and who acted this round, queued extra turns, the side state and any end_turn() request are cleared. The match then idles: no turn is current and every unit may act (actions_need_own_turn included), as before a match's first turn. `!turn next` opens the next round; the round number keeps counting. A `turns_reset` event goes out (payload `round`, `quiet`): under ATB reset the charge bars in an `event:turns_reset` passive (a ⚠️ says when no bar moved). Refused while a reaction window is open. turn_reset() does it from a formula.
- `!turn roll [<id> ...] [<selector> ...]`  
  Roll a new initiative for each unit in the turn order (with an empty order, every living unit; or the units a `!find` selector picks: `!turn roll team=red`) from the initiative_roll_formula rule, self = the unit, and re-sort per the turnorder_change_policy rule. A unit whose roll fails keeps its initiative, with a ⚠️. The initiative_reroll_each_round rule rolls every unit as each round starts.
- `!turn set <id> [quiet]`  
  Give the turn to entity &lt;id>: the acting unit's turn ends and &lt;id>'s starts, with their turn hooks, status ticks, schedules and the turn autosave, as if `!turn next` had landed on it (under ATB its charge bar resets as if it had filled; before the first turn it starts round 1 at &lt;id>). Skip statuses don't move the turn past a unit chosen this way, and it takes the turn even if it already acted this round; the units it jumped over still get their turns this round (under turnorder_change_policy live next, by initiative; under deferred after the units ahead). `quiet` only moves the pointer, a silent correction with no hooks. Under turn_mode team &lt;id> is a team or a unit (its side): the side's turn under way ends and that side's starts, every unit of it taking it; `quiet` isn't taken.
- `!turn why [<eid>]`  
  #367: why a unit (default: the one whose turn it is) sits where it does in the turn order: its slot, whether it acted this round, its initiative and the rules sorting it (direction, team grouping with its team's score, the tiebreak var, the tiebreaker) and the units it ties with, a deferred re-sort, queued extra turns and the statuses that skip its turns; under ATB its bar, rate and threshold. Players may read it; units the channel's view can't see read as missing.

## !undo

`!undo turn [N] [confirm|preview] [bindings=<keep|revert>] [unit=<eid>] [here] | !undo round [N] [confirm|preview] [bindings=<keep|revert>] [unit=<eid>] [here] | !undo command [N] [confirm|preview] [bindings=<keep|revert>] [unit=<eid>] [here] | !undo to round <X> [confirm|preview] [bindings=<keep|revert>] [unit=<eid>] [here]`

Shortcut for `!history undo ...`. Forwards every arg to the history undo subcommand — same scopes (turn/round/command/to round), same confirmation thresholds, same outputs; `preview` shows what the undo would change without doing it. Exists because `!history undo` is the most common destructive operation and typing it out four times in a row gets old. A bare `!undo` (#584) asks whether to undo the last command, naming it (Discord: Yes / No buttons; the CLI and GUI ask inline; elsewhere it names `!undo command 1`). `!redo` takes an undo back. `unit=<eid>` (#413) brings back one unit as it was then and leaves the rest of the match as it is: its vars, statuses, passives and body parts, on the cell it had (the nearest free one with a ⚠️), or with `here` where it is now. No hooks fire. A unit that died since lives again, in its old groups. Its riders, zones, auras and schedules stay as they are. It is an undo step of its own: `!undo command 3 unit=gob`.

## !var

`!var rename <path> <new_path> [system] [templates=yes]`

`!var rename <path> <new_path>` (#204) renames a GM var on every unit, part and corpse of the match (a path under it moves along: `inventory` -> `bag` moves `inventory.potion` to `bag.potion`), silently and in one undo step: its clamps follow, a partial template's marker records the move, and the var_name_collision rule decides a unit already holding the new path. Formulas naming the path are rewritten by the formula index: `entity[...]` paths and the var functions' literal path arguments; whole words in macro and alias text, listed apart; computed paths (`var_get(self, p)`) are counted and left. `system` (an administrator) also renames it in the channel system's default vars, default clamps and the private / description var lists; without it those are named. `templates=yes` also moves it in the server templates and prefabs you may edit: their formulas, their saved units' vars and clamps, and a partial's data where its place is known (a unit's whole vars, or its `path`, `!template path`); without it those are named. An engine var (hp, team, ... the var-name rules) is renamed with its rule.

## !watch

`!watch <add|remove|list|show|describe|held|check|enable|disable> ...`

Condition-watchers: edge-triggered triggers re-checked after every command. `add <name> "<condition>" "<effect>" [once | once_each] [each] [tag=<filter>]` — when the condition FORMULA goes false->true, the effect FORMULA runs (this = the acting unit). `each` reads it once per living unit (body parts too) with self = that unit and an edge per unit, so `"entity[self].hp < 10"` fires for each unit dropping below 10; `tag=` narrows the units (`tag="not part"`); a unit read for the first time is recorded without firing. `once` removes the watcher after it fires (for `each`, on the first unit); `once_each` lets each unit fire once. Units HOLD watchers too: a `watchers` dict (name -> {condition, effect, once}) in the unit's own vars, in an item under its watcher_sources roots, in a status it holds or in its team's data, read with self = the holder and `watcher_source` naming where it came from (`held <eid>` lists them). Systems hold watchers for new matches (`!system watch`). Also: remove &lt;name> / list / show &lt;name> / check (poll now). `disable <name|all>` keeps a watcher but stops reading it; `enable` arms it again from the condition's value then (one already true fires only after it turns false and true again); a held watcher takes `enabled: false` in its record (#55; formula watcher_enable). Per-match, serialized.

- `!watch add <name> <condition> <effect> [once | once_each] [each] [tag=<filter>]`  
  Run an effect each time a condition turns true. `each` reads it once per unit, `once` stops after the first time, `once_each` after the first time for each unit.
- `!watch check`  
  Read the watchers now, as the end of every command does.
- `!watch describe <name> [<text ...> | -]`  
  Say in words what a watcher does; `-` clears it.
- `!watch disable <name|all>`  
  Keep a watcher without reading it.
- `!watch edit <place ...>`  
  Open a stored text in an editor: `!edit watcher <place ...>` (`!help edit`).
- `!watch enable <name|all>`  
  Read a watcher again; a condition true by then waits until it has been false.
- `!watch held <eid>`  
  The watchers a unit carries: its own, its items', its statuses', its team's and groups'.
- `!watch history <name> [<n>]`  
  The earlier versions of a watcher, newest first, each with the edit that replaced it, who made it and when; with a number, that version in full beside the definition as it stands. A command that changes or removes one keeps the version it replaced (an undo too), up to definition_history_limit.
- `!watch list`  
  The watchers of this match.
- `!watch remove <name> [confirm]`  
  Delete a watcher.
- `!watch revert <name> [<n>]`  
  Bring back an earlier version of a watcher (`!watch history <name>` numbers them; the newest one without a number), a removed one too. The version it replaces is kept in its place; an undo step.
- `!watch show <name>`  
  One watcher's condition and effect.

## !whoami

`!whoami`

Who the bot thinks you are, in this channel: your identity, whether you're a server administrator, the channel's match and your role in it (owner / co-host / player), the view you get (a team's POV or everything), whether your commands run directly or wait for a host's approval, and how many of your requests are waiting. Read-only.

## !zone

`!zone <new|place|remove|rename|add|cell|fill|shift|move|anchor|unanchor|set|unset|clear|glyph|sprite|color|legend|layer|tags|face|setdef|grant|ungrant|grant_condition|grant_bodies|def|info|list|cells|hook> ...`

Named things on the map. A zone is a SET of cells plus a free-form data dict, optional hooks, and an optional map glyph — an object standing on the ground ('the trap', 'the chest', a one-cell zone `!zone place` puts down), a region ('the throne room', 'the gas cloud') or an aura around a unit (`anchor`). Any number share a cell; a zone can be reshaped (`add`/`cell remove`/`fill`), moved as one piece with its hooks firing (`move`) or translated silently (`shift`), and drawn above or below the ground (`layer`). Data is set/read with dotted paths (`set`/`del`/`clear`/`info`) exactly like tile data, and is readable from formulas via zone_get/zone_has plus membership queries (zones_at, in_zone, entities_in_zone, ...). Subcommands: new, drop, rename, copy, add, remove, fill, shift, anchor, unanchor, set, del, clear, glyph, sprite (a graphics sprite key, like glyph), color, legend, tags, setdef, grant / ungrant / grant_condition / grant_bodies (statuses the units inside have), def (zone definitions: a kind of zone described once), place, move, layer, info, list, cells, hook.  
**Tiles or zones.** Ground is a tile; anything standing on the ground is a zone. Walls, floors, water, mud, lava, pits, a conveyor belt, a fixed one-way door: tiles. A trap, a chest, loot on the floor, a fire, a landmine, a door that opens, a buzzsaw: zones, usually one-cell zones of a zone definition (`!zone def`, then `!zone place <definition> <x> <y>`). A tile is its cell: one per cell, never moving, each cell keeping its own state (a wall of tiles loses one segment at a time). A zone is a named thing: any number share a cell, one spans several cells, and it moves (`!zone move`) with its hooks firing for the units it moves onto.

- `!zone action <name> list | !zone action <name> remove <action> | !zone action <name> reach <n|-> | !zone action <name> tags <<tag ...> | -> | !zone action <name> <action> <field> <value ...>`  
  #338: actions a zone grants the units in reach, as a seat grants its rider's (`!action <unit> <action>`): the zone's own here, its definition's (`!zone def action`) read live, the zone's own winning by name. `reach` is how many cells from the zone a unit may stand (Chebyshev from any body cell, 0 = inside it; default 1), an action's own `reach` field winning; `tags` reach every action it grants. In the body `source` is the zone's data (written through the zone store, its clamps applying), `source_zone` its name, and a `zone` target defaults to the zone. Each zone keeps the data its actions write (cooldowns, this_action) in its own data under `action_data.<action>`; a cooldown counts on the turns of the unit that used it. Two zones in reach offering one name: pick with `zone=<name>`. A unit is offered a zone's actions only while its team's view sees the zone. Formula fields (body, condition, ...) are taken whole.
- `!zone add <name> <<x> <y> | <x1> <y1> <x2> <y2> | <shape ...>> [map=<map>]`  
  Add a single cell to a zone, creating the zone if it doesn't exist yet. Off-grid coordinates are rejected. No-op (reported) if the cell is already in the zone. A shape (#594) adds its cells: A shape (#594) is `rect <x1> <y1> <x2> <y2>`, `burst <x> <y>|<eid> <r> [metric]` (or `burst from=<eid> <r>`: from the whole body), `cone <x> <y>|<eid> <dir> <length> [half_angle]`, `line <x1> <y1> <x2> <y2> [width=<n>]`, `bounce <x> <y>|<eid> <tx> <ty>|<eid> <length>` (a line that turns off what has `reflects: true`, `bounces=<n>` times (1); `edges=yes` the map's edge too, `bounce_all=yes` whatever stops it), `connected <x> <y>|<eid>` (every cell reached from there through cells of the same tile template, or by `same=tag:<filter>` / `same=data:<path>`, or through what `los=<kind>` lets pass; `edge=yes` adds the cells around that stopped it), `spread <x> <y>|<eid> <n> [steps=<n>]` (the n nearest cells reached through open ground, `los=move` unless given) or `cells:` words, alone or put together from left to right: `burst 5 5 3 minus burst 5 5 1` (a ring), `<shape> plus <shape>`, `<shape> and <shape>` (what both cover); options `los` / `los=<kind>` (keep the cells a line of that kind reaches: sight, move, tag:&lt;filter>, when:&lt;expression> or a line_kinds name), `min_cover=<n|any>` (the cells the shape covers at least that much, area_cover_unit), `metric=`, `end=` / `origin=` (a cone).
- `!zone anchor <name> <eid> [radius] [metric] [los] [los=<kind>] [shape=<burst|cone>] [arc=<deg>] [toward=<front|back|left|right>]`  
  Bind the zone to a unit as an AURA: its cells become every cell within [radius] (default 0 = the body) of any cell the unit covers, by [metric] (square_radius, manhattan or euclidean), and follow the unit as it moves. `shape=cone` (#446) draws it as a cone from the unit's body toward `toward=` (front, back, left or right of its facing; default front), `arc=` degrees wide (default 90) with a round end at the radius, turning as the unit turns. `los` (sight) or `los=<kind>` (#479: move, tag:&lt;filter>, when:&lt;expression> or a line_kinds name) keeps only the cells a line of that kind reaches from the unit's body, redrawn when it moves or turns and after each command that changed the match (a door closed), up to the owner limit aura_line_checks. Redrawing fires no enter / exit hooks. Anchor loss follows the anchored_zone_on_anchor_loss rule.
- `!zone cell <add <name> <x> <y> [map=<map>] | add <name> <shape ...> [map=<map>] | remove <name> <x> <y> | remove <name> <shape ...>>`  
  Add one cell to a zone (`!zone add` is the short form; it makes the zone when it doesn't exist) or remove one, or a shape's cells (#594; `!help map preview` lists the shapes). Removing the last cell keeps the zone (its data and hooks survive, so a later `shift` or `add` can fill it again); `!zone remove <name>` deletes it.
- `!zone cells <name>`  
  List every cell in the zone as (x,y) pairs.
- `!zone clear <name>`  
  Wipe ALL data from a zone (keeps its cells, hooks, and glyph). Reports how many top-level data keys were removed.
- `!zone color <name> <color|formula|-> [ascii=<name>]`  
  Set the zone's render color — a colour (`!map colors`: a text colour name, a CSS name, #rrggbb / #rgb or [r, g, b]) OR a color formula resolved per render (bindings: zone_name; e.g. `zone_get(zone_name, 'tint')`). Colors the zone glyph, and tints empty (glyph-less) zone cells. `ascii=<name>` picks the text map's colour (else the nearest text colour). `-` / `none` clears both. Applies on color-capable surfaces; a tile or entity on top owns its cell.
- `!zone copy <name> [<new_name>] [<dx> <dy>] [map=<map>]`  
  Copy a zone with everything it holds: its cells (moved by (dx, dy), cells off the map dropped), data, hooks, look, tags, grants and its definition link. `map=` puts the copy on another map. Without a new name one is minted (`lava` -> `lava2`). An aura's copy is a plain zone on the cells it covers now: the anchor stays with the original.
- `!zone def new <name> [key=value ...] | !zone def data <name> <path> <value> | !zone def describe <name> [<text ...> | -] | !zone def unset_data <name> <path> | !zone def hook <name> <when> <formula ...> | !zone def remove_hook <name> <when> | !zone def glyph <name> <char|-> [<facing>] | !zone def color <name> <color|-> [ascii=<name>] | !zone def sprite <name> <key|-> [<facing>] | !zone def face <name> <dir|-> | !zone def reapply <name> [reset] | !zone def shape <name> [<offsets-json> | <w>x<h> | -] | !zone def layer <name> <n|-> | !zone def block <name> <<formula ...> | -> | !zone def opaque <name> <<formula ...> | -> | !zone def looks <name> [<json> | -] | !zone def variants <name> [<sprite ...> | -] | !zone def draw <name> [fill | outline | -] | !zone def legend <name> <text ...> | !zone def tags <name> <tag ...> | !zone def clamp <name> <path> [max=N|varpath] [min=N|varpath] [mode=soft|hard] | !zone def clamp <name> remove <path> | !zone def clamp <name> list | !zone def action <name> list | !zone def action <name> remove <action> | !zone def action <name> reach <n|-> | !zone def action <name> tags <<tag ...> | -> | !zone def action <name> <action> <field> <value ...> | !zone def grant <name> <status> [level=<n>] [linger=<n>] [<key>=<value> ...] | !zone def ungrant <name> <status> | !zone def grant_condition <name> [<formula ...>] | !zone def grant_bodies <name> <root|all|-> | !zone def rename <name> <new_name> [templates=yes] | !zone def history <name> [<n>] | !zone def revert <name> [<n>] | !zone def copy <name> <new_name> | !zone def remove <name> [confirm] | !zone def list | !zone def info <name> | !zone def effect <name> add <name> <effect> [<field>=<value> ...] | !zone def effect <name> remove <name> | !zone def effect <name> list | !zone def effect <name> clear`  
  Zone DEFINITIONS describe a kind of zone once (`poison_cloud`, `landmine`), the way a tile template describes a kind of ground. `new` takes its fields and data as `key=value`, data also as `data={"dmg": 2}`. A zone placed with `!zone place <definition> <x> <y>` or made with `!zone new [<name>] def=<definition>` (or given one with `!zone setdef`) names its definition: the definition's hooks, glyph, colour, sprite, legend and tags apply LIVE (editing the definition changes every zone of it) wherever the zone doesn't set its own; its data is COPIED into the zone when the zone is made (a later data edit reaches only zones made afterwards), and its `block` / `opaque` data is read when the zone's data lacks them. Checks that care about the kind of zone read the tags or zone_def_of(zone); only "which zone" needs its name. `face` gives NEW zones of it a facing, copied like its data (and `glyph` / `sprite` take a facing for a per-facing look); `reapply` pushes its data and facing to its zones (its keys overwrite theirs, their other keys stay; `reset` makes their data a copy of it and their facing its). Deleting a definition zones use needs `confirm` and detaches them (they keep their own data and settings and stop naming it; `!undo command` brings it back). `rename` takes its zones along. A system holds definitions too (`!system zone`), copied into new matches; `!match sync zones` brings a live match up to date. `grant` / `ungrant` / `grant_condition` / `grant_bodies` give every zone of it status grants (`!help zone grant`), read live: a zone's own grant of a status replaces the definition's, its own condition and bodies setting win. `effect` gives every zone of it sprite effects (#624, `!help effects`), merged with a zone's own by name. Ground or object? See `!help tile`.
- `!zone draw <name> [fill | outline | -]`  
  How the zone draws (#335): `fill` (default) shows it on every cell; `outline` only on its edge cells (those with a side neighbour outside the zone), so a large aura stays readable over the units inside. Images draw an outline's edge as a line in the zone's colour (width from zone_outline_width); the text map shows its glyph and colour on the edge cells. `!zone def draw` sets it for a definition's zones; `-` goes back to the definition's / fill.
- `!zone effect <name> add <name> <effect> [<field>=<value> ...] | !zone effect <name> remove <name> | !zone effect <name> hide <name> | !zone effect <name> list | !zone effect <name> clear`  
  #624: the zone's own sprite effects in images (`!help effects`), merged with its definition's by name: a record of the same name replaces the definition's, `hide <name>` takes one of the definition's away on this zone. A condition reads with zone_name / zone_map bound (self = an aura's anchor) and the zone's data as `data` (`data.locked`).
- `!zone face <name> <dir|cw|ccw|->`  
  Turn a zone to a direction, or one step with cw / ccw (diagonals need allow_diagonal_facing); `-` drops its facing, so it faces up. A zone made from a definition copies the definition's facing. Read with zone_facing; picks the zone's per-facing glyph / sprite; turned by a rotated prefab stamp.
- `!zone fill <name> <<x> <y> | <x1> <y1> <x2> <y2> | <shape ...>> [map=<map>]`  
  Add every in-bounds cell of the rectangle spanned by the two corners (in any order) to a zone, creating it if needed, or a shape's cells (#594): A shape (#594) is `rect <x1> <y1> <x2> <y2>`, `burst <x> <y>|<eid> <r> [metric]` (or `burst from=<eid> <r>`: from the whole body), `cone <x> <y>|<eid> <dir> <length> [half_angle]`, `line <x1> <y1> <x2> <y2> [width=<n>]`, `bounce <x> <y>|<eid> <tx> <ty>|<eid> <length>` (a line that turns off what has `reflects: true`, `bounces=<n>` times (1); `edges=yes` the map's edge too, `bounce_all=yes` whatever stops it), `connected <x> <y>|<eid>` (every cell reached from there through cells of the same tile template, or by `same=tag:<filter>` / `same=data:<path>`, or through what `los=<kind>` lets pass; `edge=yes` adds the cells around that stopped it), `spread <x> <y>|<eid> <n> [steps=<n>]` (the n nearest cells reached through open ground, `los=move` unless given) or `cells:` words, alone or put together from left to right: `burst 5 5 3 minus burst 5 5 1` (a ring), `<shape> plus <shape>`, `<shape> and <shape>` (what both cover); options `los` / `los=<kind>` (keep the cells a line of that kind reaches: sight, move, tag:&lt;filter>, when:&lt;expression> or a line_kinds name), `min_cover=<n|any>` (the cells the shape covers at least that much, area_cover_unit), `metric=`, `end=` / `origin=` (a cone). Combine with `!zone cell remove` to carve out holes.
- `!zone glyph <name> <char|-> [<facing>]`  
  Set the zone's single-character map glyph (shown in !map on every zone cell that has no tile glyph or entity on top), or pass `-` / `none` to clear it. Zones draw under tiles unless `!zone layer` puts them higher. With a facing, the glyph shown while the zone faces that way (`glyphs.<facing>`, before the plain glyph).
- `!zone grant <name> <status> [level=<n>] [linger=<n>] [<key>=<value> ...]`  
  Make the zone grant a status (#136): every unit inside it has the status, and loses it once no granting zone covers it. The grants follow every step of a move for the moving body (as on_enter / on_exit fire; everyone under an aura it carries), a zone's cells changing (add / remove / fill / shift, an aura following its anchor), spawns, deaths and revives, and settle for every unit after each command that changed the match (a condition reading other units catches up then). The status goes on through the normal application (its definition's data, then the `<key>=<value>` data given here, at `level=`; stacking, immunity, resistance, blocked_by and the status hooks apply) and has no duration: it lasts while the unit is inside. Leaving removes it (on_removed binds removed_by `zone`), or with `linger=<n>` it stays with a duration of n, counted down by the status's own tick like any duration, and a zone takes it back if the unit returns first. A status the unit got some other way is never taken over or removed, and what is applied on top of a granted one (a burn 3 for 4 turns on the lava's burn 1) is the unit's own: it counts down beside the grant and stays when the zone lets go (`!status why` shows both). Who receives it: `!zone grant_bodies` and the zone_status_grant_bodies rule (a body's root once, or every unit with a cell inside), `!zone grant_condition` (an expression with self = the unit). USE A GRANT for a state that holds while a unit is inside (a banner's +1 armor through a status modifier, a silence field, a blessing, darkness): one setting replaces an on_enter / on_exit pair, and it stays right through teleports, shifting zones, moving auras, deaths and units spawned inside, where a hook pair misses the cases no unit moved. USE HOOKS for an event at the boundary (damage on entering, a trap, a counter, a push back), for an effect each turn inside (on_turn_start, or the status's own tick), or when what happens depends on the move itself (direction, the cell it came from).
- `!zone grant_bodies <name> <root|all|->`  
  Which units of a body the zone grants to, over the zone_status_grant_bodies rule: `root` (the body's root unit, once, when any cell of the body is inside) or `all` (every unit with a cell inside, located and region parts included; glued parts follow their unit). `-` goes back to the definition's or the rule.
- `!zone grant_condition <name> [<formula ...>]`  
  Grant only to units for which this expression holds (self = the unit; zone_name bound, so zone_anchor_of(zone_name) names an aura's anchor: `not is_hostile(self, zone_anchor_of(zone_name))`). Checked at every sync, so a unit that stops meeting it loses the grant. A condition that fails reads as not met, with one ⚠️. `-` clears it; no formula shows it.
- `!zone grow <name> [n] [metric=<metric>] [blocked]`  
  #118: add every cell within n (default 1) of the zone, by the metric (default_distance_metric when not given); off-map and void cells stay out. `blocked` grows ring by ring and skips the cells the zone's move check refuses (its `move_block` data, else its definition's, else zone_move_block_condition): a cloud spreading around a wall. Units it newly covers fire its on_enter / on_cell_enter / on_stop / on_cell_stop with `zone_resized` `grow`. An aura is refused. Formula: zone_grow.
- `!zone hook <name> [<when> <formula>] | !zone hook add <name> <when> <formula> | !zone hook remove <name> <when> | !zone hook list <name>`  
  Manage a zone's hook formulas (#598: `!zone hook <name> <when> <formula>` sets one without `add`, as other zone edits put the name first; `!zone hook <name>` lists). `add <name> <when> <formula>` stores (or overwrites) a hook, creating the zone if needed; `del <name> <when>` removes one; `list <name>` shows them. Movement hooks come in two families: BOUNDARY (on_enter / on_exit / on_stop) fire ONCE when an entity crosses the zone's edge — entering from outside, leaving to outside, or stopping inside; moving cell-to-cell within the zone fires none of them. PER-CELL (on_cell_enter / on_cell_exit / on_cell_stop) fire for EVERY zone cell stepped into / out of / stopped on, even while moving within the zone — the 'gas damages you each cell you cross' case. TIME hooks (on_round_start / on_round_end / on_turn_start / on_turn_end) fire once per zone at the lifecycle moment; on_expire fires when the zone's `expires_in` runs out (#117, `!help rule lifetime_when`), self unbound. Inside the body: self = the moving/acting entity (or current-turn entity for time hooks), zone_name = the firing zone, tile_x/tile_y = the crossed/stepped cell (None for time hooks). Example: `!zone hook add gas on_cell_enter "entity[self].hp = entity[self].hp - zone_get(zone_name, 'dmg')"`.
- `!zone info <name> [full]`  
  #526: describe a zone as players read it: zone_description_format over its name, description, tags, the actions it grants and its data (private paths and zone_description_hidden_data left out). `full` (hosts) shows its full state: its cells, data dict, registered hook names, its glyph, colour, sprite, legend label and tags (when set), its zone definition with what the zone takes from it (`from_def`: the hooks, look and tags it doesn't set itself), its aura binding and, on a match with several maps, its map.
- `!zone layer <name> <n|->`  
  The layer the zone draws at, in text maps and images alike: a cell shows its highest layer, a tile winning a tie. Zones draw at the sprite_layer_zone rule's (25), tiles at sprite_layer_tile's (50) and a map's default ground at sprite_layer_ground's (10) unless they set their own, so a zone at 60 draws over a placed tile. `-` goes back to its definition's or the rule. `!zone def layer` sets it for every zone of a definition.
- `!zone legend <name> <text ...>`  
  What the map legend calls this zone: a label of your own (a trap zone listed as "floor"), `false` to leave it out, or `-` for the default `zone: <name>`. Units take a `legend` var and tiles `legend` data (or their template's) the same way; a disguise's `legend` key labels the disguised unit.
- `!zone list [tag=<tag>] [def=<definition>] [map=<map>]`  
  List every zone on the active match with cell counts and a summary of its definition, tags, data keys, hooks (its own and its definition's) and glyph. `tag=` / `def=` keep only the zones carrying that tag / of that zone definition.
- `!zone looks <name> [<json> | -]`  
  Looks by state for a zone (#402): a list of `{condition, glyph, glyphs, sprite, sprites, color, ascii_color, legend}` entries, read before its definition's (`!zone def looks`): a door shows `|` while `data.open == true`. Each field comes from the first entry whose condition holds and sets it. The condition reads the zone's data (its definition's filling what it lacks) as `data` with no formula engine for `data.<key> <op> <value>`; any other expression (zone_name / zone_map bound) counts toward look_condition_reads. No words shows, `-` clears.
- `!zone move <name> <<dx> <dy> | <dir> [n]> [face]`  
  Move a zone as one piece (docs/terrain_design.md §4): `<dx> <dy>` jumps, `<dir> [n]` walks n cells (default 1) a cell at a time and stops before a step it can't take; `face` turns the zone to the steps' direction. A cell the zone would newly cover that is off the map, a void, or blocked (its `move_block` data, else its definition's, else the zone_move_block_condition rule) stops it. Units it moves onto or off fire its on_enter / on_cell_enter / on_exit / on_cell_exit hooks as if they had moved (`zone_moved` is true in them), the units it lands on its on_stop / on_cell_stop at the end, and the zone its own on_moved after each move or step (zone_dx, zone_dy, move_dir, zone_covered). An aura moves with its anchor. Formulas: zone_move, zone_step, zone_can_move.
- `!zone new [<name>] [def=<definition>] [map=<map>] | !zone new [<name>] <x> <y> [def=<definition>] [map=<map>] | !zone new [<name>] <x1> <y1> <x2> <y2> [def=<definition>] [map=<map>] | !zone new [<name>] <shape ...> [def=<definition>] [map=<map>]`  
  Create a zone: empty, or on the cells named after it (a cell, two corners, or a shape as `!zone fill` takes: `rect`, `burst`, `cone`, `line`, `cells:`). Errors if the name is taken. `def=<definition>` makes it a zone of that zone definition (`!zone def`): the definition's data is copied in, and its hooks, glyph, colour, sprite, legend and tags apply live wherever the zone doesn't set its own. With a definition and no name, the name is made from the definition's (`poison_cloud`, `poison_cloud2`, ...). Ground or object? See `!help tile`.
- `!zone owner <name> [<unit> | -]`  
  Show, set or (`-`) clear a zone's owner (#358): a unit. The damage and healing the zone's hooks deal come from the owner while it is in play (kill credit, on_damage_dealt, the attacker steps), and the zone_owner_lost rule decides what the zone does when the owner dies or leaves. Formulas: zone_owner(zone), zone_set_owner(zone, eid), owner= on zone_spawn / zone_place.
- `!zone place <definition> <x> <y> [name=<name>] [owner=<unit>] [facing=<dir>] [map=<map>]`  
  Place a one-cell zone of a zone definition: an object standing on the ground (a trap, a chest, a fire). Named after the definition (`buzzsaw`, `buzzsaw2`, ...) unless `name=` gives one; `owner=` names its owner (`!zone owner`). A definition with a `shape` (#559, `!zone def shape`: a cart, a wall segment) places every cell of it, turned by `facing=` (else the definition's facing; up, right, down or left), refused whole when a cell is off the map or a void. Formula: zone_place(definition, x, y, owner=, facing=). Ground or object? See `!help tile`.
- `!zone remove <name>`  
  Delete a zone entirely (cells, data, hooks, glyph).
- `!zone rename <name> <new_name> [templates=yes]`  
  Rename a zone (cells, data, hooks and anchor go with it). Formulas and macros naming it are rewritten; what could only be guessed is listed and left. `templates=yes` rewrites the server's templates and prefabs too.
- `!zone set <name> <path> <value>`  
  Set a dotted-path key in the zone's free-form data dict (creating the zone + intermediate dicts as needed). Same semantics as `!tile set`. Read it from formulas with zone_get(name, path).
- `!zone setdef <name> <definition|->`  
  Make an existing zone a zone of a zone definition (the definition's data keys the zone lacks are copied in), or with `-` stop it naming one (its own data and settings stay).
- `!zone shift <name> <dx> <dy>`  
  Translate the entire zone footprint by (dx, dy). Cells pushed off the grid are dropped (the zone can drift off an edge), and no hooks fire. `!zone move` moves a zone as a whole, stopped by walls and firing the hooks of the units it moves onto or off.
- `!zone shrink <name> [n] [metric=<metric>]`  
  #118: take from the zone every cell within n (default 1) of its outside (off-map and void cells count as outside), by the metric (default_distance_metric when not given). Units it leaves fire its on_cell_exit / on_exit with `zone_resized` `shrink`. An aura is refused. Formula: zone_shrink.
- `!zone sprite <name> <key|-> [<facing>]`  
  The graphics sprite drawn on the zone's cells (a key from the sprites folder), like `!zone glyph` for text; `clear` / `-` removes it.
- `!zone tags <name> <tag ...>`  
  Set a zone's own tags (`-` clears them). Its tags are its definition's plus these; formulas test them with zone_has_tag / zones_with_tag and the tag= filters of zones_at, entity_zones and zone_names, and `!zone list tag=<tag>` lists them.
- `!zone unanchor <name>`  
  Release an aura: the zone keeps its current cells and stops following its unit.
- `!zone ungrant <name> <status>`  
  Stop the zone granting a status: the units it held it on lose it (removed_by `zone`, or lingering per the grant).
- `!zone unset <name> <path>`  
  Delete a dotted-path key from the zone's data, pruning any parent dicts left empty. Errors if the path is absent.
- `!zone variants <name> [<sprite ...> | <sprite:weight ...> | -]`  
  Sprite variants for a zone (#288): each of its cells draws one of the sprites, picked by a hash of the map and cell (stable), `a:3 b:1` weighting them; a per-facing sprite wins. Images only.
