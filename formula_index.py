"""The formula index (#568): every place a formula is stored (the slot
registry) and what each stored formula refers to (the analysis).

`docs/formula_index_design.md` is the agreed design; its §11 lists what
the index can't see (names built at run time, names kept as data, ...),
which every feature built on it inherits and says in its replies.

- The slot registry: `match_slots(m)`, `system_slots(mgr, s)`,
  `template_slots(name, tpl)`, `prefab_slots(name, pf)` yield `Slot`s.
  The older lint generators (`_match_formula_slots`,
  `_system_formula_slots`, moved here from vtt_commands.py) keep their
  labels; the registry adds the places they never read (modifier
  records, looks and sprite-effect conditions, mount slots, schedules,
  macros, aliases, tables, actions and data outside the scanned roots,
  status instances, corpses, team / match / map data).
- The analysis: `analyze(text, mode)` (memoized by text) records calls,
  var references and names in known argument positions (`NAME_ARGS`,
  drift-guarded at import), follows the simple run-time names (a local
  assigned only literals, a list of literals, a `!func` parameter) and
  lists the rest as unfollowed.
- Queries: `find_refs(slots, ...)` and `data_matches(...)`.
"""
from __future__ import annotations

import ast
import re
from typing import (Any, Callable, Dict, Iterable, Iterator, List,
                    NamedTuple, Optional, Set, Tuple)

from logic import (Match, RULES_REGISTRY, ACTION_RESTRICTION_FIELDS,
                   UNLESS_SUFFIX, STATUS_LEVELS_FIELD, PASSIVES_KEY,
                   PASSIVE_DATA_ROOTS, STATUS_VISIBILITY_FIELD,
                   normalize_zone_def, VTTError, FormulaFunction,
                   WATCHERS_KEY, LOOKS_KEY, SPRITE_EFFECTS_KEY,
                   OVERLAY_EFFECTS_KEY, TEMPLATE_ON_GIVE_KEY,
                   TEMPLATE_ON_SPAWN_KEY)
import formula as _formula
from formula import normalize_body_source




# Expression rules whose names are bound by attribute (formula.
# RULE_ATTR_ROOTS) and that run as expressions, not as action programs.
_ATTR_EXPRESSION_RULES = frozenset({"action_cooldown_start_formula",
                                    "action_cooldown_tick_formula",
                                    "lifetime_tick_formula"})


def _watcher_slots(where: str, spec: Any):
    """Lint slots of one watcher definition (condition, effect)."""
    if not isinstance(spec, dict):
        return
    yield (f"{where} condition", spec.get("condition"), "eval",
           frozenset(), False)
    yield (f"{where} effect", spec.get("effect"), "exec", frozenset(), False)


def _status_watchers(sdef: Any) -> List[Tuple[str, Any]]:
    """The watchers a status definition gives its bearers (#149): in its
    `data` (copied into instances) and in its level entries, as
    (where, spec)."""
    out: List[Tuple[str, Any]] = []
    if not isinstance(sdef, dict):
        return out
    data = sdef.get("data")
    bundle = data.get("watchers") if isinstance(data, dict) else None
    for wname, spec in sorted((bundle if isinstance(bundle, dict)
                               else {}).items()):
        out.append((f"watcher `{wname}`", spec))
    levels = sdef.get(STATUS_LEVELS_FIELD)
    for spec_key, entry in sorted((levels if isinstance(levels, dict)
                                   else {}).items()):
        bundle = entry.get("watchers") if isinstance(entry, dict) else None
        for wname, spec in sorted((bundle if isinstance(bundle, dict)
                                   else {}).items()):
            out.append((f"level {spec_key} watcher `{wname}`", spec))
    return out


def _status_passive_slots(sname: str, sdef: Any):
    """Lint slots of the passives a status definition holds (#411): its
    own `passives`, its `data`'s (copied into instances) and its level
    entries'."""
    if not isinstance(sdef, dict):
        return
    places = [("", sdef.get(PASSIVES_KEY))]
    data = sdef.get("data")
    if isinstance(data, dict):
        places.append(("data ", data.get(PASSIVES_KEY)))
    levels = sdef.get(STATUS_LEVELS_FIELD)
    for spec_key, entry in sorted((levels if isinstance(levels, dict)
                                   else {}).items()):
        if isinstance(entry, dict):
            places.append((f"level {spec_key} ", entry.get(PASSIVES_KEY)))
    for where, bundle in places:
        for pid, rec in sorted((bundle if isinstance(bundle, dict)
                                else {}).items()):
            rec = rec if isinstance(rec, dict) else {}
            yield from _passive_slots(f"status `{sname}` {where}passive "
                                      f"`{pid}`", rec.get("formula"),
                                      rec.get("condition"))


def _passive_slots(where: str, formula: Any, condition: Any):
    """Lint slots of one passive: its formula and its condition (#461),
    both reading this_passive / this_passive_unit (#10)."""
    yield where, formula, "exec", PASSIVE_DATA_ROOTS, "attr"
    if isinstance(condition, str) and condition.strip():
        yield (f"{where} condition", condition, "eval", PASSIVE_DATA_ROOTS,
               "attr")


def _action_slots(where: str, act: Any):
    """Lint slots of one action: its programs (the body starts with its
    `prepare`'s locals) and, for a reaction (#36), its halves and
    expressions."""
    from formula import program_locals
    pre = program_locals(act.prepare) if act.prepare else frozenset()
    yield (where, act.body, "exec", pre, True)
    for key in ("prepare", "cost"):
        yield (f"{where} {key}", getattr(act, key), "exec",
               pre if key == "cost" else frozenset(), True)
    for key in ("affects", "target_condition"):
        yield (f"{where} {key}", getattr(act, key), "eval", frozenset(),
               False)
    # A precondition and a reaction's condition read `source` / `args`
    # by attribute (Y4, Y7).
    if act.condition:
        yield (f"{where} condition", act.condition, "eval", frozenset(),
               True)
    spec = act.reaction
    if spec is not None:
        for key in ("before", "after"):
            yield (f"{where} {key}", getattr(spec, key), "exec",
                   frozenset(), True)
        for key in ("condition", "auto_when"):
            yield (f"{where} {key}", getattr(spec, key), "eval",
                   frozenset(), True)


def _match_formula_slots(m: Match):
    """Every formula match `m` stores, as (where, source, mode, params,
    action_mode): its functions, global / team / unit passives, unit
    actions, watchers, status ticks, tile templates' and tiles' hooks and
    block / opaque conditions, zones' and zone definitions' hooks and
    conditions. Read by
    `!system lint` and by renames looking for formulas that name a thing."""
    from action import discover_actions
    for fname, fn in sorted(m.formula_functions.items()):
        yield (f"function `{fname}`", fn.body, "exec", frozenset(fn.params),
               False)
    for pid, p in sorted(m.global_passives.items()):
        yield from _passive_slots(f"global passive `{pid}`", p.formula,
                                  p.condition)
    for team, ps in sorted(m.team_passives.items()):
        for pid, p in sorted(ps.items()):
            yield from _passive_slots(f"team `{team}` passive `{pid}`",
                                      p.formula, p.condition)
    for eid, e in sorted(m.entities.items()):
        for pid, p in sorted(e.passives.items()):
            yield from _passive_slots(f"`{eid}` passive `{pid}`",
                                      p.formula, p.condition)
        for _aname, acts in sorted(discover_actions(e, m.rules).items()):
            for act in acts:
                yield from _action_slots(f"`{eid}` action `{act.full_path}`",
                                         act)
    for lib_name, noun in (("damage_steps", "damage"),
                           ("healing_steps", "healing")):
        for sname, step in sorted(getattr(m, lib_name).items()):
            yield (f"{noun} step `{sname}`", step.get("formula"), "exec",
                   frozenset(), True)
    for wname, w in sorted(m.watchers.items()):
        yield (f"watcher `{wname}` condition", w.get("condition"), "eval",
               frozenset(), False)
        yield (f"watcher `{wname}` effect", w.get("effect"), "exec",
               frozenset(), False)
    # Watchers units hold (their own vars, items, statuses, team data).
    for eid, e in sorted(m.entities.items()):
        for src, wname, spec, problem in m.held_watchers(e):
            if problem is None and not src.startswith(("status:", "team:")):
                yield from _watcher_slots(f"`{eid}` watcher `{wname}` "
                                          f"(`{src}`)", spec)
    for team, td in sorted(m.team_data.items()):
        bundle = td.get("watchers") if isinstance(td, dict) else None
        for wname, spec in sorted((bundle if isinstance(bundle, dict)
                                   else {}).items()):
            yield from _watcher_slots(f"team `{team}` watcher `{wname}`",
                                      spec)
    for sname, sdef in sorted(m.status_definitions.items()):
        for where, spec in _status_watchers(sdef):
            yield from _watcher_slots(f"status `{sname}` {where}", spec)
        yield from _status_passive_slots(sname, sdef)
    # Passives units' items hold (#208).
    for eid, e in sorted(m.entities.items()):
        for src, pid, spec, problem, sname in m.held_passive_entries(e):
            if sname is None and isinstance(spec, dict):
                yield from _passive_slots(f"`{eid}` passive `{pid}` "
                                          f"(`{src}`)", spec.get("formula"),
                                          spec.get("condition"))
    for sname, sdef in sorted(m.status_definitions.items()):
        yield f"status `{sname}` tick", sdef.get("tick"), "exec", frozenset(), False
        hooks = sdef.get("hooks")
        for hook, src in sorted((hooks if isinstance(hooks, dict)
                                 else {}).items()):
            yield (f"status `{sname}` {hook} hook", src, "exec", frozenset(),
                   False)
        for fld in ACTION_RESTRICTION_FIELDS:
            yield (f"status `{sname}` {fld}{UNLESS_SUFFIX}",
                   sdef.get(fld + UNLESS_SUFFIX), "eval", frozenset(), False)
        for where, src, mode in _status_level_formulas(sdef):
            yield (f"status `{sname}` {where}", src, mode, frozenset(), False)
    for tname, tpl in sorted(m.tile_templates.items()):
        for when, src in sorted(tpl.hooks.items()):
            yield (f"tile template `{tname}` hook `{when}`", src, "exec",
                   frozenset(), False)
        for key in ("block", "opaque"):
            yield (f"tile template `{tname}` {key}", tpl.data.get(key), "eval",
                   frozenset(), False)
        yield (f"tile template `{tname}` grant_condition",
               tpl.grant_settings.get("grant_condition"), "eval",
               frozenset(), False)
    many = len(m.maps) > 1
    for mp in m.maps.values():
        on = f" on `{mp.name}`" if many else ""
        for (x, y), tile in sorted(mp.tiles.items()):
            if not isinstance(tile, dict):
                continue
            for when, src in sorted((tile.get("hooks") or {}).items()):
                yield (f"tile ({x},{y}){on} hook `{when}`", src, "exec",
                       frozenset(), False)
            for key in ("block", "opaque", "grant_condition"):
                yield (f"tile ({x},{y}){on} {key}", tile.get(key), "eval",
                       frozenset(), False)
    for zname in m.zone_names():
        z = m.find_zone(zname)
        for when, src in sorted((z.get("hooks") or {}).items()):
            yield (f"zone `{zname}` hook `{when}`", src, "exec", frozenset(),
                   False)
        for key in ("block", "opaque"):
            yield (f"zone `{zname}` {key}", (z.get("data") or {}).get(key),
                   "eval", frozenset(), False)
        yield (f"zone `{zname}` grant_condition", z.get("grant_condition"),
               "eval", frozenset(), False)
    for dname, zdef in sorted(m.zone_definitions.items()):
        for when, src in sorted((zdef.get("hooks") or {}).items()):
            yield (f"zone definition `{dname}` hook `{when}`", src, "exec",
                   frozenset(), False)
        for key in ("block", "opaque"):
            yield (f"zone definition `{dname}` {key}",
                   (zdef.get("data") or {}).get(key), "eval", frozenset(),
                   False)
        yield (f"zone definition `{dname}` grant_condition",
               zdef.get("grant_condition"), "eval", frozenset(), False)



def _function_or_none(fdef: Any) -> "Optional[FormulaFunction]":
    """A stored formula function, None when the entry isn't one (a file
    brought `{}` or a number as its params: S8)."""
    if not isinstance(fdef, dict):
        return None
    try:
        fn = FormulaFunction.from_dict(fdef)
        list(fn.params)
    except Exception:          # noqa: BLE001 - any wrong shape
        return None
    if not isinstance(fn.body, str) or not all(isinstance(p, str)
                                               for p in fn.params):
        return None
    return fn


def _system_formula_slots(rule_value: Callable[[str], Any],
                          library: Callable[[str], Dict[str, Any]]):
    """(where, formula, mode, params, action_mode) of every formula a
    system stores: formula rules, default passives, tile templates'
    hooks / block / opaque, function bodies, damage and healing steps,
    status ticks, hooks, `_unless` and level entries, watchers (the
    library's and those statuses give), zone definitions' hooks / block /
    opaque / grant_condition. Shared by `!system lint` and `!system
    import` (S8), which read rules and libraries through the two
    callables; an entry of the wrong shape gives no slots (the import
    refuses it first)."""
    def _dict(x: Any) -> Dict[str, Any]:
        return x if isinstance(x, dict) else {}
    for k in sorted(RULES_REGISTRY):
        mode = (RULES_REGISTRY[k].get("schema") or {}).get("formula")
        if mode:
            # A rule read with attribute roots (the action list note's
            # `source`) lints as an action's program does.
            from formula import RULE_ATTR_ROOTS
            if k in _ATTR_EXPRESSION_RULES:
                # Read as an expression with names bound by attribute
                # (the cooldown rules' `cooldown`, `this_action`, #22).
                yield (f"rule `{k}`", rule_value(k), "eval",
                       RULE_ATTR_ROOTS[k], "attr")
                continue
            yield (f"rule `{k}`", rule_value(k),
                   "exec" if mode != "expression" or k in RULE_ATTR_ROOTS
                   else "eval", frozenset(), k in RULE_ATTR_ROOTS)
    for spec in rule_value("default_entity_passives") or []:
        if isinstance(spec, dict):
            yield from _passive_slots(f"default passive `{spec.get('id')}`",
                                      spec.get("formula"),
                                      spec.get("condition"))
    for tname, tdef in sorted(_dict(library("tile_templates")).items()):
        tdef = _dict(tdef)
        for when, src in sorted(_dict(tdef.get("hooks")).items()):
            yield (f"tile template `{tname}` hook `{when}`", src, "exec",
                   frozenset(), False)
        for key in ("block", "opaque"):
            yield (f"tile template `{tname}` {key}",
                   _dict(tdef.get("data")).get(key), "eval", frozenset(),
                   False)
    for fname, fdef in sorted(_dict(library("formula_functions")).items()):
        fn = _function_or_none(fdef)
        if fn is not None:
            yield (f"function `{fname}`", fn.body, "exec",
                   frozenset(fn.params), False)
    for lib_name, noun in (("damage_steps", "damage"),
                           ("healing_steps", "healing")):
        for sname, step in sorted(_dict(library(lib_name)).items()):
            yield (f"{noun} step `{sname}`", _dict(step).get("formula"),
                   "exec", frozenset(), True)
    statuses = sorted(_dict(library("status_definitions")).items())
    for sname, sdef in statuses:
        sdef = _dict(sdef)
        hooks = _dict(sdef.get("hooks"))
        for where, src in ([("tick", sdef.get("tick"))]
                           + [(f"{h} hook", hooks[h]) for h in sorted(hooks)]):
            yield (f"status `{sname}` {where}", src, "exec", frozenset(),
                   False)
        for fld in ACTION_RESTRICTION_FIELDS:
            yield (f"status `{sname}` {fld}{UNLESS_SUFFIX}",
                   sdef.get(fld + UNLESS_SUFFIX), "eval", frozenset(), False)
        for where, src, mode in _status_level_formulas(sdef):
            yield (f"status `{sname}` {where}", src, mode, frozenset(),
                   False)
        yield from _status_passive_slots(sname, sdef)
    watch = [(f"watcher `{wname}`", w) for wname, w in sorted(
        _dict(library("watchers")).items())]
    for sname, sdef in statuses:
        watch += [(f"status `{sname}` {where}", spec)
                  for where, spec in _status_watchers(_dict(sdef))]
    for where, spec in watch:
        yield from _watcher_slots(where, spec)
    for zname, zdef in sorted(_dict(library("zone_definitions")).items()):
        try:
            zdef = normalize_zone_def(zdef)
        except VTTError:
            continue
        for when, src in sorted(zdef["hooks"].items()):
            yield (f"zone definition `{zname}` hook `{when}`", src, "exec",
                   frozenset(), False)
        for key in ("block", "opaque"):
            yield (f"zone definition `{zname}` {key}", zdef["data"].get(key),
                   "eval", frozenset(), False)
        if zdef.get("grant_condition"):
            yield (f"zone definition `{zname}` grant_condition",
                   zdef["grant_condition"], "eval", frozenset(), False)



def _status_level_formulas(sdef: Any) -> List[Tuple[str, str, str]]:
    """(where, formula, mode) of the visibility condition of a status
    definition and of every formula its level entries hold (#259): ticks,
    visibility conditions and `_unless` expressions."""
    out: List[Tuple[str, str, str]] = []
    vis = sdef.get(STATUS_VISIBILITY_FIELD) if isinstance(sdef, dict) else None
    if isinstance(vis, str) and vis.strip():
        out.append((STATUS_VISIBILITY_FIELD, vis, "eval"))
    levels = sdef.get(STATUS_LEVELS_FIELD) if isinstance(sdef, dict) else None
    for spec, ent in sorted((levels or {}).items()):
        if not isinstance(ent, dict):
            continue
        if isinstance(ent.get("tick"), str) and ent["tick"].strip():
            out.append((f"level `{spec}` tick", ent["tick"], "exec"))
        src = ent.get(STATUS_VISIBILITY_FIELD)
        if isinstance(src, str) and src.strip():
            out.append((f"level `{spec}` {STATUS_VISIBILITY_FIELD}", src,
                        "eval"))
        for fld in ACTION_RESTRICTION_FIELDS:
            src = ent.get(fld + UNLESS_SUFFIX)
            if isinstance(src, str) and src.strip():
                out.append((f"level `{spec}` {fld}{UNLESS_SUFFIX}", src,
                            "eval"))
    return out

# ---------------------------------------------------------------------------
# The slot registry
# ---------------------------------------------------------------------------


class Slot(NamedTuple):
    """One stored formula (or command / table text). `mode`: eval (an
    expression), exec (a program), command (macro lines, alias
    expansions, a `cmd()` text) or table (a named table's text). `lint`
    False for text found only because its key reads like a formula field
    (a GM's own data under `condition`, `body`, ...): searched, never
    linted. `func_params`: a `!func`'s parameters (for following names
    through them, §4.5)."""
    where: str
    text: Any
    mode: str
    params: frozenset = frozenset()
    action_mode: Any = False
    lint: bool = True
    func_params: Tuple[str, ...] = ()
    func_name: str = ""


def _slot(t: Tuple, **kw: Any) -> Slot:
    """A Slot from one of the older generators' 5-tuples."""
    return Slot(t[0], t[1], t[2], t[3], t[4], **kw)


# Keys whose text value is a formula wherever they sit in data the index
# walks, with the mode it runs in. Inside a recognized record (an action,
# a passive, a watcher, ...) these are certain; elsewhere a GM's own data
# may use the word, so such text is searched and never linted.
FIELD_MODES: Dict[str, str] = {
    "block": "eval", "opaque": "eval", "move_block": "eval",
    "condition": "eval", "visibility_condition": "eval",
    "affects": "eval", "target_condition": "eval", "auto_when": "eval",
    "grant_condition": "eval", "list_note": "eval",
    "suspended_while": "eval", "__death_condition": "eval",
    "__done_condition": "eval",
    "tick": "exec", "formula": "exec", "body": "exec", "effect": "exec",
    "cost": "exec", "prepare": "exec", "before": "exec", "after": "exec",
    "death_effect": "exec", "__map_vehicle_death_effect": "exec",
    "__mount_death_effect": "exec", "on_give": "exec", "on_spawn": "exec",
}
# Unit vars whose text is a formula at the top level of a unit's vars.
_UNIT_FORMULA_VARS = ("__death_condition", "__done_condition",
                      "__map_vehicle_death_effect", "__mount_death_effect")
_EFFECT_KEYS = (SPRITE_EFFECTS_KEY, OVERLAY_EFFECTS_KEY, "effects",
                "glyph_effects")


def _q(x: Any) -> str:
    return f"`{x}`"


def _records(bundle: Any) -> Iterator[Tuple[str, Any]]:
    """(key, record) of a bundle that is a dict of records or a list."""
    if isinstance(bundle, dict):
        for k, v in bundle.items():
            yield str(k), v
    elif isinstance(bundle, list):
        for i, v in enumerate(bundle):
            yield str(i), v


def _action_record_slots(label: str, name: str, rec: Any,
                         container: str, full_path: str) -> Iterator[Slot]:
    """The slots of one action record found in data (an action of a
    container the unit's discovery doesn't read, a status's or a zone's
    action, a template's): through Action.from_dict when it reads as an
    action, else its text fields as unlinted text."""
    from action import Action
    try:
        act = Action.from_dict(name, rec, container_path=container,
                               full_path=full_path)
    except Exception:          # noqa: BLE001 - any malformed record
        act = None
    if act is not None:
        for t in _action_slots(label, act):
            yield _slot(t)
        cd = rec.get("cooldown") if isinstance(rec, dict) else None
        if isinstance(cd, str) and cd.strip():
            yield Slot(f"{label} cooldown", cd, "eval")
        note = rec.get("list_note") if isinstance(rec, dict) else None
        if isinstance(note, str) and note.strip():
            yield Slot(f"{label} list_note", note, "eval", action_mode=True)
        return
    if isinstance(rec, dict):
        for key in sorted(rec):
            if isinstance(rec[key], str) and key in FIELD_MODES:
                yield Slot(f"{label} {key}" if key != "body" else label,
                           rec[key], FIELD_MODES[key], lint=False)


def _unit_action_label(owner: str, full_path: str) -> str:
    return f"{owner} action `{full_path}`"


def walk_data(owner: str, node: Any, path: Tuple[str, ...] = (), *,
              skip: Callable[[Tuple[str, ...], str], bool] = lambda p, k: False,
              top_formula_vars: Tuple[str, ...] = ()) -> Iterator[Slot]:
    """Every formula found in a data tree (a unit's vars, a status
    instance, team / match / map data, a zone's or tile's data, a
    template's vars): actions, held passives and watchers, modifier
    records, looks and sprite-effect conditions, mount slots, hooks, and
    text under a formula field key (unlinted outside a record). `owner`
    starts every label (`` `gob` ``, ``team `red` data``). `skip(path,
    kind)` leaves out what another generator already yields (kind
    `actions` / `passives` / `watchers` with the record's path)."""
    if not isinstance(node, dict):
        if isinstance(node, list):
            for i, v in enumerate(node):
                yield from walk_data(owner, v, path + (str(i),), skip=skip)
        return
    for k, v in node.items():
        ks = str(k)
        p = path + (ks,)
        dotted = ".".join(p)
        if ks == "actions" and isinstance(v, dict):
            cont = ".".join(path)
            for an, rec in v.items():
                fp = f"{dotted}.{an}"
                if skip(p + (str(an),), "actions"):
                    continue
                yield from _action_record_slots(
                    _unit_action_label(owner, fp), str(an), rec, cont, fp)
            continue
        if ks == PASSIVES_KEY and isinstance(v, dict):
            cont = ".".join(path) or "unit"
            for pid, rec in v.items():
                if skip(p + (str(pid),), "passives") or not isinstance(rec,
                                                                        dict):
                    continue
                for t in _passive_slots(f"{owner} passive `{pid}` "
                                        f"(`{cont}`)", rec.get("formula"),
                                        rec.get("condition")):
                    yield _slot(t)
            continue
        if ks == WATCHERS_KEY and isinstance(v, dict):
            cont = ".".join(path) or "unit"
            for wname, rec in v.items():
                if skip(p + (str(wname),), "watchers"):
                    continue
                for t in _watcher_slots(f"{owner} watcher `{wname}` "
                                        f"(`{cont}`)", rec):
                    yield _slot(t)
            continue
        if ks == "modifiers" and isinstance(v, (dict, list)):
            for rk, rec in _records(v):
                if not isinstance(rec, dict):
                    continue
                for fld in ("value", "condition", "priority"):
                    src = rec.get(fld)
                    if isinstance(src, str) and src.strip():
                        yield Slot(f"{owner} modifier `{dotted}.{rk}` {fld}",
                                   src, "eval")
            continue
        if ks == LOOKS_KEY and isinstance(v, list):
            for i, ent in enumerate(v):
                cond = ent.get("condition") if isinstance(ent, dict) else None
                if isinstance(cond, str) and cond.strip():
                    yield Slot(f"{owner} look `{dotted}.{i}` condition", cond,
                               "eval", frozenset({"data"}), "attr")
            continue
        if ks in _EFFECT_KEYS and isinstance(v, (dict, list)):
            recs = [("", v)] if isinstance(v, dict) and "effect" in v \
                else list(_records(v))
            for rk, rec in recs:
                cond = rec.get("condition") if isinstance(rec, dict) else None
                if isinstance(cond, str) and cond.strip():
                    where = f"{dotted}.{rk}" if rk else dotted
                    yield Slot(f"{owner} effect `{where}` condition", cond,
                               "eval")
            continue
        if ks == "slots" and isinstance(v, dict) and len(path) == 0:
            for sn, sd in v.items():
                if not isinstance(sd, dict):
                    continue
                for fld, mode in (("condition", "eval"), ("cost", "eval"),
                                  ("death_effect", "exec")):
                    src = sd.get(fld)
                    if isinstance(src, str) and src.strip():
                        yield Slot(f"{owner} seat `{sn}` {fld}", src, mode)
                if isinstance(sd.get("actions"), dict):
                    yield from walk_data(owner, {"actions": sd["actions"]},
                                         p + (str(sn),), skip=skip)
            continue
        if ks == "hooks" and isinstance(v, dict):
            at = f" `{'.'.join(path)}`" if path else ""
            for hk, src in sorted(v.items()):
                if isinstance(src, str) and src.strip():
                    yield Slot(f"{owner}{at} hook `{hk}`", src, "exec",
                               lint=False)
            continue
        if isinstance(v, str):
            if not path and ks in top_formula_vars and v.strip():
                yield Slot(f"{owner} `{ks}`", v, FIELD_MODES[ks])
            elif ks in FIELD_MODES and v.strip():
                yield Slot(f"{owner} `{dotted}`", v, FIELD_MODES[ks],
                           lint=False)
            continue
        if isinstance(v, (dict, list)):
            yield from walk_data(owner, v, p, skip=skip)


def _unit_slots(m: Match, e: Any, owner: str, covered: Set[str]) -> Iterator[Slot]:
    """What the older generator doesn't read of one unit: its vars beyond
    the discovered actions and the held passives / watchers (`covered`:
    their dotted paths), its status instances, its colour formula."""
    from logic import color_ok

    def skip(p: Tuple[str, ...], kind: str) -> bool:
        return ".".join(p) in covered
    yield from walk_data(owner, e.vars, skip=skip,
                         top_formula_vars=_UNIT_FORMULA_VARS)
    col = e.vars.get("color") if isinstance(e.vars, dict) else None
    if isinstance(col, str) and col.strip() and not color_ok(col):
        yield Slot(f"{owner} `color`", col, "eval")
    for sname, inst in sorted((e.status or {}).items()):
        if isinstance(inst, dict):
            yield from walk_data(f"{owner} status `{sname}`", inst)


def _covered_paths(m: Match, e: Any) -> Set[str]:
    """Dotted var paths of the actions, held passives and held watchers
    the older generator already yields for unit `e`."""
    from action import discover_actions
    out: Set[str] = set()
    try:
        for acts in discover_actions(e, m.rules).values():
            for act in acts:
                out.add(act.full_path)
    except Exception:          # noqa: BLE001 - tolerant, as lint is
        pass
    try:
        for src, pid, spec, problem, sname in m.held_passive_entries(e):
            if sname is None and isinstance(spec, dict):
                out.add(f"{src}.{PASSIVES_KEY}.{pid}")
    except Exception:          # noqa: BLE001
        pass
    try:
        for src, wname, spec, problem in m.held_watchers(e):
            if problem is None and not src.startswith(("status:", "team:")):
                base = "" if src == "unit" else f"{src}."
                out.add(f"{base}{WATCHERS_KEY}.{wname}")
    except Exception:          # noqa: BLE001
        pass
    return out


def _status_def_extra(label: str, sdef: Any) -> Iterator[Slot]:
    """What the older generator doesn't read of a status definition:
    suspended_while, its actions (#412) and their data, modifier and
    sprite-effect records, in the definition, its data and its level
    entries (passives, watchers, ticks, hooks and `_unless` it reads)."""
    if not isinstance(sdef, dict):
        return
    sw = sdef.get("suspended_while")
    if isinstance(sw, str) and sw.strip():
        yield Slot(f"{label} suspended_while", sw, "eval")
    done = {"tick", "hooks", PASSIVES_KEY, WATCHERS_KEY, STATUS_LEVELS_FIELD,
            STATUS_VISIBILITY_FIELD, "data", "suspended_while"}
    done |= {f + UNLESS_SUFFIX for f in ACTION_RESTRICTION_FIELDS}

    def rest(d: Dict[str, Any], skip_keys: Set[str]) -> Dict[str, Any]:
        return {k: v for k, v in d.items() if k not in skip_keys}
    yield from walk_data(label, rest(sdef, done))
    data = sdef.get("data")
    if isinstance(data, dict):
        yield from walk_data(f"{label} data", rest(data, {PASSIVES_KEY,
                                                          WATCHERS_KEY}))
    for spec_key, ent in sorted((sdef.get(STATUS_LEVELS_FIELD) or {}).items()
                                if isinstance(sdef.get(STATUS_LEVELS_FIELD),
                                              dict) else ()):
        if isinstance(ent, dict):
            sw = ent.get("suspended_while")
            if isinstance(sw, str) and sw.strip():
                yield Slot(f"{label} level `{spec_key}` suspended_while", sw,
                           "eval")
            skip = {"tick", PASSIVES_KEY, WATCHERS_KEY,
                    STATUS_VISIBILITY_FIELD, "suspended_while"}
            skip |= {f + UNLESS_SUFFIX for f in ACTION_RESTRICTION_FIELDS}
            yield from walk_data(f"{label} level `{spec_key}`",
                                 rest(ent, skip))


def _zone_extra(label: str, z: Any) -> Iterator[Slot]:
    """What the older generator doesn't read of a zone or zone
    definition: move_block, zone actions (#338), looks and sprite
    effects, the rest of its data."""
    if not isinstance(z, dict):
        return
    data = z.get("data") if isinstance(z.get("data"), dict) else {}
    mb = data.get("move_block")
    if isinstance(mb, str) and mb.strip():
        yield Slot(f"{label} move_block", mb, "eval")
    yield from walk_data(f"{label} data", {k: v for k, v in data.items()
                                            if k not in ("block", "opaque",
                                                         "move_block")})
    acts = z.get("actions")
    if isinstance(acts, dict):
        for an, rec in sorted(acts.items()):
            yield from _action_record_slots(f"{label} action `{an}`", str(an),
                                            rec, "", f"actions.{an}")
    yield from walk_data(label, {k: z[k] for k in (LOOKS_KEY,
                                                   SPRITE_EFFECTS_KEY)
                                 if k in z})


def _tile_extra(label: str, data: Any) -> Iterator[Slot]:
    """What the older generator doesn't read of a tile's or a tile
    template's data: looks, sprite effects, actions and the rest."""
    if not isinstance(data, dict):
        return
    yield from walk_data(label, {k: v for k, v in data.items()
                                 if k not in ("hooks", "block", "opaque",
                                              "grant_condition")})


def match_slots(m: Match) -> Iterator[Slot]:
    """Every formula, command and table text match `m` stores (§3 of the
    design): the older lint generator's slots, labels unchanged, then
    the places it never read."""
    for t in _match_formula_slots(m):
        fp: Tuple[str, ...] = ()
        name = ""
        if t[0].startswith("function `"):
            name = t[0][len("function `"):-1]
            fn = m.formula_functions.get(name)
            fp = tuple(getattr(fn, "params", ()) or ())
        yield _slot(t, func_params=fp, func_name=name)
    for eid, e in sorted(m.entities.items()):
        yield from _unit_slots(m, e, _q(eid), _covered_paths(m, e))
    for mp in m.maps.values():
        for cid, rec in sorted(mp.corpses.items()):
            ent = rec.get("entity") if isinstance(rec, dict) else None
            if not isinstance(ent, dict):
                continue
            owner = f"corpse `{cid}`"
            yield from walk_data(owner, ent.get("vars") or {},
                                 top_formula_vars=_UNIT_FORMULA_VARS)
            for pid, p in sorted((ent.get("passives") or {}).items()):
                if isinstance(p, dict):
                    for t in _passive_slots(f"{owner} passive `{pid}`",
                                            p.get("formula"),
                                            p.get("condition")):
                        yield _slot(t)
            for sname, inst in sorted((ent.get("status") or {}).items()):
                yield from walk_data(f"{owner} status `{sname}`", inst)
    for sname, sdef in sorted(m.status_definitions.items()):
        yield from _status_def_extra(f"status `{sname}`", sdef)
    for tname, tpl in sorted(m.tile_templates.items()):
        yield from _tile_extra(f"tile template `{tname}`", tpl.data)
    many = len(m.maps) > 1
    for mp in m.maps.values():
        on = f" on `{mp.name}`" if many else ""
        for (x, y), tile in sorted(mp.tiles.items()):
            yield from _tile_extra(f"tile ({x},{y}){on}", tile)
        yield from walk_data(f"map `{mp.name}` var", mp.vars)
    for zname in m.zone_names():
        yield from _zone_extra(f"zone `{zname}`", m.find_zone(zname))
    for dname, zdef in sorted(m.zone_definitions.items()):
        yield from _zone_extra(f"zone definition `{dname}`", zdef)
    for team, td in sorted(m.team_data.items()):
        yield from walk_data(f"team `{team}` data",
                             {k: v for k, v in (td or {}).items()
                              if k != WATCHERS_KEY}
                             if isinstance(td, dict) else td)
    yield from walk_data("match var", m.vars if isinstance(m.vars, dict)
                         else {})
    for i, ent in enumerate(m.scheduled):
        body = ent.get("body") if isinstance(ent, dict) else None
        if isinstance(body, str) and body.strip():
            nm = ent.get("name", i)
            yield Slot(f"schedule `{nm}`", body, "exec",
                       frozenset({"args"}), "attr")
    for mn, body in sorted(m.macros.items()):
        yield Slot(f"macro `{mn}`", _entry_text(body), "command")
    for an, body in sorted(m.aliases.items()):
        yield Slot(f"alias `{an}`", _entry_text(body), "command")
    for tn, body in sorted(m.tables.items()):
        yield Slot(f"table `{tn}`", _entry_text(body), "table")


def _entry_text(v: Any) -> str:
    """A macro's / alias's / table's text (a record's body, #273)."""
    if isinstance(v, dict):
        return str(v.get("body", ""))
    return str(v)


def system_slots(mgr: Any, s: Any) -> Iterator[Slot]:
    """Every formula, command and table text system `s` stores, read
    through its chain (`system_value` / `system_library`)."""
    def rule_value(k: str) -> Any:
        return mgr.system_value(s, k)

    def library(kind: str) -> Dict[str, Any]:
        return mgr.system_library(s, kind)
    for t in _system_formula_slots(rule_value, library):
        name, fp = "", ()
        if t[0].startswith("function `"):
            name = t[0][len("function `"):-1]
            fn = _function_or_none(library("formula_functions").get(name))
            fp = tuple(fn.params) if fn is not None else ()
        yield _slot(t, func_params=fp, func_name=name)
    for sname, sdef in sorted(library("status_definitions").items()):
        yield from _status_def_extra(f"status `{sname}`", sdef)
    for tname, tdef in sorted(library("tile_templates").items()):
        if isinstance(tdef, dict):
            yield from _tile_extra(f"tile template `{tname}`",
                                   tdef.get("data"))
    for zname, zdef in sorted(library("zone_definitions").items()):
        yield from _zone_extra(f"zone definition `{zname}`", zdef)
    for kind, noun, mode in (("macros", "macro", "command"),
                             ("aliases", "alias", "command"),
                             ("tables", "table", "table")):
        for n, body in sorted(library(kind).items()):
            yield Slot(f"{noun} `{n}`", _entry_text(body), mode)


def _entity_dict_slots(owner: str, ent: Any) -> Iterator[Slot]:
    """The formulas of an entity-shaped dict (a template, a prefab's
    unit, a part): its vars, passives, statuses, parts."""
    if not isinstance(ent, dict):
        return
    yield from walk_data(owner, ent.get("vars") or {},
                         top_formula_vars=_UNIT_FORMULA_VARS)
    ps = ent.get("passives")
    for pid, p in sorted(ps.items() if isinstance(ps, dict) else []):
        if isinstance(p, dict):
            for t in _passive_slots(f"{owner} passive `{pid}`",
                                    p.get("formula"), p.get("condition")):
                yield _slot(t)
    st = ent.get("status")
    for sname, inst in sorted(st.items() if isinstance(st, dict) else []):
        yield from walk_data(f"{owner} status `{sname}`", inst)
    parts = ent.get("parts")
    for role, part in _records(parts):
        yield from _entity_dict_slots(f"{owner} part `{role}`", part)


def template_slots(name: str, tpl: Any) -> Iterator[Slot]:
    """Every formula a server template stores: an entity template's unit
    (parts included) and `on_spawn`, a partial's data and `on_give`."""
    if not isinstance(tpl, dict):
        return
    owner = f"template `{name}`"
    for ckey in (TEMPLATE_ON_GIVE_KEY, TEMPLATE_ON_SPAWN_KEY):
        src = tpl.get(ckey)
        if isinstance(src, str) and src.strip():
            yield Slot(f"{owner} {ckey}", src, "exec", action_mode=True)
    if tpl.get("kind") == "partial":
        yield from walk_data(owner, tpl.get("data") or {})
    else:
        yield from _entity_dict_slots(owner, tpl)


def prefab_slots(name: str, pf: Any) -> Iterator[Slot]:
    """Every formula a prefab stores: its units, tiles, zones and the
    definitions it carries."""
    if not isinstance(pf, dict):
        return
    owner = f"prefab `{name}`"
    for i, ent in enumerate(pf.get("units") or []):
        eid = ent.get("id", i) if isinstance(ent, dict) else i
        yield from _entity_dict_slots(f"{owner} unit `{eid}`", ent)
    for rec in pf.get("tiles") or []:
        if isinstance(rec, list) and len(rec) >= 3:
            yield from walk_data(f"{owner} tile ({rec[0]},{rec[1]})", rec[2])
    zones = pf.get("zones")
    for zname, z in sorted(zones.items() if isinstance(zones, dict) else []):
        yield from walk_data(f"{owner} zone `{zname}`", z)
    for rec in pf.get("corpses") or []:
        if isinstance(rec, list) and len(rec) >= 4 and isinstance(rec[3],
                                                                   dict):
            yield from _entity_dict_slots(f"{owner} corpse `{rec[2]}`",
                                          rec[3].get("entity"))
    defs = pf.get("definitions") or {}
    if isinstance(defs, dict):
        funcs = defs.get("functions") or defs.get("formula_functions") or {}
        for fname, fdef in sorted(funcs.items() if isinstance(funcs, dict)
                                  else []):
            fn = _function_or_none(fdef)
            if fn is not None:
                yield Slot(f"{owner} function `{fname}`", fn.body, "exec",
                           frozenset(fn.params), func_params=tuple(fn.params),
                           func_name=str(fname))
        yield from walk_data(f"{owner} definitions",
                             {k: v for k, v in defs.items()
                              if k not in ("functions", "formula_functions")})
# ---------------------------------------------------------------------------
# The name table (§4.3)
# ---------------------------------------------------------------------------

# The kinds of stored thing a formula names by text.
NAME_KINDS: Tuple[str, ...] = (
    "function", "status", "table", "zone", "zone_def", "tile_template",
    "template", "prefab", "event", "tag", "macro", "watcher", "schedule",
    "map", "team", "group", "action", "var_path", "rule", "passive",
    "formula", "command")

# Kinds a parameter takes by its name alone, unless NAME_ARGS says
# otherwise for that function.
_PARAM_DEFAULT_KIND: Dict[str, Optional[str]] = {
    "map": "map", "team": "team", "tag": "tag", "tags": "tag",
    "filt": "tag", "filter": "tag", "packet_tags": "tag",
    "definition": "zone_def",
}

_V = "var_path"
# Built-in function -> {parameter: kind or None}. A parameter whose name
# could name a stored thing (`_AMBIGUOUS_PARAMS`) must be listed (None
# when it names nothing the index tracks); the drift guard below refuses
# a function that leaves one out.
NAME_ARGS: Dict[str, Dict[str, Optional[str]]] = {
    # actions
    "action_forbidden_by": {"name": "action"},
    "action_get": {"name": "action", "key": None, "path": _V},
    "action_set": {"name": "action", "key": None, "path": _V},
    "action_tags_of": {"name": "action"},
    "action_var_path": {"name": "action", "path": _V},
    "actions_used": {"name": "action", "path": _V},
    "actions_used_add": {"name": "action", "path": _V},
    "actions_used_list": {"name": "action", "path": _V},
    "actions_used_remove": {"name": "action", "path": _V},
    "has_action": {"name": "action"},
    "immune_to_action": {"name": "action"},
    "use_action": {"name": "action"},
    # modifiers, dice, text
    "apply_mods": {"stat": None}, "list_mods": {"stat": None},
    "step_mods": {"stat": None}, "band": {"spec": None},
    "roll": {"spec": None, "label": None},
    "roll_dice": {"spec": None, "label": None},
    "roll_mean": {"spec": None}, "roll_odds": {"spec": None},
    "roll_table": {"spec": None},
    "fmt": {"template": None}, "print": {"text": None},
    "say": {"text": None}, "say_to": {"text": None},
    "list_text": {"word": None}, "plural": {"word": None},
    "parse_duration": {"text": None}, "parse_moves": {"text": None},
    "get": {"key": None}, "with_key": {"key": None},
    "without_key": {"key": None},
    "event_get": {"key": None}, "event_has": {"key": None},
    "last_damage": {"which": None}, "last_healing": {"which": None},
    "corner_blocked": {"field": None},
    "cells_in_cone": {"body": None},
    "size_at_least": {"cat": None}, "size_at_most": {"cat": None},
    "size_is": {"cat": None}, "size_range": {"cat": None},
    # mounts
    "can_mount": {"slot": None}, "mount": {"slot": None},
    "slot_capacity": {"slot": None}, "slot_free": {"slot": None},
    "slot_riders": {"slot": None}, "switch_slot": {"slot": None},
    # schedules
    "schedule": {"body": "formula", "name": "schedule"},
    "schedule_on": {"body": "formula", "name": "schedule"},
    "cancel_schedule": {"name": "schedule"},
    "schedule_left": {"name": "schedule"},
    # zones
    "cell_in_zone": {"name": "zone"}, "create_zone": {"name": "zone"},
    "delete_zone": {"name": "zone"}, "entities_in_zone": {"name": "zone"},
    "in_zone": {"name": "zone"}, "zone_add_cell": {"name": "zone"},
    "zone_anchor": {"name": "zone"}, "zone_anchor_of": {"name": "zone"},
    "zone_can_move": {"name": "zone"}, "zone_cells": {"name": "zone"},
    "zone_def_of": {"name": "zone"},
    "zone_del": {"name": "zone", "path": None},
    "zone_distance": {"zone": "zone"}, "zone_exists": {"name": "zone"},
    "zone_face": {"name": "zone"}, "zone_facing": {"name": "zone"},
    "zone_fill": {"name": "zone"},
    "zone_get": {"name": "zone", "path": None},
    "zone_grant": {"name": "zone", "status": "status"},
    "zone_grants": {"name": "zone"},
    "zone_has": {"name": "zone", "path": None},
    "zone_has_tag": {"name": "zone"},
    "zone_keys": {"name": "zone", "path": None},
    "zone_move": {"name": "zone"}, "zone_owner": {"name": "zone"},
    "zone_place": {"name": "zone"}, "zone_remove_cell": {"name": "zone"},
    "zone_set": {"name": "zone", "path": None},
    "zone_set_owner": {"name": "zone"}, "zone_shift": {"name": "zone"},
    "zone_size": {"name": "zone"}, "zone_spawn": {"name": "zone"},
    "zone_step": {"name": "zone"}, "zone_tags": {"name": "zone"},
    "zone_unanchor": {"name": "zone"},
    "zone_ungrant": {"name": "zone", "status": "status"},
    "emit": {"name": "event", "zone": "zone"},
    # unit vars and stores
    "container_has_tag": {"path": _V}, "container_tags": {"path": _V},
    "corpse_has": {"path": _V}, "corpse_var": {"path": _V},
    "corpse_var_del": {"path": _V}, "corpse_var_set": {"path": _V},
    "entities_with_var": {"path": _V},
    "highest_var": {"path": _V}, "lowest_var": {"path": _V},
    "item_add": {"path": _V, "field": None},
    "item_consume": {"path": _V, "field": None},
    "var_add": {"path": _V}, "var_clear": {"path": _V},
    "var_copy": {"src_path": _V, "dest_path": _V},
    "var_move": {"src_path": _V, "dest_path": _V},
    "var_count": {"path": _V}, "var_del": {"path": _V},
    "var_get": {"path": _V}, "var_has": {"path": _V},
    "var_has_key": {"path": _V, "key": None}, "var_keys": {"path": _V},
    "var_max_key": {"path": _V}, "var_min_key": {"path": _V},
    "var_pick_random": {"path": _V}, "var_set": {"path": _V},
    "var_sum": {"path": _V}, "var_sum_field": {"path": _V, "field": None},
    "summon_from": {"path": _V}, "template_of": {"path": _V},
    "revert": {"stash_path": _V},
    "transform": {"template": "template", "stash_path": _V},
    "replace_form": {"template": "template", "stash_path": _V},
    "deal_damage": {"pool": _V}, "damage_forecast": {"pool": _V},
    "heal": {"pool": _V}, "healing_forecast": {"pool": _V},
    "step_move": {"pool": _V}, "step_new": {"pool": _V},
    "step_scale": {"f": None},
    "map_var_del": {"path": None}, "map_var_get": {"path": None},
    "map_var_has": {"path": None}, "map_var_keys": {"path": None},
    "map_var_set": {"path": None},
    "match_var_del": {"path": None}, "match_var_get": {"path": None},
    "match_var_has": {"path": None}, "match_var_keys": {"path": None},
    "match_var_set": {"path": None},
    "team_add": {"path": None}, "team_get": {"path": None},
    "team_has": {"path": None}, "team_set": {"path": None},
    "tile_del": {"path": None}, "tile_get": {"path": None},
    "tile_has": {"path": None}, "tile_set": {"path": None},
    "tile_place": {"template": "tile_template"},
    # statuses
    "corpse_status_get": {"name": "status", "path": None},
    "corpse_status_has": {"name": "status"},
    "entities_with_status": {"name": "status"},
    "is_status_immune": {"name": "status"},
    "status_active": {"name": "status"}, "status_add": {"name": "status"},
    "status_apply": {"name": "status"},
    "status_counter_add": {"name": "status", "field": None},
    "status_counter_set": {"name": "status", "field": None},
    "status_del": {"name": "status", "path": None},
    "status_duration": {"name": "status"}, "status_force": {"name": "status"},
    "status_get": {"name": "status", "path": None},
    "status_has": {"name": "status"},
    "status_has_path": {"name": "status", "path": None},
    "status_has_tag": {"name": "status"},
    "status_held_by": {"name": "status"},
    "status_layer_remove": {"name": "status"},
    "status_layer_set": {"name": "status"},
    "status_layers": {"name": "status"}, "status_level": {"name": "status"},
    "status_level_data": {"name": "status"},
    "status_remove": {"name": "status"},
    "status_resist_of": {"name": "status"},
    "status_resisted": {"name": "status"},
    "status_set": {"name": "status", "path": None},
    "status_source": {"name": "status"}, "status_tags": {"name": "status"},
    "status_transfer": {"name": "status"},
    # templates, prefabs, tables, rules, groups
    "give_template": {"path": _V, "name": "template"},
    "has_template": {"name": "template"},
    "template_data": {"name": "template", "path": None},
    "summon": {"template": None}, "summon_near": {"template": None},
    "summon_template": {"name": "template"},
    "summon_template_near": {"name": "template"},
    "prefab_size": {"name": "prefab"}, "stamp_prefab": {"name": "prefab"},
    "table_roll": {"name": "table", "path": None},
    "rule_get": {"name": "rule"},
    "group_add": {"name": "group"}, "group_has": {"name": "group"},
    "group_members": {"name": "group"}, "group_remove": {"name": "group"},
    "group_size": {"name": "group"}, "group_tp": {"group": "group"},
    # passives
    "gpassive_add": {"pid": "passive", "formula": "formula",
                     "condition": "formula"},
    "gpassive_enable": {"pid": "passive"},
    "gpassive_remove": {"pid": "passive"},
    "passive_add": {"pid": "passive", "formula": "formula",
                    "condition": "formula"},
    "passive_enable": {"pid": "passive"},
    "passive_remove": {"pid": "passive"},
    "passive_get": {"pid": "passive", "key": None},
    "passive_set": {"pid": "passive", "key": None},
    "team_passive_add": {"pid": "passive", "formula": "formula",
                         "condition": "formula"},
    "team_passive_enable": {"pid": "passive"},
    "team_passive_remove": {"pid": "passive"},
    # watchers
    "watch_add": {"name": "watcher", "condition": "formula",
                  "effect": "formula"},
    "watch_exists": {"name": "watcher"}, "watch_remove": {"name": "watcher"},
    "watcher_enable": {"name": "watcher"},
    # higher-order helpers
    "map_with": {"f": "function"}, "filter_with": {"f": "function"},
    "sort_by": {"f": "function"},
    "format_duration": {}, "split_units": {},
}

# The mode a `formula` argument runs in, per function and parameter.
_FORMULA_ARG_MODES: Dict[Tuple[str, str], str] = {
    ("schedule", "body"): "exec", ("schedule_on", "body"): "exec",
    ("watch_add", "condition"): "eval", ("watch_add", "effect"): "exec",
    ("passive_add", "formula"): "exec", ("passive_add", "condition"): "eval",
    ("gpassive_add", "formula"): "exec",
    ("gpassive_add", "condition"): "eval",
    ("team_passive_add", "formula"): "exec",
    ("team_passive_add", "condition"): "eval",
}

# Parameter names that could name a stored thing; a built-in taking one
# must list it in NAME_ARGS.
_AMBIGUOUS_PARAMS = frozenset({
    "name", "path", "template", "f", "fn", "func", "body", "formula",
    "condition", "effect", "pid", "stash_path", "src_path", "dest_path",
    "pool", "zone", "status", "event", "table", "prefab", "macro",
    "watcher", "group", "rule", "key", "field", "stat", "which", "slot",
    "spec", "word", "text", "label", "cat"})

# Action builtins that take a name or a text (not in the namespace's
# signatures): cmd(<command line>).
_BUILTIN_ARGS: Dict[str, List[Optional[str]]] = {"cmd": ["command"]}

_SIGNATURES: Optional[Dict[str, List[str]]] = None


def signatures() -> Dict[str, List[str]]:
    """Built-in function -> its parameter names in order (the engine's
    own `_`-prefixed ones left out), read once from a throwaway match's
    namespace as `function_reference` does."""
    global _SIGNATURES
    if _SIGNATURES is not None:
        return _SIGNATURES
    import inspect
    from logic import MatchManager
    mgr = MatchManager()
    mgr.create_match("idx", "idx", 2, 2)
    ns = _formula.FormulaEngine(mgr.matches["idx"])._namespace(
        _formula.EvalCtx())
    out: Dict[str, List[str]] = {}
    for name in sorted(set(_formula._MATCH_FUNC_NAMES)
                       | set(_formula._ALLOWED_FUNCS)):
        fn = _formula._ALLOWED_FUNCS.get(name) or ns.get(name)
        raw = inspect.unwrap(fn) if callable(fn) else fn
        try:
            out[name] = [p.name for p in
                         inspect.signature(raw).parameters.values()
                         if not p.name.startswith("_")
                         and p.kind not in (p.VAR_POSITIONAL,
                                            p.VAR_KEYWORD)]
        except (TypeError, ValueError):
            out[name] = []
    _SIGNATURES = out
    return out


def param_kind(fname: str, param: str) -> Optional[str]:
    """The kind of stored thing parameter `param` of built-in `fname`
    names (None: nothing the index tracks)."""
    table = NAME_ARGS.get(fname)
    if table is not None and param in table:
        return table[param]
    return _PARAM_DEFAULT_KIND.get(param)


def name_table_drift() -> List[str]:
    """Built-ins taking a parameter `_AMBIGUOUS_PARAMS` names that
    NAME_ARGS doesn't classify, and NAME_ARGS entries naming a function
    or a parameter that doesn't exist (§4.3)."""
    sigs = signatures()
    out: List[str] = []
    for fname, params in sorted(sigs.items()):
        for p in params:
            if p in _AMBIGUOUS_PARAMS and p not in NAME_ARGS.get(fname, {}):
                out.append(f"{fname}({p})")
    for fname, table in sorted(NAME_ARGS.items()):
        if fname not in sigs:
            out.append(f"{fname}: no such function")
            continue
        for p in table:
            if p not in sigs[fname]:
                out.append(f"{fname}({p}): no such parameter")
    return out


# ---------------------------------------------------------------------------
# The analysis (§4)
# ---------------------------------------------------------------------------


class Ref(NamedTuple):
    """A name of a stored thing a formula gives: `kind`, `value`, the span
    of its literal (quotes included) in the stored text, its line, `via`
    (literal / local / list / param / text) and whether it is certain
    (False inside macro / alias text with holes, or a whole-word text
    mention)."""
    kind: str
    value: str
    span: Tuple[int, int]
    line: int
    via: str = "literal"
    certain: bool = True


class Unfollowed(NamedTuple):
    """A known name position whose value the index can't read (§4.5)."""
    kind: str
    span: Tuple[int, int]
    line: int
    reason: str


class VarRef(NamedTuple):
    """A var path a formula reads or writes. `root`: unit (a literal id,
    `unit`), token (self / this / current / parent), binding, local,
    param, store (`team:` / `zone:` / `map:` / `match` through a var
    function), source (an action's `source.` / `this_action.` chain) or
    match (`match.` / match vars)."""
    path: str
    root: str
    unit: Optional[str]
    span: Tuple[int, int]
    line: int
    write: bool


class Call(NamedTuple):
    name: str
    span: Tuple[int, int]
    line: int
    nargs: int
    keywords: Tuple[str, ...]


class UserCall(NamedTuple):
    """A call of a name the built-ins don't hold (a `!func`): its
    arguments by position / keyword, each the literals it resolves to
    (None: not resolvable) with spans, for following names through
    `!func` parameters (§4.5)."""
    name: str
    args: Tuple[Tuple[Any, Optional[Tuple[Tuple[str, Tuple[int, int], int, str], ...]], Tuple[int, int], int], ...]


class Analysis(NamedTuple):
    error: Optional[str]
    calls: Tuple[Call, ...]
    refs: Tuple[Ref, ...]
    unfollowed: Tuple[Unfollowed, ...]
    vars: Tuple[VarRef, ...]
    user_calls: Tuple[UserCall, ...]
    # parameter name -> kinds it reaches inside this body (a `!func`'s
    # parameters handed to a name position)
    param_kinds: Tuple[Tuple[str, Tuple[str, ...]], ...]
    # (parameter, callee, position-or-keyword): a parameter handed on to
    # another call unchanged, for chains of `!func`s
    param_flows: Tuple[Tuple[str, str, Any], ...]


_EMPTY = Analysis(None, (), (), (), (), (), (), ())
_MEMO: Dict[Tuple[Any, ...], Analysis] = {}
MEMO_LIMIT = 5000

_TOKENS = frozenset({"self", "this", "current", "parent"})
_STORE_PREFIXES = ("team:", "zone:", "map:")


class _Text:
    """Stored text and the normalized text the parser reads, with the
    map between their offsets (a chat body's two-character `\\n` is one
    character to the parser)."""

    def __init__(self, stored: str):
        self.stored = stored
        norm: List[str] = []
        back: List[int] = []
        i = 0
        while i < len(stored):
            two = stored[i:i + 2]
            if two in ("\\n", "\\t"):
                norm.append("\n" if two == "\\n" else "\t")
                back.append(i)
                i += 2
                continue
            norm.append(stored[i])
            back.append(i)
            i += 1
        back.append(len(stored))
        self.norm = "".join(norm)
        self.back = back
        self.line_starts = [0]
        for j, c in enumerate(self.norm):
            if c == "\n":
                self.line_starts.append(j + 1)
        self.lines = self.norm.split("\n")

    def offset(self, lineno: int, col_bytes: int) -> int:
        """The stored-text offset of a node position (1-based line, UTF-8
        byte column, as `ast` gives them)."""
        line = self.lines[lineno - 1] if lineno - 1 < len(self.lines) else ""
        col = len(line.encode("utf-8")[:col_bytes].decode("utf-8",
                                                           "ignore"))
        start = self.line_starts[lineno - 1] if lineno - 1 < len(
            self.line_starts) else len(self.norm)
        return self.back[min(start + col, len(self.back) - 1)]

    def span(self, node: ast.AST) -> Tuple[int, int]:
        return (self.offset(node.lineno, node.col_offset),
                self.offset(node.end_lineno, node.end_col_offset))

    def line_of(self, offset: int) -> int:
        """The 1-based normalized line holding stored offset `offset`."""
        n = 0
        for j, b in enumerate(self.back):
            if b >= offset:
                n = j
                break
        else:
            n = len(self.norm)
        lo = 0
        for k, st in enumerate(self.line_starts):
            if st <= n:
                lo = k
        return lo + 1


def _binding_names() -> frozenset:
    names = set(_formula.HOOK_CONTEXT_NAMES)
    for n in ("actor", "target", "args", "source", "vehicle", "rider",
              "slot", "incoming", "affected", "this_action", "this_passive",
              "this_passive_unit", "this_hook_unit", "reaction_target",
              "reaction_args", "action_name", "action_tags", "source_zone",
              "data", "killer", "victim", "removed_by"):
        names.add(n)
    names |= set(getattr(_formula, "_ACTION_BINDING_NAMES", ()) or ())
    return frozenset(names)


_BINDINGS: Optional[frozenset] = None


def _bindings() -> frozenset:
    global _BINDINGS
    if _BINDINGS is None:
        _BINDINGS = _binding_names()
    return _BINDINGS


def analyze(text: Any, mode: str, params: Iterable[str] = (),
            func_params: Iterable[str] = ()) -> Analysis:
    """What stored text `text` refers to (§4.2), memoized by (text, mode,
    params). `mode` eval / exec / command / table."""
    if not isinstance(text, str) or not text.strip():
        return _EMPTY
    key = (text, mode, frozenset(params), tuple(func_params))
    got = _MEMO.get(key)
    if got is not None:
        return got
    if mode == "command":
        res = _analyze_command(text)
    elif mode == "table":
        res = _analyze_table(text)
    else:
        res = _Analyzer(text, mode, frozenset(params),
                        tuple(func_params)).run()
    if len(_MEMO) >= MEMO_LIMIT:
        _MEMO.clear()
    _MEMO[key] = res
    return res


class _Analyzer:
    def __init__(self, text: str, mode: str, params: frozenset,
                 func_params: Tuple[str, ...]):
        self.t = _Text(text)
        self.mode = "eval" if mode == "eval" else "exec"
        self.params = params
        self.func_params = func_params
        self.calls: List[Call] = []
        self.refs: List[Ref] = []
        self.unf: List[Unfollowed] = []
        self.vars: List[VarRef] = []
        self.ucalls: List[UserCall] = []
        self.pkinds: Dict[str, Set[str]] = {}
        self.pflows: List[Tuple[str, str, Any]] = []
        self.locals: Dict[str, Optional[List[ast.AST]]] = {}

    def run(self) -> Analysis:
        try:
            tree = ast.parse(self.t.norm, mode=self.mode)
        except SyntaxError as ex:
            if self.mode == "eval":
                try:
                    tree = ast.parse(self.t.norm, mode="exec")
                except SyntaxError:
                    return _EMPTY._replace(error=str(ex.msg))
            else:
                return _EMPTY._replace(error=str(ex.msg))
        self._collect_locals(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                self._call(node)
            elif isinstance(node, ast.Attribute):
                self._attr_chain(node)
        return Analysis(None, tuple(self.calls), tuple(self.refs),
                        tuple(self.unf), tuple(self.vars),
                        tuple(self.ucalls),
                        tuple((k, tuple(sorted(v)))
                              for k, v in sorted(self.pkinds.items())),
                        tuple(self.pflows))

    # -- locals -------------------------------------------------------
    def _collect_locals(self, tree: ast.AST) -> None:
        """Each local name -> the literal nodes it is assigned, or None
        once any assignment isn't a literal (§4.5 rule 1); loop
        variables over a list of literals (rule 2)."""
        def note(name: str, value: Optional[ast.AST]) -> None:
            lits = self._literal_nodes(value) if value is not None else None
            cur = self.locals.get(name, [])
            if cur is None or lits is None:
                self.locals[name] = None
            else:
                self.locals[name] = cur + lits
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for tg in node.targets:
                    if isinstance(tg, ast.Name):
                        note(tg.id, node.value)
                    elif isinstance(tg, (ast.Tuple, ast.List)):
                        for el in tg.elts:
                            if isinstance(el, ast.Name):
                                note(el.id, None)
            elif isinstance(node, ast.AugAssign) and isinstance(node.target,
                                                                ast.Name):
                note(node.target.id, None)
            elif isinstance(node, ast.NamedExpr):
                note(node.target.id, node.value)
            elif isinstance(node, ast.For):
                it = node.iter
                lits = None
                if isinstance(it, ast.Call) and isinstance(it.func, ast.Name) \
                        and it.func.id == "each" and it.args:
                    lits = self._literal_nodes(it.args[0], elements=True)
                tgs = [node.target] if isinstance(node.target, ast.Name) \
                    else [e for e in getattr(node.target, "elts", [])
                          if isinstance(e, ast.Name)]
                for tg in tgs:
                    if lits is not None and isinstance(node.target, ast.Name):
                        cur = self.locals.get(tg.id, [])
                        self.locals[tg.id] = None if cur is None \
                            else cur + lits
                    else:
                        self.locals[tg.id] = None

    def _literal_nodes(self, node: ast.AST, elements: bool = False
                       ) -> Optional[List[ast.AST]]:
        """The string literal nodes `node` evaluates to among: a string,
        a conditional between such, a list / tuple of strings indexed or
        picked from (`elements`: the list's items themselves). None when
        it isn't one of these."""
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return [node]
        if isinstance(node, ast.IfExp):
            a = self._literal_nodes(node.body)
            b = self._literal_nodes(node.orelse)
            return a + b if a is not None and b is not None else None
        if isinstance(node, (ast.List, ast.Tuple)) and elements:
            out: List[ast.AST] = []
            for el in node.elts:
                got = self._literal_nodes(el)
                if got is None:
                    return None
                out += got
            return out
        if isinstance(node, ast.Subscript) and isinstance(
                node.value, (ast.List, ast.Tuple, ast.Dict)):
            src = node.value.values if isinstance(node.value, ast.Dict) \
                else node.value.elts
            out = []
            for el in src:
                got = self._literal_nodes(el)
                if got is None:
                    return None
                out += got
            return out
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and node.func.id in ("pick", "shuffle") and node.args:
            return self._literal_nodes(node.args[0], elements=True)
        if isinstance(node, ast.Name) and node.id in self.locals:
            return self.locals[node.id]
        return None

    # -- one value in a known position -------------------------------
    def _resolve(self, node: ast.AST) -> Optional[List[Tuple[str, ast.AST, str]]]:
        """(value, literal node, via) for each name `node` gives, or None
        when it can't be read. A `!func` parameter is handled by the
        caller."""
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return [(node.value, node, "literal")]
        lits = self._literal_nodes(node)
        if lits is None:
            return None
        via = "local" if isinstance(node, ast.Name) else (
            "list" if not isinstance(node, (ast.Constant, ast.IfExp))
            else "literal")
        return [(n.value, n, via) for n in lits
                if isinstance(n, ast.Constant) and isinstance(n.value, str)]

    def _named(self, kind: str, node: ast.AST, fname: str = "",
               param: str = "") -> None:
        """Record what `node`, sitting in a kind-`kind` position, names."""
        if kind == "formula":
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self._nested(node, _FORMULA_ARG_MODES.get((fname, param),
                                                          "exec"))
            else:
                self._unfollowed(kind, node, "a formula built at run time")
            return
        if kind == "command":
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self._nested(node, "command")
            else:
                self._unfollowed(kind, node, "a command built at run time")
            return
        if isinstance(node, ast.Name) and node.id in self.func_params \
                and node.id not in self.locals:
            self.pkinds.setdefault(node.id, set()).add(kind)
            return
        got = self._resolve(node)
        if got is None:
            self._unfollowed(kind, node, _why(node))
            return
        for value, lit, via in got:
            sp = self.t.span(lit)
            self.refs.append(Ref(kind, value, sp, lit.lineno, via))

    def _unfollowed(self, kind: str, node: ast.AST, reason: str) -> None:
        sp = self.t.span(node)
        self.unf.append(Unfollowed(kind, sp, node.lineno, reason))

    def _nested(self, node: ast.Constant, mode: str) -> None:
        """A string literal holding a formula or a command: analysed in
        its own right, its results moved into this text (spans are those
        of the literal's own text when it holds no escapes, else the
        whole literal's)."""
        inner = analyze(node.value, mode)
        sp = self.t.span(node)
        raw = self.t.stored[sp[0]:sp[1]]
        q = raw[:1] if raw[:1] in "'\"" else ""
        body = raw[1:-1] if q and raw.endswith(q) else None
        exact = body is not None and body == node.value
        base = sp[0] + 1 if exact else None

        def move(s: Tuple[int, int]) -> Tuple[int, int]:
            return (base + s[0], base + s[1]) if base is not None else sp
        for r in inner.refs:
            self.refs.append(r._replace(span=move(r.span), line=node.lineno,
                                        certain=r.certain and exact))
        for u in inner.unfollowed:
            self.unf.append(u._replace(span=move(u.span), line=node.lineno))
        for c in inner.calls:
            self.calls.append(c._replace(span=move(c.span), line=node.lineno))
        for v in inner.vars:
            self.vars.append(v._replace(span=move(v.span), line=node.lineno))
        for uc in inner.user_calls:
            self.ucalls.append(UserCall(uc.name, tuple(
                (k, (tuple((val, move(s), node.lineno, via)
                           for val, s, _ln, via in lits)
                     if lits is not None else None), move(asp), node.lineno)
                for k, lits, asp, _ln in uc.args)))

    # -- calls --------------------------------------------------------
    def _call(self, node: ast.Call) -> None:
        if not isinstance(node.func, ast.Name):
            return
        fname = node.func.id
        sp = self.t.span(node.func)
        self.calls.append(Call(fname, sp, node.lineno, len(node.args),
                               tuple(k.arg for k in node.keywords
                                     if k.arg is not None)))
        sigs = signatures()
        if fname in _BUILTIN_ARGS:
            for kind, arg in zip(_BUILTIN_ARGS[fname], node.args):
                if kind:
                    self._named(kind, arg, fname)
            return
        if fname in sigs:
            params = sigs[fname]
            pairs: List[Tuple[str, ast.AST]] = []
            for i, arg in enumerate(node.args):
                if i < len(params):
                    pairs.append((params[i], arg))
            for kw in node.keywords:
                if kw.arg is not None:
                    pairs.append((kw.arg, kw.value))
            first = node.args[0] if node.args else None
            for pname, arg in pairs:
                kind = param_kind(fname, pname)
                if kind is None:
                    continue
                if kind == "var_path":
                    self._var_arg(fname, arg, first, pname)
                    continue
                if kind == "function" and isinstance(arg, ast.Lambda):
                    continue
                self._named(kind, arg, fname, pname)
            return
        if fname in _formula._ENGINE_HELPER_NAMES or fname in getattr(
                _formula, "_ACTION_BUILTINS", ()):
            return
        # A `!func` (or an unknown name): its arguments, for following
        # names through its parameters.
        args = []
        for i, arg in enumerate(node.args):
            args.append((i, self._user_arg(arg, fname, i),
                         self.t.span(arg), arg.lineno))
        for kw in node.keywords:
            if kw.arg is not None:
                args.append((kw.arg, self._user_arg(kw.value, fname, kw.arg),
                             self.t.span(kw.value), kw.value.lineno))
        self.ucalls.append(UserCall(fname, tuple(args)))

    def _user_arg(self, node: ast.AST, callee: str, pos: Any):
        if isinstance(node, ast.Name) and node.id in self.func_params \
                and node.id not in self.locals:
            self.pflows.append((node.id, callee, pos))
            return _PARAM_FLOW
        got = self._resolve(node)
        if got is None:
            return None
        return tuple((v, self.t.span(n), n.lineno, via) for v, n, via in got)

    def _var_arg(self, fname: str, node: ast.AST, first: Optional[ast.AST],
                 pname: str) -> None:
        """A var path argument of a var function: recorded with the root
        its first argument names (a unit id, a store, a token...)."""
        root, unit = "unit", None
        if pname == "dest_path":
            first = None
        if first is not None:
            root, unit = self._unit_root(first)
            if isinstance(first, ast.Constant) and isinstance(first.value,
                                                              str):
                v = first.value
                if v == "match" or v.startswith(_STORE_PREFIXES):
                    root, unit = "store", v
        got = self._resolve(node)
        if got is None:
            if isinstance(node, ast.Name) and node.id in self.func_params:
                return
            self._unfollowed("var_path", node, _why(node))
            return
        for value, lit, via in got:
            sp = self.t.span(lit)
            self.vars.append(VarRef(value, root, unit, sp, lit.lineno,
                                    fname in _VAR_WRITERS))

    def _unit_root(self, node: ast.AST) -> Tuple[str, Optional[str]]:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return "unit", node.value
        if isinstance(node, ast.Name):
            n = node.id
            if n in _TOKENS:
                return "token", n
            if n in self.locals or n in self.func_params:
                return "local", None
            if n in self.params or n in _bindings():
                return "binding", n
            return "unit", n
        return "local", None

    # -- entity[X].a.b and other attribute chains ---------------------
    def _attr_chain(self, node: ast.Attribute) -> None:
        """Record the outermost attribute chain rooted at entity[X],
        `match`, or an action's attribute roots."""
        parent_attr = getattr(node, "_fi_inner", False)
        if parent_attr:
            return
        parts: List[str] = []
        cur: ast.AST = node
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            if isinstance(cur.value, ast.Attribute):
                cur.value._fi_inner = True          # type: ignore[attr-defined]
            cur = cur.value
        parts.reverse()
        path = ".".join(parts)
        write = isinstance(node.ctx, ast.Store) or bool(
            getattr(node, "_fi_aug", False))
        if isinstance(cur, ast.Subscript) and isinstance(cur.value, ast.Name) \
                and cur.value.id == "entity":
            idx = cur.slice
            root, unit = self._unit_root(idx)
            start = self.t.span(cur)[1] + 1
            end = self.t.span(node)[1]
            self.vars.append(VarRef(path, root, unit, (start, end),
                                    node.lineno, write))
            return
        if isinstance(cur, ast.Name):
            if cur.id == "match":
                start = self.t.span(cur)[1] + 1
                self.vars.append(VarRef(path, "match", None,
                                        (start, self.t.span(node)[1]),
                                        node.lineno, write))
            elif cur.id in ("source", "this_action"):
                start = self.t.span(cur)[1] + 1
                self.vars.append(VarRef(path, "source", cur.id,
                                        (start, self.t.span(node)[1]),
                                        node.lineno, write))


# A `!func`'s argument that is one of the calling function's own
# parameters: followed through the parameter chain (§4.5), never listed
# as unfollowed.
_PARAM_FLOW = "param"

_VAR_WRITERS = frozenset({
    "var_set", "var_del", "var_add", "var_clear", "item_add",
    "item_consume", "corpse_var_set", "corpse_var_del", "action_set"})


def _why(node: ast.AST) -> str:
    """Why a name position's value can't be read (§4.5)."""
    if isinstance(node, ast.Name):
        return f"`{node.id}` is set at run time"
    if isinstance(node, ast.Attribute):
        return "read from data"
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        return f"the result of `{node.func.id}()`"
    if isinstance(node, ast.BinOp):
        return "built from pieces"
    if isinstance(node, ast.JoinedStr):
        return "an f-string"
    if isinstance(node, ast.Subscript):
        return "read from data"
    return "computed"


# -- command lines and tables (§4.6) ---------------------------------------

_HOLE_RE = re.compile(r"\$\{[^}]*\}|\$[A-Za-z_@#][\w]*|\$\d+")
_QUOTED_RE = re.compile(r"\"((?:[^\"\\]|\\.)*)\"|'((?:[^'\\]|\\.)*)'")


def _analyze_command(text: str) -> Analysis:
    """Macro lines, alias expansions and `cmd()` texts: each `$()` piece
    as an expression, each quoted argument that parses as a formula, and
    the `macro run <name>` / `table roll <name>` words. Holes (`$1`,
    `${name}`, `$id`) are replaced by identifiers of the same length
    first; everything found on a line holding one is uncertain."""
    refs: List[Ref] = []
    unf: List[Unfollowed] = []
    calls: List[Call] = []
    vars_: List[VarRef] = []
    ucalls: List[UserCall] = []
    offset = 0
    for lineno, raw in enumerate(text.split("\n"), 1):
        holes = bool(_HOLE_RE.search(raw))
        line = _HOLE_RE.sub(lambda mo: "_" + "x" * (len(mo.group(0)) - 1),
                            raw)
        pieces: List[Tuple[int, str, str]] = []
        for a, b in _formula._dollar_spans(line):
            pieces.append((a + 2, line[a + 2:b - 1], "eval"))
        stripped = line.lstrip().lstrip("!")
        words = stripped.split()
        if stripped.startswith("eval ") and "$(" not in line:
            body_at = line.find("eval ") + 5
            body = line[body_at:].strip()
            lead = len(line[body_at:]) - len(line[body_at:].lstrip())
            if body[:1] in "'\"" and body.endswith(body[:1]) and len(body) > 1:
                pieces.append((body_at + lead + 1, body[1:-1], "exec"))
            else:
                pieces.append((body_at + lead, body, "exec"))
        else:
            for mo in _QUOTED_RE.finditer(line):
                if any(a <= mo.start() < b for a, b in
                       _formula._dollar_spans(line)):
                    continue
                inner = mo.group(1) if mo.group(1) is not None \
                    else mo.group(2)
                pieces.append((mo.start() + 1, inner, "exec"))
        for at, src, mode in pieces:
            got = analyze(src, mode)
            if got.error:
                continue

            def mv(s: Tuple[int, int]) -> Tuple[int, int]:
                return (offset + at + s[0], offset + at + s[1])
            for r in got.refs:
                refs.append(r._replace(span=mv(r.span), line=lineno,
                                       certain=r.certain and not holes))
            for u in got.unfollowed:
                unf.append(u._replace(span=mv(u.span), line=lineno))
            for c in got.calls:
                calls.append(c._replace(span=mv(c.span), line=lineno))
            for v in got.vars:
                vars_.append(v._replace(span=mv(v.span), line=lineno))
        for verb, kind in (("macro run", "macro"), ("table roll", "table"),
                           ("prefab stamp", "prefab"),
                           ("template spawn", "template"),
                           ("template give", "template")):
            vw = verb.split()
            if len(words) > len(vw) and words[:len(vw)] == vw:
                nm = words[len(vw)]
                at = line.find(nm, line.find(vw[-1]) + len(vw[-1]))
                if at >= 0 and not nm.startswith("_x"):
                    refs.append(Ref(kind, nm, (offset + at,
                                               offset + at + len(nm)),
                                    lineno, "text", not holes))
        offset += len(raw) + 1
    return Analysis(None, tuple(calls), tuple(refs), tuple(unf),
                    tuple(vars_), tuple(ucalls), (), ())


_TABLE_REF_RE = re.compile(r"@([A-Za-z0-9_-]+)")


def _analyze_table(text: str) -> Analysis:
    """A named table's text: its `@<table>` entries."""
    refs: List[Ref] = []
    for mo in _TABLE_REF_RE.finditer(text):
        a, b = mo.span(1)
        line = text.count("\n", 0, a) + 1
        refs.append(Ref("table", mo.group(1), (a, b), line, "text"))
    return _EMPTY._replace(refs=tuple(refs))


def line_text(text: str, line: int) -> str:
    """Line `line` (1-based) of a stored text as the parser reads it."""
    lines = normalize_body_source(text).split("\n")
    return lines[line - 1] if 0 < line <= len(lines) else ""


# ---------------------------------------------------------------------------
# Queries (§4.4)
# ---------------------------------------------------------------------------


class Hit(NamedTuple):
    """One place a query found: the slot's label, the line, the span in
    the slot's stored text, whether it is certain, and how it was found
    (literal / local / list / param / call / text / var)."""
    where: str
    line: int
    text: str
    span: Tuple[int, int]
    certain: bool
    via: str


class Found(NamedTuple):
    hits: List[Hit]
    unfollowed: List[Hit]


def _analysis(sl: Slot) -> Analysis:
    if sl.mode not in ("eval", "exec", "command", "table"):
        return _EMPTY
    return analyze(sl.text, sl.mode, sl.params, sl.func_params)


def func_param_kinds(slots: List[Slot],
                     funcs: Dict[str, Tuple[Tuple[str, ...], Dict[str, Any]]]
                     ) -> Dict[str, Dict[str, Set[str]]]:
    """`!func` name -> parameter -> the kinds of stored thing it reaches
    (§4.5 rule 3): directly, or handed on to another `!func`'s parameter,
    repeated until nothing new turns up."""
    kinds: Dict[str, Dict[str, Set[str]]] = {}
    flows: List[Tuple[str, str, str, Any]] = []
    for sl in slots:
        if not sl.func_name:
            continue
        a = _analysis(sl)
        k = kinds.setdefault(sl.func_name, {})
        for p, ks in a.param_kinds:
            k.setdefault(p, set()).update(ks)
        for p, callee, pos in a.param_flows:
            flows.append((sl.func_name, p, callee, pos))
    changed = True
    rounds = 0
    while changed and rounds < 50:
        changed, rounds = False, rounds + 1
        for f, p, callee, pos in flows:
            cparams = funcs.get(callee, ((), {}))[0]
            cp = cparams[pos] if isinstance(pos, int) and pos < len(
                cparams) else (pos if isinstance(pos, str) else None)
            if cp is None:
                continue
            got = kinds.get(callee, {}).get(cp, set())
            cur = kinds.setdefault(f, {}).setdefault(p, set())
            if not got <= cur:
                cur.update(got)
                changed = True
    return kinds


def _user_call_param(funcs: Dict[str, Tuple[Tuple[str, ...], Dict[str, Any]]],
                     callee: str, pos: Any) -> Optional[str]:
    params = funcs.get(callee, ((), {}))[0]
    if isinstance(pos, int):
        return params[pos] if pos < len(params) else None
    return pos if pos in params else None


def find(slots: List[Slot], query: Tuple[Any, ...],
         funcs: Optional[Dict[str, Tuple[Tuple[str, ...], Dict[str, Any]]]]
         = None) -> Found:
    """Run one query (§4.4) over `slots`. `query`:
    ("text", s, case_insensitive) / ("call", fn) / ("var", path, unit) /
    ("name", kind, name). `funcs`: the scope's `!func`s as
    name -> (params, defaults), for following names through them."""
    funcs = funcs or {}
    hits: List[Hit] = []
    unf: List[Hit] = []
    qk = query[0]
    pkinds = func_param_kinds(slots, funcs) if qk in ("name", "call") \
        else {}

    def hit(sl: Slot, line: int, span: Tuple[int, int], certain: bool,
            via: str) -> Hit:
        return Hit(sl.where, line, line_text(sl.text, line).strip(), span,
                   certain, via)
    for sl in slots:
        if not isinstance(sl.text, str) or not sl.text:
            continue
        if qk == "text":
            needle = query[1]
            nd = needle.lower() if query[2] else needle
            start = 0
            norm = normalize_body_source(sl.text)
            hay_n = norm.lower() if query[2] else norm
            seen_lines: Set[int] = set()
            while True:
                i = hay_n.find(nd, start)
                if i < 0:
                    break
                line = hay_n.count("\n", 0, i) + 1
                if line not in seen_lines:
                    seen_lines.add(line)
                    hits.append(Hit(sl.where, line, line_text(sl.text, line
                                                             ).strip(),
                                    (i, i + len(nd)), True, "text"))
                start = i + max(1, len(nd))
            continue
        a = _analysis(sl)
        if qk == "call":
            fn = query[1]
            for c in a.calls:
                if c.name == fn:
                    hits.append(hit(sl, c.line, c.span, True, "call"))
            for r in a.refs:
                if r.kind == "function" and r.value == fn:
                    hits.append(hit(sl, r.line, r.span, r.certain, r.via))
            for u in a.unfollowed:
                if u.kind == "function":
                    unf.append(hit(sl, u.line, u.span, False, u.reason))
            continue
        if qk == "var":
            path, unit = query[1], query[2]
            lines: Dict[int, int] = {}
            for v in a.vars:
                if v.root in ("store", "match", "source"):
                    continue
                if not (v.path == path or v.path.startswith(path + ".")):
                    continue
                if unit is not None and v.root == "unit" and v.unit != unit:
                    continue
                h = hit(sl, v.line, v.span, v.root == "unit" or unit is None,
                        "var" + (" (writes)" if v.write else ""))
                if v.line in lines:
                    # One line reading and writing the path: one hit.
                    i = lines[v.line]
                    if v.write:
                        hits[i] = hits[i]._replace(via=h.via)
                    continue
                lines[v.line] = len(hits)
                hits.append(h)
            for u in a.unfollowed:
                if u.kind == "var_path":
                    unf.append(hit(sl, u.line, u.span, False, u.reason))
            continue
        # ("name", kind, name)
        kind, name = query[1], query[2]
        spans: List[Tuple[int, int]] = []
        for r in a.refs:
            if r.kind == kind and r.value == name:
                hits.append(hit(sl, r.line, r.span, r.certain, r.via))
                spans.append(r.span)
        if kind == "function":
            for c in a.calls:
                if c.name == name:
                    hits.append(hit(sl, c.line, c.span, True, "call"))
                    spans.append(c.span)
        for u in a.unfollowed:
            if u.kind == kind:
                unf.append(hit(sl, u.line, u.span, False, u.reason))
        for uc in a.user_calls:
            ck = pkinds.get(uc.name, {})
            for pos, lits, asp, ln in uc.args:
                p = _user_call_param(funcs, uc.name, pos)
                if p is None or kind not in ck.get(p, set()) \
                        or lits == _PARAM_FLOW:
                    continue
                if lits is None:
                    unf.append(hit(sl, ln, asp, False,
                                   f"passed to `{uc.name}`'s `{p}` at run "
                                   f"time"))
                    continue
                for val, sp, l2, _via in lits:
                    if val == name:
                        hits.append(hit(sl, l2, sp, True, "param"))
                        spans.append(sp)
        if sl.mode == "command":
            for mo in re.finditer(rf"(?<![\w$@.]){re.escape(name)}(?![\w])",
                                  sl.text):
                sp = mo.span()
                if any(a0 <= sp[0] < b0 for a0, b0 in spans):
                    continue
                line = sl.text.count("\n", 0, sp[0]) + 1
                hits.append(hit(sl, line, sp, False, "text"))
    if qk == "name":
        # A parameter default naming the thing (§4.5 rule 3).
        kind, name = query[1], query[2]
        for fname, (params, defaults) in sorted(funcs.items()):
            for p, dv in sorted((defaults or {}).items()):
                if dv == name and kind in pkinds.get(fname, {}).get(p,
                                                                   set()):
                    hits.append(Hit(f"function `{fname}` default of `{p}`",
                                    0, f"{p}={dv!r}", (0, 0), True,
                                    "default"))
    return Found(hits, unf)


def data_matches(stores: Iterable[Tuple[str, Any]], name: str,
                 limit: int = 1000) -> List[str]:
    """Where `name` sits in data as a whole value or a key (§4.5): each
    as `<store> <path>`. Possible matches only: a value holding the same
    word for another reason looks the same."""
    out: List[str] = []

    def walk(label: str, node: Any, path: str) -> None:
        if len(out) >= limit:
            return
        if isinstance(node, dict):
            for k, v in node.items():
                p = f"{path}.{k}" if path else str(k)
                if str(k) == name:
                    out.append(f"{label} key `{p}`")
                if isinstance(v, str):
                    if v == name:
                        out.append(f"{label} `{p}`")
                else:
                    walk(label, v, p)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                p = f"{path}.{i}" if path else str(i)
                if isinstance(v, str):
                    if v == name:
                        out.append(f"{label} `{p}`")
                else:
                    walk(label, v, p)
    for label, data in stores:
        walk(label, data, "")
    return out


def match_data_stores(m: Match) -> Iterator[Tuple[str, Any]]:
    """The data stores of a match a name could sit in (§4.5): units'
    vars, corpses', team data, match and map vars, zones' and tiles'
    data."""
    for eid, e in sorted(m.entities.items()):
        yield f"`{eid}` var", e.vars
    for mp in m.maps.values():
        for cid, rec in sorted(mp.corpses.items()):
            ent = rec.get("entity") if isinstance(rec, dict) else None
            if isinstance(ent, dict):
                yield f"corpse `{cid}` var", ent.get("vars") or {}
        yield f"map `{mp.name}` var", mp.vars
        for (x, y), tile in sorted(mp.tiles.items()):
            if isinstance(tile, dict):
                yield f"tile ({x},{y})", {k: v for k, v in tile.items()
                                          if k != "hooks"}
    for team, td in sorted(m.team_data.items()):
        yield f"team `{team}` data", td
    yield "match var", m.vars
    for zname in m.zone_names():
        z = m.find_zone(zname) or {}
        yield f"zone `{zname}` data", z.get("data") or {}


def scope_funcs(slots: List[Slot], defaults: Dict[str, Dict[str, Any]]
                ) -> Dict[str, Tuple[Tuple[str, ...], Dict[str, Any]]]:
    """The `!func`s among `slots` as name -> (params, defaults)."""
    out: Dict[str, Tuple[Tuple[str, ...], Dict[str, Any]]] = {}
    for sl in slots:
        if sl.func_name and sl.func_name not in out:
            out[sl.func_name] = (sl.func_params,
                                 dict(defaults.get(sl.func_name) or {}))
    return out


_drift = name_table_drift()
if _drift:
    raise RuntimeError("formula_index.NAME_ARGS doesn't classify: "
                       + ", ".join(_drift))
