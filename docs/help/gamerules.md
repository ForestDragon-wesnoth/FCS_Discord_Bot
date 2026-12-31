<!-- Written by tools/make_reference.py from the bot's own help texts. Edit those, then run the script. -->
# Gamerules

481 rules, as `!help rule <rule>` describes them. `!system set <system> <rule> <value>` changes one for a game system.

### action_actor_gone_message_format

Allowed: str  
Default: ``"{actor_name}'s `{action}` ends: {actor_name} {reason}."``

The line an action ends with when its body errors after its acting unit died or left the match since the body began (a reaction it provoked killed it, a tile it walked onto, ...): the action ends there as a success, nothing it did is taken back, and this line says why it stopped. A deliberate fail() still takes everything back. Placeholders: {actor} (the unit's id), {actor_name} (its name as the channel's view sees it), {action}, {reason} (`died`, or `left the match`), {error} (the error the body stopped on). Empty = no line.

### action_actor_tags_message_format

Allowed: str  
Default: ``"`{actor}` can't use `{action}`: its tags ({actor_tags}) {fails}."``

The refusal of an action whose acting unit fails the action's actor_requires_tags or actor_refuses_tags filter (#356; a reaction failing it isn't offered). Placeholders: {actor}, {action}, {field}, {filter}, {actor_tags}, {fails} (`don't match `flyer`` / `match `undead``). The acting unit's ({name}, {x}, {y}, {team}, its vars) work too. Empty = the default text.

### action_chain_limit

Allowed: int, 1-100000 (capped by the bot owner's ceiling)  
Default: `500`

Max actions one top-level action may start in all: the use_action() calls of its programs, those of the actions they start, and the actions its hooks start meanwhile. action_recursion_limit bounds how deep they nest, but an action that starts itself three times ran 3280 actions within a depth of 8, with the bot frozen for every server. Past this count the whole action is refused and rolled back.

### action_change_sources

Allowed: str  
Default: `'equipped'`

Comma-separated vars roots walked for `action_changes`: a container under one of them changes the actions its holder has while it is there. Beside them the unit's own `action_changes` var, its statuses', its team's, groups', map's and match's data always count, and for a body part its body's too. A record is `{filter, add_tags, remove_tags, set, mul, add, prepend, append, source, condition, priority, description}`: `!ent set_var hero equipped.oil.action_changes.fire {"filter": "melee", "add_tags": "fire", "add": {"cooldown": 1}, "source": {"add": {"range": 2}}}` gives every action of the hero tagged `melee` the tag `fire` and a cooldown 1 turn longer, and it reads its container's `range` 2 higher. `set`, `mul`, `add`, `prepend` and `append` name fields of the action (`source` holds the same five for the action's container); a text under `mul` / `add` is an expression giving the number. `filter` reads the tags an action has by itself; `condition` is an expression with self = the acting unit, `record_holder` the unit holding the record and the names the action's own conditions read. The highest `priority` is worked out last. An action's programs (body, prepare, cost, reaction halves) stay its own, and the stored action and container stay as written: `!action info` names what changed one. Per-entity override: the `__action_change_sources` var (replaces this list) and/or `__action_change_sources_add` var (extends it).

### action_choice_limit

Allowed: int, 0-100 (capped by the bot owner's ceiling)  
Default: `20`

Maximum number of mid-body choices (choose, choose_number, choose_many and choose_split prompts) a single action invocation may make. The runner re-runs the body once per choice (replay model), so this bounds that work and catches a body that loops choose() unboundedly. Hitting it raises an engine fault. Raise it if you legitimately need more interactive picks in one action.

### action_cmd_allowlist

Allowed: str  
Default: `'ent'`

Comma-separated list of command names that an action's body can dispatch via `cmd('<name> ...')`. The default `ent` covers all entity-state commands (hp/move/set_var/etc.). Add others (e.g. `tile,passive`) only when you want actions to manipulate those surfaces too. Commands like `history`, `batch`, `run`, `store` are NOT in the default — adding them is the GM's explicit choice. Whitespace around names is ignored; an empty list disables `cmd()` entirely (formula-only actions).

### action_condition_message_format

Allowed: str  
Default: ``"`{actor}` can't use `{action}` now."``

The refusal of an action whose `condition` (its precondition, an expression judged before its prepare and body, self = the acting unit, `source` its container, `target` / `args` as typed) reads false. An action's own `condition_message` replaces it. Placeholders: {actor}, {action}, {target}, the acting unit's ({name}, {x}, {y}, {team}, its vars), and in an action's own message also its say_format's {self.&lt;var>}, {target.&lt;var>} and {source.&lt;path>}. `!action list` marks an action whose condition is unmet now. A reaction's `condition` decides when it is offered instead. Empty = the default text.

### action_container_mode

Allowed: enum: all, blacklist, whitelist  
Default: `'all'`

How the action-discovery walker chooses which top-level var containers to descend into. `all` (default) searches every top-level var. `whitelist` searches ONLY the containers named in action_container_paths. `blacklist` searches everything EXCEPT those containers. Useful when an entity has a `notes` or `__meta` container the GM wants the engine to ignore. The unit's own `actions`, and those of its statuses, seat and zones, are found in every mode.

### action_container_paths

Allowed: str  
Default: `''`

Comma-separated list of top-level var names. Interpreted as a whitelist or blacklist depending on action_container_mode. Ignored when mode is `all`. The names match the FIRST segment of a vars path only (`inventory`, `equipped`, `species`, ...); deeper paths inside an allowed container are always searched.

### action_cooldown_message_format

Allowed: str  
Default: ``'`{action}` is on cooldown: {left} more turn(s).'``

#22: the refusal of an action whose `cooldown_left` is above 0 (on_action_failed reason `cooldown`). Placeholders: {actor}, {action}, {left}, and the acting unit's ({name}, {x}, {y}, {team}, its vars). Empty = the default text.

### action_cooldown_start_formula

Allowed: str, a formula expression  
Default: `'cooldown'`

#22: the value an action's `cooldown_left` takes when it is used (on success, and when reactions cancel it unless it is refunded), for every action holding a `cooldown` field. Bindings: self = the acting unit, `cooldown` (the action's `cooldown`: a number, or its expression's value), `this_action` (the action's own data), action_name, action_tags, action_path. The default gives the field's value; a system-wide change goes here (Solis's Efficiency: `max(0, cooldown - status_level(self, 'efficiency'))`). A result that isn't a number starts no cooldown, with a ⚠️.

### action_cooldown_tags

Allowed: str  
Default: `'cooldown'`

#22: tags every action holding a `cooldown` field carries, after its own and inherited ones (`!action info` names this rule as their source), so one status can forbid every action with a cooldown (forbids_actions_with_tag). Ordinary tag words: a GM may put them on any action by hand. Empty = none.

### action_cooldown_tick_formula

Allowed: str, a formula expression  
Default: `'cooldown_left - 1'`

#22: the new `cooldown_left` of an action at each countdown (action_cooldown_when), for each action whose cooldown_left is above 0. Bindings: self = the unit holding the action, `cooldown_left`, `this_action`, action_name, action_tags, action_path. An action is ready again once cooldown_left is 0 or less (or absent).

### action_cooldown_when

Allowed: enum: never, turn_end, turn_start  
Default: `'turn_end'`

#22: when actions' cooldowns count down: at the end (default) or start of each of their holder's own turns (skipped turns count, extra turns don't; attached parts on their body's turn; a vehicle outside the turn order on its riders' turns), or never (the GM's own passives count them down). A cooldown started during the holder's own turn doesn't count down at that same turn, so `cooldown: n` keeps the action unusable for the holder's next n own turns.

### action_destroyed_part_message_format

Allowed: str  
Default: ``"`{part}` is destroyed and can't use `{action}`."``

The refusal of an action of a destroyed body part (destroyed_parts_act). Placeholders: {actor}, {part} (the destroyed part: the actor, or the part holding the seat's action), {action}. The acting unit's ({name}, {x}, {y}, {team}, its vars) work too. Empty = the default text.

### action_dice_line

Allowed: str  
Default: `'off'`

After an action succeeds, one line lists the dice its formulas rolled with roll() and roll_dice() (action_dice_line_format): `on` every roll, `labelled` only rolls given a label (`roll('1d20+5', label='attack')`), `off` none. A reaction's halves print their own line, about the reacting unit. Rolls of an attempt that was rolled back (a choose() replay, a failed action, a damage forecast) are left out. The line is about the acting unit: a channel whose view can't see it doesn't show it.

### action_dice_line_format

Allowed: str  
Default: `'🎲 {rolls}'`

The action dice line (action_dice_line). `{rolls}` is the rolls, each as action_dice_roll_format, joined by ` · `; `{actor}` / `{actor_name}` the acting unit (its name as the channel's view sees it) and `{action}` the action.

### action_dice_roll_format

Allowed: str  
Default: `'{label} {spec} → {total}'`

One roll on the action dice line: `{label}` (empty for a roll without one), `{spec}` the dice as written and `{total}` the result. Spaces left at either end are dropped.

### action_done_message_format

Allowed: str  
Default: ``'❌ `{actor}` is done for this turn (`!turn done {actor} off` takes it back).'``

Under turn_mode team: the refusal of an action typed for a unit marked done for the side's turn ({actor}, {action}, and the unit's own: {name}, {x}, {y}, {team}, its vars).

### action_faces_target

Allowed: bool  
Default: `True`

#516: an action turns its acting unit toward its target as it is used, after its checks and before its prepare (so a reaction window sees the new facing): toward each target in turn for a list target, so it ends facing the last; a location or corpse target faces its cell. A glued body part turns the body it sits on; one that keeps its own facing (parts_turn_with_body) turns alone, and so does a region part or a part on its own cell. A target on another map or the actor's own body is skipped. A failed action takes the turn back, a cancelled one keeps it. An action's `faces_target` (true / false) wins over this rule; reactions' halves never turn.

### action_forbidden_message_format

Allowed: str  
Default: ``"`{actor}` can't use `{action}`: {status} on `{unit}` forbids {matched}."``

The refusal of an action a status forbids (a status's forbids_actions_with_tag / forbids_actions_with_name, on the acting unit, its body root, or the vehicle / rider of a mount action). Placeholders: {actor}, {action}, {status}, {unit} (the unit bearing the status), {matched} (`ranged` actions / `aimed_shot`), {tags} (the action's tags), {field}. The acting unit's ({name}, {x}, {y}, {team}, its vars) work too. Empty = the default text.

### action_immune_message_format

Allowed: str  
Default: ``'`{target}` is immune to `{action}`: {status} on `{unit}` blocks {matched}.'``

The refusal of an action whose target a status makes immune (immune_to_actions_with_tag / immune_to_actions_with_name on the target or its body root), and the note naming a unit dropped from an entity_list target. Placeholders: {target}, {actor}, {action}, {status}, {unit} (the unit bearing the status), {matched}, {tags}, {field}. The acting unit's ({name}, {x}, {y}, {team}, its vars) work too. Empty = the default text.

### action_list_note

Allowed: str, a formula expression  
Default: `''`

A note the game system computes for each action `!action list` and `!action info` show (cooldowns left, uses left this turn, loaded ammo, `not your turn`): an expression read with self = the acting unit (for a seat action the unit mount_action_actor names, with `vehicle` / `rider` / `slot`), `source` the action's container, `action_name`, `action_tags`, `action_path`; `target` is None and `args` empty. Its value is a text or a list of texts (joined with ` · `); None, "" or [] shows nothing; it is cut at 200 characters. Shown at the end of the action's line and as `Now:` in `!action info`. It only reads: a function that changes the match is refused here, and any write it reaches while read fails it, shown as `(note failed)` (the error to a host in a channel without a team view). An action's own `list_note` replaces it ("" = no note). Never shown on a disguised unit; to other teams' views per action_list_note_visibility. Empty = no notes.

### action_list_note_visibility

Allowed: enum: all, own  
Default: `'own'`

Who reads an action's list note (action_list_note, an action's `list_note`): own = a channel whose view is the unit's team, and a host in a channel without a team view; all = every view that sees the action.

### action_names_case_sensitive

Allowed: bool  
Default: `True`

Whether action-name lookups treat `slice` and `Slice` as different actions. True (default) matches every other vars-key lookup in the engine. False folds both halves of a lookup to lowercase — letting a system tolerate casing drift in GM-typed names. Storage is always case-preserving; this rule affects matching only.

### action_own_turn_message_format

Allowed: str  
Default: ``'`{actor}` can use `{action}` only on its own turn.'``

The refusal of an own-turn action used off its actor's turn (#308, actions_need_own_turn). Placeholders: {actor}, {action}. The acting unit's ({name}, {x}, {y}, {team}, its vars) work too. Empty = the default text.

### action_recursion_limit

Allowed: int, 1-64 (capped by the bot owner's ceiling)  
Default: `8`

Maximum action call depth — an action body that calls use_action() into another action counts as a nested call, and so does an action an on_action_used / on_action_used_on_target / on_action_failed passive starts in answer to one (two units countering each other's counters stop here). Default 8 is enough for legitimate composition (an attack calling a damage_calculation action calling a crit_check action ...); hitting it almost always means a cyclic definition. The dispatcher raises an ActionFail on overflow rather than blowing Python's stack.

### action_target_source_message_format

Allowed: str  
Default: ``"`{actor}` can't use `{action}` on `{target}`: {status} on `{unit}` {rule}."``

The refusal of an action whose unit target a status's must_target_source / cannot_target_source turns down (#497: taunt, fear), and the note naming a source dropped from an entity_list target. Placeholders: {actor}, {action}, {target} (the target, a list joined with commas), {status}, {unit} (the unit bearing the status), {source} (the unit that applied it, named as the channel's view sees it), {rule} (`makes it target <source>` / `keeps it from targeting <source>`), {kind} (must / cannot), {field}, {tags}. The acting unit's ({name}, {x}, {y}, {team}, its vars) work too. Empty = the default text.

### action_target_tags_message_format

Allowed: str  
Default: ``"`{target}` doesn't fit `{action}`: its tags ({target_tags}) {fails}."``

The refusal of an action whose entity / corpse target fails the action's target_requires_tags or target_refuses_tags filter, and the note naming a unit dropped from a list target. Placeholders: {target}, {actor}, {action}, {field}, {filter}, {target_tags}, {fails} (`don't match `animal`` / `match `undead``). The acting unit's ({name}, {x}, {y}, {team}, its vars) work too. Empty = the default text.

### action_used_message_format

Allowed: str  
Default: ``'`{actor_name}` used action `{action}`{?target?} on `{target_name}`{/?}.'``

The line a successful `!action` (or `!ent action`) ends with. Placeholders: {actor} (the acting unit's id), {action}, {target} (what it was used on: a unit or corpse id, a cell as (x,y), a list joined with commas; empty for an action without a target), {actor_name} / {target_name} (names as the channel's view sees each unit), and the acting unit's own placeholders ({name}, {x}, {y}, {team}, its vars). `{?target?}...{/?}` keeps its text only when there is a target. Empty = no line.

### actions_need_own_turn

Allowed: bool  
Default: `False`

#308: on, a typed `!action` (and an action its programs start with use_action) is refused off its actor's turn, worded by action_own_turn_message_format. An action's `own_turn` field (true / false) overrides the rule either way. The actor's turn: it holds the turn or an extra turn; a body part on its body's turn; a rider on its vehicle's turn and a vehicle on any of its riders'. Before the first `!turn next` every unit may act. Reactions, passives, hooks, watchers, schedules and `!eval` start actions freely, and hosts get no bypass (set `own_turn` false on an action, or `!turn set`).

### active_unit_highlight

Allowed: bool  
Default: `False`

Mark the unit whose turn it is on maps (off by default): its glyph is bold on surfaces with ANSI colour, a plain-text map ends with active_unit_line_format, and images draw it with active_unit_sprite_effects (an outline by default). A glued part's or a hidden rider's turn marks the body / vehicle drawn for it; nothing is marked before the first turn or where the channel's view can't see it.

### active_unit_line_format

Allowed: str  
Default: `'▶ now acting: {name}'`

The line under a plain-text map (no ANSI colour) naming the unit whose turn it is, when active_unit_highlight is on and the view sees it on that map. {name} = its name (a disguise's to viewers outside its team). Empty = no line.

### active_unit_sprite_effects

Allowed: str  
Default: `'{"acting": {"effect": "outline", "color": "team_light", "fallback": "white", "width": 3}}'`

Graphics, with active_unit_highlight on: the sprite effects (#624, `!help effects`) of the unit drawn for the one whose turn it is, as JSON (a list of effect records or an object of named ones), on its sprite or glyph alike. Default: an outline in its colour brightened toward white (white without a colour), drawn around its team outline. `{}` = images mark nothing. Edit with `!system effect <system> active ...`.

### alive_condition

Allowed: str, a formula expression  
Default: `''`

Formula expression deciding whether an entity reads as ALIVE — the gate behind Entity.is_alive, which governs render, occupancy, and the spatial / roster enumerators (distinct from death_condition, which triggers the death PIPELINE). Runs with `self` bound to the entity. EMPTY (default) uses the built-in rule: present when `hp > 0` OR the entity is indestructible (a 0/0 passthrough body part / zone that never dies on its own) — so such a part still renders and occupies. Set a formula to customize (it REPLACES the built-in, so include the carve-out yourself if wanted, e.g. `entity[self].hp > 0 or is_indestructible(self) or entity[self].undying`). Malformed / erroring formula falls back to the built-in rule (never blanks the board). Evaluated only when set, so the default stays on the fast path.

### allow_diagonal_facing

Allowed: bool  
Default: `False`

If True, entities may face one of the four diagonals; !ent face accepts diagonal tokens; !ent face &lt;cw|ccw> rotates through 8 directions; and a diagonal move (if allowed) updates facing to the matching diagonal. When False, all of those collapse to the nearest cardinal. Independent of allow_diagonal_movement — you can have diagonal facing without diagonal movement, or vice versa.

### allow_diagonal_movement

Allowed: bool  
Default: `False`

If True, !ent move accepts diagonal directions (up_left, up_right, down_left, down_right and their aliases like ul/ne). Each diagonal step moves one cell on both axes simultaneously. Off by default — diagonal-aware systems must opt in.

### amount_field

Allowed: str  
Default: `'amount'`

Conventional field name for a stackable 'amount' / quantity on a container var (an inventory item). The default field used by the item_add / item_consume formula primitives when none is given — so `item_consume(hero, 'inventory.potion')` decrements `inventory.potion.amount` and drops the item at &lt;=0. Each primitive also takes an explicit `field` arg to override per call. The engine has NO inventory concept; this is just the default key name for the amount-aware helpers.

### anchored_zone_on_anchor_loss

Allowed: enum: delete, freeze, suspend  
Default: `'delete'`

What happens to an entity-anchored aura zone (one bound via `!zone anchor <name> <eid> <radius>`) when its anchor entity dies, is destroyed (a body part hit to 0 hp), or leaves the match. 'delete' (default) removes the zone entirely — the aura vanishes with its source. 'freeze' clears the anchor binding but leaves the cells where they last were, turning the aura into an ordinary static zone (a lingering cloud the caster left behind). 'suspend' clears the aura's cells (it goes inert — no render, no hooks, no membership) but KEEPS the anchor binding, so the aura automatically RESUMES (re-stamps around the anchor) if that entity is revived from its corpse or that part is healed above 0. Note: a true despawn (`!ent remove`) under 'suspend' leaves an inert bound zone with nothing to revive — re-anchor or delete it manually. It is bound by entity ID, so if a LATER entity is created with that same id, the suspended aura resumes around THAT entity the first time it moves (ids are the only entity identity the engine has). Avoid reusing the id of a despawned anchor, or use 'delete'/'freeze' instead.

### aoe_default_mode

Allowed: str  
Default: `'weighted'`

Default mode for damage_spread(target, total): `weighted` splits total across parts proportional to aoe_weight; `uniform` splits equally; `fragment` deals aoe_fragment_count discrete weighted-random hits (shrapnel); `main_only` ignores parts and hits the main HP directly. Per-call override via the mode argument.

### aoe_fragment_count

Allowed: int, 1 or more  
Default: `4`

Default number of discrete random hits in damage_spread's `fragment` mode (each lands on a weighted-random part, dealing total/N). Per-call override via the fragments argument. A big swinging weapon is fragment with N=1-2; shrapnel is higher.

### aoe_origin_mode

Allowed: enum: anchor, center  
Default: `'center'`

Where the aoe_origin(eid) primitive places the origin of an area effect cast by a (possibly large) entity: 'center' = the footprint's center cell (rounded down for even sizes), 'anchor' = the top-left cell (entity.x/.y). Only affects aoe_origin(); GMs passing explicit coords are unaffected.

### approve_always_access

Allowed: str  
Default: `'hosts'`

Who may approve a request with `!approve <id> always` (#399), which also stores a per-player access override so that player runs the same command and subcommand without approval from then on: `hosts` (default: any host of the match, since approving is a host's job), `owner` (the match owner, who alone sets `!host access` overrides) or `off` (nobody; `always` is refused and the request stays queued). The overrides stored earlier stay; `!host access clear <cmd> user=<player>` takes one back.

### area_cover_body

Allowed: enum: body, max, sum  
Default: `'body'`

#647: how entities_in_area / cone / rect with cover= (or min_cover=) judge a multi-tile unit's share of an area. 'body' (default): the covered share of its whole body; 'max': its most covered cell; 'sum': its cells' shares added (past 100 for a big body). A region part counts its region, a located part or a segment its own cell; glued parts and riders hidden in a vehicle are left out. A call's cover_body= wins.

### area_cover_unit

Allowed: enum: fraction, percent  
Default: `'percent'`

#647: the unit area builders give cover shares in when a call passes cover=True (cells_in_burst / cone / rect / line, entities_in_area / cone / rect), and the unit min_cover= is read in when the call names none. 'percent' (default): 0 to 100, rounded to 2 decimals; 'fraction': 0 to 1, rounded to 4. A call's cover='percent' or 'fraction' wins.

### arrival_fires_enter_hooks

Allowed: bool  
Default: `False`

Whether something arriving under a unit fires the enter and stop hooks a unit walking there would (#557). On: a unit landing on the map (`!ent add`, summons, template spawns, clones, revives, copies and transfers into a match, prefab stamps) fires each tile's on_enter / on_stop per body cell and each zone's on_enter / on_stop once per body plus on_cell_enter / on_cell_stop per cell, with the unit-side on_tile_entered / on_zone_entered passives, `move_kind` 'arrive'; after on_entity_spawned, once its whole body (parts, riders) stands, a stamp's after all its units. A zone appearing over units (made, placed, spawned, copied, filled, given cells, made by expires_into, a status aura) fires on_enter / on_cell_enter then on_stop / on_cell_stop on each unit it newly covers, `zone_created` bound; an aura following its anchor and zone_shift stay quiet. A tile placed under a unit (`!tile place`, tile_place, a `_template` set) fires its on_enter / on_stop there, `tile_created` bound. Off (default): only movement fires them.

### ascii_color_warnings

Allowed: bool  
Default: `True`

Whether a coloured text map (Discord's ```ansi blocks, a colour terminal) ends with a warning line naming each colour it showed as the nearest of its 16 text colours (a hex, [r, g, b] or CSS colour with no `ascii_color` beside it), or couldn't read (a colour formula giving something that isn't a colour). Images draw every colour as it is; the text map has only the palette names. An `ascii_color` (a palette name) next to the colour picks the text colour itself: a unit's `ascii_color` var, a status's, a disguise's, a tile's data or its template's, a zone's or its definition's, `!map teamcolor <team> <colour> ascii=<name>`.

### atb_charge_formula

Allowed: str, a formula expression  
Default: `'entity[self].initiative'`

Formula EXPRESSION giving an entity's per-tick ATB charge RATE (`self` = the entity). The bar fills by this rate; the entity with the least time-to-fill ((atb_threshold - bar) / rate) acts next. Default reuses the initiative var (every turn-order member has one), so initiative doubles as speed out of the box. Compose richer rates with vars the entity actually has (a missing var RAISES — guard with var_has or give it a default via !defvar): e.g. `entity[self].speed + entity[self].haste * 2`. A rate &lt;= 0 means the entity can't charge (never acts). Only under turn_mode atb.

### atb_charge_var

Allowed: str  
Default: `'atb_charge'`

Name of the entity var holding the ATB charge bar. It's an ordinary var, so a GM formula can read it (var_get) or nudge it (a 'haste' effect that adds charge, an 'ambush' that pre-fills it). Absent = 0. Only used under turn_mode atb.

Names a unit var: changing it renames that var on every unit of the system's matches.

### atb_reset_formula

Allowed: str, a formula program  
Default: `''`

What happens to the actor's ATB bar after it takes a turn. EMPTY (default) = the built-in: subtract atb_threshold (keeping any overflow toward the next turn). Set a formula PROGRAM (`self` = the actor) to override — e.g. `entity[self].atb_charge = 0` to drop overflow, or subtract more for a recovery penalty. Read the threshold via atb_threshold(). Runs for a skipped turn too.

### atb_threshold

Allowed: int, 1 or more  
Default: `100`

The ATB bar value an entity must reach to take a turn. Higher = slower cadence overall. Per-entity pace is expressed via the charge rate, not here. Only consulted under turn_mode atb.

### autosave_command_retention_max

Allowed: int, 0 or more (-1 = unlimited)  
Default: `500`

Hard cap on how many pre-command autosaves are kept, on top of the autosave_command_retention_turns window (the oldest beyond the cap are dropped). -1 = no cap. The turn window alone only prunes when a turn ADVANCES, so a long setup session before the first `!turn next` (map building, spawning) otherwise kept a snapshot for EVERY command. Each is stored as what changed since the autosave before it (a whole-map edit is large), so this caps the disk a long setup takes.

### autosave_command_retention_turns

Allowed: int, 0 or more (-1 = unlimited)  
Default: `10`

How many turns' worth of pre-command autosaves to keep. -1 = unlimited. 0 = disable command autosaves entirely. Default 10 = all commands from the last ten turns. Pre-command snapshots are taken before each MUTATING command runs and skipped when the command turns out to be a no-op (e.g. !ent info, !map). This gives users fine-grained undo at the cost of more snapshots than the round/turn levels. See also autosave_command_retention_max, which caps the COUNT.

### autosave_full_snapshot_interval

Allowed: int, 1-1000 (capped by the bot owner's ceiling)  
Default: `100`

Autosaves (round, turn and command) between two full snapshots: every other autosave is stored as a diff against the one before it, and an undo rebuilds its state from the last full snapshot through the diffs after it. Lower = undo reads fewer diffs, the history takes more disk; higher = the reverse. 1 = every autosave is a full copy. Applies to autosaves taken after the change.

### autosave_round_retention

Allowed: int, 0 or more (-1 = unlimited)  
Default: `-1`

Cap on retained round-start autosaves. -1 = unlimited (default; the original spec is 'every start of round, for the entirety of the match'). 0 = disable round autosaves. N>0 = keep the most recent N round-start snapshots. A round's snapshot is taken as its first turn begins (after the on_round_start hooks and that unit's turn-start effects), so restoring one shows that unit's turn under way, as the turn autosave of the same moment does.

### autosave_round_snapshot_mode

Allowed: enum: diff, full  
Default: `'diff'`

How a round-start autosave is stored. diff (default): as what changed since the autosave before it, like turn and command autosaves (a few KB); undoing to it reads the chain back from the last full snapshot. full: a complete copy of the match (a whole board's size each round, read in one step). Either way a full snapshot is written at least every autosave_full_snapshot_interval autosaves. Applies to round autosaves taken after the change.

### autosave_turn_retention_rounds

Allowed: int, 0 or more (-1 = unlimited)  
Default: `10`

How many rounds' worth of turn-start autosaves to keep. -1 = unlimited (one per entity per round, forever). 0 = disable turn autosaves entirely. Default 10 = the ten most recent rounds (a turn autosave is stored as what changed since the autosave before it, a few KB). Turn-start snapshots are taken AFTER on_turn_start hooks fire, so restoring one puts the match at the state players would have seen as that turn began. IGNORED under ATB (rounds are disabled there, so the round-based window never advances) — see autosave_turn_retention_turns.

### autosave_turn_retention_turns

Allowed: int, 0 or more (-1 = unlimited)  
Default: `60`

The ATB counterpart of autosave_turn_retention_rounds: how many of the most recent turn-start autosaves to keep under turn_mode atb. Under ATB there are no rounds, so a round-keyed window would never advance and turn snapshots would accumulate for the whole session. -1 = unlimited, 0 = disable turn autosaves, N>0 = keep the last N. Default 60 is roughly the round-mode default (10 rounds) for a small party. Only consulted under ATB; round-based play uses the \_rounds rule.

### autoupdate_reserved_messages

Allowed: int, 1-20 (capped by the bot owner's ceiling)  
Default: `5`

Discord: how many messages a new `!list autoupdate` or `!state autoupdate` board posts and keeps (a board can't post more later, so it reserves its room at the start). The text fills them from the top; the ones it doesn't need show autoupdate_reserved_text. Text past the last one is cut with a note saying how much and how to make room. `reserve=<n>` on the command overrides it for that board; a board keeps its count until it is turned on again. A `!state` board's map takes one message of its own. Each refresh edits every message of the board.

### autoupdate_reserved_text

Allowed: str  
Default: `'[reserved message for {kind} autoupdate]'`

Discord: the text of a `!list` / `!state` autoupdate board's messages that its content doesn't need (see autoupdate_reserved_messages). {kind} is `list` or `state`. Empty shows a single dot, as Discord refuses an empty message.

### background_mode

Allowed: enum: center, stretch, tile  
Default: `'tile'`

How the background sprite fills the grid: 'stretch' (scale to the whole map), 'tile' (repeat), or 'center' (one copy centered). Default for the background_sprite rule (tile, so a small ground texture repeats per cell); a map's own background carries its own mode (the `background_mode` map var).

### background_sprite

Allowed: str  
Default: `'ground_default'`

System-default background sprite KEY, drawn as the BOTTOM layer (beneath zones) across the whole grid. A map's own background (its `background` map var, map_background_var; `!map background <key> [mode] [map=]`) overrides this. Empty = none. Defaults to `ground_default` (a tiled ground texture from the sprites folder); if that PNG is missing the renderer paints a flat ground colour so cells stay visible.

### binding_follows_team

Allowed: bool  
Default: `False`

#634: whether a channel bound to a team's view (`!match bind pov=<team>`) follows its team to another match. On, after each command, a binding whose team has no living unit left in its match, and living units in exactly one other match of the server that links this one (`!match link`, its hosts' consent), moves there with the same view, with one line in the channel. Off (default), only bindings made with `follow=team` follow; `follow=off` on a binding keeps it where it is under the rule. A team split across two matches stays (the host decides). Read on the match the binding is on.

### block_push

Allowed: bool  
Default: `True`

Whether forced movement (push / pull) honors tile/zone blocking — a pushed entity stops at the cell before a blocked one (knockback into a wall). Set False to shove through.

### block_swap

Allowed: bool  
Default: `True`

Whether !ent swap honors tile/zone blocking — a swap is refused if either entity would land on a cell that blocks it. Set False to allow swapping into otherwise-blocked cells.

### block_tp

Allowed: bool  
Default: `True`

Whether teleport (!ent tp) honors tile/zone blocking. Set False to let teleports phase through / onto walls.

### block_walk

Allowed: bool  
Default: `True`

Whether stepwise walking (!ent move) honors tile/zone blocking. A walk whose path crosses a blocked cell is refused entirely (all-or-nothing, like hitting an occupied cell). Set False to let walking ignore blocking.

### board_repost_after

Allowed: int, 0 or more  
Default: `0`

Discord: how many messages may pile up under an auto-updating board (`!map`, `!list` and `!state autoupdate`) before its next refresh posts it again under them and deletes the old one. Every message in the channel counts, the bot's replies too; the channel's boards themselves don't. 0 (default) = a board stays where it was posted and is edited there. The refresh comes with a command that is run on the board's match, so chat alone moves nothing; a click on its buttons edits it in place.

### body_part_entity_line_suffix

Allowed: str  
Default: `' [part of {parent}{?destroyed?}, destroyed{/?}]'`

Appended to the entity_line_format row (in !list / !state) for a SUB-ENTITY — an entity attached as a body part / segment of another (its `part_of` points at a live parent). Lets a roster show at a glance which body a part belongs to. Placeholders: {parent} (parent id), {parent_name} (parent's name), {state} (`destroyed` for a destroyed part, else empty; also the {?destroyed?}...{/?} conditional), plus every key entity_line_format exposes (resolved against the PART). Empty = no suffix. Only parts that appear on the roster ever show it (see the roster_glued_parts rule and the `__roster_show` var).

### border_color

Allowed: str  
Default: `'white'`

Color of the grid border lines (a name or hex the surface understands, e.g. 'white' / '#FFFFFF'). Per-tile override: the tile's `border_color` data. Per-map override (the `border_color` map var): `!map border color <name> [map=]`.

### border_opacity

Allowed: int, 0-100  
Default: `50`

Opacity (0-100 percent) of the grid border lines. Default 50 (a subtle grid). Per-tile override: the tile's `border_opacity` data. Per-map override (the `border_opacity` map var): `!map border opacity <n> [map=]`.

### cancelled_action_cost

Allowed: enum: pay, refund  
Default: `'refund'`

Whether an action cancelled by a reaction pays its `cost` program (an action's own `cancelled_action_cost` field overrides it). refund (default): it pays nothing. pay: its `cost` runs anyway (the mana of a countered spell is spent).

### command_access

Allowed: dict  
Default: `{}`

This system's changes to who may run a command, keyed by command name or 'name sub' (e.g. "find" or "ent dump"). The value is one of: "all" (anyone may run it), "host" (hosts run directly, a non-host's invocation is held for approval), "host_only" (hosts only, non-hosts rejected — no queue), "owner" (owner only). The engine's defaults make every state-mutating command "host" and read-only inspect subcommands (list/info/dump/cells/diff/channels/hosts) "all"; use this rule to TIGHTEN reads that would leak hidden information in a fog-of-war / invisibility match (e.g. {"ent dump": "host", "find": "host"}) or to loosen a normally-gated command. A 'name sub' key beats a bare 'name' key. Edit with `!system access <system> set <command> <level>`; one match's own overrides are `!host access`, which win over these.

A child system merges its entries over its parent's.

### command_attribution

Allowed: str  
Default: `'history,log,diff'`

Where to show who ran a command (it is always recorded): `history` in `!history list commands`, `log` on `!log` entries a command wrote, `diff` in the header of `!history diff` and undo previews. A comma list of those words; empty = shown nowhere. `!log by=<name>` filters by it either way.

### command_journal_limit

Allowed: int, 0-100000 (-1 = unlimited) (capped by the bot owner's ceiling)  
Default: `5000`

Size of each match's command journal (`!match journal`): every command that changed the match, with who ran it, when and the RNG position, plus edits to its system and the server's templates; `!match journal export` writes it as a bundle that `!match replay` rebuilds the match from. The journal starts from a stored state (the match's creation, or its first command after the journal was turned on); once this many entries follow it, a new stored state starts the next stretch and the stretch before the previous one is dropped, so an export always covers between this many and twice this many entries. 0 = no journal (an existing one is dropped); -1 = as many as the bot owner's ceiling allows.

### command_message_cap

Allowed: int, 1-1000 (capped by the bot owner's ceiling)  
Default: `20`

Discord: the most messages one command may post in all (a `!foreach` over many units, a long `!batch` or macro, each line posting its own reply). Past it the command keeps running, its further replies are left out and one note says how many. Each reply is also capped by reply_message_cap.

### cone_end

Allowed: str  
Default: `'round'`

How a cone ends when a call doesn't say (#639; end= on cells_in_cone / entities_in_cone, `!map preview cone`, `!reveal_fog cone`). round (default): a cell within the length of the origin (metric=, euclidean by default). flat: a cell at most the length along the centreline, so the cone is a triangle (5e's cone: flat, cone_half_angle 26.57, cone_origin edge).

### cone_half_angle

Allowed: number  
Default: `45`

Half a cone's width in degrees when a call doesn't give half_angle (#639). 45 (default) is a 90° cone; 26.57 (atan 1/2) a cone as wide as it is long at its end.

### cone_origin

Allowed: str  
Default: `'cell'`

Where a cone starts when a call doesn't say (#639; origin= on cells_in_cone / entities_in_cone, `!map preview cone`, `!reveal_fog cone`). cell (default): the centre of the origin cell. edge: where the centreline from the centre of the source's body (the unit on the origin cell, or caster= / from=) leaves the body, snapped to half cells, so a 2x2 dragon's breath starts at its snout's edge; a free cell is its own body.

### corpse_block_condition

Allowed: str, a formula expression  
Default: `''`

Default formula deciding whether a CORPSE blocks an entity from entering its cell (corpses are passable by default — empty rule). Bindings: tile_x / tile_y (the corpse cell), corpse_id (read the dead entity's frozen vars via corpse_var(corpse_id, ...)), corpse_team, and entity[self] = the moving entity. Truthy = blocked — e.g. `corpse_var(corpse_id, 'footprint_w', 1) >= 2` so only big corpses block, or `not entity[self].flying`. A cell is blocked if ANY corpse covering it blocks the mover; a large corpse blocks its whole footprint. Malformed = not blocking. Honored by the same block_walk / block_tp / block_push / block_swap movement-kind toggles as tile/zone blocking.

### corpse_default_sprite

Allowed: str  
Default: `''`

Sprite KEY every corpse uses when its unit has no corpse sprite of its own (the `corpse_sprites.<facing>` / `corpse_sprite` vars), drawn as-is (a pile of bones, a blood stain). Empty = such a corpse shows the unit's living sprite drawn with corpse_sprite_effects (greyed and faded). Graphics only.

### corpse_description_header_format

Allowed: str  
Default: ``'**{name}** (`{id}`), dead{?description?}\\n*{description}*{/?}'``

A corpse description's first section (#535). Placeholders as corpse_line_format (`{died_round}` too); `{description}` is the snapshot's `description` var.

### corpse_description_sections

Allowed: str  
Default: `'header, vitals, statuses, data, parts'`

The sections `!ent info <id>` prints for a corpse (#535), in this order: header, vitals, size, statuses, tags, data, parts. The header has its own corpse_description_header_format; the others use the unit's entity_description\_&lt;section>\_format over the corpse's snapshot (its vars as the reader may read them, the statuses and parts it died with).

### corpse_line_format

Allowed: str  
Default: ``'{name} (`{id}`): HP: {hp}/{max_hp} X,Y: {x},{y} (corpse)'``

Single-line template for a corpse row (used in the Dead: section of !list / !state). Same placeholder syntax as entity_line_format: {key}, dotted paths, {?key?}...{/?} conditionals, \n for newlines. Built-in keys: id, name, x, y (the AUTHORITATIVE tile coords, NOT the embedded snapshot's x/y), facing, hp, max_hp, status_csv, statuses, passives_csv, died_round, map / map_shown (the corpse's map; map_shown is empty while the match has one map). Any vars on the snapshot are available by name; useful for system-specific death info like `{?death_cause?}slain by {death_cause}{/?}`.

### corpse_sprite_effects

Allowed: str  
Default: `'{"corpse_grey": {"effect": "greyscale"}, "corpse_fade": {"effect": "opacity", "amount": 50}}'`

Graphics only: the sprite effects (#624, `!help effects`) of a corpse drawn with the dead unit's LIVING sprite (no corpse sprite of its own and corpse_default_sprite empty), as JSON, so the body reads as dead; also its glyph when its picture can't be loaded. Default greyscale at half opacity; `{}` = drawn as it was alive. A corpse sprite (the unit's `corpse_sprite` var or corpse_default_sprite) is drawn as it is. Edit with `!system effect <system> corpse ...`.

### corpse_visibility_condition

Allowed: str, a formula expression  
Default: `''`

Formula expression deciding whether a CORPSE row (Dead: section of !list/!state) is visible to a team POV. Truthy = visible. Bindings: pov_team = viewing team, corpse_id (for corpse_var, corpse_status_has, ...), corpse_team = the dead entity's team at death ("" if none), tile_x / tile_y = the corpse tile. (A corpse is a snapshot, not a live entity — entity[X]/self are NOT available.) Empty (default) = all corpses visible. Omniscient / full reveals bypass it. Malformed = visible. Example: "corpse_team == pov_team".

### creator_template_use

Allowed: enum: none, use  
Default: `'none'`

What a host who can't read a creator-level private template (`!template private <name> creator`: only its saver and server administrators read it) may still do with it by name. `none`: nothing; spawning, giving, copying and referencing it from another template answer as for a template that doesn't exist. `use`: spawn it, give it and build templates on it without reading it (its reads still answer as missing); copying it stays refused, since the copy would be theirs to read. A host's own `!eval` follows the rule too (summon_template, summon_template_near, give_template). What it doesn't cover: formulas the engine runs (action bodies, passives, hooks, watchers) read and use the whole library, so a trap or summon the creator built works whoever sets it off; under `use`, the units and containers another host builds from it show its vars to that host (`!ent info <id> full`); and a public template the creator built on a creator-level partial expands it for any host who spawns or resyncs it (publishing it was the creator's choice). Read from the channel's match, else the channel's default system.

### cut_output_attachment

Allowed: bool  
Default: `True`

Discord: when reply_message_cap cuts a reply, its cut note carries the whole reply as `reply.txt`; when command_message_cap leaves messages out, the note at the end carries the command's whole output as `output.txt`. The file lives on Discord only (the bot keeps no copy); it is counted against the server's storage limit when posted and must fit the upload size Discord allows in the server, else the note says why it isn't attached. Off: the note alone.

### damage_breakdown_visibility

Allowed: str  
Default: `'hosts'`

#359: who reads {breakdown} in damage_message_format (each step that changed the total: `12 slash + 5 fire, −4 armor = 13`): none (always empty), hosts (channels without a team view), own (those and the views of the target's and the attacker's teams), all. A view that may not read it gets an empty {breakdown}, and a `{?breakdown?}...{/?}` section goes whole. The steps keep their trace only when some view may read it and the line names it.

### damage_component_floor

Allowed: str  
Default: `'0'`

The least a pool's damage can come to after the steps: a number (default 0, so armor never turns a hit into a heal), or `none` for no floor (a negative total then raises the pool).

### damage_default_pool

Allowed: str  
Default: `'@hp'`

The var a damage component without a `pool` lowers. A var path (`stamina`, `resources.arcana`) or `@<var rule>` for the var a var-name rule names (`@hp` = the hp_var's var, so a rename follows). Only the hp var kills by default, since death_condition reads it.

### damage_group_message_format

Allowed: str  
Default: `"🩸 {actor}'s {action}: {targets}."`

#422: the grouped damage line of an action under damage_line_grouping per_action. Placeholders: the acting unit's, {actor} (its name as the view sees it), {action}, {targets} (the damage_group_target_format pieces the view may see, joined with commas) and {count}. Empty = no line.

### damage_group_target_format

Allowed: str  
Default: `'{name} −{total}{?surplus?} ({surplus} overkill){/?}{?hits?} ({hits} hits){/?}'`

#422: one target's piece of a grouped damage line: the target's placeholders ({name} as the view sees it), {effective} (`8 damage`), {total} (its number over every pool), {surplus} (empty at 0), {effective.&lt;pool>} / {surplus.&lt;pool>}, {hits} (how many packets hit it; empty for one).

### damage_hook_recursion_limit

Allowed: int, 1-64 (capped by the bot owner's ceiling)  
Default: `16`

How deep packets dealt from damage / healing hooks may nest (on_damage_taken thorns hitting a unit whose on_damage_taken hits back): past it, packets still apply but fire no on_damage\_\* / on_healing\_\* hooks, with one warning. Tag the returned damage (`thorns`) and skip packets carrying it to stop a loop at once. A damage step that deals damage itself nests the same way: past the limit the packet's steps are passed over (give the step a filter its own packet doesn't match).

### damage_line_grouping

Allowed: str  
Default: `'per_packet'`

#422: per_packet prints a line per damage / healing packet; per_action gathers the packets an action's own programs deal (its body and cost, the functions they call; not what passives, hooks or damage steps deal during it, and a nested action has its own) into one line per kind, damage_group_message_format / healing_group_message_format, printed where the first packet's line would have been, so the deaths it caused read after it. Hits on one unit merge. Each target's piece shows only to views that see that unit; a packet given message= or quiet keeps its own way.

### damage_message_format

Allowed: str  
Default: ``'🩸 **{name}** (`{id}`) takes {effective}{?surplus?} ({surplus} overkill){/?}{?attacker?} from {attacker}{/?}.'``

The line a damage packet prints (deal_damage, `!ent damage`) unless it is quiet or the call gives its own `message=` format (the same placeholders). Placeholders: the unit's ({name}, {id}, {x}, {y}, {team}, {round}, any var by name or dotted path), {amounts} (`18 damage and 5 stamina damage`), {damage_taken.&lt;pool>} (what the steps decided), {damage_lost.&lt;pool>} (what the var moved: 20 taken on 5 hp is lost 5), {effective} (#586: what the pools really changed by, damage past damage_overkill_floor or stopped by a clamp left out: `10 damage`), {surplus} (the rest, over every pool; empty at 0, so `{?surplus?} ({surplus} overkill){/?}` shows only a real one), {effective.&lt;pool>} / {surplus.&lt;pool>}, {components} (`12 slash, 5 fire`), {breakdown} (#359: what each step changed, `12 slash + 5 fire, −4 armor = 13`, read by the views damage_breakdown_visibility names; not in the default line: add `{?breakdown?} [{breakdown}]{/?}`), {attacker} (its name as the channel's view sees it; empty without one) and {source}; `{?key?}...{/?}` shows its text only when key isn't empty. Hidden from a channel whose view can't see the unit. Empty = no line.

### damage_overkill_floor

Allowed: str  
Default: `'0'`

#586: damage that takes a pool below this number counts as overkill, not as the pool's real change: a 10-hp unit hit for 100 reads `takes 10 damage (90 overkill)` with or without a clamp, and one already at -5 hit for 10 `takes 0 damage (10 overkill)`. A number, or `none` (only what a clamp stopped is overkill). Read by {effective} / {surplus} in damage_message_format, the event log and last_damage.

### damage_rounding

Allowed: enum: ceil, floor, round  
Default: `'floor'`

How a pool's damage is rounded, once, when it is written: steps work on exact amounts (25% of 15 is 3.75) and only the sum written to each pool is rounded. round = halves up.

### damage_step_default_filter

Allowed: str  
Default: `'not true_damage'`

The tag filter of a damage step that has no filter of its own. A component's filter tags are its own tags, the packet's tags and `pool:<var>`. The default skips true damage: components tagged `true_damage` reach only steps written for them.

### data_warnings

Allowed: bool  
Default: `True`

Warnings about engine-shaped data the engine can't use, each a ⚠️ at the end of the command that wrote it, tagged as a line about the unit (a team view that can't see it doesn't get it): a `__` var whose name is a near miss of one the engine reads (#483: `__reaction_mod` for `__reaction_mode`; the GM's own `__` vars, hidden from players, aren't named); a value under `actions`, `slots`, `modifiers` or `shields` the engine can't read (#484: an unknown target type or reacts_on word, an unknown modifier op, a seat capacity or shield amount that isn't a number; a missing field is never named, since records are built a field at a time); a unit arriving in a match (a spawn, summon, give, `!ent copy` / `transfer`) whose actions, passives or held records call `!func`s the match lacks (#371), or an action or stored formula calling one written on a unit in play. Off: none of them.

### death_chain_limit

Allowed: int, 1-100000 (capped by the bot owner's ceiling)  
Default: `200`

Max deaths one death may set off in turn. While a unit dies, its on_death effects can bring other units to their death condition (an exploding barrel damaging its neighbours); their death checks wait until that death has finished, then run one after another in the order the units were hit, each new death adding the units it brought down (a chain of barrels). Past this count the units still at their death condition stay as they are, with one warning: two effects that revive and kill each other would never end. kill() inside on_death kills at once and isn't counted.

### death_condition

Allowed: str, a formula expression  
Default: `'entity[self].hp <= 0'`

Formula expression evaluated on an entity after any var change. When it returns truthy the entity dies. Default is the classic `hp <= 0` check, but any boolean formula works — `entity[self].hp <= 0 or status_has(self, 'doomed')` for status-based death, or `entity[self].sanity <= 0` for a non-hp game. The formula runs with `self` bound to the entity being checked. Per-entity override: set `__death_condition` in the entity's vars; combined with this rule per `death_condition_mode`.

### death_condition_mode

Allowed: enum: additive, replace  
Default: `'additive'`

How a per-entity `__death_condition` var combines with this system's `death_condition` rule. `additive` (default): the entity dies when EITHER condition is true — useful for 'undead also die if they take radiant damage' without losing the hp check. `replace`: the per-entity condition WHOLLY replaces the rule — for entities the engine should track by entirely different state (a robot that dies on `entity[self].core_damaged == true` regardless of hp).

### death_message_format

Allowed: str  
Default: ``'💀 **{name}** (`{id}`) died{?killed_by?} ({killed_by}){/?}.'``

The line printed for EVERY death, whatever caused it (a command, a formula, a passive, a status tick, a turn-start effect), and for a destroyed body part, before what the death sets off (its on_death passives, ...). Placeholders: {name}, {id}, {x}, {y} (where it died), {team}, {part_of} (the parent of a part, else empty), {round}, {match}, and any of the unit's vars by name or dotted path ({max_hp}, {stats.str}; missing = empty), and what killed it (#515): {killer} (the unit credited, a damage packet's dealer or the unit whose action's programs killed, named as the channel's view sees it), {cause} (the packet's source as a name: a status, an action, a zone, a tile's template, a GM's own text) and {killed_by} (`Hero's fireball`, `burn`, `Hero`); all three are empty when nothing is known (a host's `!ent kill`, a raw hp write). `{?key?}...{/?}` keeps its text only when key isn't empty, and nests. Hidden from a channel whose view can't see the unit, its corpse or the cell. Empty = no line.

### death_result

Allowed: enum: corpse, delete  
Default: `'corpse'`

What happens when an entity dies. `corpse` (default) lays a corpse holding the Entity.to_dict snapshot on its cell (the map's corpse store, under the unit's id, which stays taken while the corpse lies) and removes the entity from turn order — actions can later `revive(<eid>)` it. `delete` removes the entity outright (no corpse left). Per-entity override: set `__death_result` in the entity's vars.

### default_clamps

Allowed: list  
Default: `[{'path': 'hp', 'max': 'max_hp', 'mode': 'soft'}]`

System-wide clamp specs applied to every entity in matches using this system. Each entry is a dict with: path (the var to clamp), max (numeric literal or var path string, optional), min (same options, optional), mode ('soft' or 'hard'). Edit via !gclamp add/remove/list — NOT via !system set, which can't handle structured values. Entity-level clamps (Entity.clamps) override system-level clamps on the same path; see !clamp add/remove/list.

A child system merges its entries over its parent's.

### default_distance_metric

Allowed: enum: alternating, euclidean, manhattan, square_radius  
Default: `'square_radius'`

The distance metric a formula reads when a call names none (#641): distance, entity_distance, entities_within, nearest_entity, entities_in_area, corpses_within, zone_distance, cells_in_burst, chain_targets, `!dist`, the `near:` / `within:` selectors, `!zone anchor` and `!map preview burst` (L131). `alternating` is 5-10-5 (every second diagonal costs 2: max + min // 2, PF2e). Fog sight keeps fog_range_mode; cones keep their own `metric=` (euclidean).

### default_entity_passives

Allowed: list  
Default: `[]`

List of passive specs (each {id, when, formula} plus what a passive may hold: target, scope, priority, condition, extra_turns, ...) copied onto every entity at creation (add / summon / revive — all route through Entity.spawn), applied before on_entity_spawned fires. A default whose id the entity already has is skipped (so revive is idempotent for kept passives). A change also reaches the units already in play while default_passives_existing_units is on. Never re-enforced — remove one from an entity and it stays gone until that entity is re-spawned. Edit via !defpassive add/remove/list, not !system set.

A child system merges its entries over its parent's.

### default_entity_vars

Allowed: dict  
Default: `{}`

Map of var-path -> default value applied to every entity at creation (add / summon / revive — all route through Entity.spawn), and to the units already in play while default_vars_existing_units is on, filling ONLY vars the entity doesn't already have. Applied at the START of spawn, before vital-var validation, so a default can even satisfy a required var (e.g. hp). Values are typed (coerced like !ent set_var: true/false -> bool, ints, floats, else string); dotted paths create nested dicts. Fill-only — an entity that already has the var keeps its value, so it's injection not enforcement. Edit via !defvar add/remove/list, not !system set. The intended home for things like a fog vision radius (`!defvar add fog_vision_radius 4`).

A child system merges its entries over its parent's.

### default_kill_function_effects

Allowed: str, a formula program  
Default: `'entity[self].hp = 0'`

Formula program run on the entity BEFORE the death pipeline fires when the `kill()` primitive is invoked. The default zeroes the entity's hp so the resulting corpse reads naturally (otherwise a `kill('tough')` on a 99/99 entity would leave a 99/99 corpse). Empty string disables the effect — kill then just runs the death pipeline with the entity's current state. Runs with `self` bound to the killed entity; any formula constructs are legal (`entity[self].hp = 0`, `status_add(self, 'dead')`, `entity[self].hp = -entity[self].max_hp` for overkill tracking, etc.).

### default_map_vars

Allowed: dict  
Default: `{}`

Map of var-path -> default value given to every new map (`!map new`, `!map copy`, the first map of a new match), filling only vars it lacks. A GM's own map data (darkness, gravity) lives here. Merged entry by entry down a system chain. Edit via `!defvar map add/remove/list`.

A child system merges its entries over its parent's.

### default_match_vars

Allowed: dict  
Default: `{}`

Map of var-path -> default value given to every new match's match vars (`!match new`), filling only vars it lacks: a campaign's day counter, weather or score lives here. Merged entry by entry down a system chain. Edit via `!defvar match add/remove/list`; matches made earlier keep their vars.

A child system merges its entries over its parent's.

### default_passives_existing_units

Allowed: bool  
Default: `True`

Whether a change of default_entity_passives (`!defpassive add / remove / priority / extra_turns`, `!system undo`, a parent's edit) also reaches the units and corpses already in the system's matches (#221). On (default): a new default goes onto every unit lacking its id, a removed one comes off the units whose copy is still that default, a changed one replaces such copies; a unit's own passive under the id, or a copy edited on the unit, stays. Off: a change reaches units created afterwards only.

### default_revive_function_effects

Allowed: str, a formula program  
Default: `'entity[self].hp = entity[self].max_hp'`

Formula program run on the freshly-revived entity AFTER spawn (before on_revive fires). The default restores hp to max — the classic 'revive at full' rule — but any formula works. Empty string disables the effect, leaving the entity's stored hp as-is from the corpse snapshot (typically the negative value at death, so the entity would re-die immediately unless an on_revive passive heals it). Runs with `self` bound to the revived entity.

### default_vars_existing_units

Allowed: bool  
Default: `True`

Whether a change of default_entity_vars (`!defvar add`, `!system import`, `!system undo`, a parent's edit) also reaches the units and corpses already in the system's matches. On (default): a new default, or one given another value, fills every unit that lacks the var; a value a unit holds stays, the old default's too (0 mana may be mana spent), and removing a default takes no var away. No var hooks fire. Off: a change reaches units created afterwards only.

### definition_history_limit

Allowed: int, 0-200 (capped by the bot owner's ceiling)  
Default: `10`

How many earlier versions of one definition are kept (#734): a function, status, zone definition, table, macro, watcher or tile template, on a match and on a system. `!func history <name>` lists them, `!func revert <name> [<n>]` brings one back; the same words follow `!status`, `!zone def`, `!table`, `!macro`, `!watch` and `!tile def`, and `!system func` and the others for a system's own. A command that changes or removes one keeps the version it replaced (an undo too). 0 = keep none; the ones kept go with the next change.

### definition_history_total

Allowed: int, 0-10000 (capped by the bot owner's ceiling)  
Default: `500`

The most earlier versions a match, or a system, keeps over all its definitions (definition_history_limit is the most of one); past it the oldest go first. They count toward the server's storage limit.

### delete_empty_library_folders

Allowed: bool  
Default: `False`

Whether a template or prefab folder is deleted once nothing is left in it: when its last entry is deleted, moved or renamed away (parent folders too, while they are left empty). Off: folders stay until `!template folder remove` / `!prefab folder remove`, so a GM can lay out folders before filling them. Read from the channel's match, else the channel's default system.

### destroyed_parts_act

Allowed: bool  
Default: `False`

Whether a destroyed body part can still use actions. Off (the default): an action of a part that lies destroyed is refused, typed or started with use_action, worded by action_destroyed_part_message_format; so is a rider's action from a seat on a destroyed part, and an action whose part a reaction destroyed before it resolved is cancelled. What the part's destruction itself sets off (its on_death passives, on_part_destroyed on its body) may still start its actions, so an ammo rack can cook off. A part's `__acts_when_destroyed` var (true / false) overrides the rule for it. Reactions always need a living unit.

### directional_corner_arc

Allowed: int, 0-90  
Default: `30`

Default angular width (degrees) of each diagonal CORNER side when the directional primitives (side_hit / relative_side / directional_get) run in 8-way mode (sides=8). Each of the four corners (front_right_side, back_right_side, back_left_side, front_left_side) spans this many degrees centered on its 45° diagonal; the four cardinal faces (front/back/left_side/right_side) each span the remaining 90 − arc. 0 collapses to 4-way (corners vanish); 45 gives eight equal octants. Default 30 makes a square's corners narrower targets than its flat faces. Per-call override: pass corner_arc= to any directional primitive. 4-way mode ignores this (faces are always 90°).

### disguise_var

Allowed: str  
Default: `'disguise'`

Entity var holding a display-only, POV-gated disguise dict {name?, glyph?, glyphs?, color?, vars?}. Non-allied, non-omniscient viewers see the disguise (name/glyph/color + the `vars` overlay on the roster); the entity's own team and the GM see the real statblock. Mechanics always use the real vars.

Names a unit var: changing it renames that var on every unit of the system's matches.

### entity_description_action_format

Allowed: str  
Default: `"- **{name}**{?target?} (target: {target}){/?}{?description?}: {description}{/?}{?forbidden?} (can't use now: {forbidden}){/?}"`

One action in the description. Placeholders: `{name}`, `{target}` (the target type; empty for none), `{description}`, `{tags}`, `{path}` (where it lives in the vars), `{forbidden}` (what forbids the unit using it now, #234) and `{via}` (the vehicle, for an action a rider has through its seat).

### entity_description_action_visibility

Allowed: enum: all, allies, used  
Default: `'all'`

Which units' actions a channel with a team view (`!match bind pov=`) sees, in the description and in `!action list` / `!action info`: 'all' every unit's; 'allies' only its own team's units' (others list none); 'used' its own team's units' all, other units' only the actions that team has seen them use in this match (a successful use, while the team's view saw the unit as it began; recorded per team, so under fog a use out of sight stays unknown to that team; a unit copied or transferred in starts with none). A channel without a team view sees every action.

### entity_description_actions_format

Allowed: str  
Default: `'**Actions**\\n{items}'`

The description's action section; `{items}` is one entity_description_action_format line per action the viewer may see (entity_description_action_visibility).

### entity_description_data_format

Allowed: str  
Default: `'**Details**\\n{items}'`

The description's section of readable vars; `{items}` is the vars as an indented list. Which vars show: entity_description_shown_vars and entity_description_hidden_vars; `__` keys and action dicts never show (actions have their own section). A dict with a `description` text shows it after its key.

### entity_description_header_format

Allowed: str  
Default: ``'**{name}** (`{id}`){?description?}\\n*{description}*{/?}'``

The description's first section. Same syntax and placeholders as entity_info_format; `{description}` is the unit's `description` var (a disguise's own under a disguise).

### entity_description_hidden_vars

Allowed: str  
Default: `'@engine, description, slots, modifiers, overlays, action_changes, *.watchers, *.modifiers, *.action_changes, *.action_tags, *.exclude_inherited_action_tags, *.inner_tags, *.exclude_inherited_tags, *.glyph, *.glyphs, *.color, *.ascii_color, *.looks, *.sprite, *.sprites, *.sprite_variants, *.sprite_effects, *.sprite_mirror, *.sprite_mode, *.sprite_layer, *.corpse_sprite, *.corpse_sprites, *.legend, *.allowed_slots, *.sprite_label, *.sprite_fallback, *.sprite_label_color, *.sprite_label_background_color, *.sprite_label_per_line_size, *.sprite_label_split_after, *.sprite_label_split_min_length, *.sprite_label_split_scales_with_width, *.passives, *.grants, *.grants_unit_tags, mount_action_actor'`

A blacklist for the description's data section, comma-separated: a var path (`stats.secret_dc`) hides it and what lies under it; `*.<key>` hides that key at any depth; `@engine` hides every var a var-name rule names (hp, max_hp, initiative, team, tags, the footprint, the size vars, ...: the vitals, size and tag sections show those). `__` keys never show. The default hides how a unit is drawn and the records the engine reads (watchers, modifiers, held passives, grants, ...).

### entity_description_line_limit

Allowed: int, 1-1000 (-1 = unlimited)  
Default: `-1`

The most lines the description's data section prints; the rest are counted in a last bullet naming `!ent get`, which reads one var. -1 (default) = no limit: a long description takes several messages, and on Discord what passes reply_message_cap goes in an attached file (cut_output_attachment).

### entity_description_mount_format

Allowed: str  
Default: `'{?riding?}{riding}\\n{/?}{?riders?}**Riders**\\n{riders}{/?}'`

The description's mount section: `{riding}` is the entity_description_riding_format line of the vehicle the unit rides, `{riders}` one entity_description_rider_format line per rider the viewer can see (a rider hidden inside a vehicle shows only to its own team).

### entity_description_part_format

Allowed: str  
Default: ``'- {name} (`{id}`): HP {hp}/{max_hp}{?destroyed?}, destroyed{/?}'``

One body part in the description (the part's entity_info_format placeholders, plus {state}: `destroyed` for a destroyed part, else empty, and the {?destroyed?}...{/?} conditional).

### entity_description_parts_format

Allowed: str  
Default: `'**Parts**\\n{items}'`

The description's body-part section; `{items}` is one entity_description_part_format line per part the viewer can see (left out under a disguise).

### entity_description_passives_format

Allowed: str  
Default: `'Passives: {passives_csv}'`

The description's passive section (left out without passives, and under a disguise).

### entity_description_rider_format

Allowed: str  
Default: ``'- {name} (`{id}`) in seat {slot}: HP {hp}/{max_hp}'``

One rider of a vehicle in its description: the RIDER's entity_info_format placeholders plus `{slot}`.

### entity_description_riding_format

Allowed: str  
Default: ``'Riding: {name} (`{id}`) in seat {slot}: HP {hp}/{max_hp}'``

The line naming the vehicle a unit rides: the VEHICLE's entity_info_format placeholders (as the viewer sees it) plus `{slot}`.

### entity_description_sections

Allowed: str  
Default: `'header, vitals, size, statuses, tags, data, actions, passives, parts, mount, shares'`

The sections `!ent info <id>` prints, in this order: header, vitals, size, statuses, tags, data, actions, passives, parts, mount, shares. Each has its own entity_description\_&lt;section>\_format rule; a section with nothing to show (no statuses, sizes off, no readable vars) is left out. Drop a word to drop the section.

### entity_description_shares_format

Allowed: str  
Default: `'Shared: {items}'`

The description's line about the vars the unit holds as one with others (`!ent share`): `{items}` names each var the reader may read and the sharers the viewer can see (left out without any, and under a disguise).

### entity_description_shown_vars

Allowed: str  
Default: `''`

A whitelist for the description's data section: comma-separated var paths (`stats, inventory, gear.armor`); only these and what lies under them show. Empty (the default) = every var. entity_description_hidden_vars still applies inside them.

### entity_description_size_format

Allowed: str  
Default: `'Size: {size}{?size_class?} ({size_class}){/?}'`

The description's size section: `{size}` is the body's total, `{size_class}` its category (left out while size_enabled is off).

### entity_description_status_format

Allowed: str  
Default: `'- {name}{?stacked?} (level {stacked}){/?}{?duration?}, {duration} {turns_word} left{/?}{?description?}: {description}{/?}'`

One status in the description. Placeholders: `{name}` and the instance's fields (level, duration, its data; the definition's level entries at its level fill fields the instance lacks), so a `description` in the definition's data (`!status describe`) shows here, `{stacked}` (the level when above 1), and `{turns_word}` (`turn` for a duration of 1, else `turns`). A permanent status has no duration.

### entity_description_statuses_format

Allowed: str  
Default: `'**Statuses**\\n{items}'`

The description's status section; `{items}` is one entity_description_status_format line per status.

### entity_description_tags_format

Allowed: str  
Default: `'Tags: {tags}'`

The description's tag section: `{tags}`, or `{tags_sourced}` with where each tag came from.

### entity_description_vitals_format

Allowed: str  
Default: `'HP: {hp}/{max_hp}   Position: ({x},{y}){?map_shown?} on {map_shown}{/?} facing {facing}{?team?}   Team: {team_status}{/?}'`

The description's vitals section (entity_info_format's placeholders).

### entity_info_format

Allowed: str  
Default: ``'**{name}** (`{id}`)\\nHP: {hp}/{max_hp}   Position: ({x},{y}){?map_shown?} on {map_shown}{/?} facing {facing}{?team?}   Team: {team_status}{/?}\\n{?statuses?}Status: {statuses}\\n{/?}{?tags?}Tags: {tags_sourced}\\n{/?}{?passives_csv?}Passives: {passives_csv}\\n{/?}{?inventory?}Inventory: {inventory}\\n{/?}'``

Multi-line template for the short unit card, `!ent info <id> short` (plain `!ent info` prints the description, the entity_description\_\* rules). Same syntax as entity_line_format. Use \n for newlines. `{tags}` lists the unit's tags, `{tags_sourced}` the same with where each came from (a status, a container path, its team, its root, `engine`). For complete raw info regardless of template, use !ent dump.

### entity_line_format

Allowed: str  
Default: `'{name} ({id}): HP: {hp}/{max_hp} X,Y: {x},{y} facing {facing}{?statuses?} | {statuses}{/?}'`

Single-line template for an entity row (used in !list, !state). The default ends with the unit's statuses as the channel's view sees them ({statuses}: status_line_format per status, status_visibility_condition deciding which show). Placeholders: {key} substitutes a value; {?key?}...{/?} renders inner only if the key is present and truthy. Dotted paths supported: {inventory.sword.damage}. Built-in keys: id, name, x, y, facing, team, initiative, hp, max_hp, status_csv, statuses (each status with its level and duration, status_line_format), passives_csv, map (the unit's map), map_shown (the same, but empty while the match has one map), size / size_class (the body's total size and its category, empty while sizes are off). Any top-level entity var is also available by name. Use \n for newlines.

### entity_sprite_fallback

Allowed: enum: glyph, name_text  
Default: `'glyph'`

Images only: how a unit without a sprite of its own is drawn. 'glyph' (default): its map glyph as text (or the fallback_sprite when that is set). 'name_text': a sprite made of its name, drawn in name_text_color on name_text_background_color, each word on a line of its own ("Legendary Paladin" becomes two lines; a hand-written \n in the text breaks there and only there), at the largest size that fits the cell, a word too long cut with ... . It is then drawn like any sprite: the team tint and outline, sprite_mode on a multi-tile body (stretch draws it at the body's shape), a corpse greyed, overlays on top, the legend swatch. Its text is the unit's `sprite_label` var, else its name (a disguise's `sprite_label`, else its name, to a view it fools); a unit's `sprite_label_color` / `sprite_label_background_color` vars override the colours. A unit's `sprite_fallback` var (glyph / name_text) overrides this rule for it. Order: the unit's own sprite, then the name sprite, then fallback_sprite, then the glyph. The text map keeps the glyph.

### entity_visibility_condition

Allowed: str, a formula expression  
Default: `''`

Formula expression deciding whether an entity is visible to a team POV (a player channel). Truthy = visible, falsy = hidden. Bindings: self = the entity, pov_team = the viewing team. Empty (default) = everything visible. Omniscient views (host channels / !state full / !map full) bypass it. Malformed formula = treated as visible. Example: "is_part_of_team(self, pov_team) or not status_has(self, 'hidden')".

### event_log_enabled

Allowed: bool  
Default: `True`

Master switch for the structured event log (the combat log). When True (default), the engine records curated combat events at its chokepoints and the log() formula primitive appends custom entries; view with `!log`. False disables ALL logging (auto events and log()) — existing entries are kept but no new ones are added. The log is a separate store: it never changes command replies, only what `!log` shows.

### event_log_events

Allowed: str  
Default: `'death,revive,spawn,move,damage,healing,hp_change,status_added,status_removed,action_used,action_failed,say'`

Comma-separated list of which AUTO event types the engine records (subject to event_log_enabled). Default is all of them: death, revive, spawn, move, damage, healing, hp_change, status_added, status_removed, action_used, action_failed, say. Trim it to cut noise — e.g. drop `move` and `damage`/`healing` for a lifecycle-only log. Four more kinds are recorded only when listed: part_destroyed, segment_severed, watcher_fired, winner_declared. The `custom` type (from the log() primitive) is always allowed when logging is enabled and is not gated by this list.

### event_log_format

Allowed: dict  
Default: `{}`

Per-type render-template OVERRIDES for the event log, keyed by event type. A type with no override uses the engine's built-in default template; a type with neither renders as a compact key=value dump. Same placeholder syntax as entity_line_format ({key}, {?key?}...{/?}, dotted paths, \n). Each event's available fields are whatever the engine stored for it (see `!log` / the type's default template). Edit via `!log format <type> <template>` (NOT !system set — it's a structured value).

A child system merges its entries over its parent's.

### event_log_retention

Allowed: int, 0 or more (-1 = unlimited)  
Default: `2000`

Cap on the number of event-log entries kept. When the log exceeds this, the oldest entries are dropped. Default 2000. -1 = unlimited (memory grows with the match); 0 = nothing new is recorded. A lowered cap drops the older entries when the next one is recorded. A formula asking events() or event_count() for a time the log no longer reaches gets a ⚠️.

### event_recursion_limit

Allowed: int, 1-128 (capped by the bot owner's ceiling)  
Default: `64`

Max nesting depth for the custom event bus (emit). A handler fired by an event may itself emit; this caps the chain so a handler that re-emits its own event can't loop forever. Beyond the limit, further emit() calls in the chain are suppressed (a single warning is logged). Mirrors var_hook_recursion_limit.

### extra_turn_message_format

Allowed: str  
Default: ``"It is now **{name}**'s extra turn (id `{id}`)."``

The line `!turn next` ends with when the turn it starts is an extra turn (`!turn grant`, grant_turn), with the placeholders of turn_start_message_format. A channel whose view can't see the unit gets turn_start_hidden_message_format instead. Empty = no line.

### extra_turn_passives

Allowed: bool  
Default: `True`

Whether an extra turn (`!turn grant`, grant_turn) fires the on_turn_start / on_turn_end passives of its unit (global, team and own) and the tiles' and zones' turn time hooks. A passive's own `extra_turns` setting (`extra_turns=on|off` when added, `!passive extra_turns`) overrides this for that passive. Every formula can read the `extra_turn` binding (True during an extra turn) to tell the two apart.

### extra_turn_schedules

Allowed: bool  
Default: `False`

Whether an extra turn counts down its unit's turn schedules (schedule_on) at its start, as a regular turn does. Off by default: a schedule counts the unit's regular turns.

### extra_turn_skip_warning

Allowed: bool  
Default: `True`

Whether a skipped extra turn (extra_turn_skippable) adds a ⚠️ naming the skip statuses whose turn tick it didn't run: their duration wasn't reduced, since a status ticks on extra turns only with `extra_turn_ticks true` (or extra_turn_status_ticks on). A status without a turn tick adds no warning. False = no warning.

### extra_turn_skippable

Allowed: bool  
Default: `True`

Whether a unit holding a `skips_turn` status loses an extra turn too (on, default: the skip fires on_turn_skipped and the statuses that tick on extra turns tick, as for a skipped regular turn). Off = an extra turn ignores skip statuses.

### extra_turn_status_ticks

Allowed: bool  
Default: `False`

Whether an extra turn ticks its unit's statuses at turn_start / turn_end (off by default: a poison counting down per turn doesn't run down faster for a unit granted more turns). A status whose data holds `extra_turn_ticks` (true / false; `!status data <name> extra_turn_ticks true`, per level too) overrides this for that status. A stun with `skips_turn` paired with `extra_turn_ticks true` wears off one turn sooner when its unit is granted an extra turn it then can't take.

### fallback_sprite

Allowed: str  
Default: `''`

Sprite KEY used when an entity/tile/zone resolves no sprite of its own (and no facing-mirror). Empty = no fallback (the surface renders the glyph as text instead). A system-wide 'unknown object' placeholder sprite.

### flanking_min_angle

Allowed: int, 0-180  
Default: `135`

Degrees two attackers must be apart, seen from the target's body centre, to flank it in angle mode (flanking_angle). 180 = only exactly opposite; 135 (default) also counts e.g. north + south-east; 90 = any quarter turn. Bearings to a multi-tile target are corrected for its shape (side_hit_hitbox_mode).

### flanking_mode

Allowed: enum: angle, line  
Default: `'angle'`

What flanking(target, a, b) checks when no mode is passed. `angle` (default): seen from the target's body centre, a and b are at least flanking_min_angle degrees apart (flanking_angle). `line`: the line between a's and b's centres crosses the target's body through two opposite sides or corners, the D&amp;D rule (flanking_line).

### fog_enabled_by_default

Allowed: bool  
Default: `False`

Whether fog of war is on for a map that doesn't set its own fog map var (map_fog_var, default `fog`). Read live: changing it reaches every such map. `!match fog on|off [map=]` sets a map's own value, which this rule no longer changes. Default False — fog is opt-in.

### fog_glyph

Allowed: str  
Default: `'?'`

Single character painted over every cell the POV team can't see when fog is on — drawn on TOP of terrain/zone glyphs so unseen cells read as fog, not as their real contents. Empty string = no overlay (unseen cells just render blank '.'). Only the first character is used.

### fog_los

Allowed: bool  
Default: `False`

Whether the auto-fog feature factors LINE OF SIGHT in (in addition to range). False (default): fog is range-only — a cell is seen if any alive team member is within vision radius. True: a member must ALSO have an unobstructed line (no opaque cell between) — walls hide what's behind them, the map shows fog_glyph there, and explored memory only records cells actually seen. System-wide because a system either models sightlines or it doesn't; whether a given match is foggy is the per-match !match fog toggle. The raw has_los / can_see / team_sees\_\* primitives work regardless of this rule.

### fog_memory_enabled_by_default

Allowed: bool  
Default: `False`

Whether fog MEMORY is on for a map that doesn't set its own memory map var (map_fog_memory_var, default `fog_memory`); read live. `!match fog memory on|off [map=]` sets a map's own value. Default False — explored fog resets to current vision each time (no memory). Memory has no effect unless fog itself is on for that map.

### fog_memory_mode

Allowed: enum: full, terrain  
Default: `'full'`

What a REMEMBERED cell (explored but not currently in vision) shows, when fog memory is on. 'full' (default): everything currently there, including live entities — memory = 'once seen, stays visible'. 'terrain': only static features (tiles, zones, corpses) are remembered; LIVE entities still require current vision, so you can't track moving units through explored-but-unwatched areas (classic fog of war). Currently-visible cells always show everything regardless.

### fog_opacity

Allowed: int, 0-100  
Default: `60`

Opacity (0-100 percent) of the graphics fog overlay over unseen cells. 100 = fully hides what's underneath; lower = translucent haze. Only used by render_scene (fog_glyph drives text fog).

### fog_range_mode

Allowed: enum: euclidean, manhattan, square_radius  
Default: `'square_radius'`

Distance metric for fog vision. 'square_radius' (default, Chebyshev — a radius-N square, max(|dx|,|dy|)&lt;=N); 'manhattan' (|dx|+|dy|&lt;=N, a diamond); 'euclidean' (dx^2+dy^2&lt;=N^2, a disc). Same family as the distance() formula modes.

### fog_sprite

Allowed: str  
Default: `'fog_default'`

Sprite KEY drawn over every cell the POV team can't see (the graphics analog of fog_glyph), at fog_opacity. Default `fog_default` (sprites/fog_default.png). Empty, or a key with no PNG = the surface darkens unseen cells at fog_opacity instead.

### fog_vision_radius_var

Allowed: str  
Default: `'fog_vision_radius'`

Entity var name holding each unit's vision radius for fog. A team sees every cell within this many cells (per fog_range_mode) of any alive member; a fraction is rounded down. Missing, or no number = radius 0 (sees only its own cell) — set a sensible default with `!defvar add fog_vision_radius <n>`.

Names a unit var: changing it renames that var on every unit of the system's matches.

### footprint_height_var

Allowed: str  
Default: `'footprint_h'`

Entity-var name holding an entity's footprint HEIGHT in cells (default var 'footprint_h'). Absent / &lt;1 means height 1.

Names a unit var: changing it renames that var on every unit of the system's matches.

### footprint_width_var

Allowed: str  
Default: `'footprint_w'`

Entity-var name holding an entity's footprint WIDTH in cells (default var 'footprint_w'). Absent / &lt;1 means width 1. Read in formulas as entity[X].footprint_w (or whatever you name it).

Names a unit var: changing it renames that var on every unit of the system's matches.

### formula_cell_limit

Allowed: int, 1-1000000 (capped by the bot owner's ceiling)  
Default: `100000`

Maximum number of cells one geometry query in a formula may generate or walk: cells_in_burst / \_rect / \_cone / \_line, entities_in_rect / \_cone, and every sight line (has_los, raycast, first_opaque, entities_on_los, entities_in_line_ignorelos / \_until, can_see\*). Shapes and lines are cut to the map before they are walked (cells off the map are never visited), so this caps a large area on a large map: a full burst over a 500x500 grid is 250000 cells. Default 100000 (a 316x316 area); the bot owner's ceiling (`!owner ceiling`) caps how high a server may set it.

### formula_function_recursion_limit

Allowed: int, 1-256 (capped by the bot owner's ceiling)  
Default: `64`

Maximum call depth for user-defined formula functions (see !func). A function may call other functions (or itself); if the nested-call depth exceeds this limit the call raises a FormulaError instead of blowing Python's stack. Default 64 is ample for legitimate composition/recursion; hitting it almost always means an unbounded recursive function.

### formula_loop_limit

Allowed: int, 1-100000 (capped by the bot owner's ceiling)  
Default: `10000`

Maximum total iterations across all for-loops in a single formula evaluation. Loops over entities_within / cells_in_burst / etc. are bounded so a runaway loop-within-a-loop can't hang the bot. Default 10000 is ample for any realistic spell area; hitting it likely means an O(n²) pattern on a large board. Each iteration of any for-loop counts toward the total, and so does each call of a `!func` (one that calls itself twice doubles at every level).

### formula_size_limit

Allowed: int, 1-1000000 (capped by the bot owner's ceiling)  
Default: `100000`

Maximum length of a string or list a formula may build with `*` or `+` (e.g. 'ab' \* n, [0] \* n, s + s). Guards against `'a' * 10**10` (a multi-gigabyte allocation from one inline `$()` arg). Integers are separately capped at the size Python can still print and save (its int-to-string digit limit), so `9**9**9` is refused instead of computed for hours.

### formula_text_visibility

Allowed: enum: all, host  
Default: `'all'`

Who reads the formula text the GM wrote: function bodies (`!func`, `!help function`), passives (`!passive`, `!gpassive`, `!defpassive`, `!state`), status ticks, hooks and `_unless` formulas (`!status info`), action bodies (`!action info`), schedules, tile and zone hooks and block / opaque conditions (`!tile info`, `!zone info`), the formulas inside templates (`!template show` / `diff`) and the formula-valued rules (`!help rule`, `!system info` / `diff`, a history diff, `rule_get` in `$()`). 'all' (default) = everyone. 'host' = a caller who is neither an administrator nor a host of the channel's match sees names, triggers and signatures with each formula shown as `(hidden)`, so a trap passive or a boss's damage function stays the GM's. Read from the channel's match, else the channel's default system. It covers the raw reads too (`!ent dump`, `!find ... show:`, `!team get`, `!defvar list`, `!map cell`, `!mount info`), the command history (a formula command's label shows its root and subcommand) and the errors a hidden formula raises. Alias expansions and macro bodies are command lines and stay readable where they are now. A `$()` argument reads any stored value, formula text included: `inline_args_access host` closes that route, as it does for fog.

### friendlyfire

Allowed: bool  
Default: `False`

Whether attacks can hit allies. False (default) means same-team entities are not legal targets; True means anyone can be targeted, friend or foe. This is consulted by the is_attackable(a, b) formula function — passives that gate on 'can A attack B' should use is_attackable rather than is_hostile so they pick up changes to this rule automatically. is_hostile(a, b) remains a pure same/different-team check regardless of this rule, so formulas that want the strict ally-vs-enemy distinction (e.g. healing only hostiles) still behave the same.

### group_turn_message_format

Allowed: str  
Default: `'⏩ An extra turn for {units}{?several?}, together: any of them acts, in any order{/?}.'`

The line naming a group extra turn as it starts (#653). Placeholders: {units} (the units' names, as the channel's view sees each; a unit it can't see is left out), {count}, {several} (empty when the view sees one unit, so `{?several?}...{/?}` words it for more), {team}, {round}. Empty = no line; a view seeing none of the units gets turn_start_hidden_message_format.

### group_turn_side_hooks

Allowed: bool  
Default: `False`

Group extra turns (#653: `grant_turn(['a', 'b'])`, `!turn grant a,b`, `group:<name>`): whether on_side_start / on_side_end passives fire for a group extra turn (off by default: a group turn is a few units acting together, not a side's turn). A passive's own `group_turns` setting (`group_turns=on|off` when added, `!passive group_turns`) overrides this for that passive.

### healing_breakdown_visibility

Allowed: str  
Default: `'hosts'`

#359: who reads {breakdown} in healing_message_format; as damage_breakdown_visibility (own: the receiver's and the giver's teams).

### healing_component_floor

Allowed: str  
Default: `'0'`

The least a pool's healing can come to; as damage_component_floor.

### healing_default_pool

Allowed: str  
Default: `'@hp'`

The var a healing component without a `pool` raises; as damage_default_pool.

### healing_group_message_format

Allowed: str  
Default: `"💚 {actor}'s {action}: {targets}."`

#422: the grouped healing line; as damage_group_message_format.

### healing_group_target_format

Allowed: str  
Default: `'{name} +{total}{?surplus?} ({surplus} over){/?}{?hits?} ({hits} hits){/?}'`

#422: one target's piece of a grouped healing line; as damage_group_target_format.

### healing_message_format

Allowed: str  
Default: ``'💚 **{name}** (`{id}`) recovers {effective}{?surplus?} ({surplus} over){/?}{?healing_giver?} from {healing_giver}{/?}.'``

The line a healing packet prints (heal, `!ent heal`) unless it is quiet or the call gives its own `message=`; as damage_message_format, with {healing_received.&lt;pool>}, {healing_gained.&lt;pool>} and {healing_giver}; {effective} names each pool by its var (`9 hp and 3 stamina`) and {surplus} is the overheal a clamp stopped.

### healing_rounding

Allowed: enum: ceil, floor, round  
Default: `'floor'`

How a pool's healing is rounded when it is written; as damage_rounding.

### healing_step_default_filter

Allowed: str  
Default: `'not true_healing'`

The tag filter of a healing step without one; as damage_step_default_filter, for `true_healing`.

### hidden_rider_grants_vision

Allowed: bool  
Default: `False`

Whether a hidden rider (passenger in a region-less slot, tucked inside the vehicle) adds to its team's vision and fog reveal. Default False (symmetric with being hidden from the map); the vehicle's own vision still applies. An explicit per-entity can_see query on the rider is unaffected.

### hit_location_aim_weight

Allowed: number  
Default: `3`

Default multiplier applied to the aimed part's weight in hit_location() when an aim is given (biases toward it without guaranteeing — a 0-weight side stays 0, so you can't hit what isn't exposed). Per-call override via aim_weight; aim_bonus adds a flat amount instead/as well (for attacks that reach a normally-unexposed side, e.g. a boomerang).

### hit_location_mode

Allowed: str  
Default: `'weighted'`

Default mode for hit_location(): `weighted` rolls a body part using each part's per-side hit_weights table (the doc's front/right/left/rear chance columns, keyed by side_hit's names front/back/left_side/right_side); `uniform` gives every part equal odds. Per-call override via the mode argument.

### hook_chain_limit

Allowed: int, 1-1000000 (capped by the bot owner's ceiling)  
Default: `1000`

Max hook formulas in one chain: a passive, a tile / zone hook, a status hook, an event handler, a damage step, a vehicle's death effect or a kill() in a formula, and every one of them it sets off in turn. The recursion limits (var_hook_recursion_limit, status_hook_recursion_limit, event_recursion_limit, ...) bound how deep a chain nests, but a hook that sets itself off twice doubles the work at every level (an on_var_changed passive writing two vars never ended, with the bot frozen for every server). Past this count the chain's later hooks don't run (what set them off still applies), with one warning in the reply and on the bot's console. Hooks one after another (a round's hooks on 500 units) are chains of their own.

### hook_output_lines

Allowed: enum: all, none, with_result  
Default: `'all'`

Which `⚙️ ... fired` lines passives, tile and zone hooks, status ticks and status definition hooks print, and which `watcher ... fired` lines a watcher prints (#215). `all` (default): every one, as a GM reads them while building. `with_result`: only a formula that returned a value (its `→ value` line). `none`: no fired lines; a table plays with say() lines alone. What a hook says, deals or kills prints right under its fired line. A formula's error or crash (`⚠️ ... FAILED`, `CRASHED`) shows under every value; under `none` it is a private line, shown only to a host reading a channel without a team view (else held for that host's next command there, as say(private=True) is). A match with a GM channel (`!match bind gm`) sends errors there, whatever this says.

### host_reveal_warning

Allowed: bool  
Default: `False`

Whether a host's command in a channel with a team POV (one players read) ends with a ⚠️ when it names a unit that view hides: `!ent dump`, `!ent diff`, `!part info`, `!status`, `!turn set` and the other commands taking a unit id still run for a host (to reveal something on purpose), and their reply may show the unit to the players there. Off (default) = no warning. A player's command refuses a hidden unit like a missing one either way.

### hp_var

Allowed: str  
Default: `'hp'`

Variable name in entity vars used as hit points (e.g. 'hp', 'hull').

Names a unit var: changing it renames that var on every unit of the system's matches.

### initiative_reroll_each_round

Allowed: bool  
Default: `False`

When on, every unit in the turn order rolls a new initiative from initiative_roll_formula as each round starts (round 1 included), before the round's order is sorted, so the round runs in the new order. Under ATB, which has no rounds, nothing rerolls.

### initiative_roll_formula

Allowed: str, a formula expression  
Default: `''`

The expression `!turn roll` (and initiative_reroll_each_round) evaluates per unit for its new initiative (the var turnorder_var names), with self = the unit: `roll('1d20') + entity[self].dex`. A result that isn't a whole number, or a formula that fails, leaves that unit's initiative as it was, with a ⚠️. Empty (the default): `!turn roll` is refused and nothing rerolls.

### inline_args_access

Allowed: enum: all, host  
Default: `'all'`

Who may use inline `$(...)` formula arguments in commands. `all` (default) = anyone, as designed. `host` = only hosts; a non-host's command containing a `$()` token is REFUSED. Inline `$()` evaluates read-only formulas with NO POV/fog filtering (it reads raw entity vars, e.g. `$(entity[boss].hp)`), so in a FOG-OF-WAR / hidden-information match set this to `host` to stop players probing hidden data through `$()` — the same reason you'd tighten `ent dump` / `find` via command_access. No-op on an open match (no owner), a single-operator / auto-approve surface, or for hosts.

### kill_hook_recursion_limit

Allowed: int, 1-64 (capped by the bot owner's ceiling)  
Default: `16`

How deep on_kill passives may nest (a kill made by an on_kill passive whose own kill fires on_kill again, a revive-and-kill loop): past it the deaths still happen but fire no on_kill, with one warning (L71: the loop ran until Python's own limit and left the victim dead in the unit list).

### last_turn_scratch_var

Allowed: str  
Default: `'last_turn'`

#243: where turn_scratch_var's contents go as the unit's next own turn starts ("can't take cover two turns in a row" reads it). Written only when the unit holds this var already. Empty = off.

### lifetime_tick_formula

Allowed: str, a formula expression  
Default: `'expires_in - 1'`

#117: the new `expires_in` of a zone or tile at each countdown (lifetime_when). Bindings: `expires_in`, and zone_name / zone_map or tile_x / tile_y / tile_map; self is unbound. A result that isn't a number leaves the count as it was, with a ⚠️.

### lifetime_when

Allowed: enum: never, round_end, round_start, turn_end, turn_start  
Default: `'round_end'`

#117: when zones and tiles holding a number `expires_in` in their data count down: at each round's end (default), each round's start, each turn's end or start (every unit's turn, the moments the time hooks fire), or never. Counting is plain: `expires_in: 1` placed during a round ends at that round's end. Under ATB there are no rounds, so the round words never count. At 0 or less the thing expires: its `on_expire` hook fires (self unbound; zone_name / zone_map, or tile_x / tile_y / tile_map), then, unless the hook removed it or set expires_in above 0 again, a zone is deleted and a tile's data cleared (the cell shows its ground again), and `expires_into` (#404) puts its successor there: a zone of that zone definition on the same cells (same owner, #358), or that tile template placed on the cell. A ground cell without data never expires.

### line_kinds

Allowed: dict  
Default: `{}`

Named line kinds (#107): name -> what stops a line of that kind, one of `sight` (opacity), `move` (what blocks a walk), `tag:<filter>` (a cell whose tile, or a zone covering it, has tags matching the filter) or `when:<expression>` (true = the cell stops the line; self = the caster, tile_x / tile_y / tile_map bound). `los=<name>` on the area builders, the line searches, has_los / raycast / first_opaque and the shape grammar reads it: `radiation: tag:lead` passes a thin wall and stops at the lead one. Units never stop a line. Merged entry by entry down a system chain. Edit with `!system linekind`.

A child system merges its entries over its parent's.

### los_corner_mode

Allowed: enum: open, permissive, strict  
Default: `'permissive'`

How a line of sight that runs exactly through a grid CORNER (diagonally between four cells) is judged. 'permissive' (default): blocked only when BOTH cells flanking the corner are opaque (an 'X' of two walls) — a lone diagonal pillar does NOT cast a shadow. 'strict': any single opaque cell touched at the corner blocks (isolated pillars shadow their diagonal). 'open': corner touches never block (a sightline may slip between two diagonal walls). Only affects exact-diagonal corners; cells the line passes through normally always block.

### macro_recursion_limit

Allowed: int, 1-128 (capped by the bot owner's ceiling)  
Default: `20`

Max depth of nested `!macro run` / `!run` calls (a macro line or script line that runs another macro or script, counted as one stack). Guards against self/mutually-recursive macros and scripts exhausting the Python stack — the step limit can't, since a nested run costs one step of macro_step_limit's 10,000. The run aborts with an error when exceeded.

### macro_repeat_limit

Allowed: int, 0-10000 (capped by the bot owner's ceiling)  
Default: `1000`

Max iterations a single `repeat N` block in a macro will run (N is clamped to this). Guards against a typo'd huge count.

### macro_step_limit

Allowed: int, 1-100000 (capped by the bot owner's ceiling)  
Default: `10000`

Hard backstop on the TOTAL work a single `!macro run` may do — command lines dispatched PLUS `repeat` loop iterations (across all loops/branches). Charging loop iterations too stops a nested `repeat` over an empty/directive-only body from hanging the bot; the run aborts with an error when exceeded.

### map_background_mode_var

Allowed: str  
Default: `'background_mode'`

Map var holding each map's background mode (stretch / tile / center). A map without the var uses the background_mode rule, read live, so a system edit reaches every map that hasn't set its own value. Set per map with `!map var set <path> <value> map=<name>` (or the command that writes it). Changing this rule renames the var on every map.

### map_background_var

Allowed: str  
Default: `'background'`

Map var holding each map's background sprite key (`!map background`). A map without the var uses the background_sprite rule, read live, so a system edit reaches every map that hasn't set its own value. Set per map with `!map var set <path> <value> map=<name>` (or the command that writes it). Changing this rule renames the var on every map.

### map_border_color_var

Allowed: str  
Default: `'border_color'`

Map var holding each map's grid border colour (`!map border color`). A map without the var uses the border_color rule, read live, so a system edit reaches every map that hasn't set its own value. Set per map with `!map var set <path> <value> map=<name>` (or the command that writes it). Changing this rule renames the var on every map.

### map_border_opacity_var

Allowed: str  
Default: `'border_opacity'`

Map var holding each map's grid border opacity 0-100 (`!map border opacity`). A map without the var uses the border_opacity rule, read live, so a system edit reaches every map that hasn't set its own value. Set per map with `!map var set <path> <value> map=<name>` (or the command that writes it). Changing this rule renames the var on every map.

### map_borders_var

Allowed: str  
Default: `'borders'`

Map var holding each map's grid borders switch (on / off; `!map border on|off`). A map without the var uses the show_borders rule, read live, so a system edit reaches every map that hasn't set its own value. Set per map with `!map var set <path> <value> map=<name>` (or the command that writes it). Changing this rule renames the var on every map.

### map_coords

Allowed: bool  
Default: `True`

Coordinate rulers on the map. ASCII: column numbers above the map, their digits stacked top to bottom (so a two-digit column number fits a one-character cell), and row numbers in a margin on the left. Graphics: x / y labels along the top and left edges. Both follow the viewport window. Per-match override: `!map coords on|off|clear`; one render: `!map coords=off`.

### map_delete_mode

Allowed: enum: kill, refuse  
Default: `'refuse'`

What `!map remove` does with units still on the map. 'refuse' (default) lists them and deletes nothing; 'kill' runs the kill function (default_kill_function_effects + the death pipeline) on each, then deletes the map. Either way the map's tiles, zones, corpses and fog memory go with it.

### map_effects_var

Allowed: str  
Default: `'sprite_effects'`

Images only: map var holding the map's own effects (#696, `!map effect`, `!help effects`), drawn over the finished picture: a night tint, a sepia flashback, a red alert. An object of named effect records or a list; the ones that change colours apply (tint, blend, hue, saturation, greyscale, brightness, contrast, invert). A record's `condition` is an expression with `pov_team` (the view's team) and `data` (the map's vars) bound: `match.hour >= 20`, `data.weather == 'storm'`. The coordinates, the legend, previews and void cells stay as they are. `default_map_vars` can give new maps effects. Changing this rule renames the var on every map.

### map_fog_memory_var

Allowed: str  
Default: `'fog_memory'`

Map var holding each map's fog memory switch (on / off; `!match fog memory on|off`). A map without the var uses the fog_memory_enabled_by_default rule, read live, so a system edit reaches every map that hasn't set its own value. Set per map with `!map var set <path> <value> map=<name>` (or the command that writes it). Changing this rule renames the var on every map.

### map_fog_var

Allowed: str  
Default: `'fog'`

Map var holding each map's fog of war switch (on / off; `!match fog on|off`). A map without the var uses the fog_enabled_by_default rule, read live, so a system edit reaches every map that hasn't set its own value. Set per map with `!map var set <path> <value> map=<name>` (or the command that writes it). Changing this rule renames the var on every map.

### map_ground_var

Allowed: str  
Default: `'ground'`

Map var naming the map's default ground (#472, `!map ground <template|none>`): a tile template every cell reads as its template when its tile data names none (an ocean map, a cave floor), with no tile stored per cell. The cell then shows the template's look and takes its block, opaque, tags, grants and movement hooks (on_enter / on_exit / on_stop), as a placed tile would; tile_get / tile_has read its data on a cell without tile data. Turn and round hooks are left out (every cell of the map would fire them each turn): a template holding one is refused as ground, and one added later never fires from ground. `default_map_vars` can give new maps a ground. Changing this rule renames the var on every map.

### map_hidden_layers_var

Allowed: str  
Default: `'hidden_layers'`

Map var holding each map's hidden render layers, a list of zones / tiles / entities / fog (`!map layer`). A map without the var hides none. Set per map with `!map var set <path> <value> map=<name>` (or the command that writes it). Changing this rule renames the var on every map.

### map_image_descriptions

Allowed: bool  
Default: `True`

Whether a map image posted to Discord carries a description in words for screen readers (#697): the map and the window shown, then the units (names, teams, cells), corpses, zones and tiles the channel's view draws, then the cells under fog, at most 1,024 characters. `!map scene describe` prints it.

### map_legend_by_default

Allowed: bool  
Default: `False`

Whether NEW matches start with the auto-legend on (a glyph->meaning key under the map covering the entities / tiles / zones / fog actually visible in the current view). Toggle live with `!map legend on|off`; force per render with the `!map legend=on` / `legend=off` option.

### map_nested_vehicle_moves_var

Allowed: str  
Default: `'nested_vehicle_moves'`

Map var holding whether on_map_vehicle_moved reaches a map nested more than one level inside the moving unit (on / off). A map without the var uses the nested_vehicle_moves rule. Changing this rule renames the var on every map.

### map_render_mode

Allowed: enum: image, text  
Default: `'text'`

How a plain `!map` and the map auto-update board draw a match of this system: 'text' (default, the ASCII map) or 'image' (a rendered PNG, on a surface that can post one: Discord with Pillow; the CLI and the harness stay ASCII). A match's own `!map mode text|image` overrides it; `!map mode default` follows the rule again. `!map image` posts one image either way.

### map_resize_shrink_mode

Allowed: enum: block, kill  
Default: `'block'`

What `!map resize` does when shrinking would push a live entity outside the new grid (after the anchor shift). 'block' (default) refuses the whole resize and lists the entities in the way — nothing changes. 'kill' runs the configured kill function (default_kill_function_effects + the corpse/delete death pipeline) on each out-of-bounds entity, then completes the resize. Out-of-bounds TILES and CORPSES are dropped and zone cells clipped either way (only entities trigger block).

### map_shift_empty_zones

Allowed: enum: keep, remove  
Default: `'remove'`

What becomes of a zone whose last cell a scroll (`!map shift`, map_shift()) slides over the edge. 'remove' (default): the zone goes, so a long chase leaves no empty names behind. 'keep': it stays without cells, its data and hooks ready to be placed again.

### map_tags_var

Allowed: str  
Default: `'tags'`

Map var holding each map's tags (`underground`, `holy_ground`), a list read with map_tags / map_has_tag / maps_with_tag. Units on a map don't take its tags. Set with `!map var set tags <tag,tag> map=<name>`. Changing this rule renames the var on every map.

### map_unseen_var

Allowed: str  
Default: `'unseen'`

Map var holding how a map shows to a team that hasn't seen it (show / blank_named / blank_unnamed / hidden, `!map unseen`). A map without the var uses the unseen_map_display rule, so a system edit reaches every map that hasn't set its own value. Changing this rule renames the var on every map.

### map_vehicle_corpses

Allowed: enum: eject, lose  
Default: `'eject'`

When map_vehicle_death_map destroys a dead unit's inner maps: 'eject' (default) puts the corpses of the units that died in its death (from a death effect or with the map) on the cells nearest the unit's body that no living unit covers (several may share a cell; one with no room is lost with a ⚠️), where a medic or looter can reach them; 'lose' deletes them with the map. Corpses already on the maps follow map_vehicle_existing_corpses. A unit's `__map_vehicle_corpses` var (eject / lose) overrides the rule.

### map_vehicle_death_effect

Allowed: str, a formula program  
Default: `''`

Default death effect for the occupants of a dying map vehicle (see map_vehicle_death_effect_var); empty = nothing, so the occupants are only ejected (or die with a destroyed map).

### map_vehicle_death_effect_var

Allowed: str  
Default: `'map_vehicle_death_effect'`

Unit var holding a map vehicle's death effect: a formula program run once per occupant of its inner maps when it dies (self = the occupant, map_vehicle bound, in turn order). An occupant's own `__map_vehicle_death_effect` var replaces the vehicle's; without either, map_vehicle_death_effect applies.

Names a unit var: changing it renames that var on every unit of the system's matches.

### map_vehicle_death_map

Allowed: enum: destroy, wreck  
Default: `'destroy'`

What happens to the maps a unit carries (`!map attach`) when it dies: 'destroy' (default) deletes them, and every occupant that wasn't ejected dies with them; 'wreck' keeps them as ordinary maps, runs the wreck formula once (map_vehicle_wreck_var / map_vehicle_wreck_formula), and a revive of the unit re-attaches them. A unit's `__map_vehicle_death_map` var (destroy / wreck) overrides the rule. Before either, each occupant's death effect runs (map_vehicle_death_effect), on_map_vehicle_death fires, and the survivors are ejected to the free cells nearest the unit's body on its map (one with no room stays, with a ⚠️). A map var `__delete_when_empty` set to true deletes a map once no living unit is on it (checked after each command).

### map_vehicle_existing_corpses

Allowed: enum: eject, lose  
Default: `'eject'`

When map_vehicle_death_map destroys a dead unit's inner maps: what happens to the corpses that were already lying on them before it died (map_vehicle_corpses covers the ones its death makes). 'eject' (default) puts them on the cells nearest the unit's body that no living unit covers, after the new dead; 'lose' deletes them with the map. A wreck (map_vehicle_death_map wreck) keeps every corpse on it. A unit's `__map_vehicle_existing_corpses` var (eject / lose) overrides the rule.

### map_vehicle_wreck_formula

Allowed: str, a formula program  
Default: `''`

Default wreck formula (see map_vehicle_wreck_var); empty = nothing.

### map_vehicle_wreck_var

Allowed: str  
Default: `'wreck_formula'`

Unit var holding a map vehicle's wreck formula: a program run once on each inner map kept as a wreck (map_vehicle_death_map wreck), right after the survivors leave, with that map as the formula's map (tile_set etc. need no map=) and map_vehicle bound. Without the var, map_vehicle_wreck_formula applies.

Names a unit var: changing it renames that var on every unit of the system's matches.

### map_void_blocks_sight_var

Allowed: str  
Default: `'void_blocks_sight'`

Map var holding whether the map's void cells block sight (on / off). A map without the var uses the void_blocks_sight rule. Changing this rule renames the var on every map.

### map_void_occupied_mode

Allowed: enum: kill, refuse  
Default: `'refuse'`

What `!map void add`, `!map shape` and void_add do when a unit covers a cell turning void. 'refuse' (default): nothing changes and the reply names the units. 'kill': they are killed (the configured kill function and death pipeline), their corpses going with the cell; this asks for `confirm` first, as dropping tile data, corpses or zone cells on the new voids does.

### match_cell_limit

Allowed: int, 1-4000000 (-1 = unlimited) (capped by the bot owner's ceiling)  
Default: `1000000`

Largest total area (width x height summed over every map) a match may have. `!map new`, `!map copy` and a growing `!map resize` are refused past it, naming the current total. max_grid_dimension still bounds each map's sides. Every map is saved and copied into each undo snapshot, so this keeps one match from growing without bound. Capped by the bot owner's ceiling (`!owner ceiling`, default 4000000).

### match_start_message_format

Allowed: str  
Default: `''`

The line the match's first `!turn next` prints, ahead of round 1's line (under ATB, ahead of the first turn). Placeholders as round_start_message_format: {round}, {match}, {match.&lt;path>}. Empty (the default) = no line.

### max_entities_per_match

Allowed: int, 0 or more (-1 = unlimited)  
Default: `-1`

The most units a match may hold at once (-1 = no limit, the default). Every unit counts: body parts and snake segments too, corpses not. Each way a unit is made is refused at the limit: `!ent add`, summons, template spawns, clones, copies, transfers arriving from another match and revives. summon_event_limit resets with every command, so a passive summoning one unit per turn stays under it forever; this cap stops that.

### max_grid_dimension

Allowed: int, 1-1000 (capped by the bot owner's ceiling)  
Default: `500`

Largest width or height a grid may have, checked by `!match new` (against the new match's system) and `!map resize`. A full map render costs width x height cells (1500x1500 is ~0.45 s and 4 MB of text on the CLI / gui.py), so a typo'd size would stall the bot. Capped by the bot owner's ceiling (`!owner ceiling`, default 1000).

### max_hp_var

Allowed: str  
Default: `'max_hp'`

Variable name in entity vars used as maximum hit points (e.g. 'max_hp', 'max_hull').

Names a unit var: changing it renames that var on every unit of the system's matches.

### max_maps_per_match

Allowed: int, 1-1000 (capped by the bot owner's ceiling)  
Default: `100`

#509 / #615: the most maps a match may hold. `!map new` (and `from=<prefab>`), `!map copy`, a template spawn or clone that rebuilds carried maps and a prefab stamp carrying maps are refused past it, a spawn or stamp counting every map it would add before it adds any. Lowering it keeps the maps a match already has. Capped by the bot owner's ceiling (`!owner ceiling`, default 1000).

### modifier_op_order

Allowed: str  
Default: `'add,inc%,more%,set,min,max'`

Tiebreak order for DIFFERENT ops that land on the same effective priority — the comma-separated op sequence applied within a tier. Ops not listed sort last (then by source order).

### modifier_op_priority

Allowed: str  
Default: `'add:500,inc%:400,more%:300,set:200,min:100,max:0'`

Per-op priority OFFSETS, added to each modifier's own `priority` to get its effective priority. Modifiers fold HIGHEST effective priority first (as passives run and shield pools drain); same-op modifiers in a tier combine naturally (add→sum, inc%→sum, more%→product, set→last, min→floor, max→cap). The defaults reproduce the classic ((base+Σadd)×(1+Σinc%))×∏(1+more%) then set/clamp. Format `op:offset,op:offset` (an unlisted op offsets 0).

### modifier_sources

Allowed: str  
Default: `'equipped'`

Comma-separated vars roots walked for `modifiers` bundles when computing effective stats — so an item under one of these containers contributes its modifiers, while the same item in `inventory` does not (equip = move it under a scanned root). Status instances and a direct `entity.modifiers` slot are ALWAYS scanned on top of these. Per-entity override: the `__modifier_sources` var (replaces this list) and/or `__modifier_sources_add` var (extends it).

### modifier_stack_groups

Allowed: dict  
Default: `{}`

Typed modifier stacking (#640): group name -> {tags, not_tags, pick}. A modifier record joins a group when its tags match the group's `tags` filter and none of `not_tags`; among a group's records apply_mods keeps one: `highest` / `lowest` (judged by the result: each folded with the base and the records in no group), or an expression returning one of them (a record, its key or its index; self = the unit, `stack_candidates` the records each with its `result`, `stack_base` the base, the call's target / attacker / defender / other). Records in no group fold as before; groups pick in this rule's order, and a record one leaves out is gone for the next. `!mod show` names what each group left out. Merged entry by entry down a system chain. Edit with `!system modgroup`. 4e: one group per bonus type, highest; PF2e: a bonus tag keeping the highest and a penalty tag the lowest per type.

A child system merges its entries over its parent's.

### modifier_stat_caps

Allowed: str  
Default: `''`

Global per-stat clamps on apply_mods' FINAL value, a safety net applied even when no modifiers are present (per-ENTITY caps come from the min/max modifier ops instead). Format `stat:lo:hi` entries, comma-separated; lo and hi are each optional (blank = unbounded), e.g. `damage_dealt::500,evasion:0:95`. Empty = no caps.

### mount_action_actor

Allowed: enum: rider, vehicle  
Default: `'rider'`

Who acts when a rider triggers a vehicle/slot action: 'rider' (source = the occupant, with a `vehicle` binding) or 'vehicle' (source = the vehicle, with a `rider` binding). Both bindings are always available; this only sets which is `source`. Override per vehicle with its `mount_action_actor` var.

### mount_death_effect

Allowed: str, a formula program  
Default: `''`

Default death effect for the riders of a dying vehicle (see mount_death_effect_var); empty = nothing, so only mount_on_vehicle_death applies.

### mount_death_effect_var

Allowed: str  
Default: `'mount_death_effect'`

Unit var holding a vehicle's death effect for its riders: a formula program run once per rider when the vehicle dies (self = the rider, `vehicle` and `slot` bound, in turn order), before mount_on_vehicle_death decides each rider's fate. A rider's own `__mount_death_effect` var replaces it, then its slot's `death_effect` key; without any, mount_death_effect applies.

Names a unit var: changing it renames that var on every unit of the system's matches.

### mount_entity_line_suffix

Allowed: str  
Default: `' [riding {vehicle} :: {slot}]'`

Suffix appended to a mounted rider's roster row. Placeholders: {vehicle}, {vehicle_name}, {slot}. Empty = off.

### mount_group_move_mode

Allowed: enum: abort, skip  
Default: `'skip'`

Group-move handling of a mounted member: 'skip' (exclude the rider from the move — it's carried by its vehicle) or 'abort' (refuse the whole group move, naming the riders).

### mount_on_vehicle_death

Allowed: enum: eject, keep, kill  
Default: `'eject'`

Fate of riders when their vehicle dies: 'eject' (dismount to the free cells nearest the vehicle's body), 'kill' (run the kill function on each), or 'keep' (leave them mounted to the vehicle's corpse: a revive brings the vehicle back with them aboard; a vehicle that leaves no corpse, under death_result=delete, ejects them instead). Per rider the first of these applies: the rider's `__mount_on_vehicle_death` var, its slot's `on_vehicle_death` key, the vehicle's `__mount_on_vehicle_death` var, this rule. Before the fates, each rider's death effect runs (mount_death_effect) and on_mount_vehicle_death fires. A vehicle removed without dying (a despawn, a transfer) ejects its riders with no effects. What a kept rider may do on the wreck: mount_on_wreck. The line saying where a rider lands: put_down_message_format.

### mount_on_wreck

Allowed: enum: free, seated  
Default: `'seated'`

How a rider kept on a wreck (mount_on_vehicle_death keep) sits there: 'seated' (default: still aboard. It can't move until it dismounts, a seat without a `region` keeps it hidden inside, it doesn't block the ground, and dragging the wreck takes it along) or 'free' (it stands on the ground where its seat was and may walk off; its first move, or the wreck dragged from under it, ends the link). Until the link ends, a revive of the vehicle has the rider aboard again. The seat's actions and steering need a living vehicle either way. Per rider the first of these applies: the rider's `__mount_on_wreck` var, its slot's `on_wreck` key, the vehicle's `__mount_on_wreck` var, this rule. A body part destroyed as a limb stays on its body, so its riders ride on as before.

### move_hook_event_limit

Allowed: int, 1-100000 (capped by the bot owner's ceiling)  
Default: `500`

Max moves in one chain of movement hooks: one move and every move its tile / zone / step / moved hooks set off in turn. move_hook_recursion_limit bounds how deep moves nest, but a hook that moves units twice doubles the work at every level (16 levels = 65,535 hook runs, about 100 s with the bot frozen for every server). Past this count the chain's later moves fire no hooks, with one warning in the reply and on the bot's console. A chain of single moves (a conveyor line, a knockback pushing the next unit) makes one move per hop.

### move_hook_recursion_limit

Allowed: int, 1-48 (capped by the bot owner's ceiling)  
Default: `16`

Max nesting depth of movement hooks: a tile / zone enter, exit or stop hook, on_entity_step, on_entity_moved or on_map_vehicle_moved that moves a unit fires the next move's hooks inside itself, and a transfer_entity arrival's spawn hooks may send the unit on (two linked matches bouncing it). Past this depth further movement hooks don't fire (one warning) and a transfer_entity is refused, so a hook that moves its unit again can't recurse until the bot's stack runs out.

### name_length_limit

Allowed: int, 1-100 (capped by the bot owner's ceiling)  
Default: `40`

Longest an id or a name may be, in characters: match ids, system names, template, partial and prefab names, library folder levels, map names and roles, zone and zone definition names, a unit id chosen with `id=` or given to `!ent clone`, and the names a stamp, template spawn or clone gives the maps and zones it rebuilds (`<unit>_<role>`). Read from the channel's match, else its default system. Lowering it refuses new names past it and leaves stored ones alone (a load reads anything up to the bot owner's ceiling, `!owner ceiling`, default 100: these names become file names, and a long path can fail on Windows).

### name_text_background_color

Allowed: str  
Default: `'black'`

Images only: the background colour of a name sprite (entity_sprite_fallback name_text), filling its cell: a colour (a text or CSS colour name, #rrggbb / #rgb, [r, g, b]). A unit's `sprite_label_background_color` var overrides it.

### name_text_color

Allowed: str  
Default: `'white'`

Images only: the text colour of a name sprite (entity_sprite_fallback name_text): a colour (a text or CSS colour name, #rrggbb / #rgb, [r, g, b]). A unit's `sprite_label_color` var overrides it.

### name_text_per_line_size

Allowed: bool  
Default: `False`

Images only: how a name sprite (entity_sprite_fallback name_text) sizes its lines. Off (default): every line takes one size, the largest at which every line fits, so a short word beside a long one is as small as the long one. On: each line takes its own size. The lines too wide to grow fill the width first, and the others share the height left over, each as large as its width allows ("Rare" over "Replicator" draws "Rare" larger). A unit's `sprite_label_per_line_size` var (true / false) overrides it for that unit.

### name_text_split_after

Allowed: int, 0-100  
Default: `0`

Images only: a name sprite's word longer than name_text_split_min_length characters is cut into lines of this many characters (0, the default: words are never cut). With 5 and a minimum of 8, "Rare Replicator" is drawn as rare / repli / cator, while "Ranger" stays whole. A line holding spaces (a hand-written line break) isn't cut. name_text_split_scales_with_width multiplies both numbers by a stretched body's width. A unit's `sprite_label_split_after` var (a whole number, 0 = never cut) overrides it for that unit.

### name_text_split_min_length

Allowed: int, 0-1000  
Default: `0`

Images only: name_text_split_after cuts only words longer than this many characters (default 0: every word longer than name_text_split_after). A unit's `sprite_label_split_min_length` var overrides it for that unit.

### name_text_split_scales_with_width

Allowed: bool  
Default: `True`

Images only: on (default), name_text_split_after and name_text_split_min_length are multiplied by the width in cells of a multi-tile body whose name sprite is stretched across it (sprite_mode stretch), so a 2-wide body cuts its words twice as late. Off: the numbers apply as set. A unit's `sprite_label_split_scales_with_width` var (true / false) overrides it for that unit.

### nested_vehicle_moves

Allowed: bool  
Default: `True`

Whether a vehicle's move reaches the maps nested deeper inside it: a hold carried by a box standing on the cabin map a wagon carries. On (default): when the wagon moves, on_map_vehicle_moved fires for the units on the cabin and on the hold too (`map_vehicle` = the wagon, `context_map` = their map). The maps the moving unit carries itself are always reached. Each nested map can override it (`!map var set nested_vehicle_moves off map=<name>`, the map var named by map_nested_vehicle_moves_var); a map set off stops the chain, so the maps inside it aren't reached either.

### overlay_var

Allowed: str  
Default: `'overlays'`

Entity var holding ad-hoc overlay sprites drawn over the entity (in addition to status overlays). A dict of records keyed by name — each a sprite KEY string or `{sprite, opacity, tint, layer}`. A passive/action composes an overlay by writing this var (e.g. `entity[self].overlays.flame.sprite = "flame"`).

Names a unit var: changing it renames that var on every unit of the system's matches.

### part_aoe_weight_default

Allowed: number  
Default: `1`

Default share weight a body part gets from an area attack split by damage_spread, when the part has no `aoe_weight` var AND no `hit_weights` to sum. Per-part override: the `aoe_weight` var (else damage_spread falls back to the part's summed hit_weights, else this). Higher = catches more of an aimless blast; set a head low so explosions aren't free headshots.

### part_custom_glyph_priority

Allowed: bool  
Default: `True`

When True (default), a body part overlapping its parent on the map renders ABOVE the parent only if it has a CUSTOM glyph (glyph / glyphs var) — a part on the default arrow yields to the parent, so default-glyph region parts don't clobber the parent's own glyph customization. False = the parent always wins on its cells (overlapping parts never draw). Located parts on their own cells are unaffected (no overlap).

### part_damage_share_mode

Allowed: enum: pipeline, true  
Default: `'true'`

How a body part's share reaches its parent: `true` (default) tags each share component `true_damage`, so the parent's steps with the default filter skip it (a step written for true damage, a shield soaking everything, still sees it); `pipeline` sends it as it is, through the parent's steps. The share packet carries the hit's packet tags plus `part_share`.

### part_damage_to_main_percent_default

Allowed: number  
Default: `0`

Default % of the damage a body part takes that is ALSO dealt to its parent (the Helldivers-2 'damage to main' tap): a damage packet on a part (deal_damage, damage_part, damage_spread, `!ent damage`) runs the part's steps and writes, then sends this share of each component to the parent as a packet of its own (part_damage_share_mode). Per-part override: the `damage_to_main_percent` var, a number (doc values: head 150, chest 100, stomach 70, limb 30) or a dict of tag filter -> percent (`{fire: 100, default: 50}`: each component takes the first filter matching its tags, else `default`, else this rule). 0 = a hit on the part stays on the part. A raw hp write never taps through.

### part_heal_share_mode

Allowed: enum: pipeline, true  
Default: `'true'`

How a body part's healing share reaches its parent; as part_damage_share_mode, with `true_healing`.

### part_heal_to_main_percent_default

Allowed: str  
Default: `'same'`

Default % of the healing a body part receives that also heals its parent (a stimpack on a limb heals the body a little). `same` (default) = follow the damage percent (the part's damage_to_main_percent, else part_damage_to_main_percent_default), else a number, which wins over following the damage percent. Per-part override: the `heal_to_main_percent` var (number or filter dict as for damage), which wins over this rule. The share stops at the parent's max hp through its clamp.

### part_indestructible_default

Allowed: bool  
Default: `False`

Default for whether a body part is incapable of dying on its own (it only goes away when the parent dies). Per-part override: the `indestructible` var. A part with max_hp &lt;= 0 (a 0/0 passthrough zone like a head/chest) is ALWAYS treated as indestructible regardless of this rule.

### part_name_var

Allowed: str  
Default: `'part_name'`

Var key holding a body part's ROLE name ('head', 'left_arm', 'reactor') — the handle that `part(parent, name)`, the aim argument of hit_location, and destroy logic resolve against. The entity id stays unique per part; part_name is the shared role tag (every humanoid's head part can share part_name 'head'). Absent = the part is only addressable by its id.

Names a unit var: changing it renames that var on every unit of the system's matches.

### part_status_immune

Allowed: str  
Default: `''`

Comma-separated status names a BODY PART can't receive — apply_status on a part silently no-ops them ('fear' on an arm does nothing). Per-part override: the `__status_immune` var (replaces this list when set). Raw `!ent status` editing is a GM force-write and bypasses this.

### part_status_redirect

Allowed: str  
Default: `''`

Comma-separated status names that, applied to a BODY PART, are instead applied to its PARENT (for per-entity DoT in a system that doesn't track it per-limb). Per-part override: the `__status_redirect` var (replaces this list when set). Checked after immunity; raw `!ent status` editing bypasses it.

### part_to_main_cap_default

Allowed: str  
Default: `'max_hp'`

Default for what damage feeds the to-main %. `max_hp` (HD2 default): a single hit is capped at the part's max HP before the % is taken. `remaining_hp`: capped at the part's CURRENT HP (only damage the part can absorb taps through). `none`: uncapped — the full hit taps through, so a big hit can kill the parent via overflow (HD2's uncapped parts). A 0/0 part is auto-treated as `none` (it can't absorb, so it's pure passthrough). Per-part override: the `to_main_cap` var (also accepts `absolute:<n>`).

### part_vital_default

Allowed: bool  
Default: `False`

Default for whether destroying a body part also kills its parent (a 'vital' weakspot — a head with its own HP, a mech reactor core). Per-part override: the `vital` var. When a vital part is destroyed by damage_part, the parent is run through the configured kill function.

### partial_template_depth_limit

Allowed: int, 1-64  
Default: `16`

How deep partial templates may reference each other (an axe built on a weapon built on an item ...). Deeper chains, and any cycle, are refused when a template is saved or used.

### partial_template_size_limit

Allowed: int, 100-200000 (capped by the bot owner's ceiling)  
Default: `20000`

The most values (each number, text, list and field) building one thing from partial templates may produce: a spawn, a `!template give`, a resync, `!template show ... expanded`. References nested inside references multiply (ten references to a partial that holds ten references ...), so this keeps a few small partials from expanding into millions of values and stalling the bot. Saving or importing a template that would expand past it is refused (a plain template is counted the same way). `template_data` charges the values its calls return in one command to the same budget. Default 20000; the bot owner's ceiling (`!owner ceiling`) caps how high a server may set it.

### parts_turn_with_body

Allowed: bool  
Default: `True`

Whether a glued or region body part turns when its body does (!ent face, a walk, a formula, an action facing its target): on (default), it turns by the same amount, so a dragon's head looks where the dragon looks and a turret aimed to the left of its tank still points left of it after the tank turns. Such a part also starts out facing the way its body faces, when it is made, attached, or glued back from a cell of its own; turn it by itself with `!ent face <part>`. Off, parts keep the facing they have and start with the one any new unit gets. A part's `__turns_with_body` var (true / false) overrides the rule for that part: false for a turret that holds its aim while the tank turns (its own actions then turn it alone, action_faces_target), true for a part on its own cell, which otherwise keeps its own facing.

### passive_error_limit

Allowed: int, 0-100000  
Default: `10`

#463: a passive whose runs fail this many times in a row is switched off, with a ⚠️ naming how to switch it on again (`!passive enable`, `!gpassive enable`, `!team passive enable`; a held passive's record takes `enabled: false`). The count lives in the passive's own data under `__errors` (a global passive counts all its units' runs together) and goes back to 0 at a run that works. A status's passive is switched off for that bearer: its instance takes a copy of the status's `passives` with the record off. 0 = never.

### passive_sources

Allowed: str  
Default: `'equipped'`

Comma-separated vars roots walked for the `passives` a unit's items hold (#208): a container under one of these roots holding `passives: {<id>: {when, formula, priority, target, scope, extra_turns}}` fires those passives as the unit's own while it is there (`equipped.ring`; the same ring in `inventory` doesn't), with `passive_source` = the container's path (`item_consume(self, passive_source)`). A status's `passives` (its instance, definition and level entries, #411) fire the same way while the unit holds it, `passive_source` = `status:<name>`, `passive_status` = the status. Per-unit override: `__passive_sources` (replaces this list) and / or `__passive_sources_add` (extends it).

### pause_affects_hosts

Allowed: bool  
Default: `False`

While a match is paused (`!match pause`), whether HOSTS are paused too. Off (default): hosts keep playing and only non-hosts' state-changing commands are refused. On: a host's state-changing command is HELD and the bot asks to unpause — `!match resume` unpauses and runs the held commands in order, `!match resume drop` unpauses and discards them. Read-only commands and `!match pause/resume` themselves always run.

### pending_request_expiry_seconds

Allowed: int, 1 or more (-1 = unlimited)  
Default: `3600`

How long a player's command waits for host approval before it expires, in seconds (-1 = never; default 3600, an hour). An expired request is dropped and can't be approved: `!approve` and the Discord buttons say it expired, `!pending` and `!whoami` stop listing it, and the Discord request message says so when its time runs out. Judged by the rule's value when the request is next looked at, so a changed value applies to requests already waiting.

### persist_undo_history

Allowed: bool  
Default: `True`

Whether a match's undo history (round / turn / command autosaves and manual saves) is written to disk with it, so undo still works after the bot restarts. A manual save is a full copy of the match, an autosave what changed since the autosave before it (a full copy every autosave_full_snapshot_interval, and each round's under autosave_round_snapshot_mode full); the history takes room in the server's storage limit. Off: the history lives in memory only (lost on restart) and its files are deleted.

### player_data_visibility

Allowed: enum: all, host, own  
Default: `'own'`

Whose player data (`!player`, the `player:<name>` stores) a player reads: `own` (default) their own, `all` everyone's, `host` nobody's. Hosts read everyone's. It covers `!player get` / `list`, Tab, and what a player types in `$()`, `!assert` and a read-only `!eval`; the formulas of the game read it all.

### player_own_limit

Allowed: int, 0 or more (-1 = unlimited)  
Default: `5000`

How many characters a player may keep under their own paths (player_own_paths) in all; a host's writes are not counted against it. -1 = no limit, 0 = none.

### player_own_paths

Allowed: str  
Default: `'notes'`

The paths of their own player data a player writes without a host's approval (`!player set me notes ...`), comma-separated: `notes` by default, `notes, preferences` for two. What lies under a path (`notes.shopping`) goes with it. Such a write is no undo step of the match. Empty = every write asks a host.

### pov_filters_queries

Allowed: bool  
Default: `True`

Whether player-facing entity QUERIES respect the channel's team POV the way `!map` / `!list` do. On (default): under a team POV an entity that POV can't see (fog, entity_visibility_condition, a hidden rider) reads as 'not found' in `!ent info`, `!dist`, `!part list`, `!mount list/info`, `!action list/info`, `!passive list/info`, `!clamp list` and `!mod show`, and is left out of `!find`, entity-wide listings, `!schedule list` and a non-host's `!foreach` selector; `!ent info` shows a disguised unit's decoy card; bare `!turn` leaves hidden units out of the order and `!map center` won't frame one; and `!history diff`, `!history list <kind>` and `!log` are host-only while fog or a visibility condition is active (they report every unit's changes). Your own team's units are never hidden from you. Off = queries stay omniscient (lock them down per match with `!host access` instead). Omniscient channels are unaffected either way.

### pov_host_names_hidden

Allowed: bool  
Default: `False`

Whether a host's command in a channel with a team POV (one players read) may act with units that view hides: `!action` and `!react` take such a unit as the actor or a target, so a GM can play an invisible enemy's turn from the players' channel. Reads (`!ent info`, `!ent get`, `!action list`, `!dist`, ...) still refuse it there, with a note: their reply would show the unit to the players (user call, V28); read it in a channel without a team view. The replies still pass through the channel's view: lines about a unit it hides are dropped and a name in the action-used line reads as say_hidden_unit_name. A match var of the same name (true / false, `!match var set pov_host_names_hidden true`) overrides the rule for that match. Off (default) = a host's reads refuse a hidden unit there as a player's do (`!list full`, `!map full` and an unbound channel show everything).

### pov_own_team_visible

Allowed: bool  
Default: `True`

A team's view always shows its own units — on the map, in the roster (!list / !state / !turn) and in queries — even where fog or entity_visibility_condition would hide them (a body part counts as its root body's team). A passenger inside a vehicle (a hidden rider) is listed but not drawn: it's inside. Its own units' corpses show too (the team the unit held when it died), past fog and corpse_visibility_condition. Off: a team's own units follow fog and the condition like anyone else's (write the condition with `entity[self].team == pov_team or ...` to exempt them selectively).

### prefab_stamp_mode

Allowed: enum: keep, overlay, replace  
Default: `'overlay'`

How a prefab stamp (`!prefab stamp`, stamp_prefab) treats what already lies in its rectangle, when the stamp doesn't say (`mode=`). 'overlay' (default): the prefab's tile data replaces the destination's cell by cell, cells it has no data for keep theirs. 'keep': existing tile data wins. In both, a stamped unit landing where another unit stands refuses the whole stamp. 'replace': the rectangle is cleared first (tile data, zone cells, corpses, and every unit whose body covers a cell of it, despawned whole), after a `confirm` that lists what goes.

### preview_color

Allowed: str  
Default: `'255,64,64'`

`!map preview` (graphics — Discord image mode, gui.py): the colour of the translucent square drawn over each covered cell, ABOVE units, as `r,g,b` (0-255 each) or `#rrggbb`. A `color=` arg on the command overrides it for one preview.

### preview_glyph

Allowed: str  
Default: `'*'`

`!map preview` (ASCII): the character marking the cells an area shape would cover. Cells showing a unit keep the unit's glyph (the reply lists the units inside); every other cell in the area shows this mark over its terrain, zone or fog glyph. Only the first character is used.

### preview_opacity

Allowed: int, 0-100  
Default: `40`

`!map preview` (graphics): opacity 0-100 of the covered-cell squares. An `opacity=` arg on the command overrides it for one preview.

### private_action_name_text

Allowed: str  
Default: `'???'`

The name a private action (#648: one whose path its reader may not read, under private_container_effects show) is listed under in `!action list` and the description; its target type, tags and path print as private_var_text. Typed, it answers as a missing action.

### private_container_effects

Allowed: enum: hide, show  
Default: `'show'`

What a reader who can't see a private container (or a private var path) reads of what its contents give the unit. `show`: the modifiers and granted tags still show, without the path they come from (`private_var_text` in its place), and an action is listed as private_action_name_text. `hide`: they are left out too, as if the container weren't there: the description, `!action list` / `info`, `!find action:` / `tag:`, the tag placeholders and `!mod show` (whose result folds without them). Formulas in `$()` read the container as missing either way; the engine's own formulas always use it.

### private_size_display

Allowed: enum: category, hide, show  
Default: `'category'`

What a reader who can't see a body's size number (size_num_var named by private_vars / team_private_vars, on the body root or a part) reads of its size. `category`: the category shows, the numbers (the size number and the derived total) read as private (`?`; size_of reads None, size_class the category). `hide`: the category hides too (`size:` selectors don't match, size_class reads None). `show`: the size can't be hidden: the size number is never private.

### private_tile_data

Allowed: str  
Default: `''`

#437: paths of a tile's data (and its template's) hosts alone read, with private_vars' syntax; `__private_container` inside the data hides that container. Covers `!tile info`, `!map cell`, the tile functions in `$()` and `!tile def info`. Tiles have no owner, so there is no team-private form.

### private_var_host_reminder

Allowed: bool  
Default: `True`

When a host's command in a channel bound to a team view leaves out private vars (players read that channel), end its reply with a reminder that they were withheld and how to see them (`!ent dump`, `!ent info <id> full`). At most once per private_var_reminder_cooldown minutes per host and channel.

### private_var_reminder_cooldown

Allowed: int, 0-10080  
Default: `10`

Minutes of real time between two private_var_host_reminder reminders to one host in one channel (0 = every time).

### private_var_text

Allowed: str  
Default: `'?'`

What a placeholder (the short card, roster lines, the description's formats) prints for a private var its reader may not see.

### private_vars

Allowed: str  
Default: `''`

Vars only hosts read, in a channel without a team view: comma-separated var paths (`stats.secret_dc` hides it and what lies under it) and `*.<key>` (that key at any depth, `*.gm_note`). A unit adds its own in its `__private_vars` list, and a container holding `__private_container` yes / true / private is private whole. Players (and a host in a channel bound to a team view) never see them: `!ent info` leaves them out of the details and a placeholder naming one prints private_var_text; `!find` / `!foreach` selectors, `show:`, `sort:` and `$()` read them as missing. `!ent dump` and the formulas the engine runs (passives, actions, watchers) always see them.

### private_zone_data

Allowed: str  
Default: `''`

#437: paths of a zone's data hosts alone read (a chest's `loot`, a trap's `damage`), with private_vars' syntax: a dotted path or `*.<key>` (that key at any depth), separated by commas or spaces. `__private_container: yes` (or `team`) inside the data hides that container too. Covers `!zone info`, `!map cell`, the zone functions in `$()` (a hidden path reads as missing) and a zone definition's `info` (its data is where a zone's comes from).

### put_down_message_format

Allowed: str  
Default: ``'⤵️ **{name}** (`{id}`) is put down at ({x},{y}){?from_map?} on map `{map}`{/?}.'``

The line printed for each unit put down on the ground because what carried it died or left: a rider of a vehicle (mount_on_vehicle_death eject, a despawn, a transfer, a transform that loses its seat) and a unit on a map its carrier takes away with it. The death_message_format placeholders of the unit where it stands afterwards, plus {vehicle} (the carrier's name, as the reader sees it), {slot} (the seat it had, empty for a unit off a carried map), {map} (the map it stands on) and {from_map} (the carried map it left, empty for a rider). A unit its landing killed has its death line alone. Hidden from a channel whose view can't see the unit. Empty = no line.

### random_seed

Allowed: str  
Default: `''`

Seed for every match's RNG on this system (rolls, tables, random cells, damage_spread fragments). Empty (default): each match uses its own seed, made when it is created (a clone gets a new one; `!match rng` shows or sets it). Set: every match on the system rolls the same sequence from this seed, so an encounter can be tested identically. Either way the RNG's position is saved with the match (a reload continues the sequence; an undo keeps rolling from where it is) and the command journal records it, so `!match replay` rolls the same numbers. Changing the seed starts its sequence from the top.

### reaction_cancel_priority

Allowed: int  
Default: `1000`

Added to the priority of a reaction whose before half assigns `incoming.cancel` anywhere (detected; `!action info` says 'cancels: yes'), so cancels run before the other reactions of a window. 0 turns the bonus off. A dodge (`incoming.avoid`) gets none.

### reaction_continuation_priority

Allowed: int  
Default: `500`

Added to the priority of the after half of a reaction picked in the before window (block-then-counter's counter), so it runs ahead of after-only reactions of the same priority. 0 turns it off.

### reaction_depth_limit

Allowed: int, 0-8  
Default: `2`

How deep reactions may answer reactions: an action a reaction's half starts (`use_action` in a riposte) opens windows of its own while the chain is at most this many reactions deep; past it, such actions run with no windows. 0 = actions reactions start are never reacted to. A reaction with `reactable: false` never lets its actions be reacted to.

### reaction_hold_commands

Allowed: bool  
Default: `True`

While a reaction window is open, refuse the typed commands that would move the game on under it: `!action`, `!turn next / set / grant`, and the walks (`!ent move / push / pull / swap`, group moves), with a reply saying a host must `!react skip` first. Everything else runs. Off: those run, and an action used while a window is open opens no window of its own.

### reaction_mode

Allowed: enum: ask, auto, never  
Default: `'ask'`

How a unit answers the reaction windows it is offered (a unit's own `__reaction_mode` var overrides it). ask (default): the action waits until the unit picks with `!react <unit> <reaction>` or passes (`!react <unit> pass`), or a host runs `!react skip`. auto: the engine picks each available reaction whose `auto_when` is true (a reaction without one whenever it is available), by priority, up to reactions_per_window. never: the unit is never offered a reaction.

### reaction_on_cancel

Allowed: enum: keep, refund  
Default: `'refund'`

What happens to a picked reaction that hasn't run yet when an earlier one cancels the action (a reaction's own `reaction_on_cancel` field overrides it). refund (default): it is dropped as if never picked; nothing runs, its cost isn't paid and it doesn't count for reactions_used. keep: its before half runs with `incoming.cancelled` true, pays and counts.

### reaction_queue_limit

Allowed: int, 0-1000 (capped by the bot owner's ceiling)  
Default: `50`

How many actions may wait in the reaction queue: an action a formula outside any action starts (a passive, a watcher, `!eval`) while a reaction window is open waits there for its own window. Past this count such a use_action is refused with a line (each queued action costs the next a copy of the match, and the host closes the windows one at a time). 0 = none wait: they are refused while a window is open.

### reaction_tiebreak

Allowed: enum: picked, turn_order  
Default: `'picked'`

The order of picked reactions of equal effective priority when a window closes: picked (default, the order they were picked) or turn_order (the reactors' turn order, then picked).

### reaction_window_expiry_seconds

Allowed: int, 1 or more (-1 = unlimited)  
Default: `-1`

How long a reaction window may stay open, in seconds (-1 = never, the default). Once it has run out, the next command on the match closes it as skipped and the action resolves with the reactions picked so far. Measured from when the window opened in this bot process (a restart starts the count again).

### reaction_window_incoming_format

Allowed: str  
Default: `'{name}: {incoming} if nobody reacts.'`

The line under a reaction window's heading for each unit the action's `prepare` forecast damage or healing on (a damage_forecast / healing_forecast it made): what the unit takes if nobody reacts, from its `incoming` copy (a before half that changes incoming.damage_taken changes it). Placeholders: the unit message ones ({name} as each view sees the unit), {damage} (`18 damage`, `18 damage and 5 stamina damage`; empty without a damage forecast), {healing} (`5 healing`; empty without one) and {incoming} (both, joined with `and`); `{?damage?}...{/?}` keeps text only with a damage forecast. A line about a unit the channel's view can't see is left out. Empty = no line.

### reactions_cover_parts

Allowed: bool  
Default: `True`

Whether a unit's target reactions (`reacts_on: target`) are also offered when one of its body parts is what an action affects (the dragon's block when its wing is struck).

### reactions_per_window

Allowed: int, 1 or more (-1 = unlimited)  
Default: `1`

How many reactions one unit may pick in one reaction window (-1 = no limit). A unit's own `__reactions_per_window` var overrides it. A unit is done picking once it passes, reaches this, or has nothing available left. Limits across windows (once per round, once until the unit's next turn) go in a reaction's condition with reactions_used().

### reactions_while_hidden

Allowed: enum: affected, all, none  
Default: `'all'`

What a unit is offered while the acting unit's side (its body team) can't see it (fog, a visibility condition, a hidden seat): a reaction answers in the open, so offering one can give the unit away. all (default): every reaction it would be offered in plain sight. affected: only reactions to actions that directly affect it (its bystander, `reacts_on: any`, reactions wait until it is seen). none: no reaction while unseen. A unit's own `__reactions_while_hidden` var overrides it (`!react set <unit> hidden=<mode>`). A teamless actor sees every unit here.

### redo_steps

Allowed: int, 0-100  
Default: `10`

How many undos (and `!history restore`s) in a row `!redo` can take back; 0 = none. Each keeps the match as it was before it with the autosaves it dropped, on disk too, until something changes the match (or a storage limit needs the room).

### reminder_message_format

Allowed: str  
Default: `'⏰ Reminder: {text}'`

The line a `!remind` reminder prints when its turn comes, in the reply of the command that passed the turn. Placeholders: {text}, {by} (who set it), {turns} (the turns it waited). A secret reminder's line starts with `🔒 (hosts)` and shows in a host's reply in a channel without a team POV. Empty = the text alone.

### reply_message_cap

Allowed: int, 1-50 (capped by the bot owner's ceiling)  
Default: `8`

Discord: the most messages one reply may take. A longer reply (a huge `!roll`, `!map` on a large map with the viewport off) stops there with a note of how much was cut, so one command can't flood the channel while the server waits on it.

### revive_blocked_mode

Allowed: enum: nearest, refuse  
Default: `'refuse'`

What a revive does when the corpse's cell (or any cell of its body) is taken: 'refuse' (default) leaves the corpse where it lies and reports the blocker; 'nearest' revives the unit on the free cell nearest its body where the whole footprint fits, searched outward like a dismount, and the reply names the cell it used.

### revive_message_format

Allowed: str  
Default: ``'✨ **{name}** (`{id}`) was revived.'``

The line printed for every revive (`!ent revive`, revive(), an action), with the death_message_format placeholders. Hidden from a channel whose view can't see the unit. Empty = no line.

### riders_turn_with_mount

Allowed: bool  
Default: `True`

Whether a rider turns when its mount does (a walk, !ent face, a formula, an action facing its target): on (default), a rider faces the way its mount faces when it boards and then turns by the same amount, so a knight looks where the horse goes and a gunner facing left of the tank still does after the tank turns. Turning the rider itself (`!ent face <rider>`, its own attack) leaves the mount as it is. Off, riders keep the facing they have. Per rider the first of these applies: the rider's `__turns_with_mount` var, its seat's `turns_with_mount` key (both true / false), this rule.

### roll_repeat_limit

Allowed: int, 1-1000 (capped by the bot owner's ceiling)  
Default: `20`

The most rolls one `!roll Nx ...` makes (`!roll 6x 4d6kh3`, `!roll 2x none, crit`): N past it is refused.

### roster_glued_parts

Allowed: bool  
Default: `False`

Whether GLUED body parts (attached with `!part add`, sharing the body's cell — not located, region or segment parts) get their own row in `!list` / `!state`. False (default) keeps the roster to the units on the board; `!part list <body>` shows the parts. A part with its own place in the turn order (it acts on its own turn) is always listed. A part's `__roster_show` var (true / false) overrides this rule for that part, glued or not.

### roster_map_grouping

Allowed: enum: map_team, team_map  
Default: `'map_team'`

How `!list` / `!state` group units on a match with several maps: 'map_team' (default) a heading per map, then per team within it; 'team_map' a heading per team, then per map within it. Map headings follow unseen_map_display. A match with one map lists units in turn order as before.

### round_end_message_format

Allowed: str  
Default: `''`

The line `!turn next` prints when a round ends, ahead of the round-end hook output and the next round's line. Placeholders as round_start_message_format: {round} (the round ending), {match}, {match.&lt;path>}. Empty (the default) = no line. Not used under ATB, which has no rounds.

### round_scratch_var

Allowed: str  
Default: `'this_round'`

#243: a var (a dotted path) emptied on every unit holding a dict or list there as each round starts ("once per round" marks). Under ATB there are no rounds, so it is never emptied. Empty = off.

### round_start_message_format

Allowed: str  
Default: `'— Round {round} —'`

The line `!turn next` prints when a new round begins (round 1 included), ahead of the round-start hook output. Placeholders: {round} (the new round number), {match} (the match name) and {match.&lt;path>} (a match var, e.g. {match.weather}; a missing var renders empty). Empty = no line. Not used under ATB, which has no rounds.

### rounding_mode

Allowed: enum: ceil, floor, half_even, half_up  
Default: `'half_up'`

How the engine rounds a computed amount to a whole number: transform's `percent` hp (a damage packet, a body part's share included, rounds by damage_rounding). `half_up` (default): .5 rounds away from zero (50% of 5 -> 3). `half_even`: .5 rounds to the even number (50% of 5 -> 2, of 7 -> 4; Python's round()). `floor` / `ceil`: always down / up. The formula round() function is unaffected.

### say_hidden_unit_name

Allowed: str  
Default: `'someone'`

What a say() / say_to() line or an action's say_format prints for a unit the channel's view can't see (#215): a line tagged with a visible unit may name a hidden one ("{a} hits {b}", the sniper unseen).

### search_result_limit

Allowed: int, 1-500 (capped by the bot owner's ceiling)  
Default: `50`

The most lines each section of a `!search` reply lists (the hits, the possible matches in data, the references the formula index can't follow), and of the uses a delete or rename warning names; `limit=` lowers it for one search. The rest are counted (`+N more`).

### segment_death_mode

Allowed: str  
Default: `'none'`

What happens when a body SEGMENT (own-HP) is destroyed. `none`: it just becomes a dead limb (default part behavior). `solid` (Destroyer): segments are treated as a single HP pool — they should be 0/0 indestructible parts routing to main, so they never individually die; the whole snake dies with the head. `cascade`: destroying a segment also destroys every segment BEHIND it (the back of the worm is severed and removed). `split` (Eater of Worlds): the segment behind the destroyed one is PROMOTED to a new independent head, the trailing segments re-parent to it, and the new head is stamped with `segment_split_head_template` — one snake becomes two. Per-snake override: the head's (or a segment's) `__segment_death_mode` var.

### segment_follow_mode

Allowed: str  
Default: `'trail'`

How a snake's body segments follow the head. `trail` (default): each segment moves into the cell the one ahead just vacated — an always-adjacent body. `path`: the head's recent cell path is recorded and segments sit at `segment_spacing`-cell offsets back along it (allows gaps and is faithful for fast / teleporting heads). Per-snake override: the head's `__segment_follow` var.

### segment_removal_mode

Allowed: enum: cascade, close, death, split  
Default: `'close'`

What happens to the rest of a snake when one of its body SEGMENTS is despawned (`!ent remove`, `!part remove`, remove_entity) — a GM removal, not a death. `close` (default): the chain closes around the gap; the segment behind it follows the one ahead of it, so the body stays one linked chain. `cascade`: every segment BEHIND the removed one is removed too. `split`: the segment behind the removed one is PROMOTED to a new independent head (stamped with segment_split_head_template) and keeps the rest of the tail. `death`: treat the removal like the segment being destroyed, i.e. use its segment_death_mode (`cascade`/`split` as above; `none`/`solid` close the chain). Removing the HEAD removes the whole body regardless, and a detached segment (`!part detach`) always closes the chain. Per-snake override: the segment's (or the head's) `__segment_removal_mode` var.

### segment_self_collision

Allowed: bool  
Default: `False`

Whether a snake's head is BLOCKED by its own body segments. False (default): the head passes through its own body (the Terraria-Destroyer behavior) — its segments are ignored by the head's occupancy check. True: moving the head into one of its own segment cells is blocked, like classic Snake. Other entities are always blocked by segments either way. Per-snake override: the head's `__segment_self_collision` var.

### segment_spacing

Allowed: int, 1 or more  
Default: `1`

For `path` follow mode, how many cells of head travel separate consecutive segments (1 = adjacent). Ignored by `trail` mode (always adjacent). Per-snake override: the head's `__segment_spacing` var.

### segment_split_head_template

Allowed: dict  
Default: `{}`

Vars merged onto a segment when it is PROMOTED to a head by a `split` sever (dotted paths -> values, like default_entity_vars; applied only to keys missing on the promoted segment), typed as a JSON object: '{"color": "red", "speed": 4}'. The home for the head's actions / passives / AI vars so each severed worm comes up fully functional. Per-snake override: the original head's `__segment_split_head_template` var (an inline dict).

### shared_pool_hits

Allowed: enum: each, highest  
Default: `'each'`

What a pool several units share (`!ent share`) loses or gains when one attempt hits several of them: `each` (default) every hit in full, so a blast over both twins takes twice; `highest` what its hardest-hit sharer took. One attempt is an action's (its halves included), one formula's outside an action (a passive, a tick, `!eval`), or the `!ent damage` lines of one `!foreach`; damage and healing count apart, and the fragments of a spread hit always add up.

### show_borders

Allowed: bool  
Default: `True`

Draw grid lines between tiles in the graphics surface (rendered above the ground/background but below tiles, zones, and entities for visual clarity). Color + opacity come from border_color / border_opacity; a tile may override its own edge via `border_color` / `border_opacity` data. A map's own value (its `borders` map var, map_borders_var; `!map border on|off [map=]`) overrides this rule, which is read live.

### show_corpses_in_entity_list

Allowed: bool  
Default: `True`

When true (default), `!list` and `!state` show a `Dead:` section below the live entity roster, displaying every corpse's id, name, position, and final hp/max_hp. False hides corpses from the entity-list output (they still exist; `!find` / `entity_actions` etc. on corpses use the explicit corpse-targeting surface).

### side_auto_end

Allowed: bool  
Default: `False`

Under turn_mode team: the side's turn passes by itself (as `!turn next`) once every unit taking it is done (marked with `!turn done` / end_turn(&lt;unit>), held by a skips_turn status, or meeting unit_done_condition), read after each command. The conditions read share the owner limit done_condition_checks.

### side_hit_hitbox_mode

Allowed: enum: box, center  
Default: `'box'`

How side_hit / directional_get / hit_location resolve which side of a MULTI-TILE target a hit lands on. `box` (default): the footprint is treated as a real rectangle — the bearing from the body's center to the attacker is aspect-corrected by the footprint's half-extents, so a hit along a LONG flank reads as a side (not front) even near a corner. `center`: the legacy bearing from the footprint center as a point (a long body's corners read front-ish). 1×1 entities are identical under both — the aspect correction is uniform when width == height. Per-call override: pass hitbox='box'|'center' to side_hit / directional_get / hit_location.

### side_joiner_turn_start

Allowed: bool  
Default: `False`

Team turns: whether a unit joining the side whose turn is under way (a summon or revive on that team, a team change, a unit entering the turn order) gets the side's turn start when it joins: its turn-scratch reset, the turn counted in own_turns, its on_turn_start passives and its turn_start status ticks (cooldowns at that phase too). Off by default: it acts at once with none of them. A passive's own `joiners` setting (`joiners=on|off` when added, `!passive joiners`) and a status's `joiner_ticks` (`!status data <name> joiner_ticks true`, per level too) override this for that passive or status; the scratch reset and the own_turns count follow the rule alone. Formulas fired for a joiner read `joined_turn` True.

### side_start_message_format

Allowed: str  
Default: `"It is now **{team}**'s turn"`

Under turn_mode team, the line `!turn next` ends with, naming the side whose turn it is: {team} (the team, or the unit of a teamless side), {units} (how many units take the turn), {round}. A channel whose view sees none of the side's units reads turn_start_hidden_message_format. Empty = no line.

### sight_check_limit

Allowed: int, 1000-10000000 (capped by the bot owner's ceiling)  
Default: `1000000`

Work budget of one `!map ent_sight` answer: every range check (each map cell against each cell of the unit's body) and every cell a sight line crosses counts one. Past it the command stops with an error. Its cost follows the unit's vision radius and size, and the work holds up every server while it runs. The default 1000000 is about a second; a 1x1 unit with vision radius 50 on open ground uses about half of it.

### size_allow_negative

Allowed: bool  
Default: `False`

Off: a size number below 0 is refused wherever it would be stored (a write, a category name's value), and a scale whose first category could only hold negative sizes (a second start of 0 or below) is refused. Turning it off leaves negative sizes units already hold.

### size_categories

Allowed: str  
Default: `'tiny, small:25, medium:75, large:150, huge:300, colossal:800'`

The size categories, smallest first: `name:start`, each running from its start up to the next one's. The first takes no start (it holds every size below the second's); starts rise strictly. A size below the first start is the first category, one at or above the last start the last. Read by size_class, size_is, size_at_least / size_at_most, size_rank, size_steps, size_range, `!find size:<name>` and the derived size_text_var. Empty = no categories (the category reads refuse).

### size_decimals

Allowed: bool  
Default: `False`

Off: every size number is floored to a whole number as it is written (80.7 stores 80), and so are size_default, derived totals and the values a category name writes. On: sizes keep their decimals.

### size_default

Allowed: number  
Default: `100`

The size of a unit (a body root) holding no size_num_var, read live, never written into the unit, plus size_default_per_extra_tile for each footprint cell past the first. A body part without a number has none of its own (see size_parts_inherit).

### size_default_per_extra_tile

Allowed: number  
Default: `0`

Added to size_default for each footprint cell past the first of a unit holding no size_num_var: at 100, an unsized 2x2 unit is size_default + 300.

### size_enabled

Allowed: bool  
Default: `True`

Whether units have sizes (#242). Off: the size functions, `!find size:` and the {size} / {size_class} placeholders refuse, and the engine stops deriving: every unit loses its size_text_var / size_total_var (the size_num_var numbers a GM wrote stay, as plain vars; a corpse keeps the total it died with). Back on, everything is derived again.

### size_name_write

Allowed: enum: average_size, lowest_size, refuse  
Default: `'lowest_size'`

What writing a category name into size_num_var stores (`!ent set_var orc size_num large`): `refuse` refuses it; `lowest_size` stores the category's start (the first category: 1); `average_size` the middle of its range ((start + next start) / 2; the first category: the second's start / 2; the last: its start). Floored unless size_decimals is on. Where that value falls outside the first category (a second start of 1 or below), the value just under the second start when size_allow_negative is on, else the write is refused.

### size_num_var

Allowed: str  
Default: `'size_num'`

Variable name in entity vars holding a unit's own size number (#242), the one size var a GM writes. A category name written there follows size_name_write.

Names a unit var: changing it renames that var on every unit of the system's matches.

### size_parts_inherit

Allowed: bool  
Default: `True`

Under size_total_mode `body` and `max`: a body part holding no size_num_var reads its body root's own size as its own (`own=True` reads). Off, such a part has no size of its own. A body root's `__size_parts_inherit` var overrides the rule for its body.

### size_text_var

Allowed: str  
Default: `'size_text'`

Variable name the engine keeps a body root's size category in (the category of its size_total_var), derived, refused to direct writes; var hooks fire when it changes.

Names a unit var: changing it renames that var on every unit of the system's matches.

### size_total_mode

Allowed: enum: body, max, sum  
Default: `'body'`

How a body's total size (size_total_var, what the size reads answer for every unit of the body) follows from its parts: `body` = the root's own size; `sum` = the root's own size plus the size_num_var of every living part and segment holding one (a part without one adds 0, with a warning when it joins); `max` = the largest of the root's own size and those parts'. Riders never count. A body root's `__size_total_mode` var overrides the rule for that body.

### size_total_var

Allowed: str  
Default: `'size_total'`

Variable name the engine keeps a body root's total size in (per size_total_mode), derived, refused to direct writes; var hooks fire when it changes.

Names a unit var: changing it renames that var on every unit of the system's matches.

### skip_all_round_limit

Allowed: int, 0-1000 (capped by the bot owner's ceiling)  
Default: `20`

When EVERY unit's turn is skipped (a `skips_turn` status on all of them), how many more whole rounds `!turn next` runs looking for a unit that can act. A skipped turn still ticks the unit's statuses, so stuns with timers wear off and the first unit freed takes the turn. The search also stops as soon as a round passes with no status changing anywhere (permanent stuns: nothing would ever change). 0 = stop after the first all-skipped round, on the unit the order reached. Round-based play only (ATB already passes one turn at a time).

### spawn_block_mode

Allowed: enum: ignore, nearest, refuse  
Default: `'ignore'`

Whether a unit may arrive on a cell that blocks it (#556): `!ent add`, the summon functions, template spawns, clones, copies and transfers into a match, prefab stamps. Cells are judged as a teleport judges them (block_tp: the tile's, a covering zone's and a corpse's block condition, with `self` = the arriving unit), for every cell of its body and each located part. 'ignore' (default): occupancy only, as before. 'refuse': a spawn onto a blocking cell is refused, and the searching forms (summon_near, count=, a clone without coordinates) pass over blocking cells. 'nearest': a spawn onto a blocking cell lands on the nearest cell its body fits that doesn't block it, and the reply names it; a prefab stamp keeps its layout and refuses as under 'refuse', naming the blocked units. A revive follows revive_blocked_mode, counting blocking cells as taken unless this is 'ignore'.

### spawn_default_facing

Allowed: enum: down, down_left, down_right, left, right, up, up_left, up_right  
Default: `'up'`

Default facing used when spawn_face_toward_center is False. Diagonal values (up_left/up_right/down_left/down_right) only take effect when allow_diagonal_facing is also True; otherwise they fall back to 'up' at spawn time.

### spawn_face_toward_center

Allowed: bool  
Default: `True`

If True, new entities face toward the map center at spawn; if False, use spawn_default_facing.

### sprite_cell_size

Allowed: int, 1 or more  
Default: `100`

Pixel size of one grid cell in the graphics surface (gui.py). Default 100 -> a 100x100 px cell. A sprite is scaled to its footprint x this size. Engine-agnostic (text rendering ignores it); the surface reads it.

### sprite_effect_sources

Allowed: str  
Default: `'equipped'`

Comma list of var roots whose containers lend their holder sprite effects (#624): every `sprite_effects` bundle found under them is drawn on the unit (a glowing sword glows its wielder). Per unit, a `__sprite_effect_sources` list replaces this and `__sprite_effect_sources_add` extends it. Empty = no container lends any.

### sprite_effects_var

Allowed: str  
Default: `'sprite_effects'`

The unit var holding its own sprite effects (#624, `!help effects`): a list of effect records or an object of named ones, drawn in images on the unit (`!ent effect` edits it). A disguise's own key of this name stands in for the unit's effects to the views it fools. Graphics only.

Names a unit var: changing it renames that var on every unit of the system's matches.

### sprite_layer_corpse

Allowed: int  
Default: `75`

Z-layer (draw order) for corpse sprites in the graphics surface (default below living entities so a body reads as on the ground).

### sprite_layer_entity

Allowed: int  
Default: `100`

Z-layer (draw order) for entity sprites in the graphics surface. Higher = on top. Per-entity override: the entity's `sprite_layer` var (e.g. a flier drawn over everyone).

### sprite_layer_ground

Allowed: int  
Default: `10`

Draw order of a map's default ground (!map ground &lt;template>) in text maps and images. Higher = on top. The default 10 is under zones (sprite_layer_zone 25), so a trap or a door on the ground shows. The template's own `sprite_layer` data wins, and a cell with a look of its own (glyph, color, sprite) draws at sprite_layer_tile.

### sprite_layer_overlay

Allowed: int  
Default: `150`

Default Z-layer for OVERLAY sprites drawn over an entity (status FX like a burning overlay, plus the entity's overlay var). 150 = above entities (100). Per-overlay override: a status definition's `sprite_layer` (or an overlay record's `layer`).

### sprite_layer_rider

Allowed: int  
Default: `110`

Z-layer (draw order) for visible riders and region body-parts, drawn over their vehicle / parent entity. Higher = on top. Per-entity override: the part/rider's `sprite_layer` var.

### sprite_layer_tile

Allowed: int  
Default: `50`

Z-layer (draw order) for special tiles in text maps and images. Higher = on top. Per-tile override: the tile's `sprite_layer` data field. A map's default ground draws at sprite_layer_ground.

### sprite_layer_zone

Allowed: int  
Default: `25`

Z-layer (draw order) for zones in text maps and images. Higher = on top. A zone's own layer (`!zone layer`), else its definition's, wins. In images the background is the floor (always below). Defaults: ground 10 &lt; zone 25 &lt; tile 50 &lt; corpse 75 &lt; entity 100 &lt; rider 110.

### sprite_mirror

Allowed: enum: both, horizontal, none, vertical  
Default: `'horizontal'`

When an entity has no `sprites.<facing>` for its current facing, which axes the renderer may MIRROR an existing facing's sprite to fill it: 'horizontal' (default — left&lt;->right), 'vertical' (up&lt;->down), 'both', or 'none' (never mirror; fall straight back to the base `sprite`). The model emits the chosen key plus flip_h/flip_v flags for the surface to apply. Per-entity override: the `sprite_mirror` var.

### sprite_mode

Allowed: enum: single, stretch, tile  
Default: `'stretch'`

How a MULTI-TILE entity's sprite (or its glyph, when it has no sprite) fills its footprint: 'stretch' (default: one sprite scaled across the whole footprint), 'tile' (the sprite repeated once per covered cell) or 'single' (one sprite at the anchor cell). Per-entity override: the `sprite_mode` var. Irrelevant for 1x1 entities. Only used by render_scene.

### status_blocked_message_format

Allowed: str  
Default: `'{name} is unaffected by {status} ({block_reason}).'`

The line when an application of a status doesn't land (status_change_lines, #389): status_gained_message_format's placeholders (the level and duration tried) plus {block_reason}: immune, resisted (resistance took it below 1), blocked_by (a status the unit holds blocks it), tag (cannot_affect_units_with_tag) or part_immune (a body part's status immunity). A zone's grant prints none. Empty = no line.

### status_change_lines

Allowed: bool  
Default: `True`

#309 / #389: print a line when a unit gains or loses a status, when a status's level changes, and when an application doesn't land, whatever caused it (a command, an action, a passive, a zone; a transform prints its own lines instead). The lines are status_gained_message_format, status_lost_message_format, status_changed_message_format and status_blocked_message_format, each replaced for one status by its `gained_message` / `lost_message` / `changed_message` / `blocked_message` (`!status message`; empty = no line for it). A line is about its unit: a channel whose view can't see the unit, the status (its visibility condition) or through the unit's disguise doesn't show it. Off = no status lines; a GM can compose their own from on_status_added / on_status_removed / on_status_changed / on_status_blocked passives and say().

### status_changed_message_format

Allowed: str  
Default: `"{name}'s {status} is now level {level} (was {old_level})."`

The line when a status's level changes on a unit (status_change_lines; a change of its duration or data prints nothing): status_gained_message_format's placeholders plus {old_level}. Empty = no line.

### status_default_duration_mode

Allowed: enum: auto, manual  
Default: `'manual'`

Who counts a status's duration down, for statuses without their own `duration_mode` (`!status duration_mode <name> <manual|auto>`; an instance key or a level entry sets it too). 'manual' (default): the GM's tick formula does it (`status_counter_add(self, status_name, -1)`), or nothing does. 'auto': the engine takes 1 off the duration at the status's `duration_when` (`!status duration_when`; default the time it ticks: its definition's tick_when, else the status_tick_when rule for a status that rule ticks, else turn_end), right AFTER its tick formula ran, and removes it at 0 (removed_by `expired`), as status_counter_add does: every layer of a layered status counts down, a permanent status (no duration) stays. Example: 'until your next turn' is duration 1 with duration_when turn_start; 'until the caster's next turn' uses source_turn_start. A skipped turn counts down like the tick does; an extra turn follows the status's extra_turn_ticks. Under 'auto' a tick formula must not count down itself as well, or each turn takes 2.

### status_default_if_source_lost

Allowed: enum: keep, remove  
Default: `'keep'`

What a status does when the unit that applied it (its source, `source=` / the acting unit, read with status_source) dies, is destroyed as a body part or leaves the match (despawn, transfer), for statuses without their own `if_source_lost` (`!status if_source_lost <name> <keep|remove>`; an instance key or a level entry sets it too): 'keep' (default) leaves it, 'remove' removes it (removed_by `source`), for taunts, grapples and concentration buffs. A status records only its latest applier, so a re-application by another unit makes that unit its source. A revive doesn't bring a removed status back; a transform keeps the unit, so it loses nothing.

### status_default_on_death

Allowed: enum: keep, remove  
Default: `'keep'`

What a status does when its bearer dies, for statuses without their own `on_death` (`!status on_death <name> <keep|remove>`; an instance key or a level entry sets it too): 'keep' (default) leaves it on the corpse, so a revive brings it back; 'remove' takes it off after the on_death passives (which still read it) and before the corpse is made, removed_by `death`: its on_removed hooks fire, its loss line stays quiet (the death line follows). A charm set to remove lets the corpse lie on its home team. A destroyed body part keeps its statuses (a heal brings the limb back); the statuses of a dying unit's parts follow this too.

### status_default_stack

Allowed: enum: add_level, extend, layered, layered_sum, none, refresh, replace  
Default: `'layered'`

Default re-application behavior for apply_status / `!status apply` when a status is applied to an entity that already has it, used when the status DEFINITION doesn't set its own `stack`. Modes: 'layered' (default: each level keeps its longest duration, a lower level stays while it outlasts the higher ones, and the status shows the highest level still running, so burn 3 for 2 turns plus burn 1 for 5 is level 3 for 2 turns, then level 1 for 3 more; a re-application never shortens what is left; a countdown on `duration` ticks every layer), 'layered_sum' (every application is its own layer, never merged: the status shows the SUM of their levels and the longest duration, a countdown ticks every layer and a layer running out takes its level off the total; three hits of bleed 1 for 3 turns on turns 1, 2 and 3 read level 1, 2, 3, then 2, 1, gone. An application without a level adds one at the definition's `level` data, else 1; without a duration it lasts as long as the status does now; max_level caps the total shown while every layer stays whole, so 2 + 2 under max_level 3 shows 3, then 2 when one ends), 'refresh' (keep the level; the duration only grows, to the longer of what is left and the new one), 'add_level' (level += applied, capped at the definition's max_level; the duration only grows), 'extend' (add to remaining duration, keep level), 'replace' (overwrite level + duration, the one mode that can shorten it), 'none' (re-application is a no-op while the status is present). Under both layered modes a write of the level (status_set, `!ent status set`, a counter on the level) changes the top layer (layered) or the newest (layered_sum), a layer falling to 0 dropping and the rest of a reduction carrying on; a write of the duration sets the longest layer and trims the rest to at most it. One application may name its own mode (`stack=` on status_apply / `!status apply`: refresh, add_level, extend, replace, none); on a status holding layers extend lengthens every layer, add_level raises the top / newest one, refresh and replace act on the layer at the applied level. Changing a definition's mode converts its live instances: layered -> layered_sum keeps every layer, back merges them through the front, any other mode collapses them to the level and duration shown. A first application (status not yet present) always just sets the given level/duration regardless of mode.

### status_default_suppressed_countdown

Allowed: enum: counts, pauses  
Default: `'counts'`

Whether a suppressed status's duration keeps counting down (#340), for statuses without their own `suppressed_countdown` (`!status suppressed_countdown <name> <counts|pauses|->`). 'counts' (default): time passes under the suppression; a status whose tick formula counts it down (duration_mode manual) has the engine take 1 off its duration when its tick would run, since the tick itself is paused; under duration_mode auto its countdown goes on. 'pauses': the duration stays where it was until the status resumes.

### status_definition_mode

Allowed: enum: off, refuse, warn  
Default: `'warn'`

What applying a status that has no definition does (#534: `!status apply hero brun` for burn applied a status with no tick, hooks or modifiers, silently). 'warn' (default): it applies and the command ends with one ⚠️ per status naming it, with a close name from the match's definitions (the suggestion_similarity rule). 'refuse': the application fails (`!status apply` / `force`, status_apply / status_force); a spawn, summon or give whose unit carries one is refused whole; `!zone grant` / `!tile grant` (and their definition and system forms) of one are refused, and a grant stored before is skipped with a ⚠️. 'off': nothing is said. Raw edits (`!ent status set`, status_set / status_add) aren't checked: statuses without definitions stay a supported style.

### status_gained_message_format

Allowed: str  
Default: `'{name} gains {status}{level_text}{duration_text}.'`

The line when a unit gains a status (status_change_lines). Placeholders: the death_message_format ones ({name}, {id}, {x}, {y}, {team}, {round}, the unit's vars) plus {status}, {level}, {duration} (empty when permanent), {level_text} (` level <n>` above 1, else empty), {duration_text} (` for <n> turn(s)`, empty when permanent), {source} (who applied it, named as the view sees it; empty when none). Empty = no line.

### status_grant_sources

Allowed: str  
Default: `'equipped'`

Comma-separated vars roots walked for the `grants` a unit's items and class hold (W21): a container under one of these roots holding `grants: {<status>: {level, data, linger}}` (a zone grant's shape) puts each status on its unit while it is there and takes it off when it goes, through the zone grants' machinery: one instance per status whatever holds it (zones and items), at the highest level among them; a status the unit got otherwise is never taken over; the last holder letting go removes it (removed_by `grant`; a zone-only one `zone`), or leaves it lingering for the holder's `linger` turns. A held status a cleanse or dispel removes comes back when the command ends. `status_held_by(eid, status)` names the holders (zones, and items as `item:<path>`). Per-unit override: `__status_grant_sources` (replaces this list) and / or `__status_grant_sources_add` (extends it).

### status_hook_recursion_limit

Allowed: int, 1-64 (capped by the bot owner's ceiling)  
Default: `32`

Max nesting depth of status hooks (on_status_added / \_removed / \_changed passives and a status definition's own `!status hook`s). A hook that changes a status fires hooks again, so one that changes its own status would loop; beyond the limit the rest of the chain fires no status hooks (a single warning is logged), while the status changes themselves still happen. Mirrors var_hook_recursion_limit.

### status_line_format

Allowed: str  
Default: `'{name}{?stacked?} level {stacked}{/?}{?duration?} ({duration} {turns_word}){/?}{?layers?}: {layers}{/?}{?suppressed?} [suppressed]{/?}'`

How one status shows in the `{statuses}` placeholder of entity_line_format / entity_info_format / corpse_line_format (statuses joined with `, `, by name). Placeholders: {name}, and every field of the status instance ({level}, {duration}, any custom field such as {lost_max_hp}); {stacked} (the level when above 1, so a level-1 status shows no `level 1`); {turns_word} (`turn` for a duration of 1, else `turns`); {layers} for a status holding layers of several levels (layered stacking: `level 3 for 2, then level 1 for 3 more`; layered_sum: `2 for 1 turn, 1 for 3 turns`); {suppressed} (`suppressed` while the status is, #340); {?key?}...{/?} shows a part only when the field is set. A status definition's own `display` format (`!status display <name> <format>`) replaces this one for that status, e.g. a burn that lists each level's timer.

### status_lost_message_format

Allowed: str  
Default: `'{name} loses {status}.'`

The line when a unit loses a status (status_change_lines): status_gained_message_format's placeholders (as the status stood before it went) plus {removed_by} (expired, dispel, transfer, removes, zone, tile, grant, damage, source, team, removed). Empty = no line.

### status_resist_op_priority

Allowed: str  
Default: `'sub:100,mul:0,div:0'`

The order status resistance folds in (#232), like modifier_op_priority: per-op priority OFFSETS added to each record's own `priority`; records fold highest first, the ops of one tier in the order listed here. The default subtracts flat resistance before percentile factors (a level 5 freeze against flat 1 and x0.5 lands at (5 - 1) x 0.5 = 2). Format `op:offset,...` for the ops sub, mul, div.

### status_resist_rounding

Allowed: enum: ceil, floor, round  
Default: `'floor'`

How a resisted level (or duration) is rounded, once, after the whole fold (#232): 'floor' (default: 3 x 0.5 = 1), 'ceil', 'round' (halves up). A status definition's `resist_rounding` (`!status resist_rounding`) overrides it for that status, and an application's `rounding=` overrides both. A result of 0 or below means the status doesn't apply.

### status_resist_sources

Allowed: str  
Default: `'equipped'`

Comma-separated vars subtree roots scanned for status resistance/immunity records (like modifier_sources). A nested `status_resist` (map of status-name-or-`tag:<x>` -> a number, a flat level reduction (negative = a flat weakness), or a record `{op: sub|mul|div, value, priority}`, or a list of those) and/or `status_immune` (list / CSV of names + `tag:<x>`) found under a scanned root contributes to the bearer — so an EQUIPPED resistance ring works while one sitting in the inventory does nothing. A DIRECT `status_immune` / `status_resist` var on the entity (innate) always counts. Per-entity overrides: `__status_resist_sources` var (replaces this list) and/or `__status_resist_sources_add` var (extends it). A status the unit holds contributes its own `status_resist` / `status_immune` too (instance data, else its definition at the instance's level), but never to itself.

### status_resist_stack

Allowed: enum: first, max, sum  
Default: `'sum'`

How several matching status_resist records of one op combine for one incoming status (#232): 'sum' (default: everything stacks; flat `sub` values add up, two +1 rings = 2, and `mul` / `div` factors multiply, a natural x0.5, a x0.5 coat and a x2 curse = x0.5), 'max' (the strongest record of each op: the largest reduction, the smallest factor), 'first' (the first record of each op found). Immunity is independent: any matching status_immune entry blocks the application outright.

### status_resumed_message_format

Allowed: str  
Default: `"{name}'s {status} resumes."`

The line when a suppressed status on a unit is no longer suppressed (#340; status_change_lines): status_gained_message_format's placeholders. A status's own `resumed_message` replaces it. Empty = no line.

### status_suppressed_message_format

Allowed: str  
Default: `"{name}'s {status} is suppressed."`

The line when a status on a unit becomes suppressed (#340: its suspended_while / suspended_by holds; status_change_lines): status_gained_message_format's placeholders. A status's own `suppressed_message` (`!status message <name> suppressed`) replaces it. Empty = no line.

### status_tick_formula

Allowed: str, a formula program  
Default: `''`

Formula body run once per (entity, status) at the time specified by status_tick_when, for each status without a definition and each defined status without a `tick` of its own that has a duration (a status defined for its data still counts down; a permanent one doesn't). A definition's own tick replaces it. Empty (default) is a no-op even if status_tick_when is set. Context bindings: entity[self] = the bearing entity, this = the unit whose turn it is, status_name = the status being ticked (as a string). Use the status\_\* formula functions to read/write the status's data. A status_remove call during the tick safely removes the current status without breaking the iteration (the engine snapshots the per-entity status name list before running). Errors in the formula are logged with a ⚠️ marker but don't crash the tick — sibling statuses keep ticking.

### status_tick_when

Allowed: enum: never, round_end, round_start, turn_end, turn_start  
Default: `'never'`

When the status_tick_formula fires. 'never' (default) disables ticking entirely. 'turn_start' / 'turn_end' fire once per status on the entity whose turn is starting / ending; 'round_start' / 'round_end' fire once per status across every entity in turn order. Empty / unset status dicts on an entity simply contribute no ticks. Tile-hook ordering applies: a round's ticks fire after its hooks, on_round_end at its end and on_round_start at its start.

### status_visibility_condition

Allowed: str, a formula expression  
Default: `''`

Formula expression deciding whether a team POV (a player channel) sees a status on a unit or corpse. Truthy = shown, falsy = left out. Bindings: self = the bearer (None for a corpse, which binds corpse_id and corpse_team), status_name, pov_team. A status's own `visibility_condition` (`!status visibility <name> <formula>`; instance key, definition, level entries) replaces this rule for it. Empty (default) = every status shows. Omniscient views bypass it; a malformed formula shows the status. Applies to the reads players make: {statuses} / {status_csv} in the unit, card and corpse lines, the description's statuses, `!find status:` and the status overlays of images; formulas see every status. Example: "is_part_of_team(self, pov_team) or status_name != 'cursed'".

### storage_trim_autosaves

Allowed: bool  
Default: `True`

When a command would push the server past its storage limit, first delete the server's oldest undo autosaves (round / turn / command; never manual saves) from matches with this rule on. The command is undone only if that can't make room. Off: this match's autosaves are never cut for room.

### suggestion_similarity

Allowed: int, 0-100  
Default: `75`

How close a mistyped action name or unit id must be to a real one for the refusal to offer it (W20), as a percentage (difflib's similarity ratio; 0 = never offer). A typed command offers up to 3 such names: on Discord as buttons only the person who typed it can click (each runs the corrected command as if typed, through the gate and the approval queue), in the CLI and GUI as a prompt; inside a batch, macro, sweep or action the refusal names them as text. Unit candidates come from the units the channel's view shows; ids that differ only in their digits (`hunter2` / `hunter3`) never suggest each other.

### summon_event_limit

Allowed: int, 0-500 (capped by the bot owner's ceiling)  
Default: `50`

Maximum number of entities that may be summoned during a single top-level command (including all hook fires and action bodies it triggers). Guards against a runaway summon loop — e.g. an on_entity_spawned passive that summons another entity whose spawn hook summons again. The counter resets at the start of every command; exceeding the cap raises a clear error rather than hanging. Default 50 is far above any legitimate single-command burst (a mass-summon ritual); raise it if a system genuinely needs bigger waves.

### system_load_failure

Allowed: enum: hold, match_backup  
Default: `'hold'`

What happens to a match of this system if the server's systems.json fails to load. 'hold' (default): the server is locked (every command refused, nothing saved) until an administrator recovers it with `!server recover` (restore a dated copy of systems.json, `!server backups`, or accept moving the matches to `default`). 'match_backup': the match's file also carries a full copy of its system and the systems it inherits from, and a load rebuilds them from it (larger match files). The server is locked when any match on a lost system has no backup.

### table_nesting_limit

Allowed: int, 1-100 (capped by the bot owner's ceiling)  
Default: `8`

How many tables deep one table roll goes: an entry `@<table>` rolls that table when picked (`!table def loot gold, @gems`), and a roll that reaches this depth stops at the entry it picked, with a ⚠️. A table naming itself is refused when it is defined; this stops a longer loop (loot -> gems -> loot).

### table_odds_row_limit

Allowed: int, 1-5000 (capped by the bot owner's ceiling)  
Default: `500`

The most rows `!table odds` lists (a sub-table's entries under the entry naming it count as rows); past it the listing stops with a note. Entries of one table naming the same sub-table are one row, and a path stops at a table it already passed through.

### tag_vocabulary_mode

Allowed: enum: off, warn  
Default: `'off'`

What the system's tag vocabulary (`!system tags`: each declared tag with a description) does when a command stores a tag it doesn't declare. `off`: nothing. `warn`: the command ends with a ⚠️ naming the undeclared tags it stored (in unit vars and containers, team data, map tags, status / zone definitions, zone and tile tags, tile templates, template and prefab tags). Nothing is ever refused for being undeclared. With or without it, `!system lint` lists undeclared tags once a vocabulary exists, and Tab completion / `!help tag <tag>` show the declared ones.

### tags_var

Allowed: str  
Default: `'tags'`

Variable name in entity vars holding a unit's OWN tags (a list; comma text is stored as a list). Ordinary var writes add and remove them. A unit's full tag set adds the tags its sources grant (`grants_unit_tags` on its statuses, on containers under unit_tag_sources, in its team's data; a body part also carries its root's) and the engine tags (corpse, part, segment, rider, vehicle, map_carrier), which no var can hold. Read with unit_tags / unit_has_tag / units_with_tag, `tag:` in `!find`, `{tags}` in the roster formats.

Names a unit var: changing it renames that var on every unit of the system's matches.

### team_data_visibility

Allowed: enum: all, host, own  
Default: `'own'`

Who may read team data (`!team list` / `!team get`: resources, team modifiers). `own` (default): a player in a channel with a team POV reads only that team's data; `!team list` names only that team. `all`: every player reads every team's data. `host`: only hosts read team data. Hosts, and players in an omniscient channel under `own`, always read everything. Formulas (team_get) are unaffected; lock inline `$()` args with inline_args_access. A group's data (`!ent group get`) follows the same words by its members' teams: a group with units of two teams is read by both, an empty one by hosts.

### team_private_vars

Allowed: str  
Default: `''`

Vars hosts and the unit's own team read (a channel whose team view is the unit's body's team), private to everyone else: the same syntax as private_vars; a unit adds its own in its `__team_private_vars` list, and `__private_container: team` makes a container team-private. A path both lists name is private.

### team_private_zone_data

Allowed: str  
Default: `''`

#437: paths of a zone's data hosts and the team of the zone's owner (#358: the owner's body's team) read, private to everyone else; a zone with no owner reads it as private. The same syntax as private_zone_data; a path both rules name is private.

### team_sprite_effects

Allowed: str  
Default: `'{"team_outline": {"effect": "outline", "color": "team", "width": 3}}'`

Graphics only: the sprite effects (#624, `!help effects`) every unit drawn as a picture (its sprite or a name sprite; a glyph is already drawn in its colour) gets, as JSON: a list of effect records or an object of named ones. The colour words `team` / `team_light` read the unit's colour (its `color` var, a status colour, else its team colour); a unit without one skips such a record unless it holds a `fallback` colour. Default: an outline 3 pixels wide in the unit's colour. Add a `tint` record for a tinted sprite; `{}` = nothing. Edit with `!system effect <system> team ...` or `!system set`.

### team_status_line_format

Allowed: str  
Default: `'{team} ({label}; will return to {returns_to} if the effect expires)'`

How a unit's team shows while a team status decides it (#344): `!ent info`'s Team line and the `{team_status}` placeholder (which is `{team}` otherwise). Placeholders: {team} (the effective team), {home_team}, {returns_to} (`team <home>`, or `no team`), {label} (the status's team_label, else its name: charmed, possessed, bribed), {status} (its name), {duration_text}. A view that can't see the deciding status reads the plain team.

### team_switch_turns

Allowed: enum: once, side  
Default: `'once'`

Under turn_mode team, a unit whose team changes mid-round. 'once' (default): a unit takes one side turn a round whatever its team; switched to a side still to act after its turn, it sits that side's turn out (its turn effects don't run again). 'side' (Wesnoth): a unit acts whenever its current team's side does, so one switched to a later side acts, and its turn effects run, again. Either way a unit joining the side whose turn it is acts at once (under 'once', unless it acted with another side this round).

### team_turn_order

Allowed: str  
Default: `''`

Under turn_mode team: the sides that go first each round, in this order, as team names joined by commas (`blue,red`). Teams not named, and teamless units, follow by the team-slot score turnorder_team_grouping gives (none reads as highest_per_team in team mode). Empty = every side by score.

### team_var

Allowed: str  
Default: `'team'`

Variable name in entity vars used for team / faction grouping (e.g. 'team', 'faction', 'side'). Stored as a string in entity vars; absent or empty means 'no team'. Formula access works via the configured name — for team_var='faction', use entity[X].faction in formulas. Unlike hp_var the team value is optional: entities don't have to belong to a team, and removing the var (e.g. !ent unset_var hero team) puts the entity back to 'no team' rather than erroring.

Names a unit var: changing it renames that var on every unit of the system's matches.

### team_write_while_status

Allowed: enum: keep, remove  
Default: `'keep'`

What a direct write of the team var (`!ent set_var u team red`, `entity[u].team = 'red'`, a spawn's `set.team=`, a prefab stamp's team=) does to a unit holding statuses that change its team (#344, a status's `team_while`), for statuses without their own `on_team_write`. The team var holds the effective team: the team of the deciding team status (highest team_priority, then the latest application), else the unit's home team, which a direct write always sets. 'keep' (default): the statuses stay and keep deciding the team, with a ⚠️ naming the one that does; remove it to change the team now. 'remove': the write removes them (removed_by `team`), so the written team holds at once. Without team statuses a write simply sets the team.

### temp_hp_sources

Allowed: str  
Default: `'shields'`

Comma-separated vars roots scanned for temporary-HP / shield POOLS by absorb_damage / shield_total. Each root is a dict of NAMED pools (`shields.barrier`, `shields.ward`, ...) so multiple independent absorb layers coexist. A pool is a dict {amount, priority?, tags?, not_tags?} or a bare number (= amount). absorb_damage drains matching pools HIGHEST priority first (ties by name); a pool with `tags` (a tag filter: a list = any of them, or an expression such as `fire and magic`) only absorbs hits whose tags match it and none of its `not_tags` (a typed ward), an untagged pool absorbs anything; a pool emptied to 0 is removed. Pools are plain vars — set/refresh them with `!ent set_var` (decay is GM-composed via a status tick or round hook), per 'what X does is stored in X'. Per-entity override: the `__temp_hp_sources` var (replaces this list).

### template_pinning

Allowed: bool  
Default: `False`

Whether this match PINS the partial templates it uses. On: the first time the match uses a partial (spawning a template that references it, `!template give`, a write inside a container built from it, a save), a copy is stored with the match, and from then on the match uses that copy — later library edits don't reach it until `!match templates refresh`. Pins are match state: saved, undone, cloned. Off (default): the match reads the library each time; pins already stored are kept but unused.

### template_save_definitions

Allowed: str  
Default: `'used'`

#676: which definitions `!template save` keeps with a template: the `!func`s, statuses, tables, zone definitions and tile templates its unit (or a partial's data) uses, in formulas or by name, what those use in turn included. `used` (default): those of the match its system lacks or holds differently, as a prefab does; `all`: every one it uses, so the template works in a match of any system; `none`: nothing. A spawn, a summon or a give adds the ones the match lacks; one the match holds differently stays the match's, with a ⚠️ for hosts once per match. `!template save ... definitions=<mode>` decides for one save, `!template definitions <name>` lists, refreshes or clears them. Whoever hosts a match a template was spawned in reads the definitions it brought there, a private template's too.

### template_save_entities_inside

Allowed: bool  
Default: `True`

#509: whether `!template save` of a unit carrying maps (and `!ent clone` of one) keeps the units standing on those maps, the corpses lying there and the maps those units carry in turn. On (default): the whole ship, crew and all; off: the maps' terrain alone (size, voids, tiles, zones, map vars). `!template save ... save_entities_inside=on|off` decides for one save. Either way a spawn rebuilds each map as `<new unit id>_<role>`, with the units' ids kept when free, else numbered.

### tile_block_condition

Allowed: str, a formula expression  
Default: `''`

Default formula deciding whether a TILE blocks an entity from entering its cell. Bindings: tile_x / tile_y (read the tile's data via tile_get/tile_has) and entity[self] = the moving entity (read its vars, e.g. entity[self].flying — define the var via !defvar so the read resolves). Truthy = blocked. This is the fallback; a tile's own `block` data field (or its template's) overrides it per cell — set with `!tile set <x> <y> block "<formula>"`. Empty = tiles never block. Malformed formula = treated as not blocking. Which MOVEMENT kinds honor blocking is set by the block_walk / block_tp / block_push / block_swap rules (all default True). A step also binds move_dir (the direction it moves in) and from_x / from_y (the cell it comes from); a teleport, swap or placement binds them to None. A one-way door: `move_dir != tile_facing(tile_x, tile_y)`.

### tile_description_format

Allowed: str  
Default: `'**{name}** ({x},{y}){?description?}: {description}{/?}{?tags?} ({tags}){/?}{?data?}\\n{data}{/?}'`

#526: how `!tile info <x> <y>` (and the tile of `!map cell`) reads, for everyone; a host adds `full` for the raw form. Placeholders: {name} (the tile's `name` data, else its template's, else the template's name, else `ground`), {x}, {y}, {template}, {description} (its `description` data, else its template's), {tags}, {data} (its data as an indented list, without private paths and tile_description_hidden_data).

### tile_description_hidden_data

Allowed: str  
Default: `'name, description, hooks, action_data, block, opaque, move_block, expires_in, expires_into, expires_when, facing, tags, grants, grant_condition, grant_bodies, looks, sprite_variants, _template, *.glyph, *.glyphs, *.color, *.ascii_color, *.sprite, *.sprites, *.sprite_mirror, *.sprite_layer, *.legend, *.sprite_effects'`

#526: a blacklist for a tile description's {data}, as zone_description_hidden_data.

### tile_description_shown_data

Allowed: str  
Default: `''`

#526: a whitelist for a tile description's {data}, as zone_description_shown_data.

### tile_opaque_condition

Allowed: str, a formula expression  
Default: `''`

Default formula deciding whether a TILE blocks line of sight through its cell. Bindings: tile_x / tile_y (read the tile's data via tile_get/tile_has) and entity[self] = the VIEWER. Truthy = opaque. Overridden per cell by a tile's own `opaque` data field (or its template's) — `!tile set <x> <y> opaque "<formula>"`. Empty = tiles never block sight. Malformed / missing-var = transparent. SEPARATE from tile_block_condition (movement) — set each independently (a window: opaque empty + block true; smoke: opaque true + block empty).

### tile_visibility_condition

Allowed: str, a formula expression  
Default: `''`

Formula expression deciding whether a TILE (its glyph on the map and its !tile list/info/cells rows) is visible to a team POV. Truthy = visible. Bindings: pov_team = viewing team, tile_x / tile_y = the tile coords (inspect data via tile_get/tile_has(tile_x, tile_y, ...)). Empty (default) = all tiles visible. Omniscient views / full reveals bypass it. Malformed = treated as visible. Example: "not tile_has(tile_x, tile_y, 'trap') or tile_has(tile_x, tile_y, 'detected.' + pov_team)".

### time_units

Allowed: str  
Default: `'d:1440,h:60,m:1'`

The time units split_units / format_duration / parse_duration use (#636): `name:size` entries, each size a whole number of the base unit (the one of size 1, which the list must hold), at most TIME_UNITS_MAX entries; a child system's value replaces its parent's whole. Default: days, hours and minutes counted in minutes. A call's `units=` (the same text, or a dict) replaces it for that call.

### tint_fill_opacity

Allowed: int, 0-100  
Default: `40`

Graphics only: opacity (0-100 percent) of the colour square drawn on a zone or tile cell that has a `color` but no sprite or glyph (the ASCII map tints that cell's `.`). 0 = draw nothing.

### transform_hp_mode

Allowed: enum: full, keep, percent  
Default: `'percent'`

How HP carries when an entity transforms (or reverts): 'percent' (preserve the fraction of max_hp), 'keep' (carry current hp, clamped to the new max), or 'full' (use the target statblock's own hp value).

### transform_keep_vars

Allowed: str  
Default: `'@atb_charge'`

Vars that survive every transform, replace and revert: a comma list of var paths and `@<var-name rule>` entries. `@atb_charge` (the default) is the var atb_charge_var names, so the ATB bar carries over and the entry follows a renamed var; `@hp` would keep the hp itself over transform_hp_mode. Examples: `@atb_charge, xp` (experience is the character's, whatever its form), `@atb_charge, xp, quest.flags, inventory` (a shapeshifter keeps its pack), `gold, reputation`. The unit's value at each path replaces the new form's; a path the unit lacks keeps the new form's. On a revert, a path the unit held when it was transformed and holds no longer stays gone (a potion drunk as a wolf). A unit adds its own paths in its `__transform_keep_vars` list (or comma text), which survives too.

### transform_rider_mismatch_mode

Allowed: enum: block, eject  
Default: `'block'`

When a transform breaks a mount: a VEHICLE's new form lacks a slot for some current rider, or a mounted RIDER's new form fails its slot's `condition` or no longer fits the slot's capacity. 'block' refuses the transform (no change); 'eject' dismounts the affected riders to nearby cells (a rider's cell is picked for its new body). If every rider still fits, they stay mounted regardless of this rule.

### turn_forecast_hidden_text

Allowed: str  
Default: `'(a unit out of sight)'`

The line `!turn forecast` shows for a hidden unit's turn under turn_forecast_hidden_units 'text' (no placeholders: it names nothing).

### turn_forecast_hidden_units

Allowed: enum: omit, text  
Default: `'omit'`

How `!turn forecast` shows a turn of a unit the channel's view can't see: 'omit' (default) leaves the turn out, as bare `!turn` does; 'text' shows turn_forecast_hidden_text in its place, so players learn that something unseen acts then. next_turns, a formula function, sees every unit.

### turn_forecast_line_format

Allowed: str  
Default: ``'`{id}` **{name}**'``

How `!turn forecast` names each unit in its list (the unit placeholders of turn_start_message_format, `{short_id}` and `{round}`, the round of that turn, empty under ATB).

### turn_forecast_skips

Allowed: enum: all, next, none  
Default: `'next'`

How the turn forecast (`!turn forecast`, next_turns) treats a unit holding a skips_turn status. The engine can't know when a GM's tick removes the status, so: 'next' (default) marks only the unit's next forecast turn as skipped and assumes nothing after it; 'all' marks every forecast turn of it as skipped; 'none' ignores skip statuses. A turn marked skipped still takes its place in the forecast, and next_turns leaves it out.

### turn_mode

Allowed: enum: atb, team, unit  
Default: `'unit'`

The turn model. 'unit' (default): units take turns one at a time in turn order, a round being every unit once. 'team' (docs/team_turns_design.md): a whole side (a team; each teamless unit is a side of its own) takes its turn at once, its units acting in any order, and every member's turn-start and turn-end effects run together at the side's start and end (step by step across the side, members in the team's order); a round is every side once; `this` / `current` name no unit while a side acts (side_units(), current_team()). 'atb': the Active Time Battle model; rounds are disabled (round_number()/turn_index()/schedule() raise; on_round\_\* hooks, round status ticks, and round schedules never fire) and next_turn picks the entity whose ATB bar fills soonest instead of cycling turn order. Design a system around its turn model from the start: it changes the fundamental turn flow.

### turn_scratch_var

Allowed: str  
Default: `'this_turn'`

#243: a var (a dotted path) each unit's own turn empties as it starts, after copying it into last_turn_scratch_var: a place for marks that last until the end of the turn ("moved this turn", "used the free action"). Only a dict or a list the unit already holds there is emptied; nothing is created (give it with `!defvar add this_turn {}`). Skipped turns empty it, extra turns don't; attached parts follow their body's turn. The GM's own var: changing the rule renames nothing. Empty = off.

### turn_start_hidden_message_format

Allowed: str  
Default: `"It is now an unseen unit's turn."`

The turn_start_message_format line for a channel whose view can't see the unit whose turn it is (no placeholders: it names nothing). Empty = no line.

### turn_start_message_format

Allowed: str  
Default: ``"It is now **{name}**'s turn (id `{id}`)"``

The line `!turn next` ends with, naming whose turn it is now. Placeholders as in entity_line_format ({name}, {id}, {hp}, {team}, any var, {?var?}...{/?} conditionals), plus {short_id} (the id's first 8 characters) and {round}. A viewer outside a disguised unit's team sees the disguise. Empty = no line.

### turnorder_change_policy

Allowed: enum: deferred, live  
Default: `'live'`

When a change to the turn order (an initiative or team change, a spawn, a revive, a death, a turnorder\_\* rule) takes effect mid-round. Under both, each unit takes one turn a round. 'live' (default): the order is re-sorted at once, and the next turn goes to the first unit in it that hasn't had its turn this round, so a unit still to act moves at once (a slow on it makes it act later this round, a haste sooner, past the acting unit too) and a joiner acts this round where its initiative puts it among the units left. 'deferred': this round's order stays as it is: a value change waits for the round end (with a warning), a unit leaving drops out, and a joiner goes after the acting unit, placed by initiative among the units still to act; the round end re-sorts. Before the first turn every change re-sorts at once. `!turn set` gives the turn to a unit whether it has acted or not.

### turnorder_direction

Allowed: enum: highest_first, lowest_first  
Default: `'highest_first'`

Whether higher or lower turnorder_var values act FIRST in the round. 'highest_first' (the default) is what most d20-style systems use; 'lowest_first' fits e.g. roll-under or agility-based systems where the variable is conceptually 'time to act' rather than initiative.

### turnorder_team_grouping

Allowed: enum: average_per_team, highest_per_team, none  
Default: `'none'`

How teams are clustered within the turn order. 'none' (default) ignores teams entirely — every entity sorts on its own turnorder_var. 'highest_per_team' clusters team members together and ranks each team's slot by the best individual turnorder_var in that team. 'average_per_team' uses the team's mean turnorder_var as its slot. Within a clustered team, members sort by individual turnorder_var (using turnorder_direction and turnorder_tiebreaker the same way the top-level sort does). Teamless entities are placed according to turnorder_teamless_position.

### turnorder_teamless_position

Allowed: enum: first, interleaved, last  
Default: `'interleaved'`

Where teamless entities sit when turnorder_team_grouping is enabled. 'interleaved' (default): each teamless entity is treated as a 'team of one' and slotted by its own turnorder_var alongside real teams. 'first': all teamless entities form a single block placed before all teamed entities. 'last': all teamless go after all teamed. The teamless block is always internally sorted by individual turnorder_var. Ignored entirely when team_grouping='none'.

### turnorder_tiebreak_direction

Allowed: enum: highest_first, lowest_first  
Default: `'highest_first'`

Which turnorder_tiebreak_var value goes first on an initiative tie: highest_first (default) or lowest_first. Independent of turnorder_direction.

### turnorder_tiebreak_var

Allowed: str  
Default: `''`

A unit var (`dex`, or a dotted path like `stats.agi`) that breaks a tie in turnorder_var BEFORE turnorder_tiebreaker does: the higher value goes first (turnorder_tiebreak_direction). A unit without a number there goes after those with one. Under turnorder_team_grouping it also breaks a tie between team slots (read on each team's leading member) and between a slot and a teamless unit. It names a var the GM already keeps, so changing it renames nothing. Empty (default) = off.

### turnorder_tiebreaker

Allowed: enum: id, insertion_order, name, random_stable  
Default: `'name'`

How to resolve ties when two entities have the same turnorder_var (or two teams have the same group score). 'name' (default): alphabetical by display name, then id. 'id': by entity id only. Numbers in a name or an id count as numbers: goblin, goblin2, goblin10. 'insertion_order': order entities were added to the match (oldest first). 'random_stable': seeded by (the match's RNG seed, round_number) so the order is stable within a round but reshuffles between rounds — useful for systems that want randomized initiative ties without rerolling each turn.

### turnorder_var

Allowed: str  
Default: `'initiative'`

Variable name in entity vars used for turn-order priority (e.g. 'initiative', 'ship_agility').

Names a unit var: changing it renames that var on every unit of the system's matches.

### undo_channel_bindings_mode

Allowed: enum: confirm, keep, revert  
Default: `'keep'`

What an undo / `!history restore` does with the match's channel bindings (`!match bind`, incl. each channel's `pov=`). A snapshot carries the bindings as they were when it was taken, but the channels themselves stay attached to the match, so undoing past a bind would leave that channel ACTIVE but UNBOUND — i.e. omniscient, showing a fogged board in full. 'keep' (default) = bindings are live setup, not game state: the current bindings survive every undo. 'revert' = restore the snapshot's bindings, and DETACH any channel that was bound now but not in the snapshot (it stops pointing at the match — no leak). 'confirm' = when the snapshot's bindings differ from the current ones, refuse and list the differences; re-run with `bindings=keep` or `bindings=revert`. Any undo/restore accepts a `bindings=keep|revert` token that overrides this rule for that one call.

### undo_confirmation_command_threshold

Allowed: int, 0 or more (-1 = unlimited)  
Default: `-1`

Undoing this many or more commands requires `confirm`. Default -1 = never prompt (commands are small-grain, low-risk). Set a positive value to require confirmation past that count.

### undo_confirmation_round_threshold

Allowed: int, 0 or more (-1 = unlimited)  
Default: `1`

Undoing this many or more rounds requires `confirm`. Default 1 (any round-undo prompts, since a round is a lot of state). -1 disables. The same `confirm` token applies to `!undo to round X` regardless of distance — that command is conceptually a 'big jump' and always prompts.

### undo_confirmation_turn_threshold

Allowed: int, 0 or more (-1 = unlimited)  
Default: `3`

Undoing this many or more turns requires the user to repeat the command with a trailing `confirm` token. Smaller undos go through silently. Default 3. -1 disables the prompt entirely; 0 means every turn-undo prompts (since 'n >= 0' is always true for a valid undo).

### unit_done_condition

Allowed: str, a formula expression  
Default: `''`

Under turn_mode team: an expression (self = a unit taking the side's turn) saying the unit is done for the turn, e.g. `len(usable_actions(self, tag='not free')) == 0`. It only describes: `!turn` and unit_done() show the unit done, and side_auto_end counts it, but it refuses nothing. A unit's `__done_condition` var replaces it for that unit. Empty = no unit is done by itself (`!turn done <unit>` marks one).

### unit_tag_sources

Allowed: str  
Default: `'equipped'`

Comma-separated vars roots walked for `grants_unit_tags` lists: a container under one of them (an equipped item) gives its holder those tags while it stays there; the same item in `inventory` gives nothing. Per-entity override: the `__unit_tag_sources` var (replaces this list) and/or `__unit_tag_sources_add` var (extends it).

### unseen_map_display

Allowed: enum: blank_named, blank_unnamed, hidden, show  
Default: `'blank_unnamed'`

How a map a team hasn't seen shows to that team's channels. A map is unseen by a team when fog is on there and the team has no unit on it, no reveal on it and no fog memory of it; an omniscient view and a fog-less map always see it. 'show' renders it (all fog); 'blank_named' gives a blank board naming it (unseen_map_message_format); 'blank_unnamed' (default) gives a blank board without its name: it counts in the map list as an unexplored map, but naming it is refused like a map that doesn't exist; 'hidden' leaves it out of everything the team can query (lists, boards, `map=`, `!map <name>`, completion) and out of its map counts, until a unit of the team steps in. Each map can override it (`!map unseen <mode> map=<name>`, the map var named by map_unseen_var).

### unseen_map_message_format

Allowed: str  
Default: `"🌫️ {map}: your side hasn't seen this map yet."`

The text of a blank board (an unseen map under blank_named / blank_unnamed, see unseen_map_display). {map} is the map's name, or unseen_map_unnamed_label when the map shows unnamed. ASCII and image boards show the same text.

### unseen_map_unnamed_label

Allowed: str  
Default: `'Unexplored map'`

What a map showing unnamed (unseen under blank_unnamed) is called in map lists, board headers and blank boards.

### var_hook_recursion_limit

Allowed: int, 1-1024 (capped by the bot owner's ceiling)  
Default: `64`

Maximum depth of var-event recursion before further hook firing is suppressed. A var-hook passive's formula may itself write vars, which triggers more events. If a chain exceeds this depth a warning is logged and further hooks in the chain don't fire — the underlying writes still happen, only event-firing is suppressed. Default 64 is plenty for legitimate cascades; if you hit it, you almost certainly have an infinite loop. Past about 170 levels Python's own stack runs out first: the chain then stops with a warning on the passive that went too deep.

### var_hook_warning_verbosity

Allowed: enum: detailed, minimal, off  
Default: `'minimal'`

Verbosity of soft warnings for destructive var writes. Levels: 'off' = no warnings; 'minimal' = warn only on recursion-limit hits (default); 'detailed' = also annotate every destructive write (one that replaced an existing subtree) with the count of removed keys — e.g. writing `inventory = 5` over a populated inventory dict.

### var_labels_enabled

Allowed: bool  
Default: `False`

Show players the system's var labels (`!system labels`) in place of var keys: in the description's data section and where a placeholder of the short card or the roster line prints a dict's keys. GM reads (`!ent dump`, `!find show:`, formulas, selectors) always show the keys.

### var_name_collision

Allowed: enum: existing, refuse, tracked  
Default: `'tracked'`

Each unit remembers the var names it uses for the unit-var rules (hp_var, max_hp_var, turnorder_var, team_var, tags_var, footprint_width_var / \_height_var, atb_charge_var, the size vars, disguise_var, fog_vision_radius_var and the other rules whose name ends in \_var and names a var the engine reads). When a rule names a different var than a unit remembers (`!system set default hp_var health`, a template saved under another system, an old snapshot restored), the unit's var moves to the new name, silently (no var hooks), and its clamps follow. This rule decides when the unit already has a var under the new name: 'tracked' (default) = the var the unit used moves there and overwrites it (noted in the reply); 'existing' = the var already there stays and the old one is left as plain data; 'refuse' = the rule change (or the spawn) is refused, naming the units.

### var_schema_mode

Allowed: enum: off, refuse, warn  
Default: `'refuse'`

What the system's var schemas (`!system schema`: a var path -> what the var holds when it exists, a type with choices or bounds) do with a value that breaks one, written to a unit's, a body part's or a corpse's vars (by a command, a formula, a spawn, a summon, a transform) or held by a template or prefab being saved or imported. `refuse`: the write fails (a formula error inside a formula, ❌ for a command). `warn`: the value is stored, and the command ends with a ⚠️ naming it. `off`: schemas are only read by `!system lint`. A missing var is always fine; an `int` schema stores 5.0 as 5 in every mode but off. Engine vars (hp, team, footprint, ...) take no schema: the engine types them already. A schema added over existing data changes nothing; its reply and `!system lint` name the units whose values break it.

### viewport_button_step

Allowed: int, 0 or more  
Default: `0`

Tiles per Discord pan-button click (0 = half the viewport — a half-screen scroll). The `!map pan <dir> [n]` command pans an exact n instead.

### viewport_follow_margin

Allowed: int, 0 or more  
Default: `3`

`!map follow <eid> | turn`: how near the followed unit's body may come to the window's edge, in cells, before the window is centred on it again (each axis on its own). 0 = only once it leaves the window; half the window or more keeps it centred.

### viewport_height

Allowed: int, 1 or more  
Default: `28`

Max map rows shown at once before a vertical viewport engages (see viewport_width).

### viewport_mode

Allowed: enum: auto, off, on  
Default: `'auto'`

When the map viewport engages: 'auto' (Discord on, CLI/harness off), 'on' (all surfaces), or 'off' (never — always render the whole grid). Caps are viewport_width / viewport_height.

### viewport_width

Allowed: int, 1 or more  
Default: `28`

Max map columns shown at once before a horizontal viewport engages. A grid wider than this renders a window and the channel pans it (`!map pan left|right`). The 28 default keeps a full window with coordinate rulers inside one Discord message.

### void_blocks_sight

Allowed: bool  
Default: `False`

Whether a void cell blocks sight lines that cross it. Off (default): a void is nothing, so sight passes over it (place opaque tiles for a wall). On: a void is opaque to every viewer, with the los_corner_mode corner rules. Each map can override it (`!map var set void_blocks_sight on map=<name>`, the map var named by map_void_blocks_sight_var).

### void_glyph

Allowed: str  
Default: `' '`

ASCII: the character drawn on a void cell (a cell of the map's rectangle that doesn't exist, `!map void`). Default a space, so the map shows its shape. Only the first character is used; empty = a space.

### void_sprite

Allowed: str  
Default: `''`

Graphics: the sprite KEY drawn on a void cell. Empty (default) draws nothing there: no background, border or fog, so the image shows the map's shape.

### void_under_fog

Allowed: enum: fog, show  
Default: `'show'`

Whether fog covers void cells. 'show' (default): a void always shows as a void, so players see the map's shape as on a table. 'fog': a void the team can't see is drawn as fog like any unseen cell (a secret shape); one it sees, or remembers under fog memory, shows as a void.

### watcher_chain_limit

Allowed: int, 1-256 (capped by the bot owner's ceiling)  
Default: `16`

How many times watchers are re-checked after one command. A watcher's effect can make another watcher's condition true; the checks repeat until a pass fires nothing new, so a chain settles inside the command that started it (and shares its undo step). Past the limit the rest of the chain waits for the next command that changes the match (a read such as `!list` doesn't continue it), with a warning.

### watcher_sources

Allowed: str  
Default: `'equipped'`

Comma-separated vars roots walked for `watchers` bundles a unit holds (#149): an item under one of these containers brings its watchers (name -> {condition, effect, once}, read with self = the holder and `watcher_source` = the item's path), while the same item in `inventory` doesn't. The unit's own `watchers` var, its statuses' `watchers` (instance, definition, level entries) and its team data's `watchers` are always read on top. Per-unit override: `__watcher_sources` (replaces this list) and / or `__watcher_sources_add` (extends it).

### zone_block_condition

Allowed: str, a formula expression  
Default: `''`

Default formula deciding whether a ZONE blocks an entity from entering any of its cells. Bindings: zone_name and entity[self] = the moving entity. Truthy = blocked. A zone's own `block` data field overrides it (`!zone set <name> block "<formula>"`). Empty = zones never block. Malformed = not blocking. A cell is blocked if its tile OR any covering zone blocks the mover. Also bound: tile_x / tile_y (the cell entered), and for a step move_dir / from_x / from_y (None for a teleport, swap or placement), so `move_dir != zone_facing(zone_name)` makes a one-way zone.

### zone_description_format

Allowed: str  
Default: `'**{name}**{?description?}: {description}{/?}{?tags?} ({tags}){/?}{?actions?}\\nActions: {actions}{/?}{?data?}\\n{data}{/?}'`

#526: how `!zone info <name>` (and each zone of `!map cell`) reads, for everyone; a host adds `full` for the raw form. Placeholders: {name} (the zone's `name` data, else its name), {id} (its name), {description} (its `description` data, else its definition's), {tags}, {actions} (the actions it grants, #338), {owner}, {def}, {cells} (how many), {data} (its data as an indented list, the private paths, #437, and zone_description_hidden_data left out). `{?key?}...{/?}` prints its inside only when the key holds something.

### zone_description_hidden_data

Allowed: str  
Default: `'name, description, hooks, action_data, block, opaque, move_block, expires_in, expires_into, expires_when, facing, tags, grants, grant_condition, grant_bodies, looks, sprite_variants, _template, *.glyph, *.glyphs, *.color, *.ascii_color, *.sprite, *.sprites, *.sprite_mirror, *.sprite_layer, *.legend, *.sprite_effects'`

#526: a blacklist for a zone description's {data}: a path hides it and what lies under it, `*.<key>` that key at any depth. `__` keys never show; the default hides the look, mechanics and bookkeeping keys.

### zone_description_shown_data

Allowed: str  
Default: `''`

#526: a whitelist for a zone description's {data}: comma-separated data paths; empty = every path. zone_description_hidden_data still applies inside them.

### zone_move_block_condition

Allowed: str, a formula expression  
Default: `''`

Whether a cell blocks a ZONE moving onto it (zone_move / zone_step / `!zone move`; docs/terrain_design.md §4). Read for each cell the move newly covers; truthy = the move (or that step) doesn't happen. Bindings: zone_name, zone_map, tile_x / tile_y (the cell entered), from_x / from_y (the cell of the zone it comes from), move_dir (the step's direction, None for a jump of more than one cell) and entity[self] = the unit whose turn it is. A zone's own `move_block` data, else its definition's, overrides it (a bool or a formula). Off the map and void cells always block; units block only when the condition says so (`cell_entity(tile_x, tile_y) != ''`), walls when it reads them (`tile_has_tag(tile_x, tile_y, 'wall')`). Empty = nothing else blocks. Malformed = not blocking.

### zone_opaque_condition

Allowed: str, a formula expression  
Default: `''`

Default formula deciding whether a ZONE blocks line of sight through any of its cells. Bindings: zone_name, tile_x / tile_y, entity[self] = the viewer. Overridden by a zone's own `opaque` data field (`!zone set <name> opaque "<formula>"`). A cell blocks sight if its tile OR any covering zone is opaque.

### zone_outline_width

Allowed: int, 1-50  
Default: `12`

How thick an outlined zone's edge is drawn in images (#335, `!zone draw <name> outline`), in percent of a cell's side. The text map shows such a zone's glyph and colour on its edge cells.

### zone_owner_lost

Allowed: enum: clear, delete, keep  
Default: `'keep'`

#358: what a zone does when its owner (`!zone owner`, owner= on zone_spawn / zone_place / `!zone place`) dies or leaves the match: keep (default; it stays and keeps naming the owner while the owner's corpse holds the id, so a revive finds it again; an owner gone for good leaves it ownerless), clear (it stays, ownerless) or delete (it goes, no on_expire). The packets a zone's hooks deal default their dealer to its owner while the owner is in play, so a wall of fire credits its caster with the kill.

### zone_status_grant_bodies

Allowed: enum: all, root  
Default: `'root'`

Which units of a body a status-granting zone (#136, `!zone grant`) puts its statuses on. 'root' (default): the body's root unit only, once, while any cell of the body (its footprint, a located part's or a region part's cells) is inside the zone. 'all': every unit with a cell inside, located and region parts included; a glued part follows the unit it is glued to. A zone or zone definition overrides it with `!zone grant_bodies` / `!zone def grant_bodies`. Hidden riders (off the ground) and dead units never receive grants.

### zone_visibility_condition

Allowed: str, a formula expression  
Default: `''`

Formula expression deciding whether a ZONE (its glyph on the map and its !zone listing rows) is visible to a team POV. Truthy = visible. Bindings: pov_team = viewing team, zone_name = the zone (inspect via zone_get/zone_has(zone_name, ...)). Empty (default) = all zones visible. Omniscient / full reveals bypass it. Malformed = visible.
