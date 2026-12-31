<!-- Written by tools/make_reference.py from the bot's own help texts. Edit those, then run the script. -->
# Formula functions

505 functions, as `!help function <name>` describes them.

## Reading and writing data

These need no function (`!help function zone` shows one).

Reads and writes (a write isn't allowed in `$()`). A plain word in the brackets is the name itself, unless a local of the formula has that name; a name with other characters goes in quotes. A formula with a local called `zone` keeps its local.

### `entity[<unit>].<path>`

a unit's var: `entity[self].hp -= 3`, `entity[orc].bag[0].name`. In the brackets a unit's id, a token (`self`, `this`, `target`, ...) or a local holding an id; `x`, `y`, `name` and `map` read where it stands and what it is called. With a default: `var_get(eid, 'path', 0)`.

### `match.<path>`

a match var (`!match var`): `match.weather = 'rain'`. With a default: `match_var_get('path', 0)`.

### `zone[<zone>].<path>`

a zone's data: `zone[lava].heat -= 1`, `zone[zone_name].armed = False`. With a default: `zone_get('lava', 'heat', 0)`.

### `team[<team>].<path>`

a team's data: `team[red].gold += 5`; `team[self].gold` is that of the unit's team. With a default: `team_get('red', 'gold', 0)`.

### `map[<map>].<path>`

a map's vars: `map[deck].alarm = True`; `map[self].alarm` are those of the map the unit stands on. With a default: `map_var_get('alarm', 0, map='deck')`.

### `tile[<x>, <y>].<path>`

a cell's tile data: `tile[3, 4].oil = True`, `tile[3, 4, deck].oil` on another map, `tile[target].oil` for a cell held in a local or an action's target, `tile[self].oil` for the cell a unit stands on. With a default: `tile_get(3, 4, 'oil', 0)`.

### `group[<group>].<path>`

a unit group's data: `group[wolves].morale -= 1`. With a default: `var_get('group:wolves', 'morale', 0)`.

### `player[<name>].<path>`

a player's data (`!player`): `player[ana].luck += 1`. With a default: `var_get('player:ana', 'luck', 0)`.

### `status[<unit>].<status>.<field>`

a field of a status the unit has: `status[self].burn.level -= 1`; `status[self].burn` reads the whole status. status_apply and status_remove give and take one. With a default: `status_get(self, 'burn', 'level', 0)`.

### `corpse[<id>].<path>`

a var of a dead unit's corpse: `corpse[gob].gold = 0`. With a default: `corpse_var('gob', 'gold', 0)`.

### `rule.<name>`

a gamerule or a rule of your own (`!system rule`), read only: `rule.crit_range`. With its name in a local: `rule_get(name)`.

## Functions

### abs

`abs(x)`

*a pure helper (no match needed); usable in $().*  
the size of a number, its sign dropped.

### absorb_damage

`absorb_damage(eid, amount, tags=None)`

*changes the match (not allowed in $() arguments).*  
drain `eid`'s shield / temp-HP POOLS (the temp_hp_sources roots) by `amount`, HIGHEST priority first, and return the leftover that PENETRATES to be applied to HP (the GM applies it: `entity[t].hp = entity[t].hp - absorb_damage(t, dmg)`). Pools matching the hit's `tags` absorb it (an untagged pool absorbs anything; a typed ward only its type); a pool drained to 0 is removed. Multiple named pools coexist and drain in order. Mutates the pool vars (firing their var hooks).

### action_forbidden_by

`action_forbidden_by(eid, name)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the statuses forbidding `eid` its action `name` now (forbids_actions_with_tag / \_name on the unit or its body root, not lifted by their \_unless formula); [] when it may use it.

### action_get

`action_get(eid, name, key, default=None, path=None)`

*reads the match; usable in $().*  
the value at `key` (a dotted path) in the own data of action `name` of unit `eid` (its own, a status's, its seat's when it rides), else `default`. `path` picks one action when several share the name (else refused, naming them). A status's action reads the instance's `action_data.<action>` first, then the status's action. `action_get(self, 'dodge', 'cooldown_left', 0)` is the cooldown left; inside the action, `this_action.<key>` reads the same.

### action_set

`action_set(eid, name, key, value, path=None)`

*changes the match (not allowed in $() arguments).*  
write `value` at `key` (a dotted path) in the own data of action `name` of unit `eid`, as any var write (hooks, tracking); a status's action writes into the instance's `action_data.<action>`, a seat action onto its vehicle. Charges are composed with it: the action's cost checks and spends `this_action.charges`, a turn passive refills it. Returns `value`.

### action_tags_of

`action_tags_of(eid, name)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the action's final tags: its own `tags`, then the `action_tags` of every container above it (nearest first) that no `exclude_inherited_action_tags` cut. `name` is a bare name or the action's full vars path.

### action_var_path

`action_var_path(eid, name, path=None)`

*reads the match; usable in $().*  
the var path of action `name`'s dict on the unit that holds it, for entity[...] reads and the container helpers (`var_add(self, action_var_path(self, 'bolt') + '.charges', -1)`). A seat action's dict is on its vehicle; a status's action has none (its data lives in the status: action_get / action_set).

### actions_used

`actions_used(eid, since='own_turn', tag=None, name=None, path=None)`

*reads the match; usable in $().*  
how many actions unit `eid` used (#307): since the start of its own latest turn (`own_turn`; every one before its first turn), this `turn`, this `round` (refused under ATB) or `ever` (the match keeps the newest 2000 uses). `tag` is a tag filter on the actions' tags, `name` an action name (two swords' `slash` both count), `path` one action's full path. A use is an action that ran to its end (typed, use_action, or another action's body), or one reactions cancelled that paid its cost; a failed or refunded one isn't, nor a reaction's half (reactions_used counts those). A rider's seat action counts on the rider. "One attack per turn" is `actions_used(self, tag='attack') < 1` in an action's condition.

### actions_used_add

`actions_used_add(eid, name, path=None, tags=None)`

*changes the match (not allowed in $() arguments).*  
record a use of action `name` by unit `eid` as if it had run (a status that costs the target its attack this turn). `tags` are the use's tags (a list or comma text); without them, the tags (and path) of the unit's action of that name when it has exactly one. Returns True.

### actions_used_list

`actions_used_list(eid, since='own_turn', tag=None, name=None, path=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the names of the actions actions_used counts, in the order they were used (an action used twice is listed twice). "Never the same action twice in a row": `len(actions_used_list(self, 'ever')) == 0 or actions_used_list(self, 'ever')[-1] != action_name`. Loopable.

### actions_used_remove

`actions_used_remove(eid, name=None, tag=None, path=None)`

*changes the match (not allowed in $() arguments).*  
take the newest use of unit `eid` matching the filters out of the log, whenever it was ("your next attack this turn is free again"). Returns True when one was removed.

### all

`all(list)`

*a pure helper (no match needed); usable in $().*  
True if every item is truthy (True when empty).

### all_corpses

`all_corpses()`

*reads the match; usable in $(); loopable (`for x in ...`).*  
list of corpse ids in the match (insertion order by tile, then by id). Loopable — `for cid in all_corpses(): if condition: revive(cid)`.

### all_entities

`all_entities()`

*reads the match; usable in $(); loopable (`for x in ...`).*  
every ALIVE, independent entity id, in match.entities insertion order. The match-wide iteration primitive (no reference entity required). Attached body parts are excluded (they're not field units — reach them with parts(parent) / part(parent, name)).

### angle

`angle(x1, y1, x2, y2, reference="up", direction="cw", signed=False, as_int=True)`

*a pure helper (no match needed); usable in $().*  
bearing FROM (x1,y1) TO (x2,y2). Default convention is compass bearing: 0° points "up" (the same direction !ent move treats as up, i.e. y decreasing), and angles grow clockwise. So: (0,0) -> (0,-1) is 0° (target directly up) (0,0) -> (1, 0) is 90° (target directly right) (0,0) -> (0, 1) is 180° (target directly down) (0,0) -> (-1,0) is 270° (target directly left) (0,0) -> (1,-1) is 45° (target up-right diagonal) Knobs: reference "up" (default) | "right" | "down" | "left". Rotates the zero point. reference="right" with direction="ccw" gives the standard math convention (0° = +x, CCW positive). direction "cw" (default — compass) | "ccw" (math). signed False (default — range [0, 360)) | True (range [-180, 180], with positive in the chosen direction). as_int True (default — rounded to nearest degree, returns int) | False (returns float with arbitrary precision). Same-point case: angle(x, y, x, y) is undefined geometrically (no displacement). Returns 0 (treating "no direction" as "no rotation from the reference") rather than raising — formulas often compute angles before knowing whether the target is distinct, and forcing every caller to guard would be tedious. Entity collisions are ignored — this is the angle between two points, not the angle of an actual line of sight.

### any

`any(list)`

*a pure helper (no match needed); usable in $().*  
True if at least one item is truthy (False when empty).

### aoe_origin

`aoe_origin(eid)`

*reads the match; usable in $().*  
where an area effect cast by the unit starts: its body's centre cell, or its anchor under the aoe_origin_mode rule ([x, y, map] for a unit on another map).

### apply_mods

`apply_mods(entity, stat, base, tags=None, target=None, attacker=None, defender=None, other=None)`

*reads the match; usable in $().*  
the effective value of `base` after the entity's modifiers for `stat` + `tags` (the HD-style derived stat). Modifiers come live from statuses / a direct `entity.modifiers` slot / scanned containers (e.g. equipped); each may carry a condition / value formula that reads `self` (the owner) plus the context entities passed here (e.g. condition `entity[target].undead` for '+X vs undead'). Folds per the modifier_op_priority / \_order rules.

### atb_rate

`atb_rate(eid)`

*reads the match; usable in $().*  
the entity's current per-tick ATB charge rate (atb_charge_formula evaluated for it). 0 if it can't charge. For building ATB readouts / debugging cadence.

### atb_threshold

`atb_threshold()`

*reads the match; usable in $().*  
the ATB charge target (the atb_threshold rule). Handy in an atb_reset_formula, e.g. `entity[self].atb_charge = entity[self].atb_charge - atb_threshold()`.

### attempt

`attempt(fn, ...)`

*changes the match (not allowed in $() arguments).*  
call the function named by the text `fn`, a built-in or a `!func`, with the arguments that follow, and give what it gives: attempt('mount', self, 'cart'). When it refuses (a full vehicle, no free cell, a missing slot), the answer is None, only what this call changed is taken back and the program goes on; attempt_error() then says why. A mistake in a formula (a misspelt var, a wrong number of arguments) still stops the program.

### attempt_error

`attempt_error()`

*reads the match; usable in $().*  
why the last attempt() of this program was refused, "" when it went well (or none ran).

### band

`band(value, spec, default=None)`

*a pure helper (no match needed); usable in $().*  
look `value` up in a banded table and return the matching band's result (FIRST match wins). `spec` is a comma- separated list of `range:result` entries; a range is `lo-hi` (inclusive), `n` (exact), `lo+` / `lo-` (lo and up), or `-hi` (up to hi). Models the doc's munition falloff, e.g. band(dist, "1-2:120,3-5:100,6-9:80,10+:0"). Result is coerced to a number when numeric, else left a string. No band matches -> `default` if given, else a FormulaError.

### body_corners

`body_corners(eid)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
every grid corner of the unit's body (each covered cell's four corners, once), row by row.

### can_mount

`can_mount(rider, vehicle, slot)`

*reads the match; usable in $().*  
whether the mount would succeed (capacity + condition + no cycle), without doing it.

### can_see

`can_see(eid, x, y, map=None)`

*reads the match; usable in $().*  
whether the unit sees the cell: in its fog_vision_radius and with a clear line (False across maps). The fog toggles don't matter.

### can_see_losonly

`can_see_losonly(eid, x, y, map=None)`

*reads the match; usable in $().*  
whether the unit has a clear line to the cell, whatever the range.

### can_see_rangeonly

`can_see_rangeonly(eid, x, y, map=None)`

*reads the match; usable in $().*  
whether the cell is within the unit's fog_vision_radius, walls ignored.

### cancel_schedule

`cancel_schedule(name)`

*changes the match (not allowed in $() arguments).*  
remove every pending schedule with this name. Returns the number removed (0 if none matched).

### ceil

`ceil(value)`

*a pure helper (no match needed); usable in $().*  
the smallest whole number not below `value`.

### cell_behind

`cell_behind(target, origin)`

*reads the match; usable in $().*  
the cell just past the target's body, seen from `origin` (a unit, read as its whole body, or a cell [x, y]): where a knockback lands or a backstabber stands. Seen from a cell level with a side of the body, or from a unit whose body shares a row or a column with it, it is the cell straight across, level with `origin` (the shared row or column nearest the unit's middle); seen from past a corner, the cell past the opposite corner. None when it is off the map or a void, when `origin` is on another map, or when `origin` is inside the body.

### cell_blocked

`cell_blocked(eid, x, y, mode=None, dir=None, map=None)`

*reads the match; usable in $().*  
whether the unit can't enter (x, y) — the tile, a zone or a corpse there blocks it, or the cell is off the map. Units standing there don't count (see cell_entity). With a mode ('walk', 'tp', 'push' or 'swap') a block only counts when that block\_&lt;mode> rule is on. dir= judges a step entering the cell that way (the block conditions' move_dir / from_x / from_y: one-way doors).

### cell_corners

`cell_corners(x, y)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the four corners of a cell as points ([x - 0.5, y - 0.5], [x + 0.5, y - 0.5], [x - 0.5, y + 0.5], [x + 0.5, y + 0.5]), for segment_cells.

### cell_entity

`cell_entity(x, y, map=None)`

*reads the match; usable in $().*  
the id of the unit blocking the cell, or '' when it is free (stackable units don't block; entities_at lists everyone covering it).

### cell_in_zone

`cell_in_zone(x, y, name)`

*reads the match; usable in $().*  
True iff (x,y) is in the zone.

### cell_opaque

`cell_opaque(x, y, viewer=None, map=None)`

*reads the match; usable in $().*  
whether (x, y) blocks sight — for `viewer` when given (opacity conditions can depend on who is looking), else with no viewer bound.

### cell_toward

`cell_toward(x, y, dir, n=1)`

*a pure helper (no match needed); usable in $().*  
the cell n steps from (x, y) in a direction (up, down, left, right, up_left, up_right, down_left, down_right): cell_toward(3, 3, 'right', 2) is [5, 3]. A negative n goes the other way. Pure geometry: the cell may be off the map (check with in_bounds). The inverse of direction_to.

### cells_connected

`cells_connected(x, y, same=None, los=None, caster=None, edge=False, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
every cell that can be reached from (x, y) going from a cell to the four beside it (#690), nearest first: a lake, a room, a patch. same='template' (the default without los=) goes on through cells of the same tile template, same='tag:&lt;filter>' through cells whose tile has the tags, same='data:&lt;path>' through cells whose tile data is the same there. los= (as in cells_in_burst: 'sight', 'move', 'tag:...', 'when:...', a line_kinds name) goes through what a line of that kind crosses, for caster=; edge=True adds the cells around it that stopped it (a room's walls). x may be a unit's id (y left out): from its whole body. Loopable.

### cells_in_bounce

`cells_in_bounce(x, y, tx, ty, length, bounces=1, los='sight', edges=False, bounce_all=False, caster=None, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the cells of a line from (x, y) towards (tx, ty) that goes on for `length` cells and turns off mirrors (#665), in order, its start first: a laser, a ricochet. What has `reflects: true` turns it like a mirror, up to `bounces` times: a tile or its template, a zone or its definition, a living unit; edges=True adds the map's edge, bounce_all=True everything that stops the line. Any other cell that stops a line of kind los= (as in cells_in_burst) ends it. The mirrors it meets and the cell that ends it are listed too, and a cell it crosses twice twice (`unique(...)`). What stands on the start cell, and the unit caster= names, never turns it. The units it meets: `entities_in_cells(cells_in_bounce(...))`. Loopable.

### cells_in_burst

`cells_in_burst(x, y, r, mode=None, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
every cell within distance r of (x, y) under the given distance metric (the default_distance_metric rule when not named), INCLUDING the center. Shape depends on mode: square_radius -> filled square, manhattan -> diamond, euclidean -> disc, alternating -> the 5-10-5 octagon. x / y may end in .5 (#641): the burst then starts from a grid corner or edge, each cell counted as the squares from that line (a PF2e 10-ft burst from a corner, cells_in_burst(3.5, 3.5, 2, 'alternating'), is 12 squares). Returns a list of (cx, cy) tuples sorted in (x, y) order. cover= (#647: True for the area_cover_unit rule, 'percent' or 'fraction') gives [cell, share] pairs instead, the share of each square a euclidean disc covers (the metric is ignored): radius r + 0.5 from a cell's centre (the burst counted from its edge), r from a grid line. min_cover= (in that unit, or 'any') keeps the cells covered at least that much, with or without cover=. los= (#107: true / 'sight', 'move', 'tag:&lt;filter>', 'when:&lt;expression>' or a line_kinds name) keeps the cells a line from the centre reaches before something of that kind stops it (the cell that stops it is kept); caster= names the unit whose sight, walk or `self` the kind reads, and whose body the lines start from.

### cells_in_cone

`cells_in_cone(x, y, direction, length, half_angle=None, include_origin=False, end=None, origin=None, metric=None, caster=None, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the cells inside a cone emanating from (x, y). The unit standing on (x, y) (or the unit caster= names) is the cone's source: every cell of its body (parts included) is left out, so a multi-tile caster's cone never lists the caster. include_origin=True lists the origin cell and the source's cells too (a breath that also burns the tile it is breathed from). direction a named direction ("up", "up_right", ...) OR a compass angle in degrees (0=up, clockwise) giving the cone's centerline. length the cone's reach in cells. half_angle half the cone's angular width in degrees (default the cone_half_angle rule, 45: a 90°-wide cone). A cell is in the cone if its angular offset from the centerline is &lt;= half_angle. end 'round' (a cell within `length` of the origin, by `metric`) or 'flat' (a cell at most `length` along the centerline: a triangle, 5e's cone); default the cone_end rule. origin 'cell' (the centre of (x, y)) or 'edge' (where the centerline from the source body's centre leaves the body, snapped to half cells; a free cell is its own body); default the cone_origin rule. metric round ends: euclidean (default), square_radius, manhattan. caster a unit whose body is the cone's source (left out, and the body an edge origin is measured on) in place of the unit standing on (x, y). cover (#647) True (the area_cover_unit rule), 'percent' or 'fraction': [cell, share] pairs, the share of each square the cone covers, clipped exactly. Its reach is `length` from an edge origin and length + 0.5 from a cell's centre (counted from the cell's edge); a round end is a disc (euclidean), a square (square_radius) or a diamond (manhattan); alternating is refused. min_cover keep the cells covered at least this much (the call's unit, or 'any'), with or without cover=. los (#107) keep the cells a line of that kind reaches from the cone's source body (the caster's cells, else the origin cell): true / 'sight', 'move', 'tag:&lt;filter>', 'when:&lt;expression>' or a line_kinds name. Returns a list of [cx, cy] cells sorted in (x, y) order.

### cells_in_line

`cells_in_line(x1, y1, x2, y2, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the cells the straight line from the centre of (x1,y1) to the centre of (x2,y2) crosses, both ends included, ordered from start to end — the line has_los, entities_on_los, entities_in_line_ignorelos and !tile line walk (a diagonal step where it passes exactly through a corner). With `bounds` (width, height; formulas always pass the map's) only the cells on the map are listed, and only those are computed. width= (#647) makes it a strip that many cells wide, from the start cell's edge to the end cell's far edge: the cells whose centre it holds, ordered along the line. cover= (True for the area_cover_unit rule, 'percent', 'fraction') gives [cell, share] pairs, each square's exact share of the strip (width 1 when not given); min_cover= (that unit, or 'any') keeps the cells covered at least that much. los= (#107, the kinds cells_in_burst takes) stops the line at the first cell of that kind, which is kept; a strip (width= / cover=) keeps each cell its own line from the start cell reaches. caster= names the unit the kind reads for.

### cells_in_rect

`cells_in_rect(x1, y1, x2, y2, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
every cell in the axis-aligned rectangle whose opposite corners are (x1,y1) and (x2,y2), inclusive. Corner order doesn't matter (the bounds are normalized), so cells_in_rect(4,4,2,2) == cells_in_rect(2,2,4,4). Returns a list of (cx, cy) tuples sorted in (x, y) order — the rectangular twin of cells_in_burst's filled-area shape. cover= (#647) gives [cell, share] pairs: a rectangle of whole cells covers each fully.

### cells_intersect

`cells_intersect(a, b, ...)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
the cells of a found in every other list, in a's order, each once (a blast clipped to a zone: cells_intersect(cells_in_burst(x, y, 3), zone_cells('room'))).

### cells_minus

`cells_minus(a, b, ...)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
the cells of a found in none of the others, in a's order, each once. A minimum-range weapon is cells_minus( cells_in_burst(x, y, 5), cells_in_burst(x, y, 1)).

### cells_moved

`cells_moved(eid, kinds=None)`

*reads the match; usable in $().*  
how many cells unit `eid` walked since its own latest turn began (#397), a diagonal step one cell: every step it took, so a way around a corner counts whole. `kinds` names other ways to move (one, or a list): `walk` (the default), `push`, `pull`, `carried` (on a mount or a vehicle), and the jumps `tp`, `swap`, `mount`, `dismount`, which count the distance (default_distance_metric), and `map` (one); `all` counts every kind. A driver's own walk moves its vehicle: the vehicle walked, the driver was `carried`. A body part reads its body's. "+1 damage per cell charged": `damage += min(5, cells_moved(self))`.

### cells_spread

`cells_spread(x, y, n, los='move', steps=None, caster=None, same=None, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the n cells nearest to (x, y) that can be reached through open cells (#660), nearest first: gas filling a corridor, a blob in the open. It goes from a cell to the four beside it, round corners, through what a line of kind los= crosses (as in cells_in_burst) and, with same=, through like cells (as cells_connected); a last ring too large for n is cut in row order. steps= caps how far it goes; n=None takes every cell within steps. x may be a unit's id: from its whole body, then n goes by name. Loopable.

### cells_union

`cells_union(a, b, ...)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
every cell in any of the lists, each once, in the order first met (a's cells first). A cell is [x, y] or [x, y, map]; [3, 3] and [3, 3, 'main'] are different cells.

### chain_targets

`chain_targets(from_eid, count, max_jump=0, relation="", mode=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
up to `count` entity ids forming a CHAIN out of `from_eid` — each link the nearest alive eligible entity to the PREVIOUS link, never revisiting, within max_jump cells (0 / None = unlimited). The chain-lightning / bounce primitive: loop it and apply your own per-hop falloff (the GM owns the damage). `relation` filters eligibility (any / hostile / ally / same_team / attackable) relative to the ORIGIN `from_eid` (so a `hostile` chain bounces among the origin's enemies every hop, not the prior link's); distance is the body gap by `mode` (default the default_distance_metric rule). Near->far.

### chance

`chance(percent)`

*a pure helper (no match needed); usable in $().*  
True with that percent chance (chance(25) is true one time in four; 0 or less never, 100 or more always). One draw of the match RNG every call, so it honors random_seed and replays.

### choose

`choose(prompt, options, default=...)`

*works in an action's own programs only.*  
ask the player to pick one of the list `options`; gives the pick. The prompt's {fields} read as in say(). Typed ahead with `answer=<pick>`. `default` is what it gives where nobody can be asked: an action or a spawn a passive, a schedule or a watcher started; without it, that action is refused.

### choose_many

`choose_many(prompt, options, n, up_to=False, repeat=False, default=...)`

*works in an action's own programs only.*  
ask the player to pick `n` of the list `options` in one menu; gives the list of picks. up_to=True takes fewer too, none included; repeat=True lets an option be picked again (three missiles at one target). Typed ahead with `answer=a,b,c` (`answer=none` for no pick). `default` as in choose().

### choose_number

`choose_number(prompt, lo, hi, default=...)`

*works in an action's own programs only.*  
ask the player for a whole number from `lo` to `hi`; gives it. Typed ahead with `answer=<n>`. `default` as in choose().

### choose_split

`choose_split(prompt, options, total, each_max=None, exact=True, default=...)`

*works in an action's own programs only.*  
ask the player to share the number `total` out over `options` in one form; gives {option: amount} with the options that got some. each_max: the most one option takes, a number or {option: number}; exact=False may leave some over. Typed ahead with `answer=gob1:3,gob2:2`. `default` as in choose().

### clamp

`clamp(value, lo, hi)`

*a pure helper (no match needed); usable in $().*  
value pinned into [lo, hi]. Returns lo if value &lt; lo, hi if value > hi, else value unchanged. Requires lo &lt;= hi — an inverted range is almost certainly a bug, so we raise rather than silently swap.

### clear_extra_turns

`clear_extra_turns(eid=None)`

*changes the match (not allowed in $() arguments).*  
drop the queued extra turns (of unit eid only, when given; as `!turn grant clear`). An extra turn under way isn't touched. Returns how many went.

### clip_cells

`clip_cells(cells, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the subset of an (x,y) cell list that is on the grid. Wrap a cells_in\_\* call to drop off-grid cells, e.g. clip_cells(cells_in_burst(x, y, 3)). An [x, y, map] cell is clipped to its own map and keeps its map.

### cmd

`cmd(command)`

*works in an action's own programs only.*  
run a command line (without its `!`), such as `cmd('ent move hero 2 right')`. The rule action_cmd_allowlist names the commands an action may run.

### columns

`columns(rows, headers=None, align=None)`

*a pure helper (no match needed); usable in $().*  
a table in a code block, its columns lined up, for say(), a macro or a description. Rows are lists (columns([['Bob', 12], ['Al', 3]], ['Name', 'HP'])) or dicts: then `headers` lists the keys to show, or gives each its title ({'hp': 'HP'}); without it every key is a column. `align` gives each column 'l', 'r' or 'c' ('lrc', or a list of 'left' / 'right' / 'center'); by default numbers stand right and texts left. None is an empty cell.

### container_has_tag

`container_has_tag(eid, path, filter)`

*reads the match; usable in $().*  
whether the container's tags (container_tags) match the tag filter.

### container_tags

`container_tags(eid, path)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the tags of the var container at `path` on the unit (an item): its own `tags`, then the `inner_tags` of the containers above it (the vars root included), nearest first, minus what an `exclude_inherited_tags` cuts. Loopable.

### containers_with_tag

`containers_with_tag(eid, filter, root=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the dotted paths of the unit's var containers (under `root`, else every one) whose tags match the filter, in the order the vars hold them (an inventory's `metal` items). Action dicts, `formulas` dicts and `__` keys are left out. Loopable.

### coord_map

`coord_map(c)`

*a pure helper (no match needed); usable in $().*  
the map a coordinate names — the third element of an [x, y, map] triple, a location target's map — or None for a plain [x, y] (a cell on the formula's own map).

### coord_x

`coord_x(c)`

*a pure helper (no match needed); usable in $().*  
the x component of a coordinate (an (x, y) pair, an [x, y, map] triple or a Coord). Raises on None / a non-coordinate (check `c == None` first when a function may return 'no coordinate').

### coord_y

`coord_y(c)`

*a pure helper (no match needed); usable in $().*  
the y component of a coordinate (an (x, y) pair, an [x, y, map] triple or a Coord). Raises on None / a non-coordinate.

### corner_blocked

`corner_blocked(a, b, field=None, units=False)`

*reads the match; usable in $().*  
how many of the four lines from the best corner of a's space to the corners of the best square of b are blocked, 0 to 4 (the 5e cover rule: 0 none, 1-2 half, 3 three-quarters, 4 total). a and b are units (their whole bodies) or cells [x, y]. A line is blocked by an opaque cell it crosses; one it runs along or past follows los_corner_mode. field= also blocks on cells whose tile data holds that path truthy; units=True on cells another unit stands in. The two bodies never block.

### corner_lines

`corner_lines(a, b)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the 16 segments from each corner of cell a to each corner of cell b, as [[x1, y1], [x2, y2]] pairs (a and b cells [x, y] or one-cell units); a body larger than one cell is refused: corner_blocked judges those.

### corpse_at

`corpse_at(eid)`

*reads the match; usable in $().*  
the (x, y) tile coordinates of the corpse with id `eid` ([x, y, map] when it lies on a map other than the formula's own). Authoritative source (tile location, never the embedded snapshot). Raises if no such corpse.

### corpse_cell

`corpse_cell(eid)`

*reads the match; usable in $().*  
the cell the corpse of `eid` lies on (its body's top-left cell; [x, y, map] when it lies on a map other than the formula's own), or None when there is no such corpse: corpse_at without the error, for a range check before a loot.

### corpse_has

`corpse_has(eid, path)`

*reads the match; usable in $().*  
True iff the dotted vars path resolves on the corpse's stored snapshot. False on a missing corpse / missing path / nesting into a scalar (no raise).

### corpse_move

`corpse_move(eid, x, y, map=None) / corpse_move(eid, coord)`

*changes the match (not allowed in $() arguments).*  
drag the corpse of `eid` so its body's top-left cell is (x, y) (#329), on map= (or a coordinate's map) else the map it lies on. The whole body must be on the map and off void cells; units and other corpses don't stop it, and no tile or zone hook fires for it. Riders sitting on a wreck go along (mount_on_wreck). Returns the cell ([x, y, map] on a map other than the formula's).

### corpse_status_get

`corpse_status_get(eid, name, path[, default])`

*reads the match; usable in $().*  
read a dotted field of a status the dead entity carried (the corpse analog of status_get). Raises on a missing corpse / status / path UNLESS a `default` is supplied (mirrors corpse_var).

### corpse_status_has

`corpse_status_has(eid, name)`

*reads the match; usable in $().*  
True iff the corpse's frozen snapshot carried status `name`. False on a missing corpse (no raise) — the corpse analog of status_has.

### corpse_status_names

`corpse_status_names(eid)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the status names the dead entity carried (loopable). Empty list on a missing corpse.

### corpse_tags

`corpse_tags(id)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the tags of the corpse with that id: what its stored unit carried (own, granted by its statuses, containers and team) plus `corpse`; [] when there is no such corpse.

### corpse_var

`corpse_var(eid, path[, default])`

*reads the match; usable in $().*  
read the dead entity's stored var at a dotted path (the corpse-snapshot equivalent of var_get). Raises if the corpse or the path is missing, UNLESS a `default` is supplied, in which case the default is returned.

### corpse_var_del

`corpse_var_del(eid, path)`

*changes the match (not allowed in $() arguments).*  
delete a var from the corpse of `eid` (#268); False when it wasn't there. A vital var can't be deleted.

### corpse_var_set

`corpse_var_set(eid, path, value)`

*changes the match (not allowed in $() arguments).*  
write a var on the corpse of `eid` (#268), returning the value it replaced (None when new). A corpse is a snapshot: the store checks apply (whole-number vitals, text team, checked tags, no reserved or engine-derived var, a footprint still on the map), and no clamps, var hooks or death check run.

### corpses_within

`corpses_within(x, y, n, mode='square_radius_distance', map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the ids of the corpses on the formula's map (or map=) whose body comes within distance n of the cell (x, y), nearest first (ties by id): a corpse target range-checked, the bones a necromancer reaches. Loopable.

### count

`count(list, value)`

*a pure helper (no match needed); usable in $().*  
how many items equal `value`.

### count_use

`count_use(on=True)`

*changes the match (not allowed in $() arguments).*  
whether the use of the action running now goes into the action log (actions_used). Only inside an action's own programs (prepare, cost, body); it touches the log alone: the action's cooldown and anything its data counts stay as they are. count_use(False) keeps a free use out; count_use(True) records one that reactions cancelled although it was refunded. The last call wins; a failed action records nothing whatever it said. No effect in a reaction's halves (reactions_used counts reactions). Returns `on`.

### create_zone

`create_zone(name, map=None)`

*changes the match (not allowed in $() arguments).*  
make an empty zone on the map `map=` names, else the formula's map. Returns True if created, False if it already existed.

### current_id

`current_id()`

*reads the match; usable in $().*  
the id of the unit whose turn it is (refused under turn_mode team while a side acts: side_units()).

### current_team

`current_team()`

*reads the match; usable in $().*  
under turn_mode team, the team whose side's turn is under way (None for a teamless unit's side, between sides and outside team mode). The `side_team` binding reads the same.

### damage_forecast

`damage_forecast(target, damage, ...)`

*changes the match (not allowed in $() arguments).*  
what deal_damage would do, changing nothing (the steps run, then the match is put back): {'damage_raw': {pool: n}, 'damage_taken': {pool: n}}, raw after the attacker's steps, taken after the defender's.

### damage_part

`damage_part(part, amount, tags=None, packet_tags=None, attacker=..., source=..., quiet=False, message=None)`

*changes the match (not allowed in $() arguments).*  
a damage packet on a body part (as deal_damage on it): the part's steps and writes (its hp stops at 0), then its share to the parent (the part_damage_to_main_percent_default rule, the part's damage_to_main_percent / to_main_cap vars, sent per part_damage_share_mode), then, at 0 hp, its destruction (its on_death; a `vital` part kills the parent); `quiet` / `message` as deal_damage, for the part's own line (its share prints the rule's line). Returns the hp damage the share took off the parent. A raw entity[part].hp write does not spill to main.

### damage_spread

`damage_spread(target, total, mode=None, fragments=None, origin_x=None, origin_y=None, radius=None, tags=None, packet_tags=None, attacker=..., source=..., quiet=False, message=None)`

*changes the match (not allowed in $() arguments).*  
distribute `total` area damage across the target's body parts, returning the hp damage that reached the parent. The total is DIVIDED among parts (each a damage packet on the part, as damage_part), never full to each. Modes (default aoe_default_mode): weighted / uniform / fragment / main_only — see the aoe\_\* rules and per-part aoe_weight var. With origin_x/origin_y + radius, only parts with a cell within radius (Chebyshev) of the origin are hit — a blast that doesn't reach the whole body (located + footprint-region parts; a glued part is as near as its body). No (eligible) parts -> full total to main; a blast that reaches nothing of the unit deals 0. Loop entities_in_area(...) per entity. `quiet` / `message` as deal_damage, for each part's packet.

### deal_damage

`deal_damage(target, damage, pool=None, tags=None, packet_tags=None, attacker=..., source=..., quiet=False, message=None, hold=False)`

*changes the match (not allowed in $() arguments).*  
run a damage packet through the match's damage steps (attacker steps, then defender steps) and lower each pool once. `damage` is a number (one component) or a list of {amount, pool, tags}; `pool` / `tags` fill in components without their own (pool default: the damage_default_pool rule, the hp var). `attacker` and `source` default from where it runs (an action: its unit and the action; a status tick, a tile or zone hook: that). `quiet` prints no line; `message` is this packet's line in place of the damage_message_format rule (its placeholders; "" = none), printed after the writes and before the hooks and a death, so a lethal hit reads its own line first. hold=True (#649) holds the target's death to the end of the top-level action (or of the command): a unit at 0 meanwhile still acts and can be hit, then dies with this packet's kill credit unless healed past its death condition first (an action's `deaths: end` holds every death its body causes). Returns the damage taken per pool ({'hp': 18}).

### declare_winner

`declare_winner(winner[, reason])`

*changes the match (not allowed in $() arguments).*  
record the match outcome (the composable 'win' call — invoke it from a watcher effect, an action, or an on_death passive); the reason's {fields} read as in say(). Returns the winner string.

### delete_zone

`delete_zone(name)`

*changes the match (not allowed in $() arguments).*  
remove a zone entirely. Returns True iff it existed.

### direction_to

`direction_to(x1, y1, x2, y2, allow_diagonals=True)`

*a pure helper (no match needed); usable in $().*  
name of the direction FROM (x1,y1) TO (x2,y2), snapped to the engine's cardinal (or cardinal+diagonal) direction set. With allow_diagonals=True (the default), returns one of: "up", "up_right", "right", "down_right", "down", "down_left", "left", "up_left" Each cell adjacent to (x1,y1) maps to one of these eight names, and farther cells snap to the closest of the eight by sign of dx/dy. With allow_diagonals=False, returns one of "up", "down", "left", "right". Pure diagonals are "clumsily rounded" to the dominant axis; perfect 45° ties (|dx| == |dy|) snap to the VERTICAL axis, matching the per-step facing rule for cardinal-only systems. Same-point case (x1,y1) == (x2,y2) returns "" (empty string). There's no displacement and thus no direction; callers wanting a sentinel can compare `== ""` rather than guarding with distance(). Coords may be ints or floats; the result is always one of the direction strings above (or "") regardless of input precision. Entity collisions are ignored, like distance() and angle() — this is pure geometry.

### directional_get

`directional_get(eid, base_path, from_x, from_y, default=None, sides=4, corner_arc=None, hitbox=None)`

*reads the match; usable in $().*  
compute the side of `eid` struck from (from_x, from_y) via side_hit, then read eid's var at base_path.&lt;side>. Returns `default` when that path is missing, so a partial table (only some sides defined) is fine. The one-call form of var_get(eid, base_path + '.' + side_hit(...)).

### dismount

`dismount(rider [,x,y])`

*changes the match (not allowed in $() arguments).*  
disembark a rider to (x,y) or the nearest free cell, off its vehicle or off the wreck it was kept on (mount_on_wreck). Raises if not mounted / no room. True.

### distance

`distance(a, b, mode="square_radius_distance") / distance(x1, y1, x2, y2, mode="square_radius_distance")`

*reads the match; usable in $().*  
how far apart two ends are. An end is a unit or a cell ([x, y], a location target). To a unit it is the way to its nearest cell, as entity_distance measures: 0 for overlapping bodies, 1 for adjacent ones whatever their size, none for ends on different maps. Between four numbers (`entity[a].x, entity[a].y, ...`) it is the way between those two cells. Modes: square_radius_distance Chebyshev / "king's move" distance — max(|dx|, |dy|). Diagonal counts as one step, matching how !ent move treats diagonal directions when they're enabled. Returns int. (Default — most common in tile-based RPGs for spell range etc.) manhattan_distance Taxicab — |dx| + |dy|. Diagonals cost 2 steps. Use this for systems that forbid diagonal movement entirely. Returns int. euclidean_distance Straight-line — sqrt(dx^2 + dy^2), assuming each cell is 1x1. Returns float. alternating 5-10-5 (#641): every second diagonal step costs 2, max + min // 2. Returns int. Alias "5-10-5". Short aliases: "square_radius", "manhattan", "euclidean". Without a mode, the default_distance_metric rule. Walls and units in between don't count: `find_path` is the way a unit can walk.

### drop

`drop(list, n)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
the list without its first n items (the deck after a draw); a negative n keeps only that many from the end.

### each

`each(value)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
the items of a list, or the KEYS of a dict (insertion order) — the loop source for a list held in a local or a var: `for item in each(entity[self].queue):`. A number or string is an error (use range(n) to count, len() for a string's length).

### emit

`emit(name, payload=None, target=None, zone=None, match=None)`

*changes the match (not allowed in $() arguments).*  
fire the custom event `name`, running every passive subscribed via when='event:&lt;name>'. Global handlers fire once; passing a `target` entity ALSO fires that target's team + own handlers (self = target). Then every zone holding an `event:<name>` hook (its own or its definition's, #438) fires once; `zone=` fires that zone alone. `payload` is a dict readable in handlers via event_get / event_has. Returns the number of handlers fired. Decouples cause from effect — the GM's extensible hook surface. `match` names another match of this server that links this one (a host there ran `!match link <this match>`): ITS global handlers and zones run, on their own match, with `sender_match` bound to this one's id; their lines show in its channels, and the call returns None (a bell rung in the castle is heard at the gate).

### end_turn

`end_turn(eid=None)`

*changes the match (not allowed in $() arguments).*  
the turn under way passes (as `!turn next`) once the outermost action running now and its reaction exchange have resolved; outside an action (a passive, a watcher, `!eval`), at the end of the command. A reaction window still waiting keeps the request until the command that resolves it. Nothing passes when the action fails (its rollback drops the request). An extra turn under way is the turn that passes. Ending only the acting unit's turn: `if current_id() == self: end_turn()`. Under turn_mode team, end_turn(&lt;unit>) marks that unit done for the side's turn (as `!turn done`; its typed actions are refused until the turn ends) and the side's turn goes on. Returns True.

### endswith

`endswith(text, suffix)`

*a pure helper (no match needed); usable in $().*  
True when the text ends with suffix.

### entities_at

`entities_at(x, y, map=None, tag=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
ids of every alive unit whose body covers the cell — stackable ones too (cell_entity returns only the one that blocks it) — in turn order, then in the order added. Glued body parts and riders hidden inside a vehicle are left out, as in the other spatial queries. Loopable.

### entities_in_area

`entities_in_area(x, y, n, mode, map=None, tag=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
coord-rooted version of entities_within. Returns alive entity ids whose FOOTPRINT comes within distance n of the POINT (x, y) (nearest covered cell, like entities_within measures the nearest-cell gap), sorted by (distance, id). Use when the area is centered on a tile (e.g. AOE spell impact) instead of on an entity. cover= (#647: True for the area_cover_unit rule, 'percent', 'fraction') gives [eid, share] pairs: each unit's share of the euclidean disc cells_in_burst(x, y, n, cover=...) covers (the mode is ignored), its body judged by area_cover_body or cover_body= (body, max, sum); min_cover= (that unit, or 'any') keeps the units covered at least that much. los= / caster= (#107, as cells_in_burst): a unit counts when a line of that kind from the centre reaches one of its cells inside the area.

### entities_in_cells

`entities_in_cells(cells, relation=None, of=None, tag=None, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the alive units covering any cell of a cell list (the reader for shapes built with cells_union / cells_minus / cells_intersect), each once, in the order of the first of its cells the list names. A cell [x, y, map] is on that map, [x, y] on the formula's (or map=). A large body counts if any covered cell is listed; glued parts and riders hidden in a vehicle are left out, as in the other area searches. `relation` (any / hostile / ally / same_team / attackable) is judged against `of`, default self; `tag=` keeps the units whose tags match a filter. Loopable.

### entities_in_cone

`entities_in_cone(x, y, direction, length, half_angle=None, include_origin=False, end=None, origin=None, metric=None, caster=None, map=None, tag=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
alive entity ids inside the cone (see cells_in_cone, whose options it takes), sorted by (distance from origin, id). The cone's source body (the unit standing on (x, y), or caster=) is left out unless include_origin=True. cover= / min_cover= / cover_body= (#647) as entities_in_area, over the cone's exact cell shares (cells_in_cone's cover=). los= (#107) as cells_in_cone: a unit counts when a line of that kind reaches one of its cells inside the cone.

### entities_in_line_ignorelos

`entities_in_line_ignorelos(x1, y1, x2, y2, width=None, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
alive entity ids on the geometric line from (x1,y1) to (x2,y2), INCLUDING the endpoints, ordered near->far (same line walk as has_los, but opacity is ignored — walls don't stop the count). A large entity counts if any footprint cell is on the line (listed once, at its nearest cell). width= (#314) searches the strip cells_in_line(width=) covers. For the sight-aware version that stops at terrain and skips the shooter and target, use entities_on_los.

### entities_in_line_until

`entities_in_line_until(x1, y1, x2, y2, max_targets, viewer=None, los=None, width=None, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the first `max_targets` alive entity ids the segment passes through, near->far, endpoints INCLUDED — the capped sibling of entities_in_line_ignorelos, for 'a shot that pierces up to N targets'. With a `viewer`, sight is cut at the first opaque cell (LOS-aware); without one, walls are ignored. los= (#107) cuts it at the first cell of that line kind instead. width= (#314) searches the strip cells_in_line(width=) covers, each cell judged by its own line from the start cell. A large body counts once, at its nearest cell. max_targets &lt;= 0 returns []. For armor-limited penetration (depth varies by what it hits) loop entities_in_line_ignorelos / entities_on_los with your own accumulator instead.

### entities_in_rect

`entities_in_rect(x1, y1, x2, y2, map=None, tag=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
alive entity ids inside the axis-aligned rectangle (see cells_in_rect), sorted by (x, y, id). cover= / min_cover= / cover_body= (#647) as entities_in_area: a body partly inside covers that share.

### entities_in_zone

`entities_in_zone(name, tag=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
alive entity ids standing in the zone (insertion order; loopable).

### entities_on_los

`entities_on_los(x1, y1, x2, y2, viewer=None, los=None, width=None, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
alive entity ids STRICTLY BETWEEN (x1,y1) and (x2,y2) that the viewer has line of sight to (terrain past an opaque cell is cut off), ordered near->far. The endpoints (a shooter at the start, the target at the end) are excluded — these are the bodies IN THE WAY. Compose the block rule yourself, e.g. `for e in entities_on_los(sx,sy,tx,ty): if not entity[e].tiny: fail('blocked')`. viewer is for viewer-conditional opacity. los= (#107) cuts the line by that line kind instead of sight; width= (#314) searches the strip cells_in_line(width=) covers, each cell judged by its own line from the start cell.

### entities_with_status

`entities_with_status(name)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
alive entities that carry the named status, insertion order.

### entities_with_var

`entities_with_var(path)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
alive entities for which the dotted vars path resolves. Lets a formula find every "blessed" entity without hardcoding which ones can be.

### entities_within

`entities_within(eid, n, mode='square_radius_distance', relation='', tag=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
ids of the units within distance n of the unit's body (nearest footprint cells), nearest first; relation filters any / hostile / ally / same_team / attackable. Loopable.

### entity_actions

`entity_actions(eid)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the names of every discoverable action on the entity (insertion order over the vars walk; duplicate names appear once). The for-loop companion to has_action — iterate every action the entity could use.

### entity_center

`entity_center(eid)`

*reads the match; usable in $().*  
the centre cell of the unit's body, rounded down for an even size ([x, y, map] for a unit on another map).

### entity_distance

`entity_distance(a, b, mode='square_radius_distance')`

*reads the match; usable in $().*  
the gap between two units' bodies — nearest cell to nearest cell, so 0 for overlapping bodies and 1 for adjacent ones whatever their size. Same measure as entities_within and `!dist`. Either may be a cell ([x, y], a location target), so one range check serves a unit target and a cell target: entity_distance(self, target) &lt;= source.range.

### entity_groups

`entity_groups(eid)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
names of groups containing this entity, in the order the groups were made. The reverse-index companion to group_members.

### entity_snapshot

`entity_snapshot(eid)`

*reads the match; usable in $().*  
capture an entity into a summon-ready template dict (id and position stripped). Pair with var_set / tile_set to store it, then summon / summon_from to instantiate copies.

### entity_zones

`entity_zones(eid, tag=None, definition=None, owner=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
zone names the entity currently stands in (sorted; loopable); tag= / definition= / owner= filter as in zones_at.

### eval_at

`eval_at(owner, path, default=None, **args)`

*changes the match (not allowed in $() arguments).*  
run a formula kept in data and return its value. Formulas stand in a container's `formulas` dict; the path leaves that word out: eval_at('hero', 'equipped.sword.to_hit', target='gob') runs hero.equipped.sword.formulas.to_hit. `owner` is a unit, a store (`zone:<name>`, `team:<t>`, `group:<name>`, `map:<name>`, `player:<name>`, `match`), or `source` / `this_action` in an action; 'status:burn.tick_damage' names a status the unit holds. Inside it `self` is that unit (the caller's for a store or a source), `source` the container, and each named argument its value. An entry is a text, which takes any argument, or {"params": "target, bonus=0", "body": "..."}. With default=, a missing formula gives that value.

### event_count

`event_count(type=None, since='round', unit=None, team=None, by=None, by_team=None)`

*reads the match; usable in $().*  
how many events the event log recorded (#663), narrowed as events() is. A death counts from its own on_death hooks on, so first blood is `event_count('death', 'ever') == 1` there; "an ally died this round" is `event_count('death', 'round', team=entity[self].team) > 0`, a kill streak `event_count('death', 'own_turn', by=self)`.

### event_get

`event_get(key, default=None)`

*reads the match; usable in $().*  
a value from the payload of the event currently being handled (the innermost emit). `default` (or None) outside any event / for a missing key.

### event_has

`event_has(key)`

*reads the match; usable in $().*  
True iff the current event's payload has `key`. False outside any event.

### events

`events(type=None, since='round', unit=None, team=None, by=None, by_team=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
what the event log (`!log`) recorded (#663), oldest first, as a list of dicts: type, round, turn (turns_elapsed), unit, name, team (who it happened to), by, by_name, by_team (who did it: the attacker, the giver, the killer, an action's user, a status's source), player (who typed the command) and the type's own fields: amount, source, taken, lost and surplus of a damage or healing entry, cause, x and y of a death, status, var / old / new / change, from_x .. to_y of a move, action, action_path and target, message. `type` is one event type, a list, or None for all; `since` is `own_turn` (since the latest turn of `self` began), `turn`, `round` (refused under ATB), `ever`, or a turn number. `unit`, `team`, `by` and `by_team` narrow it, each one or a list; a team is the one the unit was on at that moment, `''` for none. Damage blue dealt this turn: `sum(map_with(events('damage', 'turn', by_team='blue'), lambda e: e['amount']))`. It knows what the rules event_log_enabled, event_log_events and event_log_retention keep: a type switched off is an error, and a log that no longer reaches back that far gives a ⚠️.

### exists

`exists(eid)`

*reads the match; usable in $().*  
True while a unit of that id is in the match, alive or not (a destroyed body part still attached counts); False for an id nothing holds, or None. A corpse isn't a unit: has_corpse(eid) tests one.

### extra_turn_queue

`extra_turn_queue()`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the ids of the queued extra turns, in the order they run (a unit granted two appears twice); the extra turn under way isn't in it (`current_id()` names that one, the `extra_turn` binding tells it is one). Loopable.

### face_toward

`face_toward(eid, target) / face_toward(eid, x, y) / face_toward(eid, coord)`

*changes the match (not allowed in $() arguments).*  
turn a unit toward another unit's body centre or a cell, measured from the centre of its own body — the nearest of 8 directions, or the dominant axis when allow_diagonal_facing is off. A target at its own centre leaves the facing unchanged. Returns the (new) facing.

### facing_of

`facing_of(eid)`

*reads the match; usable in $().*  
the entity's current facing as a direction name. Bridges the facing attribute (not a var) into formulas.

### fail

`fail() / fail(message) / fail(reason, message)`

*works in an action's own programs only.*  
end the action as failed: the message is shown and everything it changed is taken back. The {name} and {formula} fields of a message written out here are filled as say() fills them (fail('{self} needs {cost} gold')). `reason` is a word of yours that on_action_failed passives read as `fail_reason`. `return fail` does the same without a message. In a body that ran after reactions, the word `refund` among the arguments takes the reactions back too.

### filter_with

`filter_with(items, f)`

*changes the match (not allowed in $() arguments); loopable (`for x in ...`).*  
the items x for which f(x) is truthy, in order; f is a `!func` name or `lambda x: ...`.

### fire_tile_hook

`fire_tile_hook(x, y, hook_name, eid=None, map=None)`

*changes the match (not allowed in $() arguments).*  
fire the named hook at (x, y) immediately, binding `self` to eid if given (otherwise to the caller's ctx.target). Returns the number of log lines emitted (the engine's convention for "did anything fire?": >0 means a hook ran, == 0 means no hook of that name was registered on the tile). Useful for chained effects ('this tile detonates and ignites its neighbors') and for tests (`!eval --as ... fire_tile_hook(3, 3, 'on_enter')`).

### first_opaque

`first_opaque(x1, y1, x2, y2, viewer=None, los=None, map=None)`

*reads the match; usable in $().*  
the first opaque cell strictly between the two points (near->far) as an (x, y) pair, or None if the line is clear of terrain. Read the result with coord_x / coord_y. The terrain a beam would strike. los= (#107) asks for the first cell of that line kind.

### fits_at

`fits_at(eid, x, y, mode='tp', map=None)`

*reads the match; usable in $().*  
whether the whole unit could stand with its top-left cell at (x, y) (of map=, else its own map): every cell of its body on the map and free of other units (its segments and riders don't count; a located part does, it stays where it stands; on another map its located parts at their offsets too, as a cross-map move carries them), and no cell blocking a move of `mode` (tp / walk / push / swap: the block\_&lt;mode> rule and the block conditions; none = occupancy only). For a location target's target_condition ("a cell where I fit"), so a teleport refuses a bad cell before any cost is paid.

### flanking

`flanking(target, a, b, mode=None)`

*reads the match; usable in $().*  
whether a and b flank the target, by the flanking_mode rule ('angle' or 'line') unless `mode` names one — see flanking_angle and flanking_line.

### flanking_angle

`flanking_angle(target, a, b, min_angle=None)`

*reads the match; usable in $().*  
whether a and b flank the target by ANGLE — seen from the centre of the target's body, the bearings to the centres of a's and b's bodies are at least min_angle degrees apart (default the flanking_min_angle rule; 180 = exactly opposite). For a multi-tile target the bearings are corrected for its shape like side_hit (the side_hit_hitbox_mode rule). Range is not checked.

### flanking_line

`flanking_line(target, a, b)`

*reads the match; usable in $().*  
whether a and b flank the target by LINE — the straight line between the centres of a's and b's bodies crosses the target's body through two OPPOSITE sides (or opposite corners), the D&amp;D rule. A line that only clips one corner, or touches a single point, doesn't flank. Range is not checked.

### flatten

`flatten(list)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
one level of nesting removed: [[1, 2], 3, [4]] gives [1, 2, 3, 4] (deeper lists stay lists).

### float

`float(x)`

*a pure helper (no match needed); usable in $().*  
a number (or numeric text) as a decimal number.

### floor

`floor(value)`

*a pure helper (no match needed); usable in $().*  
the largest whole number not above `value`.

### fmt

`fmt(template, a, b, ..., name=value, ...)`

*a pure helper (no match needed); usable in $().*  
the template with each {0}, {1}, ... replaced by the matching argument and each {name} by the keyword argument. A field may carry a short format spec ({0:.1f}, {1:>4}); in a text written out in the call it may hold a formula ({entity[self].hp}). {{ and }} write a literal brace.

### footprint_cells

`footprint_cells(eid)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
every cell the unit's body covers, anchor first (loopable; [x, y, map] cells for a unit on another map). A glued part's are those of the body it sits on.

### footprint_height

`footprint_height(eid)`

*reads the match; usable in $().*  
the unit's body height in cells (1 for a one-cell unit; a glued part's is the body's it sits on).

### footprint_width

`footprint_width(eid)`

*reads the match; usable in $().*  
the unit's body width in cells (1 for a one-cell unit; a glued part's is the body's it sits on).

### format_duration

`format_duration(n, units=None)`

*reads the match; usable in $().*  
a time of n base units as text, biggest unit first, zero parts left out: format_duration(1950) -> '1d 8h 30m'; 0 -> '0m' (the base unit); a negative time leads with '-'.

### free_cell_near

`free_cell_near(x, y, radius, eid=None, map=None)`

*reads the match; usable in $().*  
the nearest cell within `radius` (Chebyshev rings, nearest first) where a unit could stand, as a coordinate (read with coord_x / coord_y), or None. With `eid` the unit's whole body must fit there, clear of other units and not movement-blocked for it; without, any empty cell.

### free_cells_near

`free_cells_near(x, y, radius, eid=None, fit='body', map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
every cell within `radius` (Chebyshev rings, nearest first, in free_cell_near's order) where a unit could stand, as a list of coordinates. With `eid` the unit's whole body must fit there (clear of other units, not movement-blocked for it) and `fit` says how the body relates to the searched square: body (all of it inside), center (its centre cell), any (one cell) or anchor (its top-left cell); without, the empty cells. For a choose() of where a summon appears, or "is there room for three?". Charged to formula_cell_limit. Loopable.

### get

`get(container, key[, default])`

*a pure helper (no match needed); usable in $().*  
one element of a list or dict held in a local or read with var_get. `key` is a dict key, a list index (-1 = the last item), or a dotted path through nested data ('stats.hp', 'queue.0'). A missing key or an index past the end returns `default`, or is an error when no default is given (like var_get).

### give_template

`give_template(eid, path, name, args=None, add=False)`

*changes the match (not allowed in $() arguments).*  
give partial template `name` to the unit at var `path` (None = the template's default path), marked so the unit's own changes to it are recorded (`!template give`). `add=True` lays it on the container there as a layer (`!template give ... add`), which take_template takes off again. `args` is a dict of the args the template declares. A template with `on_give` runs that code for the give (from inside its own code this builds the container plainly). Returns True, or False when the code refused with fail().

### gpassive_add

`gpassive_add(id, when, formula, priority=0, target='', scope='deep', extra_turns=None, condition='', joiners=None, group_turns=None)`

*changes the match (not allowed in $() arguments).*  
a global passive, as `!gpassive add` (it fires for every unit). Refused when the match has one of that id. Returns True.

### gpassive_enable

`gpassive_enable(id, on=True)`

*changes the match (not allowed in $() arguments).*  
switch the global passive `id` (or `all`) on or off (#55). Returns how many changed.

### gpassive_remove

`gpassive_remove(id)`

*changes the match (not allowed in $() arguments).*  
remove the global passive `id`. Returns True iff there was one.

### grant_turn

`grant_turn(eid, n=1)`

*changes the match (not allowed in $() arguments).*  
give unit eid n extra turns (#224, as `!turn grant`). They run right after the turn under way ends (before the first turn, after it), queued in grant order; then play goes on where the order was, the unit's regular turn kept. Any living unit (not a glued or region part outside the turn order). Returns how many extra turns wait in the queue. Example, an action granting its target another turn: `grant_turn(target)`. Under turn_mode team the extra turn interrupts the side turn under way (at the end of the command), and `grant_turn('team:<t>')` gives team t an extra side turn. A list of units, `grant_turn(['a', 'b'])`, or `grant_turn('group:<name>')` gives them ONE extra turn they share, acting in any order (#653), split into one per team. The queue (extra_turn_queue()) names such a turn `units:a,b`.

### grid_height

`grid_height(map=None)`

*reads the match; usable in $().*  
the map's height in cells.

### grid_width

`grid_width(map=None)`

*reads the match; usable in $().*  
the map's width in cells.

### group_add

`group_add(name, eid)`

*changes the match (not allowed in $() arguments).*  
put the unit in group `name` (made if missing); True when it joined, False when it was already there.

### group_has

`group_has(name, eid)`

*reads the match; usable in $().*  
whether the unit is in group `name`.

### group_members

`group_members(name)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the ids in group `name`, in the order they joined (loopable; [] for no such group).

### group_names

`group_names()`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the names of the match's unit groups (`!ent group`), sorted. Loopable.

### group_passive_add

`group_passive_add(name, id, when, formula, priority=0, target='', scope='deep', extra_turns=None, condition='', joiners=None, group_turns=None)`

*changes the match (not allowed in $() arguments).*  
a passive on every unit of group `name` (#701), as `!ent group passive add` (self = the member). Refused when the group has one of that id. Returns True.

### group_passive_enable

`group_passive_enable(name, id, on=True)`

*changes the match (not allowed in $() arguments).*  
switch group `name`'s passive `id` (or `all`) on or off (#701). Returns how many changed.

### group_passive_remove

`group_passive_remove(name, id)`

*changes the match (not allowed in $() arguments).*  
remove the group's passive `id`. Returns True iff there was one.

### group_remove

`group_remove(name, eid)`

*changes the match (not allowed in $() arguments).*  
take the unit out of group `name`; False when it wasn't there (or no such group). The last one leaving fires the event `group_emptied` (payload `group`); the group keeps its data.

### group_size

`group_size(name)`

*reads the match; usable in $().*  
how many units group `name` holds (0 for no such group).

### group_tp

`group_tp(group, x, y, map=None, near=None) / group_tp(group, coord)`

*changes the match (not allowed in $() arguments).*  
teleport a group keeping its shape (#604, `!ent tp group:NAME`): the top-left corner of the box around its members' bodies lands on (x, y) and each member keeps its offset. All or nothing (a member landing off the map, on a unit that stays or on a tp-blocked cell refuses it, naming each); `near=` takes the nearest corner within that many cells where everyone fits. Riders and body parts follow the group-walk rules; the members must stand on one map; another map moves each body whole. Returns the cells the members landed on, as [id, x, y] (the map's name added on another map).

### has_action

`has_action(eid, name)`

*reads the match; usable in $().*  
True iff `eid` has at least one discoverable action with the given name (anywhere in its vars tree, subject to the action_container\_\* rules). The action-mode body language and passives can both use this to gate behaviour ("only fire if I can slice").

### has_corpse

`has_corpse(eid)`

*reads the match; usable in $().*  
True iff a corpse with id `eid` exists in this match. For conditional revives, "necromancer harvests bones" patterns, etc.

### has_los

`has_los(x1,y1,x2,y2,viewer=None,los=None, map=None)`

*reads the match; usable in $().*  
clear line of sight between two cells? Pass a viewer entity for viewer-conditional opacity (without one, such conditions read transparent). los= (#107: 'move', 'tag:&lt;filter>', 'when:&lt;expression>' or a line_kinds name) asks whether a line of that kind is clear instead (the viewer is the unit it reads for).

### has_los_corners

`has_los_corners(a, b, need='any')`

*reads the match; usable in $().*  
sight traced corner to corners: 'any' = at least one of the best four lines is clear, 'all' = all four are, a number n = at least n are (opaque cells only; see corner_blocked).

### has_part

`has_part(parent, name_or_id)`

*reads the match; usable in $().*  
True iff `parent` has a body part matching name_or_id. Never raises.

### has_template

`has_template(name)`

*reads the match; usable in $().*  
True when this server has a saved template of that name.

### heal

`heal(target, healing, pool=None, tags=None, packet_tags=None, healer=..., source=..., quiet=False, message=None)`

*changes the match (not allowed in $() arguments).*  
run a healing packet through the match's healing steps (giver steps, then receiver steps) and raise each pool once; as deal_damage. Returns the healing received per pool.

### healing_forecast

`healing_forecast(target, healing, ...)`

*changes the match (not allowed in $() arguments).*  
what heal would do, changing nothing: {'healing_raw': ..., 'healing_received': ...} per pool.

### highest_var

`highest_var(list, path)`

*reads the match; usable in $().*  
the id of the entity in `list` with the LARGEST numeric value at dotted var `path` — the 'biggest threat' pick. Same skip/tie-break/'' rules as lowest_var. Read-only.

### hit_location

`hit_location(target, from_x, from_y, aim=None, aim_weight=None, aim_bonus=None, mode=None, sides=4, corner_arc=None, hitbox=None)`

*reads the match; usable in $().*  
roll WHICH body part of `target` a hit coming FROM (from_x, from_y) lands on, returning the part id. Modes (default hit_location_mode rule): `weighted` uses each part's hit_weights.&lt;side> (side from side_hit — front/back/left_side/right_side); `uniform` gives equal odds. `aim` (a part name or id) biases toward that part: its weight is multiplied by aim_weight (default the hit_location_aim_weight rule) and aim_bonus (default 0) is added — so aiming raises but doesn't guarantee, and a 0-weight side stays 0 unless aim_bonus lifts it. With no parts (or no part eligible for this side) returns the target itself (the hit lands on the main body). RNG is the match RNG (replay-safe).

### home_team

`home_team(eid)`

*reads the match; usable in $().*  
the unit's own team (#344), the one it returns to when the statuses changing its team (a charm, a possession) end; its team when it holds none. A body part's is its body's, a corpse's the one it died with. None for no team.

### immune_to_action

`immune_to_action(target, tags, name=None, actor=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the statuses making `target` immune to an action with these tags (a list, or one tag) and this action name (immune_to_actions_with_tag / \_name on the target or its body root, not lifted by their \_unless formula, which sees `actor`); [] when the action reaches it. For bodies choosing their own victims: `immune_to_action(u, action_tags, action_name, self)`.

### in_bounds

`in_bounds(x, y, map=None)`

*reads the match; usable in $().*  
whether (x, y) is a cell on the map.

### in_zone

`in_zone(eid, name)`

*reads the match; usable in $().*  
True iff any cell of the unit's body is in the zone (a glued part's body is the one it sits on).

### incoming_of

`incoming_of(eid)`

*works in an action's own programs only.*  
in an action a reaction window opened for, the unit's own copy of the action's prepared values: `incoming_of(target).damage`.

### index_of

`index_of(list, value)`

*a pure helper (no match needed); usable in $().*  
the index of the first item equal to `value`, or None when there is none (-1 would read as the last item in get).

### inner_map

`inner_map(eid, role)`

*reads the match; usable in $().*  
the name of the map the unit carries as `role` (#509: `!map attach ... as=<role>`), or None. A template or prefab rebuilds a carried map as `<new id>_<role>`, so `inner_map(self, 'deck')` names the deck on every copy.

### inner_maps

`inner_maps(eid)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the names of the maps the unit carries, in map order. Loopable.

### insert_at

`insert_at(list, i, value)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
the list with `value` placed before index i (len(list) or past it = at the end; negative counts from the end).

### int

`int(x)`

*a pure helper (no match needed); usable in $().*  
a number (or numeric text) as a whole number, rounded toward zero.

### is_alive

`is_alive(eid)`

*reads the match; usable in $().*  
True when a unit of that id is in the match and alive (the alive_condition rule, else hp above 0 or indestructible); False for a dead or destroyed one, an id nothing holds, or None.

### is_attackable

`is_attackable(a, b)`

*reads the match; usable in $().*  
whether a may attack b: hostile, or on the same team while the friendlyfire rule is on; never a unit itself.

### is_dict

`is_dict(value)`

*a pure helper (no match needed); usable in $().*  
whether the value is a dict.

### is_hostile

`is_hostile(a, b)`

*reads the match; usable in $().*  
whether a and b are not on one team (a unit with no team is hostile to everyone).

### is_indestructible

`is_indestructible(eid)`

*reads the match; usable in $().*  
True when `eid` cannot die on its own — its `indestructible` var, or a body part with max_hp &lt;= 0 (a 0/0 passthrough zone). The carve-out the built-in alive rule applies; handy inside a custom alive_condition.

### is_list

`is_list(value)`

*a pure helper (no match needed); usable in $().*  
whether the value is a list (a coordinate is one).

### is_mounted

`is_mounted(eid)`

*reads the match; usable in $().*  
True iff the entity is riding a vehicle, or sits on the wreck of one (mount_on_wreck seated).

### is_number

`is_number(value)`

*a pure helper (no match needed); usable in $().*  
whether the value is a number (True and False aren't).

### is_part_of_team

`is_part_of_team(eid, team)`

*reads the match; usable in $().*  
whether the unit's team (its body's, for a part) is `team`.

### is_same_team

`is_same_team(a, b)`

*reads the match; usable in $().*  
whether a and b are on one team (False when either has none).

### is_status_immune

`is_status_immune(eid, name)`

*reads the match; usable in $().*  
True iff `eid` is immune to status `name` (an aggregated immune token matches).

### is_text

`is_text(value)`

*a pure helper (no match needed); usable in $().*  
whether the value is text.

### is_vehicle

`is_vehicle(eid)`

*reads the match; usable in $().*  
True iff the entity defines any slots.

### is_void

`is_void(x, y, map=None)`

*reads the match; usable in $().*  
whether (x, y) is a void cell of the map: in its rectangle, but no cell (`!map void`). in_bounds is False there, as off the map.

### item_add

`item_add(eid, path, amount=1, field=None)`

*changes the match (not allowed in $() arguments).*  
add `amount` to the container's amount FIELD (`field`, default the amount_field rule = 'amount'), creating it if absent. The stacking 'pick up N' helper over var_add. An item held as a plain number (`inv.seeds = 5`) is its own count. Returns the new amount.

### item_consume

`item_consume(eid, path, amount=1, field=None)`

*changes the match (not allowed in $() arguments).*  
subtract `amount` from the container's amount FIELD (`field`, default the amount_field rule = 'amount'); if the result is &lt;= 0, DELETE THE WHOLE CONTAINER at `path` (the item). An item held as a plain number (`inv.seeds = 5`) is its own count. Returns the remaining amount (0 when removed). The consumable 'use one, drop the stack when empty' boilerplate.

### items

`items(dict)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
the dict's [key, value] pairs in insertion order (loopable: `for k, v in items(d):`).

### join

`join(list, sep="")`

*a pure helper (no match needed); usable in $().*  
the items as one text, `sep` between them. Numbers and other values are written as str() would.

### keys

`keys(dict)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
a dict's keys, in insertion order (each() over a dict gives the same list).

### kill

`kill(eid)`

*changes the match (not allowed in $() arguments).*  
trigger death on `eid` unconditionally. Used for instant-kill effects, abilities that bypass hp, and 'cleanup' patterns. Pipeline: 1. Run `default_kill_function_effects` (default `entity[self].hp = 0`) on the target — so the corpse reads naturally (no 99/99hp corpses) and any GM- configured pre-death effects fire. Skipped if the rule is empty. 2. Run the death unconditionally — fires on_death, stores corpse (or deletes per death_result), removes from turn order. Bypasses the death CONDITION so kill works regardless of what the GM configured. Returns True if the entity was present and got killed, False if there was no such entity to begin with.

### last_damage

`last_damage(eid, which='taken')`

*reads the match; usable in $().*  
the last damage packet unit `eid` took (`dealt`: the last one it dealt), or None: attacker, defender, source, tags, damage_raw / damage_taken / damage_lost per pool, components, turn.

### last_healing

`last_healing(eid, which='received')`

*reads the match; usable in $().*  
the last healing packet unit `eid` received (`given`: the last one it gave), or None.

### len

`len(value)`

*a pure helper (no match needed); usable in $().*  
how many items a list or a dict holds, or how many characters a text has: `len(entities_within(self, 3, 'square_radius_distance', 'hostile'))` counts the enemies near a unit. A value without a length (a number, None) is refused.

### list_mods

`list_mods(entity, stat, tags=None, target=None, attacker=None, defender=None, other=None)`

*reads the match; usable in $().*  
the active modifier records for stat+tags (same filtering as apply_mods, before modifier_stack_groups picks), for introspection / breakdowns and a GM's own fold: each record with every field it holds (`type`, ...), op / value (a number) / priority / tags / not_tags resolved, its `source` and its `key` in its bundle (#640). Mostly useful at the command layer or via len() ('is any X modifier active?').

### list_text

`list_text(items, word='and')`

*a pure helper (no match needed); usable in $().*  
a list as English text: 'a', 'a and b', 'a, b and c' ('or' as the second argument gives 'a, b or c'); an empty list is ''.

### log

`log(message)`

*changes the match (not allowed in $() arguments).*  
append a custom entry to the match's event log (the combat log). The message is stringified, the {fields} of a text written out here filled as in say(). Always recorded when event_log_enabled (the `custom` type is not gated by the event_log_events list). Returns True if it was recorded, False if logging is disabled. View with !log; the rendered text uses the event_log_format `custom` template (default '{message}').

### lower

`lower(text)`

*a pure helper (no match needed); usable in $().*  
the text in lower case.

### lowest_var

`lowest_var(list, path)`

*reads the match; usable in $().*  
the id of the entity in `list` with the SMALLEST numeric value at dotted var `path` — the 'weakest target' pick. Feed it an enumerator: `lowest_var(entities_within(self, 5, 'hostile'), 'hp')`. Entities that are missing the var or hold a non-numeric value are skipped; ties break on the lower id so the result is deterministic; '' when nothing qualifies (test with `== ''` before using it). Read-only.

### map_carrier

`map_carrier(map=None)`

*reads the match; usable in $().*  
the id of the unit carrying the map (a name, 'view' or '@&lt;unit>'; none = the formula's map), or None for a map of its own.

### map_has_tag

`map_has_tag(map, filter)`

*reads the match; usable in $().*  
whether the map's tags match the tag filter.

### map_of

`map_of(eid)`

*reads the match; usable in $().*  
the name of the map the unit stands on (also entity[eid].map).

### map_role

`map_role(map=None)`

*reads the match; usable in $().*  
the map's role on the unit carrying it (#509), or None for a map of its own (a name, 'view' or '@&lt;unit>'; none = the formula's map).

### map_shift

`map_shift(dx, dy, map=None, fill=None, carry=None)`

*changes the match (not allowed in $() arguments).*  
scroll the map by (dx, dy) cells, as `!map shift`: its tiles, zones, corpses, voids and fog memory slide under the units (a chase, a train, a river), and what passes the edge is gone. Units keep their cells, but for the ones in `carry` (an id or a list of ids, such as units_with_tag('scenery')), which go along with their whole bodies. `fill` names a prefab stamped on the freed edge. False, with nothing moved, when a carried unit would leave the map or land on a unit that stays, or a void would slide under a unit.

### map_tags

`map_tags(map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the map's tags (the map var map_tags_var names), the formula's map when none is named. Loopable.

### map_var_del

`map_var_del(path, map=None)`

*changes the match (not allowed in $() arguments).*  
remove a map var; True iff it existed.

### map_var_get

`map_var_get(path[, default], map=None)`

*reads the match; usable in $().*  
a map var at a dotted path (the formula's map, or map=); raises on a missing path unless a default is given.

### map_var_has

`map_var_has(path, map=None)`

*reads the match; usable in $().*  
True iff the dotted path is set in the map's vars (the formula's map, or map=).

### map_var_keys

`map_var_keys(path='', map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the keys at a dotted path of the map's vars (empty = the top-level names). Loopable.

### map_var_set

`map_var_set(path, value, map=None)`

*changes the match (not allowed in $() arguments).*  
write a map var (the formula's map, or map=); a setting var (fog, borders, ...) takes what its command would store. Returns the stored value.

### map_with

`map_with(items, f)`

*changes the match (not allowed in $() arguments); loopable (`for x in ...`).*  
[f(x) for each x in items]; f is a `!func` name or `lambda x: ...`. A dict gives its keys.

### maps

`maps()`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the match's map names, in creation order. Loopable.

### maps_with_tag

`maps_with_tag(filter)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the names of the maps whose tags match the tag filter, in map order. Loopable.

### match_over

`match_over()`

*reads the match; usable in $().*  
True iff an outcome has been declared.

### match_var_del

`match_var_del(path)`

*changes the match (not allowed in $() arguments).*  
remove a match var at a dotted path. Returns True iff it existed (and was removed); False if absent.

### match_var_get

`match_var_get(path[, default])`

*reads the match; usable in $().*  
runtime-path equivalent of match.path. Raises on a missing path (same as the static root) UNLESS a default is supplied, in which case it is returned — the read-or-initialize idiom, e.g. a counter that starts at 0: `match.wins = match_var_get('wins', 0) + 1`. Mirrors var_get / corpse_var / team_get, which all take an optional default.

### match_var_has

`match_var_has(path)`

*reads the match; usable in $().*  
True iff the dotted match-vars path resolves. Missing / nested-into-scalar return False (no raise).

### match_var_keys

`match_var_keys(path="")`

*reads the match; usable in $().*  
keys at a dotted match-vars path. Empty path = top-level names. Non-dict at the path errors.

### match_var_set

`match_var_set(path, value)`

*changes the match (not allowed in $() arguments).*  
runtime-path equivalent of match.path = value. Returns the written value.

### match_winner

`match_winner()`

*reads the match; usable in $().*  
the declared winner string, or '' if the match has no outcome yet.

### max

`max(a, b, ...) or max(list)`

*a pure helper (no match needed); usable in $().*  
the largest value.

### merge

`merge(a, b, ...)`

*a pure helper (no match needed); usable in $().*  
a new dict holding a's keys, then each later dict's keys over them (a later dict wins a key; a nested dict is replaced whole). The arguments are left as they were.

### min

`min(a, b, ...) or min(list)`

*a pure helper (no match needed); usable in $().*  
the smallest value.

### mount

`mount(rider, vehicle, slot)`

*changes the match (not allowed in $() arguments).*  
board `rider` into the vehicle's slot (validated — capacity, condition, no cycle). Raises on failure. Returns whether it sits there afterwards: True, unless a mount hook unseated it, moved it or killed it.

### mount_of

`mount_of(eid)`

*reads the match; usable in $().*  
the vehicle id the entity is riding, or ''. For one sitting on a wreck, the id of the dead vehicle (a corpse: has_corpse() tells).

### move_entity

`move_entity(eid, x, y, map=None) / move_entity(eid, coord)`

*changes the match (not allowed in $() arguments).*  
teleport the entity to (x, y) with full tp() semantics (bounds + occupancy validated, tile hooks + on_entity_moved fire). A map (map=, or a coordinate's third element) other than the unit's moves its whole body there (parts, riders, segments, auras; on_entity_changed_map fires too). Returns the cell it stands on once the hooks ran (the cell asked for unless one of them moved it; also for a unit they removed), [x, y, map] after a change of maps; raises FormulaError on validation failure, so check first: in_bounds(x, y), cell_entity(x, y) == '', cell_blocked(eid, x, y, 'tp') — or ask free_cell_near for a cell that fits.

### move_step

`move_step(eid, direction)`

*changes the match (not allowed in $() arguments).*  
one-cell move toward a named direction. Returns True if the step happened, False if it was blocked (off-grid or occupied) so a formula can branch without try-equivalent patterns. Honors allow_diagonal_movement the same way !ent move does.

### nearest_cell

`nearest_cell(eid, x, y) / nearest_cell(eid, coord) / nearest_cell(eid, other)`

*reads the match; usable in $().*  
the cell of the unit's body nearest the point, or nearest any cell of the other unit's body, as [x, y] — where a big body's breath, shot or reach starts from. Nearest is the straight-line distance; a tie goes to the first cell row by row from the top-left. A glued part has the cells of the body it sits on.

### nearest_entity

`nearest_entity(eid, relation='', mode='square_radius_distance', tag=None)`

*reads the match; usable in $().*  
the id of the unit nearest to this one's body ('' when none), relation any / hostile / ally / same_team / attackable, tag= a tag filter its tags must match. The relation comes SECOND.

### next_turns

`next_turns(n=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the ids of the next n turns as the turn forecast predicts them (`!turn forecast`): the board as it stands, nobody's initiative changing. Leaves out the turn under way and turns the turn_forecast_skips rule marks as skipped; sees every unit, fog or not. n defaults to the end of the next round (before the first turn, round 1); under ATB n is required. Example: the unit acting after me -> `get(next_turns(1), 0)`.

### occupies

`occupies(eid, x, y)`

*reads the match; usable in $().*  
whether the unit's body covers the cell (a glued part's is the body it sits on).

### ordinal

`ordinal(n)`

*a pure helper (no match needed); usable in $().*  
a whole number as an English ordinal: 1st, 2nd, 3rd, 4th, 11th, 12th, 13th, 21st, 102nd.

### outer_map

`outer_map(map=None)`

*reads the match; usable in $().*  
the name of the map the map's vehicle stands on, or None for a map of its own.

### own_turns

`own_turns(eid, acted=False)`

*reads the match; usable in $().*  
how many turns the unit has begun in this match, extra turns included, under rounds and ATB alike; a turn a skips_turn status passed over counts too, and acted=True leaves those out. A cooldown in the owner's turns: the action stores `ready_at = own_turns(self) + 3` and its condition reads `own_turns(self) >= entity[self].ready_at`. A unit that leaves for good (no corpse) starts again at 0.

### parse_duration

`parse_duration(text, units=None)`

*reads the match; usable in $().*  
a time written with the time units ('8h', '1d 8h 30m', '1d8h') as a number of base units; a bare number is base units. An unknown unit is refused naming the known ones, a negative time too.

### parse_moves

`parse_moves(text)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
the steps a `!ent move` path names, one direction per step: parse_moves('2 right, up') gives ['right', 'right', 'up']. Words split on spaces and commas; a direction alone is one step, a whole number before a direction that many (any alias `!ent move` takes: `r`, `east`, `nw`, `up-left`; the result holds the full names). A sprint reads `steps = parse_moves(args.path)` and walks them with move_step; diagonals are judged by move_step. Builds at most formula_size_limit steps.

### part

`part(parent, name_or_id)`

*reads the match; usable in $().*  
the id of `parent`'s body part matching `name_or_id` — its part_name var OR its entity id (id wins on a clash). Raises if there's no such part.

### part_attach

`part_attach(part, parent)`

*changes the match (not allowed in $() arguments).*  
make the unit `part` a glued body part of `parent`, as `!part attach` (a grafted limb, a captured unit strapped on): it moves onto the parent with its own auras, riders and parts. Refused for a loop, another map, a map carrier, a snake segment or a mounted rider. Returns True.

### part_detach

`part_detach(part)`

*changes the match (not allowed in $() arguments).*  
unlink a body part, as `!part detach` (a lizard dropping its tail, a severed limb): it becomes a free unit keeping its state; a living one that sat on its body steps to the nearest free cell. Returns its cell.

### part_of

`part_of(eid)`

*reads the match; usable in $().*  
the parent entity id if `eid` is a body part, else '' (empty string). The query analog of the `parent` token — usable on any entity, no raise.

### part_remove

`part_remove(part)`

*changes the match (not allowed in $() arguments).*  
remove a body part from the match with its own parts, as `!part remove` (no corpse; killing it destroys the limb instead). Refused for a unit that isn't a body part (remove_entity removes a unit). Returns True.

### parts

`parts(eid)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the ids of every body part attached to `eid`, in order (loopable). Empty if it has none. Includes 0/0 indestructible zones (which are 'not alive').

### passive_add

`passive_add(eid, id, when, formula, priority=0, target='', scope='deep', extra_turns=None, condition='', joiners=None, group_turns=None)`

*changes the match (not allowed in $() arguments).*  
give the unit its own passive, as `!passive add` (an ability learned mid-fight). `when` is a hook or several joined by commas; `condition` an expression read before the formula (false skips the run, #461). Refused when the unit already has a passive of that id. Returns True.

### passive_enable

`passive_enable(eid, id, on=True)`

*changes the match (not allowed in $() arguments).*  
switch the unit's own passive `id` (or `all`) on or off (#55). A disabled passive stays on the unit, listed `(off)`, and fires on nothing; a silencing status's on_added hook can turn passives off and its on_removed on again. A status's or item's held passive takes `enabled` in its record instead. Returns how many changed.

### passive_get

`passive_get(owner, id, key, default=None, unit=None)`

*reads the match; usable in $().*  
the value at `key` (a dotted path) in passive `id`'s own data, else `default`. `owner` is a unit id (its own passive, else one a status or an item of it holds), `global`, `team:<team>` or `group:<name>`. With `unit`, the data the passive keeps for that unit (`this_passive_unit` when it fires there) instead.

### passive_remove

`passive_remove(eid, id)`

*changes the match (not allowed in $() arguments).*  
take the unit's own passive `id` away. Returns True iff it had one (a status's or item's held passive goes with its holder, not here).

### passive_set

`passive_set(owner, id, key, value, unit=None)`

*changes the match (not allowed in $() arguments).*  
write `value` at `key` in passive `id`'s own data (owner as passive_get; a status's passive writes into the bearer's instance, an item's into its record). With `unit`, into the data the passive keeps for that unit. Returns `value`.

### pick

`pick(list)`

*a pure helper (no match needed); usable in $().*  
one random item of a list (or key of a dict); None when it's empty — test `== None` before using the result. Honors the random_seed rule like random_int, and replays identically across a choose() replay.

### plural

`plural(n, word, plural=None)`

*a pure helper (no match needed); usable in $().*  
the count with the word in the form it takes: plural(1, 'arrow') is '1 arrow', plural(3, 'arrow') '3 arrows'; an irregular form as the third argument (plural(2, 'wolf', 'wolves')). English rules: an s, or es after s / x / z / ch / sh.

### pow

`pow(base, exp)`

*a pure helper (no match needed); usable in $().*  
base raised to exp (whole numbers stay whole), bounded like `**`.

### prefab_names

`prefab_names()`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the server's saved prefab names, sorted. Loopable.

### prefab_size

`prefab_size(name)`

*reads the match; usable in $().*  
the prefab's [width, height] (before any rotation).

### print

`print(text, ..., about=<unit>, private=False, name=value, ...)`

*changes the match (not allowed in $() arguments).*  
the same function as say() (see `!help function say`).

### pull_entity

`pull_entity(eid, x, y, n=1)`

*changes the match (not allowed in $() arguments).*  
drag `eid` up to `n` cells TOWARD the point (x, y), stopping at the first blocked cell (off-grid or occupied) or once its body covers the cell. Returns the NUMBER of cells actually moved (0..n). The point- directed twin of push_entity — the heading recomputes each step, from the side of the body nearest the point, so the path curves toward (x, y); honors allow_diagonal_movement the same way. Per-step tile hooks and the final on_stop / on_entity_moved fire as for a stepwise move. Raises FormulaError on a non-int coord/n or unknown entity.

### push_entity

`push_entity(eid, direction, n=1)`

*changes the match (not allowed in $() arguments).*  
step `eid` up to `n` cells in `direction`, stopping at the first blocked cell (off-grid or occupied). Returns the NUMBER of cells actually moved (0..n). Honors allow_diagonal_movement the same way move_step does; raises FormulaError on bad direction or unknown entity. Per-step tile hooks (on_exit/on_enter) and the final on_stop / on_entity_moved fire the same way they would for a stepwise `!ent move`, so a pushed entity walks through fire tiles cell by cell.

### random_cell

`random_cell(zone) / random_cell(x1, y1, x2, y2)`

*reads the match; usable in $().*  
a random cell of the zone or rectangle (clipped to the map) as [x, y], or None when it has no cell on the map. `map=` a map name, a list of them or 'all' picks across those maps (each eligible cell equally likely), as [x, y, map]. Uses the match RNG (random_seed, choose() replay).

### random_free_cell

`random_free_cell(zone[, eid], fit='body') / random_free_cell(x1, y1, x2, y2[, eid], fit='body')`

*reads the match; usable in $().*  
a random spot in the area where the unit could stand (its whole body on the map, clear of other units, not blocked for it — the free_cell_near test), as its anchor [x, y], or None. `fit` says how a multi-tile body must sit in the area: 'body' (every cell inside, the default), 'center' (its centre cell inside), 'any' (at least one cell inside) or 'anchor' (its top-left cell inside). Without eid, a random empty cell of the area. `map=` a map name, a list of them or 'all' picks across those maps (each spot equally likely), as [x, y, map]. Uses the match RNG.

### random_int

`random_int(lo, hi)`

*a pure helper (no match needed); usable in $().*  
inclusive on both ends, like a die roll. By default rolls are independent (unseeded global RNG). If the match sets the `random_seed` rule, the engine shadows this with a match-bound seeded RNG so a session's rolls become reproducible — see the random_seed rule docs.

### random_string

`random_string("a", "b", ...)`

*a pure helper (no match needed); usable in $().*  
uniform pick from the arguments. Each argument must be a string — passing ints by accident would return a non-string and surprise downstream string comparisons, so we surface that as a FormulaError instead. Honors the random_seed rule the same way random_int does.

### range

`range(stop) / range(start, stop) / range(start, stop, step)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
the whole numbers from start (default 0) up to but NOT including stop, counting by step (default 1; negative counts down) — Python's range, as a list. `for i in range(3):` runs the body with i = 0, 1, 2.

### raycast

`raycast(x1, y1, x2, y2, viewer=None, los=None, map=None)`

*reads the match; usable in $().*  
the IMPACT point of a beam cast from (x1,y1) toward (x2,y2) — the farthest cell with clear sight before terrain stops it, as an (x, y) pair (read with coord_x / coord_y). (x2,y2) if the line is clear; the last clear cell before the first opaque one otherwise. The companion to first_opaque (which returns the blocker); raycast returns where the beam LANDS — for placing an effect at the point of impact. los= (#107) casts a line of that kind instead.

### reactions_picked

`reactions_picked(eid, tag=None)`

*reads the match; usable in $().*  
how many reactions unit `eid` has picked for the action whose windows are open now (W25; before and after windows, refunded and dropped picks left out), `tag` a tag filter on the reactions' tags. While the action resolves, a pick being judged again counts only the picks that ran before it, so a one-per-attack limit is `reactions_picked(self, tag='limited') == 0` in each limited reaction's condition. 0 with no window open.

### reactions_picked_list

`reactions_picked_list(eid, tag=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the names of the reactions unit `eid` has picked for the action whose windows are open now, in pick order (a reaction picked twice is listed twice), filtered as reactions_picked counts them: before and after windows, refunded and dropped picks left out, `tag` a tag filter, while the action resolves only the picks that ran before. [] with no window open.

### reactions_used

`reactions_used(eid, since='own_turn', tag=None)`

*reads the match; usable in $().*  
how many reactions unit `eid` has used (#36): since the start of its own latest turn (`own_turn`, every one before its first turn), this `round`, this `turn`, the `action` resolving now (the latest one once it is over) or `ever`; `tag` (a tag filter) counts only reactions with matching tags. A refunded reaction isn't counted. The limits of a game go in a reaction's condition: `reactions_used(self, 'own_turn') < 1`.

### redirect

`redirect(old, new)`

*works in an action's own programs only.*  
in a reaction's before half, make the incoming action hit the unit `new` where it named `old`.

### relative_angle

`relative_angle(facing, abs_angle, signed=False)`

*a pure helper (no match needed); usable in $().*  
the absolute compass bearing abs_angle re-expressed in the frame of an entity facing `facing` — i.e. (abs_angle - facing) normalized. 0 = straight ahead (front), 90 = the entity's right, 180 = behind, 270 = its left. signed=False -> [0,360); True -> (-180,180]. `facing` is a named direction or compass degrees; `abs_angle` is compass degrees (get one from angle(...)).

### relative_side

`relative_side(facing, abs_angle, sides=4, corner_arc=None)`

*reads the match; usable in $().*  
bucket an ABSOLUTE compass bearing into a side of an entity facing `facing`. sides=4 -> front/back/left_side/right_side (each a 90deg face); sides=8 adds the diagonal corners front_right_side / back_right_side / back_left_side / front_left_side, each spanning corner_arc degrees (default the directional_corner_arc rule) while the cardinal faces span 90 - corner_arc.

### remove_at

`remove_at(list, i)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
the list without the item at index i (negative counts from the end); an index past either end is an error.

### remove_corpse

`remove_corpse(eid)`

*changes the match (not allowed in $() arguments).*  
take the corpse of unit `eid` off the map (it rots, burns, is carried off). Its id, and the ids of the body parts it held, are free again. Returns True, False when no such corpse lies anywhere.

### remove_entity

`remove_entity(eid)`

*changes the match (not allowed in $() arguments).*  
despawn an entity — the complement of summon. Removes it from the match, turn order, and any groups. Returns True. Use for 'minion expires after N turns', 'banish', cleanup of summoned waves. Raises if the id isn't a live entity.

### replace

`replace(text, old, new)`

*a pure helper (no match needed); usable in $().*  
the text with every `old` replaced by `new`.

### replace_form

`replace_form(eid, template, stash_path=None)`

*changes the match (not allowed in $() arguments).*  
transform eid into `template` with the form's statuses only (`!ent replace`): the unit's own go, except those whose `on_transform` is keep. Otherwise as transform(). Returns eid.

### reveal_cells

`reveal_cells(team, cells, turns=None, map=None)`

*changes the match (not allowed in $() arguments).*  
reveal a list of cells to `team` through fog, as `!reveal_fog` (a flare, a scouting skill): it sees their terrain and the units on them. `turns` makes it last that many rounds (turns under ATB), None for good. A cell [x, y, map] is on that map, [x, y] on the formula's (or map=). Returns the cells revealed (off-map ones dropped).

### reveal_clear

`reveal_clear(team, map=None)`

*changes the match (not allowed in $() arguments).*  
drop every reveal `team` has on the formula's map (or map=), as `!reveal_fog <team> clear`. Fog memory stays. Returns the reveal records dropped.

### reverse

`reverse(list)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
the items in the opposite order.

### revert

`revert(eid, stash_path)`

*changes the match (not allowed in $() arguments).*  
restore eid's statblock from the snapshot stashed at entity[eid].&lt;stash_path> by transform(). Returns eid. Raises if no stashed statblock is found there.

### revive

`revive(eid)`

*changes the match (not allowed in $() arguments).*  
bring back the corpse with id `eid`. Spawns a fresh entity from the stored snapshot at the corpse's tile coords, removes the corpse, and fires on_revive on the restored entity. Hp is restored to max_hp; per-revive customization belongs in an on_revive passive. Returns the revived entity id. Raises if no such corpse exists.

### riders

`riders(vehicle)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
ids of every entity riding the vehicle (any slot), in entity order; for a dead vehicle's id, those kept on its wreck. Loopable.

### roll

`roll(spec, label=None)`

*a pure helper (no match needed); usable in $().*  
roll dice notation and return the total. The grammar: `NdM` (N optional; M a number, `F` for Fate dice worth -1 / 0 / +1, `%` for a d100), groups and flat numbers joined by + / -, each group taking `!` (explode), `r<n>` / `r<op><n>` (reroll until it misses, several join: `r1r2`), `ro<n>` (reroll once), `kh<n>` / `kl<n>` (keep highest / lowest), `<op><n>` (count the dice meeting it: `6d10>=8` is the number of 8+, a flat modifier adds to the count) and after it `f<n>` / `f<op><n>` (each die meeting it takes one off: `6d10>=8f1`). op is one of >= > &lt;= &lt; =; a bare number means =, a negative one needs the op (`r=-1`). `label` names the roll on the action's dice line (the action_dice_line rule). Honors random_seed.

### roll_dice

`roll_dice(spec, all=False, label=None)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
roll dice as roll() does and return the dice instead of the total: the kept dice of every group, in the order they were rolled (flat modifiers left out). all=True returns every die, the ones a kh / kl keep dropped included. An exploding die is one entry, its chain's total; under success counting (`6d10>=8`) every roll of the chain is its own entry. For doubles, "count the sixes" (count) and "the highest die" (max). `label` as roll(). Honors random_seed like roll().

### roll_mean

`roll_mean(spec)`

*a pure helper (no match needed); usable in $().*  
the average total of a roll of `spec`, worked out from the dice without rolling (exploding dice: near-exact).

### roll_odds

`roll_odds(spec, op, n, percent=False)`

*a pure helper (no match needed); usable in $().*  
the chance a roll of `spec` meets `op n` (op one of >= &lt;= > &lt; = == !=), as a fraction from 0 to 1 (percent=True: 0 to 100). Works it out exactly from the dice (the same code as `!roll odds`), drawing nothing from the RNG; exploding dice give a near-exact figure. `chance(100 * roll_odds('2d6', '>=', 8))` rolls with those odds.

### roll_table

`roll_table("a:3,b:2,c") / roll_table({...})`

*reads the match; usable in $().*  
weighted random pick — returns a key with probability proportional to its weight. Replay-safe via the match RNG (honors random_seed). The discrete- choice companion to band (which buckets a number into a range).

### round

`round(x, ndigits=None)`

*a pure helper (no match needed); usable in $().*  
past the largest integer's digits it is 0.

### round_number

`round_number()`

*reads the match; usable in $().*  
the match's current round number (1-based; starts at 1, increments each time turn order wraps back to the first entity). The time primitive for cadence checks — 'every 3 rounds', 'after round 5', cooldowns measured in rounds. During an on_round_start hook it already reflects the round just begun. Example: a tile pulse that fires on multiples of N -> `if round_number() % 3 == 0: ...`.

### rule_eval

`rule_eval(name, *values, **args)`

*changes the match (not allowed in $() arguments).*  
run a custom rule of type `formula` (`!system rule new <system> <name> formula params=...`) and return its value: rule_eval('storm_damage', target='gob'), or the values in the order of the rule's params: rule_eval('storm_damage', 'gob'). `self` stays the caller's; each argument is its value inside.

### rule_get

`rule_get(name)`

*reads the match; usable in $().*  
the effective value of a rule on this match: one of the system's custom rules (`!system rule new`) or an engine rule. Returns None for unknown rules (so formulas can test `rule_get('friendlyfire')` without first checking existence).

### say

`say(text, ..., about=<unit>, private=False, name=value, ...)`

*changes the match (not allowed in $() arguments).*  
add a line to the reply of the command that set the formula off (actions, passives, ticks, tile and zone hooks, watchers, schedules). {name} / {0} fields are filled as fmt() fills them; in a text without a {0}-style field the values after it follow it, spaces between (say('hp is', entity[self].hp)), and a value may stand in the text's place (say(self, 'hits', target)); a value that is a unit's id prints its name as each channel's view sees it (a disguise's name to a view it fools), a list of ids each name. {self} is the formula's unit, and a field without an argument reads the formula's own name: a local, or what its action or hook binds ({target}, {killer}), else a unit's id ({ogre}). A field may hold a formula: say('{self} has {entity[self].hp} hp'), {match.gold}, {n \* 2}. The line is about `self` (a channel whose view can't see that unit drops it, as it drops death lines); about=&lt;unit> names another, about=None shows it to every view. private=True shows it to hosts only: in this reply when a host reads a channel without a team view, else at the next such command. A public line is also recorded in the event log (type `say`). Returns None.

### say_to

`say_to(team, text, ..., name=value, ...)`

*changes the match (not allowed in $() arguments).*  
a say() line shown only in a channel whose view is team `team`, and to a host in a channel without a team view. Fields as in say(); kept out of the event log. Returns None.

### schedule

`schedule(delay, body, name=None, every=None, times=None, args=None, clock='rounds')`

*changes the match (not allowed in $() arguments).*  
queue a MATCH-level effect: with clock 'rounds' at on_round_start `delay` rounds from now (delay>=1; delay=1 fires next round; unavailable under ATB), with clock 'turns' as a turn begins `delay` turns from now (any unit's turn, ATB too; #491). `every=n` fires it again n rounds / turns after each firing until cancelled, `times=k` stops it after k firings (#458). The body runs with NO `self` bound (a ⚠️ says so when it names self): use `current` (the unit whose turn it is), explicit ids, or `args` (a dict captured now, read as `args.<key>`, e.g. args={'unit': self} then `entity[args.unit].hp -= 1`). Returns the schedule name (generated if name is falsy); cancel via cancel_schedule(name).

### schedule_left

`schedule_left(name)`

*reads the match; usable in $().*  
how long until the schedule `name` fires: its unit's turns for a schedule_on, turns for a clock='turns' schedule, rounds for a round schedule (0 = this round's start has passed it by), or None when no schedule has that name (the earliest one, if several share it).

### schedule_on

`schedule_on(eid, delay, body, name=None, every=None, times=None, args=None)`

*changes the match (not allowed in $() arguments).*  
queue an entity-attached effect to run at eid's on_turn_start after `delay` of its turns (delay>=1; delay=1 fires its next turn). The body runs with `self`=eid. `every` / `times` / `args` as for schedule(). Auto-dropped if the entity dies/despawns before firing. Returns the schedule name.

### schedules_of

`schedules_of(eid=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the names of the pending schedules on unit `eid` (schedule_on), or with no unit the match-level ones (schedule), in queue order. Loopable.

### segment_cells

`segment_cells(x1, y1, x2, y2, touch=False, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the cells the segment between two points crosses, near to far. A point may sit on a grid line (3.5: a cell edge, both halves a corner), so corner-to-corner lines are exact. With touch=True also the cells it only runs along (an edge) or past (a corner), not at its two endpoints. Cells off the map are left out.

### select

`select(name, dead=False)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the ids of the living units the match's named selector `name` matches (`!selector def`, #151), in turn order; `dead=True` the corpses instead. A formula sees every unit (no channel view); a `within:` word on a match with several maps needs its `map:` word. Loopable.

### self_id

`self_id()`

*reads the match; usable in $().*  
the id `self` names in this formula (the passive's unit, the action's actor, ...).

### set_facing

`set_facing(eid, dir)`

*changes the match (not allowed in $() arguments).*  
turn a unit to `dir` (any direction alias, or cw/ccw to rotate one step) — same rules as `!ent face` (diagonals need allow_diagonal_facing); its glued and region parts turn with it (parts_turn_with_body), and so do its riders (riders_turn_with_mount). Returns the new facing.

### set_name

`set_name(eid, name)`

*changes the match (not allowed in $() arguments).*  
give a unit the display name `name`, as `!ent rename` does (its id stays). Returns the name.

### shape_cells

`shape_cells(text, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the cells a shape names, in the words the area commands take (#594): `rect <x1> <y1> <x2> <y2>`, `burst <x> <y> <r> [metric]`, `burst from=<eid> <r>`, `cone <x> <y> <dir> <length> [half_angle]`, `line <x1> <y1> <x2> <y2> [width=<n>]` or `cells:` words, with `los` / `los=<kind>`, `min_cover=`, `metric=`, `end=`, `origin=`; a point may be a unit's id. By row. On the formula's map, or map=. Loopable.

### shield_total

`shield_total(eid, tags=None)`

*reads the match; usable in $().*  
the total absorb available to a hit of `tags` (sum of matching pool amounts; no mutation). For display / conditions.

### shuffle

`shuffle(list)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
a new list holding the same items (a dict's keys) in random order; the argument itself is left untouched. Loopable. Honors random_seed like pick.

### side_hit

`side_hit(target, from_x, from_y, sides=4, corner_arc=None, hitbox=None)`

*reads the match; usable in $().*  
which facing-relative side of `target` something coming FROM (from_x, from_y) strikes. Reads target's facing + position, takes the bearing from the target toward the source, and buckets it (see relative_side). Source where the target faces -> 'front'; opposite -> 'back'. The basis for directional armor / weakspots. For a MULTI-TILE target the bearing is aspect-corrected by the footprint's half-extents (hitbox='box', the default per the side_hit_hitbox_mode rule) so a hit along a long flank reads as a side; hitbox='center' uses the legacy point-bearing from the center. 1×1 targets are identical under both.

### side_units

`side_units()`

*reads the match; usable in $(); loopable (`for x in ...`).*  
under turn_mode team, the units taking the side's turn under way (the unit taking an extra turn during one; [] between sides); outside team mode the unit whose turn it is. Loopable: `for u in side_units(): ...`.

### sign

`sign(value)`

*a pure helper (no match needed); usable in $().*  
-1 if negative, 0 if zero, 1 if positive. Returns an int regardless of input type so it composes cleanly with int math.

### size_at_least

`size_at_least(x, category, own=False)`

*reads the match; usable in $().*  
whether `x`'s size is in `category` or above (`size_at_least(target, 'large')`); a number compares as size >= that number.

### size_at_most

`size_at_most(x, category, own=False)`

*reads the match; usable in $().*  
whether `x`'s size is in `category` or below; a number compares as size &lt;= that number.

### size_categories

`size_categories()`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the size category names, smallest first (loopable).

### size_class

`size_class(x, own=False)`

*reads the match; usable in $().*  
the size category `x` falls in (a unit, a corpse or a number, as size_of reads it); None for a size that is None.

### size_is

`size_is(x, category, own=False)`

*reads the match; usable in $().*  
whether `x`'s size falls in `category` (a name, or a number standing for its category).

### size_of

`size_of(x, own=False)`

*reads the match; usable in $().*  
the size number of `x`: a unit's body total (its own number plus its parts' per size_total_mode; a body part answers with its creature's total), a corpse's total at death, or a number given as is. own=True gives the unit's own number (a part without one reads its body root's under size_parts_inherit, else None).

### size_range

`size_range(category)`

*reads the match; usable in $().*  
[start, next_start] of a size category: the sizes from start (inclusive) up to next_start (exclusive); None for the first category's start and the last's end.

### size_rank

`size_rank(x, own=False)`

*reads the match; usable in $().*  
the position of `x`'s size category in the scale, 0 for the first (`size_categories()` lists them); None for a size that is None.

### size_steps

`size_steps(a, b, own=False)`

*reads the match; usable in $().*  
how many categories `b`'s size sits above `a`'s (negative when below, 0 in the same one): a grapple against a target two sizes larger reads 2. None when either size is None.

### slice

`slice(list, start, end=None)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
the items from index `start` up to (not including) `end` (None = to the end); negative indexes count from the end (-1 is the last item). On text, the characters (#636).

### slot_capacity

`slot_capacity(vehicle, slot)`

*reads the match; usable in $().*  
the slot's numeric budget. A slot the vehicle doesn't have is refused.

### slot_free

`slot_free(vehicle, slot)`

*reads the match; usable in $().*  
remaining budget (capacity minus what current occupants consume). A slot the vehicle doesn't have is refused.

### slot_of

`slot_of(eid)`

*reads the match; usable in $().*  
the slot name the entity occupies, or ''.

### slot_riders

`slot_riders(vehicle, slot)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
ids of the riders in one slot. Loopable.

### sort_by

`sort_by(items, f, desc=False)`

*changes the match (not allowed in $() arguments); loopable (`for x in ...`).*  
the items ordered by f(x) (stable; desc=True for highest first); f is a `!func` name or `lambda x: ...`. The keys must all be numbers or all text.

### sorted

`sorted(list, desc=False)`

*a pure helper (no match needed); usable in $().*  
a sorted copy of a list — ascending, or descending with desc=True. The items must all be numbers or all be strings.

### split

`split(text, sep=None)`

*a pure helper (no match needed); usable in $().*  
the text cut at each `sep` into a list; with no sep, cut at runs of spaces (empty pieces dropped).

### split_units

`split_units(n, units=None)`

*reads the match; usable in $().*  
a time of n base units (the time_units rule's, or `units=`) as {unit: count}, biggest unit first: split_units(1950) -> {'d': 1, 'h': 8, 'm': 30}. Every unit is listed, zeros too; a negative time gives negative counts.

### sprite_effects_of

`sprite_effects_of(eid)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the sprite effects (#624) drawn on the unit in images, in the order they apply: each a record {effect, its fields, priority, source, ...}, from its statuses, effects var, equipped containers, team data, passives and the team_sprite_effects rule (the acting unit's mark left out). Conditions are read now. Loopable.

### sqrt

`sqrt(value)`

*a pure helper (no match needed); usable in $().*  
the square root of a number >= 0.

### stamp_prefab

`stamp_prefab(name, x, y, map=None, mode=None, rotate=0, flip=None, team=None, confirm=False, prefix=None)`

*changes the match (not allowed in $() arguments).*  
stamp the server's prefab `name` (`!prefab save`) with its top-left cell at (x, y), as `!prefab stamp` does: mode overlay / keep / replace (default the prefab_stamp_mode rule; replace deletes what lies in the rectangle and needs confirm=True), rotate 0 / 90 / 180 / 270 clockwise, flip 'h' / 'v', team= for every stamped unit, prefix= naming each stamped zone `<prefix>_<saved name>` (a name taken refuses the stamp). Returns the new top-level unit ids; refused whole when it can't be done.

### startswith

`startswith(text, prefix)`

*a pure helper (no match needed); usable in $().*  
True when the text starts with prefix.

### status_active

`status_active(eid, name)`

*reads the match; usable in $().*  
whether the unit holds status `name` and it isn't suppressed (#340: its suspended_while / suspended_by holds, so it gives nothing while status_has stays true).

### status_add

`status_add(eid, name)`

*changes the match (not allowed in $() arguments).*  
give the unit an empty status `name` (no definition, stacking or resistance: status_apply does those); False when it already has it. The status hooks fire.

### status_apply

`status_apply(eid, name, level=None, duration=None, rounding=None, source=..., stack=None)`

*changes the match (not allowed in $() arguments).*  
apply a status, honoring its definition's stack mode (else the status_default_stack rule) when already present AND the target's resistance / weakness / immunity (an immune or fully-resisted application is a silent no-op; flat and percentile resistance change the applied level, or the duration per the status's resist_affects, rounded per `rounding=`, else the definition's resist_rounding, else the status_resist_rounding rule). Seeds the definition's default data on a first application. `source` (a unit, default the unit whose action runs, None = none) records who applied it: status_source(eid, name), the default attacker of the damage its tick deals. `stack` names this application's own stack mode (refresh, add_level, extend, replace, none; on a status holding layers extend lengthens every layer, add_level raises the top / newest one, refresh and replace act on the layer at the applied level: `stack='extend'` adds turns to every layer of a buff). Returns whether it landed: False when it was refused (immune, resisted, blocked by another status or by a tag), as status_apply_block_reason explains.

### status_counter_add

`status_counter_add(eid, name, delta[, field="duration"])`

*changes the match (not allowed in $() arguments).*  
add `delta` (negative to subtract) to a status's counter field; removes the status if the result is &lt;=0. Returns the new value. A status with no duration is permanent: adding to its duration changes nothing and returns None. The universal duration/charge adjuster.

### status_counter_set

`status_counter_set(eid, name, value[, field="duration"])`

*changes the match (not allowed in $() arguments).*  
set a status's counter field; removes the status if &lt;=0. Returns the new value.

### status_del

`status_del(eid, name, path)`

*changes the match (not allowed in $() arguments).*  
delete a field of the unit's status instance (a dotted path); False when there was none. on_status_changed fires.

### status_dispel

`status_dispel(eid, token, max=0)`

*changes the match (not allowed in $() arguments).*  
remove every status on `eid` matching `token` — a status name, a `tag:<x>` token, or a CSV of either (same convention as removes/blocked_by). `max` > 0 caps how many are removed (by name order); 0 = all. Fires on_status_removed per removal. Returns the number removed. (Token-only — no 'undispellable' guard.)

### status_duration

`status_duration(eid, name)`

*reads the match; usable in $().*  
the duration left on the unit's status `name` (read through its level entries as status_get), 0 when the unit lacks it, None for a permanent status (one without a duration).

### status_force

`status_force(eid, name, level=None, duration=None, source=..., stack=None)`

*changes the match (not allowed in $() arguments).*  
like status_apply but IGNORES the target's resistance/immunity — the level/increment lands at full strength regardless (cross-status blocked_by and the part immune/redirect rules are still honored). The 'forced affliction' counterpart to status_apply; `source` as there, `stack` and the result as status_apply's.

### status_get

`status_get(eid, name, path[, default])`

*reads the match; usable in $().*  
read a field of the unit's status instance (a dotted path such as 'level' or 'duration'). A field the instance lacks is read from the definition's level entries matching its level (#259). A unit without the status, or a missing field, is an error unless `default` is given (#652); a missing unit stays an error.

### status_has

`status_has(eid, name)`

*reads the match; usable in $().*  
whether the unit has status `name`.

### status_has_path

`status_has_path(eid, name, path)`

*reads the match; usable in $().*  
whether the unit's status `name` has the field at the dotted path (False when it lacks the status).

### status_has_tag

`status_has_tag(eid, name, filter)`

*reads the match; usable in $().*  
True iff `eid` has status `name` and its definition's tags match the tag filter (a tag, a list = any of them, or an expression).

### status_held_by

`status_held_by(eid, name)`

*reads the match; usable in $().*  
what holds status `name` on `eid`: the zones granting it (by name), the tiles granting it (`tile:<map>:<x>,<y>`, #290) and the items or class granting it (`item:<path>`, W21); [] for a status the unit got otherwise or lacks. A cleanse skips the held ones with `if not status_held_by(u, s)`.

### status_layer_remove

`status_layer_remove(eid, name, i)`

*changes the match (not allowed in $() arguments).*  
remove layer `i` (0-based, negative from the end, in status_layers order) of a status; removing its last layer removes the status. Returns the layers left ([] when the status went).

### status_layer_set

`status_layer_set(eid, name, i, level=None, duration=None)`

*changes the match (not allowed in $() arguments).*  
set layer `i` (0-based, negative from the end, in status_layers order: highest level first under layered, oldest first under layered_sum) of a status: its level and / or its duration (`'permanent'` makes it permanent). A layered front is rebuilt, so a layer another dominates drops. One status change; returns the layers after it.

### status_layers

`status_layers(eid, name)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the status's layers as [level, duration] pairs: under layered stacking highest level first (burn 3 for 2 turns plus burn 1 for 5 is [[3, 2], [1, 5]]), under layered_sum oldest first (bleed 1 for 3 on turns 1 and 2, read on turn 2: [[1, 2], [1, 3]]); one pair for a status without layers, [] when the unit lacks it. A duration of None is permanent. Loopable.

### status_level

`status_level(eid, name)`

*reads the match; usable in $().*  
the level of the unit's status `name` (1 when it holds no level), 0 when the unit lacks it, so no status_has guard is needed.

### status_level_data

`status_level_data(eid, name, level=None)`

*reads the match; usable in $().*  
what status `name`'s level entries (#259, `!status level`) give the unit's instance at its level, layered (`N+` by ascending N, then the exact level); `level=` reads them at another level. The instance's own keys win over these where it holds them.

### status_names

`status_names(eid)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
names of active statuses, in insertion order. Companion to status_has; lets a formula iterate WHATEVER statuses exist (e.g. 'purge every debuff'), instead of checking hardcoded names.

### status_remove

`status_remove(eid, name)`

*changes the match (not allowed in $() arguments).*  
take status `name` off the unit; False when it didn't have it. on_status_removed fires (removed_by `removed`, or `expired` inside the status's own tick).

### status_resist_of

`status_resist_of(eid, name)`

*reads the match; usable in $().*  
the aggregated level-reduction `eid` has against status `name` (0 if none / immune).

### status_resisted

`status_resisted(eid, name, level=1, duration=None, rounding=None)`

*reads the match; usable in $().*  
what an application of status `name` at `level` (and `duration`) would land at on the unit after its resistance and weakness (#232), changing nothing: {immune, applies, level, duration}. The level / duration the status's resist_affects leaves alone come back as given.

### status_set

`status_set(eid, name, path, value)`

*changes the match (not allowed in $() arguments).*  
set a field of the unit's status instance (a dotted path; a level is held to the definition's max_level) and return what was stored. on_status_changed fires.

### status_source

`status_source(eid, name)`

*reads the match; usable in $().*  
the unit that applied status `name` on `eid` (status_apply's `source`), while it is in the match; None otherwise (no source, the unit gone, no such status).

### status_tags

`status_tags(name)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the tag list of a status DEFINITION (loopable; [] if undefined or untagged).

### status_transfer

`status_transfer(from_eid, to_eid, name)`

*changes the match (not allowed in $() arguments).*  
MOVE a status from one entity to another. It leaves the source (on_status_removed fires) and re-applies on the destination honoring the dest's stacking + resistance/immunity — a RESISTIBLE move: if the dest resists or is immune the status is consumed (gone from source, doesn't stick). Carries level + duration, and the moved instance keeps its custom fields (onto an existing instance only the stacking applies). Returns True iff it LANDED on the destination; False if the source lacked it / from==to / the dest rejected it.

### statuses_with_tag

`statuses_with_tag(eid, filter)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
names of statuses on `eid` whose definition's tags match the tag filter (loopable, sorted) — e.g. loop it to clear every 'debuff'-tagged status.

### step_add

`step_add(n)`

*changes the match (not allowed in $() arguments).*  
adds n to EACH matched component's amount (a negative n takes it off each; step_reduce takes n off them as a whole).

### step_drop

`step_drop()`

*changes the match (not allowed in $() arguments).*  
takes every matched component out of the packet.

### step_mods

`step_mods(stat)`

*changes the match (not allowed in $() arguments).*  
folds each matched component's amount through the step's unit's modifiers for `stat` (as apply_mods), with the component's tags, the packet's and its `pool:<var>` tag.

### step_move

`step_move(pool)`

*changes the match (not allowed in $() arguments).*  
sends every matched component to another pool: a var path of the target, or `@<var rule>`.

### step_new

`step_new(amount, pool=None, tags=None)`

*changes the match (not allowed in $() arguments).*  
adds a component to the packet (the default pool when none is named); the step's later helpers act on it too.

### step_reduce

`step_reduce(n)`

*changes the match (not allowed in $() arguments).*  
takes n off the matched components as a whole, in order, until n is used up (never below 0; armor once per hit); returns what it took.

### step_scale

`step_scale(factor)`

*changes the match (not allowed in $() arguments).*  
multiplies every matched component's amount by `factor` (0.5 halves the hit, 0 cancels it).

### step_total

`step_total()`

*changes the match (not allowed in $() arguments).*  
the sum of the matched components' amounts.

### str

`str(value)`

*a pure helper (no match needed); usable in $().*  
the value as text (lists and dicts too).

### strip

`strip(text)`

*a pure helper (no match needed); usable in $().*  
the text without leading and trailing spaces.

### sum

`sum(list)`

*a pure helper (no match needed); usable in $().*  
the total of a list of numbers (0 for an empty list).

### summon

`summon(template, x, y, map=None, id_prefix=None)`

*changes the match (not allowed in $() arguments).*  
instantiate a live entity from a template dict at exactly (x, y). Raises (off-grid / occupied) if the cell isn't free — use summon_near to ring-search. Returns the new entity id. id_prefix overrides the auto-derived id base (template name, else 'summon'); the engine appends a counter to keep ids unique (keyword only). map (the slot after the coordinates, as in move_entity and summon_template) places it on another map (default: the hook's map, else self's, else the only one); a cell [x, y, map] in the x slot names its map.

### summon_from

`summon_from(path, x, y, map=None, id_prefix=None)`

*changes the match (not allowed in $() arguments).*  
read a template from `self`'s vars at the dotted `path`, then summon it (strict placement). Convenience for the common case where the summoner stores its blueprint in its own vars — e.g. a boss with `minion_template` in vars calls `summon_from('minion_template', x, y)`. For templates in a tile or another entity, fetch with tile_get / var_get and use summon(...) directly.

### summon_near

`summon_near(template, x, y, radius, map=None, id_prefix=None)`

*changes the match (not allowed in $() arguments).*  
like summon, but searches outward (Chebyshev rings, nearest first) up to `radius` for the first free in-bounds cell. Raises only if no free cell is found in range. Ideal for 'spawn a minion adjacent to me' (radius 1).

### summon_template

`summon_template(name, x, y, map=None, id=None, args=None, set=None, layers=None)`

*changes the match (not allowed in $() arguments).*  
spawn the server's saved template `name` (`!template save`) at exactly (x, y), with its body parts. Its id is the template name (`guardsman`, then `guardsman2`, ...; `mk2`, then `mk2_2`), or `id` (refused when taken). `args` is a dict of the spawn args the template declares (`!template arg`); a template with on_spawn code runs it on the new unit, and a fail() there takes the spawn back. `set` overrides the template's values for this spawn ({'team': 'red', 'hp': 20, 'name': 'Orc Chief'}; `name` the display name, any other key a var path), written before the unit spawns as the template's own values are. `layers` lays partial templates on the whole unit in order (['elite', 'burning']), under what `set` writes. Returns the new id, or None when the code refused.

### summon_template_in

`summon_template_in(name, zone, count=1, fit='body', args=None, set=None, id=None, layers=None)`

*changes the match (not allowed in $() arguments).*  
spawn `count` copies of template `name` on random free spots of zone `zone` (the match's dice), on the zone's map: fit 'body' keeps each whole body inside the zone, 'anchor' only its top-left cell. All or nothing. args / set / layers / id as summon_template (id= for one copy); `{n}` in set's name is the copy's number ({'name': 'Goblin {n}'}). Returns the list of new ids, or None when on_spawn code refused.

### summon_template_near

`summon_template_near(name, x, y, radius, map=None, id=None, args=None, set=None, layers=None)`

*changes the match (not allowed in $() arguments).*  
summon_template, but at the nearest free cell within `radius` (Chebyshev rings).

### swap_entities

`swap_entities(a, b)`

*changes the match (not allowed in $() arguments).*  
atomically exchange the positions of two entities. Both must exist; swapping an entity with itself is a no-op that returns False. Bypasses the usual occupancy check (the two cells ARE occupied — by each other — but the swap is atomic). Fires on_exit on both old cells, on_enter + on_stop on both new cells, and on_entity_moved for both entities. Returns True on a real swap, False on the same-entity no-op.

### switch_slot

`switch_slot(rider, slot)`

*changes the match (not allowed in $() arguments).*  
move a mounted rider to another slot of the same vehicle (validated). Raises on failure. Returns whether it sits there afterwards, as mount() does.

### system_data

`system_data(path, default=None)`

*reads the match; usable in $().*  
the rulebook data at a dotted path of this match's system (`!system data set`), as system_data('armor.plate.slash'); a path to a group gives a dict, '' everything. Read live: an edit reaches every match at once. Formulas can't change it.

### table_roll

`table_roll(name, n=None, remove=None, add=None, best=None, worst=None, path=False)`

*reads the match; usable in $().*  
roll a NAMED table stored on the match (`!table def`). Returns the picked entry: an `@<table>` entry rolls that table, `{2d6}` in an entry's text becomes a roll of the dice. With n, a list of n results (at most roll_repeat_limit). remove= / add= change entries' weights for this roll (a dict {entry: n} or text 'none:2'); best=k / worst=k roll k times and keep the best / worst by the table's rank (`!table rank`, else the order written). path=True returns the tables an `@` entry led to, then the final text (['gems', 'ruby']; just ['gold'] for a plain entry). Replay-safe via the match RNG.

### tags_match

`tags_match(tags, filter)`

*a pure helper (no match needed); usable in $().*  
whether the tag list `tags` (or one tag) matches the tag filter: a list means any of its tags, text with `and` / `or` / `not` / parentheses is an expression (`animal and not undead`).

### take

`take(list, n)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
the first n items (a deck's top card is take(deck, 1)); a negative n leaves that many off the end. Indexes start at 0, as in get(list, 0).

### take_template

`take_template(eid, path, name)`

*changes the match (not allowed in $() arguments).*  
take layer `name` off the unit's container at var `path` (`!template take`): what the layer changed goes back, the unit's own later changes stay. True, or False when the container has no such layer.

### team_add

`team_add(team, path, delta)`

*changes the match (not allowed in $() arguments).*  
add to a numeric team value (0 if absent); returns the new value.

### team_get

`team_get(team, path, default=None)`

*reads the match; usable in $().*  
read a dotted path in a team's shared data (command points, morale, ...).

### team_has

`team_has(team, path)`

*reads the match; usable in $().*  
whether a team's shared data has a value at the dotted path.

### team_has_tag

`team_has_tag(team, filter)`

*reads the match; usable in $().*  
whether the team's own tags match the tag filter.

### team_members

`team_members(team)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
ids of the alive units on `team`, in turn order then id order; attached body parts are left out (they act through their owner). Loopable.

### team_passive_add

`team_passive_add(team, id, when, formula, priority=0, target='', scope='deep', extra_turns=None, condition='', joiners=None, group_turns=None)`

*changes the match (not allowed in $() arguments).*  
a passive on every unit of `team`, as `!team passive add` (an aura spell buffing a side). Refused when the team has one of that id. Returns True.

### team_passive_enable

`team_passive_enable(team, id, on=True)`

*changes the match (not allowed in $() arguments).*  
switch the team passive `id` (or `all`) on or off (#55). Returns how many changed.

### team_passive_remove

`team_passive_remove(team, id)`

*changes the match (not allowed in $() arguments).*  
remove the team passive `id`. Returns True iff there was one.

### team_sees_cell

`team_sees_cell(team, x, y, map=None)`

*reads the match; usable in $().*  
whether any living unit of the team sees the cell (range and line), whatever the fog toggles.

### team_sees_cell_losonly

`team_sees_cell_losonly(team, x, y, map=None)`

*reads the match; usable in $().*  
whether any living unit of the team has a clear line to the cell, whatever the range.

### team_sees_cell_rangeonly

`team_sees_cell_rangeonly(team, x, y, map=None)`

*reads the match; usable in $().*  
whether the cell is within any living team unit's fog_vision_radius, walls ignored.

### team_sees_entity

`team_sees_entity(team, eid)`

*reads the match; usable in $().*  
whether the team sees any cell of the unit's body (range and line).

### team_sees_entity_losonly

`team_sees_entity_losonly(team, eid)`

*reads the match; usable in $().*  
whether the team has a clear line to any cell of the unit's body, whatever the range.

### team_sees_entity_rangeonly

`team_sees_entity_rangeonly(team, eid)`

*reads the match; usable in $().*  
whether any cell of the unit's body is within a team unit's fog_vision_radius, walls ignored.

### team_set

`team_set(team, path, value)`

*changes the match (not allowed in $() arguments).*  
set a team's shared value.

### team_tags

`team_tags(team)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the team's own tags (`tags` in its team data; `grants_unit_tags` there is what its members carry). Loopable.

### teams

`teams()`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the teams in play: those of living units (a body part counts as its body's team), in the order they first act, then teams known only from corpses or team data, by name. For "each team" loops and scoring. Loopable.

### template_data

`template_data(name, path="")`

*reads the match; usable in $().*  
the server's saved template `name` with every partial reference resolved, or the value at `path` in it (a partial's paths start inside its data; an entity template's at its top: `vars.hp`). A copy: read-only.

### template_layers

`template_layers(eid, path="")`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the partials laid on the container at `path` ('' = the unit's vars) as layers, in the order added; [] without any. The one it is built from is template_of's.

### template_names

`template_names()`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the server's saved template names, sorted. Loopable.

### template_of

`template_of(eid, path="")`

*reads the match; usable in $().*  
the name of the partial template the container at `path` ('' = the unit's vars) is built from, or None (its layers: template_layers).

### tile_clear

`tile_clear(x, y, map=None)`

*changes the match (not allowed in $() arguments).*  
remove a cell's tile data; False when it had none.

### tile_del

`tile_del(x, y, path, map=None)`

*changes the match (not allowed in $() arguments).*  
delete a field of a cell's tile data (a dotted path); False when there was none.

### tile_face

`tile_face(x, y, dir, map=None)`

*changes the match (not allowed in $() arguments).*  
turn the tile at (x, y) to a direction, or one step with 'cw' / 'ccw' (diagonals need allow_diagonal_facing); returns its new facing.

### tile_facing

`tile_facing(x, y, map=None)`

*reads the match; usable in $().*  
the facing of the tile at (x, y): its `facing` data (copied from its template when placed), else 'up'.

### tile_get

`tile_get(x, y, path[, default], map=None)`

*reads the match; usable in $().*  
read a field of a cell's tile data (a dotted path; the tile's template fills fields it lacks); a missing field is an error unless `default` is given (#652), which a field the reader may not read answers too. A cell off the map stays an error.

### tile_has

`tile_has(x, y, path, map=None)`

*reads the match; usable in $().*  
whether a cell's tile data (or its template) has the field at the dotted path.

### tile_has_tag

`tile_has_tag(x, y, filter, map=None)`

*reads the match; usable in $().*  
True iff the tile's tags (its template's and its own `tags` data) match the tag filter.

### tile_keys

`tile_keys(x, y, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the top-level fields of a cell's tile data, those of the map's default ground under it included (what tile_has finds); an empty list for a cell without data or off the map.

### tile_place

`tile_place(template, x, y, data=None, map=None)`

*changes the match (not allowed in $() arguments).*  
place tile template `template` (`!tile def`) at the cell, as `!tile place` does: the cell's tile data is replaced and the fields of the `data` dict override the template's. Returns True.

### tile_set

`tile_set(x, y, path, value, map=None)`

*changes the match (not allowed in $() arguments).*  
set a field of a cell's tile data (a dotted path) and return the value.

### tile_tags

`tile_tags(x, y, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the tile's tags, its template's then its own `tags` data (loopable).

### tile_template_of

`tile_template_of(x, y, map=None)`

*reads the match; usable in $().*  
the name of the tile template the cell reads: the one it was placed from (`!tile place`, tile_place), else the map's default ground (`!map ground`), or None.

### tiles_with_tag

`tiles_with_tag(filter, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the cells whose tile's tags match the tag filter, as [x, y] (sorted by row; loopable). The bare cells of a map's default ground (`!map ground`) carry its template's tags.

### transfer_entity

`transfer_entity(eid, match, x=None, y=None, map=None)`

*changes the match (not allowed in $() arguments).*  
move the unit, with its whole body (parts, segments), into another match of this server — a portal, a gate to another table. The destination must accept units from this match (a host of it ran `!match link <this match>`). It lands at (x, y) (default: its current cell; a coordinate works as x) on the destination's map `map` (needed when it has several). Returns its id there (a colliding id gets a suffix), or None when it died leaving. Each match takes its own undo step: undoing either side changes only that match.

### transform

`transform(eid, template, stash_path=None)`

*changes the match (not allowed in $() arguments).*  
swap eid's statblock (name/vars/passives/clamps/parts) for `template` (a server template's name, or a statblock dict), KEEPING its id/position/facing/team/turn-order slot and its statuses beside the form's (`!ent transform`; replace_form keeps only the form's). HP carries per the transform_hp_mode rule. If `stash_path` is given, the pre-transform statblock is stored at entity[eid].&lt;stash_path> so revert(eid, stash_path) can restore it (stash paths are ordinary vars, so transforms stack). Returns eid.

### turn_index

`turn_index()`

*reads the match; usable in $().*  
the 0-based position of the acting entity within the current round's turn order (match.active_index). Companion to round_number for finer-grained timing — e.g. 'only on the first turn of the round' is `turn_index() == 0`. Returns 0 when turn order is empty.

### turn_reset

`turn_reset(quiet=False)`

*changes the match (not allowed in $() arguments).*  
end the battle's turns, as `!turn reset` (#632): the turn under way ends (its turn-end effects unless quiet=True), who acted this round, queued extra turns, the side state and an end_turn() request are cleared, and the match idles (no turn current, every unit may act) until the next `!turn next` opens a new round; the round number keeps counting. Fires the `turns_reset` event. Refused while a reaction window is open. Returns True.

### turn_start_cell

`turn_start_cell(eid)`

*reads the match; usable in $().*  
the cell [x, y] unit `eid` stood on as its own latest turn began (#397; before its first turn: where it came onto the board), [x, y, map] when it is on another map now, None when that map is gone. A body part reads its body's. The straight way it came: `distance(turn_start_cell(self), self)`, 0 when it ends where it began.

### turns_elapsed

`turns_elapsed()`

*reads the match; usable in $().*  
how many TURN boundaries have occurred in this match, counting from 0. Unlike round_number() this works in BOTH turn models and is the only clock that advances under ATB (where rounds are disabled and round_number is frozen), so it's what turn-based durations and cadence should key on there. Monotonic within a timeline; a history restore rolls it back with the rest of the state. Example: a cooldown that is ready again after 3 turns -> `turns_elapsed() - entity[self].used_at >= 3`.

### unique

`unique(list)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
the list without repeats, keeping each item's first position. Items compare with ==, so 1 and 1.0 count as one; equal lists and dicts are repeats too.

### unit_done

`unit_done(eid)`

*reads the match; usable in $().*  
under turn_mode team, whether the unit is done for the side's turn: marked done (`!turn done`, end_turn(eid)) or meeting unit_done_condition (its `__done_condition`).

### unit_has_tag

`unit_has_tag(eid, filter)`

*reads the match; usable in $().*  
whether the unit's tags match the tag filter (a tag, a list = any of them, or an expression such as `animal and not undead`).

### unit_tags

`unit_tags(eid)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the unit's tags: its own (the tags var), those its statuses, equipped containers (unit_tag_sources) and team grant (`grants_unit_tags`), a body part's root's, then the engine tags (part, segment, rider, vehicle, map_carrier). Loopable.

### units_with_tag

`units_with_tag(filter, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
ids of the alive units (body parts included) whose tags match the filter, in the order added; map= keeps one map's. Loopable.

### upper

`upper(text)`

*a pure helper (no match needed); usable in $().*  
the text in upper case.

### usable_actions

`usable_actions(eid, tag=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the names of the actions the unit could start now, judged without a target (its condition, cooldown, the own-turn check, forbidding statuses, actor tag filters, a done mark); `tag` a tag filter. A done condition "nothing left but free actions": `len(usable_actions(self, tag='not free')) == 0`. Loopable.

### use_action

`use_action(eid, name, target=None, args=None)`

*changes the match (not allowed in $() arguments).*  
invoke an action on `eid` from inside another formula or action body. `name` is a bare name, or the action's full vars path when two containers share the name. Returns True on a clean successful run, False if the action cleanly fail()ed or was cancelled, None when it waits on a reaction window (a formula outside any action: a passive, a watcher, a hook). Inside an action it is a react point: the action's windows open and the step runs again once they close. Unexpected errors propagate as FormulaError. Counts toward the action_recursion_limit.

### values

`values(dict)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
a dict's values, in the same order as keys().

### var_add

`var_add(eid, path, delta)`

*changes the match (not allowed in $() arguments).*  
create-or-increment a NUMERIC var at a dotted path — sets it to `delta` if absent, else adds `delta` to the current value, var hooks included. Returns the new value. The entity twin of team_add; the clean 'stack +N' / counter primitive (no var_has boilerplate). `eid` may be a corpse or a store (#436, as var_move).

### var_clear

`var_clear(eid, path="")`

*changes the match (not allowed in $() arguments).*  
drop the contents at `path`. If `path` resolves to a dict, removes each immediate child (subtree removal — grandchildren fire on_var_removed too). The container itself is left in place as an empty dict, so `var_has(eid, path)` still returns True afterwards — the inventory still exists, it's just empty. If `path` is a leaf scalar, the var itself is removed (return 1). Missing path is a no-op (return 0). Empty path = clear ALL top-level vars, which the engine refuses on vital paths (initiative / team_var / hp_var); those are skipped and not counted as removed, as are the vars that hold a body together (a part's place, a snake's links). `eid` may be a corpse or a store (#436, as var_move); a team's or map's clamps stay.

### var_copy

`var_copy(src_eid, src_path, dest_eid, dest_path)`

*changes the match (not allowed in $() arguments).*  
write a DEEP COPY of a var (or a whole subtree) to another entity/path and keep the source — var_move without the delete (grant a copy of an item, seed a stat block from a template). Returns True iff the source existed; False (no-op) when it's absent. Either end may be a corpse (#268) or a store (#436, as var_move).

### var_count

`var_count(eid, path="")`

*reads the match; usable in $().*  
number of immediate children at the dotted vars path. Empty path = number of top-level vars. Missing path or non-dict at path returns 0 (the read-side functions are tolerant — they answer "how many" not "is the shape valid").

### var_del

`var_del(eid, path)`

*changes the match (not allowed in $() arguments).*  
runtime-path equivalent of removing a var, on_var_removed hooks included. Returns True iff the path existed (and was removed); False if absent (no error, no hook). Vital vars (hp, max_hp, initiative) can't be removed. `eid` may be a corpse or a store, as in var_set.

### var_get

`var_get(eid, path[, default])`

*reads the match; usable in $().*  
runtime-path equivalent of entity[eid].path. Raises on a missing path UNLESS a `default` is supplied, in which case it's returned instead (mirrors corpse_var, so `var_get('hero','alarms',0)+1` works — the obvious create-or-read idiom without a var_has guard). `eid` may be a corpse or a store (`team:<t>`, `group:<name>`, `zone:<name>`, `map:<name>`, `player:<name>`, `match`).

### var_has

`var_has(eid, path)`

*reads the match; usable in $().*  
True iff the dotted vars path resolves on this entity. Off-grid / nested-into-scalar / missing all return False (no raise). `eid` may be a corpse or a store (`team:<t>`, `group:<name>`, `zone:<name>`, `map:<name>`, `player:<name>`, `match`).

### var_has_key

`var_has_key(eid, path, key)`

*reads the match; usable in $().*  
True iff the value at `path` is a dict that contains `key`. Tolerant — returns False if `path` is missing or resolves to a non-dict, never raises on shape (so a passive can guard `if var_has_key(self, 'inventory', 'sword'): ...` without first checking that inventory exists). The companion to `var_has(eid, path)`: that one asks "does this path resolve at all", this one asks "is this path a dict with this specific child key".

### var_keys

`var_keys(eid, path="")`

*reads the match; usable in $(); loopable (`for x in ...`).*  
keys at a dotted vars path. Empty path = top-level var names. Non-dict at the path errors (you can't list keys of a scalar). Returns insertion order — formulas iterating this get a stable order. Engine keys (`__template`, `__follows`, any `__name`) are left out, so a loop over an inventory sees only its items. `eid` may be a corpse or a store (#436: `team:<t>`, `group:<name>`, `zone:<name>`, `map:<name>`, `player:<name>`, `match`).

### var_max_key

`var_max_key(eid, path="")`

*reads the match; usable in $().*  
the immediate-child key whose numeric value is largest. None if path missing, non-dict, or no numeric children. Ties break to insertion order.

### var_min_key

`var_min_key(eid, path="")`

*reads the match; usable in $().*  
the immediate-child key whose numeric value is smallest. None if path missing, non-dict, or no numeric children. Ties break to insertion order.

### var_move

`var_move(src_eid, src_path, dest_eid, dest_path)`

*changes the match (not allowed in $() arguments).*  
MOVE a var (or a whole var subtree) from one entity/path to another — reads src_path, writes a DEEP COPY to dest_path on the destination, then deletes src_path. Returns True iff the source existed (and was moved); False if absent (no-op). The loot / give / drop primitive. Either end may be a corpse (#268): looting a body, or planting something on one (a corpse write runs no hooks), or a store (#436): `team:<t>` (team data), `group:<name>`, `zone:<name>` (a chest's loot), `map:<name>`, `player:<name>` or `match`; a store end fires no var hooks, the unit end its own.

### var_pick_random

`var_pick_random(eid, path="")`

*reads the match; usable in $().*  
a randomly-chosen immediate- child key. None if path missing / non-dict / empty. Honors the random_seed rule the same way random_int does — when a seed is set, picks come from the match-bound seeded RNG so a session is reproducible.

### var_set

`var_set(eid, path, value)`

*changes the match (not allowed in $() arguments).*  
runtime-path equivalent of entity[eid].path = value, var hooks included — the same as the static-path form, just with a computed path. Returns the written value. `eid` may be a corpse or a store (`group:sq`, `team:red`, `zone:<name>`, `map:<name>`, `player:<name>`, `match`), whose writes fire no var hooks.

### var_share

`var_share(path, ids)`

*changes the match (not allowed in $() arguments).*  
the units `ids` hold the var `path` (a list: several vars) as one from now on (`!ent share`): a change on any of them is a change on all, held to the tightest of their clamps. It starts at the value of the first unit listed that has one; a unit already sharing it brings its sharers along. Returns the ids of everyone sharing it.

### var_sharers

`var_sharers(eid, path)`

*reads the match; usable in $().*  
the ids of the other units holding the var `path` as one with this unit (var_share), [] for none.

### var_sum

`var_sum(eid, path="")`

*reads the match; usable in $().*  
sum of the immediate-child numeric values at the dotted vars path. Non-numeric children (dicts, strings, bools, None) are skipped silently — the GM hasn't committed to all children being numbers, and skipping is the useful behavior for mixed-shape containers. Missing path or non-dict at path returns 0. Result is int if every contri- buting value was int, otherwise float (Python's natural sum() promotion).

### var_sum_field

`var_sum_field(eid, path, field)`

*reads the match; usable in $().*  
sum a named sub-FIELD across the immediate children of a container var — e.g. var_sum_field(hero, "inventory", "weight") totals each item's .weight. Non-dict children, or children lacking a numeric `field`, are skipped. Read-only (the companion to var_sum, which only sums a path's direct numeric children — not a nested field).

### var_unshare

`var_unshare(path, ids)`

*changes the match (not allowed in $() arguments).*  
the units `ids` stop sharing the var `path` (a list: several vars; "all": every var), each keeping the value it holds. Returns how many shares were left.

### visible_entities

`visible_entities(eid, relation='', tag=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
ids of the units this unit sees right now — some cell of their body within its vision radius with a clear line from its body (range + LOS, like can_see, fog toggles ignored) — leaving out units the stealth rule (entity_visibility_condition, with the unit's team as pov_team) hides from its team. `relation` filters like entities_within (any / hostile / ally / same_team / attackable). Nearest first, then by id. Loopable.

### void_add

`void_add(x, y, confirm=False, map=None)`

*changes the match (not allowed in $() arguments).*  
make (x, y) a void cell, as `!map void add` (a collapsing floor). A unit standing there follows map_void_occupied_mode (refuse: an error; kill: it dies); tile data, corpses or zone cells there, or a kill, need confirm=True. Returns True when the cell changed.

### void_cells

`void_cells(map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the map's void cells as [x, y], by row then column. Loopable.

### void_remove

`void_remove(x, y, map=None)`

*changes the match (not allowed in $() arguments).*  
make void cell (x, y) an ordinary empty cell again. Returns True when the cell changed.

### watch_add

`watch_add(name, condition, effect='', once=False, each=False, tag=None, once_each=False)`

*changes the match (not allowed in $() arguments).*  
add or replace the match watcher `name`, as `!watch add` does: armed from now (a condition holding already fires the next time it turns true); `each` reads it per living unit with self = that unit. Returns whether the condition holds now (for any unit, with `each`).

### watch_exists

`watch_exists(name)`

*reads the match; usable in $().*  
whether the match has a watcher `name` (`!watch add`, a system's, watch_add); not the ones units hold (watchers_of).

### watch_remove

`watch_remove(name)`

*changes the match (not allowed in $() arguments).*  
remove the match watcher `name`. Returns True iff there was one.

### watcher_enable

`watcher_enable(name, on=True)`

*changes the match (not allowed in $() arguments).*  
switch the match watcher `name` off (kept, not read) or on (#55; armed again from its condition's value now, so one already true fires only after it turns false and true again). A held watcher takes `enabled` in its record. Returns whether it changed.

### watchers_of

`watchers_of(eid)`

*reads the match; usable in $().*  
the watchers the unit holds (#149), one dict each: name, source (`unit`, the item's path, `status:<s>`, `team:<t>`), once, and state (`armed`, `true`, `spent`, `new` before its first reading, or `broken` with the reason).

### with_key

`with_key(dict, key, value)`

*a pure helper (no match needed); usable in $().*  
a new dict with `key` set to `value` (one key, no dotted path: use var writes for nested stores). The dict passed in is left as it was.

### without_key

`without_key(dict, key)`

*a pure helper (no match needed); usable in $().*  
a new dict without `key` (the same keys when it had none). The dict passed in is left as it was.

### zip

`zip(a, b)`

*a pure helper (no match needed); usable in $(); loopable (`for x in ...`).*  
pairs [a[0], b[0]], [a[1], b[1]], ... up to the shorter list (names with their scores, units with their targets).

### zone_add_cell

`zone_add_cell(name, x, y, map=None)`

*changes the match (not allowed in $() arguments).*  
add a cell (creating the zone if needed, on the map `map=` names, else the formula's). Returns True iff newly added. Off-grid raises.

### zone_anchor

`zone_anchor(name, eid, radius=0, metric="square_radius", los=None, shape=None, arc=None, toward=None)`

*changes the match (not allowed in $() arguments).*  
bind a zone to an entity as an AURA and stamp its cells now (a footprint-aware disc of `radius` around `eid`). The cells re-stamp whenever the anchor moves. radius 0 = exactly the anchor's footprint. Returns the cell count. The 'burning aura' / 'commander's banner' primitive. shape 'cone' (#446): a cone from the unit's body toward `toward` ('front' default, 'back', 'left', 'right' of its facing), `arc` degrees wide (default 90), reaching `radius` with a round end; it turns as the unit turns. los (#479) keep only the cells a line of that kind reaches from the unit's body: true / 'sight', 'move', 'tag:&lt;filter>', 'when:&lt;expression>' or a line_kinds name; redrawn when the unit moves or turns and after each command that changed the match.

### zone_anchor_of

`zone_anchor_of(name)`

*reads the match; usable in $().*  
the entity id a zone is anchored to, or '' if it isn't an aura (or doesn't exist).

### zone_can_move

`zone_can_move(name, dx, dy)`

*reads the match; usable in $().*  
whether zone_move(name, dx, dy) would move the zone (every cell it would newly cover on the map, no void, not blocked); moves nothing.

### zone_cells

`zone_cells(name)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the zone's cells as [x,y] pairs (sorted; loop with `for (cx,cy) in zone_cells(name)`).

### zone_def_of

`zone_def_of(zone)`

*reads the match; usable in $().*  
the name of the zone definition the zone is of (`!zone new ... def=`, zone_spawn), or None.

### zone_del

`zone_del(name, path)`

*changes the match (not allowed in $() arguments).*  
remove a dotted data key. Returns True iff it existed, False if absent (no error).

### zone_distance

`zone_distance(eid, zone, mode='square_radius_distance')`

*reads the match; usable in $().*  
how far the unit's body is from the nearest cell of the zone — 0 when any of its cells is inside. None for a zone with no cells (e.g. a suspended aura).

### zone_exists

`zone_exists(name)`

*reads the match; usable in $().*  
True iff a zone with this name exists.

### zone_face

`zone_face(zone, dir)`

*changes the match (not allowed in $() arguments).*  
turn the zone to a direction, or one step with 'cw' / 'ccw' (diagonals need allow_diagonal_facing); returns its new facing.

### zone_facing

`zone_facing(zone)`

*reads the match; usable in $().*  
the zone's facing (copied from its zone definition when made), else 'up'.

### zone_fill

`zone_fill(name, x1, y1, x2, y2, map=None)`

*changes the match (not allowed in $() arguments).*  
add every in-bounds cell of the rectangle (creating the zone if needed, on the map `map=` names, else the formula's). Returns the count newly added.

### zone_get

`zone_get(name, path[, default])`

*reads the match; usable in $().*  
read the zone's data at a dotted path. Raises on a missing zone; a missing path raises unless `default` is given (#652), which a path the reader may not read answers too.

### zone_grant

`zone_grant(zone, status, level=None, linger=None, data=None)`

*changes the match (not allowed in $() arguments).*  
make the zone grant `status` to the units inside it (#136; `!zone grant`): replaces its own grant of that status. Returns True.

### zone_grants

`zone_grants(zone)`

*reads the match; usable in $().*  
the statuses the zone grants (#136), status -> {level, data, linger}: its definition's, each replaced by its own grant of that status. {} for a zone that grants nothing.

### zone_grow

`zone_grow(name, n=1, metric=None, blocked=False, hooks=True)`

*changes the match (not allowed in $() arguments).*  
add to zone `name` every cell within n of it (the metric, else default_distance_metric); off-map and void cells stay out. blocked=True grows ring by ring and skips the cells its move check refuses (move_block, else zone_move_block_condition): gas spreading around a wall. The units it newly covers get on_enter / on_cell_enter / on_stop / on_cell_stop (`zone_resized` 'grow'). Returns the cells added. An aura is refused.

### zone_has

`zone_has(name, path)`

*reads the match; usable in $().*  
True iff the dotted data path resolves on the zone (False, with a warning, on a missing zone).

### zone_has_tag

`zone_has_tag(zone, filter)`

*reads the match; usable in $().*  
True iff the zone's tags (its own and its zone definition's) match the tag filter (a tag, a list = any of them, or an expression); False for a missing zone.

### zone_keys

`zone_keys(name, path="")`

*reads the match; usable in $(); loopable (`for x in ...`).*  
keys at a dotted data path ("" = top-level). Non-dict at the path errors.

### zone_move

`zone_move(name, dx, dy, hooks=True)`

*changes the match (not allowed in $() arguments).*  
move zone `name` by (dx, dy) in one jump. Nothing moves (False) when a cell it would newly cover is off the map, a void, or blocked (its `move_block` data, else its definition's, else zone_move_block_condition). Units it moves onto or off fire its movement hooks as if they had moved (`zone_moved` True; on_stop on the units it lands on); then its on_moved hook. hooks=False fires none. An aura moves with its anchor and is refused.

### zone_names

`zone_names(tag=None, definition=None, owner=None, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
every zone name (sorted; loopable), or the zones of the map map= names; tag= / definition= / owner= filter as in zones_at.

### zone_owner

`zone_owner(zone)`

*reads the match; usable in $().*  
the unit the zone names as its owner (#358), None when none (or the owner left for good).

### zone_place

`zone_place(definition, x, y, name=None, map=None, owner=None, facing=None)`

*changes the match (not allowed in $() arguments).*  
place a zone of zone definition `definition` on (x, y) (`!zone place`): an object standing on the ground; `owner=` a unit (#358). One cell, or the definition's `shape` (#559) turned by `facing` (else the definition's facing). Returns its name: `name`, or one made from the definition's (`buzzsaw`, `buzzsaw2`, ...).

### zone_remove_cell

`zone_remove_cell(name, x, y)`

*changes the match (not allowed in $() arguments).*  
drop a cell. Returns True iff it was present.

### zone_set

`zone_set(name, path, value)`

*changes the match (not allowed in $() arguments).*  
write the zone's data at a dotted path (creates the zone + intermediates). Returns the written value.

### zone_set_owner

`zone_set_owner(zone, eid=None)`

*changes the match (not allowed in $() arguments).*  
make unit `eid` the zone's owner (#358; None: no owner). The packets its hooks deal default their dealer to the owner; zone_owner_lost decides what the zone does when the owner dies or leaves. True.

### zone_shift

`zone_shift(name, dx, dy)`

*changes the match (not allowed in $() arguments).*  
translate the whole zone by (dx,dy); cells pushed off-grid are dropped. Returns the cell count retained. The 'gas cloud drifts' primitive.

### zone_shrink

`zone_shrink(name, n=1, metric=None, hooks=True)`

*changes the match (not allowed in $() arguments).*  
take from zone `name` every cell within n of its outside (off-map and void cells count as outside). The units it leaves get on_cell_exit / on_exit (`zone_resized` 'shrink'). Returns the cells removed. An aura is refused.

### zone_size

`zone_size(name)`

*reads the match; usable in $().*  
number of cells in the zone (0, with a warning, if it doesn't exist).

### zone_spawn

`zone_spawn(definition, cells=[], map=None, name=None, owner=None)`

*changes the match (not allowed in $() arguments).*  
make a zone of zone definition `definition` (its data copied in, its hooks / look / tags read live) covering `cells` (a list of [x, y]), on the map `map=` names, else the formula's map; `owner=` a unit (#358). Returns the zone's name: `name`, or one made from the definition's (`poison_cloud`, `poison_cloud2`, ...). A cell off the map refuses the call.

### zone_step

`zone_step(name, direction, n=1, hooks=True, face=False)`

*changes the match (not allowed in $() arguments).*  
walk zone `name` up to n cells toward `direction`, one cell at a time, stopping before a step zone_move refuses. Returns the steps taken (0 = blocked at once: a bouncing trap turns around). Each step fires the hooks zone_move does; on_stop fires once, after the last. face=True turns the zone to its steps' direction.

### zone_tags

`zone_tags(zone)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the zone's tags, its zone definition's then its own (loopable; [] for a missing zone).

### zone_unanchor

`zone_unanchor(name)`

*changes the match (not allowed in $() arguments).*  
detach an aura's anchor, leaving its current cells as a static zone. Returns True iff it was anchored.

### zone_ungrant

`zone_ungrant(zone, status)`

*changes the match (not allowed in $() arguments).*  
stop the zone's own grant of `status` (#136). Returns True iff it had one.

### zones_at

`zones_at(x, y, tag=None, definition=None, owner=None, map=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
list of zone names covering cell (x,y) (sorted; loopable); tag= keeps the zones carrying that tag, definition= those of that zone definition, owner= those the unit owns (#358).

### zones_with_tag

`zones_with_tag(filter, map=None, owner=None)`

*reads the match; usable in $(); loopable (`for x in ...`).*  
the zones whose tags match the tag filter (sorted; loopable), on every map, or on the map `map=` names; owner= keeps the zones the unit owns.
