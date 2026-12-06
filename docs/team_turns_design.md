# Team turns (#143, with #262): design in progress

Status: being settled with the user; nothing is built. §1-§9 were decided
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

## 3. Acting during a side turn

- **Free play** (user call, as Wesnoth): during the side's turn any of its
  units moves and uses actions, in any order, interleaved. No unit "takes"
  a turn; nothing starts or ends per unit.
- Units "done" for the turn: open (§10, 13-15). The user's direction: a GM
  condition decides whether a unit is done, e.g. "no usable actions but
  ones with a blacklisted tag".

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
- Timing: a grant doesn't wait for the unit's own side (user call: a unit
  of team 2 granted a turn during team 5's turn gets it sooner). When
  exactly is open (§10, 8).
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

- **8. When an extra turn runs.** (a) Right after the side turn under way
  ends, before the next side, as unit mode runs one after the turn under
  way (recommended: interrupting a side means suspending it and carrying
  its done marks and turn state across); (b) at once, suspending the side
  under way and resuming it afterward. A grant to a member of the acting
  side, and a whole-team grant, would queue at the same point.
- **9. One turn a round per unit** (user: discuss in detail during the
  build). The problem: a unit that switches to a team that hasn't acted
  this round would act twice. Proposed: `round_acted` keeps recording
  units, and a unit that acted with one side doesn't act with another the
  same round; a unit joining (spawn, revive) during its own side's turn
  acts at once.
- **13. What a done unit is.** (a) A manual mark, `!turn done <unit>` or
  `end_turn()` naming it, that refuses the unit's further typed actions
  this side turn; (b) a rule `unit_done_condition` (expression, self = the
  unit, empty = never done by itself) with a per-unit `__done_condition`,
  which only describes: the roster and forecast show the unit done,
  `unit_done(eid)` reads it. Recommended: both, the condition refusing
  nothing (a "nothing left but free actions" condition must not block the
  free actions).
- **14. `usable_actions(eid, tag=<filter>)`**: the actions the unit could
  start now, judged without a target (its condition, cooldown, the
  own-turn check, forbids, actor tag filters, suppressed status actions);
  the user's example becomes `len(usable_actions(self, tag='not free'))
  == 0`. Targets aren't judged (range lives in the GM's
  `target_condition`). Recommended.
- **15. `side_auto_end`** (default off): on, the side passes as `!turn
  next` once every unit of it is done, read at `end_turn()`'s settle
  point after each command; the conditions share a per-command cap like
  `watcher_unit_checks`. Recommended off by default, with the cap.

## 11. Later

- **Alternating activation** (Kill Team, Descent, Lancer; was in #262): a
  side activates one unit, then play passes to the next side, until every
  unit has acted. A third mode built on §3's done mark.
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
5. Done marks, `usable_actions`, `side_auto_end` (§10).

Tests: one scenario per behaviour plus refusals, on multi-tile units,
body parts and riders; a side-turn forecast differential like the unit
one (forecast against the turns that followed).
