"""Prefabs (#31): a saved rectangle of one map, stamped into a match.

The agreed design is docs/zones_prefabs_design.md §5-§9. A prefab holds:

  {"kind": "prefab", "width": W, "height": H, "system": <system it was
   saved under>, "definitions_all": bool, "var_names": {rule: var},
   "tiles": [[dx, dy, data], ...],          tile data
   "corpses": [[dx, dy, id, corpse], ...],  corpse snapshots, cells relative
   "zones": {name: zone dict},              cells relative, an aura's
                                            `anchor` names a saved unit
   "units": [entity dict, ...],             roots, parts and riders, each at
                                            its offset (x, y), links by
                                            their saved ids, vars in the
                                            partial-template FILE form
   "groups": {group: [saved id, ...]},
   "group_data": {group: {...}}, "group_passives": {group: {id: passive}},
                                            what those groups hold (#701; only
                                            when one does)
   "shares": [{"path": var path, "units": [saved id, ...]}],
                                            the vars its units hold as one
                                            (#706; only when some do)
   "voids": [[dx, dy], ...],                the rectangle's void cells (only
                                            when it has some)
   "definitions": {library: {name: entry}}, the match-level definitions the
                                            contents use (§8)
   "saved_by": ..., "saved_by_name": ...,
   "tags": [tag, ...]}                      library tags (`!prefab tags`),
                                            for `!prefab list tag=`

Offsets are 0-based from the rectangle's top-left cell. Saved ids are link
keys: a stamp keeps a saved id while the match has it free and mints a new
one from it otherwise. The units are
stored the way the cross-match copy moves a body (MatchManager.copy_entity):
entity dicts at offsets, spawned parents first, so rotation, riders and id
remapping act on one shape.
"""

from __future__ import annotations

import ast
import copy
import re
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

import logic
from logic import (by_name, ZONE_STATUS_AURA_KEY, STATUS_AURA_FIELD, status_aura_spec, VTTError, Entity, Match, Map, Passive, check_id,
                   normalize_zone_def, rotate_direction)

PREFAB_KINDS: Tuple[str, ...] = ("units", "tiles", "zones", "corpses")
STAMP_MODES: Tuple[str, ...] = ("overlay", "keep", "replace")
# The libraries a prefab (§8) and a template (#676) carry definitions from,
# each with the formula index's kind for its names and its word in replies.
PREFAB_LIBRARIES: Tuple[str, ...] = ("tile_templates", "status_definitions",
                                     "zone_definitions", "formula_functions",
                                     "tables")
_LIBRARY_KIND = {"tile_templates": "tile_template",
                 "status_definitions": "status",
                 "zone_definitions": "zone_def",
                 "formula_functions": "function", "tables": "table"}
LIBRARY_WORDS = {"tile_templates": "tile template",
                 "status_definitions": "status",
                 "zone_definitions": "zone definition",
                 "formula_functions": "function", "tables": "table"}
# The var-name rules a stamp reads saved units with (a unit dict's own
# var_names first).
_FOOTPRINT_RULES = ("footprint_width_var", "footprint_height_var")
_PREFAB_KEYS = ("kind", "width", "height", "system", "definitions_all",
                "var_names", "tiles", "corpses", "zones", "units", "groups",
                "definitions", "saved_by", "saved_by_name", "tags", "voids",
                "maps", "group_data", "group_passives", "shares")


def check_prefab_name(name: Any) -> str:
    """A prefab name, lower-cased (it names a file)."""
    n = str(name).strip().lower()
    check_id("prefab name", n, known=logic.known_library_name(n, "prefabs"))
    return n


# ---- capture ----------------------------------------------------------------

def _body_tree(m: Match, top: Entity) -> List[Entity]:
    """`top` and everything that travels with it: its part subtree and the
    units mounted on any of them, recursively; parents and vehicles
    before what hangs on them."""
    out: List[Entity] = []
    seen: Set[str] = set()
    queue = [top]
    while queue:
        u = queue.pop(0)
        if u.id in seen:
            continue
        seen.add(u.id)
        out.append(u)
        for p in m.entity_part_subtree(u.id):
            if p.id not in seen:
                seen.add(p.id)
                out.append(p)
        for holder in [u] + [p for p in m.entity_part_subtree(u.id)]:
            for r in m.vehicle_riders(holder.id):
                if r.id not in seen:
                    queue.append(r)
    return out


def _rig_ids(m: Match, d: Dict[str, Any]) -> Tuple[str, ...]:
    """The units saved unit `d` (its links already naming the units of `m`)
    may share cells with when it is placed: when it rides something, or is
    a part of a rider, everything placed so far of the whole rig (a rider
    of a rider stands on the lowest vehicle's cells too, two riders of one
    seat on the same ones), for one kept on a wreck the riders it shares it
    with. () for a unit on the ground."""
    top, riding, seen = None, False, set()
    wreck = d.get("mounted_on")
    if wreck and wreck not in m.entities:
        return tuple(u.id for r in m.vehicle_riders(wreck)
                     for u in _body_tree(m, r))
    link = d.get("mounted_on") or d.get("part_of")
    riding = bool(d.get("mounted_on"))
    while link and link in m.entities and link not in seen:
        seen.add(link)
        top = m.entities[link]
        riding = riding or bool(top.mounted_on)
        link = top.part_of or top.mounted_on
    if top is None or not riding:
        return ()
    return tuple(u.id for u in _body_tree(m, top))


def _hidden_rider(m: Match, u: Entity) -> bool:
    """Whether `u` rides inside its vehicle (a slot with no region), or is
    carried by a unit that does: off the ground, carried with it."""
    try:
        return bool(u.is_hidden_rider)
    except Exception:  # noqa: BLE001 - a malformed seat reads as visible
        return False


def _unit_cells(m: Match, u: Entity) -> List[Tuple[int, int]]:
    try:
        return list(m.entity_cells(u))
    except Exception:  # noqa: BLE001 - a malformed body reads as its anchor
        return [(u.x, u.y)]


def _strings(value: Any, out: List[str]) -> None:
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, dict):
        for v in value.values():
            _strings(v, out)
    elif isinstance(value, list):
        for v in value:
            _strings(v, out)


def capture_prefab(mgr: Any, m: Match, mp: Map, x1: int, y1: int, x2: int,
                   y2: int, only: Optional[Set[str]] = None,
                   definitions_all: bool = False
                   ) -> Tuple[Dict[str, Any], List[str]]:
    """The rectangle (x1, y1)-(x2, y2) of map `mp` as a prefab, with notes
    (⚠️ lines: bodies left out, definitions). `only` picks the kinds kept
    (PREFAB_KINDS), on the rectangle and on the maps its units carry;
    `definitions_all` also stores the system-level definitions the
    contents use (§8). A unit carrying maps (#509) is saved with them: a
    `maps` record per carried map, holding the units on it and their own
    carried maps."""
    xa, xb = sorted((int(x1), int(x2)))
    ya, yb = sorted((int(y1), int(y2)))
    for cx, cy in ((xa, ya), (xb, yb)):
        if not mp.in_rect(cx, cy):
            raise VTTError(f"({cx},{cy}) is off the {mp.size_text()} map "
                           f"`{mp.name}`.")
    kinds = set(PREFAB_KINDS) if not only else set(only)
    notes: List[str] = []
    data: Dict[str, Any] = {
        "kind": "prefab", "width": xb - xa + 1, "height": yb - ya + 1,
        "system": m.system_name, "definitions_all": bool(definitions_all),
        "var_names": {r: str(m.rules.get(r)) for r in
                      ("footprint_width_var", "footprint_height_var",
                       "team_var")},
        "groups": {}, "definitions": {},
    }
    saved_ids: Set[str] = set()
    data.update(capture_area(m, mp, xa, ya, xb, yb, kinds, notes,
                             saved_ids))
    for g, members in m.groups.items():
        kept = [i for i in members if i in saved_ids]
        if kept:
            data["groups"][g] = kept
            if m.group_data.get(g):
                data.setdefault("group_data", {})[g] = copy.deepcopy(
                    m.group_data[g])
            if m.group_passives.get(g):
                data.setdefault("group_passives", {})[g] = {
                    pid: p.to_dict() for pid, p in m.group_passives[g].items()}
    shared = m.shares_among(saved_ids)          # #706
    if shared:
        data["shares"] = shared
    data["definitions"] = collect_definitions(mgr, m, data, definitions_all)
    # One note each: two units built on one lost partial say the same.
    return data, list(dict.fromkeys(notes))


def capture_area(m: Match, mp: Map, xa: int, ya: int, xb: int, yb: int,
                 kinds: Set[str], notes: List[str], saved_ids: Set[str],
                 inner_kinds: Optional[Set[str]] = None,
                 seen_maps: Optional[Set[str]] = None,
                 whole_map: bool = False,
                 saved_corpses: Optional[Set[str]] = None
                 ) -> Dict[str, Any]:
    """The contents of the rectangle (xa, ya)-(xb, yb) of `mp` (corners
    included) in prefab form: tiles, corpses, zones, units (each body
    whole or left out with a ⚠️), voids, and a `maps` record per map a
    saved unit carries (capture_map_record, with `inner_kinds`, default
    `kinds`). `saved_ids` collects the ids of every unit saved, inner
    ones included, `saved_corpses` those of the corpses saved. With
    `whole_map` (a carried map's record) a zone with no cells is kept
    too: it lies nowhere, and the whole map is saved (L150)."""
    inner_kinds = kinds if inner_kinds is None else inner_kinds
    seen_maps = set() if seen_maps is None else seen_maps
    saved_corpses = set() if saved_corpses is None else saved_corpses

    def inside(x: int, y: int) -> bool:
        return xa <= x <= xb and ya <= y <= yb

    data: Dict[str, Any] = {"tiles": [], "corpses": [], "zones": {},
                            "units": []}
    # The map's shape inside the rectangle goes whatever `kinds` says.
    voids = sorted(([vx - xa, vy - ya] for vx, vy in mp.voids
                    if inside(vx, vy)), key=lambda c: (c[1], c[0]))
    if voids:
        data["voids"] = voids
    carriers: List[str] = []
    kept: List[Dict[str, Any]] = []
    if "units" in kinds:
        # A rider kept on a wreck (mount_on_vehicle_death keep) is a top of
        # its own; its link goes with it when its wreck is saved too (below).
        tops = [e for e in m.entities.values()
                if e.map == mp.name and not e.part_of
                and (not e.mounted_on or e.mounted_on not in m.entities)]
        # The riders of one wreck in the order they sit in.
        nth = {eid: i for i, eid in enumerate(m.entities)}

        def place(e: Entity) -> Tuple[Any, ...]:
            wreck = m.wreck_of(e)
            if wreck is not None:
                return (wreck[1], wreck[0], str(e.mounted_on), nth[e.id])
            return (e.y, e.x, e.id, 0)
        for top in sorted(tops, key=place):
            tree = _body_tree(m, top)
            # A rider hidden inside its vehicle covers no ground cell: it
            # goes with the vehicle (L152: measured at its own size from
            # the vehicle's anchor, it left both out at a map's edge).
            cells = [c for u in tree if not _hidden_rider(m, u)
                     for c in _unit_cells(m, u)]
            if top.mounted_on and _hidden_rider(m, top):
                cells.append((top.x, top.y))    # inside a wreck
            ins = [inside(*c) for c in cells]
            if not any(ins):
                continue
            if not all(ins):
                notes.append(f"`{top.id}` was left out: its body (parts "
                             f"and riders included) reaches past the "
                             f"rectangle; widen it to take the unit.")
                continue
            tok = logic._SAVING_TO_LIBRARY.set(True)
            try:
                for u in tree:
                    d = saved_unit_dict(m, u, xa, ya, notes)
                    if u.mounted_on and u.mounted_on not in m.entities:
                        kept.append(d)
                    data["units"].append(d)
                    saved_ids.add(u.id)
                    if m.maps_carried_by(u.id):
                        carriers.append(u.id)
            finally:
                logic._SAVING_TO_LIBRARY.reset(tok)
    if "tiles" in kinds:
        for (tx, ty), cell in sorted(mp.tiles.items(),
                                     key=lambda kv: (kv[0][1], kv[0][0])):
            if inside(tx, ty) and isinstance(cell, dict) and cell:
                data["tiles"].append([tx - xa, ty - ya, copy.deepcopy(cell)])
    if "corpses" in kinds:
        for tx, ty, cid, corpse in sorted(
                m.all_corpses(mp), key=lambda r: (r[1], r[0], r[2])):
            if not inside(tx, ty):
                continue
            if not all(inside(*c)
                       for c in m.corpse_cells(tx, ty, corpse, mp)):
                notes.append(f"The corpse of `{cid}` was left "
                             f"out: it reaches past the rectangle.")
                continue
            c = _relative_corpse(corpse, xa, ya)
            if c.pop("maps", None):
                notes.append(f"The corpse of `{cid}` holds a "
                             f"wrecked map; the prefab keeps the "
                             f"corpse without it.")
            data["corpses"].append([tx - xa, ty - ya, cid, c])
            saved_corpses.add(cid)
    wrecks = {c[2] for c in data["corpses"]}
    for d in kept:
        if d.get("mounted_on") not in wrecks:
            notes.append(f"`{d['id']}` rides the corpse of "
                         f"`{d['mounted_on']}`, which isn't saved; the "
                         f"prefab saves it standing on its own.")
            d.pop("mounted_on", None)
            d.pop("mount_slot", None)
    # The maps the saved units carry (#509), before the zones: an aura
    # goes only with a saved anchor, and that may be a unit inside.
    records: List[Dict[str, Any]] = []
    for cid in carriers:
        for cm in m.maps_carried_by(cid):
            if cm.name in seen_maps:
                continue
            seen_maps.add(cm.name)
            records.append(capture_map_record(m, cm, inner_kinds, notes,
                                              saved_ids, seen_maps,
                                              saved_corpses))
    if records:
        data["maps"] = records
    if "zones" in kinds:
        for zname, z in mp.zones.items():
            if not isinstance(z, dict):
                continue
            cells = [c for c in z.get("cells") or () if inside(*c)]
            anchor = z.get("anchor")
            if anchor and anchor not in saved_ids:
                continue          # an aura goes only with its anchor
            if isinstance(z.get(ZONE_STATUS_AURA_KEY), dict):
                continue          # a status's aura: its status makes it anew
            if not cells and not anchor and not whole_map:
                continue
            zd = Map._zone_to_dict(z)
            # Its actions' cooldown stamps are this match's clock (L73).
            logic.strip_cooldown_stamps(zd)
            zd["cells"] = [[x - xa, y - ya] for (x, y) in sorted(cells)]
            # An owner (#358) goes only with its unit, or its corpse (a
            # dead crew unit's zone kept naming it in every copy, while
            # the copy's revived unit owned nothing).
            if zd.get("owner") not in saved_ids \
                    and zd.get("owner") not in saved_corpses:
                zd.pop("owner", None)
            data["zones"][zname] = zd
    return data


def saved_unit_dict(m: Match, u: Entity, ox: int, oy: int,
                    notes: List[str]) -> Dict[str, Any]:
    """Unit `u` as a prefab / template stores it: no map, history or
    cooldown stamps, no zone-held statuses, at its offset from (ox, oy),
    vars in the partial-template FILE form. Run under
    _SAVING_TO_LIBRARY."""
    d = u.to_dict()
    d.pop("map", None)
    for k in logic.UNIT_HISTORY_KEYS:
        d.pop(k, None)
    logic.strip_cooldown_stamps(d.get("vars"))
    logic.strip_cooldown_stamps(d.get("status"))
    # A zone's grants come back from the zone (#136).
    d["status"] = logic.without_zone_grants(d.get("status"))
    d["x"] = int(d.get("x", u.x)) - ox
    d["y"] = int(d.get("y", u.y)) - oy
    dv = d.get("vars")
    if isinstance(dv, dict):
        Match._shift_snake_path_vars(dv, -ox, -oy)
        d["vars"] = m.template_file_form(dv, notes, unit_vars=True)
    return d


def capture_map_record(m: Match, cm: Map, kinds: Set[str],
                       notes: List[str], saved_ids: Set[str],
                       seen_maps: Optional[Set[str]] = None,
                       saved_corpses: Optional[Set[str]] = None
                       ) -> Dict[str, Any]:
    """Carried map `cm` as a `maps` record (#509): its saved name, role and
    vehicle (a saved id), size, map vars with the setting names they were
    saved under (`map_var_names`), and its whole rectangle's contents
    (capture_area over `kinds`, the maps its saved units carry nested).
    Fog memory and reveals stay out."""
    rec: Dict[str, Any] = {
        "name": cm.name,
        "role": cm.role or logic.map_role_for(cm.name, str(cm.vehicle)),
        "vehicle": cm.vehicle,
        "width": cm.grid_width, "height": cm.grid_height,
        "vars": logic.jcopy(cm.vars),
        # Only the setting names that differ from the rules' defaults (a
        # missing one reads as its default when the map is rebuilt).
        "map_var_names": {
            r: v for r, v in cm.var_names.items()
            if v != str(logic.RULES_REGISTRY.get(r, {}).get("default"))},
    }
    rec.update(capture_area(m, cm, 1, 1, cm.grid_width, cm.grid_height,
                            kinds, notes, saved_ids, kinds, seen_maps,
                            whole_map=True, saved_corpses=saved_corpses))
    for k in ("tiles", "corpses", "units"):
        if not rec.get(k):
            rec.pop(k, None)
    if not rec.get("zones"):
        rec.pop("zones", None)
    if not rec["vars"]:
        del rec["vars"]
    if not rec["map_var_names"]:
        del rec["map_var_names"]
    return rec


def carried_maps_lines(recs: Any, indent: str = "") -> List[str]:
    """One line per carried map record (#509), nested ones indented: its
    role, the saved vehicle, size and contents (`deck` of `galleon`:
    10x6, 2 units, 3 zones)."""
    out: List[str] = []
    for r in recs or []:
        if not isinstance(r, dict):
            continue
        roots = saved_tops(r)
        bits = [f"{r.get('width')}x{r.get('height')}"]
        for n, word in ((len(roots), "unit"),
                        (len(r.get("zones") or {}), "zone"),
                        (len(r.get("tiles") or []), "tile"),
                        (len(r.get("corpses") or []), "corpse")):
            if n:
                bits.append(f"{n} {word}{'s' if n != 1 else ''}")
        veh = r.get("vehicle")
        of = "the unit" if veh == logic.TEMPLATE_ROOT else f"`{veh}`"
        out.append(f"{indent}- `{r.get('role')}` of {of}: " + ", ".join(bits))
        out += carried_maps_lines(r.get("maps"), indent + "  ")
    return out


def map_levels(pf: Dict[str, Any]) -> List[Dict[str, Any]]:
    """`pf` and every carried map record inside it, outermost first."""
    out = [pf]
    i = 0
    while i < len(out):
        out += [r for r in out[i].get("maps") or [] if isinstance(r, dict)]
        i += 1
    return out


def saved_tops(level: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The saved units of `level` (a prefab or a carried map record) that
    are part of no body and ride no other saved unit; one kept on a saved
    wreck counts."""
    units = [u for u in level.get("units") or [] if isinstance(u, dict)]
    ids = {u.get("id") for u in units}
    return [u for u in units if not u.get("part_of")
            and u.get("mounted_on") not in ids]


def record_height(rec: Dict[str, Any]) -> int:
    """How many levels of maps a record stands for (1 = no nested maps)."""
    return 1 + max((record_height(r) for r in rec.get("maps") or []
                    if isinstance(r, dict)), default=0)


def _relative_corpse(corpse: Dict[str, Any], ox: int, oy: int
                     ) -> Dict[str, Any]:
    """A corpse snapshot with its body's positions relative to (ox, oy)
    (the record's own cell is the prefab entry's dx / dy)."""
    c = copy.deepcopy(corpse)
    c.pop("x", None)
    c.pop("y", None)
    for body in [c.get("entity")] + list(c.get("parts") or []):
        if isinstance(body, dict):
            body.pop("map", None)
            for k, o in (("x", ox), ("y", oy)):
                if isinstance(body.get(k), int):
                    body[k] -= o
            bv = body.get("vars")
            if isinstance(bv, dict):
                Match._shift_snake_path_vars(bv, -ox, -oy)
    return c


def definition_entry(m: Match, lib: str, name: str) -> Any:
    """Match `m`'s own definition `name` of library `lib` as a prefab or a
    template stores it (JSON), None when it has none."""
    got = (getattr(m, lib, None) or {}).get(name)
    if got is None:
        return None
    if lib in ("tile_templates", "formula_functions"):
        return got.to_dict()
    if lib == "zone_definitions":
        return normalize_zone_def(got)
    return copy.deepcopy(got)


def _same_definition(lib: str, a: Any, b: Any) -> bool:
    if a is None or b is None:
        return False
    if lib == "zone_definitions":
        a, b = normalize_zone_def(a), normalize_zone_def(b)
    return a == b


def _names_in_data(node: Any, found: Set[Tuple[str, str]],
                   refs: Set[str]) -> None:
    """The definitions saved data names by its own fields: a tile's
    template, a zone's definition, statuses held and granted (#136, #290,
    items' included), what a lifetime turns into, a status's removes /
    blocked_by / suspended_by and its aura's zone definition; `refs` the
    partial templates it is built from."""
    if isinstance(node, list):
        for v in node:
            _names_in_data(v, found, refs)
        return
    if not isinstance(node, dict):
        return
    for k, v in node.items():
        if k == "_template" and isinstance(v, str):
            found.add(("tile_templates", v))
        elif k == "def" and isinstance(v, str):
            found.add(("zone_definitions", v))
        elif k == "expires_into" and isinstance(v, str):
            found.add(("zone_definitions", v))
            found.add(("tile_templates", v))
        elif k in ("status", "grants") and isinstance(v, dict):
            found.update(("status_definitions", str(n)) for n in v)
        elif k in ("removes", "blocked_by", "suspended_by"):
            toks = v if isinstance(v, list) else str(v or "").split(",")
            found.update(("status_definitions", str(t).strip())
                         for t in toks)
        elif k == STATUS_AURA_FIELD:
            spec = status_aura_spec(v)
            if spec is not None:
                found.add(("zone_definitions", spec["definition"]))
        elif k in (logic.TEMPLATE_MARKER, logic.TEMPLATE_LAYERS):
            refs.update(x for x in (v if isinstance(v, list) else [v])
                        if isinstance(x, str))
        if isinstance(v, (dict, list)):
            _names_in_data(v, found, refs)


def _names_in_text(m: Match, text: str, table: bool = False,
                   more: Any = None) -> Set[Tuple[str, str]]:
    """The definitions a stored text names: a formula's calls and the names
    in its known argument positions (the formula index's: table_roll('loot'),
    zone_place('fire', ...), a function handed to map_with), a status
    quoted anywhere (`status_apply(self, 'burn', ...)` through a local or
    a `cmd()` text), a table's `@sub` entries. `more`: definitions the
    match lacks whose names count too."""
    import formula_index
    out: Set[Tuple[str, str]] = set()
    got = formula_index.analyze(text, "table" if table else "exec")
    kinds = {v: k for k, v in _LIBRARY_KIND.items()}
    if got.error is None:
        out.update(("formula_functions", c.name) for c in got.calls)
        out.update((kinds[r.kind], r.value) for r in got.refs
                   if r.kind in kinds)
    elif not table:
        out.update(("formula_functions", fname)
                   for fname in [*m.formula_functions, *(more or {}).get(
                       "formula_functions", ())] if re.search(
                       rf"(?<![\w.]){re.escape(fname)}\s*\(", text))
    if not table:
        out.update(("status_definitions", sn)
                   for sn in [*m.status_definitions, *(more or {}).get(
                       "status_definitions", ())]
                   if _names_status(text, sn))
    return out


def collect_definitions(mgr: Any, m: Match, data: Dict[str, Any],
                        every: bool, before: Any = None
                        ) -> Dict[str, Dict[str, Any]]:
    """The definitions `data` (a prefab, a template) uses: those of the
    match the system lacks or holds differently, or with `every` all of
    them. A definition used can use more (a status's tick calling a
    `!func`, a table's `@sub` entries, a partial template the data is built
    on), so the search repeats until nothing new turns up. `before`: the
    definitions the data carried, whose copy stands in for one this match
    lacks."""
    sysobj = mgr.systems.get(m.system_name) if mgr is not None else None
    used: Dict[Tuple[str, str], Any] = {}
    partials: Set[str] = set()
    nodes: List[Tuple[Any, bool]] = [
        ({k: v for k, v in data.items() if k != "definitions"}, False)]
    # A carried map's default ground (#472) is a tile template by name.
    for lv in map_levels(data)[1:]:
        gvar = str((lv.get("map_var_names") or {}).get("map_ground_var")
                   or m.rules.get("map_ground_var", "ground"))
        g = (lv.get("vars") or {}).get(gvar)
        if isinstance(g, str):
            nodes.append(({"_template": g}, False))
    while nodes:
        node, table = nodes.pop()
        found: Set[Tuple[str, str]] = set()
        refs: Set[str] = set()
        texts: List[str] = []
        _names_in_data(node, found, refs)
        _strings(node, texts)
        for t in texts:
            found |= _names_in_text(m, t, table, before)
        for key in sorted(found):
            if key in used:
                continue
            entry = definition_entry(m, *key)
            if entry is None:
                entry = copy.deepcopy(((before or {}).get(key[0])
                                       or {}).get(key[1]))
            if entry is None:
                continue
            used[key] = entry
            nodes.append((logic.entry_body(entry) if key[0] == "tables"
                          else entry, key[0] == "tables"))
        for r in by_name(refs - partials):
            partials.add(r)
            pdata = m.partial_data(r)
            if isinstance(pdata, dict):
                nodes.append((pdata, False))
    out: Dict[str, Dict[str, Any]] = {}
    for lib in PREFAB_LIBRARIES:
        held = (mgr.system_library(sysobj, lib)
                if sysobj is not None else {})
        for (kind, name), entry in by_name(
                used.items(), key=lambda kv: kv[0]):
            if kind == lib and (every or not _same_definition(
                    lib, held.get(name), entry)):
                out.setdefault(lib, {})[name] = entry
    return out


def check_definitions(raw: Any, who: str) -> Dict[str, Dict[str, Any]]:
    """The `definitions` a prefab or a template carries, each entry checked
    as its own editor checks it; `who` leads every refusal."""
    from formula import check_table_text
    if not isinstance(raw, dict):
        raise VTTError(f"{who}: `definitions` must be an object.")
    out: Dict[str, Dict[str, Any]] = {}
    for lib, entries in raw.items():
        if lib not in PREFAB_LIBRARIES or not isinstance(entries, dict):
            raise VTTError(f"{who}: `definitions` holds "
                           + ", ".join(PREFAB_LIBRARIES) + " only.")
        kept: Dict[str, Any] = {}
        for ename, entry in entries.items():
            if lib == "tables":
                got = logic.entry_from_json(entry)
                if got is None:
                    raise VTTError(f"{who}: table `{ename}` must be its "
                                   f"entries as text.")
                logic.check_id("table name", ename)
                try:
                    check_table_text(ename, logic.entry_body(got),
                                     logic.entry_bodies(entries))
                except VTTError as ex:
                    raise VTTError(f"{who}: table `{ename}`: {ex}")
                kept[ename] = got
                continue
            if not isinstance(entry, dict):
                raise VTTError(f"{who}: definition "
                               f"`{lib}:{ename}` must be an object.")
            if lib == "tile_templates":
                entry = _check_tile_template(entry, "", ename, owner=who)
            elif lib == "formula_functions":
                entry = _check_formula_function(entry, "", ename, owner=who)
            elif lib == "status_definitions":
                _check_status_definition(entry, "", ename, owner=who)
            elif lib == "zone_definitions":
                entry = _check_zone_definition(entry, ename, who)
            kept[ename] = entry
        if kept:
            out[lib] = kept
    return out


def merge_definitions(m: Match, defs: Any
                      ) -> Tuple[List[Tuple[str, str]],
                                 List[Tuple[str, str]]]:
    """Carried definitions into the match: a missing one is added, one the
    match holds with other content stays the match's. Returns (added,
    differing), each as (library, name)."""
    added: List[Tuple[str, str]] = []
    differs: List[Tuple[str, str]] = []
    for lib in PREFAB_LIBRARIES:
        entries = (defs or {}).get(lib)
        for name, entry in (entries.items()
                            if isinstance(entries, dict) else ()):
            store = getattr(m, lib)
            if lib == "tile_templates":
                new: Any = logic.SpecialTileTemplate.from_dict(
                    dict(entry, name=name))
                flat = new.to_dict()
            elif lib == "formula_functions":
                new = logic.FormulaFunction.from_dict(dict(entry, name=name))
                flat = new.to_dict()
            elif lib == "zone_definitions":
                new = flat = normalize_zone_def(entry)
            else:
                new = flat = copy.deepcopy(entry)
            if name not in store:
                store[name] = new
                added.append((lib, name))
            elif not _same_definition(lib, definition_entry(m, lib, name),
                                      flat):
                differs.append((lib, name))
    return added, differs


def definitions_text(names: Iterable[Tuple[str, str]]) -> str:
    """`function `dmg`, status `burn``: (library, name) pairs in words."""
    return ", ".join(f"{LIBRARY_WORDS.get(lib, lib)} `{n}`"
                     for lib, n in names)


def _names_status(text: str, sname: str) -> bool:
    """Whether `text` names status `sname` as a quoted word (how formulas
    pass a status name to status_apply and the other status functions)."""
    return f"'{sname}'" in text or f'"{sname}"' in text


# ---- validation (import / load) ----------------------------------------------

# The keys of a carried map record (#509).
MAP_RECORD_KEYS = ("name", "role", "vehicle", "width", "height", "vars",
                   "map_var_names", "tiles", "corpses", "zones", "units",
                   "voids", "maps")
# How deep carried map records may nest in a file (a stamp or spawn checks
# the map_nesting_depth owner limit against the match itself).
_RECORD_DEPTH_MAX = 64


def check_prefab(raw: Any, name: str) -> Dict[str, Any]:
    """`raw` as a prefab, or a VTTError naming what is wrong. The shape is
    checked here; what a unit holds is checked when a stamp spawns it."""
    if not isinstance(raw, dict) or raw.get("kind") != "prefab":
        raise VTTError(f"Prefab `{name}` must be a JSON object with "
                       f"\"kind\": \"prefab\".")
    extra = sorted(set(raw) - set(_PREFAB_KEYS))
    if extra:
        raise VTTError(f"Prefab `{name}`: unknown key(s) "
                       + ", ".join(f"`{k}`" for k in extra) + ".")
    d = copy.deepcopy(raw)
    who = f"Prefab `{name}`"
    w, h = _checked_size(d, who)
    for key, typ in (("groups", dict), ("definitions", dict),
                     ("var_names", dict)):
        d.setdefault(key, typ())
        if not isinstance(d[key], typ):
            raise VTTError(f"{who}: `{key}` must be a "
                           f"{'list' if typ is list else 'object'}.")
    if not isinstance(d.get("system"), str) or not d["system"]:
        raise VTTError(f"{who}: `system` must name the game "
                       f"system it was made for.")
    d["definitions_all"] = bool(d.get("definitions_all"))
    if "tags" in d:
        d["tags"] = logic.checked_tag_list(d["tags"], f"{who} tags",
                                           engine_ok=True)
        if not d["tags"]:
            del d["tags"]
    ids: Set[str] = set()
    check_level(d, name, who, "the prefab", w, h, ids, 0)
    # Zone anchors and owners, and groups, may name a unit of any level.
    check_record_refs(d, who, ids, "the prefab")
    for g, members in d["groups"].items():
        if not isinstance(members, list) or any(i not in ids
                                                for i in members):
            raise VTTError(f"{who}: group `{g}` must list units "
                           f"of the prefab.")
    if "shares" in d:
        d["shares"] = logic.checked_share_records(d["shares"], who, ids)
        if not d["shares"]:
            del d["shares"]
    for key in ("group_data", "group_passives"):
        held = d.get(key, {})
        if not isinstance(held, dict) or not all(
                g in d["groups"] and isinstance(v, dict)
                for g, v in held.items()):
            raise VTTError(f"{who}: `{key}` must map groups of the prefab to "
                           f"objects.")
    for g, ps in (d.get("group_passives") or {}).items():
        for pid, rec in ps.items():
            if not isinstance(rec, dict):
                raise VTTError(f"{who}: group `{g}` passive `{pid}` must be "
                               f"an object.")
            Passive.from_dict({"id": pid, **rec})
    d["definitions"] = check_definitions(d["definitions"], who)
    return d


def check_record_refs(d: Dict[str, Any], who: str, ids: Set[str],
                      what: str) -> None:
    """After every level was checked: carried map records name their saved
    map once (a stamp follows stored coordinates naming it), and a zone's
    anchor or owner on any level is a unit saved somewhere in `d` (`ids`)."""
    rnames = [r["name"] for r in map_levels(d)[1:]]
    corpse_ids = {c[2] for lv in map_levels(d)
                  for c in lv.get("corpses") or []
                  if isinstance(c, list) and len(c) >= 3
                  and isinstance(c[2], str)}
    dup = by_name({n for n in rnames if rnames.count(n) > 1})
    if dup:
        raise VTTError(f"{who}: carried map name(s) "
                       + ", ".join(f"`{n}`" for n in dup)
                       + " are used twice.")
    for lv in map_levels(d):
        for zname, z in (lv.get("zones") or {}).items():
            if not isinstance(z, dict):
                continue
            if z.get("anchor") and z["anchor"] not in ids:
                raise VTTError(f"{who}: zone `{zname}` is anchored to "
                               f"`{z['anchor']}`, which isn't a unit of "
                               f"{what}.")
            if z.get("owner") is not None and z["owner"] not in ids \
                    and z["owner"] not in corpse_ids:
                raise VTTError(f"{who}: zone `{zname}` is owned by "
                               f"`{z['owner']}`, which isn't a unit or a "
                               f"corpse of {what}.")


def _checked_size(d: Dict[str, Any], who: str) -> Tuple[int, int]:
    w, h = d.get("width"), d.get("height")
    lim = int(logic.rule_max("max_grid_dimension") or 500)
    for k, v in (("width", w), ("height", h)):
        if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= lim:
            raise VTTError(f"{who}: {k} must be a whole number "
                           f"from 1 to {lim}.")
    return int(w), int(h)


def check_level(d: Dict[str, Any], name: str, who: str, where: str,
                w: int, h: int, ids: Set[str], depth: int,
                label: Optional[str] = None) -> None:
    """One level of a prefab, in place: the rectangle (`who` the prefab) or
    a carried map record (#509): its tiles, corpses, voids, units (ids
    unique across every level, collected in `ids`; part and mount links
    within the level, no link loops), zone cells, and its own carried map
    records, recursively. `where` names the level in unit errors."""
    def cell(dx: Any, dy: Any, what: str) -> None:
        if any(isinstance(v, bool) or not isinstance(v, int)
               for v in (dx, dy)) or not (0 <= dx < w and 0 <= dy < h):
            raise VTTError(f"{who}: {what} at ({dx},{dy}) is "
                           f"outside its {w}x{h} rectangle.")

    for key, typ in (("tiles", list), ("corpses", list), ("zones", dict),
                     ("units", list)):
        d.setdefault(key, typ())
        if not isinstance(d[key], typ):
            raise VTTError(f"{who}: `{key}` must be a "
                           f"{'list' if typ is list else 'object'}.")
    voids: Set[Tuple[int, int]] = set()
    if "voids" in d:
        if not isinstance(d["voids"], list):
            raise VTTError(f"{who}: `voids` must be a list of "
                           f"[dx, dy] cells.")
        for c in d["voids"]:
            if not (isinstance(c, list) and len(c) == 2):
                raise VTTError(f"{who}: a void entry is [dx, dy].")
            cell(c[0], c[1], "a void cell")
            voids.add((c[0], c[1]))
        if len(voids) >= w * h:
            raise VTTError(f"{who}: its voids leave no cell.")
        d["voids"] = sorted(([vx, vy] for vx, vy in voids),
                            key=lambda c: (c[1], c[0]))
        if not d["voids"]:
            del d["voids"]

    def not_void(dx: Any, dy: Any, what: str) -> None:
        if (dx, dy) in voids:
            raise VTTError(f"{who}: {what} at ({dx},{dy}) is on "
                           f"one of its void cells.")

    for t in d["tiles"]:
        if not (isinstance(t, list) and len(t) == 3 and isinstance(t[2], dict)):
            raise VTTError(f"{who}: a tile entry is [dx, dy, "
                           f"{{data}}].")
        cell(t[0], t[1], "a tile")
        not_void(t[0], t[1], "a tile")
        # What a tile write would store: a value the store limits accept
        # (depth, size), and a `facing` that names a direction (L31, L25).
        try:
            t[2] = logic._own_value(t[2])
            if logic.FACING_FIELD in t[2]:
                t[2][logic.FACING_FIELD] = logic.checked_facing_data(
                    logic.FACING_FIELD, t[2][logic.FACING_FIELD])
        except VTTError as ex:
            raise VTTError(f"{who}: the tile at ({t[0]},{t[1]}): "
                           f"{ex}")
    for c in d["corpses"]:
        if not (isinstance(c, list) and len(c) == 4 and isinstance(c[2], str)
                and isinstance(c[3], dict)
                and isinstance(c[3].get("entity"), dict)):
            raise VTTError(f"{who}: a corpse entry is [dx, dy, "
                           f"id, {{\"entity\": ...}}].")
        cell(c[0], c[1], f"corpse `{c[2]}`")
        not_void(c[0], c[1], f"corpse `{c[2]}`")
        # A corpse is read by the roster and rebuilt by a revive: its body
        # and parts must be units (a malformed one crashed `!list`).
        parts = c[3].get("parts", [])
        if not isinstance(parts, list):
            raise VTTError(f"{who}: corpse `{c[2]}`'s `parts` "
                           f"must be a list of units.")
        for u in [c[3]["entity"]] + parts:
            _check_unit_dict(u, name, f"corpse `{c[2]}`", label)
    level_ids: Set[str] = set()
    for u in d["units"]:
        if not isinstance(u, dict) or not isinstance(u.get("id"), str) \
                or not u["id"]:
            raise VTTError(f"{who}: every unit is an entity "
                           f"object with an `id`.")
        if u["id"] in ids:
            raise VTTError(f"{who}: unit id `{u['id']}` is used "
                           f"twice.")
        ids.add(u["id"])
        level_ids.add(u["id"])
        cell(u.get("x"), u.get("y"), f"unit `{u['id']}`")
        _check_unit_dict(u, name, where, label)
    by_id = {u["id"]: u for u in d["units"]}
    wrecks = {c[2] for c in d["corpses"]}
    for u in d["units"]:
        for link in ("part_of", "mounted_on"):
            if link == "mounted_on" and u.get(link) in wrecks:
                continue        # kept on the wreck of its vehicle
            if u.get(link) and u[link] not in level_ids:
                raise VTTError(f"{who}: unit `{u['id']}`'s "
                               f"{link} `{u[link]}` isn't a unit of "
                               f"{where}.")
    # A part, mount or snake link that leads back to its unit (a unit that
    # is its own part, two riding each other) stamps a body nothing can
    # move or take apart.
    for link in ("part_of", "mounted_on", "__follows"):
        for u in d["units"]:
            seen = [u["id"]]
            cur = u
            while True:
                nxt = (cur.get("vars") or {}).get(link) \
                    if link.startswith("__") else cur.get(link)
                if not isinstance(nxt, str) or nxt not in by_id:
                    break
                if nxt in seen:
                    raise VTTError(
                        f"{who}: the `{link}` links of "
                        + " -> ".join(f"`{i}`" for i in seen + [nxt])
                        + " form a loop.")
                seen.append(nxt)
                cur = by_id[nxt]
    for zname, z in d["zones"].items():
        if not isinstance(z, dict):
            raise VTTError(f"{who}: zone `{zname}` must be an "
                           f"object.")
        if not isinstance(z.get("cells", []), list):
            raise VTTError(f"{who}: zone `{zname}` cells are a "
                           f"list of [dx, dy] pairs.")
        for c in z.get("cells") or []:
            if not (isinstance(c, list) and len(c) == 2):
                raise VTTError(f"{who}: zone `{zname}` cells are "
                               f"[dx, dy] pairs.")
            cell(c[0], c[1], f"a cell of zone `{zname}`")
            not_void(c[0], c[1], f"a cell of zone `{zname}`")
        _check_grant_condition(z, f"{who}: zone `{zname}`")
        logic.check_sprite_effects(
            z.get(logic.SPRITE_EFFECTS_KEY),
            f"{who}: zone `{zname}`: `{logic.SPRITE_EFFECTS_KEY}`")
        _check_zone_looks(z, f"{who}: zone `{zname}`")
    if d.get("maps") is not None:
        check_map_records(d["maps"], name, who, where, by_id, ids, depth,
                          label)


def check_map_records(recs: Any, name: str, who: str, where: str,
                      vehicles: Dict[str, Dict[str, Any]], ids: Set[str],
                      depth: int, label: Optional[str] = None) -> None:
    """Carried map records (#509), in place: each names its saved map, a
    role (an id word, once per vehicle) and a vehicle among `vehicles`
    (saved id -> unit dict of the level holding it, never a body part),
    has a size, vars and map var names, and holds a level (check_level,
    its own records nested)."""
    if not isinstance(recs, list):
        raise VTTError(f"{who}: `maps` must be a list of carried map "
                       f"records.")
    if depth >= _RECORD_DEPTH_MAX:
        raise VTTError(f"{who}: its carried maps nest more than "
                       f"{_RECORD_DEPTH_MAX} deep.")
    roles: Set[Tuple[str, str]] = set()
    for rec in recs:
        if not isinstance(rec, dict):
            raise VTTError(f"{who}: a carried map record must be an "
                           f"object.")
        extra = sorted(set(rec) - set(MAP_RECORD_KEYS))
        rn = rec.get("name")
        if not isinstance(rn, str) or not rn:
            raise VTTError(f"{who}: every carried map record names the map "
                           f"it was saved from (`name`).")
        rwho = f"{who}, carried map `{rn}`"
        if extra:
            raise VTTError(f"{rwho}: unknown key(s) "
                           + ", ".join(f"`{k}`" for k in extra) + ".")
        role = rec.get("role")
        if not isinstance(role, str) or not logic.ID_RE.fullmatch(role):
            raise VTTError(f"{rwho}: `role` must be an id word (letters, "
                           f"digits, `_` and `-`).")
        veh = rec.get("vehicle")
        if not isinstance(veh, str) or veh not in vehicles:
            raise VTTError(f"{rwho}: its vehicle `{veh}` isn't a unit of "
                           f"{where}.")
        if vehicles[veh].get("part_of"):
            raise VTTError(f"{rwho}: its vehicle `{veh}` is a body part; a "
                           f"map is carried by the unit a part belongs to.")
        if (veh, role) in roles:
            raise VTTError(f"{rwho}: `{veh}` carries two maps as `{role}`.")
        roles.add((veh, role))
        rw, rh = _checked_size(rec, rwho)
        if not isinstance(rec.get("vars", {}), dict):
            raise VTTError(f"{rwho}: `vars` must be an object.")
        try:
            rec["vars"] = logic._own_value(rec.get("vars") or {})
        except VTTError as ex:
            raise VTTError(f"{rwho}: its vars: {ex}")
        mvn = rec.get("map_var_names", {})
        if not isinstance(mvn, dict) or any(
                k not in logic.MAP_VAR_NAME_RULES or not isinstance(v, str)
                for k, v in mvn.items()):
            raise VTTError(f"{rwho}: `map_var_names` maps map-var-name "
                           f"rules to var names.")
        check_level(rec, name, rwho, f"carried map `{rn}`", rw, rh, ids,
                    depth + 1, label)


def _check_grant_condition(z: Dict[str, Any], who: str) -> None:
    """A carried zone's / definition's `grant_condition` parses as an
    expression, as `!zone grant_condition` requires (L42: a stamp placed
    `hp < 007`, which the formula engine refuses and the native reading
    took)."""
    cond = z.get("grant_condition")
    if not isinstance(cond, str) or not cond.strip():
        return
    try:
        ast.parse(cond, mode="eval")
    except SyntaxError as ex:
        raise VTTError(f"{who}: its grant_condition doesn't parse "
                       f"({ex.msg}).")


def _check_zone_definition(entry: Dict[str, Any], ename: str,
                           who: str) -> Dict[str, Any]:
    """A carried zone definition (a prefab's, an imported system's) in its
    stored shape, holding what `!zone def` would store."""
    logic.check_zone_def_name(ename)
    where = f"{who}: zone definition `{ename}`"
    _check_grant_condition(entry, where)
    logic.check_sprite_effects(entry.get(logic.SPRITE_EFFECTS_KEY),
                               f"{where}: `{logic.SPRITE_EFFECTS_KEY}`")
    _check_zone_looks(entry, where)
    if entry.get(logic.ZONE_SHAPE_KEY) is not None:
        try:
            logic.checked_zone_shape(entry[logic.ZONE_SHAPE_KEY])
        except VTTError as ex:
            raise VTTError(f"{where}: {ex}")
    return logic.normalize_zone_def(entry)


def _check_zone_looks(z: Dict[str, Any], who: str) -> None:
    """A carried zone's, zone definition's or tile template's `looks`
    (#264) is a list `!zone looks` would take, its conditions parsing as
    expressions."""
    looks = z.get(logic.LOOKS_KEY)
    if looks is None:
        return
    problem = logic.check_looks(looks)
    if problem:
        raise VTTError(f"{who}: {problem}")
    for i, ent in enumerate(looks, 1):
        cond = ent.get("condition")
        if isinstance(cond, str) and cond.strip():
            try:
                ast.parse(cond, mode="eval")
            except SyntaxError as ex:
                raise VTTError(f"{who}: look {i}'s condition doesn't parse "
                               f"({ex.msg}).")


def _check_unit_dict(u: Any, name: str, where: str,
                     label: Optional[str] = None) -> None:
    """A saved unit (a prefab unit, a corpse's body or part) the engine can
    read back: an id, a name, numeric x / y, vars and statuses as objects,
    and Entity.from_dict accepting it. `label` names the library entry
    (default `Prefab `<name>``)."""
    label = label or f"Prefab `{name}`"
    if not isinstance(u, dict) or not isinstance(u.get("id"), str) \
            or not u["id"]:
        raise VTTError(f"{label}: every unit of {where} is an "
                       f"entity object with an `id`.")
    who = f"{label}: unit `{u['id']}` of {where}"
    if not isinstance(u.get("name"), str):
        raise VTTError(f"{who} has no `name`.")
    for k in ("x", "y"):
        if isinstance(u.get(k), bool) or not isinstance(u.get(k), int):
            raise VTTError(f"{who}: `{k}` must be a whole number.")
    for k in ("vars", "status", "passives", "clamps"):
        if k in u and not isinstance(u[k], dict):
            raise VTTError(f"{who}: `{k}` must be an object.")
    # Links name a unit by id, and a unit or corpse remembers its var names
    # as text: a list there crashed a revive, a render or the next load
    # (S10, S12, L31).
    for k in ("part_of", "mounted_on", "mount_slot"):
        if u.get(k) is not None and not isinstance(u[k], str):
            raise VTTError(f"{who}: `{k}` must be text (an id) or absent.")
    if "var_names" in u:
        u["var_names"] = logic.check_var_names_field(u["var_names"], who)
    logic.check_size_var(u.get("vars"), u.get("var_names"), who)
    for cpath in (u.get("clamps") or {}):
        err = logic.derived_clamp_error(cpath, u.get("var_names"))
        if err:
            raise VTTError(f"{who}: can't clamp {err}")
    f = u.get("facing")
    if f is not None and (not isinstance(f, str)
                          or f not in logic.FACING_VECTORS):
        raise VTTError(f"{who}: facing `{f}` isn't a direction.")
    try:
        Entity.from_dict(dict(u, map=None))
    except Exception as ex:  # noqa: BLE001 - any shape error
        raise VTTError(f"{who} isn't a unit: {ex}")


def _check_tile_template(entry: Dict[str, Any], name: str,
                         tname: str, owner: Optional[str] = None
                         ) -> Dict[str, Any]:
    """A carried tile template as `!tile def` would hold it: `data` an
    object the store accepts (its facing a direction), `hooks` tile hook
    names mapped to formula text, tags that parse. A number as `data`
    crashed every `!map` of the match it was stamped into (S13)."""
    who = f"{owner or f'Prefab `{name}`'}: tile template `{tname}`"
    data = entry.get("data", {})
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise VTTError(f"{who}: `data` must be an object.")
    hooks = entry.get("hooks", {})
    if hooks is None:
        hooks = {}
    if not isinstance(hooks, dict) or any(
            not isinstance(k, str) or not isinstance(v, str)
            for k, v in hooks.items()):
        raise VTTError(f"{who}: `hooks` maps hook names to formula text.")
    unknown = sorted(k for k in hooks if k not in logic.TILE_HOOK_NAMES)
    if unknown:
        raise VTTError(f"{who}: unknown hook(s) {', '.join(unknown)}.")
    # Status grants (#290), checked as `!tile def grant` stores them.
    grants = entry.get("grants")
    if grants is not None:
        if not isinstance(grants, dict):
            raise VTTError(f"{who}: `grants` maps statuses to "
                           f"{{level, data, linger}}.")
        try:
            for st, g in grants.items():
                logic.check_zone_grant(st, g)
        except VTTError as ex:
            raise VTTError(f"{who}: {ex}")
    if entry.get("grant_bodies") not in (None, *logic.ZONE_GRANT_BODIES):
        raise VTTError(f"{who}: grant_bodies is root or all.")
    if entry.get("grant_condition") is not None and \
            not isinstance(entry["grant_condition"], str):
        raise VTTError(f"{who}: grant_condition must be text.")
    logic.check_sprite_effects(data.get(logic.SPRITE_EFFECTS_KEY),
                               f"{who}: `{logic.SPRITE_EFFECTS_KEY}`")
    _check_zone_looks(data, who)
    try:
        data = logic._own_value(data)
        if logic.FACING_FIELD in data:
            data[logic.FACING_FIELD] = logic.checked_facing_data(
                logic.FACING_FIELD, data[logic.FACING_FIELD])
        out = logic.SpecialTileTemplate.from_dict(
            dict(entry, name=tname, data=data, hooks=hooks)).to_dict()
    except VTTError as ex:
        raise VTTError(f"{who}: {ex}")
    return out


def _check_formula_function(entry: Dict[str, Any], name: str,
                            fname: str, owner: Optional[str] = None
                            ) -> Dict[str, Any]:
    """A carried formula function as `!func def` would hold it: named by
    its key, a list of parameter names `check_formula_function` accepts,
    a body of text (L34)."""
    who = f"{owner or f'Prefab `{name}`'}: function `{fname}`"
    if entry.get("name", fname) != fname:
        raise VTTError(f"{who}: its `name` must be `{fname}`, the key it "
                       f"is stored under.")
    params = entry.get("params", [])
    if params is None:
        params = []
    if not isinstance(params, list):
        raise VTTError(f"{who}: `params` must be a list of names.")
    body = entry.get("body")
    if not isinstance(body, str) or not body.strip():
        raise VTTError(f"{who}: `body` must be formula text.")
    defaults = entry.get("defaults") or {}
    if not isinstance(defaults, dict):
        raise VTTError(f"{who}: `defaults` must map parameter names to "
                       f"values.")
    try:
        logic.check_formula_function(fname, params, defaults)
    except VTTError as ex:
        raise VTTError(f"{who}: {ex}")
    out = {"name": fname, "params": list(params), "body": body}
    if defaults:
        out["defaults"] = logic._own_value(defaults)
    if entry.get("description") not in (None, ""):
        try:
            out["description"] = logic.checked_description(
                entry["description"])
        except VTTError as ex:
            raise VTTError(f"{who}: {ex}")
    return out


# The values a status definition's fields take (`!status stack|when|...`).
# The engine's own lists: a copy here refused `layered_sum` (#625), so a
# prefab carrying such a status couldn't be stamped or loaded.
_STATUS_STACK_MODES = logic.STACK_MODES
_STATUS_TICK_WHENS = logic.STATUS_TICK_WHENS


def _check_status_definition(entry: Dict[str, Any], name: str,
                             sname: str, level: Optional[str] = None,
                             owner: Optional[str] = None) -> None:
    """A carried status definition holds what `!status` would store: a
    stack mode and tick time it knows, a whole max_level, formulas and
    hooks as text, tags and tag filters that parse."""
    who = f"{owner or f'Prefab `{name}`'}: status definition `{sname}`" + (
        f" level `{level}`" if level else "")
    if level is None:
        logic.check_status_name(sname)
    if entry.get("stack") not in (None, "", *_STATUS_STACK_MODES):
        raise VTTError(f"{who}: stack must be one of "
                       f"{', '.join(_STATUS_STACK_MODES)}.")
    if entry.get("tick_when") not in (None, "", *_STATUS_TICK_WHENS):
        raise VTTError(f"{who}: tick_when must be one of "
                       f"{', '.join(_STATUS_TICK_WHENS)}.")
    ml = entry.get("max_level")
    if ml is not None and (isinstance(ml, bool) or not isinstance(ml, int)
                           or ml < 0):
        raise VTTError(f"{who}: max_level must be a whole number >= 0.")
    md = entry.get("max_duration")
    if md is not None and (isinstance(md, bool) or not isinstance(md, int)
                           or md < 0):
        raise VTTError(f"{who}: max_duration must be a whole number >= 0.")
    for k in ("tick", "display", logic.STATUS_VISIBILITY_FIELD,
              *(f for _r, f in logic.STATUS_LINE_KINDS.values())):
        if entry.get(k) is not None and not isinstance(entry[k], str):
            raise VTTError(f"{who}: `{k}` must be text.")
    if entry.get("glyph") not in (None, "") and \
            logic.glyph_problem(entry["glyph"]):
        raise VTTError(f"{who}: `glyph`: "
                       f"{logic.glyph_problem(entry['glyph'])}.")
    if entry.get("color") not in (None, "") and \
            not logic.color_ok(entry["color"]):
        raise VTTError(f"{who}: `color` must be a colour: "
                       f"{logic.COLOR_GRAMMAR_TEXT}.")
    if entry.get("ascii_color") not in (None, "") and \
            logic.text_color_name(entry["ascii_color"]) is None:
        raise VTTError(f"{who}: `ascii_color` must be a text colour name.")
    dp = entry.get("display_priority")
    if dp is not None and (isinstance(dp, bool)
                           or not isinstance(dp, (int, float))):
        raise VTTError(f"{who}: `display_priority` must be a number.")
    for k in (logic.SPRITE_EFFECTS_KEY, logic.OVERLAY_EFFECTS_KEY):
        logic.check_sprite_effects(entry.get(k), f"{who}: `{k}`")
    # Passives (#411) and actions (#412) the status holds.
    held = entry.get(logic.PASSIVES_KEY)
    if held is not None:
        if not isinstance(held, dict):
            raise VTTError(f"{who}: `passives` must be an object of "
                           f"id -> {{when, formula, ...}}.")
        for pid, rec in held.items():
            problem = logic.held_passive_spec(str(pid), rec)[1]
            if problem:
                raise VTTError(f"{who}: passive `{pid}` {problem}.")
    for k, choices in (("resist_affects", logic.RESIST_AFFECTS),
                       ("resist_rounding", logic.RESIST_ROUNDINGS),
                       ("on_transform", logic.TRANSFORM_STATUS_FLAGS),
                       ("if_source_lost", logic.STATUS_SOURCE_LOST_MODES),
                       ("duration_mode", logic.STATUS_DURATION_MODES),
                       ("duration_when", logic.STATUS_TICK_WHENS),
                       ("suppressed_countdown", logic.SUPPRESSED_COUNTDOWNS),
                       (logic.TEAM_WRITE_FIELD, logic.TEAM_WRITE_MODES),
                       (logic.STATUS_DEATH_FIELD, logic.STATUS_DEATH_MODES)):
        if entry.get(k) is not None and entry[k] not in choices:
            raise VTTError(f"{who}: `{k}` must be one of "
                           f"{', '.join(choices)}.")
    hooks = entry.get("hooks", {})
    if not isinstance(hooks, dict) or any(
            k not in logic.STATUS_DEF_HOOKS.values() or not isinstance(v, str)
            for k, v in hooks.items()):
        raise VTTError(f"{who}: `hooks` maps "
                       + ", ".join(logic.STATUS_DEF_HOOKS.values())
                       + " to formula text.")
    if "data" in entry and not isinstance(entry["data"], dict):
        raise VTTError(f"{who}: `data` must be an object.")
    try:
        if "tags" in entry:
            entry["tags"] = logic.normalize_tags(entry["tags"])
        for k in ("removes", "blocked_by"):
            v = entry.get(k)
            toks = (v if isinstance(v, list)
                    else str(v).split(",") if v else [])
            for t in toks:
                t = str(t).strip()
                if t.startswith("tag:"):
                    logic.check_tag_filter(t[4:])
        for k in logic.ACTION_RESTRICTION_FIELDS:
            if k in entry and k.endswith("_tag"):
                logic.check_tag_filter(entry[k])
        for k in logic.ACTION_SOURCE_FIELDS:
            v = entry.get(k)
            if v not in (None, True, False) and not (
                    isinstance(v, str) and v.strip().lower()
                    in logic.EVERY_ACTION_WORDS):
                logic.check_tag_filter(v)
    except VTTError as ex:
        raise VTTError(f"{who}: {ex}")
    # Per-level entries (#259): level specs, and the fields an entry may
    # set, checked as the definition's own.
    levels = entry.get(logic.STATUS_LEVELS_FIELD)
    if levels is None or level is not None:
        return
    if not isinstance(levels, dict):
        raise VTTError(f"{who}: `levels` must be an object.")
    for spec, lent in levels.items():
        try:
            logic.check_level_spec(spec)
        except VTTError as ex:
            raise VTTError(f"{who}: {ex}")
        if not isinstance(lent, dict):
            raise VTTError(f"{who}: level `{spec}` must be an object.")
        bad = sorted(k for k in lent if k in logic.STATUS_LEVEL_EXCLUDED)
        if bad:
            raise VTTError(f"{who}: level `{spec}` can't set "
                           f"{', '.join(bad)}.")
        _check_status_definition(lent, name, sname, spec, owner)


# ---- geometry -----------------------------------------------------------------

class Turn:
    """The flip, then quarter turns clockwise, a stamp applies to a W x H
    prefab (0-based cells)."""

    def __init__(self, w: int, h: int, rotate: int = 0,
                 flip: Optional[str] = None) -> None:
        if rotate not in (0, 90, 180, 270):
            raise VTTError("rotate= takes 0, 90, 180 or 270 (degrees "
                           "clockwise).")
        if flip not in (None, "h", "v"):
            raise VTTError("flip= takes h (left-right) or v (top-bottom).")
        self.w, self.h, self.steps, self.flip = w, h, rotate // 90, flip

    @property
    def size(self) -> Tuple[int, int]:
        return (self.h, self.w) if self.steps % 2 else (self.w, self.h)

    def point(self, x: int, y: int) -> Tuple[int, int]:
        w, h = self.w, self.h
        if self.flip == "h":
            x = w - 1 - x
        elif self.flip == "v":
            y = h - 1 - y
        for _ in range(self.steps):
            x, y, w, h = h - 1 - y, x, h, w
        return x, y

    def rect(self, x: int, y: int, rw: int, rh: int
             ) -> Tuple[int, int, int, int]:
        """The rectangle (x, y, rw, rh) after the turn, as (x, y, w, h)."""
        a = self.point(x, y)
        b = self.point(x + rw - 1, y + rh - 1)
        return (min(a[0], b[0]), min(a[1], b[1]),
                abs(a[0] - b[0]) + 1, abs(a[1] - b[1]) + 1)

    def facing(self, f: Any) -> Any:
        if not isinstance(f, str) or not f:
            return f
        if self.flip == "h":
            f = Match._MIRROR_H.get(f, f)
        elif self.flip == "v":
            f = Match._MIRROR_V.get(f, f)
        for _ in range(self.steps * 2):
            f = rotate_direction(f, clockwise=True, eight_way=True)
        return f

    @property
    def swaps(self) -> bool:
        return self.steps % 2 == 1

    def path_vars(self, vars_: Dict[str, Any]) -> None:
        """Turn a snake head's trail cells (relative to the prefab)."""
        path = vars_.get("__seg_path")
        if isinstance(path, list):
            vars_["__seg_path"] = [list(self.point(p[0], p[1]))
                                   if isinstance(p, list) and len(p) == 2
                                   and all(isinstance(v, int) for v in p)
                                   else p for p in path]
        last = vars_.get("__seg_last")
        if isinstance(last, (list, tuple)) and len(last) == 2 \
                and all(isinstance(v, int) for v in last):
            vars_["__seg_last"] = list(self.point(last[0], last[1]))


def _var_name(d: Dict[str, Any], pf: Dict[str, Any], m: Match,
              rule: str) -> str:
    vn = d.get("var_names") if isinstance(d.get("var_names"), dict) else {}
    return str(vn.get(rule) or (pf.get("var_names") or {}).get(rule)
               or m.rules.get(rule))


def _dims(d: Dict[str, Any], pf: Dict[str, Any], m: Match) -> Tuple[int, int]:
    """A saved unit's (or corpse body's) footprint (w, h)."""
    vars_ = d.get("vars") if isinstance(d.get("vars"), dict) else {}
    out = []
    for rule in _FOOTPRINT_RULES:
        try:
            out.append(max(1, int(vars_.get(_var_name(d, pf, m, rule), 1))))
        except (TypeError, ValueError):
            out.append(1)
    return out[0], out[1]


def _turn_body(d: Dict[str, Any], pf: Dict[str, Any], m: Match,
               turn: Turn) -> None:
    """Turn one saved unit / corpse body in place: its anchor, footprint,
    facing and snake trail."""
    w, h = _dims(d, pf, m)
    x, y = int(d.get("x", 0)), int(d.get("y", 0))
    nx, ny, _nw, _nh = turn.rect(x, y, w, h)
    d["x"], d["y"] = nx, ny
    if "facing" in d:
        d["facing"] = turn.facing(d["facing"])
    vars_ = d.get("vars")
    if isinstance(vars_, dict):
        if turn.swaps:
            wv = _var_name(d, pf, m, "footprint_width_var")
            hv = _var_name(d, pf, m, "footprint_height_var")
            a, b = vars_.get(wv), vars_.get(hv)
            for k, v in ((wv, b), (hv, a)):
                if v is None:
                    vars_.pop(k, None)
                else:
                    vars_[k] = v
        turn.path_vars(vars_)


# ---- stamping -----------------------------------------------------------------

def _mint(base: str, taken: Set[str]) -> str:
    """An id from `base` that `taken` doesn't hold: `base`, `base2`, ...
    (Match.mint_entity_id's rule, over a given taken set)."""
    base = "".join(ch for ch in str(base).strip().lower().replace(" ", "_")
                   if ch.isalnum() or ch in ("_", "-")) or "unit"
    if base not in taken and base not in logic.RESERVED_IDS \
            and not logic.unreachable_id(base):
        return base
    n = 2
    while logic.numbered_id(base, n) in taken:
        n += 1
    return logic.numbered_id(base, n)


def _keep_or_mint(oid: str, taken: Set[str]) -> str:
    """`oid` itself when free and usable as an id, else one minted from it."""
    if (oid not in taken and logic.ID_RE.fullmatch(oid)
            and not logic.unreachable_id(oid) and oid not in logic.RESERVED_IDS):
        return oid
    return _mint(_id_base(oid), taken)


def _id_base(oid: str) -> str:
    """The minting base of a saved id: its counter dropped (`orc3` stamps as
    `orc`, `orc2`, ...; `herot2_3` as `herot2`, `herot2_2`, ...; `orc_3` as
    `orc`, where it stamped as `orc_`)."""
    base = re.sub(r"[_-]?\d+$", "", oid)
    return base or oid


def system_allows(mgr: Any, m: Match, pf: Dict[str, Any]) -> Optional[str]:
    """None when `pf` may be stamped into `m` (§8), else the refusal."""
    if pf.get("definitions_all"):
        return None
    want = pf.get("system")
    sysobj = mgr.systems.get(m.system_name)
    chain = [s.name for s in mgr.system_chain(sysobj)] if sysobj else []
    if want in chain:
        return None
    return (f"This prefab was made for game system `{want}`, and match "
            f"`{m.id}` runs on `{m.system_name}`"
            + (f" (inheriting from {', '.join(f'`{c}`' for c in chain[:-1])})"
               if len(chain) > 1 else "")
            + ". It can be stamped on that system or one inheriting from "
              "it; a prefab saved with `definitions=all` goes anywhere.")


def replace_victims(m: Match, mp: Map, x: int, y: int, w: int, h: int
                    ) -> Tuple[List[str], List[str]]:
    """What a replace stamp over (x, y, w, h) of `mp` removes: the units
    whose body covers a cell of it (whole bodies, riders included, as top
    ids) and the corpses lying in it."""
    def inside(cx: int, cy: int) -> bool:
        return x <= cx < x + w and y <= cy < y + h
    tops: List[str] = []
    seen: Set[str] = set()
    for e in by_name(m.entities.values(), key=lambda e: e.id):
        if e.map != mp.name or e.id in seen:
            continue
        top = m.body_root(e)
        while top.mounted_on and top.mounted_on in m.entities:
            top = m.body_root(m.entities[top.mounted_on])
        if top.id in seen:
            continue
        tree = _body_tree(m, top)
        if any(inside(*c) for u in tree for c in _unit_cells(m, u)):
            tops.append(top.id)
            seen |= {u.id for u in tree}
    corpses = [cid for cx, cy, cid, _c in m.all_corpses(mp)
               if inside(cx, cy)]
    return tops, by_name(corpses)


class NeedsConfirm(VTTError):
    """A replace stamp that would delete things, run without `confirm`."""


def edge_filler(mgr: Any, m: Match, mp: Map, name: str, pf: Dict[str, Any]
                ) -> Callable[[int, int, int, int], Dict[str, Any]]:
    """The `fill` of Match.shift_map (#730): prefab `name` stamped at the top
    left of the edge a scroll freed, which it has to fit."""
    def fill(x: int, y: int, w: int, h: int) -> Dict[str, Any]:
        pw, ph = int(pf["width"]), int(pf["height"])
        if pw > w or ph > h:
            raise VTTError(f"Prefab `{name}` is {pw}x{ph}, and the scroll "
                           f"frees {w}x{h} cells: scroll further, or save a "
                           f"smaller one.")
        return stamp_prefab(mgr, m, name, pf, x, y, mp)
    return fill


def stamp_prefab(mgr: Any, m: Match, name: str, pf: Dict[str, Any], x: int,
                 y: int, mp: Map, mode: Optional[str] = None,
                 rotate: int = 0, flip: Optional[str] = None,
                 team: Optional[str] = None, confirm: bool = False,
                 carve: Optional[bool] = None,
                 prefix: Optional[str] = None) -> Dict[str, Any]:
    """Stamp prefab `pf` (named `name`) with its top-left cell at (x, y) of
    map `mp`. All or nothing: any refusal leaves the match as it was.
    Returns {"units": new root ids, "all_units", "zones": new zone names,
    "renamed": {saved zone: new name}, "log": lines, "notes": ⚠️ lines}.
    A replace stamp that deletes something raises NeedsConfirm (its text
    lists what goes) unless `confirm`. The prefab's void cells carve the
    map (its rectangle takes the prefab's shape) when `carve`, by default
    in replace mode; otherwise the map's shape stays and content landing
    on one of its voids refuses the stamp. `prefix` (#646) names each
    stamped zone `<prefix>_<saved name>`, refusing the whole stamp when
    any such name is taken (no minted `gate2`)."""
    from action import _rollback_match
    mode = mode or str(m.rules.get("prefab_stamp_mode", "overlay"))
    if mode not in STAMP_MODES:
        raise VTTError(f"mode= takes {', '.join(STAMP_MODES)}.")
    refusal = system_allows(mgr, m, pf)
    if refusal:
        raise VTTError(refusal)
    turn = Turn(int(pf["width"]), int(pf["height"]), rotate, flip)
    W, H = turn.size
    if carve is None:
        carve = mode == "replace"
    if not (mp.in_rect(x, y) and mp.in_rect(x + W - 1, y + H - 1)):
        raise VTTError(f"Prefab `{name}` is {W}x{H}"
                       + (" turned" if turn.steps or turn.flip else "")
                       + f": placed at ({x},{y}) it reaches past the "
                         f"{mp.size_text()} map `{mp.name}`.")
    victims: List[str] = []
    gone_corpses: List[str] = []
    if mode == "replace":
        victims, gone_corpses = replace_victims(m, mp, x, y, W, H)
        if (victims or gone_corpses) and not confirm:
            bits = []
            unseen = m.unseen_names(victims, gone_corpses)
            if victims:
                bits.append("units " + m.view_names_text(victims, unseen)
                            + " (with their parts and riders)")
            if gone_corpses:
                bits.append("the corpses of " + m.view_names_text(
                    gone_corpses, unseen))
            raise NeedsConfirm(
                f"A replace stamp of `{name}` at ({x},{y}) clears its "
                f"{W}x{H} rectangle first, deleting " + " and ".join(bits)
                + ". Run it again with `confirm` to go ahead.")

    stamped_voids = {(x + p[0], y + p[1]) for p in
                     (turn.point(c[0], c[1]) for c in pf.get("voids") or [])}
    if not carve:
        _check_void_landing(m, mp, pf, turn, x, y, name)

    units = [copy.deepcopy(u) for u in pf.get("units") or []]
    for u in units:
        _turn_body(u, pf, m, turn)

    # New ids: a unit keeps its saved id while that is free; a part named
    # after its root takes the root's new id as its prefix (`orc_head` of
    # `orc` -> `orc2_head`); anything else mints from its saved id without
    # its counter (`orc3` -> `orc`, `orc2`, ...).
    victim_ids: Set[str] = set()
    for v in victims:
        victim_ids |= {u.id for u in _body_tree(m, m.entities[v])}
    idmap: Dict[str, str] = {}
    minted: Set[str] = set()
    # Ids the units a replace removes hold are free for the stamp's own.
    free_taken = (m._taken_entity_ids() | m._planned_ids) - victim_ids

    assign_ids(units, idmap, free_taken, minted)
    # Carried maps (#509): new ids for the units on them, each map's new
    # name, and the limits, before anything changes.
    plan = plan_records(m, mp, pf, idmap, free_taken, minted,
                        f"Prefab `{name}`", f"prefab `{name}`")
    if plan:
        pf = copy.deepcopy(pf)
        names = {rec_name: new for rec_name, new in
                 ((r.get("name"), n) for r, n in plan)}
        logic.remap_map_coords({k: v for k, v in pf.items()
                                if k != "definitions"}, names)
        logic.remap_map_coords(units, names)
        plan = list(zip([r for r in map_levels(pf)[1:]],
                        [n for _r, n in plan]))

    # Placement pre-check: every unit standing on its own cells must fit
    # on the map and on cells no unit outside the replaced ones holds.
    blockers: List[str] = []
    for u in units:
        located = (not u.get("part_of")) or (u.get("vars") or {}).get(
            "__part_located")
        if u.get("mounted_on") or not located:
            continue
        uv = u.get("vars") or {}
        w, h = _dims(u, pf, m)
        for dy in range(h):
            for dx in range(w):
                cx, cy = x + u["x"] + dx, y + u["y"] + dy
                if carve and mp.in_rect(cx, cy) \
                        and (cx, cy) not in stamped_voids:
                    pass                  # the carve makes it a cell
                elif not mp.in_bounds(cx, cy):
                    raise VTTError(f"Stamped unit `{idmap[u['id']]}` would "
                                   + ("land on a void cell"
                                      if mp.in_rect(cx, cy) else
                                      "reach past the map")
                                   + f" at ({cx},{cy}).")
                if uv.get("__cell_stackable"):
                    continue
                if mode != "replace":
                    occ = m.cell_occupant(cx, cy, tuple(victim_ids), mp)
                    if occ is not None:
                        occ = m.body_root(m.entities[occ]).id
                        if occ not in blockers:
                            blockers.append(occ)
    if blockers:
        raise VTTError(f"Prefab `{name}` can't be stamped at ({x},{y}): "
                       + m.units_named_text(blockers)
                       + " stand(s) where its units go. Move them, stamp "
                         "elsewhere, or use `mode=replace`.")
    inner_units = sum(len(r.get("units") or []) for r, _n in plan)
    m.check_unit_room(len(units) + inner_units - len(
        [i for i in victim_ids if i in m.entities]), f"prefab `{name}`")

    if prefix is not None:
        taken_z = set(m.zone_names())
        clash = []
        for zname in by_name(pf.get("zones") or {}):
            nz = f"{prefix}_{zname}"
            logic.check_zone_name(nz)
            if nz in taken_z:
                clash.append(nz)
        if clash:
            raise VTTError(
                f"Prefab `{name}` can't be stamped with prefix=`{prefix}`: "
                f"zone(s) " + ", ".join(f"`{c}`" for c in clash)
                + " already exist. Choose another prefix, or rename or "
                  "remove them.")

    unseen = m.unseen_names(victims)
    pre = m.to_dict(include_history=False)
    log: List[str] = []
    notes: List[str] = []
    renamed: Dict[str, str] = {}
    new_zones: List[str] = []
    made_maps: List[str] = []
    # The planned ids stay free for the units they name while the stamp
    # runs (L132: an on_entity_spawned summon took one and refused it).
    planning = m.planned_ids(idmap.values())
    planning.__enter__()
    # What the stamp's hooks surface goes with a refused stamp.
    surfaced = m._surface_mark()
    try:
        if mode == "replace":
            _clear_rect(m, mp, x, y, W, H, victims, log)
        if carve:
            rect = {(cx, cy) for cx in range(x, x + W)
                    for cy in range(y, y + H)}
            want = (mp.voids - rect) | stamped_voids
            if want != mp.voids:
                _, vlog = m.set_voids(mp, want, confirm=True)
                log.extend(vlog)
        brought, differs = merge_definitions(m, pf.get("definitions"))
        if brought:
            notes.append(f"📘 Brought {definitions_text(brought)} to this "
                         f"match.")
        if differs:
            notes.append("⚠️ The match already has its own "
                         + definitions_text(differs)
                         + (", which differs from the prefab's; the match's "
                            "is kept." if len(differs) == 1 else
                            ", which differ from the prefab's; the match's "
                            "are kept."))
        # Arrival hooks (#557): the stamped units' once all of them and the
        # zones stand, before prefab_stamped; the stamped zones' on the
        # units already there.
        with m.held_arrivals(log):
            _stamp_tiles(m, mp, pf, turn, x, y, mode, notes)
            _stamp_corpses(m, mp, pf, turn, x, y, idmap, notes)
            roots = _spawn_units(m, mp, pf, units, idmap, x, y, team, log)
            new_zones = _stamp_zones(m, mp, pf, turn, x, y, idmap, renamed,
                                     notes, prefix)
            for rec, new in plan:
                made_maps.append(new)
                new_zones += build_record(m, pf, rec, new, idmap, team, log,
                                          notes)
            for g, members in (pf.get("groups") or {}).items():
                # A group that already holds data or passives keeps its own.
                if members and not m.group_data.get(g) \
                        and not m.group_passives.get(g):
                    new_data = (pf.get("group_data") or {}).get(g)
                    if new_data:
                        m.group_data[g] = copy.deepcopy(new_data)
                    recs = (pf.get("group_passives") or {}).get(g)
                    if recs:
                        m.group_passives[g] = {
                            pid: Passive.from_dict(rec)
                            for pid, rec in recs.items()}
                for oid in members:
                    if idmap.get(oid) in m.entities:
                        m.add_to_group(g, idmap[oid])
            saved_as = {u.get("id"): u.get("var_names")
                        for u in pf.get("units") or ()}
            for r in pf.get("shares") or ():
                log += m.restore_shares([r], idmap, next(
                    (saved_as[u] for u in r["units"] if saved_as.get(u)),
                    None))
            for zn in new_zones:
                log += m.zone_made(zn, surface=False)
        all_units = [idmap[u["id"]] for lv in [{"units": units}]
                     + [r for r, _n in plan] for u in lv.get("units") or []
                     if idmap.get(u["id"]) in m.entities]
        log += m.emit_event("prefab_stamped", {
            "prefab": name, "x": x, "y": y, "map": mp.name,
            "units": list(all_units), "zones": list(new_zones),
            "maps": list(made_maps)})
    except Exception:
        _rollback_match(m, None, pre)
        m._take_surfaced(surfaced)
        raise
    finally:
        planning.__exit__(None, None, None)
    return {"units": roots, "all_units": all_units, "zones": new_zones,
            "renamed": renamed, "log": log, "notes": notes,
            "removed": victims, "unseen": unseen, "size": (W, H), "maps": made_maps}


def assign_ids(units: List[Dict[str, Any]], idmap: Dict[str, str],
               free_taken: Set[str], minted: Set[str]) -> None:
    """New ids for saved unit dicts, into `idmap`: a unit keeps its saved
    id while that is free; a part named after its root takes the root's
    new id as its prefix (`orc_head` of `orc` -> `orc2_head`); anything
    else mints from its saved id without its counter (`orc3` -> `orc`,
    `orc2`, ...). `minted` collects the ids given."""
    by_old = {u["id"]: u for u in units}

    def root_of(oid: str) -> str:
        seen = set()
        while by_old[oid].get("part_of") in by_old and oid not in seen:
            seen.add(oid)
            oid = by_old[oid]["part_of"]
        return oid

    for u in units:
        oid = u["id"]
        r = root_of(oid)
        if r != oid and r in idmap and oid.startswith(r + "_"):
            nid = _keep_or_mint(idmap[r] + oid[len(r):], free_taken | minted)
        else:
            nid = _keep_or_mint(oid, free_taken | minted)
        idmap[oid] = nid
        minted.add(nid)


def inner_zone_base(zname: str, old_vehicle: str, new_vehicle: str) -> str:
    """The name a zone of a rebuilt carried map takes (#509, W47): the
    carrier's new id as its prefix (`galleon_helm` of `galleon` ->
    `galleon2_helm`, `helm` -> `galleon2_helm`), numbered on a clash when
    it is made."""
    pre = old_vehicle + "_"
    if zname.startswith(pre) and len(zname) > len(pre):
        return new_vehicle + zname[len(old_vehicle):]
    return f"{new_vehicle}_{zname}"


def plan_records(m: Match, mp: Map, pf: Dict[str, Any],
                 idmap: Dict[str, str], free_taken: Set[str],
                 minted: Set[str], who: str, where: str,
                 shorten: str = "the carrier a shorter id"
                 ) -> List[Tuple[Dict[str, Any], str]]:
    """The carried map records of `pf` (#509), outermost first, each with
    the name it is rebuilt under: `<new vehicle id>_<role>`, numbered when
    a map holds that name. The ids of the units on them go into `idmap`
    (one id map for the whole stamp or spawn). Refuses, before anything
    changes, a name past the name_length_limit a map or zone name holds
    (`shorten` says what to shorten), and maps past max_maps_per_match,
    match_cell_limit or the map_nesting_depth owner limit counted from
    map `mp`, where the outermost carriers stand."""
    recs = map_levels(pf)[1:]
    if not recs:
        return []
    m.check_map_count(len(recs), where)
    # Each map's sides under this match's max_grid_dimension (L135: the
    # record was checked against the rule's schema maximum when saved,
    # and the rule can change since).
    for r in recs:
        logic.check_grid_dimensions(int(r["width"]), int(r["height"]),
                                    m.rules, f"{who}: carried map "
                                    f"`{r.get('name')}`")
    m.check_cell_limit(sum(int(r["width"]) * int(r["height"])
                           for r in recs), where)
    cap = logic.owner_limit("map_nesting_depth")
    deep = m.map_depth(mp) + max(record_height(r)
                                 for r in pf.get("maps") or [])
    if deep > cap:
        raise VTTError(
            f"{who}: its carried maps would nest {deep} deep on map "
            f"`{mp.name}`, past the map_nesting_depth limit of {cap} "
            f"(`!owner ceiling`).")
    taken = set(m.maps)
    plan: List[Tuple[Dict[str, Any], str]] = []
    for rec in recs:
        assign_ids(list(rec.get("units") or []), idmap, free_taken, minted)
        nv = idmap.get(rec["vehicle"], rec["vehicle"])
        base = f"{nv}_{rec['role']}"
        cand, i = base, 2
        while cand in taken or cand.lower() in logic.MAP_RESERVED_NAMES:
            cand, i = f"{base}{i}", i + 1
        if not logic.ID_RE.fullmatch(cand):
            raise VTTError(
                f"{who}: map `{rec['name']}`, which `{rec['vehicle']}` "
                f"carries as `{rec['role']}`, would be rebuilt as `{cand}` "
                f"({len(cand)} characters), past the "
                f"{logic.name_length_limit()} a map name may hold (the "
                f"name_length_limit rule). Give {shorten}, or the map a "
                f"shorter role (`!map attach <map> <unit> as=<role>` before "
                f"saving).")
        for zname in rec.get("zones") or {}:
            zn = inner_zone_base(zname, rec["vehicle"], nv)
            if not logic.ID_RE.fullmatch(zn):
                raise VTTError(
                    f"{who}: zone `{zname}` on carried map `{rec['name']}` "
                    f"would be rebuilt as `{zn}` ({len(zn)} characters), "
                    f"past the {logic.name_length_limit()} a zone name may "
                    f"hold (the name_length_limit rule). Give {shorten}, "
                    f"or the zone a shorter name.")
        taken.add(cand)
        plan.append((rec, cand))
    return plan


def build_record(m: Match, pf: Dict[str, Any], rec: Dict[str, Any],
                 new: str, idmap: Dict[str, str], team: Optional[str],
                 log: List[str], notes: List[str]) -> List[str]:
    """Rebuild carried map record `rec` (#509) as map `new`, attached to its
    vehicle's new id under its role: its voids, map vars (moved to this
    match's setting names), tiles, corpses, units (ids from `idmap`) and
    zones (named after the carrier, inner_zone_base). Its limits were
    checked by plan_records. Returns the zones made."""
    w, h = int(rec["width"]), int(rec["height"])
    nmp = Map(new, w, h)
    nmp.voids = {(int(c[0]) + 1, int(c[1]) + 1)
                 for c in rec.get("voids") or []}
    nmp.vars = logic.jcopy(rec.get("vars") or {})
    nmp.var_names = {r: str(logic.RULES_REGISTRY[r]["default"])
                     for r in logic.MAP_VAR_NAME_RULES}
    nmp.var_names.update(rec.get("map_var_names") or {})
    notes += m.settle_map_vars(nmp)
    m.maps[new] = nmp
    veh_old, veh_new = rec["vehicle"], idmap[rec["vehicle"]]
    m.attach_map(new, veh_new, role=rec["role"])
    lvl = dict(rec, var_names=pf.get("var_names") or {})
    turn = Turn(w, h)
    _stamp_tiles(m, nmp, lvl, turn, 1, 1, "overlay", notes)
    _stamp_corpses(m, nmp, lvl, turn, 1, 1, idmap, notes)
    units = [copy.deepcopy(u) for u in rec.get("units") or []]
    _spawn_units(m, nmp, lvl, units, idmap, 1, 1, team, log)
    return _stamp_zones(m, nmp, lvl, turn, 1, 1, idmap, {}, notes,
                        namer=lambda z: m.mint_zone_name(
                            inner_zone_base(z, veh_old, veh_new)))


def _check_void_landing(m: Match, mp: Map, pf: Dict[str, Any], turn: Turn,
                        x: int, y: int, name: str) -> None:
    """Refuse a stamp that keeps the map's shape when a tile, corpse or
    zone cell of the prefab lands on one of the map's void cells (units
    are checked with their bodies in the placement pre-check)."""
    hits: Set[Tuple[int, int]] = set()

    def at(dx: int, dy: int) -> None:
        nx, ny = turn.point(dx, dy)
        if (x + nx, y + ny) in mp.voids:
            hits.add((x + nx, y + ny))

    for t in pf.get("tiles") or []:
        at(t[0], t[1])
    for c in pf.get("corpses") or []:
        at(c[0], c[1])
    for zd in (pf.get("zones") or {}).values():
        if not zd.get("anchor"):
            for c in zd.get("cells") or []:
                at(c[0], c[1])
    if hits:
        cells = sorted(hits, key=lambda c: (c[1], c[0]))
        raise VTTError(
            f"Prefab `{name}` would put tiles, corpses or zone cells on "
            f"void cells of map `{mp.name}`: "
            + ", ".join(f"({cx},{cy})" for cx, cy in cells[:10])
            + (" ..." if len(cells) > 10 else "")
            + ". Stamp it elsewhere, or use `mode=replace`, which gives the "
              "rectangle the prefab's shape.")


def _clear_rect(m: Match, mp: Map, x: int, y: int, w: int, h: int,
                victims: List[str], log: List[str]) -> None:
    """A replace stamp's clearing: the victims despawned, tile data and
    corpses of the rectangle wiped, zones lose their cells there (a zone
    left without cells is removed). An aura keeps its cells: they follow
    the unit it is anchored to, which outlived the clearing."""
    for v in victims:
        if v not in m.entities:
            continue
        # Riders first: despawning a vehicle ejects its riders, and a
        # replace deletes the whole body (parts go with their root).
        for u in reversed(_body_tree(m, m.entities[v])):
            if not u.part_of and u.id in m.entities:
                log.extend(u.remove(despawn=True))
    for cx in range(x, x + w):
        for cy in range(y, y + h):
            mp.tiles.pop((cx, cy), None)
            for cid in mp.corpse_ids_at(cx, cy):
                m.corpses_gone({str(cid): mp.take_corpse(cid)})
    for zname in list(mp.zones):
        z = mp.zones[zname]
        if z.get("anchor"):
            continue
        cells = z.get("cells") or set()
        keep = {c for c in cells
                if not (x <= c[0] < x + w and y <= c[1] < y + h)}
        if keep != cells:
            z["cells"] = keep
            mp.zone_touch(zname)
            if not keep:
                m.delete_zone(zname)


def _turn_facing(d: Dict[str, Any], turn: Turn) -> None:
    """Turn a stamped tile's / zone's `facing` (#257). One with no facing
    stays without one (it has no direction to turn)."""
    if turn.steps == 0 and turn.flip is None:
        return
    f = d.get(logic.FACING_FIELD)
    if isinstance(f, str) and f in logic.ALLOWED_DIRECTIONS:
        d[logic.FACING_FIELD] = turn.facing(f)


def _stamp_tiles(m: Match, mp: Map, pf: Dict[str, Any], turn: Turn,
                 x: int, y: int, mode: str, notes: List[str]) -> None:
    missing: Set[str] = set()
    for dx, dy, tdata in pf.get("tiles") or []:
        nx, ny = turn.point(dx, dy)
        cx, cy = x + nx, y + ny
        old = mp.tiles.get((cx, cy))
        has_data = bool(old)
        if mode == "keep" and has_data:
            continue
        new = copy.deepcopy(tdata)
        _turn_facing(new, turn)
        tn = new.get("_template")
        if tn is not None and tn not in m.tile_templates:
            # A template the match lacks (a child system hides it, an
            # import names one it doesn't carry): the tile keeps its data
            # and names nothing, as after `!tile def del`, so a later
            # template of the name takes it over (Z1+).
            del new["_template"]
            missing.add(str(tn))
        mp.tiles[(cx, cy)] = new
    if missing:
        notes.append("Tile template(s) " + ", ".join(
            f"`{t}`" for t in by_name(missing)) + " aren't in this match: "
            "those tiles keep their data and name no template.")


def _stamp_corpses(m: Match, mp: Map, pf: Dict[str, Any], turn: Turn,
                   x: int, y: int, idmap: Dict[str, str],
                   notes: List[str]) -> None:
    taken = set(idmap.values())
    for dx, dy, cid, corpse in pf.get("corpses") or []:
        c = copy.deepcopy(corpse)
        ent = c["entity"]
        ent["x"], ent["y"] = dx, dy
        # The corpse lies on its body's anchor cell after the turn.
        _turn_body(ent, pf, m, turn)
        nid = _keep_or_mint(cid, m._taken_entity_ids() | taken
                            | m._planned_ids)
        taken.add(nid)
        cmap = {cid: nid}
        # A zone owned by the dead unit follows its corpse's new id.
        idmap.setdefault(cid, nid)
        for p in c.get("parts") or []:
            if isinstance(p, dict) and isinstance(p.get("id"), str):
                pid = p["id"]
                want = nid + pid[len(cid):] if pid.startswith(cid + "_") \
                    else pid
                cmap[pid] = _keep_or_mint(want, m._taken_entity_ids() | taken)
                taken.add(cmap[pid])
        ent["id"] = nid
        for p in c.get("parts") or []:
            if not isinstance(p, dict):
                continue
            _turn_body(p, pf, m, turn)
            p["id"] = cmap.get(p.get("id"), p.get("id"))
            if p.get("part_of") in cmap:
                p["part_of"] = cmap[p["part_of"]]
            pv = p.get("vars")
            if isinstance(pv, dict) and pv.get("__follows") in cmap:
                pv["__follows"] = cmap[pv["__follows"]]
        for body in [ent] + [p for p in c.get("parts") or []
                             if isinstance(p, dict)]:
            body["map"] = mp.name
            body["x"] += x
            body["y"] += y
            bv = body.get("vars")
            if isinstance(bv, dict):
                Match._shift_snake_path_vars(bv, x, y)
        if isinstance(c.get("groups"), dict):
            c["groups"] = {cmap.get(k, k): v for k, v in c["groups"].items()}
        # The var names the match's rules give, as its live corpses have
        # (a corpse saved under `hp` listed as `HP: ?` after hp_var health,
        # K9).
        for body in [ent] + [p for p in c.get("parts") or []
                             if isinstance(p, dict)]:
            notes += m._sync_unit_dict(body, m.rules,
                                       f"corpse `{body.get('id', nid)}`")
        c.pop("x", None)
        c.pop("y", None)
        mp.lay_corpse(nid, c, ent["x"], ent["y"])


@logic.template_routed("stamp")
def _spawn_units(m: Match, mp: Map, pf: Dict[str, Any],
                 units: List[Dict[str, Any]], idmap: Dict[str, str],
                 x: int, y: int, team: Optional[str],
                 log: List[str]) -> List[str]:
    """Spawn the turned unit dicts (parents and vehicles first) at their
    cells, links remapped, then lay glued / region parts and riders on
    their bodies. Returns the new top-level ids."""
    roots: List[str] = []
    blocked: List[str] = []
    # A stamp keeps its layout (#556): a unit a cell blocks refuses the
    # stamp under spawn_block_mode refuse and nearest alike, every one named.
    relocate = logic.SPAWN_NO_RELOCATE.set(True)
    try:
        _spawn_each(m, mp, pf, units, idmap, x, y, team, log, roots,
                    blocked)
    finally:
        logic.SPAWN_NO_RELOCATE.reset(relocate)
    if blocked:
        raise VTTError(
            "Stamping refused: " + ", ".join(f"`{b}`" for b in blocked)
            + " would arrive on cells that block "
            + ("it" if len(blocked) == 1 else "them")
            + f" (spawn_block_mode {m.spawn_block_mode()}); nothing was "
              f"stamped.")
    for u in units:
        nid = idmap[u["id"]]
        if nid in m.entities and not u.get("part_of"):
            m._restamp_parts_for(nid)
    for u in units:
        nid = idmap[u["id"]]
        if nid in m.entities and any(v.get("mounted_on") == u["id"]
                                     for v in units):
            m._restamp_riders_for(nid)
    return roots


def _spawn_each(m: Match, mp: Map, pf: Dict[str, Any],
                units: List[Dict[str, Any]], idmap: Dict[str, str],
                x: int, y: int, team: Optional[str], log: List[str],
                roots: List[str], blocked: List[str]) -> None:
    for u in units:
        if any(u.get(k) and idmap.get(u[k]) in blocked
               for k in ("part_of", "mounted_on")):
            continue        # its body or vehicle didn't arrive
        d = copy.deepcopy(u)
        oid = d["id"]
        d["id"] = idmap[oid]
        d.pop("map", None)
        vehicle = None
        if d.get("part_of"):
            d["part_of"] = idmap[d["part_of"]]
        if d.get("mounted_on"):
            vehicle = idmap[d["mounted_on"]]
            d["mounted_on"] = vehicle
        vars_ = d.get("vars") if isinstance(d.get("vars"), dict) else {}
        fol = vars_.get("__follows")
        if isinstance(fol, str):
            if fol in idmap:
                vars_["__follows"] = idmap[fol]
            else:
                vars_.pop("__follows", None)
        Match._shift_snake_path_vars(vars_, x, y)
        if team is not None:
            # A direct team write (#344): a unit arriving with team
            # statuses takes it as its home team too.
            st = d.get("status") if isinstance(d.get("status"), dict) else {}
            note = m.spawn_team_write(d["id"], vars_, st, str(team),
                                      _var_name(d, pf, m, "team_var"))
            if note:
                log.append(note)
        ne = Entity.from_dict(d)
        ne.map = None
        token = logic.PLACEMENT_IGNORE.set(_rig_ids(m, d))
        try:
            _, slog = ne.spawn(m, x + int(u["x"]), y + int(u["y"]),
                               map_name=mp.name)
        except logic.Blocked:
            blocked.append(d["id"])
            continue
        finally:
            logic.PLACEMENT_IGNORE.reset(token)
        log.extend(slog)
        ne2 = m.entities.get(d["id"])
        want = d.get("facing")
        if ne2 is not None and want and ne2.facing != want:
            # A spawn faces the spawn_face_toward_center way; a stamped unit
            # keeps the facing it was saved with (turned with the prefab).
            try:
                m.set_entity_facing(ne2, want)
            except VTTError as ex:
                log.append(f"⚠️ `{ne2.id}` keeps facing {ne2.facing}: {ex}")
        if not d.get("part_of") and not (
                vehicle and vehicle in m.entities):
            roots.append(d["id"])


def _stamp_zones(m: Match, mp: Map, pf: Dict[str, Any], turn: Turn,
                 x: int, y: int, idmap: Dict[str, str],
                 renamed: Dict[str, str], notes: List[str],
                 prefix: Optional[str] = None,
                 namer: Optional[Any] = None) -> List[str]:
    made: List[str] = []
    missing: Set[str] = set()
    for zname, zd in (pf.get("zones") or {}).items():
        z = mp._zone_from_dict(dict(zd, cells=[]))
        if z is None:
            continue
        cells = set()
        for c in zd.get("cells") or []:
            nx, ny = turn.point(c[0], c[1])
            if mp.in_bounds(x + nx, y + ny):
                cells.add((x + nx, y + ny))
        z["cells"] = cells
        _turn_facing(z, turn)
        if z.get("def") is not None and z["def"] not in m.zone_definitions:
            missing.add(str(z["def"]))          # Z1+, as for tiles
            z.pop("def", None)
        new = (namer(zname) if namer is not None
               else f"{prefix}_{zname}" if prefix is not None
               else m.mint_zone_name(zname))
        if new != zname and prefix is None and namer is None:
            renamed[zname] = new
        anchor = zd.get("anchor")
        if anchor:
            z["anchor"] = idmap.get(anchor)
            if z["anchor"] not in m.entities:
                continue
        # The owner (#358) follows its stamped unit's new id.
        if zd.get("owner"):
            owner = idmap.get(zd["owner"])
            if owner in m.entities or (owner and m.find_corpse(owner)):
                z["owner"] = owner
            else:
                z.pop("owner", None)
        # Whoever a running cooldown of its actions counts for (#338): the
        # stamped unit under its new id, nobody when it isn't here.
        acts = z["data"].get("action_data")
        for rec in (acts.values() if isinstance(acts, dict) else ()):
            if isinstance(rec, dict) and rec.get("cooldown_user"):
                user = idmap.get(rec["cooldown_user"])
                if user in m.entities:
                    rec["cooldown_user"] = user
                else:
                    rec.pop("cooldown_user")
        mp.zones[new] = z
        mp.zone_touch(new)
        if anchor:
            m._stamp_anchored_zone(new, mp)
        made.append(new)
    if missing:
        notes.append("Zone definition(s) " + ", ".join(
            f"`{d}`" for d in by_name(missing)) + " aren't in this match: "
            "those zones keep their data and name no definition.")
    return made
