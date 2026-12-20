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

- **Optional.** A system rule switches it on (`height_mode`, off by
  default; name open, Q1). Most of the user's systems don't need the
  precision; with it off everything works as today and the height vars are
  ordinary vars.
- **Continuous heights over the square grid.** Heights are plain numbers:
  analogue positions and box (or sphere) hitboxes, with no z grid of
  cells. The square grid stays fundamental (CLAUDE.md §1): a cell becomes
  a column.
- **Metric by default.** A rule gives the length of a cell's side, default
  1 metre (Q2). Feet are an option for porting a system that uses them
  (D&D: 5 ft cells), never a default.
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

Each has a recommendation; none is agreed.

### The model

1. **Switch.** A system rule `height_mode`, off by default. Later PRs add
   their own rules where systems differ. Rec: yes.
2. **Lengths.** Two system rules that work without `height_mode` too:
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
3. **A unit's vertical position.**
   - (a) An `altitude` var: height above the floor under the unit, 0 (the
     default) on the ground. A walker crossing a hill stays at 0; a flyer
     at altitude 4 stays 4 above the terrain. Absolute height = floor +
     altitude.
   - (b) An absolute `z` var the engine updates as grounded units walk.

   Rec (a): nothing has to be kept in sync, and flying is an altitude above
   0. The var names go through `VAR_NAME_RULES` like the other engine
   vars.
4. **Body height.** A `body_height` var, else the rule
   `default_body_height`. A multi-tile unit is one box: its footprint
   times its height. Rec: yes.
5. **Terrain.** A per-cell `elevation` in tile data, read through the
   cell's template and the map's ground as `block` is: the top of solid
   ground in that cell. Units stand on it and any line below it is blocked,
   which gives hills, cliffs and walls (a wall is a cell with elevation 3).
   One solid column per cell, so no bridges, overhangs or tunnels (Q21).
   Plus `opaque_top`: an opaque tile such as a hedge blocks lines only up
   to that height. Rec: both.
6. **Zones with a vertical band.** Optional `bottom` / `top` above the
   floor (a smoke cloud from 0 to 3). A unit is inside when its box
   overlaps the band; a zone without one covers every height, as today.
   Rec: yes.
7. **Body parts as vertical bands.** A part's `__part_band: [from, to]`,
   fractions of the body's height (legs 0-0.4, torso 0.4-0.8, head
   0.8-1). A ray striking the box names the part it hit; bands combine
   with the front / back / side regions parts have today. Rec: yes.

### 3D primitives

New functions; the 2D ones keep measuring flat.

8. **Points.** `[x, y, z]`, or `[x, y, z, map]` on another map; x and y
   may be fractional, cell centres on whole numbers as now. A third item
   that is text still means a map (`[x, y, map]`). Rec: yes.
9. **Rays.** `raycast_3d(from, to, range=, los=)` returns the first thing
   the ray meets and the point where it met it:
   - a unit's box, with the part band it hit;
   - a cell's elevation or `opaque_top`;
   - the floor (where a missed shot lands);
   - the map's edge, or the end of the range.

   Units stop rays, so a miss hits whoever stands behind; `has_los_3d`
   passes through units (§1). Rec: yes.
10. **Spread.** `ray_spread(from, to, yaw=, pitch=, shape=)` turns the aim
    ray by random angles from the match's dice, sideways (yaw) and up /
    down (pitch) set apart. A low aim lands sooner. The shape (uniform /
    normal) defaults to a `spread_shape` rule. Rec: yes.
11. **Near misses (suppression).** `units_near_ray(ray, radius)` and
    `cells_along_ray(ray)` (each cell with the heights the ray passes
    through). A suppression mechanic applies its status to everyone within
    r of a burst's paths, the shooter's own side included unless the
    formula filters it out. Rec: yes.
12. **Explosions.** `entities_in_sphere(x, y, z, r, los=)` and
    `cells_in_sphere` (the floor cells the sphere reaches). Rec: yes.
13. **3D distance.** `distance_3d(a, b, metric=)` between bodies (nearest
    points of their boxes) or points. Each metric gets a 3D form:
    square_radius the largest of dx, dy, dz; manhattan their sum;
    euclidean; alternating with dz as a third axis. Rec: yes.
14. **Arcs.** Thrown and lobbed shots on a gravity arc: `arc_path(from, to,
    apex=)` gives points that rays are cast between. Rec: after straight
    rays work.

### Existing systems under `height_mode`

15. **Stacking.** Two bodies may share a cell when their vertical spans
    don't overlap (a flyer above a soldier), under a rule
    `height_stacking`. Touches placement, the spatial index and every move.
    Rec: yes, in its own PR.
16. **Movement.** A walker can't step onto a cell whose floor rises more
    than its step height (`max_step_height`, a unit's `__max_step`); a
    flyer crosses any cell whose elevation is below its own height; a drop
    further than the step height fires an `on_fall` hook with the drop
    bound, so the GM's own fall damage applies. Rec: yes, with 15.
17. **Sight and fog.** Under a rule `sight_height`, `has_los` and fog draw
    their lines from eye height to any point of the target's box, through
    the terrain: high ground sees over a low wall, a unit crouched behind a
    crate stays hidden. Rec: yes, in its own PR.
18. **Existing areas.** Bursts, cones, lines and the shape grammar take an
    optional `z=` (an airburst) and `height=` band; without them a 2D area
    stays a column covering every height. Rec: yes, with 17.
19. **Rendering.** The view stays top-down. Text: a cell holding a flyer
    and a ground unit shows the higher one, its altitude in the legend;
    `!map heights` prints each cell's elevation. Images: flyers get an
    altitude badge and a shadow, elevation is shading. Both renderers at
    parity (CLAUDE.md §2). Rec: the last PR.
20. **Order.** After this file is agreed, four PRs: the model and the
    primitives (1-14); stacking and movement (15-16); sight, fog, areas and
    zone bands (6, 17, 18); rendering (19). Rec: yes.

### Still to discuss

Raised while writing this file; 22-27 have no recommendation yet.

21. **Several solid spans per cell:** bridges, overhangs, tunnels, the
    floors of a building on one map. Rec: a later idea on top of the
    one-column model; the floors of a building are separate maps (#40)
    today.
22. **Corpses:** the box a corpse keeps (lying at its floor, a fraction of
    its body height), whether rays stop at it.
23. **Riders and vehicles:** a rider's box sits at its seat's height on the
    vehicle; a hidden rider has none; a flying vehicle carries its riders'
    altitude.
24. **Snake segments and located parts:** each segment's altitude follows
    the head's path or its own floor.
25. **Nested maps (#164):** an inner map's floor relative to the carrier
    (a ship's deck above the water), and whether rays cross between them.
26. **Prefabs and templates:** elevation travels as tile data and altitude
    as a var already; whether a stamp keeps absolute heights or heights
    above the floor it lands on.
27. **Fog memory:** whether a remembered cell remembers its elevation.

## 4. What the build will touch

From CLAUDE.md's checklists, for whoever builds it:

- **Multi-tile bodies** (§2): every new primitive measures the whole box of
  a body, its body parts by band and region, riders at seat height,
  segments; smoke-test each against a multi-tile unit with parts.
- **Formula functions** (§2 checklist): register each, classify it
  (`raycast_3d` reads; `ray_spread` draws from the match RNG as `roll()`
  does), charge rays and spheres to `formula_cell_limit` /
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
