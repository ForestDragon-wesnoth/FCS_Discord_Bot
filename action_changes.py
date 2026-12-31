"""action_changes.py — effects that change the actions a unit has (#702).

A status, an item, a team, a group, a map or the match holds
`action_changes: {<id>: {...}}`, records saying which actions they reach and
what they do to them:

    filter              a tag filter over the action's own tags (none = every
                        action)
    add_tags, remove_tags
    set, mul, add, prepend, append
                        fields of the action's own dict -> the new value, a
                        factor, a number to add, a text or list to put before /
                        after. A dict goes one level deeper. A text under mul /
                        add is an expression giving the number.
    source              the same five over the container `source` reads
    condition           an expression (self = the acting unit)
    priority            the highest is worked out last, so its `set` wins
    description         what `!action info` says about it

They are worked out when an action is looked up (action.discover_actions),
on a copy: the stored action and the stored item stay as written, and every
reader of the action (restrictions, cooldowns, reactions, `!action info`)
gets the changed one. Filters read the tags the action has by itself, so a
tag one effect adds brings in no other effect.
"""
from __future__ import annotations
import contextlib
import contextvars
import copy
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, NamedTuple, Optional, Tuple, \
    TYPE_CHECKING

from logic import (VTTError, VAR_READER, ACTION_CHANGES_KEY, _MISSING,
                   _apply_change, _dig_path, check_tag_filter, near_names,
                   normalize_tags, status_suppressed, tag_filter_empty,
                   tag_filter_matches)

if TYPE_CHECKING:
    from logic import Match
    from action import Action

MISSING = _MISSING

# In the order one record applies them.
WORDS = ("set", "mul", "add", "prepend", "append")
_NUMBER_WORDS = ("mul", "add")
SOURCE_KEY = "source"
RECORD_KEYS = ("filter", "add_tags", "remove_tags") + WORDS + (
    SOURCE_KEY, "condition", "priority", "description")
# The action's fields no effect may change, and why.
_PROGRAMS = ("body", "prepare", "cost", "before", "after")
_KEPT = {**{k: f"`{k}` is a program, which an effect can't replace"
            for k in _PROGRAMS},
         "tags": "an action's tags change with add_tags / remove_tags",
         **{k: f"the engine keeps `{k}`" for k in (
             "cooldown_left", "cooldown_started", "cooldown_user")}}
# How deep a record's dicts are read.
_DEPTH = 12

# Set while a change's own formulas run: an action looked up meanwhile
# (`has_action` in a condition) is read as written, or two effects asking
# about each other's actions would never end.
_WORKING: "contextvars.ContextVar[bool]" = contextvars.ContextVar(
    "vtt_action_changes_working", default=False)


class Leaf(NamedTuple):
    """One changed value: the word, its place and what it does there."""
    word: str
    segs: Tuple[str, ...]
    value: Any

    @property
    def path(self) -> str:
        return ".".join(self.segs)


@dataclass
class Change:
    """One record, read for matching. `label` names its place (`status:oiled.
    fire`, `tank:equipped.scope.far` for another unit's than the acting
    one's); `kind` / `name` / `unit` say where it lives, for the reader's
    view of it."""
    label: str
    kind: str                       # status / var / team / group / map / match
    name: str
    unit: str = ""
    rec: Dict[str, Any] = field(default_factory=dict)
    priority: float = 0
    add_tags: List[str] = field(default_factory=list)
    remove_tags: List[str] = field(default_factory=list)


@dataclass
class Applied:
    """What one record did to one action, for `!action info`."""
    change: Change
    tags_added: List[str] = field(default_factory=list)
    tags_removed: List[str] = field(default_factory=list)
    own: List[Leaf] = field(default_factory=list)
    source: List[Leaf] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)
    # Its filter or condition couldn't be read: it changes nothing.
    left_out: bool = False


def _leaves(spec: Any, word: str, segs: Tuple[str, ...] = ()
            ) -> Iterator[Leaf]:
    if isinstance(spec, dict) and (spec or not segs) and len(segs) < _DEPTH:
        for k, v in spec.items():
            yield from _leaves(v, word, segs + tuple(str(k).split(".")))
    elif segs:
        yield Leaf(word, segs, spec)


def record_leaves(rec: Dict[str, Any], source: bool = False) -> List[Leaf]:
    """The changed values of a record, in the order they apply; with
    `source`, those of its `source` part."""
    node = rec.get(SOURCE_KEY) if source else rec
    if not isinstance(node, dict):
        return []
    return [x for w in WORDS for x in _leaves(node.get(w), w)]


def _leaf_problem(leaf: Leaf, source: bool) -> Optional[str]:
    where = ("source " if source else "") + f"{leaf.word} `{leaf.path}`"
    if not source and leaf.segs[0] in _KEPT:
        return f"{where}: {_KEPT[leaf.segs[0]]}"
    v = leaf.value
    if leaf.word in _NUMBER_WORDS:
        if isinstance(v, bool) or not isinstance(v, (int, float, str)):
            return (f"{where} takes a number or an expression giving one, "
                    f"got {v!r}")
        if isinstance(v, str):
            bad = _formula_problem(v)
            if bad:
                return f"{where}: {bad}"
    elif leaf.word != "set" and v is None:
        return f"{where} has nothing to add"
    return None


def _formula_problem(src: str) -> Optional[str]:
    from formula_index import stored_problem
    return stored_problem(src, "eval", True)


def _priority(rec: Dict[str, Any]) -> Optional[float]:
    v = rec.get("priority", 0)
    if v is None:
        return 0
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        return None
    return v


def record_problems(rec: Any) -> List[str]:
    """What is wrong with an action_changes record as a GM wrote it: a field
    it doesn't have, a filter or formula that doesn't parse, a value a word
    can't use, a field of the action that stays its own."""
    if not isinstance(rec, dict):
        return ["a record is a dict (`{\"filter\": \"melee\", \"add_tags\": "
                "\"fire\"}`)"]
    out: List[str] = []

    def unknown(node: Dict[str, Any], keys: Tuple[str, ...], what: str
                ) -> None:
        for k in node:
            if k in keys:
                continue
            if k in _KEPT:
                out.append(_KEPT[k])
                continue
            near = near_names(str(k), list(keys), 60, 1)
            out.append(f"{what} has no field `{k}`" + (
                f"; `{near[0]}` may be meant" if near
                else f" ({', '.join(keys)})"))
    unknown(rec, RECORD_KEYS, "an action change")
    if not tag_filter_empty(rec.get("filter")):
        try:
            check_tag_filter(rec["filter"])
        except VTTError as ex:
            out.append(f"its filter doesn't parse: {str(ex).rstrip('.')}")
    for key in ("add_tags", "remove_tags"):
        raw = rec.get(key)
        tags = normalize_tags(raw) if isinstance(raw, (str, list)) else []
        if raw is not None and (
                not isinstance(raw, (str, list)) or (raw and not tags)
                or (isinstance(raw, list)
                    and any(normalize_tags([t]) == [] for t in raw))):
            out.append(f"{key} is a list of one-word tags, got {raw!r}")
    if _priority(rec) is None:
        out.append(f"priority is a number, got {rec.get('priority')!r}")
    cond = rec.get("condition")
    if cond is not None and not isinstance(cond, str):
        out.append(f"condition is an expression, got {cond!r}")
    elif cond and cond.strip():
        bad = _formula_problem(cond)
        if bad:
            out.append(f"condition: {bad}")
    src = rec.get(SOURCE_KEY)
    if src is not None and not isinstance(src, dict):
        out.append(f"source holds {' / '.join(WORDS)}, got {src!r}")
    elif src:
        unknown(src, WORDS, "its `source`")
    for part, node in (("", rec), ("source ", src)):
        for w in WORDS:
            v = node.get(w) if isinstance(node, dict) else None
            if v is not None and not isinstance(v, dict):
                out.append(f"{part}{w} names the fields it changes "
                           f"(`{{\"{w}\": {{\"range\": {v!r}}}}}`), got "
                           f"{v!r}")
    for source in (False, True):
        for leaf in record_leaves(rec, source):
            bad = _leaf_problem(leaf, source)
            if bad:
                out.append(bad)
    return out


def stored_problems(path: str, value: Any) -> List[Tuple[str, str]]:
    """(path, problem) of every action change in `value`, stored at `path`
    (a field of one record too, read by itself)."""
    out: List[Tuple[str, str]] = []

    def bundle(at: str, v: Any) -> None:
        for k, rec in (v.items() if isinstance(v, dict) else
                       enumerate(v) if isinstance(v, list) else ()):
            out.extend((f"{at}.{k}", p) for p in record_problems(rec))
        if not isinstance(v, (dict, list)):
            out.append((at, "it holds records by name "
                            "(`action_changes.fire.add_tags fire`)"))

    def walk(at: str, v: Any, depth: int) -> None:
        if depth > 40:
            return
        if isinstance(v, dict):
            for k, x in v.items():
                p = f"{at}.{k}" if at else str(k)
                if k == ACTION_CHANGES_KEY and x is not None:
                    bundle(p, x)
                elif k != "actions":
                    walk(p, x, depth + 1)
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(f"{at}.{i}", x, depth + 1)
    segs = path.split(".") if path else []
    if ACTION_CHANGES_KEY not in segs:
        walk(path, value, 0)
        return out
    i = len(segs) - 1 - segs[::-1].index(ACTION_CHANGES_KEY)
    rest = segs[i + 1:]
    if value is None:
        return out
    if not rest:
        bundle(path, value)
        return out
    rec: Any = value
    for k in reversed(rest[1:]):
        rec = {k: rec}
    at = ".".join(segs[:i + 2])
    return [(at, p) for p in record_problems(rec)]


# ----------------------------------------------------------------------
# Gathering
# ----------------------------------------------------------------------

def _walk(node: Any, base: str, out: List[Tuple[str, Any]]) -> None:
    if isinstance(node, dict):
        if ACTION_CHANGES_KEY in node:
            out.append((base, node[ACTION_CHANGES_KEY]))
        for k, v in node.items():
            if k not in (ACTION_CHANGES_KEY, "actions"):
                _walk(v, f"{base}.{k}" if base else str(k), out)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _walk(v, f"{base}[{i}]", out)


def gather(match: "Match", unit_ids: List[str]) -> List[Change]:
    """Every action change reaching the actions of a unit, in the order they
    apply: priority, the highest last; at one priority the match's, its
    map's, its team's, its groups' and then the units' own (`unit_ids`, the
    acting unit first: Match.action_forbid_units)."""
    units = [match.entities[u] for u in unit_ids if u in match.entities]
    found: List[Tuple[Change, Any]] = []

    def add(kind: str, name: str, base: str, bundle: Any, unit: str = ""
            ) -> None:
        for cid, rec in match._bundle_items(bundle):
            label = match._mod_source(base, cid)
            if unit and unit != unit_ids[0]:
                label = f"{unit}:{label}"
            found.append((Change(label, kind, name, unit), rec))

    if ACTION_CHANGES_KEY in match.vars:
        add("match", "", "match", match.vars[ACTION_CHANGES_KEY])
    seen = set()
    for e in units:
        mp = match.maps.get(e.map)
        if mp is not None and ("map", mp.name) not in seen:
            seen.add(("map", mp.name))
            if ACTION_CHANGES_KEY in mp.vars:
                add("map", mp.name, f"map:{mp.name}",
                    mp.vars[ACTION_CHANGES_KEY])
        if e.team is not None and ("team", e.team) not in seen:
            seen.add(("team", e.team))
            data = match.team_data.get(e.team)
            if isinstance(data, dict) and ACTION_CHANGES_KEY in data:
                add("team", str(e.team), f"team:{e.team}",
                    data[ACTION_CHANGES_KEY])
        for g, data in match._groups_holding(e.id, ACTION_CHANGES_KEY):
            if ("group", g) not in seen:
                seen.add(("group", g))
                add("group", g, f"group:{g}", data[ACTION_CHANGES_KEY])
    for e in reversed(units):
        for sname, inst in e.status.items():
            if not isinstance(inst, dict) or status_suppressed(inst) \
                    or not match.status_holds_key(inst, sname,
                                                  ACTION_CHANGES_KEY):
                continue
            # A level entry's records (#259) under the instance's own; one
            # of the same name is the instance's.
            own = inst.get(ACTION_CHANGES_KEY)
            base = match.status_def_view(
                sname, match.status_level(inst)).get(ACTION_CHANGES_KEY)
            if isinstance(own, dict) and isinstance(base, dict):
                own = {**base, **own}
            add("status", sname, f"status:{sname}",
                base if own is None else own, e.id)
        bundles: List[Tuple[str, Any]] = []
        if ACTION_CHANGES_KEY in e.vars:
            bundles.append((ACTION_CHANGES_KEY, e.vars[ACTION_CHANGES_KEY]))
        for root in match.scan_roots(e, "action_change_sources"):
            node = _dig_path(e.vars, root)
            if node is not _MISSING:
                _walk(node, root, bundles)
        for base, bundle in bundles:
            add("var", base, base, bundle, e.id)
    out = []
    for c, rec in found:
        c.rec = rec
        c.priority = _priority(rec) or 0
        for key in ("add_tags", "remove_tags"):
            raw = rec.get(key)
            if isinstance(raw, (str, list)):
                setattr(c, key, normalize_tags(raw))
        out.append(c)
    return sorted(out, key=lambda c: c.priority)


# ----------------------------------------------------------------------
# Working out
# ----------------------------------------------------------------------

def _put(node: Dict[str, Any], leaf: Leaf, own: bool) -> None:
    """Apply one leaf to `node` in place; VTTError, nothing changed, when
    the value there can't take it."""
    word, segs, v = leaf
    cur = node
    for s in segs[:-1]:
        nxt = cur.get(s)
        if not isinstance(nxt, dict):
            if nxt is not None and word != "set":
                raise VTTError(f"`{leaf.path}` goes through a value that "
                               f"isn't a dict")
            if word == "mul" or (word == "set" and v is None):
                return
            nxt = cur[s] = {}
        cur = nxt
    k = segs[-1]
    base = cur.get(k)
    if word == "set":
        if v is None:
            cur.pop(k, None)
        else:
            cur[k] = copy.deepcopy(v)
        return
    if own and word in _NUMBER_WORDS and segs == ("cooldown",) \
            and isinstance(base, str) and base.strip():
        # A cooldown written as an expression: the change works on what it
        # will give.
        end = "\n" if "#" in base else ""
        cur[k] = f"({base}{end}) {'*' if word == 'mul' else '+'} {v!r}"
        return
    try:
        got = _apply_change(_MISSING if base is None else base,
                            [(f"__{word}", v)], leaf.path)
    except VTTError as ex:
        raise VTTError(str(ex).replace(f"`__{word}`", f"`{word}`").rstrip("."))
    if got is not _MISSING:
        cur[k] = got


def apply_leaves(node: Dict[str, Any], leaves: Any, own: bool = False,
                 problems: Optional[List[str]] = None) -> Dict[str, Any]:
    """`node` with the leaves applied in place, those that don't fit named
    in `problems` and left out."""
    part = "" if own else "source "
    for leaf in leaves:
        try:
            _put(node, leaf, own)
        except VTTError as ex:
            if problems is not None:
                problems.append(f"{part}{leaf.word}: {ex}")
    return node


def under(leaves: Any, path: str) -> Tuple[Leaf, ...]:
    """The leaves below `path`, as seen from there."""
    segs = tuple(path.split("."))
    return tuple(x._replace(segs=x.segs[len(segs):]) for x in leaves
                 if len(x.segs) > len(segs) and x.segs[:len(segs)] == segs)


def read(leaves: Any, key: str, stored: Any, own: bool = False
         ) -> Tuple[bool, Any]:
    """(whether an effect touches the dotted `key`, its changed value or
    _MISSING). `stored(top)` gives the stored value of a top-level key, or
    _MISSING."""
    top = key.split(".", 1)[0]
    mine = [x for x in leaves if x.segs[0] == top]
    if not mine:
        return False, _MISSING
    box: Dict[str, Any] = {}
    v = stored(top)
    if v is not _MISSING:
        box[top] = copy.deepcopy(v)
    return True, _dig_path(apply_leaves(box, mine, own), key)


# The names a formula reads of the action itself: without one its value is
# the same for every action of a lookup.
_ACTION_NAMES = re.compile(
    r"\b(source|source_zone|this_action|args|action_name|action_tags|"
    r"action_path)\b")


@contextlib.contextmanager
def _own_dice(match: "Match", key: str) -> Iterator[None]:
    """A formula's dice drawn from a sequence of its own, fixed by the
    match's seed, its place in the sequence and `key`. An action is looked
    up several times a command and by reads too: a `chance(50)` answers the
    same each time, and the match's own sequence stays where it was."""
    from logic import CountingRandom
    live = match.formula_rng()
    pos, seed = match.rng_position(), match._tie_salt()
    match._rng = CountingRandom(f"{seed}|{pos}|{key}")
    try:
        yield
    finally:
        match._rng, match.rng_pos = live, pos


def _evaluated(leaves: List[Leaf], ev: Any, change: Change,
               problems: List[str], source: bool) -> List[Leaf]:
    """The leaves with the expressions of mul / add worked out; what can't
    be used is named in `problems` and left out."""
    out = []
    part = "source " if source else ""
    for leaf in leaves:
        bad = _leaf_problem(leaf, source)
        if bad is None and leaf.word in _NUMBER_WORDS \
                and isinstance(leaf.value, str):
            try:
                n = ev(leaf.value, change)
            except Exception as ex:      # noqa: BLE001 - named, left out
                bad = f"{part}{leaf.word} `{leaf.path}`: {ex}"
            else:
                if isinstance(n, bool) or not isinstance(n, (int, float)):
                    bad = (f"{part}{leaf.word} `{leaf.path}`: its formula "
                           f"gave {n!r}, not a number")
                leaf = leaf._replace(value=n)
        if bad is not None:
            problems.append(bad)
            continue
        out.append(leaf)
    return out


def changed(match: "Match", act: "Action", changes: List[Change],
            actor_id: str, extra: Optional[Dict[str, Any]] = None,
            seen: Optional[Dict[Tuple[str, str], Any]] = None
            ) -> "Action":
    """`act` as the changes that reach it make it: a new Action (`act`
    itself when none does), whose `changes` say what each did. `seen`
    keeps, for the lookup's other actions, what the formulas that read
    nothing of the action gave."""
    from action import (Action, ActionValidationError, expression_bindings,
                        expression_extras)
    from formula import (EvalCtx, FormulaEngine, READ_ONLY_EVAL,
                         normalize_body_source)
    hits: List[Applied] = []

    def run(src: str, holder: str, key: str) -> Any:
        extras = expression_extras(act, actor_id, extra)
        extras["record_holder"] = holder or None
        with _own_dice(match, key):
            return FormulaEngine(match).eval_expression(
                normalize_body_source(src),
                EvalCtx(this=match.current_entity_id(), target=actor_id,
                        extras=extras),
                attr_bindings=expression_bindings(act, actor_id, match))

    def ev(src: str, c: Change) -> Any:
        if seen is None or _ACTION_NAMES.search(src):
            return run(src, c.unit, f"{c.label}|{src}|{act.full_path}")
        got = seen.get((c.label, src))
        if got is None:
            try:
                got = (True, run(src, c.unit, f"{c.label}|{src}"))
            except Exception as ex:      # noqa: BLE001 - raised below
                got = (False, ex)
            seen[(c.label, src)] = got
        if not got[0]:
            raise got[1]
        return got[1]

    # The formulas read the match as it is, whoever asks for the action.
    tokens = [(_WORKING, _WORKING.set(True)),
              (VAR_READER, VAR_READER.set(None)),
              (READ_ONLY_EVAL, READ_ONLY_EVAL.set(
                  READ_ONLY_EVAL.get() or "an action change"))]
    try:
        for c in changes:
            hit = Applied(c)
            try:
                if not tag_filter_empty(c.rec.get("filter")) \
                        and not tag_filter_matches(act.tags,
                                                   c.rec["filter"]):
                    continue
            except VTTError as ex:
                hit.problems.append(
                    f"its filter doesn't parse: {str(ex).rstrip('.')}")
                hit.left_out = True
                hits.append(hit)
                continue
            cond = c.rec.get("condition")
            if isinstance(cond, str) and cond.strip():
                try:
                    if not ev(cond, c):
                        continue
                except Exception as ex:   # noqa: BLE001 - named, left out
                    hit.problems.append(f"its condition failed: {ex}")
                    hit.left_out = True
                    hits.append(hit)
                    continue
            hit.own = _evaluated(record_leaves(c.rec), ev, c,
                                 hit.problems, False)
            hit.source = _evaluated(record_leaves(c.rec, True), ev, c,
                                    hit.problems, True)
            hits.append(hit)
    finally:
        for var, token in reversed(tokens):
            var.reset(token)
    if not hits:
        return act
    out = act
    if any(h.own for h in hits):
        raw = copy.deepcopy(act.raw)
        for h in hits:
            before = copy.deepcopy(raw)
            apply_leaves(raw, h.own, True, h.problems)
            try:
                _build(Action, act, raw)
            except ActionValidationError as ex:
                h.problems.append(str(ex))
                raw, h.own = before, []
        out = _build(Action, act, raw)
        n = raw.get("cooldown")
        if isinstance(n, (int, float)) and not isinstance(n, bool) and n < 0:
            floor = Leaf("set", ("cooldown",), 0)
            out = _build(Action, act, apply_leaves(raw, [floor], True))
            last = [h for h in hits
                    if any(x.segs[0] == "cooldown" for x in h.own)][-1:]
            for h in last:
                h.own = h.own + [floor]
    if out is act:
        out = copy.copy(act)
        out.tags, out.tag_sources = list(act.tags), dict(act.tag_sources)
    out.holder = act.holder
    for h in hits:
        if h.left_out:
            continue
        for t in h.change.remove_tags:
            if t in out.tag_sources:
                out.tags.remove(t)
                del out.tag_sources[t]
                h.tags_removed.append(t)
        for t in h.change.add_tags:
            if t not in out.tag_sources:
                out.tags.append(t)
                out.tag_sources[t] = h.change.label
                h.tags_added.append(t)
    out.changes = hits
    out.own_changes = tuple(x for h in hits for x in h.own)
    out.source_changes = tuple(x for h in hits for x in h.source)
    return out


def _build(cls: Any, act: "Action", raw: Dict[str, Any]) -> "Action":
    from action import add_cooldown_tags
    new = cls.from_dict(act.name, raw, container_path=act.container_path,
                        full_path=act.full_path, inherited=act.inherited,
                        inherited_problems=act.inherited_problems)
    add_cooldown_tags(new, act.cooldown_tags)
    return new


def working() -> bool:
    """Whether a change's own formula is running."""
    return _WORKING.get()
