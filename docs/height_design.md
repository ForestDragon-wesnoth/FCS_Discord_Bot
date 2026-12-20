# Heights and 3D space (#37): design in progress

Status: parked on the large-feature list (#37 in `docs/feature_ideas.md`),
NOT agreed and NOT scheduled. The user proposed it after a discussion with
a player of their group and chose to record it before building anything.
§1 is what the user settled, §3 the open questions with options and a
recommendation each, §4 what the build will touch. Nothing here is built.
Settle §3 with the user before any code (CLAUDE.md §6 "Large features"),
then mark this file agreed and add a build order.

## Why

The board is flat today: a unit is a footprint of cells, a sight line a
walk over cells, an area a set of cells. Systems with ranged combat want a
vertical axis:

- High and low ground change who sees whom, who hits whom and how a
  projectile travels.
- Flying units pass over ground units and see over walls.
- Explosion radii are spheres: an airburst covers fewer floor cells than a
  burst on the ground.
- Shots are 3D rays. A miss aimed at the feet hits the floor a few cells
  on; a miss aimed at the torso flies further. Recoil spreads shots up and
  down as well as sideways: with sideways spread alone every machinegun
  shot stays level and reaches its full range, which makes machineguns too
  strong.
- Suppression lands along a burst's path, so units advancing into their
  own side's fire can be suppressed by it.
- A diagonal shot walked tile by tile leaves cells it crosses unaffected;
  a ray lists exactly what it crosses.

## 1. Settled (user calls)

- **Optional** (Q1). A system rule `height_mode`, off by default, switches
  it on. Most of the user's systems don't need the precision; with it off
  everything works as today and the height vars are ordinary vars.
- **Continuous heights over the square grid.** Heights are plain numbers:
  analogue positions and box (or sphere) hitboxes, with no z grid of
  cells. The square grid stays fundamental (CLAUDE.md §1): a cell becomes
  a column.
- **Metric by default** (Q2). `cell_size` (default 1) and `length_unit`
  (default `m`) give the length of a cell's side and its name. Feet are an
  option for porting a system that uses them (D&D: 5 ft cells), never a
  default.
- **Absolute and relative height are both kept** (Q3). An absolute height
  matters by itself: a plane flying level over a hill must not be bumped
  up and down, and a rifleman in a valley and one on a mountain top differ
  though both stand on the ground. So a unit has an absolute `z` and an
  `altitude` above the floor under it, two separate values; how they are
  kept is Q3a-Q3g.
- **Sight lines never stop at units.** CLAUDE.md §8 rejects a
  `block_entities` flag on sight lines; a GM composes body blocking.
  Projectile rays are a separate question (Q9).

## 2. Ideas it absorbs or touches

- **#37 Elevation** (per-cell height, high-ground LOS, `height_diff`): this
  design replaces the entry.
- **#139 Movement layers:** flyers sharing a cell with ground units is Q15
  here. A burrowing layer, and layers in a game without heights, stay #139.
- **#16 Path cost:** step heights (Q16) feed the cost of a step and the
  routes `find_path` may take.
- **#21 Cover primitive, #617 sums along a sight line, #616 detection:** a
  3D ray can give the share of a body hidden behind terrain.
- **#38 Light:** light spreading over terrain heights, later.
- **#375 Edge walls** (parked): a wall on a cell's edge would need a height
  of its own.

## 3. Open questions

Each has a recommendation; agreed ones say so. Open: 23a (seats on and in a vehicle). Everything else is agreed; the file becomes the agreed design once 23a is settled.

### The model

1. **Switch.** A system rule `height_mode`, off by default. Later PRs add
   their own rules where systems differ. Agreed.
2. **Lengths.** Agreed, with 2a-2c. Two system rules that work without `height_mode` too:
   `cell_size` (default 1, the length of a cell's side) and `length_unit`
   (default `m`, the name printed in replies, "3.5 m"). A D&D port sets
   `cell_size 5`, `length_unit ft`. Rec: yes.
   - 2a. Every height and 3D length is in the length unit: altitude, body
     height, elevation, ray range, sphere radius, what `distance_3d`
     returns. The 2D functions keep counting cells (with 1 m cells the two
     agree); a formula converts with `rule_get('cell_size')`. Rec: yes.
   - 2b. Metric defaults: `default_body_height` 1.8, `eye_height` 0.9 of
     the body (1.62 m), `max_step_height` 0.5. Rec: yes.
   - 2c. `!dist` prints the length beside the cell count ("4 cells, 4 m";
     "4 cells, 20 ft" in a D&D port); formulas keep plain numbers. Rec:
     yes.
3. **A unit's vertical position.** Agreed (user): two values, an absolute
   `z` (the bottom of the body; its top is z + body height) and an
   `altitude` above the floor under it. A single altitude var would bump a
   plane flying level over a hill and make a rifleman in a valley and one
   on a mountain top both "altitude 0". How they are kept:
   - 3a. **Which is stored.** Agreed: `z` is stored, as a position beside x
     and y (read `entity[u].z`, saved with the unit, stripped from
     templates as x / y are). `altitude` is derived: z minus the floor
     under the body, written by the engine into a var named by an
     `altitude_var` rule after every move or terrain change, as
     `size_total` is kept, so var hooks, `!find altitude>0` and the
     placeholders read it and the two never disagree. High-ground checks
     compare z. The alternatives: storing both (they drift), or storing
     altitude and deriving z (the engine then rewrites altitude on every
     level flight: the same work turned around).
   - 3b. **The floor under a multi-tile body:** the highest elevation among
     its footprint cells (a tank half over a ledge rests on the ledge).
     Agreed. Later idea (user): a body whose cells each settle to their own
     floor (a giant slime flowing over uneven ground), opt-in per unit.
   - 3c. **Who follows the terrain.** Agreed, with a step-up height
     (user): a unit on the floor (altitude 0) walks with z following the
     floor; a unit above it keeps z, so the plane flies level and its
     altitude shrinks over the hill. Each unit steps up by itself onto a
     cell whose floor rises at most its step-up height (a horse takes a
     1 m rise, a soldier 0.5 m); a higher rise blocks as a wall does (a
     walk refused, a push stopping before it) and is bypassed some other
     way (a jump, a ladder, flight). A unit's `__terrain_follow` (true)
     keeps its altitude above the terrain (a helicopter hugging the
     ground). Details:
     - 3c-i. **The value.** A var named by a `step_height_var` rule
       (default `step_height`), else the rule `default_step_height` (0.5),
       so items and passives can change it. A vehicle's applies when a
       rider drives it, so riding a horse gives the horse's step. Agreed.
     - 3c-ii. **Airborne units.** The step-up counts from z for a unit
       above the floor too: one whose z is below the next cell's floor by
       at most its step-up height lands on that floor (altitude 0), so a
       jump onto a ledge reaches jump height + step-up. Agreed.
     - 3c-iii. **Stepping down.** Agreed (user): by default a unit walks
       off any ledge, and `on_fall` fires when a move ends on the floor
       with a drop greater than the unit's step-up height, `fall_distance`
       bound (the GM's passive decides the damage). A system where a unit
       can't walk off a high ledge refuses it through a formula condition
       (the user: customizable over hardcoded), 3c-v.
     - 3c-v. **Step conditions.** Two expression rules, each with a
       per-unit override as `__death_condition` has
       (`__step_up_condition` / `__step_down_condition`):
       `step_up_condition` (default `step_rise <= step_height`, the 3c-i
       value bound as `step_height`) and `step_down_condition` (default
       empty: every drop allowed). Self = the mover; bound `step_rise`
       (signed), `step_drop` (the drop, 0 going up), `step_height`,
       `move_kind`, `from_x` / `from_y` / `move_dir`, `tile_x` / `tile_y`.
       False blocks the step as a wall does (a walk refused, a push
       stopping before it), so `step_drop <= 3 or move_kind == 'push'`
       keeps walkers off cliffs and still lets a push throw a unit over
       one. A condition that fails to read allows the step (fail-open,
       as the block conditions), with one ⚠️ per command. Teleports and
       vertical moves (3d) don't read them. `!map cell ... for=` names
       which condition refused a step. Agreed.
     - 3c-iv. **Block conditions see heights.** Tile, zone and corpse
       block conditions bind `step_rise` (the next floor minus the mover's
       z, negative going down), so a GM composes "won't walk off a cliff"
       or a ledge only some units climb. Agreed.
     - **Jumps compose** (no engine feature): a `jump` action calls
       `set_altitude(self, 1.25)` and gives a status whose held
       `on_entity_step` passive lowers the altitude by 0.5 a step
       (`set_altitude(self, max(0, entity[self].altitude - 0.5))`) and
       removes itself at 0; while airborne the unit passes cells whose
       floor stays below its z, and 3c-ii lands it on a ledge.
   - 3d. **Changing height.** Agreed. A direct write of `altitude` is
     refused (a derived var), naming `set_z(eid, z)` / `set_altitude(eid, a)`: a
     vertical move through the move path (on_entity_moved, move_kind
     `vertical`), refused into terrain or another body (Q15). Commands:
     `!ent tp <id> <x> <y> [z=<n> | altitude=<n>]` (the unit's own cell
     lifts it in place).
   - 3e. **Arrivals.** Agreed. Spawns, revives and teleports without a
     height land at floor + the unit's altitude, so a template of a flyer
     (it keeps altitude, z is stripped) spawns at its altitude anywhere.
   - 3f. **Gravity.** Agreed. The engine knows no flight: a unit raised
     above the floor stays there until something lowers it (`on_fall` as
     in 3c-iii). A non-flyer knocked into the air falls by a GM passive
     (an `on_turn_end` or `on_entity_moved` passive calling
     `set_altitude(self, 0)` unless the unit flies). Later idea (user): a
     default gravity system, a rule (with a per-unit flight test) that
     brings units down without a passive, once systems show what they
     compose.
   - 3g. **Terrain edited under a unit.** Agreed. A unit on the floor
     moves with it (a rise lifts it, a drop past its step-up height fires
     `on_fall`); a unit above keeps z, and one the new floor reaches is set on top of it
     (altitude 0).
4. **Body height.** A `body_height` var, else the rule
   `default_body_height`. A multi-tile unit is one box: its footprint
   times its height. Agreed.
5. **Terrain.** Agreed (several spans per cell: Q21). A per-cell `elevation` in tile data, read through the
   cell's template and the map's ground as `block` is: the top of solid
   ground in that cell. Units stand on it and any line below it is blocked,
   which gives hills, cliffs and walls (a wall is a cell with elevation 3).
   Plus `opaque_top`: an opaque tile such as a hedge blocks lines only up
   to that height. The user asked about ceilings and floors stacked in one
   cell: Q21.
6. **Zones with a vertical band.** Optional `bottom` / `top` above the
   floor (a smoke cloud from 0 to 3). A unit is inside when its box
   overlaps the band; a zone without one covers every height, as today.
   Agreed.
7. **Body parts as vertical bands.** A part's `__part_band: [from, to]`,
   fractions of the body's height (legs 0-0.4, torso 0.4-0.8, head
   0.8-1). A ray striking the box names the part it hit; bands combine
   with the front / back / side regions parts have today. Agreed.

### 3D primitives

New functions; the 2D ones keep measuring flat.

8. **Points.** `[x, y, z]`, or `[x, y, z, map]` on another map; x and y
   may be fractional, cell centres on whole numbers as now. A third item
   that is text still means a map (`[x, y, map]`). Agreed.
9. **Rays.** `raycast_3d(from, to, range=, los=)` returns the first thing
   the ray meets and the point where it met it:
   - a unit's box, with the part band it hit;
   - a cell's elevation or `opaque_top`;
   - the floor (where a missed shot lands);
   - the map's edge, or the end of the range.

   Units stop rays, so a miss hits whoever stands behind; `has_los_3d`
   passes through units (§1). Agreed.
10. **Spread.** The user: the engine supplies approximate geometry
    primitives and leaves the mechanics (recoil, spread shapes, odds) to
    the GM. Proposed primitive: `ray_turn(from, to, yaw=0, pitch=0)`, the
    end point of the aim ray turned by the given angles (degrees), its
    length kept; the GM rolls the angles with its own dice and
    distribution, so recoil, a cone of fire or a normal spread compose,
    and a low aim lands sooner through `raycast_3d`. No spread function or
    `spread_shape` rule. Agreed.
11. **Near misses.** Agreed as primitives: `units_near_ray(ray, radius)`
    and `cells_along_ray(ray)` (each cell with the heights the ray passes
    through). Suppression is the GM's composition over them (a status on
    everyone within r of a burst's paths, the shooter's own side included
    unless the formula filters it out).
12. **Explosions.** `entities_in_sphere(x, y, z, r, los=)` and
    `cells_in_sphere` (the floor cells the sphere reaches). Agreed.
13. **3D distance.** `distance_3d(a, b, metric=)` between bodies (nearest
    points of their boxes) or points. Each metric gets a 3D form:
    square_radius the largest of dx, dy, dz; manhattan their sum;
    euclidean; alternating with dz as a third axis. Agreed.
14. **Arcs.** Thrown and lobbed shots on a gravity arc: `arc_path(from, to,
    apex=)` gives points that rays are cast between. Agreed, after
    straight rays work.

### Existing systems under `height_mode`

15. **Stacking.** Two bodies may share a cell when their vertical spans
    don't overlap (a flyer above a soldier), under a rule
    `height_stacking`. Touches placement, the spatial index and every move.
    Agreed, in its own PR.
16. **Movement.** Step-ups, airborne units, falls and the `step_rise`
    binding moved to 3c; built with 15. Agreed.
17. **Sight and fog.** Under a rule `sight_height`, `has_los` and fog draw
    their lines from eye height to any point of the target's box, through
    the terrain: high ground sees over a low wall, a unit crouched behind a
    crate stays hidden. Agreed, in its own PR.
18. **Existing areas.** Bursts, cones, lines and the shape grammar take an
    optional `z=` (an airburst) and `height=` band; without them a 2D area
    stays a column covering every height. Agreed, with 17.
19. **Rendering.** The view stays top-down. Text: a cell holding a flyer
    and a ground unit shows the higher one, its altitude in the legend;
    `!map heights` prints each cell's elevation. Images: flyers get an
    altitude badge and a shadow, elevation is shading. Both renderers at
    parity (CLAUDE.md §2). Agreed, the last PR.
20. **Order.** After this file is agreed, four PRs: the model and the
    primitives (1-14); stacking and movement (15-16); sight, fog, areas and
    zone bands (6, 17, 18); rendering (19). Agreed.

### Further questions

21. **Several solid spans per cell** (ceilings, upper floors, bridges,
    overhangs, tunnels; the user raised ceilings and tiers of floors at
    Q5). Agreed (user): a separate medium feature built on this one, idea
    #655. #37 keeps one solid column per cell. So that #655 extends it in
    one place, every floor lookup goes through one helper (the floor under
    a cell at a height, and whether a box fits a cell), never a direct
    read of `elevation`. #655's proposal (spans as `solids: [[bottom,
    top], ...]`, `elevation` the one-span shorthand, ceilings stopping
    bodies and lines) is in its entry.
22. **Corpses.** A corpse keeps a box at the floor where it fell, its
    footprint times a `corpse_height` rule (0.3). Rays pass corpses unless
    a call asks for them (`corpses=True`), so a body is cover only where
    the GM makes it so. Agreed.
23. **Riders and vehicles.** Agreed: a rider's z is the vehicle's z + its
    seat's height, carried on every move as x and y are; a flying vehicle
    carries its riders at their seat offsets. The user: a rider ON a mount
    and a driver IN a vehicle differ (a car's driver doesn't add 1.8 m on
    top of the car). Open, 23a.
    - 23a. **Seats on and in.** Seat fields:
      - `seat_height`: the rider's bottom above the vehicle's bottom.
        Default: the vehicle's body height for an outside seat (a rider
        on top), 0 for an inside one.
      - `inside` (bool): the rider sits within the vehicle's box. Its box
        is cut to the vehicle's top plus `exposed` (default 0: nothing
        shows; a tank commander in a hatch 0.6), so it never makes the
        vehicle taller; a ray reaching the covered part meets the
        vehicle's box first and stops there, the exposed part can be hit
        directly.
      - A seat without a region (a hidden rider) counts as inside with
        nothing exposed: the rider has no box of its own (rays and spheres
        skip it, as area searches do today).

      An outside rider adds its box above the vehicle (a horse 1.6 m with
      a rider on it reaches 3.4 m): stacking (Q15) and rays see both
      boxes. Rec: yes.
24. **Snake segments and located parts.** The trail records z with x and
    y, so segments take the height the head had on their cell (a flying
    serpent's body follows its path in the air); a re-lay after a teleport
    puts each segment at its floor + the head's altitude. A located part
    keeps a z offset from its body root (`__part_z`, default 0). Agreed.
25. **Nested maps.** Each map measures its own heights: an inner map's
    units keep their z when the carrier climbs or flies, and rays don't
    cross between maps (cross-map "no relation", as in 2D). Agreed.
26. **Prefabs and templates.** Tiles stamp their elevation as saved (tile
    data); units land per 3e at the floor + their saved altitude;
    templates keep altitude and drop z (3e). Agreed.
27. **Fog memory.** A remembered cell shows its current elevation, as
    memory shows current terrain today (no snapshot of what was seen).
    Agreed.

## 4. What the build will touch

From CLAUDE.md's checklists, for whoever builds it:

- **Multi-tile bodies** (§2): every new primitive measures the whole box of
  a body, its body parts by band and region, riders at seat height,
  segments; smoke-test each against a multi-tile unit with parts.
- **Formula functions** (§2 checklist): register each, classify it
  (`raycast_3d`, `ray_turn` and the searches read; the GM's spread rolls
  its own dice), charge rays and spheres to `formula_cell_limit` /
  `sight_check_limit`, clip them to the map (one process serves every
  server).
- **Gamerules:** schemas with min / max, ceilings on any limit a server
  could raise; var-name rules for `altitude` / `body_height` in
  `VAR_NAME_RULES`.
- **Spatial index** (§7.1): stacking (Q15) means several occupants per cell
  by height; `cell_occupant` and every placement test change.
- **Sight, fog and POV** (§7.13-§7.14): 3D lines feed fog, so the POV leak
  and existence-oracle detectors run again.
- **Rendering** (§7.15): the parity harnesses over random boards with
  heights.
- **Line kinds** (#107, §7.8): a `los=` kind decides what stops a line;
  `when:` and `tag:` kinds keep working on 3D rays, read per cell crossed.
