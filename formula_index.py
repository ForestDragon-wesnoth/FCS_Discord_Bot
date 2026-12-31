"""The formula index (#568): every place a formula is stored (the slot
registry) and what each stored formula refers to (the analysis).

`docs/formula_index_design.md` is the agreed design; its §11 lists what
the index can't see (names built at run time, names kept as data, ...),
which every feature built on it inherits and says in its replies.

- The slot registry: `match_slots(m)`, `system_slots(mgr, s)`,
  `template_slots(name, tpl)`, `prefab_slots(name, pf)` yield `Slot`s.
  `_system_formula_slots` (a system's formulas as an import checks
  them) is the older, narrower list.
- The analysis: `analyze(text, mode)` (memoized by text) records calls,
  var references and names in known argument positions (`NAME_ARGS`,
  drift-guarded at import), follows the simple run-time names (a local
  assigned only literals, a list of literals, a `!func` parameter) and
  lists the rest as unfollowed.
- Queries: `find_refs(slots, ...)` and `data_matches(...)`.
"""
from __future__ import annotations

import ast
import copy
import json
import keyword
import re
from typing import (Any, Callable, Dict, Iterable, Iterator, List,
                    NamedTuple, Optional, Set, Tuple)

from logic import (ACTION_CHANGES_KEY, Match, RULES_REGISTRY, STATUS_UNLESS_FIELDS,
                   UNLESS_SUFFIX, STATUS_LEVELS_FIELD, PASSIVES_KEY,
                   PASSIVE_DATA_ROOTS, STATUS_VISIBILITY_FIELD,
                   normalize_zone_def, VTTError, FormulaFunction,
                   WATCHERS_KEY, LOOKS_KEY, SPRITE_EFFECTS_KEY,
                   OVERLAY_EFFECTS_KEY, TEMPLATE_ON_GIVE_KEY,
                   TEMPLATE_ON_SPAWN_KEY, STATUS_DEF_HOOKS, binding_kind,
                   near_names, by_name, STATUS_AURA_FIELD, FORMULAS_KEY,
                   TEMPLATE_MARKER, TEMPLATE_LAYERS, is_change, has_changes,
                   stored_formula as _stored_formula, CUSTOM_RULE_PREFIX,
                   parse_func_params)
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
    for wname, spec in by_name((bundle if isinstance(bundle, dict)
                               else {}).items()):
        out.append((f"watcher `{wname}`", spec))
    levels = sdef.get(STATUS_LEVELS_FIELD)
    for spec_key, entry in by_name((levels if isinstance(levels, dict)
                                   else {}).items()):
        bundle = entry.get("watchers") if isinstance(entry, dict) else None
        for wname, spec in by_name((bundle if isinstance(bundle, dict)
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
    for spec_key, entry in by_name((levels if isinstance(levels, dict)
                                   else {}).items()):
        if isinstance(entry, dict):
            places.append((f"level {spec_key} ", entry.get(PASSIVES_KEY)))
    for where, bundle in places:
        for pid, rec in by_name((bundle if isinstance(bundle, dict)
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


def custom_rule_params(spec: Dict[str, Any]) -> frozenset:
    """The names the text of a custom formula rule (#715) reads: its
    parameters."""
    try:
        return frozenset(parse_func_params(str(spec.get("params") or ""))[0])
    except VTTError:
        return frozenset()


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
    for rname, spec in by_name(_dict(library("custom_rules")).items()):
        if _dict(spec).get("type") != "formula":
            continue
        params = custom_rule_params(spec)
        yield (f"custom rule `{rname}` default", spec.get("default"), "exec",
               params, "attr")
        yield (f"custom rule `{rname}`",
               rule_value(CUSTOM_RULE_PREFIX + rname), "exec", params, "attr")
    for spec in rule_value("default_entity_passives") or []:
        if isinstance(spec, dict):
            yield from _passive_slots(f"default passive `{spec.get('id')}`",
                                      spec.get("formula"),
                                      spec.get("condition"))
    for tname, tdef in by_name(_dict(library("tile_templates")).items()):
        tdef = _dict(tdef)
        for when, src in by_name(_dict(tdef.get("hooks")).items()):
            yield (f"tile template `{tname}` hook `{when}`", src, "exec",
                   frozenset(), False)
        for key in ("block", "opaque"):
            yield (f"tile template `{tname}` {key}",
                   _dict(tdef.get("data")).get(key), "eval", frozenset(),
                   False)
        yield (f"tile template `{tname}` grant_condition",
               tdef.get("grant_condition"), "eval", frozenset(), False)
    for fname, fdef in by_name(_dict(library("formula_functions")).items()):
        fn = _function_or_none(fdef)
        if fn is not None:
            yield (f"function `{fname}`", fn.body, "exec",
                   frozenset(fn.params), False)
    for lib_name, noun in (("damage_steps", "damage"),
                           ("healing_steps", "healing")):
        for sname, step in by_name(_dict(library(lib_name)).items()):
            yield (f"{noun} step `{sname}`", _dict(step).get("formula"),
                   "exec", frozenset(), True)
    statuses = by_name(_dict(library("status_definitions")).items())
    for sname, sdef in statuses:
        sdef = _dict(sdef)
        hooks = _dict(sdef.get("hooks"))
        for where, src in ([("tick", sdef.get("tick"))]
                           + [(f"{h} hook", hooks[h]) for h in by_name(hooks)]):
            yield (f"status `{sname}` {where}", src, "exec", frozenset(),
                   False)
        for fld in STATUS_UNLESS_FIELDS:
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
    for zname, zdef in by_name(_dict(library("zone_definitions")).items()):
        try:
            zdef = normalize_zone_def(zdef)
        except VTTError:
            continue
        for when, src in by_name(zdef["hooks"].items()):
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
    for spec, ent in by_name((levels or {}).items()):
        if not isinstance(ent, dict):
            continue
        if isinstance(ent.get("tick"), str) and ent["tick"].strip():
            out.append((f"level `{spec}` tick", ent["tick"], "exec"))
        src = ent.get(STATUS_VISIBILITY_FIELD)
        if isinstance(src, str) and src.strip():
            out.append((f"level `{spec}` {STATUS_VISIBILITY_FIELD}", src,
                        "eval"))
        for fld in STATUS_UNLESS_FIELDS:
            src = ent.get(fld + UNLESS_SUFFIX)
            if isinstance(src, str) and src.strip():
                out.append((f"level `{spec}` {fld}{UNLESS_SUFFIX}", src,
                            "eval"))
    return out

# ---------------------------------------------------------------------------
# The slot registry
# ---------------------------------------------------------------------------

Setter = Callable[[Tuple[str, ...], str], Any]


class Slot(NamedTuple):
    """One stored formula (or command / table text). `mode`: eval (an
    expression), exec (a program), command (macro lines, alias
    expansions, a `cmd()` text) or table (a named table's text). `lint`
    False for text found only because its key reads like a formula field
    (a GM's own data under `condition`, `body`, ...): searched, never
    linted. `func_params` / `func_name`: a `!func`'s parameters and name
    (for following names through them, §4.5). `write(text)` stores new
    text through the owner's own write path (§9.2 of the design); None
    where nothing may be rewritten."""
    where: str
    text: Any
    mode: str
    params: frozenset = frozenset()
    action_mode: Any = False
    lint: bool = True
    func_params: Tuple[str, ...] = ()
    func_name: str = ""
    write: Optional[Callable[[str], Any]] = None
    # #427: the HOOK_BINDINGS kinds whose fire sites run this text (a
    # passive's hooks, `tile:<hook>`, `zone:<hook>`, `status_tick`,
    # `watcher`); empty where the lint doesn't judge bindings (actions,
    # conditions, rules, functions).
    hooks: Tuple[str, ...] = ()


def _w(setter: Optional[Setter], path: Tuple[str, ...]
       ) -> Optional[Callable[[str], Any]]:
    """A slot's writer: `setter` bound to the text's path."""
    if setter is None:
        return None
    return lambda text, _p=path: setter(_p, text)


def los_when(spec: Any) -> Optional[Tuple[str, str]]:
    """A line kind (#107) holding a formula, `when:<expression>`, as
    (prefix, expression): the text before the expression (written back in
    front of a rewritten one) and the expression; None for any other
    kind."""
    if not isinstance(spec, str):
        return None
    lead = len(spec) - len(spec.lstrip())
    if spec[lead:lead + 5].lower() != "when:":
        return None
    rest = spec[lead + 5:]
    expr = rest.lstrip()
    if not expr.strip():
        return None
    return spec[:len(spec) - len(expr)], expr


def _los_slot(label: str, spec: Any, setter: Optional[Setter],
              path: Tuple[str, ...]) -> Iterator["Slot"]:
    """The slot of a `when:` line kind stored at `path` (#107, #479): its
    expression, written back behind its `when:` prefix."""
    got = los_when(spec)
    if got is None:
        return
    prefix, expr = got
    yield Slot(label, expr, "eval",
               write=(None if setter is None else
                      (lambda t, _p=path, _x=prefix: setter(_p, _x + t))))


def set_in(node: Any, path: Tuple[str, ...], value: Any) -> None:
    """Set `value` at `path` inside nested dicts / lists."""
    for seg in path[:-1]:
        node = node[int(seg)] if isinstance(node, list) else node[seg]
    last = path[-1]
    if isinstance(node, list):
        node[int(last)] = value
    else:
        node[last] = value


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
# An action record's text fields: (key, mode, action_mode, label suffix).
_ACTION_KEYS = (
    ("body", "exec", True, ""), ("prepare", "exec", True, " prepare"),
    ("cost", "exec", True, " cost"),
    ("affects", "eval", True, " affects"),
    ("target_condition", "eval", True, " target_condition"),
    ("condition", "eval", True, " condition"),
    ("before", "exec", True, " before"), ("after", "exec", True, " after"),
    ("auto_when", "eval", True, " auto_when"),
    ("cooldown", "eval", True, " cooldown"),
    ("list_note", "eval", True, " list_note"))


def _spans(line: str) -> List[Tuple[int, int]]:
    """The `$( ... )` pieces of a command line. A `$(` that never closes
    (an `if` directive holding "$(" as text) is read as text: one such
    macro line refused every rename and search of the match."""
    while True:
        try:
            return list(_formula._dollar_spans(line))
        except VTTError:
            at = line.rfind("$(")
            if at < 0:
                return []
            line = line[:at] + "  " + line[at + 2:]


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


def _str(v: Any) -> bool:
    return isinstance(v, str) and bool(v.strip())


def action_record_slots(label: str, rec: Any, path: Tuple[str, ...],
                        setter: Optional[Setter]) -> Iterator[Slot]:
    """The text fields of one action record (body, prepare, cost, its
    conditions, a reaction's halves, cooldown, list_note)."""
    if not isinstance(rec, dict):
        return
    from formula import program_locals
    pre = frozenset()
    if _str(rec.get("prepare")):
        try:
            pre = program_locals(rec["prepare"])
        except Exception:      # noqa: BLE001 - a prepare that doesn't parse
            pre = frozenset()
    ok = isinstance(rec.get("body"), str) or "before" in rec \
        or "after" in rec
    for key, mode, am, suffix in _ACTION_KEYS:
        src = rec.get(key)
        if _str(src):
            yield Slot(label + suffix, src, mode,
                       pre if key in ("body", "cost") else frozenset(), am,
                       lint=ok, write=_w(setter, path + (key,)))
    # Its own formulas, for eval_at(this_action, ...) (#656).
    yield from formula_entry_slots(f"{label} formula `{FORMULAS_KEY}",
                                   rec.get(FORMULAS_KEY),
                                   path + (FORMULAS_KEY,), setter)


def action_change_slots(label: str, rec: Any, path: Tuple[str, ...],
                        setter: Optional[Setter]) -> Iterator[Slot]:
    """The formulas of an action change (#702): its condition, the amounts
    written as expressions, and the expression fields of the action it
    sets."""
    if not isinstance(rec, dict):
        return

    def amounts(node: Any, at: Tuple[str, ...]) -> Iterator[Slot]:
        if isinstance(node, dict):
            for k, v in node.items():
                yield from amounts(v, at + (str(k),))
        elif _str(node):
            yield Slot(f"{label} {'.'.join(at[len(path):])}", node, "eval",
                       action_mode=True, write=_w(setter, at))
    if _str(rec.get("condition")):
        yield Slot(f"{label} condition", rec["condition"], "eval",
                   action_mode=True, write=_w(setter, path + ("condition",)))
    for word in ("mul", "add"):
        yield from amounts(rec.get(word), path + (word,))
        if isinstance(rec.get("source"), dict):
            yield from amounts(rec["source"].get(word),
                               path + ("source", word))
    fields = rec.get("set")
    for key, mode, am, _suffix in _ACTION_KEYS:
        if mode == "eval" and isinstance(fields, dict) \
                and _str(fields.get(key)):
            yield Slot(f"{label} set.{key}", fields[key], mode,
                       action_mode=am, write=_w(setter, path + ("set", key)))
    if isinstance(rec.get("source"), dict):
        # Plain data under a formula field's name, as any container's.
        yield from walk_data(label, rec["source"].get("set"),
                             path + ("source", "set"), setter=setter,
                             root_tag=None)


def passive_binding_kinds(when: Any) -> Tuple[str, ...]:
    """The HOOK_BINDINGS kinds of a passive firing on `when` (a hook, a
    comma list of hooks, `event:<name>`); () when it can't be read."""
    if not isinstance(when, str) or not when.strip():
        return ()
    return tuple(dict.fromkeys(
        binding_kind(h.strip()) for h in when.split(",") if h.strip()))


def passive_record_slots(label: str, rec: Any, path: Tuple[str, ...],
                         setter: Optional[Setter]) -> Iterator[Slot]:
    """A held passive record's formula and condition (#411, #461)."""
    if not isinstance(rec, dict):
        return
    kinds = passive_binding_kinds(rec.get("when"))
    if _str(rec.get("formula")):
        yield Slot(label, rec["formula"], "exec", PASSIVE_DATA_ROOTS, "attr",
                   write=_w(setter, path + ("formula",)), hooks=kinds)
    if _str(rec.get("condition")):
        yield Slot(f"{label} condition", rec["condition"], "eval",
                   PASSIVE_DATA_ROOTS, "attr",
                   write=_w(setter, path + ("condition",)), hooks=kinds)


def watcher_record_slots(label: str, rec: Any, path: Tuple[str, ...],
                         setter: Optional[Setter]) -> Iterator[Slot]:
    """A watcher record's condition and effect."""
    if not isinstance(rec, dict):
        return
    for key, mode in (("condition", "eval"), ("effect", "exec")):
        if _str(rec.get(key)):
            yield Slot(f"{label} {key}", rec[key], mode,
                       write=_w(setter, path + (key,)), hooks=("watcher",))


def _passive_obj_slots(label: str, p: Any,
                       after: Optional[Callable[[], Any]] = None
                       ) -> Iterator[Slot]:
    """A Passive object's formula and condition (global / team / unit),
    written on the object itself (`after` marks its owner changed)."""
    def setter(attr: str) -> Callable[[str], Any]:
        def write(text: str) -> None:
            setattr(p, attr, text)
            if after is not None:
                after()
        return write
    kinds = passive_binding_kinds(getattr(p, "when", None))
    if _str(getattr(p, "formula", None)):
        yield Slot(label, p.formula, "exec", PASSIVE_DATA_ROOTS, "attr",
                   write=setter("formula"), hooks=kinds)
    if _str(getattr(p, "condition", None)):
        yield Slot(f"{label} condition", p.condition, "eval",
                   PASSIVE_DATA_ROOTS, "attr", write=setter("condition"),
                   hooks=kinds)


def walk_data(owner: str, node: Any, path: Tuple[str, ...] = (), *,
              setter: Optional[Setter] = None,
              root_tag: Optional[str] = "unit",
              top_formula_vars: Tuple[str, ...] = ()) -> Iterator[Slot]:
    """Every formula found in a data tree (a unit's vars, a status
    instance, team / match / map data, a zone's or tile's data, a
    template's vars): actions, held passives and watchers, modifier
    records, looks and sprite-effect conditions, mount seats, hooks, and
    text under a formula field key (unlinted outside a record). `owner`
    starts every label; a passive or watcher in the tree's root reads
    ``(`<root_tag>`)`` after its name (none when root_tag is None).
    `setter(path, text)` writes a text back; the paths are from the
    tree's root."""
    if not isinstance(node, dict):
        if isinstance(node, list):
            for i, v in enumerate(node):
                yield from walk_data(owner, v, path + (str(i),),
                                     setter=setter, root_tag=root_tag)
        return

    def cont_of() -> str:
        c = ".".join(path)
        if c:
            return f" (`{c}`)"
        return f" (`{root_tag}`)" if root_tag else ""
    # The layers written out on a container (#673) come first: a rewrite of
    # one is in place before the container's own values are compared with it.
    for ks in (TEMPLATE_MARKER, TEMPLATE_LAYERS):
        ref = node.get(ks)
        at = path + (ks,) + (("layers",) if isinstance(ref, dict) else ())
        items = ref.get("layers") if isinstance(ref, dict) else ref
        for i, x in enumerate(items if isinstance(items, list) else []):
            if isinstance(x, dict):
                yield from walk_file_data(owner, x, at + (str(i),),
                                          setter=setter, root_tag=root_tag)
    for k, v in node.items():
        ks = str(k)
        if ks in (TEMPLATE_MARKER, TEMPLATE_LAYERS):
            continue
        p = path + (ks,)
        dotted = ".".join(p)
        if ks == "actions" and isinstance(v, dict):
            for an, rec in v.items():
                yield from action_record_slots(
                    f"{owner} action `{dotted}.{an}`", rec, p + (str(an),),
                    setter)
            continue
        if ks == FORMULAS_KEY and isinstance(v, dict):
            yield from formula_entry_slots(f"{owner} formula `{dotted}", v,
                                           p, setter)
            continue
        if ks == PASSIVES_KEY and isinstance(v, dict):
            for pid, rec in v.items():
                yield from passive_record_slots(
                    f"{owner} passive `{pid}`{cont_of()}", rec,
                    p + (str(pid),), setter)
            continue
        if ks == WATCHERS_KEY and isinstance(v, dict):
            for wname, rec in v.items():
                yield from watcher_record_slots(
                    f"{owner} watcher `{wname}`{cont_of()}", rec,
                    p + (str(wname),), setter)
            continue
        if ks == ACTION_CHANGES_KEY and isinstance(v, (dict, list)):
            for rk, rec in _records(v):
                yield from action_change_slots(
                    f"{owner} action change `{dotted}.{rk}`", rec, p + (rk,),
                    setter)
            continue
        if ks == "modifiers" and isinstance(v, (dict, list)):
            for rk, rec in _records(v):
                if not isinstance(rec, dict):
                    continue
                for fld in ("value", "condition", "priority"):
                    if _str(rec.get(fld)):
                        yield Slot(f"{owner} modifier `{dotted}.{rk}` {fld}",
                                   rec[fld], "eval",
                                   write=_w(setter, p + (rk, fld)))
            continue
        if ks == LOOKS_KEY and isinstance(v, list):
            for i, ent in enumerate(v):
                cond = ent.get("condition") if isinstance(ent, dict) else None
                if _str(cond):
                    yield Slot(f"{owner} look `{dotted}.{i}` condition", cond,
                               "eval", frozenset({"data"}), "attr",
                               write=_w(setter, p + (str(i), "condition")))
            continue
        if ks in _EFFECT_KEYS and isinstance(v, (dict, list)):
            single = isinstance(v, dict) and "effect" in v
            recs = [("", v)] if single else list(_records(v))
            for rk, rec in recs:
                cond = rec.get("condition") if isinstance(rec, dict) else None
                if _str(cond):
                    where = f"{dotted}.{rk}" if rk else dotted
                    rp = p + ((rk,) if rk else ()) + ("condition",)
                    yield Slot(f"{owner} effect `{where}` condition", cond,
                               "eval", frozenset({"data"}), "attr",
                               write=_w(setter, rp))
            continue
        if ks == "slots" and isinstance(v, dict) and len(path) == 0:
            for sn, sd in v.items():
                if not isinstance(sd, dict):
                    continue
                for fld, mode in (("condition", "eval"), ("cost", "eval"),
                                  ("death_effect", "exec")):
                    if _str(sd.get(fld)):
                        yield Slot(f"{owner} seat `{sn}` {fld}", sd[fld],
                                   mode, write=_w(setter, p + (str(sn), fld)))
                if isinstance(sd.get("actions"), dict):
                    yield from walk_data(owner, {"actions": sd["actions"]},
                                         p + (str(sn),), setter=setter,
                                         root_tag=root_tag)
            continue
        if ks == "hooks" and isinstance(v, dict):
            at = f" `{'.'.join(path)}`" if path else ""
            for hk, src in by_name(v.items()):
                if _str(src):
                    yield Slot(f"{owner}{at} hook `{hk}`", src, "exec",
                               lint=False, write=_w(setter, p + (str(hk),)))
            continue
        if isinstance(v, str):
            if not path and ks in top_formula_vars and v.strip():
                yield Slot(f"{owner} `{ks}`", v, FIELD_MODES[ks],
                           write=_w(setter, p))
            elif ks in FIELD_MODES and v.strip():
                yield Slot(f"{owner} `{dotted}`", v, FIELD_MODES[ks],
                           lint=False, write=_w(setter, p))
            continue
        if isinstance(v, (dict, list)):
            yield from walk_data(owner, v, p, setter=setter,
                                 root_tag=root_tag)


def walk_file_data(owner: str, data: Any, path: Tuple[str, ...] = (), *,
                   setter: Optional[Setter] = None,
                   root_tag: Optional[str] = "unit",
                   top_formula_vars: Tuple[str, ...] = ()
                   ) -> Iterator[Slot]:
    """walk_data over data in a template's file form, whose values may be
    change words (#673): a value set whole (`{"__set": ...}`) reads as the
    value, a text one adds to a formula field (`{"__append": ...}`) is a
    slot of its own, searched and rewritten but not linted (it is a piece
    of a program)."""
    if not has_changes(data):
        yield from walk_data(owner, data, path, setter=setter,
                             root_tag=root_tag,
                             top_formula_vars=top_formula_vars)
        return
    pieces: List[Tuple[Tuple[str, ...], str, str]] = []

    def view(v: Any, at: Tuple[str, ...], key: Optional[str]) -> Any:
        """`v` as walk_data reads it; None for a value left out."""
        if isinstance(v, list):
            return [view(x, at + (str(i),), None) for i, x in enumerate(v)]
        if not isinstance(v, dict):
            return v
        if is_change(v):
            if "__set" in v:
                return view(v["__set"], at + ("__set",), key)
            for w in ("__prepend", "__append"):
                if key in FIELD_MODES and _str(v.get(w)):
                    pieces.append((at + (w,), v[w], FIELD_MODES[key]))
            return None
        return {k: v[k] if k in (TEMPLATE_MARKER, TEMPLATE_LAYERS)
                else view(x, at + (str(k),), str(k)) for k, x in v.items()}

    def real(p: Tuple[str, ...]) -> Tuple[str, ...]:
        """A path into the view as a path into the data."""
        out, node = path, data
        for seg in p[len(path):]:
            while isinstance(node, dict) and "__set" in node:
                out, node = out + ("__set",), node["__set"]
            out += (seg,)
            node = (node[int(seg)] if isinstance(node, list)
                    else node.get(seg) if isinstance(node, dict) else None)
        while isinstance(node, dict) and "__set" in node:
            out, node = out + ("__set",), node["__set"]
        return out
    yield from walk_data(
        owner, view(data, path, None), path,
        setter=None if setter is None else
        (lambda p, text: setter(real(p), text)),
        root_tag=root_tag, top_formula_vars=top_formula_vars)
    for at, text, mode in pieces:
        yield Slot(f"{owner} `{'.'.join(at)}`", text, mode, lint=False,
                   write=_w(setter, at))


def _unit_writer(e: Any) -> Setter:
    """Write a unit's var through write_var (clamps, var hooks, partial
    template tracking, §9.3 of the design); a list the path goes through is
    written whole, a layer written out in a partial template's marker
    (#673) in place."""
    def write(p: Tuple[str, ...], text: str) -> Any:
        node: Any = e.vars
        for i, seg in enumerate(p):
            if seg == TEMPLATE_MARKER:
                set_in(e.vars, p, text)
                e.mark_changed()
                return None
            if isinstance(node, list):
                new = copy.deepcopy(node)
                set_in(new, p[i:], text)
                return e.write_var(".".join(p[:i]), new)
            node = node.get(seg) if isinstance(node, dict) else None
        return e.write_var(".".join(p), text)
    return write


def _status_inst_writer(e: Any, inst: Dict[str, Any]) -> Setter:
    def write(p: Tuple[str, ...], text: str) -> None:
        set_in(inst, p, text)
        e.mark_changed()
    return write


def status_def_slots(label: str, sdef: Any,
                     setter: Optional[Setter]) -> Iterator[Slot]:
    """Every formula of a status definition, labelled as the older lint
    generator does: tick, hooks, the `_unless` and visibility conditions,
    suspended_while, its passives, watchers and actions, in the
    definition, its data and its level entries, and the rest of them."""
    if not isinstance(sdef, dict):
        return
    unless = [f + UNLESS_SUFFIX for f in STATUS_UNLESS_FIELDS]
    if _str(sdef.get("tick")):
        yield Slot(f"{label} tick", sdef["tick"], "exec",
                   write=_w(setter, ("tick",)), hooks=("status_tick",))
    hooks = sdef.get("hooks")
    rev = {v: k for k, v in STATUS_DEF_HOOKS.items()}
    for hook, src in by_name((hooks if isinstance(hooks, dict) else {}).items()):
        if _str(src):
            yield Slot(f"{label} {hook} hook", src, "exec",
                       write=_w(setter, ("hooks", str(hook))),
                       hooks=((rev[hook],) if hook in rev else ()))
    for key in unless:
        if _str(sdef.get(key)):
            yield Slot(f"{label} {key}", sdef[key], "eval",
                       write=_w(setter, (key,)))
    for key in (STATUS_VISIBILITY_FIELD, "suspended_while"):
        if _str(sdef.get(key)):
            yield Slot(f"{label} {key}", sdef[key], "eval",
                       write=_w(setter, (key,)))
    # #479: its aura's line kind holding a formula.
    aura = sdef.get(STATUS_AURA_FIELD)
    if isinstance(aura, dict):
        yield from _los_slot(f"{label} aura los", aura.get("los"), setter,
                             (STATUS_AURA_FIELD, "los"))
    places: List[Tuple[str, Tuple[str, ...], Any]] = [("", (), sdef)]
    data = sdef.get("data")
    if isinstance(data, dict):
        places.append(("data ", ("data",), data))
    levels = sdef.get(STATUS_LEVELS_FIELD)
    for spec, ent in by_name((levels if isinstance(levels, dict)
                             else {}).items()):
        if not isinstance(ent, dict):
            continue
        lp = (STATUS_LEVELS_FIELD, str(spec))
        lab = f"{label} level `{spec}`"
        if _str(ent.get("tick")):
            yield Slot(f"{lab} tick", ent["tick"], "exec",
                       write=_w(setter, lp + ("tick",)),
                       hooks=("status_tick",))
        for key in [STATUS_VISIBILITY_FIELD, "suspended_while"] + unless:
            if _str(ent.get(key)):
                yield Slot(f"{lab} {key}", ent[key], "eval",
                           write=_w(setter, lp + (key,)))
        if isinstance(ent.get(STATUS_AURA_FIELD), dict):
            yield from _los_slot(f"{lab} aura los",
                                 ent[STATUS_AURA_FIELD].get("los"), setter,
                                 lp + (STATUS_AURA_FIELD, "los"))
        places.append((f"level {spec} ", lp, ent))
    for where, base, d in places:
        for pid, rec in by_name((d.get(PASSIVES_KEY) or {}).items()
                               if isinstance(d.get(PASSIVES_KEY), dict)
                               else []):
            yield from passive_record_slots(
                f"{label} {where}passive `{pid}`", rec,
                base + (PASSIVES_KEY, str(pid)), setter)
        wlab = "" if where == "data " else where
        for wname, rec in by_name((d.get(WATCHERS_KEY) or {}).items()
                                 if isinstance(d.get(WATCHERS_KEY), dict)
                                 else []):
            yield from watcher_record_slots(
                f"{label} {wlab}watcher `{wname}`", rec,
                base + (WATCHERS_KEY, str(wname)), setter)
        done = {"tick", "hooks", PASSIVES_KEY, WATCHERS_KEY,
                STATUS_LEVELS_FIELD, STATUS_VISIBILITY_FIELD, "data",
                "suspended_while"} | set(unless)
        rest = {k: v for k, v in d.items() if k not in done}
        sub = f"{label} {where}".rstrip() if where else label

        def sub_setter(p: Tuple[str, ...], text: str,
                       _base: Tuple[str, ...] = base) -> Any:
            return setter(_base + p, text) if setter is not None else None
        yield from walk_data(sub, rest, setter=sub_setter
                             if setter is not None else None, root_tag=None)


def zone_slots(label: str, z: Any, setter: Optional[Setter]
               ) -> Iterator[Slot]:
    """A zone's or zone definition's formulas: hooks, block / opaque /
    move_block, grant_condition, actions (#338), looks and sprite
    effects, the rest of its data."""
    if not isinstance(z, dict):
        return
    hooks = z.get("hooks")
    for when, src in by_name((hooks if isinstance(hooks, dict) else {}).items()):
        if _str(src):
            yield Slot(f"{label} hook `{when}`", src, "exec",
                       write=_w(setter, ("hooks", str(when))),
                       hooks=("zone:" + binding_kind(str(when)),))
    data = z.get("data") if isinstance(z.get("data"), dict) else {}
    for key in ("block", "opaque", "move_block"):
        if _str(data.get(key)):
            yield Slot(f"{label} {key}", data[key], "eval",
                       write=_w(setter, ("data", key)))
    if _str(z.get("grant_condition")):
        yield Slot(f"{label} grant_condition", z["grant_condition"], "eval",
                   write=_w(setter, ("grant_condition",)))
    # #479: an aura's line kind holding a formula.
    yield from _los_slot(f"{label} anchor_los", z.get("anchor_los"), setter,
                         ("anchor_los",))

    def sub(base: Tuple[str, ...]) -> Optional[Setter]:
        if setter is None:
            return None
        return lambda p, text: setter(base + p, text)
    yield from walk_data(f"{label} data",
                         {k: v for k, v in data.items()
                          if k not in ("block", "opaque", "move_block")},
                         setter=sub(("data",)), root_tag=None)
    acts = z.get("actions")
    if isinstance(acts, dict):
        for an, rec in by_name(acts.items()):
            yield from action_record_slots(f"{label} action `{an}`", rec,
                                           ("actions", str(an)), setter)
    yield from walk_data(label, {k: z[k] for k in (LOOKS_KEY,
                                                   SPRITE_EFFECTS_KEY)
                                 if k in z}, setter=setter, root_tag=None)


def tile_data_slots(label: str, data: Any, setter: Optional[Setter]
                    ) -> Iterator[Slot]:
    """A tile's or tile template's data: hooks, block / opaque /
    grant_condition, looks, effects, actions and the rest."""
    if not isinstance(data, dict):
        return
    hooks = data.get("hooks")
    for when, src in by_name((hooks if isinstance(hooks, dict) else {}).items()):
        if _str(src):
            yield Slot(f"{label} hook `{when}`", src, "exec",
                       write=_w(setter, ("hooks", str(when))),
                       hooks=("tile:" + binding_kind(str(when)),))
    for key in ("block", "opaque", "grant_condition"):
        if _str(data.get(key)):
            yield Slot(f"{label} {key}", data[key], "eval",
                       write=_w(setter, (key,)))
    yield from walk_data(label, {k: v for k, v in data.items()
                                 if k not in ("hooks", "block", "opaque",
                                              "grant_condition")},
                         setter=setter, root_tag=None)


def tile_template_dict_slots(label: str, tdef: Any,
                             setter: Optional[Setter]) -> Iterator[Slot]:
    """A tile template's saved dict (a system's library, a prefab's
    definitions): its hooks and grant_condition beside its data."""
    if not isinstance(tdef, dict):
        return
    hooks = tdef.get("hooks")
    for when, src in by_name((hooks if isinstance(hooks, dict)
                             else {}).items()):
        if _str(src):
            yield Slot(f"{label} hook `{when}`", src, "exec",
                       write=_w(setter, ("hooks", str(when))),
                       hooks=("tile:" + binding_kind(str(when)),))
    if _str(tdef.get("grant_condition")):
        yield Slot(f"{label} grant_condition", tdef["grant_condition"],
                   "eval", write=_w(setter, ("grant_condition",)))
    data = tdef.get("data")
    yield from tile_data_slots(
        label, data if isinstance(data, dict) else {},
        None if setter is None else (lambda p, t: setter(("data",) + p, t)))


def _entry_text(v: Any) -> str:
    """A macro's / alias's / table's text (a record's body, #273)."""
    if isinstance(v, dict):
        return str(v.get("body", ""))
    return str(v)


def _text_entry_writer(store: Dict[str, Any], name: str
                       ) -> Callable[[str], Any]:
    def write(text: str) -> None:
        cur = store.get(name)
        if isinstance(cur, dict):
            cur["body"] = text
        else:
            store[name] = text
    return write


def match_slots(m: Match) -> Iterator[Slot]:
    """Every formula, command and table text match `m` stores (§3 of the
    design), each with its writer."""
    from logic import color_ok
    for fname, fn in by_name(m.formula_functions.items()):
        def fwrite(text: str, _n: str = fname) -> None:
            old = m.formula_functions[_n]
            m.formula_functions[_n] = FormulaFunction(
                name=old.name, params=list(old.params), body=text,
                defaults=dict(getattr(old, "defaults", None) or {}),
                description=getattr(old, "description", "") or "")
        yield Slot(f"function `{fname}`", fn.body, "exec",
                   frozenset(fn.params), func_params=tuple(fn.params),
                   func_name=fname, write=fwrite)
    for pid, p in by_name(m.global_passives.items()):
        yield from _passive_obj_slots(f"global passive `{pid}`", p)
    for kind in ("team", "group"):
        for name, ps in by_name(m.holder_passives(kind).items()):
            for pid, p in by_name(ps.items()):
                yield from _passive_obj_slots(
                    f"{kind} `{name}` passive `{pid}`", p)
    for eid, e in by_name(m.entities.items()):
        for pid, p in by_name(e.passives.items()):
            yield from _passive_obj_slots(f"`{eid}` passive `{pid}`", p,
                                          after=e.mark_changed)
        yield from walk_data(_q(eid), e.vars, setter=_unit_writer(e),
                             top_formula_vars=_UNIT_FORMULA_VARS)
        col = e.vars.get("color") if isinstance(e.vars, dict) else None
        if _str(col) and not color_ok(col):
            yield Slot(f"`{eid}` `color`", col, "eval",
                       write=_w(_unit_writer(e), ("color",)))
        for sname, inst in by_name((e.status or {}).items()):
            if isinstance(inst, dict):
                yield from walk_data(f"`{eid}` status `{sname}`", inst,
                                     setter=_status_inst_writer(e, inst),
                                     root_tag=None)
    for lib_name, noun in (("damage_steps", "damage"),
                           ("healing_steps", "healing")):
        lib = getattr(m, lib_name)
        for sname, step in by_name(lib.items()):
            if isinstance(step, dict) and _str(step.get("formula")):
                yield Slot(f"{noun} step `{sname}`", step["formula"], "exec",
                           frozenset(), True,
                           write=_w(lambda p, t, _l=lib, _s=sname:
                                    set_in(_l[_s], p, t), ("formula",)))
    for wname, w in by_name(m.watchers.items()):
        yield from watcher_record_slots(
            f"watcher `{wname}`", w, (),
            lambda p, t, _w=wname: set_in(m.watchers[_w], p, t))
    for kind in ("team", "group"):
        for name, td in by_name(m.holder_data(kind).items()):
            yield from walk_data(f"{kind} `{name}`", td
                                 if isinstance(td, dict) else {},
                                 setter=lambda p, t, _k=kind, _n=name:
                                 m.store_write(_k, _n, ".".join(p), t),
                                 root_tag=None)
    for sname, sdef in by_name(m.status_definitions.items()):
        yield from status_def_slots(
            f"status `{sname}`", sdef,
            lambda p, t, _s=sname: set_in(m.status_definitions[_s], p, t))
    for tname, tpl in by_name(m.tile_templates.items()):
        yield from _tile_template_slots(f"tile template `{tname}`", tpl)
    many = len(m.maps) > 1
    for mp in m.maps.values():
        on = f" on `{mp.name}`" if many else ""
        for (x, y), tile in by_name(mp.tiles.items()):
            def tset(p: Tuple[str, ...], t: str, _mp=mp, _x=x, _y=y) -> None:
                set_in(_mp.tiles[(_x, _y)], p, t)
                _mp.tile_touch(_x, _y)
            yield from tile_data_slots(f"tile ({x},{y}){on}", tile, tset)
    for zname in m.zone_names():
        z = m.find_zone(zname)

        def zset(p: Tuple[str, ...], t: str, _z=zname) -> None:
            zmp = m.zone_map(_z)
            set_in(zmp.zones[_z], p, t)
            zmp.zone_changed(_z)
        yield from zone_slots(f"zone `{zname}`", z, zset)
    for dname, zdef in by_name(m.zone_definitions.items()):
        yield from zone_slots(
            f"zone definition `{dname}`", zdef,
            lambda p, t, _d=dname: set_in(m.zone_definitions[_d], p, t))
    for mp in m.maps.values():
        for cid, rec in by_name(mp.corpses.items()):
            if isinstance(rec, dict):
                yield from corpse_slots(f"corpse `{cid}`", rec,
                                        _corpse_writer(mp, cid))
        yield from walk_data(f"map `{mp.name}` var", mp.vars,
                             setter=lambda p, t, _mp=mp: m.map_var_write(
                                 _mp, ".".join(p), t), root_tag=None)
    yield from walk_data("match var", m.vars if isinstance(m.vars, dict)
                         else {}, setter=lambda p, t: m.match_var_write(
                             ".".join(p), t), root_tag=None)
    for i, ent in enumerate(m.scheduled):
        body = ent.get("body") if isinstance(ent, dict) else None
        if _str(body):
            yield Slot(f"schedule `{ent.get('name', i)}`", body, "exec",
                       frozenset({"args"}), "attr",
                       write=_w(lambda p, t, _e=ent: set_in(_e, p, t),
                                ("body",)))
    for mn, body in by_name(m.macros.items()):
        yield Slot(f"macro `{mn}`", _entry_text(body), "command",
                   write=_text_entry_writer(m.macros, mn))
    for an, body in by_name(m.aliases.items()):
        yield Slot(f"alias `{an}`", _entry_text(body), "command",
                   write=_text_entry_writer(m.aliases, an))
    for tn, body in by_name(m.tables.items()):
        yield Slot(f"table `{tn}`", _entry_text(body), "table",
                   write=_text_entry_writer(m.tables, tn))
    for sn, body in by_name(m.selectors.items()):
        yield Slot(f"selector `{sn}`", _entry_text(body), "selector",
                   write=_text_entry_writer(m.selectors, sn))


def _tile_template_slots(label: str, tpl: Any) -> Iterator[Slot]:
    """A SpecialTileTemplate's hooks, block / opaque, grant_condition and
    data, written on the template."""
    for when, src in by_name((tpl.hooks or {}).items()):
        if _str(src):
            def hw(text: str, _w=when) -> None:
                tpl.hooks[_w] = text
            yield Slot(f"{label} hook `{when}`", src, "exec", write=hw,
                       hooks=("tile:" + binding_kind(str(when)),))
    for key in ("block", "opaque"):
        if _str(tpl.data.get(key)):
            yield Slot(f"{label} {key}", tpl.data[key], "eval",
                       write=_w(lambda p, t: set_in(tpl.data, p, t), (key,)))
    gc = (tpl.grant_settings or {}).get("grant_condition")
    if _str(gc):
        yield Slot(f"{label} grant_condition", gc, "eval",
                   write=_w(lambda p, t: set_in(tpl.grant_settings, p, t),
                            ("grant_condition",)))
    yield from walk_data(label, {k: v for k, v in tpl.data.items()
                                 if k not in ("hooks", "block", "opaque",
                                              "grant_condition")},
                         setter=lambda p, t: set_in(tpl.data, p, t),
                         root_tag=None)


def _corpse_writer(mp: Any, cid: str) -> Setter:
    """Write into a corpse's record: a new one laid in the old one's place
    (records are shared with saved states)."""
    import copy as _copy

    def write(p: Tuple[str, ...], text: str) -> None:
        rec = _copy.deepcopy(mp.corpses[cid])
        set_in(rec, p, text)
        mp.corpses[cid] = rec
    return write


def _entity_dict_slots(owner: str, ent: Any,
                       setter: Optional[Setter] = None) -> Iterator[Slot]:
    """The formulas of an entity-shaped dict (a corpse's snapshot, a
    template, a prefab's unit, a part): its vars, passives, statuses,
    parts. `setter` paths start at the dict."""
    if not isinstance(ent, dict):
        return

    def sub(base: Tuple[str, ...]) -> Optional[Setter]:
        if setter is None:
            return None
        return lambda p, t: setter(base + p, t)
    yield from walk_file_data(owner, ent.get("vars") or {},
                              setter=sub(("vars",)),
                              top_formula_vars=_UNIT_FORMULA_VARS)
    ps = ent.get("passives")
    for pid, p in by_name(ps.items() if isinstance(ps, dict) else []):
        yield from passive_record_slots(f"{owner} passive `{pid}`", p,
                                        ("passives", str(pid)), setter)
    st = ent.get("status")
    for sname, inst in by_name(st.items() if isinstance(st, dict) else []):
        yield from walk_data(f"{owner} status `{sname}`", inst,
                             setter=sub(("status", str(sname))),
                             root_tag=None)
    parts = ent.get("parts")
    for role, part in _records(parts):
        key = ("parts", role)
        yield from _entity_dict_slots(f"{owner} part `{role}`", part,
                                      sub(key))


_LOOK_RULES = ("team_sprite_effects", "active_unit_sprite_effects",
               "corpse_sprite_effects")
_DEFAULT_VAR_RULES = (("default_entity_vars", "default var"),
                      ("default_match_vars", "default match var"),
                      ("default_map_vars", "default map var"),
                      ("segment_split_head_template", "split head var"))


def system_slots(mgr: Any, s: Any) -> Iterator[Slot]:
    """Every formula, command and table text system `s` stores, read
    through its chain (`system_value` / `system_library`); each writer
    stores the effective entry back (`system_rule_write` /
    `system_library_write`), so an inherited entry rewritten becomes the
    system's own."""
    from formula import RULE_ATTR_ROOTS

    def lib_setter(kind: str, name: str) -> Setter:
        def write(p: Tuple[str, ...], text: str) -> None:
            lib = mgr.system_library(s, kind)
            entry = lib[name]
            if not p and kind in ("macros", "aliases", "tables",
                                  "selectors"):
                if isinstance(entry, dict):
                    entry["body"] = text
                else:
                    lib[name] = text
            else:
                set_in(entry, p, text)
            mgr.system_library_write(s, kind, lib)
        return write

    def library(kind: str) -> Dict[str, Any]:
        return mgr.system_library(s, kind)
    for k in sorted(RULES_REGISTRY):
        mode = (RULES_REGISTRY[k].get("schema") or {}).get("formula")
        val = mgr.system_value(s, k)
        if not mode or not _str(val):
            continue
        attr = k in _ATTR_EXPRESSION_RULES
        yield Slot(f"rule `{k}`", val,
                   "eval" if attr or (mode == "expression"
                                      and k not in RULE_ATTR_ROOTS)
                   else "exec",
                   RULE_ATTR_ROOTS.get(k, frozenset()) if attr else
                   frozenset(), "attr" if attr else k in RULE_ATTR_ROOTS,
                   write=lambda t, _k=k: mgr.system_rule_write(s, _k, t))
    # #715: the custom formula rules, their defaults and set values.
    for rname, spec in by_name(library("custom_rules").items()):
        if spec.get("type") != "formula":
            continue
        params = custom_rule_params(spec)
        yield Slot(f"custom rule `{rname}` default", spec["default"], "exec",
                   params, "attr",
                   write=_w(lib_setter("custom_rules", rname), ("default",)))
        key = CUSTOM_RULE_PREFIX + rname
        if mgr.system_value_source(s, key) is not None:
            yield Slot(f"custom rule `{rname}`", mgr.system_value(s, key),
                       "exec", params, "attr",
                       write=lambda t, _k=key: s.set(_k, t))
    # #107: the line kinds holding a formula (`when:<expression>`).
    kinds = mgr.system_value(s, "line_kinds") or {}
    for kname, kspec in by_name((kinds if isinstance(kinds, dict)
                                else {}).items()):
        def kset(p: Tuple[str, ...], t: str, _k: str = kname) -> None:
            cur = dict(mgr.system_value(s, "line_kinds") or {})
            cur[_k] = t
            mgr.system_rule_write(s, "line_kinds", cur)
        yield from _los_slot(f"line kind `{kname}`", kspec, kset, ())
    # #640: a stack group's pick, when it is an expression.
    groups = mgr.system_value(s, "modifier_stack_groups") or {}
    for gname, grp in by_name((groups if isinstance(groups, dict)
                              else {}).items()):
        pick = grp.get("pick") if isinstance(grp, dict) else None
        if not _str(pick) or pick in ("highest", "lowest"):
            continue

        def gset(p: Tuple[str, ...], t: str, _g: str = gname) -> None:
            cur = copy.deepcopy(mgr.system_value(s, "modifier_stack_groups"))
            cur[_g]["pick"] = t
            mgr.system_rule_write(s, "modifier_stack_groups", cur)
        yield Slot(f"modifier stack group `{gname}` pick", pick, "eval",
                   frozenset({"stack_candidates", "stack_base"}),
                   write=_w(gset, ("pick",)))
    # The look rules hold JSON: their effects' conditions.
    for k in _LOOK_RULES:
        try:
            look = json.loads(mgr.system_value(s, k) or "{}")
        except ValueError:
            continue

        def eset(p: Tuple[str, ...], t: str, _k: str = k) -> None:
            cur = {"sprite_effects":
                   json.loads(mgr.system_value(s, _k) or "{}")}
            set_in(cur, p, t)
            mgr.system_rule_write(s, _k, json.dumps(cur["sprite_effects"],
                                                    ensure_ascii=False))
        for slot in walk_data(f"rule `{k}`", {"sprite_effects": look},
                              setter=eset):
            yield slot
    # The vars new units, matches, maps and split snake heads start with:
    # dotted paths, whose values may hold actions, modifiers, hooks.
    for k, noun in _DEFAULT_VAR_RULES:
        vals = mgr.system_value(s, k) or {}
        for path, val in by_name((vals if isinstance(vals, dict)
                                 else {}).items()):
            parts = tuple(str(path).split("."))
            node: Any = val
            for seg in reversed(parts):
                node = {seg: node}

            def vset(p: Tuple[str, ...], t: str, _k: str = k,
                     _path: str = path, _n: int = len(parts)) -> None:
                cur = copy.deepcopy(mgr.system_value(s, _k))
                if len(p) <= _n:
                    cur[_path] = t
                else:
                    set_in(cur[_path], p[_n:], t)
                mgr.system_rule_write(s, _k, cur)
            yield from walk_data(noun, node, setter=vset)
    defaults = mgr.system_value(s, "default_entity_passives") or []
    for i, spec in enumerate(defaults if isinstance(defaults, list) else []):
        if not isinstance(spec, dict):
            continue

        def dset(p: Tuple[str, ...], t: str, _i: int = i) -> None:
            cur = list(mgr.system_value(s, "default_entity_passives") or [])
            import copy as _copy
            cur = _copy.deepcopy(cur)
            set_in(cur[_i], p, t)
            mgr.system_rule_write(s, "default_entity_passives", cur)
        yield from passive_record_slots(
            f"default passive `{spec.get('id')}`", spec, (), dset)
    for tname, tdef in by_name(library("tile_templates").items()):
        yield from tile_template_dict_slots(
            f"tile template `{tname}`", tdef,
            lib_setter("tile_templates", tname))
    for fname, fdef in by_name(library("formula_functions").items()):
        fn = _function_or_none(fdef)
        if fn is not None:
            yield Slot(f"function `{fname}`", fn.body, "exec",
                       frozenset(fn.params), func_params=tuple(fn.params),
                       func_name=fname,
                       write=_w(lib_setter("formula_functions", fname),
                                ("body",)))
    for lib_name, noun in (("damage_steps", "damage"),
                           ("healing_steps", "healing")):
        for sname, step in by_name(library(lib_name).items()):
            if isinstance(step, dict) and _str(step.get("formula")):
                yield Slot(f"{noun} step `{sname}`", step["formula"], "exec",
                           frozenset(), True,
                           write=_w(lib_setter(lib_name, sname),
                                    ("formula",)))
    for sname, sdef in by_name(library("status_definitions").items()):
        yield from status_def_slots(f"status `{sname}`", sdef,
                                    lib_setter("status_definitions", sname))
    for wname, w in by_name(library("watchers").items()):
        yield from watcher_record_slots(f"watcher `{wname}`", w, (),
                                        lib_setter("watchers", wname))
    for zname, zdef in by_name(library("zone_definitions").items()):
        yield from zone_slots(f"zone definition `{zname}`", zdef,
                              lib_setter("zone_definitions", zname))
    for kind, noun, mode in (("macros", "macro", "command"),
                             ("aliases", "alias", "command"),
                             ("tables", "table", "table"),
                             ("selectors", "selector", "selector")):
        for n, body in by_name(library(kind).items()):
            yield Slot(f"{noun} `{n}`", _entry_text(body), mode,
                       write=_w(lib_setter(kind, n), ()))


def template_slots(name: str, tpl: Any,
                   setter: Optional[Setter] = None) -> Iterator[Slot]:
    """Every formula a server template stores: an entity template's unit
    (parts included) and `on_spawn`, a partial's data and `on_give`.
    `setter` writes into the template dict (a working copy the caller
    stores, §9.4)."""
    if not isinstance(tpl, dict):
        return
    owner = f"template `{name}`"
    for ckey in (TEMPLATE_ON_GIVE_KEY, TEMPLATE_ON_SPAWN_KEY):
        src = tpl.get(ckey)
        if _str(src):
            yield Slot(f"{owner} {ckey}", src, "exec", action_mode=True,
                       write=_w(setter, (ckey,)))
    if tpl.get("kind") == "partial":
        sub = (lambda p, t: setter(("data",) + p, t)) if setter else None
        yield from walk_file_data(owner, tpl.get("data") or {}, setter=sub)
    else:
        yield from _entity_dict_slots(owner, tpl, setter)
        yield from _carried_map_slots(
            owner, tpl.get("maps"), None if setter is None else
            (lambda p, t: setter(("maps",) + p, t)))
    # The definitions it brings (#676).
    yield from definition_slots(
        owner, tpl.get("definitions"), None if setter is None else
        (lambda p, t: setter(("definitions",) + p, t)))


def _saved_area_slots(owner: str, rec: Any,
                      setter: Optional[Setter] = None) -> Iterator[Slot]:
    """The formulas of a saved area: a prefab's units, tiles, zones and
    corpses, or a carried map's record (#509), the maps its units carry
    included. `setter` paths start at the record."""
    if not isinstance(rec, dict):
        return

    def sub(base: Tuple[str, ...]) -> Optional[Setter]:
        if setter is None:
            return None
        return lambda p, t: setter(base + p, t)
    for i, ent in enumerate(rec.get("units") or []):
        eid = ent.get("id", i) if isinstance(ent, dict) else i
        yield from _entity_dict_slots(f"{owner} unit `{eid}`", ent,
                                      sub(("units", str(i))))
    for i, tile in enumerate(rec.get("tiles") or []):
        if isinstance(tile, list) and len(tile) >= 3:
            yield from tile_data_slots(
                f"{owner} tile ({tile[0]},{tile[1]})", tile[2],
                sub(("tiles", str(i), "2")))
    zones = rec.get("zones")
    for zname, z in by_name(zones.items() if isinstance(zones, dict) else []):
        yield from zone_slots(f"{owner} zone `{zname}`", z,
                              sub(("zones", str(zname))))
    for i, c in enumerate(rec.get("corpses") or []):
        if isinstance(c, list) and len(c) >= 4 and isinstance(c[3], dict):
            yield from corpse_slots(f"{owner} corpse `{c[2]}`", c[3],
                                    sub(("corpses", str(i), "3")))
    if isinstance(rec.get("vars"), dict) and "role" in rec:
        yield from walk_data(f"{owner} vars", rec["vars"],
                             setter=sub(("vars",)), root_tag=None)
    yield from _carried_map_slots(owner, rec.get("maps"), sub(("maps",)))


def _carried_map_slots(owner: str, recs: Any, setter: Optional[Setter]
                       ) -> Iterator[Slot]:
    for i, rec in enumerate(recs if isinstance(recs, list) else []):
        if isinstance(rec, dict):
            yield from _saved_area_slots(
                f"{owner} map `{rec.get('role') or rec.get('name')}`", rec,
                None if setter is None else
                (lambda p, t, _i=str(i): setter((_i,) + p, t)))


def corpse_slots(owner: str, rec: Dict[str, Any],
                 setter: Optional[Setter]) -> Iterator[Slot]:
    """The formulas of a corpse's record: the body and the parts it
    holds. `setter` paths start at the record."""
    yield from _entity_dict_slots(
        owner, rec.get("entity"),
        None if setter is None else
        (lambda p, t: setter(("entity",) + p, t)))
    for i, part in enumerate(rec.get("parts") or []):
        if isinstance(part, dict):
            yield from _entity_dict_slots(
                f"{owner} part `{part.get('id', i)}`", part,
                None if setter is None else
                (lambda p, t, _i=str(i): setter(("parts", _i) + p, t)))


def prefab_slots(name: str, pf: Any,
                 setter: Optional[Setter] = None) -> Iterator[Slot]:
    """Every formula a prefab stores: its units, tiles, zones, corpses and
    the definitions it carries. `setter` writes into the prefab dict."""
    if not isinstance(pf, dict):
        return
    owner = f"prefab `{name}`"

    def sub(base: Tuple[str, ...]) -> Optional[Setter]:
        if setter is None:
            return None
        return lambda p, t: setter(base + p, t)
    yield from _saved_area_slots(owner, pf, setter)
    for key in ("group_data", "group_passives"):
        held = pf.get(key)
        for g, d in by_name(held.items()) if isinstance(held, dict) else ():
            if not isinstance(d, dict):
                continue
            if key == "group_data":
                yield from walk_data(f"{owner} group `{g}`", d,
                                     setter=sub((key, g)), root_tag=None)
                continue
            for pid, rec in by_name(d.items()):
                yield from passive_record_slots(
                    f"{owner} group `{g}` passive `{pid}`", rec, (),
                    sub((key, g, pid)))
    yield from definition_slots(owner, pf.get("definitions"),
                                sub(("definitions",)))


def definition_slots(owner: str, defs: Any,
                     setter: Optional[Setter]) -> Iterator[Slot]:
    """The formulas and table texts of the definitions a prefab or a
    template (#676) carries. `setter` paths start at the definitions."""
    if not isinstance(defs, dict):
        return

    def sub(*base: str) -> Optional[Setter]:
        if setter is None:
            return None
        return lambda p, t: setter(tuple(base) + p, t)

    def lib(name: str) -> List[Tuple[str, Any]]:
        d = defs.get(name)
        return by_name(d.items()) if isinstance(d, dict) else []
    for fname, fdef in lib("formula_functions"):
        fn = _function_or_none(fdef)
        if fn is not None:
            yield Slot(f"{owner} function `{fname}`", fn.body, "exec",
                       frozenset(fn.params), func_params=tuple(fn.params),
                       func_name=str(fname),
                       write=_w(sub("formula_functions", str(fname)),
                                ("body",)))
    for sname, sdef in lib("status_definitions"):
        yield from status_def_slots(
            f"{owner} status `{sname}`", sdef,
            sub("status_definitions", str(sname)))
    for zname, zdef in lib("zone_definitions"):
        yield from zone_slots(
            f"{owner} zone definition `{zname}`", zdef,
            sub("zone_definitions", str(zname)))
    for tname, tdef in lib("tile_templates"):
        yield from tile_template_dict_slots(
            f"{owner} tile template `{tname}`", tdef,
            sub("tile_templates", str(tname)))
    for tname, entry in lib("tables"):
        rec = isinstance(entry, dict)
        text = entry.get("body") if rec else entry
        if _str(text):
            yield Slot(f"{owner} table `{tname}`", text, "table",
                       write=_w(sub("tables", str(tname)),
                                ("body",) if rec else ()))


# ---------------------------------------------------------------------------
# The name table (§4.3)
# ---------------------------------------------------------------------------

# The kinds of stored thing a formula names by text.
NAME_KINDS: Tuple[str, ...] = (
    "function", "status", "table", "zone", "zone_def", "tile_template",
    "template", "prefab", "event", "tag", "macro", "watcher", "schedule",
    "map", "team", "group", "action", "var_path", "rule", "passive",
    "formula", "command", "selector")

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
    # formulas kept in data (#656): the path leaves `formulas` out
    "eval_at": {"path": _V},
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
    "set_name": {"name": None},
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
    "random_cell": {"zone": "zone"}, "random_free_cell": {"zone": "zone"},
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
    "zone_grow": {"name": "zone"}, "zone_shrink": {"name": "zone"},
    "zone_unanchor": {"name": "zone"},
    "zone_ungrant": {"name": "zone", "status": "status"},
    "emit": {"name": "event", "zone": "zone", "dest_t": None},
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
    "var_share": {"path": _V}, "var_unshare": {"path": _V},
    "var_sharers": {"path": _V},
    "var_get": {"path": _V}, "var_has": {"path": _V},
    "var_has_key": {"path": _V, "key": None}, "var_keys": {"path": _V},
    "var_max_key": {"path": _V}, "var_min_key": {"path": _V},
    "var_pick_random": {"path": _V}, "var_set": {"path": _V},
    "var_sum": {"path": _V}, "var_sum_field": {"path": _V, "field": None},
    "summon_from": {"path": _V}, "template_of": {"path": _V},
    "template_layers": {"path": _V},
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
    "take_template": {"path": _V, "name": "template"},
    "has_template": {"name": "template"},
    "template_data": {"name": "template", "path": None},
    "summon": {"template": None}, "summon_near": {"template": None},
    "summon_template": {"name": "template"},
    "summon_template_near": {"name": "template"},
    "summon_template_in": {"name": "template", "zone": "zone"},
    "prefab_size": {"name": "prefab"}, "stamp_prefab": {"name": "prefab"},
    "map_shift": {"fill": "prefab"},
    "table_roll": {"name": "table", "path": None},
    "select": {"name": "selector"},
    "shape_cells": {"text": None},
    "rule_get": {"name": "rule"}, "rule_eval": {"name": "rule"},
    "system_data": {"path": None},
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
    "group_passive_add": {"name": "group", "pid": "passive",
                          "formula": "formula", "condition": "formula"},
    "group_passive_enable": {"name": "group", "pid": "passive"},
    "group_passive_remove": {"name": "group", "pid": "passive"},
    "team_passive_remove": {"pid": "passive"},
    # watchers
    "watch_add": {"name": "watcher", "condition": "formula",
                  "effect": "formula"},
    "watch_exists": {"name": "watcher"}, "watch_remove": {"name": "watcher"},
    "watcher_enable": {"name": "watcher"},
    # higher-order helpers
    "map_with": {"f": "function"}, "filter_with": {"f": "function"},
    "attempt": {"fn": "function"},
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
    ("group_passive_add", "formula"): "exec",
    ("group_passive_add", "condition"): "eval",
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

# Built-ins reading `*args` whose first word can name something: the kind
# of parameter `zone` it fills when at most that many words are given
# (random_free_cell(zone, eid); four or more are a rectangle).
_LEADING_ZONE: Dict[str, int] = {"random_cell": 1, "random_free_cell": 2}

_SIGNATURES: Optional[Dict[str, List[str]]] = None
# Built-in function -> how many of its signatures() names a call fills by
# position (the rest take a keyword: they stand after `*args`).
_POSITIONAL_COUNT: Dict[str, int] = {}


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
            params = [p for p in inspect.signature(raw).parameters.values()
                      if not p.name.startswith("_")
                      and p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)]
        except (TypeError, ValueError):
            params = []
        out[name] = [p.name for p in params]
        _POSITIONAL_COUNT[name] = sum(
            1 for p in params if p.kind != p.KEYWORD_ONLY)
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
    for fname, params in by_name(sigs.items()):
        for p in params:
            if p in _AMBIGUOUS_PARAMS and p not in NAME_ARGS.get(fname, {}):
                out.append(f"{fname}({p})")
    for fname, table in by_name(NAME_ARGS.items()):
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
    (literal / local / list / param / text; word: bare in a store's
    brackets, attr: after a dot) and whether it is certain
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
    # #279: a read that tolerates a missing var (var_has, var_get with a
    # default, the container counts); the typo lint skips its path
    soft: bool = False
    # #656: an eval_at() path as written (`equipped.sword.to_hit`), whose
    # `path` is where the text stands (`equipped.sword.formulas.to_hit`)
    form: str = ""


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
    # #427: the hook bindings (HOOK_CONTEXT names) the text reads as bare
    # names, with their lines (locals and the slot's params left out)
    names: Tuple[Tuple[str, int], ...] = ()


_EMPTY = Analysis(None, (), (), (), (), (), (), ())
_HOOK_NAMES_SET = frozenset(_formula.HOOK_CONTEXT_NAMES)
_MEMO: Dict[Tuple[Any, ...], Analysis] = {}
MEMO_LIMIT = 5000

_TOKENS = frozenset({"self", "this", "current", "parent"})
_STORE_PREFIXES = ("team:", "group:", "zone:", "map:", "player:")


class _Text:
    """Stored text and the normalized text the parser reads, with the
    map between their offsets (a chat body's two-character `\\n` is one
    character to the parser)."""

    def __init__(self, stored: str):
        self.stored = stored
        want = normalize_body_source(stored)
        self.norm, self.back = _formula.body_text_map(stored, False)
        if self.norm != want:
            # Escapes left inside string literals.
            self.norm, self.back = _formula.body_text_map(stored, True)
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
    params). `mode` eval / exec / command / table / selector."""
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
    elif mode == "selector":
        res = _analyze_selector(text)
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
        # Locals -> what each assignment gives (None: a loop, an unpacking).
        self.assigned: Dict[str, List[Optional[ast.AST]]] = {}

    def run(self) -> Analysis:
        try:
            tree = _formula.parse_formula(self.t.norm, self.mode)
        except SyntaxError as ex:
            if self.mode == "eval":
                try:
                    tree = _formula.parse_formula(self.t.norm)
                except SyntaxError:
                    return _EMPTY._replace(error=str(ex.msg))
            else:
                return _EMPTY._replace(error=str(ex.msg))
        _formula.mark_stores(tree, self.params.union(self.func_params))
        self._collect_locals(tree)
        names: List[Tuple[str, int]] = []
        lambda_params = {a.arg for n in ast.walk(tree)
                         if isinstance(n, ast.Lambda) for a in n.args.args}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                self._call(node)
            elif isinstance(node, ast.Attribute):
                self._attr_chain(node)
            elif isinstance(node, ast.Name) \
                    and isinstance(node.ctx, ast.Load) \
                    and node.id in _HOOK_NAMES_SET \
                    and node.id not in self.locals \
                    and node.id not in self.params \
                    and node.id not in self.func_params \
                    and node.id not in lambda_params:
                names.append((node.id, node.lineno))
        return Analysis(None, tuple(self.calls), tuple(self.refs),
                        tuple(self.unf), tuple(self.vars),
                        tuple(self.ucalls),
                        tuple((k, tuple(sorted(v)))
                              for k, v in sorted(self.pkinds.items())),
                        tuple(self.pflows), tuple(names))

    # -- locals -------------------------------------------------------
    def _collect_locals(self, tree: ast.AST) -> None:
        """Each local name -> the literal nodes it is assigned, or None
        once any assignment isn't a literal (§4.5 rule 1); loop
        variables over a list of literals (rule 2)."""
        def note(name: str, value: Optional[ast.AST]) -> None:
            self.assigned.setdefault(name, []).append(value)
            lits = self._literal_nodes(value) if value is not None else None
            cur = self.locals.get(name, [])
            if cur is None or lits is None:
                self.locals[name] = None
            else:
                self.locals[name] = cur + lits

        def note_index(target: ast.AST) -> None:
            # `xs[i] = v` puts a value into a local that is there already.
            try:
                ix = _formula._indexed_target(target)
            except _formula.FormulaError:
                return      # a slice: the formula can't run
            if ix and isinstance(ix[0], ast.Name) \
                    and ix[0].id not in _bindings():
                note(ix[0].id, None)
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for tg in node.targets:
                    if isinstance(tg, ast.Name):
                        note(tg.id, node.value)
                    elif isinstance(tg, (ast.Tuple, ast.List)):
                        for el in tg.elts:
                            if isinstance(el, ast.Name):
                                note(el.id, None)
                    else:
                        note_index(tg)
            elif isinstance(node, ast.AugAssign):
                if isinstance(node.target, ast.Name):
                    note(node.target.id, None)
                else:
                    note_index(node.target)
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
                    self.assigned.setdefault(tg.id, []).append(None)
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
        if fname == "attempt" and node.args:
            # attempt('<function>', ...): the rest are that function's own
            # arguments (#694).
            called = self._resolve(node.args[0])
            if called and len(called) == 1:
                name = called[0][0]
                if name not in signatures() and name not in getattr(
                        _formula, "_ACTION_BUILTINS", ()):
                    self._named("function", node.args[0], fname, "fn")
                else:
                    # Linted as the call it is (its argument count).
                    self.calls.append(Call(
                        name, self.t.span(node.args[0]), node.lineno,
                        len(node.args) - 1,
                        tuple(k.arg for k in node.keywords
                              if k.arg is not None)))
                self._arguments(name, ast.copy_location(ast.Call(
                    func=ast.copy_location(ast.Name(name, ast.Load()),
                                           node.func),
                    args=node.args[1:], keywords=node.keywords), node))
                return
        self._arguments(fname, node)

    def _arguments(self, fname: str, node: ast.Call) -> None:
        """The names and var paths among the arguments of a call of
        `fname`."""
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
                if i < _POSITIONAL_COUNT.get(fname, len(params)):
                    pairs.append((params[i], arg))
            if 1 <= len(node.args) <= _LEADING_ZONE.get(fname, 0):
                pairs.append(("zone", node.args[0]))
            for kw in node.keywords:
                if kw.arg is not None:
                    pairs.append((kw.arg, kw.value))
            first = node.args[0] if node.args else None
            # var_move / var_copy write under their third argument.
            dest = node.args[2] if len(node.args) > 2 else next(
                (k.value for k in node.keywords
                 if k.arg in ("dest_t", "dest", "dest_eid")), None)
            for pname, arg in pairs:
                kind = param_kind(fname, pname)
                if kind is None:
                    continue
                if kind == "var_path":
                    soft = fname in _SOFT_VAR_READS or (
                        fname == "eval_at" and any(
                            k.arg == "default" for k in node.keywords)) or (
                        fname == "var_get" and (
                            len(node.args) >= 3 or any(
                                k.arg == "default" for k in node.keywords)))
                    self._var_arg(fname, arg,
                                  dest if pname == "dest_path" else first,
                                  pname, soft)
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
                 pname: str, soft: bool = False) -> None:
        """A var path argument of a var function: recorded with the root
        its first argument names (a unit id, a store, a token...)."""
        root, unit = "unit", None
        if first is not None:
            root, unit = self._unit_root(first)
            store = self._store_text(first)
            if store is not None:
                root, unit = "store", store
        if fname == "eval_at" and isinstance(first, ast.Name) \
                and first.id in ("source", "this_action"):
            root, unit = "source", first.id
        got = self._resolve(node)
        if got is None:
            if isinstance(node, ast.Name) and node.id in self.func_params:
                return
            self._unfollowed("var_path", node, _why(node))
            return
        for value, lit, via in got:
            sp = self.t.span(lit)
            if fname == "eval_at":
                if value.startswith("status:") and root != "store":
                    # A status the unit holds: its name, inside the text.
                    word = value[7:].rsplit(".", 1)[0]
                    at = self.t.stored[sp[0]:sp[1]].find(value)
                    if word and at >= 0:
                        a = sp[0] + at + 7
                        self.refs.append(Ref("status", word,
                                             (a, a + len(word)), lit.lineno,
                                             "text"))
                    continue
                self.vars.append(VarRef(formula_path(value), root, unit, sp,
                                        lit.lineno, False, soft, value))
                continue
            self.vars.append(VarRef(value, root, unit, sp, lit.lineno,
                                    fname in _VAR_WRITERS, soft))

    def _store_text(self, node: ast.AST, depth: int = 0) -> Optional[str]:
        """The store (`team:red`, `match`) an owner argument names, or as
        much of it as stands there: `'team:' + t` and f'team:{t}' name one
        whatever `t` is, as does a local holding a store's name."""
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left = node.left
            while isinstance(left, ast.BinOp) and isinstance(left.op,
                                                             ast.Add):
                left = left.left
            got = self._store_text(left, depth)
            return got if got and got != "match" else None
        if isinstance(node, ast.JoinedStr):
            node = node.values[0] if node.values else node
        if isinstance(node, ast.Constant):
            v = node.value
            return v if isinstance(v, str) and (
                v == "match" or v.startswith(_STORE_PREFIXES)) else None
        if isinstance(node, (ast.Name, ast.IfExp)):
            got_all = self._resolve(node)
            if got_all:
                return got_all[0][0] if all(
                    v == "match" or v.startswith(_STORE_PREFIXES)
                    for v, _n, _via in got_all) else None
        if isinstance(node, ast.Name) and depth < 4:
            # `s = 'team:' + t`, assigned nothing else.
            given = [self._store_text(v, depth + 1) if v is not None
                     else None for v in self.assigned.get(node.id, ())]
            if given and all(given):
                return given[0]
        return None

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
    def _bracket_name(self, kind: str, node: ast.AST) -> None:
        """What `node`, in the brackets of a store (`zone[lava].heat`),
        names: a bare word that is no local, parameter, token or binding is
        the name itself."""
        if isinstance(node, ast.Name):
            if node.id in _TOKENS:
                return                  # `team[self]`: its unit's
            if node.id not in self.locals \
                    and node.id not in self.func_params:
                if node.id in self.params or node.id in _bindings():
                    self._unfollowed(kind, node, _why(node))
                else:
                    self.refs.append(Ref(kind, node.id, self.t.span(node),
                                         node.lineno, "word"))
                return
        elif isinstance(node, ast.Constant) and type(node.value) is int:
            self.refs.append(Ref(kind, str(node.value), self.t.span(node),
                                 node.lineno, "word"))
            return
        self._named(kind, node)

    def _store_chain(self, kind: str, cur: ast.AST, first: ast.Attribute
                     ) -> bool:
        """The names of `zone[lava].heat`, `status[u].burn.level`, `rule.x`
        (#373, #488): `cur` the brackets, `first` the attribute right after
        them. True when its path is a unit var's (a corpse's)."""
        def word(node: ast.Attribute, k: str) -> None:
            end = self.t.span(node)[1]
            self.refs.append(Ref(k, node.attr, (end - len(node.attr), end),
                                 node.end_lineno, "attr"))
        if kind == "rule":
            word(first, "rule")
        elif kind == "status":
            word(first, "status")
        elif kind == "tile":
            if isinstance(cur.slice, ast.Tuple) and len(cur.slice.elts) == 3:
                self._bracket_name("map", cur.slice.elts[2])
        elif kind in ("zone", "team", "map", "group"):
            self._bracket_name(kind, cur.slice)
        return kind == "corpse"

    def _attr_chain(self, node: ast.Attribute) -> None:
        """Record the outermost attribute chain rooted at entity[X],
        `match`, or an action's attribute roots."""
        parent_attr = getattr(node, "_fi_inner", False)
        if parent_attr:
            return
        parts: List[str] = []
        cur: ast.AST = node
        first = node
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            if isinstance(cur.value, ast.Attribute):
                cur.value._fi_inner = True          # type: ignore[attr-defined]
            first, cur = cur, cur.value
        parts.reverse()
        path = ".".join(parts)
        write = isinstance(node.ctx, ast.Store) or bool(
            getattr(node, "_fi_aug", False))
        store = getattr(first, "fcs_store", None) or getattr(
            cur, "fcs_store", None)
        if store is not None and not self._store_chain(store, cur, first):
            return
        if store is not None or isinstance(cur, ast.Subscript) and isinstance(
                cur.value, ast.Name) and cur.value.id == "entity":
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

def formula_path(path: str) -> str:
    """Where an eval_at() path's text stands: `equipped.sword.to_hit` ->
    `equipped.sword.formulas.to_hit` (one written out in full as it is)."""
    segs = path.split(".")
    if len(segs) > 1 and segs[-2] == FORMULAS_KEY:
        return path
    return ".".join(segs[:-1] + [FORMULAS_KEY, segs[-1]])


def formula_free_names(text: str) -> frozenset:
    """The names a stored formula (#656) that declares no `params` reads
    and nothing binds: what its callers have to pass. A name only used as
    `entity[name]` reads as a unit's id, as in any formula."""
    try:
        tree = _formula.parse_formula(normalize_body_source(text))
    except SyntaxError:
        return frozenset()
    called = {_formula.called_name(n) for n in ast.walk(tree)
              if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
              } | {"attempt"}
    _formula.mark_stores(tree)
    index = {id(n.slice) for n in ast.walk(tree)
             if _formula._entity_subscript(n)}
    # `zone[...]` and `rule.x` read a store: their words are no names.
    index |= {id(n.value) for n in ast.walk(tree)
              if getattr(n, "fcs_store", None) is not None}
    index |= {id(n.slice.elts[2]) for n in ast.walk(tree)
              if getattr(n, "fcs_store", None) == "tile"
              and isinstance(n.slice, ast.Tuple) and len(n.slice.elts) == 3}
    return frozenset(
        n.id for n in ast.walk(tree)
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
        and n.id not in called and id(n) not in index
        and n.id not in _TOKENS and n.id not in _bindings()
        and n.id not in ("entity", "match", "true", "false", "none")
        and not n.id.startswith("__"))


def formula_entry_slots(label: str, d: Any, path: Tuple[str, ...],
                        setter: Optional[Setter]) -> Iterator[Slot]:
    """The texts of a `formulas` dict (#656), each a program reading its
    arguments and `source`."""
    if not isinstance(d, dict):
        return
    for name, rec in d.items():
        p = path + (str(name),)
        body, params = rec, None
        if isinstance(rec, dict):
            body, p = rec.get("body"), p + ("body",)
            try:
                params = _stored_formula(rec)[0]
            except VTTError:
                params = None
        if not _str(body):
            continue
        names = (frozenset(params) if params is not None
                 else formula_free_names(body))
        yield Slot(f"{label}.{name}`", body, "exec", names | {"source"},
                   "attr", write=_w(setter, p))


# Var functions whose path may be missing without an error (#279).
_SOFT_VAR_READS = frozenset({"var_has", "var_has_key", "var_count",
                             "var_keys", "var_sum", "var_sum_field",
                             "var_max_key", "var_min_key",
                             "var_pick_random"})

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
# A macro line whose tail is a formula (`let x = <formula>`).
_CONTROL_LINE_RE = re.compile(
    r"^\s*(?:if|elif|repeat|let\s+\w+\s*=)\s+(\S.*?)\s*$", re.I)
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
        for a, b in _spans(line):
            pieces.append((a + 2, line[a + 2:b - 1], "eval"))
        stripped = line.lstrip().lstrip("!")
        words = stripped.split()
        ctrl = _CONTROL_LINE_RE.match(line)
        if ctrl and "$(" not in line:
            # A macro's `if` / `elif` / `repeat` / `let` line is a formula.
            pieces.append((ctrl.start(1), ctrl.group(1), "eval"))
        elif stripped.startswith("eval ") and "$(" not in line:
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
                       _spans(line)):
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
        # `@name` selector words (#151): certain on a query's line.
        query = bool(words) and words[0].lower() in _SELECTOR_COMMANDS
        for mo in _SELECTOR_REF_RE.finditer(line):
            nm = mo.group(1)
            if nm.startswith("_x"):
                continue
            a, b = mo.span(1)
            refs.append(Ref("selector", nm, (offset + a, offset + b),
                            lineno, "text", query and not holes))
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
# A `@name` / `!@name` selector word (#151), standing alone or after `|`.
_SELECTOR_REF_RE = re.compile(r"(?:(?<=\s)|(?<=^)|(?<=\|))!?@([A-Za-z_]\w*)")
# Commands whose words are `!find` words (or list targets taking them).
_SELECTOR_COMMANDS = frozenset({"find", "foreach", "action", "react",
                                "ent", "selector"})


# A `where:` word of a selector's text (#151, #552): its formula in
# double or single quotes after `where:`, the whole word single-quoted
# (shlex), or a formula without spaces or quotes.
_SELECTOR_WHERE_RE = re.compile(
    r"(?:(?<=^)|(?<=[\s|!]))where:(?:\"([^\"]*)\"|'([^']*)'|"
    r"([^\s\"'|]+))|(?:(?<=^)|(?<=\s))'!?where:([^']*)'")


# `gear.axe.weight>2`: a comparison word of a query, its key a unit var
# path (a kind word's value follows a `:`).
_SELECTOR_CMP_RE = re.compile(
    r"(?:(?<=^)|(?<=[\s|!]))([A-Za-z_][\w.]*)(?:<=|>=|!=|=|<|>)")


def _analyze_selector(text: str) -> Analysis:
    """A named selector's words (#151): its `@name` words, the var paths
    its comparisons name and each `where:` formula, read as an
    expression."""
    refs: List[Ref] = []
    calls: List[Call] = []
    vars_: List[VarRef] = []
    unf: List[Unfollowed] = []
    for mo in _SELECTOR_REF_RE.finditer(text):
        a, b = mo.span(1)
        refs.append(Ref("selector", mo.group(1), (a, b),
                        text.count("\n", 0, a) + 1, "text"))
    quoted = [mo.span() for mo in _SELECTOR_WHERE_RE.finditer(text)] \
        + [mo.span() for mo in _QUOTED_RE.finditer(text)]
    for mo in _SELECTOR_CMP_RE.finditer(text):
        if any(a < mo.start() < b for a, b in quoted):
            continue
        vars_.append(VarRef(mo.group(1), "unit", None, mo.span(1),
                            text.count("\n", 0, mo.start()) + 1, False,
                            True))
    for mo in _SELECTOR_WHERE_RE.finditer(text):
        g = next(i for i in (1, 2, 3, 4) if mo.group(i) is not None)
        inner, at = mo.group(g), mo.start(g)
        got = analyze(inner, "eval")
        if got.error:
            continue

        def mv(sp: Tuple[int, int]) -> Tuple[int, int]:
            return (at + sp[0], at + sp[1])
        refs += [r._replace(span=mv(r.span)) for r in got.refs]
        calls += [c._replace(span=mv(c.span)) for c in got.calls]
        vars_ += [v._replace(span=mv(v.span)) for v in got.vars]
        unf += [u._replace(span=mv(u.span)) for u in got.unfollowed]
    return _EMPTY._replace(refs=tuple(refs), calls=tuple(calls),
                           vars=tuple(vars_), unfollowed=tuple(unf))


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
    if sl.mode not in ("eval", "exec", "command", "table", "selector"):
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
        for fname, (params, defaults) in by_name(funcs.items()):
            for p, dv in by_name((defaults or {}).items()):
                if dv == name and kind in pkinds.get(fname, {}).get(p,
                                                                   set()):
                    hits.append(Hit(f"function `{fname}` default of `{p}`",
                                    0, f"{p}={dv!r}", (0, 0), True,
                                    "default"))
    # In reading order: the analysis meets a program's calls inside out, so
    # a formula's second line came before its first.
    at = {sl.where: i for i, sl in reversed(list(enumerate(slots)))}
    hits.sort(key=lambda h: (at.get(h.where, 0), h.span[0]))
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
    for eid, e in by_name(m.entities.items()):
        yield f"`{eid}` var", e.vars
    for mp in m.maps.values():
        for cid, rec in by_name(mp.corpses.items()):
            if not isinstance(rec, dict):
                continue
            for ent in [rec.get("entity")] + list(rec.get("parts") or []):
                if isinstance(ent, dict):
                    what = ("" if ent is rec.get("entity") else
                            f" part `{ent.get('id')}`")
                    yield f"corpse `{cid}`{what} var", ent.get("vars") or {}
        yield f"map `{mp.name}` var", mp.vars
        for (x, y), tile in by_name(mp.tiles.items()):
            if isinstance(tile, dict):
                yield f"tile ({x},{y})", {k: v for k, v in tile.items()
                                          if k != "hooks"}
    for kind in ("team", "group"):
        for name, td in by_name(m.holder_data(kind).items()):
            yield f"{kind} `{name}` data", td
    yield "match var", m.vars
    for zname in m.zone_names():
        z = m.find_zone(zname) or {}
        yield f"zone `{zname}` data", z.get("data") or {}


# ---------------------------------------------------------------------------
# Lints (§10.1, §10.2 of the design)
# ---------------------------------------------------------------------------

# How a function may be called (formula.FnSpec): its positional
# parameters, how many are required, its keywords, *args / **kw, and
# whether one [x, y] argument fills two positional parameters.
Arity = _formula.FnSpec


_COORD_PARAMS = frozenset({"x", "y", "x1", "y1", "x2", "y2", "from_x",
                           "from_y", "origin_x", "origin_y", "to_x", "to_y"})


def arity_specs() -> Dict[str, Arity]:
    """Built-in function -> its Arity (formula.builtin_specs: the function
    the namespace holds and the functions it wraps; a wrapper's own
    keyword parameters count, `map=` / `tag=` for the functions whose
    wrappers take them)."""
    return _formula.builtin_specs()


def _arity_problem(fname: str, nargs: int, keywords: Tuple[str, ...],
                   spec: Arity, takes_map: bool) -> Optional[str]:
    """Why calling `fname` with `nargs` positional arguments and these
    keywords fails, or None."""
    keywords = tuple(k for k in keywords if not k.startswith("__"))
    room = len(spec.positional) + (1 if takes_map else 0)
    if not spec.varargs and nargs > room:
        return (f"`{fname}` takes at most {room} argument"
                f"{'s' if room != 1 else ''} by position, given {nargs}")
    if not spec.varkw:
        unknown = [k for k in keywords if k not in spec.keywords]
        if unknown:
            return (f"`{fname}` takes no keyword "
                    + ", ".join(f"`{k}=`" for k in unknown))
    if spec.pairs and not keywords and not spec.varargs:
        # One [x, y] fills an x / y pair, so the fewest arguments are the
        # required ones with every pair given so.
        xs = [i for i in _formula._coord_x_slots(list(spec.positional))
              if i + 1 < spec.required]
        if nargs < spec.required - len(xs):
            form = _formula._call_form(fname)
            return (f"`{fname}` needs more arguments than the {nargs} given"
                    + (f" (`{form}`)" if form else ""))
    if not spec.pairs:
        given = set(spec.positional[:nargs]) | set(keywords)
        missing = [p for p in spec.positional[:spec.required]
                   if p not in given]
        if missing:
            # A built-in's own names (`eid_t`) as its call form shows them.
            form = _formula._call_form(fname)
            if form:
                missing = [_formula._PARAM_SHOWN.sub("", p) for p in missing]
            return (f"`{fname}` is missing "
                    + ", ".join(f"`{p}`" for p in missing)
                    + (f" (`{form}`)" if form else ""))
    return None


def func_arity(params: Tuple[str, ...], defaults: Dict[str, Any]) -> Arity:
    """A `!func`'s Arity: its parameters, those without a default
    required (#2)."""
    req = 0
    for p in params:
        if p in defaults:
            break
        req += 1
    return Arity(tuple(params), req, frozenset(params), False, False)


# Hooks that run for no unit: `self` is unbound there.
_TIME_HOOKS = ("on_round_start", "on_round_end", "on_turn_start",
               "on_turn_end", "on_expire")
_SELFLESS = {
    **{f"zone:{h}": "`for u in entities_in_zone(zone_name): ...`"
       for h in _TIME_HOOKS},
    **{f"tile:{h}": "`for u in entities_at(tile_x, tile_y): ...`"
       for h in _TIME_HOOKS},
    "on_side_start": "`for u in side_units(): ...`",
    "on_side_end": "`for u in side_units(): ...`"}


def selfless_note(kinds: Any, src: str) -> Optional[str]:
    """What's wrong with a hook formula naming `self` when none of its
    hooks (`zone:on_turn_end`, `on_side_start`) runs for a unit, else
    None."""
    kinds = list(kinds)
    if not kinds or any(k not in _SELFLESS for k in kinds) \
            or "self" not in src:
        return None
    try:
        tree = _formula.parse_formula(normalize_body_source(src))
    except SyntaxError:
        return None
    if not any(isinstance(n, ast.Name) and n.id == "self"
               for n in ast.walk(tree)):
        return None
    k = kinds[0]
    return (f"`self` is nobody in an `{k.split(':')[-1]}` hook"
            + (f" of a {k.split(':')[0]}" if ":" in k else "")
            + f": it runs once, for no unit. Loop over the units: "
            f"{_SELFLESS[k]}"
            + (" (`current` is the unit whose turn it is)."
               if "turn" in k else "."))


def lint_slot(sl: Slot, funcs: Dict[str, Tuple[Tuple[str, ...],
                                              Dict[str, Any]]]
              ) -> List[Tuple[int, str]]:
    """The arity (#427) and binding (#427) findings of one slot, as
    (line, text): calls that would fail for their arguments, and hook
    bindings read where none of the slot's hooks supplies them."""
    if not isinstance(sl.text, str) or sl.mode not in ("eval", "exec"):
        return []
    a = _analysis(sl)
    if a.error is not None:
        return []
    out: List[Tuple[int, str]] = []
    specs = arity_specs()
    for c in a.calls:
        if c.name in funcs:
            params, defaults = funcs[c.name]
            spec = func_arity(tuple(params), dict(defaults or {}))
            why = _arity_problem(c.name, c.nargs, c.keywords, spec, False)
        elif c.name in specs:
            # #528: a keyword the documentation names is the code's own.
            kws = tuple(_formula.documented_keyword(c.name, k)
                        for k in c.keywords)
            why = _arity_problem(c.name, c.nargs, kws, specs[c.name],
                                 c.name in _formula._MAP_ARG_FUNCS)
        else:
            why = None
        if why:
            out.append((c.line, why))
    if sl.hooks:
        supplied: Set[str] = set(_formula.ALWAYS_BOUND)
        known = True
        for kind in sl.hooks:
            got = _formula.hook_bindings(kind)
            if got is None:
                known = False
                break
            supplied |= set(got)
        if known:
            seen: Set[str] = set()
            for name, line in a.names:
                if name in supplied or name in seen:
                    continue
                seen.add(name)
                hooks = ", ".join(f"`{h}`" for h in sl.hooks)
                out.append((line, f"reads `{name}`, which {hooks} never "
                                  f"binds (it reads None there)"))
        nobody = selfless_note(sl.hooks, sl.text)
        if nobody:
            out.append((1, nobody.rstrip(".")))
    return out


def _never_started(text: str, params: Any) -> List[Tuple[int, str]]:
    """Locals a program only ever adds to (`n += 1`, `counts[u] = 2`) with
    nothing giving them a first value: such a line always fails."""
    try:
        tree = _formula.parse_formula(_formula.normalize_body_source(text))
    except (SyntaxError, _formula.FormulaError):
        return []
    begun: Set[str] = set(params) | {"match", "entity", "rule",
                                     *_formula.STORE_FORMS}
    added: Dict[str, Tuple[int, bool]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            begun.add(node.id)
    for node in ast.walk(tree):
        if isinstance(node, ast.AugAssign) and isinstance(node.target,
                                                          ast.Name):
            # (An augmented name is a Store too: it counts below.)
            plain = any(
                isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
                and n.id == node.target.id and n is not node.target
                and not any(isinstance(a, ast.AugAssign) and a.target is n
                            for a in ast.walk(tree))
                for n in ast.walk(tree))
            if not plain and node.target.id not in params:
                added.setdefault(node.target.id, (node.lineno, False))
        elif isinstance(node, (ast.Assign, ast.AugAssign)):
            for t in (node.targets if isinstance(node, ast.Assign)
                      else [node.target]):
                root, sub = t, False
                while isinstance(root, (ast.Subscript, ast.Attribute)):
                    sub = sub or isinstance(root, ast.Subscript)
                    root = root.value
                if sub and isinstance(root, ast.Name) \
                        and root.id not in begun:
                    added.setdefault(root.id, (node.lineno, True))
    return [(line, f"`{name}` is added to with nothing giving it a first "
                   f"value: start with `{name} = {'{}' if sub else '0'}`")
            for name, (line, sub) in sorted(added.items(),
                                            key=lambda kv: kv[1][0])
            if name not in _formula.HOOK_CONTEXT_NAMES
            and name not in _formula._ANY_MODE_WRITE_ROOTS]


def stored_notes(items: Iterable[Tuple[str, str, Any, Any]],
                 funcs: Dict[str, Tuple[Tuple[str, ...], Dict[str, Any]]],
                 ) -> List[str]:
    """What will fail in formulas a command stored (formula.note_stored's
    records) although they compile: a call with arguments the function
    doesn't take, a local that never gets a first value. One text each."""
    out: List[str] = []
    for src, mode, action_mode, params in dict.fromkeys(items):
        found = lint_slot(Slot("", src, mode, params=frozenset(params),
                               action_mode=action_mode), funcs)
        if mode == "exec" and action_mode is not True:
            # (An action's body starts with its prepare's locals.)
            found += _never_started(src, params)
        many = "\n" in _formula.normalize_body_source(src)
        for line, why in found:
            text = (f"line {line}: " if many else "") + why
            if text not in out:
                out.append(text)
    return out


def var_paths(node: Any, prefix: str = "", out: Optional[Set[str]] = None,
              depth: int = 0) -> Set[str]:
    """Every dotted path a var tree holds (each container and leaf; list
    items aren't paths)."""
    out = set() if out is None else out
    if isinstance(node, dict) and depth < 40:
        for k, v in node.items():
            p = f"{prefix}.{k}" if prefix else str(k)
            out.add(p)
            var_paths(v, p, out, depth + 1)
    return out


_TYPO_ROOTS = frozenset({"unit", "token", "binding", "local", "param"})


def var_typo_findings(slots: List[Slot], known: Set[str],
                      suffixes: Set[str], engine: Set[str]
                      ) -> List[Tuple[Slot, VarRef, str]]:
    """#279: unit var reads whose path nothing holds or writes and that
    are close to a path something does (a likely typo). `known`:
    the paths units, corpses, default vars and templates hold; `suffixes`:
    paths a partial template holds below wherever it is given; `engine`:
    the vars the engine names (hp, team, ...). A path written by any
    formula of `slots`, read softly in the same formula (var_has,
    var_get with a default), or at or under a `__` key is left alone.
    Returns (slot, read, the close known path)."""
    written: Set[str] = set()
    analyses: List[Tuple[Slot, Analysis]] = []
    for sl in slots:
        if not isinstance(sl.text, str) or sl.mode not in ("eval", "exec"):
            continue
        a = _analysis(sl)
        if a.error is not None:
            continue
        analyses.append((sl, a))
        for v in a.vars:
            if v.write and v.root in _TYPO_ROOTS:
                written.add(v.path)

    def covered(p: str, pool: Set[str]) -> bool:
        if p in pool:
            return True
        head = p
        while "." in head:
            head = head.rsplit(".", 1)[0]
            if head in pool:
                return True
        return False

    def ok(p: str, soft: Set[str]) -> bool:
        first = p.split(".", 1)[0]
        if first in engine or any(seg.startswith("__") for seg in
                                  p.split(".")):
            return True
        if p in known or covered(p, written) or covered(p, soft):
            return True
        if any(w.startswith(p + ".") for w in written):
            return True
        return any(p == s or p.endswith("." + s) for s in suffixes)
    out: List[Tuple[Slot, VarRef, str]] = []
    seen: Set[Tuple[str, str]] = set()
    pool = sorted(known | written)
    for sl, a in analyses:
        if not sl.lint:
            continue
        soft = {v.path for v in a.vars if v.soft}
        for v in a.vars:
            if v.write or v.soft or v.root not in _TYPO_ROOTS:
                continue
            if ok(v.path, soft) or (sl.where, v.path) in seen:
                continue
            seen.add((sl.where, v.path))
            # A typo is a path close to one that exists: a path nothing
            # resembles is more likely a var a command or a payload makes,
            # which the index can't see, so it isn't reported.
            near = near_names(v.path, pool, 75)
            if near:
                out.append((sl, v, near[0]))
    return out


# ---------------------------------------------------------------------------
# Rewriting (§9 of the design)
# ---------------------------------------------------------------------------


class Rewrite(NamedTuple):
    """One slot's text rewritten: the new text, the changed lines (line,
    new line text) and whether it was a whole-word edit of command text
    (listed apart: it can hit an unrelated word)."""
    slot: Slot
    new_text: str
    lines: List[Tuple[int, str]]
    whole_word: bool


class RenamePlan(NamedTuple):
    rewrites: List[Rewrite]
    left: List[Hit]          # mentions left as written
    unfollowed: List[Hit]
    defaults: List[Tuple[str, str]]   # (!func, parameter) defaults to rewrite


def apply_edits(text: str, edits: List[Tuple[Tuple[int, int], str]]) -> str:
    """`text` with each span replaced, right to left (§9.1); overlapping
    or repeated spans are applied once."""
    seen: Set[Tuple[int, int]] = set()
    out = text
    last = len(text) + 1
    for (a, b), rep in sorted(edits, key=lambda e: e[0], reverse=True):
        if (a, b) in seen or b > last:
            continue
        seen.add((a, b))
        out = out[:a] + rep + out[b:]
        last = a
    return out


def _changed_lines(old: str, new: str) -> List[Tuple[int, str]]:
    a = normalize_body_source(old).split("\n")
    b = normalize_body_source(new).split("\n")
    out = []
    for i, line in enumerate(b, 1):
        if i > len(a) or a[i - 1] != line:
            out.append((i, line.strip()))
    return out


def _literal_edit(text: str, span: Tuple[int, int], old: str, new: str,
                  bare: bool = False) -> Optional[str]:
    """The replacement for a name's literal at `span`: the same quotes
    around `new` (`'burn'` -> `'fire'`), or the bare word for a text
    reference. None when the stored text there isn't exactly the name
    (an escape, a prefix): such a mention is left as written."""
    raw = text[span[0]:span[1]]
    if bare:
        return new if raw == old else None
    q = raw[:1]
    if q in ("'", '"') and raw == f"{q}{old}{q}":
        return f"{q}{new}{q}"
    return None


def _word_edit(sl: Slot, r: Ref, old: str, new: str) -> Optional[str]:
    """The replacement of a name written without quotes: a store's in its
    brackets (`zone[lava]`), quoted when the bare word would read as
    something else there, or one after a dot (`status[u].burn.level`,
    `rule.x`), None when `new` can't stand after one."""
    text = sl.text
    if text[r.span[0]:r.span[1]] != old:
        return None
    word = new.isidentifier() and not keyword.iskeyword(new)
    if r.via == "attr":
        return new if word else None
    taken = new in _TOKENS or new in _bindings() \
        or new in sl.params or new in sl.func_params \
        or new in _formula.LOWERCASE_CONSTANTS \
        or re.search(rf"(?<!\w){re.escape(new)}(?!\w)", text)
    return new if word and not taken else f"'{new}'"


def plan_rename(slots: List[Slot], kind: str, old: str, new: str,
                funcs: Optional[Dict[str, Tuple[Tuple[str, ...],
                                                Dict[str, Any]]]] = None,
                whole_word: bool = True) -> RenamePlan:
    """What renaming `kind` `old` to `new` rewrites in `slots` (§9.5):
    names in known positions (followed through locals, lists and `!func`
    parameters) by span with their quotes kept, calls and function values
    for a function, `macro run` / `@table` words, and with `whole_word`
    every whole-word mention in macro and alias text. Quoted mentions
    elsewhere are left as written and listed. A slot whose rewritten text
    no longer parses (when it did) is left whole."""
    funcs = funcs or {}
    pkinds = func_param_kinds(slots, funcs)
    rewrites: List[Rewrite] = []
    left: List[Hit] = []
    unf: List[Hit] = []

    def hit(sl: Slot, line: int, span: Tuple[int, int], via: str) -> Hit:
        return Hit(sl.where, line, line_text(sl.text, line).strip(), span,
                   False, via)
    for sl in slots:
        if not isinstance(sl.text, str) or old not in sl.text:
            if isinstance(sl.text, str):
                a = _analysis(sl)
                for u in a.unfollowed:
                    if u.kind == kind:
                        unf.append(hit(sl, u.line, u.span, u.reason))
            continue
        text = sl.text
        a = _analysis(sl)
        edits: List[Tuple[Tuple[int, int], str]] = []
        cover: List[Tuple[int, int]] = []
        for r in a.refs:
            if r.kind != kind or r.value != old:
                continue
            rep = (_word_edit(sl, r, old, new) if r.via in ("word", "attr")
                   else _literal_edit(text, r.span, old, new,
                                      bare=r.via == "text"))
            if rep is None or not r.certain and sl.mode != "command":
                left.append(hit(sl, r.line, r.span,
                                f"`.{new}` can't be written after a dot"
                                if r.via == "attr" else
                                "not a plain literal"))
                continue
            edits.append((r.span, rep))
            cover.append(r.span)
        if kind == "function":
            for c in a.calls:
                if c.name == old and text[c.span[0]:c.span[1]] == old:
                    edits.append((c.span, new))
                    cover.append(c.span)
        for uc in a.user_calls:
            ck = pkinds.get(uc.name, {})
            for pos, lits, asp, ln in uc.args:
                p = _user_call_param(funcs, uc.name, pos)
                if p is None or kind not in ck.get(p, set()) \
                        or lits == _PARAM_FLOW or lits is None:
                    continue
                for val, sp, _l2, _via in lits:
                    if val != old:
                        continue
                    rep = _literal_edit(text, sp, old, new)
                    if rep is None:
                        left.append(hit(sl, ln, sp, "not a plain literal"))
                        continue
                    edits.append((sp, rep))
                    cover.append(sp)
        for u in a.unfollowed:
            if u.kind == kind:
                unf.append(hit(sl, u.line, u.span, u.reason))
        ww = False
        if sl.mode == "command" and whole_word:
            for mo in re.finditer(rf"(?<![\w$@.]){re.escape(old)}(?![\w])",
                                  text):
                sp = mo.span()
                if any(c0 <= sp[0] < c1 for c0, c1 in cover):
                    continue
                edits.append((sp, new))
                cover.append(sp)
                ww = True
        # Quoted mentions outside every edit: left as written.
        for q in ("'", '"'):
            needle = f"{q}{old}{q}"
            start = 0
            while True:
                i = text.find(needle, start)
                if i < 0:
                    break
                sp = (i, i + len(needle))
                if not any(c0 <= i < c1 for c0, c1 in cover):
                    line = normalize_body_source(text[:i]).count("\n") + 1
                    left.append(hit(sl, line, sp, "quoted text"))
                start = i + len(needle)
        if not edits:
            continue
        new_text = apply_edits(text, edits)
        if new_text == text:
            continue
        why = rewrite_problem(sl, new_text)
        if why is not None:
            left.append(hit(sl, 1, (0, 0), f"the rewrite {why}"))
            continue
        if sl.write is None:
            left.append(hit(sl, 1, (0, 0), "can't be rewritten here"))
            continue
        rewrites.append(Rewrite(sl, new_text, _changed_lines(text, new_text),
                                ww))
    defaults: List[Tuple[str, str]] = []
    for fname, (params, dv) in by_name(funcs.items()):
        for p, v in by_name((dv or {}).items()):
            if v == old and kind in pkinds.get(fname, {}).get(p, set()):
                defaults.append((fname, p))
    return RenamePlan(rewrites, left, unf, defaults)


def plan_var_rename(slots: List[Slot], old: str, new: str,
                    whole_word: bool = True) -> RenamePlan:
    """What renaming the unit var path `old` to `new` rewrites (§9.6):
    `entity[...]` paths and the var functions' literal path arguments at
    or under `old` (`old.x` becomes `new.x`), by span; whole-word
    mentions of the path in macro and alias text. Paths of stores,
    `match.` and an action's `source.` are other data and left alone;
    computed paths are counted as unfollowed."""
    rewrites: List[Rewrite] = []
    left: List[Hit] = []
    unf: List[Hit] = []

    def hit(sl: Slot, line: int, span: Tuple[int, int], via: str) -> Hit:
        return Hit(sl.where, line, line_text(sl.text, line).strip(), span,
                   False, via)
    for sl in slots:
        if not isinstance(sl.text, str):
            continue
        a = _analysis(sl)
        for u in a.unfollowed:
            if u.kind == "var_path":
                unf.append(hit(sl, u.line, u.span, u.reason))
        if old not in sl.text and not any(v.form for v in a.vars):
            continue
        text = sl.text
        edits: List[Tuple[Tuple[int, int], str]] = []
        cover: List[Tuple[int, int]] = []
        for v in a.vars:
            if v.root in ("store", "match", "source"):
                continue
            if not (v.path == old or v.path.startswith(old + ".")):
                continue
            raw = text[v.span[0]:v.span[1]]
            tail = v.path[len(old):]
            q = raw[:1]
            if v.form:
                # #656: an eval_at() path, written without `formulas`.
                full = (new + tail).split(".")
                if len(full) < 2 or full[-2] != FORMULAS_KEY \
                        or raw != f"{q}{v.form}{q}":
                    left.append(hit(sl, v.line, v.span,
                                    "no eval_at() path reaches the new name"
                                    if raw == f"{q}{v.form}{q}"
                                    else "not a plain path"))
                    continue
                if f".{v.form}".endswith(f".{FORMULAS_KEY}.{full[-1]}"):
                    rep = f"{q}{new}{tail}{q}"
                else:
                    rep = q + ".".join(full[:-2] + full[-1:]) + q
            elif raw == v.path:
                rep = new + tail
            elif q in ("'", '"') and raw == f"{q}{v.path}{q}":
                rep = f"{q}{new}{tail}{q}"
            else:
                left.append(hit(sl, v.line, v.span, "not a plain path"))
                continue
            edits.append((v.span, rep))
            cover.append(v.span)
        ww = False
        if sl.mode == "command" and whole_word:
            for mo in re.finditer(
                    rf"(?<![\w$@.]){re.escape(old)}(?=\.|(?![\w]))", text):
                sp = mo.span()
                if any(c0 <= sp[0] < c1 for c0, c1 in cover):
                    continue
                edits.append((sp, new))
                cover.append(sp)
                ww = True
        if not edits:
            continue
        new_text = apply_edits(text, edits)
        if new_text == text:
            continue
        why = rewrite_problem(sl, new_text)
        if why is not None:
            left.append(hit(sl, 1, (0, 0), f"the rewrite {why}"))
            continue
        if sl.write is None:
            left.append(hit(sl, 1, (0, 0), "can't be rewritten here"))
            continue
        rewrites.append(Rewrite(sl, new_text, _changed_lines(text, new_text),
                                ww))
    return RenamePlan(rewrites, left, unf, [])


def compile_problem(text: str, sl: Slot) -> Optional[str]:
    """Why the formula engine would refuse `text` stored in `sl`, judged
    on its own: names and calls it can't know about here (a `!func`
    defined later, a hook's binding) pass, so what is left is what no
    context makes legal (a `__` engine name, disallowed syntax, a syntax
    error). None when it compiles, or for text that isn't a formula."""
    if not isinstance(text, str):
        return None
    if sl.mode == "command":
        # A macro line's `$()` pieces and `!eval` programs.
        for src, mode in _command_formulas(text):
            why = compile_problem(src, sl._replace(mode=mode, params=frozenset(),
                                                   action_mode=False))
            if why is not None:
                return why
        return None
    if sl.mode not in ("eval", "exec"):
        return None
    src = normalize_body_source(text)
    try:
        tree = _formula.parse_formula(src, sl.mode)
    except SyntaxError as ex:
        lines, n = src.split("\n"), ex.lineno
        hint = _formula.keyword_hint(
            lines[n - 1] if isinstance(n, int) and 1 <= n <= len(lines)
            else "")
        return (f"wouldn't parse ({ex.msg})"
                + (f". {hint}" if hint else ""))
    calls, names, roots = set(), set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            calls |= {node.func.id, _formula.called_name(node)}
        elif isinstance(node, ast.Attribute):
            base = node.value
            while isinstance(base, ast.Attribute):
                base = base.value
            if isinstance(base, ast.Name):
                roots.add(base.id)
        if isinstance(node, ast.Name):
            names.add(node.id)
    clean = lambda ids: frozenset(i for i in ids if not i.startswith("__"))
    try:
        _formula.FormulaEngine._prepare(
            src, sl.mode, known_funcs=clean(calls),
            known_params=clean(names - calls) | frozenset(sl.params)
            | clean(roots),
            action_mode=bool(sl.action_mode), attr_roots=clean(roots))
    except Exception as ex:  # noqa: BLE001 - every refusal is a reason
        return "wouldn't compile: " + str(ex).split("\n")[0]
    return None


_COMPILES: Dict[Tuple[str, str, bool], bool] = {}
# An action field's (mode, action_mode), for a text judged as it is stored.
ACTION_FIELD_MODES: Dict[str, Tuple[str, bool]] = {
    key: (mode, am) for key, mode, am, _s in _ACTION_KEYS}


def stored_problem(text: Any, mode: str, action_mode: bool = False
                   ) -> Optional[str]:
    """compile_problem for a text being stored, remembering the ones that
    compile (a spawn of a hundred goblins judges their actions once)."""
    if not isinstance(text, str) or not text.strip():
        return None
    key = (text, mode, bool(action_mode))
    if key in _COMPILES:
        return None
    why = compile_problem(text, Slot("", text, mode, action_mode=action_mode))
    if why is None:
        if len(_COMPILES) >= MEMO_LIMIT:
            _COMPILES.clear()
        _COMPILES[key] = True
        return None
    return why.rstrip(". ")      # it goes into a longer line


def unknown_name_note(rec: Any, field: str) -> str:
    """What to say of a name the formula in action record `rec`'s `field`
    reads and nothing sets (a typo'd `targt`), as lint finds it: "" when
    every name is known, or the text fails for another reason."""
    src = rec.get(field) if isinstance(rec, dict) else None
    if field not in ACTION_FIELD_MODES or not _str(src):
        return ""
    mode, am = ACTION_FIELD_MODES[field]
    prepared = _str(rec.get("prepare")) and field in ("body", "cost")
    try:
        params = _formula.program_locals(rec["prepare"]) if prepared \
            else frozenset()
        _formula.FormulaEngine._prepare(
            src, mode, known_params=params, action_mode=bool(am),
            known_funcs=frozenset(_formula.unknown_calls(src)))
    except _formula.FormulaError as ex:
        mo = _formula._UNKNOWN_ID_RE.match(str(ex))
        if mo is None:
            return ""
        rest = str(ex)[mo.end():].lstrip(". ")
        return (f"reads `{mo.group(1)}`, a name nothing sets: it fails when "
                f"it runs"
                + (" unless the action's `prepare` sets it"
                   if field in ("body", "cost") and not prepared else "")
                + "." + (f" {rest}" if rest else ""))
    except Exception:           # noqa: BLE001 - a prepare that can't parse
        pass
    return ""


def broken_slots(slots: Iterable[Slot]) -> List[Tuple[str, str]]:
    """(where, why) of each linted formula among `slots` that can't run."""
    out = []
    for sl in slots:
        if sl.lint and sl.mode in ("eval", "exec"):
            why = stored_problem(sl.text, sl.mode, bool(sl.action_mode))
            if why is not None:
                out.append((sl.where, why))
    return out


def rewrite_problem(sl: Slot, new_text: str) -> Optional[str]:
    """Why a rewrite of `sl`'s text to `new_text` must be left: it
    compiled (compile_problem) and the new text doesn't; or, for a text
    that didn't compile here, it parsed and the new text doesn't."""
    if compile_problem(sl.text, sl) is None:
        return compile_problem(new_text, sl)
    if sl.mode in ("eval", "exec") and analyze(
            sl.text, sl.mode, sl.params, sl.func_params).error is None \
            and analyze(new_text, sl.mode, sl.params,
                        sl.func_params).error:
        return "wouldn't parse"
    return None


def _command_formulas(text: str) -> List[Tuple[str, str]]:
    """The formulas in command text (macro lines, alias expansions): each
    `$()` piece as an expression, an `!eval` line's program; holes (`$1`,
    `${name}`) read as identifiers, as _analyze_command reads them."""
    out: List[Tuple[str, str]] = []
    for raw in text.split("\n"):
        line = _HOLE_RE.sub(lambda mo: "_" + "x" * (len(mo.group(0)) - 1),
                            raw)
        for a, b in _spans(line):
            out.append((line[a + 2:b - 1], "eval"))
        stripped = line.lstrip().lstrip("!")
        ctrl = _CONTROL_LINE_RE.match(line)
        if ctrl and "$(" not in line:
            out.append((ctrl.group(1), "eval"))
        elif stripped.startswith("eval ") and "$(" not in line:
            body = stripped[5:].strip()
            if body[:1] in "'\"" and body.endswith(body[:1]) and len(body) > 1:
                body = body[1:-1]
            if body.startswith("--"):
                continue    # --as / --trace options before the formula
            out.append((body, "exec"))
    return out


def plan_replace(slots: List[Slot], needle: str, new: str) -> RenamePlan:
    """`!search <text> replace=<new>` (#493, §9.7): every occurrence of
    the plain text in every slot. A slot whose formula would no longer
    parse is left whole and listed."""
    rewrites: List[Rewrite] = []
    left: List[Hit] = []
    for sl in slots:
        if not isinstance(sl.text, str) or needle not in sl.text:
            continue
        new_text = sl.text.replace(needle, new)
        if new_text == sl.text:
            continue
        why = rewrite_problem(sl, new_text)
        if why is not None:
            line = normalize_body_source(
                sl.text[:sl.text.index(needle)]).count("\n") + 1
            left.append(Hit(sl.where, line, line_text(sl.text, line).strip(),
                            (0, 0), True, f"the replacement {why}"))
            continue
        if sl.write is None:
            left.append(Hit(sl.where, 1, "", (0, 0), True,
                            "can't be rewritten here"))
            continue
        rewrites.append(Rewrite(sl, new_text,
                                _changed_lines(sl.text, new_text), False))
    return RenamePlan(rewrites, left, [], [])


def apply_plan(plan: RenamePlan) -> List[str]:
    """Store every rewrite through its slot's writer; the log lines the
    writes surfaced (var hooks)."""
    log: List[str] = []
    for rw in plan.rewrites:
        got = rw.slot.write(rw.new_text)
        if isinstance(got, list):
            log += [str(x) for x in got]
    return log


_drift = name_table_drift()
if _drift:
    raise RuntimeError("formula_index.NAME_ARGS doesn't classify: "
                       + ", ".join(_drift))

# #528: the documented call forms against the code, and the table of
# documented keywords every compile rewrites (built once, here).
_doc_problems = _formula.doc_form_problems()
if _doc_problems:
    raise RuntimeError("formula.py: documented call form(s) don't fit "
                       "their code (fix the docstring or the code):\n  "
                       + "\n  ".join(_doc_problems))
