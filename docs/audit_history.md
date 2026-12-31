# Audit history

The narratives of the hands-on audit passes. The lasting rules these passes
produced live in CLAUDE.md (process, bug classes) and `docs/reference/` (each
subsystem's invariants, the audit toolkit); this file keeps the detail: what was swept, what was verified clean, the
measurements, and the harness mistakes made along the way. Scenario numbers are
as of the pass. Read it when auditing an area, to see what was already covered.
Pass 1 predates this file and left no entry.

## Pass 2
- **Audit-pass-2 bug fixes (scenarios 468-473).** A second interaction-bug
  sweep (zones / fog-LOS / movement subsystems). Fixed:
  - **`move_group_dirs` now validates the whole footprint + blocking** (was
    anchor-only). Phase 1 checks every swept-footprint cell for bounds + the
    `block_walk` condition each step, and the FINAL footprint for occupancy
    (footprint-aware `cell_occupant`, fellow group members treated as
    transparent via `_occupancy_ignore(extra=...)`) — so a multi-tile member
    can't march off-grid / onto another body's non-anchor cells, and a group
    can't walk through an impassable tile/zone/corpse. Mirrors the
    single-entity `Entity.move_dirs` contract. Scenarios 468-469.
  - **LOS-only vision casts from the whole body** (`_entity_has_los` /
    `_team_has_los`). They used the anchor cell only, disagreeing with
    `_member_sees` (which checks every footprint cell) — so a large viewer's
    `can_see_losonly` / `team_sees_cell_losonly` was wrong. Now ANY footprint
    cell with a clear line counts. Scenario 470.
  - **`_restamp_parts_for` carries a part's auras + sub-parts.** It snapped a
    part's position but never re-stamped that part's anchored aura or its own
    sub-parts (a part-of-a-part) — same class as the nested-mount bug fixed in
    #80. Now walks the whole part subtree (BFS via `entity_part_subtree`,
    parents first) and re-stamps each moved part's auras. Scenario 471.
  - **`hidden_rider_grants_vision` rule (default False).** A hidden rider
    (passenger in a region-less slot) was excluded from being SEEN but still
    contributed to its team's vision/fog — an asymmetry. Now gated by the rule
    via the shared `_vision_member_ok` (used by `_team_sees` / `_team_has_los`
    / `_record_vision`); default off = symmetric (a passenger grants no
    sight). An explicit per-entity `can_see(<rider>,...)` is unaffected.
    Scenario 472.
  - **`resize_grid` shifts `channel_views`.** Resize repositions all
    coordinate-bearing content by the anchor offset but had missed the
    per-channel viewport CAMERA (added after resize was written), so a
    center/edge-anchored resize left the camera framing the wrong region. Now
    offset like everything else (resolve_viewport re-clamps on read).
    Scenario 473.

## Pass 3
- **Audit-pass-3 fix: attached parts share the parent's TURN CLOCK (scenarios
  474-477).** Three per-unit "clocks" iterated only `turn_order` members (round)
  or the active entity (turn). Attached parts carry no initiative (excluded from
  turn_order), so a glued/region/located part's statuses, turn/round passives,
  and turn-scheduled effects NEVER fired — silently contradicting the doc
  ("parts tick normally; a part's tick can `damage_part(self,n)` to route to
  main"). Fix shape (user-approved): a part rides its parent's clock. The shared
  `Match._attached_tick_parts(base_targets)` BFS-walks each base target's part
  subtree and returns the parts that LACK independent initiative, STOPPING
  descent at an independent part (it's its own target and ticks on its own turn,
  carrying its own sub-parts) — deduped so a deep part isn't double-counted and
  an independent part reached via both its own turn-order slot and its parent
  isn't double-ticked. Wired into all three clocks:
  - **Statuses:** `fire_status_tick` appends the helper's parts to its targets.
    Each part's own definition `tick_when` still gates whether it fires.
  - **Turn/round passives:** `fire_hook` gained an `own_only_targets` param —
    those ids fire ONLY their entity-owned passives, NOT match-wide globals or
    team passives (which already fired once per acting unit, so they must not
    re-run per part). The six `on_turn_*`/`on_round_*` calls in `next_turn` /
    `_advance_index` pass `own_only_targets=self._attached_tick_parts(...)`.
  - **Turn-scheduled effects:** the two `fire_scheduled_turn(cur/new_cur)` sites
    also call it for each attached part.
  So a DoT/regen/bleed on a limb both lives on the limb and (via
  `damage_part(self,n)`) can bleed into the main body. (Also re-audited and
  found correct: `Match.to_dict`/`from_dict` round-trips every persistent field
  — `pending_requests` is intentionally runtime-only — and push/pull/swap are
  footprint-aware for multi-tile bodies.)

- **Audit-pass-3 fix: action rollback preserves ALL runtime-only state
  (scenario 478).** `action._rollback_match` restores a failed action's
  transaction by rebuilding the Match from the pre-state snapshot and copying
  its fields back, then re-applying a curated list of runtime-only (underscore)
  fields the snapshot doesn't carry. That list had gone STALE — it missed the
  event-bus fields (`_event_stack`/`_event_depth`/`_event_warned`/
  `_event_warnings`) and others (`_summon_count`, `_death_processing`,
  `_death_check_suppressed_ids`, `_alive_eval_depth`, `_vision_memo`,
  `_turn_order_dirty`, `_request_seq`, `pending_requests`). The headline crash:
  an action that `emit()`s an event whose handler runs a FAILING sub-action —
  the sub-action's rollback wiped the LIVE `_event_stack` (holding the outer
  emit's frame), so the handler's next `event_get` and the emit's own cleanup
  hit "pop from empty list", crashing the whole outer action. Fix: preserve the
  COMPLETE set of runtime fields (rollback only restores SERIALIZED state;
  transient in-flight state — the emit stack, summon budget, etc. — must
  survive). The list must stay in sync with Match's underscore fields; a
  `hasattr` guard makes a future-missing name a no-op rather than a crash.
  COMPANION fix in `run_action`: because `_summon_count` is now PRESERVED across
  a rollback, the choice-REPLAY loop (which rolls back + re-runs the body per
  interactive `choose`) resets it to the action-start value each attempt —
  otherwise a summon-before-`choose` would accumulate the per-command summon
  budget across replays and falsely hit `summon_event_limit`. Snapshotted
  alongside the existing per-attempt RNG/cursor/buffer resets.

- **Audit-pass-3 fix: a turn_end tick that empties the turn order no longer
  crashes next_turn (scenario 479).** PRE-EXISTING (parts-independent): if a
  `turn_end`/round hook or status tick removed the LAST entity in `turn_order`
  (e.g. a lethal DoT on the only combatant — now also reachable via a part tick
  routing `damage_part` to its vital parent), `next_turn` then computed
  `(active_index + 1) % len(turn_order)` against an empty order →
  ZeroDivisionError (surfacing as a 💥). Guarded every point a hook/tick can
  empty the order: `_advance_index` bails if `turn_order` is empty; `next_turn`
  returns `(None, log)` after the opening round_start, after `turn_end` hooks,
  and after `_advance_index`'s round-wrap ticks; `_skip_to_eligible` stops on an
  emptied order and clamps a stale `active_index`. A two-combatant table where
  one self-kills still advances cleanly to the survivor.

- **Audit-pass-3 enhancement: `!mod show` flags unrecognized modifier ops
  (scenario 480).** The fold (`_apply_modifier_op`) treats an op outside the
  recognized set (`add`/`inc%`/`more%`/`set`/`min`/`max`, now the module
  constant `MODIFIER_OPS`) as a lenient ADD — convenient, but it silently
  swallows a typo like `inc` for `inc%` (a flat +N instead of a %). Behavior is
  UNCHANGED (still lenient-add, so no existing match breaks); `!mod show` now
  marks any such line with ⚠️ and appends an advisory naming the bad op(s) +
  the valid set, via `Match.unknown_modifier_ops(mods)`. Read-only diagnostic
  surface only — the fold itself doesn't warn (no clean channel mid-formula).

## Pass 4
- **Audit-pass-4 fixes: multi-tile interaction sweep (scenarios 491-492).** A
  fourth interaction-bug sweep, this time hunting anchor-only assumptions in
  OLDER features against multi-tile entities (three read-only survey agents
  across zones/auras/tiles, vision/LOS/targeting, and AoE/spawn/corpse/mount;
  every flagged candidate verified in code before fixing). Two real bugs found
  + fixed; the rest of the surface re-confirmed footprint-correct.
  - **`move_group_dirs` fired tile/zone movement hooks at the ANCHOR cell
    only.** Group movement (`!ent move group:<name> ...`) validated the whole
    swept footprint (audit-pass-2) but then fired `on_enter`/`on_exit`/`on_stop`
    via the anchor-only `fire_tile_hook`/`fire_zone_*_hooks` instead of the
    footprint-aware `fire_footprint_tile_*`/`fire_footprint_zone_*` that
    `Entity.move_dirs` uses — contradicting its own docstring ("per intermediate
    tile … same as single-entity move_dirs"). So a multi-tile group member
    crossing a hazard band / zone edge under-fired hooks (a 2×2 walking over a
    damage strip burned once, not per covered cell). Now mirrors `move_dirs`
    exactly (per-step `old_cells`/`new_cells` via `entity_cells`); byte-identical
    for a 1×1 member, correct for a footprint. Group move ALSO now fires the
    per-step `on_entity_step` hook (after each cell's `on_enter`) that
    single-entity `move_dirs` fires — a pre-existing, footprint-independent
    parity gap (per-cell reactions + snake-trail follow now work under group
    move). Scenario 493.
  - **`entities_in_area(x, y, n)` measured distance to the ANCHOR cell.** The
    coord-rooted twin of `entities_within` used `_distance(x, y, e.x, e.y, mode)`
    while `entities_within` had been refactored to the footprint-aware
    nearest-cell gap — so a large body partly inside an AoE radius was wrongly
    excluded (a 4×4 at (10,10) missed a blast at (14,14) r2 because the anchor
    was 4 away though a corner cell was 1 away). Now routes through
    `Match.cell_entity_distance(x, y, e, mode)` (the point-vs-footprint gap added
    with the `within:` find predicate), so the entity- and coord-rooted area
    queries agree.
  - **Re-verified footprint-correct (no change needed), so future sweeps can
    skip them:** all vision/fog/LOS casts (`_member_sees`, `_entity_has_los`,
    `_team_sees_entity`, `_record_vision`, `entity_visible_to` — union/any-cell),
    targeting geometry (`side_hit`/`hit_location`/`directional_get` box-face
    hitbox, `entity_center`/`aoe_origin`), the spatial/LOS enumerators
    (`entities_within`/`nearest_entity` via `entity_gap_distance`,
    `entities_in_cone`/`_rect`/`_line_ignorelos`/`_on_los`/`_line_until` via
    `_alive_at`/`_occupants` any-cell), `damage_spread` spatial filtering,
    `chain_targets`, `summon_near`/`_find_free_cell_near` (whole footprint
    validated, defaults applied first), corpses (`corpse_cells`/`revive`),
    mounts (`_find_dismount_cell`/`_restamp_riders_for`), `resize_grid` (cut if
    ANY cell off-grid), and single-entity `tp`/`move_dirs`/push/pull/swap.

## Pass 5
- **Audit-pass-5 fixes: general correctness sweep (scenarios 494-495).** A
  broader bug hunt (NOT multi-tile-scoped — four read-only survey agents across
  serialization/undo, status/modifier/event, death/corpse/transform/mount, and
  action/formula/dispatch; every candidate verified in code before fixing). Two
  real bugs fixed:
  - **`Entity.to_dict` shallow-copied `vars` → corrupted undo + action
    rollback for nested vars.** `to_dict` did `"vars": dict(self.vars)` (shallow)
    while the sibling `status` was `deepcopy`'d. Entity vars hold nested dicts
    (`inventory`, `modifiers`, …) that `_set_path` mutates IN PLACE, so a command
    snapshot SHARED the live nested objects; a later dotted-path write then
    corrupted the snapshot, and `!history undo` / transactional action rollback
    restored the wrong (mutated) value (a nested var could even vanish entirely).
    Fixed to `copy.deepcopy(self.vars)`. This is the snapshot path behind BOTH
    undo and `action._rollback_match` (both go through `Match.to_dict` →
    `Entity.to_dict`), so it fixes both at once. Footprint-INDEPENDENT — a
    long-standing latent bug any nested-var undo would hit.
  - **`_restamp_parts_for` didn't carry a moved part's RIDERS.** When a parent
    moved, the part-restamp synced each glued part's anchor + its anchored auras
    (`_restamp_anchors_for`) but never `_restamp_riders_for(part)`, so a body
    part that is ALSO a vehicle left its riders behind (same class as the
    nested-mount bug #80, but for a part-vehicle). Added the symmetric
    `_restamp_riders_for(e.id)` call (recursion stays bounded — part subtree is
    acyclic, mount cycles are can_mount-guarded).
  - **Re-verified correct (no change):** Match/zone serialization round-trips all
    persistent fields; `action._rollback_match`'s runtime-field list is complete
    (audit-pass-3); modifier fold min/max ops; event-stack preservation across
    nested-action rollback; status counter auto-removal; formula sandbox
    `_who_arg` HOOK_CONTEXT handling + `normalize_body_source` at every body
    boundary; dispatch gate (no batch/foreach/macro/action bypass).
  - **OPEN QUESTION raised with the user → RESOLVED (status resistance +
    `add_level`).** The old gate `(name not in e.status or new_level is not
    None)` let an implicit +1 (`!status apply x poison` with no level) on an
    already-present `add_level` status BYPASS resistance, while an explicit
    level was resisted — an asymmetry. The user's call: keep `apply_status`
    consistently resistance-aware AND add a SEPARATE force primitive that
    ignores resistance (resistance stays LEVEL-only — no duration channel).
    Shipped (scenarios 496-497):
    - **Resistance is now mode-aware** via `Match._resistance_applies(e, name,
      sdef, level_given)`: a flat level-reduction resistance applies only when
      a level is actually added/set — a FIRST application, an `add_level`
      increment (implicit +1 OR explicit), or a `replace` with an explicit
      level. `refresh`/`extend`/`none` set no level, so resistance no longer
      touches them (fixes BOTH the implicit-+1 bypass AND a previously-possible
      bug where an explicit level on a `refresh` ran the resistance gate and
      could no-op the duration refresh). So an implicit `add_level` +1 with
      resist≥1 is now fully resisted (consistent); `status_apply_block_reason`
      shares the same helper so command feedback matches.
    - **`force` path** — `apply_status(..., force=True)` skips the immunity +
      resistance gating entirely (the level/increment lands regardless);
      cross-status `blocked_by` and the part immune/redirect rules are STILL
      honored (force is specifically the "ignore resistance" axis, not a
      bypass-everything hammer). Surfaced as the `status_force(eid, name[,
      level, duration])` formula primitive (twin of `status_apply`) and the
      `!status force <eid> <name> [level] [duration]` command (host-gated like
      apply; reply reads "Force-applied").

## Pass 6
- **Audit-pass-6 fixes: cross-subsystem correctness sweep (scenarios 498-506).**
  A sixth bug hunt (four read-only survey agents across transform/disguise,
  dispatch/foreach/macro/watcher/undo, dice/modifier/shield numerics, and
  mounts/vehicles; every candidate verified in code before fixing). Nine real
  bugs fixed, three of which needed a user design call:
  - **Snapshot shallow-copy, tiles + zones (HIGH).** `Match.to_dict` stored each
    tile's data dict BY REFERENCE and `_zone_to_dict` stored a zone's
    `data`/`hooks` by reference (only `cells` was rebuilt). Since `tile_set_path`/
    `zone_set_path` (and the `tile_set`/`zone_set` primitives) mutate IN PLACE,
    an in-place `!tile set`/`!zone set` corrupted the prior command snapshot —
    defeating undo change-detection (pre==post → no snapshot) AND action
    rollback. Same class as the audit-pass-5 `Entity.to_dict` vars fix, missed
    for tiles/zones. Fixed with `copy.deepcopy` in both serializers (498-500).
  - **Segment `__follows` not remapped on id re-mint (MED-HIGH).** Both
    `_apply_statblock_parts` (transform/revert of a captured subtree) and
    `copy_entity` (cross-match copy/transfer) remapped `part_of` but NOT the
    snake-segment back-pointer `__follows`, so a 2+ segment snake lost its chain
    past the first link when re-minted under an id collision. Fixed by remapping
    `__follows` via the same idmap in both paths (505; verified under a forced
    collision — worm→worm_2, s1's `__follows` s0→s0_2).
  - **Dice `kh0` negative-zero slice (HIGH).** `dice[-0:]` is the WHOLE list in
    Python, so `roll("NdMkh0")` returned the full sum instead of 0 (the `kl`
    branch `dice[:0]` was fine). Guarded `k==0` explicitly (498).
  - **Macro / foreach substitution (MED/LOW).** `_macro_subst` re-expanded a
    token appearing INSIDE an arg value ($@ pass then positional pass) and
    mis-parsed `$10`+ (the `$1` prefix). `_foreach_subst` only guarded
    `$name`-contains-token, not an id/x/y value containing a later token. Both
    rewritten as a SINGLE-pass `re.sub` (501; macro now also supports $10+).
  - **Mount `slot` binding (MED, two sites).** The mount-action dispatch
    `extra_ctx` never set the documented `slot` binding (read as None), and
    `_eval_slot_expr` hard-wired `slot` to the rider's CURRENT mount_slot (None
    on a fresh mount, stale on a switch) instead of the slot being EVALUATED.
    Fixed: bind `slot` in the action ctx; thread the evaluated slot param through
    `_eval_slot_expr` from `slot_cost_of`/`slot_condition_ok` (506).
  - **chain_targets relation anchor (user call → ORIGIN).** `relation`
    (hostile/ally/…) was judged vs the PREVIOUS link each hop, so a `hostile`
    chain flipped allegiance (enemy→ally→enemy). Now judged vs the ORIGIN
    `from_eid` (distance still measured from the previous link), so chain
    lightning bounces among the caster's enemies (502).
  - **swap + mounts (user call → REDIRECT).** `swap_entities` had no mount guard.
    Now applies `_mount_move_redirect` to both participants: a driver (a
    controls_movement slot) redirects the swap to its VEHICLE (riders carried), a
    passenger raises "dismount first" — mirroring tp/move_dirs (503).
  - **transform of a vehicle with riders (user call → gamerule, default block).**
    Replacing a vehicle's `slots` var wholesale orphaned its riders. New rule
    `transform_rider_mismatch_mode` (enum block|eject, default `block`): if EVERY
    rider's slot still exists in the new form they stay mounted; otherwise block
    (refuse, raise before any change) or eject (dismount all, then transform).
    `_release_riders` gained an explicit `mode` override for the eject path (504).
  - Re-verified CORRECT (no change): disguise POV gating + fog/footprint
    interaction, HP carry modes, modifier fold + caps + tag/grants, shields/
    absorb priority + drain, band()/roll_table boundary + weight handling,
    damage_spread apportionment, watcher edge-trigger + serialization, the access
    gate (no batch/foreach/macro bypass), nested-mount carry + cycle guards,
    rider-death corpse strip, `_find_dismount_cell`.

## Pass 7
- **Audit-pass-7 fixes: load-side shallow copies, ghost passives, max_level
  ceiling (scenarios 507-511).** A seventh sweep (three read-only survey agents across
  status/passive/event, movement/geometry/LOS, action/choice/dispatch/clamp;
  every candidate verified in code — and most behaviorally repro'd — before
  fixing). Five real bugs + two user design calls:
  - **Load-side shallow-copy (HIGH).** The SAVE side was deepcopied in passes
    5/6 (`Entity.to_dict` vars, `Match.to_dict` tiles, `_zone_to_dict`), but the
    LOAD side still re-shared nested data with the RETAINED snapshot:
    `Entity.from_dict` did `vars=dict(...)`, `_coerce_status_dict` did `dict(v)`
    per status, and `Match.from_dict` reused each tile dict by reference
    (`m.tiles[(x,y)] = val`). Since `from_dict` runs on `!history restore` /
    undo / action rollback (the snapshot stays in history), a later in-place
    `!ent set_var inv.x` / `!tile set` corrupted the saved snapshot, so a second
    restore returned the mutated value. Fixed all three with `copy.deepcopy`
    (zones' `_zone_from_dict` already deepcopied `data` + rebuilt `hooks`, so it
    was already safe). Scenarios 507-508.
  - **Ghost passives (MED).** In `fire_status_event`, `fire_hook`, and
    `emit_event`, global/team handlers fire BEFORE the entity's own handlers. If
    a global/team handler removed the entity (kill/remove — in a status hook the
    affected entity is bound as `self`, NOT `target`), the own-handler loop still
    ran on the just-removed entity, firing side effects from beyond the grave.
    Added an existence re-check (`id in self.entities`) before each own-handler
    loop, mirroring the loops' existing top-of-iteration guard. Scenarios
    510-511.
  - **`!status apply` crash when a hook removes the target (MED, pre-existing).**
    The command handler did `e = m.entities[eid]` right after `apply_status`,
    KeyError'ing if a lifecycle hook (e.g. an on_status_added passive that kills
    the entity) removed it mid-apply. Now reports "Applied ... which was then
    removed by a triggered effect" instead of crashing. Surfaced by scenario 510.
  - **max_level hard ceiling (user call → cap everywhere).** `max_level` capped
    only the `add_level` stacking mode; a FIRST application or a `replace` with
    an explicit level above max was uncapped (`!status apply h burn 10` on a
    fresh max_level=3 → level 10). User's call: make max_level a hard ceiling on
    the level field EVERYWHERE. New `Match._cap_status_level(sdef, lvl)` helper
    applied at all three apply sites (first / replace / add_level). Scenario 509.
  - **LOS-on-opaque (user call → KEEP current, no code change).** For the
    sight-aware line queries (`entities_on_los`, `entities_in_line_until`), an
    entity standing ON the FIRST opaque cell (e.g. an enemy at the near edge of
    smoke) is RETURNED as visible/hittable; only entities BEYOND the opaque cell
    are cut. CONFIRMED INTENDED (consistent with `has_los`'s "the target's own
    opacity never blocks" convention — you can see/shoot something at the wall
    surface, not past it). Documented here so the ambiguity doesn't recur; do
    NOT "fix" it to exclude the on-opaque entity.
  - Re-verified correct (no change): choice-replay RNG snapshot/restore +
    summon-budget reset + buffer reset, the `action._rollback_match` runtime-
    field list (incl. event-stack), clamp/death-check ordering in `write_var`,
    the dispatch gate, status counter auto-removal + cross-status removes/
    blocked_by, resistance mode-awareness + the force path, attached-part tick
    sharing, and (re-confirmed footprint-correct) all vision/LOS casts, distance
    gaps, and movement validation.

## Pass 8
- **Audit-pass-8 fix: ghost passives in the VAR-hook firing paths (scenario
  512).** An eighth sweep (three read-only survey agents across zones/clamps/
  tiles/aliases, death/corpse/parts/segments, and action/choice/formula/
  dispatch). Agents 1-2 found their subsystems correct (zones' anchored auras +
  footprint interaction, clamp ordering, tile precedence, alias resolution; the
  whole death/corpse/parts/segment/mount cluster incl. the part-destroy latch +
  revive subtree + mount-strip — all re-confirmed sound). Agent 3 found the ONE
  real bug: pass-7 guarded the ghost-passive case (a global/team handler removes
  the entity, then its OWN handlers must not fire from beyond the grave) in
  `fire_status_event` / `fire_hook` / `emit_event`, but MISSED the var-hook
  firing paths. `_fire_var_event_inner` (wave 1 = exact `on_var_{kind}`, wave 2
  = `on_var_written` catch-all) and `_fire_var_attempt_inner`
  (`on_var_write_attempt`) each fire global/team handlers then the entity's own
  passives WITHOUT re-checking the entity still exists. So a global var-hook that
  removes the affected entity left the own-passive loops iterating a stale `e`.
  Fixed with the same `if entity_id in self.entities:` guard before each own loop
  (three sites). NOTE for repro authors: in a VAR hook `self`/`this` =
  current_entity_id() (the active-turn entity), NOT the affected entity, and
  `target` is NOT bound (var-event extras expose changed_key/old_value/
  new_value/hook_name/intended_value/was_clamped only) — reference the affected
  entity by literal id or via `self` only when it IS the active entity. (This
  differs from STATUS hooks, where the affected entity is bound as `self`.)

## Pass 9
- **Audit-pass-9 fix: snake-trail coords shift with resize + cross-match copy
  (scenarios 513-514).** A ninth sweep — this one INTERACTION-focused (single
  subsystems are heavily swept now). Three read-only survey agents: (1)
  visibility/render/disguise × transform/mount/viewport/legend/fog, (2)
  modifier/status/team × transform/death/parts, (3) resize/transfer/choice-
  replay/undo. Agents 1-2 re-confirmed their interaction surfaces correct
  (disguise POV gating vs fog vs mechanics separation; viewport/legend window
  clipping; team-membership-change reads `e.team` fresh for modifiers+passives;
  status-removal drops modifiers live; transform wholesale-replaces status;
  part-on-different-team gets its own team passives; choice-replay preserves the
  event stack + resets summon budget; watchers fire only at the top-level
  command boundary, never mid-action). Agent 3 found the one real bug:
  - **`__seg_path` / `__seg_last` (the engine-managed snake-trail coordinate
    vars) were not shifted by `resize_grid` nor offset by `copy_entity`.** These
    are the ONLY coordinate-bearing ENTITY VARS the engine owns (head vars: a
    list of `[x,y]` cells the head has occupied + the head's last cell, used by
    `path`-follow-mode segments). resize_grid shifted entities/tiles/zones/
    explored/channel_views but missed them, and copy_entity remapped part_of +
    `__follows` but didn't offset them — so a path-mode snake re-laid its body at
    STALE cells after a center/edge-anchored resize, and a transferred snake
    re-laid at the SOURCE's coordinates in the destination match. Fixed with a
    shared `Match._shift_snake_path_vars(vars, ox, oy)` static helper called from
    the resize entity-shift loop and per-spawned-entity in copy_entity (delta =
    the same offset the anchor moves by). NOTE: copy_entity is a `MatchManager`
    method, so it calls the helper as `Match._shift_snake_path_vars(...)`, not
    `self.` (a transfer scenario now also guards that cross-match path against
    a crash). KNOWN pre-existing quirk surfaced (NOT fixed — separate from the
    coord bug): path-mode segments legitimately OVERLAP early (the trail is
    shorter than `(segments+1)*spacing`), and copy_entity re-validates occupancy
    on spawn, so transferring a snake whose trail hasn't spread yet fails with
    "cell occupied" — left as-is since overlapping located parts are themselves
    a questionable state.

## Pass 10
- **Audit-pass-10 fixes: turn-order skip-loop + mount push/pull footprint
  (scenarios 515-517).** The widest sweep yet — FIVE read-only interaction
  agents (mounts/vehicles deep; movement/block/opacity; turn-order & clocks;
  formula-sandbox safety; access-gate/dispatch) PLUS hand-written numeric
  assertion harnesses for the gnarliest primitives. Agents confirmed correct
  (no change): the whole movement/block/opacity surface (footprint-aware
  push/pull/swap/group, fail-open conditions, LOS symmetry/corner modes,
  raycast/first_opaque endpoints), the formula SANDBOX (no escapes — empty
  `__builtins__`, entity[X] mandatory-`.path`, every HOOK_CONTEXT name in
  `_who_arg`'s dynamic branch, `normalize_body_source` at every body boundary,
  kh0/explode/band/roll_table edges), and the ACCESS GATE (no batch/run/macro/
  foreach/alias/cmd bypass; overrides-before-rule precedence; approval re-gates
  with the approver's authority). My own numeric harnesses re-verified
  `damage_part` (every cap mode × percent × rounding × 0/0 passthrough × vital)
  and the `apply_modifiers` fold (add/inc%/more%/set/min/max tiers, priority
  bumps, op-order, stat caps) — all exact. Three real bugs fixed:
  - **Turn-order crash when a skip-status round-wrap empties the order
    (HIGH).** pass-3 guarded next_turn against an emptied order after the
    turn_end hooks and after `_advance_index`'s round-wrap, but NOT after
    `_skip_to_eligible` — whose OWN internal `_advance_index` (stepping over a
    `skips_turn` entity) can wrap and fire on_round_end/start hooks that remove
    the last entity. next_turn then did `turn_order[active_index]` on an empty
    list → IndexError (💥). Fixed: re-check `if not self.turn_order: return
    (None, log)` after BOTH `_skip_to_eligible` calls (opening-round + normal
    paths). Scenario 515.
  - **Skip-loop stale bound inflates round_number (MED).**
    `_skip_to_eligible` sampled `n = len(turn_order)` ONCE; if a round-wrap hook
    SHRANK the order mid-skip, the stale `n` let the loop keep cycling the
    survivors, firing on_round_end repeatedly and inflating round_number (a
    command-only repro: 3 entities, two removed on round_end, advanced round by
    3 instead of 1). Fixed: bound by the CURRENT order size each step
    (`if checked >= len(self.turn_order): return False`), keeping the initial
    `n` only as a hard cap against a skip-hook that GROWS the order. Identical
    behavior in the common no-shrink case. Scenario 516.
  - **push/pull validated the RIDER's footprint, not the vehicle's (HIGH).**
    `push_entity`/`pull_entity` walked the legal-prefix using the target
    entity's footprint, then committed via `e.move_dirs`, which redirects a
    mounted DRIVER to its vehicle (`_mount_move_redirect`). So pushing a 1×1
    pilot of a 2×2 tank validated the pilot's 1×1 path (which sat inside the
    tank's own cells → read as blocked → silent no-op) or, on a clear lane,
    committed the vehicle move that the prefix never validated (stop-early /
    mid-commit mismatch). Fixed: resolve `_mount_move_redirect()` at the START
    of push/pull (after the `n<=0` guard), so the VEHICLE's footprint is what's
    validated AND committed — and a non-driver PASSENGER raises "dismount
    first." Mirrors the tp/move_dirs/swap redirect (single-level, like swap).
    Scenario 517. (Process note: while reverting this for a pre-fix check I
    re-inserted the block at the wrong `dx,dy = DIRECTION_VECTORS[canon]`
    occurrence — that string also appears in `move_dirs` — briefly corrupting
    move_dirs. Lesson: a bare `s.find(old)` restore is unsafe when `old` isn't
    unique; prefer the Edit tool with surrounding context.)

## Pass 11
- **Audit-pass-11 fix: damage_spread fragment-mode crash + serialization
  consistency (scenario 518).** An eleventh sweep — three read-only interaction
  agents (serialization round-trip completeness; corpse/aura/time-hooks;
  status-tick/watchers/event-bus) PLUS hand-written numeric assertion harnesses
  for the primitives that still lacked one (`damage_spread`, the clamp
  chokepoint). The agents found NO confirmed correctness bugs (their flagged
  serialization items were FALSE POSITIVES — see below), but my numeric harness
  caught the real one:
  - **`damage_spread` fragment mode crashed without a `random_seed` (HIGH).**
    The `fragment` branch did `rng = getattr(self, "_rng", None) or random`, but
    `logic.py` never imported `random` (only `formula.py` did, for its
    `_active_rng`). `Match._rng` is None by default and only built when a
    `random_seed` is configured AND a formula roll initializes it — so under the
    DEFAULT (no-seed) config every `damage_spread(target, total, "fragment")`
    hit the `or random` fallback → `NameError: name 'random' is not defined` (a
    `❌ Runtime error` through the action/formula path). The weighted / uniform /
    main_only modes use no RNG, which is why scenarios 410-413 never caught it.
    Fix: `import random` at the top of logic.py (the fallback now mirrors
    formula's `_active_rng` exactly: seeded `_rng` when present, global `random`
    otherwise). Scenario 518.
  - **Serialization deepcopy consistency (NOT a live bug — defensive).**
    `Match.from_dict` restored `watchers` and `bound_channels` with a shallow
    `dict(v)` while `to_dict` deepcopied them. Two survey agents flagged this as
    the pass-5/6/7 load-side corruption class, but VERIFICATION showed it's a
    FALSE POSITIVE for correctness: both hold FLAT scalar dicts (`watchers`:
    condition/effect strings + bool `last` + bool `once`; `bound_channels`
    meta: `label`/`pov` strings), and the only mutations (`w["last"] = now`,
    `meta["pov"] = ...`) are TOP-LEVEL key reassignments on the already-
    independent `dict(v)` copy — they never reach the retained snapshot (which
    needs a NESTED in-place mutation to corrupt, as `vars`/tiles/zones had).
    Still, switched both to `copy.deepcopy(v)` for symmetry with the save side +
    every other dict field, so the inconsistency stops magnetizing audit
    re-investigation and a future nested field can't silently reintroduce the
    bug. (Documented as verified-safe so pass N+1 doesn't re-flag it.)
  - Numeric harnesses re-verified EXACT (no bugs): `damage_part` (every cap mode
    × percent × rounding × 0/0 passthrough × vital), the `apply_modifiers` fold
    (add/inc%/more%/set/min/max tiers, priority bumps, op-order, stat caps),
    `damage_spread` apportionment (largest-remainder shares sum to total across
    weighted/uniform/fragment/main_only/spatial-miss/all-zero-weights), and the
    CLAMP chokepoint (hard always clamps; soft engages only crossing from the
    legal side and stays DORMANT past the bound; max-before-min ordering).
  - OPEN QUESTION (RAISED → RESOLVED, shipped as the `suspend` mode below): a
    non-vital body PART destroyed by damage (hp→0 via `damage_part`) LINGERS
    attached-but-dead and does NOT route through `Entity.remove`, so its anchored
    AURA was never released. While investigating, established the current
    death-aura behavior: entity death/kill/despawn (and the part-death cascade)
    all route through `Entity.remove` → `_release_anchored_zones` → the
    `anchored_zone_on_anchor_loss` rule (delete/freeze); the ONE gap was the
    lingering-destroyed-limb case. The user's call: add a third mode that
    SUSPENDS the aura while the anchor is dead and RESUMES it on revive/heal,
    for BOTH entity death/revive and part destroy/heal. Shipped — see next entry.

## Pass 12
- **Audit-pass-12 (stability sweep, HANDS-ON): FormulaError-shadowing crash
  fixed (scenario 521).** First pass done entirely by hand per the standing
  directive (no survey-agent swarm) — reading subsystems + writing numeric/
  property assertion harnesses. Verified CORRECT with harnesses (no change):
  `side_hit`/`hit_location` geometry (4-way all facings × cardinals, 8-way
  corner detection, the 1×1 box==center invariant over 192 source/facing
  combos), `has_los` SYMMETRY (property test, ~7k cell-pairs × permissive/
  strict/open, 0 asymmetric), `raycast` straight-line, the serialization
  round-trip (idempotent `to_dict==to_dict(from_dict(to_dict))` on a complex
  match — multi-tile + parts + path-snake + mount + suspended aura + statuses
  + team + watchers + macros + fog + disguise — AND load-side deepcopy holds),
  `band()` boundaries (ranges / `n` / `lo+` / `-hi`), and dice (`kh`/`kl`/
  explode in range). One real bug fixed:
  - **`FormulaError` UnboundLocalError in `status_cmd` (HIGH, user-facing).**
    `vtt_commands.py` imports `FormulaError` at module level (line 23), but
    `status_cmd` had a REDUNDANT function-local `from formula import
    FormulaEngine, EvalCtx, FormulaError` deep in the handler (the counter
    path). That makes `FormulaError` a function-LOCAL for the WHOLE function,
    so the EARLIER `except FormulaError` in the `!status tick` validation path
    raised `UnboundLocalError: cannot access local variable 'FormulaError'`
    instead of the intended `❌ Invalid tick formula: ...`. So setting ANY
    invalid status-tick formula (typo / unknown identifier / bad syntax)
    crashed with a `💥`. Fixed by deleting the redundant local import; also
    hoisted `validate_formula` into the module-level import and removed the
    same redundant-local pattern from the tile-hook / zone-hook / status-tick
    handlers (they were latent versions of the same shadowing class). The
    remaining `from formula import ... as _FE/_vp/_FEng` aliased locals are
    SAFE (an alias doesn't shadow the module name). NOTE confirmed while here:
    a status-tick formula reads the instance level via `status_get(self,
    status_name, 'level')` — `level` is NOT a bare binding (only `status_name`
    is in the tick EvalCtx extras), so the validator correctly rejects a bare
    `level` (CLAUDE.md's earlier `5*level` shorthand was illustrative).
  - OPEN QUESTION raised with the user (LOS corner-mode consistency) → RESOLVED
    (corner-aware, shipped): `has_los` applied the `los_corner_mode` flanker
    check at diagonal crossings, but `first_opaque` / `raycast` walked the same
    thin `_line_cells` path WITHOUT it — so they only agreed in `open` mode.
    With an opaque corner-X (both flankers opaque), `has_los`=False (blocked)
    while `first_opaque`=None and `raycast` reported the beam reaching the
    target. The user's call: make first_opaque/raycast corner-aware so sight
    and beams agree. Fix: factored the corner-aware walk into the single shared
    `Match._los_stop(viewer, x1,y1,x2,y2)` → `(last_clear, blocked, blocker)`,
    and reimplemented all three over it — `has_los` = `not _los_stop(...)[1]`,
    `raycast` = `last_clear` (stops at the pre-corner cell on a corner-X block),
    `first_opaque` = the on-path `blocker` if any, else `last_clear` on a corner
    block, else None. One walk = one source of truth, so the three can never
    drift on the corner rule again. `_line_cells` stays for the geometry-only
    consumers (`entities_in_line_ignorelos` = walls-ignored by design;
    `entities_on_los` was already corner-aware via per-cell `has_los`).
    Verified: property sweep across permissive/strict/open — `first_opaque`
    None ⇔ `has_los` clear and `raycast`==target ⇔ clear, 0 mismatches; the
    has_los refactor left the symmetry property + full regression intact.
    Scenario 522.

## Pass 13
- **Audit-pass-13 (hands-on): ghost STATUS-TICK guard (scenario 523).** Another
  by-hand pass — numeric/behavioral harnesses, no agent swarm. Verified CORRECT
  with harnesses (no change), broadening the "primitives are exact" coverage:
  the AoE/area enumerators (`entities_in_cone`/`_rect`/`_area`/`_within`,
  `nearest_entity`, `chain_targets` — incl. footprint nearest-cell distance and
  the chain starting from the nearest to the origin, NOT including the origin),
  `transform` hp modes (percent/keep/full) + revert fidelity, shield/absorb
  (`absorb_damage`/`shield_total` — priority order, tag matching, penetration),
  the whole fog/vision stack (range, multi-tile sight UNION, fog_los blocking,
  fog_memory `full` vs `terrain` at remembered cells), status resistance
  (source-gating equipped-vs-inventory, sum/max/first stack, immunity, applied-
  level reduction, full-resist no-op, `force` bypass), and an edge/crash probe
  across dice / `roll_table` / `band` / coord extractors (every invalid input
  is a clean FormulaError, never a 💥), plus event-bus nested-payload integrity
  and the choice-replay exactly-once invariant (a side effect before two
  `choose()`s applies once net despite the rollback+replay per choice). One real
  bug fixed:
  - **Ghost status tick after a lethal tick (MED, the missed ghost-firing
    site).** `fire_status_tick` snapshots an entity's status NAMES so
    status-removal mid-tick doesn't break iteration, but it never re-checked the
    ENTITY still existed. So if status A's tick kills/removes the entity (a
    lethal DoT — or a part tick routing `damage_part` to a vital parent), its
    remaining statuses B, C, … still ticked "from beyond the grave": a tick
    writing to ANOTHER entity ghost-applied (e.g. a dead unit's aura still
    damaging others), and one reading `entity[self]` logged a spurious
    `⚠️ status_tick FAILED: Entity '<id>' not found` (caught, no crash). This is
    the same invariant the passes-7/8 ghost-passive guards enforce for the hook
    / event / var-hook firing sites; the status-TICK site was the one missed.
    Fix: `if eid not in self.entities: break` at the top of the per-status loop
    (after the name snapshot). A non-lethal multi-status tick still fires every
    status; only an actually-removed entity stops. Scenario 523.

## Pass 14
- **Audit-pass-14 (hands-on): FIRST CLEAN PASS — no bug found.** Continued the
  by-hand discipline (numeric/behavioral harnesses, no agent swarm). Hand-
  verified TEN subsystems/interaction-combos against assertion harnesses, ALL
  exact — no code change. This is the first pass that surfaced zero defects, a
  signal the harness-testable engine core is solid in these zones. Verified
  (so future passes can skip re-grinding these):
  1. **Multi-tile push/pull/swap geometry** — a 2×2 push stops exactly at the
     cell before a wall; push-to-edge clamps the anchor; swap of a 2×2 with a
     1×1 exchanges anchors; pull stops adjacent to a 2-wide body.
  2. **Segment sever modes** — `cascade` removes the cut + everything behind;
     `split` promotes the segment behind to a new independent head (cleared
     part/segment linkage, re-parented tail, stamped split-head template, added
     to turn order).
  3. **Macro/foreach substitution** — `$10`/`$11` parse as the 10th/11th arg
     (not `$1`+"0"), `$@` expands to all args, missing `$5`→"", no
     re-expansion of a `$2` appearing inside an arg value, foreach `$id`/`$name`.
  4. **Mount slot math** — capacity budget, per-rider `cost` formula, `condition`
     gate, re-seat doesn't self-block, mount-cycle guard.
  5. **Region parts** — facing-aware footprint-region projection (front/back/
     left/right/corners/center) rotates correctly with the parent's facing on a
     3×3.
  6. **resize_grid coordinate shift** — corpses-in-tile-data, anchored auras
     (re-stamped around the shifted anchor), mounts (vehicle + carried rider),
     and a subsequent revive all land at the shifted cells; no crash.
  7. **Recursion/limit guards** — event-bus re-emit bounded at
     `event_recursion_limit` (64), var-hook self-write bounded by the
     `_var_event_depth` guard, self-referential action bounded at the recursion
     limit (8) with a clean error — no hangs/crashes.
  8. **Multi-feature combos** — transforming into a larger footprint re-stamps
     the anchored aura's disc bigger (and revert shrinks it back); pushing a
     multi-tile vehicle carries its rider AND re-stamps its aura together.
  9. **Watchers** — edge-trigger (false→true fires once, no re-fire while true,
     re-fires after the condition resets), `once` removal, `last` serialization.
  10. **Corpse introspection** — `corpse_var`/`corpse_has` (nested paths +
      default), `corpse_status_has`/`get`/`names`, large-corpse `corpse_cells`
      footprint, and revive restoring the footprint.
  Note: numeric primitives (damage_part, modifier fold, damage_spread, clamps,
  side_hit, LOS/raycast, dice/band/roll_table, shields, status resistance, fog/
  vision) were already harness-verified exact in passes 11-13. With this pass,
  the harness-testable core is broadly covered; the likeliest remaining defect
  surface is the Discord adapter (not harness-testable) and genuinely new code.

## Pass 15
- **Audit-pass-15 (hands-on): SECOND CLEAN PASS — no bug found.** Swept the
  remaining untouched-by-hand areas; all exact, no code change. Verified:
  status interaction cluster (tags, cross-status `removes`/`blocked_by` by
  bare-name + `tag:` tokens, counters auto-removing at <=0 on `duration` AND
  custom fields); team-level state (resources `team_get`/`set`/`add` dotted,
  team `modifiers` aggregated per member with a non-member excluded, team
  passives firing on the acting member, membership-change picks up the new
  team's modifiers); tile precedence (instance `glyph`/`block`/`opaque` >
  template > rule) + tile time-hooks firing per placed instance; alias
  resolution (expands before the gate); batch undo grouping (a `!batch` reverts
  as ONE history entry) + single-command + tp undo; `!find` predicates
  (var compare, `team=`, `hp<`, `near:<id>:<r>`, `within:<x>:<y>:<r>` — all
  footprint/Chebyshev-correct). PROCESS NOTE for future harness authors: two
  "failures" this pass were BOTH test-harness errors, not engine bugs — (1)
  there is NO `ent damage` subcommand (damage is `ent hp <id> <-n>`), and (2)
  `restore_snapshot` (undo/history restore) REPLACES the Match object in
  `mgr.matches[mid]`, so a captured `m = mgr.matches[id]` reference goes STALE
  after an undo — always RE-FETCH `mgr.matches[id]` after a restore/undo or
  you'll read the pre-undo object and think undo is broken. Two clean passes
  (14-15) in a row → the harness-testable engine core is solid.

## Pass 16
- **Audit-pass-16 (hands-on, recent-features sweep): two fixes (scenarios
  549-550).** A by-hand interaction pass over the recent work (containers,
  inline `$()`, reveal_fog, macros, overlays) with numeric/behavioral harnesses.
  Verified CORRECT (no change): item_consume transactional rollback on action
  fail(), var_move deepcopy isolation + dest-overwrite, reveal_fog memory/expiry/
  serialization, macro `if`/`repeat` read-only gate (enforced at RUN time —
  mutating conditions rejected, entity survives), container edge cases (clamp on
  var_add, non-numeric/missing paths, var_sum_field skipping non-dict children).
  Two issues:
  - **Vital-var deletion (HIGH, FIXED).** item_consume / var_del / var_clear
    could DELETE a vital var (hp/max_hp/initiative) → corruption (a missing hp
    reads as 0 → entity counts dead). The `!ent delete_var` command already
    blocked it and var_del/var_clear docstrings CLAIMED remove_var protected
    vitals — but it DIDN'T. Fixed at the chokepoint: `Entity.remove_var(path,
    allow_protected=False)` raises VTTError on a protected var, so every formula
    deletion path + the command are uniform; the two vital-var property setters
    (max_hp/initiative = None) pass `allow_protected=True`. var_clear's existing
    `except VTTError: continue` now actually skips vitals as intended.
  - **Inline `$()` POV info-leak → mitigated by a gamerule (user-approved
    default: a toggle).** Inline `$()` evaluates read-only formulas with NO
    POV/fog filtering, so a non-host PLAYER could read hidden entity vars via a
    player-available command (`!dist $(entity[boss].hp) 1 1 1` returned the
    fogged boss's exact hp). NOT a bug in the engine's formula model (formulas
    always saw all), but it undercuts fog-of-war info-hiding. New rule
    `inline_args_access` (enum all|host, default `all` = unchanged): set to
    `host` and a non-host's command containing a `$()` token is REFUSED
    (`CommandRegistry._inline_args_blocked` + `_has_inline_token`, checked in
    both `run` and `dispatch_no_snapshot` so the batch/macro inner-line vector is
    covered too). No-op on an open match (no owner), an auto-approve/identity-
    less surface, or for hosts. The same "tighten reads for a fog match" lever as
    `command_access`. Default stays permissive; a fog GM opts into the lockdown.

## Pass 17
- **Audit-pass-17 (hands-on): CLEAN PASS — no bug found.** A by-hand
  interaction sweep over the recent-feature cross-products (graphics + fog/POV +
  mounts + status + transform + containers + macros), all exact, no code change.
  Verified (so future passes can skip re-grinding these):
  1. **Serialization idempotency** — `to_dict == to_dict(from_dict(to_dict))` on
     a match exercising EVERY recent serialized field at once (named tables,
     fog_reveals, border_show/color/opacity, render_mode, background, status-def
     overlay sprites, the overlays var, mounts, parts, container vars, control-
     flow macros, watchers, anchored zones, team data, sprite_layer var). No
     missing/dropped field.
  2. **`render_scene` POV/fog/disguise consistency** — for every POV the emitted
     entity + tile placements match the SAME `entity_visible_to` /
     `tile_visible_to` + `_fog_terrain_visible` predicates the ASCII path uses
     (no graphics-side info leak); a disguised entity shows the decoy name to
     enemies, the real name omniscient.
  3. **Status cluster** — dispel by `tag:` removes all matching + keeps others;
     transfer to an IMMUNE dest is consume-on-reject (gone from source, doesn't
     stick); counter to 0 on a CUSTOM field auto-removes.
  4. **Overlays render on a visible mounted rider** (the `_emit_entity_placement`
     overlay pass covers riders/region parts); item_consume inside a macro
     `repeat` decrements per iteration.
  5. **transform/revert** — id/pos/team preserved, statblock wholesale-swapped
     (old inventory dropped), revert restores it; needs a CAPTURED statblock
     (`store_entity_into_var` / a live id), NOT a flat hand-built dict.
  6. **Render resolution precedence** — per-tile `border_color` data >
     per-match border field > rule; per-tile `sprite_layer` data overrides the
     z-layer rule; inline `$()` negative result works in `!foreach`.
  7. **Macro control flow** — nested `if`/`repeat` + `$#` index, `macro_repeat_limit`
     clamp, `macro_step_limit` runaway abort, unbalanced-block rejected at `set`.
  Process note for future harness authors: two "failures" this pass were BOTH
  test errors — spawning a second entity ON a vehicle's occupied cell (the add
  silently fails, so the later mount has no rider), and using a FLAT transform
  template instead of a captured statblock (apply_statblock finds no `vars` →
  max_hp None). Neither is an engine defect.

## Pass 18
- **Audit-pass-18 (external-report triage): four fixes (scenarios 551-553).**
  A second Opus instance was asked to find flaws; all four it reported were
  verified against the code (repro'd where harness-reachable) and fixed:
  - **Vital-var WRITE corruption (MED, FIXED).** Any write path could set
    hp/max_hp/initiative to a non-number or nest under it (`!ent set_var h hp
    abc`, `var_set('h','hp','boom')`, `hp.x`, `var_add('h','hp.inner',5)`),
    after which the `int()`-based hp getter 💥'd `!list`/damage/is_alive — and it
    round-tripped through save/load. The DELETE path was already guarded
    (remove_var, pass-16); the symmetric WRITE path wasn't. Fixed at the
    `Entity.write_var` chokepoint: a write whose top-level key is a protected
    vital var is coerced to int (numeric strings/floats OK) or REJECTED
    (non-numeric / bool), and NESTING under a vital (`hp.x`) is refused
    (`_coerce_vital_value` helper). Skipped pre-bind (no match).
  - **`!ent clone` ignored parts/mounts (MED, FIXED).** Clone did `src.to_dict()
    → from_dict → spawn`, so it DROPPED a multi-part creature's limbs and copied
    protected relational fields raw — a mounted clone inherited `mounted_on`/
    `mount_slot` (a phantom rider bypassing slot capacity / on_mounted), a part
    clone inherited `part_of` (a phantom limb on the original's parent). Fixed to
    mirror `MatchManager.copy_entity`, same-match: clone the whole part SUBTREE
    (parents first, ids/`part_of`/`__follows` remapped, located-part offsets
    kept, `_restamp_parts_for`), STRIP `mounted_on`/`mount_slot`, and REFUSE
    cloning a body part ("clone its parent instead"). Gotcha fixed mid-work: the
    root must take the planned id, so `taken` excludes the plan's cid.
  - **Unguarded `int()` in `!ent hp/init/add/tp` (LOW, FIXED).** A non-numeric
    numeric arg (`!ent hp foe abc`) 💥'd pre-mutation where a clean ❌ belongs
    (sibling verbs already wrapped int()). Wrapped the four sites in try/except
    ValueError → ❌.
  - **Discord approval resolved against the wrong match (LOW, Discord-only,
    FIXED by inspection).** `_ApprovalView._match` popped/ran the request via the
    channel's ACTIVE match, but request ids are per-match sequential (r1, r2…),
    so a host switching matches mid-approval could pop a DIFFERENT match's
    same-id request. Fixed: `add_pending_request` now stores `match_id` on the
    request (runtime-only, harness-verified present); `_match` resolves against
    it, and the approve re-dispatch points the channel at the request's match
    before running (falls back to active for legacy requests).

## Pass 19
- **Audit-pass-19 (external-report triage): summon regression + var_get default
  + harness hardening (scenario 554).** A second Opus instance found two bugs
  plus a harness blindspot; all verified and fixed:
  - **The summon system was COMPLETELY BROKEN (HIGH, FIXED).** Every
    `summon` / `summon_near` / `summon_from` raised `❌ Runtime error: 'x'` and
    created NOTHING. `Match.summon_entity` called `Entity.from_dict(d)` BEFORE
    seeding `d["x"]/d["y"]` (they're set later from the resolved placement), but
    a template has its position STRIPPED and `from_dict` does `int(data["x"])`
    (subscript, no default) → `KeyError('x')`. Fixed: `d.setdefault("x", x)` /
    `setdefault("y", y)` before the from_dict probe-build (they're overwritten
    with place_x/place_y anyway). This had rotted undetected across ELEVEN of
    its own scenarios (317/318/321-324/336/340/351 + the summon-in-passive 319
    and summon-tile 320) because the harness only flagged 💥, not a top-level ❌.
  - **`var_get` rejected a default arg (LOW-MED, FIXED).** `var_get(eid, path)`
    was 2-arg, but the obvious create-or-read idiom `var_get('h','alarms',0)+1`
    (used by scenario 427's watcher effect, and mirroring `corpse_var`'s
    `default`) errored "takes 2 positional arguments but 3 were given". Added an
    optional `default`: returned on a missing path, still raises without one.
  - **Harness blindspot hardened (the meta-fix).** `run_scenarios.py` only
    flagged 💥 / "Syntax error", so a top-level `❌ Runtime error:` /
    `❌ Unexpected error:` (a core feature silently failing) slid through — the
    exact trap that hid the summon regression. Added `_ERROR_MARKERS` flagged
    UNLESS a scenario opts out with a `HARNESS-ALLOWS-ERRORS` tag in its
    Expected prose (for the few scenarios — 222 func-deletion, 551 vital-write
    rejection, 554 var_get-no-default — that DELIBERATELY surface a top-level
    error). 💥 / Syntax always flag regardless. So the whole suite now passing
    (551/551) is a real signal that no core feature is silently ❌-ing.

## Pass 20
- **Audit-pass-20 (hands-on): macro runaway backstops — two DoS/crash fixes
  (scenarios 555-556).** A by-hand sweep of the least-audited RECENT features
  (container prims, inline `$()`, macro control flow, reveal_fog, named tables,
  overlays, the Discord adapter) with behavioral harnesses. Verified CORRECT (no
  change): the container/inventory prims (item_consume drop-at-0 / over-consume /
  partial / custom field, var_add create-or-increment + non-numeric reject,
  var_move deepcopy isolation between entities), status dispel/transfer (tag
  dispel, max cap, consume-on-reject to an immune dest), transform/foreach/table/
  reveal_fog smoke on a multi-tile board, reveal_fog serialization + footprint
  `around`, the dice `kh0` guard (survived the roll_detail refactor), the inline
  `$()` classification (drift guard + validate_arg_safe reject path) and the
  raw_args opt-out set (ent/foreach/batch/run/macro/eval — exactly the meta
  commands), the ATB selection math + death-mid-turn robustness, and the Discord
  board/approval logic (pass-18's approval-match fix holds). Two real bugs in the
  MACRO control-flow interpreter (both let a macro hang/crash the bot, defeating
  the stated runaway backstop):
  - **Nested `repeat` over an empty body bypassed macro_step_limit (HIGH).**
    `_exec_macro` charged the step budget ONLY on `cmd` nodes, so a `repeat`
    whose body emits no command (an empty or directive-only block) never touched
    the budget. `repeat 1000 / repeat 1000 / end / end` ran 1e6 iterations (0.4s)
    and a third nesting level (1e9) would hang the bot for minutes — exactly the
    runaway macro_step_limit exists to stop. Fixed by charging one budget unit
    PER `repeat` ITERATION (in the `for k in range(...)` loop), so total loop
    work across all nesting is bounded by the limit regardless of body contents.
    macro_step_limit's meaning is now "dispatches PLUS loop iterations"; its desc
    updated. Tight legitimate loops are unaffected (default budget 10000).
  - **Recursive macros overflowed the Python stack (HIGH → 💥).** A macro line
    can `!macro run <other>`, and each `!macro run` allocated its OWN fresh step
    budget — so a self-recursive macro (`loop` = `macro run loop`) or a mutually-
    recursive pair recursed until `maximum recursion depth exceeded` (a caught
    but ugly 💥, and a lot of wasted work). Actions guard this with a recursion
    limit; macros had none. Fixed with a new `macro_recursion_limit` rule
    (default 20) + a `MatchManager._macro_depth` counter (on the manager = the
    dispatch stack, so it accumulates even if a macro line switches the active
    match), incremented around each `!macro run`'s `_exec_macro` and restored in
    `finally`. Beyond the limit the run aborts with a clean ❌, not a 💥. Legit
    nesting (`top`→`mid`→`leaf`, 3 deep) and 30 SEQUENTIAL inner runs both still
    work (depth returns to base between sequential cmds; resets between top-level
    runs). NOTE for future sweeps: `!batch` CANNOT recurse this way (its
    subcommands are literal text, no named indirection), but `!run <file>` on a
    self-referencing file has the same unbounded-recursion shape — left as-is
    (host-only disk I/O, far more exotic than a stored player-triggerable macro).

## Pass 21
- **Audit-pass-21 (hands-on): CLEAN PASS — no bug found.** A by-hand sweep
  targeting the recent-feature surface NOT already drilled in pass-20 (behavioral
  harnesses, no agent swarm); every check exact, no code change. Recording the
  verified combos so future passes can skip re-grinding them:
  1. **Container-prim vs clamp/vital interaction** — `var_add` on a clamped var
     RETURNS the pre-clamp computed value while STORING the clamped value; this
     is the SAME convention as `var_set` (both return the requested value, not
     the stored one) — NOT a bug (re-read via `var_get` for the stored value).
     `var_add`/`item_consume` route through `write_var`, so pass-18's vital-write
     coercion + the clamp system apply correctly (a write above max_hp clamps).
  2. **`ARG_SAFE_MATCH_FUNCS` classification is genuinely side-effect-free** —
     spot-audited the suspicious "safe" entries (`entity_snapshot` = pure
     template builder, `var_pick_random`/`roll_table`/`table_roll` = read-only
     except advancing the seeded RNG, which is intended/documented). No
     mis-classified mutator is reachable from inline `$()`.
  3. **`render_scene` vs `_render_ascii_impl` have NOT drifted** — both entity
     passes gate on `is_alive` + the SAME `entity_visible_to` / `tile_visible_to`
     / `zone_visible_to` / `corpse_visible_to` / `_fog_terrain_visible`
     predicates, skip the same glued/region/mounted parts, and are disguise-
     gated identically (the one deliberate difference: the scene region-part pass
     also honors a custom SPRITE, ASCII only a custom glyph). Overlay placements
     (`_emit_entity_placement`) are disguise-gated (no real-status-FX leak to an
     enemy POV) and follow the entity footprint/mode.
  4. **transform → save/load → revert round-trip** — a captured statblock stashed
     to a caller-chosen var survives `to_dict`/`from_dict` (form, part subtree,
     stash var all intact); revert on the RELOADED match restores the original
     name/hp/footprint and its inventory, and drops the transformed form's parts.
  5. **QoL commands** — `!find sort:<var>[:desc] show:<csv>` (missing var → `—`,
     sorts last; dotted paths), `!dist` (entity/cell/mixed, all metrics,
     footprint nearest-cell gap, `los`), `!roll` (NdM/kh/kl/explode, bad input →
     clean ❌). No crashes.
  6. **`roll_table_pick`** — weights validated (>=0, non-numeric → ❌), 0-weight
     filtered, cumulative selection sound (harmless dead `return total` after the
     final return; not worth a fix).
  7. **SpriteLoader path-traversal guard** — every `..`/absolute/mixed-separator
     key and non-PNG extension resolves to None (blocked); legit keys stay inside
     the sprites folder. (Defense-in-depth; sprites are server-side-only, no
     inbound upload path exists.)
  8. **reveal_fog** — a `turns=N` temporary reveal shows terrain AND live
     entities, then EXPIRES on the right round and is pruned from `fog_reveals`; a
     permanent reveal persists across rounds. Serializes + is footprint-aware
     (`around <eid>`).
  9. **Choice-replay through batch/foreach** — an action using `choose()`
     (transactional replay+rollback per choice) invoked inside `!batch` and
     `!foreach` with pre-supplied `answer=` tokens: a var write BEFORE the choice
     applies EXACTLY ONCE per invocation despite the replay, and the batch/foreach
     dispatch isn't corrupted by the rollback.
  Also re-confirmed clean by inspection: the Discord adapter board/approval/image
  logic (pass-18's per-match approval fix holds) and status dispel/transfer
  (tag dispel, max cap, consume-on-reject to an immune dest). NOTE for future
  harness authors: the default clamp caps hp at max_hp (soft, NO minimum — hp
  can go negative) and max_hp defaults to the spawn hp — so a bare `!ent add x
  X 30 ...` caps hp at 30; raise max_hp first or your "hp write is broken"
  repro is really the clamp working (this cost me a
  false lead this pass).

## Pass 22
- **Audit-pass-22 (hands-on): two "non-string → string-join" crash fixes
  (scenarios 558-559).** A by-hand sweep that (correctly) started with the
  freshest code — the just-added `!foreach` upgrades — and found a bug there,
  then a second of the SAME class elsewhere. Both are `💥`-level crashes where a
  non-string value reached a `", ".join(...)` / `re.sub` replacement that
  assumed strings:
  - **`_foreach_subst` `$team` (introduced by the foreach-upgrade change).** The
    `$team` token substituted the entity's team var without str-coercion (unlike
    `$i`/`$n`/`$x`/`$y`, which were `str()`d). A NUMERIC team var (`!ent set_var
    x team 5`) made the `re.sub` replacement lambda return an int →
    "sequence item 0: expected str instance, int found" (💥). Fixed by
    str()-coercing the replacement in the lambda (defensive for every token, not
    just `$team`). Regression added to scenario 558 (a numeric-team entity).
  - **`_tmpl_fmt_value` non-string DICT KEYS (pre-existing).** The `{placeholder}`
    template value formatter (used by `entity_line_format` / status-line / part-
    suffix templates) joined a dict var's keys with `", ".join(keys)` — but the
    sibling list branch already `str()`d its items, and the dict branch didn't.
    A formula can write a dict with non-string keys (`entity[a].loot = {1: 5}`);
    referencing that var in a template placeholder (e.g. `entity_line_format`
    `{loot}`) then crashed `!list`/`!state` with the same "expected str instance"
    💥. Fixed to `", ".join(str(k) for k in keys)` in both the truncated (>6) and
    full branches, mirroring the list branch. Scenario 559.
  Same-class sites deliberately LEFT (verified non-crashing or pathological-only):
  `!find sort:<var>` is type-safe by construction (a `(rank, number, string)`
  sort-key tuple, so mixed-type var values across entities never raise); the
  rule-name / slot-name joins (`logic.py` ~2545/6387) only take non-strings if a
  GM pathologically builds `slots = {1: ...}` with integer keys, which is far
  outside normal authoring. NOTE for future harness authors: the fastest bug this
  pass came from auditing the code I'd JUST written — fresh code is the highest-
  yield target, and a numeric team/var is a realistic GM input that scenarios
  rarely exercise.

## Pass 23
- **Audit-pass-23 (hands-on): CLEAN PASS — no bug found.** A by-hand sweep with
  exhaustive serialization checks, an event-bus review, broad input fuzzing, and
  numeric primitive re-verification; no code change. Verified combos (so future
  passes can skip re-grinding):
  1. **Serialization is airtight.** Built a match populating ~all 46 serialized
     fields (nested-var entities, multi-tile + parts + segments, status defs with
     overlay sprites + tags + modifiers, anchored zone, tiles, groups, aliases,
     macros, tables, watchers, team data + team passives, fog + memory + reveals,
     colors, layers, legend, border, render_mode, background, viewport). `to_dict
     == to_dict(from_dict(to_dict))` idempotent; and a LOAD-SIDE ISOLATION test
     (rebuild from a retained snapshot dict, mutate every nested structure on the
     loaded match IN PLACE, confirm the snapshot dict is untouched) passed — so
     `from_dict` deep-copies nested data, the passes-5/6/7/11 corruption class is
     fully closed.
  2. **Event bus (`emit_event`) is careful** — global handlers fire once; a
     directed event also fires the target's team + own handlers with existence
     re-checks (the passes-7/8 ghost-passive guards); `_event_stack` push/pop in
     try/finally; recursion capped by `event_recursion_limit` with a
     warning-latch drained at the outermost emit.
  3. **Input fuzzing (58 inputs) all handled cleanly (❌, never 💥).** 28
     numeric-arg commands fed non-numeric/huge/negative values (`!map resize/pan/
     center/view/border`, `!zone shift/fill`, `!tile line/fill`, `!part segment`,
     `!status apply/force/counter`, `!team add`, `!reveal_fog at/around`, `!ent
     hp/init/tp/add`, `!dist`, `!roll`, …) — the pass-18 int()-guarding holds
     broadly. 30 formula/structural edges (malformed passive/gpassive/func/clamp/
     status-tick/watch/action bodies, empty/vital-nesting var paths, vital
     deletion, ops on missing entities, self-referential alias/macro, a
     200-deep paren expr) — all clean.
  4. **Dice parser edge cases correct** — `1d1!`/`100d1!` don't infinite-loop
     (explosion skipped for sides==1), `0d6` is a clean FormulaError, `d6`
     implicit-1-die, combined suffixes (`2d6!kh1`, `3d6!kl1`), `kh` cap > dice
     count, negative groups — all exact.
  5. **Modifier fold is exact for the combat foundation** — status-instance +
     team + equipped sources aggregate together with correct `[source]` labels;
     `((10+5)+2)×(1+0.5)) = 25.5` to the decimal; a `modifier_stat_caps
     strength:0:20` rule (set before match creation so it's in the rules
     snapshot) clamps 110→20. NOTE: a status-instance modifier must be set via
     `!ent status <id> set <name> modifiers.<k>.<field> ...` (the status
     instance), NOT `!ent set_var <id> status.<name>...` (which writes a var
     named `status`, a different location — a false lead this pass).
  This is the third clean pass in the 20s (with 21); the harness-testable core +
  serialization + command-input robustness are solid. Likeliest remaining defect
  surface stays genuinely new code (as pass-22 showed — the bug was in the
  freshest change) and the Discord adapter.

## Pass 24
- **Audit-pass-24 (hands-on): the "round-keyed logic breaks under ATB" bug CLASS
  (scenario 560).** Drilled the history/undo subsystem (`match_history.py`, never
  hand-audited before) and found a defect class worth remembering: **ATB disables
  rounds, so `round_number` is frozen at 1 forever — every mechanism whose window
  / expiry / seed is keyed on `round_number` silently misbehaves under ATB.**
  Prior ATB work covered the LOUD cases (`round_number()`/`turn_index()`/round
  `schedule()` RAISE, and `_has_round_logic` warns about dormant round logic);
  these are the SILENT ones. Audit the whole class when touching ATB.
  - **Turn-autosave retention never pruned under ATB (REAL, FIXED).**
    `MatchHistory._prune_turns` kept `autosave_turn_retention_rounds` rounds'
    worth of turn snapshots by comparing `s.round_at_snapshot >= round_number -
    rounds + 1`. Under ATB that threshold never advances, so NOTHING was ever
    pruned and turn snapshots accumulated for the entire session — each one a
    FULL match state (measured: 40 ATB turns → 40 retained snapshots / 265 KiB,
    vs 5 in round mode; 150 turns → 150). An unbounded memory leak in the
    intended-for-long-sessions turn model. Fixed: under ATB, `_prune_turns`
    prunes by the `_turn_index` counter (the only clock that advances there)
    against a NEW `autosave_turn_retention_turns` rule (default 20 ≈ the
    round-mode default for a mid-sized party; -1 unlimited / 0 disable, mirroring
    the rounds rule). Round-based play is byte-for-byte unchanged (the ATB branch
    is gated on the `atb_enabled` rule). Verified: 150 turns → capped at 20,
    `!history undo turn` still restores correctly under ATB, turns keep advancing
    after an undo, and the 0 / -1 knobs behave.
  - **OPEN (raised with the user, NOT fixed — needs a design call): a
    `!reveal_fog ... turns=N` TEMPORARY reveal never expires under ATB.**
    `reveal_cells` stores `until = round_number + duration` and `_active_reveals`
    prunes when `until >= round_number`; with rounds frozen the reveal is
    permanent (verified: 30 ATB turns, cell still revealed, record still
    `until: 3`). Fixing it properly needs a monotonic TURN counter on Match —
    which does not exist (`history._turn_index` is unsuitable: it lives on the
    history object, which `to_dict` excludes by default, so it resets on
    save/load). That counter is exactly the "turn-elapsed counter to replace
    turn_index() under ATB" already flagged as a FUTURE item in the ATB entry, so
    its shape (field name, whether it's exposed as a formula prim, whether
    `turn_index()` returns it under ATB instead of raising, whether it counts in
    round mode too) is the user's design call — I asked rather than guess.
    RESOLVED — the counter shipped as `Match.turns_elapsed`; see the ATB
    turn-clock entry below.
  - Verified CORRECT in the same sweep (no change): the rest of the history
    subsystem — manual save → mutate → restore, restoring the SAME snapshot
    TWICE (no snapshot corruption, i.e. the pass-7 load-side deepcopy holds),
    `!history undo command N`, restore after an entity was removed (it comes
    back), `!history list`, `!history diff manual:a manual:b` (correct per-var
    old→new + additions), the confirmation-prompt gate, and linear-history
    truncation of the orphaned future. Also re-checked and judged BENIGN under
    ATB: the `random_stable` turn-order tiebreaker's `(match.id, round_number)`
    seed is frozen, but ATB picks the actor by charge bar (ties broken by
    time/rate/id), so turn_order ORDER doesn't drive selection — cosmetic only;
    and round `schedule()`s created before ATB was switched on never fire, which
    `_has_round_logic` already warns about by design.

## Pass 25
- **Audit-pass-25 (hands-on): the "dangling relational id" bug CLASS — transfer
  phantom mount fixed (scenario 561).** Entities reference each other by BARE ID
  (`mounted_on`, `part_of`, `__follows`, a zone's `anchor`). Any path that moves
  or copies an entity across a boundary must REMAP or STRIP those ids, or they
  dangle — and because an id is the engine's ONLY notion of entity identity, a
  dangling id silently LATCHES onto whatever later takes that id. Two prior
  fixes were instances of this (pass-6 corpse snapshot strips mounted_on;
  pass-18 `!ent clone` strips it); this pass found the remaining hole and a
  documentation error.
  - **`copy_entity` (`!ent transfer` / `!ent copy`) carried mount linkage across
    matches (REAL, FIXED).** It remapped `part_of` and `__follows` but left
    `mounted_on`/`mount_slot` pointing at the SOURCE match's vehicle. The
    transferred rider looked harmless at first (`is_mounted` defensively returns
    False when the host is absent), but the stale id persisted and SERIALIZED —
    so the moment the destination gained any entity with that id (a summon, a
    later transfer, a plain `!ent add`), the rider read as mounted on it. Verified
    harm: a rider "riding" an entity with NO `slots` var at all — bypassing slot
    existence, capacity, the slot `condition` gate and the on_mounted hook — and
    disappearing from the map/occupancy via the hidden-rider skip surface. Fixed
    by stripping both fields in `copy_entity`, matching the corpse/clone paths.
    Transferring a VEHICLE already ejects its riders (`_release_riders` via
    `Entity.remove`), so a rider and its vehicle can never travel together —
    arriving dismounted is the consistent outcome. Applies to `move=True`
    (transfer) and `move=False` (copy) alike.
  - **Suspended aura + id reuse: the DOCUMENTATION was wrong (amended, behavior
    left).** The `anchored_zone_on_anchor_loss` rule desc and this file both
    claimed a true despawn under `suspend` "leaves an inert bound zone that won't
    resume (nothing to revive)". Not true: the binding is by ID, so if a later
    entity is created with the despawned anchor's id, the suspended aura RESUMES
    around that unrelated entity the first time it moves (`_restamp_anchors_for`
    on `fire_entity_moved`). Verified. Left the BEHAVIOR as-is (there is no
    entity identity beyond the id, so distinguishing "same id, different entity"
    would need a new identity concept — a design call, not a bug fix) and
    corrected both docs per the standing "ambiguous wording MUST be amended"
    rule. Flag to the user if they'd rather change the semantics.
  - Verified CORRECT in the same sweep (no change): **scheduled effects** —
    `schedule_on` fires at the right turn in BOTH round mode and ATB (it's
    turn-based, so ATB is fine), entity removal drops its pending schedules,
    `cancel_schedule` works, schedules serialize, and round `schedule()` raises
    a clean pointer-to-`schedule_on` error under ATB. **The access gate /
    approval queue** (hand-verified for the first time, previously only
    agent-checked): a non-host's mutating command is QUEUED not executed, and
    there is NO bypass via `!batch`, `!foreach`, `!eval`, or `!macro` (each is
    gated at the top level before its inner ungated dispatch); approve
    re-dispatches with host authority, deny drops it, read-only subcommands pass
    for players, and `!map full` is correctly elevated by ELEVATED_ARGS.
    **Action transactional rollback** — an action that writes vars, damages hp,
    applies a status, calls `damage_part`, summons an entity and emits an event
    then `fail()`s reverts ALL of it (entity count included); a failing NESTED
    action rolls back its own effects while the outer continues (the GM checks
    `use_action`'s result if they want abort-on-failure); the recursion limit (8)
    errors cleanly rather than crashing; a succeeding action commits.

## Pass 26
- **Audit-pass-26 (hands-on): formula-sandbox dunder hole closed (scenario 562).**
  Hand-attacked the sandbox for the first time this era (31 escape attempts in
  expression mode + 20 in action mode). Expression mode rejected EVERYTHING
  (`__import__`/`eval`/`exec`/`open`/`globals`/`type`/comprehensions/lambda/
  subscript/`__builtins__` — all clean ❌, no 💥). Action mode leaked:
  - **THE BUG.** `_is_action_attr_passthrough` deliberately leaves ANY attribute
    chain rooted at a bare Name un-rewritten for Python's runtime attribute
    resolution — that's how `source.<path>`, `args.<key>` and Coord `target.x`
    work. But it also permitted PYTHON DUNDERS. Since `self` in an action body
    binds to a plain STRING (the entity id), `self.__class__` resolved to a live
    `type` object and `.__bases__` / `.__subclasses__` / `.__init__` walked
    further into Python internals. **Not RCE** — a Call's func must be a bare
    Name, so `...__subclasses__()` is rejected with "Only direct function calls
    are allowed" (verified). The REAL harm: those objects can be ASSIGNED INTO
    ENTITY VARS, and a var holding a `type` / bound method breaks
    `json.dumps` — verified `TypeError: Object of type type is not JSON
    serializable`, i.e. `!store save` fails and the match becomes unsaveable
    (the failure is caught and surfaced as a clean ❌ by `MatchManager.save`, so
    it's data-corruption/DoS, not a crash). Realistically hit by ACCIDENT (a
    typo'd `self.something`) as much as by intent.
  - **FIX:** reject Python dunder attribute names at VALIDATION time inside the
    action-mode passthrough walk (new module helper `_is_python_dunder`). The
    pattern is deliberately `__x__` — dunder on BOTH sides — because engine-
    reserved entity vars are LEADING-dunder only (`__follows`, `__segment`,
    `__part_located`, `__cell_stackable`, ...), so a legitimate `source.__follows`
    still validates and reaches runtime. Verified after the fix: all 51 escape
    attempts rejected; `source.<path>` (item container read), `args.<key>`, and
    location-target Coord `target.x`/`.y` all still work; vars stay clean and the
    match stays serializable. NOTE for future sweeps: authoring an action body
    goes through host-gated `!ent set_var`, so this was never player-reachable —
    but sandbox integrity is the whole point of the `_ALLOWED_NODES` whitelist +
    empty `__builtins__`, so the hole was worth closing regardless.
  - Verified CORRECT in the same sweep (no change): **no path mutates an entity
    id** except `copy_entity`'s remap (`!ent rename` changes the display NAME
    only), so the pass-25 dangling-id class is closed. **`!store save`/`load`
    round-trip** through MatchManager — two matches, a custom GameSystem with
    tweaked rules, active channel bindings, zones/anchored auras, macros, team
    data, nested inventory and a part subtree all survive into a FRESH manager,
    and the loaded match is fully functional (list/map/turn/move/macro/part all
    clean). (Path handling was "host-gated by design" here — SUPERSEDED in
    audit-pass-29: the gate was a no-op without an active match, so any user
    could read/write host files; now admin-only and confined to `saves/`.) **Event-log retention** is a plain count cap (not
    round-keyed, so unlike pass-24 it's ATB-safe): cap enforced, 0 = keep
    nothing, -1 = unlimited. **Dict-rule editors** — `!system set` correctly
    refuses dict rules and points at the dedicated editor; `!log format` (incl.
    clearing with `-` and custom `log()` types), `!gclamp`, `!system access` all
    validate and error cleanly; and per-match `access_overrides` SURVIVE a rule
    refresh and serialization (the explicitly-documented "don't fold into rules"
    invariant holds). **transform cross-products** — transforming a snake head
    drops its segments and revert restores them; transforming an aura anchor
    keeps the binding and re-stamps to the NEW footprint (25→36 cells);
    transforming a mounted rider preserves the mount; `!history undo` after a
    transform fully reverts name/footprint/inventory. OBSERVATION (not fixed, no
    design call made): transform does NOT re-validate the slot `condition` for a
    MOUNTED rider whose new form might no longer qualify — an asymmetry with the
    vehicle side, which got `transform_rider_mismatch_mode` in pass-6. Flag if
    the user wants symmetry.

## Pass 27
- **Audit-pass-27 (hands-on): CLEAN PASS — no bug found.** An adversarial /
  resource-exhaustion sweep (the class that produced the pass-20 macro runaway
  and the pass-24 ATB history leak), plus a re-entrancy audit. No code change.
  Verified:
  1. **No `$()` ARGUMENT INJECTION.** A `$()` result containing SPACES stays
     exactly ONE argument (`var_get` returning `'hello world'` lands as a single
     var value) — substitution is per-token and happens AFTER shlex, so nothing
     re-splits and a player can't smuggle extra args/subcommands through a
     computed value. A space-containing value fed to a numeric arg gives a clean
     `❌ hp amount must be a whole number ...`, not a split.
  2. **The `$()` read-only gate is airtight under attack** — every mutating
     function tried (`kill` / `var_set` / `summon` / `status_apply` /
     `damage_part`) is REJECTED with ZERO state change (entity still alive, hp
     untouched), user-defined `!func`s are banned as documented, and the
     rejection still holds when the `$()` is inside a MACRO line or a `!foreach`
     inner command (the two indirect dispatch paths).
  3. **No DEPTH-GUARD LEAKS** (the "one error wedges the feature forever"
     failure mode; audited because a leaked counter is silent). All six counters
     — `_action_depth`, `_var_event_depth` (both fire sites), `_event_depth` +
     `_event_stack`, `_death_processing`, `_alive_eval_depth`, and the new
     `MatchManager._macro_depth` — are restored in `try/finally`, and
     EMPIRICALLY: after 30 consecutive failures each (failing actions, an
     erroring var-hook passive, erroring event handlers, bad macro runs, and a
     malformed `alive_condition` across 5 kills) every counter read 0 and every
     subsystem still worked (a later good action/passive/event/macro fired, and
     death still processed).
  4. **Degenerate grids are safe** — a match created 0×0, 1×0 or with NEGATIVE
     dimensions handles `!map` / `!list` / `!state` / `!ent add` / `!map resize`
     / `!zone add` / `!tile set` without a 💥 (bounds checks reject placement
     cleanly and the renderer produces an empty map).
  - OBSERVATION (not fixed — flagged for the user): **grid dimensions are
    unvalidated and unbounded.** `!match new x X 20000 20000` and `!map resize`
    accept anything; creation is LAZY (instant, no allocation) so the cost lands
    at RENDER time, which is quadratic — measured 200²=0.01s/78 KiB,
    600²=0.05s/703 KiB, 1500²=0.45s/4.4 MiB, so 20000² would be minutes and
    ~780 MiB of output text. Discord is protected in practice (the viewport
    engages there and clips to viewport_width/height), but the CLI/gui render
    the whole grid. Deliberately NOT fixed: both commands are host-gated, the
    failure is immediate/obvious/recoverable (restart), and a `max_grid_dimension`
    default generous enough to be safe could still reject a legitimate large
    campaign map — that default is a design call. The codebase's own precedent
    (`macro_repeat_limit`'s "guards against a typo'd huge count") argues FOR
    adding one; say so and it's a small rule. RESOLVED — the `max_grid_dimension` rule (default 500)
    shipped; see the `!help find` / clone entry.
  - PROCESS NOTE for future harness authors: THREE apparent "failures" this pass
    were my own harness bugs, not engine defects — `!passive add` takes
    `target=`/`scope=` BEFORE the quoted formula (formula LAST; wrong order makes
    the formula parse as `target=hp` → "Syntax error"), and running probes via
    `bash -c "python -c ..."` mangles nested quotes inside `$()`/formulas. Write
    probes to a FILE and use the documented arg order.

## Pass 28
- **Audit-pass-28 (hands-on, LONG): snapshot `turn_order` aliasing + a DEAD
  gamerule (scenario 563).** Two new techniques carried this pass, both worth
  reusing: **systematic REGISTRY-vs-CODE invariant checks** and a **randomized
  stateful CHAOS test with structural invariant assertions**. Three findings.
  - **Snapshot aliasing of `turn_order` (HIGH, FIXED — the headline).**
    `Match.to_dict` stored `"turn_order": self.turn_order` BY REFERENCE, and
    `Entity.remove` mutates that list IN PLACE (`m.turn_order.remove(self.id)`,
    logic.py ~4270). So every entity removal retroactively SHRANK every
    already-taken snapshot, while each snapshot's `active_index` int stayed put
    — leaving snapshots internally INCONSISTENT (observed: `turn_order=['hero']`
    with `active_index=1`), and `!history undo` then restored a match whose turn
    cursor pointed past the end of its own turn order. This is the SAME
    corruption class as the pass-5/6/7/11 vars/tiles/zones/watchers fixes;
    `turn_order` was the one mutable field never copied. Fixed on BOTH sides
    (`to_dict` stores `list(...)`; `from_dict` copies on load so a restored
    match can't mutate the retained snapshot) plus a load-side CLAMP so a
    snapshot written by an older build still restores to a usable cursor.
    `rules` was also shared and is now deep-copied for symmetry (it is only ever
    rebound today, never mutated in place — copied so a future in-place edit
    can't silently reintroduce this). NOTE the diagnosis path: instrumenting
    every `active_index` writer found NOTHING, because no live method ever
    produced an out-of-range state — the snapshot was corrupted AFTER being
    taken. When live state looks fine but a restored one doesn't, suspect
    aliasing, not the writer.
  - **`var_hook_warning_verbosity` was a DEAD RULE (MED-LOW, FIXED).** Defined
    in RULES_REGISTRY, documented, listed by `!system rules`, settable — and
    read NOWHERE in the codebase. A GM could set it to `off` and warnings kept
    appearing (silent no-op config). Now honored at all three levels: `off`
    suppresses the var-hook recursion-limit warnings (both fire sites),
    `minimal` (default) keeps today's behavior, and `detailed` additionally
    annotates a DESTRUCTIVE write with the count of dropped keys. Gotcha worth
    remembering for anyone extending this: `_diff_subtree` collapses a
    structural shift (dict -> scalar) into ONE `changed` event carrying the old
    subtree as `old_value` — it does NOT emit per-leaf `removed` events — so the
    count walks `old_value` via `_walk_subtree_keys` and excludes the root
    (which survives, just holding a different value). Schema upgraded `str` ->
    `enum` so a typo'd level is rejected instead of silently meaning 'minimal'.
    New helper `Match.var_warn_verbosity()` (unrecognized value -> 'minimal',
    so a bad value can't silence real warnings).
  - **DOC FIX: `hit_location` has TWO modes, not three.** This file listed
    "modes uniform / weighted / aimed", but the engine accepts only `weighted`
    and `uniform` and RAISES on anything else — **aiming is a separate `aim`
    ARG**, not a mode, so a GM following the old wording would write
    `mode='aimed'` and get a rejection. Corrected in place, with the verified
    statistics recorded (see below).
  - **VERIFIED CLEAN — systematic invariant checks (new, reusable).** Every
    literal `rules.get("X")` name across ALL modules exists in RULES_REGISTRY
    (139 reads, no typos — a typo'd name silently returns the wrong default
    forever, so this check is cheap insurance); the only registry rules with no
    literal reference are the four `block_*`, built dynamically as
    `f"block_{mode}"`. All **189** `_MATCH_FUNC_NAMES` + **28** `_ALLOWED_FUNCS`
    are actually registered and callable (the empirical version of the
    documented "add it to `_MATCH_FUNC_NAMES` AND the namespace builder" trap —
    calling each with no args cleanly separates "unregistered" from "wrong
    arity"). `ARG_SAFE_MATCH_FUNCS` / `ARG_MUTATING_MATCH_FUNCS` exactly
    partition the match funcs. `_who_arg` handles HOOK_CONTEXT_NAMES by SET
    membership (`if slice_node.id in HOOK_CONTEXT_NAMES`), so that documented
    trap is structurally solved — new bindings are covered automatically.
  - **VERIFIED CLEAN — chaos + smoke + statistics.** A randomized STATEFUL
    chaos test (12 seeds x 200 steps over ~70 valid commands on a rich board:
    multi-tile, parts, segments, mounts, auras, statuses, fog, two matches)
    asserting structural invariants after EVERY step — no dangling
    `part_of`/`mounted_on`/`__follows`/zone-anchor/schedule id, turn_order a
    subset of entities, `active_index` in range, and state still
    JSON-serializable. It found the turn_order bug (4/12 seeds) and is clean
    after the fix. Also: 47 commands x 4 crash shapes (no args / bogus
    subcommand / no active match / both) = 188 invocations, zero 💥. Statistical
    verification of the RNG primitives (single-shot tests can't catch a bad
    weight normalization): `hit_location` weighted with weights 10/30/60 gives
    a 10/30/60 split; aiming at the 10 with the default `aim_weight` 3 gives
    30/(30+30+60) = 25% (measured 24.8%); a 0-weight side stays 0 and
    `aim_bonus=50` lifts it to ~36%; `roll_table 'a:1,b:3,c:6'` is exact and a
    0-weight entry is NEVER chosen. A NESTED aliasing audit (walking live vs
    snapshot in parallel to depth 4) now reports the snapshot fully independent
    at every level, and it stays byte-identical after mutating every live
    container — the whole corruption class is closed. Discord adapter by
    inspection: the three `" ".join(req["args"])` sites are safe (queued args
    are pre-substitution shlex strings — the gate runs before `$()`
    substitution) and `int(viewport_button_step)` is schema-guarded.

## Pass 29
- **Audit-pass-29 (hands-on, broad): gate bypass, cross-guild access, Discord
  rendering, undo (scenarios 570-575).** Started with a harness bug (scenarios
  230/232/236 never ran — no blank line before their headers; the harness now
  cross-checks header lines against parsed scenarios). Fixes:
  - **Read-only subcommand downgrade was GLOBAL → gate bypass (HIGH).**
    `READ_ONLY_SUBCOMMANDS` applied its words to EVERY host root, so for roots
    whose args[0] is content (`batch`, `emit`, `eval`, `run`) a player's
    `!batch list ; ent hp boss -40` ran unapproved. Now a per-root dict of the
    read-only subs each handler really dispatches, plus a module-end assert
    that every key is a registered command (570).
  - **Cross-guild / global-state access (CRITICAL, user design calls).** See
    §3 "Server workspaces" + "Disk access is confined to the server's saves folder":
    admin-only bot-wide commands, target-host checks, `saves/` confinement
    (572-574). Verified before the fix: token file readable via `!run`; one
    guild's user opened `ent` to all in another guild's match via `!system
    access`; `!match use <id>` gave an omniscient view of another guild's
    fogged board.
  - **Undo dropped the approval queue (MED).** `_restore_snapshot` builds a
    fresh Match; `pending_requests`/`_request_seq` are runtime-only, so every
    undo silently dropped queued player requests and restarted ids at r1 — a
    Discord Approve button still on screen then resolved a DIFFERENT request.
    Now carried across; `_ApprovalView._pop_own` also resolves by identity (571).
  - **Repeated `!undo command 1` was stuck (MED).** `truncate_after` kept the
    restored command snapshot (= the current state), so each later single undo
    re-restored it while reporting "Undid 1 command(s)". Command snapshots are
    now dropped on restore; round/turn ones stay (they mark a START) (575).
  - **Command autosaves had no count cap (MED, user default 100).** The turn
    window only prunes on turn advance, so a setup phase kept a full match
    snapshot per command (600 tile edits → 16 MB). New rule
    `autosave_command_retention_max` (575).
  - **Discord colored maps (MED, Discord-only).** A 30×30 viewport with ~16
    team-colored units is >2000 chars: `_split_for_discord` split INSIDE the
    ```ansi fence (garbage on both halves) and an over-cap board edit raised,
    silently DROPPING the auto-update board. Splitter is now fence-aware
    (property-tested: size, balanced fences, content preserved, no empty
    blocks); `_board_render` degrades (no color → no legend → a message naming
    the viewport rules); `render_ascii` emits one ANSI code per same-color RUN
    (a colored-terrain board 4478 → 2050 chars, cells decode identical); empty
    messages are skipped at the send chokepoint (Discord rejects them).
  - **Graphics canvas sizing (MED).** `render_match_png` rendered at full cell
    size then downscaled (80×80: an 8000² intermediate, 3.2 s); the GUI had no
    cap (40×40 at 4× zoom ≈ 1 GB). `sprite_render.fit_cell_size` sizes the
    canvas to the pixel budget first (0.33 s); GUI caps at 8000 px and pins its
    zoom readout.
  - **Fog reveal records piled up (LOW-MED perf).** One record per
    `!reveal_fog`; every fog check scans them (300 permanent → 166 ms per
    60×60 render). Records sharing an expiry now merge (23 ms).
  - **Undo vs channel bindings (MED, fog leak → gamerule, user call).** A
    snapshot carries `bound_channels` (incl. each channel's `pov`), but
    `MatchManager.active_by_channel` is not snapshotted. So undoing past a
    `!match bind pov=red` left the players' channel ACTIVE on the match but
    UNBOUND = omniscient: their `!map` showed the fogged board in full. New rule
    `undo_channel_bindings_mode` (enum, default `keep`): `keep` = the live
    bindings survive every undo (bindings are setup, not game state); `revert`
    = restore the snapshot's bindings AND detach every channel bound now but not
    in the snapshot (a channel unbound since the snapshot is re-bound, and
    re-pointed only if it isn't showing another match); `confirm` = when the
    bindings differ, refuse and list the differences. Every undo/restore accepts
    a one-call `bindings=keep|revert` override. Core: `_restore_snapshot(...,
    bindings, notes)` + `_resolve_bindings_mode` / `_binding_diff` in
    vtt_commands.py (577).
  - **Smaller fixes in the same pass (576 + probes).** `!log format` edits a
    SHARED system template → admin-only; `!log clear` → host (was open to all).
    `!run` nesting is bounded by `macro_recursion_limit` (a self-referencing file
    recursed until Python's stack limit). Team passives are labelled as team
    passives in failure warnings. `saves_path` treats a cross-drive path as
    outside `saves/` instead of raising. Discord approval buttons disable
    themselves and say so on timeout. `bot.py` names the file it really reads
    (`1bot_token.txt`).
  - **Player queries respect the channel POV (HIGH fog leak → gamerule, user
    call).** `!ent info <hidden id>` printed the full card, `!dist` located
    hidden units, `!find`/`!foreach` listed them, `!history diff` reported their
    changes, and `!part/!mount/!action/!passive/!clamp/!mod/!schedule` reads
    exposed them — while `!map`/`!list` hid them. New rule
    `pov_filters_queries` (bool, default on): under a team POV (channel binding
    or `!as view`), `_query_eid` makes a hidden entity read exactly like a
    missing one ("Entity '<typed>' not found"), listings skip hidden rows
    (`_pov_hides`), a hidden rider shows as `(unseen)` in `!mount list` (the
    capacity figure stays true), `!ent info` renders a disguise's decoy card,
    and `!history diff` is host-only while fog or entity_visibility_condition is
    active. Your own team's units — a body part counts as its root body's team
    — are never hidden (a hidden rider is still yours) while the
    `pov_own_team_visible` rule is on (default; audit-pass-35 made it a rule
    and extended it to the map). Helpers `_query_pov` /
    `_pov_hides` / `_query_eid` / `_acts_as_host` in vtt_commands.py. Also
    `!part info` (full var JSON, the data `!ent dump` is host-gated for) left
    READ_ONLY_SUBCOMMANDS — players keep `!part list` (579-580).
  - **Formula resource bounds (HIGH, bot-wide DoS).** A formula's cost followed
    its ARGUMENTS, and inline `$()` gives read-only formulas to every player:
    `!dist $(9**9**9) 1 1 1` froze the bot for every guild, `'a'*10**10`
    allocated 10 GB, and `cells_in_*` / `entities_in_rect/cone` / every sight
    line (`has_los`, `raycast`, `entities_on_los`, ...) walked as many cells as
    the arguments asked. `_ArithGuardTransformer` rewrites `** * + %` into
    bounded `__safe_*` helpers before EVERY compile (ints capped at Python's
    int-to-string digit limit, checked before computing; strings/lists at the
    new `formula_size_limit`; `%` on a string rejected); new
    `formula_cell_limit` caps geometry generation and `Match._check_line_budget`
    caps sight lines. A fuzzer over every `_ALLOWED_FUNCS` +
    `ARG_SAFE_MATCH_FUNCS` function with huge args finds nothing over 0.4 s.
    NEW FORMULA FUNCTIONS whose cost scales with an argument need the same
    budget (578).
  - **Discord adapter (probe-verified with stubs).** `!<alias>` never worked on
    Discord (only built-in roots are registered with discord.py; an alias died
    as CommandNotFound) — `on_command_error` now routes aliases of the
    channel's active match through `_dispatch`, ignoring other unknown `!words`
    so other bots' commands draw no reply. `!map image` / image boards ran
    `render_scene` in a worker thread while the event loop mutated the match
    (and render_scene switches on the shared `_vision_memo`, which a race could
    leave on for good) — the scene is now built on the loop (`scene_for_png`)
    and only the pixels in the thread (`render_scene_png`). An auto-update board
    kept refreshing after its channel was unbound, and unbound = omniscient, so
    a team board re-posted the whole fogged map — it is now retired. Text
    `!approve` ran the request in the HOST's channel (a player's `!match bind
    pov=blue` re-bound the host channel) and the Approve button permanently
    re-pointed the channel's active match — both now go through
    `run_approved_request` (requester's channel, pointer restored).
  - CLOSED (user: not a concern): with `random_seed` set, the seeded RNG's
    position isn't in snapshots, so after an undo/restore the sequence restarts
    from the seed. Leave it.

## Pass 30
- **Audit-pass-30 (hands-on, tool-driven): four reusable harnesses + fixes
  (scenarios 579 ext, 581-593).** Techniques worth reusing (all throwaway
  scripts, rebuild them from these descriptions):
  1. **POV LEAK DETECTOR** — a fogged board with distinctively-named hidden
     units (a part, a hidden rider, a corpse, an action, a status, a
     schedule, a zone, a tile, team data), then EVERY registered root x
     subcommand (from `registry._help[root]["subs"]`) x an argument pool run as
     a red-POV player; replies grepped for the hidden names/values/cells after
     stripping echoes of the typed args. ~136k invocations. Include list
     KINDS (`commands`/`turns`) in the pool — the first version missed
     `!history list commands` for lack of them.
  2. **STATEFUL CHAOS** — ~70 command shapes (host + a red-POV player
     context, undo/restore with bindings, transfer between two matches, ATB
     toggling, disguises) on a rich board, asserting after EVERY step: no
     dangling `part_of`/`mounted_on`/`__follows`/aura anchor, in-bounds
     (coordinates are 1-BASED: `1 <= x <= grid_width`), turn cursor in range,
     depth counters / vision memo / event stack at rest, JSON round-trip
     idempotent, and manual saves never lost. Wrap every registry handler to
     print the traceback of a non-VTTError. NOTE `!ent move <id> <n> <dir>`
     (count first) but `!ent push <id> <dir> [n]`.
  3. **FORMULA-FUNCTION FUZZER** — every `_ALLOWED_FUNCS`/`_MATCH_FUNC_NAMES`
     name x wrong-typed / missing-entity / wrong-arity args under a 1 s
     SIGALRM, classifying "Runtime error:" messages that are raw Python.
  4. **COMMAND FUZZER** — every root x subcommand x a junk/ids/numbers/paths/
     `$()` pool as HOST (~100k), flagging 💥 / Runtime / timeouts. Redirect
     `vtt_commands.SAVES_DIR` to a temp dir first (it writes save files).
  Also a MODEL-BASED undo test (random mutations + `undo command N`, checking
  each lands on the recorded state N commands back, under retention caps
  100/5/-1) — exact.
  Fixes:
  - **Failed action wiped the undo history (HIGH).** `action._rollback_match`
    rebuilds the match from a pre-state taken WITHOUT history and copied the
    empty `history` over the live one — every `fail()`/body exception AND
    every interactive `choose()` replay deleted all autosaves and manual
    saves. `history` is now preserved, and `_check_rollback_fields` raises if
    any Match field is neither serialized nor preserved (the list went stale
    twice) (584).
  - **Despawn left the part subtree behind (HIGH, dangling-id class).**
    `Entity.remove` (`!ent remove`, `!part remove`) didn't remove the body's
    parts, leaving `part_of` naming a gone id (a later same-id entity would
    inherit them). It now removes the subtree at the chokepoint (death and
    transform already did). Removing or detaching a middle snake SEGMENT now
    re-links the one behind it (`Match._splice_out_segment`); a detached
    segment loses `__segment`/`__follows`; `copy_entity` drops a `__follows`
    pointing outside the copied body; transform/revert keep the TARGET's own
    segment linkage (`_SEGMENT_LINK_VARS` — a unit's place in a chain is
    identity), and a stashed part that can't be re-placed on revert is
    reported and the chain closes around it (581, 582, 586).
  - **Crash replies after a lethal hook (MED).** `!ent move/push/pull`,
    `!mount dismount`, `!ent transform/revert` looked the unit up after an
    operation that can kill it (a lava tile's on_enter, a 0-hp transform) and
    💥'd. AND `CommandRegistry.run` skipped the post-command bookkeeping on
    both error branches, so a command that mutated then failed had no undo
    entry of its own; the bookkeeping (which records only on a real state
    change) now runs after errors too (582, 585).
  - **More POV leaks (pov_filters_queries):** bare `!turn` listed hidden
    units (now filtered like `!list`, disguise names; `!turn next` says "an
    unseen unit's turn"), and `!log` / `!history list <kind>` reported hidden
    units' events and verbatim command labels — now refused for non-hosts
    while the view is fogged or filtered, via the shared
    `_whole_board_read_blocked` (which also counts tile/zone/corpse visibility
    conditions) (579).
  - **Formula errors name the function (LOW).** `_cell_arg` for the sight
    prims (no more "invalid literal for int()"), a radius check in
    `entities_in_area`, `_runtime_msg` strips `FormulaEngine._namespace.
    <locals>._` from arity errors, and a nameless summon template is named
    after its minted id (was a bare "Runtime error: 'name'") (583).
  - **`saves_path` refuses names Windows can't hold as files** (`:` = an NTFS
    alternate data stream, CON/NUL/COM1…/LPT1… open DEVICES, `<>"|?*`,
    trailing dots/spaces) (573 ext).
  - **HOSTILE chaos mode** (the chaos harness with lethal global passives,
    lava tiles and killing zones layered on) found the "unit removed
    mid-operation" class, all fixed:
    - `move_dirs` kept walking a mover a tile hook had killed (it returned
      a log for a ghost). It now stops the moment the mover leaves
      `m.entities` and skips the stop/moved hooks.
    - `move_group_dirs` looked each member up with `entities[eid]` (KeyError
      once one died) and fired stop hooks for dead members. Removed members
      are now skipped (587).
    - `damage_spread` routed shares to parts the cascade had already removed
      (destroying a vital part kills the parent, which removes the siblings).
      The whole blast rolled back. It now skips gone parts and stops when the
      target itself is gone (588).
    - In kill mode, `resize_grid` computed the off-grid set once, so a unit
      that a death hook summoned into the cut region survived off-grid. It
      now loops until nothing is off-grid (589).
    - The `!turn next` / `!ent swap` replies say what happened when the
      actor was removed by its own effects.
  - **More POV:** `!map center <hidden id>` framed the camera on the hidden
    unit, revealing its position. It now reads as "no entity" (579 ext).
  - **Read-only forms of elevated commands.** ELEVATED_ARGS looked only at
    args[0], so `!map layer list` / `!map teamcolor list` were queued for
    approval with their mutating siblings. `_ELEVATED_READ_FORMS` names the
    exact read forms that stay player-available (590).
  - **Design calls the user made at the end of the pass (591-593):**
    - **A unit that dies to its own turn-start effects passes the turn on.**
      A dead unit can't hold the turn, so `Match._start_current_turn` (round
      mode; the ATB loop does the same by charge bar) starts the next unit's
      turn at once, logging "💀 `x` died at the start of its turn; the turn
      passes to the next unit." The successor is the first unit after the
      dead one in the order as it stood when its turn began; a wrap fires the
      round hooks. Bounded by the order size. When nobody is left, `!turn
      next` says so and shows the log (591).
    - **A displaced located part goes to the nearest free cell** on
      transform/revert, with a warning naming both cells; it is dropped only
      when no cell fits. Placement is two-phase so a displaced part can't
      take a later part's stored cell (586).
    - **`segment_removal_mode` rule** (close default | cascade | split |
      death; segment > head `__segment_removal_mode` > rule) decides what a
      GM despawn of a snake segment does to the body. `!ent remove`, `!part
      remove` and `remove_entity` go through `Match.despawn_entity`;
      internal removals (head removal, death, transform, transfer) and `!part
      detach` always close the chain (592).
    - **`team_data_visibility` rule** (own default | all | host) filters
      `!team list/get`; `!team get` is now player-available (593). `!log`
      stays host-only under a hidden view (no per-line filtering).
  - **`!match new <id> <name> <w> <h> <system>`** ignored the bare system
    name and silently made a default-system match; scenarios 32/106/146/147
    had never run under the systems they describe. The bare form now
    selects the system; any other unknown argument is an error.

## Pass 31
- **Audit-pass-31 (hands-on): the scenario suite as a bug detector
  (scenarios 594-595).** Technique worth reusing: list every `❌` / `⚠️`
  reply and every "X → Y" figure in the Expected prose, and check each
  against its scenario. Scenarios that "pass" while testing nothing hide
  real bugs. Fixes:
  - **Round 1 opened on the first-ADDED unit (HIGH).** `_rebuild_turn_order`
    kept the pointer on the current unit even before the match started, so
    whoever was added first took the first turn regardless of initiative
    (scenario 168's prose even called it "the spawn-order quirk"). The
    pointer now resets to the order's top until the first `!turn next`.
    KNOWN LIMIT: a pre-start `!turn set` is lost if units are added
    afterwards — set the opener last.
  - **Killing the unit whose turn it is skipped the next unit (HIGH).**
    Removal moved the pointer onto the successor; `!turn next` then fired
    the successor's turn-end hooks and advanced past it. `Entity.remove` now
    sets the serialized `Match.turn_vacated` ("same" | "wrap"); `next_turn`
    skips the gone actor's turn-end and starts the successor without
    advancing (wrapping the round if the dead unit was last);
    `_start_current_turn`, ATB and `!turn set` consume/clear it (594).
  - **`random_seed` ignored by `!roll` / `!table roll` / damage_spread**
    until some formula happened to run (the seeded RNG was built lazily by
    the formula engine). `Match.formula_rng()` is now the single accessor
    for every caller, and the choice-replay RNG snapshot calls it too.
  - **Silent failures in the command surface:** unknown subcommands printed
    only help (`_help_fallback` now leads with "❌ `!x y` isn't a valid
    command"); missing arguments did the same (now "is missing arguments");
    mistyped `key=` options were dropped (`_check_options`: clamp, reveal_fog
    `turns=`, store save, undo `bindings=`, bare `!map`, passive
    `target=`/`scope=`); stray trailing words were dropped (`_check_tail` on
    `!ent add/tp/hp/init/set_var` — an unquoted `hello world` stored
    "hello"); 21 error replies lacked the ❌ prefix. New: `!match list`
    (host-gated like bare `!match` back then, when it listed every match
    bot-wide; player-available since the server-workspace split) and
    `!match info` (this channel's match, player-available) (595).
  - **Rotten scenarios repaired** (each "passed" while testing nothing):
    removed subcommands (`!ent team`, `set_facing`, `list_vars`, `macro
    def`, `turn start`), seeds set on systems that didn't exist, units
    added before `!match use` or off-grid, value-less `set_var` used as a
    read, a truncated scenario (107), stranded stages (13, 26), and prose
    whose numbers were wrong (475, 545) or described the old turn order.
  - **`name` is a reserved var path (user call, scenario 596).** A unit's
    display name wasn't readable from formulas (`entity[x].name` errored).
    `logic.RESERVED_VAR_PATHS` = x / y / name: entity FIELDS that read like
    vars. `entity[x].name`, `var_get(x,'name')` and `var_has` read the real
    name (`formula._read_entity_path`); `!find` predicates / `show:` /
    `sort:` read the name SHOWN to the viewer's POV, so a disguise's decoy
    name is what a fooled team searches by (`_entity_path_value`). No var
    may exist at or under a reserved path: `Entity.write_var` refuses it
    (`reserved_var_path_error`, pointing at `!ent rename` / `!ent tp`), as
    do the formula writes and `!defvar add`. Renaming stays a command; a
    formula can't rename. A nested read (`name.first`) is a ❌.
  - Pre-start `!turn set` lost when units are added afterwards: the user
    chose to keep this (set the opener last).

## Pass 32
- **Audit-pass-32 (hands-on, freshest code first): `!again` recursion +
  `!ent hp` reply (scenarios 646-647).** Probes, the pass-30 chaos harness
  extended with every new command (pause/resume with the host rule
  toggled, `!again` / alias of it, `!cancel`, tile copy, hp forms, `!map
  cell`, `!find count/ids`, the new formula functions, clone; plus a
  "held commands only while paused" invariant — 48 seeds normal + hostile,
  clean), the formula fuzzer over the new functions (clean) and the
  command fuzzer over the touched roots (37.5k runs, clean). Fixes:
  - **`!again` recursed until Python's stack limit (HIGH).** Inside a
    batch / macro / foreach / `!run` file / action `cmd()`, the remembered
    command is the one CONTAINING the `again` line, so it reran its
    container forever (`!batch eval 1 ; again` → 💥). An alias of `again`
    was remembered under the alias name, so `!ag` reran itself. Now:
    `dispatch_no_snapshot` refuses `again` with a ❌; `run()` skips
    remembering when the ALIAS-RESOLVED name is again/as; a contextvar
    `_AGAIN_ACTIVE` refuses a replay that reaches `again` again (a name that
    became an alias of `again` after it was stored); `again` is in
    `_SELF_DISPATCHING_COMMANDS`. `_effective_access` returns `all` for
    `again` regardless of overrides: gating it queued the bare word, and
    approving that replayed the APPROVER's last command.
  - **Clicks were recorded as typed commands.** A Discord Approve button
    (via `run_approved_request`) and the Resume button ran `registry.run`
    at depth 0, so the click became the clicker's `!again` command. Both
    now raise `_RUN_DEPTH` to 1 first.
  - **Held commands ran against the holder's CURRENT match.** `!match
    resume` dispatched each held command in its channel, which might show
    another match by then. The re-point logic of `run_approved_request` is
    now the shared context manager `_channel_pointed_at(mgr, ch, mid)`,
    used by approvals, resume, and the Discord Resume button.
  - **`!ent hp` dropped hook output and deaths (pre-existing).** heal /
    damage went through the hp property, which discards write_var's log,
    so on_var passives fired silently (`!ent set_var` always showed them),
    and a lethal set said nothing about the death. The handler now writes
    once through `write_var`, appends the hook log, adds "`x` died." when
    the unit left the match, and rebuilds the turn order on an alive/dead
    flip the way heal_entity / damage_entity did. Also: a doubled sign
    (`+-5`, `--5`) is refused, an integer amount is read exactly (no float
    round trip for long numbers), and a zero change reads "hp unchanged".
  - `!ent move` / group move: "Unexpected token" replies lacked the ❌.
  - Verified clean: despawn-hook re-entrancy (`remove_entity(self)` /
    `kill(self)` in an on_entity_despawned handler), tile copy with corpses
    on both cells + undo, ATB prints no round line, POV of `!find
    count/ids` / `!map cell` / `!whoami` / `!match info`, `!roll odds`
    caps and edge specs, the skip loop.

## Pass 33
- **Audit-pass-33 (hands-on): all-or-nothing body spawns + input edges
  (scenarios 648-650).** The pass-30 POV leak detector re-run over every
  command added since (546k invocations, extended pool: `!map cell`
  coordinates, `for=`, `count`/`ids`, preview shapes, `status:`/`team=`/
  `near:` selectors) — no leak (two false hits: status DEFINITION names in
  `!status list` are match-wide setup like rules, and `!whoami` request
  ids that contained "999"). The full command fuzzer (98k runs, every
  root), the chaos harness (normal + hostile) and the model-based undo
  test were clean. Fixes:
  - **Multi-unit spawns are transactional (HIGH, dangling/duplicate
    class).** `copy_entity` (`!ent copy` / `transfer`) spawned the body
    into the destination unit by unit, so a located part that couldn't be
    placed left the parts before it there (a partial duplicate beside the
    untouched source); and a transferred unit killed by its own
    on_entity_despawned handler as it left lived on in the destination
    beside its corpse. The destination is now snapshotted and restored in
    place with `action._rollback_match` on any spawn failure, and when the
    unit dies on the way out (a NEW corpse with its id) — copy_entity then
    returns `(None, log)` and the command reports "died as it left".
    `!ent clone` claimed all-or-nothing but validated only anchor cells;
    a footprint / located-part / block refusal midway left the clones made
    so far. It now rolls the match back the same way. The transferred copy
    is the unit as it stood when the transfer began: writes a despawn
    handler makes to the leaving unit don't carry.
  - **Revive drops no limbs silently.** `revive_corpse` skipped a located
    part whose stored cell was taken, losing it for good with no message.
    It now uses transform's two-phase placement: parts that can return do,
    then displaced located parts (and the sub-parts glued to them) go to
    the nearest free cell with a ⚠️ line; dropped only when nothing fits,
    and said so.
  - **`_parse_scalar` (every `!ent set_var` / `!defvar` / `!team set`
    value) kept `inf` / `nan` / `Infinity` / `1e999` as non-finite
    floats** — a word became a number that poisons comparisons and sorts.
    Non-finite parses now stay strings. `_coerce_vital_value` caught only
    ValueError, so writing infinity to hp leaked "cannot convert float
    infinity to integer"; it now reads as "must be a finite number".
  - `!roll 1d6 1d6` joined into the malformed term `1d61d6` (the usage
    line even advertised `<dice> [<dice> ...]`): adjacent terms with no
    operator get a clear ❌, usage reads `<dice expression>`. `!roll odds`
    counted the span `hi - lo + 1` as "possible totals" (an exploding d6
    never totals 6); it counts reachable totals. The diff formatter
    (`!history diff`, undo preview, `!ent diff`) printed a missing side as
    `- 5` (read as minus five); it is now `5 -> (unset)`.
  - **User calls at the end of the pass (scenarios 651-653):**
    - **Formula changes show their output.** Every formula mutator
      (`summon*`, `kill`, `revive`, `transform`/`revert`, `remove_entity`,
      `mount`/`dismount`/`switch_slot`, `damage_part`/`damage_spread`,
      push/pull/swap, `move_entity`/steps, status apply/dispel/transfer,
      `emit`, `declare_winner`, and every var write / delete incl.
      `entity[x].path = ...`) discarded the log its Match method returned, so
      hook output and warnings from formula-driven changes never reached
      chat. They now go through `Match.surface_log`: inside an action, into
      its output buffer (shown on success, dropped with a rollback);
      otherwise into `logic.FORMULA_LOG_SINK`, a CONTEXT VARIABLE each
      `CommandRegistry.run` sets to a fresh list and shows at its end
      (`dispatch_no_snapshot` flushes after every inner line, so batch /
      macro output stays in order). A contextvar, not a per-match list: on
      Discord each message is its own asyncio task, and a shared list drained
      after a command could hand a host's hook lines (naming hidden units) to
      a player's command that ran while the host's awaited a send. A nested
      run (approval, `!again`) collects its own, so the lines land in its
      channel. No sink and no buffer (no command running) = dropped.
      NEW formula mutators must call `match.surface_log(<log>)`.
    - **Glued parts leave the roster by default.** Rule `roster_glued_parts`
      (bool, default False) + per-part `__roster_show` var (true/false, wins
      for any part, glued or not); a glued part with its own turn-order slot
      always lists (`Match.roster_shows`, used by `!list` / `!state`).
      `!part list` still shows every part. CLAUDE.md had claimed glued parts
      were hidden while the code listed them.
    - **`!turn next` reads in order:** turn-end / round lines and hook
      output first, "It is now X's turn" last.
    - **`!match clone` starts unpaused** (`clone_match` clears `paused`).
    - OPEN observation: an APPROVED player command runs in the requester's
      channel, so whatever it prints (including hook output naming units the
      requester's POV can't see) shows there. Pre-existing; formula output
      now adds to it. The pass-30 leak detector skipped queued commands, so
      approved replies were never checked.
      (On hold at the user's request.)

## Pass 34
- **Audit-pass-34 (hands-on): undo vs system rules, command interleaving,
  typo'd modes, unbounded areas (scenarios 654-662).** Two new harnesses
  worth reusing: a **RELOAD DIFFERENTIAL** (play the same random commands on
  a live manager and on a `save`/`load` copy taken mid-game, compare every
  reply and the full state each step — catches runtime-only state that
  changes behaviour; exclude the deliberately runtime-only queues: pending
  requests, held commands, `!again`) and a **HUGE-NUMBER TIMING FUZZER**
  (10⁹ / -10⁹ in every numeric position of every command and every
  state-changing formula function, under a SIGALRM). Fixes:
  - **Undo restored the snapshot's copy of `rules` (HIGH).** Undoing past a
    `!system set` ran that match on the old rules while the system kept the
    new ones, until a reload re-copied them. `_restore_snapshot` now
    re-copies the rules from the match's GameSystem (as `MatchManager.load`
    does), and a rules-only change is not an undo step
    (`_differs_in_undo_state`, `_NOT_UNDO_STATE` = paused + rules).
  - **Commands interleaved on Discord (HIGH).** Each message is its own
    asyncio task and handlers await their replies, so a second command ran
    inside the first: its changes landed in the first one's undo step
    (`!undo command 1` reverted both while naming one) and a `!batch` was
    not one unit. `CommandRegistry.run` holds a per-manager `asyncio.Lock`
    (`_command_lock(mgr)`, runtime-only), re-entrant within a task through
    the `_HOLDS_COMMAND_LOCK` context var (approvals, `!again`, held
    commands run nested). (Since the server-workspace split each server has
    its own manager, so its own lock: servers don't queue behind each other.)
  - **`!store load` was not all-or-nothing (HIGH).** It replaced the matches
    before parsing the systems, so loading a `!history export` file (no
    systems) wiped every match and then reported the error. `load` now
    builds everything into locals and commits at the end; a missing default
    system is refused; channel pointers at matches the file lacks are
    dropped. `!history import` names a whole-bot save and refuses a
    snapshot whose state doesn't load.
  - **A snapshot imported from ANOTHER match installed that match's id**
    under this match's key (two matches reporting one id; this match's
    approval requests resolved against the other). A foreign snapshot now
    restores only the board: id, name, owner, co-hosts, access overrides
    and bindings stay.
  - **Typo'd modes were silently read as a default.** `_rect_gap` (behind
    entities_within / nearest_entity / entities_in_area / `near:` /
    `within:` / `!dist`) read any unknown metric as Chebyshev — scenario 569
    had passed 'hostile' as entities_within's MODE (the relation is the
    FOURTH argument; note nearest_entity takes relation SECOND — the two
    orders differ) and passed with no filter. damage_spread split by weight
    on an unknown mode; a part's misspelled `to_main_cap` passed hits
    through uncapped. All refused now. `str` rules with `choices` are
    checked by `!system set` (they stored anything); `!ent set_var` warns
    on an engine-read var with fixed words (`_ENGINE_VAR_RULES`).
  - **Rule values are bounded.** Int rule schemas carry `min` / `max` /
    `unlimited` (-1 accepted), checked by `!system set` and shown by
    `!system rules`: `formula_cell_limit -1` used to be accepted and then
    refuse every sight line. The 16 formula-valued rules carry `"formula":
    "expression"|"program"` and are validated when set (they fail open at
    use: a typo'd visibility condition showed everything); a call to an
    unknown function is stored with a warning (a `!func` may come later).
    A NEW int or formula rule needs these schema keys.
  - **Cell conditions:** `!tile set / line / fill`, template data and `!zone
    set` warn when a `block` / `opaque` value is a broken formula;
    `_eval_block_spec` / `_eval_opaque_spec` take an `errors` list, and
    `!map cell ... for=<unit>` names each condition that failed at use and
    counted as "no".
  - **Output that was dropped:** damage_part discarded both hp writes' logs
    (a boss killed through its head died without a line) and wrote the
    part's hp on a detached object after that death removed it;
    `source.<path> = ...` in an action body dropped its hook output
    (SourceProxy); formula output now precedes the watcher poll, and `!turn
    next` puts turn-hook formula output before whose turn it is
    (`_take_formula_log`). Engine refusals inside a formula keep their own
    message; "Runtime error:" is kept for raw Python errors.
  - **Unbounded loops on user numbers:** `!reveal_fog` at/rect/around,
    `!tile fill` and `zone_fill_rect` walked the whole rectangle before
    keeping the on-grid part (a far corner hung the bot) — now clipped while
    built (`_grid_box`); `!tile line` checks formula_cell_limit;
    `_find_free_cell_near` stops at the farthest grid corner; damage_spread
    fragments are capped by formula_loop_limit. Also refused: step counts
    below 1 (`!ent move a 0 right` moved one step), a negative reveal
    radius, `turns=` below 1, negative status level / duration.
  - Verified clean: 40 reload-differential seeds, the POV leak detector
    (546k runs, only the two known false hits), the model-based undo test,
    chaos (normal + hostile), both huge-number fuzzers, the command fuzzer
    on every touched root, and the prose-quote check (every double-quoted
    ❌/⚠ reply in Expected prose appears in the actual output).

## Pass 35
- **Audit-pass-35 (hands-on): object aliasing, reload/parity differentials,
  four user calls (scenarios 663-670).** Two more reusable harnesses: the
  reload differential EXTENDED with formula commands that move dicts between
  units / teams / match vars / tiles (it reproduces the aliasing bug on the
  old code), and a COMMAND-VS-FORMULA PARITY harness (each operation run as
  `!command` and as its formula function on identical boards from several
  starting states; end states compared). Also a POV consistency check
  (`!list` vs `!find ids` vs `!ent info` under a fogged team view). Fixes:
  - **Stores shared objects (HIGH).** `entity[a].inv = entity[b].inv` /
    var_set(var_get(...)) / team_set / match_var_set / tile_set / zone_set /
    status_set stored the SAME dict, so a write to one changed the other
    with none of its hooks or clamps, and a save/load split them.
    `logic._own_value` deep-copies at every store, makes dict keys strings
    (`{1: 5}` was unreachable by the path `d.1` until a reload) and stores
    tuples as lists.
  - **Coordinates are lists (user call).** See the coord-return entry: a
    tuple-returning function's result went into a var as a tuple and came
    back from a reload as a list, so equality / `in` flipped.
    `formula._listify` wraps every built-in function's result
    (`_TUPLE_FREE_FUNCS`), the arith guard transformer compiles tuple VALUES
    as lists (loop targets and dict keys keep tuples). Output shows [3, 3].
  - **`move_step` teleported** (e.tp): no facing change, block_tp instead of
    block_walk, no on_entity_step, a snake head left its body behind, and a
    wall raised where the docs promise False. Now `move_dirs([(dir, 1)])`.
    The parity harness found it; every other pair (tp, hp, kill, revive,
    status apply/force/transfer/dispel/counter, mount/dismount, remove,
    push/pull/swap, face, team/tile/zone writes, transform/revert, aura
    anchor, var delete) matched.
  - **Own-team view (user call → rule `pov_own_team_visible`, default on).**
    `!list` dropped a team's own hidden passenger (entity_visible_to) while
    `!turn` / `!find` / `!ent info` kept it (_pov_hides); and the map applied
    entity_visibility_condition to a team's own units while the roster
    didn't. `Match.own_team_unit` now makes entity_visible_to true for the
    viewer's own units (root-body team) — map, scene, roster and queries
    agree; a hidden rider is listed but not drawn. Off = own units follow
    fog and the condition everywhere.
  - **Nested writes under a value are refused everywhere (user call).** `k.x`
    while k = 5 replaced the 5 in unit vars / team data / match vars but was
    refused in tiles / zones / statuses; `check_no_value_ancestor` refuses
    it in every store.
  - **`rounding_mode` rule (user call, default half_up).** damage_part's
    to-main share and transform's percent hp used round() (halves to even:
    50% of 5 -> 2). `Match.round_by_rule` on exact Fractions; half_up /
    half_even / floor / ceil. The formula round() is unchanged.
  - **Dotted paths with an empty segment** (`.lead`, `trail.`,
    `inventory..sword`) created keys named "" — refused by
    `check_store_path` in every store, `!defvar add` and template data.
  - **The bot never pings:** bot.py builds the bot with
    `AllowedMentions.none()` (replies echo unit names and typed arguments,
    so `@everyone` / `<@id>` text pinged the server).
  - **A loaded match always has every rule:** `Match.from_dict` overlays the
    snapshot's rules on DEFAULT_SYSTEM_SETTINGS (12 `rules.get(key, x)`
    fallbacks disagree with the registry; defensive, today's restore/load
    paths re-copy rules from the system anyway).
  - Verified clean: the command lock can't be inherited by a spawned task
    (only `to_thread` rendering is spawned); the Discord adapter path with
    two concurrent messages (stub bot, discord.py 2.7.1); the POV leak
    detector (546k runs, only the known false hits); the full command fuzzer
    (98k runs; 4 hits are `!eval` formulas subtracting from a string); the
    huge-number fuzzers; chaos normal + hostile; the reload differential.

## Pass 36
- **Audit-pass-36 (hands-on): wholesale var writes, stray words, a hidden
  NameError (scenarios 671-677).** Reusable harnesses: a STORE FUZZER (every
  read-only formula function's result written into a var, then JSON round
  trip and equality checked — clean), a STRAY-WORD DETECTOR (every scenario
  command re-run with an extra word appended; reports replies that are not
  errors and don't mention it — 181 command shapes before, 10 after, all
  variadic by design), and `pyflakes` (pip-installable; caught nothing new
  after the fix below, run it after edits to error paths). Fixes:
  - **Wholesale var writes skipped the write_var checks (HIGH).** Spawn
    (summon templates, part / segment templates) and transform set a unit's
    vars wholesale: a template `hp: 'abc'` made a unit that 💥'd `!list`, and
    a template var `x` / `name` made a var the engine can't reach.
    `logic.checked_unit_vars` (vital vars coerced to whole numbers or
    refused, reserved names refused, own copy with string keys) runs in
    `Entity.spawn` and `apply_statblock`; a transform checks BEFORE dropping
    the old parts, and refuses a form with no hp. Skipped template parts /
    segments now log a ⚠️ line. `!defvar add` refuses a non-number vital
    default.
  - **Status `level` / `duration` are number fields.** `!ent status a set
    burn level abc` was stored and the next `!status apply` 💥'd.
    `logic.checked_status_value` guards `!ent status set`, `!status data`
    and status_set; stacking keeps a float level (add_level used int()); a
    counter on a text field reports it (it read as 0 and removed the
    status). `!ent status ... add <name> <extra>` is refused.
  - **revive / transform / revert formula errors were a NameError (MED).**
    Their `except (VTTError, NotFound, OutOfBounds, Occupied)` named two
    classes formula.py never imported, so EVERY failure read "name
    'OutOfBounds' is not defined". Now `except VTTError`.
  - **Footprint (user call → refuse if it doesn't fit).** `!ent set_var a
    footprint_w 3` grew a over its neighbour (which vanished from the map)
    or off the grid, and `footprint_w 30000` hung the bot for every guild
    (every cell walk built 9*10^8 cells). `Match.check_body_fits` (only
    newly covered cells; glued / region parts and riders skipped) runs on a
    footprint write in write_var and on transform; `_cap_footprint` reads a
    side as at most grid side + 1.
  - **Negative part damage (user call → refuse).** See the locational-damage
    entry; also a text / infinite `to_main_percent` gives a clean message
    (was a raw Python error) and `absolute:<n>` needs n >= 0 (a negative cap
    healed the body on every hit). The destroyed-latch clear + aura resume
    moved from damage_part's heal branch to write_var (a plain hp write
    never cleared it).
  - **Stray words (user call → central check).** See §2 "Usage strings are
    authoritative". Annotated every unannotated subcommand (`!map` ×17,
    `!status` ×19, `!part`, `!table`, `!team`, `!watch`, `!macro`, `!mod`,
    ent copy/transfer, match win/outcome, tile line/fill, zone
    anchor/unanchor/sprite), rewrote ambiguous usages (`!reveal_fog`,
    `!ent status`, `!ent group`, `!system alias`, `!dist`, `!roll`), and
    added handler checks where an optional slot took any word: `!undo
    command zz` undid one command, `!ent copy a m 4` dropped the x, `!watch
    add ... onec` made a repeating watcher. Four scenario lines were
    themselves malformed (572 `!defvar add default ...`, 212, 569) and are
    fixed. `!map scene full` now works (it read only args[0]) and is
    host-only.
  - OPEN (user: decide later): status_counter_add on a missing (∞) duration
    removes the status — see the status-counters entry.

## Pass 37

Templates (entity + partial), right after partial templates shipped. Method:
two model-based fuzzers (random writes / deletes / gives / detaches /
copies on nested partial containers, checking after every step that the
saved file form materializes back to the unit's exact data, and after
random library edits — including edits inside nested references — that a
resync equals the pre-edit save re-materialized under the new library; 500
seeds × 400 steps), an entity-template save → spawn → save fuzzer on random
multi-tile units with glued / located / region parts, segments, statuses,
clamps and partial containers (300 seeds), a command fuzzer over every
`!template` subcommand, `!match templates` and the two formula functions
(~107k lines), and hand probes.
  - **Expansion bomb.** Four 10-key partials nested in each other expanded
    to 10^6 values: one `!template give` froze the bot 25 s (the next level
    ~4 min). New rule `partial_template_size_limit` (20000, owner ceiling):
    a node budget per materialization, charged per value built and per copy
    of a cached partial; a template that expands past it is refused at
    save / import too.
  - **Intermediate overrides weren't base.** A nested container's marker
    recorded the enclosing partial's own values (orc_base setting its axe's
    damage 8) as if the unit had changed them, so editing orc_base never
    reached saved or resynced orcs. Containers that come with a partial are
    now INHERITED (`"inherited": true`, empty lists): their base is what the
    enclosing partial holds there (`Match._container_base`), tracking
    measures against it, and a save writes only their own deviations as
    plain keys. A container copied out of its context (var_copy, a detached
    parent) is re-measured against its own partial (`rebase_written`,
    `_rebase`, by value).
  - **Save depended on the current library.** The file form compared
    against the library at save time, so a save or resync after a library
    edit misread a dict the unit rewrote wholesale or a removal inside a
    nested container. The file form is now a function of the markers alone:
    a dict the unit wrote is listed in `__removed` AND set (materialization
    applies removals first, so it replaces); removals inside a nested
    container are recorded in that container's marker; a missing path is
    merged into key by key so later library additions still arrive.
  - **Engine-kept vars.** `__part_located` / `__part_region` / snake links /
    the destroyed latch are set directly, not recorded: a resync of a unit's
    whole vars deleted them (and its default vars), a save dropped them. A
    save now writes them always and a root resync keeps them, the vitals and
    the system's default vars.
  - **Kind change.** Saving / importing / copying / restoring an entity
    template over a partial other templates reference broke every one of
    them; refused.
  - **Reserved names.** `__removed` (the file-form tombstone key) was a
    writable var name whose save then failed with a confusing message;
    reserved like `__template`. A partial carrying `x` / `name` into a
    whole-unit template was accepted and failed only at spawn; the expanded
    template is now checked at save / import.
  - **Hand-written markers** with empty or dotted-junk paths were accepted;
    marker paths are validated.
  - **Orphaned containers.** Deleting the last recorded field of a
    container the base lacks left an empty dict that the save dropped; the
    container is recorded.
  - **Smaller:** `!template save path=x` with no unit 💥'd; a repeated
    option was silently last-wins (refused); `!template refs` listed which
    vars of any visible unit changed to players although vars are host-only
    (now host-gated, a host read under pause); an undo clears the
    per-command partial cache (pins may differ).
  - OPEN: a snake whose head passed through its own body (the default)
    saves with a segment on the head's cell; spawn / revive / transform
    place that segment on the nearest free cell with a ⚠️.

## Pass 38

Recent features again (entity and partial templates, storage, completion,
GUI / CLI input), right after pass 37. Method: a command fuzzer over every
root × subcommand on a board with partial containers (15k lines, clean),
completion timing on a 500-unit fogged board (~75 ms) and junk input, load
of corrupt / device-named / dangling template files, wipe + undo with
templates, an Xvfb key test of the GUI input (20 cases), the pass-37
template fuzzers re-run after the fixes, and hand probes.
  - **Windows device names.** A match, template, save or server key named
    `con`, `nul`, `com1`, `lpt1`, ... became a file the bot can't write on
    Windows (the commit failed every command after). `logic.is_file_id`
    (ID_RE plus the device-name list) is used by `check_id`,
    `storage.valid_id` and `!as server`.
  - **Forced partial rename / delete were not all or nothing.** Each
    dependent was rewritten through `write_template`, which made room per
    file: near the server limit a rename moved the partial and some
    dependents, then failed on the next. `_reserve_template_room` sums every
    rewrite first and refuses before anything moves.
  - **JSON inside batch / foreach / macro / cmd().** `!batch` and
    `!foreach` shlex-split the whole tail, so a `!template import` line lost
    its quotes and a `;` inside a JSON string cut the command. The tail is
    now cut at standalone `;` outside quotes and each line runs through
    `split_command_line`; macro run lines and action `cmd()` use it too.
  - **Snapshots and summons kept links.** `entity_snapshot` of a mounted
    rider kept `mounted_on` / `mount_slot`, and of a segment its
    `__follows`: `summon_from` produced a unit linked to the original's
    vehicle / chain (the dangling-id class). Identity keys are stripped on
    snapshot and again on summon.
  - **GUI.** A multi-line block with several `!` lines ran as one command;
    each `!` line is now its own command (non-`!` lines after a `!template
    import` line join it). A completion exception escaped the Tab handler;
    it is logged.
  - **Completion.** `!match templates refresh <name>` offered nothing; it
    offers the match's pinned names.

## Pass 39

Templates again plus the input code of gui.py / cli.py / completion.py.
Method: probes of partial-template markers against every engine reader of
dict containers (modifiers, shields, actions, status resistance, var_sum /
var_sum_field / var_keys, item helpers, the pure dict helpers), templates
across transform / revert, kill / revive, clone, copy to a pinning match and
summon_from; a random-JSON `!template import` fuzzer (10k shapes, each
imported, shown expanded, given and spawned, the spawn saved back); the
pass-37 template fuzzers re-run; the GUI read end to end with an Xvfb key
test (28 cases) and the CLI with a pexpect test.
  - **Marker seen as an item.** keys / values / each / len / pick /
    shuffle / roll_table returned a partial container's `__template` marker
    with its items: a loop over a kit met a phantom `__template` entry
    (get(..., k + '.weight') failed on it), len counted it. They now skip
    it (`formula._data_items`). The engine's own readers (modifier bundles,
    shield pools, action discovery) already ignored it.
  - **{role: part} templates.** spawn_template converted only listed parts'
    offsets; a `parts` object (the summon form, which check_template
    accepts) spawned its located parts at x / y read as map cells and
    named them by role (`head`, `head2`). They are now direct parts named
    `<unit>_<role>` at offsets; the import checks their offsets.
  - **Passives / clamps in templates** were not checked: a passive that
    wasn't an object failed with a raw Python TypeError, one with an unknown
    `when` was stored and never fired. Checked like `!passive add` (hook
    `when`, a `formula`); id / path default to the key.
  - **Facing as a list or object** in an import 💥'd (unhashable).
  - **Completion under a team view** listed the teams of units the view
    can't see, and the actions, statuses and mount slots of hidden units.
  - **GUI:** a blank line inside pasted JSON split the import from its
    remaining lines; Up / Down on a wrapped long line recalled history
    instead of moving between its rows (now by screen row); keypad Enter
    inserted a newline; the Ctrl+R bar stayed open after focus left it, so
    a later Ctrl+R saved the found match as the draft.
  - **CLI:** a pasted multi-line `!template import` ran its first line and
    then "Commands must start with '!'" per JSON line; it now reads `...`
    continuation lines until the JSON closes and recalls the block as one
    history line. Answers typed at choose() prompts went into the Up / Down
    history.

## Pass 40

Long pass across features. Method: the pass-30 stateful chaos harness
extended with every template command (spawn / give / resync / detach / save /
summon / var_copy / var_move of partial containers / pinning / JSON in
batch), run with and without the hostile passives (35 seeds x 200 steps),
then without wipes (30 x 300), then with random mid-game changes of any
gamerule to any valid value (54 x 250); the POV leak detector with template
commands (733k runs as a fogged player, only false positives); the reload
differential with templates (30 seeds); the stray-word detector over the
suite; a rule fuzzer (every rule x every enum choice / bool / int bound /
formula / junk, then a 70-command suite covering templates, fog, mounts,
segments, transform, undo and rendering); the formula-function fuzzer over
all 269 functions; huge-number timing of part / template / summon / move
commands; per-command timing on 500x500 maps.
  - **persist_undo_history off mid-game** deleted the history files while
    the snapshots written so far held only their path: `!undo` past them
    failed ("Snapshot N couldn't be read from disk") and every later commit
    failed, even after switching the rule back on. The commit now reads
    their states back before deleting the files.
  - **spawn_default_facing** had a `set` of choices in its schema; a system
    overriding the rule saves the schema, so after `!system set ...
    spawn_default_facing <dir>` every save of the server failed. Choices are
    a list, and an import-time check refuses a schema JSON can't hold.
  - **Free-cell search was cubic.** `_find_free_cell_near` / `free_cell_near`
    built each Chebyshev ring by walking the whole (2r+1)² square: a
    template part stored a billion cells off the map made one spawn take
    ~23 s (500 empty rings), and a full 500x500 board did the same. Rings
    now start at the first that reaches the map and list only their on-map
    edge cells, in the same order (24k random cases identical to the old
    search).
  - **Dismount scanned the whole grid** for every rider (12 s on 500x500,
    and per rider on a vehicle's death). It now walks rings outward and stops
    once no farther ring can hold a nearer cell; 3,000 random cases
    identical to the old choice, ties included.
  - **Fog memory / reveals serialization:** stored as one [x, y] pair per
    cell and sorted on every serialization (three per command): a whole-map
    reveal on 500x500 made every later command cost ~1.7 s. Now row runs
    [y, x_from, x_to] (0.17 s). Old saved matches load without their
    explored / reveal cells (format change; backwards compatibility is not
    kept at this stage).
  - **Pinned-only partial:** with template_pinning on, a unit built from a
    partial later deleted from the library couldn't be saved (the pin kept
    the reference, the library check refused it); the container is now
    written in full with a ⚠️, as without pinning.
  - **JSON through aliases and `!run` files:** an alias expanding to a
    `template import` was split with plain shlex and lost the JSON's
    quotes; alias expansion uses split_command_line. A `!run` file's import
    continues over the next lines while its JSON is open (shared
    `import_unfinished` with the CLI).
  - **Discord:** a pasted message kept an import's JSON lines only when the
    import was the first line, and then also swallowed every following `!`
    command into the JSON; lines are grouped like the GUI's
    (`_command_lines`).
  - **`!as host extra`** switched identity and ignored the word; the usage
    string now lists each form, so the stray-word check refuses it.
  - Measured, not changed (reported to the user): after a whole-map tile
    fill every command costs ~3.5 s on 500x500 (full-state undo snapshots);
    `cell_occupant` is O(units) per cell.

## Pass 41

Freshest code first (per-unit var names, global max_level), then hand probes
across dice / tables, watchers, events, modifiers, `!find`, zones / tiles,
ATB and history import. Harnesses: the rule-change chaos harness with
var-rule renames under every collision mode (16 seeds x 250 steps, and 5
hostile x 200), clean; a new existence-oracle detector (each command run as
a fogged player naming a hidden unit and naming a nonexistent id, replies
compared after swapping the names; 300k runs, none after the `near:` fix).
  - **Var-name rule values were unchecked.** `hp_var` took `stats.hp`, `""`,
    `h p`, `x`, `name` or `__template`. The vital accessors read a top-level
    key, so a dotted hp_var read hp as 0 and the next hit killed the unit;
    the engine formula rules were rewritten to `entity[self].stats.hp`.
    Values are now one identifier that isn't a keyword, a reserved path or
    an engine `__` name, at `!system set`, on loading a system and in a
    unit's remembered names.
  - **Undo preview after a rename** diffed against the raw snapshot, so it
    listed a `health` / `hp` swap the restore never makes (the restore moves
    the snapshot's units to the current names). It now syncs a copy first.
  - **A board imported from another match switched the match's system** to
    the snapshot's (no command can move a match to another system), so it
    ran on another system's rules and kept the old var names. It now keeps
    its system like its id, name and hosts.
  - **`!find near:<hidden>:<r>` was a position oracle** under fog: the
    hidden reference was used, so the visible units near it matched and a
    shrinking radius located it; a missing id said "not found". A hidden
    reference now reads as missing. Negative radii and `hp>` with no value
    are refused.
  - **inf / nan were storable** in vars, match vars, team data and tiles,
    saved as `Infinity`. `_own_value` refuses them.
  - **Silent skips:** roll_table took `inf` / `nan` weights, an empty key
    and an overflowing total; band() skipped a typo'd entry (a later band or
    the default answered) and couldn't read negative ranges (`-5-0`);
    `!watch add` validated the condition as a program, so an assignment was
    accepted and never fired; `!emit ""` was accepted; `!mod show` hid
    records left out for an unreadable condition / value / priority.
  - `!help`: 79 subcommands registered with a usage only printed a dangling
    dash; they now show the command's text, and `!ent copy` / `transfer`,
    `!match win` / `outcome` got descriptions.

## Pass 42

Hand probes of actions and choices, snakes, mounts, death / revive, turns,
schedules, macros, history, plus reruns: the rule-change chaos harness (6
seeds x 250, 4 hostile x 200), the model-based undo harness (25 seeds,
clean), the formula-function fuzzer (only the builtin int / float / min /
max / round / abs messages, as before) and the stray-word detector over
the suite. User calls from pass 41: `kh0` refused; apply_mods refuses an
overflow with a warning; `!store load` shows its var-name notes.
  - **Action location targets** couldn't be stored ("Can't store a Coord");
    they store as [x, y] now, and one off the map is refused.
  - **use_action() passed its target raw:** [x, y] reached a location
    action as a list (`target.x` failed with a Python error) and a missing
    target errored as "got NoneType". It is coerced per target type now.
  - **Snake re-lay after a teleport** laid a straight line behind the head:
    the part running off the map stayed where it was (anywhere on the map),
    and the line was laid over other units. It is now a walk that bends
    toward free cells. A 2x2 head's walking body put its first segment on
    the old anchor, still under the head; path mode likewise. Switching to
    path mode mid-game moved every segment onto a stale recorded path (all
    onto one cell). A segment could take segments of its own (a branching
    body); refused.
  - `!mount info` on a rider didn't say what it rides; `!history save`
    over an existing name didn't say it replaced it; `!history import`
    ignored a stray word; a negative macro `repeat` silently ran nothing.
  - 17 `Usage:` refusals lacked ❌; the harness now flags `❌ Usage:` and
    stray-word refusals unless a scenario allows errors.
  - Follow-ups the user decided after pass 42: list targets merge repeats
    with a warning; macro `$N` past the args given stays empty text,
    documented. **A skipped turn never ticked its unit's statuses in round
    play** (ATB did), so a stun counting down on its own turn_end ticks
    never wore off; it ticks now, and an all-skipped table cycles rounds
    until a unit is free (`skip_all_round_limit`, stopping early when a
    round changes no status).

## Pass 43

Findings report from a separate read-only LLM pass (eleven sub-passes on
`fb72cb8`: multi-map sweeps, journal / replay, rule ceilings, sandbox,
round-trip and reload detectors, existence oracles, model-based undo,
renderer parity, chaos, engine-var and stored-value sweeps, turn-order and
movement-hook model checkers, an undo-step detector, a `!dry` leak detector,
an approval differential). Every finding was reproduced against current
code before fixing; scenarios 794-823 cover them. Verified after: 823/823,
replay differential 867/867 journals, memory-equals-disk 868 checks.
  - **Multiple maps (F1-F17, Z1, V1, V2):** unit-relative queries,
    conditions, location actions, the roster, mounts / attach, resize and
    delete in kill mode, rename's stored coordinates, zone sprite / legend
    serialization, disguise and skip-line leaks.
  - **Journal and replay (J1-J9):** replays refuse to overwrite library
    templates, malformed bundles, `!system undo` only typed, RNG epochs (any
    position reachable quickly), `!dry` restoring the RNG, journal growth
    counted toward the storage limit (older segments dropped before
    autosaves), reads skipping the before-serialization.
  - **Systems, templates, sandbox, bounds (S1-S6, P1-P2, X1-X4):** a ceiling
    rule's -1, var-name conflicts across a parent link, template_data
    budget, form checks before transform / summon, engine `__` helpers
    unreachable from formulas, bounded str / join / fmt / pow / stores,
    secret random_seed, `$()` host-only covering `!ent` / `!foreach` /
    queued requests, cross-match rollback of an action's `cmd()`, a shared
    step budget for nested macro runs.
  - **Turns, undo, rollbacks (T1, T2, T5, U1-U5, B1):** save files keep key
    order (insertion_order ties and hook order survived only until a
    restart); a second removal after the wrap keeps it; random_stable
    hashes the RNG seed; kept riders only with a corpse; cameras and `!map
    use` out of undo; `!alias` / `!table` / `!turn set` undo steps;
    rollbacks rewind the undo history; a crashing strict-batch line undoes.
  - **Gameplay (R1, R2, A1, M3, M4, N1-N3, K2, K3, C1):** a revived unit
    rejoins the turn order; a failed revive keeps the corpse; a text ATB
    charge; modifier op order; macro `if` errors stop the macro; teams,
    glyphs, legends and decoy names as text; tile edits keep corpses; tall
    snake segments placed by footprint; clamp bounds checked.
  - **Access (A2, G1-G3):** an action's `cmd()` carries its caller's
    identity (transfers into other users' matches); `!batch` / `!foreach`
    lines gated as their caller.
  - **Smaller (B2, D1-D4, I1, L1-L7):** alias recursion through batch /
    foreach (depth AND a shared step budget for nested runs: a self-calling
    foreach over two units otherwise makes a million runs inside the depth
    limit), the Discord pan / resume locks and long prompts, smart quotes,
    match ids by case, ❌ on usage refusals, completion leaks under a team
    view, RNG helpers' arity, held commands persisted, unreachable unit ids
    refused, `!dry` during a pause, auras re-stamped on a footprint write,
    `!log` validation, `!ent set_vars` death order, Discord user names.
  - Found while verifying: the U2 change stopped journaling `!map use`, so
    a replayed `map=view` resolved to another map (the journal now keeps
    channel_maps in its change test); a replay shared one partial cache
    (and template_data budget) across its entries; an action whose `cmd()`
    transferred a unit to another match was journaled as a command a replay
    can't redo (now its state, `_JOURNAL_AS_STATE`).
  - Did not reproduce: template names differing by case (I1: already
    lower-cased); D3 is covered by the pan lock and the camera change.
  - Left as questions for the user: T3 (immediate initiative policy
    mid-round), T4 (`!turn set` semantics under ATB), groups on revive,
    a revive_blocked mode, K1 (snake trailing onto occupied cells), S6,
    X3 (undo of transfers across matches), X4 (a general per-command call
    budget), I2 (saves overwrite policy), compact journal state entries
    (J2 follow-up), watcher chains firing after read commands (L7), and
    whether `true` / `false` should parse in formulas (M4).

## Pass 44

Second findings report from the separate read-only LLM pass (document 2:
passes 12-23 on `0fca008` and the earlier fix branch: Discord adapter, image
rendering, replay authority, storage, the suite as a detector, least-audited
libraries, recursion budgets, the multi-map build and nested maps, bodies
across maps). Every finding was reproduced on current main before fixing;
scenarios 852-861 cover the command-reachable ones. Verified after:
861/861, replay differential 917/917 journals, usage drift 0 of 861
scenarios, 80 random image renders pixel-identical to the old renderer.
  - **Bodies and maps (K4, K5, U7, L13, F19, F18, U6, L12):** part loops
    (a frozen bot on a cross-map teleport), swaps overlapping, map carriers
    and segments / riders made parts, glued parts moving alone, deleting a
    map under every other map's carrier, wreck records of deleted maps,
    ejection into walls, boards following unseen maps.
  - **Authority and visibility (J10, G4, G5, V3, V4, B3, W4):** replays ran
    with the replayer's authority; player-written macros and action bodies
    ran ungated; links trusted a reused id; hidden map names and hidden
    units through `!action` / `!ent`; aliases taking command names; old ids
    a later binding took failing to load.
  - **Actions, hooks, formulas (X7/X3+, X6, C2, X1+, L8-L11, Q1, J8+):** a
    nested transfer surviving the outer action's failure, move hooks
    recursing to Python's limit (`move_hook_recursion_limit`), `var_move`
    onto itself, list-building budgets, teams stored as text, clamp formula
    bounds, overwrite placement, smart quotes in batches, corpses vs
    place_random / resize, a stopped watcher chain running on reads, the
    25-map board limit, scenarios 121 / 247 testing nothing, the secret
    seed in a player's diff.
  - **Storage, Discord, rendering (W1, W3, J2+, D5-D9, E1-E4):** one lost
    snapshot file stopping a server's saves, the usage counter counting
    journals twice, undo lost once a lone journal segment filled the limit,
    capitalised commands ignored, button-run commands losing the Discord
    surface, reply floods (`reply_message_cap`), multi-line quoted bodies
    split, pan clicks acknowledged late, whole-body image renders (1.5 GB
    for a 200x200 unit), quadratic legend shortening, stale sprites, narrow
    legends.
  - Already fixed before the report reached main: J11, J12, J13, D3++.
  - Deferred to the CPU work budget (§8): X4+, X5.
  - Questions answered by the user and built in the same PR: W2 became the
    `system_load_failure` rule (hold: the server locks until `!server
    recover`; match_backup: match files carry their system chain), with
    dated copies of the critical server files (`!server backups`); L12
    became the `nested_vehicle_moves` rule and map var (default on, a map
    set off stops the chain).

## Pass 45

Third findings report from the separate read-only LLM pass (document 2.1,
pass 24 on `b515036`: mount deaths, the document 2 fixes, server
backups). Every finding was reproduced on current main before fixing;
scenarios 867-874 cover them. Verified after: 874/874, replay
differential 933/933 journals, usage drift 0 of 874
scenarios, a multi-tile smoke run (a 2x2
dragon with a 2-wide howdah, a 2-wide leg detached and located).
  - **U8:** a body part with seats escaped the mount-death rules: its
    creature's death removed it through the despawn path (riders ejected
    unharmed), and a part destroyed as a limb kept its riders aboard with
    no rule run. Both now run `_mount_vehicle_died`.
  - **W5 (and W4's / L9's residue):** refusals added for new input ran on
    saved data: a formula clamp bound moved whole matches and templates to
    `corrupt/`, a template's `map` var too; old numeric teams stayed
    numbers. Loads now drop or move such data with a console note.
  - **W2+:** a customized `default` lost with systems.json came back as the
    registry's, unlocked, and the next commit saved the reset (units
    renamed). `default` is now a stand-in that counts as lost.
  - **V4+:** corpse action targets, `!ent revive`, the second unit of an
    opened `!ent` subcommand and its `map=` skipped the view.
  - **G4+:** a player with macro access could rewrite a host's macro, which
    the host's next run executed with a host's reach.
  - **X1++:** the list budget charged each `+` result whole, so collecting
    items one at a time stopped near 1,400.
  - **F20:** `move_entity` to another map moved a rider alone, still
    mounted.
  - **D7+:** a player's sweep posted a message per unit; now
    `command_message_cap` per command.
  - **L14:** group moves of glued parts, detach / locate leaving carried
    parts and auras behind, segments glued, snake heads and corpse riders
    attached, a double kill, a no-op backup restore, log copies filling the
    quota (now the newest `server_backup_log_count` copies, user call),
    legacy ids unable to leave a match.
    Not changed: a unit attached as a part leaves its located parts where
    they stand, as an ordinary teleport does (located parts keep their own
    cells); a revert from a stash an older build wrote with a formula bound
    is refused with a clean ❌ naming the clamp (the stash is GM data in a
    var, indistinguishable from new input).
  - X4+'s move-hook case (a hook making two moves runs 2^depth hooks
    within `move_hook_recursion_limit`, 98 s at 16) is bounded by the new
    `move_hook_event_limit` (500 moves per chain, user call); the rest of
    X4+ and X5 stay deferred to the CPU work budget (§8).
  - Follow-ups the user asked for in the same PR: the GUI's map dropdown
    gets a "Map:" label, shows whenever a match is (one map included) and
    adds each seen map's size (scenarios 875-876 cover the two limits).
  - Found while verifying: the replay differential diverged on 868, since
    a load that changed data (a fixed template, an old match file) left
    the journals describing the old data. Loads now journal what they
    change.

## Pass 46

Fourth findings report from the separate read-only LLM pass (document 2.2,
pass 25 on `b4e06d5`: the pass 24 fixes, and a map name typed or passed
after a pair of coordinates). Every finding was reproduced on current main
before fixing; scenarios 877-881 cover them, and 868 gained the match-unit
case of W4. Verified after: 881/881, the replay differential, usage drift
0 of 881 scenarios; a snake segment carrying a rider, an aura and a glued
part through a teleport, a walk, a push and a cross-map move.
  - **F21:** `summon`, `summon_near` and `summon_from` read the word after
    the coordinates as an id prefix, where `move_entity`, `summon_template`
    and `transfer_entity` read a map: `summon(t, 3, 3, 'deck')` made a unit
    named `deck` on the formula's own map. The map now takes that slot in
    all of them and the prefix is keyword-only (`id_prefix=`); a word that
    is no map is refused, naming `id_prefix=`.
  - **G4++:** aliases and `!func`s had the hole the macro-owner fix closed:
    a player with access rewrote a host's alias (the host's next use ran
    the player's command with a host's reach) or function (a host's passive
    ran the player's body). Both record their author now.
  - **K6:** a snake segment carried nothing: its riders and anchored auras
    stayed behind, and a part glued to it copied its cell from before a
    teleport (old coordinates on a new map after a cross-map move or a
    vehicle's crew ejection). The body is laid before the glue, and each
    segment carries its riders and auras.
  - **F22:** `!action hero blink 4 4 map=deck` ran on the actor's map with
    `args.map = 'deck'`; `map=` now names a location target's map.
  - **L15:** the 48 x / y functions that refused a coordinate list take one
    (`[x, y, map]` names the map, or is refused by a function that works on
    another map); a map name among a failing call's arguments is named in
    its refusal; `entity_center` / `aoe_origin` / `footprint_cells` tag a
    unit's cell on another map; `!tile test` refuses a stray word; `!tile
    set` warns when the path is a map's name; the pull, `!dist` and burst
    refusals name `map=` (the pull one had no ❌); a match unit's or
    corpse's old `map` var moves to `map_old` at load.
  - X4+ and X5 stay deferred to the CPU work budget (§8).

## Pass 47

A by-hand pass over the features of the two newest PRs (passive
priority, status definition hooks and `removed_by`, `{statuses}`, locals,
list helpers, list rolls, the function reference, the crash log, the unit
cap, `tile_place`, `!remind`, `!eval --trace`, the acting-unit highlight,
system status / table / macro libraries and `!match sync`): every diff
line read, then probes and a command / function fuzzer (31,500 runs over
the new commands and list functions: only Python's own arity messages,
as for every older function). Scenarios 900-903; verified after: 903/903,
the replay differential, usage drift 0 of 906 servers; the acting-unit
fix on a 2x2 vehicle with a hidden rider.
  - **Status hook recursion:** a status hook (or an on_status_changed
    passive, which predates the hooks) that changes its own status fired
    itself until Python's recursion limit: ~120 hook lines and a raw
    "maximum recursion depth" error, or, for an on_added hook removing the
    status while on_removed puts it back, nothing at all in the reply.
    `status_hook_recursion_limit` (32, ceiling 64) now stops the chain
    with one ⚠️, like the var-hook and event-bus limits.
  - `!ent status set` said "(capped by max_level)" whenever the stored
    value differed from the typed one; hooks changing it now read as such,
    and the value is read back from the unit (a hook that removed and
    re-added the status left the old dict behind).
  - **Acting unit:** the highlight read a hidden rider as unseen by every
    team, its own included, while the turn line and the roster show a
    team its own hidden rider: the rider's team saw no mark on its
    vehicle. It now follows the turn line's rule.
  - `reminder_message_format` was filled by chained replaces, so a
    reminder whose own text held `{by}` or `{turns}` had them substituted.
  - `!system macro set` stored an empty body that `!macro set` refuses.
  - `!eval --trace` kept 1001 entries (the cap compared with `<=`).
  - `!help function` signatures: a call form wrapped over two docstring
    lines fell back to the code's parameters (`random_free_cell(*args,
    ...)`), the sandbox's `str` / `int` / `max` / `min` showed `str(*a)` /
    `int(...)`, a map-taking function without parameters read
    `grid_width(, map=None)`, and `roll_table`'s was cut at the colon
    inside its example; the docstrings of apply_mods / list_mods
    (`target=,`) and hit_location (no `hitbox`) were stale.
  - Tab completion read an alternative's leading word inside a `<... |
    ...>` group as a placeholder when it is also a slot name: `!system
    status hook <sys> <name>` offered the tick timings (`when` read as the
    `when` slot), and `!map border c` didn't offer `color`.
  - **Secret reminders** (user call, after the pass): a held secret
    reminder ended the next host reply in any channel, a POV-bound one
    players read included. It now waits for a host command in a channel
    without a team POV, and `!remind list` there is the only listing that
    shows secret ones (903).
  - Smaller: `!owner errors clear` let a disk error escape, and a hand-
    edited errors.json entry without `user_name` crashed the listing.

## Pass 48 (document 2, passes 26-34 of the external read-only audit)

The findings of the external audit's passes 26-34 (main at `c93355e`),
each reproduced on the #257 / #258 branch before fixing. Scenarios
933-945; verified after: 945/945, the replay differential (1015 journals,
0 diverged), usage drift 0 of 949 servers, and a hidden-vs-missing oracle
over 40 forms of every root opened to players (0 differences).
  - **Area searches** (K7): rectangles, cones and lines returned glued
    parts and riders hidden in a vehicle, which bursts and distances skip;
    `entities_in_zone` kept hidden riders. All of them, and `!find near:`
    / `within:` (L22), now leave both out.
  - **Region parts** (K8) were measured as a 1x1 body at the parent's
    anchor: distance, `occupies`, `entity_center`, `aoe_origin`. They are
    measured by their region's cells (`Match.body_rects`, `body_center`).
  - **Two line walks** (F24): `cells_in_line`, `!map preview line` and
    `!reveal_fog line` walked Bresenham, everything else the sight walk;
    one walk now (`logic.line_cells`). `!map preview` and `!map ent_sight`
    listed every unit twice before a turn order existed.
  - **Cross-map cells** (F23) raised in distance / has_los / occupies /
    cell_in_zone; they answer no relation now
    (`_CROSS_MAP_NO_RELATION`); the `cells_in_*` builders take coordinate
    lists and are listed as match readers.
  - **Ghost firing** (T6): global and team passives kept running on a
    unit an earlier passive of the hook removed.
  - **Namespace cost** (X8): 1.65 → 0.80 ms per evaluation (the
    per-function wrapper is a slotted object, coordinate parameters are
    cached by name).
  - **Tag filters** (X9, X9+): bounded nesting (32) and length (256); a
    stored deep filter reads as one that doesn't parse.
  - **Views** (V9): only `!ent` named units through the view for a
    non-host; `_resolve_eid` now does for every root (`_TYPED_UNIT_VIEW`);
    a glued part shows with its body (L22). Disguises (V5, V5+) present
    their own statuses; var-name renames move a disguise's decoys (V8).
    A secret reminder's text and RNG seeds stay out of command labels
    (V6). The vocabulary warning stays out of team-view channels (V7).
  - **Authority** (G6): promoting a player's macro needs `trust`.
  - **Prefabs** (S7, S8): import checks corpses, loops and definitions;
    a prefab carries the statuses its strings and definitions name.
  - **Crash log** (W6, W7): paths redacted, a per-server cap, repeated
    save failures counted in one entry, a bad `next_ref` handled.
  - Smaller: locals read before assignment (P3), rolls past one message
    (L16), huge priorities, rule values (`*_sources`,
    `active_unit_outline_color`), numeric action bodies, `map=` on
    functions without a map slot (L19), `--trace` after `--as`, `!prefab
    show` through the viewport, a nested `use_action` refusal surfaced,
    zone names (L18), `!undo command` naming the turn it takes back
    (L20), the wipe warning naming prefabs (L21), `tiles_with_tag`
    charged to formula_cell_limit (X10), tags with brackets / quotes and
    `!turn set`'s "set by a host" to players (L17, V9).
  - Not reproduced as written: L17's "no units" stamp reply came from the
    loops S7 now refuses; W7's `user_name` crash was fixed in pass 47.
    Left as questions: J14, Z1, `!func` bodies for players (L16).
    Answered after the pass: a host's commands keep reaching hidden units
    in a team-view channel, with an optional ⚠️ (`host_reveal_warning`,
    default off); missing-zone reads answer empty with a ⚠️ (946); a
    command reading the prefab library journals what it read (J14,
    947); deleting a used zone definition detaches its zones (Z1, 904);
    formula text for players is deferred (§8). L16's premise didn't
    hold: `!func` has no `show`, and `!func info` was open to players; a
    player's unknown subcommand was queued for approval, now refused at
    once (948). Tile facing became materialized (user call): a tile
    reads only its own `facing`, copied from its template when placed
    (928, 931), and so did zone facing, copied from the definition when
    a zone is made (930); deleting a used tile template detaches its
    tiles like Z1 (188). A watcher's effect now journals with its command
    (`transfer_entity` in a watcher left a replayable-looking `cmd`).

## Pass 49 (document 2, passes 39-51 of the external read-only audit)

Every finding of the external document's passes 39-51 (and the ones
pass 39 listed as still open: K8+, V10, V11, L23, V12, L24, L25) checked
against the fix branch and fixed where the intent was clear. Scenarios
951-959; verified after: 959/959, the replay differential 1,030/1,030,
the formula-text leak probe (aliases only, by design), fog parity
(windowed scene fog = crop of the full one = ASCII fog cells, 20 random
boards), the team vision index against `_team_sees` on 3,000 random
cells.
  - **Imports** (S10-S13, S13+, L31-L34, L25): a prefab's carried tile
    template, function, units and corpses and a template's `var_names`
    and parts are checked as the commands that make them check them; a
    malformed one is refused before anything is stored. JSON nesting is
    measured before parsing. `SpecialTileTemplate.from_dict` keeps only
    an object as data (a system library held S13's template).
  - **Crashes** (W8): a command that crashes puts the channel's match
    back; `check_unit_form` checks a carried body's parts first.
  - **Type-blind equality** (J17, J17+): `logic.same_value` decides every
    "did it change" on stored data (undo steps, journal entries, var and
    status hooks, diffs, sync, reapply, child-system layers, the partial
    tracker, rollbacks).
  - **Cost** (X11, X12): fog loops walk the render window; a vision pass
    files the team's members by 16x16 block (`_team_vision_index`);
    listings, `!foreach` selection and Tab run in one pass. Cell searches
    read a per-search occupancy table (`occupancy_pass`).
  - **Journal** (J14+, J15, J16): prefab name lists by hash, replayed
    prefab writes skipped, load-added entries written, `systems` entries
    hashed.
  - **Views and formula text** (V5++, V10-V13, L29): the raw reads, the
    history labels and a hidden formula's errors follow
    formula_text_visibility; whole-board reads close with a hidden rider
    or a disguise on a fogless match; refusals name what the view sees.
  - Smaller: region parts in flanking / facing / side_hit (K8+), corpse
    part ids reserved and stamped corpses renamed (K9), stamps detaching
    missing links and `_template` writes checked (Z1+), template imports
    recording var names (S9, entity templates), ATB latches saved (T7,
    L28), reveals moved to the turn clock with ATB (T8), optional-word
    typos refused (L26, L27), rule formats checked (L25), stored values
    in replies (L35), max / min refusals, infinite text in layers,
    weights and shields (E5, L33), `!help` as an index and fenced long
    lines on Discord (D10, L30).
  - Answered after the pass (user calls, 960): partials record their var
    names and are renamed when used as a unit's whole vars (S9, 742); a
    refused `!eval` takes back its writes (L35, 247); team slots tied on
    initiative go by the tiebreak var on their leading member (L27); a
    permanent status stays permanent under `extend` and counters (L27,
    §8's counter question). Not changed: a size read still records the
    whole prefab once per segment (L28).

## Pass 50 (document 2, passes 52-57 of the external read-only audit)

Every open finding of the external document's passes 52-57 checked
against the branch (on top of #90 / #108) and fixed where the intent was
clear. Scenarios 986-991; verified after: 991/991, the replay
differential on the whole suite.
  - **Crash paths** (E6, W9): a status resistance fold skips a record
    that would take its total past 1e15 or to infinity (two `mul` 1e200
    records crashed every application, and inside a granting zone every
    command died after its handler, skipping the undo step, the watcher
    poll and the journal entry); the end-of-command grant sync reports
    its own crash. A crash's reply names the other matches the command
    reached and its server-wide edits, which stay; the restored match
    takes its rules from its system as it stands.
  - **Views** (V14): lines a zone grant or a watcher prints about a unit
    are tagged as lines about it (`SURFACE_UNIT_TAG`), so a team view
    that hides the unit drops them; `!watch show` filters its units.
  - **Authority** (G7, L39): a held command runs at `!match resume` as
    its holder; a pause no longer holds the commands that point the
    channel at another match.
  - **Cost** (X13-X17): a read-only `!eval` takes no rollback state; a
    unit built from a partial copies its renamed base only when a var
    moves, once per command; an aura carrier's per-step grant sync covers
    the bodies the aura covers or held its grant; conditions of the shape
    `entity[self].<path> <op> <number>` (the default death condition, most
    grant and watcher conditions) are read without a formula namespace
    (800 units under a conditioned 80x30 zone: a command 1.5 s -> 0.11 s,
    a 20-step aura walk 20 s -> 0.33 s); `!simulate` restores per run only
    the matches a run reached (39 s -> 7.5 s beside a filled 300x300);
    past `watcher_unit_checks` a poll reads the window after the last
    one's.
  - **Partials** (S9+): a partial built on another resolves the inner one
    in its own var names; pins keep theirs; a force delete inlines in the
    dependent's names; collisions follow `var_name_collision`.
  - Smaller: a consumed watcher item runs no effect (L41); transfers
    leave zone-held statuses behind and the destination settles them; a
    watcher's effect settles grants in the same command; reads don't
    settle grants (L40); `summon` with `vars: null`, a builtin given a
    keyword and None compared with a number are refused in words, JSON
    replies open their fence as ```json, " Nothing was changed." gets its
    own sentence (L36, L37).
  - Answered after the pass (user calls, 683, 992): a permanent status
    stays permanent under every stack mode (L38); a zone-held status
    follows its zones' highest level and that zone's data, a grant edit
    reaching the units inside (L40).
  - Left open: the action half of X13 (every action serializes the
    match) and formula namespaces at ~2 ms for other conditions.

## Pass 51 (chaos on the newest features: moving zones, the corpse store, damage packets, reactions)

By hand, after #178-#180. A stateful chaos harness (about 90 command
shapes on a two-map board with a 2x2 body with glued / located / region
parts, a snake, a vehicle with a rider in a region seat, an aura, granting
and moving zones, zone definitions placed as objects, lava tiles, voids,
a corpse, damage steps, reactions, a watcher, templates and a prefab,
and hostile global passives and zone hooks added at random: kill(self),
remove_entity(self), delete_zone, zone_step), with the live board feeding
the id pools. After every command: no 💥 / Runtime error / console
traceback, the JSON round trip of every match, no dangling part / mount /
follow / map-vehicle ids, bodies and zone cells on the map, the turn
order's ids, guards at rest, one occupant per cell, all under
FCS_SPATIAL_CHECK=1; the full state compared across every `!as restart`;
at the end each match's journal exported and replayed on a fresh server.
About 14,000 commands over 40 seeds (the restart and replay checks on
the last 24). No crash; the findings came from the
invariants, the replay and from reading replies. Scenarios 1153-1159;
verified after: 1159/1159, also under FCS_SPATIAL_CHECK=1.
  - **Rollbacks** (1157, 1158): three flags saved under other key names
    (the deferred re-sort, the skipped ATB turn, the watcher backlog) were
    still in `_rollback_match`'s preserve list, so a `!simulate` / `!dry`
    / failed action kept what its run left: one that played past a round
    end cancelled a pending deferred re-sort (found as a replay
    divergence: the dry run isn't journaled, the flag is hashed). And a
    rollback replaced every Entity and Map object: `damage_forecast` or a
    failing `use_action` inside on_entity_step left the walk moving an
    object out of the match (reply: 3 steps; the unit: 1). Units and maps
    present on both sides keep their objects now.
  - **Deaths** (1156): `kill()` of a unit whose on_death was running
    started its death again (two units killing each other there, or
    kill(self)): unbounded recursion to Python's stack limit, dozens of
    death lines and log entries; a stack overflow between the guard's
    increment and its `try` left `_death_processing` raised, after which
    no unit of the match died of its hp until a restart. One death per
    unit (`_dying_ids`).
  - **Bodies** (1154, 1155): a located / region part attached to another
    body kept its mode and stood on the new parent's cell as a second
    occupant; `!part remove` removed any unit; a revive re-faced the body
    and its parts the spawn way, moving region parts and seats.
  - **Lines** (1153, 1159): the action-used line of a resolved exchange
    listed a cell target's stored form ("on `4, 4, main, False`"); the
    event log printed `Coord(4, 4)`; tile and zone hook lines named a
    unit the channel's view can't see (passive lines were tagged in pass
    50, these weren't).
  - Answered after the pass (user call, 1160): lethal damage dealt from
    another unit's on_death left its victim alive at hp <= 0 (the
    match-wide death guard held the check and nothing re-ran it). Held
    checks are re-run when the outermost death finishes, in sequence, up
    to `death_chain_limit`. `!zone move` stays unheld during a reaction
    window, like `!ent tp`.
  - Clean: the corpse store (id reservation against spawns, clones,
    template and prefab ids, transfers and copies into a match holding the
    corpse, resize, replace stamps, revive of parts), zone draw layers and
    facing across prefabs / map copies / resizes / restarts, zone move
    argument forms and access, damage packets against odd pools and
    amounts, reactions when the attacker or the target dies mid-window.

## Pass 52 (the nested dispatch path against the typed one; the replay differential over the whole suite)

By hand, on the code pass 51 touched and the two paths a command takes
(`_run_body` for a typed command, `dispatch_no_snapshot` for a line of a
batch / macro / foreach / `!run` / `!dry` / `!simulate`). Harnesses: the
stateful chaos harness on two more boards (statuses, transforms, mounts,
a nested map and templates; reactions with open windows), invariants,
restart differential and journal replay after every step; the replay
differential over every scenario (1,255 journals, 0 differences); a POV
sweep as a blue-view player.
  - **Reaction window** (1161): the hold was checked for typed commands
    and for gated lines only, so a host's macro, a `!run` file, `!dry`
    and `!simulate` ran `!turn next` or an action under an open window
    (the action resolving unoffered, the turn moving on under a pending
    exchange). Every dispatched line is held now, outside a running
    action's own `cmd()` lines.
  - **Pause** (1163): "changes the match" read the access level AFTER
    overrides, so `!host access set "ent move" all` made a paused match
    take players' moves, and under `pause_affects_hosts` a host's too.
    Judged by the command's own level as well.
  - **Cell text** (1162): a location target inside `fmt()` / `say()` /
    `log()` printed `Coord(4, 4)`; it prints `(4,4)`.
  - Clean: journals of every scenario replay to the recorded hash; the
    POV sweep's hits were a corpse sharing a hidden unit's name and
    visible units presenting a hidden unit's disguise.

## Pass 53 (approvals, `!dry` fidelity, existence oracles on opened commands, command-vs-formula parity)

Harnesses: command-vs-formula parity on identical boards (57 operation
pairs: 51 identical end states, the rest by design, such as a packet's
`source` naming `command`); the existence-oracle detector as a blue-view
player over ~200 commands, 64 of them opened by overrides (0 differences
left but `$()` reading a hidden unit, which `inline_args_access` closes);
a model-based undo differential (its hits were turn autosaves, by
design); pyflakes over the code (no undefined names).
  - **Approvals** (1164): `!approve` of a command an open reaction window
    holds marked the request approved and used it up while the window
    refused the command; the reply said it "waits" and the request was
    gone. It stays queued (`approval_waits`), in `!approve all` and the
    Discord button too.
  - **`!dry`** (1165): a dry run stopped before the watcher poll and the
    empty-map sweep, so it listed less than the command then did (no
    watcher effects, no statuses a watcher's write granted, a
    `__delete_when_empty` map still listed).
  - **Oracle** (1166): `!zone anchor` took its unit id raw: for a player
    it was opened to, a fogged unit answered "Anchored" and a missing one
    "not found", and the aura anchored to a unit the view can't see; no
    tokens (`current`) either.
  - **Wording** (1166): `transform()` given a unit id or a template name
    answered "template must be a dict"; it says what a form is and how
    to get one.

## Pass 54 (wrappers around commands; reaction windows whose units die or leave; fresh chaos seeds)

By hand: the death chain of pass 51 against body parts, a vital part and a
vehicle with a rider (clean: a packet destroys a part under the death
guard, a raw hp write on a part destroys nothing, as outside a death);
clone, transfer, copy, removal and kills during an open reaction window;
moving zones over a 2x2 vehicle with a region seat and a hidden rider;
approvals and `!again` against a pause; `!dry` and `!simulate` wrapped
around batches, sweeps, macros and actions that open a window. The full
reply text of every scenario (90,353 lines) grepped for raw Python text
(exception names, reprs, object addresses): nothing but GM formula errors
and rule values. The chaos harness on three boards with six new seeds
each (5,400 commands): 0 findings but the known disguise-name false
positive.
  - **Line prefix** (1167): `dispatch_no_snapshot` looked a line's first
    word up as typed, and only the splitter of a typed `!batch a ; b` /
    `!foreach` dropped a line's `!`. A one-line `!batch !ent hp hero -1`
    answered "Unknown command `!ent`", and so did every line of a batch
    or sweep under `!dry` / `!simulate`, whose tails are split as plain
    words.
  - **Silent failures** (1167): `!simulate` counted only ❌ replies as
    failed runs, so the unknown commands above came out as "No unit
    changed in any run."; `!batch strict` skipped a typo'd line and ran
    the lines after it.
  - **`!simulate` and windows** (1169): a simulated action whose target
    holds a reaction in `ask` mode stopped at the window in every run and
    the report said only "No unit changed in any run." It now counts
    those runs and says why.
  - **Wording** (1169): a body run after its only target dropped out
    (design: it still resolves) failed in `deal_damage(target, ...)` with
    "'self', 'this', or 'current' was used but is unbound"; the refusal
    names a variable holding no unit.
  - Answered after the pass (user calls): a command that leaves nobody
    to answer the open window closes it and the pending action resolves
    in that command (1170); `!simulate` takes `reactions=pass|stop`,
    `stop` the default (1169); `!ent transform` keeps taking a statblock
    only (`template_data(name)` for a library template).
  - **Stuck exchange** (1171, found while building the first answer): a
    half, cost or body whose formula errored (an unknown name, a bad
    argument; not a fail()) escaped the exchange as an exception. The
    exchange stayed at that step with its window open and nobody to
    answer, `!turn next` and `!action` were held, and every `!react skip`
    ran the broken formula again; only an undo or fixing the formula got
    the match out. The step now fails like a fail().
  - After those changes: the replay differential over scenarios
    1090-1171 (85 replays, 0 problems), the chaos harness on the
    reactions board (four seeds) and the main board (one): 0 findings.


## Pass 55 (document 2, passes 79-84 of the external read-only audit)

The external audit's passes 79-84 (PRs #195-#215), each finding
reproduced on `b2fb4b7` before the fix. Scenarios 1381-1398.

- **Sandbox** (F25, 1381): the proxies a formula is handed exposed their
  own slots (`source._entity`, `this_action._match`, `this_passive._m`,
  `this_hook_unit._m`, `incoming._m`, a component's `_m`, a status
  action's `source._entity`), and a plain attribute write went past every
  store check: rules past the owner's ceilings, the match's owner, a
  value that stopped every save of the server. A one-underscore attribute
  is refused wherever attributes pass through.
- **Cost** (X29, X32, X33): a lifetime countdown read a formula per tile
  (75 s a round end at 40,000 tiles; now a native fast path and the owner
  limit lifetime_formula_checks); a player's `where:` query charged each
  builder call its own cell budget (143 s for one query over 2000 units;
  now one budget per query, `sees:` words included); the reply filter
  worked a team's sight out again per tagged line (20 s at 4000 units; now
  one vision pass per reply).
- **Storage** (X30): kept deleted and rerun matches were indented JSON
  outside every limit and the purge skipped their folders. They are
  compact now and (user call) count toward the server's own limit: a
  commit or a template save that needs room cuts the oldest kept copies
  first, and a copy that can't fit isn't kept (1403).
- **Access** (X31): `!approve ... always` on `!map full` stored an
  override of all of `!map`.
- **Views**: a zone's hidden owner (V30), a mistyped action's list (V31),
  a private template's code lines (V32), `!corpse` on a hidden unit
  (V33), group commands with `!ent` opened (V34), a grouped line's hidden
  actor and count (V36), a dead dealer's name (V37), hook traces on a
  hidden zone or cell (V38).
- **Turns, actions, data**: held passives' cache and error tally (L64),
  hook marks across resize / renames (L63), cooldowns under turn_start
  (L65) and across matches (L73), the action log and focus of an id's
  next holder (L66, L72), a round-limited override under ATB (L68), a
  vacated turn (L74), seat actions' actor tags (L75), a rolled-back
  group teleport's lines (L76), a macro line wrapping a batch (L77), a
  give arg named `path` (L78), a target deleted by a grouped hit (L79), a
  passive's packet source during an action (L80), a breakdown section with
  a conditional inside (L81), silent kill / revive rule errors (L82),
  on_kill re-entry (L71's bound), `!func` line notes (L69), board
  refreshes as reads (L70), Python 3.13's parameter wording (L62).
- Answered by the user (every recommendation taken), then built:
  V35, a death line's cause the view can't see (a hidden status, zone,
  tile, or an action of a hidden actor) reads `…` (`someone's …`), and a
  packet line's `{source}` is left out there (1399, 1378); V39, a team's
  own units' corpses show to it past fog (1399); L67, every expression
  formula only reads: `eval_expression` runs under READ_ONLY_EVAL unless
  the engine passes `writes=True` (a condition calling kill() or a
  writing `!func` is refused; 1400); L71, a kill a death's hooks make
  outside any action, or a dealer-less packet there, is credited to that
  death's killer (DEATH_KILLER, also through its riders' and carried
  maps' handling; 1401); W28, the reaction window names what a prepare's
  forecast comes to (reaction_window_incoming_format, 1403); turn
  schedules travel with `!ent transfer` / transfer_entity, renamed on a
  clash (1402); `!match rerun` names var-name rules changed since the
  journal began (1402); a status applied with a destroyed part as its
  source ends at once under if_source_lost remove (1401); a host's
  `!foreach` in a team-view channel skips hidden units unless
  pov_host_names_hidden (1402).

## Pass 56 (by hand: team statuses, taunt and fear, line kinds, shapes, auras, spawns, named selectors; the replay differential over the whole suite)

By hand: charm and home teams through template save / spawn, revive,
transform, replace, revert, status rename and a cleared `team_while`;
taunt and fear on a 2x2 source with a located tail, list and location
targets, a source transferred to another match; cone and occluded auras on
a 2x2 body through turns (diagonals too), undo, transform, a cross-map
move, prefab stamps, `!map copy` and death; line kinds without a caster,
with bad filters, `when:` errors, voids and huge sizes; shaped zone
placement at the map's edge and every facing; grow and shrink with hooks,
undo and auras; zone spawns with located parts, `fit=anchor`, auras and
another map; spawn overrides against var schemas; zone listings under fog
naming a hidden anchor (clean). A command fuzzer over the newest commands
(16 seeds, ~5,000 commands) found the first bug below. The replay
differential (every scenario's journals exported and replayed into a fresh
server under the same id) over all 1545 scenarios found the journal bugs;
what remains are owner limits changed mid-scenario with `!owner ceiling`
(1433, 1439, 1545), which the journal doesn't carry, like
watcher_unit_checks.
  - **Named selector with a quoted word** (1546): `selector_words` split
    the stored text as a command line, whose first word is the command
    root, so `!selector def x where:"..."` then `!find @x` answered
    "💥 No closing quotation". The text is now stored with each word
    quoted only where needed (`selector_text`) and read back with
    `!find`'s splitter (`selector_split`, also in the system import
    check). A `where:` failing inside a named selector printed no ⚠️;
    `_selector_notes` now reads the selector's own words
    (`_NamedSet.preds`). The formula index reads every quoted form of a
    `where:` word.
  - **`__home_team` written by hand** (1546): a GM write or delete of the
    engine's home team was accepted: deleting it mid-charm lost the home
    team, writing it on a unit with no team status left a stray key that
    changed the team at the next status change. `write_var`,
    `remove_var` and spawn overrides refuse it naming the team var.
  - **A system edit's settling missing from the journal** (1547): `!system`
    commands are journaled as `systems` entries only, and the hash such an
    entry takes includes what the command's settling did afterwards
    (side_auto_end passing a side, an unanswered window closing, the
    end-of-command settling, the watcher poll). The replay applied the
    rules alone and stopped matching (1428, 1429). The entry records the
    command's channel and whether it showed the match (`ch`, `here`); a
    replay of such an entry runs the same settling in that channel
    (`_replay_system_settle`), `_settle_after` judged against the state
    before the edit (a rule alone redraws no occluded aura; running it
    unconditionally broke 1543's replay).
  - **A binding's follow lost from the journal** (1547): the move of a
    binding following its team (#634) ran after the command's journal
    entry, and the storage commit's outside-state check skipped matches
    already handled, so the move was never stored and the next entry
    stopped matching (1469). It now runs after the journal's entries and
    the server-wide record, and takes the two matches it changes out of
    the handled set; `_journal_after` still runs if it raises.
  - **Rename rewrite order** (1547): `!status rename ... templates=yes`
    rewrote the unit's copy of a partial before the template, so the copy
    kept an override equal to the new base, and a replay (template entries
    first) left none (1493). `_rename_rewrite` now rewrites the templates
    first; the unit's copy reads as back to the norm.
  - **A body burst given a point** (1546): `burst 5 5 2 from=ogre`
    answered "Unknown metric `5`"; it is refused naming the form `burst
    from=ogre 2`.
- Answered by the user, then built: a rider standing on its vehicle's
  cells gets the zone hooks of where the vehicle carries it, move_kind
  `carried` (1548; a zone moving or growing over it already fired them,
  the vehicle's own walk didn't): `carry_riders` from every moving verb,
  a walk carrying its riders each step (they waited at the start cell
  until the walk ended). Tile hooks stay the vehicle's. A group walk
  bound no move kind; it binds `walk`, as CLAUDE.md said. Owner limits
  changed mid-game stay out of the journal: a replay can stop matching
  where one cut the work (documented as a known limitation).

A walk checked the cells it ends on only before its first step, so a
hook that dropped a unit there mid-walk (a dismounted rider, a summon, a
move) left the two overlapping: a 3x3 horse's acid zone dismounted its
2x2 rider beside it, and the horse's last step covered the rider. Fixed
(user call: stop the walk short). Walks and group walks watch the unit
index while they go; when a unit outside the walker's moving body
changed, the next step checks the end again (a snake's segments as they
would trail too) and stops at the furthest position short of it where
the body fits, with a `🛑` line and the usual stop hooks there. A push
or a pull stops in front of a unit that appears in its path, as its own
check does when it begins. The replies count the steps taken.

## Pass 57 (by hand: the walk stop-short code, the formula index tools, the scripting bundle, var schemas)

By hand: an adversarial read of pass 56's walk watch and carried riders
(hidden riders, riders of riders, a rider killed or dismounted
mid-walk, group walks with a member's hook moving another member, a
snake, the 140-step walk past 2,000 units for cost); `!var rename`
against private vars, modifier sources, partial-template markers,
corpses with stored parts, system rules and libraries and var schemas;
`!search replace=` and the rewriting renames against names a formula
can't use and macro command text; `!template usedby / refs all /
resync all` on parts, nested partials and corpses; Tab completion under
a team view (clean); var schemas through set_vars, corpses, var_copy,
transforms, templates, clones and the container helpers (clean); macro
and `!run` control flow (`let`, `repeat`, `if`, `stop`, `fail`, cues,
stepped macros, positions of refused lines); system library renames
across a three-level chain with hides and `!system undo` (clean); group
extra turns and `!turn reset` (clean).
  - **A body grown mid-walk** (1550): a hook that widened the walker
    (`footprint_w` from a zone's on_enter) let it end overlapping a unit,
    past the map's edge or on a blocking tile, since the path had been
    checked for the old body. The next step after a reshape judges the
    rest of the path for the new body (`walk_stop_short(rejudge=)`), and
    the walk or push stops where it fits with its `🛑` line.
  - **`!var rename` left path lists behind** (1551): a unit's
    `__private_vars` kept the old name, so a renamed private var showed to
    players; `__modifier_sources` and the other source overrides kept it,
    so a renamed container stopped giving its modifiers. The unit lists,
    the system rules naming var paths (sources, tiebreak, transform keep,
    action containers), var schemas (bounds too) and var labels follow
    now (the system's with `system`, named without it).
  - **`!var rename` skipped corpse parts and var schemas** (1551): a
    corpse's stored body parts kept the old path (a revived arm had
    neither), and a rename onto a schema'd path stored a value the schema
    refuses. Both are covered; the schema refusal refuses the whole
    rename. `!template usedby` now lists a corpse's stored parts holding
    the partial.
  - **`!search replace=` stored formulas that don't compile** (1552): only
    parsing was checked, so `replace=__read` stored `say(__read(3))` and a
    macro line `!eval __read(4)`, refused when they run. Each rewrite is
    compiled as its slot runs it (`compile_problem`), the macro's `$()`
    pieces and `!eval` bodies too; the rewriting renames use the same
    check.
  - **Macro control flow and `$( )`** (1552): `if $(entity[hero].hp) <
    18` was refused as a bad `$()` argument (only a `let` took a `$( )`
    around its whole formula). `let`, `if` / `elif` and `repeat` read
    `$( ... )` pieces as parentheses, a `$(` in a string literal staying
    text. A `repeat` whose count couldn't be read (or was negative)
    skipped its block and ran the lines after it; it stops the macro, as
    a bad `if` or `let` does.

After the pass (user call): an id minted from a name ending in a digit
takes `_` before its counter (`mk2`, `mk2_2`; it was `mk22`, which read
as a copy of `mk`), for units, clones, prefab stamps and zones
(`numbered_id`, 1553). A prefab stamp drops such a counter whole, so a
saved `orc_1` stamps as `orc` (it stamped as `orc_`).

## Pass 58 (the whole suite through variants, and metamorphic checks at every scenario's end)

The regression says a scenario still does what it did. This pass ran every
scenario again with its commands changed and compared: each command under
`!dry` and `!simulate` first (nothing may change), under `!batch strict` and
inside a nested batch (same reply, same state), with a restart before it,
and every live object against its reloaded copy. At each scenario's end:
`!match clone`, system export / import, prefab save + stamp, template save +
spawn, `!map copy` and a rename there and back, each compared with the
original. Plus a new formula-text leak probe and a formula fuzzer.
  - **Looks lost on save** (1554): a zone's `looks` and `sprite_effects`, a
    zone definition's `looks` and a team colour given as [r,g,b] or with
    `ascii=` were left out of the saved form, so a restart, an undo, a
    rollback or a prefab lost them.
  - **Renames left references behind** (1555): `!status rename` missed
    item grants, `suspended_by`, immunities and resistances in
    definitions, level entries and instances, its aura zone (deleted and
    made anew, with its data lost and enter hooks fired) and the data its
    passives and watchers keep; zone definition and tile template renames
    missed `expires_into`; a system's rename reported the references in its
    other libraries without saving them and left inheriting systems behind;
    `!func rename` dropped the description. A macro line holding `$(` as
    text refused every rename after it had half happened.
  - **Dry runs that weren't** (1556): `!dry` / `!simulate` ran `!var rename
    ... system`, `templates=yes` renames and a confirmed `!search ...
    replace=` over the system or the libraries for real. A choice menu
    posted from a dry run, a simulation or a strict batch acted for real
    when clicked, and let a strict batch go on. A warning said once stayed
    spent after the run was put back.
  - **Macro errors in containers** (1556): one inside `!batch` / `!foreach`
    escaped as a crash that undid the whole batch. A one-line `!batch`,
    `!dry` or `!simulate` lost the quotes of a raw JSON argument.
  - **Prefabs** (1557): a rider of a rider couldn't be stamped or shown, a
    unit standing on a wreck was left out without a note, `layered_sum`
    statuses were refused, and a `unit` schema refused a reference to a
    unit of the same stamp.
  - **Formula text** (1558): `move_block`, `suspended_while`,
    `__done_condition`, an action's `cooldown`, `when:` line kinds and
    stack-group picks were readable under `formula_text_visibility host`.
Left as they are, by design: approvals, offers and `!again` don't survive a
restart, and a rerun line rolls new dice.

## Pass 59 (more variants, round trips, leftovers, leak and oracle detectors, a crash fuzzer over argument counts)

Variants: every command undone for real and redone, three runs of the
suite under 20 random rule values per scenario, every unit made 2x2, every
command opened and typed by a player. Round trips on every unit of every
scenario: clone, copy to another match, transform + revert, resize + back;
and each unit, zone, map or status removed, then the state scanned for its
name. The POV leak and existence-oracle detectors (rebuilt: 74,529 commands
with the default access and again with every command opened; what is left
is `!ent clone` refusing a taken id) and a random
command fuzzer (56,000 commands on the fixed code, none crashing; it finds
the crashes below on the code before).
  - **What a hidden passenger carries was outside** (1560): their region
    parts and the units riding them were drawn on the vehicle, targeted
    there, given zone hooks and shown to enemy views. `is_hidden_rider`
    follows the carrying chain.
  - **A big hidden passenger blocked map edits** (1561): a resize or a void
    beside the vehicle was refused for, or killed, a rider whose own body
    would have reached past it.
  - **Clones and copies brought history** (1559): the per-unit data of
    their passives, and a clone the statuses a zone, tile or item held on
    the source. A copy or transfer turned toward the new map's centre.
  - **A transform flattened layers** (1562): level 3 for 2 turns and level
    1 for 5 arrived as level 3 for 5.
  - **A stamped zone's cooldown never ran down** (1563): it counted on the
    turns of the saved unit's old id.
  - **Renames said nothing of saved data** (1564): templates and prefabs
    holding the old name bring it back; they are listed.
  - **Imports skipped look checks** (1565): a system file's zone looks,
    effects and shapes were stored unread.
  - **Crashes on a missing name** (1566): `!status action | action_tags |
    passive | effect | overlay_effect` alone and `!zone map=<map>` alone.
    The old fuzzers always typed something after a subcommand. `!map shape
    <map>` without a mask took the name's last letter as the mask.
  - **`!turn roll`** (1567): refused `@name` selectors, dropped the
    query's warnings and read past a player's view, its count included.
    The formula hint "`x` is a unit" confirmed a hidden unit's id.
Not observable but cleaned up: a removed unit's done mark in a side waiting
behind an extra turn, and its latest own turn.

Built after the pass (user calls on its three questions):
  - **What is applied beside a grant stays when the grant lets go**
    (1568-1569): leaving lava took a stronger burn applied on top of it.
    Checked as a property: 2,800 random sequences of applications,
    countdowns, zone entries, exits and grant edits in every stack mode,
    resistances and caps included, each compared with a unit no zone
    touched.
  - **`say()` / `print()` append values without a field** (1570).
  - **`templates=yes` moves saved data** (1571-1572). Property: every
    template expands to what it expanded to before with the name or path
    moved (8,207 templates for a status rename, 0 differences; 9,035 for a
    var rename, 4, each a variant built on a partial with a `path` of its
    own, which follows its base).
Found on the way: `!var rename` onto a path under a plain value replaced the
value with a dict (1572); the formula index never read a carried map's
formulas, a corpse part's, or a system tile template's grant_condition
(1573).

## Pass 60 (the Discord adapter under a fake Discord, Tab, twins, chaos)

The first pass to run the Discord adapter as a whole: real discord.py with
fake channels, messages and interactions holding Discord's own limits, the
scenario suite typed through it with random clicks, expired buttons, posts
the channel refuses and overlapping messages, a map and a roster board on
every match, each board on screen compared with a fresh render after every
command and click. It is kept as `run_discord.py` (user call): two full runs
of 32,059 commands, about 2,000 clicks and 80,000 board comparisons each
give 0 findings; a fifth of the scenarios on the code before the fixes gives
148 (stale boards, boards of removed matches, crashes).

Fixed (adapter; no scenario can reach it):
  - **Boards stale after another channel's command:** a transfer into a
    board's match, or a system edit, redrew only the boards of the match the
    command ran on. A board of a removed match stayed on screen.
  - **Two boards, one camera:** a map board and a state board in one channel
    share it, and panning one left the other behind until the next command.
  - **A former map board took over:** `!map autoupdate on` a second time left
    the first board's arrows, and a click on it made the new board stop
    updating. The new board replaces the old one now, and a click on a board
    turned off leaves the live one alone.
  - **Channels the bot can't post in:** `!map autoupdate on`, a player's
    queued request and the adapter's own notices (a line with an open quote)
    crashed there. A notice quoting a long pasted line passed 2,000
    characters and failed too.
  - **Cancel on a held command** was never saved: after a restart the command
    was held again.
  - **A "did you mean" pick** ran on whatever match the channel showed by
    then.
    - **An answered private choice** opened a dead menu again.
  - **Double clicks** on a "did you mean" button or on Yes ran the command
    twice (an undo went back twice as far); found once the kept script
    pressed buttons twice.
  - **A click that came too late** (Discord takes no answer after 3 s) used a
    choice menu up, though the console says to click again.
  - **A menu outliving an idle unload** changed a copy of the server that was
    never saved.

Fixed (engine):
  - The GUI's canvas read private `legend` labels under `!as view`.
  - `zone_add_cell`, `zone_remove_cell`, `zone_fill` and `zone_shift` edited
    an aura until its next move undid it; `!ent var_add` / `clear_var`
    refused a corpse their functions reach (1574).
  - `!status apply <unit> <status> duration=4` was refused for want of a
    level (1374).

Checked clean: 96,000 Tab completions over the suite's own lines (no crash,
none slow, no name a view hides); the journal replay differential, all but
the three scenarios that change an owner limit midway; 8,100 command and
formula pairs on equal boards; 6,600 steps of stateful chaos with 1,125
exact undos under the spatial check.

## Pass 61 (disk faults, twins, the forecast against real turns, servers interleaved)

New angles: a data folder whose every write, rename and delete can fail or be
cut short (or the process stops there), then a fresh load compared with
memory; two ways of writing the same thing played side by side; the turn
forecast against the turns that follow; servers interleaved in one process;
scenarios mixed with each other's commands and with mutated numbers.

Fixed (storage; 1575):
  - **A journal entry cut short** joined the next entry's line, so the next
    start dropped every entry after it.
  - **A delete the disk refused** was forgotten: a removed match, or a
    dropped journal segment, came back at the next start.
  - **A save that failed halfway** left files the next save took for
    unchanged, so the disk kept the older text.
  - **Replacing or renaming a template** moved the old file away before the
    new one was in place; a stop between lost both names.
  - **A save refused by the storage limit** that had removed a match dropped
    that match's journal.
  - **A match under a used id** (`!match rerun`; removed and made again in
    one command) kept the old match's journal segments and undo files, and
    `!undo turn` could restore the deleted match's board.
  - A crash reply named the host's file path.

Fixed (turns; 1576-1578):
  - `!turn next` in team mode could rest on a stunned side while another side
    could act: a side met at a round's end and again at the next one's start
    counted as every side having passed. A lone stunned side stopped each
    round where unit mode runs its timer down.
  - `!turn set <id>` before the first turn gave the turn to another unit when
    the round's start re-sorted the order or a status held <id>.
  - `!turn set` and ATB ran turn_start ticks before the on_turn_start
    passives, the other way round from `!turn next`.
  - A skipped side's units didn't count the turn as begun (own_turns); under
    `deferred`, sides `!turn set` jumped over acted before the sides ahead.
  - The forecast ignored turn_forecast_skips for sides and groups, a group's
    split by team and a random_stable reshuffle of the side order.
  - "Turn skipped" lines, the forecast and `!turn why` named a status to a
    view it is hidden from.

Fixed (other):
  - `entities_on_los` / `entities_in_line_until` with a huge `width=` judged a
    sight line per strip cell outside sight_check_limit (2.2 s on 150x150);
    a strip was charged for its bounding box, so a diagonal one was refused
    early (1579).
  - An aura held by a status instance alone was laid only when another
    status or definition had one (1580).
  - The unit flags' listener was found by equality, so two empty sets were
    one.
  - `!help part` and `!help emit` named commands and a rule that don't exist.

Checked clean: about 380 stops at a random file operation; 6,000 random
strips against the old cells; every scenario with mutated numbers (no crash,
no command over a second); 17,000 mixed commands on 730 boards; 1,020
scenarios played three servers at a time; status fields in a definition, a
level entry and an instance; zone fields and definition fields; one passive
in five places; 3,193 commands named in texts; the sandbox around zone
targets and the engine's proxies. After the fixes a failing disk leaves two
things: the command that met the fault says so, and a server at its storage
limit can end a few percent over it after two faults in a row.

The disk harness is kept as `run_disk.py` (user call), rebuilt on the whole
suite: every scenario's own commands meet the faults, with storage-heavy ones
mixed in. A full run is about 37,000 commands, 1,100 refusals and 1,300 stops
in a minute; a fifth of it gives 681 findings on the code before this pass and
69 on the code before the fixes below. Seeds 4-8 are clean after them.

Fixed while rebuilding it (1581-1582):
  - **An undo step applied twice:** pruning a step merges its changes into the
    next one's file, which then builds on an earlier step. A stop before the
    index followed left the index naming the old base, and an undo restored a
    board with a change in it twice.
  - **A new server locked:** its first save wrote the match before
    systems.json, and a stop between made the next start lock the server. A
    server that had lost the race once never wrote systems.json again, since
    a load took every file for written.
  - **A channel without its match:** workspace.json went out before the match
    it names.
  - **`!match rerun` with a trash that refuses** crashed after replacing the
    match and left the new journal on the old board. It is refused now, as
    `!match remove` is, and changes nothing.
  - Half-written files in the trash and beside the server folders stayed for
    good; those the disk wouldn't delete went uncounted until a restart.
  - **The journal behind the match:** after a crash in a batch that had
    approved a request (a replay stopped matching), after `!match restore`,
    and after a command that moved only the aura redraw's cursor. Found by
    comparing the two after every command of the suite; no command leaves
    them apart now.

## Pass 62 (boards turned round, oracles from the docs, odd names, no-op commands between every two)

New angles, each a way to know the right answer without the engine: a board
and its turned or mirrored twin (about 80,000 spatial questions and 13,000
moves, body parts, seats, auras, zones and prefab stamps included); modifier
folds, resistance folds and damage packets written again from the rule texts;
one shape text through every command that takes shapes; the suite with every
unit's name made odd, with a second map in each match, on a board with 800
more units, under two hash seeds, and with a save and load (or a restore, or a
rename there and back) between every two commands; one match for 6,500
commands, watching what grows.

Fixed:
  - **A two-line message leaked to views that can't see its unit** (1585):
    the reply filter reads line by line and only the first line carried the
    tag, so the second line of a death, damage or status format, or of
    say_to(), showed everywhere. A marker with a break inside (a name typed
    over two lines, a `{breakdown}` section) printed itself, unit id
    included, or showed what only hosts read.
  - **Zones came back in name order** (1586) from every saved form: an undo,
    a formula taken back, a restart, a clone, a prefab. Of two zones on one
    draw layer the one made later draws on top, so the board changed its
    look.
  - **Pulls steered by the anchor** (1583): a 3x3 body pulled from straight
    ahead of its middle drifted sideways, and went on after its body covered
    the point. cell_behind rounded an even-sized origin's middle down.
  - **Regions on thin bodies** (1584): a region no cell lay on fell back to
    the top-left cell, the bow at one facing and the stern at another. Riders
    sharing a seat swapped sides when the vehicle turned round.
  - **Sight checks of a line from a void or off-map cell** (1587) traced the
    line between the cells left and could pass beside a wall; a void stopping
    a `los=move` line inside its list stopped nothing. `!reveal_fog` refused
    `los` after a cone's half angle or a line.

Checked clean: the damage pipeline (3,675 packets), resistance (4,045 folds)
and modifiers (6,852) against their oracles; the second map (every difference
a map's name or a formula asking which map); hash seeds; the soak (only the
journal, the round saves and the board's own things grow, each to its limit);
the crowded board: what takes over a second there reads a formula per unit or
per tile (2-3 ms each: visibility conditions, `each` watchers, `where:`),
the namespace cost already listed under "Large match state"; the journal
replays (the three known owner-limit cases, and 1575's damaged journal). Not
restored by a save and load, by design: approval requests, a reaction
window's age.

Asked, and built as the user chose (1588-1590): parts sitting on a body turn
with it. A glued or region part kept the facing it had spawned with, so a hit
from ahead of a dragon was a hit to the back of its head. The rule
parts_turn_with_body and a part's `__turns_with_body` var decide it; a form's
parts keep their facing relative to the form's unit on every road a body
takes. Bearings on a glued part measure the body it sits on (they measured
its 1x1 mirror on the anchor cell). Checked against a small model of the
rules: 701 random pairs of bodies with nested parts, about 17,500 turns,
walks, pushes, group turns, overrides, undos and clones, 0 differences.

## Pass 63 (hooks that interfere, code no scenario runs, commands from the usage grammar)

Three new ways of looking. A rich board where every command that moves, seats,
copies, kills or reshapes something meets every hook it fires with a body that
interferes (kill, remove, teleport, mount, attach, transform, transfer, resize,
delete the map), and the links, seats, cells, auras, turn order, guards and
saved form are checked after each (about 60,000 cases, a dozen rule sets). The lines
of code the suite never enters, read and driven with commands. Random commands
derived from the usage strings, with a refused one required to change nothing
and an undo required to give back the state before (150,000 commands).

Fixed:
  - **Moves whose hooks decide them** (1592): a walk, a teleport, a swap, a
    group move and a move to another map went on after an exit or stop hook had
    seated, moved, attached or killed the mover (a rider walked off its seat, a
    2x2 body entering two portal cells jumped twice, two bodies ended on one
    cell, a corpse's zone exit crashed the move). An exit hook that moved its
    unit set itself off 16 times.
  - **Mounts** (1593-1594, 1596): a hidden rider could be put down on a taken
    cell; seat mates kept their places when one left; a boarding hook that
    threw the rider off or removed the vehicle left a link, which a later unit
    under the id took over, as it did the riders kept on a removed wreck.
  - **Copies** (1595): parts were made for a body its own arrival hook had
    removed or moved, segments followed an id that never came; replies said
    "Added" and "Cloned" for units already gone.
  - **ATB** (1597): a unit its own bar's hook removed crashed `!turn next`.
  - **Freezes** (1598): a hook setting itself off twice doubled at every
    nesting level and never ended, for every server: var, status, event,
    template and damage hooks, damage steps (which had no depth limit) and
    death effects. The rule hook_chain_limit counts a chain's hooks. Raising
    the garbage collector's threshold took two thirds off a nested chain.
    `kill(self)` in the kill effects ran to Python's limit.
  - **Refusals that had changed something** (1600): a transform with a stash
    path that can't hold the old form, the riders an eject put down before
    the form was checked, a rename with a bad `templates=`, a group add with
    one unknown unit, a level entry, a zone made by a refused write.
  - **Crashes** (1601): clearing a zone's colour, a tag or schema named twice
    in a removal, an empty hp amount (`"" in "+-"` is true); a match could be
    made 0 or -3 cells wide.
  - A status's record of what its zone grants changed without the unit's saved
    copy following (1602, found by FCS_SPATIAL_CHECK); a replace stamp cut a
    hole into auras (1599); Tab never listed saved files; a command in quotes
    in a batch was "No closing quotation"; the step_ helpers had no help.
  - Functions nothing called any more are gone.

Checked clean: formulas no scenario had called (25 of them), the disk and
Discord runs, the journal replays of the new scenarios. Left as known: a
`!func` or an action calling itself twice (§8 "Per-server CPU work budget").

## Pass 64 (servers, reruns, options nobody checked, forms and rules nobody had used)

A long pass. New ways of looking: two worlds that differ only in what a view
can't see (every reply must read the same); random play and random server work
(several matches, systems, libraries, wipes, saves) with the disk, the links
and a journal replay checked after each; every scenario's match rerun and
replayed under another id; the GUI driven by random clicks and keys; lists of
what no scenario had touched (144 of 458 gamerules, 26 of 474 formula
functions, 246 command forms), each then typed by hand and read; every command
form once more with an unknown option.

Fixed:
  - **Options** (1618): ~200 command forms dropped a `key=value` word they
    don't take (`!tile def new grass glyph=,` made an empty template). The
    stray-word check refuses it, naming a near one.
  - **Formulas in default vars** (1620): the formula index, lint, renames and
    the formula-text hiding didn't read the default vars rules, the look rules
    or a stack group's pick; a system's status rename compared Rule objects
    with dicts and never reached its default vars;
    segment_split_head_template couldn't be set by any command.
  - **Reruns and replays** (1609-1612, 1617, 1621): a rerun ran whole journaled
    batches on the live server (a match under the old name deleted, templates
    overwritten) and lost manual saves, held commands, the pause and the
    queue; dice drawn by a system edit's settling, a batch switching matches,
    `as=<id>` and a match brought back under edited systems each left a
    replay out of step.
  - **Wipes** (1616): the undo of a matches-only wipe brought back matches
    without their system, which locked the server at its next start.
  - **Action hooks** (1613): their lines and errors were dropped, and actions
    they start didn't count toward action_recursion_limit.
  - **Silent removal, body vars** (1603, 1606), what a view can't see named in
    map edit and undo replies (1605), strict batches that stop after a
    server-wide line (1604), stray words behind an alternation and Tab after a
    full form (1608), keyword names the help shows (1607), `!dry` of a
    template give (1615), Python's stack limit ending a hook chain at 58 of 64
    levels (1614).
  - part_indestructible_default made whole units immortal; emit() counted
    lines as handlers (1619). `!status team_label` took one word; `-` was
    compiled as a formula by some fields it should clear (1622).

Checked clean: 938 systems exported with everything and imported into an empty
server; 567 server-wide edits undone; the GUI (2,600 events); the CLI on 520
scenarios' commands. Known replay limits: owner limits changed since the
recording, a journal damaged on disk.

## Pass 65 (home-made systems played by hand, chat text as typed, what a rollback leaves behind)

An overnight pass. Four small game systems built and played by hand (a D&D-like
one, an XCOM-like one with team turns, a card game, a zombie horde with
vehicles); the documented example of every formula function typed and compared
with its promise (~390 functions); every formula quoted in the docs, the help
and the rules compiled; the suite on a child system, with chat's two-character
`\n`, with capitalised subcommands; server work with the clock jumping hours;
and every scenario command under `!dry` and in a failing strict batch, looking
at what stays changed outside the match.

Fixed:
  - **Bodies typed in chat** (1624-1625): the harness turned `\n` into line
    breaks before the commands saw them. As typed on Discord, a held watcher, a
    wreck's formula and on_spawn code failed with a syntax error, and a `\n`
    inside a text (`say('a\nb')`) broke it.
  - **Formulas that can't run** (1624) are named when stored in an action, saved
    in a template or arriving with a unit; Python the formulas lack gets a hint
    naming what to write.
  - **Child systems** (1625): a parent's library delete didn't count, and a
    rename didn't rewrite, the formulas the inheriting systems add.
  - **Lost work** (1627-1628): `!dry` or a failed strict batch around `!match
    restore` / `!match rerun undo` deleted the only copy; a request approved
    by an undone line of a strict batch was gone.
  - **Friction** (1623, 1626): `!turn roll` with an empty order, `13.0` from
    apply_mods() in a dice text, non-breaking spaces and long dashes from a
    phone, `!Match New`, wrong-argument errors that didn't show the call form.
  - **Reactions** (1629, 1631): two redirects that met ended the attack as
    cancelled; a redirect onto a unit already in the area hit it twice at full
    strength; an attack queued on a unit dead by its turn opened a window
    nobody could answer; an after half read the whole attack where its own
    before half had changed the unit's share.
  - **Rounding** (1630): `100 * 0.57` took 56 hp.
  - **Pools a schema refuses** (1630): the hp was written, the second pool
    refused, and the unit stood at 0 hp. Clamps now run before the schema.
  - **A stop during a system rename** (run_disk.py 775 --seed 652): or during
    its undo left a match naming a system the file no longer held, and the
    server locked at the next start.
  - **A wipe the disk refuses partway** (run_disk.py, 1616): the matches were
    in the trash while the bot went on as if they were in place, their undo
    history unreadable.
  - **Smaller** (1631): `!assert` without quotes checked only its first word
    and passed; say_format on a corpse or a cell; actions of a container
    inside a seat; `fits_at` with the unit's own part on the cell.

Checked clean: run_discord.py on 1,005 scenarios, run_disk.py on 1,417, 172,000
random commands over several matches, 38,900 with time jumps, 2,200 commands
under `!dry` and as many in failing strict batches; 43,000 answers of
predicates against the act itself (one mismatch, `fits_at`); 4,000 positions
and 230 hp values named in replies against the board; main's 1545 scenarios on
main's build and this one, state and reply after each command (every
difference a fix); the data folders main's build saved, loaded and replayed
here.

## Pass 66 (the answers to thirteen questions, random commands kept in the repo)

The questions passes 63-65 had saved up, answered by the user in one go and
built: 12 of 13; riders kept on a wreck followed as a gamerule (below).

  - **Glued parts** (1632): every read of where one stands uses its body.
  - **Boarding and getting off** (1633) fire the ground's hooks, move_kind
    `mount` / `dismount`.
  - **A deleted seat** (1634) puts its rider down beside the vehicle.
  - **`status_apply()`** (1635) returns whether the status landed.
  - **Limits** (1636): a `!func` call counts toward formula_loop_limit; one
    action starts at most action_chain_limit others; a blast that reaches no
    part of its target deals 0.
  - **Destroyed parts** (1637) don't act (destroyed_parts_act).
  - **Typing** (1638-1640): JSON values, code blocks and cells as the bot
    prints them.

The generator of random commands from the usage strings is kept as
`run_commands.py` (user call). Its first runs found two refusals that had
changed something (1641): `!zone place ... owner=<nobody>` left the zone
behind, and a refused spawn had already forgotten the own-turn record, the
zones and the `me` of the id's earlier holder. Writing the scenarios found a
bare `parent` in a formula answering "name 'parent' is not defined" (1637).

### Riders kept on a wreck (mount_on_wreck, 1642-1646)

The thirteenth question as a gamerule (user call: seated by default, free as
the other setting). A kept rider used to be an ordinary unit still linked to
the corpse: it could walk away and be pulled back by a revive, and a dragged
wreck left it behind. A fuzzer of riders, vehicles, wrecks and maps (40,000
commands; after each, every rider on its seat's cell or its wreck's, auras
fresh, nothing off the map, links alive; it reports a stubbed-out drag at
once) found, beside the rule:
  - a vehicle dying in the middle of its move left its kept riders on the
    cells it came from (1645);
  - an aura cut by a void cell kept the hole after the void was removed
    (1646), older than the rule;
  - a visible seat of a 2x2 vehicle inside a smaller one at the map's edge
    put its rider off the map (1646), older too.
A move made by an ejected rider's on_mount_vehicle_death hook was undone by
the ejection; it now holds (1644). 180 random boards drew the same riders in
text and images.

## Pass 67 (a short pass over the data and template bundle and what it touches)

Hand probes of #656 / #673 / #676 with exports, renames, undo, corpses,
transfers, clamps, schemas, private partials and descriptions, and the kept
checkers on new seeds (`run_commands.py` 380 boards, 43,000 commands;
`run_disk.py` 650 scenarios; `run_discord.py` 185): the bundle itself held.
Found beside it:

  - **Prefabs lost their system** (1662): a prefab stamps only on the system
    it was saved under, by name, and `!system rename` left that name behind,
    so every prefab of the system refused to stamp (and a later system of the
    old name would have taken them). They follow a rename and its undo; a
    system imported `as=` another name brings its prefabs with it.
  - **`!prefab show`** said it had brought definitions "to this match": the
    throwaway one it draws on (1662).
  - **Watching a pattern** (1663): `target=equipped.*` on a passive and
    `equipped.*.damage` on a clamp were stored and never matched. Refused,
    naming what to write.
  - **Stored units in descriptions** (1663): a transformed unit's `!ent info`
    printed its whole original form to players.
  - **Lists from `$()`** (1664): `$(team_members('red'))` was stored as the
    text `['ana']` since typed JSON is read as data (1638), while a list of
    numbers was stored as a list.
  - **`!template rename` / `!prefab rename`** (1664) said nothing of the
    actions and macros naming the old one, though the formula index's design
    (§8) lists them among the renames that report.
  - **A partial's paths** (1664): `!template show <partial> data.x` and its own
    fields weren't reachable, and `set ... data.x` added a var named `data`
    in silence.
  - **`!template take`** named a layer the caller may not read in its refusal.
  - **A stop in the middle of `!server wipe all`** lost the role capabilities,
    which outlive a wipe (`run_disk.py 1026 --seed 91`).

## Pass 68 (what a formula field can read, what a refusal says, typed games)

Three matrices, then games typed by hand (a dungeon, a tank platoon, a
tower defense, a race, a zombie horde, a card game, Pathfinder-like
rounds) with every reply read; every formula field that takes names
(~50 places) tried with every name its neighbours read; every `*_format`
rule filled with each placeholder its description documents; each
`!system <library>` edit against the match command of the same words; ~250
command forms and 26 formula functions no scenario types; a coverage run
of the suite over the code of passes 66-67, its unreached parts driven by
hand; `run_commands.py` 200 boards.

  - **An action's expressions read less than its body** (1665-1666):
    `source` was unknown to `target_condition`, `affects` and `cooldown`
    (a weapon's range had to be written twice), `source_zone` to a zone
    action's condition, `actor` and `action_path` to the body. One pair of
    helpers binds them everywhere; messages and say_format fill
    `{source.<path>}`.
  - **Effects and looks** (1668): a sprite effect's condition couldn't read
    `data`, which a look's can; a look's quick test said 1.0 isn't 1, where
    the formula says it is; corpse_visibility_condition had no `corpse_id`.
  - **Raw placeholders** (1667): a corpse's team line under a charm printed
    `<?team_status?>`, a permanent status's `{duration}` `<?duration?>`.
  - **Options that did nothing** (1669): `target=` / `scope=` on a passive
    whose hooks have no path. `!zone set z glyph /` stores plain data; the
    reply says so.
  - **Refusals** (1669): "Function 'x' is not allowed" for one that doesn't
    exist, `!tile def wall` answered with the whole usage, "expected integer
    x and y" without the form, an action one step out of a zone's reach
    called missing, `entity[X]` "must be followed by .path".
  - **A new status said "the status_tick_formula rule ticks it"** under
    rules where nothing did (1669).
  - **Event log** (1670): four kinds that can be switched on had no format
    and printed raw data; the rule's help didn't name them.
  - **Reads** (1671): `!table show` and `!passive hooks` waited for approval
    though `!table list` prints as much; a pause held `!damage step list`,
    `!macro step <m> status`, `!status resist` and `!match templates`.
  - **A wreck's rider moved without a word** when its seat was deleted
    (1672).
  - **A status's or zone's action formula that can't run** was stored without
    the warning a unit's gets (1666).

## Pass 69 (hand play of dotted data, actions, macros; scenarios 1673-1682)

- What ran: the regression in both modes and under the spatial and binding
  checks; main's build against the branch over every scenario (state equal,
  replies differing where passes 67-68 meant them to); replies against the
  board; run_commands, run_discord and run_disk on new seeds, all clean. The
  bugs came from typing small systems by hand and reading each reply.
- Found and fixed:
  - **Dotted names stopped at the first level** (1673): `source.stats.range`,
    `this_action.cfg.n -= 1`, `args.a.b` were refused, and a reaction's
    `incoming.damage_taken.hp = 0` was accepted and lost (1676).
  - **Data handed on whole** (1682): `keys(args)`, `len(source)`,
    `use_action(..., args=args)` were refused as "got ArgsProxy", `say(args)`
    printed a Python object. One base class (`DataProxy`) and one wrapper
    answer for every such name.
  - **A cell target wasn't a cell** (1675): `target in cells_in_burst(...)`
    was always false, a list of targets failed in the cell functions,
    `entity_distance` took no cell.
  - **Nested writes dropped their siblings** (1674) on a status whose level
    entry held the dict, a zone's or status's action data, a ground tile.
  - **A refused `affects` kept what the prepare had spent** (1676).
  - **A private choice's options** stood in its refusal, the failure hook and
    the log (1677).
  - **`!var rename`** (1678) rewrote the paths of a team, zone or map named by
    an expression, and passed over named selectors and macro `if` lines.
  - **Stored without a word** (1679-1680): a macro line that can't run, `self`
    in a hook that runs for no unit.
  - **`a; b`** (1679): a `;` ending a word was part of the word in a batch, a
    sweep and a one-line macro.
  - **Typed action arguments** (1682): JSON stayed text, `nan` became a
    number no comparison answers.
  - **Under team turns the history named nobody** (1681).
  - A stored formula calling another through `source` in a condition failed;
    a condition and a reaction's condition couldn't read `target.x`;
    `tile_keys` left out the ground's; refusals of coordinates name the
    word that isn't a number; unknown roots (`!move`, `!attack`) name the
    command that does it.

## Pass 70 (games played by hand, and what the suite never uses; scenarios 1683-1691)

- What ran: fifteen small games typed from scratch and read reply by reply
  (a squad shooter, a heist, a necromancer, football, a shop, an ATB race,
  chess, an investigation, ships with decks, an auto-battle under
  `!simulate`, overwatch reactions, a tower defence, mechs with limbs and a
  pilot, a siege, a card duel); every gamerule, formula function, command
  form and option no scenario names (90, 26, 20 and about 60 of them; listed
  by a script over the registries and test_sequences.txt) used once by hand;
  the regression in both modes and under the spatial and binding checks;
  replies against the board, forecasts against acts, run_commands,
  run_discord and run_disk on new seeds; main's build against this one over
  main's 1,661 scenarios (four commands left another state, each a fix meant;
  584 undid one command too many since, and was corrected).
- Found and fixed:
  - **A refused action was an undo step** (1684): its event-log line counted
    as a change, so `!undo command 1` took back the refusal (and the turns
    since), and a one-use access override was spent on it.
  - **An expired zone's status outlived it** (1685) to the end of the
    command: the next round's ticks ran on it, and the turn's autosave held
    it, so `!undo turn 1` said it undid a turn and nothing changed.
  - **A transform gave a teamless unit the form's team** (1686), and a unit
    outside the turn order the form's initiative; a revert left both.
  - **The default ground was missing from `tiles_with_tag` and
    `tile_template_of`** (1687), which `tile_has_tag` and `tile_get` read.
  - **say() printed raw ids** (1688) for a limb whose body died and for a unit
    the same formula removed.
  - **Refusals that couldn't name the unit** (1683): an action's own messages
    printed nothing for `{self.<var>}` / `{target.<var>}`, and seven of the
    engine's refusal formats took ids only. `action_choice_limit` didn't
    count answers typed up front, which is how every menu pick arrives.
  - **Mistakes found late or worded badly** (1690): a default var's broken
    formula, an action calling a missing function; `can_see(self, target)`,
    an empty id, an argument of the wrong kind; `incoming.cancelled = true`.
  - **Copies and lists** (1689): a copied status, zone definition or tile
    template whose formulas act on the first one says so; a status's passive
    list hid its condition, joiner and group-turn settings; a rename's
    "left as written" lines showed the text before the rename.
  - **`!part add|segment ... x=1` refused and left the part** (1691).
    run_commands had typed `[key=value ...]` as the literal `key=`, so it
    never tried a name the engine reserves; it draws from `FREE_KEYS` now
    (9 findings on the old code, none on the new).
  - Smaller: `!undo round 1` asked to confirm an undo that then changed
    nothing; "No one is left to take a turn." came before what emptied the
    order; `!turn why` printed 24.999999999999986; `!find var:hp>5` matched
    nothing; `!map list` didn't say a map waits in a wreck; `!simulate`
    tallied an empty text as nothing; `!status max_level` / `max_duration` /
    `blocked_by`, the names `!status info` shows, weren't commands.
- Read and left: the settings of the 90 rules did what their descriptions
  say; a kept var spent while transformed comes back on a revert
  (documented; asked).

## After pass 70: six questions answered (scenarios 1692-1698)

- Built (user: "Build all six"): what a hook says under its own fired line
  (1697), `formulas=yes` on template and prefab renames (1696),
  `!ent hp <part> 0` destroying the part (1693), riders turning with their
  mount (1694), a line for each unit put down (1695), kept vars used up
  while transformed staying gone (1692).
- The order change was checked against the build before it over all 1,691
  scenarios: each reply's lines compared as a multiset (none lost) and the
  182 replies in another order read in samples. Taking a hook's lines out of
  the command's sink alone made it worse at first: death and packet lines
  stayed in the sink, so a chain of barrels printed its deaths before its
  hits. They went into the returned log as well.
- Found on the way: `!search ... replace= server confirm` with a system in
  its scope left another match's rewritten formulas out of that match's
  journal (its replay diverged at the `systems` entry, 1698); every entry of a
  replay or rerun shared one "said once per command" set, so a unit removed
  by an earlier entry still counted as removed by this command (1688's
  replay); a var kept through a transform wasn't recorded in a partial's
  marker, so a template saved afterwards lost it.
- Known: a rider that turned to attack keeps that offset from its mount
  until it is turned again, as a turret does.

## Pass 71 (typed text, keyword arguments, and one odd value through every route; scenarios 1699-1705)

- Ran: every scenario again with its formula arguments by keyword (each
  documented name, then every parameter), with each plain argument written
  as `$('...')`, with the native condition shortcuts off, and with typed
  cells in three spellings (4,472 cells); about 32,000 random formula
  programs and the pure functions against Python; every read command and
  read-only function after a quarter of the scenarios (160,000 reads); 70
  examples of the help texts typed; games played by hand (monster taming, a
  village with hidden roles, a space station of nested maps); a table of
  odd values written to a unit, a status, a zone and a tile through every
  route that stores them; the two-worlds view detector over display names
  (4,142 command pairs); run_commands, run_disk and run_discord on new
  seeds; the replay differential; the regression in its three modes.
- Found and fixed:
  - **Apostrophes and quotes in typed text** (1699): `!say don't wake it`
    was refused for an unclosed quote, a macro body and a sentence lost
    their quotes, `!passive add ogre roar on_turn_start say('GRR')` stored
    `say(GRR)`. `!func def coin "chance(50)"` was refused for a missing
    parameter list, `!status def list` defined a status named `list`.
  - **A cell given by keyword lost its map** (1703):
    `zone_add_cell(name='spill', x=[2, 2, 'deck'])` put the cell on the
    zone's own map, and `occupies(eid=, x=[..., 'deck'])` answered True for
    a unit on another one.
  - **Routes that skipped the checks of `!ent set_var`** (1704): `!ent add
    key=`, default vars, template edits, spawn overrides, corpse writes and
    a transform's size number took a two-character glyph, a text in a
    schema's number and the derived size vars.
  - **Tile placement** (1702): `cfg.heat=9` stored a key of that name beside
    the template's `cfg`, a placement took reserved keys and unknown
    facings, and a refused `!tile place_random` had drawn its dice.
  - **Values the engine ignores without a word** (1705): `expires_in` as a
    text, an `expires_into` nothing answers to, an unknown tile hook, a
    broken condition written by a formula, a zone's own fields written as
    data; a footprint side of 0.
  - **`$()` in the group forms** (1700): `!ent group add band $('ogre')`
    looked for a unit of that text; `metric=`, `N=`, `n=`, `name=` were
    refused on commands with several forms.
  - **Refusals that point on** (1701): a missing unit offers the one shown
    under the typed name or in other capitals, in every command (59 handlers
    refused by themselves and skipped the offer) and inside `near:`; about
    70 pointers for words people try first (`!attack`, `!wall`, `!zone
    wall`, `!ent team`); a channel without a match names the ids.
- Saved for later: whether `!eval` takes a formula with spaces typed without
  quotes.

## Pass 72 (what people type first; scenarios 1706-1713)

- Ran: games played by hand (a museum heist with vision cones, a farm with
  crops that grow through `expires_into`, a football match in team turns, a
  race under ATB, a segmented boss, a battle of 19 units under side_auto_end,
  a market, a convoy with riders and a carried map), every reply read; 243
  function names, 75 formulas, 60 gamerule names, 80 command lines and the
  creating words of every command typed as a newcomer would, the answers
  read; the suite's replies compared with the build before (every changed
  line read); run_commands, run_disk and run_discord on new seeds; the replay
  differential; the regression in its three modes; the new notes from a
  player's fogged view.
- Found and fixed:
  - **`item_consume` deleted a stack held as a plain number** (1710):
    `inv.seeds = 5` was gone after sowing one, since the helper looked for an
    `amount` inside it.
  - **Predicates typed with spaces, commas or `and`** (1711): `team=red,
    hp>5` looked for the team `red,` and `"team=red hp>5"` for the team `red
    hp>5`, both answering "No entities match"; `hp > 5` was refused.
  - **A macro body in quotes over several lines** (1706) was cut into broken
    lines; `!say a 6" nail` waited for a closing quote in the GUI, the CLI
    and on Discord.
  - **`\n` in a sentence** (1707) was posted as two characters by `!say`,
    `!log add`, `!remind` and the reasons.
  - **Answers that led nowhere** (1708, 1709, 1712, 1713): an unknown
    function was answered by spelling alone (`apply_status` -> `apply_mods`,
    `map_tags`), `fog` by one of its eight rules, `dice` by the list of all
    400; a missing var didn't say on which unit, which a loop over the board
    left open; `choose` and `fail` had no help entry; `1d20+5 vs 15` was
    advised to add a `+`.
- Saved for the user: `!eval` and other formula slots typed without quotes,
  sentences over several Discord lines, `!tile def glyph`, the draw layer of
  a map's default ground, one word for creating, ids sorted as numbers.

## Pass 73 (what the texts promise, what the suite never enters, the window and the prompt; scenarios 1720-1740)

- Ran: gui.py's window under Xvfb and cli.py in a pty, every scenario typed
  into the first; three known games ported from memory; every gamerule's
  description read as a promise and played; every
  command, rule and function name inside the help texts checked against the
  code; the suite's line coverage taken with `sys.monitoring` (Python 3.13)
  and the uncovered branches of formula.py, vtt_commands.py, logic.py,
  action.py, reactions.py, damage.py and prefab.py read, most of them played by
  hand; every scenario command again with its options moved in front of the
  first needed word; every formula function on a match with two maps; the
  suite under Python 3.13; run_commands, run_disk and run_discord on new
  seeds; the replay differential; the regression in its three modes.
- Found and fixed:
  - **A rider's own action ran as its vehicle's** (1731) when both stood at the
    same path (`actions.dodge`): the runner kept the vehicle's actions by path.
    Reactions were mixed up the same way, and the menu printed one path twice.
  - **Options before the words a command needs** (1722): `!gclamp add max=100
    mana` made a clamp on a var called `max=100`, `!table def x=1 a` a table
    named `x=1`; most others were refused as "Unexpected".
  - **`private_vars ["a.b"]`** (1723) was stored as typed and hid nothing; the
    description printed a held passive's formula to players; a corpse showed
    players the tags its private containers grant.
  - **create_zone, zone_add_cell and zone_fill** (1725) asked for `map=` on a
    match with several maps and refused it, in a tile's own hook too.
  - **A formula typed as `1` or `true`** (1730) was stored as a number or a
    yes / no: `actions.wait.body 1` was no action. `reacts_to true` was never
    offered. `status_immune.burn true` and a `passives` entry at the top of a
    unit's vars did nothing and said nothing.
  - **`!status transfer`** (1728) said "did not stick" without a reason, and
    "Transferred" when the destination held the status already and refused
    this one.
  - **`!simulate ... tally=`** (1729) refused the whole simulation when one run
    killed the unit it reads; a chance of one in 46656 printed as 0.00%.
  - **Boarding the seat a unit sits in** (1724) ran on_mounted again.
  - **Forms people type** (1720, 1721, 1724, 1727, 1732-1734): `!func def
    dbl(x) x * 2`, `where:` without quotes, `mana = 5`, `!again a=b b=a`,
    `!history diff <save>` against the board as it stands, `use_action(self,
    'axe.actions.hit')`, `!alias def` without quotes, `!map raycast` between
    units, `!schedule add round 1`, `!help rule fog los`.
  - **A dead unit's id** (1726) was answered "not found"; the refusal says
    where the corpse lies when the view sees it.
  - **`get(incoming, 'hit', False)`** (1735) failed in every reaction condition
    that used it, so the reaction was never offered; `args['n']` failed too,
    and `say('{self} hits {target}')` refused a name the action binds.
  - **`match.cards[card].cost`** (1736) was refused, in an action with a hint
    that `args` is known in an action's own programs only.
  - **Spell slots kept as `slots.lvl1 = 2`** (1737) made the caster a mount.
  - **A mistyped team** (1739) in `!match bind pov=` showed an empty board;
    a bind without `pov=` kept the old view without naming it.
  - **The CLI and the GUI**: `1` typed for a choice between 2 and 1 took the 2;
    Tab in the middle of a quoted formula closed the quote (CLI), and put a
    space after `floor(`. The window drew every scenario without an error.
  - "Entity id argument must be a string, got int" names the function and what
    to use for a cell (1738); a bare `!undo` says when it takes a turn back
    (1740).
  - Some thirty rule descriptions and function docstrings that no longer
    matched the code.
- Asked, answered and built (1741-1748): a unit alone in a group extra turn
  takes a plain one; cell_behind reads a unit as its whole body; `!turn next`
  is an undo step of its own; `entity[u].bag[1].n = 5` and `xs[0] += 1` write;
  `!defvar add` reaches the units in play (default_vars_existing_units).
  - Found while building the undo step: the turn autosave a command made
    outlived the command's undo, so `!turn set b`, `!undo command 1`, `!undo
    turn 1` went forward to b's turn (1744). A command that crashed after
    passing a turn left the same behind.

## Pass 74 (what the next command does, pairs, games played by hand; scenarios 1749-1758)

- Ran: mypy and ruff over every module; after each command of the suite, and of run_commands' random boards, a forked child that either runs
  a command changing nothing (everything else must stay) or undoes the
  command (the state before; later undos never go forward); four games ported
  from memory (a Wesnoth-like skirmish, a Blood Bowl-like match, a dungeon
  crawl, artillery against destructible walls), a session with players in a fogged channel and a
  host in another, reactions under team turns with undos, prefabs turned and
  stamped twice, reruns; about 120 formulas as a newcomer types them, their
  answers read; run_commands, run_disk and run_discord on new seeds; the
  journal in step after every command of the suite; the replay differential;
  the regression in its modes.
- Static analysis found only variable names used twice. The no-op check found
  nothing (3,378 commands on random boards and a quarter of the suite's).
- Found and fixed:
  - **`!tile def data wood defense=60 cost=2`** (1750) stored the text
    `cost=2` under a key called `defense=60`; so did every command taking a
    path and a value (`!tile set`, `!zone set`, `!team set`, `!match var set`,
    ...). Pairs write each value, all or nothing.
  - **A failed strict batch left the command it had approved in the match's
    journal** (1758): a replay ran it, and again when it was approved for
    real. Found by run_disk as a journal out of step.
  - **An approved bare `!undo`** (1754) asked its question to nobody and used
    the request up; an approved `!undo command 1` took back whatever ran
    since it was asked.
  - **`!match bind`** (1749) was an undo step though an undo keeps bindings,
    so `!undo` claimed to have undone something; `!list` handing out a due
    secret reminder was one too.
  - **A macro or a batch typed over the lines of a message** (1751) lost its
    body.
  - **`reacts_to: any`** (1757) was read as a tag called `any`: the reaction
    was never offered.
  - An action on cooldown looked usable in `!action list` (1752).
  - A formula that reads its target after killing it said only "not found"
    (1753); `x is None` was refused; `random.choice(...)` and `for` / `if`
    written on one line got no hint.
  - Refused as typed, accepted now: `!ent clone orc`, `!ent pull gob hero`,
    `!ent revert orc` (1756), `!status apply orc burn level 2 duration 3`
    (1757).
  - `!whoami` told a player nothing of the commands a host had opened or
    closed to them (1755).

## Pass 75 (the last build against this one, help examples, seven more games; scenarios 1759-1765)

- Ran: main's last build and this branch over every scenario, each differing
  reply read (35, all meant by pass 74); 3,000 data writes typed as `path
  value`, `path=value` and `path = value`, the stored data compared; every
  example command in the help texts, rules and docs typed on a crowded board
  (626); seven games written from memory and played as a GM types them (an
  XCOM-like squad, a creature battler with a type chart and a bench, a tower
  defense driven by a macro, a mech game with heat and structure, a card-driven
  dungeon, a Fire Emblem-like duel, a Pathfinder-like fight); the kept
  harnesses on new seeds.
- Found and fixed:
  - **`say('{self} reaches level {entity[self].lvl}!')`** (1762) was stored
    without a word and failed the day a unit reached a level. A formula
    stands in the braces of a text now, in the open for every check: the
    `$()` test refuses `{kill(boss)}`, a rename rewrites `{entity[u].gold}`.
    Three of the seven games had written it.
  - **`!macro set go` with its lines typed with their `!`** (1760) ran the
    lines (the turn moved) and saved no macro.
  - **`!ent set_var bob note="x = 1"`** (1760) stored `x 1`: reading spaces
    around a write's `=` took the one inside the quotes.
  - **The arrow of `!turn`** (1761), current_id() and turn_index() pointed at
    a unit that had had its turn once the acting unit, last in the order, was
    removed, though the next turn went to another.
  - **A list typed back the way a reply prints it** (1763), `['x', 3]`, was
    refused or stored as the text `[x,3]`; a list of bare words was stored as
    text without a word.
  - **`!func def play u, card "..."`** (1763) took `u,` as its parameters and
    named an unterminated string.
  - **A modifier's unknown op** (1764) was named on units only: `more` in a
    status definition took 25 off where a quarter was meant.
  - `!tile fill rect 1 1 2 2 note "a=b"` was refused (a pass 74 slip, found by
    the write comparison).
  - A zone made with its cells, two numbers as a cell and four as a rectangle
    in every area command (1759); a unit stored on its team, Tab for stores
    (1764); `!status describe`, `attacker=` on `!ent damage` (1765); hints for
    `source.pp` that lies in the action, a key read off a function's result,
    `team=*`, `fail()` in a `!func`, macro words typed as commands.

## Pass 76 (texts with braces, scripts typed in chat, formulas that can only fail; scenarios 1766-1773)

Nine more games played by hand from memory (a football brawl, a stealth
heist, an economy, hidden roles, chess under team turns, dice pools, ships
with turrets, a dungeon crawl, a roguelike), with what a GM types first, and
three new detectors over the suite.

**Detectors.** (1) Every `!command` a reply names in backticks, typed in a
fork at once: `!ent add` named `!turn roll <id>` while no
initiative_roll_formula is set, and a referenced partial's removal named
`force` where `force confirm` works. (2) Every setter typed twice: clean.
(3) Every neighbouring pair of a definition command and another, in both
orders: the differences are all what a placement copies.

**Texts.** fail(), log(), choose(), choose_number() and declare_winner()
printed `{target}` and `{entity[self].hp}` as they stood while say() filled
them; so did a text chosen by a condition. All read the same fields now
(only the half picked is worked out), `{self.hp}` reads as
`{entity[self].hp}`, a unit's id in braces is its name in say() as in
`!say`, and an action's say_format and refusal messages take
`{entity[self].x}` and `{match.x}`.

**Scripts in chat.** A macro whose `if` was open took no line with a `!`: the
command ran at once and the macro was saved in halves. The `!` lines under a
sweep without its command and a bare `!dry` ran for real. A sweep in quotes
inside a batch lost its quotes and fell apart at its `;`, so sweeps couldn't
nest. A `let` value was readable only as `$name`, which pastes the bare word:
`if $got == 'gold'` compared a name.

**Formulas that can only fail.** `distance(a)`, `heal(self)` or `counts[u] =
1` with no `counts = {}` compiled, were stored without a word and failed
turns later. The command that stores one says so; over the suite it speaks
in the four places that store such a call on purpose.

**Words that did nothing.** `facing=left` on `!ent add` and `set.facing=` on a
spawn were stored as a var; `!as view none` showed the view of a team called
none; `!ent set_var hero mana: 9` made a var `mana:`; `!roll d10,d10` picked
the text `d10`; `!tile def new wall glyph=#` was refused with the two
commands to type; JSON in single quotes ended at the first `'` in a text; a
template's name was no form for `!ent transform`. Each does what it says.

**Kept as it is:** a stop between systems.json and a match file leaves a var
rename for the next start, which finishes it and says so; `run_disk.py`
counted that line as a finding.

## Pass 77 (the newest PR retyped, answered and searched; scenarios 1842-1850)

The features of PR #240 (choices of several picks, reasons, `!at`, custom
rules, rulebook data, player data, shared vars, scrolling, `!edit`), used by
hand and driven by four new detectors: every suite line with a reason, in
capitals or with its options moved; `!system lint` at each scenario's end;
20,000 random choice menus; and the coverage of the lines the last PRs added.

**A rename that changed a formula's meaning.** The formula index didn't know
`player:` as a store, so `!var rename luck fortune` rewrote the path of
`var_add('player:Bram', 'luck', 1)` and the function counted somewhere else
from then on. Teams, zones, maps, the match and groups were known.

**Reasons stored as values.** ` # why` behind a quoted text, a JSON value or
one word in a slot that could hold a sentence stayed in the value: 830 lines
of the suite. A table roll dropped its reason, `!match win red # why` printed
`# why`.

**Choices.** `for u in choose_many(...)` was refused, the example a refusal
printed wasn't always an answer the question took, a JSON list was no answer
though every other place takes one.

**Formulas that can only fail.** A body reading `targt` was stored without a
word (a wrong keyword of choose_many too). In the other direction the lint
called a `prepare` of two lines typed in chat unreadable and its names
unknown.

**Words people type.** `del` / `rm` / `drop` worked at the first level of a
command and not deeper (`!ent group del`, `!damage step del`, `!team passive
del`, nine more); `!zone action pool add drink body ...` made an action named
`add`; `carry=group:pack` was refused though `carry=` takes a selector and
`group:` is one; `tag:melee` in a tag filter matched a tag spelled so, which
means nothing; `!ent tp ... map=`, printed in the help, was refused; 109
subcommands had no description.

**Tab** offered function names inside a text of a formula typed without
quotes, and a name of two words without its quotes.

**A failed save's first file.** A save that stopped after writing a file for
the first time (`players.json`, a match's `definitions.json`, the undo files
of a match whose persist_undo_history goes off) left it behind when the next
command took the change back, and a restart read it: undone player data came
back. Found by run_disk.py, seed 78 (1665).

**The checkers.** run_discord.py counted the messages of another match's
board, or of a board dropped since, as chat under a board
(board_repost_after), and took the unit a camera follows for match state a
late pan mustn't touch; both fixed. `!help on_death` found nothing: a hook
answers now with the names its formula reads. The replay differential
reports 1433, 1439, 1545 and 1575, the known four.

**Kept as it is:** `rule_get('typo')` gives None; `!undo` puts player data
back with the command that wrote it; a glued part gets no zone actions;
sharers keep a shared var through a transform.

**Answered after the pass:** `distance()` takes units (1851-1852); `!system
info` / `!system rules` show what a system changes and give every rule as a
text file with `full` (1853); `data={...}` on a definition is its data itself
(1854-1855).
