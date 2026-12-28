"""Reactions (#36): the exchange an action opens when units may react to it.

The design is docs/damage_reactions_design.md. A typed `!action` whose
action someone can react to runs in stages, each its own command:

1. `begin` (the `!action` command): the action's `prepare` runs (checks
   first, as for any action), the units it affects are read (`affects`,
   default its unit targets), each gets its own copy of `prepare`'s locals
   (`incoming`), and the BEFORE window opens for every unit holding a
   reaction that is available now. Auto-mode units pick at once. When no
   unit is left to answer, the action resolves in the same command.
2. `!react <unit> <reaction> ...` / `!react <unit> pass` / `!react skip`:
   picks, passes and the host's skip; the command that closes the window
   resolves it.
3. Resolution: the picked before halves run in one order, then the action
   is read again (affects, targets, redirects), then the action's cost and
   body run (unless a reaction cancelled it), then the AFTER window opens
   for the after-only reactions of the units the action reached and the
   bystanders, and once it closes every after half runs in one order.

Exchanges live on `Match.reaction_stack` (JSON, saved, undo state); the
top one's window is open. An action a formula starts inside a resolving
step (a body, a cost, a reaction's half) whose units may react opens an
automatic react point: the step rolls back, the window of the action it
started opens on top of the stack, and once that window closes the step
runs again from its start, the action resolving at that point with the
picks made (`_run_step`, `_point_use`). An action a formula starts outside
any action (a passive, a watcher) opens its window at once and the formula
carries on (use_action returns None), or waits in `Match.reaction_queue`
while another window is open (`_queue_use`). The wall clock of the open
window is runtime (`Match._reaction_opened`).

Not built yet (design §13): reacting to a reaction's half itself, a
`react_point` the GM places, Discord buttons.
"""
from __future__ import annotations

import contextvars
import dataclasses
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from logic import (DataProxy, name_key, refuse, Refusal, Lines, soft_breaks, COMMAND_USER, APPROVED_BY, VTTError, UnitFlags, jcopy, _own_value,
                   tag_filter_matches, ACTION_IMMUNE_FIELDS,
                   ACTION_FORBID_FIELDS, FORMULA_TEXT_HIDDEN,
                   JOURNAL_AS_STATE, same_value)

# The control keys of an `incoming` copy (design §4): written by reactions,
# never locals of `prepare` / `body`.
CONTROL_KEYS = ("cancel", "avoid", "cancelled", "cancelled_by")
READ_ONLY_KEYS = ("cancelled", "cancelled_by")
# How many reaction uses a match remembers for reactions_used().
REACTION_LOG_MAX = 2000
# reactions_used(since=...) words.
SINCE_WORDS = ("own_turn", "round", "turn", "action", "ever")
MODES = ("ask", "auto", "never")
# What a unit the acting side can't see is offered (reactions_while_hidden,
# per unit `__reactions_while_hidden`): everything, only reactions to
# actions directly affecting it, or nothing.
HIDDEN_MODES = ("all", "affected", "none")


# ----------------------------------------------------------------------
# incoming
# ----------------------------------------------------------------------

class IncomingDict(dict):
    """A dict read from `incoming` (a copy): its keys read as attributes
    too, so `incoming.damage_taken.hp` works beside `get(...)`; a missing
    key reads None. Stored, it becomes a plain dict (_own_value)."""

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        return _attr_view(self.get(name))


def _attr_view(v: Any) -> Any:
    if type(v) is dict:
        return IncomingDict({k: _attr_view(x) for k, x in v.items()})
    return v


class IncomingProxy(DataProxy):
    """`incoming` / `incoming_of(eid)`: one unit's copy of the incoming
    action's locals in exchange `seq`, read through the match each time (a
    reaction half that fails rolls the match back, exchange included). A
    proxy made for a reacting unit (`uid`) finds that unit's copy on every
    read, so a bystander that redirects the action onto itself reads the
    copy it took over. A key nobody set reads None. Writable in before
    halves and the body; read-only in conditions and after halves."""

    __slots__ = ("_m", "_seq", "_key", "_uid", "_writable")

    def __init__(self, match: Any, seq: int, key: str = "",
                 writable: bool = False, uid: Optional[str] = None) -> None:
        object.__setattr__(self, "_m", match)
        object.__setattr__(self, "_seq", seq)
        object.__setattr__(self, "_key", key)
        object.__setattr__(self, "_uid", uid)
        object.__setattr__(self, "_writable", writable)

    def _exchange(self) -> Dict[str, Any]:
        ex = _ex(self._m, self._seq)
        if ex is None:
            raise AttributeError("that action has finished resolving")
        return ex

    def _copy(self) -> Dict[str, Any]:
        ex = self._exchange()
        key = self._key if self._uid is None else copy_key(self._m, ex,
                                                            self._uid)
        return ex.setdefault("incoming", {}).setdefault(key, {})

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        ex = self._exchange()
        if name == "cancelled":
            return bool(ex.get("cancelled"))
        if name == "cancelled_by":
            by = ex.get("cancelled_by")
            return list(by) if isinstance(by, list) else None
        return _attr_view(jcopy(self._copy().get(name)))

    def __setattr__(self, name: str, value: Any) -> None:
        if not self._writable:
            raise AttributeError(
                "`incoming` is read-only here: an after half and a "
                "condition read it, the body has already used it.")
        *way, last = name.split(".")
        if (way or [last])[0] in READ_ONLY_KEYS:
            raise AttributeError(f"`incoming.{name}` is the engine's to "
                                 f"set: read it, don't write it."
                                 + (" A before half cancels the action with "
                                    "`incoming.cancel = true`."
                                    if last == "cancelled" else ""))
        if name.startswith("_"):
            raise AttributeError(f"`incoming.{name}`: a key can't start "
                                 f"with `_`.")
        from action import Coord
        if isinstance(value, Coord):
            value = value.store_value()
        try:
            owned = _own_value(value)
        except VTTError as ex:
            raise AttributeError(f"`incoming.{name}`: {ex}")
        # `incoming.damage_taken.hp = 0` writes inside the dict (it went to
        # a copy and was lost).
        cur = self._copy()
        for seg in way:
            nxt = cur.get(seg)
            if nxt is None:
                nxt = cur[seg] = {}
            if not isinstance(nxt, dict):
                raise AttributeError(f"`incoming.{name}`: `{seg}` isn't a "
                                     f"dict.")
            cur = nxt
        cur[last] = owned

    def whole(self) -> Dict[str, Any]:
        return jcopy(self._copy())

    def proxy_get(self, key: Any, default: Any = None) -> Any:
        """get(incoming, key, default); the engine's own two keys too."""
        if key in ("cancelled", "cancelled_by"):
            v = getattr(self, key)
            return default if v is None else v
        return _attr_view(super().proxy_get(key, default))


def _ex(m: Any, seq: Any) -> Optional[Dict[str, Any]]:
    """Exchange `seq` on the match's reaction stack, or None."""
    for ex in reversed(m.reaction_stack):
        if ex.get("seq") == seq:
            return ex
    return None


def _drop(m: Any, seq: Any) -> None:
    m.reaction_stack[:] = [x for x in m.reaction_stack
                           if x.get("seq") != seq]


def _storable_locals(src: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """`prepare`'s locals as the window can hold them (JSON values), and
    the names it couldn't (a proxy, a function)."""
    from action import Coord
    out: Dict[str, Any] = {}
    dropped: List[str] = []
    for k, v in src.items():
        if not isinstance(k, str) or k.startswith("_"):
            continue
        if isinstance(v, Coord):
            v = v.store_value()
        elif isinstance(v, list) and any(isinstance(c, Coord) for c in v):
            v = [c.store_value() if isinstance(c, Coord) else c for c in v]
        try:
            out[k] = _own_value(v)
        except Exception:      # noqa: BLE001 - named in the reply
            dropped.append(k)
    return out, dropped


def _plain(copy: Dict[str, Any]) -> Dict[str, Any]:
    """A copy without its control keys: the locals a body starts with."""
    return {k: jcopy(v) for k, v in copy.items() if k not in CONTROL_KEYS}


# ----------------------------------------------------------------------
# Targets
# ----------------------------------------------------------------------

def target_to_json(target_type: str, value: Any) -> Any:
    from action import Coord

    def one(v: Any) -> Any:
        if isinstance(v, Coord):
            return [v.x, v.y, v.map, bool(v.named)]
        if isinstance(v, str):
            return str(v)      # a zone target (#311) as its name
        return v
    if isinstance(value, list):
        return [one(v) for v in value]
    return one(value)


def target_from_json(target_type: str, value: Any) -> Any:
    from action import Coord

    def one(v: Any) -> Any:
        if target_type.startswith("location") and isinstance(v, list) \
                and len(v) == 4:
            return Coord(v[0], v[1], v[2], named=bool(v[3]))
        return v
    if target_type.endswith("_list") and isinstance(value, list):
        return [one(v) for v in value]
    return one(value)


def unit_targets(target_type: str, value: Any) -> List[str]:
    if target_type == "entity" and isinstance(value, str):
        return [value]
    if target_type == "entity_list" and isinstance(value, list):
        return [v for v in value if isinstance(v, str)]
    return []


# ----------------------------------------------------------------------
# Who holds reactions
# ----------------------------------------------------------------------

def _mode(m: Any, e: Any) -> str:
    own = e.vars.get("__reaction_mode")
    if isinstance(own, str) and own.strip().lower() in MODES:
        return own.strip().lower()
    rule = str(m.rules.get("reaction_mode", "ask")).lower()
    return rule if rule in MODES else "ask"


def hidden_mode(m: Any, e: Any) -> str:
    """What unit `e` is offered while the acting side can't see it."""
    own = e.vars.get("__reactions_while_hidden")
    if isinstance(own, str) and own.strip().lower() in HIDDEN_MODES:
        return own.strip().lower()
    rule = str(m.rules.get("reactions_while_hidden", "all")).lower()
    return rule if rule in HIDDEN_MODES else "all"


def _window_limit(m: Any, e: Any) -> int:
    own = e.vars.get("__reactions_per_window")
    if isinstance(own, int) and not isinstance(own, bool) \
            and (own >= 1 or own == -1):
        return own
    try:
        return int(m.rules.get("reactions_per_window", 1))
    except (TypeError, ValueError):
        return 1


def _status_reaction_holders(m: Any) -> Set[str]:
    """Units holding a status that grants a reaction (#412): one whose
    definition or a level entry has an action with a `before` / `after`
    half, or whose instance holds its own `actions`. Read live: few
    definitions, and nothing when none grants one."""
    def _reacts(acts: Any) -> bool:
        return isinstance(acts, dict) and any(
            isinstance(a, dict) and ("before" in a or "after" in a)
            for a in acts.values())
    defs = set()
    for n, d in m.status_definitions.items():
        if not isinstance(d, dict):
            continue
        if _reacts(d.get("actions")) or any(
                isinstance(v, dict) and _reacts(v.get("actions"))
                for v in (d.get("levels") or {}).values()):
            defs.add(n)
    out: Set[str] = set()
    for eid, e in m.entities.items():
        for sn, inst in e.status.items():
            if sn in defs or (isinstance(inst, dict)
                              and _reacts(inst.get("actions"))):
                out.add(eid)
                break
    return out


def _candidates(m: Any) -> List[str]:
    """Living units that may hold a reaction: those whose vars hold one,
    those a status grants one (#412), and the riders of a unit holding
    one (a seat's reactions)."""
    holders = set(m._uflags.holders_of(m, UnitFlags.REACTIONS)) \
        | _status_reaction_holders(m)
    out: List[str] = []
    for eid in holders:
        e = m.entities.get(eid)
        if e is None:
            continue
        out.append(eid)
    if holders:
        for e in m.entities.values():
            if e.is_mounted and e.mounted_on in holders \
                    and e.id not in out:
                out.append(e.id)
    alive = [eid for eid in out if m.entities[eid].is_alive]
    order = {eid: i for i, eid in enumerate(m.turn_order)}
    return sorted(alive, key=lambda eid: (order.get(eid, len(order)),
                                          name_key(eid)))


def unit_reactions(m: Any, e: Any) -> List[Tuple[Any, Optional[str]]]:
    """(Action, vehicle id or None) of every reaction `e` holds: its own
    (a vehicle's seats excepted: they are its riders') and its seat's."""
    from action import discover_actions, discover_mount_actions
    out: List[Tuple[Any, Optional[str]]] = []
    for acts in discover_actions(e, m.rules).values():
        for a in acts:
            if a.reaction is not None and not (
                    a.container_path == "slots"
                    or a.container_path.startswith("slots.")):
                out.append((a, None))
    if e.is_mounted:
        for acts in discover_mount_actions(e, m, m.rules).values():
            for a in acts:
                if a.reaction is not None:
                    out.append((a, e.mounted_on))
    return out


def mount_routing(m: Any, rider_id: str, action: Any,
                  vehicle_id: Optional[str]) -> Tuple[str, Optional[Dict[str, Any]], Any]:
    """(acting unit, extra ctx, action) for a unit using `action`, through
    its seat when `vehicle_id` is set, as `!action` routes a rider's seat
    action (mount_action_actor)."""
    if not vehicle_id:
        return rider_id, None, action
    veh = m.entities.get(vehicle_id)
    mode = (veh.vars.get("mount_action_actor") if veh is not None else None) \
        or m.rules.get("mount_action_actor", "rider")
    rider = m.entities.get(rider_id)
    extra = {"vehicle": vehicle_id, "rider": rider_id,
             "slot": rider.mount_slot if rider is not None else None}
    if str(mode) == "vehicle":
        return vehicle_id, extra, action
    return rider_id, extra, dataclasses.replace(action, container_path="")


def _ancestors(m: Any, eid: str) -> List[str]:
    out: List[str] = []
    e = m.entities.get(eid)
    seen = set()
    while e is not None and e.part_of and e.part_of not in seen:
        seen.add(e.part_of)
        out.append(e.part_of)
        e = m.entities.get(e.part_of)
    return out


def copy_key(m: Any, ex: Dict[str, Any], uid: str,
             bystander: bool = True) -> str:
    """Whose `incoming` copy unit `uid` reads: its own, else the copy of a
    body part of it the action affects (reactions_cover_parts), else (a
    bystander) the copy of the action's one affected unit when it affects
    exactly one (user call: a bystander halving a single-target attack
    reaches the body), else the action's shared copy. `bystander=False`
    (a damage step's packet target, #6) skips the last two: ""."""
    copies = ex.get("incoming") or {}
    if uid in copies:
        return uid
    if m.rules.get("reactions_cover_parts", True):
        for key in copies:
            if key and uid in _ancestors(m, key):
                return key
    if not bystander:
        return ""
    affected = [a for a in ex.get("affected") or [] if a in copies]
    if len(affected) == 1:
        return affected[0]
    return ""


def _covered(m: Any, ex: Dict[str, Any], uid: str,
             reached: List[str]) -> bool:
    if uid in reached:
        return True
    if m.rules.get("reactions_cover_parts", True):
        return any(uid in _ancestors(m, a) for a in reached)
    return False


def _reached(ex: Dict[str, Any]) -> List[str]:
    """Every unit the action affected at some point (the after window)."""
    out: List[str] = []
    for key in ("affected", "first_affected", "dropped"):
        for u in ex.get(key) or []:
            if u not in out:
                out.append(u)
    return out


def unit_outcome(ex: Dict[str, Any], uid: str, m: Any) -> str:
    """`resolved` or `cancelled`: how the action ended for unit `uid` (a
    unit that left it, or a part of one, sees it as cancelled)."""
    if ex.get("outcome") != "resolved":
        return "cancelled"
    dropped = ex.get("dropped") or []
    if uid in dropped or any(uid in _ancestors(m, d) for d in dropped):
        return "cancelled"
    return "resolved"


def _eval_ctx(m: Any, ex: Dict[str, Any], uid: str, writable: bool,
              extra: Optional[Dict[str, Any]] = None):
    from formula import EvalCtx
    ttype = ex["target_type"]
    extras = {
        "actor": ex["eff_actor"],
        "target": target_from_json(ttype, jcopy(ex.get("target"))),
        "affected": list(ex.get("affected") or []),
        "incoming": IncomingProxy(m, ex["seq"], writable=writable, uid=uid),
        "action_name": ex["name"],
        "action_path": ex.get("path"),
        "action_tags": list(ex.get("tags") or []),
        "args": dict(ex.get("args") or {}),
    }
    if extra:
        extras.update(extra)
    return EvalCtx(this=m.current_entity_id(), target=uid, extras=extras)


def _condition_bindings(m: Any, ex: Dict[str, Any], uid: str, act: Any,
                        via: Optional[str]) -> Dict[str, Any]:
    """What a reaction's condition and auto_when read by attribute, as its
    halves do (Y7: a condition reading `source.<path>` failed on the
    attribute rule): `source` (its container; an expression can't assign)
    and the incoming action's `args` and `target` (a cell's `.x`)."""
    from action import (ArgsProxy, make_source, ActionDataProxy,
                        zone_of_action, zone_targets)
    eff, _extra, ract = mount_routing(m, uid, act, via)
    e = m.entities.get(eff)
    if e is None:
        return {}
    return {"args": ArgsProxy(dict(ex.get("args") or {})),
            "target": zone_targets(ex["target_type"], target_from_json(
                ex["target_type"], jcopy(ex.get("target"))), m),
            "source": make_source(e, ract.container_path),
            "source_zone": zone_of_action(act),
            "this_action": ActionDataProxy(m, act)}


_CONDITIONED_TARGETS = ("entity", "entity_list", "location", "location_list",
                        "zone", "zone_list")


def reaction_target_check(m: Any, ex: Dict[str, Any], uid: str, act: Any,
                          via: Optional[str], target: Any,
                          args: Optional[Dict[str, Any]] = None
                          ) -> Tuple[Any, List[Tuple[Any, str]]]:
    """A reaction's target_condition (user call, after pass 78): judged
    when `!react` picks it, so a refused pick records nothing and the
    window stays open, and again when its half runs. Bound as its halves
    bind: self = the reacting unit (its vehicle for a seat action, as
    mount_routing decides), `reaction_target` the target picked (one
    unit, or a location's cell), `reaction_args`, the incoming action's
    `actor` / `target` / `args` / `action_name` / `action_tags` /
    `affected`, `incoming` (the reacting unit's copy, read-only) and
    `source`. Returns (the target kept, [(refused target, error)]): a
    single target is kept or refused; a list keeps those that pass."""
    from action import ArgsProxy, zone_targets
    from formula import FormulaEngine
    if not act.target_condition or act.target_type not in \
            _CONDITIONED_TARGETS:
        return target, []
    eff, mextra, _ract = mount_routing(m, uid, act, via)
    base = _condition_bindings(m, ex, uid, act, via)
    base["reaction_args"] = ArgsProxy(dict(args or {}))

    def ok(tid: Any) -> Tuple[bool, str]:
        binds = dict(base)
        binds["reaction_target"] = zone_targets(
            "zone", tid, m) if act.target_type in ("zone", "zone_list") \
            else tid
        ctx = _eval_ctx(m, ex, uid, False, extra=mextra or None)
        ctx.target = eff
        try:
            return bool(FormulaEngine(m).eval_expression(
                act.target_condition, ctx, attr_bindings=binds)), ""
        except Exception as err:      # noqa: BLE001 - a refusal, not raised
            return False, _formula_error(err)
    if isinstance(target, list):
        kept, refused = [], []
        for tid in target:
            good, err = ok(tid)
            if good:
                kept.append(tid)
            else:
                refused.append((tid, err))
        return kept, refused
    good, err = ok(target)
    return (target, []) if good else (None, [(target, err)])


def source_refusal(m: Any, uid: str, act: Any, via: Optional[str],
                   target: Any) -> str:
    """Why taunt or fear (#497) turns down reaction `act` of `uid` on its
    own `target` (the unit the reaction runs as, as mount_routing decides),
    "" when it doesn't: a list is refused whole, as target_condition
    refuses it at the pick."""
    from action import target_source_check
    eff, mextra, ract = mount_routing(m, uid, act, via)
    _now, dropped, lines = target_source_check(ract, eff, target, m,
                                               mextra or None)
    lines = lines or [ln for _t, ln in dropped]
    return "\n".join(lines)


def _target_text(tid: Any) -> str:
    return f"({tid.x},{tid.y})" if hasattr(tid, "x") else f"`{tid}`"


def _refused_text(act: Any, refused: List[Tuple[Any, str]],
                  m: Any = None, uid: Optional[str] = None) -> str:
    """Why each refused target fails the reaction's target_condition: its
    `target_condition_message` filled with the reacting unit's values (#10),
    else the engine's wording."""
    if m is not None and uid is not None:
        from action import target_condition_text
        return "; ".join(target_condition_text(act, uid, m, t, e, failed=e,
                                               shown=_target_text(t))
                         for t, e in refused)
    return "; ".join(f"{_target_text(t)} doesn't meet `{act.name}`'s "
                     f"target condition" + (f" ({e})" if e else "")
                     for t, e in refused)


def _formula_error(ex: BaseException) -> str:
    if FORMULA_TEXT_HIDDEN.get():
        return "its formula failed"
    return f"its formula failed: {ex}"


def _reaction_open(m: Any, ex: Dict[str, Any], uid: str, act: Any,
                   phase: str, notes: List[str],
                   via: Optional[str] = None) -> bool:
    """Whether unit `uid` may pick reaction `act` in the `phase` window now
    (design §2, §3 step 2)."""
    from formula import FormulaEngine
    spec = act.reaction
    if spec is None or spec.disabled or spec.reacts_to_error:
        return False
    if phase == "before":
        if not spec.before:
            return False
    else:
        if spec.before or not spec.after:
            return False
        want = spec.after_on
        if want != "any" and want != unit_outcome(ex, uid, m):
            return False
    if spec.reacts_to is not None:
        try:
            if not tag_filter_matches(ex.get("tags") or [], spec.reacts_to):
                return False
        except VTTError:
            return False
    if uid in (ex["actor"], ex["eff_actor"]) and not spec.self_trigger:
        return False
    reached = (list(ex.get("affected") or []) if phase == "before"
               else _reached(ex))
    if spec.reacts_on == "target":
        if not _covered(m, ex, uid, reached):
            return False
    elif _hidden_bystander(m, ex, uid, reached):
        return False
    if spec.reacts_on == "target" and hidden_mode(
            m, m.entities[uid]) == "none" and _unseen_by_side(m, ex, uid):
        return False
    if m.action_restrictions(ACTION_FORBID_FIELDS,
                             m.action_forbid_units(uid, via,
                                                   uid if via else None),
                             act.name, act.tags, uid):
        return False
    # A reaction whose actor tag filters (#356) turn the unit down: the
    # unit the seat's reaction runs as (L75: under mount_action_actor
    # `vehicle` the offer read the rider's tags, the pick the vehicle's).
    from action import actor_tag_lines
    if actor_tag_lines(act, mount_routing(m, uid, act, via)[0], m):
        return False
    # A reaction on cooldown (#22) isn't offered.
    from action import cooldown_left
    if cooldown_left(m, act):
        return False
    if spec.condition:
        try:
            ok = FormulaEngine(m).eval_expression(
                spec.condition, _eval_ctx(m, ex, uid, False),
                attr_bindings=_condition_bindings(m, ex, uid, act, via))
        except Exception as err:      # noqa: BLE001 - a note, not raised
            notes.append(m.unit_tag(uid) + f"⚠️ `{uid}`'s reaction "
                         f"`{act.name}` isn't offered: its condition "
                         f"failed ({_formula_error(err)}).")
            return False
        if uid not in m.entities:
            return False
        return bool(ok)
    return True


def _reopen(m: Any, ex: Dict[str, Any], seq: int, uid: str, act: Any,
            phase: str, notes: List[str], via: Optional[str]) -> bool:
    """_reaction_open as the action resolves: reactions_picked counts the
    picks that ran before this one (W25)."""
    token = PICKS_RESOLVING.set(seq)
    try:
        return _reaction_open(m, ex, uid, act, phase, notes, via)
    finally:
        PICKS_RESOLVING.reset(token)


def _unseen_by_side(m: Any, ex: Dict[str, Any], uid: str) -> bool:
    """Whether the acting unit's side (its body team) can't see `uid`
    now; a teamless or departed actor sees everything."""
    actor = m.entities.get(ex.get("actor") or "")
    if actor is None or ex.get("actor_gone"):
        return False
    side = m.body_team(actor)
    return side is not None and not m.entity_visible_to(uid, side)


def _hidden_bystander(m: Any, ex: Dict[str, Any], uid: str,
                      reached: List[str]) -> bool:
    """Whether a bystander reaction (`reacts_on: any`) of `uid` stays
    unoffered: `uid` keeps out of sight of the acting side
    (reactions_while_hidden `affected` / `none`) and the action doesn't
    directly affect it (under `none`, whatever it affects)."""
    e = m.entities.get(uid)
    if e is None:
        return False
    hm = hidden_mode(m, e)
    if hm == "all" or not _unseen_by_side(m, ex, uid):
        return False
    return hm == "none" or not _covered(m, ex, uid, reached)


def available(m: Any, ex: Dict[str, Any], uid: str, phase: str,
              notes: Optional[List[str]] = None,
              ) -> List[Tuple[Any, Optional[str]]]:
    """The reactions unit `uid` may pick now in the `phase` window, minus
    those it has picked already."""
    e = m.entities.get(uid)
    if e is None or not e.is_alive:
        return []
    picked = {(p["path"], p.get("via")) for p in ex.get("picks") or []
              if p["unit"] == uid and p.get("phase") == phase}
    notes = notes if notes is not None else []
    stored = ((ex.get("units") or {}).get(uid) or {}).get("options")
    if ex.get("point") and stored is not None:
        # A react point's window: the board is back where the paused step
        # began, so the options it opened with stand; conditions are read
        # again when the action resolves at that point.
        out = []
        for path, via in stored:
            a = _find_action(m, uid, path, via)
            if a is not None and (a.full_path, via) not in picked:
                out.append((a, via))
        return out
    return [(a, via) for a, via in unit_reactions(m, e)
            if (a.full_path, via) not in picked
            and _reaction_open(m, ex, uid, a, phase, notes, via)]


def effective_priority(m: Any, act: Any, half: str,
                       continuation: bool = False) -> float:
    spec = act.reaction
    if half == "before":
        p = spec.before_priority if spec.before_priority is not None \
            else spec.priority
        if spec.cancels:
            p += int(m.rules.get("reaction_cancel_priority", 1000))
    else:
        p = spec.after_priority if spec.after_priority is not None \
            else spec.priority
        if continuation:
            p += int(m.rules.get("reaction_continuation_priority", 500))
    return p


# ----------------------------------------------------------------------
# Windows
# ----------------------------------------------------------------------

def _name(m: Any, eid: str) -> str:
    """A unit's name as each channel's view sees it (a say() name marker);
    the id in backticks for a unit gone without a corpse."""
    shown = m.say_name(eid)
    return f"`{eid}`" if shown == eid else shown


def _pick(m: Any, ex: Dict[str, Any], uid: str, act: Any,
          via: Optional[str], phase: str, target: Any = None,
          args: Optional[Dict[str, Any]] = None,
          answers: Optional[List[Any]] = None, auto: bool = False) -> None:
    n = int(ex.get("pick_seq", 0)) + 1
    ex["pick_seq"] = n
    ex.setdefault("picks", []).append({
        "n": n, "unit": uid, "path": act.full_path, "name": act.name,
        "via": via, "phase": phase,
        "target": target_to_json(act.target_type, target),
        "target_type": act.target_type,
        "args": dict(args or {}), "answers": list(answers or []),
        "auto": auto, "tags": list(act.tags),
    })
    st = ex.setdefault("units", {}).setdefault(uid, {"done": False,
                                                       "picked": 0})
    st["picked"] = int(st.get("picked", 0)) + 1


def _auto_picks(m: Any, ex: Dict[str, Any], uid: str, phase: str,
                options: List[Tuple[Any, Optional[str]]],
                notes: List[str]) -> List[str]:
    """Auto mode: each available reaction whose auto_when holds (or that
    has none), highest priority first, up to the per-window limit. A
    reaction taking one unit as its own target gets the incoming action's
    actor (user call); one taking any other target isn't picked."""
    from formula import FormulaEngine
    e = m.entities[uid]
    limit = _window_limit(m, e)
    ranked = sorted(enumerate(options), key=lambda io: (
        -effective_priority(m, io[1][0], phase if phase == "before"
                            else "after"), io[0]))
    names: List[str] = []
    for _i, (act, via) in ranked:
        if limit != -1 and len(names) >= limit:
            break
        own_target = None
        if act.target_type == "entity":
            own_target = ex["eff_actor"]
            if own_target not in m.entities:
                continue
        elif act.target_type != "none":
            continue
        spec = act.reaction
        if spec.auto_when:
            try:
                ok = FormulaEngine(m).eval_expression(
                    spec.auto_when, _eval_ctx(m, ex, uid, False),
                    attr_bindings=_condition_bindings(m, ex, uid, act, via))
            except Exception as err:      # noqa: BLE001
                notes.append(m.unit_tag(uid) + f"⚠️ `{uid}`'s reaction "
                             f"`{act.name}`: its auto_when failed "
                             f"({_formula_error(err)}); not picked.")
                continue
            if not ok:
                continue
        if reaction_target_check(m, ex, uid, act, via, own_target)[1]:
            continue
        if source_refusal(m, uid, act, via, own_target):
            continue
        if names and not _reaction_open(m, ex, uid, act, phase, notes, via):
            # Its condition counts the picks made (reactions_picked).
            continue
        _pick(m, ex, uid, act, via, phase, target=own_target, auto=True)
        names.append(act.name)
    return names


def open_window(m: Any, ex: Dict[str, Any], phase: str,
                notes: List[str]) -> List[str]:
    """Fill the `phase` window's units (fixed from now on), make the auto
    picks, and return the lines of each unit still to answer."""
    ex["phase"] = phase
    ex["units"] = {}
    ex["unit_order"] = []
    lines: List[str] = []
    for uid in _candidates(m):
        e = m.entities[uid]
        mode = _mode(m, e)
        if mode == "never":
            continue
        opts = available(m, ex, uid, phase, notes)
        if not opts:
            continue
        ex["units"][uid] = {"done": False, "picked": 0,
                            "options": [[a.full_path, v] for a, v in opts]}
        ex["unit_order"].append(uid)
        if mode == "auto":
            names = _auto_picks(m, ex, uid, phase, opts, notes)
            ex["units"][uid]["done"] = True
            lines.append(m.unit_tag(uid) + (
                f"🤖 {_name(m, uid)} reacts with "
                + ", ".join(f"`{n}`" for n in names) + "."
                if names else f"🤖 {_name(m, uid)} doesn't react."))
            continue
        lines.append(_option_line(m, ex, uid, opts))
    return lines


def _pick_word(act: Any, via: Optional[str],
               opts: List[Tuple[Any, Optional[str]]]) -> str:
    """What `!react` names one of a unit's options by: its name, or its path
    when another option has the same name."""
    if sum(a.name == act.name for a, _v in opts) < 2:
        return act.name
    from action import action_menu_path
    return action_menu_path(act, via, opts)


def _option_line(m: Any, ex: Dict[str, Any], uid: str,
                 opts: List[Tuple[Any, Optional[str]]]) -> str:
    def cmd(act: Any, via: Optional[str]) -> str:
        tail = {"none": "", "entity": " <unit>", "entity_list":
                " <unit ...>", "location": " <x> <y>", "location_list":
                " <x> <y> ...", "corpse": " <corpse>", "corpse_list":
                " <corpse ...>", "zone": " <zone>", "zone_list":
                " <zone ...>"}.get(act.target_type, "")
        if act.direction_target:
            tail = " <x> <y>|<direction> [n]"
        return f"`!react {uid} {_pick_word(act, via, opts)}{tail}`"
    names = ", ".join(cmd(a, v) for a, v in opts)
    return (m.unit_tag(uid) + f"- {_name(m, uid)} can react: {names} — or "
            f"`!react {uid} pass`.")


def waiting(ex: Dict[str, Any]) -> List[str]:
    return [u for u in ex.get("unit_order") or []
            if not (ex.get("units") or {}).get(u, {}).get("done")]


def _refresh_done(m: Any, ex: Dict[str, Any]) -> None:
    """A unit gone, dead, at its limit or with nothing left is done."""
    for uid in waiting(ex):
        e = m.entities.get(uid)
        st = ex["units"][uid]
        if e is None or not e.is_alive:
            st["done"] = True
            continue
        lim = _window_limit(m, e)
        if lim != -1 and int(st.get("picked", 0)) >= lim:
            st["done"] = True
            continue
        if not available(m, ex, uid, ex["phase"]):
            st["done"] = True


def _action_line(m: Any, ex: Dict[str, Any]) -> str:
    targets = unit_targets(ex["target_type"], ex.get("target"))
    on = (" on " + ", ".join(_name(m, t) for t in targets)) if targets else ""
    return f"{_actor_name(m, ex)}'s `{ex['name']}`{on}"


def _actor_name(m: Any, ex: Dict[str, Any]) -> str:
    """The exchange's actor as the reply names it: a unit added under a
    gone actor's id isn't its actor (H2)."""
    return ("a departed unit" if ex.get("actor_gone")
            else _name(m, ex["actor"]))


def window_text(m: Any, ex: Dict[str, Any]) -> List[str]:
    """`!react`: the open window, its picks and who is still to answer."""
    phase = ex.get("phase", "before")
    pt = ex.get("point")
    by = (f" (started by `{pt['by']}`)" if isinstance(pt, dict)
          and pt.get("by") else "")
    lines = [f"⏳ Reactions to {_action_line(m, ex)}{by} ("
             f"{'before' if phase == 'before' else 'after'} it resolves):"]
    if phase == "before":
        lines += _incoming_lines(m, ex)
    for p in ex.get("picks") or []:
        if p.get("phase") != phase:
            continue
        lines.append(m.unit_tag(p["unit"]) + f"- {_name(m, p['unit'])} "
                     f"picked `{p['name']}`.")
    for uid in waiting(ex):
        opts = available(m, ex, uid, phase)
        if opts:
            lines.append(_option_line(m, ex, uid, opts))
    if not waiting(ex):
        lines.append("Nobody is still to answer.")
    lines.append("A host closes the window with `!react skip`.")
    return lines


def _incoming_lines(m: Any, ex: Dict[str, Any]) -> List[str]:
    """W28: per unit the `prepare` forecast damage or healing on, what it
    takes if nobody reacts (reaction_window_incoming_format), from its
    incoming copy as it stands; each line tagged as about that unit."""
    from damage import amounts_text, kind_info
    fmt = str(m.rules.get("reaction_window_incoming_format", "") or "")
    if not fmt.strip():
        return []
    out: List[str] = []
    for uid, copy_ in (ex.get("incoming") or {}).items():
        if not uid or not isinstance(copy_, dict):
            continue
        bits: Dict[str, str] = {}
        for kind in ("damage", "healing"):
            taken = copy_.get(kind_info(kind)["taken"])
            if isinstance(taken, dict) and taken:
                bits[kind] = amounts_text(m, kind, taken)
        if not bits:
            continue
        e = m.entities.get(uid)
        line = m.render_unit_message(
            fmt, uid, _name(m, uid), e.x if e else "", e.y if e else "",
            e.vars if e else {}, extra={
                "damage": bits.get("damage", ""),
                "healing": bits.get("healing", ""),
                "incoming": " and ".join(
                    bits[k] for k in ("damage", "healing") if k in bits)})
        if line.strip():
            out.append(m.unit_tag(uid) + soft_breaks(line))
    return out


# ----------------------------------------------------------------------
# Running the action and the halves
# ----------------------------------------------------------------------

class _Runtime:
    """m._runtime_ctx / _runtime_mgr while something runs (use_action)."""

    def __init__(self, m: Any, ctx: Any, mgr: Any) -> None:
        self.m, self.ctx, self.mgr = m, ctx, mgr

    def __enter__(self):
        self.prev = (getattr(self.m, "_runtime_ctx", None),
                     getattr(self.m, "_runtime_mgr", None))
        self.m._runtime_ctx, self.m._runtime_mgr = self.ctx, self.mgr
        return self

    def __exit__(self, *_a):
        self.m._runtime_ctx, self.m._runtime_mgr = self.prev


def _find_action(m: Any, holder: str, path: str, via: Optional[str] = None):
    """The action at `path` on unit `holder` (through its seat on vehicle
    `via`), or None when it is gone."""
    from action import discover_actions, discover_mount_actions
    e = m.entities.get(holder)
    if e is None:
        return None
    if via:
        if e.mounted_on != via:
            return None
        found = discover_mount_actions(e, m, m.rules)
    else:
        found = discover_actions(e, m.rules)
    for acts in found.values():
        for a in acts:
            if a.full_path == path:
                return a
    return None


def _incoming_action(m: Any, ex: Dict[str, Any]):
    act = _find_action(m, ex["holder_unit"], ex["path"], ex.get("via"))
    if act is None:
        return None
    if ex.get("rider_mode"):
        act = dataclasses.replace(act, container_path="")
    return act


def _bindings(m: Any, seq: int, writable: bool,
              allow_redirect: bool) -> Dict[str, Any]:
    """incoming_of() and redirect() for a half or the body of exchange
    `seq`."""
    from action import ActionFail

    def incoming_of(eid: Any) -> IncomingProxy:
        if not isinstance(eid, str):
            raise ActionFail(f"incoming_of() takes a unit id, got {eid!r}.",
                             reason="usage")
        cur = _ex(m, seq) or {}
        if eid not in (cur.get("incoming") or {}):
            raise ActionFail(f"incoming_of(): `{eid}` isn't affected by "
                             f"`{cur.get('name', '?')}`.", reason="usage")
        return IncomingProxy(m, seq, eid, writable)

    def redirect(old: Any, new: Any) -> bool:
        if not allow_redirect:
            raise ActionFail("redirect() works only in a before half.",
                             reason="usage")
        return _redirect(m, seq, old, new)

    return {"incoming_of": incoming_of, "redirect": redirect}


def _merged_copy(taken: Dict[str, Any], own: Optional[Dict[str, Any]],
                 base: Dict[str, Any]) -> Dict[str, Any]:
    """The copy a redirect gives its new target: the old target's, plus
    what reactions had changed in the new one's own copy (a unit in the
    area that blocked its share, then steps in front) where the old
    target's copy still reads as the action's."""
    if not own:
        return taken
    miss = object()
    for k, v in own.items():
        if k not in CONTROL_KEYS and not same_value(v, base.get(k, miss)) \
                and same_value(taken.get(k, miss), base.get(k, miss)):
            taken[k] = v
    return taken


def _redirect(m: Any, seq: int, old: Any, new: Any) -> bool:
    from action import ActionFail
    ex = _ex(m, seq)
    ttype = ex["target_type"]
    if ttype not in ("entity", "entity_list"):
        raise ActionFail(f"redirect(): `{ex['name']}` doesn't target units "
                         f"by id, so it can't be redirected.",
                         reason="redirect")
    targets = unit_targets(ttype, ex.get("target"))
    if not isinstance(old, str) or old not in targets:
        raise ActionFail(f"redirect(): {old!r} isn't a target of "
                         f"`{ex['name']}`.", reason="redirect")
    if not isinstance(new, str) or new not in m.entities:
        raise ActionFail(f"redirect(): {new!r} isn't a unit.",
                         reason="redirect")
    if new in targets:
        raise ActionFail(f"redirect(): `{new}` is a target already.",
                         reason="redirect")
    if ttype == "entity":
        ex["target"] = new
    else:
        ex["target"] = [new if t == old else t for t in ex["target"]]
    aff: List[str] = []
    for a in ex.get("affected") or []:
        a = new if a == old else a
        if a not in aff:        # `new` may stand in the area already
            aff.append(a)
    ex["affected"] = aff
    copies = ex.setdefault("incoming", {})
    dropped = ex.setdefault("dropped", [])
    if new in dropped and not (copies.get(new) or {}).get("avoid"):
        # Redirected away before, and back onto it now: a target again.
        dropped.remove(new)
    if old in copies:
        copies[new] = _merged_copy(copies.pop(old), copies.get(new),
                                   copies.get("") or {})
    dropped.append(old)
    ex.setdefault("redirects", []).append([old, new])
    return True


def _record_use(m: Any, ex: Dict[str, Any], pick: Dict[str, Any],
                act: Any) -> None:
    m.reaction_log.append({
        "unit": pick["unit"], "path": pick["path"], "name": pick["name"],
        "tags": list(act.tags), "seq": ex["seq"], "action": ex["name"],
        "turn": m.turns_elapsed, "round": int(m.round_number),
    })
    if len(m.reaction_log) > REACTION_LOG_MAX:
        del m.reaction_log[:len(m.reaction_log) - REACTION_LOG_MAX]


def _check_cancel(m: Any, ex: Dict[str, Any], pick: Dict[str, Any]) -> None:
    """After a before half: a copy's `cancel` cancels the action, a unit's
    `avoid` takes that unit out of it."""
    copies = ex.get("incoming") or {}
    if not ex.get("cancelled") and any(
            isinstance(c, dict) and c.get("cancel") for c in copies.values()):
        ex["cancelled"] = True
        ex["cancelled_by"] = [pick["unit"], pick["name"]]
    for key, c in list(copies.items()):
        if key and isinstance(c, dict) and c.get("avoid") \
                and key in (ex.get("affected") or []):
            ex["affected"] = [a for a in ex["affected"] if a != key]
            ex.setdefault("dropped", []).append(key)


def _target_valid(m: Any, act: Any, actor: str, tid: str,
                  extra: Optional[Dict[str, Any]],
                  args: Optional[Dict[str, Any]] = None) -> Optional[str]:
    """Why target `tid` is no longer valid for the action, or None."""
    from action import _target_tag_lines, target_condition_ok
    e = m.entities.get(tid)
    if e is None or not e.is_alive:
        return f"{_name(m, tid)} is gone" if e is None else \
            f"{_name(m, tid)} is dead"
    hits = m.action_restrictions(ACTION_IMMUNE_FIELDS,
                                 m.action_immune_units(tid), act.name,
                                 act.tags, actor, tid)
    if hits:
        return m.action_restriction_line(
            "action_immune_message_format", hits[0], act.name, act.tags,
            actor, tid)
    lines = _target_tag_lines(act, actor, tid, m, False)
    if lines:
        return lines[0]
    ok, err = target_condition_ok(act, actor, tid, m, args=args, extra=extra)
    if not ok:
        return (f"{_name(m, tid)} no longer meets `{act.name}`'s target "
                f"condition" + (f" ({err})" if err and not
                                FORMULA_TEXT_HIDDEN.get() else ""))
    return None


def _affects(m: Any, act: Any, actor: str, target: Any,
             args: Dict[str, Any],
             extra: Optional[Dict[str, Any]] = None) -> List[str]:
    """The units the action directly affects: its `affects` expression,
    else its unit targets. VTTError when the expression fails."""
    from formula import FormulaEngine, EvalCtx
    if not act.affects:
        out = unit_targets(act.target_type, target_to_json(
            act.target_type, target))
        return [u for u in out if u in m.entities]
    from action import expression_bindings, expression_extras
    try:
        val = FormulaEngine(m).eval_expression(
            act.affects, EvalCtx(this=m.current_entity_id(), target=actor,
                                 extras={**expression_extras(
                                             act, actor, extra, target),
                                         "args": dict(args)}),
            # `args.at` and `source.radius` read as in the action's
            # programs (#5).
            attr_bindings=expression_bindings(act, actor, m, args, target))
    except Exception as err:      # noqa: BLE001
        why = "" if FORMULA_TEXT_HIDDEN.get() else \
            ": " + str(err).rstrip(".")
        raise VTTError(f"`{act.name}`'s `affects` formula failed"
                       + (why if why.endswith((".", "?", "!", ")"))
                          else why + "."))
    if val is None:
        return []
    if isinstance(val, str):
        val = [val]
    if not isinstance(val, (list, tuple)):
        raise VTTError(f"`{act.name}`'s `affects` must give unit ids, got "
                       f"{type(val).__name__}.")
    out: List[str] = []
    for v in val:
        if isinstance(v, str) and v in m.entities and v not in out:
            out.append(v)
    return out


def _reread(m: Any, ex: Dict[str, Any], act: Any,
            extra: Optional[Dict[str, Any]], out: List[str]) -> None:
    """Design §6: read again who the action affects and whether each
    target is still valid."""
    actor = ex["eff_actor"]
    ttype = ex["target_type"]
    dropped = ex.setdefault("dropped", [])
    targets = unit_targets(ttype, ex.get("target"))
    keep: List[str] = []
    for t in targets:
        if t in dropped:
            continue
        why = _target_valid(m, act, actor, t, extra, ex.get("args"))
        if why is not None:
            out.append(m.unit_tag(t) + f"⚠️ {_name(m, t)} drops out of "
                       f"`{ex['name']}`: {why.rstrip('.')}.")
            dropped.append(t)
            continue
        keep.append(t)
    if keep and ttype in ("entity", "entity_list"):
        # Taunt or fear (#497) the reactions gave the actor meanwhile: a
        # source it may no longer target drops out, and when it must
        # target a source it no longer does, every target does.
        from action import target_source_check
        now, gone, lines = target_source_check(
            act, actor, keep[0] if ttype == "entity" else list(keep), m,
            extra)
        if lines:
            gone = [(t, lines[0]) for t in keep]
        for t, why in gone:
            if t in keep:
                out.append(m.unit_tag(t) + f"⚠️ {_name(m, t)} drops out of "
                           f"`{ex['name']}`: {why.rstrip('.')}.")
                dropped.append(t)
                keep.remove(t)
    if ttype == "entity":
        ex["target"] = keep[0] if keep else None
    elif ttype == "entity_list":
        ex["target"] = keep
    if act.affects:
        try:
            now = _affects(m, act, actor, target_from_json(
                ttype, jcopy(ex.get("target"))), ex.get("args") or {}, extra)
        except VTTError as err:
            out.append(f"⚠️ {err} The units it affected stay as they were.")
            now = list(ex.get("affected") or [])
    else:
        now = keep
    copies = ex.setdefault("incoming", {})
    affected: List[str] = []
    for u in now:
        if u in dropped:
            continue
        if u not in (ex.get("affected") or []) and u not in copies:
            copies[u] = jcopy(copies.get("", {}))
        affected.append(u)
    for u in ex.get("affected") or []:
        if u not in affected and u not in dropped:
            dropped.append(u)
    ex["affected"] = affected


def _ordered(m: Any, ex: Dict[str, Any], picks: List[Dict[str, Any]],
             half: str) -> List[Dict[str, Any]]:
    tie = str(m.rules.get("reaction_tiebreak", "picked"))
    order = {eid: i for i, eid in enumerate(m.turn_order)}

    def key(p: Dict[str, Any]):
        act = _find_action(m, p["unit"], p["path"], p.get("via"))
        pr = (effective_priority(m, act, half,
                                 continuation=p.get("phase") == "before")
              if act is not None else 0)
        t = order.get(p["unit"], len(order)) if tie == "turn_order" else 0
        return (-pr, t, p["n"])
    return sorted(picks, key=key)


# ----------------------------------------------------------------------
# The engine: a resumable walk through one exchange
# ----------------------------------------------------------------------

def has_holders(m: Any) -> bool:
    return bool(m._uflags.holders_of(m, UnitFlags.REACTIONS)) \
        or bool(_status_reaction_holders(m))


class _Env:
    """One drive of the engine. `inline`: resolving an action at a react
    point inside a step (no windows of its own: one that must open raises
    ReactPointNeeded; `rec` holds the picks its windows got)."""

    def __init__(self, ctx: Any, mgr: Any, m: Any, inline: bool = False,
                 rec: Optional[Dict[str, Any]] = None) -> None:
        self.ctx, self.mgr, self._m, self.mid = ctx, mgr, m, m.id
        self.inline = inline
        self.rec = rec or {}
        self.out: List[str] = []
        self.window: List[str] = []
        self.start: Dict[int, Tuple[Dict[str, Any], Any]] = {}
        self.finished: Dict[int, str] = {}
        # The exchange whose body may ask a choice by taking the whole
        # command back (`begin`, while no window opened).
        self.may_ask: Optional[int] = None

    @property
    def m(self) -> Any:
        if self.mgr is not None:
            return self.mgr.matches.get(self.mid, self._m)
        return self._m

    async def flush(self) -> None:
        if not self.out:
            return
        lines, self.out = self.out, []
        if self.inline:
            self.m.surface_log(lines)
        else:
            await self.ctx.send(Lines("\n".join(lines)))

    def runtime(self):
        return _NoRuntime() if self.inline else _Runtime(self.m, self.ctx,
                                                         self.mgr)


class _BodyAsks(Exception):
    """The body of an action no window opened for needs a choice: `begin`
    takes the command back and offers its menu (#633)."""


class _NoRuntime:
    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return None


async def _run_step(env: _Env, seq: int, key: str, run,
                    by: str = "") -> Tuple[str, Any]:
    """Run one step of exchange `seq` (a half, the body, a cost) through
    `run`. In a top drive the step can pause: an action its formulas start
    raises ReactPointNeeded, the match goes back to the step's start, the
    window of that action opens on top of the stack and the exchange
    records where it paused; resumed, the step runs again from its start
    with the RNG where it began and the picks each closed window got
    (`records`, by the use_action count). ("suspended", None) or ("ok",
    run's value)."""
    if env.inline:
        return "ok", await run()
    from action import ReactPointNeeded, REACT_STEP, _rollback_match
    m = env.m
    ex = _ex(m, seq)
    sus = ex.get("suspended") if isinstance(ex.get("suspended"), dict) \
        and ex["suspended"].get("key") == key else None
    records = jcopy(sus.get("records") or {}) if sus else {}
    pos_live = m.rng_position()
    rng0 = int(sus["rng"]) if sus else pos_live
    if sus:
        m.set_rng(pos=rng0)
    pre = m.to_dict(include_history=False)
    holds = m.hold_mark()
    mark = m.history.mark()
    step = {"seq": seq, "key": key, "records": records, "counter": [0],
            "by": by or ex.get("name", "")}
    token = REACT_STEP.set(step)
    try:
        value = await run()
    except ReactPointNeeded as rp:
        REACT_STEP.reset(token)
        token = None
        m = env.m
        _rollback_match(m, env.mgr, pre)
        m.hold_rewind(holds)
        m.history.rewind(mark)
        m = env.m
        child = rp.exchange
        m.reaction_seq = max(m.reaction_seq, int(child.get("seq", 0)))
        ex = _ex(m, seq)
        ex["suspended"] = {"key": key, "rng": rng0, "records": records,
                           "child": child.get("seq")}
        m.reaction_stack.append(child)
        if m.rng_position() < pos_live:
            m.set_rng(pos=pos_live)
        env.window = list(rp.lines)
        return "suspended", None
    finally:
        if token is not None:
            REACT_STEP.reset(token)
    m = env.m
    ex = _ex(m, seq)
    if ex is not None and isinstance(ex.get("suspended"), dict) \
            and ex["suspended"].get("key") == key:
        del ex["suspended"]
    if m.rng_position() < pos_live:
        m.set_rng(pos=pos_live)
    return "ok", value


async def _half(env: _Env, seq: int, n: int, half: str, pays: bool) -> str:
    """Run one half of pick `n`: "ok", "fail", "gone" or "suspended"."""
    from action import (run_action, ArgsProxy, ActionEngineFault,
                        REACT_ORIGIN, zone_targets)
    m = env.m
    ex = _ex(m, seq)
    pick = next(p for p in ex["picks"] if p["n"] == n)
    uid = pick["unit"]
    act = _find_action(m, uid, pick["path"], pick.get("via"))
    if act is None or uid not in m.entities or \
            not m.entities[uid].is_alive:
        env.out.append(m.unit_tag(uid) + f"- {_name(m, uid)}'s "
                       f"`{pick['name']}` doesn't run: the reaction or its "
                       f"unit is gone.")
        return "gone"
    spec = act.reaction
    src = spec.before if half == "before" else spec.after
    if not src:
        return "gone"
    eff, mextra, act = mount_routing(m, uid, act, pick.get("via"))
    first = not pick.get("ran")
    # The target_condition is judged here with the exchange bound
    # (reaction_target_check), so run_action doesn't judge it again.
    half_act = dataclasses.replace(
        act, body=src, prepare="", cost=act.cost if pays else "",
        say_format=act.say_format if first else "", target_condition="")
    own_target = target_from_json(act.target_type, jcopy(pick.get("target")))
    kept, refused = reaction_target_check(
        m, ex, uid, act, pick.get("via"), own_target,
        dict(pick.get("args") or {}))
    if refused and (not isinstance(own_target, list) or not kept):
        env.out.append(m.unit_tag(uid) + f"❌ {_name(m, uid)}'s "
                       f"`{pick['name']}` failed: [target_condition] "
                       + _refused_text(act, refused, m, uid) + ".")
        return "fail"
    if refused:
        env.out.append(m.unit_tag(uid) + "⚠️ "
                       + _refused_text(act, refused, m, uid) + ": left out.")
        own_target = kept
    writable = half == "before"
    extra_ctx = {
        "actor": ex["eff_actor"],
        "affected": list(ex.get("affected") or []),
        "incoming": IncomingProxy(m, seq, writable=writable, uid=uid),
        "action_name": ex["name"],
        "action_path": ex.get("path"),
        "action_tags": list(ex.get("tags") or []),
    }
    if mextra:
        extra_ctx.update(mextra)
    extra_bindings = _bindings(m, seq, writable, half == "before")
    extra_bindings.update({
        "target": zone_targets(ex["target_type"], target_from_json(
            ex["target_type"], jcopy(ex.get("target"))), m),
        "args": ArgsProxy(dict(ex.get("args") or {})),
        "reaction_target": zone_targets(act.target_type, own_target, m),
        "reaction_args": ArgsProxy(dict(pick.get("args") or {})),
    })
    sus = ex.get("suspended")
    if not (isinstance(sus, dict) and sus.get("key") == f"half:{n}:{half}"):
        # (A half running again after a react point said this already.)
        env.out.append(m.unit_tag(uid) + (
            f"↪ {_name(m, uid)} reacts: `{pick['name']}`." if first else
            f"↪ {_name(m, uid)}'s `{pick['name']}` follows up."))
    await env.flush()
    steps = ("cost", "body") if pays else ("body",)
    # The actions this half starts sit one reaction deeper (#36 §8).
    origin = (int(ex.get("depth", 0)) + 1, bool(spec.reactable))

    async def run():
        otoken = REACT_ORIGIN.set(origin)
        try:
            with env.runtime():
                return await run_action(
                    half_act, actor_id=eff, target=own_target,
                    args=dict(pick.get("args") or {}), match=env.m,
                    mgr=env.mgr, ctx=env.ctx,
                    answers=list(pick.get("answers") or []),
                    extra_ctx=extra_ctx, steps=steps, finish=first,
                    extra_bindings=extra_bindings, reaction_half=True)
        except ActionEngineFault as ef:
            return False, ("", ef.message)
        except VTTError as err:
            # A formula that errors (not a fail()): run_action has put the
            # match back; the step counts as failed. Left to propagate, the
            # exchange stayed at this step, its window open with nobody to
            # answer, and every `!react skip` ran the broken formula again.
            return False, ("", str(err))
        finally:
            REACT_ORIGIN.reset(otoken)
    st, res = await _run_step(env, seq, f"half:{n}:{half}", run,
                              by=pick["name"])
    if st == "suspended":
        return "suspended"
    ok, why = res
    m = env.m
    if not ok:
        reason, message = why if isinstance(why, tuple) else ("", why)
        tag = f"[{reason}] " if reason else ""
        env.out.append(m.unit_tag(uid) + f"❌ {_name(m, uid)}'s "
                       f"`{pick['name']}` failed: {tag}{message}")
        return "fail"
    ex = _ex(m, seq)
    cur = next(p for p in ex["picks"] if p["n"] == n)
    if not cur.get("ran"):
        cur["ran"] = True
        _record_use(m, ex, cur, act)
    return "ok"


def _head(m: Any, ex: Dict[str, Any]) -> str:
    """The first line of an open window."""
    by = ""
    pt = ex.get("point")
    if isinstance(pt, dict) and pt.get("by"):
        by = f" (started by `{pt['by']}`)"
    if ex.get("phase") == "after":
        how = {"resolved": "has resolved", "cancelled": "was cancelled"}.get(
            ex.get("ended", ""), "failed")
        return (f"⏳ {_action_line(m, ex)}{by} {how}: reactions to it are "
                f"offered.")
    return (f"⏳ {_action_line(m, ex)}{by}: reactions are offered before it "
            f"resolves.")


_FOOT = "A host closes the window with `!react skip`."


def _apply_recorded(ex: Dict[str, Any], picks: List[Dict[str, Any]],
                    phase: str) -> None:
    """A react point's window already closed: its picks, as made."""
    keep = [p for p in ex.get("picks") or [] if p.get("phase") != phase]
    seq_n = max([p["n"] for p in keep] + [0])
    for p in picks:
        seq_n += 1
        q = {k: jcopy(v) for k, v in p.items()
             if k not in ("ran", "refunded", "skipped", "failed")}
        q["n"] = seq_n
        keep.append(q)
    ex["picks"] = keep
    ex["pick_seq"] = seq_n
    ex["units"], ex["unit_order"] = {}, []


def _open(env: _Env, seq: int, phase: str) -> bool:
    """Open exchange `seq`'s `phase` window (or take a react point's
    recorded picks). True when units are left to answer; in an inline drive
    that raises ReactPointNeeded instead."""
    from action import ReactPointNeeded
    m = env.m
    ex = _ex(m, seq)
    if env.inline and env.rec.get(phase) is not None:
        _apply_recorded(ex, env.rec[phase], phase)
        ex["phase"] = phase
        return False
    notes: List[str] = []
    lines = open_window(m, ex, phase, notes)
    _refresh_done(m, ex)
    if not waiting(ex):
        env.out += notes + lines
        return False
    window = notes + [_head(m, ex)] + (
        _incoming_lines(m, ex) if phase == "before" else []) + lines + [_FOOT]
    if env.inline:
        raise ReactPointNeeded(jcopy(ex), window)
    env.window = window
    return True


async def _advance(env: _Env, seq: int) -> str:
    """Take exchange `seq` as far as it goes: "window" (a window of its own
    or of an action one of its steps started is open) or "done"."""
    m = env.m
    ex = _ex(m, seq)
    if ex["phase"] == "before":
        if waiting(ex):
            return "window"
        ex["phase"] = "before_run"
    if ex["phase"] == "before_run":
        m = env.m
        ex = _ex(m, seq)
        if seq not in env.start:
            env.start[seq] = (m.to_dict(include_history=False),
                              m.history.mark(), m.hold_mark())
        if _incoming_action(m, ex) is None or ex["eff_actor"] not in \
                m.entities or ex.get("actor_gone"):
            ex["outcome"], ex["phase"], ex["gone"] = "cancelled", "done", True
            env.out.append(f"⚠️ {_actor_name(m, ex)}'s `{ex['name']}` "
                           f"doesn't resolve: the action or its unit is "
                           f"gone. Nothing runs.")
            env.finished[seq] = "cancelled"
            return "done"
        befores = [p for p in ex.get("picks") or []
                   if p.get("phase") == "before"]
        for pick in _ordered(m, ex, befores, "before"):
            m = env.m
            ex = _ex(m, seq)
            cur = next((p for p in ex["picks"] if p["n"] == pick["n"]), None)
            if cur is None or any(cur.get(k) for k in
                                  ("ran", "refunded", "skipped", "failed")):
                continue
            r_act = _find_action(m, cur["unit"], cur["path"], cur.get("via"))
            if r_act is None or cur["unit"] not in m.entities or \
                    not m.entities[cur["unit"]].is_alive:
                cur["skipped"] = True
                env.out.append(m.unit_tag(cur["unit"]) + f"- "
                               f"{_name(m, cur['unit'])}'s `{cur['name']}` "
                               f"doesn't run: the reaction or its unit is "
                               f"gone.")
                continue
            if ex.get("cancelled"):
                mode = r_act.reaction.on_cancel or str(
                    m.rules.get("reaction_on_cancel", "refund"))
                if mode == "refund":
                    cur["refunded"] = True
                    env.out.append(m.unit_tag(cur["unit"]) + f"↩ "
                                   f"{_name(m, cur['unit'])}'s "
                                   f"`{cur['name']}` is refunded: the "
                                   f"action was cancelled.")
                    continue
            notes: List[str] = []
            if not _reopen(m, ex, seq, cur["unit"], r_act, "before", notes,
                           cur.get("via")):
                env.out += notes
                cur["skipped"] = True
                env.out.append(m.unit_tag(cur["unit"]) + f"- "
                               f"{_name(m, cur['unit'])}'s `{cur['name']}` "
                               f"is no longer available; it doesn't run.")
                continue
            r = await _half(env, seq, cur["n"], "before", True)
            if r == "suspended":
                return "window"
            m = env.m
            ex = _ex(m, seq)
            cur = next(p for p in ex["picks"] if p["n"] == pick["n"])
            if r == "ok":
                _check_cancel(m, ex, cur)
            else:
                cur["failed"] = True
        ex = _ex(env.m, seq)
        ex["phase"] = "body"
    if ex["phase"] == "body":
        # The action's own log entries carry whoever started it (L57),
        # whichever command's answer closed the window.
        utoken = COMMAND_USER.set(ex["by"]) if ex.get("by") else None
        atoken = (APPROVED_BY.set(ex.get("approved_by") or None)
                  if ex.get("by") else None)
        try:
            r = await _body_phase(env, seq)
        finally:
            if utoken is not None:
                COMMAND_USER.reset(utoken)
            if atoken is not None:
                APPROVED_BY.reset(atoken)
        if r == "suspended":
            return "window"
        ex = _ex(env.m, seq)
        ex["phase"] = "after_open"
    if ex["phase"] == "after_open":
        ex = _ex(env.m, seq)
        if ex.get("refunded") or ex.get("gone"):
            ex["units"], ex["unit_order"] = {}, []
            ex["phase"] = "after"
        elif _open(env, seq, "after"):
            await env.flush()
            return "window"
        ex = _ex(env.m, seq)
        ex["phase"] = "after"
    if ex["phase"] == "after":
        if waiting(ex):
            return "window"
        ex["phase"] = "after_run"
    if ex["phase"] == "after_run":
        r = await _after_run(env, seq)
        if r == "suspended":
            return "window"
        ex = _ex(env.m, seq)
        ex["phase"] = "done"
    ex = _ex(env.m, seq)
    env.finished[seq] = ex.get("outcome", "cancelled")
    await env.flush()
    return "done"


async def _body_phase(env: _Env, seq: int) -> str:
    """The action itself after its before halves: cancelled, or re-read
    and its cost and body run. "ok" or "suspended"."""
    from action import (run_action, ActionEngineFault, _rollback_match,
                        REACT_ORIGIN)
    m = env.m
    ex = _ex(m, seq)
    act = _incoming_action(m, ex)
    if act is None or ex["eff_actor"] not in m.entities \
            or ex.get("actor_gone"):
        ex["outcome"] = ex["ended"] = "cancelled"
        env.out.append(f"⚠️ {_actor_name(m, ex)}'s `{ex['name']}` doesn't "
                       f"resolve: the action or its unit is gone.")
        return "ok"
    origin = (int(ex.get("depth", 0)), True)
    if ex.get("cancelled"):
        return await _cancelled(env, seq, act, origin)
    # A body part destroyed since it began the action doesn't finish it
    # (destroyed_parts_act).
    from action import destroyed_actor
    dead = (None if ex.get("part_down")
            else destroyed_actor(m, act, ex["eff_actor"]))
    if dead is not None:
        ex["cancelled"] = True
        ex["cancel_reason"] = f"`{dead}` was destroyed"
        return await _cancelled(env, seq, act, origin)
    if not ex.get("reread"):
        had = unit_targets(ex["target_type"], ex.get("target"))
        _reread(m, ex, act, ex.get("mount") or None, env.out)
        ex["reread"] = True
        if had and not unit_targets(ex["target_type"], ex.get("target")):
            # Every target it named dropped out (dodged, left, now
            # immune): the action is cancelled (L54: a single-target body
            # ran with `target` None).
            ex["cancelled"] = True
            ex["cancel_reason"] = ("its target dropped out"
                                   if len(had) == 1
                                   else "every target dropped out")
            return await _cancelled(env, seq, act, origin)
    await env.flush()
    affected = list(ex.get("affected") or [])
    copies = ex.get("incoming") or {}
    key = affected[0] if len(affected) == 1 else ""
    preset = _plain(copies.get(key, copies.get("", {})))
    extra_ctx = dict(ex.get("mount") or {})
    extra_ctx.update({"affected": affected,
                      "incoming": IncomingProxy(m, seq, key, True)})
    bindings = _bindings(m, seq, True, False)
    bout: Dict[str, Any] = {}
    fout: Dict[str, Any] = {}
    target = target_from_json(ex["target_type"], jcopy(ex.get("target")))
    args = dict(ex.get("args") or {})
    answers = list(ex.get("answers") or [])

    live_rng = m.rng_position()
    if ex.get("forecast_rng") is not None:
        # The dice rewind (design §10.1): the body's packets roll from where
        # `prepare`'s first forecast began, so a step's own roll (an armor
        # roll) gives the forecast's result when nothing changed. After the
        # body the dice go on from where they were (or further), so later
        # rolls don't repeat the reactions' ones.
        m.set_rng(pos=int(ex["forecast_rng"]))

    async def run():
        from damage import PACKET_EXCHANGE
        from action import TYPED_ACTION
        otoken = REACT_ORIGIN.set(origin)
        xtoken = PACKET_EXCHANGE.set((env.m.id, seq))
        # The body judges what it starts as the command that began the
        # exchange did (#308), whichever command resolves it.
        ttoken = TYPED_ACTION.set(bool(ex.get("typed")))
        try:
            with env.runtime():
                return await run_action(
                    act, actor_id=ex["eff_actor"], target=target, args=args,
                    match=env.m, mgr=env.mgr, ctx=env.ctx, answers=answers,
                    extra_ctx=extra_ctx, steps=("cost", "body"),
                    preset_locals=preset, skip_checks=True,
                    extra_bindings=bindings, body_out=bout, fail_out=fout,
                    use_state={"count": ex.get("count_use")})
        except ActionEngineFault as ef:
            return False, ("", ef.message)
        except VTTError as err:
            # A formula that errors (not a fail()): run_action has put the
            # match back; the step counts as failed. Left to propagate, the
            # exchange stayed at this step, its window open with nobody to
            # answer, and every `!react skip` ran the broken formula again.
            return False, ("", str(err))
        finally:
            TYPED_ACTION.reset(ttoken)
            PACKET_EXCHANGE.reset(xtoken)
            REACT_ORIGIN.reset(otoken)
    st, res = await _run_step(env, seq, "body", run)
    if env.m.rng_position() < live_rng:
        env.m.set_rng(pos=live_rng)
    if st == "suspended":
        return "suspended"
    ok, why = res
    m = env.m
    ex = _ex(m, seq)
    if not ok:
        reason, message = why if isinstance(why, tuple) else ("", why)
        if reason == "needs_choice" and env.may_ask == seq \
                and not ex.get("picks"):
            raise _BodyAsks()
        tag = f"[{reason}] " if reason else ""
        if fout.get("refund") and seq in env.start:
            # fail(refund): the whole exchange goes back to before its
            # reactions ran; nothing is recorded as used.
            start, mark = env.start[seq][:2]
            keep_ex = jcopy(ex)
            _rollback_match(m, env.mgr, start)
            if len(env.start[seq]) > 2:
                m.hold_rewind(env.start[seq][2])
            m.history.rewind(mark)
            m = env.m
            for i, x in enumerate(m.reaction_stack):
                if x.get("seq") == seq:
                    m.reaction_stack[i] = keep_ex
            ex = keep_ex
            for p in ex.get("picks") or []:
                p["refunded"] = True
            ex["refunded"] = True
            env.out.append(f"❌ action `{act.name}`: {tag}{message} "
                           f"(refunded: the reactions are undone too)")
        else:
            note = (" (the reactions stay: the exchange paused for another "
                    "window since they ran)" if fout.get("refund") else "")
            env.out.append(f"❌ action `{act.name}`: {tag}{message}{note}")
        ex["outcome"], ex["ended"] = "cancelled", "failed"
        return "ok"
    ex["outcome"] = ex["ended"] = "resolved"
    body_vals, _dropped = _storable_locals(bout)
    # A local the body never touched still holds what it was given: the
    # units' copies keep theirs, or a unit's after half read the full power
    # where its before half had set 3. The action's own copy takes them all.
    body_vals = {n: v for n, v in body_vals.items() if n not in CONTROL_KEYS}
    touched = {n: v for n, v in body_vals.items()
               if not (n in preset and same_value(v, preset[n]))}
    for k in list(ex.get("incoming") or {}):
        c = ex["incoming"][k]
        for name, v in (touched if k else body_vals).items():
            c[name] = jcopy(v)
    # The exchange keeps a cell as [x, y, map, named]: the line reads the
    # target as the action did (a Coord), or it would list those four.
    from action import zone_targets
    line = m.action_used_line(
        ex["actor"], act.name, zone_targets(
            ex["target_type"],
            target_from_json(ex["target_type"], jcopy(ex.get("target"))),
            m))
    if line:
        env.out.append(line)
    return "ok"


async def _cancelled(env: _Env, seq: int, act: Any,
                     origin: Tuple[int, bool]) -> str:
    from action import run_action, ActionEngineFault, REACT_ORIGIN
    m = env.m
    ex = _ex(m, seq)
    by = ex.get("cancelled_by") or ["", ""]
    reason = ex.get("cancel_reason")
    if not ex.get("cancel_noted"):
        who = f"{_name(m, by[0])}'s `{by[1]}`" if by[0] else "a reaction"
        env.out.append(f"🚫 {_name(m, ex['actor'])}'s `{ex['name']}` is "
                       + (f"cancelled: {reason}." if reason
                          else f"cancelled by {who}."))
        ex["cancel_noted"] = True
    why = reason or f"cancelled by {by[0] or 'a reaction'}"
    pay = act.cancelled_action_cost or str(
        m.rules.get("cancelled_action_cost", "refund"))
    ustate: Dict[str, Any] = {"count": ex.get("count_use")}
    if pay == "pay" and act.cost:
        await env.flush()
        target = target_from_json(ex["target_type"], jcopy(ex.get("target")))
        preset = _plain((ex.get("incoming") or {}).get("", {}))

        async def run():
            otoken = REACT_ORIGIN.set(origin)
            try:
                with env.runtime():
                    return await run_action(
                        act, actor_id=ex["eff_actor"], target=target,
                        args=dict(ex.get("args") or {}), match=env.m,
                        mgr=env.mgr, ctx=env.ctx,
                        extra_ctx=ex.get("mount") or None, steps=("cost",),
                        finish=False, skip_checks=True,
                        preset_locals=preset, use_state=ustate)
            except ActionEngineFault as ef:
                return False, ("", ef.message)
            except VTTError as err:
                return False, ("", str(err))    # as a half or the body
            finally:
                REACT_ORIGIN.reset(otoken)
        st, res = await _run_step(env, seq, "cost", run)
        if st == "suspended":
            return "suspended"
        ok, why = res
        if not ok:
            env.out.append(f"⚠️ `{ex['name']}`'s cost failed: "
                           f"{why[1] if isinstance(why, tuple) else why}")
    m = env.m
    ex = _ex(m, seq)
    ex["outcome"] = ex["ended"] = "cancelled"
    # #307 / #22: a cancelled action that pays (cancelled_action_cost pay)
    # counts as used and starts its cooldown; a refunded one does neither.
    # count_use() in its prepare or cost decides the log either way.
    if not ex.get("use_noted"):
        ex["use_noted"] = True
        from action import record_action_use, start_cooldown
        counted = ustate.get("count")
        if counted is None:
            counted = pay == "pay"
        if counted:
            record_action_use(m, ex["actor"], act.name, act.full_path,
                              act.tags, "cancelled")
        if pay == "pay":
            env.out.extend(start_cooldown(m, act, ex["eff_actor"],
                                          ex.get("mount") or None))
    from action import fire_action_hook
    env.out.extend(fire_action_hook(
        m.fire_action_failed,
        action_tags=act.tags, actor_id=ex["eff_actor"],
        action_name=act.name, action_path=act.full_path,
        target=target_from_json(ex["target_type"], jcopy(ex.get("target"))),
        args=dict(ex.get("args") or {}), fail_reason="cancelled",
        fail_message=why))
    m.log_event("action_failed", actor=ex["eff_actor"],
                actor_name=m._entity_name(ex["eff_actor"]),
                action=act.name, action_path=act.full_path,
                target=str(ex.get("target")), reason="cancelled",
                message=reason or f"cancelled by {by[0]}")
    return "ok"


async def _after_run(env: _Env, seq: int) -> str:
    """Every after half in one order: the continuations of before picks
    (their after_on permitting) and the after-only picks."""
    m = env.m
    ex = _ex(m, seq)
    runs: List[Dict[str, Any]] = []
    for p in ex.get("picks") or []:
        if any(p.get(k) for k in ("refunded", "skipped", "failed")):
            continue
        if p.get("phase") == "before":
            if not p.get("ran") or p.get("after_done"):
                continue
            act = _find_action(m, p["unit"], p["path"], p.get("via"))
            if act is None or not act.reaction.after:
                continue
            want = act.reaction.after_on
            if want != "any" and want != unit_outcome(ex, p["unit"], m):
                continue
        elif p.get("ran"):
            continue
        runs.append(p)
    for pick in _ordered(m, ex, runs, "after"):
        m = env.m
        ex = _ex(m, seq)
        cur = next((p for p in ex["picks"] if p["n"] == pick["n"]), None)
        if cur is None:
            continue
        if cur.get("phase") == "after":
            r_act = _find_action(m, cur["unit"], cur["path"], cur.get("via"))
            notes: List[str] = []
            if r_act is None or not _reopen(
                    m, ex, seq, cur["unit"], r_act, "after", notes,
                    cur.get("via")):
                env.out += notes
                cur["skipped"] = True
                env.out.append(m.unit_tag(cur["unit"]) + f"- "
                               f"{_name(m, cur['unit'])}'s `{cur['name']}` "
                               f"is no longer available; it doesn't run.")
                continue
        pays = cur.get("phase") == "after"
        r = await _half(env, seq, cur["n"], "after", pays)
        if r == "suspended":
            return "suspended"
        m = env.m
        ex = _ex(m, seq)
        cur = next(p for p in ex["picks"] if p["n"] == pick["n"])
        if cur.get("phase") == "before":
            cur["after_done"] = True
        elif r != "ok":
            cur["failed"] = True
    return "ok"


def _record_child(m: Any, child: Dict[str, Any]) -> None:
    """A react point's window closed: its picks go to the paused step of
    the exchange below, which then runs again."""
    pt = child.get("point") or {}
    parent = _ex(m, pt.get("parent"))
    phase = "after" if child.get("phase") == "after" else "before"
    picks = [p for p in child.get("picks") or [] if p.get("phase") == phase]
    _drop(m, child.get("seq"))
    if parent is None or not isinstance(parent.get("suspended"), dict):
        return
    rec = parent["suspended"].setdefault("records", {}).setdefault(
        str(pt.get("k")), {})
    rec[phase] = [{k: jcopy(v) for k, v in p.items()
                   if k not in ("ran", "refunded", "skipped", "failed",
                                "after_done")} for p in picks]


def _overtaken(env: _Env, m: Any, ex: Dict[str, Any]) -> bool:
    """Whether a queued action whose turn has come can't resolve any more:
    its unit or the action is gone, or every target it names is. Nobody is
    asked to react to it; the drive goes on to its end (`before_run`)."""
    act = _incoming_action(m, ex)
    if act is None or ex["eff_actor"] not in m.entities \
            or ex.get("actor_gone"):
        ex["phase"] = "before_run"
        return True
    had = unit_targets(ex["target_type"], ex.get("target"))
    if not had:
        return False
    if any(m.entities.get(t) is not None and m.entities[t].is_alive
           for t in had):
        return False
    _reread(m, ex, act, ex.get("mount") or None, env.out)
    ex["reread"] = ex["cancelled"] = True
    ex["cancel_reason"] = ("its target dropped out" if len(had) == 1
                           else "every target dropped out")
    ex["phase"] = "before_run"
    return True


async def _drive(env: _Env) -> None:
    """Run the stack (and then the queue) until a window is open or nothing
    is left; each window that opens is announced."""
    for _guard in range(10000):
        m = env.m
        if not m.reaction_stack:
            m._reaction_opened = None
            if not m.reaction_queue:
                return
            ex = m.reaction_queue.pop(0)
            m.reaction_stack.append(ex)
            if _overtaken(env, m, ex):
                continue
            if _open(env, ex["seq"], "before"):
                await env.flush()
                await _announce(env)
                return
            continue
        top = m.reaction_stack[-1]
        if top.get("point"):
            if waiting(top):
                await _announce(env)
                return
            _record_child(m, top)
            continue
        r = await _advance(env, top["seq"])
        await env.flush()
        if r == "window":
            await _announce(env)
            return
        m = env.m
        _drop(m, top["seq"])
        m._reaction_opened = None


async def _announce(env: _Env) -> None:
    m = env.m
    m._reaction_opened = time.time()
    lines = env.window or (window_text(m, m.reaction_exchange)
                           if m.reaction_exchange else [])
    env.window = []
    if lines:
        await env.ctx.send("\n".join(lines))
    _note_team_posts(env.mgr, m, getattr(env.ctx, "channel_key", None))


def _note_team_posts(mgr: Any, m: Any, here: Optional[str]) -> None:
    """R5: the open window's listing goes to each channel bound with the
    team view of a unit still to answer (other than the channel it opened
    in), so its players see the chance to react. Recorded on the manager
    (`_window_posts`, runtime); the command posts them when it ends, each
    filtered by its channel's view."""
    ex = m.reaction_exchange
    if not ex or mgr is None:
        return
    teams = set()
    for uid in waiting(ex):
        e = m.entities.get(uid)
        t = m.body_team(e) if e is not None else None
        if t not in (None, ""):
            teams.add(str(t))
    if not teams:
        return
    text = "\n".join(window_text(m, ex))
    posts = getattr(mgr, "_window_posts", None)
    if posts is None:
        posts = mgr._window_posts = []
    for chan in sorted(m.bound_channels, key=str):
        if chan == here or m.channel_pov(chan) not in teams:
            continue
        posts[:] = [p for p in posts if p[0] != chan or p[1] != m.id]
        posts.append((chan, m.id, text))


# ----------------------------------------------------------------------
# Starting an exchange
# ----------------------------------------------------------------------

async def _prepare(ctx: Any, mgr: Any, m: Any, action: Any, eff: str,
                   target: Any, args: Dict[str, Any], answers: List[Any],
                   extra_ctx: Optional[Dict[str, Any]]):
    """The action's checks and `prepare`: (ok, why, locals, target,
    answers used)."""
    from action import run_action, ActionEngineFault, ActionFail
    from damage import PREPARE_FORECAST
    pout: Dict[str, Any] = {}
    tout: Dict[str, Any] = {}
    frame: Dict[str, Any] = {}
    ustate: Dict[str, Any] = {}
    ftoken = PREPARE_FORECAST.set(frame)

    def prepared(locs: Dict[str, Any], tgt: Any) -> None:
        # Judged inside the prepare's run: a refusal here takes back what
        # the prepare did (it kept a spent cost under its ❌).
        bad = [k for k in locs if k in CONTROL_KEYS]
        if bad:
            raise ActionFail(f"its `prepare` can't use `{bad[0]}` as a "
                             f"local: it is a key of `incoming` the "
                             f"reactions set.")
        try:
            tout[_AFFECTED_KEY] = _affects(m, action, eff, tgt, args,
                                           extra_ctx)
        except VTTError as err:
            raise ActionFail(str(err), reason="affects")
    try:
        ok, why = await run_action(
            action, actor_id=eff, target=target, args=args, match=m,
            mgr=mgr, ctx=ctx, answers=answers, extra_ctx=extra_ctx,
            steps=("prepare",), finish=False, prepare_out=pout,
            target_out=tout, use_state=ustate, prepared=prepared)
    except ActionEngineFault as ef:
        return False, ("", ef.message), {}, target, 0
    finally:
        PREPARE_FORECAST.reset(ftoken)
    if frame:
        # What the damage / healing forecasts in `prepare` came to (design
        # §10.1): the exchange puts them in the targets' `incoming`.
        pout[_FORECAST_KEY] = frame
    if ustate.get("count") is not None:
        # count_use() in the prepare (#307) reaches the body's run.
        pout[_USE_KEY] = bool(ustate["count"])
    pout[_AFFECTED_KEY] = tout.pop(_AFFECTED_KEY, [])
    return ok, why, pout, tout.get("target", target), \
        int(tout.get("answers_used", 0))


# Where _prepare hands _new_exchange the forecasts (not a local name).
_FORECAST_KEY = "\x00forecast"
_USE_KEY = "\x00count_use"
_AFFECTED_KEY = "\x00affected"


def _new_exchange(m: Any, action: Any, *, actor_id: str, eff: str,
                  target: Any, args: Dict[str, Any], answers: List[Any],
                  extra_ctx: Optional[Dict[str, Any]], via: Optional[str],
                  rider_mode: bool, pout: Dict[str, Any], channel: str,
                  depth: int, notes: List[str]
                  ) -> Dict[str, Any]:
    """The exchange of a prepared action."""
    pout = dict(pout)
    forecast = pout.pop(_FORECAST_KEY, None) or {}
    count_use = pout.pop(_USE_KEY, None)
    affected = pout.pop(_AFFECTED_KEY, None) or []
    base, dropped = _storable_locals(pout)
    if dropped:
        notes.append(f"⚠️ `{action.name}`'s `prepare` holds "
                     + ", ".join(f"`{d}`" for d in dropped)
                     + ", which the reaction window can't keep (not a "
                       "value a var could store): the body won't see "
                     + ("it." if len(dropped) == 1 else "them."))
    m.reaction_seq += 1
    from action import TYPED_ACTION
    ex: Dict[str, Any] = {
        "typed": TYPED_ACTION.get(),
        "seq": m.reaction_seq, "phase": "before", "depth": depth,
        "actor": actor_id, "eff_actor": eff,
        "holder_unit": actor_id, "path": action.full_path, "via": via,
        "rider_mode": rider_mode, "mount": jcopy(extra_ctx),
        "name": action.name, "tags": list(action.tags),
        "target_type": action.target_type,
        "target": target_to_json(action.target_type, target),
        "args": _own_value(dict(args)), "answers": list(answers),
        "affected": list(affected), "first_affected": list(affected),
        "dropped": [], "incoming": {"": base},
        "picks": [], "pick_seq": 0, "channel": channel,
        "by": COMMAND_USER.get() or "",
    }
    if any(u is not None and u.vars.get("__part_destroyed")
           for u in (m.entities.get(eff), m.entities.get(action.holder or ""))):
        # Destroyed already and let act (its own on_death's action, or
        # destroyed_parts_act): that isn't judged again at the body.
        ex["part_down"] = True
    if APPROVED_BY.get():
        ex["approved_by"] = APPROVED_BY.get()
    if count_use is not None:
        ex["count_use"] = bool(count_use)
    for u in affected:
        ex["incoming"][u] = jcopy(base)
    # The forecasts `prepare` made: each target's copy holds what they came
    # to (incoming.damage_taken.hp); the body's packets roll the dice the
    # first one rolled (design §10.1).
    for t, rec in (forecast.get("targets") or {}).items():
        if t in ex["incoming"]:
            ex["incoming"][t].update(jcopy(rec))
    if forecast.get("rng") is not None:
        ex["forecast_rng"] = int(forecast["rng"])
    return ex


async def begin(ctx: Any, mgr: Any, m: Any, action: Any, *,
                actor_id: str, eff_actor_id: str, target: Any,
                args: Dict[str, Any], answers: List[Any],
                extra_ctx: Optional[Dict[str, Any]],
                via: Optional[str], rider_mode: bool,
                offer: Optional[Callable[[Any], Any]] = None) -> None:
    """A typed action that may open a reaction window (design §3).
    `offer(nc)` posts the menu of a choice its prepare asks, or its body
    while no window opened (#633; a pick runs the command again), and says
    whether it did."""
    refusal = _body_less(action)
    if refusal is not None:
        # Refused before an exchange takes a number (L54: the refusal
        # changed reaction_seq, so it was an undo step and a journal
        # entry while changing nothing a user sees).
        return await refuse(ctx, f"❌ action `{action.name}`: [reaction] "
                              f"{refusal}")
    from action import _snapshot_rng, _restore_rng, _rollback_match
    pre = None
    if offer is not None:
        pre = (m.to_dict(include_history=False), m.history.mark(),
               m.hold_mark(), _snapshot_rng(m))
    with _Runtime(m, ctx, mgr):
        ok, why, pout, target, used = await _prepare(
            ctx, mgr, m, action, eff_actor_id, target, args, answers,
            extra_ctx)
    if not ok:
        reason, message = why
        nc = getattr(ctx, "choice_needed", None)
        if reason == "needs_choice" and nc is not None \
                and offer is not None and await offer(nc):
            return None
        tag = f"[{reason}] " if reason else ""
        return await refuse(ctx, f"❌ action `{action.name}`: {tag}{message}")
    m = mgr.matches.get(m.id, m)
    notes: List[str] = []
    ex = _new_exchange(
        m, action, actor_id=actor_id, eff=eff_actor_id, target=target,
        args=args, answers=answers[used:], extra_ctx=extra_ctx, via=via,
        rider_mode=rider_mode, pout=pout,
        channel=str(getattr(ctx, "channel_key", "")), depth=0, notes=notes)
    m.reaction_stack.append(ex)
    env = _Env(ctx, mgr, m)
    env.out += notes
    if _open(env, ex["seq"], "before"):
        await env.flush()
        return await _announce(env)
    env.may_ask = ex["seq"] if pre is not None else None
    try:
        await _drive(env)
    except _BodyAsks:
        m = env.m
        _rollback_match(m, mgr, pre[0])
        m.hold_rewind(pre[2])
        m.history.rewind(pre[1])
        _restore_rng(m, pre[3])
        nc = getattr(ctx, "choice_needed", None)
        if nc is None or not await offer(nc):
            from action import choice_unasked_text
            await refuse(ctx, f"❌ action `{action.name}`: [needs_choice] "
                         + choice_unasked_text(
                             nc, bool(getattr(action, "private_choice",
                                              False))))


# ----------------------------------------------------------------------
# Actions a formula starts (#36: react points and the queue)
# ----------------------------------------------------------------------

def _body_less(action: Any) -> Optional[str]:
    """Why `action` can't be used as an action (a reaction with no body
    of its own runs only through !react), else None."""
    if getattr(action, "reaction", None) is not None and \
            not str(getattr(action, "body", "") or "").strip():
        return (f"`{action.name}` is a reaction: it runs through `!react` "
                f"while a reaction window offers it.")
    return None


def _sync(coro) -> Any:
    from action import _sync_dispatch_returning
    return _sync_dispatch_returning(coro)


# The refusals use_action reports itself ("↳ use_action ..."): the engine's,
# worded by its rules (formula.py).
_ENGINE_REFUSALS = ("forbidden", "immune", "target_tags", "target_condition",
                    "reaction", "condition", "target_source")


def _fail_line(m: Any, action: Any, why: Any) -> None:
    """A nested action's own fail() (its prepare's or its body's) prints
    as a typed one's does, `❌ action <name>: ...` (Y6: a nested prepare's
    message, and on the path without reactions a body's, went nowhere)."""
    if not (isinstance(why, tuple) and len(why) == 2):
        return
    reason, message = why
    if reason in _ENGINE_REFUSALS:
        return
    tag = f"[{reason}] " if reason else ""
    m.surface_log([f"❌ action `{action.name}`: {tag}{message}"])


def _plain_use(m: Any, mgr: Any, ctx: Any, action: Any, eid: str,
               target: Any, args: Dict[str, Any],
               why: str) -> Tuple[bool, Any]:
    """Run the action at once with no window (a formula outside any
    resolving step, or past reaction_depth_limit)."""
    from action import run_action, _BufferCtx
    buf = ctx if isinstance(ctx, _BufferCtx) else _BufferCtx.for_ctx(ctx)
    top = m._action_depth == 0
    ok, why_f = _sync(run_action(action, actor_id=eid, target=target,
                                 args=args, match=m, mgr=mgr, ctx=buf))
    if top and buf is not ctx and buf.out:
        m.surface_log(list(buf.out))
    if not ok:
        _fail_line(m, action, why_f)
    if ok and why:
        note = unoffered_note(m, action, eid, target, why)
        if note:
            m.surface_log([note])
    return ok, why_f


def formula_use(m: Any, mgr: Any, ctx: Any, action: Any, eid: str,
                target: Any, args: Dict[str, Any]) -> Tuple[Any, Any]:
    """use_action(): (result, why). The result is True / False as the
    action resolved or failed, or None while it waits on a window."""
    from action import REACT_STEP, REACT_ORIGIN
    depth, reactable = REACT_ORIGIN.get() or (0, True)
    try:
        limit = int(m.rules.get("reaction_depth_limit", 2))
    except (TypeError, ValueError):
        limit = 2
    step = REACT_STEP.get()
    if _body_less(action) is not None:
        # run_action refuses it without an exchange (L54).
        return _plain_use(m, mgr, ctx, action, eid, target, args, "")
    if not has_holders(m):
        return _plain_use(m, mgr, ctx, action, eid, target, args, "")
    if not reactable:
        return _plain_use(m, mgr, ctx, action, eid, target, args,
                          "its reaction isn't reactable")
    if depth > limit:
        return _plain_use(m, mgr, ctx, action, eid, target, args,
                          "reaction_depth_limit")
    if step is None:
        if m._action_depth > 0:
            return _plain_use(m, mgr, ctx, action, eid, target, args,
                              "formula")
        return _queue_use(m, mgr, ctx, action, eid, target, args, depth)
    return _point_use(m, mgr, ctx, action, eid, target, args, depth, step)


def _point_use(m: Any, mgr: Any, ctx: Any, action: Any, eid: str,
               target: Any, args: Dict[str, Any], depth: int,
               step: Dict[str, Any]) -> Tuple[Any, Any]:
    """An automatic react point: the action resolves here, inside the
    step, with the picks its windows got; a window not yet answered stops
    the step (ReactPointNeeded)."""
    from action import _BufferCtx
    k = step["counter"][0]
    step["counter"][0] += 1
    rec = (step.get("records") or {}).get(str(k)) or {}
    buf = ctx if isinstance(ctx, _BufferCtx) else _BufferCtx.for_ctx(ctx)
    ok, why, pout, target, _used = _sync(_prepare(
        buf, mgr, m, action, eid, target, args, [], None))
    if not ok:
        _fail_line(m, action, why)
        return False, why
    parent = _ex(m, step["seq"]) or {}
    notes: List[str] = []
    ex = _new_exchange(
        m, action, actor_id=eid, eff=eid, target=target, args=args,
        answers=[], extra_ctx=None, via=None, rider_mode=False, pout=pout,
        channel=str(getattr(buf, "channel_key", "")), depth=depth,
        notes=notes)
    ex["point"] = {"parent": step["seq"], "k": k,
                   "by": step.get("by") or parent.get("name", "")}
    m.reaction_stack.append(ex)
    env = _Env(buf, mgr, m, inline=True, rec=rec)
    env.out += notes
    try:
        _open(env, ex["seq"], "before")
        _sync(_advance(env, ex["seq"]))
    finally:
        _drop(env.m, ex["seq"])
    _sync(env.flush())
    return env.finished.get(ex["seq"]) == "resolved", None


def _queue_use(m: Any, mgr: Any, ctx: Any, action: Any, eid: str,
               target: Any, args: Dict[str, Any],
               depth: int) -> Tuple[Any, Any]:
    """An action a formula outside any action starts (a passive, a
    watcher): its window opens now and the formula carries on (None), or
    it waits its turn in the queue while another window is open."""
    from action import _BufferCtx
    if m.reaction_stack:
        # A bounded queue (X25: each queued action's prepare copies the
        # match, queue included, so a loop of use_action calls cost the
        # square of its length, and nothing bounded what it saved).
        try:
            limit = int(m.rules.get("reaction_queue_limit", 50))
        except (TypeError, ValueError):
            limit = 50
        if len(m.reaction_queue) >= limit:
            msg = (f"the reaction queue already holds "
                   f"{len(m.reaction_queue)} action(s) (reaction_queue_limit "
                   f"{limit}); `{action.name}` doesn't wait.")
            line = m.unit_tag(eid) + f"❌ action `{action.name}`: {msg}"
            # Once per command (L57: a loop of 4,000 calls printed 3,950
            # of these lines).
            from logic import FORMULA_LOG_SINK
            buf = m._runtime_buffer
            said = (buf.out if buf is not None
                    else FORMULA_LOG_SINK.get() or [])
            if line not in said:
                m.surface_log([line])
            return False, ("", msg)
    buf = _BufferCtx.for_ctx(ctx)
    ok, why, pout, target, _used = _sync(_prepare(
        buf, mgr, m, action, eid, target, args, [], None))
    if buf.out:
        m.surface_log(list(buf.out))
        buf.out.clear()
    if not ok:
        _fail_line(m, action, why)
        return False, why
    notes: List[str] = []
    ex = _new_exchange(
        m, action, actor_id=eid, eff=eid, target=target, args=args,
        answers=[], extra_ctx=None, via=None, rider_mode=False, pout=pout,
        channel=str(getattr(buf, "channel_key", "")), depth=depth,
        notes=notes)
    if notes:
        m.surface_log(notes)
    if m.reaction_stack:
        m.reaction_queue.append(ex)
        m.surface_log([f"⏳ {_action_line(m, ex)} waits: another reaction "
                       f"window is open, and its own opens after."])
        return None, None
    m.reaction_stack.append(ex)
    env = _Env(buf, mgr, m)
    opened = _open(env, ex["seq"], "before")
    if opened:
        _sync(env.flush())
        _sync(_announce(env))
    else:
        _sync(_drive(env))
    if buf.out:
        m.surface_log(list(buf.out))
    if ex["seq"] in env.finished:
        return env.finished[ex["seq"]] == "resolved", None
    return None, None


# ----------------------------------------------------------------------
# !react
# ----------------------------------------------------------------------

async def react_pick(ctx: Any, mgr: Any, m: Any, uid: str, requested: str,
                     tail: List[str], *, missing=None, missing_corpse=None,
                     map_of=None, select=None, missing_zone=None) -> None:
    from action import (lookup_action, parse_target, parse_args_tokens,
                        dedupe_targets, action_by_path, action_menu_path)
    ex = m.reaction_exchange
    st = (ex.get("units") or {}).get(uid)
    if st is None:
        raise VTTError(f"`{uid}` has no reaction to pick in this window.")
    if st.get("done"):
        raise VTTError(f"`{uid}` is done answering this window.")
    phase = ex["phase"]
    opts = available(m, ex, uid, phase)
    by_name: Dict[str, List[Any]] = {}
    match = action_by_path(opts, requested)
    for a, via in opts:
        by_name.setdefault(a.name, []).append((a, via))
    if match is None:
        found = lookup_action({k: [a for a, _v in v]
                               for k, v in by_name.items()},
                              requested, m.rules)
        if not found:
            # `pass` is always open to a unit still answering (W26: a typed
            # `pass.` listed the reactions without it).
            names = ", ".join(f"`{n}`" for n in by_name)
            choices = (f"{names} — or `pass`" if names else "`pass`")
            from logic import DidYouMean
            raise DidYouMean(f"`{uid}` can't pick `{requested}` now. It can "
                             f"pick: {choices}.", requested,
                             list(by_name) + ["pass"])
        if len(found) > 1:
            raise VTTError(f"`{uid}` has {len(found)} reactions named "
                           f"`{requested}`: name one by its path ("
                           + ", ".join(
                               f"`{action_menu_path(a, v, opts)}`"
                               for a, v in opts if any(a is f for f in found))
                           + ").")
        match = next((a, v) for a, v in opts if a is found[0])
    act, via = match
    answers = [t.split("=", 1)[1] for t in tail if t.startswith("answer=")]
    rest = [t for t in tail if not t.startswith("answer=")]
    target, remaining = parse_target(act.target_type, rest, m, uid,
                                     missing=missing,
                                     missing_corpse=missing_corpse,
                                     missing_zone=missing_zone,
                                     map_of=map_of,
                                     directions=act.direction_target,
                                     select=select)
    args = parse_args_tokens(remaining, act.default_arg)
    target, dup = dedupe_targets(act.target_type, target, act.name)
    _kept, refused = reaction_target_check(m, ex, uid, act, via, target,
                                           args)
    if refused:
        # Refused whole, list targets too: the pick records nothing and
        # the window stays open for another try.
        raise VTTError(f"`{uid}` can't pick `{act.name}` there: "
                       + _refused_text(act, refused, m, uid) + ".")
    why = source_refusal(m, uid, act, via, target)
    if why:
        # Taunt and fear (#497), judged at the pick the same way.
        raise VTTError(f"`{uid}` can't pick `{act.name}` there: {why}")
    _pick(m, ex, uid, act, via, phase, target=target, args=args,
          answers=answers)
    _refresh_done(m, ex)
    lines = ([dup] if dup else []) + [
        m.unit_tag(uid) + f"✋ {_name(m, uid)} picks `{act.name}`."]
    if not st.get("done"):
        more = available(m, ex, uid, phase)
        lines.append(m.unit_tag(uid) + "It can add: " + ", ".join(
            f"`!react {uid} {_pick_word(a, v, more)}`" for a, v in more)
            + f" — or `!react {uid} pass`.")
    await ctx.send("\n".join(lines))
    await maybe_close(ctx, mgr, m)


async def react_pass(ctx: Any, mgr: Any, m: Any, uid: str) -> None:
    ex = m.reaction_exchange
    st = (ex.get("units") or {}).get(uid)
    if st is None:
        raise VTTError(f"`{uid}` has nothing to answer in this window.")
    if st.get("done"):
        raise VTTError(f"`{uid}` is done answering this window.")
    st["done"] = True
    await ctx.send(m.unit_tag(uid) + f"🤚 {_name(m, uid)} passes.")
    await maybe_close(ctx, mgr, m)


async def react_skip(ctx: Any, mgr: Any, m: Any, why: str = "") -> None:
    ex = m.reaction_exchange
    for uid in waiting(ex):
        ex["units"][uid]["done"] = True
    await ctx.send(why or "⏭ The host closes the reaction window.")
    await _drive(_Env(ctx, mgr, m))


async def maybe_close(ctx: Any, mgr: Any, m: Any) -> None:
    m = mgr.matches.get(m.id, m)
    ex = m.reaction_exchange
    if ex is None:
        return
    _refresh_done(m, ex)
    if not waiting(ex):
        await _drive(_Env(ctx, mgr, m))


async def close_unanswered(ctx: Any, mgr: Any, m: Any) -> bool:
    """User call: a command that leaves nobody to answer the open window
    (its last undecided unit died, left the match or lost its reaction to
    a host tool or a hook) closes it, and the pending action resolves in
    that command, as after the last `!react`. The window used to stay
    open, holding `!turn next` and `!action`, until `!react skip` or its
    expiry. True when it closed one."""
    m = mgr.matches.get(m.id, m)
    ex = m.reaction_exchange
    if ex is None:
        return False
    before = waiting(ex)
    if not before:
        return False
    _refresh_done(m, ex)
    if waiting(ex):
        return False
    gone = [u for u in before
            if u not in m.entities or not m.entities[u].is_alive]
    who = (", ".join(_name(m, u) for u in before)
           + (" is" if len(before) == 1 else " are"))
    why = ("gone" if len(gone) == len(before)
           else "left with no reaction to give")
    await ctx.send(f"⏭ Nobody is left to answer the reaction window "
                   f"({who} {why}); it closes.")
    await _drive(_Env(ctx, mgr, m))
    return True


def expired(m: Any) -> bool:
    """Whether the open window has outlived reaction_window_expiry_seconds
    (counted from when it opened in this process; a window loaded from
    disk starts counting now)."""
    if m.reaction_exchange is None:
        return False
    try:
        limit = int(m.rules.get("reaction_window_expiry_seconds", -1))
    except (TypeError, ValueError):
        return False
    if limit < 0:
        return False
    if m._reaction_opened is None:
        m._reaction_opened = time.time()
        return False
    return time.time() - m._reaction_opened >= limit


async def settle_expiry(ctx: Any, mgr: Any, m: Any) -> None:
    """Close an expired window as skipped (the command running now resolves
    it; journaled as the state it leaves, since a replay can't tell
    time)."""
    if not expired(m):
        return
    js = JOURNAL_AS_STATE.get()
    if js is not None:
        js[0] = True
    await react_skip(ctx, mgr, m, "⌛ The reaction window ran out "
                     "(reaction_window_expiry_seconds); it closes as "
                     "skipped.")


# ----------------------------------------------------------------------
# The note on an unoffered action, reactions_used
# ----------------------------------------------------------------------

def unoffered_note(m: Any, act: Any, actor: str, target: Any,
                   why: str = "formula") -> Optional[str]:
    """A note for an action a formula started that opened no window (`why`:
    "formula", a formula inside an action outside any reaction step;
    "reaction_depth_limit"; or a reaction that isn't reactable) when a unit
    holds a reaction that would answer it (reacts_to, reacts_on;
    conditions aren't read)."""
    if not has_holders(m):
        return None
    affected = unit_targets(act.target_type, target_to_json(
        act.target_type, target))
    fake = {"actor": actor, "eff_actor": actor, "tags": list(act.tags),
            "affected": affected, "incoming": {}}
    for uid in _candidates(m):
        for a, _via in unit_reactions(m, m.entities[uid]):
            spec = a.reaction
            if spec.disabled or not (spec.before or spec.after):
                continue
            if uid == actor and not spec.self_trigger:
                continue
            try:
                if spec.reacts_to is not None and not tag_filter_matches(
                        list(act.tags), spec.reacts_to):
                    continue
            except VTTError:
                continue
            if spec.reacts_on == "target" and not _covered(
                    m, fake, uid, affected):
                continue
            if why == "reaction_depth_limit":
                return (f"ℹ️ `{act.name}` ran past reaction_depth_limit, so "
                        f"reactions to it weren't offered.")
            if why == "formula":
                return (f"ℹ️ `{act.name}` ran from a formula, so reactions "
                        f"to it weren't offered.")
            return (f"ℹ️ `{act.name}` ran from a reaction that isn't "
                    f"reactable, so reactions to it weren't offered.")
    return None


# The exchange whose picks are judged again at resolution (W25): while
# set, reactions_picked counts only the picks that already ran.
PICKS_RESOLVING: "contextvars.ContextVar[Optional[int]]" = \
    contextvars.ContextVar("PICKS_RESOLVING", default=None)


def reactions_picked_list(m: Any, eid: str, tag: Any = None,
                          fname: str = "reactions_picked_list") -> List[str]:
    """The names of the reactions `eid` picked for the action whose windows
    are open (the top of the stack, or the exchange resolving now), in pick
    order: every pick while windows are answered, the picks that already
    ran while the action resolves; refunded, skipped and failed ones left
    out. A reaction picked twice is listed twice."""
    seq = PICKS_RESOLVING.get()
    ex = _ex(m, seq) if seq is not None else m.reaction_exchange
    if ex is None:
        return []
    out: List[str] = []
    for p in ex.get("picks") or []:
        if p.get("unit") != eid or any(
                p.get(k) for k in ("refunded", "skipped", "failed")):
            continue
        if seq is not None and not p.get("ran"):
            continue
        if tag is not None:
            tags = p.get("tags")
            if tags is None:
                act = _find_action(m, eid, p.get("path"), p.get("via"))
                tags = list(act.tags) if act is not None else []
            try:
                if not tag_filter_matches(tags, tag):
                    continue
            except VTTError as err:
                raise VTTError(f"{fname}(tag=): {err}")
        out.append(str(p.get("name") or ""))
    return out


def reactions_picked(m: Any, eid: str, tag: Any = None) -> int:
    """How many reactions `eid` picked for the action whose windows are
    open (`reactions_picked_list`'s count)."""
    return len(reactions_picked_list(m, eid, tag, "reactions_picked"))


def reactions_used(m: Any, eid: str, since: str = "own_turn",
                   tag: Any = None) -> int:
    if since not in SINCE_WORDS:
        raise VTTError(f"reactions_used(since=): one of "
                       f"{', '.join(SINCE_WORDS)}, not {since!r}.")
    if since == "round" and (m.rules.get("turn_mode") == "atb"):
        raise VTTError("reactions_used(since='round'): ATB has no rounds; "
                       "use 'turn', 'own_turn' or 'ever'.")
    if since == "action" and m.reaction_exchange is None \
            and not m.reaction_seq:
        return 0
    cur_seq = (m.reaction_stack[-1].get("seq") if m.reaction_stack
               else m.reaction_seq)
    n = 0
    start = m.own_turn_at.get(eid, 0)
    for r in m.reaction_log:
        if r.get("unit") != eid:
            continue
        if since == "own_turn" and int(r.get("turn", 0)) < start:
            continue
        if since == "round" and int(r.get("round", 0)) != int(m.round_number):
            continue
        if since == "turn" and int(r.get("turn", 0)) != m.turns_elapsed:
            continue
        if since == "action" and r.get("seq") != cur_seq:
            continue
        if tag is not None:
            try:
                if not tag_filter_matches(r.get("tags") or [], tag):
                    continue
            except VTTError as err:
                raise VTTError(f"reactions_used(tag=): {err}")
        n += 1
    return n
