# Team turns (#143, with #262): design in progress

Status: design settled with the user; steps 1-4 of §12 are built (CLAUDE.md §7.3 "Team turns"), 5 to come. Choices made while building, beyond §1-§9: an extra side turn follows the extra-turn rules (extra_turn_passives, extra_turn_status_ticks, extra_turn_schedules, extra_turn_skippable) and doesn't count as the side's turn of the round; `!turn set` during an interruption ends the waiting side's turn too; a turn_mode change mid-round clears the side state (switch between rounds). §1-§9 were decided
in chat, §10 lists what is still open, §11 what waits for later. Read this
whole file before building, and ask before deviating from it.

The mode: a whole side takes its turn at once. Any of its units act in any
order, interleaved freely (Wesnoth), and the per-turn effects of every
member (status ticks, cooldowns, turn passives) run together at the start
and end of the side's turn. As rounds stop being a concept under ATB, the
current unit stops being one here: features that name "the unit whose turn
it is" are adjusted or refused (§6).

## 1. The mode rule

- `turn_mode`: `unit` (today's turns), `team` (side turns), `atb`. It
  replaces `atb_enabled`; every reader of that rule reads `turn_mode ==
  'atb'` (user call: the three exclude each other, and backwards
  compatibility doesn't matter).

## 2. Sides and their order

- A side is a team: its living units (body root's team, as every team
  check). **Each teamless unit is a side of its own** (user call), placed
  by `turnorder_teamless_position` as team grouping places it today.
- Order (user call, both): an optional list rule (working name
  `team_turn_order`, e.g. `blue,red`) wins where set; teams not on it come
  after the listed ones, by the team-slot score `turnorder_team_grouping`
  already computes (highest / average initiative; `none` reads as
  `highest_per_team` in team mode). Sides re-sort under the existing
  change policy (live / deferred), as units do today.
- A round is every side once; `round_number()`, round hooks and round
  schedules work as in unit mode.
- Proposed when building (confirm then): a side is named by its team in
  lists and replies, a teamless side by its unit's id.

- **Units changing team mid-round** (user call: option C of three). The
  match records which sides have had their turn this round (side order,
  §2) and which units have. A rule (working name `team_switch_turns`):
  - `once` (default): a unit acts once a round whatever its team. A unit
    counts as having had its turn once it was on a side when that side's
    turn began, or joined the side during its turn. Switched to a side
    still to act after acting, it stays marked as acted there: its typed
    actions are refused like a done mark and its per-turn effects are
    skipped. A GM who wants a converted unit to act at once grants it an
    extra turn (§7, which interrupts).
  - `side` (Wesnoth): a unit acts whenever its current team's side acts,
    so one switched to a later side acts again, its per-turn effects run
    again too.
  One rule governs acting and per-turn effects together (user call).
  Either way: a unit switched to a side that already acted waits for the
  next round; a revive keeps the unit's round memory, a new unit under a
  freed id starts fresh; a joiner (spawn, summon, revive) on the acting
  side acts now, on a side still to come acts with it, on a side done
  this round waits; a new side appearing mid-round is placed by the
  change policy (`live`: sorted among the sides still to act;
  `deferred`: as joiners are placed today); a side whose score rises past
  the acting side under `live` still gets its turn this round; a side
  emptied during its own turn (all its units dead or switched away) ends
  that turn by itself.

## 3. Acting during a side turn

- **Free play** (user call, as Wesnoth): during the side's turn any of its
  units moves and uses actions, in any order, interleaved. No unit "takes"
  a turn; nothing starts or ends per unit.
- **Done units** (user call: both kinds). A manual mark, `!turn done
  <unit>` or `end_turn()` naming the unit, refuses its further typed
  actions this side turn. A rule `unit_done_condition` (expression, self
  = the unit, empty = never done by itself) with a per-unit
  `__done_condition` only describes: the roster and forecast show the
  unit done, `unit_done(eid)` reads it, and it refuses nothing (a
  "nothing left but free actions" condition must not block the free
  actions).
- **`usable_actions(eid, tag=<filter>)`** (user call): the actions the
  unit could start now, judged without a target (its condition, cooldown,
  the own-turn check, forbids, actor tag filters, suppressed status
  actions); the user's example condition is `len(usable_actions(self,
  tag='not free')) == 0`. Targets aren't judged (range lives in the GM's
  `target_condition`).
- **`side_auto_end`** (user call, default off): on, the side passes as
  `!turn next` once every unit of it is done (mark or condition), read at
  `end_turn()`'s settle point after each command; the conditions read for
  it share a per-command cap like `watcher_unit_checks`.

## 4. Per-turn effects

- At the side's turn start, then at its end, the unit-mode turn sequence
  runs **step by step across the side** (user call): each step for every
  member before the next step, members in the team's own list order (its
  internal turn-order sort). Start: the scratch-var reset (`this_turn` /
  `last_turn`), turn_start status ticks and automatic countdowns, the
  on_turn_start passives, turn schedules. End: turn_end ticks and
  countdowns, cooldown ticks, on_turn_end passives. The exact unit-mode
  order of those steps is kept, only spread across the side.
- Attached parts ride their body's clock as today; a part with its own
  initiative belongs to its team's side like any unit.
- Deaths happen as they come; every step re-checks each unit (ghost
  firing, CLAUDE.md §5).
- Skipped units: a unit holding a `skips_turn` status can't use typed
  actions during its side's turn; on_turn_skipped fires for it at the
  side start, and its ticks and countdowns still run with the side.

## 5. Hooks and bindings

- `on_side_start` / `on_side_end` (user call): once per side turn, on
  team passives and global passives.
- Binding `side_team` (the side's team; for a teamless side, None and
  `side_units()` holds the unit) readable from any formula, and the
  function `current_team()`.
- `side_units()` (loopable): the acting side's living units, which a
  team-mode system uses where a unit-mode one names the current unit
  (user direction). During a unit's extra turn (§7) it is that unit alone.

## 6. `this` and `self`; what changes and what is refused

- The split (user direction, wording to stay consistent in the PR):
  `this` (and `current`, kept as its alternative, user call) is the unit
  whose turn it is; `self` is the unit a formula is about. The code
  already binds them so (a var hook's `self` is the written unit, `this`
  the turn unit); CLAUDE.md §7.2 said otherwise and is fixed. The PR
  removes the places where `self` falls back to the turn unit: a global
  handler of an event emitted without a target, `parent` without a
  `self`; more found while building are listed here. There `self` is
  unbound and a formula writes `this` when it means the turn unit.
- **Refused in team mode** (user approved, as rounds are under ATB): the
  `this` / `current` tokens and `current_entity_id()` / `current_id()`
  while a side (not a unit's extra turn) is acting, `turn_index()`,
  `!turn set <unit>` (becomes `!turn set <team>`), `active_unit_highlight`
  (draws nothing). The turn-start line becomes its own
  `side_start_message_format` with `{team}`.
- **Counted per side turn:** `turns_elapsed`, the turn autosave and `!undo
  turn` step per side turn; `own_turns(eid)` counts its team's side turns;
  `actions_used` / `reactions_used` with `since='own_turn'` mean the unit's
  current or last side turn.
- **Own-turn actions** (`actions_need_own_turn`, an action's `own_turn`,
  user call: adjusted, not refused): usable while the unit's side is
  acting or during the unit's own extra turn. Parts and riders act with
  their body's or vehicle's side, a vehicle with its riders'.
- **Clocks tied to a unit's turn:** `schedule_on(eid)` fires at the unit's
  side turn; source-clock status ticks (`source_turn_start` / `_end`) at
  the applier's side turn; cooldowns tick at the side's turn end.
- `!turn forecast` / `next_turns()` list sides; `!turn why` names the side
  order and the team's score.

## 7. Extra turns

- Both kinds (user call): `grant_turn(<unit>)` gives a unit a solo turn
  (only it, its attached parts and riders act; `this` is that unit),
  `grant_turn('team:<t>')` (working form) gives a side an extra side turn.
- Timing (user call): an extra turn interrupts the side turn under way.
  A grant made during team 5's turn to a unit of team 2 suspends team
  5's turn; the extra turn runs, and team 5's turn resumes where it
  stopped, its done marks kept and its side-start effects not run again.
  Proposed when building (confirm then): the extra turn starts at the
  end of the command that granted it (the settle point `end_turn()`
  uses), never in the middle of a formula; several grants run one after
  another before the side resumes; `!turn next` ends the extra turn; the
  extra turn counts in `turns_elapsed`, the resumption doesn't.
- A unit's extra turn keeps the unit-mode rules for what fires
  (`extra_turn_passives`, `extra_turn_status_ticks`,
  `extra_turn_schedules`, a status's `extra_turn_ticks`).

## 8. Ending a side

- `!turn next` passes to the next side, gated as today (hosts, or the
  approval queue for a player) (user call). `end_turn()` ends the side
  turn.

## 9. Reactions

- Unchanged (user call). Units of every side may react, the acting side's
  included: reacting to one's own side is intended (blocking a teammate's
  friendly-fire attack). An open window holds `!turn next` as today.

## 10. Open questions

Nothing open; questions raised while building go here.

## 11. Later

- **Alternating activation** (Kill Team, Descent, Lancer; was in #262): a
  side activates one unit, then play passes to the next side, until every
  unit has acted. A third mode built on §3's done marks.
- **Limited activations** (user, chess-like): a side may use at most N
  units in its turn, then the turn ends (chess: 1, any unit each time).
  Alternating activation is N = 1 plus §10 9's once-a-round rule; design
  the two together.
- **A ready vote** for ending a side (each of the side's players marks
  ready).
- #144 phase-based rounds stays its own idea.

## 12. Build order (proposed) and tests

1. The `this` / `self` split (§6 first bullet), alone: it touches every
   mode.
2. `turn_mode` replacing `atb_enabled`.
3. Sides, side order, the side turn sequence (§2, §4), hooks and bindings
   (§5), `!turn next` / `set` / forecast / why.
4. The adjusted and refused features (§6), extra turns (§7).
5. Done marks, `usable_actions`, `side_auto_end` (§3).

Tests: one scenario per behaviour plus refusals, on multi-tile units,
body parts and riders; a side-turn forecast differential like the unit
one (forecast against the turns that followed).
