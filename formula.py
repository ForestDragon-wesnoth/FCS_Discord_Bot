"""
formula.py — Formula engine for the VTT.

================================================================================
OVERVIEW
================================================================================
Formulas are small, sandboxed snippets of Python-like code that can read and
write entity variables. They power:
  - $("...") substitution in command arguments (e.g. !ent hp hero "$(...)")
  - The !eval command, for ad-hoc inspection
  - The body of every passive — both entity-scoped and match-scoped global

Two evaluation modes are exposed:
  - eval_expression(src, ctx) -> value
      Parses src as a single expression. Used for $(...) substitution.
  - eval_program(src, ctx)    -> value | None
      Parses src as a sequence of statements. If the final statement is an
      expression, its value is returned; otherwise returns None. This is what
      passive formulas use.

Validation also has a public helper: validate_formula(src, mode="exec"), used
to catch malformed formulas at registration time rather than at fire time.

================================================================================
VARIABLE ACCESS
================================================================================
The only way to touch entity state is the magic `entity[X].path` form:

  entity[hero].hp                  reads `vars["hp"]` of entity with id "hero"
  entity[hero].inventory.sword     reads `vars["inventory"]["sword"]`
  entity[hero].hp = 30             writes 30 to `vars["hp"]`
  entity["rogue"].hp               same as entity[rogue].hp (string-literal id)

The X inside the brackets may be:
  - A bare identifier:      entity[hero]    (the literal entity id "hero")
  - A string literal:       entity["hero"]
  - One of the specials:
      entity[this]    or entity[current]   -> the entity whose turn it is now
      entity[self]                          -> the entity bound by the current
                                               frame (the passive's owner, or
                                               the target of a command). In an
                                               !eval call `self` is unbound.
  - Any other expression (DYNAMIC):  evaluated at runtime, its value used
    as the entity id. Examples:
      entity[entity[self].target_id].hp    -> read self's target_id var,
                                              then that entity's hp
      entity[nearest_entity(self, "hostile")].hp
      entity[eid].hp    inside a function whose parameter is `eid`
                        -> uses the value passed for eid (a bare identifier
                           is dynamic ONLY when it's a function parameter;
                           otherwise it stays a literal id, so existing
                           entity[goblin] references are unaffected)
    A dynamic index that doesn't evaluate to a string raises FormulaError.

Reading a path that does not exist raises FormulaError. There are no silent
defaults. If you need a default, write it explicitly: e.g.
  entity[self].hp = entity[self].hp + 5
will fail loudly if `hp` was never set — which is usually what you want.

Writing creates intermediate dicts as needed:
  entity[hero].inventory.bow.damage = 8
will produce `vars["inventory"] = {"bow": {"damage": 8}}` even if `inventory`
didn't previously exist.

================================================================================
OPERATORS AND BUILT-INS
================================================================================
Arithmetic:        +  -  *  /  //  %  **       (binary)
Unary:             +x   -x   not x
Comparison:        ==  !=  <  <=  >  >=
Boolean:           and  or  not
Ternary:           value_if_true if cond else value_if_false

Allowed functions:
  Core:      min, max, abs, round, int, float, str, len
  Lists:     sum(list), sorted(list, desc=False), any(list), all(list),
             count(list, value)   (membership needs no helper: `x in lst`)
  Loops:     range(stop) / range(start, stop[, step])   (counted loops),
             each(list_or_dict)   (a list's items or a dict's keys — the
             loop source for a list held in a local or a var)
  Math:      sqrt, floor, ceil, pow, clamp(v, lo, hi), sign
  Random:    random_int, random_string, roll("2d6+3")
  Geometry:  distance, angle, direction_to
  Areas:     cells_in_burst, cells_in_line, cells_in_cone, cells_in_rect
             (return lists of [x, y] cells ON the map; pair with len() OR
             iterate with a for-loop). clip_cells(cells) drops off-grid
             cells from a list built some other way.
  Spatial:   entities_within(eid, n, mode, relation),
             nearest_entity(eid, relation, mode)   (scan alive entities
             relative to a reference; relation = ""/"hostile"/"ally"/
             "same_team"/"attackable"),
             entities_in_area(x, y, n, mode)   (the coord-rooted twin —
             scans alive entities around a POINT, not an entity),
             entities_in_cone / entities_in_rect / entities_in_line_ignorelos
             (entity-returning twins of the cells_in_* shapes),
             entities_on_los (line, sight-aware, between-only),
             first_opaque (first terrain blocker as an (x,y) coord)
  Match-wide queries (no reference entity; all loopable):
             all_entities(),
             entities_with_status(name),
             entities_with_var(path)
  Teams:     is_same_team, is_hostile, is_part_of_team, is_attackable
  Groups:    group_has, group_size, group_add, group_remove,
             group_members(name)   (insertion-order id list; loopable),
             entity_groups(eid)   (reverse index: groups containing eid)
  Statuses:  status_has, status_has_path, status_get, status_set,
             status_del, status_add, status_remove   (dict-of-dicts:
             status_get raises on missing, *_add / *_remove / *_del
             return bool),
             status_names(eid)   (loopable list of active status names)
  Vars:      var_keys(eid, path="")   (loopable list of keys at a vars
             path; "" = top-level var names),
             var_has(eid, "path"),
             var_get(eid, "path")      (runtime-path equivalents of
             var_set(eid, "path", v)    entity[X].path — same semantics,
             var_del(eid, "path")       but the path is computed at
                                        runtime so iteration over
                                        var_keys works)
  Identity:  self_id, current_id  (bare identifiers `self`, `this`,
             `current` also work — bind to ctx.target / ctx.this as
             string ids, or to None when unbound)
  Tiles:     tile_get, tile_has, tile_set, tile_del, tile_clear,
             tile_keys(x, y)   (top-level keys in the tile's data dict),
             fire_tile_hook(x, y, hook_name, eid=None)
                                (programmatically fire a tile hook;
                                returns log-line count — useful for
                                chained-effect tiles and testing)
  Movement:  move_entity(eid, x, y)   (formula-side `!ent tp` — same
                                bounds/occupancy validation; fires
                                tile on_enter/on_exit/on_stop and
                                on_entity_moved; returns the new
                                (x,y) tuple),
             move_step(eid, direction)   (one-cell directional step;
                                returns True if it moved, False if
                                blocked — honors allow_diagonal_movement)
  Rules:     rule_get(name)   (read a system rule's effective value;
                                None for unknown names)
  User-defined: any function defined via `!func def` on the match (see
                "USER-DEFINED FUNCTIONS" below)

For-loops (CONSTRAINED form):
  for eid in entities_within(self, 3, "square_radius_distance", "hostile"):
      entity[eid].hp = entity[eid].hp - 5
  for (cx, cy) in cells_in_burst(5, 5, 1):
      tile_set(cx, cy, "burned", 1)
  for i in range(3):                     # count
      entity[target].hp = entity[target].hp - 4
  for item in each(entity[self].queue):  # a list var (or a dict's keys)
      ...
The iterable MUST be a direct call to a loopable function (e.g.
range, each, entities_within, group_members, cells_in_burst/line/cone/rect,
entities_in_area/line/cone/rect, clip_cells, and the introspection
helpers — see _LOOPABLE_FUNCS). The target may be a single name
(entity id / scalar) or a tuple of names (for coord unpacking). Total iterations across all loops in
one evaluation are bounded by the formula_loop_limit rule
(default 10000). `break` / `continue` work in the body; no `else:`. Loop
variables are in scope for the body (including as `entity[<var>]` indices).

Conveniences (_SugarTransformer): `T += v`, `x[i]` / `d['key']` read and
written (`entity[u].bag[0].n = 5`, `xs[-1] += 1`), f"...", `return`,
`a, b = value`, `name := value`; a lambda as the function of map_with /
filter_with / sort_by.

Everything else is rejected: list comprehensions, other lambdas, slices,
attribute access on non-entity values, imports, function definitions,
decorators, exception handling, while-loops, with-blocks, etc.

================================================================================
CONDITIONAL FLOW
================================================================================
Two forms of conditional are supported.

(1) Ternary expressions — preferred when picking a single value:

  entity[self].hp = entity[self].hp + (5 if entity[self].resting == "yes" else 2)

(2) if / elif / else statements — preferred when whole assignments differ:

  if entity[self].resting == "yes":
      entity[self].stamina = (entity[self].stamina + 10) * 2
  elif entity[self].resting == "light":
      entity[self].stamina = entity[self].stamina + 6
  else:
      entity[self].stamina = entity[self].stamina + 2

Both forms compose freely: ternaries can appear inside if-bodies, conditions
can be compound boolean expressions, ifs can nest:

  if entity[self].hp <= 0 and entity[self].revives > 0:
      entity[self].hp = entity[self].max_hp // 2
      entity[self].revives = entity[self].revives - 1

`elif` is just Python's `elif` — chain as many as needed. `else` is optional.
An `if` without an `else` simply does nothing on the false branch.

There is NO match/case statement; use an elif chain. There are NO local
variables; if you need an intermediate value, recompute it or use a ternary
inside a single assignment.

================================================================================
USER-DEFINED FUNCTIONS
================================================================================
Reusable formula functions are defined per-match with `!func def` and then
callable by name from any formula on that match (passive bodies, $()
substitution, !eval, tile hooks, and other functions). They are the
"named macro / formula library" mechanism.

  !func def mitigated raw,armor "max(raw - armor, 0)"
  !func def regen_amount missing "ceil(missing / 4)"

A function has a name, an ordered parameter list, and a body. The body is
a full formula program: it may have statements (including entity[X] writes
that take effect as side effects) and an optional trailing expression whose
value becomes the return value. A body ending on an if / elif / else
returns the trailing value of the branch that ran. A body with no trailing
expression returns None.

Inside the body:
  - parameter names are bound to the call's argument values, as plain
    identifiers (e.g. `raw`, `armor` above)
  - entity[self] / entity[this] / entity[current] resolve against the
    CALLER's context — functions are inline macros running in the caller's
    frame, not isolated. So a function called from a passive sees that
    passive's `self`.
  - other functions (built-in or user-defined) are callable, enabling
    composition and recursion. Recursion is bounded by the
    formula_function_recursion_limit rule (default 64) — exceeding it
    raises a FormulaError rather than blowing the stack.

NOTE: the entity[X] accessor takes X as a literal token (self/this/current
or an entity id), NOT as a variable — you cannot pass an entity id through
a parameter and write entity[param]. Target a specific entity with the
special tokens or a hardcoded id.

Functions are stored on the match (serialized with save/load) and can be
seeded from a GameSystem's function library at match creation. Manage them
with: !func def, !func remove, !func list, !func info.

Example — define damage math once, use it in many passives:

  !func def mitigated raw,armor "max(raw - armor, 0)"
  !passive add hero retaliate on_turn_start "entity[attacker].hp = entity[attacker].hp - mitigated(entity[self].thorns, entity[attacker].armor)"

================================================================================
TIPS AND COMMON PATTERNS
================================================================================
Clamp a value within bounds:
  entity[self].hp = min(max(entity[self].hp + 5, 0), entity[self].max_hp)

Conditional damage based on status:
  if entity[self].defending == "yes":
      entity[self].hp = entity[self].hp - max(entity[attacker].atk - 5, 0)
  else:
      entity[self].hp = entity[self].hp - entity[attacker].atk

Conditional self-heal in a passive (on_turn_start):
  if entity[self].hp < entity[self].max_hp:
      entity[self].hp = min(entity[self].hp + 3, entity[self].max_hp)

Multi-step assignment cascade:
  entity[self].turns_alive = entity[self].turns_alive + 1
  if entity[self].turns_alive >= 5:
      entity[self].state = "veteran"

Ternary inside a $() substitution token (note the outer quoting at the
command layer — required so the shell doesn't split on spaces):
  !ent hp hero "$(entity[self].max_hp if entity[self].blessed else entity[self].hp + 5)"

================================================================================
VAR HOOK CONTEXT
================================================================================
Formulas running inside a var-event hook (on_var_created, on_var_changed,
on_var_removed, on_var_written, or on_var_write_attempt) have access to
six extra identifiers, which are bound to None (or False, for was_clamped)
when the formula runs in any other context:

  changed_key      The dotted path of the var that fired this event, e.g.
                   "hp" or "inventory.sword.damage".
  old_value        Previous value at that path. None for on_var_created.
                   For on_var_removed on a subtree, this is the full removed
                   subtree as a dict, so a passive can inspect what was lost.
                   For on_var_write_attempt, this reflects the PRE-write
                   state (the attempt hasn't committed yet).
  new_value        New value at that path. None for on_var_removed. This is
                   the value actually stored — post-clamp if a clamp engaged.
                   For on_var_write_attempt, this is the proposed value the
                   write is ABOUT to store (the mutation hasn't happened
                   yet, but you can see what's coming).
  hook_name        One of "on_var_created", "on_var_changed",
                   "on_var_removed", or "on_var_write_attempt". Use this
                   inside an on_var_written catch-all to discriminate
                   between the sub-events. (It is never literally
                   "on_var_written" — that's a subscription name, not an
                   event kind. NOTE: on_var_written does NOT include
                   on_var_write_attempt events. Attempts are a separate
                   channel; subscribe to both if you want to audit all
                   write activity.)
  intended_value   The value the caller passed in BEFORE clamping. Equal to
                   new_value when no clamp engaged. For on_var_removed, this
                   is None (the caller intended absence). Use the difference
                   intended_value - new_value to compute overheal/overdamage
                   magnitudes.
  was_clamped      Boolean: True iff a clamp modified the value on this
                   event (intended_value != new_value). False when no clamp
                   engaged OR when the write used bypass_clamp at the
                   command layer (bypass is a deliberate override, not a
                   clamp engagement).

A note on on_var_write_attempt vs on_var_changed: the latter fires only
when the diff produces an event (i.e. the value actually changed). The
former fires for every write call. So a heal of 50 at full HP produces
NO on_var_changed event (since the clamped result equals the prior value,
diff is empty) — but it DOES produce an on_var_write_attempt event. Use
on_var_changed for "tell me when hp goes down/up"; use
on_var_write_attempt for "tell me about every heal/damage attempt
including ones that did nothing."

Typical patterns:

  Detect a particular item picked up (target="inventory" scope=children,
  on_var_created):
    if changed_key == "inventory.legendary_sword":
        entity[self].epic_quest_started = 1

  Track all HP losses (target="hp" scope=exact, on_var_changed):
    if new_value < old_value:
        entity[self].damage_taken_total = entity[self].damage_taken_total + (old_value - new_value)

  Track overheal magnitude (target="hp" scope=exact, on_var_changed):
    if was_clamped and intended_value > new_value:
        entity[self].overheal_total = entity[self].overheal_total + (intended_value - new_value)

  Track ALL wasted heal magnitude including heals at full HP (target="hp"
  scope=exact, on_var_write_attempt — fires regardless of whether the diff
  produces a change event):
    if intended_value > new_value:
        entity[self].wasted_heal = entity[self].wasted_heal + (intended_value - new_value)
    # Note: this also catches heals where intended<=old (no actual heal
    # attempted, just a write at-or-below current value). Filter further if
    # needed: `if intended_value > old_value and intended_value > new_value:`

  Generic write-logger (target="" scope=deep, on_var_written):
    entity[self].audit_log = entity[self].audit_log + "|" + hook_name + ":" + changed_key

Note: list literals aren't allowed in formulas, so accumulating multiple
values across passive firings is typically done via string concatenation
with a separator (see the audit_log example above).

================================================================================
OTHER EVENT-HOOK CONTEXTS
================================================================================
Beyond the var-event bindings, the engine fires three other event kinds
that pass extra identifiers via the same mechanism:

  on_entity_moved          fires after a tp / move_dirs / move_step /
                            move_entity. Bindings:
                              from_x, from_y   — old position
                              to_x, to_y       — new position
                              hook_name        — "on_entity_moved"

  on_status_added /        fires when a status appears / disappears /
  on_status_removed /      has data fields changed via set/del. Bindings:
  on_status_changed          status_name        — the affected status
                              old_value          — pre-change data dict
                                                   (None for added)
                              new_value          — post-change data dict
                                                   (None for removed)
                              hook_name          — the event kind

Tile time-hooks (on_round_start, on_round_end, on_turn_start, on_turn_end)
fire on each registered tile at the round/turn lifecycle moment.
Bindings: tile_x, tile_y (the firing tile's coords); hook_name. `self`
resolves to the currently-acting entity at the moment of fire (the
entity whose turn is current); if there isn't one, `self` is unbound and
a formula referencing it errors with the standard message.

================================================================================
SECURITY NOTES
================================================================================
Formulas run with __builtins__ disabled and a curated namespace. The AST is
walked and every node is checked against an explicit whitelist before any
code is compiled. Identifiers are restricted to the small set above plus
the internal __read/__write helpers injected by the transformer. There is
no path to import modules, open files, or escape the sandbox through normal
formula source. (Defensive note: a buggy formula that raises at runtime is
caught by the passive runner and reported as a "CRASHED" log line; sibling
passives still fire.)
"""
from __future__ import annotations
import ast
import gc
import functools
import inspect
import keyword as _pykeyword
import copy
import math
import itertools
import json
import re
import sys
import unicodedata
import contextvars
import contextlib
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
import random

from logic import Refusal, STORE_CLAMPS_KEY, store_clamp_key_error, parse_store_ref, CURRENT_WORKSPACE, PARTIAL_CACHE, _node_count, SECRET_RULES, TEMPLATE_MARKER, VTTError, NotFound, RESERVED_VAR_PATHS, reserved_var_path_error, reserved_path_meaning, COMMAND_VIEW, MAP_SETTING_RULES, map_setting_value, COMMAND_USER, JOURNAL_AS_STATE, MATCHES_SENT_UNITS, CROSS_MATCH_GUARD, MOVE_HOOK_DEPTH, move_hook_limit, _own_value, check_store_path, check_no_value_ancestor, checked_status_value, _coerce_number, VAR_TRACE, record_trace, tag_filter_matches, team_text, note_stored_tags, normalize_direction, parse_move_words, DIRECTION_VECTORS, prefab_read, prefab_read_names, FORMULA_RULES, FORMULA_HOLDING_RULES, FORMULA_TEXT_HIDDEN, size_number_ok, SIZE_LIMIT, VAR_READER as _VAR_READER, reader_template, private_templates_hidden, private_template_names, PRIVATE_REF_TEXT, jcopy, template_hidden, template_private_level, TEMPLATE_CREATOR_ONLY, template_route, ZONE_GRANT_KEY
from logic import segment_pieces as _segment_pieces
from logic import entry_bodies as _entry_bodies
from logic import held_arrivals as _held_arrivals
from logic import near_whole, whole_number, DataProxy, near_names
from logic import say_plain_text
from logic import by_name as _by_name, name_key
from logic import HOOK_SPENT, run_in_hook_chain
from logic import (FORMULAS_KEY, FormulaFunction, check_formula_args,
                   stored_formula)

# Every evaluation builds a namespace of closures that refer to each other,
# so only the garbage collector frees it. At Python's default (a collection
# every 700 new objects) one evaluation set off several, each rescanning the
# namespaces of the formulas it is nested in: a chain of nested hooks spent
# two thirds of its time there. One evaluation leaves a few thousand objects,
# so 10,000 collects every few evaluations.
if 0 < gc.get_threshold()[0] < 10000:
    gc.set_threshold(10000, *gc.get_threshold()[1:])

# One nested hook takes 11 to 17 Python frames (the write, the passive, its
# formula, a `!func` it calls). At Python's default of 1000 a chain ended
# after some 58 hooks, short of the recursion rules' own defaults (64), and
# sooner inside a replay or a batch. 3000 leaves the rules in charge; a 1 MB
# C stack holds several times that.
if sys.getrecursionlimit() < 3000:
    sys.setrecursionlimit(3000)


class FormulaError(VTTError):
    """Raised when a formula cannot be parsed or evaluated."""
    pass


def _mistake(err: "FormulaError") -> "FormulaError":
    """`err` marked as the formula's own mistake (a misspelt var, a write
    where formulas only read), which attempt() lets through."""
    err.mistake = True
    return err


def _is_refusal(ex: BaseException, builtins: "frozenset[Any]") -> bool:
    """Whether `ex`, raised by a call attempt() made, is a refusal: a
    built-in said no (or fail(), a cmd() line), also inside a `!func` the
    call ran. An error of the formula text itself (a misspelt var or name,
    a division by zero) isn't. `builtins`: the code objects of the
    namespace's built-in functions."""
    seen = 0
    err: Optional[BaseException] = ex
    while err is not None and seen < 20:
        seen += 1
        if getattr(err, "mistake", False) or not isinstance(err, VTTError):
            return False
        # The deepest formula code on the way: what it called raised.
        tb, code, after = err.__traceback__, None, None
        while tb is not None:
            if tb.tb_frame.f_code.co_filename.startswith("<formula"):
                code, after = tb, tb.tb_next
            tb = tb.tb_next
        if code is not None and (after is None or after.tb_frame.f_code
                                 not in builtins):
            return False
        err = err.__cause__
    return True


class _ReturnSignal(BaseException):
    """`return value` in a program (#324): unwinds to where the program
    runs (eval_program, a `!func` call), which takes `value` as the
    result. A BaseException, so no `except Exception` on the way turns
    it into an error."""

    def __init__(self, value: Any = None):
        super().__init__()
        self.value = value


def _raise_return(value: Any = None) -> None:
    raise _ReturnSignal(value)


def _line_note(exc: BaseException, src: str, filename: str,
               where: str = "") -> str:
    """#354: ` (line n: `text`)` for a runtime error of a multi-line body:
    the deepest frame of the body's compiled code in the exception's
    traceback, its line quoted from the source (only the number while
    formula text is hidden from the caller). Empty for a one-line body or
    an error raised before the body ran."""
    import traceback as _tb
    lines = (src or "").split("\n")
    if sum(1 for ln in lines if ln.strip()) < 2:
        return ""
    lineno = None
    for frame, ln in _tb.walk_tb(exc.__traceback__):
        if frame.f_code.co_filename == filename:
            lineno = ln
    if lineno is None or not 1 <= lineno <= len(lines):
        return ""
    if FORMULA_TEXT_HIDDEN.get():
        return f" ({where}line {lineno})"
    text = lines[lineno - 1].strip()
    if len(text) > 80:
        text = text[:77] + "..."
    return f" ({where}line {lineno}: `{text}`)"


_KEYWORD_DOT_RE = re.compile(r"\.\s*([A-Za-z_]\w*)")
_KEYWORD_ASSIGN_RE = re.compile(r"^\s*(?:for\s+)?([A-Za-z_]\w*)\s*(?:=(?!=)|\bin\b)")
_KEYWORD_ARG_RE = re.compile(r"[(,]\s*([A-Za-z_]\w*)\s*=(?!=)")


# The bindings whose attributes are keys of data.
_DATA_ROOTS = frozenset({"source", "args", "this_action", "incoming",
                         "this_passive", "this_passive_unit",
                         "this_hook_unit", "data", "c"})


def keyword_hint(text: str) -> str:
    """L118: the reason a line fails to parse when a Python keyword stands
    where a name goes (soft keywords such as `match` parse as names), with
    the way around it; "" when none does."""
    import keyword as _kw
    for m_ in _KEYWORD_DOT_RE.finditer(text):
        w = m_.group(1)
        if _kw.iskeyword(w):
            # What stands before the dot: a binding holding data reads its
            # key with get() (`source.yield`), a unit with var_get().
            base = re.search(r"([A-Za-z_][\w.]*)$", text[:m_.start()])
            if base and base.group(1).split(".")[0] in _DATA_ROOTS:
                return (f"`{w}` is a reserved word: read it with "
                        f"`get({base.group(1)}, '{w}')`")
            unit = re.search(r"entity\[\s*([^\[\]]+?)\s*\]\.([\w.]*)$",
                             text[:m_.end()])
            if unit:
                who, path = unit.groups()
                if re.fullmatch(r"[A-Za-z_]\w*", who) \
                        and who not in _ENTITY_TOKEN_NAMES \
                        and who not in HOOK_CONTEXT_NAMES:
                    who = "<unit>"
                return (f"`{w}` is a reserved word: read it with "
                        f"`var_get({who}, '{path}')`")
            return (f"`{w}` is a reserved word: read it with "
                    f"`var_get(<unit>, '{w}')` (`get(<dict>, '{w}')` for a "
                    f"nested key)")
    for m_ in _KEYWORD_ARG_RE.finditer(text):
        w = m_.group(1)
        if _kw.iskeyword(w):
            return f"`{w}` is a reserved word and can't name an argument"
    m_ = _KEYWORD_ASSIGN_RE.match(text)
    if m_ and _kw.iskeyword(m_.group(1)) and m_.group(1) not in (
            "for", "if", "elif", "while", "return", "not", "else"):
        return (f"`{m_.group(1)}` is a reserved word: name the variable "
                f"something else")
    return ""


def _syntax_error_text(e: SyntaxError, src: str) -> str:
    """L118: a syntax error with its line (as #354 names a runtime error's:
    only the number while formula text is hidden) and, when a reserved
    word caused it, the reason."""
    lines = (src or "").split("\n")
    lineno = getattr(e, "lineno", None)
    text = ""
    if isinstance(lineno, int) and 1 <= lineno <= len(lines):
        text = lines[lineno - 1]
    hint = keyword_hint(text) if text else ""
    out = f"Syntax error: {e.msg}"
    if text and sum(1 for ln in lines if ln.strip()) >= 2:
        if FORMULA_TEXT_HIDDEN.get():
            out += f" (line {lineno})"
        else:
            shown = text.strip()
            if len(shown) > 80:
                shown = shown[:77] + "..."
            out += f" (line {lineno}: `{shown}`)"
    if hint and not FORMULA_TEXT_HIDDEN.get():
        out += f". {hint}."
    return out


# #537: hints for the mistakes formulas from other languages bring (`&&`,
# `x++`, `a ? b : c`, `null`, `.length`, `=` in a condition) and for a
# unit's id written as a bare name. Read from the source with its string
# literals blanked, and only for the error each mistake causes.
_HINT_STRING_RE = re.compile(r"""'(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*\"""")
_NULL_WORDS = {"null": "none", "NULL": "none", "Null": "none",
               "undefined": "none", "nil": "none"}
_UNKNOWN_ID_RE = re.compile(r"Unknown identifier '(\w+)'")


def _code_only(src: str) -> str:
    """`src` with every string literal's inside blanked (quotes kept)."""
    return _HINT_STRING_RE.sub(
        lambda m: m.group(0)[0] + " " * (len(m.group(0)) - 2)
        + m.group(0)[-1], src or "")


def _known_unit(name: str, match: Any = None) -> bool:
    """`name` is the id of a unit (or a corpse) of `match`, else of any
    match of the command's server. One the running command's view can't
    see isn't one (the hint would confirm it is there)."""
    matches = [match] if match is not None else []
    if not matches:
        mgr = CURRENT_WORKSPACE.get()
        matches = list(getattr(mgr, "matches", {}).values()) if mgr else []
    for m in matches:
        try:
            pov = m.command_pov()
            e = m.entities.get(name)
            if e is not None and (pov is None or m.own_team_unit(e, pov)
                                  or m.entity_visible_to(name, pov)):
                return True
            c = m.find_corpse(name) if e is None else None
            if c is not None and (pov is None or m.corpse_visible_to(
                    name, c[2], c[0], c[1], pov, c[3])):
                return True
        except Exception:
            continue
    return False


# What to write in the place of Python that formulas don't have, by the
# node a "Disallowed syntax" refusal names.
_DISALLOWED_RE = re.compile(r"Disallowed syntax: (\w+)")
_LIST_BUILD_HINT = ("Build it with `map_with(items, lambda x: ...)`, "
                    "`filter_with(items, lambda x: ...)` or a `for` loop.")
_DISALLOWED_HINTS = {
    "Is": "Compare with `==`: `x == 3`.",
    "IsNot": "Compare with `!=`: `x != 3`.",
    "While": "Loop with `for i in range(n):`; `break` ends it.",
    "ListComp": _LIST_BUILD_HINT, "SetComp": _LIST_BUILD_HINT,
    "DictComp": _LIST_BUILD_HINT, "GeneratorExp": _LIST_BUILD_HINT,
    "Set": "Write a list: `[1, 2]`.",
    "FunctionDef": "A function is defined with `!func def`.",
    "Import": "`!help functions` lists what a formula can call.",
    "ImportFrom": "`!help functions` lists what a formula can call.",
    "Delete": "A var goes with `var_del(eid, 'path')`, a list's item with "
              "`remove_at(items, i)`.",
    "BitAnd": "Write `and` for `&`.", "BitOr": "Write `or` for `|`.",
    "BitXor": "A power is `x ** 2`.", "Invert": "Write `not x` for `~x`.",
    "AnnAssign": "Write `x = 3`, without the type.",
    "Raise": "An action stops with `fail('why')`.",
    "Try": "Test first (`exists(eid)`, `var_has(eid, 'path')`), or read "
           "with a default (`get(d, 'key', 0)`).",
    "Starred": "Pass the list itself.",
}
# Signs a phone or a paste brings, and what formulas write.
_TYPED_SIGNS = {"\u2265": ">=", "\u2264": "<=", "\u2260": "!=",
                "\u00d7": "*", "\u00f7": "/", "\u2212": "-",
                "\u2013": "-", "\u2014": "-", "\u00b2": "** 2",
                "\u201c": "'", "\u201d": "'", "\u2018": "'",
                "\u2019": "'"}
_METHOD_HINTS = {
    "append": "A list grows with `xs = xs + [x]`.",
    "extend": "A list grows with `xs = xs + ys`.",
    "insert": "Write `insert_at(xs, i, x)` for `xs.insert(i, x)`.",
    "pop": "Write `remove_at(xs, i)`, which gives the shorter list.",
    "remove": "Write `remove_at(xs, index_of(xs, x))`, which gives the "
              "shorter list.",
    "index": "Write `index_of(xs, x)` for `xs.index(x)`.",
    "sort": "Write `sorted(xs)`, which gives the sorted list.",
    "update": "Write `merge(a, b)`, which gives the merged dict.",
    "format": "Write `fmt(text, ...)` or an f'...' text.",
}


# What to write for a function name the engine doesn't have, by the names
# people try first (the words other engines, languages and tables use). A
# value is code ("Write `code`."), or a sentence when it starts with a
# capital. Every function named in it must exist (`_check_func_refs`).
_FUNC_REFS: Dict[str, str] = {}


def _func_refs(names: str, text: str) -> None:
    for w in names.split():
        _FUNC_REFS[w] = text


_func_refs("neighbors neighbours neighbor_cells neighbour_cells "
           "adjacent_cells cells_around",
           "cells_in_burst(x, y, 1)")
_func_refs("cells_within cells_in_radius cells_in_range circle_cells "
           "cells_in_circle circle burst radius", "cells_in_burst(x, y, r)")
_func_refs("line_cells cells_on_line line", "cells_in_line(x1, y1, x2, y2)")
_func_refs("is_adjacent adjacent is_next_to next_to",
           "entity_distance(a, b) <= 1")
_func_refs("get_distance dist distance_to dist_to entity_dist unit_distance "
           "distance_between",
           "Between units it is `entity_distance(a, b)`, between cells "
           "`distance(x1, y1, x2, y2)`.")
_func_refs("damage hit hurt take_damage do_damage deal_damage_to "
           "inflict_damage apply_damage damage_unit",
           "deal_damage(eid, amount)")
_func_refs("restore heal_unit restore_hp apply_heal", "heal(eid, amount)")
_func_refs("get_hp hp", "entity[eid].hp")
_func_refs("set_hp", "entity[eid].hp = n")
_func_refs("add_hp", "entity[eid].hp += n")
_func_refs("apply_status set_status give_status inflict_status "
           "add_condition apply_condition apply_effect add_effect",
           "status_apply(eid, name, level=1, duration=3)")
_func_refs("add_status", "status_apply(eid, name, level=1, duration=3)")
_func_refs("remove_status clear_status del_status delete_status "
           "remove_condition remove_effect", "status_remove(eid, name)")
_func_refs("has_status has_condition has_effect", "status_has(eid, name)")
_func_refs("get_status", "A status's level is `status_level(eid, name)`, a "
           "field of it `status_get(eid, name, path)`.")
_func_refs("has_tag", "unit_has_tag(eid, 'undead')")
_func_refs("get_tags tags", "unit_tags(eid)")
_func_refs("add_tag", "A unit's own tags are the list in its `tags` var: "
           "`entity[eid].tags = var_get(eid, 'tags', []) + ['fire']`.")
_func_refs("remove_tag", "A unit's own tags are the list in its `tags` var; "
           "`remove_at(list, index_of(list, 'fire'))` gives it without one.")
_func_refs("move move_to teleport tp move_unit set_position",
           "move_entity(eid, x, y)")
_func_refs("walk step", "move_step(eid, 'right')")
_func_refs("push push_unit knockback shove knock_back",
           "push_entity(eid, 'right', n)")
_func_refs("pull pull_unit drag", "pull_entity(eid, x, y, n)")
_func_refs("swap swap_units swap_places", "swap_entities(a, b)")
_func_refs("spawn spawn_unit spawn_entity create_entity create_unit "
           "summon_unit spawn_template add_entity add_unit",
           "summon_template(name, x, y)")
_func_refs("kill_unit kill_entity die", "kill(eid)")
_func_refs("despawn delete_entity remove_unit delete_unit destroy",
           "`remove_entity(eid)` takes a unit off the board, `kill(eid)` "
           "kills it.")
_func_refs("is_dead dead", "not is_alive(eid)")
_func_refs("alive", "is_alive(eid)")
_func_refs("get_var var getvar", "entity[eid].path, or var_get(eid, 'path')")
_func_refs("set_var setvar", "entity[eid].path = value, or "
           "var_set(eid, 'path', value)")
_func_refs("has_var", "var_has(eid, 'path')")
_func_refs("del_var delete_var unset_var remove_var clear_var",
           "var_del(eid, 'path')")
_func_refs("random", "`random_int(lo, hi)` is a random whole number, "
           "`chance(25)` true 25% of the time, `pick(list)` a random item.")
_func_refs("rand randint random_number randrange rand_int random_range",
           "random_int(lo, hi)")
_func_refs("dice roll_die rolldice rolls dice_roll", "roll('1d6')")
_func_refs("choice random_choice random_pick random_item pick_random sample "
           "random_element", "pick(list)")
_func_refs("message echo announce notify tell print_line printf println "
           "send output write chat send_message", "say(text)")
_func_refs("log_event add_log", "log(message)")
_func_refs("get_team team team_of", "entity[eid].team")
_func_refs("name_of unit_name entity_name get_name display_name name "
           "get_unit_name", "entity[eid].name")
_func_refs("zones_with_def zones_with_definition zones_of zones_of_def "
           "zones_by_def zones_named", "zone_names(definition='mine')")
_func_refs("is_part is_body_part", "part_of(eid) != ''")
_func_refs("is_multi_tile", "footprint_width(eid) * footprint_height(eid) > 1")
_func_refs("set_team change_team", "entity[eid].team = 'red'")
_func_refs("same_team", "is_same_team(a, b)")
_func_refs("is_enemy is_foe is_hostile_to hostile", "is_hostile(a, b)")
_func_refs("is_ally is_friend is_friendly allied", "is_same_team(a, b)")
_func_refs("enemies foes enemies_within enemies_in_range hostiles",
           "entities_within(eid, n, relation='hostile')")
_func_refs("allies friends allies_within allies_in_range",
           "entities_within(eid, n, relation='ally')")
_func_refs("nearest_enemy closest_enemy nearest_hostile",
           "nearest_entity(eid, 'hostile')")
_func_refs("nearest_ally closest_ally", "nearest_entity(eid, 'ally')")
_func_refs("closest nearest find_nearest nearest_unit closest_unit "
           "closest_entity", "nearest_entity(eid)")
_func_refs("units all_units entities get_entities get_units unit_list "
           "entity_list", "all_entities()")
_func_refs("count_units unit_count", "len(all_entities())")
_func_refs("current_unit active_unit current_turn whose_turn "
           "current_entity active_entity", "current_id()")
_func_refs("turn get_turn turn_count turn_number turn_num",
           "turns_elapsed()")
_func_refs("get_round round_num current_round", "round_number()")
_func_refs("time now", "`round_number()` is the round, `turns_elapsed()` "
           "counts turns.")
_func_refs("next_turn turn_end pass_turn finish_turn", "end_turn()")
_func_refs("skip_turn", "A status with `skips_turn` true makes its bearer "
           "miss its turns; `end_turn()` ends the turn under way.")
_func_refs("extra_turn give_turn add_turn", "grant_turn(eid)")
_func_refs("round_down trunc truncate", "floor(x)")
_func_refs("round_up ceiling", "ceil(x)")
_func_refs("avg average mean", "sum(xs) / len(xs)")
_func_refs("median", "sorted(xs)[len(xs) // 2]")
_func_refs("mod modulo", "a % b")
_func_refs("length count_items", "len(list)")
_func_refs("sort order_by", "sorted(list), or sort_by(list, lambda x: ...)")
_func_refs("filter", "filter_with(list, lambda x: ...)")
_func_refs("map", "map_with(list, lambda x: ...)")
_func_refs("foreach", "for x in each(list):")
_func_refs("enumerate", "`for i in range(len(xs)):` counts them, `xs[i]` "
           "reads one.")
_func_refs("append push_list add_to_list extend", "xs = xs + [x]")
_func_refs("pop", "remove_at(list, i)")
_func_refs("insert", "insert_at(list, i, value)")
_func_refs("contains in_list includes", "x in list")
_func_refs("has", "`x in list` for a list, `var_has(eid, 'path')` for a var.")
_func_refs("index find", "index_of(list, value)")
_func_refs("format", "f'{hits} hits', or fmt(text, ...)")
_func_refs("concat", "str(a) + str(b)")
_func_refs("substring substr", "slice(text, start, end)")
_func_refs("trim", "strip(text)")
_func_refs("starts_with", "startswith(text, prefix)")
_func_refs("ends_with", "endswith(text, suffix)")
_func_refs("schedule_in delay after timer wait later set_timeout",
           "schedule(delay, body)")
_func_refs("emit_event fire trigger dispatch fire_event raise_event "
           "trigger_event send_event", "emit(name)")
_func_refs("facing get_facing", "facing_of(eid)")
_func_refs("look_at face turn_to face_to", "face_toward(eid, target)")
_func_refs("direction get_direction", "direction_to(x1, y1, x2, y2)")
_func_refs("angle_to get_angle", "angle(x1, y1, x2, y2)")
_func_refs("los line_of_sight has_line_of_sight check_los",
           "has_los(x1, y1, x2, y2)")
_func_refs("visible is_visible sees can_see_unit can_see_entity",
           "target in visible_entities(eid)")
_func_refs("tile get_tile tile_at", "`tile_get(x, y, 'key')` reads a tile's "
           "data, `tile_template_of(x, y)` names its template.")
_func_refs("set_tile place_tile", "tile_place(template, x, y)")
_func_refs("zone_at get_zone get_zones", "zones_at(x, y)")
_func_refs("unit_at entity_at who_is_at get_unit_at get_entity_at "
           "unit_on_cell", "cell_entity(x, y)")
_func_refs("is_occupied occupied cell_occupied", "cell_entity(x, y) != ''")
_func_refs("is_free is_empty cell_free is_cell_free", "cell_entity(x, y) == ''")
_func_refs("is_blocked blocked is_passable passable is_walkable",
           "cell_blocked(eid, x, y)")
_func_refs("can_move can_move_to can_stand_at", "fits_at(eid, x, y)")
_func_refs("path find_path path_to pathfind get_path",
           "The engine has no route finder; `raycast(x1, y1, x2, y2)` "
           "tests a straight line.")
_func_refs("use use_item", "use_action(eid, 'name')")
_func_refs("give_item add_item", "item_add(eid, 'inv.potion', 1)")
_func_refs("take_item remove_item", "item_consume(eid, 'inv.potion', 1)")
_func_refs("has_item", "var_has(eid, 'inv.potion')")
_func_refs("item_count count_item", "var_get(eid, 'inv.potion.amount', 0)")
_func_refs("equip", "var_move(eid, 'bag.sword', eid, 'equipped.sword')")
_func_refs("unequip", "var_move(eid, 'equipped.sword', eid, 'bag.sword')")
_func_refs("choose_one ask prompt pick_one menu input",
           "`choose(prompt, options)` asks, in an action's own programs.")
_func_refs("cooldown set_cooldown reset_cooldown", "An action's `cooldown` "
           "field starts one; `action_set(eid, 'name', 'cooldown_left', n)` "
           "writes what is left of it.")
_func_refs("get_stat with_mods get_modified_stat stat",
           "apply_mods(eid, 'attack', base)")
_func_refs("modifiers mods get_mods", "list_mods(eid, 'attack')")
_func_refs("win end_match game_over victory end_game win_game",
           "declare_winner(team, reason)")
_func_refs("type isinstance typeof",
           "`is_number(x)`, `is_text(x)`, `is_list(x)` and `is_dict(x)` "
           "test a value.")
_func_refs("dict", "{'key': value}")
_func_refs("list tuple", "`[a, b]` is a list, `keys(d)` a dict's keys; "
           "range() gives a list already.")
_func_refs("set", "unique(list)")
_func_refs("bool", "x != 0")
_func_refs("divmod", "`a // b` is the whole part, `a % b` the rest.")

# The words of a function name that mean the same.
_FUNC_WORDS = {"unit": "entity", "units": "entities", "enemy": "hostile",
               "target": "entity", "square": "cell", "squares": "cells"}


def function_ref_text(name: str) -> str:
    """What to write for the unknown function `name` ("Write `...`."), or
    ""."""
    low = str(name).lower()
    m_ = re.fullmatch(r"(?:roll_?)?(\d*)d(\d+)", low)
    if m_:
        return f"Write `roll('{m_.group(1) or 1}d{m_.group(2)}')`."
    ref = _FUNC_REFS.get(low)
    if ref is None:
        return ""
    if ref[0] == "`" or (ref[0].isupper() and ref.endswith(".")):
        return ref
    return "Write " + " or ".join(
        f"`{part}`" for part in ref.split(", or ")) + "."


def near_functions(name: str, pool: Any) -> List[str]:
    """Up to three names of `pool` close to the unknown function `name`:
    the ones made of the same words in another order or with one more
    (`get_corpse_var`, `corpse_var`), then by spelling."""
    import difflib as _difflib
    words = lambda n: frozenset(
        _FUNC_WORDS.get(w, w) for w in str(n).lower().split("_")
        if w and w != "get")
    mine = words(name)
    pool = sorted(set(pool))
    same = []
    if mine:
        for cand in pool:
            theirs = words(cand)
            if theirs == mine or (len(mine) > 1 and mine < theirs):
                same.append((len(theirs), cand))
    hits = [c for _n, c in sorted(same)]
    for c in _difflib.get_close_matches(str(name), pool, n=3, cutoff=0.6):
        if c not in hits:
            hits.append(c)
    return hits[:3]


# Words people write for the unit a formula is about.
_SELF_WORDS = frozenset({"me", "myself", "my", "caster", "user", "holder",
                         "bearer", "wielder", "character", "player", "pc"})
# Hook bindings that hold a unit's id.
_UNIT_BINDINGS = frozenset({"actor", "target", "attacker", "defender",
                            "healer", "killer", "victim", "rider", "vehicle",
                            "giver", "other", "record_holder",
                            "healing_giver", "healing_receiver"})
_FUNC_AS_VALUE_RE = re.compile(
    r"instances of '\w+' and '\w+'|unsupported operand type|"
    r"object is not subscriptable|not iterable")


def _var_words(match: Any) -> "frozenset[str]":
    """The names the match's rules give the engine's vars (hp, team, ...),
    x, y and name included."""
    return frozenset({"x", "y", "name"} | {
        str(match.rules.get(r, "")) for r in
        ("hp_var", "max_hp_var", "turnorder_var", "team_var",
         "footprint_width_var", "footprint_height_var", "size_num_var")})


def mistake_hints(src: str, msg: str, mode: str = "exec",
                  match: Any = None) -> List[str]:
    """The hints (#537) for formula `src` failing with `msg`. `mode` "action"
    is a program that knows `args`, `source` and the like."""
    acting, mode = mode == "action", "exec" if mode == "action" else mode
    code = _code_only(src)
    out: List[str] = []
    miss = re.search(r"[Uu]nknown entity id '([^']+)'|Entity '([^']+)' not "
                     r"found", msg)
    if miss and match is not None:
        # `var_get('gold', 'match')`: the unit (or store) given second.
        word = miss.group(1) or miss.group(2)
        call = re.search(r"\b(\w+)\(\s*(['\"])" + re.escape(word)
                         + r"\2\s*,\s*(?:(self|this|current)\b"
                         r"|(['\"])([^'\"]+)\4)", src)
        second = call and (call.group(3) or call.group(5))
        if second and (call.group(3) or second in match.entities
                       or parse_store_ref(second) is not None):
            store = " or store" if "var" in call.group(1) else ""
            form = _call_form(call.group(1)) or (
                f"{call.group(1)}({second}, {word!r}, ...)")
            out.append(f"The unit{store} comes first: `{form}`.")
    if "syntax" in msg.lower():
        pairs = []
        if "&&" in code:
            pairs.append("`and` for `&&`")
        if "||" in code:
            pairs.append("`or` for `||`")
        if re.search(r"(?<![!<>=\w)\]'\"])!\s*[\w(\[]", code) \
                or re.search(r"(?:^|[\s(,=])!(?!=)", code):
            pairs.append("`not x` for `!x`")
        if pairs:
            out.append("Write " + ", ".join(pairs) + ".")
        inc = re.search(r"([\w\[\]\.]+)\s*(\+\+|--)\s*(?:$|[\n;)])", code,
                        re.M)
        if inc:
            v, op = inc.group(1), inc.group(2)
            out.append(f"Write `{v} {op[0]}= 1` for `{v}{op}`.")
        if "?" in code and ":" in code:
            out.append("Write `b if a else c` for `a ? b : c`.")
        die = re.search(r"(?<!\w)\d*d\d+(?!\w)", code)
        if die and "decimal literal" in msg:
            out.append(f"Dice are text: `roll('{die.group(0)}')`.")
        for bad, good in ((r"=<", "<="), (r"=>", ">="), (r"<>", "!="),
                          (r"===", "==")):
            if re.search(re.escape(bad), code):
                out.append(f"Write `{good}` for `{bad}`.")
        decl = re.search(r"^\s*(var|let|const|local|int|float|string|set)\s+"
                         r"([A-Za-z_]\w*)\s*=(?!=)", code, re.M)
        if decl:
            out.append(f"A value is named without a word in front: "
                       f"`{decl.group(2)} = ...`.")
        if re.search(r"\b(?:if|elif|else|for)\b[^\n:{]*\{", code):
            out.append("A block opens with `:`, its lines indented: "
                       "`if a > 3:\\n  say('big')`.")
        if re.search(r"\d\s*%(?!\s*[\w(])|\d\s*%\s+of\b", code):
            out.append("`%` gives the rest of a division; 50% of x is "
                       "`x * 0.5`.")
        if "$" in code:
            out.append("A formula reads a var without a `$`: "
                       "`entity[self].hp`.")
        if "unexpected indent" in msg:
            out.append("That line has more spaces in front than its block.")
        cond = re.search(r"^\s*(?:if|elif)\b[^\n:]*?\s+then\b", code, re.M)
        if cond and not re.search(r"\belse\b", code):
            out.append("An `if` ends with `:`, what it does goes on the next "
                       "line: `if a > 3:\\n  say('big')`.")
        elif re.search(r"\bthen\b", code) or re.search(
                r"^\s*if\b[^\n]*:[^\n]*\S[^\n]*\b(?:else|elif)\b", code, re.M):
            out.append("`else` starts a line of its own (`if a:\\n    "
                       "...\\nelse:\\n    ...`), or write `b if a else c`.")
        elif re.search(r";\s*(?:for|if)\b[^\n]*:", code):
            out.append("A `for` or an `if` starts a line of its own: a line "
                       "break (`\\n`) in place of the `;` before it.")
        elif re.search(r"^\s*for\b[^\n:]*$", code, re.M):
            out.append("A `for` ends with `:`, what it does goes on the "
                       "next line: `for i in range(3):\\n  say(i)`.")
        signs = [(c, w) for c, w in _TYPED_SIGNS.items() if c in code]
        if signs and "invalid character" in msg:
            out.append("Write " + ", ".join(
                f"`{w}` for `{c}`" for c, w in signs) + ".")
        if "line continuation character" in msg and "\\" in code:
            out.append("Drop the `\\`: no character of a formula needs one "
                       "in front.")
        if "f-string" in msg:
            out.append("Inside the `{...}` of an f'...' text, quotes must "
                       "be the other kind: `f'{get(d, \"hp\")}'`.")
        if mode == "eval" and re.search(r"(?<![=!<>:+\-*/%])=(?!=)", code):
            out.append("A condition compares with `==`; `=` stores a "
                       "value.")
    dis = _DISALLOWED_RE.match(msg)
    if dis and dis.group(1) in _DISALLOWED_HINTS:
        out.append(_DISALLOWED_HINTS[dis.group(1)])
    m_ = _UNKNOWN_ID_RE.search(msg)
    if m_:
        word = m_.group(1)
        if word in _NULL_WORDS:
            out.append(f"Write `none` for `{word}`.")
        elif word.lower() in ("true", "false", "none"):
            out.append(f"Write `{word.lower()}` for `{word}`.")
        elif word == "match":
            out.append("A match var is read `match.<var>`, or "
                       "`match_var_get('<path>')`.")
        elif _known_unit(word, match) and re.search(
                rf"(?<![\w.\]]){re.escape(word)}\.\w", code):
            out.append(f"`{word}.<var>` is written `entity[{word}].<var>`.")
        elif _known_unit(word, match):
            out.append(f"`{word}` is a unit: write it in quotes "
                       f"(`'{word}'`) where a function takes a unit, or "
                       f"`entity[{word}].<var>` for its vars.")
        elif word.lower() in _SELF_WORDS:
            out.append(f"The unit a formula is about is `self`: "
                       f"`entity[self].hp`.")
        elif match is not None and word in _var_words(match):
            out.append(f"A unit's var is read `entity[self].{word}`.")
        elif function_ref_text(word):
            out.append(function_ref_text(word).replace(
                "entity[eid]", "entity[self]"))
        elif re.search(rf"[(,]\s*{re.escape(word)}\s*[,)]", code):
            out.append(f"A name or a text goes in quotes: `'{word}'`.")
    fn = "function" in msg and _FUNC_AS_VALUE_RE.search(msg)
    if fn:
        for w in dict.fromkeys(re.findall(
                r"(?<![\w.\]])([a-z_]\w*)\b(?!\s*[(=\w])", code)):
            if w in _ALLOWED_FUNCS or w in _MATCH_FUNC_NAMES:
                extra = {"round": " The round is `round_number()`."}.get(w, "")
                out.append(f"`{w}` is a function: call it, "
                           f"`{_call_form(w) or w + '()'}`.{extra}")
                break
    if "can only concatenate str" in msg:
        out.append("Text and a number join in an f'...' text "
                   "(`f'hp {entity[self].hp}'`) or with `str(x)`.")
    if "can only concatenate list" in msg:
        out.append("A list grows with a list: `xs + [x]`.")
    if "NoneType" in msg and "unsupported operand" in msg:
        out.append("One of the values is None: what it was read from gave "
                   "nothing. A default helps: `get(d, 'key', 0)`.")
    if msg.startswith("Variable 'vars.") and "match.vars." in code:
        path = re.match(r"Variable 'vars\.([^']+)'", msg)
        if path:
            out.append(f"A match var is read `match.{path.group(1)}`.")
    call = re.search(r"([\w\])\"'])\.([a-z]\w*)\(", code)
    if call and msg.startswith(("Attribute access is only allowed",
                                "Only direct function calls")):
        meth = call.group(2)
        if meth in _METHOD_HINTS:
            out.append(_METHOD_HINTS[meth])
            return out
        if meth in _ALLOWED_FUNCS or meth in _MATCH_FUNC_NAMES:
            out.append(f"`{meth}` is a function: `{meth}(x, ...)` for "
                       f"`x.{meth}(...)`.")
            return out
        if meth in _FUNC_REFS:      # random.choice(xs)
            out.append(function_ref_text(meth))
            return out
    if msg.startswith("Attribute access is only allowed"):
        if re.search(r"\.length\b", code):
            out.append("Write `len(x)` for `x.length`.")
        dot = re.search(r"(?<![\w.])entity\.(\w+)\.(\w+)", code)
        if dot:
            out.append(f"`entity.{dot.group(1)}.{dot.group(2)}` is written "
                       f"`entity[{dot.group(1)}].{dot.group(2)}`.")
            return out
        paren = re.search(r"(?<![\w.])entity\(\s*(['\"]?)([^()]*?)\1\s*\)"
                          r"\.(\w+)", src)
        if paren:
            out.append(f"`{paren.group(0)}` is written "
                       f"`entity[{paren.group(2)}].{paren.group(3)}`.")
            return out
        for w in dict.fromkeys(re.findall(r"(?<![\w.\]])(\w+)\.\w", code)):
            if w in _SELF_WORDS and not re.search(
                    rf"^\s*(?:for\s+)?{re.escape(w)}\s*(?:=(?!=)|in\b)", code,
                    re.M):
                out.append("The unit a formula is about is `self`: "
                           "`entity[self].hp`.")
                break
            if w in _ENTITY_TOKEN_NAMES or w in _UNIT_BINDINGS \
                    and w not in _ACTION_BINDING_NAMES:
                out.append(f"`{w}.<var>` is written `entity[{w}].<var>`.")
                break
            if _known_unit(w, match):
                out.append(f"`{w}.<var>` is written `entity[{w}].<var>`.")
                break
            if w in _ACTION_BINDING_NAMES and acting:
                continue
            if w in _ACTION_BINDING_NAMES:
                out.append(f"`{w}` is known in an action's own programs "
                           f"only: hand what it holds over as an argument.")
                break
            if w == "data":
                # `data.open` is how a look or an effect condition reads it.
                key = re.search(r"(?<![\w.\]])data\.(\w+)", code)
                k = key.group(1) if key else "<key>"
                out.append(f"`data` is bound in `looks` and sprite effect "
                           f"conditions. Elsewhere a zone's data is read "
                           f"`zone_get(zone_name, '{k}', none)`, a tile's "
                           f"`tile_get(tile_x, tile_y, '{k}', none)`; a "
                           f"dict in a local `data`, `data['{k}']`.")
                break
            if not w[0].isdigit() and w not in ("entity", "match"):
                out.append(f"A dict in `{w}` is read `{w}['<key>']` (or "
                           f"`get({w}, '<key>')`); a unit's var, "
                           f"`entity[{w}].<var>`.")
                break
        given = re.search(r"[)\]]\.([A-Za-z_]\w*)", code)
        if not out and given:
            out.append(f"A dict an expression gives is read with "
                       f"`['{given.group(1)}']` after it "
                       f"(`last_damage(self)['attacker']`); a unit it gives "
                       f"stands in the brackets: "
                       f"`entity[nearest_entity(self)].hp`.")
    return out


def _missing_var_hint(eid: str, path: str, msg: str, match: Any
                      ) -> List[str]:
    """The hint of a formula that read a var its unit lacks: which unit (one
    the command's view sees), the var it has under a close name, else how to
    read it with a default."""
    if not msg.startswith("Variable '") or not _known_unit(eid, match):
        return []
    e = match.entities.get(eid)
    if e is None:
        return []
    who = eid if eid.isidentifier() else repr(eid)
    seg = path.split(".")
    if len(seg) > 1 and seg[0] == "vars":
        return [f"The path starts at the unit's vars: `entity[{who}]."
                f"{'.'.join(seg[1:])}`."]
    if path == "id":
        return ["A unit's id is no var: it is what stands in the brackets "
                "(`self`, `this`, a loop's `u`)."]
    if path == "facing":
        return [f"A unit's facing is read with `facing_of('{eid}')` and "
                f"turned with `set_facing('{eid}', 'left')`."]
    if seg[0] in ("status", "statuses"):
        name = seg[1] if len(seg) > 1 else "burn"
        return [f"A status is read with `status_has('{eid}', '{name}')` and "
                f"`status_level('{eid}', '{name}')`."]
    node, at = e.vars, []
    for k in seg:
        if not isinstance(node, dict) or k not in node:
            break
        node, at = node[k], at + [k]
    if isinstance(node, dict):
        missing = seg[len(at)]
        own = ["x", "y", "name"] if not at else []
        near = [n for n in near_names(
                    missing, own + [k for k in node if isinstance(k, str)
                                    and not k.startswith("__")], 60, 2)
                if n in own or not match.var_hidden(e, ".".join(at + [n]))]
        if near:
            rest = seg[len(at) + 1:]
            return [f"`{eid}` has no `{'.'.join(at + [missing])}`; it has "
                    + " and ".join(
                        f"`{'.'.join(at + [n] + rest)}`" for n in near)
                    + "."]
    return [f"`{eid}` has no such var; `var_get('{eid}', '{path}', 0)` "
            f"reads 0 while it is missing."]


def _hinted(err: "FormulaError", src: str, mode: str = "exec",
            match: Any = None) -> "FormulaError":
    """`err` with its #537 hints added once (none while formula text is
    hidden from the reader: a hint quotes the formula)."""
    if getattr(err, "_hinted", False) or FORMULA_TEXT_HIDDEN.get():
        return err
    try:
        err._hinted = True
    except Exception:
        pass
    msg = err.args[0] if err.args else ""
    if not isinstance(msg, str):
        return err
    hints = mistake_hints(src, msg, mode, match)
    if not hints and "{" in src:
        # The mistake may stand in the braces of a text, which the hints
        # above read as text.
        for mo in _FMT_FIELD.finditer(src):
            if mo.group(1) and _field_formula(mo.group(1)):
                hints = mistake_hints(mo.group(1), msg, "eval", match)
                if hints:
                    break
    read = getattr(err, "_read_of", None)
    if read is not None and not hints:
        hints = _missing_var_hint(read[0], read[1], msg, match)
    if not hints:
        hints = _dead_unit_hint(msg, match)
    if hints:
        err.args = (msg + " 💡 " + " ".join(hints),) + tuple(err.args[1:])
    return err


_MISSING_UNIT_RE = re.compile(
    r"(?:Entity|unknown entity id) '([^']+)'(?: not found)?")


def _dead_unit_hint(msg: str, match: Any) -> List[str]:
    """The fix for a formula that goes on with a unit it (or what it set
    off) killed: a killing blow followed by `entity[target].stress += 10`
    failed, and the whole action was taken back with the kill."""
    mo = _MISSING_UNIT_RE.search(msg)
    if mo is None or match is None or mo.group(1) in match.entities:
        return []
    eid = mo.group(1)
    if match.find_corpse(eid) is None and eid not in match._gone_units:
        if match.zone_map(eid) is not None:
            return [f"`{eid}` is a zone: `zone_distance(self, '{eid}')`, "
                    f"`in_zone(self, '{eid}')` and "
                    f"`entities_in_zone('{eid}')` take one."]
        return []
    return [f"`{eid}` is dead or gone by then: a formula that may kill a "
            f"unit tests it (`if is_alive(target):`) before it reads or "
            f"changes it again."]


def _noted(err: "FormulaError", note: str) -> "FormulaError":
    """`err` with the line note added once: an inner body's note stays
    (the error names the deepest line it can)."""
    if note and not getattr(err, "_line_noted", False):
        msg = err.args[0] if err.args else ''
        err._plain = msg            # attempt_error() gives it without
        # The note goes before a closing period ("not found (in `g`, line
        # 2: ...)." read "not found. (in" before, L69).
        hint = ""
        if isinstance(msg, str) and " 💡 " in msg:
            msg, hint = msg.split(" 💡 ", 1)
            hint = " 💡 " + hint
        if isinstance(msg, str) and msg.endswith(".") \
                and not msg.endswith(".."):
            msg = f"{msg[:-1]}{note}.{hint}"
        else:
            msg = f"{msg}{note}{hint}"
        err.args = (msg,) + tuple(err.args[1:])
    if note:
        err._line_noted = True
    return _no_unit_hint(err)


_NO_UNIT_RE = re.compile(r"Entity '' not found|unknown entity id ''"
                         r"|index must be an entity id string, got NoneType")


_BAD_ARG_RE = re.compile(r"(\w+)\(\.\.\.\): (?:\w+=? |expected ).*"
                         r"(?:must |takes |expected )", re.S)


def _no_unit_hint(err: "FormulaError") -> "FormulaError":
    """`err` with the call form of a function given a wrong argument, and
    naming the fix when a formula used a "no unit" answer as a
    unit: cell_entity(), nearest_entity(), mount_of() and such give '' (some
    None) when nobody is there, and the refusal read `Entity '' not
    found`."""
    msg = err.args[0] if err.args else ""
    bad = _BAD_ARG_RE.match(msg) if isinstance(msg, str) else None
    if bad:
        # `status_counter_add(...): delta must be a number` names no order:
        # the call form does.
        form = _call_form(bad.group(1))
        if form:
            msg = form + msg[len(bad.group(1)) + len("(...)"):]
            err.args = (msg,) + tuple(err.args[1:])
    if isinstance(msg, str) and "💡" not in msg and _NO_UNIT_RE.search(msg):
        err.args = (msg + " 💡 The value is empty: a function that looks "
                    "for a unit gives '' or none when nobody is there, so "
                    "test it first (`if u:`).",) + tuple(err.args[1:])
    return err


# --- whitelists --------------------------------------------------------------

# Random helpers, exposed to formulas under user-facing names. Wrapped
# so the FormulaError message is friendly when args are wrong — the bare
# random.randint / random.choice exceptions reference "non-integer stop"
# and "empty sequence" which read as Python internals rather than VTT
# user errors. Both consume the formula AST's allowed-Call path; no
# special-casing in the validator is needed beyond their inclusion in
# _ALLOWED_FUNCS below.

# The random helpers take an `rng` (either the `random` module itself
# for unseeded global rolls, or a match-bound random.Random instance
# when the random_seed rule is set — see FormulaEngine._namespace).
# Both expose .randint / .choice so the same impl works for either.

def _random_int_impl(rng, lo: Any, hi: Any) -> int:
    if not isinstance(lo, int):
        raise FormulaError(
            f"random_int(lo, hi): lo must be int, got "
            f"{type(lo).__name__} ({lo!r})."
        )
    if not isinstance(hi, int):
        raise FormulaError(
            f"random_int(lo, hi): hi must be int, got "
            f"{type(hi).__name__} ({hi!r})."
        )
    if lo > hi:
        raise FormulaError(
            f"random_int(lo, hi): lo ({lo}) must be <= hi ({hi})."
        )
    return rng.randint(lo, hi)


def _random_string_impl(rng, choices) -> str:
    if not choices:
        raise FormulaError(
            "random_string(...): requires at least one argument."
        )
    for i, c in enumerate(choices):
        if not isinstance(c, str):
            raise FormulaError(
                f"random_string(...): all arguments must be strings; "
                f"argument {i} is {type(c).__name__} ({c!r})."
            )
    return rng.choice(choices)


def _random_int(lo: Any, hi: Any) -> int:
    """random_int(lo, hi): inclusive on both ends, like a die roll.

    By default rolls are independent (unseeded global RNG). If the match
    sets the `random_seed` rule, the engine shadows this with a
    match-bound seeded RNG so a session's rolls become reproducible —
    see the random_seed rule docs."""
    return _random_int_impl(random, lo, hi)


def _random_string(*choices: Any) -> str:
    """random_string("a", "b", ...): uniform pick from the arguments.
    Each argument must be a string — passing ints by accident would
    return a non-string and surprise downstream string comparisons,
    so we surface that as a FormulaError instead. Honors the
    random_seed rule the same way random_int does."""
    return _random_string_impl(random, choices)


def _data_items(d: dict) -> list:
    """A dict's (key, value) pairs minus a partial template's marker
    (`__template`, engine bookkeeping on a container built from a partial):
    what keys / values / each / len / pick / roll_table see, so a loop over
    such an inventory meets only its items."""
    return [(k, v) for k, v in d.items() if k != TEMPLATE_MARKER]


def _pick_source(v: Any, fname: str) -> list:
    """The items pick/shuffle draw from: a list's items or a dict's keys."""
    if isinstance(v, dict):
        return [k for k, _ in _data_items(v)]
    if isinstance(v, (list, tuple)):
        return list(v)
    raise FormulaError(
        f"{fname}(list): expected a list or a dict, got "
        f"{'None' if v is None else type(v).__name__}.")


def _pick_impl(rng, v: Any) -> Any:
    items = _pick_source(v, "pick")
    return rng.choice(items) if items else None


def _shuffle_impl(rng, v: Any) -> list:
    items = _pick_source(v, "shuffle")
    rng.shuffle(items)
    return items


def _pick(v: Any) -> Any:
    """pick(list): one random item of a list (or key of a dict); None when
    it's empty — test `== None` before using the result. Honors the
    random_seed rule like random_int, and replays identically across a
    choose() replay."""
    return _pick_impl(random, v)


def _shuffle(v: Any) -> list:
    """shuffle(list): a new list holding the same items (a dict's keys) in
    random order; the argument itself is left untouched. Loopable. Honors
    random_seed like pick."""
    return _shuffle_impl(random, v)


# Caps on a single roll() so a typo can't hang the bot. A spell that
# rolls "1000d6" is already absurd; nobody legitimately rolls more.
_ROLL_MAX_DICE = 1000
_ROLL_MAX_SIDES = 1_000_000
_ROLL_EXPLODE_CAP = 1000   # max extra rolls a single exploding die can chain
_ROLL_FLAT_RE = re.compile(r"^([+-]?)(\d+)$")
# A die group: optional sign, optional count, `d`, sides (a number, `f` for
# Fate dice or `%` for a d100), then its suffixes (_DiceGroup).
_ROLL_GROUP_RE = re.compile(r"^([+-]?)(\d*)d(\d+|f|%)(.*)$")
_DICE_CMP = r"(<=|>=|<|>|=)"
_DICE_SUFFIX_RES = (
    ("explode", re.compile(r"!")),
    ("reroll", re.compile(r"(ro|r)(?:" + _DICE_CMP + r"(-?\d+)|(\d+))")),
    ("keep", re.compile(r"(kh|kl)(\d+)")),
    ("fail", re.compile(r"f(?:" + _DICE_CMP + r"(-?\d+)|(\d+))")),
    ("success", re.compile(_DICE_CMP + r"(-?\d+)")),
)
_DICE_GRAMMAR = ("NdM (N optional; M a number, F for Fate dice or % for a "
                 "d100) with optional ! (explode), r<n> / ro<n> (reroll), "
                 "kh<n> / kl<n> (keep), >=<n> (count successes) and f<n> "
                 "(failures), or a flat integer")

# The dice a formula rolled while an action runs (#520): a list of
# (label, spec, total) the action's dice line prints, or None outside one.
DICE_LOG: "contextvars.ContextVar[Optional[list]]" = contextvars.ContextVar(
    "DICE_LOG", default=None)


def _note_roll(label: Any, spec: Any, total: Any,
               owner: Optional[str] = None) -> None:
    """Note a roll for the action dice line (#520): its label, spec, total
    and the unit whose formula made it (`self`, V27), so a view that can't
    see that unit doesn't read the roll."""
    log = DICE_LOG.get()
    if log is not None:
        log.append((label, spec, total, owner))


def _dice_test(op: str, n: int):
    return {"<=": lambda v: v <= n, ">=": lambda v: v >= n,
            "<": lambda v: v < n, ">": lambda v: v > n,
            "=": lambda v: v == n}[op]


def _dice_terms(spec: Any, where: str) -> list:
    """Split a dice expression into its terms: a `+` / `-` starts a new term
    unless it follows a comparison (`r=-1`, `>=-2`)."""
    if not isinstance(spec, str):
        raise FormulaError(
            f"{where}: spec must be a dice string like '2d6+3', got "
            f"{type(spec).__name__} ({_echo(spec)!r}).")
    s = spec.replace(" ", "").lower()
    if not s:
        raise FormulaError(f"{where}: empty dice expression.")
    terms: list = []
    cur = ""
    for i, ch in enumerate(s):
        if ch in "+-" and cur and s[i - 1] not in "<>=":
            terms.append(cur)
            cur = ""
        cur += ch
    terms.append(cur)
    if any(t in ("+", "-") for t in terms):
        raise FormulaError(f"{where}: malformed dice expression "
                           f"'{_echo(spec)}'.")
    return terms


class _DiceGroup:
    """One die group of a dice expression, parsed once and used by both
    the roller (roll_detail) and the odds (dice_distribution).

    Suffixes, in any order:
      `!`               explode: a die showing its highest face rolls again
                        and adds (under success counting each roll of the
                        chain is a die of its own).
      `r<n>` / `r<op><n>`  reroll a die matching it until it doesn't (drawn
                        straight from the faces left); several `r` terms
                        join (`r1r2`). `ro...` rerolls once and keeps the
                        second roll. Only the first face of an exploding
                        die is rerolled.
      `kh<n>` / `kl<n>` keep the highest / lowest n dice.
      `<op><n>`         count successes: the group is worth the number of
                        dice matching (op one of >= > <= < =).
      `f<n>` / `f<op><n>`  after a success test: dice matching it subtract
                        one each (World of Darkness botches).
    A bare number after r / f means `=`; a negative number needs the op
    (`r=-1`)."""

    def __init__(self, term: str, spec: str, where: str):
        gm = _ROLL_GROUP_RE.match(term)
        if gm is None:
            raise ValueError(term)
        self.term = re.sub(r"d(f)", "dF", term.lstrip("+"))
        self.sign = -1 if gm.group(1) == "-" else 1
        self.count = int(gm.group(2)) if gm.group(2) else 1
        sides = gm.group(3)
        self.fate = sides == "f"
        if self.fate:
            self.lo, self.hi = -1, 1
        else:
            n = 100 if sides == "%" else int(sides)
            if n < 1 or n > _ROLL_MAX_SIDES:
                raise FormulaError(
                    f"{where}: die sides {n} out of range "
                    f"(1..{_ROLL_MAX_SIDES}) in '{_echo(spec)}'.")
            self.lo, self.hi = 1, n
        if self.count < 0 or self.count > _ROLL_MAX_DICE:
            raise FormulaError(
                f"{where}: die count {self.count} out of range "
                f"(0..{_ROLL_MAX_DICE}) in '{_echo(spec)}'.")
        self.explode = False
        self.rerolls: list = []        # (op, n)
        self.reroll_once: Optional[bool] = None
        self.keep: Optional[Tuple[str, int]] = None
        self.success: Optional[Tuple[str, int]] = None
        self.fail: Optional[Tuple[str, int]] = None
        rest = gm.group(4)
        pos = 0
        while pos < len(rest):
            for kind, rx in _DICE_SUFFIX_RES:
                mm = rx.match(rest, pos)
                if mm is not None:
                    break
            else:
                raise FormulaError(
                    f"{where}: malformed term '{_echo(self.term)}' in "
                    f"'{_echo(spec)}' — expected {_DICE_GRAMMAR}.")
            pos = mm.end()
            dup = f"{where}: '{_echo(self.term)}' gives {{}} twice."
            if kind == "explode":
                if self.explode:
                    raise FormulaError(dup.format("`!`"))
                self.explode = True
            elif kind == "reroll":
                once = mm.group(1) == "ro"
                if self.reroll_once is not None and self.reroll_once != once:
                    raise FormulaError(
                        f"{where}: '{_echo(self.term)}' mixes `r` (reroll "
                        f"until) and `ro` (reroll once); use one kind.")
                self.reroll_once = once
                op = mm.group(2) or "="
                n = int(mm.group(3) if mm.group(2) else mm.group(4))
                self.rerolls.append((op, n))
            elif kind == "keep":
                if self.keep is not None:
                    raise FormulaError(dup.format("a keep"))
                self.keep = (mm.group(1), int(mm.group(2)))
                if self.keep[1] < 1:
                    raise FormulaError(
                        f"{where}: keeping {self.keep[1]} dice keeps nothing "
                        f"in '{_echo(self.term)}' (kh / kl need at least 1).")
            elif kind == "fail":
                if self.success is None:
                    raise FormulaError(
                        f"{where}: the failure term in '{_echo(self.term)}' "
                        f"comes after a success test (`6d10>=8f1`).")
                if self.fail is not None:
                    raise FormulaError(dup.format("a failure term"))
                op = mm.group(1) or "="
                self.fail = (op, int(mm.group(2) if mm.group(1)
                                     else mm.group(3)))
            else:
                if self.success is not None:
                    raise FormulaError(dup.format("a success test"))
                self.success = (mm.group(1), int(mm.group(2)))
        if self.explode and self.fate:
            raise FormulaError(
                f"{where}: Fate dice don't explode ('{_echo(self.term)}').")
        if self.explode and self.hi <= 1:
            self.explode = False         # a d1 would explode forever
        if self.keep is not None and self.success is not None:
            raise FormulaError(
                f"{where}: '{_echo(self.term)}' both keeps dice and counts "
                f"successes; a group does one of the two.")
        self._tests = [_dice_test(op, n) for op, n in self.rerolls]
        # The faces a reroll-until may land on, as (from, to) runs.
        self.allowed: list = []
        if self.rerolls and not self.reroll_once:
            start = None
            for v in self._face_points():
                ok = not self.rerolled(v)
                if ok and start is None:
                    start = v
                if not ok and start is not None:
                    self.allowed.append((start, v - 1))
                    start = None
            if start is not None:
                self.allowed.append((start, self.hi))
            if not self.allowed:
                raise FormulaError(
                    f"{where}: '{_echo(self.term)}' rerolls every face.")
        self.n_allowed = sum(b - a + 1 for a, b in self.allowed)
        self._succ = (_dice_test(*self.success) if self.success else None)
        self._fail = (_dice_test(*self.fail) if self.fail else None)

    def _face_points(self):
        """The faces where a reroll test can change, plus the ends: a test
        is a range, so the faces between two points answer alike. Walked in
        order, so the runs of allowed faces come out without visiting all
        of a d1000000's faces."""
        pts = {self.lo, self.hi}
        for _op, n in self.rerolls:
            for v in (n - 1, n, n + 1):
                if self.lo <= v <= self.hi:
                    pts.add(v)
        last = None
        for v in sorted(pts):
            if last is not None and v > last + 1:
                yield v - 1
            yield v
            last = v

    def rerolled(self, v: int) -> bool:
        return any(t(v) for t in self._tests)

    def score(self, v: int) -> int:
        """A die's worth under success counting."""
        return (1 if self._succ(v) else 0) - (
            1 if self._fail is not None and self._fail(v) else 0)

    # -- rolling ----------------------------------------------------------
    def _first_face(self, rng) -> Tuple[int, Optional[int]]:
        """The first face of a die after its rerolls: (face, the face it
        was rerolled from or None)."""
        v = rng.randint(self.lo, self.hi)
        if not self.rerolls or not self.rerolled(v):
            return v, None
        if self.reroll_once:
            return rng.randint(self.lo, self.hi), v
        k = rng.randint(0, self.n_allowed - 1)
        for a, b in self.allowed:
            if k <= b - a:
                return a + k, v
            k -= b - a + 1
        return self.allowed[-1][1], v     # unreachable

    def roll(self, rng) -> Tuple[int, str, list, list]:
        """Roll the group: (value, detail text, kept dice, every die)."""
        shown: list = []
        dice: list = []          # one value per die (a chain's total)
        faces: list = []         # under success counting: every roll
        for _ in range(self.count):
            v, was = self._first_face(rng)
            chain = [v]
            if self.explode:
                last, steps = v, 0
                while last == self.hi and steps < _ROLL_EXPLODE_CAP:
                    last = rng.randint(self.lo, self.hi)
                    chain.append(last)
                    steps += 1
            text = (f"{was}→" if was is not None else "")
            if self.success is not None:
                faces.extend(chain)
                text += ", ".join(f"{c}!" if self.explode and c == self.hi
                                  and j < len(chain) - 1 else str(c)
                                  for j, c in enumerate(chain))
            else:
                text += str(sum(chain))
            shown.append(text)
            dice.append(sum(chain))
        if self.success is not None:
            succ = sum(1 for f in faces if self._succ(f))
            bad = sum(1 for f in faces if self._fail is not None
                      and self._fail(f))
            value = succ - bad
            word = "success" if succ == 1 else "successes"
            tail = (f"→ {succ} {word}" if self.fail is None else
                    f"→ {succ} {word} − {bad} "
                    f"{'failure' if bad == 1 else 'failures'} = {value}")
            return (value, f"{self.term} [{', '.join(shown)}] {tail}",
                    faces, faces)
        if self.keep is not None:
            mode, k = self.keep
            k = min(k, len(dice))
            ordered = sorted(dice)
            kept_sorted = ordered[-k:] if mode == "kh" else ordered[:k]
            left = list(kept_sorted)
            kept = []
            for v in dice:
                if v in left:
                    left.remove(v)
                    kept.append(v)
            detail = (f"{self.term} [{', '.join(shown)}]→keep "
                      f"{sorted(kept_sorted, reverse=(mode == 'kh'))}")
            return sum(kept), detail, kept, dice
        return sum(dice), f"{self.term} [{', '.join(shown)}]", dice, dice

    # -- odds -------------------------------------------------------------
    def face_weights(self) -> Dict[int, int]:
        """The first face's distribution after rerolls, as whole weights."""
        faces = range(self.lo, self.hi + 1)
        if not self.rerolls:
            return {v: 1 for v in faces}
        if self.reroll_once:
            m = sum(1 for v in faces if self.rerolled(v))
            size = self.hi - self.lo + 1
            return {v: (0 if self.rerolled(v) else size) + m for v in faces}
        return {v: 1 for v in faces if not self.rerolled(v)}


def is_dice_text(spec: Any) -> bool:
    """Whether `spec` is a dice expression with at least one die (`1d6+2`)."""
    if not isinstance(spec, str) or "d" not in spec.lower():
        return False
    try:
        return any(isinstance(t, _DiceGroup) for t in _parse_dice(spec, ""))
    except (VTTError, FormulaError, ValueError):
        return False


def _parse_dice(spec: Any, where: str) -> list:
    """The terms of a dice expression: each an int (a flat modifier) or a
    _DiceGroup."""
    out: list = []
    for term in _dice_terms(spec, where):
        fm = _ROLL_FLAT_RE.match(term)
        if fm is not None:
            out.append((-1 if fm.group(1) == "-" else 1) * int(fm.group(2)))
            continue
        try:
            out.append(_DiceGroup(term, spec, where))
        except ValueError:
            raise FormulaError(
                f"{where}: malformed term '{_echo(term)}' in "
                f"'{_echo(spec)}' — expected {_DICE_GRAMMAR}.")
    return out


def _roll_impl(rng, spec: Any, label: Any = None,
               owner: Optional[str] = None) -> int:
    """roll("2d6+3", label=None): evaluate dice notation and return the
    integer total. Thin wrapper over roll_detail (which also returns the
    per-term breakdown); the label names the roll on an action's dice
    line (#520)."""
    if label is not None and not isinstance(label, str):
        raise FormulaError("roll(spec, label=None): label must be text.")
    total = roll_detail(rng, spec)[0]
    _note_roll(label, spec, total, owner)
    return total


def roll_detail(rng, spec: Any, dice_out: "Optional[list]" = None,
                all_dice: bool = False) -> "Tuple[int, list]":
    """Evaluate dice notation; return (total, parts) where parts is a list of
    human-readable per-term strings (e.g. "2d6 [4, 5]", "4d6kh3 [6,5,4,2]→keep
    [6,5,4]", "6d10>=8 [9, 3, 10, 8, 1, 2]→3 successes", "+3"). Shared by the
    formula roll() binding and the `!roll` command, so the command can show
    the individual dice. The RNG is injected so the match's random_seed rule
    makes rolls reproducible.

    Grammar: one or more terms joined by + / -, each term either a flat
    integer modifier or a die group `NdM` (N optional, defaults to 1; M a
    number, `F` for Fate dice worth -1 / 0 / +1, `%` for a d100) with the
    suffixes of _DiceGroup: `!` explode, `r<n>` / `ro<n>` reroll, `kh<n>` /
    `kl<n>` keep, `>=<n>` count successes, `f<n>` failures. Examples: "d20",
    "2d6+3", "4d6kh3", "2d20kl1", "10d6!", "6d10>=8", "6d10>=8f1",
    "2d6r1", "4dF+1", "d%". Whitespace and case are ignored. With
    `dice_out` a list, each group's kept dice (every die rolled with
    `all_dice`) are appended to it in the order they were rolled: an
    exploded die as its chain's total, under success counting each roll of
    the chain (roll_dice)."""
    total = 0
    parts: list = []
    for t in _parse_dice(spec, "roll(spec)"):
        if isinstance(t, int):
            total += t
            parts.append(f"{'+' if t >= 0 else '-'}{abs(t)}")
            continue
        value, detail, kept, every = t.roll(rng)
        total += t.sign * value
        parts.append(detail)
        if dice_out is not None:
            dice_out.extend(every if all_dice else kept)
    return total, parts


def _echo(text: Any, limit: int = 60) -> str:
    """User input quoted back in an error, cut short: a refusal that echoed
    a 100,000-character argument whole became a flood of messages."""
    text = str(text)
    return text if len(text) <= limit else text[:limit - 1] + "…"


# Work caps for dice_distribution: convolution steps (outcome-table size x die
# faces, summed over every die) and the dice combinations a keep-highest /
# keep-lowest group may enumerate. Generous for table dice, small enough that
# a player's `!roll odds 1000d1000` can't stall the bot.
_ODDS_MAX_STEPS = 2_000_000
_ODDS_MAX_KEEP_COMBOS = 200_000
# The odds work one top-level command may do in all (X28): every
# dice_distribution of the command (`!roll odds`, roll_odds / roll_mean in
# formulas and `$()`) charges its steps here, faces and an exploding die's
# chain included, so a message of many million-face calls stops at the
# first that passes it. None outside a command (the per-call limit only).
# A command's query view (W18 `!find chain:`): the ids it can't see, which
# chain_targets leaves out of its pool so a chain never bounces through a
# unit the channel's view hides. None = every unit (formulas see all).
QUERY_HIDDEN: "contextvars.ContextVar[Optional[Any]]" = contextvars.ContextVar(
    "fcs_query_hidden", default=None)

ODDS_BUDGET: "contextvars.ContextVar[Optional[list]]" = contextvars.ContextVar(
    "vtt_odds_budget", default=None)
# An exploding die's chain is cut once its probability falls below this.
_ODDS_EXPLODE_EPS = 1e-12


def dice_distribution(spec: Any) -> "Tuple[Dict[int, Any], Any, bool]":
    """The probability distribution of a dice expression (same grammar as
    roll()). Returns (weights, total, exact): weights maps each possible total
    to its weight and `total` is the sum of the weights, so P(v) =
    weights[v] / total. Without exploding dice the weights are whole counts of
    equally likely outcomes (exact=True); an exploding group makes them floats
    with its improbable long chains cut off (exact=False). Raises FormulaError
    on bad notation or when the expression is too large to work out."""
    where = "dice odds"
    steps = 0

    box = ODDS_BUDGET.get()

    def _spend(n: int) -> None:
        nonlocal steps
        steps += n
        if steps > _ODDS_MAX_STEPS:
            raise FormulaError(
                f"'{_echo(spec)}' has too many outcomes to work out exact "
                f"odds.")
        if box is not None:
            box[0] += n
            if box[0] > _ODDS_MAX_STEPS:
                raise FormulaError(
                    f"'{_echo(spec)}': this command has already worked out "
                    f"as many dice odds as one command may "
                    f"({_ODDS_MAX_STEPS:,} steps).")

    def _conv(a: Dict[int, Any], b: Dict[int, Any]) -> Dict[int, Any]:
        _spend(len(a) * len(b))
        out: Dict[int, Any] = {}
        for va, wa in a.items():
            for vb, wb in b.items():
                out[va + vb] = out.get(va + vb, 0) + wa * wb
        return out

    def _chain(g: "_DiceGroup", worth, reach: float) -> Dict[int, float]:
        """What an exploding die's rolls after its top first face add, as
        probabilities (`reach` the chance of that first face): each roll
        adds worth(face) and a top face rolls again, cut off once a chain
        gets rarer than _ODDS_EXPLODE_EPS."""
        p = 1.0 / (g.hi - g.lo + 1)
        out: Dict[int, float] = {}
        base, depth = 0, 0
        while True:
            _spend(g.hi - g.lo)
            for f in range(g.lo, g.hi):
                v = base + worth(f)
                out[v] = out.get(v, 0.0) + reach * p
            reach *= p
            base += worth(g.hi)
            depth += 1
            if reach < _ODDS_EXPLODE_EPS or depth >= _ROLL_EXPLODE_CAP:
                out[base] = out.get(base, 0.0) + reach
                return out

    dist: Dict[int, Any] = {0: 1}
    exact = True
    for g in _parse_dice(spec, where):
        if isinstance(g, int):
            dist = {v + g: w for v, w in dist.items()}
            continue
        # The faces are counted before their table is built (X28: a
        # million-face die built two tables before any step was counted).
        _spend(g.hi - g.lo + 1)
        fw = g.face_weights()
        worth = g.score if g.success is not None else (lambda f: f)
        if g.keep is not None:
            if g.explode:
                raise FormulaError(
                    f"odds for a group that both explodes and keeps dice "
                    f"('{_echo(g.term)}') aren't supported.")
            n_faces = len(fw)
            combos = (n_faces ** g.count
                      if g.count * math.log10(max(n_faces, 2)) < 9 else None)
            if combos is None or combos > _ODDS_MAX_KEEP_COMBOS:
                raise FormulaError(
                    f"'{_echo(g.term)}' has too many dice combinations to "
                    f"work out exact odds (limit {_ODDS_MAX_KEEP_COMBOS}).")
            _spend(combos)
            mode, k = g.keep
            k = min(k, g.count)
            group: Dict[int, Any] = {}
            items = list(fw.items())
            for combo in itertools.product(items, repeat=g.count):
                w = 1
                for _f, fwt in combo:
                    w *= fwt
                ordered = sorted(f for f, _w in combo)
                kept = ordered[-k:] if mode == "kh" else ordered[:k]
                t = sum(kept)
                group[t] = group.get(t, 0) + w
        else:
            die: Dict[int, Any]
            if g.explode:
                exact = False
                ftot = sum(fw.values())
                die = {}
                for f, wt in fw.items():
                    if f == g.hi:
                        for v, pv in _chain(g, worth, wt / ftot).items():
                            key = worth(f) + v
                            die[key] = die.get(key, 0.0) + pv
                    else:
                        die[worth(f)] = die.get(worth(f), 0.0) + wt / ftot
            else:
                die = {}
                for f, wt in fw.items():
                    die[worth(f)] = die.get(worth(f), 0) + wt
            group = {0: 1}
            for _ in range(g.count):
                group = _conv(group, die)
        if g.sign < 0:
            group = {-v: w for v, w in group.items()}
        if not exact:
            dist = {v: float(w) for v, w in dist.items()}
            gtot = sum(group.values())
            group = {v: float(w) / gtot for v, w in group.items()}
        dist = _conv(dist, group)
    total = sum(dist.values())
    return dist, total, exact


_ODDS_TESTS = {">=": lambda v, n: v >= n, "<=": lambda v, n: v <= n,
               ">": lambda v, n: v > n, "<": lambda v, n: v < n,
               "=": lambda v, n: v == n, "==": lambda v, n: v == n,
               "!=": lambda v, n: v != n}


def _roll_odds(spec: Any, op: Any, n: Any, percent: Any = False) -> float:
    """roll_odds(spec, op, n, percent=False): the chance a roll of `spec`
    meets `op n` (op one of >= <= > < = == !=), as a fraction from 0 to 1
    (percent=True: 0 to 100). Works it out exactly from the dice (the same
    code as `!roll odds`), drawing nothing from the RNG; exploding dice give
    a near-exact figure. `chance(100 * roll_odds('2d6', '>=', 8))` rolls
    with those odds."""
    if not isinstance(op, str) or op not in _ODDS_TESTS:
        raise FormulaError(
            f"roll_odds(spec, op, n): op is one of >= <= > < = == !=, got "
            f"{_echo(op)!r}.")
    if not _is_num(n) or not math.isfinite(n):
        raise FormulaError("roll_odds(spec, op, n): n must be a number.")
    if not isinstance(percent, bool):
        raise FormulaError("roll_odds(...): percent= is True or False.")
    dist, total, _exact = dice_distribution(spec)
    test = _ODDS_TESTS[op]
    p = sum(w for v, w in dist.items() if test(v, n)) / total
    return p * 100 if percent else p


def _roll_mean(spec: Any) -> float:
    """roll_mean(spec): the average total of a roll of `spec`, worked out
    from the dice without rolling (exploding dice: near-exact)."""
    dist, total, _exact = dice_distribution(spec)
    return sum(v * w for v, w in dist.items()) / total


def _range_table_hint(spec: Any) -> str:
    """What to write for a table typed with its rolls first, as rulebooks
    print them (`1-3:rage, 4-6:flee`), or ""."""
    if not isinstance(spec, str):
        return ""
    out = []
    for part in spec.split(","):
        mo = re.fullmatch(r"\s*(\d+)(?:\s*[-–]\s*(\d+))?\s*:\s*(\S.*?)\s*",
                          part)
        if mo is None:
            return ""
        lo, hi = int(mo[1]), int(mo[2] or mo[1])
        if hi < lo:
            return ""
        out.append(f"{mo[3]}:{hi - lo + 1}")
    return (f" A table names each entry, then how often it comes up: "
            f"`{', '.join(out)}`.")


def _table_pairs(spec: Any) -> list:
    """The (key, weight) entries of a table spec, in the order written: a
    `key:weight,...` CSV (weight optional, default 1) or a dict {key:
    weight}. Entries of weight 0 stay listed (an adjustment may raise
    them)."""
    def _w(x: Any, key: str) -> float:
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            try:
                x = float(str(x).strip())
            except (TypeError, ValueError):
                raise FormulaError(
                    f"roll_table(...): weight for '{key}' must be a number."
                    + _range_table_hint(spec))
        w = float(x)
        if not math.isfinite(w):
            raise FormulaError(
                f"roll_table(...): weight for '{key}' must be a finite "
                f"number.")
        if w < 0:
            raise FormulaError(
                f"roll_table(...): weight for '{key}' must be >= 0.")
        if not key:
            raise FormulaError("roll_table(...): an entry has no key.")
        return w
    pairs = []
    if isinstance(spec, dict):
        for k, w in _data_items(spec):
            pairs.append((str(k), _w(w, str(k))))
    elif isinstance(spec, str):
        for part in spec.split(","):
            part = part.strip()
            if not part:
                continue
            if ":" in part:
                k, _, ws = part.rpartition(":")
                pairs.append((k.strip(), _w(ws.strip(), k.strip())))
            else:
                pairs.append((part, 1.0))
    else:
        raise FormulaError(
            "roll_table(spec): spec must be a 'key:weight,...' string or a "
            "dict {key: weight}.")
    return pairs


def _pick_pairs(rng, pairs: list) -> str:
    pairs = [(k, w) for k, w in pairs if w > 0]
    total = sum(w for _, w in pairs)
    if not math.isfinite(total):
        raise FormulaError(
            "roll_table(spec): the weights add up past what a number can "
            "hold.")
    if not pairs or total <= 0:
        raise FormulaError(
            "roll_table(spec): needs at least one entry with positive weight.")
    r = rng.random() * total
    upto = 0.0
    for k, w in pairs:
        upto += w
        if r < upto:
            return k
    return pairs[-1][0]


def roll_table_pick(rng, spec: Any) -> str:
    """Weighted random pick from a table spec: a `key:weight,...` CSV (weight
    optional, default 1) or a dict {key: weight}. Returns a key with
    probability proportional to its weight; 0-weight entries never chosen.
    Shared by the roll_table() formula primitive and the list rolls of
    `!roll`; named tables go through roll_named_table."""
    return _pick_pairs(rng, _table_pairs(spec))


# ---- named tables (#253, #459, #362) -----------------------------------
# A named table's stored text is its spec, optionally ended by
# ` rank=a,b,c`: the entries best first, for best= / worst= (#253; the
# entries it leaves out follow in the order written). An entry `@<table>`
# rolls that table when picked, and `{<dice>}` inside an entry's text is
# replaced by a roll of the dice (#459).
_TABLE_DICE_RE = re.compile(r"\{([^{}]*)\}")


def split_table_rank(text: str) -> Tuple[str, Optional[List[str]]]:
    """(spec, rank or None) of a named table's stored text: the rank is
    everything after the last ` rank=` (at the start or after a space), so
    it names entries holding spaces (L57: `rank=a bow,gold` read `a` as
    the rank and made `gold rank=a bow` an entry)."""
    i = text.rfind("rank=")
    while i > 0 and not text[i - 1].isspace():
        i = text.rfind("rank=", 0, i)
    if i < 0:
        return text, None
    rank = [w.strip() for w in text[i + 5:].split(",") if w.strip()]
    return text[:i].rstrip(), rank


def table_text(spec: str, rank: Optional[List[str]]) -> str:
    return spec + (f" rank={','.join(rank)}" if rank else "")


def table_entries(text: str) -> list:
    """A named table's entries, one per key (repeats summed) in the order
    written: [(key, weight)]."""
    spec, _rank = split_table_rank(text)
    out: Dict[str, float] = {}
    for k, w in _table_pairs(spec):
        out[k] = out.get(k, 0.0) + w
    return list(out.items())


def table_order(text: str) -> List[str]:
    """A named table's entries best first: its rank, then the entries the
    rank leaves out, in the order written."""
    _spec, rank = split_table_rank(text)
    keys = [k for k, _w in table_entries(text)]
    first = [k for k in (rank or []) if k in keys]
    return first + [k for k in keys if k not in first]


def table_sub(key: str) -> Optional[str]:
    """The table an entry rolls (`@treasure_b`), or None."""
    return key[1:].strip() if key.startswith("@") and key[1:].strip() \
        else None


def check_table_text(name: str, text: str, tables: Dict[str, str]
                     ) -> List[str]:
    """Check a named table's stored text before it is stored; raise
    FormulaError on a bad spec, a rank naming no entry, dice that don't
    parse or a table naming itself. Returns notes (a sub-table the match
    doesn't hold yet)."""
    tables = _entry_bodies(tables)
    spec, rank = split_table_rank(text)
    pairs = _table_pairs(spec)
    _pick_pairs(random.Random(0), pairs)
    keys = [k for k, _w in pairs]
    for r in rank or []:
        if r not in keys:
            raise FormulaError(f"the rank names `{r}`, which isn't an entry "
                               f"of the table.")
    if rank is not None and len(set(rank)) != len(rank):
        raise FormulaError("the rank names an entry twice.")
    notes: List[str] = []
    for k in dict.fromkeys(keys):
        sub = table_sub(k)
        if sub is not None:
            if sub == name:
                raise FormulaError(
                    f"entry `{k}` names the table itself; a table can't "
                    f"roll itself.")
            if sub not in tables:
                notes.append(f"entry `{k}` names table `{sub}`, which "
                             f"isn't defined yet.")
            continue
        for d in _TABLE_DICE_RE.findall(k):
            _parse_dice(d, f"entry `{k}`")
    return notes


def table_adjustments(remove: Any, add: Any, keys: List[str],
                      where: str) -> Dict[str, float]:
    """remove= / add= of a table roll as key -> weight change. Each is a
    dict {entry: n} or the text `entry:n,entry` (n default 1)."""
    out: Dict[str, float] = {}
    for sign, arg, word in ((-1, remove, "remove"), (1, add, "add")):
        if arg is None:
            continue
        if isinstance(arg, str):
            items = []
            for part in arg.split(","):
                part = part.strip()
                if not part:
                    continue
                k, sep, n = part.rpartition(":")
                if not sep:
                    k, n = part, "1"
                try:
                    num = float(n)
                except ValueError:
                    raise FormulaError(
                        f"{where}: {word}= `{_echo(part)}`: the amount "
                        f"after `:` is a number.")
                items.append((k.strip(), num))
        elif isinstance(arg, dict):
            items = []
            for k, n in _data_items(arg):
                if not _is_num(n):
                    raise FormulaError(f"{where}: {word}= amounts are "
                                       f"numbers.")
                items.append((str(k), float(n)))
        else:
            raise FormulaError(f"{where}: {word}= is a dict {{entry: n}} or "
                               f"text like 'none:2'.")
        for k, n in items:
            if k not in keys:
                raise FormulaError(f"{where}: {word}= names `{_echo(k)}`, "
                                   f"which isn't an entry of the table.")
            if not math.isfinite(n) or n < 0:
                raise FormulaError(f"{where}: {word}= amounts are numbers of "
                                   f"0 or more.")
            out[k] = out.get(k, 0.0) + sign * n
    return out


def adjusted_entries(text: str, adjust: Dict[str, float]) -> list:
    return [(k, max(0.0, w + adjust.get(k, 0.0)))
            for k, w in table_entries(text)]


def _keep_rank(picks: List[str], order: List[str], best: bool) -> str:
    pos = {k: i for i, k in enumerate(order)}
    return (min if best else max)(picks, key=lambda k: pos.get(k, len(pos)))


def roll_named_table(rng, tables: Dict[str, str], name: str, *,
                     adjust: Optional[Dict[str, float]] = None,
                     keep: Optional[Tuple[str, int]] = None,
                     limit: int = 8, warn=None
                     ) -> Tuple[str, List[str], List[str]]:
    """Roll named table `name`: (final text, path, picks). Adjustments and
    best / worst (`keep` = ("best"|"worst", n)) apply to this table; an
    `@<table>` entry rolls that table plainly, at most `limit` tables
    deep (past it the entry's text stays, and `warn` gets a note).
    `picks` are the top table's picks a best / worst chose from; `path`
    the tables an `@` entry led to, then the final text."""
    tables = _entry_bodies(tables)
    text = tables[name]
    if adjust or keep:
        pairs = adjusted_entries(text, adjust or {})
    else:
        pairs = _table_pairs(split_table_rank(text)[0])
    picks = [_pick_pairs(rng, pairs)
             for _ in range(keep[1] if keep else 1)]
    key = (_keep_rank(picks, table_order(text), keep[0] == "best")
           if keep else picks[0])
    path: List[str] = []
    depth = 1
    while True:
        sub = table_sub(key)
        if sub is None:
            break
        if sub not in tables:
            raise FormulaError(f"table `{name}`: entry `{key}` names table "
                               f"`{sub}`, which doesn't exist.")
        if depth >= limit:
            if warn is not None:
                warn(f"⚠️ table `{name}` went {limit} tables deep "
                     f"(table_nesting_limit) and stopped at `{key}`.")
            break
        path.append(sub)
        key = _pick_pairs(rng, _table_pairs(split_table_rank(
            tables[sub])[0]))
        depth += 1

    def _dice(mm: "re.Match") -> str:
        return str(roll_detail(rng, mm.group(1))[0])
    final = _TABLE_DICE_RE.sub(_dice, key)
    return final, path + [final], picks


def table_odds_rows(tables: Dict[str, str], name: str, *,
                    adjust: Optional[Dict[str, float]] = None,
                    keep: Optional[Tuple[str, int]] = None,
                    limit: int = 8, row_limit: int = 500
                    ) -> Tuple[List[Tuple[int, str, float]], bool]:
    """The chances of a named table as rows (depth, entry, chance): each
    entry's overall chance, an `@` entry's sub-table rows under it, one
    level deeper. best / worst change the top table's chances. Entries of
    one level naming the same sub-table are one row (`@ b` and `@  b`); a
    path stops at a table it already passed through, its row marked
    "(back to `t`)" (X27: a loop between two tables of six entries listed
    two million rows). Returns (rows, cut): at most `row_limit` rows, cut
    True when more were left out."""
    tables = _entry_bodies(tables)
    def _probs(text: str, adj: Optional[Dict[str, float]]) -> list:
        pairs = adjusted_entries(text, adj or {})
        total = sum(w for _k, w in pairs)
        if not math.isfinite(total) or total <= 0:
            raise FormulaError(
                "roll_table(spec): needs at least one entry with positive "
                "weight.")
        return [(k, w / total) for k, w in pairs]
    top = _probs(tables[name], adjust)
    if keep is not None:
        mode, n = keep
        order = table_order(tables[name])
        p = dict(top)
        ranked = [k for k in order if k in p]
        if mode == "worst":
            ranked.reverse()
        out = {}
        worse = 1.0              # chance of this entry or one ranked lower
        for k in ranked:
            out[k] = worse ** n - max(0.0, worse - p[k]) ** n
            worse = max(0.0, worse - p[k])
        top = [(k, out[k]) for k, _p in top]
    rows: List[Tuple[int, str, float]] = []
    cut = [False]

    def _grouped(entries: list) -> list:
        out: list = []
        at: Dict[str, int] = {}
        for k, pk in entries:
            sub = table_sub(k)
            if sub is None:
                out.append([k, pk, None])
            elif sub in at:
                out[at[sub]][1] += pk
            else:
                at[sub] = len(out)
                out.append([f"@{sub}", pk, sub])
        return out

    def _walk(entries: list, chance: float, depth: int,
              path: Tuple[str, ...]) -> None:
        for k, pk, sub in _grouped(entries):
            if pk <= 0:
                continue
            if len(rows) >= row_limit:
                cut[0] = True
                return
            back = sub is not None and sub in path
            rows.append((depth, k + (f" (back to `{sub}`)" if back else ""),
                         chance * pk))
            if sub is not None and not back and sub in tables \
                    and len(path) < limit:
                _walk(_probs(tables[sub], None), chance * pk, depth + 1,
                      path + (sub,))
                if cut[0]:
                    return
    _walk(top, 1.0, 0, (name,))
    return rows, cut[0]


def _roll(spec: Any, label: Any = None) -> int:
    """roll(spec, label=None): roll dice notation and return the total.
    The grammar: `NdM` (N optional; M a number, `F` for Fate dice worth
    -1 / 0 / +1, `%` for a d100), groups and flat numbers joined by + / -,
    each group taking `!` (explode), `r<n>` / `r<op><n>` (reroll until it
    misses, several join: `r1r2`), `ro<n>` (reroll once), `kh<n>` /
    `kl<n>` (keep highest / lowest), `<op><n>` (count the dice meeting it:
    `6d10>=8` is the number of 8+, a flat modifier adds to the count) and
    after it `f<n>` / `f<op><n>` (each die meeting it takes one off:
    `6d10>=8f1`). op is one of >= > <= < =; a bare number means =, a
    negative one needs the op (`r=-1`). `label` names the roll on the
    action's dice line (the action_dice_line rule). Honors random_seed."""
    return _roll_impl(random, spec, label)


def _roll_dice_impl(rng, spec: Any, all: Any = False,
                    label: Any = None, owner: Optional[str] = None) -> list:
    if not isinstance(all, bool):
        raise FormulaError("roll_dice(spec, all=False): all= must be True or "
                           "False.")
    if label is not None and not isinstance(label, str):
        raise FormulaError("roll_dice(spec, all=False, label=None): label "
                           "must be text.")
    out: list = []
    try:
        total, _parts = roll_detail(rng, spec, dice_out=out, all_dice=all)
    except FormulaError as ex:
        raise FormulaError(str(ex).replace("roll(spec)", "roll_dice(spec)",
                                           1))
    _note_roll(label, spec, total, owner)
    return out


def _roll_dice(spec: Any, all: Any = False, label: Any = None) -> list:
    """roll_dice(spec, all=False, label=None): roll dice as roll() does and
    return the dice instead of the total: the kept dice of every group, in
    the order they were rolled (flat modifiers left out). all=True returns
    every die, the ones a kh / kl keep dropped included. An exploding die is
    one entry, its chain's total; under success counting (`6d10>=8`) every
    roll of the chain is its own entry. For doubles, "count the sixes"
    (count) and "the highest die" (max). `label` as roll(). Honors
    random_seed like roll()."""
    return _roll_dice_impl(random, spec, all, label)


def _chance_impl(rng, percent: Any) -> bool:
    if not _is_num(percent) or not math.isfinite(percent):
        raise FormulaError(
            f"chance(percent): percent must be a number, got "
            f"{'None' if percent is None else type(percent).__name__}.")
    return rng.random() * 100 < percent


def _chance(percent: Any) -> bool:
    """chance(percent): True with that percent chance (chance(25) is true
    one time in four; 0 or less never, 100 or more always). One draw of the
    match RNG every call, so it honors random_seed and replays."""
    return _chance_impl(random, percent)


# Distance modes accepted by the distance() formula function. The full
# names match how the user thinks about them; the short aliases save
# typing in deeply-nested formulas. All four entries below map to the
# same three behaviors. Adding a mode means appending here AND extending
# the if-chain inside _distance.
_DISTANCE_MODES: Tuple[str, ...] = (
    "square_radius_distance",  # Chebyshev: max(|dx|, |dy|)
    "manhattan_distance",      # taxicab:   |dx| + |dy|
    "euclidean_distance",      # pythag:    sqrt(dx^2 + dy^2), float
    # short aliases
    "square_radius", "manhattan", "euclidean",
    # 5-10-5 (#641): every second diagonal costs 2
    "alternating", "alternating_distance", "5-10-5",
)


def _distance(x1: Any, y1: Any, x2: Any, y2: Any,
              mode: Any = "square_radius_distance") -> Any:
    """distance(x1, y1, x2, y2, mode="square_radius_distance"): how far
    apart two map cells are under the chosen distance metric.

    Modes:
      square_radius_distance  Chebyshev / "king's move" distance —
                              max(|dx|, |dy|). Diagonal counts as one
                              step, matching how !ent move treats
                              diagonal directions when they're enabled.
                              Returns int. (Default — most common in
                              tile-based RPGs for spell range etc.)
      manhattan_distance      Taxicab — |dx| + |dy|. Diagonals cost 2
                              steps. Use this for systems that forbid
                              diagonal movement entirely. Returns int.
      euclidean_distance      Straight-line — sqrt(dx^2 + dy^2),
                              assuming each cell is 1x1. Returns float.
      alternating             5-10-5 (#641): every second diagonal step
                              costs 2, max + min // 2. Returns int.
                              Alias "5-10-5".
      Short aliases: "square_radius", "manhattan", "euclidean".
      Without a mode, the default_distance_metric rule.

    Entity collisions are NOT considered — this is geometric distance
    between two points, not pathfinding cost. A wall, another entity,
    or off-map blockers between (x1,y1) and (x2,y2) don't change the
    result. For "shortest traversable path" you'd want a separate
    pathfind function (not in this engine yet).

    Coordinates may be ints or floats; the four args must be numeric.
    For entity-to-entity distance just pass entity[A].x, entity[A].y,
    entity[B].x, entity[B].y.
    """
    def _num(v, name):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise FormulaError(
                f"distance(...): {name} must be a number, got "
                f"{type(v).__name__}."
            )
        return v
    x1 = _num(x1, "x1"); y1 = _num(y1, "y1")
    x2 = _num(x2, "x2"); y2 = _num(y2, "y2")
    if not isinstance(mode, str):
        raise FormulaError(
            f"distance(..., mode): mode must be a string, got "
            f"{type(mode).__name__}."
        )
    if mode not in _DISTANCE_MODES:
        allowed = ", ".join(sorted(set(_DISTANCE_MODES)))
        raise FormulaError(
            f"distance(...): unknown mode '{mode}'. Allowed: {allowed}."
        )
    dx = abs(x2 - x1)
    dy = abs(y2 - y1)
    if mode in ("alternating", "alternating_distance", "5-10-5"):
        return int(max(dx, dy) + min(dx, dy) // 2)
    if mode in ("square_radius_distance", "square_radius"):
        return int(max(dx, dy))
    if mode in ("manhattan_distance", "manhattan"):
        return int(dx + dy)
    # euclidean — returns float by design
    return math.sqrt(dx * dx + dy * dy)


# Angle reference axes. Each entry is (dx, dy) — the unit vector
# pointing along that reference. We use these to rotate the raw angle
# so that whichever axis the caller picked reads as 0°. The pairs match
# DIRECTION_VECTORS in logic.py (up = -y because screen coords).
_ANGLE_REFERENCES: Dict[str, Tuple[int, int]] = {
    "up":    ( 0, -1),
    "right": ( 1,  0),
    "down":  ( 0,  1),
    "left":  (-1,  0),
}


def _angle(x1: Any, y1: Any, x2: Any, y2: Any,
           reference: Any = "up", direction: Any = "cw",
           signed: Any = False, as_int: Any = True) -> Any:
    """angle(x1, y1, x2, y2, reference="up", direction="cw",
       signed=False, as_int=True): bearing FROM (x1,y1) TO (x2,y2).

    Default convention is compass bearing: 0° points "up" (the same
    direction !ent move treats as up, i.e. y decreasing), and angles
    grow clockwise. So:
      (0,0) -> (0,-1)  is 0°    (target directly up)
      (0,0) -> (1, 0)  is 90°   (target directly right)
      (0,0) -> (0, 1)  is 180°  (target directly down)
      (0,0) -> (-1,0)  is 270°  (target directly left)
      (0,0) -> (1,-1)  is 45°   (target up-right diagonal)

    Knobs:
      reference   "up" (default) | "right" | "down" | "left". Rotates
                  the zero point. reference="right" with direction="ccw"
                  gives the standard math convention (0° = +x, CCW
                  positive).
      direction   "cw" (default — compass) | "ccw" (math).
      signed      False (default — range [0, 360)) | True (range
                  [-180, 180], with positive in the chosen direction).
      as_int      True (default — rounded to nearest degree, returns
                  int) | False (returns float with arbitrary precision).

    Same-point case: angle(x, y, x, y) is undefined geometrically
    (no displacement). Returns 0 (treating "no direction" as "no
    rotation from the reference") rather than raising — formulas
    often compute angles before knowing whether the target is
    distinct, and forcing every caller to guard would be tedious.

    Entity collisions are ignored — this is the angle between two
    points, not the angle of an actual line of sight.
    """
    def _num(v, name):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise FormulaError(
                f"angle(...): {name} must be a number, got "
                f"{type(v).__name__}."
            )
        return v
    x1 = _num(x1, "x1"); y1 = _num(y1, "y1")
    x2 = _num(x2, "x2"); y2 = _num(y2, "y2")
    if not isinstance(reference, str) or reference not in _ANGLE_REFERENCES:
        allowed = ", ".join(sorted(_ANGLE_REFERENCES.keys()))
        raise FormulaError(
            f"angle(..., reference): must be one of {allowed}, got "
            f"{reference!r}."
        )
    if direction not in ("cw", "ccw"):
        raise FormulaError(
            f"angle(..., direction): must be 'cw' or 'ccw', got "
            f"{direction!r}."
        )
    if not isinstance(signed, bool):
        raise FormulaError(
            f"angle(..., signed): must be bool, got {type(signed).__name__}."
        )
    if not isinstance(as_int, bool):
        raise FormulaError(
            f"angle(..., as_int): must be bool, got {type(as_int).__name__}."
        )
    dx = x2 - x1
    dy = y2 - y1
    if dx == 0 and dy == 0:
        return 0 if as_int else 0.0
    # Compute the angle FROM "up" (y=-1) measured CLOCKWISE. Using
    # math.atan2(dx, -dy) gives exactly that: atan2's first arg is
    # the "y component" of the rotation it computes — by feeding dx
    # there and -dy as the "x component", we rotate the standard
    # math angle into compass orientation in one call.
    raw = math.degrees(math.atan2(dx, -dy))  # range (-180, 180], 0=up, CW
    # Rotate by the chosen reference (offset from "up" measured CW).
    ref_offset_cw = {
        "up": 0.0, "right": 90.0, "down": 180.0, "left": 270.0,
    }[reference]
    a = raw - ref_offset_cw
    if direction == "ccw":
        a = -a
    if signed:
        # Wrap into (-180, 180] — directly "behind" (the reference axis
        # reversed) returns 180, NOT -180, since 180 is the cleaner
        # representation and matches what GMs would write.
        a = a % 360.0
        if a > 180.0:
            a -= 360.0
    else:
        a = a % 360.0
    if as_int:
        # Round to nearest integer then re-wrap: round(359.6) = 360,
        # which should be 0 (unsigned) or -180→180 normalized (signed).
        a = int(round(a))
        if not signed:
            a = a % 360
        elif a > 180:
            a -= 360
        elif a <= -180:
            a += 360
    return a


def _direction_to(x1: Any, y1: Any, x2: Any, y2: Any,
                  allow_diagonals: Any = True) -> str:
    """direction_to(x1, y1, x2, y2, allow_diagonals=True): name of the
    direction FROM (x1,y1) TO (x2,y2), snapped to the engine's cardinal
    (or cardinal+diagonal) direction set.

    With allow_diagonals=True (the default), returns one of:
      "up", "up_right", "right", "down_right",
      "down", "down_left", "left", "up_left"
    Each cell adjacent to (x1,y1) maps to one of these eight names, and
    farther cells snap to the closest of the eight by sign of dx/dy.

    With allow_diagonals=False, returns one of "up", "down", "left",
    "right". Pure diagonals are "clumsily rounded" to the dominant
    axis; perfect 45° ties (|dx| == |dy|) snap to the VERTICAL axis,
    matching the per-step facing rule for cardinal-only systems.

    Same-point case (x1,y1) == (x2,y2) returns "" (empty string).
    There's no displacement and thus no direction; callers wanting a
    sentinel can compare `== ""` rather than guarding with distance().

    Coords may be ints or floats; the result is always one of the
    direction strings above (or "") regardless of input precision.
    Entity collisions are ignored, like distance() and angle() —
    this is pure geometry.
    """
    def _num(v, name):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise FormulaError(
                f"direction_to(...): {name} must be a number, got "
                f"{type(v).__name__}."
            )
        return v
    x1 = _num(x1, "x1"); y1 = _num(y1, "y1")
    x2 = _num(x2, "x2"); y2 = _num(y2, "y2")
    if not isinstance(allow_diagonals, bool):
        raise FormulaError(
            f"direction_to(..., allow_diagonals): must be bool, got "
            f"{type(allow_diagonals).__name__}."
        )
    dx = x2 - x1
    dy = y2 - y1
    if dx == 0 and dy == 0:
        return ""
    # Helper for the sign (vector component) of a number — we don't use
    # math.copysign because that returns +/- 1.0 even for input 0 and
    # we want true 0 for "no displacement on this axis".
    def _sign(v):
        if v > 0: return 1
        if v < 0: return -1
        return 0
    sx, sy = _sign(dx), _sign(dy)
    if allow_diagonals:
        # 8-way snap: each component independently contributes its sign.
        names = {
            ( 0, -1): "up",
            ( 1, -1): "up_right",
            ( 1,  0): "right",
            ( 1,  1): "down_right",
            ( 0,  1): "down",
            (-1,  1): "down_left",
            (-1,  0): "left",
            (-1, -1): "up_left",
        }
        return names[(sx, sy)]
    # 4-way snap: pick the dominant axis. On exact ties prefer
    # vertical (the "ties-prefer-vertical" convention used by
    # cardinal-only diagonal facing in move_dirs).
    if abs(dx) > abs(dy):
        return "right" if sx > 0 else "left"
    # abs(dy) >= abs(dx) — vertical wins ties
    return "down" if sy > 0 else "up"


# --- math helpers ------------------------------------------------------------
# Pure numeric functions exposed to formulas. min/max/abs/round/int/float
# already live in _ALLOWED_FUNCS; these fill the common gaps (roots,
# rounding direction, clamping, sign). Each validates its arguments and
# raises FormulaError on a type mismatch rather than letting a bare
# Python TypeError bubble up as a generic "Runtime error".

def _num_arg(v: Any, fname: str, argname: str) -> Any:
    """Shared numeric-arg guard. bool is rejected even though it's an
    int subclass — passing True/False to a math function is almost
    always a mistake, and silently treating True as 1 hides it."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise FormulaError(
            f"{fname}(...): {argname} must be a number, got "
            f"{type(v).__name__}."
        )
    return v


def _sqrt(v: Any) -> float:
    """sqrt(value): the square root of a number >= 0."""
    _num_arg(v, "sqrt", "value")
    if v < 0:
        raise FormulaError(f"sqrt(value): value must be >= 0, got {v}.")
    return math.sqrt(v)


def _floor(v: Any) -> int:
    """floor(value): the largest whole number not above `value`."""
    _num_arg(v, "floor", "value")
    return math.floor(near_whole(v))


def _ceil(v: Any) -> int:
    """ceil(value): the smallest whole number not below `value`."""
    _num_arg(v, "ceil", "value")
    return math.ceil(near_whole(v))


def _int(x: Any = 0, base: Any = None) -> int:
    if base is not None:
        return int(x, base)
    return int(near_whole(x))


# ---- resource bounds ---------------------------------------------------
# A formula's cost must not follow its ARGUMENTS unboundedly: inline `$()`
# args put read-only formulas in every player's hands, and one `9**9**9` or
# `cells_in_rect(0, 0, 10**6, 10**6)` would block the event loop — for every
# server the bot is in. Defaults mirror the formula_cell_limit /
# formula_size_limit rules; FormulaEngine._namespace binds the match's values.
_DEFAULT_CELL_LIMIT = 100_000
_DEFAULT_SIZE_LIMIT = 100_000


def _max_int_digits() -> int:
    """Largest integer (in decimal digits) a formula may produce: Python's
    own int-to-string limit, beyond which the value can't be shown in a
    reply or written to a save file (json.dumps raises)."""
    try:
        import sys
        lim = sys.get_int_max_str_digits()
    except AttributeError:
        lim = 4300
    return lim if lim > 0 else 4300


# One cell budget shared by every builder call of one selector query
# (X32: each `where:` reading's builder call charged only itself, so a
# player's `!find "where:..."` ran 2000 x formula_cell_limit cells). A
# one-item list of the cells left; None outside such a query.
QUERY_CELL_BUDGET: "contextvars.ContextVar[Optional[List[int]]]" = \
    contextvars.ContextVar("fcs_query_cell_budget", default=None)


def _cell_budget(n: int, fname: str, limit: int) -> None:
    """Refuse a geometry query that would generate or walk `n` cells; inside
    a selector query, also charge the query's shared budget."""
    if n > limit:
        raise FormulaError(
            f"{fname}(...): would cover {n} cells, over the "
            f"formula_cell_limit of {limit}."
        )
    shared = QUERY_CELL_BUDGET.get()
    if shared is not None:
        shared[0] -= n
        if shared[0] < 0:
            raise QueryBudgetSpent(
                f"{fname}(...): this query's formulas together cover more "
                f"cells than the formula_cell_limit of {limit} allows one "
                f"query.")


# X34: the list values a selector query's `where:` readings may build
# together ([built, cap]); a reading past it stops the query. None outside
# a query's reading.
QUERY_WORK: "contextvars.ContextVar[Optional[List[int]]]" = \
    contextvars.ContextVar("vtt_query_work", default=None)


class QueryBudgetSpent(FormulaError):
    """A selector query spent its shared cell budget: refuses the whole
    query (a `where:` reading's other errors are only a non-match)."""


def _int_too_big(msg: str) -> FormulaError:
    return FormulaError(
        f"{msg}: the result would exceed {_max_int_digits()} digits "
        f"(the largest integer that can be displayed or saved)."
    )


_INT_CAP_CACHE: Dict[int, int] = {}


def _int_ok(r: Any, what: str) -> Any:
    """`r` when it isn't an integer past _max_int_digits() digits (one that
    can't be shown, hashed or saved), else a refusal. Cheap: a comparison
    with a cached power of ten."""
    if isinstance(r, int) and not isinstance(r, bool):
        lim = _max_int_digits()
        cap = _INT_CAP_CACHE.get(lim)
        if cap is None:
            cap = _INT_CAP_CACHE[lim] = 10 ** lim
        if r >= cap or r <= -cap:
            raise _int_too_big(what)
    return r


def _item_count(v: Any, cap: int) -> int:
    """How many items list / dict `v` holds, nested ones included (a list
    of three lists of four counts 15), stopping past `cap`."""
    n, stack = 0, [v]
    while stack and n <= cap:
        x = stack.pop()
        items = x.values() if isinstance(x, dict) else x
        n += len(x)
        stack.extend(y for y in items
                     if isinstance(y, (list, tuple, dict)) and y)
    return n


def _size_of(v: Any, cap: int) -> int:
    """About how many characters `v` writes as text, counted without
    building it and stopping past `cap`: a text its length, a number its
    digits, a list / dict one per item plus its items. A list holding the
    same big list many times counts each time, as its text would."""
    n, stack = 0, [v]
    while stack and n <= cap:
        x = stack.pop()
        if isinstance(x, str):
            n += len(x) + 2
        elif isinstance(x, dict):
            n += 2 + len(x)
            stack.extend(x.keys())
            stack.extend(x.values())
        elif isinstance(x, (list, tuple)):
            n += 2 + len(x)
            stack.extend(x)
        elif isinstance(x, int) and not isinstance(x, bool):
            n += x.bit_length() // 3 + 1
        else:
            n += 5
    return n


def _text_of(v: Any, limit: int = _DEFAULT_SIZE_LIMIT,
             what: str = "str") -> str:
    """str(v), refused when the text would pass formula_size_limit: a list
    holding the same big list many times is small in memory but huge as
    text (gigabytes from one `$()`)."""
    if isinstance(v, str):
        return v
    if callable(v):
        # A function used as a value (`f'{roll}'`) printed its internal
        # object and memory address (pass 80).
        raise FormulaError(
            f"{what}(...): that is a function, not a value; call it "
            f"(`{getattr(v, '__name__', 'f')}(...)`) to use what it gives.")
    if isinstance(v, (list, tuple, dict)) and _size_of(v, limit) > limit:
        raise FormulaError(
            f"{what}(...): the text would be over the formula_size_limit of "
            f"{limit} characters.")
    return str(v)


def _round(x: Any, ndigits: Any = None) -> Any:
    """round(x, ndigits=None), as Python's, without computing 10**-ndigits
    for a whole number rounded to a huge negative ndigits (minutes of CPU
    for round(5, -10**8)): past the largest integer's digits it is 0."""
    if (isinstance(x, int) and not isinstance(x, bool)
            and isinstance(ndigits, int) and not isinstance(ndigits, bool)
            and ndigits < -(_max_int_digits() + 1)):
        return 0
    return round(x, ndigits) if ndigits is not None else round(x)


def _safe_pow(a: Any, b: Any) -> Any:
    """`a ** b` with the integer result size checked BEFORE computing it
    (9**9**9 is ~370 million digits and takes hours). Float overflow is
    already fast (OverflowError)."""
    if (isinstance(a, int) and isinstance(b, int) and b > 1
            and abs(a) > 1 and b * math.log10(abs(a)) >= _max_int_digits()):
        raise _int_too_big("** / pow")
    return _int_ok(a ** b, "** / pow")


def _safe_mul(a: Any, b: Any, limit: int = _DEFAULT_SIZE_LIMIT) -> Any:
    """`a * b` with sequence repetition ('ab' * n, [0] * n) capped at
    formula_size_limit and integer products at the displayable size."""
    if isinstance(a, int) and isinstance(b, (str, list, tuple)):
        a, b = b, a
    if isinstance(a, (str, list, tuple)) and isinstance(b, int):
        # A list's items count with everything nested in them: [r] * n
        # holds n references to r, and its text, copies and comparisons
        # cost n times r.
        n = len(a) if isinstance(a, str) else _item_count(a, limit)
        if b > 0 and n * b > limit:
            raise FormulaError(
                f"*: would build a {type(a).__name__} of "
                f"{'length' if isinstance(a, str) else 'size'} "
                f"{n * b}, over the formula_size_limit of {limit}."
            )
    elif (isinstance(a, int) and isinstance(b, int) and a and b
          and (a.bit_length() + b.bit_length()) * 0.30103
          > _max_int_digits() + 1):
        raise _int_too_big("*")
    return _int_ok(a * b, "*")


def _safe_add(a: Any, b: Any, limit: int = _DEFAULT_SIZE_LIMIT) -> Any:
    """`a + b` with string/list concatenation capped at formula_size_limit
    (a loop doubling `s = s + s` otherwise grows without bound)."""
    if (isinstance(a, (str, list, tuple)) and isinstance(b, (str, list, tuple))
            and len(a) + len(b) > limit):
        raise FormulaError(
            f"+: would build a {type(a).__name__} of length "
            f"{len(a) + len(b)}, over the formula_size_limit of {limit}."
        )
    return _int_ok(a + b, "+")


def _safe_mod(a: Any, b: Any) -> Any:
    """`a % b` for numbers. `%` on a string is Python's printf formatting,
    where a width like '%999999999d' allocates gigabytes; formulas build
    strings with `+` and str() instead."""
    if isinstance(a, str):
        raise FormulaError(
            "%: string formatting isn't supported in formulas — build the "
            "text with + and str() instead."
        )
    return a % b


_ARITH_GUARDS = {ast.Pow: "__safe_pow", ast.Mult: "__safe_mul",
                 ast.Add: "__safe_add", ast.Mod: "__safe_mod"}


class _ArithGuardTransformer(ast.NodeTransformer):
    """Rewrites `a ** b`, `a * b`, `a + b` and `a % b` into the bounded
    __safe_* helpers (see above). Runs AFTER validation — the validator
    doesn't know the helper names — right before every compile, so each
    user formula (expression, program, action body, !func) is covered.
    Evaluation order is unchanged: left, then right, then the operation."""

    def visit_Tuple(self, node: ast.Tuple) -> ast.AST:
        # Coordinates are lists in formulas: a tuple VALUE written in a
        # formula ((3, 3)) is built as a list, so it equals a stored
        # coordinate and a function's [x, y] result. Loop targets
        # (`for x, y in ...`) are Store tuples and stay as they are.
        self.generic_visit(node)
        if isinstance(node.ctx, ast.Load):
            return ast.copy_location(ast.List(elts=node.elts, ctx=ast.Load()),
                                     node)
        return node

    def visit_Dict(self, node: ast.Dict) -> ast.AST:
        # A tuple used as a dict KEY stays a tuple (a list can't be a key).
        node.keys = [k if isinstance(k, ast.Tuple) or k is None
                     else self.visit(k) for k in node.keys]
        for k in node.keys:
            if isinstance(k, ast.Tuple):
                k.elts = [self.visit(e) for e in k.elts]
        node.values = [self.visit(v) for v in node.values]
        return node

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        self.generic_visit(node)
        fn = _ARITH_GUARDS.get(type(node.op))
        if fn is None:
            return node
        return ast.copy_location(
            ast.Call(func=ast.Name(id=fn, ctx=ast.Load()),
                     args=[node.left, node.right], keywords=[]),
            node)


def _listify(v: Any) -> Any:
    """`v` with every tuple inside turned into a list. Returns the same object
    when there is no tuple to convert (no copy on the common path)."""
    if isinstance(v, tuple):
        return [_listify(x) for x in v]
    if isinstance(v, list):
        out = None
        for i, x in enumerate(v):
            y = _listify(x)
            if y is not x:
                if out is None:
                    out = list(v[:i])
                out.append(y)
            elif out is not None:
                out.append(x)
        return v if out is None else out
    if isinstance(v, dict):
        changed = {k: _listify(x) for k, x in v.items()}
        return v if all(changed[k] is v[k] for k in v) else changed
    return v


# The x / y parameter pairs a coordinate list can fill (FormulaEngine.
# _namespace, _coord_lists), and the first parameters naming the unit whose
# map a function without a map slot works on.
_X_PARAMS = {"x": "y", "x1": "y1", "x2": "y2", "from_x": "from_y",
             "origin_x": "origin_y"}
_UNIT_REF_PARAMS = frozenset({"eid_t", "target_t", "target_token", "rider"})
_COORD_PARAM_CACHE: Dict[Any, Optional[List[str]]] = {}
# fname -> (code object, params) of the built-ins a namespace wraps: a
# namespace is built per formula, so _namespace reads this first.
_COORD_PARAMS_BY_NAME: Dict[str, Tuple[Any, Optional[List[str]]]] = {}


def _coord_pair_params(fn: Callable) -> Optional[List[str]]:
    """`fn`'s parameter names when it takes an x / y pair, else None
    (cached per code object: namespaces are built per formula)."""
    code = getattr(fn, "__code__", None)
    key = code if code is not None else fn
    if key in _COORD_PARAM_CACHE:
        return _COORD_PARAM_CACHE[key]
    out: Optional[List[str]] = None
    try:
        params = list(inspect.signature(fn).parameters)
    except (TypeError, ValueError):
        params = []
    if any(p in _X_PARAMS and i + 1 < len(params)
           and params[i + 1] == _X_PARAMS[p] for i, p in enumerate(params)):
        out = params
    _COORD_PARAM_CACHE[key] = out
    return out


# What a reading function answers for cells on two maps (or a cell on
# another map than its unit / zone): no relation (multi_map_design §2), as
# entity_distance and can_see answer for units. A function not listed
# refuses such cells (the writers, and reads with no meaningful answer).
_CROSS_MAP_NO_RELATION: Dict[str, Any] = {
    "distance": None, "angle": None, "direction_to": None,
    "has_los": False, "occupies": False, "cell_in_zone": False,
    "entities_on_los": [], "entities_in_line_ignorelos": [],
    "entities_in_line_until": [],
}

_COORD_X_SLOTS: Dict[Tuple[str, ...], List[int]] = {}


def _coord_x_slots(params: List[str]) -> List[int]:
    """The indexes of the x parameters of `params`' x / y pairs (cached)."""
    key = tuple(params)
    xs = _COORD_X_SLOTS.get(key)
    if xs is None:
        xs = [i for i, p in enumerate(params) if p in _X_PARAMS
              and i + 1 < len(params) and params[i + 1] == _X_PARAMS[p]]
        _COORD_X_SLOTS[key] = xs
    return xs


def _is_coord_value(v: Any) -> bool:
    """A cell value: [x, y], [x, y, map] or a location target (Coord)."""
    if isinstance(v, (list, tuple)):
        return (len(v) in (2, 3)
                and all(isinstance(n, int) and not isinstance(n, bool)
                        for n in v[:2])
                and (len(v) == 2 or isinstance(v[2], str)))
    return type(v).__name__ == "Coord" and hasattr(v, "x")


def _declared(fn: Callable, positional: Tuple[str, ...],
              keywords: Tuple[str, ...] = (), required: int = 4) -> Callable:
    """`fn` (a wrapper taking `*a, **k`) marked with the positional
    parameters and extra keywords it reads itself (#528: builtin_specs,
    the docstring guard and the lint read them)."""
    fn.__positional__ = tuple(positional)
    fn.__keywords__ = tuple(keywords)
    fn.__required__ = required
    return fn


def _wrapping(inner: Callable, outer: Callable) -> Callable:
    """`outer` (a wrapper calling `inner`) marked as wrapping it."""
    outer.__wrapped__ = inner
    outer.__doc__ = inner.__doc__
    return outer


def _plain_cells(v: Any) -> Any:
    """A list holding action cell targets (Coord) with each as a coordinate
    list; anything else as it is."""
    if type(v) is list and any(type(c).__name__ == "Coord" for c in v):
        return [c.store_value() if type(c).__name__ == "Coord" else c
                for c in v]
    return v


# Print what they are given: a cell target prints as (3,3) there.
_TEXT_OUT_FUNCS = frozenset({"say", "print", "say_to", "log", "emit",
                             "map_with", "filter_with", "sort_by",
                             "eval_at", "use_action"})


class _lists_out:
    """A built-in function whose result has its tuples turned into lists.
    A slotted object: a namespace wraps every built-in on each build, and
    a closure with its name and docstring copied cost several times more.
    `__wrapped__` is the function (!help function reads its signature)."""
    __slots__ = ("__wrapped__",)

    def __init__(self, fn: Callable) -> None:
        self.__wrapped__ = fn

    def __call__(self, *a: Any, **k: Any) -> Any:
        for v in a:
            if isinstance(v, DataProxy):
                a = tuple(_proxy_dict(x) for x in a)
                break
        if k:
            k = {n: _proxy_dict(x) for n, x in k.items()}
        return _listify(self.__wrapped__(*a, **k))

    @property
    def __name__(self) -> str:
        return getattr(self.__wrapped__, "__name__", "fn")

    @property
    def __doc__(self) -> Optional[str]:   # type: ignore[override]
        return getattr(self.__wrapped__, "__doc__", None)


# Refusals naming a value's type (`got {type(v).__name__}`) read
# "function" for a built-in used as a value (pass 80: "got _lists_out").
_lists_out.__name__ = "function"


class _cells_in(_lists_out):
    """The same for a match function, whose lists of cells may hold an
    action's cell targets (`cells_minus(burst, [target])`,
    `zone_spawn('fire', target)` with several targets)."""
    __slots__ = ()

    def __call__(self, *a: Any, **k: Any) -> Any:
        for v in a:
            if type(v) is list and v or isinstance(v, DataProxy):
                a = tuple(_plain_cells(_proxy_dict(x)) for x in a)
                break
        if k:
            k = {n: _plain_cells(_proxy_dict(x)) for n, x in k.items()}
        return _listify(self.__wrapped__(*a, **k))


_cells_in.__name__ = "function"


class _proxies_in(_lists_out):
    """The same for a function that takes `source` or `this_action` itself:
    it reads or names the live data."""
    __slots__ = ()

    def __call__(self, *a: Any, **k: Any) -> Any:
        return _listify(self.__wrapped__(*a, **k))


_proxies_in.__name__ = "function"
_PROXY_ARG_FUNCS = frozenset({"get", "eval_at"})


def _proxy_dict(v: Any) -> Any:
    """A data proxy handed to a function whole, as the dict it stands
    for; anything else unchanged."""
    return v.whole() if isinstance(v, DataProxy) else v


def _guard_arith(tree: ast.AST) -> ast.AST:
    tree = _ArithGuardTransformer().visit(tree)
    ast.fix_missing_locations(tree)
    return tree


def _pow(base: Any, exp: Any) -> Any:
    """pow(base, exp): base raised to exp (whole numbers stay whole), bounded
    like `**`."""
    _num_arg(base, "pow", "base")
    _num_arg(exp, "pow", "exp")
    # math via Python's ** so int**int stays int where possible (matches
    # the existing ** operator's behavior); guard the 0**negative and
    # negative-base-fractional-exp cases that raise/return complex.
    try:
        result = _safe_pow(base, exp)
    except ZeroDivisionError:
        raise FormulaError("pow(base, exp): 0 raised to a negative power.")
    if isinstance(result, complex):
        raise FormulaError(
            "pow(base, exp): result is complex (negative base with a "
            "fractional exponent)."
        )
    return result


def _clamp(v: Any, lo: Any, hi: Any) -> Any:
    """clamp(value, lo, hi): value pinned into [lo, hi]. Returns lo if
    value < lo, hi if value > hi, else value unchanged. Requires
    lo <= hi — an inverted range is almost certainly a bug, so we
    raise rather than silently swap."""
    _num_arg(v, "clamp", "value")
    _num_arg(lo, "clamp", "lo")
    _num_arg(hi, "clamp", "hi")
    if lo > hi:
        raise FormulaError(
            f"clamp(value, lo, hi): lo ({lo}) must be <= hi ({hi})."
        )
    if v < lo:
        return lo
    if v > hi:
        return hi
    return v


_BAND_NUM = r"-?\d+(?:\.\d+)?"


def _band_range(rng: str) -> Tuple[Optional[float], Optional[float]]:
    """A band's range as (lo, hi), None for an open end; (None, None) when
    it doesn't parse. `lo-hi` takes negative ends (`-5--1`, `-5-0`); a
    leading `-` alone is `-hi` (up to hi)."""
    m = re.fullmatch(f"({_BAND_NUM})-({_BAND_NUM})", rng)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.fullmatch(f"({_BAND_NUM})([+-])", rng)
    if m:
        return float(m.group(1)), None
    m = re.fullmatch(f"-({_BAND_NUM})", rng)
    if m:
        return None, float(m.group(1))
    m = re.fullmatch(_BAND_NUM, rng)
    if m:
        return float(rng), float(rng)
    return None, None


def _band(value: Any, spec: Any, default: Any = None) -> Any:
    """band(value, spec, default=None): look `value` up in a banded table and
    return the matching band's result (FIRST match wins). `spec` is a comma-
    separated list of `range:result` entries; a range is `lo-hi` (inclusive),
    `n` (exact), `lo+` / `lo-` (lo and up), or `-hi` (up to hi). Models the
    doc's munition falloff, e.g. band(dist, "1-2:120,3-5:100,6-9:80,10+:0").
    Result is coerced to a number when numeric, else left a string. No band
    matches -> `default` if given, else a FormulaError."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FormulaError("band(value, ...): value must be a number.")
    if not isinstance(spec, str):
        raise FormulaError("band(value, spec, ...): spec must be a string.")
    bands: List[Tuple[Optional[float], Optional[float], str]] = []
    for entry in spec.split(","):
        entry = entry.strip()
        if not entry:
            continue
        rng, colon, res = entry.partition(":")
        lo, hi = _band_range(rng.strip()) if colon else (None, None)
        if not colon or (lo, hi) == (None, None):
            # A typo'd entry used to be skipped, so a later band or the
            # default answered instead (and `-5-0` couldn't be written).
            raise FormulaError(
                f"band(value, spec): can't read the band `{entry}` — use "
                f"lo-hi, n, lo+, lo- or -hi, then :result.")
        if lo is not None and hi is not None and lo > hi:
            raise FormulaError(
                f"band(value, spec): the band `{rng.strip()}` runs "
                f"backwards (write it low-high).")
        bands.append((lo, hi, res))
    for lo, hi, res in bands:
        if (lo is None or value >= lo) and (hi is None or value <= hi):
            res = res.strip()
            try:
                return int(res)
            except ValueError:
                pass
            try:
                return float(res)
            except ValueError:
                return res
    if default is not None:
        return default
    raise FormulaError(
        f"band({value}, ...): no band matched and no default was given.")


def _sign(v: Any) -> int:
    """sign(value): -1 if negative, 0 if zero, 1 if positive. Returns an
    int regardless of input type so it composes cleanly with int math."""
    _num_arg(v, "sign", "value")
    if v > 0:
        return 1
    if v < 0:
        return -1
    return 0


def _len(v: Any) -> int:
    """len(value): how many items a list or a dict holds, or how many
    characters a text has: `len(entities_within(self, 3,
    'square_radius_distance', 'hostile'))` counts the enemies near a unit.
    A value without a length (a number, None) is refused."""
    if isinstance(v, dict):
        return len(_data_items(v))
    if type(v).__name__ == "Coord":
        return len(v)
    if isinstance(v, (list, tuple, str)):
        return len(v)
    raise FormulaError(
        f"len(value): value has no length (got {type(v).__name__}); "
        f"len works on lists, strings, and the coordinate lists "
        f"returned by cells_in_* / entities_within."
    )


# --- area / shape helpers ----------------------------------------------------
# Pure geometric functions that return LISTS of (x, y) coordinate tuples
# for an area shape. Called with `bounds` (width, height) — formulas always
# pass the match's — they keep only the cells ON the map and never visit the
# others, so a shape with far-off coordinates costs no more than the map
# (without bounds they are plain geometry and may list off-grid cells).
# Coordinates are 1-indexed to match the rest of the engine.

_IMPL_NAME_RE = re.compile(
    r"(?:FormulaEngine\._namespace\.<locals>\.)?(?<![A-Za-z0-9_])"
    r"_([a-z][a-z0-9_]*)\(\)")

# A wrapper without a name of its own.
_IMPL_LAMBDA_RE = re.compile(
    r"FormulaEngine\._namespace(?:\.<locals>\.[\w<>]+)+\(\)")


def _runtime_msg(e: BaseException) -> str:
    """A Python exception's message as a formula author should read it: a
    wrong-arity call reports `slot_capacity() missing 2 required positional
    arguments`, not the private `FormulaEngine._namespace.<locals>.
    _slot_capacity()` it is implemented as."""
    msg = _IMPL_NAME_RE.sub(r"\1()", re.sub(r"[\w.]*<locals>\.", "", str(e)))
    msg = _IMPL_LAMBDA_RE.sub("the function", msg)
    if re.search(r"cannot convert float (infinity|NaN) to integer", msg):
        # 1e309 or float('nan') where a cell, a radius or a count goes.
        return ("a number is infinite or NaN where a whole number goes "
                "(a coordinate, a radius, a length or a count).")
    mu = re.search(r"cannot unpack non-iterable (\w+) object", msg)
    if mu is not None:
        kind = {"int": "a number", "float": "a number", "bool": "a bool",
                "NoneType": "None"}.get(mu.group(1), mu.group(1))
        return f"unpacking (a, b = ...) needs a list, got {kind}."
    mt = _NO_KW_RE.search(msg)
    if mt is not None:
        # A C builtin (abs) says it differently (L37).
        return f"{mt.group(1)} takes no keyword arguments (map= included)."
    mn = _NONE_CMP_RE.search(msg)
    if mn is not None:
        # A value that reads None compared with a number: a permanent
        # status's duration (status_counter_add / status_duration), a
        # schedule gone, a missing field (L37).
        return (f"a comparison `{mn.group(1)}` met None: a value read as "
                f"None (no duration on a permanent status, a missing field) "
                f"was compared with a number; test it with `!= None` first.")
    mt = _MAP_KW_RE.search(msg)
    if mt is not None:
        # map= on a function with no map slot (it works on its unit's or
        # zone's map), said as L15's hint says a map word.
        if mt.group(1) in _ALLOWED_FUNCS:
            # A pure helper works on the values it is given (L24).
            return f"{mt.group(1)} takes no map=."
        return (f"{mt.group(1)} takes no map= (it works on one map: its "
                f"unit's, its zone's or the formula's).")
    ma = _ARITY_RE.match(msg)
    if ma is not None:
        # A call that doesn't fit: Python's own words name the code's
        # parameters (`eid_t`); the call form says how it is written.
        form = _call_form(ma.group(1))
        if form:
            return (f"{ma.group(1)}() {ma.group(2)}; it is called `{form}`."
                    + _UNITS_FORM.get(ma.group(1), ""))
    return msg


# A function between cells called with units: the one that takes them.
_UNITS_FORM = {
    "direction_to": " It takes two cells; from a unit's to another's: "
                    "`direction_to(entity_center(a), entity_center(b))`.",
    "distance": " It measures two cells; between units (or a unit and a "
                "cell) it is `entity_distance(a, b)`.",
    "can_see": " Whether a unit sees another: `b in visible_entities(a)`.",
    "has_los": " It takes two cells; between units it is "
               "`has_los_corners(a, b)`, and whether one sees the other "
               "`b in visible_entities(a)`.",
}


def _not_a_unit_text(value: Any) -> str:
    """The refusal of a value that is no unit's id where a built-in takes
    one, naming the built-in and what a cell or a list of units needs."""
    frame, name = sys._getframe(1), ""
    while frame is not None and frame.f_globals.get("__builtins__") != {}:
        word = frame.f_code.co_name.lstrip("_")
        if word in _MATCH_FUNC_NAMES:
            name = word
        frame = frame.f_back
    text = (f"{name + ': ' if name else ''}a unit is named by its id (a "
            f"text), got {_kind_word(value)}.")
    if isinstance(value, (list, tuple)) and any(
            isinstance(v, str) for v in value):
        return (text + " 💡 It takes one unit at a time: `for u in "
                "each(units): ...`.")
    if isinstance(value, (list, tuple, int, float)) \
            and not isinstance(value, bool):
        return (text + " 💡 For a cell: `cell_entity(x, y)` is the unit on "
                "it, `entities_in_area(x, y, radius)` those around it.")
    return text


_ARITY_RE = re.compile(
    r"(\w+)\(\) (missing \d+ required (?:positional |keyword-only )?"
    r"arguments?|takes (?:from |at most |at least |exactly )?\d+(?: to \d+)? "
    r"(?:positional )?arguments? but \d+ (?:was|were) given|"
    r"got an unexpected keyword argument '\w+'|"
    r"got multiple values for argument '\w+')")


def _call_form(name: str) -> str:
    """A built-in function's call form as `!help function` shows it, "" for
    a name that isn't one."""
    if name not in _MATCH_FUNC_NAMES and name not in _ALLOWED_FUNCS:
        return ""
    try:
        return str(function_reference().get(name, {}).get("signature") or "")
    except Exception:
        return ""


_MAP_KW_RE = re.compile(r"(\w+)\(\) got an unexpected keyword argument 'map'")
_NO_KW_RE = re.compile(r"^(\w+)\(\) takes no keyword arguments$")
_NONE_CMP_RE = re.compile(
    r"'([<>]=?)' not supported between instances of '(?:NoneType'"
    r" and '\w+|\w+' and 'NoneType)'")


def _cell_arg(v: Any, fname: str, argname: str) -> int:
    """int(v) for a cell coordinate, as permissive as a bare int() (numeric
    strings and floats work), but a bad value names the function and the
    argument instead of surfacing Python's 'invalid literal for int()'."""
    if isinstance(v, bool):
        raise FormulaError(f"{fname}(...): {argname} must be a number, got bool.")
    try:
        return int(v)
    except (TypeError, ValueError):
        raise FormulaError(
            f"{fname}(...): {argname} must be a number, got "
            f"{type(v).__name__} ({v!r}).")


def _coord_int(v: Any, fname: str, argname: str) -> int:
    """Coerce a coordinate arg to int, rejecting non-numerics. Floats are
    floored (a fractional coordinate snaps to its containing cell)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise FormulaError(
            f"{fname}(...): {argname} must be a number, got "
            f"{type(v).__name__}."
        )
    return int(math.floor(v))


def _clip_range(x_lo: int, x_hi: int, y_lo: int, y_hi: int,
                bounds: Optional[Tuple[int, int]]) -> Tuple[range, range]:
    """The x and y ranges of a box, cut to the map when `bounds` (width,
    height) is given: the area builders then never visit a cell off the map,
    so their cost follows the map, not the numbers a formula passes."""
    if bounds is not None:
        x_lo, x_hi = max(x_lo, 1), min(x_hi, bounds[0])
        y_lo, y_hi = max(y_lo, 1), min(y_hi, bounds[1])
    return range(x_lo, x_hi + 1), range(y_lo, y_hi + 1)


def _drop_voids(cells: list, bounds: Optional[tuple]) -> list:
    """`cells` without the map's void cells (the third item of `bounds`,
    when given): a void is no cell of the map."""
    if bounds is None or len(bounds) < 3 or not bounds[2]:
        return cells
    voids = bounds[2]
    return [c for c in cells if c not in voids]


def _half_coord(v: Any, fname: str, what: str) -> float:
    """A coordinate that may sit on a grid line (#641): a whole number (a
    cell's centre) or one ending in .5 (a corner or an edge between
    cells)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise FormulaError(f"{fname}(...): {what} must be a number, got "
                           f"{type(v).__name__}.")
    if isinstance(v, float) and not (v * 2).is_integer():
        raise FormulaError(f"{fname}(...): {what} is a whole cell or a "
                           f"half one (a grid line between cells: 3.5), "
                           f"not {v}.")
    if abs(v) > 10 ** 9:
        raise FormulaError(f"{fname}(...): {what} is out of range.")
    return float(v) if isinstance(v, float) and not v.is_integer() else int(v)


# ---- #647 area coverage shares ------------------------------------------
# Exact clipping of a cell's square against an area: polygons clipped by
# half-planes (Sutherland-Hodgman), a disc by the triangle-circle sum. The
# coordinates are relative to the area's origin, y down, compass bearings
# (0 = up, clockwise), as the plain builders use.

COVER_UNITS = ("percent", "fraction")
# The engine's own request for unrounded fractions (the unit searches
# judge a body from them); an object no formula can pass.
_RAW_COVER = object()
COVER_BODIES = ("body", "max", "sum")


def _poly_clip(poly: List[Tuple[float, float]], a: float, b: float,
               c: float) -> List[Tuple[float, float]]:
    """The part of a convex polygon where a*x + b*y <= c."""
    out: List[Tuple[float, float]] = []
    n = len(poly)
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        fp = a * p[0] + b * p[1] - c
        fq = a * q[0] + b * q[1] - c
        if fp <= 0:
            out.append(p)
        if (fp < 0 < fq) or (fq < 0 < fp):
            t = fp / (fp - fq)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def _poly_area(poly: List[Tuple[float, float]]) -> float:
    n = len(poly)
    if n < 3:
        return 0.0
    return abs(sum(poly[i][0] * poly[(i + 1) % n][1]
                   - poly[(i + 1) % n][0] * poly[i][1]
                   for i in range(n))) / 2.0


def _seg_disc(p: Tuple[float, float], q: Tuple[float, float],
              r: float) -> float:
    """Signed area of (disc of radius r at the origin) ∩ triangle (origin,
    p, q)."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    A = dx * dx + dy * dy
    ts = [0.0, 1.0]
    if A > 0:
        B = 2 * (p[0] * dx + p[1] * dy)
        C = p[0] * p[0] + p[1] * p[1] - r * r
        disc = B * B - 4 * A * C
        if disc > 0:
            sq = math.sqrt(disc)
            for t in ((-B - sq) / (2 * A), (-B + sq) / (2 * A)):
                if 0 < t < 1:
                    ts.append(t)
    ts.sort()
    total = 0.0
    for i in range(len(ts) - 1):
        a = (p[0] + dx * ts[i], p[1] + dy * ts[i])
        b = (p[0] + dx * ts[i + 1], p[1] + dy * ts[i + 1])
        cr = a[0] * b[1] - a[1] * b[0]
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        # strictly inside (a tangent edge touches the circle at one point
        # and lies outside it)
        if mx * mx + my * my < r * r * (1 - 1e-12):
            total += cr / 2.0
        else:
            total += r * r * math.atan2(cr, a[0] * b[0] + a[1] * b[1]) / 2.0
    return total


def _poly_disc_area(poly: List[Tuple[float, float]], r: float) -> float:
    """Area of a convex polygon ∩ the disc of radius r at the origin."""
    n = len(poly)
    if n < 3 or r <= 0:
        return 0.0
    return abs(sum(_seg_disc(poly[i], poly[(i + 1) % n], r)
                   for i in range(n)))


def _cell_poly(dx: float, dy: float) -> List[Tuple[float, float]]:
    return [(dx - .5, dy - .5), (dx + .5, dy - .5), (dx + .5, dy + .5),
            (dx - .5, dy + .5)]


def _bearing_vec(deg: float) -> Tuple[float, float]:
    rad = math.radians(deg)
    return (math.sin(rad), -math.cos(rad))


def _wedge_clip(poly: List[Tuple[float, float]], center: float,
                half: float) -> List[Tuple[float, float]]:
    """A polygon clipped to the wedge within `half` (< 90) degrees of the
    bearing `center` (from the origin)."""
    if half >= 90:
        ux, uy = _bearing_vec(center)
        return _poly_clip(poly, -ux, -uy, 0.0)
    b1 = _bearing_vec(center - half)
    b2 = _bearing_vec(center + half)
    sgn = 1.0 if b1[0] * b2[1] - b1[1] * b2[0] > 0 else -1.0
    poly = _poly_clip(poly, sgn * b1[1], -sgn * b1[0], 0.0)
    return _poly_clip(poly, -sgn * b2[1], sgn * b2[0], 0.0)


def _cone_reach_area(poly: List[Tuple[float, float]], length: float,
                     end: str, center: float, metric: str) -> float:
    """Area of a polygon (already cut to the cone's bearings) within the
    cone's reach: up to `length` along the centreline (flat) or within
    `length` of the apex by `metric` (round)."""
    if end == "flat":
        ux, uy = _bearing_vec(center)
        return _poly_area(_poly_clip(poly, ux, uy, length))
    if metric.startswith("square_radius"):
        for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            poly = _poly_clip(poly, a, b, length)
        return _poly_area(poly)
    if metric.startswith("manhattan"):
        for a, b in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            poly = _poly_clip(poly, a, b, length)
        return _poly_area(poly)
    return _poly_disc_area(poly, length)


def _cone_cell_share(dx: float, dy: float, center: float, half: float,
                     length: float, end: str, metric: str) -> float:
    """The share of the cell at offset (dx, dy) from the cone's apex that
    the cone covers (#647). A cone wider than 180 degrees is the whole
    reach less the narrower wedge behind it."""
    sq = _cell_poly(dx, dy)
    if half >= 180:
        return _cone_reach_area(sq, length, end, center, metric)
    if half <= 90:
        return _cone_reach_area(_wedge_clip(sq, center, half), length, end,
                                center, metric)
    whole = _cone_reach_area(sq, length, end, center, metric)
    behind = _cone_reach_area(_wedge_clip(sq, center + 180, 180 - half),
                              length, end, center, metric)
    return max(whole - behind, 0.0)


def _cover_value(frac: float, unit: str) -> float:
    """A share as the call's unit: a percent to 2 decimals, a fraction to
    4 (#647: 2 decimals of a percent)."""
    frac = min(max(frac, 0.0), 1.0) if frac <= 1.0 + 1e-9 else frac
    if unit == "fraction":
        v = round(frac, 4)
    else:
        v = round(frac * 100.0, 2)
    return int(v) if float(v).is_integer() else v


def _cover_opts(fname: str, cover: Any, min_cover: Any,
                default_unit: str) -> Tuple[Optional[str], Any]:
    """(the unit shares are given in, or None for a plain list; the
    min_cover threshold as a fraction, 'any', or None)."""
    unit: Optional[str]
    if cover is _RAW_COVER:
        unit = "raw"
    elif cover is None or cover is False:
        unit = None
    elif cover is True:
        unit = default_unit
    elif cover in COVER_UNITS:
        unit = cover
    else:
        raise FormulaError(f"{fname}(...): cover= takes True, 'percent' or "
                           f"'fraction', got {cover!r}.")
    thr: Any = None
    if min_cover is not None:
        if min_cover == "any":
            thr = "any"
        elif isinstance(min_cover, bool) or not isinstance(
                min_cover, (int, float)) or not math.isfinite(min_cover) \
                or min_cover < 0:
            raise FormulaError(f"{fname}(...): min_cover= takes a number "
                               f"(in the call's unit) or 'any', got "
                               f"{min_cover!r}.")
        else:
            u = unit or default_unit
            thr = float(min_cover) / (100.0 if u == "percent" else 1.0)
    return unit, thr


def _cover_keep(frac: float, thr: Any) -> bool:
    if thr == "any":
        return frac > 1e-9
    # Compared as the share is shown (4 decimals of a fraction, 2 of a
    # percent): a cell listed with share 1 passes min_cover=1 (a sliver
    # cut off its corner left it out).
    return round(frac, 4) + 1e-9 >= thr


def _cover_result(order: List[Tuple[int, int]],
                  shares: Dict[Tuple[int, int], float], unit: Optional[str],
                  thr: Any, plain: List[Tuple[int, int]]) -> list:
    """The cells as the call asked: [cell, share] pairs (cover=), the cells
    whose share passes min_cover, else the plain list."""
    if unit is None and thr is None:
        return plain
    out: list = []
    for c in order:
        f = shares.get(c, 0.0)
        if f <= 1e-9:
            continue
        if thr is not None and not _cover_keep(f, thr):
            continue
        if unit == "raw":
            out.append([c, f])
        else:
            out.append([c, _cover_value(f, unit)] if unit else c)
    return out


def _cells_in_burst(x: Any, y: Any, r: Any,
                    mode: Any = "square_radius_distance",
                    cover: Any = None, min_cover: Any = None,
                    los: Any = None, caster: Any = None, *,
                    limit: int = _DEFAULT_CELL_LIMIT,
                    bounds: Optional[Tuple[int, int]] = None,
                    cover_default: str = "percent") -> list:
    """cells_in_burst(x, y, r, mode=None): every cell within distance r of
    (x, y) under the given distance metric (the default_distance_metric
    rule when not named), INCLUDING the center. Shape depends on mode:
    square_radius -> filled square, manhattan -> diamond, euclidean ->
    disc, alternating -> the 5-10-5 octagon. x / y may end in .5 (#641):
    the burst then starts from a grid corner or edge, each cell counted
    as the squares from that line (a PF2e 10-ft burst from a corner,
    cells_in_burst(3.5, 3.5, 2, 'alternating'), is 12 squares). Returns a
    list of (cx, cy) tuples sorted in (x, y) order.

    cover= (#647: True for the area_cover_unit rule, 'percent' or
    'fraction') gives [cell, share] pairs instead, the share of each
    square a euclidean disc covers (the metric is ignored): radius r + 0.5
    from a cell's centre (the burst counted from its edge), r from a grid
    line. min_cover= (in that unit, or 'any') keeps the cells covered at
    least that much, with or without cover=.

    los= (#107: true / 'sight', 'move', 'tag:<filter>',
    'when:<expression>' or a line_kinds name) keeps the cells a line from
    the centre reaches before something of that kind stops it (the cell
    that stops it is kept); caster= names the unit whose sight, walk or
    `self` the kind reads, and whose body the lines start from."""
    ox = _half_coord(x, "cells_in_burst", "x")
    oy = _half_coord(y, "cells_in_burst", "y")
    if isinstance(r, bool) or not isinstance(r, (int, float)):
        raise FormulaError(
            f"cells_in_burst(...): r must be a number, got "
            f"{type(r).__name__}."
        )
    if r < 0:
        raise FormulaError(f"cells_in_burst(...): r must be >= 0, got {r}.")
    if not isinstance(mode, str) or mode not in _DISTANCE_MODES:
        allowed = ", ".join(sorted(set(_DISTANCE_MODES)))
        raise FormulaError(f"cells_in_burst(...): unknown mode {mode!r}. "
                           f"Allowed: {allowed}.")
    unit, thr = _cover_opts("cells_in_burst", cover, min_cover,
                            cover_default)
    hx = isinstance(ox, float)
    hy = isinstance(oy, float)
    if unit is not None or thr is not None:
        rad = float(r) if (hx or hy) else float(r) + 0.5
        ri = int(math.ceil(rad)) + 1
        xs, ys = _clip_range(int(math.floor(ox)) - ri,
                             int(math.ceil(ox)) + ri,
                             int(math.floor(oy)) - ri,
                             int(math.ceil(oy)) + ri, bounds)
        _cell_budget(len(xs) * len(ys), "cells_in_burst", limit)
        order = [(cx, cy) for cx in xs for cy in ys]
        shares = {c: _poly_disc_area(_cell_poly(c[0] - ox, c[1] - oy), rad)
                  for c in order}
        order = [c for c in _drop_voids(order, bounds)]
        return _cover_result(order, shares, unit, thr, [])
    ri = int(math.floor(r)) + 1
    xs, ys = _clip_range(int(math.floor(ox)) - ri, int(math.ceil(ox)) + ri,
                         int(math.floor(oy)) - ri, int(math.ceil(oy)) + ri,
                         bounds)
    _cell_budget(len(xs) * len(ys), "cells_in_burst", limit)
    from logic import metric_gap
    out = []
    for cx in xs:
        for cy in ys:
            # From a grid line a cell counts the squares to it: its
            # centre's offset plus the half square to the line.
            dx = abs(cx - ox) + (0.5 if hx else 0)
            dy = abs(cy - oy) + (0.5 if hy else 0)
            if metric_gap(dx, dy, mode) <= r:
                out.append((cx, cy))
    return _drop_voids(out, bounds)


def _strip_cells(ax: int, ay: int, bx: int, by: int, width: float,
                 unit: Optional[str], thr: Any, limit: int,
                 bounds: Any) -> list:
    """#647: a line `width` cells wide from the start cell's edge to the
    far edge of the end cell (a rotated rectangle), its cells ordered along
    the line, then across it. With cover= / min_cover= the exact share of
    each square; without, the cells whose centre it holds."""
    dx, dy = bx - ax, by - ay
    ln = math.hypot(dx, dy)
    ux, uy = (dx / ln, dy / ln) if ln > 0 else (1.0, 0.0)
    nx, ny = -uy, ux
    hw = width / 2.0
    # the strip, relative to the start cell's centre
    lo_t, hi_t = -0.5, ln + 0.5
    span = int(math.ceil(ln + 0.5 + hw)) + 1
    xs, ys = _clip_range(min(ax, bx) - span, max(ax, bx) + span,
                         min(ay, by) - span, max(ay, by) + span, bounds)
    # Each column's rows the strip can touch (a cell's half diagonal past
    # its edges): a long thin diagonal costs its cells, never its box.
    cols: List[Tuple[int, int, int]] = []
    for cx in xs:
        lo_y, hi_y = float(ys.start), float(ys.stop - 1)
        for c0, cy_, lo_v, hi_v in (
                ((cx - ax) * ux, uy, lo_t - 1.0, hi_t + 1.0),
                ((cx - ax) * nx, ny, -hw - 1.0, hw + 1.0)):
            if abs(cy_) < 1e-12:
                if not lo_v <= c0 <= hi_v:
                    lo_y, hi_y = 1.0, 0.0
                continue
            v1, v2 = (lo_v - c0) / cy_ + ay, (hi_v - c0) / cy_ + ay
            lo_y, hi_y = max(lo_y, min(v1, v2)), min(hi_y, max(v1, v2))
        if lo_y <= hi_y:
            cols.append((cx, math.ceil(lo_y), math.floor(hi_y)))
    _cell_budget(sum(y1 - y0 + 1 for _c, y0, y1 in cols), "cells_in_line",
                 limit)
    keyed = []
    shares: Dict[Tuple[int, int], float] = {}
    covering = unit is not None or thr is not None
    for cx, y0, y1 in cols:
        for cy in range(y0, y1 + 1):
            px, py = cx - ax, cy - ay
            t = px * ux + py * uy
            off = px * nx + py * ny
            if covering:
                poly = _cell_poly(px, py)
                for a_, b_, c_ in ((ux, uy, hi_t), (-ux, -uy, -lo_t),
                                   (nx, ny, hw), (-nx, -ny, hw)):
                    poly = _poly_clip(poly, a_, b_, c_)
                f = _poly_area(poly)
                if f <= 1e-9:
                    continue
                shares[(cx, cy)] = f
            elif not (lo_t - 1e-9 <= t <= hi_t + 1e-9
                      and abs(off) <= hw + 1e-9):
                continue
            keyed.append((round(t, 9), round(off, 9), cx, cy))
    keyed.sort()
    order = _drop_voids([(k[2], k[3]) for k in keyed], bounds)
    if covering:
        return _cover_result(order, shares, unit, thr, [])
    return order


def _cells_in_line(x1: Any, y1: Any, x2: Any, y2: Any,
                   width: Any = None, cover: Any = None,
                   min_cover: Any = None, los: Any = None,
                   caster: Any = None, *,
                   limit: int = _DEFAULT_CELL_LIMIT,
                   bounds: Optional[Tuple[int, int]] = None,
                   cover_default: str = "percent") -> list:
    """cells_in_line(x1, y1, x2, y2): the cells the straight line from the
    centre of (x1,y1) to the centre of (x2,y2) crosses, both ends included,
    ordered from start to end — the line has_los, entities_on_los,
    entities_in_line_ignorelos and !tile line walk (a diagonal step where
    it passes exactly through a corner). With `bounds` (width, height;
    formulas always pass the map's) only the cells on the map are listed,
    and only those are computed.

    width= (#647) makes it a strip that many cells wide, from the start
    cell's edge to the end cell's far edge: the cells whose centre it
    holds, ordered along the line. cover= (True for the area_cover_unit
    rule, 'percent', 'fraction') gives [cell, share] pairs, each square's
    exact share of the strip (width 1 when not given); min_cover= (that
    unit, or 'any') keeps the cells covered at least that much.

    los= (#107, the kinds cells_in_burst takes) stops the line at the
    first cell of that kind, which is kept; a strip (width= / cover=)
    keeps each cell its own line from the start cell reaches. caster=
    names the unit the kind reads for."""
    from logic import line_cells
    ax = _coord_int(x1, "cells_in_line", "x1")
    ay = _coord_int(y1, "cells_in_line", "y1")
    bx = _coord_int(x2, "cells_in_line", "x2")
    by = _coord_int(y2, "cells_in_line", "y2")
    unit, thr = _cover_opts("cells_in_line", cover, min_cover,
                            cover_default)
    if width is not None or unit is not None or thr is not None:
        w = 1.0 if width is None else width
        if isinstance(w, bool) or not isinstance(w, (int, float)) \
                or not math.isfinite(w) or w <= 0:
            raise FormulaError(f"cells_in_line(...): width= is a number of "
                               f"cells above 0, got {width!r}.")
        return _strip_cells(ax, ay, bx, by, float(w), unit, thr, limit,
                            bounds)
    if bounds is None:
        _cell_budget(abs(bx - ax) + abs(by - ay) + 1, "cells_in_line", limit)
        return line_cells(ax, ay, bx, by)
    out = line_cells(ax, ay, bx, by, bounds)
    _cell_budget(len(out), "cells_in_line", limit)
    return out


# Compass angle (0=up, clockwise) of each named direction, for cone
# orientation. Matches angle()/direction_to conventions.
_DIRECTION_ANGLES: Dict[str, float] = {
    "up": 0.0, "up_right": 45.0, "right": 90.0, "down_right": 135.0,
    "down": 180.0, "down_left": 225.0, "left": 270.0, "up_left": 315.0,
}


CONE_ENDS = ("round", "flat")
CONE_ORIGINS = ("cell", "edge")


def cone_edge_origin(rect: Tuple[int, int, int, int],
                     center: float) -> Tuple[float, float]:
    """#639: where a cone's centreline, drawn from the centre of the body
    rectangle `rect` (anchor x, anchor y, width, height) along compass
    bearing `center`, leaves the body: the cone's origin under
    origin='edge'. Snapped to half cells (user call: halves only, so a
    cell's edge midpoint or corner), in cell-centre coordinates."""
    ax, ay, w, h = rect
    cx = ax + (w - 1) / 2.0
    cy = ay + (h - 1) / 2.0
    rad = math.radians(center)
    ux, uy = math.sin(rad), -math.cos(rad)
    ts = []
    if abs(ux) > 1e-12:
        ts.append((w / 2.0) / abs(ux))
    if abs(uy) > 1e-12:
        ts.append((h / 2.0) / abs(uy))
    t = min(ts) if ts else 0.0
    return (round((cx + t * ux) * 2) / 2.0, round((cy + t * uy) * 2) / 2.0)


def _cells_in_cone(x: Any, y: Any, direction: Any, length: Any,
                   half_angle: Any = None, include_origin: Any = False,
                   end: Any = None, origin: Any = None, metric: Any = None,
                   cover: Any = None, min_cover: Any = None,
                   *, limit: int = _DEFAULT_CELL_LIMIT,
                   bounds: Optional[Tuple[int, int]] = None,
                   body: Optional[set] = None,
                   body_rect: Optional[Tuple[int, int, int, int]] = None,
                   caster: Any = None,
                   cover_default: str = "percent") -> list:
    """cells_in_cone(x, y, direction, length, half_angle=None,
    include_origin=False, end=None, origin=None, metric=None, caster=None):
    the cells inside a cone emanating from (x, y). The unit standing on
    (x, y) (or the unit caster= names) is the cone's source: every cell
    of its body (parts included) is left out, so a multi-tile caster's
    cone never lists the caster. include_origin=True lists the origin
    cell and the source's cells too (a breath that also burns the tile it
    is breathed from).

    direction   a named direction ("up", "up_right", ...) OR a compass
                angle in degrees (0=up, clockwise) giving the cone's
                centerline.
    length      the cone's reach in cells.
    half_angle  half the cone's angular width in degrees (default the
                cone_half_angle rule, 45: a 90°-wide cone). A cell is in
                the cone if its angular offset from the centerline is
                <= half_angle.
    end         'round' (a cell within `length` of the origin, by
                `metric`) or 'flat' (a cell at most `length` along the
                centerline: a triangle, 5e's cone); default the cone_end
                rule.
    origin      'cell' (the centre of (x, y)) or 'edge' (where the
                centerline from the source body's centre leaves the body,
                snapped to half cells; a free cell is its own body);
                default the cone_origin rule.
    metric      round ends: euclidean (default), square_radius,
                manhattan.
    caster      a unit whose body is the cone's source (left out, and the
                body an edge origin is measured on) in place of the unit
                standing on (x, y).
    cover       (#647) True (the area_cover_unit rule), 'percent' or
                'fraction': [cell, share] pairs, the share of each square
                the cone covers, clipped exactly. Its reach is `length`
                from an edge origin and length + 0.5 from a cell's centre
                (counted from the cell's edge); a round end is a disc
                (euclidean), a square (square_radius) or a diamond
                (manhattan); alternating is refused.
    min_cover   keep the cells covered at least this much (the call's
                unit, or 'any'), with or without cover=.
    los         (#107) keep the cells a line of that kind reaches from the
                cone's source body (the caster's cells, else the origin
                cell): true / 'sight', 'move', 'tag:<filter>',
                'when:<expression>' or a line_kinds name.

    Returns a list of [cx, cy] cells sorted in (x, y) order."""
    cx0 = _coord_int(x, "cells_in_cone", "x")
    cy0 = _coord_int(y, "cells_in_cone", "y")
    if isinstance(direction, str):
        if direction not in _DIRECTION_ANGLES:
            allowed = ", ".join(sorted(_DIRECTION_ANGLES))
            raise FormulaError(
                f"cells_in_cone(...): direction '{direction}' must be a "
                f"named direction ({allowed}) or a number."
            )
        center = _DIRECTION_ANGLES[direction]
    elif isinstance(direction, (int, float)) and not isinstance(direction, bool):
        center = float(direction) % 360.0
    else:
        raise FormulaError(
            f"cells_in_cone(...): direction must be a named direction or "
            f"a number, got {type(direction).__name__}."
        )
    if isinstance(length, bool) or not isinstance(length, (int, float)) \
            or not math.isfinite(length):
        raise FormulaError(
            f"cells_in_cone(...): length must be a finite number, got "
            f"{length!r}." if isinstance(length, float) else
            f"cells_in_cone(...): length must be a number, got "
            f"{type(length).__name__}."
        )
    if half_angle is None:
        half_angle = 45
    if isinstance(half_angle, bool) or not isinstance(half_angle, (int, float)) \
            or not math.isfinite(half_angle):
        raise FormulaError(
            f"cells_in_cone(...): half_angle must be a number, got "
            f"{type(half_angle).__name__}."
        )
    if half_angle < 0:
        # The plain and cover forms read a negative angle differently
        # (nothing, and a mirrored wedge).
        raise FormulaError(f"cells_in_cone(...): half_angle can't be "
                           f"negative, got {half_angle}.")
    end = "round" if end is None else end
    if end not in CONE_ENDS:
        raise FormulaError(f"cells_in_cone(...): end= takes "
                           f"{' or '.join(CONE_ENDS)}, got {end!r}.")
    origin = "cell" if origin is None else origin
    if origin not in CONE_ORIGINS:
        raise FormulaError(f"cells_in_cone(...): origin= takes "
                           f"{' or '.join(CONE_ORIGINS)}, got {origin!r}.")
    metric = "euclidean" if metric is None else metric
    if not isinstance(metric, str) or metric not in _DISTANCE_MODES:
        allowed = ", ".join(sorted(set(_DISTANCE_MODES)))
        raise FormulaError(f"cells_in_cone(...): metric= takes one of "
                           f"{allowed}, got {metric!r}.")
    if not isinstance(include_origin, bool):
        raise FormulaError(
            "cells_in_cone(...): include_origin must be True or False.")
    unit, thr = _cover_opts("cells_in_cone", cover, min_cover,
                            cover_default)
    if (unit is not None or thr is not None) and metric in (
            "alternating", "alternating_distance", "5-10-5"):
        raise FormulaError("cells_in_cone(...): cover= and min_cover= clip "
                           "a round end by euclidean, square_radius or "
                           "manhattan; alternating has no exact shape.")
    if origin == "edge":
        ox, oy = cone_edge_origin(body_rect or (cx0, cy0, 1, 1), center)
    else:
        ox, oy = float(cx0), float(cy0)
    rad = math.radians(center)
    ux, uy = math.sin(rad), -math.cos(rad)
    reach = int(math.floor(length)) + 1
    if end == "flat" and 0 < half_angle < 89:
        # a flat end's corners lie length / cos(half_angle) out
        reach = int(math.ceil(length / math.cos(math.radians(half_angle)))) + 1
    covering = unit is not None or thr is not None
    span_len = float(length)
    if covering:
        span_len = float(length) + (0.5 if origin != "edge" else 0.0)
        reach = max(reach, int(math.ceil(span_len / (
            math.cos(math.radians(half_angle)) if end == "flat"
            and 0 < half_angle < 89 else 1.0))) + 1)
    if end == "flat" and half_angle >= 89 and bounds is not None:
        # L143: from 89 degrees on a flat cone has no side bound worth a
        # box (its sides reach past any map), so it reaches the map's
        # edge, in the plain and the cover form alike (it took its width
        # from the search box, and the two forms' boxes differed).
        reach = max(reach, int(bounds[0]) + int(bounds[1])
                    + int(abs(ox)) + int(abs(oy)) + 2)
    xs, ys = _clip_range(int(math.floor(ox)) - reach,
                         int(math.ceil(ox)) + reach,
                         int(math.floor(oy)) - reach,
                         int(math.ceil(oy)) + reach, bounds)
    _cell_budget(len(xs) * len(ys), "cells_in_cone", limit)
    eps = 1e-9
    if covering:
        src = set(body or ()) | {(cx0, cy0)}
        order = [(cx, cy) for cx in xs for cy in ys]
        shares = {c: _cone_cell_share(c[0] - ox, c[1] - oy, center,
                                      float(half_angle), span_len, end,
                                      metric) for c in order}
        if include_origin:
            for c in src:
                shares[c] = 1.0
        else:
            order = [c for c in order if c not in src]
            for c in src:
                shares.pop(c, None)
        order = _drop_voids(order, bounds)
        return _cover_result(order, shares, unit, thr, [])
    out = []
    for cx in xs:
        for cy in ys:
            dx, dy = cx - ox, cy - oy
            if abs(dx) < eps and abs(dy) < eps:
                continue  # the origin cell itself
            if end == "flat":
                if dx * ux + dy * uy > length + eps:
                    continue
            else:
                if metric.startswith("square_radius"):
                    d = max(abs(dx), abs(dy))
                elif metric in ("alternating", "alternating_distance",
                                "5-10-5"):
                    d = max(abs(dx), abs(dy)) + math.floor(
                        min(abs(dx), abs(dy))) // 2
                elif metric.startswith("manhattan"):
                    d = abs(dx) + abs(dy)
                else:
                    d = math.hypot(dx, dy)
                if d > length + eps:
                    continue
            # Unrounded (L113: a bearing rounded to a whole degree made a
            # 26.565 deg cone a 3-cell line); a cell on the edge counts.
            a = math.degrees(math.atan2(dx, -dy)) % 360.0
            diff = abs(a - center) % 360.0
            if diff > 180.0:
                diff = 360.0 - diff
            if diff <= half_angle + eps:
                out.append((cx, cy))
    src = set(body or ()) | {(cx0, cy0)}
    if include_origin:
        if bounds is not None:
            w, h = bounds[0], bounds[1]
            src = {(a, b) for a, b in src if 1 <= a <= w and 1 <= b <= h}
        out = sorted(set(out) | src)
    else:
        out = [c for c in out if c not in src]
    return _drop_voids(out, bounds)


def _cells_in_rect(x1: Any, y1: Any, x2: Any, y2: Any,
                   cover: Any = None, min_cover: Any = None, *,
                   limit: int = _DEFAULT_CELL_LIMIT,
                   bounds: Optional[Tuple[int, int]] = None,
                   cover_default: str = "percent") -> list:
    """cells_in_rect(x1, y1, x2, y2): every cell in the axis-aligned
    rectangle whose opposite corners are (x1,y1) and (x2,y2), inclusive.
    Corner order doesn't matter (the bounds are normalized), so
    cells_in_rect(4,4,2,2) == cells_in_rect(2,2,4,4). Returns a list of
    (cx, cy) tuples sorted in (x, y) order — the rectangular twin of
    cells_in_burst's filled-area shape. cover= (#647) gives [cell, share]
    pairs: a rectangle of whole cells covers each fully."""
    unit, thr = _cover_opts("cells_in_rect", cover, min_cover,
                            cover_default)
    ax = _coord_int(x1, "cells_in_rect", "x1")
    ay = _coord_int(y1, "cells_in_rect", "y1")
    bx = _coord_int(x2, "cells_in_rect", "x2")
    by = _coord_int(y2, "cells_in_rect", "y2")
    lo_x, hi_x = (ax, bx) if ax <= bx else (bx, ax)
    lo_y, hi_y = (ay, by) if ay <= by else (by, ay)
    xs, ys = _clip_range(lo_x, hi_x, lo_y, hi_y, bounds)
    _cell_budget(len(xs) * len(ys), "cells_in_rect", limit)
    out = []
    for cx in xs:
        for cy in ys:
            out.append((cx, cy))
    out = _drop_voids(out, bounds)
    if unit is not None or thr is not None:
        return _cover_result(out, {c: 1.0 for c in out}, unit, thr, out)
    return out


# ---- directional / facing-relative geometry -------------------------------
# Sides are named in the ENTITY's own frame (0deg = the way it faces =
# front; 90 = its right; 180 = back; 270 = its left). NOTE the lateral
# names are left_side / right_side, NOT left / right — bare left/right mean
# absolute map directions everywhere else in the engine, and these are
# facing-RELATIVE, so the distinct names avoid that collision.
_SIDE_CARDINALS: Tuple[Tuple[float, str], ...] = (
    (0.0, "front"), (90.0, "right_side"), (180.0, "back"), (270.0, "left_side"),
)
_SIDE_CORNERS: Tuple[Tuple[float, str], ...] = (
    (45.0, "front_right_side"), (135.0, "back_right_side"),
    (225.0, "back_left_side"), (315.0, "front_left_side"),
)


def _facing_degrees(facing: Any, fname: str) -> float:
    """Resolve a facing argument — a named direction ('up'/'down'/... or a
    diagonal) or a compass-degree number — to degrees (0=up, clockwise)."""
    if isinstance(facing, str):
        key = facing.strip().lower()
        if key not in _DIRECTION_ANGLES:
            allowed = ", ".join(sorted(_DIRECTION_ANGLES))
            raise FormulaError(
                f"{fname}(...): facing '{facing}' must be a named direction "
                f"({allowed}) or a number.")
        return _DIRECTION_ANGLES[key]
    if isinstance(facing, (int, float)) and not isinstance(facing, bool):
        return float(facing) % 360.0
    raise FormulaError(
        f"{fname}(...): facing must be a named direction or a number, got "
        f"{type(facing).__name__}.")


def _relative_angle(facing: Any, abs_angle: Any, signed: Any = False) -> float:
    """relative_angle(facing, abs_angle, signed=False): the absolute compass
    bearing abs_angle re-expressed in the frame of an entity facing
    `facing` — i.e. (abs_angle - facing) normalized. 0 = straight ahead
    (front), 90 = the entity's right, 180 = behind, 270 = its left.
    signed=False -> [0,360); True -> (-180,180]. `facing` is a named
    direction or compass degrees; `abs_angle` is compass degrees (get one
    from angle(...))."""
    fdeg = _facing_degrees(facing, "relative_angle")
    if isinstance(abs_angle, bool) or not isinstance(abs_angle, (int, float)):
        raise FormulaError(
            f"relative_angle(...): abs_angle must be a number, got "
            f"{type(abs_angle).__name__}.")
    if not isinstance(signed, bool):
        raise FormulaError(
            f"relative_angle(..., signed): must be bool, got "
            f"{type(signed).__name__}.")
    rel = (float(abs_angle) - fdeg) % 360.0
    if signed and rel > 180.0:
        rel -= 360.0
    return rel


def _ang_diff(a: float, b: float) -> float:
    """Smallest absolute angular gap between two compass bearings (deg)."""
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)


def _coerce_corner_arc(arc: Any) -> float:
    """Validate + clamp a corner_arc (degrees) to [0, 90]. Clamps rather
    than raising on out-of-range so a stray rule value can't crash a
    combat formula; a non-number is still a hard error."""
    if isinstance(arc, bool) or not isinstance(arc, (int, float)):
        raise FormulaError(
            f"corner_arc must be a number, got {type(arc).__name__}.")
    return max(0.0, min(float(arc), 90.0))


def _relative_side_name(rel: float, sides: int, corner_arc: float) -> str:
    """Bucket a facing-relative bearing `rel` (deg, 0=front) into a side
    name. sides=4: four 90deg faces. sides=8: cardinal faces span
    (90 - corner_arc) and each diagonal corner spans corner_arc, centered
    on the 45deg lines — so corner_arc=0 collapses to 4-way and
    corner_arc=45 gives equal octants."""
    rel %= 360.0
    if sides == 4:
        # Each cardinal face owns a full 90deg quadrant; ties at the 45deg
        # boundary fall to the cardinal checked first (front, then cw).
        for c, name in _SIDE_CARDINALS:
            if _ang_diff(rel, c) <= 45.0 + 1e-9:
                return name
        return "front"  # unreachable; quadrants tile the circle
    face_half = (90.0 - corner_arc) / 2.0
    for c, name in _SIDE_CARDINALS:
        if _ang_diff(rel, c) <= face_half + 1e-9:
            return name
    # Not within any cardinal face -> it's a corner; pick the nearest.
    return min(_SIDE_CORNERS, key=lambda kc: _ang_diff(rel, kc[0]))[1]


# ---- coordinate extractors ------------------------------------------------
# A coordinate is the 2-element (x, y) pair that cells_in_* / first_opaque /
# etc. produce (or an action-mode Coord with .x/.y). The sandbox bans
# subscript and attribute-on-call-result, so these are the read convention
# for a returned coord: coord_x(first_opaque(...)), coord_y(c).
def _coord_x(c: Any) -> Any:
    """coord_x(c): the x component of a coordinate (an (x, y) pair, an
    [x, y, map] triple or a Coord). Raises on None / a non-coordinate (check
    `c == None` first when a function may return 'no coordinate')."""
    if isinstance(c, (list, tuple)):
        if len(c) in (2, 3):
            return c[0]
    elif hasattr(c, "x"):
        return c.x
    raise FormulaError(
        f"coord_x(...): expected an (x, y) coordinate, got "
        f"{'None' if c is None else type(c).__name__}.")


def _coord_y(c: Any) -> Any:
    """coord_y(c): the y component of a coordinate (an (x, y) pair, an
    [x, y, map] triple or a Coord). Raises on None / a non-coordinate."""
    if isinstance(c, (list, tuple)):
        if len(c) in (2, 3):
            return c[1]
    elif hasattr(c, "y"):
        return c.y
    raise FormulaError(
        f"coord_y(...): expected an (x, y) coordinate, got "
        f"{'None' if c is None else type(c).__name__}.")


def _coord_map(c: Any) -> Any:
    """coord_map(c): the map a coordinate names — the third element of an
    [x, y, map] triple, a location target's map — or None for a plain
    [x, y] (a cell on the formula's own map)."""
    if isinstance(c, (list, tuple)):
        if len(c) == 3:
            return c[2]
        if len(c) == 2:
            return None
    elif hasattr(c, "x") and hasattr(c, "y"):
        return getattr(c, "map", None)
    raise FormulaError(
        f"coord_map(...): expected an (x, y) coordinate, got "
        f"{'None' if c is None else type(c).__name__}.")


# ---- counted loops + list helpers ----------------------------------------
# The for-loop only iterates a call to a _LOOPABLE_FUNCS name, and the
# sandbox has no comprehensions, so `range` (count N times) and `each` (walk
# a list held in a local or a var) are the two loop sources formulas lacked.
# Both return plain lists, capped at formula_size_limit (the namespace binds
# the match's value); total iterations stay bounded by formula_loop_limit.
def _int_arg(v: Any, fname: str, argname: str) -> int:
    ok = isinstance(v, (int, float)) and not isinstance(v, bool)
    if ok and isinstance(v, float):
        ok = math.isfinite(v) and v == int(v)
    if not ok:
        raise FormulaError(
            f"{fname}(...): {argname} must be a whole number, got {v!r}.")
    return int(v)


def _range(*args: Any, limit: int = _DEFAULT_SIZE_LIMIT) -> list:
    """range(stop) / range(start, stop) / range(start, stop, step): the
    whole numbers from start (default 0) up to but NOT including stop,
    counting by step (default 1; negative counts down) — Python's range, as
    a list. `for i in range(3):` runs the body with i = 0, 1, 2."""
    if not 1 <= len(args) <= 3:
        raise FormulaError(
            f"range(...) takes 1 to 3 arguments (stop / start, stop / "
            f"start, stop, step), got {len(args)}.")
    names = (("stop",) if len(args) == 1 else
             ("start", "stop") if len(args) == 2 else ("start", "stop", "step"))
    nums = [_int_arg(a, "range", n) for a, n in zip(args, names)]
    if len(nums) == 1:
        nums = [0, nums[0]]
    if len(nums) == 3 and nums[2] == 0:
        raise FormulaError("range(...): step can't be 0.")
    r = range(*nums)
    try:
        n = len(r)
    except OverflowError:     # more numbers than a machine word can count
        n = limit + 1
    if n > limit:
        raise FormulaError(
            f"range(...): would build more than {limit} numbers (the "
            f"formula_size_limit).")
    return list(r)


def _each(v: Any, *, limit: int = _DEFAULT_SIZE_LIMIT) -> list:
    """each(value): the items of a list, or the KEYS of a dict (insertion
    order) — the loop source for a list held in a local or a var:
    `for item in each(entity[self].queue):`. A number or string is an
    error (use range(n) to count, len() for a string's length)."""
    if isinstance(v, dict):
        out = [k for k, _ in _data_items(v)]
    elif isinstance(v, (list, tuple)):
        out = list(v)
    else:
        raise FormulaError(
            f"each(value): expected a list or a dict, got "
            f"{'None' if v is None else type(v).__name__}.")
    if len(out) > limit:
        raise FormulaError(
            f"each(...): {len(out)} items, over the formula_size_limit of "
            f"{limit}.")
    return out


def _list_arg(v: Any, fname: str) -> list:
    if isinstance(v, (list, tuple)):
        return list(v)
    if type(v).__name__ == "Coord":
        return v.store_value()          # an action's cell target
    hint = (" (for a dict var's values use var_sum / var_keys)"
            if isinstance(v, dict) else "")
    raise FormulaError(
        f"{fname}(list): expected a list, got "
        f"{'None' if v is None else type(v).__name__}{hint}.")


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _sum(v: Any) -> Any:
    """sum(list): the total of a list of numbers (0 for an empty list)."""
    items = _list_arg(v, "sum")
    bad = [x for x in items if not _is_num(x)]
    if bad:
        raise FormulaError(
            f"sum(list): every item must be a number, got {bad[0]!r}.")
    return _int_ok(sum(items), "sum")


def _sorted(v: Any, desc: Any = False) -> list:
    """sorted(list, desc=False): a sorted copy of a list — ascending, or
    descending with desc=True. The items must all be numbers or all be
    strings."""
    items = _list_arg(v, "sorted")
    if items and not (all(_is_num(x) for x in items)
                      or all(isinstance(x, str) for x in items)):
        raise FormulaError(
            "sorted(list): the items must all be numbers or all be strings.")
    return sorted(items, reverse=bool(desc))


def _extreme(fname: str, pick: Any, args: tuple) -> Any:
    items = (list(args[0]) if len(args) == 1
             and isinstance(args[0], (list, tuple)) else list(args))
    if not items:
        raise FormulaError(f"{fname}(...): there are no values to compare.")
    if not (all(_is_num(x) for x in items)
            or all(isinstance(x, str) for x in items)):
        raise FormulaError(
            f"{fname}(...): the values must all be numbers or all be text.")
    return pick(items)


def _max(*args: Any) -> Any:
    """max(a, b, ...) or max(list): the largest value."""
    return _extreme("max", max, args)


def _min(*args: Any) -> Any:
    """min(a, b, ...) or min(list): the smallest value."""
    return _extreme("min", min, args)


def _any(v: Any) -> bool:
    """any(list): True if at least one item is truthy (False when empty)."""
    return any(_list_arg(v, "any"))


def _all(v: Any) -> bool:
    """all(list): True if every item is truthy (True when empty)."""
    return all(_list_arg(v, "all"))


def _count(v: Any, value: Any) -> int:
    """count(list, value): how many items equal `value`."""
    items = _list_arg(v, "count")
    if isinstance(value, (list, dict)) and _size_of(
            items, _DEFAULT_SIZE_LIMIT) > _DEFAULT_SIZE_LIMIT:
        raise FormulaError(f"count(list, value): the list is too big to "
                           f"compare its items (over {_DEFAULT_SIZE_LIMIT} "
                           f"values).")
    return sum(1 for x in items if x == value)


# ---- container reads -----------------------------------------------------
# Subscripts are banned, so a list or dict held in a local (or read with
# var_get) could be looped over but no single element read out of it. These
# fill that gap. All pure; none can grow data beyond its input.
_GET_MISSING = object()


def _get_step(cur: Any, seg: Any, where: str) -> Tuple[bool, Any]:
    """One step of get(): (found, value). A dict is read by key (keys are
    text, so 3 reads key '3'); a list by a whole-number index, negative
    counting from the end."""
    if isinstance(cur, dict):
        k = seg if isinstance(seg, str) else str(seg)
        return (True, cur[k]) if k in cur else (False, None)
    if isinstance(cur, (list, tuple)):
        if isinstance(seg, str):
            try:
                seg = int(seg)
            except ValueError:
                raise FormulaError(
                    f"get(...): '{where}' is a list, so the next part must be "
                    f"a whole-number index, got '{seg}'.")
        if not -len(cur) <= seg < len(cur):
            return False, None
        return True, cur[seg]
    raise FormulaError(
        f"get(...): '{where}' is "
        f"{'None' if cur is None else type(cur).__name__}, not a list or dict.")


def _get(container: Any, key: Any, default: Any = _GET_MISSING) -> Any:
    """get(container, key[, default]): one element of a list or dict held in
    a local or read with var_get. `key` is a dict key, a list index (-1 =
    the last item), or a dotted path through nested data ('stats.hp',
    'queue.0'). A missing key or an index past the end returns `default`,
    or is an error when no default is given (like var_get)."""
    if isinstance(key, bool) or not isinstance(key, (str, int)):
        raise FormulaError(
            f"get(container, key): key must be text or a whole number, got "
            f"{'None' if key is None else type(key).__name__}.")
    if type(container).__name__ == "Coord":
        container = container.store_value()
    if not isinstance(container, (dict, list, tuple)):
        from action import ArgsProxy      # an action's `args` reads too
        if isinstance(container, ArgsProxy):
            container = dict(object.__getattribute__(container, "_data"))
        elif callable(getattr(type(container), "proxy_get", None)):
            # this_action / this_passive / this_passive_unit (#22, #10):
            # their own data, read live.
            got = container.proxy_get(key, _GET_MISSING)
            if got is _GET_MISSING:
                if default is not _GET_MISSING:
                    return default
                raise FormulaError(f"get(...): '{key}' not found.")
            return got
    if not isinstance(container, (dict, list, tuple)):
        raise FormulaError(
            f"get(container, key): container must be a list or dict, got "
            f"{'None' if container is None else type(container).__name__}.")
    segs: List[Any] = [key] if isinstance(key, int) else key.split(".")
    if any(s == "" for s in segs):
        raise FormulaError(
            f"get(container, key): '{key}' has an empty part.")
    cur, walked = container, "the container"
    for seg in segs:
        found, cur = _get_step(cur, seg, walked)
        if not found:
            if default is not _GET_MISSING:
                return default
            raise FormulaError(f"get(...): '{key}' not found ('{seg}' is "
                               f"missing).")
        walked = str(seg) if walked == "the container" else f"{walked}.{seg}"
    return cur


def _dict_arg(v: Any, fname: str) -> dict:
    if isinstance(v, dict):
        return v
    raise FormulaError(
        f"{fname}(dict): expected a dict, got "
        f"{'None' if v is None else type(v).__name__}.")


def _keys(v: Any) -> list:
    """keys(dict): a dict's keys, in insertion order (each() over a dict
    gives the same list)."""
    return [k for k, _ in _data_items(_dict_arg(v, "keys"))]


def _values(v: Any) -> list:
    """values(dict): a dict's values, in the same order as keys()."""
    return [x for _, x in _data_items(_dict_arg(v, "values"))]


def _index_of(v: Any, value: Any) -> Any:
    """index_of(list, value): the index of the first item equal to `value`,
    or None when there is none (-1 would read as the last item in get)."""
    for i, x in enumerate(_list_arg(v, "index_of")):
        if x == value:
            return i
    return None


def _whole(v: Any, fname: str, what: str) -> int:
    if isinstance(v, bool) or not isinstance(v, int):
        raise FormulaError(f"{fname}(...): {what} must be a whole number, "
                           f"got {'None' if v is None else type(v).__name__}.")
    return v


def _take(v: Any, n: Any) -> list:
    """take(list, n): the first n items (a deck's top card is take(deck,
    1)); a negative n leaves that many off the end. Indexes start at 0, as
    in get(list, 0)."""
    return _list_arg(v, "take")[:_whole(n, "take", "n")]


def _drop(v: Any, n: Any) -> list:
    """drop(list, n): the list without its first n items (the deck after a
    draw); a negative n keeps only that many from the end."""
    return _list_arg(v, "drop")[_whole(n, "drop", "n"):]


def _slice(v: Any, start: Any, end: Any = None) -> Any:
    """slice(list, start, end=None): the items from index `start` up to
    (not including) `end` (None = to the end); negative indexes count from
    the end (-1 is the last item). On text, the characters (#636)."""
    if isinstance(v, str):
        a = _whole(start, "slice", "start")
        b = None if end is None else _whole(end, "slice", "end")
        return v[a:b]
    items = _list_arg(v, "slice")
    a = _whole(start, "slice", "start")
    b = None if end is None else _whole(end, "slice", "end")
    return items[a:b]


def _remove_at(v: Any, i: Any) -> list:
    """remove_at(list, i): the list without the item at index i (negative
    counts from the end); an index past either end is an error."""
    items = _list_arg(v, "remove_at")
    i = _whole(i, "remove_at", "the index")
    if not -len(items) <= i < len(items):
        raise FormulaError(f"remove_at(list, i): index {i} is outside a "
                           f"list of {len(items)}.")
    del items[i]
    return items


def _insert_at(v: Any, i: Any, value: Any) -> list:
    """insert_at(list, i, value): the list with `value` placed before index
    i (len(list) or past it = at the end; negative counts from the end)."""
    items = _list_arg(v, "insert_at")
    items.insert(_whole(i, "insert_at", "the index"), copy.deepcopy(value))
    return items


def _reverse(v: Any) -> list:
    """reverse(list): the items in the opposite order."""
    return _list_arg(v, "reverse")[::-1]


def _flatten(v: Any) -> list:
    """flatten(list): one level of nesting removed: [[1, 2], 3, [4]] gives
    [1, 2, 3, 4] (deeper lists stay lists)."""
    out: list = []
    for x in _list_arg(v, "flatten"):
        if isinstance(x, (list, tuple)):
            out.extend(x)
        else:
            out.append(x)
    return out


def _zip(a: Any, b: Any) -> list:
    """zip(a, b): pairs [a[0], b[0]], [a[1], b[1]], ... up to the shorter
    list (names with their scores, units with their targets)."""
    return [[x, y] for x, y in zip(_list_arg(a, "zip"), _list_arg(b, "zip"))]


def _parse_moves(text: Any, *, limit: int = _DEFAULT_SIZE_LIMIT) -> list:
    """parse_moves(text): the steps a `!ent move` path names, one direction
    per step: parse_moves('2 right, up') gives ['right', 'right', 'up'].
    Words split on spaces and commas; a direction alone is one step, a
    whole number before a direction that many (any alias `!ent move`
    takes: `r`, `east`, `nw`, `up-left`; the result holds the full names).
    A sprint reads `steps = parse_moves(args.path)` and walks them with
    move_step; diagonals are judged by move_step. Builds at most
    formula_size_limit steps."""
    if not isinstance(text, str):
        raise FormulaError(
            f"parse_moves(text): text must be text such as '2 right, up', "
            f"got {_echo(text)}.")
    try:
        moves = parse_move_words(text)
    except VTTError as ex:
        raise FormulaError(f"parse_moves(text): {ex}")
    total = sum(n for _d, n in moves)
    if total > limit:
        raise FormulaError(
            f"parse_moves(text): would build more than {limit} steps (the "
            f"formula_size_limit).")
    return [normalize_direction(d) for d, n in moves for _ in range(n)]


def _cell_key(c: Any, fname: str) -> tuple:
    """A cell of a cell list as a hashable key: [x, y] or [x, y, map]."""
    if type(c).__name__ == "Coord":
        c = c.store_value()             # an action's cell target
    if (isinstance(c, (list, tuple)) and len(c) in (2, 3)
            and all(_is_num(v) and v == int(v) for v in c[:2])
            and (len(c) == 2 or isinstance(c[2], str))):
        return (int(c[0]), int(c[1])) + tuple(c[2:])
    raise FormulaError(
        f"{fname}(...): every item must be a cell, [x, y] or [x, y, map]; "
        f"got {_echo(c)}.")


def _cell_lists(lists: tuple, fname: str, least: int) -> list:
    if len(lists) < least:
        raise FormulaError(f"{fname}(...) takes at least {least} cell lists.")
    return [[_cell_key(c, fname) for c in _list_arg(v, fname)]
            for v in lists]


def _cells_union(*lists: Any) -> list:
    """cells_union(a, b, ...): every cell in any of the lists, each once, in
    the order first met (a's cells first). A cell is [x, y] or [x, y, map];
    [3, 3] and [3, 3, 'main'] are different cells."""
    seen: set = set()
    out = []
    for cells in _cell_lists(lists, "cells_union", 1):
        for k in cells:
            if k not in seen:
                seen.add(k)
                out.append(list(k))
    return out


def _cells_minus(a: Any, *others: Any) -> list:
    """cells_minus(a, b, ...): the cells of a found in none of the others, in
    a's order, each once. A minimum-range weapon is cells_minus(
    cells_in_burst(x, y, 5), cells_in_burst(x, y, 1))."""
    first, *rest = _cell_lists((a,) + others, "cells_minus", 2)
    gone = {k for cells in rest for k in cells}
    seen: set = set()
    out = []
    for k in first:
        if k not in gone and k not in seen:
            seen.add(k)
            out.append(list(k))
    return out


def _cells_intersect(a: Any, *others: Any) -> list:
    """cells_intersect(a, b, ...): the cells of a found in every other list,
    in a's order, each once (a blast clipped to a zone:
    cells_intersect(cells_in_burst(x, y, 3), zone_cells('room')))."""
    first, *rest = _cell_lists((a,) + others, "cells_intersect", 2)
    sets = [set(cells) for cells in rest]
    seen: set = set()
    out = []
    for k in first:
        if k not in seen and all(k in s for s in sets):
            seen.add(k)
            out.append(list(k))
    return out


def _cell_toward(x: Any, y: Any, direction: Any, n: Any = 1) -> list:
    """cell_toward(x, y, dir, n=1): the cell n steps from (x, y) in a
    direction (up, down, left, right, up_left, up_right, down_left,
    down_right): cell_toward(3, 3, 'right', 2) is [5, 3]. A negative n goes
    the other way. Pure geometry: the cell may be off the map (check with
    in_bounds). The inverse of direction_to."""
    if not (_is_num(x) and _is_num(y)):
        raise FormulaError("cell_toward(x, y, dir, n=1): x and y must be "
                           "numbers.")
    canon = normalize_direction(direction) if isinstance(direction, str) \
        else None
    if canon not in DIRECTION_VECTORS:
        raise FormulaError(
            f"cell_toward(x, y, dir, n=1): unknown direction "
            f"{_echo(direction)!r}; use up, down, left, right or a diagonal "
            f"(up_left, ...).")
    steps = _whole(n, "cell_toward", "n")
    dx, dy = DIRECTION_VECTORS[canon]
    return [int(x) + dx * steps, int(y) + dy * steps]


def _dict_items(v: Any) -> list:
    """items(dict): the dict's [key, value] pairs in insertion order
    (loopable: `for k, v in items(d):`)."""
    return [[k, copy.deepcopy(x)]
            for k, x in _data_items(_dict_arg(v, "items"))]


def _merge(a: Any, *others: Any) -> dict:
    """merge(a, b, ...): a new dict holding a's keys, then each later dict's
    keys over them (a later dict wins a key; a nested dict is replaced
    whole). The arguments are left as they were."""
    out = copy.deepcopy(_dict_arg(a, "merge"))
    for d in others:
        out.update(copy.deepcopy(_dict_arg(d, "merge")))
    return out


def _with_key(v: Any, key: Any, value: Any) -> dict:
    """with_key(dict, key, value): a new dict with `key` set to `value` (one
    key, no dotted path: use var writes for nested stores). The dict passed
    in is left as it was."""
    if not isinstance(key, str):
        raise FormulaError("with_key(dict, key, value): key must be text.")
    out = copy.deepcopy(_dict_arg(v, "with_key"))
    out[key] = copy.deepcopy(value)
    return out


def _without_key(v: Any, key: Any) -> dict:
    """without_key(dict, key): a new dict without `key` (the same keys when
    it had none). The dict passed in is left as it was."""
    if not isinstance(key, str):
        raise FormulaError("without_key(dict, key): key must be text.")
    out = copy.deepcopy(_dict_arg(v, "without_key"))
    out.pop(key, None)
    return out


def _unique(v: Any) -> list:
    """unique(list): the list without repeats, keeping each item's first
    position. Items compare with ==, so 1 and 1.0 count as one; equal lists
    and dicts are repeats too."""
    seen_h: set = set()
    seen_u: set = set()
    out = []
    items = _list_arg(v, "unique")
    if _size_of(items, _DEFAULT_SIZE_LIMIT) > _DEFAULT_SIZE_LIMIT:
        raise FormulaError(f"unique(list): the list is too big to compare "
                           f"its items (over {_DEFAULT_SIZE_LIMIT} values).")
    for x in items:
        same = x.store_value() if type(x).__name__ == "Coord" else x
        try:
            if same in seen_h:
                continue
            seen_h.add(same)
        except TypeError:          # a list / dict item: compare by content
            k = json.dumps(same, sort_keys=True, default=str)
            if k in seen_u:
                continue
            seen_u.add(k)
        out.append(x)
    return out


# ---- string helpers ------------------------------------------------------
# Method calls are banned in formulas ('abc'.upper() is rejected), so text is
# handled through these functions. All are pure; the ones that can grow text
# (replace, join, fmt) are capped at formula_size_limit (the namespace binds
# the match's value, like range / each).
def _text_arg(v: Any, fname: str, argname: str = "the argument") -> str:
    if not isinstance(v, str):
        raise FormulaError(
            f"{fname}(...): {argname} must be text, got "
            f"{'None' if v is None else type(v).__name__}.")
    return v


def _check_text_size(out: str, fname: str, limit: int) -> str:
    if len(out) > limit:
        raise FormulaError(
            f"{fname}(...): the result is {len(out)} characters, over the "
            f"formula_size_limit of {limit}.")
    return out


def _kind_word(v: Any) -> str:
    """A value's kind as a formula author reads it."""
    if v is None:
        return "None"
    if isinstance(v, bool):
        return "a bool"
    if isinstance(v, (int, float)):
        return "a number"
    if isinstance(v, str):
        return "text"
    if isinstance(v, (list, tuple)):
        return "a list"
    if isinstance(v, dict):
        return "a dict"
    if callable(v):
        return "a function"
    return f"a {type(v).__name__}"


def _index(container: Any, key: Any) -> Any:
    """`x[i]` / `d['key']` (#351): one item of a list (a whole number,
    negative from the end), a dict (a key) or text (a character).
    Refused when it isn't there, naming the index or key; get(x, k,
    default) is the soft read."""
    from action import Coord as _Coord
    if isinstance(container, _Coord):
        container = [container.x, container.y]
    if isinstance(container, dict):
        if isinstance(key, (str, int)) and not isinstance(key, bool):
            if key in container:
                return container[key]
            if not isinstance(key, str) and str(key) in container:
                return container[str(key)]
        shown = ", ".join(str(k) for k in list(container)[:8])
        more = ", ..." if len(container) > 8 else ""
        raise FormulaError(
            f"no key {key!r} in the dict (its keys: {shown or 'none'}{more}); "
            f"get(d, key, default) reads one that may be missing.")
    if isinstance(container, (list, tuple, str)):
        if isinstance(key, bool) or not isinstance(key, int):
            raise FormulaError(
                f"a {'list' if not isinstance(container, str) else 'text'} "
                f"index is a whole number, got {_kind_word(key)}.")
        n = len(container)
        if not -n <= key < n:
            what = "item" if not isinstance(container, str) else "character"
            raise FormulaError(
                f"index {key} is past the end of {n} {what}"
                f"{'' if n == 1 else 's'} (the first is 0, the last -1).")
        return container[key]
    if isinstance(key, str) and callable(
            getattr(type(container), "proxy_get", None)):
        # `source['stats']`, `this_action['cfg']`: as get() reads them.
        got = container.proxy_get(key, _GET_MISSING)
        if got is not _GET_MISSING:
            return got
        raise FormulaError(f"no key {key!r} there; get(x, key, default) "
                           f"reads one that may be missing.")
    raise FormulaError(
        f"`x[...]` reads a list, a dict or text, got {_kind_word(container)}.")


class _IndexWrite:
    """What `T[i].n = v` writes: `steps`, the indexes and keys below the
    place T that is assigned, and the value. The writers (`__write`,
    `__write_match`, `__set_attr`) turn it into a plain path and value
    (_place_write)."""
    __slots__ = ("steps", "value")

    def __init__(self, steps: List[Any], value: Any):
        self.steps, self.value = list(steps), value


def _list_index(key: Any, n: int) -> int:
    """`key` as the place of one of a list's `n` items (_index's rules)."""
    if isinstance(key, bool) or not isinstance(key, int):
        raise FormulaError(
            f"a list index is a whole number, got {_kind_word(key)}.")
    if not -n <= key < n:
        raise FormulaError(
            f"index {key} is past the end of {n} item{'' if n == 1 else 's'} "
            f"(the first is 0, the last -1); a new item is added with "
            f"`xs = xs + [value]` or insert_at(xs, i, value).")
    return key + n if key < 0 else key


def _write_key(d: Dict[Any, Any], key: Any) -> str:
    """The key `d[key] = v` writes: stored data has text keys, a number is
    its text."""
    if isinstance(key, bool) or not isinstance(key, (str, int)):
        raise FormulaError(f"a dict key is a text or a whole number, got "
                           f"{_kind_word(key)}.")
    return key if key in d or isinstance(key, str) else str(key)


def _no_index_write(v: Any, key: Any) -> FormulaError:
    from action import Coord as _Coord
    if isinstance(v, _Coord):
        return FormulaError("a cell only reads; build a new one: `[x, y]`.")
    if isinstance(v, str):
        return FormulaError(
            f"`x[{key!r}] = ...` writes into a list or a dict, got a text; "
            f"replace(text, old, new) gives a changed text.")
    return FormulaError(f"`x[{key!r}] = ...` writes into a list or a dict, "
                        f"got {_kind_word(v)}.")


def _index_put(v: Any, steps: List[Any], value: Any,
               charge: Callable[[int], None], match: Any) -> Any:
    """`v` with the value below `steps` replaced: new lists and dicts on
    the way down, `v` itself unchanged. An engine binding on the way (a
    damage component) takes the write itself."""
    key, rest = steps[0], steps[1:]
    if isinstance(v, DataProxy):
        _bind_put(v, "it", steps, value, match)
        return v
    if isinstance(v, dict):
        key = _write_key(v, key)
        charge(len(v))
        out: Any = dict(v)
        if not rest:
            out[key] = value
        elif key in v or isinstance(rest[0], str):
            out[key] = _index_put(v.get(key, {}), rest, value, charge, match)
        else:
            _index(v, key)      # refuses, naming the keys
        return out
    if isinstance(v, (list, tuple)):
        i = _list_index(key, len(v))
        charge(len(v))
        out = list(v)
        out[i] = (_index_put(v[i], rest, value, charge, match) if rest
                  else value)
        return out
    raise _no_index_write(v, key)


def _bind_put(v: Any, where: str, steps: List[Any], value: Any,
              match: Any) -> None:
    """`this_action['charges'] = 2`, `components[0].amount = 5`: a write
    into what a binding holds, as by attribute."""
    if isinstance(v, (list, tuple)) and len(steps) > 1:
        v = v[_list_index(steps[0], len(v))]
        where, steps = f"{where}[{steps[0]!r}]", steps[1:]
    if not isinstance(v, DataProxy):
        raise FormulaError(
            f"`{where}` can't be written into: it is what this formula was "
            f"given. A copy in a local can: `mine = {where}`, then "
            f"`mine[...] = ...`.")
    key = steps[0]
    if not isinstance(key, str) or not key or "." in key:
        raise FormulaError(f"`{where}[...]` takes a key, a text without "
                           f"dots, got {key!r}.")
    if key.startswith("_") and not key.startswith("__"):
        raise FormulaError(f"`{key}`: a name with one leading underscore is "
                           f"the engine's own.")
    _attr_write(v, where, key,
                _IndexWrite(steps[1:], value) if steps[1:] else value, match)


def _place_write(read: Callable[[str], Any], path: str, w: _IndexWrite,
                 charge: Callable[[int], None], match: Any
                 ) -> Tuple[str, Any]:
    """The path and the value an indexed write stores: a dict's key goes
    onto the path (`match.cards[c].cost = 3` writes `cards.<c>.cost`, so
    var hooks, clamps and template tracking see that path); from a list
    down, the list with its item replaced."""
    cur, steps = read(path), w.steps
    for i, key in enumerate(steps):
        if not isinstance(cur, dict):
            break
        key = _write_key(cur, key)
        if not key or "." in key:
            break       # no path names it: the dict is written whole
        rest = steps[i + 1:]
        if key not in cur and not all(isinstance(k, str) for k in rest):
            _index(cur, key)    # refuses, naming the keys
        path = f"{path}.{key}"
        if not rest:
            return path, w.value
        cur = cur.get(key, {})
        if i + 1 == len(steps):
            break
    else:
        return path, w.value
    return path, _index_put(cur, steps[i:], w.value, charge, match)


# Values whose Python attributes are methods, never a game value.
_PLAIN_VALUES = (str, int, float, bool, list, tuple, dict, type(None))


def _attr_miss(v: Any, where: str, name: str, match: Any,
               write: bool = False) -> AttributeError:
    """What to say when `<where>.<name>` names nothing on `v`."""
    full = f"{where}.{name}"
    if type(v) is dict:
        return AttributeError(f"`{where}` has no `{name}` "
                              f"(get({where}, '{name}', default) reads one "
                              f"that may be missing)."
                              if not write else
                              f"`{full}` can't be assigned: `{where}` is a "
                              f"dict held in a local, written by key: "
                              f"`{where}['{name}'] = value`.")
    if type(v) is str and not FORMULA_TEXT_HIDDEN.get() \
            and _known_unit(v, match):
        return AttributeError(f"`{where}` is a unit's id (`{v}`): its var "
                              f"is written `entity[{where}].{name}`.")
    if type(v) in (list, tuple) and name in ("length", "size", "count"):
        return AttributeError(f"`{full}`: a list's length is "
                              f"`len({where})`.")
    kind = _kind_word(v)
    from action import Coord as _Coord
    if isinstance(v, _Coord):
        kind = "a cell (it has x, y and map)"
    return AttributeError(f"`{where}` is {kind}, so it has no `{name}`.")


def _other_home(ex: AttributeError, where: str, name: str,
                 ns: Dict[str, Any]) -> AttributeError:
    """`ex`, a read of `source.<name>` or `this_action.<name>` that found
    nothing, naming the other of the two when that one holds the name: an
    action's own numbers (`pp`, `power`) are read `this_action.pp`, those of
    the item or unit it lies on `source.pp`."""
    other = {"source": "this_action", "this_action": "source"}.get(where)
    held = ns.get(other) if other else None
    if held is None or FORMULA_TEXT_HIDDEN.get():
        return ex
    miss = object()
    try:
        if held.proxy_get(name, miss) is miss:
            return ex
    except Exception:
        return ex
    what = ("in the action itself" if other == "this_action"
            else "on what holds the action")
    return AttributeError(f"{ex} 💡 `{name}` is {what}: `{other}.{name}`.")


def _attr_read(v: Any, where: str, names: Tuple[str, ...],
               match: Any, ns: Optional[Dict[str, Any]] = None) -> Any:
    """`source.stats.range`, `args.at`, `target.x`: a binding's or a
    local's value read by attribute. The binding answers for itself
    (source reads its container live); a dict on the way gives its key."""
    for name in names:
        if type(v) is dict:
            if name not in v:
                raise _attr_miss(v, where, name, match)
            v = v[name]
        elif type(v) in _PLAIN_VALUES:
            raise _attr_miss(v, where, name, match)
        else:
            try:
                v = getattr(v, name)
            except AttributeError as ex:
                if "object has no attribute" in str(ex):
                    raise _attr_miss(v, where, name, match)
                raise _other_home(ex, where, name, ns or {})
        where = f"{where}.{name}"
    return v


def _attr_write(v: Any, where: str, path: str, value: Any,
                match: Any,
                charge: Optional[Callable[[int], None]] = None) -> None:
    """`source.stats.range = 3`: a write through the binding the chain
    starts at, which takes a dotted path."""
    if type(v) in _PLAIN_VALUES:
        raise _attr_miss(v, where, path, match, write=True)
    if type(value) is _IndexWrite:
        path, value = _place_write(
            lambda p: _attr_read(v, where, tuple(p.split(".")), match),
            path, value, charge or (lambda n: None), match)
    try:
        setattr(v, path, value)
    except AttributeError as ex:
        if "object has no attribute" in str(ex):
            raise _attr_miss(v, where, path, match, write=True)
        raise


def _fval(v: Any, spec: str, limit: int) -> str:
    """One f-string field (#352): the value as text, or through a format
    spec as fmt() takes one."""
    if spec:
        if not _FMT_SPEC.match(spec):
            raise FormulaError(f"f-string: unsupported format spec '{spec}'.")
        try:
            return format(v, spec)
        except (ValueError, TypeError) as ex:
            raise FormulaError(f"f-string: {{...:{spec}}}: {ex}")
    return _text_of(v, limit, "f-string")


def _fstr(*parts: Any, limit: int) -> str:
    out = "".join(str(p) for p in parts)
    if len(out) > limit:
        raise FormulaError(
            f"f-string: the text is {len(out)} characters, over the "
            f"formula_size_limit of {limit}.")
    return out


def _is_number(v: Any) -> bool:
    """is_number(value): whether the value is a number (True and False
    aren't)."""
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _is_text(v: Any) -> bool:
    """is_text(value): whether the value is text."""
    return isinstance(v, str)


def _is_list(v: Any) -> bool:
    """is_list(value): whether the value is a list (a coordinate is
    one)."""
    return isinstance(v, (list, tuple)) or type(v).__name__ == "Coord"


def _is_dict(v: Any) -> bool:
    """is_dict(value): whether the value is a dict."""
    return isinstance(v, dict)


def _upper(v: Any) -> str:
    """upper(text): the text in upper case."""
    return _text_arg(v, "upper").upper()


def _lower(v: Any) -> str:
    """lower(text): the text in lower case."""
    return _text_arg(v, "lower").lower()


def _strip(v: Any) -> str:
    """strip(text): the text without leading and trailing spaces."""
    return _text_arg(v, "strip").strip()


def _startswith(v: Any, prefix: Any) -> bool:
    """startswith(text, prefix): True when the text starts with prefix."""
    return _text_arg(v, "startswith").startswith(
        _text_arg(prefix, "startswith", "prefix"))


def _endswith(v: Any, suffix: Any) -> bool:
    """endswith(text, suffix): True when the text ends with suffix."""
    return _text_arg(v, "endswith").endswith(
        _text_arg(suffix, "endswith", "suffix"))


def _split(v: Any, sep: Any = None) -> list:
    """split(text, sep=None): the text cut at each `sep` into a list; with
    no sep, cut at runs of spaces (empty pieces dropped)."""
    t = _text_arg(v, "split")
    if sep is None:
        return t.split()
    sep = _text_arg(sep, "split", "sep")
    if not sep:
        raise FormulaError("split(...): sep can't be empty.")
    return t.split(sep)


def _replace(v: Any, old: Any, new: Any, *,
             limit: int = _DEFAULT_SIZE_LIMIT) -> str:
    """replace(text, old, new): the text with every `old` replaced by
    `new`."""
    t = _text_arg(v, "replace")
    old = _text_arg(old, "replace", "old")
    new = _text_arg(new, "replace", "new")
    if not old:
        raise FormulaError("replace(...): old can't be empty.")
    # Size the result before building it: replace('a'*N, 'a', <long>)
    # would otherwise allocate N * len(new) characters first.
    size = len(t) + t.count(old) * (len(new) - len(old))
    if size > limit:
        raise FormulaError(
            f"replace(...): the result would be {size} characters, over the "
            f"formula_size_limit of {limit}.")
    return t.replace(old, new)


def _join(items: Any, sep: Any = "", *,
          limit: int = _DEFAULT_SIZE_LIMIT) -> str:
    """join(list, sep=""): the items as one text, `sep` between them.
    Numbers and other values are written as str() would."""
    parts = [_text_of(x, limit, "join") for x in _list_arg(items, "join")]
    sep = _text_arg(sep, "join", "sep")
    size = sum(len(p) for p in parts) + len(sep) * max(0, len(parts) - 1)
    if size > limit:
        raise FormulaError(
            f"join(...): the result would be {size} characters, over the "
            f"formula_size_limit of {limit}.")
    return sep.join(parts)


_FMT_FIELD = re.compile(r"\{\{|\}\}|\{([^{}]*)\}|[{}]")
_FMT_NAME = re.compile(r"(\d+|[A-Za-z_]\w*)(?::(.*))?\Z", re.S)
# A format spec is limited to alignment, sign, a width of up to 3 digits, a
# precision of up to 2 and a type letter: {0:>5}, {1:.2f}, {2:+d}, {3:%}.
# Python's str.format would also resolve {0.attr} / {0[key]}, reaching into
# objects, so fields are parsed here and only plain names / numbers resolve.
_FMT_SPEC = re.compile(r"[<>^]?[+-]?\d{0,3}(?:\.\d{1,2})?[dfeg%s]?\Z")


def _plural(n: Any, word: Any, plural: Any = None) -> str:
    """plural(n, word, plural=None): the count with the word in the form
    it takes: plural(1, 'arrow') is '1 arrow', plural(3, 'arrow') '3
    arrows'; an irregular form as the third argument (plural(2, 'wolf',
    'wolves')). English rules: an s, or es after s / x / z / ch / sh."""
    if isinstance(n, bool) or not _is_num(n):
        raise FormulaError(f"plural(n, word): n must be a number, got "
                           f"{_echo(n)}.")
    if not isinstance(word, str) or (plural is not None
                                     and not isinstance(plural, str)):
        raise FormulaError("plural(n, word, plural=None): word and plural "
                           "must be text.")
    count = int(n) if n == int(n) else n
    if count == 1:
        return f"{count} {word}"
    if plural is None:
        low = word.lower()
        plural = word + ("es" if low.endswith(("s", "x", "z", "ch", "sh"))
                         else "s")
    return f"{count} {plural}"


def _ordinal(n: Any) -> str:
    """ordinal(n): a whole number as an English ordinal: 1st, 2nd, 3rd,
    4th, 11th, 12th, 13th, 21st, 102nd."""
    if isinstance(n, bool) or not _is_num(n) or n != int(n):
        raise FormulaError(f"ordinal(n): n must be a whole number, got "
                           f"{_echo(n)}.")
    k = int(n)
    if abs(k) % 100 in (11, 12, 13):
        suf = "th"
    else:
        suf = {1: "st", 2: "nd", 3: "rd"}.get(abs(k) % 10, "th")
    return f"{k}{suf}"


_ALIGN_WORDS = {"left": "l", "right": "r", "center": "c", "centre": "c",
                "l": "l", "r": "r", "c": "c"}


def _text_width(t: str) -> int:
    """The columns `t` takes in a monospaced block: an emoji or a CJK
    character two, a combining mark or a joiner none."""
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else
               0 if unicodedata.combining(c) or unicodedata.category(c) in
               ("Mn", "Me", "Cf") else 1 for c in t)


def _columns(rows: Any, headers: Any = None, align: Any = None, *,
             _limit: int = _DEFAULT_SIZE_LIMIT) -> str:
    """columns(rows, headers=None, align=None): a table in a code block,
    its columns lined up, for say(), a macro or a description. Rows are
    lists (columns([['Bob', 12], ['Al', 3]], ['Name', 'HP'])) or dicts:
    then `headers` lists the keys to show, or gives each its title
    ({'hp': 'HP'}); without it every key is a column. `align` gives each
    column 'l', 'r' or 'c' ('lrc', or a list of 'left' / 'right' /
    'center'); by default numbers stand right and texts left. None is an
    empty cell."""
    rows = _list_arg(rows, "columns")
    titles: Optional[List[Any]] = None
    if rows and all(isinstance(r, dict) for r in rows):
        if isinstance(headers, dict):
            keys, titles = list(headers), list(headers.values())
        elif headers is None:
            keys = list(dict.fromkeys(k for r in rows for k in r))
            titles = list(keys)
        else:
            keys = [k if isinstance(k, str) else _text_of(k, _limit, "columns")
                    for k in _list_arg(headers, "columns")]
            titles = list(keys)
            unknown = [k for k in keys if not any(k in r for r in rows)]
            if unknown:
                raise FormulaError(
                    f"columns(rows, headers): no row has a "
                    f"`{unknown[0]}`; with rows that are dicts, headers "
                    f"names their keys (or {{'<key>': '<title>'}}).")
        table = [[r.get(k) for k in keys] for r in rows]
    else:
        table = []
        for i, r in enumerate(rows, 1):
            if not isinstance(r, (list, tuple)):
                raise FormulaError(
                    f"columns(rows): each row is a list of cells (or every "
                    f"row is a dict); row {i} is "
                    f"{'None' if r is None else type(r).__name__}.")
            table.append(list(r))
        if isinstance(headers, dict):
            raise FormulaError("columns(rows, headers): headers is a dict "
                               "only when the rows are dicts.")
        if headers is not None:
            titles = _list_arg(headers, "columns")
    n = max([len(r) for r in table] + [len(titles or ())], default=0)
    if not n:
        return ""

    def cell(v: Any) -> str:
        t = "" if v is None else _text_of(v, _limit, "columns")
        return " ".join(t.replace("```", "\'\'\'").split("\n"))
    if align is None:
        sides = ["r" if any(len(r) > c and r[c] is not None for r in table)
                 and all(_is_num(r[c]) for r in table
                         if len(r) > c and r[c] is not None) else "l"
                 for c in range(n)]
    else:
        given = list(align) if isinstance(align, str) and align \
            not in ("left", "right", "center", "centre") else (
            [align] * n if isinstance(align, str)
            else _list_arg(align, "columns"))
        bad = [a for a in given if not isinstance(a, str)
               or a not in _ALIGN_WORDS]
        if bad or len(given) > n:
            raise FormulaError(
                "columns(align=...): one of l, r, c (left, right, center) "
                "per column, as 'lrr' or a list"
                + (f"; {len(given)} given for {n} column(s)."
                   if not bad else f"; got {bad[0]!r}."))
        sides = [_ALIGN_WORDS[a] for a in given]
        sides += ["l"] * (n - len(sides))
    cells = [[cell(v) for v in r] + [""] * (n - len(r))
             for r in ([list(titles)] if titles is not None else []) + table]
    wide = [max(_text_width(r[c]) for r in cells) for c in range(n)]
    if (sum(wide) + 2 * n) * (len(cells) + 1) > _limit:
        raise FormulaError(
            f"columns(...): the table is longer than formula_size_limit "
            f"({_limit}).")

    def line(r: List[str]) -> str:
        out = []
        for t, w, side in zip(r, wide, sides):
            gap = w - _text_width(t)
            left = {"l": 0, "r": gap, "c": gap // 2}[side]
            out.append(" " * left + t + " " * (gap - left))
        return "  ".join(out).rstrip()
    lines = [line(r) for r in cells]
    if titles is not None:
        lines.insert(1, "  ".join("-" * w for w in wide))
    return "```\n" + "\n".join(lines) + "\n```"


def _list_text(items: Any, word: Any = "and") -> str:
    """list_text(items, word='and'): a list as English text: 'a', 'a and
    b', 'a, b and c' ('or' as the second argument gives 'a, b or c'); an
    empty list is ''."""
    if not isinstance(word, str):
        raise FormulaError("list_text(items, word='and'): word must be text.")
    parts = [_text_of(v) for v in _list_arg(items, "list_text")]
    if len(parts) <= 1:
        return "".join(parts)
    return f"{', '.join(parts[:-1])} {word} {parts[-1]}"


def _dicts_as_text(t: str) -> str:
    """A say() text with the braces of a dict written out in it (`str(d)`,
    `'args: ' + str(args)`) doubled, so they print as they are: no field
    starts with a quote or is empty."""
    out: List[str] = []
    i = 0
    while i < len(t):
        if t[i] == "{" and t[i + 1:i + 2] in ("'", '"', "}"):
            depth, j = 0, i
            while j < len(t):
                depth += (t[j] == "{") - (t[j] == "}")
                j += 1
                if not depth:
                    break
            if not depth:
                out.append(t[i:j].replace("{", "{{").replace("}", "}}"))
                i = j
                continue
        out.append(t[i:i + 2] if t[i:i + 2] == "{{" else t[i])
        i += len(out[-1])
    return "".join(out)


def _text_fields(template: str) -> Set[str]:
    """The names a fmt() text's {name} fields ask for."""
    out = set()
    for mo in _FMT_FIELD.finditer(template):
        f = _FMT_NAME.match(mo.group(1) or "")
        if f and not f.group(1).isdigit():
            out.add(f.group(1))
    return out


def _formula_scope() -> Dict[str, Any]:
    """The names of the formula calling the running built-in (a lambda's or
    a !func's own too); {} outside one."""
    frame = sys._getframe(1)
    while frame is not None:
        if frame.f_globals.get("__builtins__") == {}:
            return {**frame.f_globals, **frame.f_locals}
        frame = frame.f_back
    return {}


def _fmt(template: Any, *args: Any, _limit: int = _DEFAULT_SIZE_LIMIT,
         **kwargs: Any) -> str:
    """fmt(template, a, b, ..., name=value, ...): the template with each
    {0}, {1}, ... replaced by the matching argument and each {name} by the
    keyword argument. A field may carry a short format spec ({0:.1f},
    {1:>4}); in a text written out in the call it may hold a formula
    ({entity[self].hp}). {{ and }} write a literal brace."""
    t = _text_arg(template, "fmt", "template")
    out: List[str] = []
    pos = 0
    for m in _FMT_FIELD.finditer(t):
        out.append(t[pos:m.start()])
        pos = m.end()
        tok = m.group(0)
        if tok in ("{{", "}}"):
            out.append(tok[0])
            continue
        if m.group(1) is None:
            raise FormulaError(
                "fmt(...): an unmatched brace in the template (write {{ or }} "
                "for a literal one).")
        f = _FMT_NAME.match(m.group(1))
        if not f:
            raise FormulaError(
                f"fmt(...): {{{m.group(1)}}} isn't a field — use {{0}}, {{1}}, "
                f"... or {{name}}."
                + (f" A formula is read in the braces of a text written out "
                   f"in the call or of an f'...' text: "
                   f"`f'... {{{m.group(1)}}}'`."
                   if re.search(r"[\[(.]", m.group(1)) else ""))
        key, spec = f.group(1), f.group(2) or ""
        if key.isdigit():
            i = int(key)
            if i >= len(args):
                raise FormulaError(
                    f"fmt(...): {{{key}}} has no argument ({len(args)} given).")
            val = args[i]
        else:
            if key not in kwargs:
                raise FormulaError(f"fmt(...): no {key}= argument for {{{key}}}.")
            val = kwargs[key]
        if spec:
            if not _FMT_SPEC.match(spec):
                raise FormulaError(f"fmt(...): unsupported format spec '{spec}'.")
            try:
                piece = format(val, spec)
            except (ValueError, TypeError) as ex:
                raise FormulaError(f"fmt(...): {{{m.group(1)}}}: {ex}")
        else:
            piece = _text_of(val, _limit, "fmt")
        out.append(piece)
        if sum(len(x) for x in out) > _limit:
            raise FormulaError(
                f"fmt(...): the result is over the formula_size_limit of "
                f"{_limit} characters.")
    out.append(t[pos:])
    return _check_text_size("".join(out), "fmt", _limit)


def _tag_filter_arg(filt: Any, fname: str) -> Any:
    """A tag filter argument in its checked shape, or a FormulaError."""
    from logic import check_tag_filter, VTTError as _VE
    try:
        return check_tag_filter(filt)
    except _VE as ex:
        raise FormulaError(f"{fname}: {ex}")


def _tags_match(tags: Any, filt: Any) -> bool:
    """tags_match(tags, filter): whether the tag list `tags` (or one tag)
    matches the tag filter: a list means any of its tags, text with `and`
    / `or` / `not` / parentheses is an expression (`animal and not
    undead`)."""
    from logic import tag_filter_matches, VTTError as _VE
    if isinstance(tags, str):
        tags = [tags]
    if not isinstance(tags, list):
        raise FormulaError("tags_match(tags, filter): tags must be a list "
                           "of tags.")
    try:
        return tag_filter_matches([str(t) for t in tags], filt)
    except _VE as ex:
        raise FormulaError(f"tags_match: {ex}")


_ALLOWED_FUNCS: Dict[str, Any] = {
    "min": _min, "max": _max, "abs": abs, "round": _round,
    "tags_match": _tags_match,
    "int": _int, "float": float, "str": lambda *a: _text_of(a[0]) if len(a) == 1 else str(*a),
    "len": _len,
    "random_int": _random_int,
    "random_string": _random_string,
    "pick": _pick,
    "shuffle": _shuffle,
    "roll": _roll,
    "roll_odds": _roll_odds,
    "roll_mean": _roll_mean,
    "distance": _distance,
    "angle": _angle,
    "direction_to": _direction_to,
    "sqrt": _sqrt,
    "floor": _floor,
    "ceil": _ceil,
    "pow": _pow,
    "clamp": _clamp,
    "band": _band,
    "sign": _sign,
    "relative_angle": _relative_angle,
    "coord_x": _coord_x,
    "coord_y": _coord_y,
    "coord_map": _coord_map,
    "range": _range,
    "each": _each,
    "sum": _sum,
    "sorted": _sorted,
    "any": _any,
    "all": _all,
    "count": _count,
    "get": _get,
    "keys": _keys,
    "values": _values,
    "index_of": _index_of,
    "unique": _unique,
    "take": _take,
    "drop": _drop,
    "slice": _slice,
    "remove_at": _remove_at,
    "insert_at": _insert_at,
    "reverse": _reverse,
    "flatten": _flatten,
    "zip": _zip,
    "parse_moves": _parse_moves,
    "cells_union": _cells_union,
    "cells_minus": _cells_minus,
    "cells_intersect": _cells_intersect,
    "cell_toward": _cell_toward,
    "items": _dict_items,
    "merge": _merge,
    "with_key": _with_key,
    "without_key": _without_key,
    "chance": _chance,
    "roll_dice": _roll_dice,
    "upper": _upper,
    "lower": _lower,
    "strip": _strip,
    "startswith": _startswith,
    "endswith": _endswith,
    "split": _split,
    "replace": _replace,
    "join": _join,
    "fmt": _fmt,
    "is_number": _is_number,
    "is_text": _is_text,
    "is_list": _is_list,
    "is_dict": _is_dict,
    "plural": _plural,
    "ordinal": _ordinal,
    "list_text": _list_text,
    "columns": _columns,
}

# Match-bound function names. These functions are bound at namespace build
# time (FormulaEngine._namespace) because they need access to the match;
# they can't live in _ALLOWED_FUNCS like the pure helpers above. The
# validator accepts these names alongside _ALLOWED_FUNCS.
#
# The group_* functions touch Match.groups. Read-only:
#   group_has(name, eid)    -> bool   membership test
#   group_size(name)        -> int    member count (0 if group doesn't exist)
# Mutating:
#   group_add(name, eid)    -> bool   add; True iff newly added
#   group_remove(name, eid) -> bool   remove; True iff was a member
# Identity helpers (mirror the entity[self]/entity[this] shorthand for
# contexts where you need the id as a plain string to pass to another
# function, like group_has):
#   self_id()    -> str   the bound self id; raises if unbound
#   current_id() -> str   the current-turn entity id; raises if none
#
# Mutating group_add/group_remove still respect the recursion safeguards
# of any var hooks they might trigger downstream — actually they don't
# fire any var hooks (groups aren't in entity vars), so they're cheap.
# But a passive that mutates groups can still cascade indirectly via
# subsequent commands; that's the GM's problem to design around.
_MATCH_FUNC_NAMES: Tuple[str, ...] = (
    # Area builders: the cells of a shape, clipped to the map (map=).
    "cells_in_burst", "cells_in_line", "cells_in_cone", "cells_in_rect",
    # Maps (multi_map_design §3): a unit's map, the match's map names, and
    # each map's own vars (context map, or map=).
    "map_of", "maps", "map_var_get", "map_var_set", "map_var_del",
    "map_var_keys", "map_var_has",
    # Nested maps: the unit carrying a map, the maps a unit carries, the map
    # a carried map's vehicle stands on.
    "map_carrier", "inner_maps", "outer_map", "inner_map", "map_role",
    # Cross-match moves into a match that accepts this one (`!match link`).
    "transfer_entity",
    "group_has", "group_size", "group_add", "group_remove",
    "self_id", "current_id",
    # Tile data access. Tiles live on Match.tiles as a sparse dict of
    # (x, y) tuples to free-form data dicts. The validator restricts
    # attribute chains to entity[X].path, so tile data uses dotted-
    # STRING paths instead of dot-attribute syntax:
    #   tile_get(5, 5, "flame.burn_damage")   -> 5     or raises if absent
    #   tile_has(5, 5, "flame.burn_damage")   -> bool  (False on absent /
    #                                                  off-grid coords)
    #   tile_set(5, 5, "flame.burn_damage", v) -> v   write at dotted path
    #   tile_del(5, 5, "flame.burn_damage")   -> bool (True iff present)
    #   tile_clear(5, 5)                      -> bool (True iff the tile
    #                                                  had any data to drop)
    # The mutating trio (set/del/clear) is meant for use INSIDE tile
    # hooks — a landmine's on_enter can deal damage and call
    # tile_clear() to self-destruct in one formula.
    "tile_get", "tile_has", "tile_set", "tile_del", "tile_clear",
    # Move an entity from a formula. The geometry checks (bounds,
    # occupancy) and side-effect firing (tile on_exit/on_enter/on_stop,
    # on_entity_moved) are exactly the !ent tp command's, so
    # move_entity and !ent tp are semantically interchangeable.
    # Returns the new (x, y) as a tuple. Raises FormulaError on any
    # validation failure (off-grid, occupied) so a formula can guard
    # with try-equivalent patterns (a status, a flag var, etc.).
    "move_entity",
    # A group teleported in formation (#604; !ent tp group:NAME).
    "group_tp",
    # Single-step move in a named direction; returns True if the step
    # succeeded (within bounds, destination free), False if blocked.
    # Honors allow_diagonal_movement just like !ent move.
    "move_step",
    # Forced movement: push an entity up to n cells in a direction,
    # stopping at the first blocked cell. Returns the number of cells
    # actually moved (0..n). Honors allow_diagonal_movement.
    "push_entity",
    # Forced movement TOWARD a point: drag an entity up to n cells toward
    # (x, y), stopping at the first blocked cell or on reaching the
    # target. The point-directed twin of push_entity; returns cells moved.
    "pull_entity",
    # Atomically exchange two entities' positions. Bypasses the usual
    # occupancy check (the two cells are occupied — by each other).
    # Fires on_exit/on_enter/on_stop/on_entity_moved for both. Returns
    # True on a real swap, False on the same-entity no-op.
    "swap_entities",
    # Programmatically fire a tile hook (for chained effects, tests,
    # or "trigger this trap from a script" patterns). The bound entity
    # for `self` defaults to ctx.target (whoever is the caller's
    # self); pass an explicit eid string to bind a different entity.
    "fire_tile_hook",
    # Team relationship predicates. Each takes entity ids (strings) and
    # consults the team_var field on each entity's vars. Teamless
    # entities (var absent / empty string) are treated as singletons:
    # a teamless entity shares a team with NOBODY, so is_same_team
    # against a teamless entity is always False and is_hostile is
    # always True. The four predicates split deliberately:
    #   is_same_team(a, b)        — both have the same non-empty team
    #   is_hostile(a, b)          — NOT same team (the "strict" check;
    #                               unaffected by the friendlyfire rule)
    #   is_part_of_team(a, team)  — entity a's team equals `team` literal
    #   is_attackable(a, b)       — the "can A attack B" check. Equals
    #                               is_hostile when friendlyfire is off
    #                               (the default); always True for
    #                               distinct pairs when friendlyfire
    #                               is on. is_attackable(a, a) is always
    #                               False — you can't target yourself.
    # The split matters because changing the friendlyfire rule must
    # NOT silently flip is_hostile-keyed formulas (which often gate
    # heal/buff decisions on team identity, not target legality).
    "is_same_team", "is_hostile", "is_part_of_team", "is_attackable",
    "home_team",
    # Spatial-query helpers. Both scan match.entities relative to a
    # reference entity, exclude the reference itself, consider only
    # ALIVE entities (matching occupancy/turn-order conventions), and
    # accept an optional `relation` filter ("hostile" / "ally" /
    # "same_team" / "attackable" / "" for no filter):
    #   entities_within(eid, n, mode, relation)  -> list of ids in range,
    #                                               sorted by (distance, id)
    #   nearest_entity(eid, relation, mode)      -> single closest id, or
    #                                               "" if none match
    "entities_within", "nearest_entity", "chain_targets",
    "lowest_var", "highest_var",
    # Shields / temporary-HP absorb layer.
    "absorb_damage", "shield_total",
    # Iterable companion to group_has / group_size: the list of member
    # ids for a named group, in insertion order. Returns [] when the
    # group doesn't exist (consistent with group_size returning 0). The
    # main consumer is the new for-loop:
    #     for m in group_members("party"):
    #         entity[m].hp = entity[m].hp + 5
    "group_members",
    # Status-data accessors. Statuses are entity-owned dicts:
    # entity.status[name] = {field: value, ...}. The status_* trio
    # mirrors tile_* — same dotted-path semantics, same raise-on-
    # missing for status_get, same bool return for status_has /
    # status_remove.
    #   status_has(eid, name)               -> bool (status present)
    #   status_has_path(eid, name, "path")  -> bool (status present AND
    #                                          path resolves; False on
    #                                          either layer missing)
    #   status_get(eid, name, "path")       -> value (raises on missing)
    #   status_set(eid, name, "path", v)    -> v   (creates intermediates)
    #   status_del(eid, name, "path")       -> bool (True iff existed)
    #   status_add(eid, name)               -> bool (True iff newly added)
    #   status_remove(eid, name)            -> bool (True iff removed)
    "status_has", "status_active", "status_has_path", "status_get", "status_level_data",
    "status_source", "status_held_by",
    "status_resisted",
    # status_level(eid, name) / status_duration(eid, name) -> 0 when the
    # unit lacks the status (#90); a level-less status reads 1, one
    # without a duration (permanent) reads None.
    "status_level", "status_duration",
    # Sizes (#242): size_of / size_class / size_is / size_at_least /
    # size_at_most / size_rank / size_steps take a unit, a corpse or a
    # number (own=True: the unit's own number); size_range(category),
    # size_categories().
    "size_of", "size_class", "size_is", "size_at_least", "size_at_most",
    "size_rank", "size_steps", "size_range", "size_categories",
    "status_set", "status_del", "status_add", "status_remove",
    # status_apply(eid, name[, level, duration]) -> apply a status via its
    # definition + stack mode (the host-friendly "inflict burn" call),
    # honoring resistance/immunity. status_force is the same but ignores
    # resistance (the level/increment lands regardless).
    "status_apply", "status_force",
    "status_dispel", "status_transfer",
    # Status tags / resistance introspection + universal counters.
    "status_tags", "status_has_tag", "statuses_with_tag",
    "status_resist_of", "is_status_immune",
    "status_counter_add", "status_counter_set",
    # Match outcome / victory (no built-in objective evaluator; compose
    # win conditions from watchers/actions calling declare_winner).
    "declare_winner", "match_winner", "match_over",
    # Status-name introspection: status_names(eid) -> list of the active
    # status names on an entity (insertion order). The companion that
    # lets a formula iterate WHATEVER statuses exist instead of checking
    # a hardcoded list (e.g. "purge every debuff", "tick all durations").
    "status_names",
    # Var-path introspection + runtime-path accessors. entity[X].path
    # needs a STATIC path; these take a runtime string path, mirroring
    # tile_*/status_* exactly, so a formula can read/write a var whose
    # name it computed (the thing that makes var_keys iteration useful):
    #   var_keys(eid, path="")        -> list of keys at that vars path
    #                                    ("" = top-level var names)
    #   var_has(eid, "path")          -> bool
    #   var_get(eid, "path")          -> value (raises on missing)
    #   var_set(eid, "path", value)   -> value (routes through write_var
    #                                    so var hooks fire, same as
    #                                    entity[eid].path = value)
    #   var_del(eid, "path")          -> bool (True iff existed; routes
    #                                    through remove_var)
    "var_keys", "var_has", "var_get", "var_set", "var_del",
    # Generic container convenience: var_add (create-or-increment a numeric
    # var), var_move (move a var/subtree between entities — loot/give),
    # var_sum_field (sum a nested field across a container's children). Plus
    # the amount-aware pair item_add / item_consume (stack +N / consume-and-
    # drop-at-0), with the amount field defaulting to the amount_field rule.
    "var_add", "var_move", "var_sum_field", "item_add", "item_consume",
    # var_copy: var_move's non-destructive sibling (deep copy, source kept).
    "var_copy",
    # Match-level var accessors: runtime-path twins of the reserved
    # `match.<path>` formula root (which itself mirrors entity[X].path).
    # All read/write the single match-wide vars dict — global GM state
    # like alarm_level / objective_progress / weather — with no entity id
    # and no var hooks. match_var_get raises on a missing path; the
    # others mirror their var_* counterparts.
    #   match_var_keys(path="")     -> list of keys at that match-vars path
    #   match_var_has(path)         -> bool
    #   match_var_get(path)         -> value (raises on missing)
    #   match_var_set(path, value)  -> value
    #   match_var_del(path)         -> bool (True iff existed)
    "match_var_keys", "match_var_has", "match_var_get",
    "match_var_set", "match_var_del",
    # Custom event bus: emit an event, read the current event's payload.
    "emit", "event_get", "event_has",
    # Container-shape introspection / convenience over the SAME var
    # path machinery. None of these encode an "inventory" concept —
    # they're generic operations on dicts living under entity.vars.
    #   var_has_key(eid, path, key)  -> bool (path is a dict that has
    #                                   `key`); tolerant of shape
    #   var_count(eid, path="")      -> int (immediate-child count)
    #   var_sum(eid, path="")        -> number (sum of numeric children;
    #                                   non-numeric skipped silently)
    #   var_max_key(eid, path="")    -> str|None (key of largest child;
    #                                   ties: insertion order)
    #   var_min_key(eid, path="")    -> str|None
    #   var_pick_random(eid, path="") -> str|None (honors random_seed)
    #   var_clear(eid, path="")      -> int (children removed; fires
    #                                   on_var_removed per child)
    "var_has_key", "var_count", "var_sum",
    "var_max_key", "var_min_key", "var_pick_random",
    "var_clear",
    # Tile-key introspection: tile_keys(x, y) -> top-level keys in the
    # tile's data dict (symmetric companion to tile_get/tile_has).
    "tile_keys",
    # tile_place(template, x, y, data=None): `!tile place` from a formula;
    # tile_template_of(x, y): the template a cell was placed from.
    "tile_place", "tile_template_of",
    # Tile and zone facing (#257): reads and writers.
    "tile_facing", "tile_face", "zone_facing", "zone_face",
    # Reverse group index: entity_groups(eid) -> names of every group
    # containing the entity (insertion order over Match.groups).
    "entity_groups",
    # Action introspection / invocation primitives. Discovery walks the
    # entity's vars tree (subject to action_container_* rules); the
    # results power both these primitives and the !action command.
    #   has_action(eid, name)         -> bool
    #   entity_actions(eid)           -> list of action names (loopable)
    #   use_action(eid, name, target=None, args=None)
    #                                 -> True on success, False on a
    #                                    clean fail(). Counts toward
    #                                    action_recursion_limit.
    "has_action", "entity_actions", "use_action", "eval_at",
    "attempt", "attempt_error",
    "action_tags_of", "action_forbidden_by", "immune_to_action",
    "unit_tags", "unit_has_tag", "units_with_tag", "corpse_tags",
    # sprite_effects_of(eid) -> the sprite effects (#624) drawn on the unit
    "sprite_effects_of",
    "container_tags", "container_has_tag", "containers_with_tag",
    "team_tags", "team_has_tag", "map_tags", "map_has_tag", "maps_with_tag",
    # Summon / despawn family. A template is an entity-shaped dict in
    # ordinary storage (vars / tile data); these turn one into a live
    # entity and back. All route through Match.summon_entity (shared
    # summon_event_limit guard + turn-order/on_entity_spawned wiring).
    #   entity_snapshot(eid)                  -> template dict (id/pos stripped)
    #   summon(template, x, y, id_prefix=None) -> new id (strict placement)
    #   summon_near(template, x, y, radius, id_prefix=None) -> new id (ring search)
    #   summon_from(path, x, y, id_prefix=None) -> new id (template from self's vars)
    #   remove_entity(eid)                    -> True (despawn)
    "entity_snapshot", "summon", "summon_near", "summon_from",
    "remove_entity",
    # The server's saved entity templates (`!template`), by name:
    #   summon_template(name, x, y)              -> new id (strict placement)
    #   summon_template_near(name, x, y, radius) -> new id (ring search)
    #   has_template(name) / template_names()    -> read the library
    #   template_data(name, path="")             -> a template, resolved
    "summon_template", "summon_template_near", "summon_template_in",
    "has_template", "template_names", "template_data",
    # The server's prefabs (`!prefab`): stamp_prefab(name, x, y, ...) ->
    # the new top-level unit ids; prefab_names(), prefab_size(name).
    "stamp_prefab", "prefab_names", "prefab_size",
    # Partial templates on a unit's vars:
    #   give_template(eid, path, name) -> True (build partial `name` at path)
    #   take_template(eid, path, name) -> takes a layer off (#673)
    #   template_layers(eid, path="")  -> a container's layers, in order
    #   template_of(eid, path="")      -> the partial a container is built
    #                                     from, or None
    "give_template", "take_template", "template_of", "template_layers",
    # Death / corpse family. kill / revive route through the same
    # death pipeline as the natural-death chokepoint; the introspection
    # trio (has_corpse, corpse_at, all_corpses) reads the maps' corpse
    # stores, with each record's x / y as the authoritative position
    # (never the embedded snapshot's x/y).
    #   kill(eid)           -> bool (death triggered)
    #   revive(eid)         -> str (new entity id; raises if no corpse)
    #   transform(eid, template, stash_path=None) -> eid (statblock swap)
    #   revert(eid, stash_path)                    -> eid (restore stash)
    #   has_corpse(eid)     -> bool
    #   remove_corpse(eid)  -> bool (the corpse taken away; its id frees)
    #   corpse_at(eid)      -> (x, y); raises if no such corpse
    #   all_corpses()       -> list of corpse ids (loopable)
    #   corpse_has(eid, path)        -> bool (dotted vars path resolves
    #                                   on the dead entity's snapshot)
    #   corpse_var(eid, path[, def]) -> the dead entity's stored var at a
    #                                   dotted path (raises if missing
    #                                   unless a default is supplied)
    "kill", "revive", "transform", "replace_form", "revert", "has_corpse",
    "corpse_at", "all_corpses", "remove_corpse",
    # Corpse writes and moves (#268, #329): store checks only, no hooks.
    "corpse_var_set", "corpse_var_del", "corpse_move",
    "corpse_has", "corpse_var",
    "corpse_status_has", "corpse_status_get", "corpse_status_names",
    # Scheduled / delayed effects. schedule() queues a MATCH-level body
    # to run at on_round_start `delay` rounds out (no self bound);
    # schedule_on() queues an ENTITY-attached body to run at that
    # entity's on_turn_start after `delay` of its turns (self=eid,
    # dropped if it dies first); both return a name. cancel_schedule()
    # removes pending schedules by name.
    #   schedule(delay, body, name=None)            -> name (rounds)
    #   schedule_on(eid, delay, body, name=None)    -> name (turns)
    #   cancel_schedule(name)                       -> count removed
    "schedule", "schedule_on", "cancel_schedule",
    # schedules_of(eid=None) / schedule_left(name): read the pending queue.
    "schedules_of", "schedule_left",
    # Higher-order helpers (_HOF_FUNCS): a `!func` name or a lambda.
    "map_with", "filter_with", "sort_by",
    # Append a custom entry to the match's structured event log (the
    # combat log). log(message) stringifies its arg; recorded when
    # event_log_enabled (the `custom` type bypasses the event_log_events
    # filter). Returns True if recorded. View with !log.
    "log",
    # Player-facing lines (#215): say(text, ..., about=, private=) / print
    # (the same function), say_to(team, text, ...).
    "say", "print", "say_to",
    # Zone primitives. A zone is a named region (a set of cells) with
    # free-form data and hooks; these mirror the tile_* accessors plus
    # membership queries and footprint mutation.
    #   Queries: zone_exists(name), zones_at(x,y), cell_in_zone(x,y,name),
    #     in_zone(eid,name), entity_zones(eid), entities_in_zone(name),
    #     zone_cells(name), zone_names(), zone_size(name)
    #   Data:    zone_get/has/keys/set/del (dotted paths under the zone's
    #            data dict — same semantics as tile_*)
    #   Shape:   create_zone(name), delete_zone(name),
    #            zone_add_cell(name,x,y), zone_remove_cell(name,x,y),
    #            zone_fill(name,x1,y1,x2,y2), zone_shift(name,dx,dy)
    "zone_exists", "zones_at", "cell_in_zone", "in_zone", "entity_zones",
    "entities_in_zone", "zone_cells", "zone_names", "zone_size",
    "zone_get", "zone_has", "zone_keys", "zone_set", "zone_del",
    "create_zone", "delete_zone", "zone_add_cell", "zone_remove_cell",
    "zone_fill", "zone_shift",
    # Zone definitions and tags (zone_spawn makes a zone of a definition,
    # minting its name), and tile tags.
    "zone_tags", "zone_has_tag", "zones_with_tag", "zone_def_of",
    # Zone owners (#358).
    "zone_owner", "zone_set_owner",
    "zone_spawn", "tile_tags", "tile_has_tag", "tiles_with_tag",
    # Placing and moving zones (docs/terrain_design.md §3-§4): zone_place
    # makes a one-cell zone of a definition; zone_move jumps, zone_step
    # walks (both fire the movement hooks of the units they move onto or
    # off, then on_moved); zone_can_move reads.
    "zone_place", "zone_move", "zone_step", "zone_can_move",
    # Growing and shrinking zones (#118).
    "zone_grow", "zone_shrink",
    # Status-granting zones (#136): zone_grants(zone) reads, zone_grant /
    # zone_ungrant change a zone's own grants.
    "zone_grants", "zone_grant", "zone_ungrant",
    # Watchers (#149): watch_add / watch_remove change the match's
    # watchers; watch_exists and watchers_of (what a unit holds) read.
    "watch_add", "watch_remove", "watch_exists", "watchers_of",
    # Passives, watchers, reveals and parts from formulas (#394, #55,
    # #392, #393): the twins of their commands.
    "passive_add", "passive_remove", "gpassive_add", "gpassive_remove", "team_passive_add", "team_passive_remove", "passive_enable", "gpassive_enable", "team_passive_enable", "watcher_enable", "reveal_cells", "reveal_clear", "part_attach", "part_detach", "part_remove",
    # Entity-anchored auras: bind a zone to an entity so its cells track
    # the entity's footprint (re-stamped on move). radius 0 = the
    # footprint itself.
    #   zone_anchor(name, eid, radius=0, metric="square_radius") -> cells
    #   zone_unanchor(name)   -> bool (was it anchored)
    #   zone_anchor_of(name)  -> the anchor eid, or '' if not an aura
    "zone_anchor", "zone_unanchor", "zone_anchor_of",
    # Mounts / vehicles. Mutating: mount(rider, vehicle, slot),
    # dismount(rider [,x,y]), switch_slot(rider, slot). Read:
    # is_mounted(eid), mount_of(eid)->'' , slot_of(eid)->'',
    # is_vehicle(eid), riders(vehicle) (loopable), slot_riders(vehicle,
    # slot) (loopable), slot_capacity(vehicle, slot), slot_free(vehicle,
    # slot) (remaining budget), can_mount(rider, vehicle, slot)->bool.
    "mount", "dismount", "switch_slot",
    "is_mounted", "mount_of", "slot_of", "is_vehicle",
    "riders", "slot_riders", "slot_capacity", "slot_free", "can_mount",
    # Read a game-system rule value from inside a formula. rule_get(name)
    # -> the rule's effective value, or None if unknown.
    "rule_get",
    # Match-clock primitives (no args). round_number() -> current round
    # (1-based); turn_index() -> 0-based position of the acting entity
    # in the round's turn order. For cadence checks ('every N rounds',
    # 'first turn of the round') and round-measured cooldowns.
    "round_number", "turn_index", "turns_elapsed", "next_turns",
    # Team turns (turn_mode team): the team whose side acts, its units,
    # done units, the actions a unit could start now.
    "current_team", "side_units", "unit_done", "usable_actions",
    # Extra turns (#224): grant_turn / clear_extra_turns change the queue,
    # extra_turn_queue reads it.
    "grant_turn", "clear_extra_turns", "extra_turn_queue",
    # Reactions (#36): how many reactions a unit used since a point, and
    # how many it picked in the window open now (W25).
    "reactions_used", "reactions_picked", "reactions_picked_list",
    # The action use log (#307), an action's own data and cooldowns (#22),
    # and the deferred turn pass (#391).
    "actions_used", "actions_used_list", "actions_used_add",
    "actions_used_remove", "count_use",
    "action_get", "action_set", "action_var_path",
    "end_turn", "turn_reset",
    # A passive's own data (#10).
    "passive_get", "passive_set",
    # The damage pipeline (#25, damage.py): packets through the steps, the
    # forecasts, the saved last packets and the step_ helpers (only inside
    # a damage or healing step).
    "deal_damage", "heal", "damage_forecast", "healing_forecast",
    "last_damage", "last_healing",
    "step_scale", "step_add", "step_reduce", "step_mods", "step_move",
    "step_new", "step_drop", "step_total",
    # Void cells: cells of a map's rectangle that don't exist.
    "is_void", "void_cells", "void_add", "void_remove",
    # A status's layers (layered stacking), [[level, duration], ...].
    "status_layers", "status_layer_set", "status_layer_remove",
    # ATB read prims (Active Time Battle): the charge target + an entity's
    # current charge rate. See the atb_* rules.
    "atb_threshold", "atb_rate",
    # Weighted random pick (replay-safe via the match RNG). roll_table takes
    # an inline spec; table_roll rolls a NAMED table stored on the match.
    "roll_table", "table_roll",
    # Named selectors (#151): the units a `!selector def` names.
    "select",
    # Shapes (#594): the cells a command's shape words name.
    "shape_cells",
    # Match-wide entity queries (no reference entity; all loopable). Each
    # returns a list of ALIVE entity ids:
    #   all_entities()                -> every alive entity, insertion order
    #   entities_with_status(name)    -> those carrying status `name`
    #   entities_with_var("path")     -> those for which var_has is True
    #   entities_in_area(x, y, n, mode) -> those within distance n of the
    #                                    POINT (x, y) — coord-rooted twin
    #                                    of entities_within
    "all_entities", "entities_with_status", "entities_with_var",
    "entities_in_area",
    # Body parts (locational damage)
    "parts", "part", "has_part", "part_of", "is_indestructible",
    "damage_part", "damage_spread",
    # Stat modifiers (derived / effective stats)
    "apply_mods", "list_mods",
    # Team-level resources
    "team_get", "team_has", "team_set", "team_add",
    # Shape-rooted entity queries — the entity-returning twins of the
    # cells_in_* area helpers (entities_in_area already covers burst/
    # radius). Each returns ALIVE entity ids standing on the shape's cells:
    #   entities_in_cone(x,y,dir,len[,half_angle]) -> within a cone
    #   entities_in_rect(x1,y1,x2,y2)  -> within an axis-aligned rectangle
    # All loopable. Filter by team/relation inside the loop.
    "entities_in_cone", "entities_in_rect",
    # Line / beam entity queries (the LOS pair). Both ordered near->far:
    #   entities_in_line_ignorelos(x1,y1,x2,y2) -> every entity on the
    #       geometric line INCLUDING the endpoints, walls ignored.
    #   entities_on_los(x1,y1,x2,y2,viewer=None) -> entities STRICTLY
    #       BETWEEN the points that the viewer has line of sight to (cut at
    #       the first opaque cell; shooter + target excluded) — the bodies a
    #       projectile would meet. Compose the block rule in the loop.
    #   first_opaque(x1,y1,x2,y2,viewer=None) -> the first opaque cell
    #       strictly between as an (x,y) pair (read with coord_x/coord_y), or
    #       None if clear. NOT loopable (single coord).
    "entities_in_line_ignorelos", "entities_on_los",
    "entities_in_line_until", "first_opaque", "raycast",
    # clip_cells(cells) -> the subset of an (x,y) cell list that is on the
    # grid (the cells_in_* helpers already list only on-map cells; this is
    # for a list built some other way). Loopable (yields (x,y)).
    "clip_cells",
    # Vision primitives. All return bool and ignore the fog_enabled /
    # fog_los toggles — raw "is it in sight?" queries a GM composes with.
    # The bare names mean range AND line-of-sight; _rangeonly / _losonly
    # isolate each concept. A falsy/empty team is omniscient (sees all).
    #   team_sees_cell(team, x, y)        -> any alive member in range AND
    #                                        with a clear line to (x, y)
    #   team_sees_cell_rangeonly(...)     -> range only (any member in radius)
    #   team_sees_cell_losonly(...)       -> clear line only (ignores range)
    #   team_sees_entity(team, eid)[ _rangeonly | _losonly ] -> same of eid's cell
    #   can_see(eid, x, y)[ _rangeonly | _losonly ] -> single unit eid
    #   has_los(x1, y1, x2, y2, viewer=None) -> clear line between two cells
    #       (pass a viewer for viewer-conditional opacity; without one such
    #       conditions read transparent). LOS is blocked by OPAQUE cells
    #       (tile_opaque_condition / zone_opaque_condition + per-cell
    #       `opaque` overrides), judged with the los_corner_mode rule.
    "team_sees_cell", "team_sees_cell_rangeonly", "team_sees_cell_losonly",
    "team_sees_entity", "team_sees_entity_rangeonly", "team_sees_entity_losonly",
    "can_see", "can_see_rangeonly", "can_see_losonly", "has_los",
    # Directional / facing-relative primitives. facing_of bridges the
    # entity facing attribute (otherwise unreadable from formulas) into a
    # formula value; relative_side buckets an absolute bearing into a side
    # of an entity facing some direction; side_hit is the headline combat
    # primitive (which side of a target a hit from a point lands on);
    # directional_get reads a per-side value table in one call. The PURE
    # relative_angle (no match needed) lives in _ALLOWED_FUNCS.
    #   facing_of(eid)                                   -> direction name
    #   relative_side(facing, abs_angle, sides=4, corner_arc=None) -> side
    #   side_hit(target, from_x, from_y, sides=4, corner_arc=None) -> side
    #   directional_get(eid, base_path, from_x, from_y,
    #                   default=None, sides=4, corner_arc=None)    -> value
    # Sides: front / back / left_side / right_side (+ the four *_side
    # corners when sides=8). corner_arc defaults to the
    # directional_corner_arc rule.
    "facing_of", "relative_side", "side_hit", "directional_get",
    "hit_location",
    # Facing writes (set_facing / face_toward share !ent face's rules), map
    # size, unit-to-unit body distance, movement/sight cell checks, the
    # nearest free cell for a body, and a team roster.
    "set_facing", "face_toward", "set_name",
    "grid_width", "grid_height", "in_bounds",
    "entity_distance", "cell_blocked", "cell_opaque",
    "free_cell_near", "team_members",
    # zone_distance: body-to-nearest-zone-cell gap; entities_at: every unit
    # covering a cell (stackable ones included).
    "zone_distance", "entities_at",
    "flanking", "flanking_angle", "flanking_line", "nearest_cell",
    "visible_entities", "random_cell", "random_free_cell",
    # Footprint / large-entity primitives. A large entity occupies a W×H
    # rectangle anchored at its top-left cell (entity[X].x / .y); these
    # expose that footprint to formulas.
    #   footprint_width(eid) / footprint_height(eid) -> the W / H (>=1)
    #   footprint_cells(eid)        -> loopable list of (x,y) cells it
    #                                  covers (read each via coord_x/coord_y)
    #   occupies(eid, x, y)         -> bool: does eid's footprint cover (x,y)
    #   cell_entity(x, y)           -> id of the blocking entity covering
    #                                  (x,y), or "" if none
    #   entity_center(eid)          -> the footprint's center cell (x,y),
    #                                  rounding down for even sizes
    #   aoe_origin(eid)             -> the cell an area effect cast BY eid
    #                                  originates from: its center or anchor
    #                                  per the aoe_origin_mode rule
    "footprint_width", "footprint_height", "footprint_cells",
    "occupies", "cell_entity", "entity_center", "aoe_origin",
    # A unit by its id: in the match at all / living (#326); the cell past
    # a unit's body seen from a unit or a cell (#270).
    "exists", "is_alive", "cell_behind",
    # The teams in play and the group names (#395); the units on a cell
    # list (#457); a counter of a unit's own turns (#539); whether a body
    # fits at a cell (#540) and every spot where it does (#522); a
    # corpse's cell and the corpses near a cell (#396).
    "teams", "group_names", "entities_in_cells", "own_turns", "fits_at",
    "split_units", "format_duration", "parse_duration",
    "free_cells_near", "cells_connected", "cells_spread",
    "corpse_cell", "corpses_within",
    "segment_cells", "cell_corners", "body_corners", "corner_lines",
    "corner_blocked", "has_los_corners",
)

# ----------------------------------------------------------------------------
# Read-only classification for INLINE-ARG ($()) evaluation.
#
# When a `$(...)` formula is evaluated to substitute a command argument, ONLY
# read-only functions may be called — a $() that mutates game state would be a
# disaster (a player could `!ent set_var x y $(kill('boss'))`). Assignments
# (entity writes) are already impossible because $() is parsed in EXPRESSION
# mode; this classification additionally bans every state-CHANGING function.
#
# Every name in _MATCH_FUNC_NAMES MUST appear in exactly one of the two sets
# below — a module-load assertion enforces it, so adding a new match function
# without classifying it as read-only or mutating breaks the build (a loud
# reminder, never a silent default-allow). The _ALLOWED_FUNCS pure helpers
# (min/max/roll/distance/band/...) are all read-only and always permitted.
ARG_MUTATING_MATCH_FUNCS: "frozenset[str]" = frozenset({
    "corpse_var_set", "corpse_var_del", "corpse_move",
    # #307 / #22 / #391: the use log, an action's data, the turn pass.
    "actions_used_add", "actions_used_remove", "count_use", "action_set",
    "end_turn", "turn_reset", "passive_set",
    # The forecasts run the GM's steps (rolled back after), and the step_
    # helpers only work inside a step.
    "deal_damage", "heal", "damage_forecast", "healing_forecast",
    "step_scale", "step_add", "step_reduce", "step_mods", "step_move",
    "step_new", "step_drop", "step_total",
    "map_var_set", "map_var_del", "transfer_entity",
    "grant_turn", "clear_extra_turns",
    "void_add", "void_remove",
    "group_add", "group_remove",
    "tile_set", "tile_del", "tile_clear", "tile_place",
    "tile_face", "zone_face",
    "move_entity", "move_step", "push_entity", "pull_entity", "swap_entities",
    "group_tp",
    "fire_tile_hook",
    "absorb_damage",
    "status_set", "status_del", "status_add", "status_remove",
    "status_apply", "status_force", "status_dispel", "status_transfer",
    "status_layer_set", "status_layer_remove",
    "status_counter_add", "status_counter_set",
    "declare_winner",
    "var_set", "var_del", "var_clear",
    "var_add", "var_move", "var_copy", "item_add", "item_consume",
    "match_var_set", "match_var_del",
    "set_facing", "face_toward", "set_name",
    "emit",
    "use_action", "eval_at", "attempt",
    "summon", "summon_near", "summon_from", "remove_entity",
    "summon_template", "summon_template_near", "summon_template_in",
    "give_template", "take_template", "stamp_prefab",
    "kill", "revive", "transform", "replace_form", "revert",
    "remove_corpse",
    "schedule", "schedule_on", "cancel_schedule",
    # They run a `!func` or a lambda per item, and a `!func` may write.
    "map_with", "filter_with", "sort_by",
    "log",
    # A $() argument could add lines (private ones too) to the reply.
    "say", "print", "say_to",
    "create_zone", "delete_zone", "zone_add_cell", "zone_remove_cell",
    "zone_fill", "zone_shift", "zone_set", "zone_del", "zone_spawn",
    "zone_anchor", "zone_unanchor", "zone_grant", "zone_ungrant",
    "zone_place", "zone_move", "zone_step", "zone_set_owner",
    "zone_grow", "zone_shrink",
    "watch_add", "watch_remove",
    "passive_add", "passive_remove", "gpassive_add", "gpassive_remove", "team_passive_add", "team_passive_remove", "passive_enable", "gpassive_enable", "team_passive_enable", "watcher_enable", "reveal_cells", "reveal_clear", "part_attach", "part_detach", "part_remove",
    "mount", "dismount", "switch_slot",
    "damage_part", "damage_spread",
    "team_set", "team_add",
})
# The read-only match functions, EXPLICITLY listed (NOT derived as
# all-minus-mutating) so that a NEW match function defaults to UNCLASSIFIED and
# the drift guard below fails the build until it is deliberately placed in this
# set or in ARG_MUTATING_MATCH_FUNCS. Default-DENY: forgetting to classify can
# never silently expose a function in $() args. When unsure, classify a
# function as MUTATING (leave it out of this set).
ARG_SAFE_MATCH_FUNCS: "frozenset[str]" = frozenset({
    "attempt_error",
    "current_team", "side_units", "unit_done", "usable_actions",
    "sprite_effects_of",
    "actions_used", "actions_used_list", "action_get", "action_var_path",
    "passive_get",
    "reactions_used", "reactions_picked", "reactions_picked_list",
    "teams", "group_names", "entities_in_cells", "own_turns", "fits_at",
    "split_units", "format_duration", "parse_duration",
    "free_cells_near", "cells_connected", "cells_spread",
    "corpse_cell", "corpses_within",
    "segment_cells", "cell_corners", "body_corners", "corner_lines",
    "corner_blocked", "has_los_corners",
    "exists", "is_alive", "cell_behind",
    "last_damage", "last_healing", "status_source", "status_held_by",
    "home_team",
    "is_void", "void_cells", "zone_can_move",
    "status_active",
    "status_layers",
    'watch_exists', 'watchers_of',
    'map_of', 'maps', 'map_var_get', 'map_var_keys', 'map_var_has',
    'map_carrier', 'inner_maps', 'outer_map', 'inner_map', 'map_role',
    'has_template', 'template_names', 'template_of', 'template_layers', 'template_data',
    'prefab_names', 'prefab_size',
    'action_tags_of', 'action_forbidden_by', 'immune_to_action',
    'unit_tags', 'unit_has_tag', 'units_with_tag', 'corpse_tags',
    'container_tags', 'container_has_tag', 'containers_with_tag',
    'team_tags', 'team_has_tag', 'map_tags', 'map_has_tag', 'maps_with_tag',
    'schedules_of', 'schedule_left',
    'flanking', 'flanking_angle', 'flanking_line', 'nearest_cell',
    'visible_entities', 'random_cell', 'random_free_cell',
    'all_corpses', 'all_entities', 'aoe_origin', 'apply_mods',
    'atb_rate', 'atb_threshold', 'can_mount', 'can_see',
    'can_see_losonly', 'can_see_rangeonly', 'cell_entity',
    'cell_in_zone', 'chain_targets', 'clip_cells', 'corpse_at',
    'corpse_has', 'corpse_status_get', 'corpse_status_has',
    'corpse_status_names', 'corpse_var', 'current_id',
    'directional_get', 'entities_in_area', 'entities_in_cone',
    'entities_in_line_ignorelos', 'entities_in_line_until',
    'entities_in_rect', 'entities_in_zone', 'entities_on_los',
    'entities_with_status', 'entities_with_var', 'entities_within',
    'entity_actions', 'entity_center', 'entity_groups',
    'entity_snapshot', 'entity_zones', 'event_get', 'event_has',
    'facing_of', 'first_opaque', 'footprint_cells', 'footprint_height',
    'footprint_width', 'group_has', 'group_members', 'group_size',
    'has_action', 'has_corpse', 'has_los', 'has_part', 'hit_location',
    'in_zone', 'is_attackable', 'is_hostile', 'is_indestructible',
    'is_mounted', 'is_part_of_team', 'is_same_team', 'is_status_immune',
    'is_vehicle', 'list_mods', 'match_over', 'match_var_get',
    'match_var_has', 'match_var_keys', 'match_winner', 'mount_of',
    'nearest_entity', 'occupies', 'part', 'part_of', 'parts', 'raycast',
    'highest_var', 'lowest_var',
    'grid_width', 'grid_height', 'in_bounds', 'entity_distance',
    'cell_blocked', 'cell_opaque', 'free_cell_near', 'team_members',
    'zone_distance', 'entities_at',
    'relative_side', 'riders', 'roll_table', 'round_number', 'rule_get',
    'self_id', 'shield_total', 'side_hit', 'slot_capacity', 'slot_free',
    'slot_of', 'slot_riders', 'status_get', 'status_level_data',
    'status_resisted',
    'status_has', 'status_level', 'status_duration',
    'size_of', 'size_class', 'size_is', 'size_at_least', 'size_at_most',
    'size_rank', 'size_steps', 'size_range', 'size_categories',
    'status_has_path', 'status_has_tag', 'status_names',
    'status_resist_of', 'status_tags', 'statuses_with_tag',
    'table_roll', 'select', 'shape_cells', 'team_get', 'team_has',
    'team_sees_cell',
    'team_sees_cell_losonly', 'team_sees_cell_rangeonly',
    'team_sees_entity', 'team_sees_entity_losonly',
    'team_sees_entity_rangeonly', 'tile_get', 'tile_has', 'tile_keys',
    'tile_template_of', 'tile_facing', 'zone_facing',
    'turn_index', 'turns_elapsed', 'next_turns', 'extra_turn_queue',
    'var_count', 'var_get',
    'var_has', 'var_has_key',
    'var_keys', 'var_max_key', 'var_min_key', 'var_pick_random',
    'var_sum', 'var_sum_field', 'zone_anchor_of', 'zone_cells',
    'zone_exists', 'zone_get', 'zone_has', 'zone_keys', 'zone_names',
    'zone_size', 'zones_at',
    'zone_tags', 'zone_has_tag', 'zones_with_tag', 'zone_def_of',
    'zone_owner',
    'zone_grants',
    'tile_tags', 'tile_has_tag', 'tiles_with_tag',
    'cells_in_burst', 'cells_in_line', 'cells_in_cone', 'cells_in_rect',
})
# Drift guard (forced classification): the safe and mutating sets must be
# DISJOINT and together cover EVERY _MATCH_FUNC_NAMES name. Adding a new match
# function without classifying it as read-only (ARG_SAFE) or state-changing
# (ARG_MUTATING) breaks the build here — never a silent default-allow.
assert ARG_SAFE_MATCH_FUNCS.isdisjoint(ARG_MUTATING_MATCH_FUNCS), (
    "a function is in BOTH ARG_SAFE and ARG_MUTATING: "
    f"{sorted(ARG_SAFE_MATCH_FUNCS & ARG_MUTATING_MATCH_FUNCS)}")
_arg_unclassified = set(_MATCH_FUNC_NAMES) - ARG_SAFE_MATCH_FUNCS - ARG_MUTATING_MATCH_FUNCS
assert not _arg_unclassified, (
    "match function(s) not classified read-only-vs-mutating for $() args — add "
    f"each to ARG_SAFE_MATCH_FUNCS or ARG_MUTATING_MATCH_FUNCS: {sorted(_arg_unclassified)}")
_arg_unknown_mutating = ARG_MUTATING_MATCH_FUNCS - set(_MATCH_FUNC_NAMES)
assert not _arg_unknown_mutating, (
    "ARG_MUTATING_MATCH_FUNCS names not in _MATCH_FUNC_NAMES: "
    f"{sorted(_arg_unknown_mutating)}")
# The set of all function names callable inside a $() inline argument: the
# pure helpers plus the read-only match functions. (Coords/relative_angle etc.
# live in _ALLOWED_FUNCS.) User-defined !func functions are NOT included — they
# can't be verified read-only, so they're banned from args.
ARG_SAFE_FUNC_NAMES: "frozenset[str]" = frozenset(_ALLOWED_FUNCS) | ARG_SAFE_MATCH_FUNCS

# A read (#4 of the Solis / FCS1 requests): while a read command runs
# (`!action list`, `!ent info`, `!map`, ...) every formula it evaluates (an
# action's condition, a list note, a visibility condition, a colour) has its
# writes refused at run time, so a player's read never changes the match.
# Set by the command runner to the command's name; "" = no guard.
READ_ONLY_EVAL: "contextvars.ContextVar[str]" = contextvars.ContextVar(
    "READ_ONLY_EVAL", default="")
# READ_ONLY_EVAL's value while an expression formula runs (L67: a
# condition, a rule's formula, a look reads; its writes are refused).
EXPRESSION_READ = "\x00expression"
# Mutating only through what they call (a `!func`, a lambda), and those
# calls are guarded themselves.
_READ_GUARD_FREE = frozenset({"map_with", "filter_with", "sort_by",
                              "eval_at", "attempt"})


class _ReadOnlyAttrs(DataProxy):
    """A `source` or another attribute proxy handed to a stored formula
    (#656) that runs inside a read: its values read as they are, and an
    assignment is refused as every other write there."""

    __slots__ = ("_inner",)

    def __init__(self, inner: Any):
        object.__setattr__(self, "_inner", inner)

    def __getattr__(self, attr: str) -> Any:
        return getattr(object.__getattribute__(self, "_inner"), attr)

    def proxy_get(self, key: Any, default: Any = None) -> Any:
        return object.__getattribute__(self, "_inner").proxy_get(key, default)

    def whole(self) -> Dict[str, Any]:
        return object.__getattribute__(self, "_inner").whole()

    def __setattr__(self, attr: str, value: Any) -> None:
        raise FormulaError(
            f"writing `{attr}` changes the match, and this formula runs "
            f"where formulas only read (a condition, a rule's formula, a "
            f"look, a read command).")


# Compiled formulas kept in data (#656), by text, argument names and the
# functions they may call; emptied when full.
_STORED_CODE: Dict[Any, Tuple[Any, Any]] = {}
_STORED_CODE_MAX = 2048


def note_write_problem(src: Any) -> str:
    """Why an expression meant only to read (an action's list note) can't
    be stored: it doesn't parse, or it calls a function that changes the
    match (checked as `$()` arguments are). "" = fine. A `!func` it calls
    is judged when read: its writes fail then (READ_ONLY_EVAL)."""
    text = normalize_body_source(str(src or "")).strip()
    if not text:
        return ""
    try:
        tree = parse_formula(text, "eval")
    except SyntaxError as e:
        return f"doesn't parse: {e.msg}."
    bad = sorted({n.func.id for n in ast.walk(tree)
                  if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                  and n.func.id in ARG_MUTATING_MATCH_FUNCS})
    if bad:
        return ("only reads, and " + ", ".join(f"{b}()" for b in bad)
                + " changes the match.")
    return ""


def _read_only_namespace(ns: Dict[str, Any], why: str) -> None:
    """Replace every function of `ns` that changes the match, and the
    entity / match var writers, with one refusing the call (READ_ONLY_EVAL)."""
    def refusing(name: str, fn: Any = None) -> Any:
        def _refused(*_a: Any, **_k: Any) -> Any:
            if why == EXPRESSION_READ:
                raise _mistake(FormulaError(
                    f"{name} changes the match, and this formula is an "
                    f"expression (a condition, a rule's formula, a look), "
                    f"which only reads; a change belongs in a program (an "
                    f"action, a passive, a watcher's effect, a hook)."))
            raise _mistake(FormulaError(
                f"{name} changes the match, and this formula runs inside a "
                f"read (`!{why}`), which changes nothing."))
        _refused.__name__ = getattr(fn, "__name__", name)
        if fn is not None:
            _refused.__doc__ = getattr(fn, "__doc__", None)
            _refused.__wrapped__ = getattr(fn, "__wrapped__", fn)
        return _refused
    for n in ARG_MUTATING_MATCH_FUNCS - _READ_GUARD_FREE:
        if n in ns:
            ns[n] = refusing(f"{n}()", ns[n])
    ns["__write"] = refusing("a var write")
    ns["__write_match"] = refusing("a match var write")


# Built-in functions whose results _namespace passes through _listify (see
# there): every match function and pure helper.
_TUPLE_FREE_FUNCS = frozenset(_MATCH_FUNC_NAMES) | frozenset(_ALLOWED_FUNCS)
_CELL_LIST_FUNCS = frozenset(_MATCH_FUNC_NAMES) - _TEXT_OUT_FUNCS

# The unit-less spatial functions that take `map=` (a map name, 'view' or
# '@<unit>'; FormulaEngine._namespace wraps them): on a match with several
# maps they need it, outside a tile / zone hook (whose map they default
# to). random_cell / random_free_cell, the map_var_* functions,
# move_entity and the summons take `map=` themselves. The cell-returning
# ones give [x, y, map] when the map isn't the formula's own.
_MAP_CELL_RESULT_FUNCS: "frozenset[str]" = frozenset({
    "first_opaque", "raycast", "free_cell_near", "clip_cells",
    "cells_in_burst", "cells_in_line", "cells_in_cone", "cells_in_rect",
    "tiles_with_tag", "void_cells", "free_cells_near", "segment_cells",
    "cells_connected", "cells_spread",
    "shape_cells",
})
# Unit searches taking `tag=` (a tag filter the units' tags must match).
_TAG_ARG_FUNCS: "frozenset[str]" = frozenset({
    "entities_within", "entities_in_area", "entities_in_cone",
    "entities_in_rect", "entities_in_zone", "entities_at",
    "visible_entities", "entities_in_cells",
})

# The changes after which a formula's zone grants settle (#136): a zone's
# cells or grants, a unit arriving, leaving, dying or coming back.
_GRANT_SETTLE_FUNCS: "frozenset[str]" = frozenset({
    "create_zone", "delete_zone", "zone_add_cell", "zone_remove_cell",
    "zone_fill", "zone_shift", "zone_spawn", "zone_anchor", "zone_unanchor",
    "zone_grant", "zone_ungrant", "zone_place", "zone_move", "zone_step",
    "zone_grow", "zone_shrink",
    "summon", "summon_near", "summon_from", "summon_template",
    "summon_template_near", "summon_template_in", "stamp_prefab",
    "remove_entity", "kill",
    "revive", "transform", "replace_form", "revert", "mount", "dismount",
    "switch_slot",
    "damage_part", "damage_spread", "void_add", "void_remove",
    "part_attach", "part_detach", "part_remove",
})
_MAP_ARG_FUNCS: "frozenset[str]" = _MAP_CELL_RESULT_FUNCS | frozenset({
    "tile_get", "tile_has", "tile_set", "tile_del", "tile_clear", "tile_keys",
    "tile_place", "tile_template_of", "tile_tags", "tile_has_tag",
    "tile_facing", "tile_face", "fire_tile_hook", "cell_entity", "entities_at", "zones_at",
    "entities_in_area", "entities_in_cone", "entities_in_rect",
    "entities_in_line_ignorelos", "entities_on_los", "entities_in_line_until",
    "cell_opaque", "cell_blocked", "in_bounds", "grid_width", "grid_height",
    "team_sees_cell", "team_sees_cell_rangeonly", "team_sees_cell_losonly",
    "can_see", "can_see_rangeonly", "can_see_losonly", "has_los",
    "is_void", "void_add", "void_remove", "zone_place",
    "create_zone", "zone_add_cell", "zone_fill",
    "entities_in_cells", "corpses_within", "fits_at",
    "reveal_cells", "reveal_clear",
})
assert _MAP_ARG_FUNCS <= _TUPLE_FREE_FUNCS, (
    _MAP_ARG_FUNCS - _TUPLE_FREE_FUNCS)


# `return` typed in an expression (a condition, a `$()`), where it can't
# parse (#324).
_RETURN_WORD = re.compile(r"(^|[\s;:(])return\b")
_RETURN_IN_EXPRESSION = (
    "`return` belongs in a program (an action, a passive, a `!func`, a "
    "hook); a condition or `$()` is one expression, and its value is the "
    "result.")


def validate_arg_safe(src: str) -> None:
    """Validate a `$(...)` inline-argument expression: it must be a pure
    EXPRESSION (no assignments — guaranteed by eval-mode parsing) that calls
    ONLY read-only functions (ARG_SAFE_FUNC_NAMES). Raises FormulaError on a
    syntax error, a statement/assignment, or a call to a state-changing /
    unknown function. This is the strict gate that makes inline args safe."""
    try:
        tree = parse_formula(src, "eval")
    except SyntaxError as ex:
        if _RETURN_WORD.search(src):
            raise FormulaError(_RETURN_IN_EXPRESSION)
        # An assignment / statement in a $() arg lands here (eval mode rejects
        # them) — surface it as the "no mutation" rule, not a raw SyntaxError.
        raise _hinted(FormulaError(
            f"inline $() argument must be a read-only expression "
            f"(no assignments / statements): {ex.msg}"), src, "eval")
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fname = node.func.id
            if fname not in ARG_SAFE_FUNC_NAMES:
                if fname in ARG_MUTATING_MATCH_FUNCS:
                    raise FormulaError(
                        f"function '{fname}' changes game state and is banned "
                        f"in a $() inline argument (only read-only functions "
                        f"are allowed). 💡 To change the game, run it with "
                        f"`!eval`, or from an action's body.")
                if (fname not in _ALLOWED_FUNCS
                        and fname not in _MATCH_FUNC_NAMES
                        and function_ref_text(fname)):
                    raise FormulaError(f"No function '{fname}'. "
                                       f"{function_ref_text(fname)}")
                raise FormulaError(
                    f"function '{fname}' is not allowed in a $() inline "
                    f"argument (only read-only functions are; user-defined "
                    f"functions are excluded).")
        # A call whose target is anything other than a bare Name (e.g. an
        # attribute call) is already rejected by the main expression validator;
        # nothing in expression mode produces one, so no extra check is needed.


def program_is_read_only(src: str) -> bool:
    """Whether the program `src` can't change the match: every assignment
    binds a bare local and every call is a read-only function
    (ARG_SAFE_FUNC_NAMES, the `$()` test; a `!func` or a lambda helper may
    write). True when it doesn't parse (it can't run; the run reports
    why). `!eval`
    takes its rollback state only for a program that may write (X13)."""
    try:
        tree = parse_formula(normalize_body_source(src))
    except SyntaxError:
        return True     # it can't run, so it changes nothing
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            if not all(isinstance(t, ast.Name) or (
                    isinstance(t, (ast.Tuple, ast.List)) and all(
                        isinstance(e, ast.Name) for e in t.elts))
                       for t in node.targets):
                return False
        elif isinstance(node, ast.AugAssign):
            if not isinstance(node.target, ast.Name):
                return False
        elif isinstance(node, (ast.AnnAssign, ast.Delete)):
            return False
        elif isinstance(node, ast.Call):
            if not (isinstance(node.func, ast.Name)
                    and node.func.id in ARG_SAFE_FUNC_NAMES):
                return False
    return True


_ALLOWED_NODES: Tuple[type, ...] = (
    ast.Module, ast.Expression,
    ast.Expr, ast.Assign,
    # Control flow:
    #   If         -> if / elif / else statements (elif is encoded as else: If)
    #   Pass       -> empty bodies, e.g. `if cond: pass`
    #   IfExp      -> ternary  (value_a if cond else value_b)
    #   For        -> constrained for-loop (see _LOOPABLE_FUNCS and
    #                  _validate_for). The loop target may be a single
    #                  Name (entity id / scalar) or a Tuple of Names
    #                  (coord unpacking, e.g. `for (cx, cy) in
    #                  cells_in_burst(...)`).
    ast.If, ast.Pass,
    ast.For, ast.Tuple,
    ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.IfExp, ast.Compare,
    ast.Call, ast.keyword,
    # Attribute: outside action_mode the transformer rewrites every
    # entity[X].path Attribute into a __read/__write Call, so no
    # Attribute node survives to be validated. In action_mode the
    # transformer deliberately LEAVES source.<path>/args.<key>/
    # target.<x> Attribute chains in place for the SourceProxy/
    # ArgsProxy/raw-value runtime to handle, so the node type must
    # be in the allowed list for the validator's _ALLOWED_NODES
    # check to pass. Misuse outside action_mode is still rejected
    # at the transformer layer with a specific error.
    ast.Attribute,
    # Container literals — Dict and List. Needed for action bodies
    # that call use_action(..., args={'power': 3}) and for any
    # formula that wants to build small constant data on the fly.
    # The _validate_for loop iterable check still restricts loop
    # iterators to _LOOPABLE_FUNCS calls (or `target` in action
    # mode), so allowing List literals here doesn't let a GM
    # iterate `[1, 2, 3]` as a sneak path around the loop limit.
    ast.Dict, ast.List,
    ast.Name, ast.Constant, ast.Load, ast.Store,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow,
    ast.UAdd, ast.USub, ast.Not,
    ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
    # Membership tests. Useful as guards: `if "crit" in args:` for
    # action-arg presence, `if status_name in entity_status_names:`
    # in passives, etc. Read-only (no Python sandbox escape).
    ast.In, ast.NotIn,
    ast.And, ast.Or,
    # Loop control. _validate_tree allows them only inside a `for` body.
    ast.Break, ast.Continue,
    # A lambda, allowed only as the function argument of the higher-order
    # helpers (_HOF_FUNCS); _validate_tree refuses one anywhere else.
    ast.Lambda, ast.arguments, ast.arg,
    # `name := value` (#431): binds a local (a program's) or a name for the
    # one expression (a condition, a `$()`), never stored.
    ast.NamedExpr,
)

# Higher-order helpers: their second argument is a function, a `!func` name
# or a restricted lambda (one parameter, an expression body, validated like
# any formula). A lambda is legal ONLY there, so it can't be stored,
# assigned or returned.
_HOF_FUNCS: "frozenset[str]" = frozenset({"map_with", "filter_with", "sort_by"})


# Functions whose call result is a known list/tuple suitable for a
# formula for-loop. Keeping this explicit (rather than allowing any
# call) is a sandbox safety measure: a user-defined function could
# silently return a non-iterable and a `for` over it would crash at
# runtime; gating to known list-returning builtins keeps the validation
# pinned to "this loop can be iterated cheaply".
#
# All entries here MUST be functions defined elsewhere in this module
# (either in _ALLOWED_FUNCS or _MATCH_FUNC_NAMES). They return either
# string ids (entities_within / group_members) or coordinate tuples
# (cells_in_*). The for-loop target shape must match: a single Name for
# the id case, a 2-tuple of Names for the coord case.
_LOOPABLE_FUNCS: "frozenset[str]" = frozenset({
    "side_units", "usable_actions", "select", "shape_cells",
    "segment_cells", "cell_corners", "body_corners", "corner_lines",
    "maps", "map_var_keys", "inner_maps",
    "template_names", "template_layers", "schedules_of", "map_with",
    "filter_with", "sort_by",
    "prefab_names", "size_categories", "next_turns", "extra_turn_queue",
    "void_cells", "status_layers",
    "teams", "group_names", "entities_in_cells", "free_cells_near",
    "cells_connected", "cells_spread",
    "corpses_within", "reactions_picked_list", "actions_used_list",
    "range",
    "each",
    "keys",
    "values",
    "unique",
    "take", "drop", "slice", "remove_at", "insert_at", "reverse", "flatten",
    "zip", "parse_moves",
    "cells_union", "cells_minus", "cells_intersect", "items", "roll_dice",
    "shuffle",
    "team_members",
    "entities_at",
    "visible_entities",
    "entities_within",
    "chain_targets",
    "group_members",
    "cells_in_burst",
    "cells_in_line",
    "cells_in_cone",
    "cells_in_rect",
    "entities_in_line_ignorelos",
    "entities_on_los",
    "entities_in_line_until",
    "entities_in_cone",
    "entities_in_rect",
    "clip_cells",
    # Introspection / query helpers (PR: introspection primitives). All
    # return lists, so all are loopable.
    "status_names",
    "status_tags",
    "statuses_with_tag",
    "var_keys",
    "tile_keys",
    "entity_groups",
    "all_entities",
    "parts",
    "riders",
    "slot_riders",
    "entities_with_status",
    "entities_with_var",
    "entities_in_area",
    # Action introspection — returns a list of action names, loopable.
    "entity_actions",
    # An action's tags, and the statuses forbidding / blocking one.
    "action_tags_of", "action_forbidden_by", "immune_to_action",
    "unit_tags", "units_with_tag", "corpse_tags", "sprite_effects_of",
    "container_tags", "containers_with_tag", "team_tags", "map_tags",
    "maps_with_tag",
    # Corpse introspection — returns a list of corpse ids, loopable.
    "all_corpses",
    "corpse_status_names",
    # Zone queries — all return lists. zones_at / entity_zones /
    # zone_names yield zone-name strings; entities_in_zone yields entity
    # ids; zone_cells yields [x,y] pairs (loop with `for (cx,cy) in ...`).
    "zones_at",
    "entity_zones",
    "zone_names",
    "entities_in_zone",
    "zone_cells",
    "zone_keys",
    "zone_tags", "zones_with_tag", "tile_tags", "tiles_with_tag",
    # Footprint cells — a list of (x,y) pairs (loop with `for (cx,cy) in
    # footprint_cells(eid)`).
    "footprint_cells",
})


# --- evaluation context ------------------------------------------------------

# Identifier names that var hooks bind into the formula namespace. Stored as
# a module-level constant so both the validator (allowed-identifier check)
# and the namespace builder agree on the same list. Adding a new hook
# context binding means adding a name here AND making sure EvalCtx.extras
# (or its consumers) populates it.
HOOK_CONTEXT_NAMES: Tuple[str, ...] = (
    "changed_key",
    "old_value",
    "new_value",
    "hook_name",
    "intended_value",   # pre-clamp value the caller requested; same as
                        # new_value when no clamp engaged. Used for overheal
                        # tracking: intended_value - new_value gives the
                        # "lost" magnitude.
    "was_clamped",      # True iff new_value differs from intended_value
                        # because a clamp engaged. False if no clamp applied
                        # OR if the write used bypass_clamp at the command
                        # layer (bypassing was a deliberate choice, not a
                        # clamp engagement).
    "tile_x",           # The firing tile's x coordinate. Bound during
                        # tile-hook evaluation (on_enter / on_exit /
                        # on_stop); None elsewhere. Redundant with
                        # entity[self].x in on_enter / on_stop (entity
                        # is AT the tile) but distinct in on_exit
                        # (entity is still at the OLD coords during
                        # the hook — tile_x and entity[self].x happen
                        # to agree there too with the current "fire
                        # before move" timing, but the distinction
                        # matters if the hook moves the entity
                        # mid-fire via a future entity-tp formula).
    "tile_y",           # See tile_x.
    "this_hook_unit",   # #119: the data a tile or zone hook keeps for the
                        # unit it fires for (Entity.passive_data, keyed
                        # tile:<map>:<x>,<y> / zone:<name>), read and
                        # written by attribute; refused elsewhere.
    "tile_map",         # The map of the firing / tested tile (tile hooks,
                        # tile and corpse conditions). Unit-less map
                        # lookups in the formula default to it.
    "zone_map",         # The map of the firing / tested zone (zone hooks
                        # and conditions); a default like tile_map.
    "status_name",      # The status being ticked. Bound only during
                        # status_tick_formula evaluation (see
                        # status_tick_when / status_tick_formula rules
                        # and Match.fire_status_tick); None elsewhere.
    "removed_by",       # on_status_removed passives and a definition's
                        # on_removed hook: why the status left (expired,
                        # dispel, transfer, removes, zone (a granting
                        # zone let go, #136), transform, removed); None
                        # elsewhere.
    "block_reason",     # on_status_blocked (#389): immune, resisted,
                        # blocked_by, tag or part_immune; None elsewhere.
    "status_applier",   # on_status_blocked: who applied the status that
                        # didn't land (None when nobody is named).
    "status_level_tried",     # on_status_blocked: the level tried.
    "status_duration_tried",  # on_status_blocked: the duration tried
                              # (None = permanent).
    "record_holder",    # a modifier record's value / condition (W21): the
                        # unit holding it (None for match / map / team data)
    "template_name",    # on_template_applied / _removed (W22): the partial
    "template_path",    # the container's path ('' = the vars root)
    "template_add",     # a partial's on_give: given as a layer (`add`)
    "giver",            # a partial's on_give: the acting unit when an
                        # action body gave it, else None
    "applied_by",       # give, spawn, summon, clone, copy, move, stamp,
                        # write, resync, transform, replace, revert
    "transform_kind",   # on_transformed: transform, replace or revert;
                        # None elsewhere.
    "skip_status",      # on_turn_skipped: the status(es) whose skips_turn
                        # cost the unit its turn, sorted and comma-joined
                        # ("stunned" / "frozen, stunned"); None elsewhere.
    # Movement-event bindings. Bound only during on_entity_moved
    # firing (see Match.fire_entity_moved); None elsewhere. from_*
    # are the position the entity moved FROM, to_* are where it
    # ended up. For a stepwise move from (3,3) to (7,5), the hook
    # fires ONCE with from=(3,3), to=(7,5) — per-step observation is
    # via tile on_enter/on_exit.
    "from_x", "from_y", "to_x", "to_y",
    # Block conditions (tile / zone / corpse, #257): the direction of the
    # step entering the cell (None for a teleport, swap or placement);
    # from_x / from_y there are the cell that body cell steps from.
    "move_dir",
    # The maps of a move (on_entity_moved, on_entity_changed_map): equal
    # for an ordinary move.
    "from_map", "to_map",
    # The unit carrying the map a nested-map hook is about
    # (on_map_vehicle_moved, on_map_vehicle_death, the death effect and the
    # wreck formula).
    "map_vehicle",
    # Action-event bindings. Bound only during on_action_used firing
    # (see Match.fire_action_used); None elsewhere. action_name is
    # the bare action name; action_path is the full vars location
    # the action was loaded from.
    "action_name", "action_path",
    # The action's final tags (#234): on_action_* passives, the action's own
    # body and a status's `<field>_unless` restriction formulas.
    "action_tags",
    # `target` and `args` overlap with the action-mode body bindings,
    # but inside a passive (where action_mode is NOT enabled) they're
    # populated from EvalCtx.extras for the on_action_used firing —
    # so a passive can read `target` and `args` without enabling the
    # action-body sandbox. For passives observing any other hook
    # they default to None / empty dict.
    "target", "args",
    # The entity that USED the action. Bound during on_action_used
    # (where it equals `self`), on_action_used_on_target (where
    # `self` is the defender and `actor` is the user), and
    # on_action_failed (same as on_action_used). None elsewhere.
    # Lets target-side reactive passives reference the attacker
    # naturally: `entity[actor].team`, `is_hostile(actor, self)`,
    # `cmd("ent hp " + actor + " -3")` for retaliation.
    "actor",
    # Failure event bindings. Bound only during on_action_failed
    # firing. fail_reason is the GM-supplied tag from
    # fail(reason, msg) — "" for the single-arg fail(msg) form.
    # fail_message is the human-readable explanation. Together they
    # let reactive logic discriminate: "if fail_reason == 'cost'
    # and entity[self].mana < 5: status_add(self, 'exhausted')".
    "fail_reason", "fail_message",
    # Zone-hook binding. Bound during zone-hook evaluation (boundary
    # on_enter/on_exit/on_stop, per-cell on_cell_enter/on_cell_exit/
    # on_cell_stop, and the time hooks) to the firing zone's name; None
    # elsewhere. tile_x/tile_y carry the crossed/stepped cell for the
    # movement hooks (the entity's own .x/.y may differ for on_exit /
    # on_cell_exit, which fire pre-move). Lets a single shared hook
    # formula reference its zone generically: `zone_get(zone_name,
    # "gas.dmg")`, `zone_shift(zone_name, 1, 0)`.
    "zone_name",
    # Visibility binding. Bound during entity_visibility_condition
    # evaluation (Match.entity_visible_to) to the requesting channel's
    # POV team — the string team name a player channel renders from.
    # None when the view is omniscient (a host channel), though the
    # omniscient case short-circuits before the formula runs, so a
    # visibility formula in practice always sees a concrete team string.
    # `self` is the entity whose visibility is being tested. Lets a GM
    # write "hidden unless an ally sees it": `not status_has(self,
    # "invisible") or is_part_of_team(self, pov_team)`.
    "pov_team",
    # Bound during corpse_visibility_condition evaluation to the dead
    # entity's team value at death (the team_var on its snapshot; "" if
    # none). A corpse is a stored snapshot, not a live entity, so it has
    # no `self`/entity[X] — corpse_team + tile_x/tile_y are how a
    # visibility formula keys on it. None outside corpse-visibility.
    "corpse_team",
    # Bound during corpse_block_condition evaluation to the id of the
    # corpse occupying the cell (so the formula can read its frozen vars
    # via corpse_var(corpse_id, ...)); None elsewhere.
    "corpse_id",
    # Stat-modifier context. Bound when apply_mods / list_mods evaluate a
    # modifier's condition / value / tag formulas, to the related entities
    # the caller passed (each optional — unbound if not supplied). `self`
    # is always the modifier's owner. Lets a modifier read the other party:
    # "+25 vs undead" -> condition `entity[target].undead`.
    "attacker", "defender", "other",
    # Custom event bus. Bound during a custom-event handler's firing (a
    # passive whose `when` is 'event:<name>', fired by emit / !emit) to the
    # emitted event's name; None elsewhere. The event's payload is read with
    # the event_get / event_has functions (not a binding).
    "event_name",
    # Mounts / vehicles. `vehicle` and `rider` are entity ids (usable in
    # entity[vehicle] / entity[rider]); `slot` is the slot name string.
    # Bound during slot cost/condition evaluation (Match.can_mount etc.) —
    # `self` is the rider, `vehicle` the vehicle unit — and during a rider-triggered
    # vehicle/slot action body (both ids bound so the action can affect
    # either party regardless of the mount_action_actor setting). The
    # on_mounted / on_dismounted hooks bind `vehicle` + `slot`. None
    # elsewhere.
    "vehicle", "rider", "slot",
    # Watchers (#149): the firing watcher's name, and for a watcher a unit
    # holds where it came from (`unit`, `equipped.ring`, `status:poison`,
    # `team:red`); None elsewhere. Bound in its condition and effect.
    "watcher_name", "watcher_source",
    # Held passives (#411, #208): where a passive a status or an item holds
    # lives (`status:<name>` or the container's path, `equipped.ring`) and
    # the status it belongs to (None for an item's).
    "passive_source", "passive_status",
    # Extra turns (#224): True while the turn under way is an extra turn
    # (`!turn grant`, grant_turn), in every formula (its on_turn_*
    # passives, status ticks, tile / zone turn hooks, action bodies); False
    # during a regular turn.
    "extra_turn",
    # Typed modifier stacking (#640): a modifier_stack_groups pick formula
    # reads the group's records (each with its `result`) and the base.
    "stack_candidates", "stack_base",
    # Joiners (team turns): True in what fires for a unit joining the
    # acting side mid-turn (its on_turn_start passives, status ticks;
    # side_joiner_turn_start), False otherwise.
    "joined_turn",
    # Team turns (turn_mode team): the team whose side's turn is under way
    # (None for a teamless unit's side, between sides and outside team
    # mode); on_side_start / on_side_end bind it, every formula reads it.
    "side_team",
    # Moving zones (docs/terrain_design.md §4): `zone_moved` is True in the
    # hooks a zone moving onto or off a unit fires (False when the unit
    # moved); a zone's on_moved also binds zone_dx / zone_dy (the move)
    # and zone_covered (the units it covers now).
    "zone_moved", "zone_dx", "zone_dy", "zone_covered",
    # Growing and shrinking zones (#118): `grow` / `shrink` in the hooks a
    # zone_grow / zone_shrink fires on the units it covers or leaves.
    "zone_resized",
    # Arrival hooks (#557, arrival_fires_enter_hooks): True in the enter /
    # stop hooks a zone or a tile appearing under a unit fires on it.
    "zone_created", "tile_created",
    # Reactions (#36): the incoming action's locals as a reaction, the
    # incoming body and a reaction's condition see them (`incoming.damage`,
    # `incoming.cancel = True`); the units the action directly affects;
    # and the word `fail(refund)` reads (None outside an action body).
    "incoming", "affected", "refund",
    # The damage pipeline (#25): what a damage / healing step sees. The
    # unit bindings are attacker / defender (above) for damage and
    # healing_giver / healing_receiver for healing; `components` are the
    # components the step's filter matched (editable), the *_components
    # every one of the packet (read-only).
    "healing_giver", "healing_receiver",
    "damage_source", "damage_tags", "damage_components",
    "healing_source", "healing_tags", "healing_components",
    "components",
    # The packet's hooks (on_damage_* / on_healing_*): per pool, what the
    # steps decided and what the var moved; on_death's `killer`, the
    # dealer of the damage packet that killed (None otherwise).
    "damage_taken", "damage_lost", "healing_received", "healing_gained",
    "killer",
    "death_cause",      # on_death / on_kill / on_part_destroyed (#515):
                        # the source of what killed the unit (a packet's
                        # `status:burn`, `action:actions.fireball`,
                        # `zone:fire`, `tile:3,4`, a GM's own text; the
                        # action a body's own write or kill() ran), else
                        # None.
    # on_kill (#387): the unit killed; on_part_destroyed (#388): the part
    # and the part it hung from.
    "victim", "destroyed_part", "part_parent",
    # How the moving unit got there (#390): walk, tp, push, pull, swap,
    # carried, zone or map; bound in the movement hooks.
    "move_kind",
)


# #427: the HOOK_CONTEXT names each kind of fire site supplies (a passive
# on the hook, `event` for an event:<name> passive, `tile:<hook>` /
# `zone:<hook>` for a tile's / zone's own hook, `status_tick`, `watcher`).
# The binding lint reports a slot reading a name none of its kinds
# supplies; the regression under FCS_BINDINGS_CHECK=1 fails when a fire
# site supplies a name its entry lacks. Filled below.
HOOK_BINDINGS: Dict[str, frozenset] = {}


def _fill_hook_bindings() -> None:
    held = {"hook_name", "passive_source", "passive_status"}
    status_ev = {"status_name", "old_value", "new_value", "removed_by"}
    var_ev = {"changed_key", "old_value", "new_value", "intended_value",
              "was_clamped"}
    action_ev = {"action_name", "action_path", "action_tags", "actor",
                 "args", "target"}
    damage_ev = {"attacker", "defender", "damage_source", "damage_tags",
                 "damage_taken", "damage_lost", "damage_components"}
    healing_ev = {"healing_giver", "healing_receiver", "healing_source",
                  "healing_tags", "healing_received", "healing_gained",
                  "healing_components"}
    tile_side = {"tile_x", "tile_y", "tile_map", "move_kind"}
    zone_side = {"zone_name", "zone_map", "tile_x", "tile_y", "move_kind",
                 "zone_moved", "zone_resized"}
    passive = {
        "on_turn_start": set(), "on_turn_end": set(),
        "on_round_start": set(), "on_round_end": set(),
        "on_side_start": {"side_team"}, "on_side_end": {"side_team"},
        "on_turn_skipped": {"skip_status"},
        "on_entity_spawned": set(), "on_entity_despawned": set(),
        "on_revive": set(),
        "on_death": {"killer", "death_cause"},
        "on_kill": {"killer", "victim", "death_cause"},
        "on_part_destroyed": {"destroyed_part", "part_parent", "killer",
                              "death_cause"},
        "on_entity_moved": {"from_x", "from_y", "to_x", "to_y", "from_map",
                            "to_map", "move_kind"},
        "on_entity_step": {"from_x", "from_y", "to_x", "to_y",
                           "move_kind"},
        "on_entity_changed_map": {"from_map", "to_map"},
        "on_map_vehicle_moved": {"map_vehicle", "context_map"},
        "on_map_vehicle_death": {"map_vehicle", "context_map"},
        "on_mount_vehicle_death": {"vehicle", "slot"},
        "on_mounted": {"vehicle", "slot"},
        "on_dismounted": {"vehicle", "slot"},
        "on_action_used": action_ev,
        "on_action_used_on_target": action_ev,
        "on_action_failed": action_ev | {"fail_reason", "fail_message"},
        "on_damage_taken": damage_ev, "on_damage_dealt": damage_ev,
        "on_healing_received": healing_ev, "on_healing_given": healing_ev,
        "on_status_blocked": status_ev | {"block_reason", "status_applier",
                                          "status_level_tried",
                                          "status_duration_tried"},
        "on_template_applied": {"template_name", "template_path",
                                "applied_by", "removed_by", "old_value",
                                "new_value"},
        "on_template_removed": {"template_name", "template_path",
                                "applied_by", "removed_by", "old_value",
                                "new_value"},
        "on_transformed": {"transform_kind"},
        "on_tile_entered": tile_side, "on_tile_exited": tile_side,
        "on_tile_stopped": tile_side,
        "on_zone_entered": zone_side, "on_zone_exited": zone_side,
        "on_zone_stopped": zone_side,
        "event": {"event_name", "target"},
    }
    for hook in ("on_status_added", "on_status_removed", "on_status_changed",
                 "on_status_suppressed", "on_status_resumed"):
        passive[hook] = set(status_ev)
    for hook in ("on_var_changed", "on_var_created", "on_var_removed",
                 "on_var_write_attempt", "on_var_written"):
        passive[hook] = set(var_ev)
    for hook, names in passive.items():
        HOOK_BINDINGS[hook] = frozenset(names | held)
    tile = {"hook_name", "tile_x", "tile_y", "tile_map", "move_kind",
            "this_hook_unit"}
    for hook in ("on_enter", "on_exit", "on_stop", "on_expire",
                 "on_turn_start", "on_turn_end", "on_round_start",
                 "on_round_end"):
        HOOK_BINDINGS["tile:" + hook] = frozenset(
            tile | ({"tile_created"} if hook in ("on_enter", "on_stop")
                    else set()))
    zone = {"hook_name", "zone_name", "zone_map", "tile_x", "tile_y",
            "move_kind", "this_hook_unit"}
    moving = {"zone_moved", "zone_resized"}
    for hook in ("on_enter", "on_exit", "on_stop", "on_cell_enter",
                 "on_cell_exit", "on_cell_stop"):
        HOOK_BINDINGS["zone:" + hook] = frozenset(
            zone | moving | ({"zone_created"}
                             if hook in ("on_enter", "on_stop",
                                         "on_cell_enter", "on_cell_stop")
                             else set()))
    HOOK_BINDINGS["zone:on_moved"] = frozenset(
        zone | moving | {"move_dir", "zone_dx", "zone_dy", "zone_covered"})
    for hook in ("on_expire", "on_turn_start", "on_turn_end",
                 "on_round_start", "on_round_end"):
        HOOK_BINDINGS["zone:" + hook] = frozenset(zone)
    HOOK_BINDINGS["zone:event"] = frozenset(zone | {"event_name", "target"})
    HOOK_BINDINGS["status_tick"] = frozenset({"status_name"})
    HOOK_BINDINGS["watcher"] = frozenset({"watcher_name",
                                          "watcher_source"})


_fill_hook_bindings()

# Names every formula reads meaningfully wherever it runs (the namespace
# computes them when no fire site passes them).
ALWAYS_BOUND: frozenset = frozenset({"extra_turn", "joined_turn",
                                     "side_team"})


def hook_bindings(kind: str) -> Optional[frozenset]:
    """The names `kind`'s fire sites supply (HOOK_BINDINGS), or None for a
    kind the table doesn't know."""
    return HOOK_BINDINGS.get(kind)

# Entity-id sentinel identifiers. Inside `entity[X]` these get
# special-cased by the transformer; as bare identifiers they bind to
# the actual entity id string at namespace build time (or to None when
# unbound). Letting them appear bare lets a formula write
# `status_set(self, status_name, "remaining", 0)` instead of the more
# verbose `status_set(self_id(), ...)`.
_ENTITY_TOKEN_NAMES: Tuple[str, ...] = ("self", "this", "current", "parent")

# Under turn_mode team a whole side acts, so no unit is "the one whose turn
# it is" (docs/team_turns_design.md §6), as rounds are no concept under ATB.
_TEAM_THIS_TEXT = (
    "`{token}` names no unit while a side or a group extra turn acts "
    "(turn_mode team, #653): several units hold the turn. Read "
    "side_units() (the units taking it) or current_team(); a unit taking "
    "an extra turn of its own is `this` again.")


class _TeamSideToken:
    """A bare `this` / `current` while a side acts under turn_mode team:
    any use of it refuses with the team-mode message (L104)."""
    __slots__ = ("token",)

    def __init__(self, token: str) -> None:
        object.__setattr__(self, "token", token)

    def _refuse(self, *a: Any, **k: Any) -> Any:
        raise FormulaError(_TEAM_THIS_TEXT.format(
            token=object.__getattribute__(self, "token")))

    __str__ = __repr__ = __format__ = __bool__ = __hash__ = _refuse
    __eq__ = __ne__ = __lt__ = __le__ = __gt__ = __ge__ = _refuse
    __add__ = __radd__ = __contains__ = __iter__ = __len__ = _refuse

    def __getattr__(self, name: str) -> Any:
        self._refuse()


def _team_side_acts(match: Any) -> bool:
    """Whether a side holds the turn under turn_mode team (no extra turn)."""
    return (match is not None
            and (getattr(match, "rules", {}).get("turn_mode") == "team"
                 or bool(getattr(match, "extra_group", False)))
            and getattr(match, "extra_turn", None) is None)


@dataclass
class EvalCtx:
    """Bindings exposed to a formula during evaluation.

    Always available:
      this    — entity whose turn it currently is (or None if unbound)
      target  — entity bound to `self` in this frame (or None if unbound)

    Var-hook-specific (populated only when firing on_var_*):
      extras  — dict of additional identifier bindings. Currently the var
                hooks populate {changed_key, old_value, new_value, hook_name}.
                Identifiers in HOOK_CONTEXT_NAMES that aren't in extras are
                bound to None in the namespace, so a formula using them in
                a non-var-hook context sees None (and probably errors at
                comparison time, which is a useful failure mode — better
                than a parse error that surprises the GM).
    """
    this: Optional[str] = None
    target: Optional[str] = None
    extras: Optional[Dict[str, Any]] = None
    # Back-reference to the Match, set by the engine at the top of each
    # eval so resolve_who can dereference the `parent` token (which needs
    # to read the contextual entity's `part_of`). None for callers that
    # never use `parent`.
    match: Optional[Any] = None

    def resolve_who(self, token: Any) -> str:
        if token in ("this", "current"):
            if not self.this:
                if _team_side_acts(self.match):
                    raise FormulaError(_TEAM_THIS_TEXT.format(token=token))
                raise FormulaError(
                    f"'{token}' is unbound (no current entity in turn order)."
                )
            return self.this
        if token == "self":
            if not self.target:
                raise FormulaError("'self' is unbound in this context.")
            return self.target
        if token == "parent":
            # The parent of the contextual entity (self; never the turn
            # unit). Used by a body part's passives / actions to reach the
            # whole creature: entity[parent].hp.
            base = self.target
            if not base:
                raise FormulaError("'parent' is unbound in this context.")
            if self.match is None:
                raise FormulaError("'parent' cannot be resolved here.")
            e = self.match.entities.get(base)
            if e is None or not e.part_of:
                raise FormulaError(
                    f"'{base}' has no parent (it is not a body part)."
                )
            return e.part_of
        # Anything else is treated as a literal entity id. For the dynamic
        # entity[<expr>] form the expression is evaluated at runtime and
        # its (already-computed) value lands here — guard against a
        # non-string so entity[5] / entity[some_dict] fail clearly rather
        # than as a downstream "entity not found".
        if not isinstance(token, str):
            raise FormulaError(
                f"entity[...] index must be an entity id string, got "
                f"{type(token).__name__}."
            )
        return token


# --- AST flattening / rewriting ---------------------------------------------

# Identifier names the action body language reserves on top of plain
# formula. The validator and transformer treat these specially when
# action_mode is True; the runtime binds them in the eval namespace.
#   source / args / target  — bindings (proxies for source/args,
#                              raw value for target)
#   cmd / fail               — callables (added to _ACTION_BUILTINS
#                              and allowed as Call targets)
_ACTION_BINDING_NAMES = frozenset({"source", "args", "target",
                                   # A reaction's own target and args
                                   # (`!react <eid> <reaction> <target>
                                   # k=v`); `target` / `args` are the
                                   # incoming action's there (#36).
                                   "reaction_target", "reaction_args",
                                   # The action's own data (#22).
                                   "this_action",
                                   # The zone granting it (#338).
                                   "source_zone"})


def _is_python_dunder(name: str) -> bool:
    """True for a Python-internal `__x__` attribute name (dunder on BOTH
    sides). Engine-reserved entity vars are LEADING-dunder only
    (`__follows`, `__segment`, `__part_located`, `__cell_stackable`, ...),
    so this predicate targets Python internals exclusively and never blocks
    a legitimate var read."""
    return (isinstance(name, str) and len(name) > 4
            and name.startswith("__") and name.endswith("__"))
# cmd/fail plus the mid-body choice prompts (choose, choose_number,
# choose_many, choose_split). They are supplied as action_bindings by the runner (action-mode only).
# How the validator words a call to a function that isn't there; a store that
# may come before its `!func` turns it into a ⚠️.
UNKNOWN_FUNC_RE = re.compile(r"No function '(\w+)' \(")
_CHOICE_FUNCS = ("choose", "choose_number", "choose_many", "choose_split")
_ACTION_BUILTINS = frozenset({"cmd", "fail", *_CHOICE_FUNCS,
                              # Reactions (#36): a unit's copy of the
                              # incoming action's locals, and a before
                              # half's target swap.
                              "incoming_of", "redirect"})
# Attribute chains rooted at these bindings resolve at runtime in every
# formula mode (a reaction's condition reads `incoming.taken`).
_ANY_MODE_ATTR_ROOTS = frozenset({"incoming", "this_hook_unit"})
# Of those, the names a program outside actions may assign by attribute
# (`this_hook_unit.done = True`, #119).
_ANY_MODE_WRITE_ROOTS = frozenset({"this_hook_unit"})


def _attr_root_name(node: ast.AST) -> Optional[str]:
    """The Name at the root of an attribute chain, None when it isn't one."""
    while isinstance(node, ast.Attribute):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


class _UnboundHookUnit(DataProxy):
    """`this_hook_unit` outside a tile or zone hook fired for a unit."""

    __slots__ = ()
    _WHY = ("this_hook_unit is bound only in a tile or zone hook fired for "
            "a unit")

    def __getattr__(self, attr: str) -> Any:
        if attr.startswith("_"):
            raise AttributeError(attr)
        raise FormulaError(self._WHY + ".")

    def __setattr__(self, attr: str, value: Any) -> None:
        raise FormulaError(self._WHY + ".")

    def proxy_get(self, key: str, default: Any = None) -> Any:
        raise FormulaError(self._WHY + ".")

    def whole(self) -> Dict[str, Any]:
        raise FormulaError(self._WHY + ".")

    def __repr__(self) -> str:
        return "None"

    __str__ = __repr__


_UNBOUND_HOOK_UNIT = _UnboundHookUnit()
# Names that are loopable in action mode WITHOUT being a Call. Lets
# `for x in target:` work for *_list target types. The runtime will
# error cleanly if the loop runs against a non-iterable (e.g. for a
# target=entity action where the GM iterates `target`).
_ACTION_LOOPABLE_NAMES = frozenset({"target", "affected", "components",
                                    "damage_components",
                                    "healing_components"})


def _collect_program_locals(tree: ast.AST,
                            known_funcs: "frozenset[str]" = frozenset(),
                            action_mode: bool = False) -> "frozenset[str]":
    """The bare-name locals a formula PROGRAM binds (every program, not only
    actions: a passive's or `!func`'s `dealt = base - armor`). A local
    lives until the formula ends and is never stored. It can't take the
    name of a function (built-in or the match's `!func`s), a hook or action
    binding, an entity token, `match` or `entity`: the formula reads those
    names as the engine's."""
    names = _collect_action_locals(tree)
    taken = (set(_ALLOWED_FUNCS) | set(_MATCH_FUNC_NAMES)
             | set(HOOK_CONTEXT_NAMES) | set(_ENTITY_TOKEN_NAMES)
             | {"match", "entity"} | set(known_funcs))
    if action_mode:
        taken |= set(_ACTION_BINDING_NAMES) | set(_ACTION_BUILTINS)
    for n in sorted(names):
        if n in taken:
            raise FormulaError(f"`{n}` can't be a local's name: formulas "
                               f"read it as a function or binding.")
    return names


def _collect_action_locals(tree: ast.AST) -> "frozenset[str]":
    """Pre-pass over an action body AST. Collects every bare Name
    that appears on the LHS of an Assign — those become the action's
    locals (Python `exec` binds them in the eval namespace; the
    validator needs to allow RHS references too). For-loop target
    names are handled separately by _validate_for.

    NOT a strict use-before-assign checker; treats every assigned
    name as in-scope throughout the program. Matches Python's "name
    resolution is function-wide" semantic, which is the natural
    expectation for a multi-statement body."""
    locals_set: set = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                names = ([tgt] if isinstance(tgt, ast.Name) else
                         [e for e in tgt.elts if isinstance(e, ast.Name)]
                         if isinstance(tgt, (ast.Tuple, ast.List)) else [])
                for nm in names:
                    if nm.id == _AUG_TMP or nm.id in _AUG_TMPS:
                        continue
                    _check_binding_name(nm.id, "a local")
                    locals_set.add(nm.id)
        elif (isinstance(node, ast.NamedExpr)
              and isinstance(node.target, ast.Name)
              and node.target.id not in _ENGINE_HELPER_NAMES):
            # `name := value` (#431) binds a local too.
            _check_binding_name(node.target.id, "a local")
            locals_set.add(node.target.id)
    return frozenset(locals_set)


# Lowercase spellings of the constants, as commands, rules and `!find` write
# them: a formula reads `true` / `false` / `none` as True / False / None,
# so the three can't name a local, a loop variable or a unit.
LOWERCASE_CONSTANTS = {"true": True, "false": False, "none": None}


class _LowercaseConstants(ast.NodeTransformer):
    def visit_Name(self, node: ast.Name) -> ast.AST:
        if node.id in LOWERCASE_CONSTANTS and isinstance(node.ctx, ast.Load):
            return ast.copy_location(
                ast.Constant(value=LOWERCASE_CONSTANTS[node.id]), node)
        return node


# Where a `!func` body ending on an if / else keeps the value of the
# branch that ran (Y5).
_FN_RESULT = "__fn_result"


def _branch_results(node: ast.If) -> None:
    """Rewrite each branch of `node` (elif chains and an if ending a
    branch included) so a trailing expression is stored in _FN_RESULT."""
    for branch in (node.body, node.orelse):
        if not branch:
            continue
        last = branch[-1]
        if isinstance(last, ast.Expr):
            branch[-1] = ast.copy_location(ast.Assign(
                targets=[ast.Name(id=_FN_RESULT, ctx=ast.Store())],
                value=last.value), last)
        elif isinstance(last, ast.If):
            _branch_results(last)


# The functions whose text argument has {name} fields, with its place.
_TEXT_FIELD_FUNCS: Dict[str, Tuple[int, str]] = {
    "say": (0, "text"), "print": (0, "text"), "say_to": (1, "text"),
    "fmt": (0, "template")}
# Those whose text is shown too, but takes no values beside it: a field in a
# text written out in the call is filled as say() fills it, one nothing
# answers to stays as typed (`fail('{self} has no ammo')` printed the
# braces). `fail`'s text is its last argument (fail(reason, message)).
_FILLED_TEXT_FUNCS: Dict[str, Tuple[int, str]] = {
    "fail": (-1, "message"), "log": (0, "message"),
    **{k: (0, "prompt") for k in _CHOICE_FUNCS},
    "declare_winner": (1, "reason")}
_FILL_MARK = "__text"

# A unit's own words before a dot in a field: `{self.hp}` is
# `{entity[self].hp}`, as say_format and the message formats read it.
_FIELD_UNIT_WORDS = frozenset({"self", "this", "current", "parent"})


def _field_formula(inner: str) -> Optional[Tuple[ast.expr, str, int]]:
    """A `{...}` field that is a formula (`entity[self].hp`, `n + 1`,
    `match.gold:>4`): (its expression, its format spec, where the
    expression starts in it). None for a plain name or number, which the
    text's own fields are, and for what is neither."""
    if _FMT_NAME.match(inner) or re.match(r"\s*\d+(?:\[|\.[A-Za-z_])", inner):
        return None             # ({0[key]}, {0.attr}: Python's own format)
    head, colon, spec = inner.rpartition(":")
    for src, sp in ((inner, ""), (head, spec if colon else "")):
        text = src.strip()
        if not text or (sp and not _FMT_SPEC.match(sp)):
            continue
        try:
            expr = ast.parse(text, mode="eval").body
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
        for node in ast.walk(expr):
            root = getattr(node, "value", None)
            if isinstance(node, ast.Attribute) and isinstance(root, ast.Name) \
                    and root.id in _FIELD_UNIT_WORDS:
                node.value = ast.copy_location(ast.Subscript(
                    value=ast.copy_location(
                        ast.Name(id="entity", ctx=ast.Load()), root),
                    slice=root, ctx=ast.Load()), root)
        return expr, sp, len(src) - len(src.lstrip())
    return None


def _with_fields(name: str, fn: Any, fill: Any) -> Any:
    """`fn`, a function of _FILLED_TEXT_FUNCS, filling the fields of a text
    written out in its call first (`fill`: _fill_text)."""
    i, param = _FILLED_TEXT_FUNCS[name]

    @functools.wraps(fn)
    def filled(*args: Any, **kwargs: Any) -> Any:
        if kwargs.pop(_FILL_MARK, False):
            fields = {k: kwargs.pop(k) for k in list(kwargs)
                      if k.startswith("__f")}
            if param in kwargs:
                kwargs[param] = fill(name, kwargs[param], fields)
            else:
                at = (i if i >= 0 else max(
                    (j for j, a in enumerate(args) if type(a) is str),
                    default=len(args)))
                args = tuple(fill(name, a, fields) if j == at else a
                             for j, a in enumerate(args))
        return fn(*args, **kwargs)
    return filled


# The engine's names for the tests of `A if test else B` texts, one each
# (_lazy_fields).
_TEXT_TMPS = tuple(f"__when{i}" for i in range(100))


def _lazy_fields(tree: ast.AST) -> None:
    """The fields of `say('{entity[u].hp} left' if u else 'nobody')` are
    worked out only when their text is the one picked: the test is kept in
    an engine name, and a field's formula reads it first."""
    tmps = iter(_TEXT_TMPS)
    named: Dict[int, str] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for kw in node.keywords:
            tests = kw.__dict__.pop("_when", None)
            if not tests:
                continue
            parts: List[ast.expr] = []
            for pick, yes in tests:
                name = named.get(id(pick))
                if name is None:
                    name = next(tmps, None)
                    if name is None:
                        raise FormulaError(
                            f"more than {len(_TEXT_TMPS)} texts picked by "
                            f"`a if test else b` with formulas in their "
                            f"braces in one formula.")
                    named[id(pick)] = name
                    pick.test = ast.NamedExpr(
                        target=ast.Name(id=name, ctx=ast.Store()),
                        value=pick.test)
                ref: ast.expr = ast.Name(id=name, ctx=ast.Load())
                parts.append(ref if yes
                             else ast.UnaryOp(op=ast.Not(), operand=ref))
            kw.value = ast.IfExp(
                test=(parts[0] if len(parts) == 1
                      else ast.BoolOp(op=ast.And(), values=parts)),
                body=kw.value, orelse=ast.Constant(value=""))


def _expand_text_fields(tree: ast.AST, src: str) -> None:
    """Formulas in the braces of a literal say() / print() / say_to() /
    fmt() text (`say('{self} is down to {entity[self].hp}')`) become named
    arguments of the call, in place, so every check and every reader of the
    tree sees them as the formulas they are. Their positions are those in
    `src`, or the text's own when it holds escapes before them. A text that
    has fields and goes to a function of _FILLED_TEXT_FUNCS marks its call
    (_FILL_MARK), whose wrapper fills them."""
    starts = [0] + [i + 1 for i, c in enumerate(src) if c == "\n"]

    def at(line: int, col: int) -> int:
        if line > len(starts):
            return len(src)
        end = starts[line] - 1 if line < len(starts) else len(src)
        row = src[starts[line - 1]:end]
        return starts[line - 1] + len(
            row.encode("utf-8")[:col].decode("utf-8", "ignore"))
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)):
            continue
        fills = node.func.id in _FILLED_TEXT_FUNCS
        if not fills and node.func.id not in _TEXT_FIELD_FUNCS:
            continue
        i, name = (_FILLED_TEXT_FUNCS if fills
                   else _TEXT_FIELD_FUNCS)[node.func.id]
        args = ([a for a in node.args
                 if not (isinstance(a, ast.Name) and a.id == "refund")]
                if i < 0 else node.args)
        arg = args[i] if len(args) > i and args else next(
            (k.value for k in node.keywords if k.arg == name), None)
        todo: List[Any] = [(arg, ())]
        texts: List[Tuple[ast.Constant, Tuple[Any, ...]]] = []
        while todo:
            x, when = todo.pop()
            if isinstance(x, ast.BinOp) and isinstance(x.op, ast.Add):
                todo += [(x.right, when), (x.left, when)]
            elif isinstance(x, ast.IfExp):
                todo += [(x.orelse, when + ((x, False),)),
                         (x.body, when + ((x, True),))]
            elif isinstance(x, ast.Constant) and isinstance(x.value, str):
                texts.append((x, when))
        n = 0
        named = False
        for c, when in texts:
            named = named or bool(_text_fields(c.value))
            out, pos = [], 0
            cursor = at(c.lineno, c.col_offset)
            stop = at(c.end_lineno, c.end_col_offset)
            for mo in _FMT_FIELD.finditer(c.value):
                got = _field_formula(mo.group(1)) \
                    if mo.group(1) is not None else None
                if got is None:
                    continue
                expr, spec, lead = got
                key = f"__f{n}"
                n += 1
                out += [c.value[pos:mo.start()], "{", key,
                        f":{spec}" if spec else "", "}"]
                pos = mo.end()
                p = src.find(mo.group(0), cursor, stop)
                if p >= 0:
                    cursor = p + len(mo.group(0))
                    p += 1 + lead
                    line = src.count("\n", 0, p) + 1
                    col = len(src[starts[line - 1]:p].encode("utf-8"))
                for x in ast.walk(expr):
                    if not hasattr(x, "lineno"):
                        continue
                    if p >= 0:
                        x.col_offset += col if x.lineno == 1 else 0
                        x.end_col_offset += col if x.end_lineno == 1 else 0
                        x.lineno += line - 1
                        x.end_lineno += line - 1
                    else:
                        ast.copy_location(x, c)
                kw = ast.copy_location(ast.keyword(arg=key, value=expr), expr)
                if when:
                    setattr(kw, "_when", when)
                node.keywords.append(kw)
            if out:
                c.value = "".join(out) + c.value[pos:]
        if fills and (n or named):
            node.keywords.append(ast.copy_location(ast.keyword(
                arg=_FILL_MARK, value=ast.copy_location(
                    ast.Constant(value=True), node)), node))


def parse_formula(src: str, mode: str = "exec") -> Any:
    """`ast.parse` for formula text, with the formulas in the braces of its
    literal texts read (_expand_text_fields). Every parse of a formula that
    looks at its calls or names goes through here: what only the running
    formula saw could slip past a check."""
    tree = ast.parse(src, mode=mode)
    if "{" in src:
        _expand_text_fields(tree, src)
    return tree


def _refuse_engine_names(tree: ast.AST) -> None:
    """Refuse a `__` name a formula's SOURCE reads. The entity-access
    transformer injects calls to the engine's own helpers (`__read`,
    `__write`, `__safe_add`, ...) and the validator allows those names, so
    one typed in the source would pass as theirs (a "read-only" condition
    calling `__write`). Run on the parsed source before the transformer;
    binding such a name is refused by _check_binding_name."""
    for node in ast.walk(tree):
        if (isinstance(node, ast.Name) and node.id.startswith("__")
                and isinstance(node.ctx, ast.Load)):
            raise FormulaError(f"`{node.id}` isn't a name a formula can use "
                               f"(names starting with `__` are the "
                               f"engine's).")
    _lazy_fields(tree)
    # Every parse path passes here first, so the constants' lowercase
    # spellings are rewritten here too (in place: the root is never a Name).
    _LowercaseConstants().visit(tree)
    # And the language's sugar (#349 / #351 / #352): `-=`, read
    # subscripts and f-strings become forms the transformer and the
    # validator already know.
    _SugarTransformer(frozenset(
        n.id for n in ast.walk(tree) if isinstance(n, ast.Name)
        and isinstance(n.ctx, ast.Store))).visit(tree)
    # A keyword a built-in's documentation names becomes the code's own
    # parameter (#528; the table is built once at import).
    if DOC_KEYWORDS:
        _DocKeywords().visit(tree)
    ast.fix_missing_locations(tree)


# The engine's own names a transformed formula calls or binds (the user's
# source can't name them, _refuse_engine_names): the validator lets them
# through.
_AUG_TMP = "__aug"
# The same for the indexes of `T[i][j] += v`, one each.
_AUG_TMPS = tuple(f"__aug{i}" for i in range(1, 9))
_ENGINE_HELPER_NAMES = frozenset({
    "__at", "__put", "__bind_put", *_AUG_TMPS,
    "__read", "__write", "__read_match", "__write_match", "__loop_tick",
    "__index", "__fstr", "__fval", "__return", "__attr", "__set_attr",
    _AUG_TMP, *_TEXT_TMPS})


def _simple_who(node: ast.AST) -> bool:
    """An entity[...] index that reads the same twice: a name or a
    constant."""
    return isinstance(node, (ast.Name, ast.Constant))


class _SugarTransformer(ast.NodeTransformer):
    """Rewrites the formula language's conveniences into its core forms,
    before any check runs:
    - `T op= V` (#349) into `T = T op V` for every target an assignment
      takes (a local, entity[x].path, match.path, an action binding's
      attribute); an entity[...] index that isn't a name or a constant is
      evaluated once (bound to an engine temp by `:=`), so
      `entity[pick(units)].hp -= 5` hits one unit. The read refuses a var
      the unit lacks, as any read does.
    - `x[i]` (#351) into `__index(x, i)`, a miss refused; `entity[...]`
      keeps its meaning.
    - `T[i].n = v` (user call) into a write of T, the place before the
      first index: `T = __at([i, 'n'], v)` for a var, a match var or a
      binding's data (the writer finds the path, _place_write), `xs =
      __put(xs, [i], v)` for a local, `__bind_put` for a binding.
    - f"..." (#352) into `__fstr(...)` with each field `__fval(value,
      spec)`, the spec limited as fmt()'s."""

    def __init__(self, bound: "frozenset[str]" = frozenset()):
        # The names the formula assigns whole: locals, whatever binding
        # has the name elsewhere (`args` in a passive).
        self.bound = bound

    def _index_write(self, node: ast.stmt, target: ast.AST,
                     value: ast.AST) -> ast.AST:
        """`target = value` where the target has an index below its root
        (_indexed_target); `value` is visited already."""
        base, steps = _indexed_target(target)
        steps = [self.visit(x) for x in steps]
        if isinstance(base, ast.Name):
            if (base.id in HOOK_CONTEXT_NAMES
                    or base.id in _ACTION_BINDING_NAMES
                    or base.id in _ANY_MODE_ATTR_ROOTS) \
                    and base.id not in self.bound:
                return ast.copy_location(ast.Expr(value=ast.Call(
                    func=ast.Name(id="__bind_put", ctx=ast.Load()),
                    args=[ast.Name(id=base.id, ctx=ast.Load()),
                          ast.Constant(value=base.id),
                          ast.List(elts=steps, ctx=ast.Load()), value],
                    keywords=[])), node)
            new = ast.Call(
                func=ast.Name(id="__put", ctx=ast.Load()),
                args=[ast.Name(id=base.id, ctx=ast.Load()),
                      ast.List(elts=steps, ctx=ast.Load()), value],
                keywords=[])
            store: ast.AST = ast.Name(id=base.id, ctx=ast.Store())
        elif isinstance(base, ast.Attribute):
            base.ctx = ast.Store()
            store = self.visit(base)
            new = ast.Call(func=ast.Name(id="__at", ctx=ast.Load()),
                           args=[ast.List(elts=steps, ctx=ast.Load()), value],
                           keywords=[])
        elif _entity_subscript(base):
            raise FormulaError(_BARE_ENTITY_TEXT)
        else:
            raise FormulaError(
                "`x[i] = value` writes into a local, a var "
                "(`entity[u].bag[0].n`, `match.cards[c]`) or what a binding "
                "holds, never into a function's result: put that in a local "
                "first.")
        return ast.copy_location(ast.Assign(
            targets=[store], value=ast.copy_location(new, node)), node)

    def visit_Assign(self, node: ast.Assign) -> ast.AST:
        if len(node.targets) == 1 and _indexed_target(node.targets[0]):
            return self._index_write(node, node.targets[0],
                                     self.visit(node.value))
        self.generic_visit(node)
        return node

    def visit_AugAssign(self, node: ast.AugAssign) -> ast.AST:
        node.value = self.visit(node.value)
        t = node.target
        if _indexed_target(t):
            # Each index that isn't a name or a constant is worked out once
            # (the load reads the temp the store's list binds).
            load = copy.deepcopy(t)
            temps = iter(_AUG_TMPS)
            cs, cl = t, load
            while isinstance(cs, (ast.Attribute, ast.Subscript)):
                if isinstance(cs, ast.Subscript) \
                        and not isinstance(cs.slice, ast.Slice) \
                        and not _simple_who(cs.slice):
                    tmp = next(temps, None)
                    if tmp is None:
                        raise FormulaError(
                            f"Too many worked-out indexes in one target "
                            f"(at most {len(_AUG_TMPS)}); put them in "
                            f"locals first.")
                    cs.slice = ast.NamedExpr(
                        target=ast.Name(id=tmp, ctx=ast.Store()),
                        value=cs.slice)
                    cl.slice = ast.Name(id=tmp, ctx=ast.Load())
                cs, cl = cs.value, cl.value
            for n in ast.walk(load):
                if hasattr(n, "ctx"):
                    n.ctx = ast.Load()
            value = ast.copy_location(ast.BinOp(
                left=self.visit(load), op=node.op, right=node.value), node)
            return self._index_write(node, t, value)
        if isinstance(t, ast.Name):
            store, load = t, ast.Name(id=t.id, ctx=ast.Load())
        elif isinstance(t, ast.Attribute):
            store = t
            load = copy.deepcopy(t)
            # The chain's root: an entity[...] index read twice is bound
            # once.
            cur_s, cur_l = store, load
            while isinstance(cur_s, ast.Attribute):
                cur_s, cur_l = cur_s.value, cur_l.value
            if _entity_subscript(cur_s) and not _simple_who(cur_s.slice):
                cur_s.slice = ast.NamedExpr(
                    target=ast.Name(id=_AUG_TMP, ctx=ast.Store()),
                    value=cur_s.slice)
                cur_l.slice = ast.Name(id=_AUG_TMP, ctx=ast.Load())
            for n in ast.walk(load):
                if hasattr(n, "ctx"):
                    n.ctx = ast.Load()
            load = self.visit(load)
            store = self.visit(store)
        else:
            raise FormulaError(
                f"`{type(t).__name__}` can't take an augmented assignment "
                f"(+=, -=, ...): assign a local, entity[x].path or "
                f"match.path.")
        value = ast.BinOp(left=load, op=node.op, right=node.value)
        return ast.copy_location(
            ast.Assign(targets=[store], value=ast.copy_location(value, node)),
            node)

    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        """`x is None`, `x is not True`: the comparison with `==` / `!=`
        (`is` between two values stays refused: a var read is a copy)."""
        self.generic_visit(node)
        if any(isinstance(op, (ast.Is, ast.IsNot)) for op in node.ops):
            sides = [node.left] + list(node.comparators)
            node.ops = [
                (ast.Eq() if isinstance(op, ast.Is) else ast.NotEq())
                if isinstance(op, (ast.Is, ast.IsNot)) and any(
                    isinstance(x, ast.Constant)
                    and (x.value is None or isinstance(x.value, bool))
                    for x in sides[i:i + 2]) else op
                for i, op in enumerate(node.ops)]
        return node

    def visit_Return(self, node: ast.Return) -> ast.AST:
        # #324: `return value` ends the program with that value
        # (_ReturnSignal, caught where the program runs); `return fail` is
        # the return-shaped fail() of an action (user call).
        v = node.value
        if isinstance(v, ast.Name) and v.id == "fail":
            call = ast.Call(func=ast.Name(id="fail", ctx=ast.Load()),
                            args=[], keywords=[])
        else:
            call = ast.Call(func=ast.Name(id="__return", ctx=ast.Load()),
                            args=[self.visit(v) if v is not None
                                  else ast.Constant(value=None)],
                            keywords=[])
        return ast.copy_location(ast.Expr(value=call), node)

    def visit_Subscript(self, node: ast.Subscript) -> ast.AST:
        if _entity_subscript(node):
            node.slice = self.visit(node.slice)
            return node
        if not isinstance(node.ctx, ast.Load):
            raise FormulaError(
                "`x[i] = value` is a line of its own: one target, `=` or "
                "`+=`.")
        _one_index(node)
        return ast.copy_location(ast.Call(
            func=ast.Name(id="__index", ctx=ast.Load()),
            args=[self.visit(node.value), self.visit(node.slice)],
            keywords=[]), node)

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        # `match.cards[c].cost`: a key of what an index gave, read as
        # `[...]['cost']` is (a write: _index_write).
        node.value = self.visit(node.value)
        v = node.value
        if not (isinstance(v, ast.Call) and isinstance(v.func, ast.Name)
                and v.func.id == "__index"):
            return node
        if not isinstance(node.ctx, ast.Load):
            raise FormulaError(
                "`x[i].key = value` is a line of its own: one target, `=` "
                "or `+=`.")
        return ast.copy_location(ast.Call(
            func=ast.Name(id="__index", ctx=ast.Load()),
            args=[v, ast.Constant(value=node.attr)], keywords=[]), node)

    def visit_JoinedStr(self, node: ast.JoinedStr) -> ast.AST:
        parts: List[ast.AST] = []
        for v in node.values:
            if isinstance(v, ast.Constant):
                parts.append(v)
                continue
            if not isinstance(v, ast.FormattedValue):
                raise FormulaError("This f-string part isn't supported.")
            if v.conversion not in (-1, ord("s")):
                raise FormulaError(
                    "An f-string field can't take !r or !a (or `=`); write "
                    "{value} or {value:spec}.")
            spec = ""
            if v.format_spec is not None:
                fs = v.format_spec
                if not (isinstance(fs, ast.JoinedStr) and all(
                        isinstance(p, ast.Constant) for p in fs.values)):
                    raise FormulaError(
                        "An f-string format spec is written out, not "
                        "computed ({x:>5}, not {x:>{w}}).")
                spec = "".join(str(p.value) for p in fs.values)
                if not _FMT_SPEC.match(spec):
                    raise FormulaError(
                        f"f-string: unsupported format spec '{spec}' (an "
                        f"alignment <, > or ^, a sign, a width of up to 3 "
                        f"digits, a precision of up to 2 and a type d, f, "
                        f"e, g, % or s).")
            parts.append(ast.copy_location(ast.Call(
                func=ast.Name(id="__fval", ctx=ast.Load()),
                args=[self.visit(v.value), ast.Constant(value=spec)],
                keywords=[]), v))
        return ast.copy_location(ast.Call(
            func=ast.Name(id="__fstr", ctx=ast.Load()), args=parts,
            keywords=[]), node)


def _one_index(node: ast.Subscript) -> None:
    if isinstance(node.slice, ast.Slice):
        raise FormulaError(
            "A subscript takes one index or key; for a part of a list "
            "use slice(items, start, end) (or take / drop).")


def _indexed_target(t: ast.AST) -> Optional[Tuple[ast.AST, List[ast.AST]]]:
    """An assignment's target holding an index below its root: the place
    before the first index and the indexes / keys after it. None for any
    other target (a name, `entity[x].a.b`, `match.a`)."""
    steps: List[ast.AST] = []
    base, cut, cur = None, 0, t
    while isinstance(cur, (ast.Attribute, ast.Subscript)):
        if isinstance(cur, ast.Subscript):
            if _entity_subscript(cur):
                break
            _one_index(cur)
            steps.append(cur.slice)
            base, cut = cur.value, len(steps)
        else:
            steps.append(ast.copy_location(ast.Constant(value=cur.attr),
                                           cur))
        cur = cur.value
    if base is None:
        return None
    return base, list(reversed(steps[:cut]))


def _entity_subscript(node: ast.AST) -> bool:
    return (isinstance(node, ast.Subscript)
            and isinstance(node.value, ast.Name)
            and node.value.id == "entity")


def _check_binding_name(name: str, what: str) -> None:
    """Refuse a `__`-prefixed name for a formula binding (a local, a loop
    variable). The namespace is the formula's globals too, so binding
    `__builtins__` (or an engine helper like `__read`) would replace it."""
    if name.startswith("__"):
        raise FormulaError(f"`{name}` can't be {what}'s name (names starting "
                           f"with `__` are the engine's).")
    if name in LOWERCASE_CONSTANTS:
        raise FormulaError(f"`{name}` can't be {what}'s name: formulas read "
                           f"it as {LOWERCASE_CONSTANTS[name]}.")


_BARE_ENTITY_TEXT = (
    "entity[X] needs the var after it: `entity[X].hp`. With a default for a "
    "unit that lacks it: `var_get(X, 'hp', 0)`; with its name held in a "
    "local (`entity[X][stat]`): `var_get(X, stat)`; the unit itself is `X`.")


class _EntityAccessTransformer(ast.NodeTransformer):
    """Rewrites entity[X].path reads/writes into __read/__write helper calls.

    The index X in entity[X] may be:
      - a special token (self / this / current)   -> resolved at runtime
      - a bare identifier that is a known function parameter -> evaluated
        at runtime (the parameter's value is the entity id)
      - any other bare identifier                 -> a LITERAL entity id
        (backward compatible: entity[rogue] means the entity with id
        "rogue")
      - a string literal                          -> a literal entity id
      - any other expression (a call, an entity read, arithmetic on
        strings, ...)                             -> evaluated at runtime

    `known_params` is the set of identifiers that should be treated as
    runtime variables rather than literal ids. It is non-empty only when
    transforming a user-defined function body (the function's params);
    for top-level formulas it is empty, so bare identifiers stay literal
    and existing formulas are unaffected.
    """

    def __init__(self, known_params: "frozenset[str]" = frozenset(),
                 action_mode: bool = False, locals_ok: bool = False,
                 attr_roots: "frozenset[str]" = frozenset()):
        self.known_params = known_params
        # Names whose attribute chains resolve at runtime outside action
        # mode too (a reaction's condition reads `source.<path>`, Y7).
        self.attr_roots = attr_roots
        # A program (passive, tick, `!func`, watcher effect, hook) binds
        # bare-name locals like an action: `dealt = base - armor`
        # (_collect_program_locals put every one in known_params).
        self.locals_ok = locals_ok
        # When True, three extra patterns are allowed and left
        # un-rewritten (the runtime namespace handles them):
        #   - bare Name = expr   (Python binds in the eval ns; the
        #     pre-pass added all such names to known_params for the
        #     validator)
        #   - source.<path>      (SourceProxy.__getattr__ at runtime)
        #   - source.<path> = v  (SourceProxy.__setattr__ at runtime)
        #   - args.<key>         (ArgsProxy.__getattr__ at runtime)
        # All four are rejected outside action_mode for safety.
        self.action_mode = action_mode

    def _who_arg(self, slice_node: ast.AST) -> ast.AST:
        """Return the AST expression to use as the `who` argument of
        __read / __write for an entity[...] index."""
        if isinstance(slice_node, ast.Index):  # py<=3.8 wrapper, defensive
            slice_node = slice_node.value
        if isinstance(slice_node, ast.Name):
            if slice_node.id == _AUG_TMP or slice_node.id in _AUG_TMPS:
                # The index an augmented assignment bound once (#349).
                return ast.Name(id=slice_node.id, ctx=ast.Load())
            if slice_node.id in _ENTITY_TOKEN_NAMES:
                # Special token (self/this/current/parent) — pass the token
                # string; resolve_who maps it to a concrete entity id.
                return ast.Constant(value=slice_node.id)
            if slice_node.id in self.known_params:
                # Dynamic: the parameter's bound value is the entity id.
                return ast.Name(id=slice_node.id, ctx=ast.Load())
            if self.action_mode and slice_node.id in _ACTION_BINDING_NAMES:
                # In action mode, `entity[target]` resolves at runtime
                # against whatever the runner bound `target` to (the
                # eid for target=entity actions; a list for entity_list;
                # etc.). Treat it like a known_param — emit the bare
                # Name so Python's namespace lookup runs.
                return ast.Name(id=slice_node.id, ctx=ast.Load())
            if slice_node.id in HOOK_CONTEXT_NAMES:
                # Hook context bindings (actor / target / etc.) are
                # populated from EvalCtx.extras into the eval namespace.
                # Inside `entity[X]` they MUST be evaluated dynamically,
                # not frozen to the literal token name — otherwise
                # `entity[actor].hp` reads the (nonexistent) entity
                # whose id is the string "actor" instead of dereferencing
                # the binding. The validator already accepts these
                # names; this just makes the subscript path agree.
                return ast.Name(id=slice_node.id, ctx=ast.Load())
            # Bare identifier -> literal entity id (backward compatible).
            return ast.Constant(value=slice_node.id)
        if isinstance(slice_node, ast.Constant) and isinstance(slice_node.value, str):
            return ast.Constant(value=slice_node.value)
        if (isinstance(slice_node, ast.Constant)
                and type(slice_node.value) is int and slice_node.value >= 0):
            # A digits-only id (`entity[123]`) is that id as text.
            return ast.Constant(value=str(slice_node.value))
        # Any other expression -> dynamic. Recursively transform it so it
        # may itself contain entity[...] reads / function calls, then use
        # its runtime value as the entity id.
        return self.visit(slice_node)

    def _flatten(self, node: ast.AST) -> Optional[Tuple[ast.AST, List[str]]]:
        """Recognize entity[X].a.b.c and return (who_arg_ast, ['a','b','c'])
        or None if `node` isn't such a chain."""
        parts: List[str] = []
        cur = node
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
        if (isinstance(cur, ast.Subscript)
                and isinstance(cur.value, ast.Name)
                and cur.value.id == "entity"):
            who_arg = self._who_arg(cur.slice)
            parts.reverse()
            return who_arg, parts
        return None

    def _match_root_path(self, node: ast.AST) -> Optional[str]:
        """If `node` is an Attribute chain rooted at the reserved Name
        `match` (the match-level var root), return the dotted path below
        it (e.g. `match.weather.kind` -> "weather.kind"). Returns None
        for a bare `match` Name or any chain not rooted at `match`.
        Works in every formula mode — match vars are global state, not an
        action-only binding — so this is checked before the entity[...]
        and action-passthrough branches."""
        parts: List[str] = []
        cur = node
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
        if isinstance(cur, ast.Name) and cur.id == "match" and parts:
            parts.reverse()
            return ".".join(parts)
        return None

    def _is_action_attr_passthrough(self, node: ast.AST) -> bool:
        """In action mode, ANY Attribute chain whose root is a bare
        Name is left un-rewritten so Python's runtime attribute
        resolution handles it. This covers:
          - the engine-bound proxies (source/args/target)
          - for-loop loop variables that bind to Coord proxies
            (target=location_list) or any user object exposing
            __getattr__
          - locals the GM assigned earlier in the body
        The validator's identifier check still runs on the root Name,
        so `nonexistent.x` still errors as 'Unknown identifier' at
        validation time. Runtime errors (missing attribute on a
        bound value) surface cleanly through the runner's exception
        handler."""
        if not self.action_mode:
            root = node
            while isinstance(root, ast.Attribute):
                root = root.value
            if not (isinstance(root, ast.Name)
                    and (root.id in _ANY_MODE_ATTR_ROOTS
                         or root.id in self.attr_roots)):
                return False
        cur = node
        while isinstance(cur, ast.Attribute):
            # Python DUNDER attributes are never a legitimate GM read and are
            # the standard introspection escape hatch: `self.__class__` (self
            # binds to a plain str id) yields a live type object, and
            # `.__bases__` / `.__subclasses__` / `.__globals__` walk from there
            # into Python internals. Calling them is already blocked (a Call's
            # func must be a bare Name), so this is not RCE — but the OBJECTS
            # can be assigned into entity vars, which breaks JSON
            # serialization and makes the match unsaveable. Reject the whole
            # chain at validation time. The pattern is deliberately `__x__`
            # (dunder on BOTH sides): engine-reserved vars are leading-dunder
            # only (__follows, __segment, __part_located, ...), so a legitimate
            # `source.__follows` still resolves.
            if _is_python_dunder(cur.attr):
                raise FormulaError(
                    f"Attribute '{cur.attr}' is not allowed — Python "
                    f"dunder attributes are blocked in action bodies.")
            # One leading underscore names an engine object's own slot
            # (`source._entity`, `this_action._match`, `incoming._m`),
            # which leads to the live Match past every store check (F25).
            # Engine vars are `__x` and pass; a GM key starting with one
            # underscore is read with get(x, '_key').
            if cur.attr.startswith("_") and not cur.attr.startswith("__"):
                raise FormulaError(
                    f"Attribute '{cur.attr}' is not allowed: a name with "
                    f"one leading underscore is the engine's own; read a "
                    f"key of that name with get(x, '{cur.attr}').")
            cur = cur.value
        # `incoming_of(eid).damage` (#36): a reaction's copy, read and
        # written by attribute like `incoming`.
        return isinstance(cur, ast.Name) or (
            self.action_mode and isinstance(cur, ast.Call)
            and isinstance(cur.func, ast.Name)
            and cur.func.id == "incoming_of")

    def _attr_parts(self, node: ast.AST) -> Tuple[ast.AST, str, List[str]]:
        """A passthrough chain's root (an `incoming_of(...)` call's
        arguments transformed), its text and the names after it."""
        names: List[str] = []
        cur = node
        while isinstance(cur, ast.Attribute):
            names.append(cur.attr)
            cur = cur.value
        names.reverse()
        if isinstance(cur, ast.Call):
            return self.visit(cur), "incoming_of(...)", names
        assert isinstance(cur, ast.Name)
        return ast.Name(id=cur.id, ctx=ast.Load()), cur.id, names

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        # match.<path> read — rewrite to __read_match("path"). Checked
        # before entity[...] and the action-mode attribute passthrough so
        # the reserved `match` root resolves uniformly in every mode.
        mpath = self._match_root_path(node)
        if mpath is not None:
            return ast.copy_location(
                ast.Call(
                    func=ast.Name(id="__read_match", ctx=ast.Load()),
                    args=[ast.Constant(value=mpath)],
                    keywords=[],
                ),
                node,
            )
        flat = self._flatten(node)
        if flat is None:
            # In action mode, any Attribute chain rooted at a bare
            # Name is delegated to Python's runtime attribute resolu-
            # tion: the engine bindings (source/args/target), the
            # for-loop Coord proxies, and any local the GM bound
            # earlier all surface through this same path. A dict on the
            # way is read by key (`source.stats.range`), and a miss says
            # what stood there (_attr_read).
            if self._is_action_attr_passthrough(node):
                root, text, names = self._attr_parts(node)
                return ast.copy_location(ast.Call(
                    func=ast.Name(id="__attr", ctx=ast.Load()),
                    args=[root, ast.Constant(value=text)]
                    + [ast.Constant(value=n) for n in names],
                    keywords=[]), node)
            raise FormulaError("Attribute access is only allowed on entity[X].path.")
        who_arg, parts = flat
        if not parts:
            raise FormulaError(_BARE_ENTITY_TEXT)
        return ast.copy_location(
            ast.Call(
                func=ast.Name(id="__read", ctx=ast.Load()),
                args=[who_arg, ast.Constant(value=".".join(parts))],
                keywords=[],
            ),
            node,
        )

    def visit_Assign(self, node: ast.Assign) -> ast.AST:
        # Transform RHS (may itself contain entity[X].path reads).
        node.value = self.visit(node.value)
        if len(node.targets) != 1:
            raise FormulaError("Chained assignment (a = b = ...) is not "
                               "supported; write one line per name.")
        target = node.targets[0]
        if isinstance(target, (ast.Tuple, ast.List)):
            # Destructuring (#350): `x, y = nearest_cell(...)` binds plain
            # locals, in a program.
            if not (self.locals_ok or self.action_mode) or not all(
                    isinstance(e, ast.Name) for e in target.elts):
                raise FormulaError(
                    "Unpacking (a, b = ...) binds plain local names only.")
            return node
        # match.<path> = value — rewrite to __write_match("path", value).
        # Checked first so the reserved root works in every mode and isn't
        # captured by the action-mode bare-Name local rule below.
        mpath = self._match_root_path(target)
        if mpath is not None:
            call = ast.Call(
                func=ast.Name(id="__write_match", ctx=ast.Load()),
                args=[ast.Constant(value=mpath), node.value],
                keywords=[],
            )
            return ast.copy_location(ast.Expr(value=call), node)
        if isinstance(target, ast.Name) and target.id == "match":
            raise FormulaError(
                "'match' is a reserved formula root; assign to "
                "match.<path> (e.g. match.alarm = 3), not bare 'match'."
            )
        # In action_mode three extra Assign target shapes are allowed:
        #   1. bare Name = expr        -> local binding (Python's eval
        #      namespace handles it; pre-pass added the name to
        #      known_params so RHS reads validate too)
        #   2. <any-bare-name>.attr = expr -> Python setattr on the
        #      bound value. Covers source/args/target/coord loop vars
        #      uniformly.
        if isinstance(target, ast.Name) and (self.action_mode
                                             or self.locals_ok):
            return node
        def set_attr() -> ast.AST:
            root, text, names = self._attr_parts(target)
            return ast.copy_location(ast.Expr(value=ast.Call(
                func=ast.Name(id="__set_attr", ctx=ast.Load()),
                args=[node.value, root, ast.Constant(value=text),
                      ast.Constant(value=".".join(names))],
                keywords=[])), node)
        if self.action_mode:
            if isinstance(target, ast.Attribute) and self._is_action_attr_passthrough(target):
                return set_attr()
        elif isinstance(target, ast.Attribute) \
                and (self.attr_roots
                     or _attr_root_name(target) in _ANY_MODE_WRITE_ROOTS) \
                and self._is_action_attr_passthrough(target):
            # A name bound by attribute outside actions (a passive's
            # this_passive, #10): setattr on the bound proxy.
            return set_attr()
        flat = self._flatten(target)
        if flat is None:
            raise FormulaError("Assignment target must be entity[X].path.")
        who_arg, parts = flat
        if not parts:
            raise FormulaError(_BARE_ENTITY_TEXT)
        call = ast.Call(
            func=ast.Name(id="__write", ctx=ast.Load()),
            args=[who_arg,
                  ast.Constant(value=".".join(parts)),
                  node.value],
            keywords=[],
        )
        return ast.copy_location(ast.Expr(value=call), node)

    def visit_Subscript(self, node: ast.Subscript) -> ast.AST:
        # A bare entity[X] without .attribute (the sugar pass made every
        # other subscript an __index read).
        if isinstance(node.value, ast.Name) and node.value.id == "entity":
            raise FormulaError(_BARE_ENTITY_TEXT)
        raise FormulaError("Subscripting is not allowed (only entity[X].path).")

    def visit_Lambda(self, node: ast.Lambda) -> ast.AST:
        # A lambda's parameters are dynamic identifiers in its body, like
        # loop variables (`lambda u: entity[u].hp`). The validator decides
        # where a lambda may appear.
        names = frozenset(a.arg for a in node.args.args)
        saved = self.known_params
        self.known_params = saved | names
        try:
            node.body = self.visit(node.body)
        finally:
            self.known_params = saved
        return node

    def visit_For(self, node: ast.For) -> ast.AST:
        # Treat for-loop target variables as dynamic identifiers inside
        # the body, so `entity[<loop_var>]` resolves at runtime to the
        # loop iteration's value (an entity id) instead of being
        # frozen to the literal token name. The validator separately
        # checks the iterable's shape — here we only need to extend
        # self.known_params for the body traversal and restore it after.
        # We also inject a `__loop_tick()` call as the FIRST statement
        # in the body so the runtime can enforce the formula_loop_limit
        # rule — the engine raises FormulaError once total iterations
        # across all loops in this evaluation exceed the limit.
        node.iter = self.visit(node.iter)
        loop_vars = set()
        if isinstance(node.target, ast.Name):
            loop_vars.add(node.target.id)
        elif isinstance(node.target, ast.Tuple):
            for elt in node.target.elts:
                if isinstance(elt, ast.Name):
                    loop_vars.add(elt.id)
        saved = self.known_params
        self.known_params = saved | frozenset(loop_vars)
        try:
            new_body = [self.visit(stmt) for stmt in node.body]
        finally:
            self.known_params = saved
        tick_call = ast.Expr(value=ast.Call(
            func=ast.Name(id="__loop_tick", ctx=ast.Load()),
            args=[], keywords=[],
        ))
        ast.copy_location(tick_call, node)
        ast.copy_location(tick_call.value, node)
        node.body = [tick_call] + new_body
        return node


def _for_target_names(target: ast.AST) -> List[str]:
    """Extract the loop-variable names from a `for` target. Allowed
    shapes: a single Name (`for eid in ...`), or a 2-Tuple of Names
    (`for (cx, cy) in cells_in_burst(...)`). Anything else (nested
    tuples, starred targets, attribute targets) is rejected — the
    sandbox keeps loop targets to plain bindings."""
    if isinstance(target, ast.Name):
        _check_binding_name(target.id, "a loop variable")
        return [target.id]
    if isinstance(target, ast.Tuple):
        names = []
        for elt in target.elts:
            if not isinstance(elt, ast.Name):
                raise FormulaError(
                    "for-loop target tuple must contain only plain names "
                    "(e.g. `for (cx, cy) in cells_in_burst(...)`)."
                )
            _check_binding_name(elt.id, "a loop variable")
            names.append(elt.id)
        if not names:
            raise FormulaError(
                "for-loop target tuple cannot be empty."
            )
        return names
    raise FormulaError(
        "for-loop target must be a name or a tuple of names "
        "(e.g. `for eid in entities_within(...)` or "
        "`for (cx, cy) in cells_in_burst(...)`)."
    )


def _validate_for(
    node: ast.For, *, action_mode: bool = False,
) -> Tuple[List[str], "frozenset[str]"]:
    """Verify a For node's iterable is a Call to a _LOOPABLE_FUNCS name,
    and return the loop variable names. The caller augments
    known_params with these names before recursing into the body.

    When action_mode is True, the iterable may also be a bare Name in
    _ACTION_LOOPABLE_NAMES (currently just `target`) — that lets
    `for eid in target:` work cleanly when the action's target_type
    is entity_list / location_list. Iterating a non-list target at
    runtime is a clean Python TypeError that surfaces as a
    FormulaError."""
    if node.orelse:
        # `for ... else:` is supported by Python but its semantics
        # ("else runs unless break") are surprising in a sandboxed
        # context where there's no break. Reject up front.
        raise FormulaError(
            "for-loop `else:` clause is not supported."
        )
    it = node.iter
    is_loopable_call = (
        isinstance(it, ast.Call)
        and isinstance(it.func, ast.Name)
        and it.func.id in _LOOPABLE_FUNCS
    )
    is_action_loopable_name = (
        action_mode
        and isinstance(it, ast.Name)
        and it.id in _ACTION_LOOPABLE_NAMES
    )
    if not (is_loopable_call or is_action_loopable_name):
        # The common fix first (Y10: the whole function list buried it).
        if action_mode:
            extras = ", ".join(f"`{n}`" for n in
                               sorted(_ACTION_LOOPABLE_NAMES))
            extra_msg = f", or {extras} in an action"
        else:
            extra_msg = ""
        # A var read is rewritten by now (`__read(...)`): name no engine
        # helper.
        shown = ast.unparse(it)
        what = "that value" if "__" in shown else f"`{shown}`"
        raise FormulaError(
            f"can't loop over {what}: to loop over a list "
            f"or a dict's keys, use `for x in each(...)`. A loop takes a "
            f"direct call to a loopable function (`range(n)`, "
            f"`each(...)`, `entities_within(...)`, ...{extra_msg}); "
            f"`!help functions loopable` lists them all."
        )
    names = _for_target_names(node.target)
    return names, frozenset(names)


def _validate_tree(
    tree: ast.AST,
    known_funcs: "frozenset[str]" = frozenset(),
    known_params: "frozenset[str]" = frozenset(),
    action_mode: bool = False,
) -> None:
    """Walk the (already-transformed) AST and reject anything outside the
    sandbox whitelist.

    known_funcs   names callable as user-defined formula functions. The
                  engine passes the current match's function registry so
                  a formula calling a defined function validates; an
                  undefined name still errors.
    known_params  identifier names that are legal as plain values in this
                  scope. Used for function-body parameters AND for-loop
                  target variables; both extend the in-scope identifier
                  set the same way.
    action_mode   when True, three extra identifier sets are allowed:
                  _ACTION_BINDING_NAMES (source/args/target) as plain
                  Names, and _ACTION_BUILTINS (cmd/fail) as Call
                  targets. Also relaxes _validate_for to accept
                  `for x in target:` for *_list target types.
    """
    # Action-mode allowances expressed as extra membership tests in
    # the identifier and call whitelists. Centralized here so each
    # check site stays readable.
    extra_names = _ACTION_BINDING_NAMES if action_mode else frozenset()
    extra_calls = _ACTION_BUILTINS if action_mode else frozenset()

    def _check_node(n: ast.AST, scope_params: "frozenset[str]") -> None:
        if not isinstance(n, _ALLOWED_NODES):
            raise FormulaError(f"Disallowed syntax: {type(n).__name__}")
        if isinstance(n, ast.Name):
            if (n.id not in _ENGINE_HELPER_NAMES
                    and n.id not in _ALLOWED_FUNCS
                    and n.id not in _MATCH_FUNC_NAMES
                    and n.id not in HOOK_CONTEXT_NAMES
                    and n.id not in _ENTITY_TOKEN_NAMES
                    and n.id not in known_funcs
                    and n.id not in scope_params
                    and n.id not in extra_names
                    and n.id not in extra_calls):
                # Did-you-mean: the identifier surface is large (hook
                # context names, entity tokens, allowed funcs, match
                # funcs, scope params, user-defined functions) so a
                # typo-recovery hint is most of what tells the GM
                # whether they misspelled a builtin or a local param.
                import difflib as _difflib
                pool = (set(_ALLOWED_FUNCS) | set(_MATCH_FUNC_NAMES)
                        | set(HOOK_CONTEXT_NAMES) | set(_ENTITY_TOKEN_NAMES)
                        | set(known_funcs) | set(scope_params)
                        | set(extra_names) | set(extra_calls))
                hits = _difflib.get_close_matches(n.id, list(pool), n=3, cutoff=0.6)
                if hits:
                    suggestions = ", ".join(f"'{h}'" for h in hits)
                    raise FormulaError(
                        f"Unknown identifier '{n.id}'. Did you mean: {suggestions}?"
                    )
                raise FormulaError(f"Unknown identifier '{n.id}'.")
        if isinstance(n, ast.Call):
            if not isinstance(n.func, ast.Name):
                raise FormulaError("Only direct function calls are allowed.")
            fname = called_name(n)
            if (fname not in _ENGINE_HELPER_NAMES
                    and fname not in _ALLOWED_FUNCS
                    and fname not in _MATCH_FUNC_NAMES
                    and fname not in known_funcs
                    and fname not in extra_calls):
                pool = (set(_ALLOWED_FUNCS) | set(_MATCH_FUNC_NAMES)
                        | set(known_funcs) | set(extra_calls))
                if fname in _ACTION_BUILTINS:
                    raise FormulaError(
                        f"'{fname}' works in an action's own programs only."
                        + (" 💡 A function gives back a value its action "
                           "tests: `return False` here, `if not hit(self, "
                           "target): fail('no actions left')` in the "
                           "action's body." if fname == "fail" else
                           " 💡 Ask in the action's body and hand the answer "
                           "to the function as an argument."
                           if fname in _CHOICE_FUNCS else ""))
                ref = function_ref_text(fname)
                hits = [] if ref else near_functions(fname, pool)
                raise FormulaError(
                    f"No function '{fname}' (neither built in nor a `!func`)."
                    + (f" {ref}" if ref else "")
                    + (" Did you mean: " + ", ".join(
                        f"'{h}'" for h in hits) + "?" if hits else ""))

    def _walk(node: ast.AST, scope_params: "frozenset[str]",
              in_loop: bool = False) -> None:
        if isinstance(node, (ast.Break, ast.Continue)):
            if not in_loop:
                raise FormulaError(f"`{type(node).__name__.lower()}` is only "
                                   f"allowed inside a for-loop.")
            return
        if isinstance(node, (ast.Lambda, ast.arguments, ast.arg)):
            raise FormulaError(
                "A lambda is only allowed as the function argument of "
                + ", ".join(sorted(_HOF_FUNCS)) + ".")
        _check_node(node, scope_params)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in _HOF_FUNCS and len(node.args) >= 2
                and isinstance(node.args[1], ast.Lambda)):
            lam = node.args[1]
            a = lam.args
            if (a.posonlyargs or a.vararg or a.kwonlyargs or a.kwarg
                    or a.defaults or a.kw_defaults or len(a.args) != 1):
                raise FormulaError(
                    f"{node.func.id}: a lambda takes exactly one plain "
                    f"parameter (`lambda u: ...`).")
            pname = a.args[0].arg
            if pname.startswith("__") or pname == "entity" \
                    or pname in LOWERCASE_CONSTANTS \
                    or pname in _ALLOWED_FUNCS or pname in _MATCH_FUNC_NAMES:
                raise FormulaError(f"{node.func.id}: `{pname}` can't be a "
                                   f"lambda parameter name.")
            _walk(node.func, scope_params, in_loop)
            for i, arg in enumerate(node.args):
                if i != 1:
                    _walk(arg, scope_params, in_loop)
            for kw in node.keywords:
                _walk(kw, scope_params, in_loop)
            _walk(lam.body, scope_params | {pname})
            return
        if isinstance(node, ast.For):
            # Validate the iterable + target shape; recurse into the
            # body with the loop variables added to scope. The target
            # node itself does NOT need to be _check_node'd — its
            # Tuple/Name children are loop-binding shapes, not Loads.
            _walk(node.iter, scope_params, in_loop)
            _, loop_vars = _validate_for(node, action_mode=action_mode)
            body_scope = scope_params | loop_vars
            for stmt in node.body:
                _walk(stmt, body_scope, True)
            return
        for child in ast.iter_child_nodes(node):
            _walk(child, scope_params, in_loop)

    _walk(tree, known_params)


# --- variable-path helpers ---------------------------------------------------

def _get_path(d: Dict[str, Any], path: str) -> Any:
    keys = path.split(".")
    cur: Any = d
    for i, k in enumerate(keys):
        if not isinstance(cur, dict):
            raise FormulaError(
                f"Cannot read '{path}': '{'.'.join(keys[:i])}' is not a dict."
            )
        if k not in cur:
            raise FormulaError(f"Variable '{path}' is not defined.")
        cur = cur[k]
    return cur


def _set_path(d: Dict[str, Any], path: str, value: Any) -> None:
    check_store_path(path)
    keys = path.split(".")
    cur = d
    for k in keys[:-1]:
        node = cur.get(k)
        if not isinstance(node, dict):
            node = {}
            cur[k] = node
        cur = node
    cur[keys[-1]] = value


# Formula rules whose formulas read names by attribute (`source.ammo`), as
# an action's own formulas do: the action list note (W23).
RULE_ATTR_ROOTS: Dict[str, "frozenset[str]"] = {
    "action_list_note": frozenset({"source", "args"}),
    # Cooldowns (#22): the action's cooldown and its own data.
    "action_cooldown_start_formula": frozenset({"cooldown", "this_action"}),
    "action_cooldown_tick_formula": frozenset({"cooldown_left",
                                               "this_action"}),
    # Lifetimes (#117): the zone's or tile's count.
    "lifetime_tick_formula": frozenset({"expires_in"}),
}


# The formulas the running command checked to store them, as (text, mode,
# action_mode, known parameters), in two lists: those since its last reply
# and those before it. vtt_commands reads them when the command ends
# (formula_index.stored_notes).
STORED_FORMULAS: "contextvars.ContextVar[Optional[list]]" = \
    contextvars.ContextVar("fcs_stored_formulas", default=None)


def note_stored(src: Any, mode: str, action_mode: Any = False,
                params: Any = frozenset()) -> None:
    """Remember that the running command checked `src` to store it."""
    got = STORED_FORMULAS.get()
    if got is not None and isinstance(src, str) \
            and len(got[0]) + len(got[1]) < 500:
        got[0].append((src, mode, action_mode, frozenset(params)))


def validate_formula(
    src: str, *, mode: str = "exec",
    known_funcs: "frozenset[str]" = frozenset(),
    known_params: "frozenset[str]" = frozenset(),
    attr_roots: "frozenset[str]" = frozenset(),
) -> None:
    """Parse, transform, and validate a formula source string.

    Raises FormulaError on any syntactic or semantic problem. Useful for
    failing early when a passive (or formula function) is registered,
    rather than at fire/call time.

    mode: 'exec' for full program bodies (assignments and expressions),
          'eval' for pure expressions.
    known_funcs / known_params: forwarded to _validate_tree. Pass the
          match's defined-function names so a formula referencing a
          user function validates; pass a function's parameter names
          when validating that function's body.
    """
    FormulaEngine._prepare(src, mode, known_funcs=known_funcs,
                           known_params=known_params | attr_roots,
                           attr_roots=attr_roots)
    note_stored(src, mode, "attr" if attr_roots else False,
                known_params | attr_roots)


# --- engine ------------------------------------------------------------------


def _read_entity_path(e: Any, path: str) -> Any:
    """Read `path` on entity `e` the way `entity[X].path` does: a reserved
    var path (x / y / name) comes from the Entity's own field, anything else
    from its vars."""
    seg0 = path.split(".", 1)[0]
    if seg0 in RESERVED_VAR_PATHS:
        if "." in path:
            raise FormulaError(
                f"`{e.id}`.{seg0} is the entity's "
                f"{reserved_path_meaning(seg0)}, "
                f"which has no fields ('{path}').")
        return getattr(e, seg0)
    return _get_path(e.vars, path)

class FormulaEngine:
    """Parses and evaluates formulas against a Match."""

    def __init__(self, match):
        self._match = match
        # Current nesting depth of user-defined formula-function calls.
        # Bumped on entry to each call, restored on exit. Guards against
        # unbounded recursion blowing Python's stack — see the
        # formula_function_recursion_limit rule. A fresh engine is
        # created per hook fire / command, so this naturally starts at 0
        # for each top-level evaluation.
        self._fn_depth = 0
        # Entity ids whose vars or status were mutated during the current
        # top-level evaluation, in first-touch order. Reset at the start
        # of every eval_program / eval_expression. Surfaced via
        # `affected_entities` so the !eval command can report
        # "Affected: a, b, c" for a side-effecting formula that returns
        # no value (instead of a confusing "= None").
        self._affected_order: List[str] = []
        self._affected_set: set = set()
        # `!eval --trace` records this engine's own entity[x] / match reads
        # (the engine-side checks other engines run aren't the formula's).
        self.trace_reads = False
        # `!eval show` (#695): a working.Working noting the values the last
        # statement computes.
        self.working: Any = None

    def _note_affected(self, eid: str) -> None:
        if eid not in self._affected_set:
            self._affected_set.add(eid)
            self._affected_order.append(eid)

    @property
    def affected_entities(self) -> List[str]:
        return list(self._affected_order)

    def _reset_affected(self) -> None:
        self._affected_order = []
        self._affected_set = set()

    # ---- positional-var special-casing ------------------------------------
    # Names of the entity attributes that the formula engine treats as
    # first-class "vars" even though they live as dataclass fields on
    # Entity rather than inside entity.vars. Reads route to e.<name>;
    # writes are REJECTED with a FormulaError pointing the user at the
    # !ent tp command. The read side is "lazy intercept" — no vars
    # mirror, just a path-name special case in _read. The write side
    # was originally a per-axis tp() call, but that produces broken
    # results for any 2D move past another entity: writing x first
    # validates the (new_x, old_y) cell, which may be occupied even
    # when the actual intended destination (new_x, new_y) is free. To
    # avoid that edge case we punt on formula writes entirely until
    # the engine can validate full 2D destinations in one shot.
    # Read-only x/y also keeps the "rollback" question moot: there's
    # nothing to roll back if the write was never accepted.
    #
    # `name` joins x/y as a RESERVED var path (logic.RESERVED_VAR_PATHS):
    # `entity[x].name` reads the display name, and writes are refused with a
    # pointer at `!ent rename`. write_var refuses all three as var names, so
    # no GM var can shadow them.
    _POSITIONAL_PATHS = ("x", "y")

    def _read(self, who: str, path: str, ctx: EvalCtx) -> Any:
        eid = ctx.resolve_who(who)
        e = self._match.entities.get(eid)
        if e is None:
            raise FormulaError(f"Entity '{eid}' not found.")
        try:
            value = _read_entity_path(e, path)
        except FormulaError as err:
            err._read_of = (eid, path)
            raise
        if self.trace_reads and VAR_TRACE.get() is not None:
            record_trace("read", eid, path, new=value,
                         depth=self._match._var_event_depth)
        return value

    def _write(self, who: str, path: str, value: Any, ctx: EvalCtx) -> Any:
        """Route formula writes through Entity.write_var so var hooks fire.

        write_var returns log lines for any passives that matched the
        resulting events; we ignore them here because the formula engine
        has no place to surface them (the caller — _run_passive_safely or
        a command — doesn't have access). The events still fire and the
        passives still run; only the log lines are discarded. If a passive
        chain needs to surface logs, it should originate from a command
        path that captures them.

        Writes to "x" or "y" are rejected. See the comment on
        _POSITIONAL_PATHS — the per-axis tp() validation was unsound for
        any 2D move past another entity. Until the engine supports
        "validate destination then move" in a single check, the user
        should use the `!ent tp` command (or a movement-rule command)
        which already takes both coordinates at once.
        """
        eid = ctx.resolve_who(who)
        e = self._match.entities.get(eid)
        if e is None:
            raise FormulaError(f"Entity '{eid}' not found.")
        if path in self._POSITIONAL_PATHS:
            raise FormulaError(
                f"entity[{who}].{path} is read-only from formulas. "
                f"💡 Move a unit with `move_entity(<id>, x, y)` in a "
                f"formula, or `!ent tp <id> <x> <y>`: both check the "
                f"whole destination at once."
            )
        msg = reserved_var_path_error(path, f"entity[{who}].{path}")
        if msg:
            raise FormulaError(msg)
        # write_var does the diff + event firing + mutation in one shot.
        self._match.surface_log(e.write_var(path, value))
        # Track for the "Affected: a, b, c" command-layer summary.
        self._note_affected(eid)
        return value

    def _read_match(self, path: str) -> Any:
        """Read match-level var at dotted `path` (the `match.<path>`
        formula root). Raises FormulaError on a missing path — same
        contract as entity var reads, so `match.x = match.x + 1` requires
        x to already exist (initialize it first via `!match var set` or
        check with match_var_has)."""
        if self._match is None:
            raise FormulaError("match vars are unavailable in this context.")
        try:
            value = _get_path(self._match.vars, path)
        except FormulaError:
            if path.split(".")[0] in self._match.vars:
                raise
            raise FormulaError(
                f"The match has no var `{path.split('.')[0]}`: `!match var "
                f"set {path.split('.')[0]} <value>` makes it, and "
                f"`match_var_get('{path}', 0)` reads 0 while it is missing.")
        if self.trace_reads and VAR_TRACE.get() is not None:
            record_trace("read", "match", path, new=value,
                         depth=self._match._var_event_depth)
        return value

    def _write_match(self, path: str, value: Any) -> Any:
        """Write match-level var at dotted `path`. Plain storage — match
        vars don't fire var hooks (no per-entity owner). Returns the
        written value so it composes inside larger expressions."""
        if self._match is None:
            raise FormulaError("match vars are unavailable in this context.")
        try:
            check_no_value_ancestor(self._match.vars, path, "match var")
        except VTTError as ex:
            raise FormulaError(str(ex))
        if VAR_TRACE.get() is not None:
            try:
                prior = _get_path(self._match.vars, path)
            except FormulaError:
                prior = None
            record_trace("write", "match", path, prior, value,
                         depth=self._match._var_event_depth)
        try:
            return self._match.match_var_write(path, value)
        except VTTError as ex:
            raise FormulaError(str(ex))

    def _namespace(self, ctx: EvalCtx) -> Dict[str, Any]:
        """Build the safe namespace for evaluating a formula.

        Includes:
          - __read/__write (transformer-injected helpers)
          - The allowed built-in functions (min, max, etc.)
          - Hook context names (changed_key, old_value, new_value, hook_name,
            intended_value, was_clamped) bound from ctx.extras. Defaults:
            was_clamped -> False (boolean-meaningful default), all others
            -> None. Unconditional binding keeps the validator simple — a
            formula referencing changed_key in a non-var-hook context just
            sees None (or False).
          - Match-bound functions (group_*, self_id, current_id). These
            close over self._match and the provided ctx so the formula
            doesn't need to thread either through explicitly.
        """
        extras = ctx.extras or {}
        # Bounded for-loop counter. The transformer injects a
        # __loop_tick() call as the first statement in every loop body,
        # so this runs once per iteration across all loops in the
        # evaluation. Reset to 0 at the start of every top-level
        # eval_program / eval_expression call.
        loop_limit = int(self._match.rules.get("formula_loop_limit", 10000)) \
            if self._match else 10000
        self._loop_iters = 0
        def _loop_tick():
            self._loop_iters += 1
            if self._loop_iters > loop_limit:
                raise FormulaError(
                    f"formula for-loop iteration limit ({loop_limit}) "
                    f"exceeded — likely an unbounded loop. Tune via the "
                    f"formula_loop_limit rule if a higher cap is "
                    f"intentionally needed."
                )

        def _loop_charge(n: int, what: str) -> None:
            """Charge `n` steps of a built-in's own loop, or a `!func`
            call, to formula_loop_limit (X26: chain_targets scanned every
            unit per link, uncharged)."""
            self._loop_iters += n
            if self._loop_iters > loop_limit:
                raise _mistake(FormulaError(
                    f"{what} went past the formula loop limit "
                    f"({loop_limit} steps, the formula_loop_limit rule)."))
        def _rule_int(key: str, default: int) -> int:
            try:
                return int(self._match.rules.get(key, default)) \
                    if self._match else default
            except (TypeError, ValueError):
                return default
        cell_limit = _rule_int("formula_cell_limit", _DEFAULT_CELL_LIMIT)
        size_limit = _rule_int("formula_size_limit", _DEFAULT_SIZE_LIMIT)
        # The map unit-less lookups use: the map a call names (`map=`,
        # _map_stack); inside a tile or zone hook or condition, the hook's
        # own map (tile_map / zone_map); else the match's only map (a match
        # with several refuses, naming them).
        _map_stack: List[Any] = []

        def _default_map_name() -> Optional[str]:
            """The map a formula means when no call names one: the hook's,
            else the match's only map, else None (several maps)."""
            name = (extras.get("tile_map") or extras.get("zone_map")
                    or extras.get("context_map"))
            if name and name in self._match.maps:
                return name
            if len(self._match.maps) == 1:
                return next(iter(self._match.maps))
            return None

        def _cur_map():
            if _map_stack:
                return _map_stack[-1]
            name = _default_map_name()
            if name is not None:
                return self._match.maps[name]
            try:
                return self._match.get_map()
            except VTTError as ex:
                raise FormulaError(str(ex))

        def _map_arg(v: Any, fname: str, many: bool = False) -> Any:
            """The Map a `map=` value names: a map name, 'view' (the map the
            command's channel views), '@<unit>' (that unit's map); with
            `many`, also a list of those or 'all' (a list of Maps)."""
            m_ = self._match
            if many and v == "all":
                return list(m_.maps.values())
            if isinstance(v, (list, tuple)):
                if not many:
                    raise FormulaError(f"{fname}(...): map= names one map "
                                       f"here, got a list.")
                out = []
                for w in v:
                    mp = _map_arg(w, fname)
                    if mp not in out:
                        out.append(mp)
                if not out:
                    raise FormulaError(f"{fname}(...): map= got an empty "
                                       f"list.")
                return out
            if not isinstance(v, str) or not v:
                raise FormulaError(f"{fname}(...): map= takes a map name, "
                                   f"'view' or '@<unit>', got {v!r}.")
            if v.startswith("@"):
                _, ue = _resolve_entity(v[1:], fname)
                return m_.map_of(ue)
            if v == "view":
                view = COMMAND_VIEW.get()
                if view is None:
                    raise FormulaError(
                        f"{fname}(...): map='view' is the map a channel "
                        f"views, and this formula runs outside a command.")
                try:
                    v = view(m_)
                except VTTError as ex:
                    raise FormulaError(f"{fname}(...): {ex}")
            mp = m_.maps.get(v)
            if mp is None:
                raise FormulaError(
                    f"{fname}(...): this match has no map named `{v}` "
                    f"(maps: {', '.join(m_.maps)}).")
            return mp

        def _explicit_map():
            """The map the running call names with `map=`, else None."""
            return _map_stack[-1] if _map_stack else None

        def _is_cell(c: Any) -> bool:
            return (isinstance(c, list) and len(c) == 2
                    and all(isinstance(v, int) and not isinstance(v, bool)
                            for v in c))

        def _tag_cells(res: Any, name: str) -> Any:
            """A cell result named on map `name`: [x, y] -> [x, y, name], for
            one cell or a list of cells (coordinates carry their map when it
            isn't the formula's own)."""
            if _is_cell(res):
                return res + [name]
            if isinstance(res, list) and res and all(_is_cell(c) for c in res):
                return [c + [name] for c in res]
            return res

        def _with_tag(fname: str, fn: Any) -> Any:
            """`fn` (returning unit ids) taking `tag=`: only the units whose
            tags match the filter are kept."""
            def _call(*a: Any, **k: Any) -> Any:
                tv = k.pop("tag", None)
                res = fn(*a, **k)
                if tv is None:
                    return res
                from logic import tag_filter_matches
                f = _tag_filter_arg(tv, fname)
                ents = self._match.entities
                def uid(i: Any) -> Any:
                    # a cover= result pairs each id with its share (#647)
                    return i[0] if isinstance(i, list) and i else i
                return [i for i in res if uid(i) in ents
                        and tag_filter_matches(
                            self._match.unit_tags(ents[uid(i)]), f)]
            _call.__doc__ = getattr(fn, "__doc__", None)
            _call.__wrapped__ = fn
            return _call

        def _settling(fn: Any) -> Any:
            """`fn`, then the match's zone grants settled (#136)."""
            def _call(*a: Any, **k: Any) -> Any:
                res = fn(*a, **k)
                m = self._match
                if m is not None:
                    m.surface_log(m.sync_zone_grants())
                return res
            _call.__doc__ = getattr(fn, "__doc__", None)
            _call.__wrapped__ = fn
            return _call

        def _with_map(fname: str, fn: Any, cells: bool = False) -> Any:
            """`fn` taking `map=`: the call runs on that map (_cur_map), and
            with `cells` its cell results carry the map when it isn't the
            formula's own."""
            def _call(*a: Any, **k: Any) -> Any:
                mv = k.pop("map", None)
                if mv is None:
                    return fn(*a, **k)
                mp = _map_arg(mv, fname)
                _map_stack.append(mp)
                try:
                    res = fn(*a, **k)
                finally:
                    _map_stack.pop()
                if cells and mp.name != _default_map_name():
                    res = _tag_cells(res, mp.name)
                return res
            _call.__doc__ = getattr(fn, "__doc__", None)
            _call.__wrapped__ = fn
            return _call
        # The area builders only list (and only visit) cells on the map.
        # Resolved when a builder runs, so a formula that builds no area
        # needs no map on a match with several.
        def _cover_unit() -> str:
            """#647: the unit area shares are given in by default."""
            m_ = self._match
            u = m_.rules.get("area_cover_unit", "percent") if m_ else "percent"
            return u if u in COVER_UNITS else "percent"

        def _cover_body_mode(v: Any, fname: str) -> str:
            if v is None:
                m_ = self._match
                v = m_.rules.get("area_cover_body", "body") if m_ else "body"
            if v not in COVER_BODIES:
                raise FormulaError(f"{fname}(...): cover_body= takes "
                                   f"{', '.join(COVER_BODIES)}, got {v!r}.")
            return v

        def _grid():
            if self._match is None:
                return None
            gm = _cur_map()
            return (gm.grid_width, gm.grid_height, gm.voids)

        _CONE_ARGS = ("x", "y", "direction", "length", "half_angle",
                      "include_origin", "end", "origin", "metric")

        def _los_setup(los: Any, caster: Any, fname: str,
                       body: Any = None, viewer: Any = None) -> Any:
            """#107: (blocks, map, body cells) for a `los=` option, or None
            when it checks nothing. The caster (else `viewer`, a unit id) is
            the unit the kind reads for; its body (or `body`) is where the
            lines start."""
            if los is None or los is False:
                return None
            m_ = self._match
            if m_ is None:
                raise FormulaError(f"{fname}(...): los= needs a match.")
            cid = viewer
            if caster is not None:
                if not isinstance(caster, str):
                    raise FormulaError(f"{fname}(...): caster= takes a "
                                       f"unit id.")
                cid = _eid(caster)
            lmp = _cur_map()
            if body is None:
                body = set()
                ce = m_.entities.get(cid) if caster is not None else None
                if ce is not None and ce.map == lmp.name:
                    body = m_.cone_source(lmp, ce.x, ce.y, cid)[0]
            try:
                blocks = m_.line_blocker(los, cid, lmp)
            except VTTError as ex:
                raise FormulaError(f"{fname}(...): {ex}")
            if blocks is None:
                return None
            return blocks, lmp, set(body)

        def _los_apply(items: Any, origin: Any, setup: Any,
                       fname: str) -> Any:
            """#107: the items (cells, or [cell, share] pairs) of an area
            a line of the setup's kind reaches from `origin`."""
            blocks, lmp, body = setup
            if items and isinstance(items[0], (list, tuple)) \
                    and len(items[0]) == 2 \
                    and isinstance(items[0][0], (list, tuple)):
                def cell_of(it: Any) -> Tuple[int, int]:
                    return (int(it[0][0]), int(it[0][1]))
            else:
                def cell_of(it: Any) -> Tuple[int, int]:
                    return (int(it[0]), int(it[1]))
            try:
                return self._match.los_keep(list(items), origin, blocks,
                                            lmp, body, cell_of,
                                            f"{fname}(...)")
            except VTTError as ex:
                raise FormulaError(str(ex))

        def _burst_call(a: tuple, k: dict) -> Any:
            if len(a) > 8:
                raise FormulaError("cells_in_burst(...) takes at most 8 "
                                   "plain arguments.")
            los = a[6] if len(a) > 6 else k.pop("los", None)
            caster = a[7] if len(a) > 7 else k.pop("caster", None)
            k.pop("los", None)
            k.pop("caster", None)
            a = a[:6]
            res = _cells_in_burst(*a, limit=cell_limit, bounds=_grid(),
                                  cover_default=_cover_unit(), **k)
            setup = _los_setup(los, caster, "cells_in_burst")
            if setup is None:
                return res
            kw = dict(zip(("x", "y"), a))
            kw.update({n: k[n] for n in ("x", "y") if n in k})
            return _los_apply(res, (_half_coord(kw.get("x"), "cells_in_burst",
                                                "x"),
                                    _half_coord(kw.get("y"), "cells_in_burst",
                                                "y")),
                              setup, "cells_in_burst")

        def _line_call(a: tuple, k: dict) -> Any:
            names = ("x1", "y1", "x2", "y2", "width", "cover", "min_cover",
                     "los", "caster")
            kw = dict(zip(names, a))
            for n, v in k.items():
                if n in kw:
                    raise FormulaError(f"cells_in_line(...): {n} given twice.")
                kw[n] = v
            los = kw.pop("los", None)
            caster = kw.pop("caster", None)
            res = _cells_in_line(limit=cell_limit, bounds=_grid(),
                                 cover_default=_cover_unit(), **kw)
            setup = _los_setup(los, caster, "cells_in_line")
            if setup is None:
                return res
            sx = _coord_int(kw.get("x1"), "cells_in_line", "x1")
            sy = _coord_int(kw.get("y1"), "cells_in_line", "y1")
            strip = (kw.get("width") is not None or kw.get("cover")
                     not in (None, False) or kw.get("min_cover") is not None)
            if strip:
                return _los_apply(res, (sx, sy), setup, "cells_in_line")
            blocks, lmp, _body = setup
            return [tuple(c) for c in self._match.los_line_prefix(
                [tuple(c) for c in res], (sx, sy),
                (_coord_int(kw.get("x2"), "cells_in_line", "x2"),
                 _coord_int(kw.get("y2"), "cells_in_line", "y2")),
                blocks, lmp)]

        def _cone_call(fn: Any, fname: str, a: tuple, k: dict) -> Any:
            """cells_in_cone / entities_in_cone with the source body
            (L114: the unit standing on the origin, or caster=; #639) and
            the rule defaults (cone_half_angle, cone_end, cone_origin)."""
            if len(a) > len(_CONE_ARGS):
                raise FormulaError(f"{fname}(...) takes at most "
                                   f"{len(_CONE_ARGS)} plain arguments.")
            kw = dict(zip(_CONE_ARGS, a))
            for n, v in k.items():
                if n in kw:
                    raise FormulaError(f"{fname}(...): {n} given twice.")
                kw[n] = v
            caster = kw.pop("caster", None)
            los = kw.pop("los", None)
            kw["cover_default"] = _cover_unit()
            m_ = self._match
            if m_ is not None:
                rules = m_.rules
                for n, rule, dflt in (("half_angle", "cone_half_angle", 45),
                                      ("end", "cone_end", "round"),
                                      ("origin", "cone_origin", "cell")):
                    if kw.get(n) is None:
                        kw[n] = rules.get(rule, dflt)
                try:
                    ox, oy = int(kw.get("x")), int(kw.get("y"))
                except (TypeError, ValueError):
                    ox = oy = None
                if ox is not None:
                    if caster is not None and not isinstance(caster, str):
                        raise FormulaError(f"{fname}(...): caster= takes a "
                                           f"unit id.")
                    try:
                        cells, _ids, rect = m_.cone_source(
                            _cur_map(), ox, oy,
                            _eid(caster) if caster is not None else None)
                    except VTTError as ex:
                        raise FormulaError(f"{fname}(...): caster=: {ex}")
                    kw["body"] = cells
                    kw["body_rect"] = rect
            res = fn(**kw)
            if los is None or los is False:
                return res
            ox, oy = (_coord_int(kw.get("x"), fname, "x"),
                      _coord_int(kw.get("y"), fname, "y"))
            viewer = None
            if caster is None and m_ is not None:
                occ = m_.cell_occupant(ox, oy, mp=_cur_map())
                viewer = getattr(occ, "id", occ)
            setup = _los_setup(los, caster, fname,
                               body=kw.get("body") or set(), viewer=viewer)
            if setup is None:
                return res
            return _los_apply(res, (ox, oy), setup, fname)
        # The namespace is the formula's globals AND locals: one dict, so
        # a lambda body (#174) resolves names (`__read`, locals, a !func's
        # parameters) where its formula does; with separate globals a nested
        # scope sees only the globals. No builtins either way.
        # Every list a formula builds (range, a list repeated or joined,
        # each) is charged to one budget per evaluation, ten times
        # formula_size_limit: each list alone stays under the limit, and a
        # list literal of a hundred range() calls (or a map_with whose
        # lambda builds one per item) used to build millions of values.
        built = [0]
        value_cap = size_limit * 10

        qwork = QUERY_WORK.get()

        def _work(n: int) -> None:
            # X34: a query's readings share one allowance of list values.
            if qwork is not None:
                qwork[0] += n
                if qwork[0] > qwork[1]:
                    raise QueryBudgetSpent(
                        f"built more than {qwork[1]} list values over the "
                        f"query (10 x formula_size_limit for all its "
                        f"readings together): narrow the query.")

        def _charge(v: Any, what: str) -> Any:
            if isinstance(v, list):
                built[0] += len(v)
                _work(len(v))
                if built[0] > value_cap:
                    raise FormulaError(
                        f"{what}(...): this formula built more than "
                        f"{value_cap} list values (10 x formula_size_limit).")
            return v

        # A list `+` is charged for the values it adds plus a hundredth of
        # those it copies: collecting items one at a time (`l = l + [x]`,
        # the sandbox has no append) costs about n + n^2/200 for n items,
        # where charging every result in full stopped near 1,400 items,
        # and copying a huge list over and over still runs out.
        def _charge_add(a: Any, b: Any) -> Any:
            r = _safe_add(a, b, size_limit)
            if isinstance(r, list):
                added = len(b) if isinstance(b, list) else len(r)
                kept = len(a) if isinstance(a, list) else 0
                built[0] += added + kept // 100
                _work(added + kept // 100)
                if built[0] > value_cap:
                    raise FormulaError(
                        f"+(...): this formula built more than {value_cap} "
                        f"list values (10 x formula_size_limit).")
            return r

        def _charge_put(n: int) -> None:
            # A list or dict written at an index is copied: charged as a
            # `+` charges the values it keeps.
            built[0] += 1 + n // 100
            _work(1 + n // 100)
            if built[0] > value_cap:
                raise FormulaError(
                    f"x[i] = ...: this formula built more than {value_cap} "
                    f"list values (10 x formula_size_limit).")

        def _write_var(who: Any, path: str, value: Any) -> Any:
            if type(value) is _IndexWrite:
                path, value = _place_write(
                    lambda p: self._read(who, p, ctx), path, value,
                    _charge_put, match)
            return self._write(who, path, value, ctx)

        def _write_match_var(path: str, value: Any) -> Any:
            if type(value) is _IndexWrite:
                path, value = _place_write(self._read_match, path, value,
                                           _charge_put, match)
            return self._write_match(path, value)

        ns: Dict[str, Any] = {
            "__builtins__": {},
            "__read":  lambda who, path:        self._read(who, path, ctx),
            "__write": _write_var,
            "__read_match":  lambda path:        self._read_match(path),
            "__write_match": _write_match_var,
            "__at": _IndexWrite,
            "__put": lambda v, steps, value: _index_put(
                v, steps, value, _charge_put, match),
            "__bind_put": lambda v, where, steps, value: _bind_put(
                v, where, steps, value, match),
            "__loop_tick": _loop_tick,
            "__index": _index,
            "__attr": lambda v, where, *names: _attr_read(
                v, where, names, match, ns),
            "__set_attr": lambda value, v, where, path: _attr_write(
                v, where, path, value, match, _charge_put),
            "__return": _raise_return,
            "__fval": lambda v, spec: _fval(v, spec, size_limit),
            "__fstr": lambda *p: _fstr(*p, limit=size_limit),
            **_ALLOWED_FUNCS,
            # Bounded arithmetic (_ArithGuardTransformer) + the cell budget.
            # The cells_in_* wrappers pass `limit` themselves, so a formula
            # passing its own `limit=` gets a duplicate-keyword error.
            "__safe_pow": _safe_pow,
            "__safe_mul": lambda a, b: _charge(_safe_mul(a, b, size_limit),
                                               "*"),
            "__safe_add": _charge_add,
            "__safe_mod": _safe_mod,
            # (__wrapped__ = the builder, so a coordinate list fills its x /
            # y slots and !help function shows its parameters.)
            "cells_in_burst": _wrapping(_cells_in_burst, lambda *a, **k: _burst_call(a, k)),
            "cells_in_line": _wrapping(_cells_in_line, lambda *a, **k: _line_call(a, k)),
            "cells_in_cone": _declared(_wrapping(_cells_in_cone, lambda *a, **k: _cone_call(lambda **k2: _cells_in_cone(limit=cell_limit, bounds=_grid(), **k2), "cells_in_cone", a, k)), _CONE_ARGS, ("caster", "los")),
            "cells_in_rect": _wrapping(_cells_in_rect, lambda *a, **k: _cells_in_rect(*a, limit=cell_limit, bounds=_grid(), cover_default=_cover_unit(), **k)),
            "range": lambda *a, **k: _charge(_range(*a, limit=size_limit, **k),
                                             "range"),
            "each": lambda *a, **k: _charge(_each(*a, limit=size_limit, **k),
                                            "each"),
            "parse_moves": lambda *a, **k: _charge(
                _parse_moves(*a, limit=size_limit, **k), "parse_moves"),
            # The list helpers build lists too (#205).
            **{n: (lambda f, n: lambda *a, **k: _charge(f(*a, **k), n))(
                _ALLOWED_FUNCS[n], n)
               for n in ("take", "drop", "slice", "remove_at", "insert_at",
                         "reverse", "flatten", "zip", "cells_union",
                         "cells_minus", "cells_intersect", "items",
                         "roll_dice")},
            "replace": lambda *a, **k: _replace(*a, limit=size_limit, **k),
            "join": lambda *a, **k: _join(*a, limit=size_limit, **k),
            "str": lambda *a: (_text_of(a[0], size_limit) if len(a) == 1
                               else str(*a)),
            "fmt": lambda *a, **k: _fmt(*a, _limit=size_limit, **k),
            "columns": lambda *a, **k: _columns(*a, _limit=size_limit, **k),
        }
        # Per-name default: was_clamped is boolean-flavored (default False);
        # args defaults to an empty dict (so attribute access via
        # ArgsProxy never NPEs); everything else defaults to None.
        _CONTEXT_DEFAULTS = {"was_clamped": False, "args": {},
                             "zone_moved": False, "zone_created": False,
                             "tile_created": False,
                             "this_hook_unit": _UNBOUND_HOOK_UNIT}
        for name in HOOK_CONTEXT_NAMES:
            val = extras.get(name, _CONTEXT_DEFAULTS.get(name))
            if name == "extra_turn" and name not in extras:
                val = (self._match.in_extra_turn()
                       if hasattr(self._match, "in_extra_turn") else
                       getattr(self._match, "extra_turn", None) is not None)
            if name == "joined_turn" and name not in extras:
                from logic import JOINED_TURN as _JT
                val = bool(_JT.get())
            if name == "side_team" and name not in extras \
                    and self._match is not None \
                    and hasattr(self._match, "side_team"):
                val = self._match.side_team()
            # `args` binding is wrapped in an ArgsProxy so passives can
            # use the same `args.<key>` attribute-access pattern that
            # action bodies use. Action mode overrides this binding
            # later via eval_program's action_bindings dict, so the
            # action body sees its own (mutable) proxy.
            if name == "args" and isinstance(val, dict):
                from action import ArgsProxy  # local import to avoid cycle
                val = ArgsProxy(val)
            ns[name] = val
        # Bare entity-id tokens. Bound to the actual id string when
        # available, None otherwise. Calls that consume them (status_*,
        # group_*, etc.) detect None via _eid and surface a clear
        # "X is unbound" FormulaError.
        ns["self"]    = ctx.target
        ns["this"]    = ctx.this
        ns["current"] = ctx.this
        # The body `self` is a part of (None when it is no part): a bare
        # `parent` named nothing, though entity[parent] read it.
        holder = (self._match.entities.get(ctx.target)
                  if self._match is not None and ctx.target else None)
        ns["parent"] = (holder.part_of or None) if holder is not None \
            else None
        if ctx.this is None and _team_side_acts(self._match):
            # L104: under team turns a bare `this` / `current` refuses as
            # `entity[this]` does (it read None, a silent fallback).
            ns["this"] = _TeamSideToken("this")
            ns["current"] = _TeamSideToken("current")

        # Seeded RNG: when the random_seed rule is non-empty, shadow the
        # global-RNG random_int/random_string with versions bound to a
        # match-local random.Random so rolls are reproducible. The RNG
        # lives on the match and advances across calls (so a SEQUENCE of
        # rolls is deterministic, not every roll identical). It's rebuilt
        # when the seed changes or the match reloads (runtime-only state).
        # Closures over `rng` (no `_r=rng` default): an extra positional
        # argument used to land on the RNG parameter (a raw Python error).
        rng = self._match.formula_rng() if self._match else random
        # Whose roll it is on an action's dice line (V27): this formula's
        # `self`.
        def _roller() -> Optional[str]:
            return ctx.target if isinstance(ctx.target, str) else None
        if rng is not random:
            def random_int(lo, hi):
                return _random_int_impl(rng, lo, hi)

            def random_string(*choices):
                return _random_string_impl(rng, choices)

            def pick(v):
                return _pick_impl(rng, v)

            def shuffle(v):
                return _shuffle_impl(rng, v)

            def roll(spec, label=None):
                return _roll_impl(rng, spec, label, _roller())

            def chance(percent):
                return _chance_impl(rng, percent)

            def roll_dice(spec, all=False, label=None):
                return _charge(_roll_dice_impl(rng, spec, all, label,
                                               _roller()), "roll_dice")
            for fn in (random_int, random_string, pick, shuffle, roll,
                       chance, roll_dice):
                fn.__wrapped__ = _ALLOWED_FUNCS[fn.__name__]
                fn.__qualname__ = fn.__name__     # "pick() takes 1 ..."
                ns[fn.__name__] = fn

        # Match-bound group functions. Each takes string args; entity-id
        # args go through ctx.resolve_who so the special tokens "self",
        # "this", and "current" work the same as inside entity[X].path
        # — meaning a formula can write group_add("swarm", "self") if
        # the bare-identifier shorthand self_id() feels too verbose.
        match = self._match
        def _active_rng():
            """The RNG hit_location (and any other replay-safe roll) should
            use: the match-seeded random.Random when random_seed is set,
            else the global `random` module. Both honor getstate/setstate,
            so the action choice-replay snapshot covers either."""
            return match.formula_rng() if match is not None else random

        def _roll_table(spec: Any) -> str:
            """roll_table("a:3,b:2,c") / roll_table({...}): weighted random
            pick — returns a key with probability proportional to its weight.
            Replay-safe via the match RNG (honors random_seed). The discrete-
            choice companion to band (which buckets a number into a range)."""
            return roll_table_pick(_active_rng(), spec)
        ns["roll_table"] = _roll_table

        def _select(name: Any, dead: Any = False) -> List[str]:
            """select(name, dead=False): the ids of the living units the
            match's named selector `name` matches (`!selector def`, #151),
            in turn order; `dead=True` the corpses instead. A formula sees
            every unit (no channel view); a `within:` word on a match with
            several maps needs its `map:` word. Loopable."""
            import vtt_commands as _vc
            return _vc.select_ids(match, str(name), bool(dead))
        ns["select"] = _select

        def _shape_cells_fn(text: Any) -> List[Any]:
            """shape_cells(text, map=None): the cells a shape names, in the
            words the area commands take (#594): `rect <x1> <y1> <x2>
            <y2>`, `burst <x> <y> <r> [metric]`, `burst from=<eid> <r>`,
            `cone <x> <y> <dir> <length> [half_angle]`, `line <x1> <y1>
            <x2> <y2> [width=<n>]` or `cells:` words, with `los` /
            `los=<kind>`, `min_cover=`, `metric=`, `end=`, `origin=`; a
            point may be a unit's id. By row. On the formula's map, or
            map=. Loopable."""
            if not isinstance(text, str):
                raise FormulaError("shape_cells(...): the shape is text, "
                                   "e.g. 'burst 3 3 2 los'.")
            import vtt_commands as _vc
            try:
                return [list(c) for c in _vc.shape_cells_text(
                    match, text, _cur_map())]
            except VTTError as ex:
                raise FormulaError(f"shape_cells(...): {ex}")
        ns["shape_cells"] = _shape_cells_fn

        def _table_roll(name: Any, n: Any = None, remove: Any = None,
                        add: Any = None, best: Any = None, worst: Any = None,
                        path: Any = False) -> Any:
            """table_roll(name, n=None, remove=None, add=None, best=None,
            worst=None, path=False): roll a NAMED table stored on the match
            (`!table def`). Returns the picked entry: an `@<table>` entry
            rolls that table, `{2d6}` in an entry's text becomes a roll of
            the dice. With n, a list of n results (at most
            roll_repeat_limit). remove= / add= change entries' weights for
            this roll (a dict {entry: n} or text 'none:2'); best=k / worst=k
            roll k times and keep the best / worst by the table's rank
            (`!table rank`, else the order written). path=True returns the
            tables an `@` entry led to, then the final text (['gems',
            'ruby']; just ['gold'] for a plain entry). Replay-safe via the
            match RNG."""
            if not isinstance(name, str) or not name.strip():
                raise FormulaError("table_roll(name): name must be a string.")
            tables = _entry_bodies(getattr(match, "tables", {}) or {})
            name = name.strip()
            if name not in tables:
                raise FormulaError(f"table_roll: no table named '{name}'.")
            if not isinstance(path, bool):
                raise FormulaError("table_roll(...): path= is True or False.")
            cap = _rule_int("roll_repeat_limit", 20)
            keep = None
            for word, k in (("best", best), ("worst", worst)):
                if k is None:
                    continue
                if keep is not None:
                    raise FormulaError("table_roll(...): best= or worst=, "
                                       "not both.")
                if isinstance(k, bool) or not isinstance(k, int) \
                        or not 1 <= k <= cap:
                    raise FormulaError(
                        f"table_roll(...): {word}= is a whole number from 1 "
                        f"to {cap} (roll_repeat_limit), got {_echo(k)}.")
                keep = (word, k)
            keys = [key for key, _w in table_entries(tables[name])]
            adjust = table_adjustments(remove, add, keys, "table_roll")
            limit = _rule_int("table_nesting_limit", 8)
            notes: list = []

            def _one():
                final, trail, _picks = roll_named_table(
                    _active_rng(), tables, name, adjust=adjust, keep=keep,
                    limit=limit, warn=notes.append)
                return trail if path else final
            if n is None:
                out = _one()
            else:
                if isinstance(n, bool) or not isinstance(n, int) \
                        or not 1 <= n <= cap:
                    raise FormulaError(
                        f"table_roll(name, n): n must be a whole number "
                        f"from 1 to {cap} (roll_repeat_limit), got "
                        f"{_echo(n)}.")
                out = [_one() for _ in range(n)]
            if notes and match is not None:
                match.surface_log(list(dict.fromkeys(notes)))
            return out
        ns["table_roll"] = _table_roll

        def _eid(token: Any) -> str:
            if token is None:
                # A bare `self` / `this` / `current` token was passed,
                # but the calling context didn't bind that side
                # (e.g. `self_id()` outside a passive). Distinguish from
                # an arbitrary None so the message is actionable.
                raise FormulaError(
                    "no unit was given (the value is None): 'self', "
                    "'this' or 'current' is unbound in this context, or "
                    "a variable holds no unit."
                )
            if not isinstance(token, str):
                raise FormulaError(_not_a_unit_text(token))
            return ctx.resolve_who(token)
        def _group_has(name: Any, eid_token: Any) -> bool:
            """group_has(name, eid): whether the unit is in group `name`."""
            if not isinstance(name, str):
                raise FormulaError("group_has(name, eid): name must be a string.")
            eid = _eid(eid_token)
            members = match.groups.get(name, [])
            return eid in members
        def _group_size(name: Any) -> int:
            """group_size(name): how many units group `name` holds (0 for no
            such group)."""
            if not isinstance(name, str):
                raise FormulaError("group_size(name): name must be a string.")
            return len(match.groups.get(name, []))
        def _group_add(name: Any, eid_token: Any) -> bool:
            """group_add(name, eid): put the unit in group `name` (made if
            missing); True when it joined, False when it was already there."""
            if not isinstance(name, str):
                raise FormulaError("group_add(name, eid): name must be a string.")
            eid = _eid(eid_token)
            try:
                return match.add_to_group(name, eid)
            except VTTError as ex:
                raise FormulaError(str(ex))
        def _group_remove(name: Any, eid_token: Any) -> bool:
            """group_remove(name, eid): take the unit out of group `name`;
            False when it wasn't there (or no such group)."""
            if not isinstance(name, str):
                raise FormulaError("group_remove(name, eid): name must be a string.")
            eid = _eid(eid_token)
            # If the group doesn't exist, treat as a no-op (False) rather
            # than raising — symmetric with group_size returning 0 for an
            # absent group. Mutating a never-defined group from a passive
            # is most likely a typo; we surface that as a "did nothing"
            # rather than crashing the passive chain.
            if name not in match.groups:
                return False
            return match.remove_from_group(name, eid)
        def _self_id() -> str:
            """self_id(): the id `self` names in this formula (the passive's
            unit, the action's actor, ...)."""
            if not ctx.target:
                raise FormulaError("self_id(): self is unbound in this context.")
            return ctx.target
        def _current_id() -> str:
            """current_id(): the id of the unit whose turn it is (refused
            under turn_mode team while a side acts: side_units())."""
            if not ctx.this and _team_side_acts(match):
                raise FormulaError(_TEAM_THIS_TEXT.format(token="current_id()"))
            if not ctx.this:
                raise FormulaError("current_id(): no current entity (turn order empty).")
            return ctx.this

        ns["group_has"]    = _group_has
        ns["group_size"]   = _group_size
        ns["group_add"]    = _group_add
        ns["group_remove"] = _group_remove
        ns["self_id"]      = _self_id
        ns["current_id"]   = _current_id

        # Tile data accessors. tile_get raises FormulaError on missing
        # paths (matching the "Variable 'foo' is not defined" style of
        # entity-var reads); tile_has returns False instead of raising
        # so formulas can use it as a guard before tile_get. Both
        # accept integer coordinates and a dotted string path.
        def _tile_get(x: Any, y: Any, path: Any,
                      default: Any = _GET_MISSING) -> Any:
            """tile_get(x, y, path[, default]): read a field of a cell's
            tile data (a dotted path; the tile's template fills fields it
            lacks); a missing field is an error unless `default` is given
            (#652), which a field the reader may not read answers too. A
            cell off the map stays an error."""
            if not isinstance(x, int) or isinstance(x, bool):
                raise FormulaError(
                    f"tile_get(x, y, path): x must be int, got "
                    f"{type(x).__name__}."
                )
            if not isinstance(y, int) or isinstance(y, bool):
                raise FormulaError(
                    f"tile_get(x, y, path): y must be int, got "
                    f"{type(y).__name__}."
                )
            if not isinstance(path, str):
                raise FormulaError(
                    f"tile_get(x, y, path): path must be str, got "
                    f"{type(path).__name__}."
                )
            # The arguments are checked first (a refusal named tile_has).
            if default is not _GET_MISSING:
                if not _tile_has(x, y, path) and _cur_map().in_bounds(x, y):
                    return copy.deepcopy(default)
            try:
                mp = _cur_map()
                g = _ground_data(mp, x, y)
                if _tile_hidden(mp, x, y, path, g):
                    raise FormulaError(
                        f"tile ({x},{y}) has no value at '{path}'.")
                if g is not None:
                    # Ground (#472): a cell without tile data reads the
                    # ground template's data.
                    cur: Any = g
                    for i, key in enumerate(path.split(".")):
                        if not isinstance(cur, dict) or key not in cur:
                            raise FormulaError(
                                f"tile ({x},{y}) has no value at "
                                f"'{'.'.join(path.split('.')[:i + 1])}'.")
                        cur = cur[key]
                    return copy.deepcopy(cur)
                return mp.tile_get_path(x, y, path)
            except VTTError as ex:
                # OutOfBounds / NotFound / empty-path errors from
                # tile_get_path are all VTTError subclasses; surface
                # them as FormulaError so the ❌ formula error path
                # picks them up consistently.
                raise FormulaError(str(ex))

        def _tile_has(x: Any, y: Any, path: Any) -> bool:
            """tile_has(x, y, path): whether a cell's tile data (or its
            template) has the field at the dotted path."""
            if not isinstance(x, int) or isinstance(x, bool):
                raise FormulaError(
                    f"tile_has(x, y, path): x must be int, got "
                    f"{type(x).__name__}."
                )
            if not isinstance(y, int) or isinstance(y, bool):
                raise FormulaError(
                    f"tile_has(x, y, path): y must be int, got "
                    f"{type(y).__name__}."
                )
            if not isinstance(path, str):
                raise FormulaError(
                    f"tile_has(x, y, path): path must be str, got "
                    f"{type(path).__name__}."
                )
            mp = _cur_map()
            g = _ground_data(mp, x, y)
            if _tile_hidden(mp, x, y, path, g):
                return False
            if g is not None:
                cur: Any = g
                for key in path.split(".") if path else [""]:
                    if not isinstance(cur, dict) or key not in cur:
                        return False
                    cur = cur[key]
                return True
            return mp.tile_has_path(x, y, path)

        def _view_reader() -> Any:
            """The reader a read-only formula answers for (#437: the view
            of `$()`, `!assert`, a read-only `!eval`); None = all."""
            return getattr(match, "_view_reader", None) if match else None

        def _tile_hidden(mp: Any, x: int, y: int, path: str,
                         ground: Any = None) -> bool:
            """#437: whether the view's reader may not read `path` of the
            cell's tile data (private_tile_data)."""
            reader = _view_reader()
            if reader is None or not mp.in_bounds(x, y):
                return False
            data = ground if ground is not None else mp.tiles.get((x, y))
            return match.data_path_hidden("tile", data, path, reader)

        def _zone_hidden(zn: str, path: str) -> bool:
            """#437: whether the view's reader may not read `path` of the
            zone's data (private_zone_data, team_private_zone_data)."""
            reader = _view_reader()
            if reader is None:
                return False
            z = match.find_zone(zn)
            if z is None:
                return False
            return match.data_path_hidden("zone", z.get("data"), path, reader,
                                          match.zone_data_team(zn))

        def _ground_data(mp: Any, x: int, y: int) -> Optional[Dict[str, Any]]:
            """A cell reading the map's ground (#472): no tile data, or data
            naming no template; the ground's data under the cell's own."""
            if not mp.in_bounds(x, y):
                return None
            cell = mp.tiles.get((x, y))
            if not match.from_ground(mp, cell):
                return None
            tpl = match.ground_template(mp)
            if tpl is None:
                return None
            return {**tpl.data, **cell} if isinstance(cell, dict) \
                else tpl.data

        ns["tile_get"] = _tile_get
        ns["tile_has"] = _tile_has

        # Mutating tile functions. tile_set / tile_del / tile_clear
        # forward to Match.tile_set_path / tile_del_path / direct dict
        # mutation respectively. These are meant for use INSIDE tile
        # hooks (e.g. a landmine's on_enter clearing itself after
        # dealing damage), but they're also callable from any other
        # formula context. No recursion guard is needed in this PR
        # because tile data writes don't trigger var events, and the
        # formula engine can't move entities (writes to entity[X].x
        # are blocked); a hook can't reentrantly fire more tile hooks
        # from within itself.
        def _tile_set(x: Any, y: Any, path: Any, value: Any) -> Any:
            """tile_set(x, y, path, value): set a field of a cell's tile data
            (a dotted path) and return the value."""
            if not isinstance(x, int) or isinstance(x, bool):
                raise FormulaError(
                    f"tile_set(x, y, path, value): x must be int, got "
                    f"{type(x).__name__}."
                )
            if not isinstance(y, int) or isinstance(y, bool):
                raise FormulaError(
                    f"tile_set(x, y, path, value): y must be int, got "
                    f"{type(y).__name__}."
                )
            if not isinstance(path, str):
                raise FormulaError(
                    f"tile_set(x, y, path, value): path must be str, got "
                    f"{type(path).__name__}."
                )
            try:
                value = match.tile_data_value(path, value)
                match.tile_write(_cur_map(), x, y, path, value)
            except VTTError as ex:
                raise FormulaError(str(ex))
            match.surface_cell_data("tile", f"tile ({x},{y})", path, value)
            return value

        def _tile_del(x: Any, y: Any, path: Any) -> bool:
            """tile_del(x, y, path): delete a field of a cell's tile data (a
            dotted path); False when there was none."""
            if not isinstance(x, int) or isinstance(x, bool):
                raise FormulaError(
                    f"tile_del(x, y, path): x must be int, got "
                    f"{type(x).__name__}."
                )
            if not isinstance(y, int) or isinstance(y, bool):
                raise FormulaError(
                    f"tile_del(x, y, path): y must be int, got "
                    f"{type(y).__name__}."
                )
            if not isinstance(path, str):
                raise FormulaError(
                    f"tile_del(x, y, path): path must be str, got "
                    f"{type(path).__name__}."
                )
            # Pre-check existence so we can return True/False instead
            # of raising on a missing path — formulas chaining
            # tile_del calls would otherwise need a tile_has guard
            # for each one. Match.tile_del_path raises NotFound on
            # absent paths; we swallow that and return False.
            if not _cur_map().tile_has_path(x, y, path):
                return False
            try:
                _cur_map().tile_del_path(x, y, path)
            except VTTError as ex:
                raise FormulaError(str(ex))
            return True

        def _tile_clear(x: Any, y: Any) -> bool:
            """tile_clear(x, y): remove a cell's tile data; False when it had
            none."""
            if not isinstance(x, int) or isinstance(x, bool):
                raise FormulaError(
                    f"tile_clear(x, y): x must be int, got "
                    f"{type(x).__name__}."
                )
            if not isinstance(y, int) or isinstance(y, bool):
                raise FormulaError(
                    f"tile_clear(x, y): y must be int, got "
                    f"{type(y).__name__}."
                )
            if (x, y) not in _cur_map().tiles:
                return False
            _cur_map().tiles.pop((x, y), None)
            return True

        ns["tile_set"] = _tile_set
        ns["tile_del"] = _tile_del
        ns["tile_clear"] = _tile_clear

        # ---- movement writes & tile-hook firing ----
        # move_entity / move_step let a formula change an entity's
        # position. The geometry / occupancy validation and the tile
        # hook firing pipeline are exactly what Entity.tp /
        # Entity.move_dirs do — so formula-driven movement is
        # observationally identical to a command-driven move (on_enter,
        # on_exit, on_stop, on_entity_moved all fire). Both return a
        # value rather than mutating in place from the caller's POV.
        from logic import (
            normalize_direction as _normalize_direction,
            DIRECTION_VECTORS as _DIRECTION_VECTORS,
            DIAGONAL_DIRECTIONS as _DIAGONAL_DIRECTIONS,
            OutOfBounds as _OutOfBounds,
            Occupied as _Occupied,
            Blocked as _Blocked,
        )

        def _move_entity(eid_t: Any, x: Any, y: Any = None,
                         map: Any = None) -> Any:
            """move_entity(eid, x, y, map=None) / move_entity(eid, coord):
            teleport the entity to (x, y) with full tp() semantics (bounds +
            occupancy validated, tile hooks + on_entity_moved fire). A map
            (map=, or a coordinate's third element) other than the unit's
            moves its whole body there (parts, riders, segments, auras;
            on_entity_changed_map fires too). Returns the cell it stands on
            once the hooks ran (the cell asked for unless one of them moved
            it; also for a unit they removed), [x, y, map] after a change of
            maps; raises FormulaError on validation
            failure, so check first: in_bounds(x, y), cell_entity(x, y) ==
            '', cell_blocked(eid, x, y, 'tp') — or ask free_cell_near for a
            cell that fits."""
            eid = _eid(eid_t)
            e = match.entities.get(eid)
            if e is None:
                raise FormulaError(f"move_entity: unknown entity id '{eid}'.")
            if y is None and (isinstance(x, (list, tuple))
                              or hasattr(x, "x")):
                c = x
                x, y = _coord_x(c), _coord_y(c)
                if map is None:
                    map = _coord_map(c)
            dest = _map_arg(map, "move_entity") if map is not None else None
            if not isinstance(x, int) or isinstance(x, bool):
                raise FormulaError(
                    f"move_entity(eid, x, y): x must be int, got "
                    f"{type(x).__name__}."
                )
            if not isinstance(y, int) or isinstance(y, bool):
                raise FormulaError(
                    f"move_entity(eid, x, y): y must be int, got "
                    f"{type(y).__name__}."
                )
            if dest is not None and dest.name != e.map:
                try:
                    # As `!ent tp` does: a passenger is refused and a
                    # driver moves its vehicle (the rig, riders and all).
                    e = e._mount_move_redirect() if e.is_aboard else e
                    match.surface_log(match.move_to_map(e, x, y, dest.name))
                except VTTError as ex:
                    raise FormulaError(f"move_entity: {ex}")
                self._note_affected(eid)
                return ([e.x, e.y, e.map] if match.entities.get(e.id) is e
                        else [x, y, dest.name])
            was_on = e.map
            try:
                mover = e._mount_move_redirect()
                match.surface_log(e.tp(x, y))
            except (_OutOfBounds, _Occupied) as ex:
                raise FormulaError(str(ex))
            self._note_affected(eid)
            if match.entities.get(mover.id) is not mover:
                return (x, y)
            return ((mover.x, mover.y) if mover.map == was_on
                    else [mover.x, mover.y, mover.map])

        def _group_tp(group: Any, x: Any, y: Any = None, map: Any = None,
                      near: Any = None) -> list:
            """group_tp(group, x, y, map=None, near=None) / group_tp(group,
            coord): teleport a group keeping its shape (#604, `!ent tp
            group:NAME`): the top-left corner of the box around its
            members' bodies lands on (x, y) and each member keeps its
            offset. All or nothing (a member landing off the map, on a unit
            that stays or on a tp-blocked cell refuses it, naming each);
            `near=` takes the nearest corner within that many cells where
            everyone fits. Riders and body parts follow the group-walk
            rules; the members must stand on one map; another map moves
            each body whole. Returns the cells the members landed on, as
            [id, x, y] (the map's name added on another map)."""
            if not isinstance(group, str) or not group:
                raise FormulaError("group_tp(group, x, y): group must be a "
                                   "group's name.")
            if y is None and (isinstance(x, (list, tuple))
                              or hasattr(x, "x")):
                c = x
                x, y = _coord_x(c), _coord_y(c)
                if map is None:
                    map = _coord_map(c)
            for v, n in ((x, "x"), (y, "y")):
                if not isinstance(v, int) or isinstance(v, bool):
                    raise FormulaError(f"group_tp(group, x, y): {n} must be "
                                       f"int, got {type(v).__name__}.")
            if near is not None and (not isinstance(near, int)
                                     or isinstance(near, bool) or near < 0):
                raise FormulaError("group_tp(...): near= must be a whole "
                                   "number of cells, 0 or more.")
            dest = _map_arg(map, "group_tp") if map is not None else None
            try:
                src = {match.entities[i].map for i in
                       match.group_members(group) if i in match.entities}
                moved, _corner, log = match.teleport_group(
                    group, x, y, dest.name if dest is not None else None,
                    near, cell_limit=cell_limit)
            except VTTError as ex:
                raise FormulaError(f"group_tp: {ex}")
            match.surface_log(log)
            for eid, _x, _y in moved:
                self._note_affected(eid)
            tag = dest is not None and src != {dest.name}
            return [[eid, mx, my] + ([dest.name] if tag else [])
                    for eid, mx, my in moved]

        def _move_step(eid_t: Any, direction: Any) -> bool:
            """move_step(eid, direction): one-cell move toward a named
            direction. Returns True if the step happened, False if it
            was blocked (off-grid or occupied) so a formula can branch
            without try-equivalent patterns. Honors
            allow_diagonal_movement the same way !ent move does."""
            eid = _eid(eid_t)
            e = match.entities.get(eid)
            if e is None:
                raise FormulaError(f"move_step: unknown entity id '{eid}'.")
            if not isinstance(direction, str):
                raise FormulaError(
                    f"move_step(eid, direction): direction must be a "
                    f"string, got {type(direction).__name__}."
                )
            canon = _normalize_direction(direction)
            if canon is None:
                raise FormulaError(
                    f"move_step(eid, direction): unknown direction "
                    f"'{direction}'."
                )
            allow_diag = bool(match.rules.get("allow_diagonal_movement", False))
            if canon in _DIAGONAL_DIRECTIONS and not allow_diag:
                raise FormulaError(
                    f"move_step: diagonal direction '{direction}' "
                    f"requires allow_diagonal_movement=True. "
                    f"`direction_to(..., allow_diagonals=False)` gives a "
                    f"straight one."
                )
            # A one-cell WALK, the same as `!ent move <id> 1 <dir>`: it turns
            # the walker to face the step, checks the block_walk rule, fires
            # on_entity_step, and drags a snake's body along. It used to
            # teleport to the next cell, which skipped all of that (a snake
            # head left its body behind) and raised on a wall instead of
            # returning False.
            try:
                match.surface_log(e.move_dirs([(canon, 1)]))
            except (_OutOfBounds, _Occupied, _Blocked):
                return False
            self._note_affected(eid)
            return True

        def _fire_tile_hook(x: Any, y: Any, hook_name: Any,
                            eid_t: Any = None) -> int:
            """fire_tile_hook(x, y, hook_name, eid=None): fire the
            named hook at (x, y) immediately, binding `self` to eid
            if given (otherwise to the caller's ctx.target).

            Returns the number of log lines emitted (the engine's
            convention for "did anything fire?": >0 means a hook ran,
            == 0 means no hook of that name was registered on the
            tile). Useful for chained effects ('this tile detonates
            and ignites its neighbors') and for tests
            (`!eval --as ... fire_tile_hook(3, 3, 'on_enter')`).
            """
            if not isinstance(x, int) or isinstance(x, bool):
                raise FormulaError(
                    f"fire_tile_hook(x, y, ...): x must be int, got "
                    f"{type(x).__name__}."
                )
            if not isinstance(y, int) or isinstance(y, bool):
                raise FormulaError(
                    f"fire_tile_hook(x, y, ...): y must be int, got "
                    f"{type(y).__name__}."
                )
            if not isinstance(hook_name, str):
                raise FormulaError(
                    f"fire_tile_hook(x, y, hook_name): hook_name must "
                    f"be a string."
                )
            from logic import TILE_HOOK_NAMES as _THN
            if hook_name not in _THN:
                allowed = ", ".join(sorted(_THN))
                raise FormulaError(
                    f"fire_tile_hook: unknown hook_name '{hook_name}'. "
                    f"Allowed: {allowed}."
                )
            target_eid = ctx.target
            if eid_t is not None:
                target_eid = _eid(eid_t)
            log = match.fire_tile_hook(
                hook_name, target_eid, x, y,
                mp=None if target_eid in match.entities else _cur_map())
            return len(log)

        def _push_entity(eid_t: Any, direction: Any, n: Any = 1) -> int:
            """push_entity(eid, direction, n=1): step `eid` up to `n`
            cells in `direction`, stopping at the first blocked cell
            (off-grid or occupied). Returns the NUMBER of cells actually
            moved (0..n). Honors allow_diagonal_movement the same way
            move_step does; raises FormulaError on bad direction or
            unknown entity. Per-step tile hooks (on_exit/on_enter) and
            the final on_stop / on_entity_moved fire the same way they
            would for a stepwise `!ent move`, so a pushed entity walks
            through fire tiles cell by cell."""
            eid = _eid(eid_t)
            # Geometry, hook firing and validation live in
            # Match.push_entity (shared with the !ent push command);
            # this primitive just resolves the id, surfaces any engine
            # error as a FormulaError, and records the affected entity.
            try:
                steps, _log = match.push_entity(eid, direction, n)
                match.surface_log(_log)
            except VTTError as ex:
                raise FormulaError(str(ex))
            if steps:
                self._note_affected(eid)
            return steps

        def _pull_entity(eid_t: Any, x: Any, y: Any, n: Any = 1) -> int:
            """pull_entity(eid, x, y, n=1): drag `eid` up to `n` cells
            TOWARD the point (x, y), stopping at the first blocked cell
            (off-grid or occupied) or once its body covers the cell.
            Returns the NUMBER of cells actually moved (0..n). The point-
            directed twin of push_entity — the heading recomputes each
            step, from the side of the body nearest the point, so the path
            curves toward (x, y); honors
            allow_diagonal_movement the same way. Per-step tile hooks and
            the final on_stop / on_entity_moved fire as for a stepwise
            move. Raises FormulaError on a non-int coord/n or unknown
            entity."""
            eid = _eid(eid_t)
            # Geometry, hook firing and validation live in
            # Match.pull_entity (shared with the !ent pull command).
            try:
                steps, _log = match.pull_entity(eid, x, y, n)
                match.surface_log(_log)
            except VTTError as ex:
                raise FormulaError(str(ex))
            if steps:
                self._note_affected(eid)
            return steps

        def _swap_entities(a_t: Any, b_t: Any) -> bool:
            """swap_entities(a, b): atomically exchange the positions of
            two entities. Both must exist; swapping an entity with
            itself is a no-op that returns False. Bypasses the usual
            occupancy check (the two cells ARE occupied — by each
            other — but the swap is atomic). Fires on_exit on both old
            cells, on_enter + on_stop on both new cells, and
            on_entity_moved for both entities. Returns True on a real
            swap, False on the same-entity no-op."""
            aid = _eid(a_t)
            bid = _eid(b_t)
            # The atomic swap, occupancy bypass and hook firing live in
            # Match.swap_entities (shared with the !ent swap command).
            try:
                swapped, _log = match.swap_entities(aid, bid)
                match.surface_log(_log)
            except VTTError as ex:
                raise FormulaError(str(ex))
            if swapped:
                self._note_affected(aid)
                self._note_affected(bid)
            return swapped

        ns["move_entity"] = _move_entity
        ns["group_tp"] = _group_tp
        ns["move_step"]   = _move_step
        ns["push_entity"] = _push_entity
        ns["pull_entity"] = _pull_entity
        ns["swap_entities"] = _swap_entities
        ns["fire_tile_hook"] = _fire_tile_hook

        # Team-relationship predicates. All four resolve entity ids
        # through _eid (so they accept "self" / "this" / "current"
        # sentinels) and then read the team via Entity.team, which
        # honors the team_var rule rename. A "no team" entity has
        # team == None (or empty string by convention); team
        # comparisons treat that as a singleton-bucket — see the
        # docstrings above in _MATCH_FUNC_NAMES for the truth table.
        def _team_of(eid: str) -> Optional[str]:
            e = match.entities.get(eid)
            if e is None:
                raise FormulaError(
                    f"unknown entity id '{eid}'."
                )
            t = e.team
            if t is None or t == "":
                return None
            return t

        def _is_same_team(a_token: Any, b_token: Any) -> bool:
            """is_same_team(a, b): whether a and b are on one team (False when
            either has none)."""
            a = _eid(a_token); b = _eid(b_token)
            ta, tb = _team_of(a), _team_of(b)
            if ta is None or tb is None:
                return False
            return ta == tb

        def _is_hostile(a_token: Any, b_token: Any) -> bool:
            """is_hostile(a, b): whether a and b are not on one team (a unit
            with no team is hostile to everyone)."""
            # Inverse of is_same_team. Teamless entities are "hostile to
            # everyone" — they have no allies to spare from a friendly-
            # fire-off attack.
            return not _is_same_team(a_token, b_token)

        def _home_team(eid_t: Any) -> Optional[str]:
            """home_team(eid): the unit's own team (#344), the one it returns
            to when the statuses changing its team (a charm, a possession)
            end; its team when it holds none. A body part's is its body's,
            a corpse's the one it died with. None for no team."""
            from logic import HOME_TEAM_KEY as _HK, team_text as _tt
            eid = _eid(eid_t)
            e = match.entities.get(eid)
            if e is not None:
                return match.home_team(e)
            found = match.find_corpse(eid)
            if found is None:
                raise FormulaError(f"home_team: unknown entity id '{eid}'.")
            ent = found[2].get("entity") if isinstance(found[2], dict) \
                else None
            cv = ent.get("vars") if isinstance(ent, dict) else None
            if not isinstance(cv, dict):
                return None
            vn = ent.get("var_names") if isinstance(
                ent.get("var_names"), dict) else {}
            tv = str(vn.get("team_var") or match.rules.get("team_var",
                                                           "team"))
            v = _tt(cv[_HK] if _HK in cv else cv.get(tv))
            return None if v in (None, "") else str(v)

        def _is_part_of_team(a_token: Any, team: Any) -> bool:
            """is_part_of_team(eid, team): whether the unit's team (its body's,
            for a part) is `team`."""
            if not isinstance(team, str):
                raise FormulaError(
                    f"is_part_of_team(a, team): team must be a string, "
                    f"got {type(team).__name__}."
                )
            a = _eid(a_token)
            ta = _team_of(a)
            if ta is None:
                # Teamless: only matches the empty-string sentinel,
                # which we already convert to None — so is_part_of_team
                # against "" or absent never matches. Callers wanting
                # to test "is teamless" should compare entity[X].team
                # directly.
                return False
            return ta == team

        def _is_attackable(a_token: Any, b_token: Any) -> bool:
            """is_attackable(a, b): whether a may attack b: hostile, or on the
            same team while the friendlyfire rule is on; never a unit
            itself."""
            a = _eid(a_token); b = _eid(b_token)
            # An entity is never attackable by itself, regardless of
            # the friendlyfire rule. Self-targeting belongs in
            # separate "self-buff" / "self-damage" formula paths.
            if a == b:
                return False
            if bool(match.rules.get("friendlyfire", False)):
                # Friendly fire on: same-team and different-team alike
                # are valid attack targets. Only self is excluded.
                return True
            # Friendly fire off (default): same-team is protected;
            # otherwise the targeting rule matches is_hostile.
            return _is_hostile(a_token, b_token)

        ns["is_same_team"]   = _is_same_team
        ns["home_team"]      = _home_team
        ns["is_hostile"]     = _is_hostile
        ns["is_part_of_team"] = _is_part_of_team
        ns["is_attackable"]  = _is_attackable

        # ---- spatial-query helpers ----
        # Shared relation filter for entities_within / nearest_entity.
        # `relation` selects which other entities count, relative to the
        # reference entity `ref`. "" / "any" = no filter. The named
        # relations reuse the team-predicate closures above so they honor
        # team_var renames and the friendlyfire rule (for "attackable").
        def _relation_ok(relation: str, ref: str, other: str) -> bool:
            if relation in ("", "any"):
                return True
            if relation == "hostile":
                return _is_hostile(ref, other)
            if relation in ("ally", "same_team"):
                return _is_same_team(ref, other)
            if relation == "attackable":
                return _is_attackable(ref, other)
            raise FormulaError(
                f"unknown relation '{relation}'. Allowed: any, hostile, "
                f"ally, same_team, attackable."
            )

        def _candidates(ref_eid: str, relation: str, within: Any = None):
            """Yield (other_eid, entity) for every ALIVE entity other than
            ref_eid that passes the relation filter. `within` (a number)
            limits it to the units whose body may lie within that distance
            of the reference's, read from the unit index (a distance in any
            metric is at least the square-radius gap)."""
            ref_e = match.entities.get(ref_eid)
            if ref_e is None:
                raise FormulaError(f"unknown entity id '{ref_eid}'.")
            pool = match.entities.items()
            if within is not None and ref_e.map in match.maps \
                    and math.isfinite(within):
                r = max(-1, int(math.floor(within)))
                bx, by, bw, bh = match.body_box(ref_e)
                mp = match.maps[ref_e.map]
                x1, y1 = max(1, bx - r), max(1, by - r)
                x2 = min(mp.grid_width, bx + bw - 1 + r)
                y2 = min(mp.grid_height, by + bh - 1 + r)
                if r < 0 or x1 > x2 or y1 > y2:
                    pool = ()
                elif (x2 - x1 + 1) * (y2 - y1 + 1) <= 4 * len(match.entities):
                    pool = [(oid, match.entities[oid])
                            for oid in match._spatial.in_rect(
                                match, ref_e.map, x1, y1, x2, y2)]
            for oid, oe in pool:
                if oid == ref_eid or oe.map != ref_e.map:
                    continue
                if not oe.is_alive:
                    continue
                # Attached body parts aren't independent map targets — a
                # distance/AoE query resolves to the parent, not its parts.
                # A HIDDEN rider (inside a vehicle) is likewise off the board
                # for spatial queries; a visible rider (in a region slot) is
                # on its cell and stays targetable.
                if oe.is_glued_part or oe.is_hidden_rider:
                    continue
                if not _relation_ok(relation, ref_eid, oid):
                    continue
                yield oid, oe, ref_e

        def _ent_dist(ref_e, oe, mode):
            # Footprint-aware entity-to-entity distance = the gap between
            # the two axis-aligned footprint rectangles (nearest-cell
            # distance), combined per `mode`. Routed through the shared
            # Match.entity_gap_distance so the spatial enumerators and the
            # `near:` find predicate agree. For two 1×1 entities this
            # reduces to the old anchor-to-anchor distance.
            return match.entity_gap_distance(ref_e, oe, mode)

        def _entities_within(eid_token: Any, n: Any,
                             mode: Any = "square_radius_distance",
                             relation: Any = "") -> list:
            """entities_within(eid, n, mode='square_radius_distance',
            relation=''): ids of the units within distance n of the unit's
            body (nearest footprint cells), nearest first; relation filters
            any / hostile / ally / same_team / attackable. Loopable."""
            eid = _eid(eid_token)
            if isinstance(n, bool) or not isinstance(n, (int, float)):
                raise FormulaError(
                    f"entities_within(eid, n, ...): n must be a number, "
                    f"got {type(n).__name__}."
                )
            if not isinstance(relation, str):
                raise FormulaError(
                    "entities_within(...): relation must be a string."
                )
            match._rect_gap(1, 1, 1, 1, 1, 1, 1, 1, mode)   # a known metric
            scored = []
            for oid, oe, ref_e in _candidates(eid, relation, n):
                d = _ent_dist(ref_e, oe, mode)
                if d <= n:
                    scored.append((d, oid))
            scored.sort(key=lambda t: (t[0], name_key(t[1])))
            return [oid for _, oid in scored]

        def _nearest_entity(eid_token: Any, relation: Any = "",
                            mode: Any = "square_radius_distance",
                            tag: Any = None) -> str:
            """nearest_entity(eid, relation='', mode='square_radius_distance',
            tag=None): the id of the unit nearest to this one's body ('' when
            none), relation any / hostile / ally / same_team / attackable,
            tag= a tag filter its tags must match. The relation comes
            SECOND."""
            eid = _eid(eid_token)
            if not isinstance(relation, str):
                raise FormulaError(
                    "nearest_entity(...): relation must be a string."
                )
            from logic import tag_filter_matches
            f = _tag_filter_arg(tag, "nearest_entity") \
                if tag is not None else None
            best_id = ""
            best_d = None
            for oid, oe, ref_e in _candidates(eid, relation):
                if f is not None and not tag_filter_matches(
                        match.unit_tags(oe), f):
                    continue
                d = _ent_dist(ref_e, oe, mode)
                # Tie-break by id so the result is deterministic.
                if best_d is None or d < best_d or (
                        d == best_d and name_key(oid) < name_key(best_id)):
                    best_d = d
                    best_id = oid
            return best_id

        ns["entities_within"] = _entities_within
        ns["nearest_entity"]  = _nearest_entity

        def _extreme_var(which: str, ids: Any, path: Any) -> str:
            """Shared body for lowest_var / highest_var."""
            if not isinstance(path, str) or not path:
                raise FormulaError(
                    f"{which}_var(list, path): path must be a non-empty string.")
            if isinstance(ids, str):
                ids = [ids]
            try:
                seq = list(ids)
            except TypeError:
                raise FormulaError(
                    f"{which}_var(list, path): first argument must be a list "
                    f"of entity ids.")
            best_id, best_v = "", None
            for raw in seq:
                oid = _eid(raw)
                oe = match.entities.get(oid)
                if oe is None:
                    continue
                try:
                    val = _get_path(oe.vars, path)
                except FormulaError:
                    continue          # entities lacking the var are skipped
                try:
                    num = float(val)
                except (TypeError, ValueError):
                    continue          # non-numeric values aren't comparable
                if best_v is None:
                    best_id, best_v = oid, num
                elif (num < best_v) if which == "lowest" else (num > best_v):
                    best_id, best_v = oid, num
                elif num == best_v and name_key(oid) < name_key(best_id):
                    best_id = oid     # deterministic tie-break, like nearest_entity
            return best_id

        def _lowest_var(ids: Any, path: Any) -> str:
            """lowest_var(list, path): the id of the entity in `list` with the
            SMALLEST numeric value at dotted var `path` — the 'weakest target'
            pick. Feed it an enumerator: `lowest_var(entities_within(self, 5,
            'hostile'), 'hp')`. Entities that are missing the var or hold a
            non-numeric value are skipped; ties break on the lower id so the
            result is deterministic; '' when nothing qualifies (test with
            `== ''` before using it). Read-only."""
            return _extreme_var("lowest", ids, path)

        def _highest_var(ids: Any, path: Any) -> str:
            """highest_var(list, path): the id of the entity in `list` with the
            LARGEST numeric value at dotted var `path` — the 'biggest threat'
            pick. Same skip/tie-break/'' rules as lowest_var. Read-only."""
            return _extreme_var("highest", ids, path)

        ns["lowest_var"] = _lowest_var
        ns["highest_var"] = _highest_var

        def _chain_targets(from_token: Any, count: Any, max_jump: Any = 0,
                           relation: Any = "", mode: Any = None) -> list:
            """chain_targets(from_eid, count, max_jump=0, relation="", mode=None): up to
            `count` entity ids forming a CHAIN out of `from_eid` — each link
            the nearest alive eligible entity to the PREVIOUS link, never
            revisiting, within max_jump cells (0 / None = unlimited). The
            chain-lightning / bounce primitive: loop it and apply your own
            per-hop falloff (the GM owns the damage). `relation` filters
            eligibility (any / hostile / ally / same_team / attackable)
            relative to the ORIGIN `from_eid` (so a `hostile` chain bounces
            among the origin's enemies every hop, not the prior link's);
            distance is the body gap by `mode` (default the
            default_distance_metric rule). Near->far."""
            start = _eid(from_token)
            if match.entities.get(start) is None:
                raise FormulaError(f"chain_targets: unknown entity id '{start}'.")
            if isinstance(count, bool) or not isinstance(count, (int, float)):
                raise FormulaError("chain_targets(...): count must be a number.")
            n = int(count)
            cap = None
            if max_jump not in (None, 0):
                if isinstance(max_jump, bool) or not isinstance(max_jump, (int, float)):
                    raise FormulaError("chain_targets(...): max_jump must be a number.")
                cap = float(max_jump)
            cur = start
            out: list = []
            # Eligibility (relation) is judged against the ORIGIN, so the
            # pool is gathered once; each link examines what is left of it,
            # every candidate a step of formula_loop_limit (X26: a chain
            # through every unit cost the square of the unit count, with no
            # limit charged).
            pool = {oid: oe for oid, oe, _ref in _candidates(start, relation)}
            hidden = QUERY_HIDDEN.get()
            if hidden is not None:
                pool = {oid: oe for oid, oe in pool.items()
                        if not hidden(oid)}
            while len(out) < n and pool:
                # The jump distance is measured from the PREVIOUS link; with
                # a max_jump only the units the cell index finds near it are
                # examined, so a chain costs its length times the units
                # near each link.
                cur_e = match.entities.get(cur)
                if cap is not None:
                    near = [(oid, pool[oid]) for oid, _oe, _r in
                            _candidates(cur, "", within=cap) if oid in pool]
                else:
                    near = list(pool.items())
                _loop_charge(len(near), "chain_targets")
                best_id = ""
                best_d = None
                for oid, oe in near:
                    d = _ent_dist(cur_e, oe, mode or "square_radius")
                    if cap is not None and d > cap:
                        continue
                    if best_d is None or d < best_d or (
                        d == best_d and name_key(oid) < name_key(best_id)):
                        best_d = d
                        best_id = oid
                if not best_id:
                    break
                out.append(best_id)
                del pool[best_id]
                cur = best_id
            return out

        ns["chain_targets"] = _chain_targets

        # ---- footprint / large-entity accessors ----
        def _require_e(eid_t: Any, fn: str):
            eid = _eid(eid_t)
            e = match.entities.get(eid)
            if e is None:
                raise FormulaError(f"{fn}(...): unknown entity id '{eid}'.")
            return e

        def _footprint_width(eid_t: Any) -> int:
            """footprint_width(eid): the unit's body width in cells (1 for a
            one-cell unit; a glued part's is the body's it sits on)."""
            return match.entity_footprint(match.unglued_body(
                _require_e(eid_t, "footprint_width")))[0]

        def _footprint_height(eid_t: Any) -> int:
            """footprint_height(eid): the unit's body height in cells (1 for a
            one-cell unit; a glued part's is the body's it sits on)."""
            return match.entity_footprint(match.unglued_body(
                _require_e(eid_t, "footprint_height")))[1]

        def _unit_cells(e: Any, cells: Any) -> Any:
            """A unit's cell(s), [x, y, map] when the unit is on a map
            other than the formula's own (as corpse_at)."""
            if e.map != _default_map_name():
                return _tag_cells(_listify(cells), e.map)
            return cells

        def _footprint_cells(eid_t: Any) -> list:
            """footprint_cells(eid): every cell the unit's body covers, anchor
            first (loopable; [x, y, map] cells for a unit on another map).
            A glued part's are those of the body it sits on."""
            # List of (x,y) the entity covers; loopable + coord-readable.
            e = _require_e(eid_t, "footprint_cells")
            return _unit_cells(e, [(cx, cy) for cx, cy in
                                   match.body_cells(e)])

        def _occupies(eid_t: Any, x: Any, y: Any) -> bool:
            """occupies(eid, x, y): whether the unit's body covers the cell
            (a glued part's is the body it sits on)."""
            e = match.unglued_body(_require_e(eid_t, "occupies"))
            return match.entity_occupies(
                e, _coord_int(x, "occupies", "x"), _coord_int(y, "occupies", "y"))

        def _cell_entity(x: Any, y: Any) -> str:
            """cell_entity(x, y): the id of the unit blocking the cell, or ''
            when it is free (stackable units don't block; entities_at lists
            everyone covering it)."""
            # The blocking entity covering (x,y), or "" if the cell is free.
            occ = match.cell_occupant(
                _coord_int(x, "cell_entity", "x"),
                _coord_int(y, "cell_entity", "y"), mp=_cur_map())
            return occ or ""

        def _entity_center(eid_t: Any) -> tuple:
            """entity_center(eid): the centre cell of the unit's body, rounded
            down for an even size ([x, y, map] for a unit on another map)."""
            # The footprint's center CELL (rounding down for even sizes so
            # the result is always a covered integer cell).
            e = _require_e(eid_t, "entity_center")
            return _unit_cells(e, match.body_center(e))

        def _aoe_origin(eid_t: Any) -> tuple:
            """aoe_origin(eid): where an area effect cast by the unit starts:
            its body's centre cell, or its anchor under the aoe_origin_mode
            rule ([x, y, map] for a unit on another map)."""
            # Where an area effect cast BY this entity originates: its
            # center cell or its anchor, per the aoe_origin_mode rule.
            e = _require_e(eid_t, "aoe_origin")
            if str(match.rules.get("aoe_origin_mode", "center")) == "anchor":
                return _unit_cells(e, match.body_cells(e)[0])
            return _unit_cells(e, match.body_center(e))

        ns["footprint_width"] = _footprint_width
        ns["footprint_height"] = _footprint_height
        ns["footprint_cells"] = _footprint_cells
        ns["occupies"] = _occupies
        ns["cell_entity"] = _cell_entity
        ns["entity_center"] = _entity_center
        ns["aoe_origin"] = _aoe_origin

        def _exists(eid_t: Any) -> bool:
            """exists(eid): True while a unit of that id is in the match,
            alive or not (a destroyed body part still attached counts); False
            for an id nothing holds, or None. A corpse isn't a unit:
            has_corpse(eid) tests one."""
            if eid_t is None:
                return False
            return _eid(eid_t) in match.entities

        def _is_alive(eid_t: Any) -> bool:
            """is_alive(eid): True when a unit of that id is in the match and
            alive (the alive_condition rule, else hp above 0 or
            indestructible); False for a dead or destroyed one, an id nothing
            holds, or None."""
            if eid_t is None:
                return False
            e = match.entities.get(_eid(eid_t))
            return e is not None and bool(e.is_alive)

        def _cell_behind(target_t: Any, origin: Any) -> Any:
            """cell_behind(target, origin): the cell just past the target's
            body, seen from `origin` (a unit, read as its whole body, or a
            cell [x, y]): where a knockback lands or a backstabber stands.
            Seen from a cell level with a side of the body, or from a unit
            whose body shares a row or a column with it, it is the cell
            straight across, level with `origin` (the shared row or column
            nearest the unit's middle); seen from past a corner, the cell
            past the opposite corner. None when it is off the map or a void,
            when `origin` is on another map, or when `origin` is inside the
            body."""
            e = match.unglued_body(_require_e(target_t, "cell_behind"))
            mp = match.map_of(e)
            if isinstance(origin, (list, tuple)):
                if len(origin) not in (2, 3) or not all(
                        _is_num(v) for v in origin[:2]):
                    raise FormulaError("cell_behind(target, origin): origin must "
                                       "be a unit or a cell [x, y].")
                if len(origin) == 3 and origin[2] != mp.name:
                    return None
                ox, oy = float(origin[0]), float(origin[1])
                ox0 = ox1 = ox
                oy0 = oy1 = oy
            else:
                o = match.unglued_body(_require_e(origin, "cell_behind"))
                if o.map != e.map:
                    return None
                if o.is_region_part:
                    ocx, ocy = match.body_center(o)
                    ox, oy = float(ocx), float(ocy)
                else:   # exact: an even body's middle lies on a grid line
                    w, h = match.entity_footprint(o)
                    ox, oy = o.x + (w - 1) / 2, o.y + (h - 1) / 2
                ocells = match.entity_cells(o)
                ox0, ox1 = (min(c[0] for c in ocells),
                            max(c[0] for c in ocells))
                oy0, oy1 = (min(c[1] for c in ocells),
                            max(c[1] for c in ocells))
            cells = match.entity_cells(e)
            xs = [c[0] for c in cells]
            ys = [c[1] for c in cells]
            x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
            # Past the body along each axis `origin` lies outside of; level
            # with `origin` along an axis it shares with the body (a unit's
            # whole body counts: an even one's middle lies on a grid line, so
            # a 2x2 ogre beside a hero stood past its corner; user call).
            dx = 1 if ox1 < x0 else -1 if ox0 > x1 else 0
            dy = 1 if oy1 < y0 else -1 if oy0 > y1 else 0
            if dx == 0 and dy == 0:
                return None

            def along(d: int, o: float, o0: float, o1: float,
                      lo: int, hi: int) -> int:
                if d > 0:
                    return hi + 1
                if d < 0:
                    return lo - 1
                return int(min(max(math.floor(o), lo, math.ceil(o0)),
                               hi, math.floor(o1)))
            bx = along(dx, ox, ox0, ox1, x0, x1)
            by = along(dy, oy, oy0, oy1, y0, y1)
            if not mp.in_bounds(bx, by):
                return None
            return _unit_cells(e, [bx, by])

        ns["exists"] = _exists
        ns["is_alive"] = _is_alive
        ns["cell_behind"] = _cell_behind

        # ---- group iteration ----
        def _group_members(name: Any) -> list:
            """group_members(name): the ids in group `name`, in the order they
            joined (loopable; [] for no such group)."""
            if not isinstance(name, str):
                raise FormulaError(
                    "group_members(name): name must be a string."
                )
            # Returns the live list copy (insertion order). The for-loop
            # iterates a snapshot, so concurrent group_add / group_remove
            # during iteration is safe even though they mutate this list.
            return list(match.groups.get(name, []))
        ns["group_members"] = _group_members

        # ---- status data accessors ----
        # Mirror the tile_* shape: dotted-string paths into the per-status
        # data dict, raise on missing path for get, bool returns for
        # has / has_path / del / add / remove.

        def _status_data(eid: str, name: str, must_exist: bool):
            e = match.entities.get(eid)
            if e is None:
                raise FormulaError(f"unknown entity id '{eid}'.")
            data = e.status.get(name)
            if data is None:
                if must_exist:
                    raise FormulaError(
                        f"entity '{eid}' has no status '{name}'."
                    )
                return None, e
            return data, e

        def _status_read_view(name: str, data: Any) -> Any:
            """The instance `data` of status `name` read through its level
            entries (#259): what they give at its level, the instance's own
            keys on top."""
            if not isinstance(data, dict):
                return data
            ldata, _src = match.status_level_data(
                name, match.status_level(data))
            if not ldata:
                return data
            from logic import merge_layer
            return merge_layer(ldata, data)

        def _status_has(eid_t: Any, name: Any) -> bool:
            """status_has(eid, name): whether the unit has status `name`."""
            eid = _eid(eid_t)
            if not isinstance(name, str):
                raise FormulaError("status_has(eid, name): name must be a string.")
            e = match.entities.get(eid)
            if e is None:
                raise FormulaError(f"unknown entity id '{eid}'.")
            return name in e.status

        def _status_active(eid_t: Any, name: Any) -> bool:
            """status_active(eid, name): whether the unit holds status
            `name` and it isn't suppressed (#340: its suspended_while /
            suspended_by holds, so it gives nothing while status_has stays
            true)."""
            eid = _eid(eid_t)
            if not isinstance(name, str):
                raise FormulaError("status_active(eid, name): name must be "
                                   "a string.")
            if eid not in match.entities:
                raise FormulaError(f"unknown entity id '{eid}'.")
            return match.status_active(eid, name)

        def _status_level_fn(eid_t: Any, name: Any) -> Any:
            """status_level(eid, name): the level of the unit's status
            `name` (1 when it holds no level), 0 when the unit lacks it, so
            no status_has guard is needed."""
            eid = _eid(eid_t)
            if not isinstance(name, str):
                raise FormulaError("status_level(eid, name): name must be a string.")
            data, _ = _status_data(eid, name, must_exist=False)
            if data is None:
                return 0
            return match.status_level(data)

        def _status_duration(eid_t: Any, name: Any) -> Any:
            """status_duration(eid, name): the duration left on the unit's
            status `name` (read through its level entries as status_get),
            0 when the unit lacks it, None for a permanent status (one
            without a duration)."""
            eid = _eid(eid_t)
            if not isinstance(name, str):
                raise FormulaError("status_duration(eid, name): name must be a string.")
            data, _ = _status_data(eid, name, must_exist=False)
            if data is None:
                return 0
            view = _status_read_view(name, data)
            d = view.get("duration") if isinstance(view, dict) else None
            if isinstance(d, bool) or not isinstance(d, (int, float)):
                return None
            return d

        def _status_has_path(eid_t: Any, name: Any, path: Any) -> bool:
            """status_has_path(eid, name, path): whether the unit's status
            `name` has the field at the dotted path (False when it lacks the
            status)."""
            eid = _eid(eid_t)
            if not isinstance(name, str):
                raise FormulaError("status_has_path(eid, name, path): name must be a string.")
            if not isinstance(path, str) or not path:
                raise FormulaError("status_has_path(eid, name, path): path must be a non-empty string.")
            data, _ = _status_data(eid, name, must_exist=False)
            if data is None:
                return False
            cur = _status_read_view(name, data)
            for k in path.split("."):
                if not isinstance(cur, dict) or k not in cur:
                    return False
                cur = cur[k]
            return True

        def _status_get(eid_t: Any, name: Any, path: Any,
                        default: Any = _GET_MISSING) -> Any:
            """status_get(eid, name, path[, default]): read a field of the
            unit's status instance (a dotted path such as 'level' or
            'duration'). A field the instance lacks is read from the
            definition's level entries matching its level (#259). A unit
            without the status, or a missing field, is an error unless
            `default` is given (#652); a missing unit stays an error."""
            eid = _eid(eid_t)
            if not isinstance(name, str):
                raise FormulaError("status_get(eid, name, path): name must be a string.")
            if not isinstance(path, str) or not path:
                raise FormulaError("status_get(eid, name, path): path must be a non-empty string.")
            if default is not _GET_MISSING:
                e0 = match.entities.get(eid)
                if e0 is None:
                    raise FormulaError(f"unknown entity id '{eid}'.")
                if name not in e0.status:
                    return copy.deepcopy(default)
                cur0 = _status_read_view(name, _status_data(
                    eid, name, must_exist=True)[0])
                for k in path.split("."):
                    if not isinstance(cur0, dict) or k not in cur0:
                        return copy.deepcopy(default)
                    cur0 = cur0[k]
                return copy.deepcopy(cur0)
            data, _ = _status_data(eid, name, must_exist=True)
            cur = _status_read_view(name, data)
            keys = path.split(".")
            for i, k in enumerate(keys):
                if not isinstance(cur, dict) or k not in cur:
                    where = ".".join(keys[:i + 1])
                    raise FormulaError(
                        f"status '{eid}.{name}' has no value at '{where}'."
                    )
                cur = cur[k]
            return copy.deepcopy(cur)

        def _status_set(eid_t: Any, name: Any, path: Any, value: Any) -> Any:
            """status_set(eid, name, path, value): set a field of the unit's
            status instance (a dotted path; a level is held to the
            definition's max_level) and return what was stored.
            on_status_changed fires."""
            eid = _eid(eid_t)
            if not isinstance(name, str):
                raise FormulaError("status_set(eid, name, path, value): name must be a string.")
            if not isinstance(path, str) or not path:
                raise FormulaError("status_set(eid, name, path, value): path must be a non-empty string.")
            e = match.entities.get(eid)
            if e is None:
                raise FormulaError(f"unknown entity id '{eid}'.")
            try:
                check_store_path(path, "status path")
                value = checked_status_value(path, value, f"status '{eid}.{name}'")
                from logic import check_status_self_grant
                check_status_self_grant(name, path, value)
            except VTTError as ex:
                raise FormulaError(str(ex))
            try:
                owned = _own_value(value)
            except VTTError as ex:
                raise FormulaError(str(ex))
            keys = path.split(".")
            before = copy.deepcopy(e.status[name]) if name in e.status else None
            data = e.status.get(name, {})
            # A refused path leaves no empty status behind (L35).
            try:
                match.status_path_write(name, data, path, owned,
                                        f"status '{eid}.{name}'")
            except VTTError as ex:
                raise FormulaError(str(ex))
            e.status[name] = data
            after = copy.deepcopy(e.status[name])
            match.surface_log(match._emit_status_diff(
                eid, name, before, after,
                written=keys[0] in ("level", "duration")))
            self._note_affected(eid)
            # What is stored (a level is held to the definition's max_level).
            inst = e.status.get(name) if eid in match.entities else None
            node: Any = inst
            for k in keys:
                node = node.get(k) if isinstance(node, dict) else None
            return node if node is not None else value

        def _status_del(eid_t: Any, name: Any, path: Any) -> bool:
            """status_del(eid, name, path): delete a field of the unit's status
            instance (a dotted path); False when there was none.
            on_status_changed fires."""
            eid = _eid(eid_t)
            if not isinstance(name, str):
                raise FormulaError("status_del(eid, name, path): name must be a string.")
            if not isinstance(path, str) or not path:
                raise FormulaError("status_del(eid, name, path): path must be a non-empty string.")
            data, _ = _status_data(eid, name, must_exist=False)
            if data is None:
                return False
            before = copy.deepcopy(data)
            keys = path.split(".")
            chain = [data]
            for i, k in enumerate(keys[:-1]):
                cur = chain[-1]
                if not isinstance(cur, dict) or k not in cur:
                    return False
                chain.append(cur[k])
            leaf = chain[-1]
            if not isinstance(leaf, dict) or keys[-1] not in leaf:
                return False
            del leaf[keys[-1]]
            for i in range(len(chain) - 1, 0, -1):
                if chain[i]:
                    break
                del chain[i - 1][keys[i - 1]]
            after = copy.deepcopy(match.entities[eid].status.get(name))
            match.surface_log(match._emit_status_diff(eid, name, before,
                                                      after))
            self._note_affected(eid)
            return True

        def _status_add(eid_t: Any, name: Any) -> bool:
            """status_add(eid, name): give the unit an empty status `name` (no
            definition, stacking or resistance: status_apply does those);
            False when it already has it. The status hooks fire."""
            eid = _eid(eid_t)
            if not isinstance(name, str):
                raise FormulaError("status_add(eid, name): name must be a string.")
            e = match.entities.get(eid)
            if e is None:
                raise FormulaError(f"unknown entity id '{eid}'.")
            if name in e.status:
                return False
            e.status[name] = {}
            match.surface_log(match._emit_status_diff(eid, name, None, {}))
            self._note_affected(eid)
            return True

        def _status_remove(eid_t: Any, name: Any) -> bool:
            """status_remove(eid, name): take status `name` off the unit; False
            when it didn't have it. on_status_removed fires (removed_by
            `removed`, or `expired` inside the status's own tick)."""
            return _remove_status(eid_t, name, None)

        def _remove_status(eid_t: Any, name: Any, cause: Optional[str]) -> bool:
            """status_remove with the removal's cause (`removed_by`)."""
            eid = _eid(eid_t)
            if not isinstance(name, str):
                raise FormulaError("status_remove(eid, name): name must be a string.")
            e = match.entities.get(eid)
            if e is None:
                raise FormulaError(f"unknown entity id '{eid}'.")
            if name not in e.status:
                return False
            before = copy.deepcopy(e.status[name])
            del e.status[name]
            match.surface_log(match._emit_status_diff(eid, name, before,
                                                      None, removed_by=cause))
            self._note_affected(eid)
            return True

        _NO_SOURCE = object()

        def _status_source_arg(fname: str, source: Any) -> Optional[str]:
            """A status application's source (#227): a unit, None = none;
            not given = the unit whose action runs (an action body, a
            reaction's half), else none."""
            if source is _NO_SOURCE:
                import action as _action
                origin = _action.ACTION_ORIGIN.get()
                return origin[0] if origin is not None and \
                    origin[0] in match.entities else None
            if source is None:
                return None
            sid, _se = _resolve_entity(source, fname)
            return sid

        def _do_status_apply(fname: str, eid_t: Any, name: Any,
                             level: Any, duration: Any, force: bool,
                             rounding: Any = None,
                             source: Any = _NO_SOURCE,
                             stack: Any = None) -> bool:
            eid = _eid(eid_t)
            src = _status_source_arg(fname, source)
            if stack is not None and not isinstance(stack, str):
                raise FormulaError(f"{fname}(...): stack= is a mode name.")
            if not isinstance(name, str):
                raise FormulaError(f"{fname}(eid, name, ...): name must be a string.")
            for label, v in (("level", level), ("duration", duration)):
                if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float))):
                    raise FormulaError(f"{fname}(...): {label} must be a number.")
            lv = None if level is None else int(level)
            du = None if duration is None else int(duration)
            for label, v in (("level", lv), ("duration", du)):
                if v is not None and v < 0:
                    raise FormulaError(f"{fname}(...): {label} can't be "
                                       f"negative, got {v}.")
            from logic import RESIST_ROUNDINGS
            if rounding is not None and rounding not in RESIST_ROUNDINGS:
                raise FormulaError(f"{fname}(...): rounding= takes "
                                   f"{', '.join(RESIST_ROUNDINGS)}.")
            refused: List[str] = []
            try:
                match.surface_log(match.apply_status(eid, name, lv, du,
                                                     force=force,
                                                     rounding=rounding,
                                                     source=src,
                                                     stack=stack,
                                                     refused=refused))
            except (VTTError, NotFound) as ex:
                raise FormulaError(str(ex))
            self._note_affected(eid)
            return not refused

        def _status_apply(eid_t: Any, name: Any,
                          level: Any = None, duration: Any = None,
                          rounding: Any = None,
                          source: Any = _NO_SOURCE,
                          stack: Any = None) -> bool:
            """status_apply(eid, name, level=None, duration=None, rounding=None, source=..., stack=None):
            apply a status, honoring its definition's stack mode (else the
            status_default_stack rule) when already present AND the target's
            resistance / weakness / immunity (an immune or fully-resisted
            application is a silent no-op; flat and percentile resistance
            change the applied level, or the duration per the status's
            resist_affects, rounded per `rounding=`, else the definition's
            resist_rounding, else the status_resist_rounding rule). Seeds the
            definition's default data on a first application. `source` (a
            unit, default the unit whose action runs, None = none) records
            who applied it: status_source(eid, name), the default attacker
            of the damage its tick deals. `stack` names this application's
            own stack mode (refresh, add_level, extend, replace, none; on a
            status holding layers extend lengthens every layer, add_level
            raises the top / newest one, refresh and replace act on the
            layer at the applied level: `stack='extend'` adds turns to
            every layer of a buff). Returns whether it landed: False when
            it was refused (immune, resisted, blocked by another status or
            by a tag), as status_apply_block_reason explains."""
            return _do_status_apply("status_apply", eid_t, name, level,
                                    duration, False, rounding, source, stack)

        def _status_resisted(eid_t: Any, name: Any, level: Any = 1,
                             duration: Any = None,
                             rounding: Any = None) -> dict:
            """status_resisted(eid, name, level=1, duration=None, rounding=None):
            what an application of status `name` at `level` (and
            `duration`) would land at on the unit after its resistance and
            weakness (#232), changing nothing: {immune, applies, level,
            duration}. The level / duration the status's resist_affects
            leaves alone come back as given."""
            from logic import RESIST_ROUNDINGS
            eid = _eid(eid_t)
            if not isinstance(name, str):
                raise FormulaError("status_resisted(eid, name): name must be a string.")
            e = match.entities.get(eid)
            if e is None:
                raise FormulaError(f"unknown entity id '{eid}'.")
            for label, v in (("level", level), ("duration", duration)):
                if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float))):
                    raise FormulaError(f"status_resisted(...): {label} must be a number.")
            if rounding is not None and rounding not in RESIST_ROUNDINGS:
                raise FormulaError("status_resisted(...): rounding= takes "
                                   + ", ".join(RESIST_ROUNDINGS) + ".")
            lv = 1 if level is None else int(level)
            du = None if duration is None else int(duration)
            inst = e.status.get(name)
            at = match.status_level(inst) if inst is not None else lv
            affects = match.resist_affects(name, at)
            out = {"immune": False, "applies": True, "level": lv,
                   "duration": du}
            for key, base, on in (("level", lv, affects in ("level", "both")),
                                  ("duration", du,
                                   affects in ("duration", "both")
                                   and du is not None)):
                f = match.resist_fold(eid, name, base if on else lv,
                                      rounding=rounding, level=at)
                if f["immune"]:
                    out.update(immune=True, applies=False)
                    return out
                if on and f["steps"]:
                    out[key] = f["value"]
                    if not f["applies"]:
                        out["applies"] = False
            return out

        def _status_dispel(eid_t: Any, token: Any, max: Any = 0) -> int:
            """status_dispel(eid, token, max=0): remove every status on `eid`
            matching `token` — a status name, a `tag:<x>` token, or a CSV of
            either (same convention as removes/blocked_by). `max` > 0 caps how
            many are removed (by name order); 0 = all. Fires on_status_removed
            per removal. Returns the number removed. (Token-only — no
            'undispellable' guard.)"""
            eid = _eid(eid_t)
            if not isinstance(token, str):
                raise FormulaError("status_dispel(eid, token, ...): token must be a string.")
            if isinstance(max, bool) or not isinstance(max, (int, float)):
                raise FormulaError("status_dispel(...): max must be a number.")
            try:
                n, _log = match.dispel_statuses(eid, token, int(max))
                match.surface_log(_log)
            except (VTTError, NotFound) as ex:
                raise FormulaError(str(ex))
            self._note_affected(eid)
            return n

        def _status_transfer(from_t: Any, to_t: Any, name: Any) -> bool:
            """status_transfer(from_eid, to_eid, name): MOVE a status from one
            entity to another. It leaves the source (on_status_removed fires)
            and re-applies on the destination honoring the dest's stacking +
            resistance/immunity — a RESISTIBLE move: if the dest resists or is
            immune the status is consumed (gone from source, doesn't stick).
            Carries level + duration, and the moved instance keeps its
            custom fields (onto an existing instance only the stacking
            applies). Returns True iff it
            LANDED on the destination; False if the source lacked it / from==to
            / the dest rejected it."""
            fid = _eid(from_t)
            tid = _eid(to_t)
            if not isinstance(name, str):
                raise FormulaError("status_transfer(from, to, name): name must be a string.")
            try:
                landed, _log = match.transfer_status(fid, tid, name)
                match.surface_log(_log)
            except (VTTError, NotFound) as ex:
                raise FormulaError(str(ex))
            self._note_affected(fid)
            self._note_affected(tid)
            return landed

        def _status_force(eid_t: Any, name: Any,
                          level: Any = None, duration: Any = None,
                          source: Any = _NO_SOURCE,
                          stack: Any = None) -> bool:
            """status_force(eid, name, level=None, duration=None, source=..., stack=None): like
            status_apply but IGNORES the target's resistance/immunity — the
            level/increment lands at full strength regardless (cross-status
            blocked_by and the part immune/redirect rules are still honored).
            The 'forced affliction' counterpart to status_apply; `source` as
            there, `stack` and the result as status_apply's."""
            return _do_status_apply("status_force", eid_t, name, level,
                                    duration, True, None, source, stack)

        def _status_source(eid_t: Any, name: Any) -> Any:
            """status_source(eid, name): the unit that applied status `name`
            on `eid` (status_apply's `source`), while it is in the match;
            None otherwise (no source, the unit gone, no such status)."""
            eid, _e = _resolve_entity(eid_t, "status_source")
            if not isinstance(name, str):
                raise FormulaError("status_source(eid, name): name must be "
                                   "a string.")
            return match.status_source(eid, name)
        ns["status_source"] = _status_source

        def _status_held_by(eid_t: Any, name: Any) -> List[str]:
            """status_held_by(eid, name): what holds status `name` on `eid`:
            the zones granting it (by name), the tiles granting it
            (`tile:<map>:<x>,<y>`, #290) and the items or class granting
            it (`item:<path>`, W21); [] for a status the unit got otherwise
            or lacks. A cleanse skips the held ones with
            `if not status_held_by(u, s)`."""
            eid, e = _resolve_entity(eid_t, "status_held_by")
            if not isinstance(name, str):
                raise FormulaError("status_held_by(eid, name): name must be "
                                   "a string.")
            inst = e.status.get(name)
            got = inst.get(ZONE_GRANT_KEY) if isinstance(inst, dict) else None
            return [str(z) for z in got] if isinstance(got, list) else []
        ns["status_held_by"] = _status_held_by

        # ---- sizes (#242) ----
        # A size reference is a unit (its body's total, or with own=True its
        # own number), a corpse id (the total it died with) or a number. A
        # category argument is a category name or a number.

        def _sizes_check(fname: str, scale: bool = False) -> None:
            if not match.sizes_on():
                raise FormulaError(
                    f"{fname}(...): sizes are off on this match "
                    f"(size_enabled).")
            if scale and not match.size_scale():
                raise FormulaError(
                    f"{fname}(...): this system defines no size categories "
                    f"(size_categories).")

        def _size_ref(x: Any, own: Any, fname: str,
                      cat_ok: bool = False) -> Any:
            """A size reference's number. In a reader's view (`$()`) whose
            body size private_size_display hides: None, or with `cat_ok`
            (a question about the category) a number standing for the
            category under `category`."""
            _sizes_check(fname)
            if isinstance(x, (int, float)) and not isinstance(x, bool):
                if not size_number_ok(x):
                    raise FormulaError(
                        f"{fname}(...): a size is a finite number of at "
                        f"most {SIZE_LIMIT} either way.")
                return x
            if x is None or not isinstance(x, str):
                eid = _eid(x)        # refuses with the usual wording
            else:
                eid = ctx.resolve_who(x)
            e = match.entities.get(eid)
            if e is not None:
                hid = getattr(match, "_view_size_hidden", None) or {}
                mode = hid.get(match.body_root(e).id)
                if mode is not None:
                    if mode != "category" or not cat_ok:
                        return None
                    return _category_stand_in(match.body_root(e))
                info = match.size_info(e)
                return info["own"] if own else info["total"]
            found = match.find_corpse(eid)
            if found is not None:
                t = match.size_of_corpse(eid)
                if t is None and cat_ok and getattr(
                        match, "_view_size_hidden", None) is not None:
                    # A reader's view whose corpse total is hidden: its
                    # stored category, when that shows.
                    ent = found[2].get("entity") if isinstance(
                        found[2], dict) else None
                    cv = ent.get("vars") if isinstance(ent, dict) else None
                    if isinstance(cv, dict):
                        return _category_stand_in(cv)
                return t
            raise FormulaError(f"{fname}(...): unknown entity id '{eid}'.")

        def _category_stand_in(holder: Any) -> Any:
            """A number inside the category `holder` (a body root, or a
            corpse's vars) shows: its stored size category, for the
            category questions under a hidden size."""
            vars_ = holder if isinstance(holder, dict) else holder.vars
            text = vars_.get(match.size_names()[1])
            scale = match.size_scale()
            idx = match.size_rank_of(text) if isinstance(text, str) \
                else None
            if idx is None:
                return None
            if scale[idx][1] is not None:
                return scale[idx][1]
            return scale[1][1] - 1 if len(scale) > 1 else 0

        def _size_bounds(cat: Any, fname: str) -> Tuple[Any, Any]:
            """(start, next start) of category `cat` (None at an open end);
            a number is its own start and end."""
            if isinstance(cat, (int, float)) and not isinstance(cat, bool):
                if not size_number_ok(cat):
                    raise FormulaError(
                        f"{fname}(...): a size is a finite number of at "
                        f"most {SIZE_LIMIT} either way.")
                return cat, None
            if not isinstance(cat, str):
                raise FormulaError(
                    f"{fname}(...): a size category is a name or a number, "
                    f"got {cat!r}.")
            _sizes_check(fname, scale=True)
            scale = match.size_scale()
            idx = match.size_rank_of(cat)
            if idx is None:
                raise FormulaError(
                    f"{fname}(...): `{cat}` isn't a size category (the "
                    f"scale: {', '.join(n for n, _s in scale)}).")
            nxt = scale[idx + 1][1] if idx + 1 < len(scale) else None
            return scale[idx][1], nxt

        def _size_of(x: Any, own: Any = False) -> Any:
            """size_of(x, own=False): the size number of `x`: a unit's
            body total (its own number plus its parts' per size_total_mode;
            a body part answers with its creature's total), a corpse's total
            at death, or a number given as is. own=True gives the unit's own
            number (a part without one reads its body root's under
            size_parts_inherit, else None)."""
            return _size_ref(x, own, "size_of")

        def _size_class(x: Any, own: Any = False) -> Any:
            """size_class(x, own=False): the size category `x` falls in
            (a unit, a corpse or a number, as size_of reads it); None for a
            size that is None."""
            _sizes_check("size_class", scale=True)
            n = _size_ref(x, own, "size_class", cat_ok=True)
            return match.size_category_of(n) if n is not None else None

        def _size_is(x: Any, cat: Any, own: Any = False) -> bool:
            """size_is(x, category, own=False): whether `x`'s size falls in
            `category` (a name, or a number standing for its category)."""
            _sizes_check("size_is", scale=True)
            n = _size_ref(x, own, "size_is", cat_ok=True)
            _size_bounds(cat, "size_is")      # a mistyped name is refused
            if isinstance(cat, (int, float)) and not isinstance(cat, bool):
                cat = match.size_category_of(cat)
            if n is None:
                return False
            return match.size_category_of(n) == cat

        def _size_at_least(x: Any, cat: Any, own: Any = False) -> bool:
            """size_at_least(x, category, own=False): whether `x`'s size is
            in `category` or above (`size_at_least(target, 'large')`); a
            number compares as size >= that number."""
            n = _size_ref(x, own, "size_at_least",
                          cat_ok=isinstance(cat, str))
            lo, _hi = _size_bounds(cat, "size_at_least")
            if n is None:
                return False
            return lo is None or n >= lo

        def _size_at_most(x: Any, cat: Any, own: Any = False) -> bool:
            """size_at_most(x, category, own=False): whether `x`'s size is
            in `category` or below; a number compares as size <= that
            number."""
            n = _size_ref(x, own, "size_at_most",
                          cat_ok=isinstance(cat, str))
            _lo, hi = _size_bounds(cat, "size_at_most")
            if isinstance(cat, (int, float)) and not isinstance(cat, bool):
                return n is not None and n <= cat
            if n is None:
                return False
            return hi is None or n < hi

        def _size_rank(x: Any, own: Any = False) -> Any:
            """size_rank(x, own=False): the position of `x`'s size category
            in the scale, 0 for the first (`size_categories()` lists them);
            None for a size that is None."""
            _sizes_check("size_rank", scale=True)
            n = _size_ref(x, own, "size_rank", cat_ok=True)
            if n is None:
                return None
            return match.size_rank_of(match.size_category_of(n))

        def _size_steps(a: Any, b: Any, own: Any = False) -> Any:
            """size_steps(a, b, own=False): how many categories `b`'s size
            sits above `a`'s (negative when below, 0 in the same one): a
            grapple against a target two sizes larger reads 2. None when
            either size is None."""
            _sizes_check("size_steps", scale=True)
            ra = _size_rank(a, own)
            rb = _size_rank(b, own)
            if ra is None or rb is None:
                return None
            return rb - ra

        def _size_range(cat: Any) -> list:
            """size_range(category): [start, next_start] of a size category:
            the sizes from start (inclusive) up to next_start (exclusive);
            None for the first category's start and the last's end."""
            _sizes_check("size_range", scale=True)
            if not isinstance(cat, str):
                raise FormulaError(
                    "size_range(category): category must be a name.")
            lo, hi = _size_bounds(cat, "size_range")
            return [lo, hi]

        def _size_categories() -> list:
            """size_categories(): the size category names, smallest first
            (loopable)."""
            _sizes_check("size_categories")
            return [n for n, _s in match.size_scale()]

        ns["size_of"]         = _size_of
        ns["size_class"]      = _size_class
        ns["size_is"]         = _size_is
        ns["size_at_least"]   = _size_at_least
        ns["size_at_most"]    = _size_at_most
        ns["size_rank"]       = _size_rank
        ns["size_steps"]      = _size_steps
        ns["size_range"]      = _size_range
        ns["size_categories"] = _size_categories

        ns["status_has"]      = _status_has
        ns["status_active"]   = _status_active
        ns["status_level"]    = _status_level_fn
        ns["status_duration"] = _status_duration
        ns["status_has_path"] = _status_has_path
        ns["status_get"]      = _status_get
        ns["status_resisted"] = _status_resisted

        def _status_level_data(eid_t: Any, name: Any, level: Any = None) -> dict:
            """status_level_data(eid, name, level=None): what status `name`'s
            level entries (#259, `!status level`) give the unit's instance
            at its level, layered (`N+` by ascending N, then the exact
            level); `level=` reads them at another level. The instance's
            own keys win over these where it holds them."""
            eid = _eid(eid_t)
            if not isinstance(name, str):
                raise FormulaError("status_level_data(eid, name): name must be a string.")
            if level is None:
                data, _ = _status_data(eid, name, must_exist=True)
                level = match.status_level(data)
            elif isinstance(level, bool) or not isinstance(level, (int, float)):
                raise FormulaError("status_level_data(...): level= must be a number.")
            elif eid not in match.entities:
                raise FormulaError(f"unknown entity id '{eid}'.")
            return copy.deepcopy(match.status_level_data(name, level)[0])
        ns["status_level_data"] = _status_level_data
        ns["status_set"]      = _status_set
        ns["status_del"]      = _status_del
        ns["status_add"]      = _status_add
        ns["status_remove"]   = _status_remove
        ns["status_dispel"]   = _status_dispel
        ns["status_transfer"] = _status_transfer
        ns["status_apply"]    = _status_apply
        ns["status_force"]    = _status_force

        # ---- status tags / resistance introspection ----
        def _status_tags(name: Any) -> list:
            """status_tags(name): the tag list of a status DEFINITION
            (loopable; [] if undefined or untagged)."""
            if not isinstance(name, str):
                raise FormulaError("status_tags(name): name must be a string.")
            return list(match.status_def_tags(name))

        def _status_has_tag(eid_t: Any, name: Any, tag: Any) -> bool:
            """status_has_tag(eid, name, filter): True iff `eid` has status
            `name` and its definition's tags match the tag filter (a tag, a
            list = any of them, or an expression)."""
            eid = _eid(eid_t)
            if not isinstance(name, str):
                raise FormulaError("status_has_tag(eid, name, tag): name must be a string.")
            f = _tag_filter_arg(tag, "status_has_tag")
            e = match.entities.get(eid)
            if e is None:
                raise FormulaError(f"unknown entity id '{eid}'.")
            return name in e.status and tag_filter_matches(
                match.status_def_tags(name), f)

        def _statuses_with_tag(eid_t: Any, tag: Any) -> list:
            """statuses_with_tag(eid, filter): names of statuses on `eid`
            whose definition's tags match the tag filter (loopable, sorted)
            — e.g. loop it to clear every 'debuff'-tagged status."""
            eid = _eid(eid_t)
            f = _tag_filter_arg(tag, "statuses_with_tag")
            e = match.entities.get(eid)
            if e is None:
                raise FormulaError(f"unknown entity id '{eid}'.")
            return _by_name(s for s in e.status
                          if tag_filter_matches(match.status_def_tags(s), f))

        def _status_resist_of(eid_t: Any, name: Any) -> int:
            """status_resist_of(eid, name): the aggregated level-reduction
            `eid` has against status `name` (0 if none / immune)."""
            eid = _eid(eid_t)
            if not isinstance(name, str):
                raise FormulaError("status_resist_of(eid, name): name must be a string.")
            if eid not in match.entities:
                raise FormulaError(f"unknown entity id '{eid}'.")
            return match.status_resistance(eid, name)[1]

        def _is_status_immune(eid_t: Any, name: Any) -> bool:
            """is_status_immune(eid, name): True iff `eid` is immune to
            status `name` (an aggregated immune token matches)."""
            eid = _eid(eid_t)
            if not isinstance(name, str):
                raise FormulaError("is_status_immune(eid, name): name must be a string.")
            if eid not in match.entities:
                raise FormulaError(f"unknown entity id '{eid}'.")
            return match.status_resistance(eid, name)[0]

        # ---- universal status counters (durations / charges) ----
        # Add/subtract/set any numeric field on a live status instance,
        # auto-removing the status when the counter reaches <=0. The same
        # tool for time-based durations AND per-trigger charges (charges
        # just aren't auto-decremented by the tick clock — the GM calls
        # status_counter_add(-1) from whatever the trigger is).
        def _status_counter(eid_t: Any, name: Any, field: str,
                            amount: float, absolute: bool) -> Any:
            eid = _eid(eid_t)
            if not isinstance(name, str):
                raise FormulaError("status counter: name must be a string.")
            if not isinstance(field, str) or not field:
                raise FormulaError("status counter: field must be a non-empty string.")
            e = match.entities.get(eid)
            if e is None:
                raise FormulaError(f"unknown entity id '{eid}'.")
            if name not in e.status:
                raise FormulaError(f"entity '{eid}' has no status '{name}'.")
            from logic import stored_status_layers
            if field == "duration" and not absolute and \
                    stored_status_layers(e.status[name])[0] is not None:
                # Layers count down together; the level falls as they run
                # out. (A set of the duration sets the longest layer and
                # trims the rest, #625: Match._settle_layers.)
                left, log = match.tick_status_layers(eid, name, amount)
                match.surface_log(log)
                self._note_affected(eid)
                return left
            if field == "duration" and not absolute:
                # What the unit holds beside a grant counts down too.
                match.tick_own_part(eid, name, amount)
            # The current value reads through the level entries (user call,
            # S14): a level entry's `duration: 5` or `charges: 3` counts down
            # from 5 / 3, and the result is the instance's own key from then
            # on (an instance key wins over the entries, as for any field).
            view = _status_read_view(name, e.status[name])
            if not isinstance(view, dict):
                view = {}
            if (not absolute and field == "duration"
                    and view.get(field) is None):
                # No duration = permanent (shown as ∞): adding to it leaves
                # it permanent (user call); status_counter_set gives one.
                return None
            raw = view.get(field, 0)
            cur = _coerce_number(raw)
            if cur is None:
                raise FormulaError(
                    f"status '{eid}.{name}' field '{field}' holds {raw!r}, "
                    f"not a number.")
            cur = float(cur)
            new = float(amount) if absolute else cur + float(amount)
            if new == int(new):
                new = int(new)
            if new <= 0:
                # A counter run out is an expiry (`removed_by` expired).
                _remove_status(eid_t, name, "expired")
                return new
            return _status_set(eid_t, name, field, new)

        def _status_counter_add(eid_t: Any, name: Any, delta: Any,
                                field: Any = "duration") -> Any:
            """status_counter_add(eid, name, delta[, field="duration"]):
            add `delta` (negative to subtract) to a status's counter field;
            removes the status if the result is <=0. Returns the new value.
            A status with no duration is permanent: adding to its duration
            changes nothing and returns None. The universal duration/charge
            adjuster."""
            if isinstance(delta, bool) or not isinstance(delta, (int, float)):
                raise FormulaError("status_counter_add(...): delta must be a number.")
            return _status_counter(eid_t, name, field, delta, False)

        def _status_counter_set(eid_t: Any, name: Any, value: Any,
                                field: Any = "duration") -> Any:
            """status_counter_set(eid, name, value[, field="duration"]):
            set a status's counter field; removes the status if <=0.
            Returns the new value."""
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise FormulaError("status_counter_set(...): value must be a number.")
            return _status_counter(eid_t, name, field, value, True)

        ns["status_tags"]         = _status_tags
        ns["status_has_tag"]      = _status_has_tag
        ns["statuses_with_tag"]   = _statuses_with_tag
        ns["status_resist_of"]    = _status_resist_of
        ns["is_status_immune"]    = _is_status_immune
        def _status_layers(eid_t: Any, name: Any) -> list:
            """status_layers(eid, name): the status's layers as [level,
            duration] pairs: under layered stacking highest level first
            (burn 3 for 2 turns plus burn 1 for 5 is [[3, 2], [1, 5]]),
            under layered_sum oldest first (bleed 1 for 3 on turns 1 and
            2, read on turn 2: [[1, 2], [1, 3]]); one pair for a status
            without layers, [] when the unit lacks it. A duration of None
            is permanent. Loopable."""
            eid = _eid(eid_t)
            e = match.entities.get(eid)
            if e is None:
                raise FormulaError(f"unknown entity id '{eid}'.")
            if not isinstance(name, str):
                raise FormulaError("status_layers(eid, name): name must be "
                                   "a string.")
            if name not in e.status:
                return []
            return [list(x) for x in match.status_layers(e.status[name],
                                                         name)]

        def _layer_edit(fname: str, eid_t: Any, name: Any, i: Any,
                        **kw: Any) -> Any:
            eid = _eid(eid_t)
            if eid not in match.entities:
                raise FormulaError(f"unknown entity id '{eid}'.")
            if not isinstance(name, str):
                raise FormulaError(f"{fname}(eid, name, i, ...): name must "
                                   f"be a string.")
            if isinstance(i, bool) or not isinstance(i, int):
                raise FormulaError(f"{fname}(...): i must be a whole "
                                   f"number (0 = the first layer).")
            try:
                log = match.edit_status_layer(eid, name, i, **kw)
            except (VTTError, NotFound) as ex:
                raise FormulaError(f"{fname}(...): {ex}")
            match.surface_log(log)
            self._note_affected(eid)
            e = match.entities.get(eid)
            if e is None or name not in e.status:
                return []
            return [list(x) for x in match.status_layers(e.status[name],
                                                         name)]

        def _status_layer_set(eid_t: Any, name: Any, i: Any,
                              level: Any = None,
                              duration: Any = None) -> list:
            """status_layer_set(eid, name, i, level=None, duration=None):
            set layer `i` (0-based, negative from the end, in
            status_layers order: highest level first under layered, oldest
            first under layered_sum) of a status: its level and / or its
            duration (`'permanent'` makes it permanent). A layered front is
            rebuilt, so a layer another dominates drops. One status change;
            returns the layers after it."""
            perm = duration == "permanent"
            return _layer_edit("status_layer_set", eid_t, name, i,
                               level=level,
                               duration=None if perm else duration,
                               permanent=perm)

        def _status_layer_remove(eid_t: Any, name: Any, i: Any) -> list:
            """status_layer_remove(eid, name, i): remove layer `i`
            (0-based, negative from the end, in status_layers order) of a
            status; removing its last layer removes the status. Returns
            the layers left ([] when the status went)."""
            return _layer_edit("status_layer_remove", eid_t, name, i,
                               remove=True)

        ns["status_layer_set"]    = _status_layer_set
        ns["status_layer_remove"] = _status_layer_remove
        ns["status_layers"]       = _status_layers
        ns["status_counter_add"]  = _status_counter_add
        ns["status_counter_set"]  = _status_counter_set

        # ---- match outcome / victory (no built-in objective evaluator) ----
        def _declare_winner(winner: Any, reason: Any = "") -> str:
            """declare_winner(winner[, reason]): record the match outcome
            (the composable 'win' call — invoke it from a watcher effect, an
            action, or an on_death passive); the reason's {fields} read as
            in say(). Returns the winner string."""
            if not isinstance(winner, str) or not winner:
                raise FormulaError("declare_winner(winner[, reason]): winner must be a non-empty string.")
            out: List[str] = []
            match.declare_winner(winner, str(reason) if reason else "",
                                 log_out=out)
            match.surface_log(out)
            return str(winner)

        def _match_winner() -> str:
            """match_winner(): the declared winner string, or '' if the match
            has no outcome yet."""
            return str(match.outcome.get("winner", "")) if match.outcome else ""

        def _match_over() -> bool:
            """match_over(): True iff an outcome has been declared."""
            return match.outcome is not None

        ns["declare_winner"] = _declare_winner
        ns["match_winner"]   = _match_winner
        ns["match_over"]     = _match_over

        # ---- introspection / runtime-path / query primitives ----
        # The pattern: entity[X].path needs a STATIC path at AST time.
        # The runtime-path accessors var_get/var_has/var_set/var_del
        # parallel status_*/tile_*, taking a string path computed at
        # runtime — which is what makes `for k in var_keys(self, ""):`
        # / `var_set(self, k, ...)` actually useful (you can iterate
        # whatever vars exist and touch them without knowing names).
        # All ALSO route writes through write_var so var hooks fire,
        # matching entity[X].path = value semantics exactly.

        engine = self  # capture for _note_affected calls below

        def _resolve_entity(token: Any, fname: str):
            """Resolve a token to (eid, Entity). Shared validator."""
            eid = _eid(token)
            e = match.entities.get(eid)
            if e is None:
                raise FormulaError(f"{fname}: unknown entity id '{eid}'.")
            return eid, e

        def _other_end(token: Any, fname: str):
            """(id, end) when `token` names a store (`team:<t>`,
            `zone:<name>`, `map:<name>`, `match`) or a corpse, for the
            single-value readers (var_get, var_has, var_count, ...); None
            for a living unit (their own path). The read goes through
            _end_read, so a zone store hides what the view's reader may
            not read."""
            if parse_store_ref(token) is None:
                eid = _eid(token)
                if eid in match.entities or match.find_corpse(eid) is None:
                    return None
            return _var_end(token, fname)

        def _other_read(token: Any, path: str, fname: str):
            """(handled, found, value) for _other_end's ends."""
            end = _other_end(token, fname)
            if end is None:
                return False, False, None
            found, cur = _end_read(end[0], end[1], path)
            if _is_store(end[1]) and not path and isinstance(cur, dict) \
                    and STORE_CLAMPS_KEY in cur:
                # A store's own clamps are no var of it (as var_keys).
                cur = {k: v for k, v in cur.items() if k != STORE_CLAMPS_KEY}
            return True, found, cur

        def _walk_vars(e, path: str, *, must_exist: bool):
            """Walk a dotted path into e.vars. Returns the value at the
            leaf when must_exist is True (raises on missing), or
            (parent_dict, leaf_key) when must_exist is False — useful
            for the set/del paths that need the parent reference."""
            if not isinstance(path, str):
                raise FormulaError("var path must be a string.")
            keys = path.split(".") if path else []
            cur: Any = e.vars
            for i, k in enumerate(keys):
                if not isinstance(cur, dict):
                    where = ".".join(keys[:i])
                    raise FormulaError(
                        f"`{e.id}`.{where} is "
                        f"{type(cur).__name__}, not a dict."
                    )
                if k not in cur:
                    if must_exist:
                        where = ".".join(keys[:i + 1])
                        raise FormulaError(
                            f"`{e.id}` has no var at '{where}'."
                        )
                    return None  # caller handles "doesn't exist"
                cur = cur[k]
            return cur

        def _var_keys(eid_t: Any, path: Any = "") -> list:
            """var_keys(eid, path=""): keys at a dotted vars path.
            Empty path = top-level var names. Non-dict at the path
            errors (you can't list keys of a scalar). Returns insertion
            order — formulas iterating this get a stable order. Engine
            keys (`__template`, `__follows`, any `__name`) are left out, so
            a loop over an inventory sees only its items. `eid` may be a
            corpse or a store (#436: `team:<t>`, `zone:<name>`,
            `map:<name>`, `match`)."""
            if not isinstance(path, str):
                raise FormulaError("var_keys(eid, path): path must be a string.")
            eid, e = _var_end(eid_t, "var_keys")
            found, v = _end_read(eid, e, path)
            if not found:
                raise FormulaError(f"`{eid}` has no var at '{path}'.")
            if not isinstance(v, dict):
                raise FormulaError(
                    f"var_keys(`{eid}`, '{path}'): not a dict "
                    f"({type(v).__name__})."
                )
            return [k for k in v if not str(k).startswith("__")]

        def _var_has(eid_t: Any, path: Any) -> bool:
            """var_has(eid, path): True iff the dotted vars path resolves
            on this entity. Off-grid / nested-into-scalar / missing all
            return False (no raise). `eid` may be a corpse or a store
            (`team:<t>`, `zone:<name>`, `map:<name>`, `match`)."""
            if not isinstance(path, str) or not path:
                raise FormulaError("var_has(eid, path): path must be a non-empty string.")
            handled, found, _v = _other_read(eid_t, path, "var_has")
            if handled:
                return found
            _, e = _resolve_entity(eid_t, "var_has")
            if path.split(".", 1)[0] in RESERVED_VAR_PATHS:
                # A reserved path always exists at the top and never nests.
                return "." not in path
            cur: Any = e.vars
            for k in path.split("."):
                if not isinstance(cur, dict) or k not in cur:
                    return False
                cur = cur[k]
            return True

        _VAR_GET_MISSING = object()

        def _var_get(eid_t: Any, path: Any, default: Any = _VAR_GET_MISSING) -> Any:
            """var_get(eid, path[, default]): runtime-path equivalent of
            entity[eid].path. Raises on a missing path UNLESS a `default` is
            supplied, in which case it's returned instead (mirrors corpse_var,
            so `var_get('hero','alarms',0)+1` works — the obvious create-or-read
            idiom without a var_has guard). `eid` may be a corpse or a
            store (`team:<t>`, `zone:<name>`, `map:<name>`, `match`)."""
            if not isinstance(path, str) or not path:
                raise FormulaError("var_get(eid, path): path must be a non-empty string.")
            handled, found, v = _other_read(eid_t, path, "var_get")
            if handled:
                if found:
                    return v
                if default is not _VAR_GET_MISSING:
                    return default
                raise FormulaError(f"`{eid_t}` has no var at '{path}'.")
            _, e = _resolve_entity(eid_t, "var_get")
            if default is not _VAR_GET_MISSING and not _var_has(eid_t, path):
                return default
            if path.split(".", 1)[0] in RESERVED_VAR_PATHS:
                return _read_entity_path(e, path)
            return _walk_vars(e, path, must_exist=True)

        def _var_set(eid_t: Any, path: Any, value: Any) -> Any:
            """var_set(eid, path, value): runtime-path equivalent of
            entity[eid].path = value, var hooks included — the same as the static-path
            form, just with a computed path. Returns the written value."""
            if not isinstance(path, str) or not path:
                raise FormulaError("var_set(eid, path, value): path must be a non-empty string.")
            eid, e = _resolve_entity(eid_t, "var_set")
            # Mirror the positional-axis safety check in _write: x/y
            # are read-only here too. Reusing the same set keeps the
            # static and dynamic paths consistent.
            msg = reserved_var_path_error(path, f"var_set({eid!r}, '{path}', ...)")
            if msg:
                raise FormulaError(msg)
            match.surface_log(e.write_var(path, value))
            engine._note_affected(eid)
            return value

        def _var_del(eid_t: Any, path: Any) -> bool:
            """var_del(eid, path): runtime-path equivalent of removing
            a var, on_var_removed hooks included. Returns True iff the path existed (and was removed);
            False if absent (no error, no hook). Vital vars (hp,
            max_hp, initiative) can't be removed."""
            if not isinstance(path, str) or not path:
                raise FormulaError("var_del(eid, path): path must be a non-empty string.")
            eid, e = _resolve_entity(eid_t, "var_del")
            if not _var_has(eid_t, path):
                return False
            try:
                match.surface_log(e.remove_var(path))
            except VTTError as ex:
                raise FormulaError(str(ex))
            engine._note_affected(eid)
            return True

        def _var_add(eid_t: Any, path: Any, delta: Any) -> Any:
            """var_add(eid, path, delta): create-or-increment a NUMERIC var at
            a dotted path — sets it to `delta` if absent, else adds `delta` to
            the current value, var hooks included.
            Returns the new value. The entity twin of team_add; the clean
            'stack +N' / counter primitive (no var_has boilerplate). `eid`
            may be a corpse or a store (#436, as var_move)."""
            if not isinstance(path, str) or not path:
                raise FormulaError("var_add(eid, path, delta): path must be a non-empty string.")
            if isinstance(delta, bool) or not isinstance(delta, (int, float)):
                raise FormulaError("var_add(eid, path, delta): delta must be a number.")
            eid, e = _var_end(eid_t, "var_add")
            msg = reserved_var_path_error(path, f"var_add({eid!r}, '{path}', ...)")
            if msg and not _is_store(e):
                raise FormulaError(msg)
            found, cur = _end_read(eid, e, path)
            if not found:
                cur = 0
            elif isinstance(cur, bool) or not isinstance(cur, (int, float)):
                raise FormulaError(
                    f"var_add: existing value at '{path}' is not a number.")
            new = cur + delta
            _end_write(eid, e, path, new, "var_add")
            _end_note(eid, e)
            # The value stored, after a clamp.
            return _end_read(eid, e, path)[1]

        def _var_end(token: Any, fname: str) -> Tuple[str, Any]:
            """One end of a container helper (#436): (id, the living unit),
            (id, None) for a corpse (#268), or (store ref, (kind, name))
            for team data, a zone's data, a map's vars or the match vars
            (`team:<t>`, `zone:<name>`, `map:<name>`, `match`)."""
            ref = parse_store_ref(token)
            if ref is not None:
                try:
                    match.store_root(*ref)
                except VTTError as ex:
                    raise FormulaError(f"{fname}: {ex}")
                return str(token), ref
            eid = str(_eid(token))
            e = match.entities.get(eid)
            if e is not None:
                return eid, e
            if match.find_corpse(eid) is not None:
                return eid, None
            raise FormulaError(f"{fname}: unknown entity id '{eid}'.")

        def _is_store(e: Any) -> bool:
            return isinstance(e, tuple)

        def _end_root(eid: str, e: Any) -> Any:
            if _is_store(e):
                return match.store_root(*e)
            return e.vars if e is not None else match.corpse_vars_of(eid)

        def _end_read(eid: str, e: Any, path: str) -> Tuple[bool, Any]:
            if _is_store(e):
                reader = _view_reader()
                if reader is not None and e[0] == "zone":
                    # V41: a zone store reads as zone_get does (#437),
                    # without the paths the view's reader may not read.
                    cur = match.reader_data(
                        "zone", match.store_root("zone", e[1]), reader,
                        match.zone_data_team(e[1]))
                    for k in path.split(".") if path else []:
                        if not isinstance(cur, dict) or k not in cur:
                            return False, None
                        cur = cur[k]
                    return True, cur
                return match.store_read(e[0], e[1], path)
            cur: Any = _end_root(eid, e)
            for k in path.split(".") if path else []:
                if not isinstance(cur, dict) or k not in cur:
                    return False, None
                cur = cur[k]
            return True, cur

        def _end_write(eid: str, e: Any, path: str, val: Any,
                       fname: str) -> None:
            try:
                if _is_store(e):
                    match.store_write(e[0], e[1], path, val)
                elif e is not None:
                    match.surface_log(e.write_var(path, val))
                else:
                    match.corpse_var_set(eid, path, val)
            except VTTError as ex:
                raise FormulaError(f"{fname}: {ex}")

        def _end_delete(eid: str, e: Any, path: str, fname: str) -> None:
            try:
                if _is_store(e):
                    match.store_delete(e[0], e[1], path)
                elif e is not None:
                    match.surface_log(e.remove_var(path))
                else:
                    match.corpse_var_del(eid, path)
            except VTTError as ex:
                raise FormulaError(f"{fname}: {ex}")

        def _end_note(eid: str, e: Any) -> None:
            if not _is_store(e):
                engine._note_affected(eid)

        def _var_move(src_t: Any, src_path: Any,
                      dest_t: Any, dest_path: Any) -> bool:
            """var_move(src_eid, src_path, dest_eid, dest_path): MOVE a var (or
            a whole var subtree) from one entity/path to another — reads
            src_path, writes a DEEP COPY to dest_path on the destination, then
            deletes src_path. Returns True iff the source existed (and was
            moved); False if absent (no-op). The loot / give / drop primitive.
            Either end may be a corpse (#268): looting a body, or planting
            something on one (a corpse write runs no hooks), or a store
            (#436): `team:<t>` (team data), `zone:<name>` (a chest's
            loot), `map:<name>` or `match`; a store end fires no var
            hooks, the unit end its own."""
            if not (isinstance(src_path, str) and src_path):
                raise FormulaError("var_move: src_path must be a non-empty string.")
            if not (isinstance(dest_path, str) and dest_path):
                raise FormulaError("var_move: dest_path must be a non-empty string.")
            seid, se = _var_end(src_t, "var_move")
            deid, de = _var_end(dest_t, "var_move")
            msg = ((not _is_store(se) and reserved_var_path_error(
                        src_path, "var_move (source)"))
                   or (not _is_store(de) and reserved_var_path_error(
                       dest_path, "var_move (destination)")))
            if msg:
                raise FormulaError(msg)
            found, cur = _end_read(seid, se, src_path)
            if not found:
                return False
            if seid == deid:
                # Onto itself: already there (giving an item to yourself
                # used to write it, then delete it). Into its own subtree:
                # the delete would take the copy with it.
                if dest_path == src_path:
                    return True
                if dest_path.startswith(src_path + "."):
                    raise FormulaError(
                        f"var_move: `{dest_path}` is inside `{src_path}`, "
                        f"which the move deletes.")
            val = copy.deepcopy(cur)
            with template_route("move"):
                _end_write(deid, de, dest_path, val, "var_move")
                _end_delete(seid, se, src_path, "var_move")
            _end_note(seid, se)
            _end_note(deid, de)
            return True

        def _var_copy(src_t: Any, src_path: Any,
                      dest_t: Any, dest_path: Any) -> bool:
            """var_copy(src_eid, src_path, dest_eid, dest_path): write a DEEP
            COPY of a var (or a whole subtree) to another entity/path and
            keep the source — var_move without the delete (grant a copy of
            an item, seed a stat block from a template). Returns True iff the
            source existed; False (no-op) when it's absent. Either end may
            be a corpse (#268) or a store (#436, as var_move)."""
            if not (isinstance(src_path, str) and src_path):
                raise FormulaError("var_copy: src_path must be a non-empty string.")
            if not (isinstance(dest_path, str) and dest_path):
                raise FormulaError("var_copy: dest_path must be a non-empty string.")
            seid, se = _var_end(src_t, "var_copy")
            deid, de = _var_end(dest_t, "var_copy")
            msg = (not _is_store(de)) and reserved_var_path_error(
                dest_path, "var_copy (destination)")
            if msg:
                raise FormulaError(msg)
            if se is not None and not _is_store(se):
                if not _var_has(src_t, src_path):
                    return False
                val = copy.deepcopy(_read_entity_path(se, src_path))
            else:
                found, cur = _end_read(seid, se, src_path)
                if not found:
                    return False
                val = copy.deepcopy(cur)
            with template_route("copy"):
                _end_write(deid, de, dest_path, val, "var_copy")
            _end_note(deid, de)
            return True

        def _var_sum_field(eid_t: Any, path: Any, field: Any) -> Any:
            """var_sum_field(eid, path, field): sum a named sub-FIELD across the
            immediate children of a container var — e.g.
            var_sum_field(hero, "inventory", "weight") totals each item's
            .weight. Non-dict children, or children lacking a numeric `field`,
            are skipped. Read-only (the companion to var_sum, which only sums a
            path's direct numeric children — not a nested field)."""
            if not isinstance(path, str):
                raise FormulaError("var_sum_field(eid, path, field): path must be a string.")
            if not (isinstance(field, str) and field):
                raise FormulaError("var_sum_field(eid, path, field): field must be a non-empty string.")
            eid, e = _var_end(eid_t, "var_sum_field")
            found, cur = _end_read(eid, e, path)
            if not found or not isinstance(cur, dict):
                return 0
            total: Any = 0
            for child in cur.values():
                if not isinstance(child, dict):
                    continue
                v = child.get(field)
                if isinstance(v, bool):
                    continue
                if isinstance(v, (int, float)):
                    total = total + v
            return total

        def _amount_field() -> str:
            f = match.rules.get("amount_field", "amount")
            return f if isinstance(f, str) and f else "amount"

        def _item_add(eid_t: Any, path: Any, amount: Any = 1,
                      field: Any = None) -> Any:
            """item_add(eid, path, amount=1, field=None): add `amount` to the
            container's amount FIELD (`field`, default the amount_field rule =
            'amount'), creating it if absent. The stacking 'pick up N' helper
            over var_add. An item held as a plain number (`inv.seeds = 5`) is
            its own count. Returns the new amount."""
            if not isinstance(path, str) or not path:
                raise FormulaError("item_add(eid, path, amount, field): path must be a non-empty string.")
            if isinstance(amount, bool) or not isinstance(amount, (int, float)):
                raise FormulaError(
                    "item_add(eid, path, amount=1): amount must be a number"
                    + (" (the item's data is written first: `var_set(eid, "
                       "path, data)`)." if isinstance(amount, dict) else "."))
            if isinstance(field, str) and field:
                return _var_add(eid_t, path + "." + field, amount)
            if _plain_count(eid_t, path, "item_add") is not None:
                return _var_add(eid_t, path, amount)
            return _var_add(eid_t, path + "." + _amount_field(), amount)

        def _plain_count(eid_t: Any, path: str, fn: str) -> Any:
            """The number at `path` when the item is held as a plain count
            (`inv.seeds = 5`), else None: item_consume deleted such a stack
            whole on its first use."""
            eid, e = _var_end(eid_t, fn)
            found, cur = _end_read(eid, e, path)
            if found and isinstance(cur, (int, float)) \
                    and not isinstance(cur, bool):
                return cur
            return None

        def _item_consume(eid_t: Any, path: Any, amount: Any = 1,
                          field: Any = None) -> Any:
            """item_consume(eid, path, amount=1, field=None): subtract `amount`
            from the container's amount FIELD (`field`, default the amount_field
            rule = 'amount'); if the result is <= 0, DELETE THE WHOLE CONTAINER
            at `path` (the item). An item held as a plain number (`inv.seeds =
            5`) is its own count. Returns the remaining amount (0 when removed).
            The consumable 'use one, drop the stack when empty' boilerplate."""
            if not isinstance(path, str) or not path:
                raise FormulaError("item_consume(eid, path, amount, field): path must be a non-empty string.")
            if isinstance(amount, bool) or not isinstance(amount, (int, float)):
                raise FormulaError("item_consume: amount must be a number.")
            fld = field if (isinstance(field, str) and field) else _amount_field()
            eid, e = _var_end(eid_t, "item_consume")
            full = path + "." + fld
            count = None if field else _plain_count(eid_t, path,
                                                    "item_consume")
            if count is not None:
                full = path
            found, cur = _end_read(eid, e, full)
            if not found:
                cur = 0
            elif isinstance(cur, bool) or not isinstance(cur, (int, float)):
                raise FormulaError(f"item_consume: '{full}' is not a number.")
            remaining = cur - amount
            if remaining <= 0:
                if _end_read(eid, e, path)[0]:
                    _end_delete(eid, e, path, "item_consume")
                _end_note(eid, e)
                return 0
            _end_write(eid, e, full, remaining, "item_consume")
            _end_note(eid, e)
            return remaining

        ns["var_keys"] = _var_keys
        ns["var_has"]  = _var_has
        ns["var_get"]  = _var_get
        ns["var_set"]  = _var_set
        ns["var_del"]  = _var_del
        ns["var_add"]  = _var_add
        ns["var_move"] = _var_move
        ns["var_copy"] = _var_copy
        ns["var_sum_field"] = _var_sum_field
        ns["item_add"] = _item_add
        ns["item_consume"] = _item_consume

        # Match-level var accessors: the runtime-path twins of the
        # `match.<path>` static root (mirroring how var_* twins the
        # entity[X].path root). All operate on the single match-wide
        # vars dict; no entity id, no var hooks.
        def _match_var_keys(path: Any = "") -> list:
            """match_var_keys(path=""): keys at a dotted match-vars path.
            Empty path = top-level names. Non-dict at the path errors."""
            if not isinstance(path, str):
                raise FormulaError("match_var_keys(path): path must be a string.")
            if match is None:
                raise FormulaError("match vars are unavailable in this context.")
            if not path:
                return list(match.vars.keys())
            v = _get_path(match.vars, path)
            if not isinstance(v, dict):
                raise FormulaError(
                    f"match_var_keys('{path}'): not a dict ({type(v).__name__})."
                )
            return list(v.keys())

        def _match_var_has(path: Any) -> bool:
            """match_var_has(path): True iff the dotted match-vars path
            resolves. Missing / nested-into-scalar return False (no raise)."""
            if not isinstance(path, str) or not path:
                raise FormulaError("match_var_has(path): path must be a non-empty string.")
            if match is None:
                return False
            cur: Any = match.vars
            for k in path.split("."):
                if not isinstance(cur, dict) or k not in cur:
                    return False
                cur = cur[k]
            return True

        _MVG_MISSING = object()

        def _match_var_get(path: Any, default: Any = _MVG_MISSING) -> Any:
            """match_var_get(path[, default]): runtime-path equivalent of
            match.path. Raises on a missing path (same as the static root)
            UNLESS a default is supplied, in which case it is returned —
            the read-or-initialize idiom, e.g. a counter that starts at 0:
            `match.wins = match_var_get('wins', 0) + 1`. Mirrors var_get /
            corpse_var / team_get, which all take an optional default."""
            if not isinstance(path, str) or not path:
                raise FormulaError("match_var_get(path): path must be a non-empty string.")
            try:
                return self._read_match(path)
            except FormulaError:
                if default is _MVG_MISSING:
                    raise
                return default

        def _match_var_set(path: Any, value: Any) -> Any:
            """match_var_set(path, value): runtime-path equivalent of
            match.path = value. Returns the written value."""
            if not isinstance(path, str) or not path:
                raise FormulaError("match_var_set(path, value): path must be a non-empty string.")
            return self._write_match(path, value)

        def _match_var_del(path: Any) -> bool:
            """match_var_del(path): remove a match var at a dotted path.
            Returns True iff it existed (and was removed); False if absent."""
            if not isinstance(path, str) or not path:
                raise FormulaError("match_var_del(path): path must be a non-empty string.")
            if match is None or not _match_var_has(path):
                return False
            keys = path.split(".")
            cur: Any = match.vars
            for k in keys[:-1]:
                cur = cur[k]
            if VAR_TRACE.get() is not None:
                record_trace("delete", "match", path, cur[keys[-1]],
                             depth=match._var_event_depth)
            del cur[keys[-1]]
            return True

        # ---- maps: a unit's map, the map names, each map's own vars ------
        def _map_of(eid_t: Any) -> str:
            """map_of(eid): the name of the map the unit stands on (also
            entity[eid].map)."""
            _, e = _resolve_entity(eid_t, "map_of")
            return e.map

        def _maps() -> list:
            """maps(): the match's map names, in creation order. Loopable."""
            return list(match.maps)

        def _var_map(fname: str, mv: Any) -> Any:
            return _map_arg(mv, fname) if mv is not None else _cur_map()

        def _map_var_path(fname: str, path: Any, allow_empty: bool = False):
            if not isinstance(path, str) or (not path and not allow_empty):
                raise FormulaError(f"{fname}(path): path must be a "
                                   f"non-empty string.")

        def _map_var_has(path: Any, map: Any = None) -> bool:
            """map_var_has(path, map=None): True iff the dotted path is set
            in the map's vars (the formula's map, or map=)."""
            _map_var_path("map_var_has", path)
            cur: Any = _var_map("map_var_has", map).vars
            for k in path.split("."):
                if not isinstance(cur, dict) or k not in cur:
                    return False
                cur = cur[k]
            return True

        def _map_var_get(path: Any, default: Any = _MVG_MISSING,
                         map: Any = None) -> Any:
            """map_var_get(path[, default], map=None): a map var at a dotted
            path (the formula's map, or map=); raises on a missing path
            unless a default is given."""
            _map_var_path("map_var_get", path)
            mp = _var_map("map_var_get", map)
            try:
                return copy.deepcopy(_get_path(mp.vars, path))
            except FormulaError:
                if default is _MVG_MISSING:
                    raise FormulaError(f"map_var_get: `{path}` is not set "
                                       f"on map `{mp.name}`.")
                return default

        def _map_var_keys(path: Any = "", map: Any = None) -> list:
            """map_var_keys(path='', map=None): the keys at a dotted path of
            the map's vars (empty = the top-level names). Loopable."""
            _map_var_path("map_var_keys", path, allow_empty=True)
            mp = _var_map("map_var_keys", map)
            v = mp.vars if not path else _get_path(mp.vars, path)
            if not isinstance(v, dict):
                raise FormulaError(f"map_var_keys('{path}'): not a dict "
                                   f"({type(v).__name__}).")
            return list(v.keys())

        def _map_var_set(path: Any, value: Any, map: Any = None) -> Any:
            """map_var_set(path, value, map=None): write a map var (the
            formula's map, or map=); a setting var (fog, borders, ...) takes
            what its command would store. Returns the stored value."""
            _map_var_path("map_var_set", path)
            mp = _var_map("map_var_set", map)
            setting = {match.map_var_name(k): k for k in MAP_SETTING_RULES}.get(
                path.split(".")[0])
            try:
                check_store_path(path, "map var")
                if setting is not None:
                    if "." in path:
                        raise VTTError(f"`{path.split('.')[0]}` is the map's "
                                       f"{setting} setting: it holds one "
                                       f"value.")
                    value = map_setting_value(setting, value)
                check_no_value_ancestor(mp.vars, path, "map var")
                stored = _own_value(value)
            except VTTError as ex:
                raise FormulaError(f"map_var_set: {ex}")
            if setting == "tags":
                note_stored_tags(match.system_name, mp.vars.get(path),
                                 stored, "tags")
            try:
                stored = match.map_var_write(mp, path, stored)
            except VTTError as ex:
                raise FormulaError(f"map_var_set: {ex}")
            return copy.deepcopy(stored)

        def _map_var_del(path: Any, map: Any = None) -> bool:
            """map_var_del(path, map=None): remove a map var; True iff it
            existed."""
            _map_var_path("map_var_del", path)
            mp = _var_map("map_var_del", map)
            msg = store_clamp_key_error(path, f"map_var_del (map `{mp.name}`)")
            if msg:
                raise FormulaError(msg)
            keys = path.split(".")
            cur: Any = mp.vars
            for k in keys[:-1]:
                cur = cur.get(k) if isinstance(cur, dict) else None
            if not isinstance(cur, dict) or keys[-1] not in cur:
                return False
            del cur[keys[-1]]
            return True

        def _map_carrier(mv: Any = None) -> Any:
            """map_carrier(map=None): the id of the unit carrying the map (a
            name, 'view' or '@<unit>'; none = the formula's map), or None
            for a map of its own."""
            return _var_map("map_carrier", mv).vehicle

        def _inner_maps(eid_t: Any) -> list:
            """inner_maps(eid): the names of the maps the unit carries, in
            map order. Loopable."""
            _, e = _resolve_entity(eid_t, "inner_maps")
            return [mp.name for mp in match.maps_carried_by(e.id)]

        def _outer_map(mv: Any = None) -> Any:
            """outer_map(map=None): the name of the map the map's vehicle
            stands on, or None for a map of its own."""
            out = match.outer_map_of(_var_map("outer_map", mv))
            return out.name if out is not None else None

        def _inner_map(eid_t: Any, role: Any) -> Any:
            """inner_map(eid, role): the name of the map the unit carries as
            `role` (#509: `!map attach ... as=<role>`), or None. A template
            or prefab rebuilds a carried map as `<new id>_<role>`, so
            `inner_map(self, 'deck')` names the deck on every copy."""
            _, e = _resolve_entity(eid_t, "inner_map")
            if not isinstance(role, str):
                raise FormulaError("inner_map(eid, role): role is text.")
            mp = match.inner_map(e.id, role)
            return mp.name if mp is not None else None

        def _map_role(mv: Any = None) -> Any:
            """map_role(map=None): the map's role on the unit carrying it
            (#509), or None for a map of its own (a name, 'view' or
            '@<unit>'; none = the formula's map)."""
            return _var_map("map_role", mv).role

        ns["map_carrier"] = _map_carrier
        ns["inner_map"] = _inner_map
        ns["map_role"] = _map_role
        ns["inner_maps"] = _inner_maps
        ns["outer_map"] = _outer_map
        ns["map_of"] = _map_of
        ns["maps"] = _maps
        ns["map_var_has"] = _map_var_has
        ns["map_var_get"] = _map_var_get
        ns["map_var_keys"] = _map_var_keys
        ns["map_var_set"] = _map_var_set
        ns["map_var_del"] = _map_var_del

        ns["match_var_keys"] = _match_var_keys
        ns["match_var_has"]  = _match_var_has
        ns["match_var_get"]  = _match_var_get
        ns["match_var_set"]  = _match_var_set
        ns["match_var_del"]  = _match_var_del

        # ---- custom event bus -------------------------------------------
        def _emit(name: Any, payload: Any = None, target: Any = None,
                  zone: Any = None) -> int:
            """emit(name, payload=None, target=None, zone=None): fire the
            custom event `name`, running every passive subscribed via
            when='event:<name>'. Global handlers fire once; passing a
            `target` entity ALSO fires that target's team + own handlers
            (self = target). Then every zone holding an `event:<name>` hook
            (its own or its definition's, #438) fires once; `zone=` fires
            that zone alone. `payload` is a dict readable in handlers via
            event_get / event_has. Returns the number of handlers fired.
            Decouples cause from effect — the GM's extensible hook
            surface."""
            if not isinstance(name, str) or not name:
                raise FormulaError("emit(name, ...): name must be a non-empty string.")
            if payload is not None and not isinstance(payload, dict):
                raise FormulaError("emit(...): payload must be a dict.")
            if zone is not None and (not isinstance(zone, str)
                                     or match.zone_map(zone) is None):
                raise FormulaError(f"emit(...): no zone `{zone}`.")
            tid = None if target is None else _eid(target)
            lines = match.emit_event(name, payload, tid, zone=zone)
            ran = match.event_handlers_run
            match.surface_log(lines)
            return ran

        def _event_get(key: Any, default: Any = None) -> Any:
            """event_get(key, default=None): a value from the payload of the
            event currently being handled (the innermost emit). `default` (or
            None) outside any event / for a missing key."""
            if not match._event_stack:
                return default
            return match._event_stack[-1].get(str(key), default)

        def _event_has(key: Any) -> bool:
            """event_has(key): True iff the current event's payload has `key`.
            False outside any event."""
            return bool(match._event_stack) and str(key) in match._event_stack[-1]

        ns["emit"]       = _emit
        ns["event_get"]  = _event_get
        ns["event_has"]  = _event_has

        def _var_has_key(eid_t: Any, path: Any, key: Any) -> bool:
            """var_has_key(eid, path, key): True iff the value at `path`
            is a dict that contains `key`. Tolerant — returns False if
            `path` is missing or resolves to a non-dict, never raises
            on shape (so a passive can guard `if var_has_key(self,
            'inventory', 'sword'): ...` without first checking that
            inventory exists). The companion to `var_has(eid, path)`:
            that one asks "does this path resolve at all", this one
            asks "is this path a dict with this specific child key"."""
            if not isinstance(path, str):
                raise FormulaError("var_has_key(eid, path, key): path must be a string.")
            if not isinstance(key, str) or not key:
                raise FormulaError(
                    "var_has_key(eid, path, key): key must be a "
                    "non-empty string."
                )
            handled, found, cur = _other_read(eid_t, path, "var_has_key")
            if handled:
                return found and isinstance(cur, dict) and key in cur
            _, e = _resolve_entity(eid_t, "var_has_key")
            cur = e.vars
            if path:
                for seg in path.split("."):
                    if not isinstance(cur, dict) or seg not in cur:
                        return False
                    cur = cur[seg]
            return isinstance(cur, dict) and key in cur

        def _var_count(eid_t: Any, path: Any = "") -> int:
            """var_count(eid, path=""): number of immediate children at
            the dotted vars path. Empty path = number of top-level vars.
            Missing path or non-dict at path returns 0 (the read-side
            functions are tolerant — they answer "how many" not "is the
            shape valid")."""
            if not isinstance(path, str):
                raise FormulaError("var_count(eid, path): path must be a string.")
            handled, found, cur = _other_read(eid_t, path, "var_count")
            if not handled:
                _, e = _resolve_entity(eid_t, "var_count")
                cur = e.vars
                if path:
                    for seg in path.split("."):
                        if not isinstance(cur, dict) or seg not in cur:
                            return 0
                        cur = cur[seg]
            elif not found:
                return 0
            if not isinstance(cur, dict):
                return 0
            return len(cur)

        def _var_sum(eid_t: Any, path: Any = "") -> Any:
            """var_sum(eid, path=""): sum of the immediate-child numeric
            values at the dotted vars path. Non-numeric children (dicts,
            strings, bools, None) are skipped silently — the GM hasn't
            committed to all children being numbers, and skipping is the
            useful behavior for mixed-shape containers. Missing path or
            non-dict at path returns 0. Result is int if every contri-
            buting value was int, otherwise float (Python's natural
            sum() promotion)."""
            if not isinstance(path, str):
                raise FormulaError("var_sum(eid, path): path must be a string.")
            eid, e = _var_end(eid_t, "var_sum")
            found, cur = _end_read(eid, e, path)
            if not found or not isinstance(cur, dict):
                return 0
            total: Any = 0
            for v in cur.values():
                # Bool is a subclass of int in Python; exclude it
                # explicitly so a True flag doesn't contribute 1 to an
                # inventory total. Strings and dicts are non-numeric.
                if isinstance(v, bool):
                    continue
                if isinstance(v, (int, float)):
                    total = total + v
            return total

        def _var_extremum_key(eid_t: Any, path: str, *,
                              fname: str, want_max: bool) -> Any:
            """Shared core for var_max_key / var_min_key. Returns the
            child key with the highest (or lowest) numeric value. Ties
            break to insertion order (first-seen wins) so successive
            calls are deterministic for a fixed dict. None for
            missing path / non-dict / no numeric children."""
            if not isinstance(path, str):
                raise FormulaError(f"{fname}(eid, path): path must be a string.")
            handled, found, cur = _other_read(eid_t, path, fname)
            if not handled:
                _, e = _resolve_entity(eid_t, fname)
                cur = e.vars
                if path:
                    for seg in path.split("."):
                        if not isinstance(cur, dict) or seg not in cur:
                            return None
                        cur = cur[seg]
            elif not found:
                return None
            if not isinstance(cur, dict):
                return None
            best_key: Any = None
            best_val: Any = None
            for k, v in cur.items():
                if isinstance(v, bool):
                    continue
                if not isinstance(v, (int, float)):
                    continue
                if best_val is None or (
                    v > best_val if want_max else v < best_val
                ):
                    best_key = k
                    best_val = v
            return best_key

        def _var_max_key(eid_t: Any, path: Any = "") -> Any:
            """var_max_key(eid, path=""): the immediate-child key whose
            numeric value is largest. None if path missing, non-dict,
            or no numeric children. Ties break to insertion order."""
            return _var_extremum_key(eid_t, path, fname="var_max_key", want_max=True)

        def _var_min_key(eid_t: Any, path: Any = "") -> Any:
            """var_min_key(eid, path=""): the immediate-child key whose
            numeric value is smallest. None if path missing, non-dict,
            or no numeric children. Ties break to insertion order."""
            return _var_extremum_key(eid_t, path, fname="var_min_key", want_max=False)

        def _var_pick_random(eid_t: Any, path: Any = "") -> Any:
            """var_pick_random(eid, path=""): a randomly-chosen immediate-
            child key. None if path missing / non-dict / empty. Honors
            the random_seed rule the same way random_int does — when a
            seed is set, picks come from the match-bound seeded RNG so
            a session is reproducible."""
            if not isinstance(path, str):
                raise FormulaError("var_pick_random(eid, path): path must be a string.")
            handled, found, cur = _other_read(eid_t, path, "var_pick_random")
            if not handled:
                _, e = _resolve_entity(eid_t, "var_pick_random")
                cur = e.vars
                if path:
                    for seg in path.split("."):
                        if not isinstance(cur, dict) or seg not in cur:
                            return None
                        cur = cur[seg]
            elif not found:
                return None
            if not isinstance(cur, dict) or not cur:
                return None
            keys = list(cur.keys())
            rng = self._match.formula_rng() if self._match else random
            return rng.choice(keys)

        def _var_clear(eid_t: Any, path: Any = "") -> int:
            """var_clear(eid, path=""): drop the contents at `path`.
            If `path` resolves to a dict, removes each immediate child
            (subtree removal — grandchildren fire on_var_removed
            too). The container itself is
            left in place as an empty dict, so `var_has(eid, path)`
            still returns True afterwards — the inventory still
            exists, it's just empty. If `path` is a leaf scalar, the
            var itself is removed (return 1). Missing path is a
            no-op (return 0). Empty path = clear ALL top-level vars,
            which the engine refuses on vital paths (initiative /
            team_var / hp_var); those are
            skipped and not counted as removed, as are the vars
            that hold a body together (a part's place, a snake's links).
            `eid` may be a corpse or a store (#436, as var_move); a team's
            or map's clamps stay."""
            if not isinstance(path, str):
                raise FormulaError("var_clear(eid, path): path must be a string.")
            eid, e = _var_end(eid_t, "var_clear")
            if _is_store(e) and path.split(".")[0] == STORE_CLAMPS_KEY \
                    and e[0] in ("team", "map"):
                raise FormulaError(
                    f"var_clear: `{STORE_CLAMPS_KEY}` holds the store's "
                    f"clamps; edit them with `!clamp`.")
            found, cur = _end_read(eid, e, path)
            if not found:
                return 0
            if not isinstance(cur, dict):
                # Leaf scalar at `path` — drop the var itself.
                # Path is non-empty here (root is always a dict).
                _end_delete(eid, e, path, "var_clear")
                _end_note(eid, e)
                return 1
            # Dict at `path`. Remove each immediate child individually
            # so on_var_removed fires per child (matching the natural
            # "you lost item X" event pattern). Iterate a snapshot of
            # keys so a passive that mutates vars during fire doesn't
            # invalidate the iterator.
            from logic import _ENGINE_STATE_VARS
            children = [k for k in cur if path or _is_store(e)
                        or k not in _ENGINE_STATE_VARS]
            removed = 0
            for k in children:
                child_path = f"{path}.{k}" if path else k
                try:
                    _end_delete(eid, e, child_path, "var_clear")
                    removed += 1
                except (VTTError, NotFound, FormulaError):
                    # Vital-var protection (initiative / team / hp) or
                    # races with concurrent passive mutation: skip and
                    # keep going. The count reflects what we ACTUALLY
                    # removed, not what we tried to remove.
                    continue
            if removed:
                _end_note(eid, e)
            return removed

        ns["var_has_key"]    = _var_has_key
        ns["var_count"]      = _var_count
        ns["var_sum"]        = _var_sum
        ns["var_max_key"]    = _var_max_key
        ns["var_min_key"]    = _var_min_key
        ns["var_pick_random"] = _var_pick_random
        ns["var_clear"]      = _var_clear

        def _status_names(eid_t: Any) -> list:
            """status_names(eid): names of active statuses, in insertion
            order. Companion to status_has; lets a formula iterate
            WHATEVER statuses exist (e.g. 'purge every debuff'),
            instead of checking hardcoded names."""
            _, e = _resolve_entity(eid_t, "status_names")
            return list(e.status.keys())
        ns["status_names"] = _status_names

        def _tile_keys(x: Any, y: Any) -> list:
            """tile_keys(x, y): the top-level fields of a cell's tile data,
            those of the map's default ground under it included (what
            tile_has finds); an empty list for a cell without data or off
            the map."""
            if isinstance(x, bool) or not isinstance(x, int):
                raise FormulaError(f"tile_keys(x, y): x must be int, got {type(x).__name__}.")
            if isinstance(y, bool) or not isinstance(y, int):
                raise FormulaError(f"tile_keys(x, y): y must be int, got {type(y).__name__}.")
            data = _ground_data(_cur_map(), x, y)
            if data is None:
                data = _cur_map().tiles.get((x, y))
            if not isinstance(data, dict):
                return []
            data = match.reader_data("tile", data, _view_reader())
            return list(data.keys())
        ns["tile_keys"] = _tile_keys

        def _tile_place(template: Any, x: Any, y: Any, data: Any = None) -> bool:
            """tile_place(template, x, y, data=None): place tile template
            `template` (`!tile def`) at the cell, as `!tile place` does: the
            cell's tile data is replaced and the
            fields of the `data` dict override the template's. Returns True."""
            if not isinstance(template, str) or not template:
                raise FormulaError("tile_place(template, x, y): template must "
                                   "be a tile template's name.")
            for n, v in (("x", x), ("y", y)):
                if isinstance(v, bool) or not isinstance(v, int):
                    raise FormulaError(f"tile_place: {n} must be int, got "
                                       f"{type(v).__name__}.")
            if data is not None and not isinstance(data, dict):
                raise FormulaError(f"tile_place: data must be a dict of "
                                   f"fields, got {type(data).__name__}.")
            try:
                match.place_tile_template(
                    template, x, y, mp=_cur_map(),
                    overrides=_own_value(data) if data else None)
            except VTTError as ex:
                raise FormulaError(f"tile_place: {ex}")
            return True
        ns["tile_place"] = _tile_place

        def _tile_template_of(x: Any, y: Any) -> Any:
            """tile_template_of(x, y): the name of the tile template the cell
            reads: the one it was placed from (`!tile place`, tile_place),
            else the map's default ground (`!map ground`), or None."""
            for n, v in (("x", x), ("y", y)):
                if isinstance(v, bool) or not isinstance(v, int):
                    raise FormulaError(f"tile_template_of: {n} must be int, "
                                       f"got {type(v).__name__}.")
            mp = _cur_map()
            data = mp.tiles.get((x, y))
            name = data.get("_template") if isinstance(data, dict) else None
            if isinstance(name, str):
                return name
            return match.ground_name(mp) if mp.in_bounds(x, y) else None
        ns["tile_template_of"] = _tile_template_of

        def _tile_xy(fname: str, x: Any, y: Any) -> Tuple[int, int]:
            for n, v in (("x", x), ("y", y)):
                if isinstance(v, bool) or not isinstance(v, int):
                    raise FormulaError(f"{fname}: {n} must be int, got "
                                       f"{type(v).__name__}.")
            if not _cur_map().in_bounds(x, y):
                raise FormulaError(f"{fname}: ({x},{y}) is off the map.")
            return x, y

        def _tile_facing(x: Any, y: Any) -> str:
            """tile_facing(x, y, map=None): the facing of the tile at (x, y):
            its `facing` data (copied from its template when placed), else
            'up'."""
            x, y = _tile_xy("tile_facing", x, y)
            return match.tile_facing(x, y, _cur_map())
        ns["tile_facing"] = _tile_facing

        def _tile_face(x: Any, y: Any, direction: Any) -> str:
            """tile_face(x, y, dir, map=None): turn the tile at (x, y) to a
            direction, or one step with 'cw' / 'ccw' (diagonals need
            allow_diagonal_facing); returns its new facing."""
            x, y = _tile_xy("tile_face", x, y)
            try:
                return match.tile_face(x, y, direction, _cur_map())
            except VTTError as ex:
                raise FormulaError(f"tile_face: {ex}")
        ns["tile_face"] = _tile_face

        def _zone_facing(name: Any) -> str:
            """zone_facing(zone): the zone's facing (copied from its zone
            definition when made), else 'up'."""
            if not isinstance(name, str) or match.find_zone(name) is None:
                raise FormulaError(f"zone_facing: no zone {name!r}.")
            return match.zone_facing(name)
        ns["zone_facing"] = _zone_facing

        def _zone_face(name: Any, direction: Any) -> str:
            """zone_face(zone, dir): turn the zone to a direction, or one
            step with 'cw' / 'ccw' (diagonals need allow_diagonal_facing);
            returns its new facing."""
            if not isinstance(name, str):
                raise FormulaError("zone_face: zone name must be a string.")
            try:
                return match.zone_face(name, direction)
            except VTTError as ex:
                raise FormulaError(f"zone_face: {ex}")
        ns["zone_face"] = _zone_face

        def _entity_groups(eid_t: Any) -> list:
            """entity_groups(eid): names of groups containing this
            entity, in the order the groups were made. The reverse-index
            companion to group_members."""
            eid, e = _resolve_entity(eid_t, "entity_groups")
            return [gname for gname, members in match.groups.items()
                    if eid in members]
        ns["entity_groups"] = _entity_groups

        def _has_action(eid_t: Any, name: Any) -> bool:
            """has_action(eid, name): True iff `eid` has at least one
            discoverable action with the given name (anywhere in its
            vars tree, subject to the action_container_* rules). The
            action-mode body language and passives can both use this
            to gate behaviour ("only fire if I can slice")."""
            if not isinstance(name, str) or not name:
                raise FormulaError("has_action(eid, name): name must be a non-empty string.")
            _, e = _resolve_entity(eid_t, "has_action")
            from action import discover_actions, lookup_action
            actions = discover_actions(e, match.rules)
            return len(lookup_action(actions, name, match.rules)) > 0

        def _entity_actions(eid_t: Any) -> list:
            """entity_actions(eid): the names of every discoverable
            action on the entity (insertion order over the vars walk;
            duplicate names appear once). The for-loop companion to
            has_action — iterate every action the entity could use."""
            _, e = _resolve_entity(eid_t, "entity_actions")
            from action import discover_actions
            actions = discover_actions(e, match.rules)
            return list(actions.keys())

        def _one_action(eid_t: Any, name: Any, fname: str):
            """The (eid, Action) `name` (a bare name or a full vars path)
            names on `eid`; a name two containers share is refused."""
            if not isinstance(name, str) or not name:
                raise FormulaError(f"{fname}(eid, name): name must be a "
                                   f"non-empty string.")
            eid, e = _resolve_entity(eid_t, fname)
            from action import discover_actions, lookup_action
            actions = discover_actions(e, match.rules)
            for acts in actions.values():
                for act in acts:
                    if act.full_path == name:
                        return eid, act
            found = lookup_action(actions, name, match.rules)
            if not found:
                raise FormulaError(f"{fname}: entity `{eid}` has no action "
                                   f"`{name}`.")
            if len(found) > 1:
                paths = ", ".join(f"`{a.full_path}`" for a in found)
                raise FormulaError(f"{fname}: entity `{eid}` has several "
                                   f"`{name}` actions ({paths}); name one "
                                   f"by its full path.")
            return eid, found[0]

        def _use_action(eid_t: Any, name: Any,
                        target_arg: Any = None,
                        args_arg: Any = None) -> Any:
            """use_action(eid, name, target=None, args=None): invoke an
            action on `eid` from inside another formula or action body.
            `name` is a bare name, or the action's full vars path when two
            containers share the name. Returns True on a clean successful
            run, False if the action cleanly fail()ed or was cancelled, None
            when it waits on a reaction window (a formula outside any
            action: a passive, a watcher, a hook). Inside an action it is a
            react point: the action's windows open and the step runs again
            once they close. Unexpected errors propagate as FormulaError.
            Counts toward the action_recursion_limit."""
            if not isinstance(name, str) or not name:
                raise FormulaError("use_action(eid, name): name must be a non-empty string.")
            from action import ActionFail
            eid, action = _one_action(eid_t, name, "use_action")
            e = match.entities[eid]
            args_dict = {}
            if isinstance(args_arg, dict):
                args_dict = dict(args_arg)
            elif args_arg is not None:
                raise FormulaError(
                    f"use_action(args=...): args must be a dict, got "
                    f"{type(args_arg).__name__}."
                )
            # The formula engine is sync and run_action async: the
            # reaction engine drives it with the trampoline cmd() uses.
            # ctx / mgr come from the runner that set them on the match,
            # else from the command running now (a passive or a watcher
            # firing at the end of a command).
            from logic import COMMAND_CTX
            mgr_local = getattr(match, "_runtime_mgr", None) \
                or CURRENT_WORKSPACE.get()
            ctx_local = getattr(match, "_runtime_ctx", None) \
                or COMMAND_CTX.get()
            if mgr_local is None or ctx_local is None:
                raise FormulaError(
                    "use_action: no command context available — "
                    "this formula was evaluated outside an active "
                    "command dispatch. Call use_action from inside "
                    "!action / !ent / a passive that fires during command "
                    "processing."
                )
            from action import coerce_target, dedupe_targets
            try:
                target_arg = coerce_target(
                    action.target_type, target_arg, match, name, eid,
                    directions=action.direction_target)
            except VTTError as ex:
                raise FormulaError(f"use_action: {ex}")
            target_arg, dup_note = dedupe_targets(action.target_type,
                                                  target_arg, name)
            if dup_note:
                match.surface_log([dup_note])
            import reactions
            ok, why = reactions.formula_use(match, mgr_local, ctx_local,
                                            action, eid, target_arg,
                                            args_dict)
            # A status refusing the nested action (forbidden / immune /
            # the target's tags) is the engine's, worded by its rules: the
            # body only sees False, so the line reaches the chat. A body's
            # own fail() stays its own to report.
            if ok is False and isinstance(why, tuple) and len(why) == 2 \
                    and why[0] in ("forbidden", "immune", "target_tags",
                                   "target_condition", "reaction",
                                   "condition", "target_source"):
                match.surface_log([f"↳ use_action `{name}`: {why[1]}"])
            # None: the action waits on a reaction window (#36).
            return ok

        def _action_tags_of(eid_t: Any, name: Any) -> list:
            """action_tags_of(eid, name): the action's final tags: its own
            `tags`, then the `action_tags` of every container above it
            (nearest first) that no `exclude_inherited_action_tags` cut.
            `name` is a bare name or the action's full vars path."""
            _, act = _one_action(eid_t, name, "action_tags_of")
            return list(act.tags)

        def _action_forbidden_by(eid_t: Any, name: Any) -> list:
            """action_forbidden_by(eid, name): the statuses forbidding
            `eid` its action `name` now (forbids_actions_with_tag /
            _name on the unit or its body root, not lifted by their
            _unless formula); [] when it may use it."""
            from logic import ACTION_FORBID_FIELDS
            eid, act = _one_action(eid_t, name, "action_forbidden_by")
            hits = match.action_restrictions(
                ACTION_FORBID_FIELDS, match.action_forbid_units(eid),
                act.name, act.tags, eid)
            return list(dict.fromkeys(h["status"] for h in hits))

        def _immune_to_action(target_t: Any, tags: Any = None,
                              name: Any = None, actor: Any = None) -> list:
            """immune_to_action(target, tags, name=None, actor=None): the
            statuses making `target` immune to an action with these tags
            (a list, or one tag) and this action name
            (immune_to_actions_with_tag / _name on the target or its body
            root, not lifted by their _unless formula, which sees `actor`);
            [] when the action reaches it. For bodies choosing their own
            victims: `immune_to_action(u, action_tags, action_name, self)`."""
            from logic import ACTION_IMMUNE_FIELDS, normalize_tags
            tid, _e = _resolve_entity(target_t, "immune_to_action")
            if tags is not None and not isinstance(tags, (str, list)):
                raise FormulaError("immune_to_action: tags must be a list "
                                   "of tags or one tag.")
            if name is not None and not isinstance(name, str):
                raise FormulaError("immune_to_action: name must be text.")
            aid = None
            if actor is not None:
                aid, _a = _resolve_entity(actor, "immune_to_action")
            hits = match.action_restrictions(
                ACTION_IMMUNE_FIELDS, match.action_immune_units(tid),
                name or "", normalize_tags(tags), aid, tid)
            return list(dict.fromkeys(h["status"] for h in hits))

        def _unit_tags(eid_t: Any) -> list:
            """unit_tags(eid): the unit's tags: its own (the tags var), those
            its statuses, equipped containers (unit_tag_sources) and team
            grant (`grants_unit_tags`), a body part's root's, then the engine
            tags (part, segment, rider, vehicle, map_carrier). Loopable."""
            _id, e = _resolve_entity(eid_t, "unit_tags")
            return match.unit_tags(e)

        def _sprite_effects_of(eid_t: Any) -> list:
            """sprite_effects_of(eid): the sprite effects (#624) drawn on
            the unit in images, in the order they apply: each a record
            {effect, its fields, priority, source, ...}, from its statuses,
            effects var, equipped containers, team data, passives and the
            team_sprite_effects rule (the acting unit's mark left out).
            Conditions are read now. Loopable."""
            _id, e = _resolve_entity(eid_t, "sprite_effects_of")
            return [dict(r) for r in match.entity_sprite_effects(e)]

        def _unit_has_tag(eid_t: Any, filt: Any) -> bool:
            """unit_has_tag(eid, filter): whether the unit's tags match the
            tag filter (a tag, a list = any of them, or an expression such
            as `animal and not undead`)."""
            _id, e = _resolve_entity(eid_t, "unit_has_tag")
            from logic import tag_filter_matches
            return tag_filter_matches(match.unit_tags(e),
                                      _tag_filter_arg(filt, "unit_has_tag"))

        def _units_with_tag(filt: Any, map: Any = None) -> list:
            """units_with_tag(filter, map=None): ids of the alive units (body
            parts included) whose tags match the filter, in the order added;
            map= keeps one map's. Loopable."""
            from logic import tag_filter_matches
            f = _tag_filter_arg(filt, "units_with_tag")
            mp = _map_arg(map, "units_with_tag") if map is not None else None
            return [eid for eid, e in list(match.entities.items())
                    if e.is_alive and (mp is None or e.map == mp.name)
                    and tag_filter_matches(match.unit_tags(e), f)]

        def _corpse_tags(cid_t: Any) -> list:
            """corpse_tags(id): the tags of the corpse with that id: what its
            stored unit carried (own, granted by its statuses, containers and
            team) plus `corpse`; [] when there is no such corpse."""
            loc = match.find_corpse(str(_eid(cid_t)))
            if loc is None or not isinstance(loc[2], dict):
                return []
            return match.corpse_tags(loc[2])

        def _container_tags(eid_t: Any, path: Any) -> list:
            """container_tags(eid, path): the tags of the var container at
            `path` on the unit (an item): its own `tags`, then the
            `inner_tags` of the containers above it (the vars root
            included), nearest first, minus what an
            `exclude_inherited_tags` cuts. Loopable."""
            _id, e = _resolve_entity(eid_t, "container_tags")
            if not isinstance(path, str) or not path:
                raise FormulaError("container_tags(eid, path): path must be "
                                   "a container's dotted var path.")
            pairs = match.container_tag_sources(e.vars, path)
            if pairs is None:
                raise FormulaError(f"container_tags: `{e.id}` has no "
                                   f"container (a dict) at `{path}`.")
            return [t for t, _s in pairs]

        def _container_has_tag(eid_t: Any, path: Any, filt: Any) -> bool:
            """container_has_tag(eid, path, filter): whether the container's
            tags (container_tags) match the tag filter."""
            f = _tag_filter_arg(filt, "container_has_tag")
            return tag_filter_matches(_container_tags(eid_t, path), f)

        def _containers_with_tag(eid_t: Any, filt: Any,
                                 root: Any = None) -> list:
            """containers_with_tag(eid, filter, root=None): the dotted paths
            of the unit's var containers (under `root`, else every one)
            whose tags match the filter, in the order the vars hold them
            (an inventory's `metal` items). Action dicts, `formulas` dicts
            and `__` keys are left out. Loopable."""
            _id, e = _resolve_entity(eid_t, "containers_with_tag")
            f = _tag_filter_arg(filt, "containers_with_tag")
            if root is not None and (not isinstance(root, str) or not root):
                raise FormulaError("containers_with_tag(...): root= is a "
                                   "dotted var path.")
            out: list = []

            def walk(node: Any, path: str) -> None:
                for k, v in node.items():
                    if not isinstance(v, dict) or str(k).startswith("__") \
                            or k in ("actions", FORMULAS_KEY):
                        continue
                    sub = f"{path}.{k}" if path else str(k)
                    pairs = match.container_tag_sources(e.vars, sub) or []
                    if tag_filter_matches([t for t, _s in pairs], f):
                        out.append(sub)
                    walk(v, sub)
            start: Any = e.vars
            if root is not None:
                for seg in root.split("."):
                    start = start.get(seg) if isinstance(start, dict) \
                        else None
                if not isinstance(start, dict):
                    return []
                if tag_filter_matches(
                        [t for t, _s in match.container_tag_sources(
                            e.vars, root) or []], f):
                    out.append(root)
            walk(start, root or "")
            return out

        def _team_tags(team: Any) -> list:
            """team_tags(team): the team's own tags (`tags` in its team
            data; `grants_unit_tags` there is what its members carry).
            Loopable."""
            if team is None or isinstance(team, (list, dict)):
                raise FormulaError("team_tags(team): team must be a team "
                                   "name.")
            return match.team_tags(team_text(team))

        def _team_has_tag(team: Any, filt: Any) -> bool:
            """team_has_tag(team, filter): whether the team's own tags match
            the tag filter."""
            f = _tag_filter_arg(filt, "team_has_tag")
            return tag_filter_matches(_team_tags(team), f)

        def _map_tags(map: Any = None) -> list:
            """map_tags(map=None): the map's tags (the map var map_tags_var
            names), the formula's map when none is named. Loopable."""
            mp = _map_arg(map, "map_tags") if map is not None else _cur_map()
            return match.map_tags(mp)

        def _map_has_tag(map: Any, filt: Any) -> bool:
            """map_has_tag(map, filter): whether the map's tags match the tag
            filter."""
            f = _tag_filter_arg(filt, "map_has_tag")
            return tag_filter_matches(_map_tags(map), f)

        def _maps_with_tag(filt: Any) -> list:
            """maps_with_tag(filter): the names of the maps whose tags match
            the tag filter, in map order. Loopable."""
            f = _tag_filter_arg(filt, "maps_with_tag")
            return [n for n, mp in match.maps.items()
                    if tag_filter_matches(match.map_tags(mp), f)]

        ns["container_tags"] = _container_tags
        ns["container_has_tag"] = _container_has_tag
        ns["containers_with_tag"] = _containers_with_tag
        ns["team_tags"] = _team_tags
        ns["team_has_tag"] = _team_has_tag
        ns["map_tags"] = _map_tags
        ns["map_has_tag"] = _map_has_tag
        ns["maps_with_tag"] = _maps_with_tag
        ns["unit_tags"] = _unit_tags
        ns["sprite_effects_of"] = _sprite_effects_of
        ns["unit_has_tag"] = _unit_has_tag
        ns["units_with_tag"] = _units_with_tag
        ns["corpse_tags"] = _corpse_tags

        ns["has_action"]     = _has_action
        ns["action_tags_of"] = _action_tags_of
        ns["action_forbidden_by"] = _action_forbidden_by
        ns["immune_to_action"] = _immune_to_action
        ns["entity_actions"] = _entity_actions
        ns["use_action"]     = _use_action

        # ---- summon / despawn family --------------------------------
        # A template is an entity-shaped dict living in ordinary
        # storage (vars / tile data). These primitives turn one into a
        # live entity (or snapshot a live entity back into a template).
        # All route through Match.summon_entity, so the
        # summon_event_limit guard and turn-order/on_entity_spawned
        # wiring are shared.
        def _entity_snapshot(eid_t: Any) -> dict:
            """entity_snapshot(eid): capture an entity into a
            summon-ready template dict (id and position stripped). Pair with
            var_set / tile_set to store it, then summon / summon_from
            to instantiate copies."""
            _, e = _resolve_entity(eid_t, "entity_snapshot")
            return match.capture_statblock(e)

        def _place_map(fname: str, mv: Any) -> Any:
            """The map a summon places on: map=, else the hook's map, else
            `self`'s map, else the match's only map."""
            if mv is not None:
                if isinstance(mv, str) and mv not in match.maps \
                        and mv != "view" and not mv.startswith("@"):
                    raise FormulaError(
                        f"{fname}(...): this match has no map named `{mv}` "
                        f"(maps: {', '.join(match.maps)}); an id prefix "
                        f"goes in id_prefix=.")
                return _map_arg(mv, fname)
            hook = (extras.get("tile_map") or extras.get("zone_map")
                    or extras.get("context_map"))
            if _map_stack or (hook and hook in match.maps):
                return _cur_map()
            se = match.entities.get(ctx.target) if ctx.target else None
            return match.map_of(se) if se is not None else _cur_map()

        def _summon(template: Any, x: Any, y: Any, map: Any = None, *,
                    id_prefix: Any = None) -> str:
            """summon(template, x, y, map=None, id_prefix=None): instantiate a
            live entity from a template dict at exactly (x, y). Raises
            (off-grid / occupied) if the cell isn't free — use
            summon_near to ring-search. Returns the new entity id.
            id_prefix overrides the auto-derived id base (template
            name, else 'summon'); the engine appends a counter to keep
            ids unique (keyword only). map (the slot after the coordinates,
            as in move_entity and summon_template) places it on another map
            (default: the hook's map, else self's, else the only one); a
            cell [x, y, map] in the x slot names its map."""
            prefix = None if id_prefix is None else str(id_prefix)
            mp = _place_map("summon", map)
            try:
                new_id, _log = match.summon_entity(
                    template, x, y, id_prefix=prefix, mp=mp,
                )
                match.surface_log(_log)
            except (VTTError, NotFound) as ex:
                raise FormulaError(str(ex))
            engine._note_affected(new_id)
            return new_id

        def _summon_near(template: Any, x: Any, y: Any, radius: Any,
                         map: Any = None, *, id_prefix: Any = None) -> str:
            """summon_near(template, x, y, radius, map=None, id_prefix=None): like
            summon, but searches outward (Chebyshev rings, nearest
            first) up to `radius` for the first free in-bounds cell.
            Raises only if no free cell is found in range. Ideal for
            'spawn a minion adjacent to me' (radius 1)."""
            if not isinstance(radius, int) or isinstance(radius, bool):
                raise FormulaError("summon_near: radius must be an int.")
            prefix = None if id_prefix is None else str(id_prefix)
            mp = _place_map("summon_near", map)
            try:
                new_id, _log = match.summon_entity(
                    template, x, y, id_prefix=prefix, near_radius=radius,
                    mp=mp,
                )
                match.surface_log(_log)
            except (VTTError, NotFound) as ex:
                raise FormulaError(str(ex))
            engine._note_affected(new_id)
            return new_id

        def _summon_from(path: Any, x: Any, y: Any, map: Any = None, *,
                         id_prefix: Any = None) -> str:
            """summon_from(path, x, y, map=None, id_prefix=None): read a template
            from `self`'s vars at the dotted `path`, then summon it
            (strict placement). Convenience for the common case where
            the summoner stores its blueprint in its own vars — e.g. a
            boss with `minion_template` in vars calls
            `summon_from('minion_template', x, y)`. For templates in a
            tile or another entity, fetch with tile_get / var_get and
            use summon(...) directly."""
            if not isinstance(path, str) or not path:
                raise FormulaError("summon_from: path must be a non-empty string.")
            if isinstance(x, str) and path in match.entities:
                raise FormulaError(
                    f"summon_from: the path comes first, read on `self`: "
                    f"summon_from('{x}', x, y). For another unit's vars: "
                    f"summon(var_get('{path}', '{x}'), x, y).")
            self_id = ctx.target
            if self_id is None:
                raise FormulaError(
                    "summon_from: no `self` entity bound — call it from a "
                    "passive / action / `!eval --as <eid>` so `self` "
                    "resolves the vars owner."
                )
            e = match.entities.get(self_id)
            if e is None:
                raise FormulaError(f"summon_from: entity '{self_id}' not found.")
            cur: Any = e.vars
            for seg in path.split("."):
                if not isinstance(cur, dict) or seg not in cur:
                    raise FormulaError(
                        f"summon_from: `{self_id}` has no template at "
                        f"vars '{path}'."
                    )
                cur = cur[seg]
            return _summon(cur, x, y, map, id_prefix=id_prefix)

        def _transfer_entity(eid_t: Any, dest_t: Any, x: Any = None,
                             y: Any = None, map: Any = None) -> Any:
            """transfer_entity(eid, match, x=None, y=None, map=None): move the
            unit, with its whole body (parts, segments), into another match
            of this server — a portal, a gate to another table. The
            destination must accept units from this match (a host of it ran
            `!match link <this match>`). It lands at (x, y) (default: its
            current cell; a coordinate works as x) on the destination's map
            `map` (needed when it has several). Returns its id there (a
            colliding id gets a suffix), or None when it died leaving. Each
            match takes its own undo step: undoing either side changes only
            that match."""
            eid, e = _resolve_entity(eid_t, "transfer_entity")
            mgr = CURRENT_WORKSPACE.get()
            if mgr is None or mgr.matches.get(match.id) is not match:
                raise FormulaError("transfer_entity: this formula runs "
                                   "outside a server's matches.")
            dest_id = str(dest_t) if isinstance(dest_t, str) else None
            dest = mgr.matches.get(dest_id) if dest_id else None
            if dest is None:
                raise FormulaError(f"transfer_entity: no match with id "
                                   f"{dest_t!r}.")
            if dest is match:
                raise FormulaError("transfer_entity: the unit is already in "
                                   "that match (move_entity moves it here).")
            if not mgr.link_trusts(dest, match):
                raise FormulaError(
                    f"transfer_entity: `{dest_id}` doesn't accept units from "
                    f"`{match.id}` (a host of `{dest_id}` runs `!match link "
                    f"{match.id}` there).")
            if y is None and x is not None and (
                    isinstance(x, (list, tuple)) or hasattr(x, "x")):
                c = x
                x, y = _coord_x(c), _coord_y(c)
                if map is None:
                    map = _coord_map(c)
            for v, what in ((x, "x"), (y, "y")):
                if v is not None and (not isinstance(v, int)
                                      or isinstance(v, bool)):
                    raise FormulaError(f"transfer_entity: {what} must be a "
                                       f"whole number.")
            if (x is None) != (y is None):
                raise FormulaError("transfer_entity: give both x and y, or "
                                   "neither.")
            if map is not None and not isinstance(map, str):
                raise FormulaError("transfer_entity: map= is a map name of "
                                   "the destination match.")
            # Inside an action, the other matches are saved first, so a
            # failed action puts the destination back too.
            guard = CROSS_MATCH_GUARD.get()
            if guard is not None:
                guard()
            # Arrival hooks may send the unit on (two linked matches each
            # sending arrivals back): each hop counts as a nested movement
            # hook, bounded by move_hook_recursion_limit.
            depth = MOVE_HOOK_DEPTH.get()
            if depth >= move_hook_limit(match.rules):
                raise FormulaError(
                    f"transfer_entity: transfers nested past "
                    f"move_hook_recursion_limit "
                    f"({move_hook_limit(match.rules)}): an arrival's hooks "
                    f"keep sending units on.")
            dest_pre = dest.to_dict(include_history=False)
            hop = MOVE_HOOK_DEPTH.set(depth + 1)
            try:
                new_id, log = mgr.copy_entity(match.id, dest.id, eid, x, y,
                                              move=True, dest_map=map)
            except (VTTError, NotFound) as ex:
                raise FormulaError(f"transfer_entity: {ex}")
            finally:
                MOVE_HOOK_DEPTH.reset(hop)
            match.surface_log(log)
            if dest.to_dict(include_history=False) != dest_pre:
                # The arrival is the destination's own undo step; the
                # departure is part of this command's step here.
                dest.history.record_command(
                    dest, f"transfer_entity {eid} (arrival from {match.id})",
                    pre_state=dest_pre, by=COMMAND_USER.get() or "")
            # A replay of this command couldn't redo the transfer without
            # the other match: journal the state it left.
            jstate = JOURNAL_AS_STATE.get()
            if jstate is not None:
                jstate[0] = True
            sent = MATCHES_SENT_UNITS.get()
            if sent is not None:
                sent.add(match.id)
            return new_id

        def _remove_entity(eid_t: Any) -> bool:
            """remove_entity(eid): despawn an entity — the complement of
            summon. Removes it from the match, turn order, and any
            groups. Returns True. Use for 'minion expires after N
            turns', 'banish', cleanup of summoned waves. Raises if the
            id isn't a live entity."""
            eid, e = _resolve_entity(eid_t, "remove_entity")
            # A snake segment follows the segment_removal_mode rule.
            match.surface_log(match.despawn_entity(e))
            return True

        def _workspace_templates() -> Dict[str, Any]:
            ws = CURRENT_WORKSPACE.get()
            return getattr(ws, "templates", None) or {}

        def _readable_templates() -> Dict[str, Any]:
            """The library as the reader of a `$()` view may read it: a
            private template (`!template private`) left out. The engine's
            own formulas read it whole."""
            lib = _workspace_templates()
            hidden = private_template_names(
                lib, getattr(match, "_view_templates", None))
            if not hidden:
                return lib
            return {k: v for k, v in lib.items() if k not in hidden}

        def _usable(fn: str, key: str, tpl: Any) -> Any:
            """A creator-level template the formula's view may not read
            (a mutating `!eval`'s caller, as its commands are judged)
            answers as missing under creator_template_use `none` (V22,
            V20's formula half)."""
            if (tpl is not None and template_private_level(tpl)
                    == TEMPLATE_CREATOR_ONLY and template_hidden(
                        tpl, getattr(match, "_view_templates", None))
                    and str(match.rules.get("creator_template_use",
                                            "none")) != "use"):
                return None
            return tpl

        def _template_spawn(fn: str, name: Any, x: Any, y: Any,
                            radius: Any, mv: Any = None,
                            want_id: Any = None, args: Any = None,
                            sets: Any = None, zone: Any = None,
                            count: Any = 1, fit: Any = "body",
                            layers: Any = None) -> Any:
            if not isinstance(name, str):
                raise FormulaError(f"{fn}: the template name must be text.")
            if zone is None:
                for v, what in ((x, "x"), (y, "y")):
                    if not isinstance(v, int) or isinstance(v, bool):
                        raise FormulaError(f"{fn}: {what} must be a whole "
                                           f"number.")
            key = name.strip().lower()
            tpl = _usable(fn, key, _workspace_templates().get(key))
            if tpl is None:
                raise FormulaError(f"{fn}: this server has no template "
                                   f"`{name}` (see `!template list`).")
            if tpl.get("kind") == "partial":
                raise FormulaError(f"{fn}: `{key}` is a partial template "
                                   f"(give_template builds it into a "
                                   f"unit).")
            if want_id is not None and not isinstance(want_id, str):
                raise FormulaError(f"{fn}: id= must be text.")
            if args is not None and not isinstance(args, dict):
                raise FormulaError(f"{fn}: args must be a dict "
                                   "({'level': 2}).")
            if sets is not None and not isinstance(sets, dict):
                raise FormulaError(f"{fn}: set must be a dict of path -> "
                                   "value ({'team': 'red', 'hp': 20}).")
            if layers:
                names = ([w.strip() for w in layers.split(",")]
                         if isinstance(layers, str) else layers)
                if not isinstance(names, list) or not all(
                        isinstance(w, str) and w for w in names):
                    raise FormulaError(f"{fn}: layers must be a list of "
                                       f"partial templates (['elite']).")
                names = [w.strip().lower() for w in names]
                for w in names:
                    if _usable(fn, w, _workspace_templates().get(w)) is None:
                        raise FormulaError(f"{fn}: this server has no "
                                           f"template `{w}` (layers).")
                try:
                    tpl = match.layered_template(key, tpl, names)
                except VTTError as ex:
                    raise FormulaError(f"{fn}: {ex}")
            pick = None
            if zone is not None:
                if not isinstance(zone, str):
                    raise FormulaError(f"{fn}: the zone name must be text.")
                if not isinstance(fit, str):
                    raise FormulaError(f"{fn}: fit must be text.")
                if not isinstance(count, int) or isinstance(count, bool) \
                        or count < 1:
                    raise FormulaError(f"{fn}: count must be a whole "
                                       f"number >= 1.")
                if count > 1 and want_id is not None:
                    raise FormulaError(f"{fn}: id= names one unit; count= "
                                       f"spawns several.")
                try:
                    mp, pick = match.zone_spawn_picker(zone, fit)
                except (VTTError, NotFound) as ex:
                    raise FormulaError(f"{fn}: {ex}")
            else:
                mp = _place_map(fn, mv)
            from logic import (COMMAND_CTX, TEMPLATE_ON_SPAWN_KEY,
                               numbered_name)
            from reactions import _sync
            import action as _action

            def place() -> Tuple[List[str], List[str]]:
                if pick is not None:
                    from action import _rollback_match
                    pre = match.to_dict(include_history=False)
                    ids: List[str] = []
                    out: List[str] = []
                    try:
                        held: List[str] = []
                        with _held_arrivals(held):
                            for n in range(1, count + 1):
                                nid, more = match.spawn_template(
                                    key, tpl, 0, 0, mp=mp,
                                    exact_id=want_id,
                                    overrides=numbered_name(
                                        dict(sets or {}), n), pick=pick)
                                ids.append(nid)
                                out += [str(v) for v in more]
                        out += [str(v) for v in held]
                    except VTTError as ex:
                        _rollback_match(match, None, pre)
                        raise VTTError(f"only {len(ids)} of {count} "
                                       f"`{key}` fit in zone `{zone}`; "
                                       f"spawned none ({ex}).")
                    return ids, out
                nid, more = match.spawn_template(key, tpl, x, y,
                                                 near_radius=radius, mp=mp,
                                                 exact_id=want_id,
                                                 overrides=numbered_name(
                                                     dict(sets or {}), 1))
                return [nid], list(more)
            try:
                if not tpl.get(TEMPLATE_ON_SPAWN_KEY):
                    # No code: the args are checked, then the spawn.
                    _action.template_args_filled(match, tpl,
                                                 dict(args or {}), key)
                    ids, _log = place()
                    ok, why = True, None
                else:
                    mgr_local = getattr(match, "_runtime_mgr", None) \
                        or CURRENT_WORKSPACE.get()
                    ctx_local = getattr(match, "_runtime_ctx", None) \
                        or COMMAND_CTX.get()
                    buf = (ctx_local
                           if isinstance(ctx_local, _action._BufferCtx)
                           else _action._BufferCtx.for_ctx(ctx_local))
                    top = match._action_depth == 0
                    ok, why, ids, _log = _sync(_action.template_spawn(
                        match, mgr_local, buf, key, tpl, dict(args or {}),
                        place))
                    if top and buf is not ctx_local \
                            and getattr(buf, "out", None):
                        match.surface_log(list(buf.out))
            except (VTTError, NotFound) as ex:
                # A nested call's refusal already names the function.
                txt = str(ex)
                raise FormulaError(txt if txt.startswith(f"{fn}: ")
                                   else f"{fn}: {txt}")
            if not ok:
                msg = why[1] if isinstance(why, tuple) else why
                match.surface_log([f"❌ spawn `{key}`: {msg}"])
                return None
            match.surface_log(_log)
            for i in ids:
                engine._note_affected(i)
            return list(ids) if zone is not None else ids[0]

        def _summon_template(name: Any, x: Any, y: Any, map: Any = None,
                             id: Any = None, args: Any = None,
                             set: Any = None,
                             layers: Any = None) -> Optional[str]:
            """summon_template(name, x, y, map=None, id=None, args=None,
            set=None, layers=None): spawn the server's saved template `name` (`!template
            save`) at exactly (x, y), with its body parts.
            Its id is the template name (`guardsman`, then `guardsman2`,
            ...; `mk2`, then `mk2_2`), or `id` (refused when taken). `args` is a dict of the
            spawn args the template declares (`!template arg`); a template
            with on_spawn code runs it on the new unit, and a fail() there
            takes the spawn back. `set` overrides the template's values for
            this spawn ({'team': 'red', 'hp': 20, 'name': 'Orc Chief'};
            `name` the display name, any other key a var path), written
            before the unit spawns as the template's own values are.
            `layers` lays partial templates on the whole unit in order
            (['elite', 'burning']), under what `set` writes.
            Returns the new id, or None when the code refused."""
            return _template_spawn("summon_template", name, x, y, None, map,
                                   id, args, set, layers=layers)

        def _summon_template_near(name: Any, x: Any, y: Any, radius: Any,
                                  map: Any = None, id: Any = None,
                                  args: Any = None, set: Any = None,
                                  layers: Any = None) -> Optional[str]:
            """summon_template_near(name, x, y, radius, map=None, id=None,
            args=None, set=None, layers=None): summon_template, but at the nearest free
            cell within `radius` (Chebyshev rings)."""
            if not isinstance(radius, int) or isinstance(radius, bool) \
                    or radius < 0:
                raise FormulaError("summon_template_near: radius must be a "
                                   "whole number >= 0.")
            return _template_spawn("summon_template_near", name, x, y, radius,
                                   map, id, args, set, layers=layers)

        def _summon_template_in(name: Any, zone: Any, count: Any = 1,
                                fit: Any = "body", args: Any = None,
                                set: Any = None, id: Any = None,
                                layers: Any = None) -> Any:
            """summon_template_in(name, zone, count=1, fit='body',
            args=None, set=None, id=None, layers=None): spawn `count` copies of template
            `name` on random free spots of zone `zone` (the match's dice),
            on the zone's map: fit 'body' keeps each whole body inside the
            zone, 'anchor' only its top-left cell. All or nothing. args /
            set / layers / id as summon_template (id= for one copy); `{n}`
            in set's name is the copy's number ({'name': 'Goblin {n}'}).
            Returns the list of new ids, or None when on_spawn code refused."""
            return _template_spawn("summon_template_in", name, 0, 0, None,
                                   None, id, args, set, zone=zone,
                                   count=count, fit=fit, layers=layers)

        def _has_template(name: Any) -> bool:
            """has_template(name): True when this server has a saved template
            of that name."""
            return isinstance(name, str) and \
                name.strip().lower() in _readable_templates()

        def _template_data(name: Any, path: Any = "") -> Any:
            """template_data(name, path=""): the server's saved template
            `name` with every partial reference resolved, or the value at
            `path` in it (a partial's paths start inside its data; an entity
            template's at its top: `vars.hp`). A copy: read-only."""
            if not isinstance(name, str) or not isinstance(path, str):
                raise FormulaError("template_data(name, path): name and "
                                   "path must be text.")
            key_name = name.strip().lower()
            tpl = _readable_templates().get(key_name)
            if tpl is None:
                raise FormulaError(f"template_data: this server has no "
                                   f"template `{name}`.")
            view_reader = getattr(match, "_view_reader", None)
            # The expansion is made once per command (kept with the
            # command's partial cache, which any template edit clears) and
            # each call copies only the value at `path`; what the calls
            # return is charged to partial_template_size_limit per command,
            # so a loop can't copy a big template thousands of times.
            cache = PARTIAL_CACHE.get()
            ckey = ("template_data", getattr(CURRENT_WORKSPACE.get(),
                                             "guild_key", None),
                    match.id, bool(match.rules.get("template_pinning", False)),
                    key_name, view_reader,
                    getattr(match, "_view_templates", None))
            data = cache.get(ckey) if cache is not None else None
            if data is None:
                try:
                    # A private partial it references reads as empty to
                    # a reader who may not read it (V19).
                    with private_templates_hidden(
                            getattr(match, "_view_templates", None)):
                        data = match.expand_template(tpl)
                except (VTTError, NotFound) as ex:
                    raise FormulaError(f"template_data: {ex}")
                # Without the private vars the reader can't read (#70).
                if view_reader is not None:
                    if tpl.get("kind") == "partial":
                        data = reader_template(
                            {"kind": "partial", "data": data}, match.rules,
                            view_reader)["data"]
                    else:
                        data = reader_template(data, match.rules,
                                               view_reader)
                if cache is not None:
                    cache[ckey] = data
            node: Any = data
            if path not in ("", "."):
                for k in path.split("."):
                    if not isinstance(node, dict) or k not in node:
                        raise FormulaError(f"template_data: `{name}` has "
                                           f"nothing at `{path}`.")
                    node = node[k]
            if cache is not None:
                limit = int(match.rules.get("partial_template_size_limit",
                                            20000))
                spent = cache.get("template_data_spent", 0) + _node_count(node)
                if spent > limit:
                    raise FormulaError(
                        f"template_data: this command has read {spent} "
                        f"values from templates, past "
                        f"partial_template_size_limit ({limit}) per command.")
                cache["template_data_spent"] = spent
            return copy.deepcopy(node)

        def _template_names() -> List[str]:
            """template_names(): the server's saved template names, sorted.
            Loopable."""
            return _by_name(_readable_templates())

        def _give_template(eid_t: Any, path: Any, name: Any,
                           args: Any = None, add: Any = False) -> bool:
            """give_template(eid, path, name, args=None, add=False): give
            partial template `name` to the unit at var `path` (None = the
            template's default path), marked so the unit's own changes to
            it are recorded (`!template give`). `add=True` lays it on the
            container there as a layer (`!template give ... add`), which
            take_template takes off again. `args` is a dict of the
            args the template declares. A template with `on_give` runs that
            code for the give (from inside its own code this builds the
            container plainly). Returns True, or False when the code
            refused with fail()."""
            _, e = _resolve_entity(eid_t, "give_template")
            if path is not None and (not isinstance(path, str)
                                     or path == "."):
                raise FormulaError("give_template: path must be a var path "
                                   "(`inventory.axe`), or None for the "
                                   "template's default path.")
            if not isinstance(name, str):
                raise FormulaError("give_template: the template name must "
                                   "be text.")
            if args is not None and not isinstance(args, dict):
                raise FormulaError("give_template: args must be a dict "
                                   "({'amount': 4}).")
            key = name.strip().lower()
            if _usable("give_template", key, _workspace_templates().get(
                    key)) is None and key in _workspace_templates():
                raise FormulaError(f"give_template: There is no partial "
                                   f"template `{key}`.")
            from logic import COMMAND_CTX
            from reactions import _sync
            import action as _action
            mgr_local = getattr(match, "_runtime_mgr", None) \
                or CURRENT_WORKSPACE.get()
            ctx_local = getattr(match, "_runtime_ctx", None) \
                or COMMAND_CTX.get()
            buf = (ctx_local if isinstance(ctx_local, _action._BufferCtx)
                   else _action._BufferCtx.for_ctx(ctx_local))
            top = match._action_depth == 0
            try:
                ok, why, log, _p = _sync(_action.template_give(
                    match, mgr_local, buf, e, key, path or None,
                    dict(args or {}), giver=_action.current_giver(),
                    add=bool(add)))
            except (VTTError, NotFound) as ex:
                raise FormulaError(f"give_template: {ex}")
            if top and buf is not ctx_local and getattr(buf, "out", None):
                match.surface_log(list(buf.out))
            if log:
                match.surface_log(log)
            if not ok:
                msg = why[1] if isinstance(why, tuple) else why
                match.surface_log([f"❌ give `{key}`: {msg}"])
                return False
            engine._note_affected(e.id)
            return True

        def _take_template(eid_t: Any, path: Any, name: Any) -> bool:
            """take_template(eid, path, name): take layer `name` off the
            unit's container at var `path` (`!template take`): what the
            layer changed goes back, the unit's own later changes stay.
            True, or False when the container has no such layer."""
            _, e = _resolve_entity(eid_t, "take_template")
            if not isinstance(path, str) or not isinstance(name, str):
                raise FormulaError("take_template(eid, path, name): path and "
                                   "name must be text.")
            key = name.strip().lower()
            mk = _template_marker(e, path)
            if mk is None or key not in [
                    x for x in (mk.get("layers") or [])[
                        mk.get("base_layers") or 0:]]:
                return False
            try:
                log = match.take_layer(e, path, key)
            except (VTTError, NotFound) as ex:
                raise FormulaError(f"take_template: {ex}")
            match.surface_log(log)
            engine._note_affected(e.id)
            return True

        def _template_marker(e: Any, path: str) -> Optional[Dict[str, Any]]:
            node: Any = e.vars
            for k in ([] if path in ("", ".") else path.split(".")):
                node = node.get(k) if isinstance(node, dict) else None
            mk = node.get(TEMPLATE_MARKER) if isinstance(node, dict) else None
            return mk if isinstance(mk, dict) else None

        def _template_layers(eid_t: Any, path: Any = "") -> List[Any]:
            """template_layers(eid, path=""): the partials laid on the
            container at `path` ('' = the unit's vars) as layers, in the
            order added; [] without any. The one it is built from is
            template_of's."""
            _, e = _resolve_entity(eid_t, "template_layers")
            if not isinstance(path, str):
                raise FormulaError("template_layers(eid, path): path must "
                                   "be a string.")
            mk = _template_marker(e, path) or {}
            hidden = private_template_names(
                _workspace_templates(),
                getattr(match, "_view_templates", None))
            return [PRIVATE_REF_TEXT if x in hidden else x
                    for x in mk.get("layers") or [] if isinstance(x, str)]

        def _template_of(eid_t: Any, path: Any = "") -> Any:
            """template_of(eid, path=""): the name of the partial template
            the container at `path` ('' = the unit's vars) is built from,
            or None (its layers: template_layers)."""
            _, e = _resolve_entity(eid_t, "template_of")
            if not isinstance(path, str):
                raise FormulaError("template_of(eid, path): path must be a "
                                   "string.")
            got = (_template_marker(e, path) or {}).get("name")
            if got is not None and got in private_template_names(
                    _workspace_templates(),
                    getattr(match, "_view_templates", None)):
                return PRIVATE_REF_TEXT   # V19: a private template's name
            return got

        ns["give_template"]        = _give_template
        ns["take_template"]        = _take_template
        ns["template_layers"]      = _template_layers
        ns["template_of"]          = _template_of
        ns["summon_template"]      = _summon_template
        ns["summon_template_in"]   = _summon_template_in
        ns["summon_template_near"] = _summon_template_near
        ns["has_template"]         = _has_template
        ns["template_names"]       = _template_names

        def _prefab_get(fn: str, name: Any) -> Tuple[Any, str, Dict[str, Any]]:
            # Read through prefab_read: the command's journal entry records
            # what it read (journals don't carry the library).
            ws = CURRENT_WORKSPACE.get()
            pf = (prefab_read(ws, name.strip().lower())
                  if isinstance(name, str) else None)
            if pf is None:
                raise FormulaError(f"{fn}: this server has no prefab "
                                   f"`{name}` (`!prefab list`).")
            return ws, name.strip().lower(), pf

        def _stamp_prefab(name: Any, x: Any, y: Any, map: Any = None,
                          mode: Any = None, rotate: Any = 0, flip: Any = None,
                          team: Any = None, confirm: Any = False,
                          prefix: Any = None) -> list:
            """stamp_prefab(name, x, y, map=None, mode=None, rotate=0,
            flip=None, team=None, confirm=False, prefix=None): stamp the server's prefab
            `name` (`!prefab save`) with its top-left cell at (x, y), as
            `!prefab stamp` does: mode overlay / keep / replace (default the
            prefab_stamp_mode rule; replace deletes what lies in the
            rectangle and needs confirm=True), rotate 0 / 90 / 180 / 270
            clockwise, flip 'h' / 'v', team= for every stamped unit,
            prefix= naming each stamped zone `<prefix>_<saved name>` (a
            name taken refuses the stamp). Returns the new top-level unit ids; refused whole when it
            can't be done."""
            from prefab import stamp_prefab as _stamp, NeedsConfirm
            ws, key_name, pf = _prefab_get("stamp_prefab", name)
            for v, what in ((x, "x"), (y, "y"), (rotate, "rotate")):
                if not isinstance(v, int) or isinstance(v, bool):
                    raise FormulaError(f"stamp_prefab: {what} must be a "
                                       f"whole number.")
            for v, what in ((mode, "mode"), (flip, "flip"), (team, "team"),
                            (prefix, "prefix")):
                if v is not None and not isinstance(v, str):
                    raise FormulaError(f"stamp_prefab: {what}= must be text.")
            mp = _map_arg(map, "stamp_prefab") if map is not None \
                else _cur_map()
            try:
                res = _stamp(ws, match, key_name, pf, x, y, mp,
                             mode=mode, rotate=rotate, flip=flip, team=team,
                             confirm=bool(confirm), prefix=prefix)
            except NeedsConfirm as ex:
                raise FormulaError(f"stamp_prefab: {ex} (in a formula: "
                                   f"confirm=True).")
            except VTTError as ex:
                raise FormulaError(f"stamp_prefab: {ex}")
            match.surface_log(res["notes"] + res["log"])
            return list(res["units"])

        def _prefab_names() -> list:
            """prefab_names(): the server's saved prefab names, sorted.
            Loopable."""
            return prefab_read_names(CURRENT_WORKSPACE.get())

        def _prefab_size(name: Any) -> list:
            """prefab_size(name): the prefab's [width, height] (before any
            rotation)."""
            _ws, _n, pf = _prefab_get("prefab_size", name)
            return [int(pf["width"]), int(pf["height"])]

        ns["stamp_prefab"] = _stamp_prefab
        ns["prefab_names"] = _prefab_names
        ns["prefab_size"] = _prefab_size
        ns["template_data"]        = _template_data
        ns["entity_snapshot"] = _entity_snapshot
        ns["summon"]          = _summon
        ns["summon_near"]     = _summon_near
        ns["transfer_entity"] = _transfer_entity
        ns["summon_from"]     = _summon_from
        ns["remove_entity"]   = _remove_entity

        # ---- death / corpse family ---------------------------------
        # All death/corpse mutations route through Match.check_death /
        # Match.revive_corpse so on_death / on_revive fire consistently
        # and corpse tile-data stays the authoritative position store.
        def _kill(eid_t: Any) -> bool:
            """kill(eid): trigger death on `eid` unconditionally. Used
            for instant-kill effects, abilities that bypass hp, and
            'cleanup' patterns.

            Pipeline:
              1. Run `default_kill_function_effects` (default
                 `entity[self].hp = 0`) on the target — so the corpse
                 reads naturally (no 99/99hp corpses) and any GM-
                 configured pre-death effects fire. Skipped if the
                 rule is empty.
              2. Run the death unconditionally — fires
                 on_death, stores corpse (or deletes per
                 death_result), removes from turn order. Bypasses the
                 death CONDITION so kill works regardless of what the
                 GM configured.

            Returns True if the entity was present and got killed,
            False if there was no such entity to begin with."""
            # Effects-formula run + unconditional death pipeline live in
            # Match.kill_entity (shared with the !ent kill command).
            eid = _eid(eid_t)
            got = run_in_hook_chain(match, lambda: match.kill_entity(eid))
            if got is HOOK_SPENT:
                return False
            killed, _log = got
            match.surface_log(_log)
            return killed

        def _revive(eid_t: Any) -> str:
            """revive(eid): bring back the corpse with id `eid`. Spawns
            a fresh entity from the stored snapshot at the corpse's
            tile coords, removes the corpse, and fires on_revive on
            the restored entity. Hp is restored to max_hp; per-revive
            customization belongs in an on_revive passive. Returns
            the revived entity id. Raises if no such corpse exists."""
            eid = str(_eid(eid_t))
            try:
                new_id, _log = match.revive_corpse(eid)
                match.surface_log(_log)
            except VTTError as ex:
                raise FormulaError(str(ex))
            engine._note_affected(new_id)
            return new_id

        def _remove_corpse(eid_t: Any) -> bool:
            """remove_corpse(eid): take the corpse of unit `eid` off the map
            (it rots, burns, is carried off). Its id, and the ids of the
            body parts it held, are free again. Returns True, False when
            no such corpse lies anywhere."""
            eid = str(_eid(eid_t))
            return match.remove_corpse(eid)

        def _transform(eid_t: Any, template: Any, stash_path: Any = None) -> str:
            """transform(eid, template, stash_path=None): swap eid's statblock
            (name/vars/passives/clamps/parts) for `template` (a server
            template's name, or a statblock dict), KEEPING its
            id/position/facing/team/turn-order slot and its statuses beside
            the form's (`!ent transform`; replace_form keeps only the
            form's). HP carries per the transform_hp_mode rule. If
            `stash_path` is given, the pre-transform statblock is stored at
            entity[eid].<stash_path> so revert(eid, stash_path) can restore
            it (stash paths are ordinary vars, so transforms stack). Returns
            eid."""
            return _transform_as(eid_t, template, stash_path, "merge")

        def _replace_form(eid_t: Any, template: Any,
                          stash_path: Any = None) -> str:
            """replace_form(eid, template, stash_path=None): transform eid
            into `template` with the form's statuses only (`!ent replace`):
            the unit's own go, except those whose `on_transform` is keep.
            Otherwise as transform(). Returns eid."""
            return _transform_as(eid_t, template, stash_path, "replace")

        def _transform_as(eid_t: Any, template: Any, stash_path: Any,
                          statuses: str) -> str:
            eid = str(_eid(eid_t))
            sp = None if stash_path is None else str(stash_path)
            if isinstance(template, str):
                # A server template by its name; anything else is refused
                # by transform_entity with what a form is.
                key = template.strip().lower()
                saved = _readable_templates().get(key)
                if saved is not None:
                    if saved.get("kind") == "partial":
                        raise FormulaError(
                            f"`{template}` is a partial template, no whole "
                            f"unit: give_template() puts one on a unit.")
                    template = _template_data(key)
            try:
                match.surface_log(match.transform_entity(
                    eid, template, sp, statuses=statuses))
            except VTTError as ex:
                raise FormulaError(str(ex))
            engine._note_affected(eid)
            return eid

        def _revert(eid_t: Any, stash_path: Any) -> str:
            """revert(eid, stash_path): restore eid's statblock from the
            snapshot stashed at entity[eid].<stash_path> by transform().
            Returns eid. Raises if no stashed statblock is found there."""
            eid = str(_eid(eid_t))
            try:
                match.surface_log(match.revert_entity(eid, str(stash_path)))
            except VTTError as ex:
                raise FormulaError(str(ex))
            engine._note_affected(eid)
            return eid

        def _has_corpse(eid_t: Any) -> bool:
            """has_corpse(eid): True iff a corpse with id `eid` exists
            in this match. For conditional revives, "necromancer
            harvests bones" patterns, etc."""
            return match.find_corpse(str(_eid(eid_t))) is not None

        def _corpse_at(eid_t: Any) -> tuple:
            """corpse_at(eid): the (x, y) tile coordinates of the
            corpse with id `eid` ([x, y, map] when it lies on a map other
            than the formula's own). Authoritative source (tile location,
            never the embedded snapshot). Raises if no such corpse."""
            eid = str(_eid(eid_t))
            loc = match.find_corpse(eid)
            if loc is None:
                raise FormulaError(f"corpse_at: no corpse with id '{eid}'.")
            x, y = loc[0], loc[1]
            # A corpse on a map other than the formula's own carries it.
            if loc[3].name != _default_map_name():
                return [x, y, loc[3].name]
            return (x, y)

        def _all_corpses() -> list:
            """all_corpses(): list of corpse ids in the match (insertion
            order by tile, then by id). Loopable — `for cid in
            all_corpses(): if condition: revive(cid)`."""
            return [eid for (_mp, _x, _y, eid, _c) in match.every_corpse()]

        # ---- corpse var introspection ----
        # A corpse is a stored snapshot (corpse["entity"] = Entity.to_dict
        # at death). These read the DEAD entity's frozen vars by dotted
        # path — the loot / "raise with the same statline" / "was it
        # carrying the key?" patterns. Read-only: a corpse's snapshot is
        # immutable until revive. Mirror var_get / var_has semantics
        # (raise on missing for the getter unless a default is supplied;
        # bool for the has-check). Status is intentionally NOT exposed yet.
        _corpse_no_default = object()

        def _corpse_vars(eid: str):
            """The dead entity's stored vars dict, or None if no such
            corpse (an empty dict if the corpse has no vars)."""
            loc = match.find_corpse(eid)
            if loc is None:
                return None
            corpse = loc[2]
            ent = corpse.get("entity") if isinstance(corpse, dict) else None
            cv = ent.get("vars") if isinstance(ent, dict) else None
            return cv if isinstance(cv, dict) else {}

        def _corpse_has(eid_t: Any, path: Any) -> bool:
            """corpse_has(eid, path): True iff the dotted vars path
            resolves on the corpse's stored snapshot. False on a missing
            corpse / missing path / nesting into a scalar (no raise)."""
            if not isinstance(path, str) or not path:
                raise FormulaError("corpse_has(eid, path): path must be a non-empty string.")
            cv = _corpse_vars(str(_eid(eid_t)))
            if cv is None:
                return False
            cur: Any = cv
            for k in path.split("."):
                if not isinstance(cur, dict) or k not in cur:
                    return False
                cur = cur[k]
            return True

        def _corpse_var(eid_t: Any, path: Any,
                        default: Any = _corpse_no_default) -> Any:
            """corpse_var(eid, path[, default]): read the dead entity's
            stored var at a dotted path (the corpse-snapshot equivalent of
            var_get). Raises if the corpse or the path is missing, UNLESS a
            `default` is supplied, in which case the default is returned."""
            if not isinstance(path, str) or not path:
                raise FormulaError("corpse_var(eid, path[, default]): path must be a non-empty string.")
            eid = str(_eid(eid_t))
            cv = _corpse_vars(eid)
            if cv is None:
                if default is _corpse_no_default:
                    raise FormulaError(f"corpse_var: no corpse with id '{eid}'.")
                return default
            cur: Any = cv
            for k in path.split("."):
                if not isinstance(cur, dict) or k not in cur:
                    if default is _corpse_no_default:
                        raise FormulaError(
                            f"corpse_var: corpse '{eid}' has no value at '{path}'.")
                    return default
                cur = cur[k]
            return cur

        ns["kill"]         = _kill
        ns["revive"]       = _revive
        ns["remove_corpse"] = _remove_corpse
        ns["transform"]    = _transform
        ns["replace_form"] = _replace_form
        ns["revert"]       = _revert
        ns["has_corpse"]   = _has_corpse
        ns["corpse_at"]    = _corpse_at

        def _corpse_cell(eid_t: Any) -> Any:
            """corpse_cell(eid): the cell the corpse of `eid` lies on (its
            body's top-left cell; [x, y, map] when it lies on a map other
            than the formula's own), or None when there is no such corpse:
            corpse_at without the error, for a range check before a
            loot."""
            eid = str(_eid(eid_t))
            loc = match.find_corpse(eid)
            if loc is None:
                return None
            if loc[3].name != _default_map_name():
                return [loc[0], loc[1], loc[3].name]
            return [loc[0], loc[1]]
        ns["corpse_cell"]  = _corpse_cell

        def _corpse_var_set(eid_t: Any, path: Any, value: Any) -> Any:
            """corpse_var_set(eid, path, value): write a var on the corpse of
            `eid` (#268), returning the value it replaced (None when new).
            A corpse is a snapshot: the store checks apply (whole-number
            vitals, text team, checked tags, no reserved or engine-derived
            var, a footprint still on the map), and no clamps, var hooks or
            death check run."""
            if not (isinstance(path, str) and path):
                raise FormulaError("corpse_var_set: path must be a non-empty "
                                   "string.")
            try:
                return match.corpse_var_set(str(_eid(eid_t)), path, value)
            except VTTError as ex:
                raise FormulaError(f"corpse_var_set: {ex}")

        def _corpse_var_del(eid_t: Any, path: Any) -> bool:
            """corpse_var_del(eid, path): delete a var from the corpse of
            `eid` (#268); False when it wasn't there. A vital var can't be
            deleted."""
            if not (isinstance(path, str) and path):
                raise FormulaError("corpse_var_del: path must be a non-empty "
                                   "string.")
            try:
                return match.corpse_var_del(str(_eid(eid_t)), path)
            except VTTError as ex:
                raise FormulaError(f"corpse_var_del: {ex}")

        def _corpse_move(eid_t: Any, x: Any, y: Any = None,
                         map: Any = None) -> Any:
            """corpse_move(eid, x, y, map=None) / corpse_move(eid, coord):
            drag the corpse of `eid` so its body's top-left cell is (x, y)
            (#329), on map= (or a coordinate's map) else the map it lies on.
            The whole body must be on the map and off void cells; units and
            other corpses don't stop it, and no tile or zone hook fires for
            it. Riders sitting on a wreck go along (mount_on_wreck).
            Returns the cell ([x, y, map] on a map other than the
            formula's)."""
            eid = str(_eid(eid_t))
            if y is None and (isinstance(x, (list, tuple)) or hasattr(x, "x")):
                c = x
                x, y = _coord_x(c), _coord_y(c)
                if map is None:
                    map = _coord_map(c)
            cx = _cell_arg(x, "corpse_move", "x")
            cy = _cell_arg(y, "corpse_move", "y")
            dest = _map_arg(map, "corpse_move") if map is not None else None
            try:
                mp = match.corpse_move(eid, cx, cy,
                                       dest.name if dest is not None else None)
            except VTTError as ex:
                raise FormulaError(f"corpse_move: {ex}")
            if mp.name != _default_map_name():
                return [cx, cy, mp.name]
            return [cx, cy]

        ns["corpse_var_set"] = _corpse_var_set
        ns["corpse_var_del"] = _corpse_var_del
        ns["corpse_move"]  = _corpse_move
        ns["all_corpses"]  = _all_corpses
        ns["corpse_has"]   = _corpse_has
        ns["corpse_var"]   = _corpse_var

        def _corpse_status_dict(eid: str):
            """The dead entity's stored status dict, or None if no such
            corpse (an empty dict if the corpse carried no statuses)."""
            loc = match.find_corpse(eid)
            if loc is None:
                return None
            corpse = loc[2]
            ent = corpse.get("entity") if isinstance(corpse, dict) else None
            sd = ent.get("status") if isinstance(ent, dict) else None
            return sd if isinstance(sd, dict) else {}

        def _corpse_status_has(eid_t: Any, name: Any) -> bool:
            """corpse_status_has(eid, name): True iff the corpse's frozen
            snapshot carried status `name`. False on a missing corpse (no
            raise) — the corpse analog of status_has."""
            if not isinstance(name, str):
                raise FormulaError("corpse_status_has(eid, name): name must be a string.")
            sd = _corpse_status_dict(str(_eid(eid_t)))
            return sd is not None and name in sd

        def _corpse_status_get(eid_t: Any, name: Any, path: Any,
                               default: Any = _corpse_no_default) -> Any:
            """corpse_status_get(eid, name, path[, default]): read a dotted
            field of a status the dead entity carried (the corpse analog of
            status_get). Raises on a missing corpse / status / path UNLESS a
            `default` is supplied (mirrors corpse_var)."""
            if not isinstance(name, str):
                raise FormulaError("corpse_status_get(eid, name, path): name must be a string.")
            if not isinstance(path, str) or not path:
                raise FormulaError("corpse_status_get(eid, name, path): path must be a non-empty string.")
            eid = str(_eid(eid_t))
            sd = _corpse_status_dict(eid)
            data = sd.get(name) if isinstance(sd, dict) else None
            if not isinstance(data, dict):
                if default is _corpse_no_default:
                    raise FormulaError(
                        f"corpse_status_get: corpse '{eid}' has no status '{name}'.")
                return default
            cur: Any = data
            for k in path.split("."):
                if not isinstance(cur, dict) or k not in cur:
                    if default is _corpse_no_default:
                        raise FormulaError(
                            f"corpse_status_get: '{eid}.{name}' has no value at '{path}'.")
                    return default
                cur = cur[k]
            return cur

        def _corpse_status_names(eid_t: Any) -> list:
            """corpse_status_names(eid): the status names the dead entity
            carried (loopable). Empty list on a missing corpse."""
            sd = _corpse_status_dict(str(_eid(eid_t)))
            return sorted(sd.keys()) if sd else []

        ns["corpse_status_has"]   = _corpse_status_has
        ns["corpse_status_get"]   = _corpse_status_get
        ns["corpse_status_names"] = _corpse_status_names

        def _schedule(delay: Any, body: Any, name: Any = None,
                      every: Any = None, times: Any = None,
                      args: Any = None, clock: Any = "rounds") -> str:
            """schedule(delay, body, name=None, every=None, times=None,
            args=None, clock='rounds'): queue a MATCH-level effect: with
            clock 'rounds' at on_round_start `delay` rounds from now
            (delay>=1; delay=1 fires next round; unavailable under ATB),
            with clock 'turns' as a turn begins `delay` turns from now (any
            unit's turn, ATB too; #491). `every=n` fires it again n rounds /
            turns after each firing until cancelled, `times=k` stops it
            after k firings (#458). The body runs with NO `self` bound
            (a ⚠️ says so when it names self): use `current` (the unit
            whose turn it is), explicit ids, or `args` (a dict captured now,
            read as `args.<key>`, e.g. args={'unit': self} then
            `entity[args.unit].hp -= 1`). Returns the schedule name
            (generated if name is falsy); cancel via cancel_schedule(name)."""
            clk = str(clock).lower() if isinstance(clock, str) else clock
            if clk == "rounds" and (match.rules.get("turn_mode") == "atb"):
                raise FormulaError(
                    "schedule() is unavailable under ATB — rounds are "
                    "disabled. Use clock='turns', or schedule_on(eid, "
                    "delay, ...) for a unit's turns.")
            nm = name if isinstance(name, str) and name else None
            try:
                got = match.add_scheduled(delay, body, nm, every=every,
                                          times=times, args=args,
                                          clock=str(clk))
            except VTTError as ex:
                raise FormulaError(str(ex))
            note = match.schedule_self_note(
                match.scheduled[-1].get("body", ""), f"schedule `{got}`")
            if note:
                match.surface_log([note])
            return got

        def _schedule_on(eid_t: Any, delay: Any, body: Any,
                         name: Any = None, every: Any = None,
                         times: Any = None, args: Any = None) -> str:
            """schedule_on(eid, delay, body, name=None, every=None,
            times=None, args=None): queue an entity-attached effect to run
            at eid's on_turn_start after `delay` of its turns (delay>=1;
            delay=1 fires its next turn). The body runs with `self`=eid.
            `every` / `times` / `args` as for schedule(). Auto-dropped if
            the entity dies/despawns before firing. Returns the schedule
            name."""
            eid = _eid(eid_t)
            nm = name if isinstance(name, str) and name else None
            try:
                return match.add_scheduled_on(eid, delay, body, nm,
                                              every=every, times=times,
                                              args=args)
            except VTTError as ex:
                raise FormulaError(str(ex))

        def _cancel_schedule(name: Any) -> int:
            """cancel_schedule(name): remove every pending schedule with
            this name. Returns the number removed (0 if none matched)."""
            if not isinstance(name, str):
                raise FormulaError("cancel_schedule(name): name must be a string.")
            return match.cancel_scheduled(name)

        def _schedules_of(eid_t: Any = None) -> List[str]:
            """schedules_of(eid=None): the names of the pending schedules on
            unit `eid` (schedule_on), or with no unit the match-level ones
            (schedule), in queue order. Loopable."""
            eid = None if eid_t in (None, "") else _eid(eid_t)
            return [str(x.get("name")) for x in match.scheduled
                    if x.get("eid") == eid]

        def _schedule_left(name: Any) -> Any:
            """schedule_left(name): how long until the schedule `name` fires:
            its unit's turns for a schedule_on, turns for a clock='turns'
            schedule, rounds for a round schedule (0 =
            this round's start has passed it by), or None when no schedule
            has that name (the earliest one, if several share it)."""
            if not isinstance(name, str):
                raise FormulaError("schedule_left(name): name must be text.")
            for x in match.scheduled:
                if x.get("name") == name:
                    if x.get("kind") == "round":
                        return max(0, int(x.get("fire_round", 0))
                                   - int(match.round_number))
                    if x.get("kind") == "clock":
                        return max(0, int(x.get("fire_turn", 0))
                                   - int(match.turns_elapsed))
                    return int(x.get("turns_left", 0))
            return None

        ns["schedule"]        = _schedule
        ns["schedule_on"]     = _schedule_on
        ns["cancel_schedule"] = _cancel_schedule
        ns["schedules_of"]    = _schedules_of
        ns["schedule_left"]   = _schedule_left

        def _log(message: Any) -> bool:
            """log(message): append a custom entry to the match's event
            log (the combat log). The message is stringified, the {fields}
            of a text written out here filled as in say(). Always
            recorded when event_log_enabled (the `custom` type is not
            gated by the event_log_events list). Returns True if it was
            recorded, False if logging is disabled. View with !log; the
            rendered text uses the event_log_format `custom` template
            (default '{message}')."""
            return match.log_event("custom", message=_stringify(message))

        ns["log"] = _log

        # ---- player-facing lines (#215) ----
        _SAY_UNSET = object()

        def _say_value(v: Any) -> Any:
            # A unit or corpse id prints its name as each view sees it; a
            # list of values prints each, joined with commas.
            if match.names_unit(v):
                return match.say_name(v)
            if isinstance(v, (list, tuple)) and any(
                    match.names_unit(x) for x in v):
                return ", ".join(str(_say_value(x)) for x in v)
            return v

        def _say_text(fname: str, text: Any, args: Tuple[Any, ...],
                      kwargs: Dict[str, Any]) -> str:
            if not isinstance(text, str) or match.names_unit(text):
                # Something other than a text (say(entity[self].hp)) or a
                # unit (say(self, 'hits', target)) is a value like the ones
                # after it.
                text, args = "", (text,) + tuple(args)
            t = _dicts_as_text(_text_arg(text, fname, "text"))
            kw = {k: _say_value(v) for k, v in kwargs.items()}
            if "self" not in kw and ctx.target:
                kw["self"] = _say_value(ctx.target)
            for k in _text_fields(t) - set(kw):
                # A name of the formula itself: a local, what its action or
                # hook binds, a !func's parameter (as say_format reads). One
                # that holds None prints as `foe=foe` would.
                scope = _formula_scope()
                if k in scope and not callable(scope[k]):
                    kw[k] = _say_value(scope[k])
                elif match.names_unit(k):
                    # A unit's id, as `!say {ogre} roars` reads it.
                    kw[k] = _say_value(k)
            pos = tuple(_say_value(a) for a in args)
            try:
                out = _fmt(t, *pos, _limit=size_limit, **kw)
                if pos and not any((m.group(1) or "")[:1].isdigit()
                                   for m in _FMT_FIELD.finditer(t)):
                    # No {0}-style field asks for them, so the values
                    # follow the text as print's do (user call: they were
                    # dropped without a word).
                    said = [out] * bool(out) + [
                        _text_of(v, size_limit, "fmt") for v in pos]
                    out = "".join(
                        # A table (columns()) stands on lines of its own.
                        ("" if not i else "\n" if t[:3] == "```"
                         or said[i - 1][-4:] == "\n```" else " ") + t
                        for i, t in enumerate(said))
                    if len(out) > size_limit:
                        raise FormulaError(
                            f"fmt(...): the text is longer than "
                            f"formula_size_limit ({size_limit}).")
            except FormulaError as ex:
                msg = str(ex).replace("fmt(...)", f"{fname}(...)")
                lacks = re.search(r"no (\w+)= argument for", msg)
                if lacks and not FORMULA_TEXT_HIDDEN.get():
                    k = lacks.group(1)
                    e = match.entities.get(ctx.target or "")
                    where = (f"entity[self].{k}" if e is not None
                             and k in e.vars and not match.var_hidden(e, k)
                             else f"match.{k}" if k in match.vars else "")
                    if where:
                        msg += (f" 💡 Write the var out: `{fname}('... "
                                f"{{{where}}}')`.")
                raise FormulaError(msg)
            return out

        def _fill_text(fname: str, text: Any, fields: Dict[str, Any]) -> Any:
            """The fields of a fail() / log() / choose() text filled as say()
            fills them; one no name of the formula answers to stays as it
            was typed. A name in a refusal reads as each channel's view sees
            the unit; a prompt is worded for the command's view, the event
            log and the outcome keep names as they are."""
            if not isinstance(text, str):
                return text
            scope = _formula_scope()
            if ctx.target:
                scope.setdefault("self", ctx.target)
            out, pos = [], 0
            for mo in _FMT_FIELD.finditer(text):
                out.append(text[pos:mo.start()])
                pos = mo.end()
                f = _FMT_NAME.match(mo.group(1) or "")
                k = f.group(1) if f else ""
                if mo.group(0) in ("{{", "}}"):
                    out.append(mo.group(0)[0])
                elif k in fields or (k in scope and not k.startswith("__")
                                     and not callable(scope[k])):
                    out.append(_fmt(mo.group(0), _limit=size_limit, **{
                        k: _say_value(fields[k] if k in fields
                                      else scope[k])}))
                elif k and match.names_unit(k):
                    out.append(_fmt(mo.group(0), _limit=size_limit,
                                    **{k: _say_value(k)}))
                else:
                    out.append(mo.group(0))
            done = "".join(out) + text[pos:]
            if fname == "fail":
                return done
            if fname in _CHOICE_FUNCS:
                done = match.names_for_view(done, match.command_pov())
            return say_plain_text(done)

        ns["__fill_text"] = _fill_text
        for k in ("log", "declare_winner"):
            ns[k] = _with_fields(k, ns[k], _fill_text)

        def _say(text: Any, *args: Any, private: Any = False,
                 about: Any = _SAY_UNSET, **kwargs: Any) -> None:
            """say(text, ..., about=<unit>, private=False, name=value, ...):
            add a line to the reply of the command that set the formula off
            (actions, passives, ticks, tile and zone hooks, watchers,
            schedules). {name} / {0} fields are filled as fmt() fills them;
            in a text without a {0}-style field the values after it follow
            it, spaces between (say('hp is', entity[self].hp)), and a value
            may stand in the text's place (say(self, 'hits', target)); a value
            that is a unit's id prints its name as each channel's view
            sees it (a disguise's name to a view it fools), a list of ids
            each name. {self} is the formula's unit, and a field without an
            argument reads the formula's own name: a local, or what its
            action or hook binds ({target}, {killer}), else a unit's id
            ({ogre}). A field may hold a
            formula: say('{self} has {entity[self].hp} hp'), {match.gold},
            {n * 2}. The line is about
            `self` (a channel whose view can't see that unit drops it, as it
            drops death lines); about=<unit> names another, about=None shows
            it to every view. private=True shows it to hosts only: in this
            reply when a host reads a channel without a team view, else at
            the next such command. A public line is also recorded in the
            event log (type `say`). Returns None."""
            if "to" in kwargs:
                raise FormulaError("say(...): to= is reserved; a line for "
                                   "one team is say_to(team, text).")
            line = _say_text("say", text, args, kwargs)
            if about is _SAY_UNSET:
                who: Any = ctx.target if ctx.target and (
                    ctx.target in match.entities) else ""
            elif about is None:
                who = None
            else:
                who = _eid(about)
            try:
                match.say(line, about=who, private=bool(private))
            except VTTError as ex:
                raise FormulaError(f"say(...): {ex}")
            return None

        def _say_to(team: Any, text: Any, *args: Any, **kwargs: Any) -> None:
            """say_to(team, text, ..., name=value, ...): a say() line shown
            only in a channel whose view is team `team`, and to a host in a
            channel without a team view. Fields as in say(); kept out of
            the event log. Returns None."""
            if team is None or isinstance(team, (dict, list, tuple)):
                raise FormulaError("say_to(team, text): team is a team name.")
            line = _say_text("say_to", text, args, kwargs)
            match.say(line, team=team_text(team))
            return None

        def _print(text: Any, *args: Any, **kwargs: Any) -> None:
            """print(text, ..., about=<unit>, private=False, name=value,
            ...): the same function as say() (see `!help function say`)."""
            return _say(text, *args, **kwargs)

        ns["say"] = _say
        ns["print"] = _print
        ns["say_to"] = _say_to

        # ---- zone primitives ----
        # A zone is a named region (a set of cells) with free-form data
        # and hooks. These mirror the tile_* accessors plus membership
        # queries and footprint mutation. Coords are validated by the
        # Match methods; errors surface as FormulaError.
        def _zone_name(v: Any, fname: str) -> str:
            if not isinstance(v, str) or not v:
                raise FormulaError(f"{fname}: zone name must be a non-empty string.")
            return v

        warned_zones: set = set()

        def _known_zone(name: str, fname: str) -> bool:
            """Whether zone `name` exists. A read that answers empty for a
            missing zone (zone_size 0, cell_in_zone False, ...) says so
            in chat once per formula: a misspelled name in a watcher or a
            passive gave no sign at all (zone_exists is the silent test)."""
            if match.has_zone(name):
                return True
            # Not in a team-view channel: players read it, the zone name
            # comes from the GM's setup and they can't fix it (V10, as the
            # tag-vocabulary warning).
            if (fname, name) not in warned_zones \
                    and match.command_pov() is None:
                warned_zones.add((fname, name))
                line = (f"⚠️ {fname}: no zone named `{name}` (answered as "
                        f"an empty zone).")
                # Once per command: a condition read per cell of a render
                # runs one formula per cell.
                from logic import FORMULA_LOG_SINK
                buf = match._runtime_buffer
                said = (buf.out if buf is not None
                        else FORMULA_LOG_SINK.get() or [])
                if line not in said:
                    match.surface_log([line])
            return False

        def _zone_xy(x: Any, y: Any, fname: str) -> Tuple[int, int]:
            if (not isinstance(x, int) or isinstance(x, bool)
                    or not isinstance(y, int) or isinstance(y, bool)):
                raise FormulaError(f"{fname}: x and y must be integers.")
            return x, y

        def _zone_exists(name: Any) -> bool:
            """zone_exists(name): True iff a zone with this name exists."""
            return match.has_zone(_zone_name(name, "zone_exists"))

        def _zone_filter(names: Any, tag: Any, definition: Any,
                         fname: str, owner: Any = None) -> list:
            """`names` kept when they carry `tag`, are of zone definition
            `definition` and owned by `owner` (None = any), the tag= /
            definition= / owner= filters (#646)."""
            if definition is not None and (not isinstance(definition, str)
                                           or not definition):
                raise FormulaError(f"{fname}(...): definition= takes a "
                                   f"name, got {definition!r}.")
            if tag is not None:
                tag = _tag_filter_arg(tag, fname)
            if owner is not None:
                owner = _eid(owner)
            return match.zones_matching(names, tag, definition, owner)

        def _zones_at(x: Any, y: Any, tag: Any = None,
                      definition: Any = None, owner: Any = None) -> list:
            """zones_at(x, y, tag=None, definition=None, owner=None): list
            of zone names covering cell (x,y) (sorted; loopable); tag=
            keeps the zones carrying that tag, definition= those of that
            zone definition, owner= those the unit owns (#358)."""
            xi, yi = _zone_xy(x, y, "zones_at")
            return _zone_filter(_by_name(_cur_map().zones_at(xi, yi)), tag,
                                definition, "zones_at", owner)

        def _cell_in_zone(x: Any, y: Any, name: Any) -> bool:
            """cell_in_zone(x, y, name): True iff (x,y) is in the zone."""
            xi, yi = _zone_xy(x, y, "cell_in_zone")
            zn = _zone_name(name, "cell_in_zone")
            return _known_zone(zn, "cell_in_zone") and \
                match.cell_in_zone(xi, yi, zn)

        def _in_zone(eid_t: Any, name: Any) -> bool:
            """in_zone(eid, name): True iff any cell of the unit's body is
            in the zone (a glued part's body is the one it sits on)."""
            eid = _eid(eid_t)
            zn = _zone_name(name, "in_zone")
            return _known_zone(zn, "in_zone") and \
                zn in match.entity_zones(eid)

        def _entity_zones(eid_t: Any, tag: Any = None,
                          definition: Any = None, owner: Any = None) -> list:
            """entity_zones(eid, tag=None, definition=None, owner=None):
            zone names the entity currently stands in (sorted; loopable);
            tag= / definition= / owner= filter as in zones_at."""
            return _zone_filter(_by_name(match.entity_zones(_eid(eid_t))), tag,
                                definition, "entity_zones", owner)

        def _entities_in_zone(name: Any) -> list:
            """entities_in_zone(name): alive entity ids standing in the
            zone (insertion order; loopable)."""
            zn = _zone_name(name, "entities_in_zone")
            return match.entities_in_zone(zn) \
                if _known_zone(zn, "entities_in_zone") else []

        def _zone_cells(name: Any) -> list:
            """zone_cells(name): the zone's cells as [x,y] pairs (sorted;
            loop with `for (cx,cy) in zone_cells(name)`)."""
            return match.zone_cell_list(_zone_name(name, "zone_cells"))

        def _zone_names(tag: Any = None, definition: Any = None,
                        owner: Any = None, map: Any = None) -> list:
            """zone_names(tag=None, definition=None, owner=None, map=None):
            every zone name (sorted; loopable), or the zones of the map
            map= names; tag= / definition= / owner= filter as in
            zones_at."""
            names = (match.zone_names() if map is None
                     else _by_name(_map_arg(map, "zone_names").zones))
            return _zone_filter(names, tag, definition, "zone_names", owner)

        def _zone_tags(name: Any) -> list:
            """zone_tags(zone): the zone's tags, its zone definition's then
            its own (loopable; [] for a missing zone)."""
            return match.zone_tags(_zone_name(name, "zone_tags"))

        def _zone_has_tag(name: Any, tag: Any) -> bool:
            """zone_has_tag(zone, filter): True iff the zone's tags (its own
            and its zone definition's) match the tag filter (a tag, a list =
            any of them, or an expression); False for a missing zone."""
            f = _tag_filter_arg(tag, "zone_has_tag")
            return match.zone_has_tag(_zone_name(name, "zone_has_tag"), f)

        def _zones_with_tag(tag: Any, map: Any = None,
                            owner: Any = None) -> list:
            """zones_with_tag(filter, map=None, owner=None): the zones whose
            tags match the tag filter (sorted; loopable), on every map, or
            on the map `map=` names; owner= keeps the zones the unit owns."""
            tag = _tag_filter_arg(tag, "zones_with_tag")
            names = (match.zone_names() if map is None
                     else _by_name(_map_arg(map, "zones_with_tag").zones))
            return match.zones_matching(
                names, tag, None,
                _eid(owner) if owner is not None else None)

        def _zone_def_of(name: Any) -> Any:
            """zone_def_of(zone): the name of the zone definition the zone
            is of (`!zone new ... def=`, zone_spawn), or None."""
            return match.zone_def_name(_zone_name(name, "zone_def_of"))

        def _zone_owner(name: Any) -> Any:
            """zone_owner(zone): the unit the zone names as its owner
            (#358), None when none (or the owner left for good)."""
            try:
                return match.zone_owner(_zone_name(name, "zone_owner"))
            except VTTError as ex:
                raise FormulaError(f"zone_owner: {ex}")

        def _zone_set_owner(name: Any, eid: Any = None) -> bool:
            """zone_set_owner(zone, eid=None): make unit `eid` the zone's
            owner (#358; None: no owner). The packets its hooks deal
            default their dealer to the owner; zone_owner_lost decides
            what the zone does when the owner dies or leaves. True."""
            owner = None if eid is None else _resolve_entity(
                eid, "zone_set_owner")[0]
            try:
                match.set_zone_owner(_zone_name(name, "zone_set_owner"),
                                     owner)
            except VTTError as ex:
                raise FormulaError(f"zone_set_owner: {ex}")
            return True

        def _zone_grants(name: Any) -> dict:
            """zone_grants(zone): the statuses the zone grants (#136), status
            -> {level, data, linger}: its definition's, each replaced by its
            own grant of that status. {} for a zone that grants nothing."""
            z = match.find_zone(_zone_name(name, "zone_grants"))
            return copy.deepcopy(match.zone_grants_of(z)) if z else {}

        def _zone_grant(name: Any, status: Any, level: Any = None,
                        linger: Any = None, data: Any = None) -> bool:
            """zone_grant(zone, status, level=None, linger=None, data=None):
            make the zone grant `status` to the units inside it (#136; `!zone
            grant`): replaces its own grant of that status. Returns True."""
            from logic import check_zone_grant
            z = match.find_zone(_zone_name(name, "zone_grant"))
            if z is None:
                raise FormulaError(f"zone_grant: no zone `{name}`.")
            entry = {k: v for k, v in (("level", level), ("linger", linger),
                                       ("data", data)) if v is not None}
            try:
                stored = check_zone_grant(status, entry)
            except VTTError as ex:
                raise FormulaError(f"zone_grant: {ex}")
            z.setdefault("grants", {})[status] = stored
            match.zone_map(name).zone_touch(name)
            return True

        def _zone_ungrant(name: Any, status: Any) -> bool:
            """zone_ungrant(zone, status): stop the zone's own grant of
            `status` (#136). Returns True iff it had one."""
            z = match.find_zone(_zone_name(name, "zone_ungrant"))
            grants = (z or {}).get("grants")
            if not isinstance(grants, dict) or status not in grants:
                return False
            del grants[status]
            if not grants:
                z.pop("grants", None)
            match.zone_map(name).zone_touch(name)
            return True

        def _zone_spawn(definition: Any, cells: Any = None, map: Any = None,
                        name: Any = None, owner: Any = None) -> str:
            """zone_spawn(definition, cells=[], map=None, name=None,
            owner=None): make a zone of zone definition `definition` (its
            data copied in, its hooks / look / tags read live) covering
            `cells` (a list of [x, y]), on the map `map=` names, else the
            formula's map; `owner=` a unit (#358). Returns the zone's name:
            `name`, or one made from the definition's (`poison_cloud`,
            `poison_cloud2`, ...). A cell off the map refuses the call."""
            own = None if owner is None else _resolve_entity(
                owner, "zone_spawn")[0]
            if not isinstance(definition, str) or not definition:
                raise FormulaError("zone_spawn(definition, cells): definition "
                                   "must be a zone definition's name.")
            if name is not None and (not isinstance(name, str) or not name):
                raise FormulaError("zone_spawn(...): name= must be a "
                                   "non-empty string.")
            cells = [] if cells is None else cells
            if not isinstance(cells, list):
                raise FormulaError("zone_spawn(definition, cells): cells must "
                                   "be a list of [x, y] cells.")
            mp = _map_arg(map, "zone_spawn") if map is not None else _cur_map()
            pts = []
            for c in cells:
                if not (isinstance(c, list) and len(c) in (2, 3)
                        and all(isinstance(v, int) and not isinstance(v, bool)
                                for v in c[:2])):
                    raise FormulaError(f"zone_spawn: {c!r} isn't an [x, y] "
                                       f"cell.")
                if len(c) == 3 and c[2] != mp.name:
                    raise FormulaError(f"zone_spawn: cell {c!r} is on another "
                                       f"map than `{mp.name}`.")
                if not mp.in_bounds(c[0], c[1]):
                    raise FormulaError(f"zone_spawn: ({c[0]},{c[1]}) is off "
                                       f"the {mp.size_text()} map.")
                pts.append((c[0], c[1]))
            try:
                zn = match.create_zone_from_def(name, definition, mp)
            except VTTError as ex:
                raise FormulaError(f"zone_spawn: {ex}")
            for (cx, cy) in pts:
                mp.zone_add_cell(zn, cx, cy, create=False)
            if own is not None:
                match.set_zone_owner(zn, own)
            match.zone_made(zn)
            return zn

        def _tile_tags(x: Any, y: Any) -> list:
            """tile_tags(x, y): the tile's tags, its template's then its own
            `tags` data (loopable)."""
            xi, yi = _zone_xy(x, y, "tile_tags")
            return match.tile_tags(xi, yi, _cur_map())

        def _tile_has_tag(x: Any, y: Any, tag: Any) -> bool:
            """tile_has_tag(x, y, filter): True iff the tile's tags (its
            template's and its own `tags` data) match the tag filter."""
            xi, yi = _zone_xy(x, y, "tile_has_tag")
            f = _tag_filter_arg(tag, "tile_has_tag")
            return tag_filter_matches(match.tile_tags(xi, yi, _cur_map()), f)

        def _tiles_with_tag(tag: Any) -> list:
            """tiles_with_tag(filter): the cells whose tile's tags match the
            tag filter, as [x, y] (sorted by row; loopable). The bare cells
            of a map's default ground (`!map ground`) carry its template's
            tags."""
            f = _tag_filter_arg(tag, "tiles_with_tag")
            mp = _cur_map()
            ground = match.ground_template(mp)
            if ground is not None and tag_filter_matches(
                    list(ground.tags or []), f):
                # Every bare cell matches: tile_has_tag says so for each.
                _cell_budget(mp.grid_width * mp.grid_height,
                             "tiles_with_tag", cell_limit)
                return sorted(
                    [[x, y] for x, y in match.ground_cells(mp)]
                    + [[x, y] for x, y in mp.tiles if mp.in_bounds(x, y)
                       and tag_filter_matches(match.tile_tags(x, y, mp), f)],
                    key=lambda c: (c[1], c[0]))
            # It reads every tile with data: charged like an area walk.
            _cell_budget(len(mp.tiles), "tiles_with_tag", cell_limit)
            return [[x, y] for (x, y) in sorted(mp.tiles,
                                                key=lambda c: (c[1], c[0]))
                    if tag_filter_matches(match.tile_tags(x, y, mp), f)]

        def _zone_size(name: Any) -> int:
            """zone_size(name): number of cells in the zone (0, with a
            warning, if it doesn't exist)."""
            zn = _zone_name(name, "zone_size")
            z = match.find_zone(zn) if _known_zone(zn, "zone_size") else None
            return len(z["cells"]) if z is not None else 0

        def _zone_get(name: Any, path: Any, default: Any = _GET_MISSING) -> Any:
            """zone_get(name, path[, default]): read the zone's data at a
            dotted path. Raises on a missing zone; a missing path raises
            unless `default` is given (#652), which a path the reader may
            not read answers too."""
            if not isinstance(path, str) or not path:
                raise FormulaError("zone_get(name, path): path must be a non-empty string.")
            zn = _zone_name(name, "zone_get")
            if default is not _GET_MISSING:
                if match.find_zone(zn) is None:
                    raise FormulaError(f"zone_get: zone '{zn}' not found.")
                if _zone_hidden(zn, path) or not match.zone_has_path(zn, path):
                    return copy.deepcopy(default)
            if _zone_hidden(zn, path):
                raise FormulaError(f"zone '{zn}' has no value at '{path}'.")
            try:
                return match.zone_get_path(zn, path)
            except VTTError as ex:
                raise FormulaError(str(ex))

        def _zone_has(name: Any, path: Any) -> bool:
            """zone_has(name, path): True iff the dotted data path
            resolves on the zone (False, with a warning, on a missing
            zone)."""
            if not isinstance(path, str) or not path:
                raise FormulaError("zone_has(name, path): path must be a non-empty string.")
            zn = _zone_name(name, "zone_has")
            return _known_zone(zn, "zone_has") and \
                match.zone_has_path(zn, path) and not _zone_hidden(zn, path)

        def _zone_keys(name: Any, path: Any = "") -> list:
            """zone_keys(name, path=""): keys at a dotted data path (""
            = top-level). Non-dict at the path errors."""
            zn = _zone_name(name, "zone_keys")
            if not isinstance(path, str):
                raise FormulaError("zone_keys(name, path): path must be a string.")
            z = match.find_zone(zn)
            if z is None:
                raise FormulaError(f"zone_keys: zone '{zn}' not found.")
            if path and _zone_hidden(zn, path):
                raise FormulaError(f"zone '{zn}' has no value at '{path}'.")
            cur: Any = match.reader_data("zone", z["data"], _view_reader(),
                                         match.zone_data_team(zn))
            if path:
                for key in path.split("."):
                    if not isinstance(cur, dict) or key not in cur:
                        raise FormulaError(
                            f"zone '{zn}' has no value at '{path}'.")
                    cur = cur[key]
            if not isinstance(cur, dict):
                raise FormulaError(
                    f"zone_keys('{zn}', '{path}'): not a dict "
                    f"({type(cur).__name__})."
                )
            return list(cur.keys())

        def _zone_set(name: Any, path: Any, value: Any) -> Any:
            """zone_set(name, path, value): write the zone's data at a
            dotted path (creates the zone + intermediates). Returns the
            written value."""
            if not isinstance(path, str) or not path:
                raise FormulaError("zone_set(name, path, value): path must be a non-empty string.")
            zn = _zone_name(name, "zone_set")
            try:
                match.zone_set_path(zn, path, value)
            except VTTError as ex:
                raise FormulaError(str(ex))
            match.surface_cell_data("zone", f"zone `{zn}`", path, value)
            # The value stored, after a clamp (#364).
            return match.zone_get_path(zn, path)

        def _zone_del(name: Any, path: Any) -> bool:
            """zone_del(name, path): remove a dotted data key. Returns
            True iff it existed, False if absent (no error)."""
            if not isinstance(path, str) or not path:
                raise FormulaError("zone_del(name, path): path must be a non-empty string.")
            zn = _zone_name(name, "zone_del")
            if not match.zone_has_path(zn, path):
                return False
            try:
                match.zone_del_path(zn, path)
            except VTTError as ex:
                raise FormulaError(str(ex))
            return True

        def _new_zone_map(zn: str, fname: str) -> Any:
            """The map a call that may make zone `zn` works on: the zone's
            own, else the formula's (map= or the hook's). A map= naming
            another map than an existing zone's is refused."""
            own = match.zone_map(zn)
            if own is None:
                return _cur_map()
            if _map_stack and _map_stack[-1] is not own:
                raise FormulaError(f"{fname}: zone `{zn}` lies on "
                                   f"`{own.name}`, not on "
                                   f"`{_map_stack[-1].name}`.")
            return own

        def _create_zone(name: Any) -> bool:
            """create_zone(name, map=None): make an empty zone on the map
            `map=` names, else the formula's map. Returns True if created,
            False if it already existed."""
            zn = _zone_name(name, "create_zone")
            mp = _new_zone_map(zn, "create_zone")
            if match.has_zone(zn):
                return False
            match.create_zone(zn, mp)
            return True

        def _aura_zone(zn: str, verb: str) -> str:
            """L87: a status aura's zone follows its status; refuse."""
            why = match.status_aura_refusal(zn, verb)
            if why:
                raise FormulaError(why)
            return zn

        def _plain_zone(zn: str) -> str:
            """A zone whose cells may be edited: an aura's follow its
            anchor, so the commands' twins refuse it as they do."""
            why = match.aura_cells_refusal(zn)
            if why:
                raise FormulaError(why)
            return zn

        def _delete_zone(name: Any) -> bool:
            """delete_zone(name): remove a zone entirely. Returns True iff
            it existed."""
            zn = _zone_name(name, "delete_zone")
            if not match.has_zone(zn):
                return False
            _aura_why = match.status_aura_refusal(zn, "removed")
            if _aura_why:
                raise FormulaError(_aura_why)
            match.delete_zone(zn)
            return True

        def _zone_add_cell(name: Any, x: Any, y: Any) -> bool:
            """zone_add_cell(name, x, y, map=None): add a cell (creating the
            zone if needed, on the map `map=` names, else the formula's).
            Returns True iff newly added. Off-grid raises."""
            xi, yi = _zone_xy(x, y, "zone_add_cell")
            try:
                zn = _plain_zone(_zone_name(name, "zone_add_cell"))
                return match.zone_add_cell(
                    zn, xi, yi, mp=_new_zone_map(zn, "zone_add_cell"))
            except VTTError as ex:
                raise FormulaError(str(ex))

        def _zone_remove_cell(name: Any, x: Any, y: Any) -> bool:
            """zone_remove_cell(name, x, y): drop a cell. Returns True iff
            it was present."""
            xi, yi = _zone_xy(x, y, "zone_remove_cell")
            try:
                return match.zone_remove_cell(_plain_zone(_zone_name(name, "zone_remove_cell")), xi, yi)
            except VTTError as ex:
                raise FormulaError(str(ex))

        def _zone_fill(name: Any, x1: Any, y1: Any, x2: Any, y2: Any) -> int:
            """zone_fill(name, x1, y1, x2, y2, map=None): add every in-bounds
            cell of the rectangle (creating the zone if needed, on the map
            `map=` names, else the formula's). Returns the count newly
            added."""
            ax, ay = _zone_xy(x1, y1, "zone_fill")
            bx, by = _zone_xy(x2, y2, "zone_fill")
            try:
                zn = _plain_zone(_zone_name(name, "zone_fill"))
                return match.zone_fill_rect(
                    zn, ax, ay, bx, by, mp=_new_zone_map(zn, "zone_fill"))
            except VTTError as ex:
                raise FormulaError(str(ex))

        def _zone_shift(name: Any, dx: Any, dy: Any) -> int:
            """zone_shift(name, dx, dy): translate the whole zone by
            (dx,dy); cells pushed off-grid are dropped. Returns the cell
            count retained. The 'gas cloud drifts' primitive."""
            ddx, ddy = _zone_xy(dx, dy, "zone_shift")
            try:
                return match.zone_shift(_plain_zone(_zone_name(name, "zone_shift")), ddx, ddy)
            except VTTError as ex:
                raise FormulaError(str(ex))

        def _zone_place(definition: Any, x: Any, y: Any, name: Any = None,
                        map: Any = None, owner: Any = None,
                        facing: Any = None) -> str:
            """zone_place(definition, x, y, name=None, map=None,
            owner=None, facing=None): place a zone of zone definition
            `definition` on (x, y) (`!zone place`): an object standing on
            the ground; `owner=` a unit (#358). One cell, or the
            definition's `shape` (#559) turned by `facing` (else the
            definition's facing). Returns its name: `name`, or one made
            from the definition's (`buzzsaw`, `buzzsaw2`, ...)."""
            own = None if owner is None else _resolve_entity(
                owner, "zone_place")[0]
            if not isinstance(definition, str) or not definition:
                raise FormulaError("zone_place(definition, x, y): definition "
                                   "must be a zone definition's name.")
            if name is not None and (not isinstance(name, str) or not name):
                raise FormulaError("zone_place(...): name= must be a "
                                   "non-empty string.")
            px = _cell_arg(x, "zone_place", "x")
            py = _cell_arg(y, "zone_place", "y")
            mp = _cur_map()
            if not mp.in_bounds(px, py):
                raise FormulaError(f"zone_place: ({px},{py}) "
                                   f"{mp.off_text(px, py)}.")
            if facing is not None and not isinstance(facing, str):
                raise FormulaError("zone_place(...): facing= is a "
                                   "direction's name.")
            try:
                zn = match.place_zone_def(definition, px, py, mp, name,
                                          facing)
            except VTTError as ex:
                raise FormulaError(f"zone_place: {ex}")
            if own is not None:
                match.set_zone_owner(zn, own)
            match.zone_made(zn)
            return zn

        def _zone_move(name: Any, dx: Any, dy: Any, hooks: Any = True) -> bool:
            """zone_move(name, dx, dy, hooks=True): move zone `name` by
            (dx, dy) in one jump. Nothing moves (False) when a cell it would
            newly cover is off the map, a void, or blocked (its `move_block`
            data, else its definition's, else zone_move_block_condition).
            Units it moves onto or off fire its movement hooks as if they
            had moved (`zone_moved` True; on_stop on the units it lands on);
            then its on_moved hook. hooks=False fires none. An aura moves
            with its anchor and is refused."""
            ddx, ddy = _zone_xy(dx, dy, "zone_move")
            try:
                moved, log = match.zone_move(_zone_name(name, "zone_move"),
                                             ddx, ddy, hooks=bool(hooks))
            except VTTError as ex:
                raise FormulaError(f"zone_move: {ex}")
            match.surface_log(log)
            return moved

        def _zone_step(name: Any, direction: Any, n: Any = 1,
                       hooks: Any = True, face: Any = False) -> int:
            """zone_step(name, direction, n=1, hooks=True, face=False): walk
            zone `name` up to n cells toward `direction`, one cell at a
            time, stopping before a step zone_move refuses. Returns the
            steps taken (0 = blocked at once: a bouncing trap turns
            around). Each step fires the hooks zone_move does; on_stop
            fires once, after the last. face=True turns the zone to its
            steps' direction."""
            if isinstance(n, bool) or not isinstance(n, int):
                raise FormulaError("zone_step(name, direction, n): n must be "
                                   "a whole number.")
            try:
                steps, log = match.zone_step(
                    _zone_name(name, "zone_step"), direction, n,
                    hooks=bool(hooks), face=bool(face))
            except VTTError as ex:
                raise FormulaError(f"zone_step: {ex}")
            match.surface_log(log)
            return steps

        def _zone_resize_fn(fname: str, grow: bool, name: Any, n: Any,
                            metric: Any, blocked: Any, hooks: Any) -> int:
            if isinstance(n, bool) or not isinstance(n, int):
                raise FormulaError(f"{fname}(name, n): n must be a whole "
                                   f"number.")
            if metric is not None and not isinstance(metric, str):
                raise FormulaError(f"{fname}(...): metric= is a metric's "
                                   f"name.")
            try:
                changed, log = match.zone_resize(
                    _zone_name(name, fname), n, metric, grow=grow,
                    blocked=bool(blocked), hooks=bool(hooks))
            except VTTError as ex:
                raise FormulaError(f"{fname}: {ex}")
            match.surface_log(log)
            return changed

        def _zone_grow(name: Any, n: Any = 1, metric: Any = None,
                       blocked: Any = False, hooks: Any = True) -> int:
            """zone_grow(name, n=1, metric=None, blocked=False,
            hooks=True): add to zone `name` every cell within n of it (the
            metric, else default_distance_metric); off-map and void cells
            stay out. blocked=True grows ring by ring and skips the cells
            its move check refuses (move_block, else
            zone_move_block_condition): gas spreading around a wall. The
            units it newly covers get on_enter / on_cell_enter / on_stop /
            on_cell_stop (`zone_resized` 'grow'). Returns the cells added.
            An aura is refused."""
            return _zone_resize_fn("zone_grow", True, name, n, metric,
                                   blocked, hooks)

        def _zone_shrink(name: Any, n: Any = 1, metric: Any = None,
                         hooks: Any = True) -> int:
            """zone_shrink(name, n=1, metric=None, hooks=True): take from
            zone `name` every cell within n of its outside (off-map and
            void cells count as outside). The units it leaves get
            on_cell_exit / on_exit (`zone_resized` 'shrink'). Returns the
            cells removed. An aura is refused."""
            return _zone_resize_fn("zone_shrink", False, name, n, metric,
                                   False, hooks)

        def _zone_can_move(name: Any, dx: Any, dy: Any) -> bool:
            """zone_can_move(name, dx, dy): whether zone_move(name, dx, dy)
            would move the zone (every cell it would newly cover on the
            map, no void, not blocked); moves nothing."""
            ddx, ddy = _zone_xy(dx, dy, "zone_can_move")
            zn = _zone_name(name, "zone_can_move")
            move_dir = next((d for d, v in DIRECTION_VECTORS.items()
                             if v == (ddx, ddy)), None)
            try:
                return match.zone_move_problem(zn, ddx, ddy, move_dir) is None
            except VTTError as ex:
                raise FormulaError(f"zone_can_move: {ex}")

        def _zone_anchor(name: Any, eid: Any, radius: Any = 0,
                         metric: Any = "square_radius", los: Any = None,
                         shape: Any = None, arc: Any = None,
                         toward: Any = None) -> int:
            """zone_anchor(name, eid, radius=0, metric="square_radius",
            los=None, shape=None, arc=None, toward=None):
            bind a zone to an entity as an AURA and stamp its cells now (a
            footprint-aware disc of `radius` around `eid`). The cells
            re-stamp whenever the anchor moves. radius 0 = exactly the
            anchor's footprint. Returns the cell count. The 'burning aura'
            / 'commander's banner' primitive.

            shape   'cone' (#446): a cone from the unit's body toward
                    `toward` ('front' default, 'back', 'left', 'right' of
                    its facing), `arc` degrees wide (default 90), reaching
                    `radius` with a round end; it turns as the unit turns.
            los     (#479) keep only the cells a line of that kind reaches
                    from the unit's body: true / 'sight', 'move',
                    'tag:<filter>', 'when:<expression>' or a line_kinds
                    name; redrawn when the unit moves or turns and after
                    each command that changed the match."""
            if isinstance(radius, bool) or not isinstance(radius, (int, float)):
                raise FormulaError("zone_anchor(...): radius must be a number.")
            try:
                return match.anchor_zone(
                    _aura_zone(_zone_name(name, "zone_anchor"), "re-anchored"), _eid(eid),
                    int(radius), str(metric), los=los, shape=shape, arc=arc,
                    toward=toward)
            except (VTTError, NotFound) as ex:
                raise FormulaError(str(ex))

        def _zone_unanchor(name: Any) -> bool:
            """zone_unanchor(name): detach an aura's anchor, leaving its
            current cells as a static zone. Returns True iff it was
            anchored."""
            try:
                return match.unanchor_zone(_aura_zone(_zone_name(name, "zone_unanchor"), "unanchored"))
            except (VTTError, NotFound) as ex:
                raise FormulaError(str(ex))

        def _zone_anchor_of(name: Any) -> str:
            """zone_anchor_of(name): the entity id a zone is anchored to,
            or '' if it isn't an aura (or doesn't exist)."""
            z = match.find_zone(_zone_name(name, "zone_anchor_of"))
            anc = z.get("anchor") if isinstance(z, dict) else None
            return str(anc) if anc else ""

        ns["zone_anchor"]       = _zone_anchor
        ns["zone_unanchor"]     = _zone_unanchor
        ns["zone_anchor_of"]    = _zone_anchor_of

        # ---- mounts / vehicles ----
        def _mount(rider: Any, vehicle: Any, slot: Any) -> bool:
            """mount(rider, vehicle, slot): board `rider` into the vehicle's
            slot (validated — capacity, condition, no cycle). Raises on
            failure. Returns whether it sits there afterwards: True, unless
            a mount hook unseated it, moved it or killed it."""
            rid, vid = _eid(rider), _eid(vehicle)
            try:
                match.surface_log(match.mount_entity(rid, vid, str(slot)))
            except (VTTError, NotFound) as ex:
                raise FormulaError(str(ex))
            return match.sits_in(rid, vid, str(slot))

        def _dismount(rider: Any, x: Any = None, y: Any = None) -> bool:
            """dismount(rider [,x,y]): disembark a rider to (x,y) or the
            nearest free cell, off its vehicle or off the wreck it was kept
            on (mount_on_wreck). Raises if not mounted / no room. True."""
            try:
                xi = _cell_arg(x, "dismount", "x") if x is not None else None
                yi = _cell_arg(y, "dismount", "y") if y is not None else None
                match.surface_log(match.dismount_entity(_eid(rider), xi, yi))
            except (VTTError, NotFound) as ex:
                raise FormulaError(str(ex))
            return True

        def _switch_slot(rider: Any, slot: Any) -> bool:
            """switch_slot(rider, slot): move a mounted rider to another slot
            of the same vehicle (validated). Raises on failure. Returns
            whether it sits there afterwards, as mount() does."""
            rid = _eid(rider)
            e = match.entities.get(rid)
            vid = e.mounted_on if e is not None else None
            try:
                match.surface_log(match.switch_slot(rid, str(slot)))
            except (VTTError, NotFound) as ex:
                raise FormulaError(str(ex))
            return match.sits_in(rid, str(vid), str(slot))

        def _is_mounted(eid: Any) -> bool:
            """is_mounted(eid): True iff the entity is riding a vehicle, or
            sits on the wreck of one (mount_on_wreck seated)."""
            e = match.entities.get(_eid(eid))
            return bool(e is not None and e.is_aboard)

        def _mount_of(eid: Any) -> str:
            """mount_of(eid): the vehicle id the entity is riding, or ''. For
            one sitting on a wreck, the id of the dead vehicle (a corpse:
            has_corpse() tells)."""
            e = match.entities.get(_eid(eid))
            return e.mounted_on if (e is not None and e.is_aboard) else ""

        def _slot_of(eid: Any) -> str:
            """slot_of(eid): the slot name the entity occupies, or ''."""
            e = match.entities.get(_eid(eid))
            return (e.mount_slot or "") if (e is not None and e.is_aboard) else ""

        def _is_vehicle(eid: Any) -> bool:
            """is_vehicle(eid): True iff the entity defines any slots."""
            return match.is_vehicle(_eid(eid))

        def _riders(vehicle: Any) -> list:
            """riders(vehicle): ids of every entity riding the vehicle
            (any slot), in entity order; for a dead vehicle's id, those kept
            on its wreck. Loopable."""
            return [e.id for e in match.vehicle_riders(_eid(vehicle))]

        def _slot_riders(vehicle: Any, slot: Any) -> list:
            """slot_riders(vehicle, slot): ids of the riders in one slot.
            Loopable."""
            return [e.id for e in match.slot_occupants(_eid(vehicle), str(slot))]

        def _known_vehicle(vehicle: Any, slot: Any, fn: str) -> str:
            """The vehicle's id; a missing unit or a slot it doesn't have is
            refused (a mistyped slot read as a free seat of capacity 1)."""
            vid = _eid(vehicle)
            if vid not in match.entities:
                raise FormulaError(f"{fn}: no entity `{vid}`.")
            slots = match.vehicle_slots(vid)
            if str(slot) not in slots:
                raise FormulaError(
                    f"{fn}: `{vid}` has no slot `{slot}` (slots: "
                    + (", ".join(f"`{n}`" for n in slots) or "none") + ").")
            return vid

        def _slot_capacity(vehicle: Any, slot: Any) -> float:
            """slot_capacity(vehicle, slot): the slot's numeric budget. A
            slot the vehicle doesn't have is refused."""
            return whole_number(match.slot_capacity(
                _known_vehicle(vehicle, slot, "slot_capacity"), str(slot)))

        def _slot_free(vehicle: Any, slot: Any) -> float:
            """slot_free(vehicle, slot): remaining budget (capacity minus
            what current occupants consume). A slot the vehicle doesn't
            have is refused."""
            vid, s = _known_vehicle(vehicle, slot, "slot_free"), str(slot)
            return whole_number(match.slot_capacity(vid, s)
                                - match.slot_used_capacity(vid, s))

        def _can_mount(rider: Any, vehicle: Any, slot: Any) -> bool:
            """can_mount(rider, vehicle, slot): whether the mount would
            succeed (capacity + condition + no cycle), without doing it."""
            ok, _ = match.can_mount(_eid(rider), _eid(vehicle), str(slot))
            return bool(ok)

        ns["mount"]          = _mount
        ns["dismount"]       = _dismount
        ns["switch_slot"]    = _switch_slot
        ns["is_mounted"]     = _is_mounted
        ns["mount_of"]       = _mount_of
        ns["slot_of"]        = _slot_of
        ns["is_vehicle"]     = _is_vehicle
        ns["riders"]         = _riders
        ns["slot_riders"]    = _slot_riders
        ns["slot_capacity"]  = _slot_capacity
        ns["slot_free"]      = _slot_free
        ns["can_mount"]      = _can_mount
        ns["zone_exists"]       = _zone_exists
        ns["zones_at"]          = _zones_at
        ns["cell_in_zone"]      = _cell_in_zone
        ns["in_zone"]           = _in_zone
        ns["entity_zones"]      = _entity_zones
        ns["entities_in_zone"]  = _entities_in_zone
        ns["zone_cells"]        = _zone_cells
        ns["zone_names"]        = _zone_names
        ns["zone_size"]         = _zone_size
        ns["zone_get"]          = _zone_get
        ns["zone_has"]          = _zone_has
        ns["zone_keys"]         = _zone_keys
        ns["zone_set"]          = _zone_set
        ns["zone_del"]          = _zone_del
        ns["create_zone"]       = _create_zone
        ns["delete_zone"]       = _delete_zone
        ns["zone_add_cell"]     = _zone_add_cell
        ns["zone_remove_cell"]  = _zone_remove_cell
        ns["zone_fill"]         = _zone_fill
        ns["zone_shift"]        = _zone_shift
        ns["zone_tags"]         = _zone_tags
        ns["zone_has_tag"]      = _zone_has_tag
        ns["zones_with_tag"]    = _zones_with_tag
        ns["zone_def_of"]       = _zone_def_of
        ns["zone_owner"]        = _zone_owner
        ns["zone_set_owner"]    = _zone_set_owner
        ns["zone_spawn"]        = _zone_spawn
        ns["zone_place"]        = _zone_place
        ns["zone_move"]         = _zone_move
        ns["zone_step"]         = _zone_step
        ns["zone_grow"]         = _zone_grow
        ns["zone_shrink"]       = _zone_shrink
        ns["zone_can_move"]     = _zone_can_move
        def _watch_add(name: Any, condition: Any, effect: Any = "",
                       once: Any = False, each: Any = False,
                       tag: Any = None, once_each: Any = False) -> bool:
            """watch_add(name, condition, effect='', once=False, each=False,
            tag=None, once_each=False): add or replace the match watcher
            `name`, as `!watch add` does: armed from now (a condition
            holding already fires the next time it turns true); `each`
            reads it per living unit with self = that unit. Returns whether
            the condition holds now (for any unit, with `each`)."""
            from logic import VTTError as _VE
            for v, what in ((condition, "condition"), (effect, "effect")):
                if not isinstance(v, str):
                    raise FormulaError(f"watch_add: the {what} is a formula "
                                       f"text, not {type(v).__name__}.")
            known = frozenset(match.formula_functions.keys())
            try:
                validate_formula(condition, mode="eval", known_funcs=known)
                validate_program(effect, known_funcs=known)
            except FormulaError as ex:
                raise FormulaError(f"watch_add: {ex}")
            try:
                return match.add_watcher(str(name), condition, effect,
                                         once=bool(once), each=bool(each),
                                         tag=tag, once_each=bool(once_each))
            except _VE as ex:
                raise FormulaError(f"watch_add: {ex}")

        def _watch_remove(name: Any) -> bool:
            """watch_remove(name): remove the match watcher `name`. Returns
            True iff there was one."""
            return match.watchers.pop(str(name), None) is not None

        def _watch_exists(name: Any) -> bool:
            """watch_exists(name): whether the match has a watcher `name`
            (`!watch add`, a system's, watch_add); not the ones units
            hold (watchers_of)."""
            return str(name) in match.watchers

        def _watchers_of(eid: Any) -> list:
            """watchers_of(eid): the watchers the unit holds (#149), one
            dict each: name, source (`unit`, the item's path, `status:<s>`,
            `team:<t>`), once, and state (`armed`, `true`, `spent`, `new`
            before its first reading, or `broken` with the reason)."""
            e = match.entities.get(_eid(eid))
            if e is None:
                raise FormulaError(f"watchers_of: unknown entity '{eid}'.")
            out = []
            for src, wname, spec, problem in match.held_watchers(e):
                if problem is not None:
                    out.append({"name": wname, "source": src,
                                "state": "broken", "problem": problem})
                    continue
                st = match.watcher_state.get(json.dumps([e.id, src, wname]))
                state = ("new" if st is None else "spent" if st.get("spent")
                         else "true" if st.get("last") else "armed")
                out.append({"name": wname, "source": src,
                            "once": bool(spec.get("once")), "state": state})
            return out

        ns["watch_add"]         = _watch_add
        ns["watch_remove"]      = _watch_remove
        ns["watch_exists"]      = _watch_exists
        ns["watchers_of"]       = _watchers_of
        ns["zone_grants"]       = _zone_grants
        ns["zone_grant"]        = _zone_grant
        ns["zone_ungrant"]      = _zone_ungrant
        ns["tile_tags"]         = _tile_tags
        ns["tile_has_tag"]      = _tile_has_tag
        ns["tiles_with_tag"]    = _tiles_with_tag

        # ---- passives, watchers, reveals and parts from formulas (#394,
        # #55, #392, #393): the twins of their commands. ----
        def _new_passive(fname: str, pid: Any, when: Any, formula: Any,
                         priority: Any, target: Any, scope: Any,
                         extra_turns: Any, condition: Any = "",
                         joiners: Any = None,
                         group_turns: Any = None) -> Any:
            from logic import (Passive, VTTError as _VE, check_path_hook,
                               watched_path_problem)
            if not isinstance(pid, str) or not pid.strip():
                raise FormulaError(f"{fname}: the passive id is a text.")
            if not isinstance(when, str) or not isinstance(formula, str):
                raise FormulaError(f"{fname}: `when` and `formula` are "
                                   f"texts.")
            if not formula.strip():
                raise FormulaError(f"{fname}: the formula is empty.")
            from logic import PASSIVE_DATA_ROOTS
            known_f = frozenset(match.formula_functions.keys())
            try:
                validate_program(formula, known_funcs=known_f,
                                 attr_roots=PASSIVE_DATA_ROOTS)
            except FormulaError as ex:
                raise FormulaError(f"{fname}: the formula doesn't parse: "
                                   f"{ex}")
            if condition is None:
                condition = ""
            if not isinstance(condition, str):
                raise FormulaError(f"{fname}: condition is formula text.")
            if condition.strip():
                try:
                    validate_formula(condition, mode="eval",
                                     known_funcs=known_f,
                                     attr_roots=PASSIVE_DATA_ROOTS)
                except FormulaError as ex:
                    raise FormulaError(f"{fname}: the condition doesn't "
                                       f"parse: {ex}")
            if extra_turns is not None and not isinstance(extra_turns, bool):
                raise FormulaError(f"{fname}: extra_turns is True, False "
                                   f"or None.")
            if joiners is not None and not isinstance(joiners, bool):
                raise FormulaError(f"{fname}: joiners is True, False or "
                                   f"None.")
            if group_turns is not None and not isinstance(group_turns,
                                                          bool):
                raise FormulaError(f"{fname}: group_turns is True, False "
                                   f"or None.")
            bad = watched_path_problem(target)
            if bad:
                raise FormulaError(f"{fname}: target={bad}")
            if target not in (None, ""):
                try:
                    check_path_hook(when, "target")
                except _VE as ex:
                    raise FormulaError(f"{fname}: {ex}")
            try:
                return Passive(id=pid, when=when.lower(), formula=formula,
                               target="" if target is None else str(target),
                               scope=str(scope), priority=priority,
                               extra_turns=extra_turns, joiners=joiners,
                               group_turns=group_turns,
                               condition=condition.strip())
            except _VE as ex:
                raise FormulaError(f"{fname}: {ex}")

        def _passive_owner(fname: str, eid_t: Any) -> Any:
            e = match.entities.get(_eid(eid_t))
            if e is None:
                raise FormulaError(f"{fname}: unknown entity '{eid_t}'.")
            return e

        def _passive_add(eid_t: Any, pid: Any, when: Any, formula: Any,
                         priority: Any = 0, target: Any = "",
                         scope: Any = "deep", extra_turns: Any = None,
                         condition: Any = "", joiners: Any = None,
                         group_turns: Any = None
                         ) -> bool:
            """passive_add(eid, id, when, formula, priority=0, target='',
            scope='deep', extra_turns=None, condition='', joiners=None, group_turns=None): give the unit its own passive,
            as `!passive add` (an ability learned mid-fight). `when` is a
            hook or several joined by commas; `condition` an expression
            read before the formula (false skips the run, #461). Refused
            when the unit already has a passive of that id. Returns
            True."""
            e = _passive_owner("passive_add", eid_t)
            p = _new_passive("passive_add", pid, when, formula, priority,
                             target, scope, extra_turns, condition, joiners,
                             group_turns)
            if p.id in e.passives:
                raise FormulaError(f"passive_add: `{e.id}` already has a "
                                   f"passive `{p.id}`.")
            e.passives[p.id] = p
            e.mark_changed()
            return True

        def _passive_remove(eid_t: Any, pid: Any) -> bool:
            """passive_remove(eid, id): take the unit's own passive `id`
            away. Returns True iff it had one (a status's or item's held
            passive goes with its holder, not here)."""
            e = _passive_owner("passive_remove", eid_t)
            if e.passives.pop(str(pid), None) is None:
                return False
            e.mark_changed()
            return True

        def _gpassive_add(pid: Any, when: Any, formula: Any,
                          priority: Any = 0, target: Any = "",
                          scope: Any = "deep", extra_turns: Any = None,
                         condition: Any = "", joiners: Any = None,
                         group_turns: Any = None
                          ) -> bool:
            """gpassive_add(id, when, formula, priority=0, target='',
            scope='deep', extra_turns=None, condition='', joiners=None, group_turns=None): a global passive, as
            `!gpassive add` (it fires for every unit). Refused when the
            match has one of that id. Returns True."""
            p = _new_passive("gpassive_add", pid, when, formula, priority,
                             target, scope, extra_turns, condition, joiners,
                             group_turns)
            if p.id in match.global_passives:
                raise FormulaError(f"gpassive_add: the match already has a "
                                   f"global passive `{p.id}`.")
            match.global_passives[p.id] = p
            return True

        def _gpassive_remove(pid: Any) -> bool:
            """gpassive_remove(id): remove the global passive `id`. Returns
            True iff there was one."""
            return match.global_passives.pop(str(pid), None) is not None

        def _team_key(fname: str, team: Any) -> str:
            from logic import team_text as _tt, VTTError as _VE
            try:
                t = _tt(team)
            except _VE as ex:
                raise FormulaError(f"{fname}: {ex}")
            if t in (None, ""):
                raise FormulaError(f"{fname}: name a team.")
            return t

        def _team_passive_add(team: Any, pid: Any, when: Any, formula: Any,
                              priority: Any = 0, target: Any = "",
                              scope: Any = "deep", extra_turns: Any = None,
                         condition: Any = "", joiners: Any = None,
                         group_turns: Any = None
                              ) -> bool:
            """team_passive_add(team, id, when, formula, priority=0,
            target='', scope='deep', extra_turns=None, condition='', joiners=None, group_turns=None): a passive on every
            unit of `team`, as `!team passive add` (an aura spell buffing a
            side). Refused when the team has one of that id. Returns
            True."""
            t = _team_key("team_passive_add", team)
            p = _new_passive("team_passive_add", pid, when, formula,
                             priority, target, scope, extra_turns, condition,
                             joiners, group_turns)
            bucket = match.team_passives.setdefault(t, {})
            if p.id in bucket:
                raise FormulaError(f"team_passive_add: team `{t}` already "
                                   f"has a passive `{p.id}`.")
            bucket[p.id] = p
            return True

        def _team_passive_remove(team: Any, pid: Any) -> bool:
            """team_passive_remove(team, id): remove the team passive
            `id`. Returns True iff there was one."""
            t = _team_key("team_passive_remove", team)
            bucket = match.team_passives.get(t) or {}
            if bucket.pop(str(pid), None) is None:
                return False
            if not bucket:
                match.team_passives.pop(t, None)
            return True

        def _toggle(fname: str, bucket: Dict[str, Any], pid: Any,
                    on: Any) -> int:
            if not isinstance(on, bool):
                raise FormulaError(f"{fname}: `on` is True or False.")
            if str(pid).lower() in ("all", "*"):
                ps = list(bucket.values())
            elif str(pid) in bucket:
                ps = [bucket[str(pid)]]
            else:
                raise FormulaError(f"{fname}: no passive `{pid}` there.")
            n = 0
            for p in ps:
                if p.enabled != on:
                    p.enabled = on
                    n += 1
            return n

        def _passive_enable(eid_t: Any, pid: Any, on: Any = True) -> int:
            """passive_enable(eid, id, on=True): switch the unit's own
            passive `id` (or `all`) on or off (#55). A disabled passive stays
            on the unit, listed `(off)`, and fires on nothing; a silencing
            status's on_added hook can turn passives off and its on_removed
            on again. A status's or item's held passive takes `enabled` in
            its record instead. Returns how many changed."""
            e = _passive_owner("passive_enable", eid_t)
            n = _toggle("passive_enable", e.passives, pid, on)
            if n:
                e.mark_changed()
            return n

        def _gpassive_enable(pid: Any, on: Any = True) -> int:
            """gpassive_enable(id, on=True): switch the global passive `id`
            (or `all`) on or off (#55). Returns how many changed."""
            return _toggle("gpassive_enable", match.global_passives, pid, on)

        def _team_passive_enable(team: Any, pid: Any, on: Any = True) -> int:
            """team_passive_enable(team, id, on=True): switch the team
            passive `id` (or `all`) on or off (#55). Returns how many
            changed."""
            t = _team_key("team_passive_enable", team)
            return _toggle("team_passive_enable",
                           match.team_passives.get(t) or {}, pid, on)

        def _watcher_enable(name: Any, on: Any = True) -> bool:
            """watcher_enable(name, on=True): switch the match watcher
            `name` off (kept, not read) or on (#55; armed again from its
            condition's value now, so one already true fires only after it
            turns false and true again). A held watcher takes `enabled` in
            its record. Returns whether it changed."""
            from logic import NotFound as _NF
            if not isinstance(on, bool):
                raise FormulaError("watcher_enable: `on` is True or False.")
            try:
                return match.set_watcher_enabled(str(name), on)
            except _NF as ex:
                raise FormulaError(f"watcher_enable: {ex}")

        def _reveal_cells(team: Any, cells: Any, turns: Any = None) -> int:
            """reveal_cells(team, cells, turns=None): reveal a list of cells
            to `team` through fog, as `!reveal_fog` (a flare, a scouting
            skill): it sees their terrain and the units on them. `turns`
            makes it last that many rounds (turns under ATB), None for good.
            A cell [x, y, map] is on that map, [x, y] on the formula's (or
            map=). Returns the cells revealed (off-map ones dropped)."""
            t = _team_key("reveal_cells", team)
            dur = None
            if turns is not None:
                if isinstance(turns, bool) or not isinstance(turns, int) \
                        or turns < 1:
                    raise FormulaError("reveal_cells: turns is a whole "
                                       "number of at least 1, or None.")
                dur = turns
            keys = [_cell_key(c, "reveal_cells")
                    for c in _list_arg(cells, "reveal_cells")]
            _cell_budget(len(keys), "reveal_cells", cell_limit)
            here = _cur_map().name
            per: Dict[str, set] = {}
            for k in keys:
                mname = k[2] if len(k) == 3 else here
                if mname not in match.maps:
                    raise FormulaError(f"reveal_cells: this match has no "
                                       f"map named `{mname}`.")
                per.setdefault(mname, set()).add((int(k[0]), int(k[1])))
            return sum(match.reveal_cells(t, c, dur, match.maps[mn])
                       for mn, c in per.items())

        def _reveal_clear(team: Any) -> int:
            """reveal_clear(team): drop every reveal `team` has on the
            formula's map (or map=), as `!reveal_fog <team> clear`. Fog
            memory stays. Returns the reveal records dropped."""
            t = _team_key("reveal_clear", team)
            return match.clear_reveals(t, _cur_map())

        def _part_attach(part_t: Any, parent_t: Any) -> bool:
            """part_attach(part, parent): make the unit `part` a glued body
            part of `parent`, as `!part attach` (a grafted limb, a captured
            unit strapped on): it moves onto the parent with its own auras,
            riders and parts. Refused for a loop, another map, a map
            carrier, a snake segment or a mounted rider. Returns True."""
            from logic import VTTError as _VE
            part, parent = _eid(part_t), _eid(parent_t)
            try:
                match.attach_part(parent, part)
            except _VE as ex:
                raise FormulaError(f"part_attach: {ex}")
            return True

        def _part_detach(part_t: Any) -> list:
            """part_detach(part): unlink a body part, as `!part detach` (a
            lizard dropping its tail, a severed limb): it becomes a free
            unit keeping its state; a living one that sat on its body steps
            to the nearest free cell. Returns its cell."""
            from logic import VTTError as _VE
            try:
                p = match.detach_part(_eid(part_t))
            except _VE as ex:
                raise FormulaError(f"part_detach: {ex}")
            return [p.x, p.y]

        def _part_remove(part_t: Any) -> bool:
            """part_remove(part): remove a body part from the match with its
            own parts, as `!part remove` (no corpse; killing it destroys the
            limb instead). Refused for a unit that isn't a body part
            (remove_entity removes a unit). Returns True."""
            pid = _eid(part_t)
            e = match.entities.get(pid)
            if e is None:
                raise FormulaError(f"part_remove: unknown entity '{part_t}'.")
            if not e.part_of:
                raise FormulaError(f"part_remove: `{pid}` is not a body part "
                                   f"(remove_entity removes a unit).")
            match.surface_log(match.despawn_entity(e))
            return True

        ns["passive_add"]          = _passive_add
        ns["passive_remove"]       = _passive_remove
        ns["gpassive_add"]         = _gpassive_add
        ns["gpassive_remove"]      = _gpassive_remove
        ns["team_passive_add"]     = _team_passive_add
        ns["team_passive_remove"]  = _team_passive_remove
        ns["passive_enable"]       = _passive_enable
        ns["gpassive_enable"]      = _gpassive_enable
        ns["team_passive_enable"]  = _team_passive_enable
        ns["watcher_enable"]       = _watcher_enable
        ns["reveal_cells"]         = _reveal_cells
        ns["reveal_clear"]         = _reveal_clear
        ns["part_attach"]          = _part_attach
        ns["part_detach"]          = _part_detach
        ns["part_remove"]          = _part_remove

        def _rule_get(name: Any) -> Any:
            """rule_get(name): the effective value of a system rule on
            this match. Returns None for unknown rules (so formulas can
            test `rule_get('friendlyfire')` without first checking
            existence)."""
            if not isinstance(name, str):
                raise FormulaError("rule_get(name): name must be a string.")
            if _IN_ARG_TOKEN.get() and (name in SECRET_RULES or (
                    name in FORMULA_RULES | FORMULA_HOLDING_RULES
                    and FORMULA_TEXT_HIDDEN.get())):
                raise FormulaError(
                    f"rule_get('{name}') can't be read in a `$()` argument "
                    f"(its value is for hosts: `!help rule {name}`).")
            return match.rules.get(name)
        ns["rule_get"] = _rule_get

        def _round_number() -> int:
            """round_number(): the match's current round number (1-based;
            starts at 1, increments each time turn order wraps back to
            the first entity). The time primitive for cadence checks —
            'every 3 rounds', 'after round 5', cooldowns measured in
            rounds. During an on_round_start hook it already reflects
            the round just begun. Example: a tile pulse that fires on
            multiples of N -> `if round_number() % 3 == 0: ...`."""
            if (match.rules.get("turn_mode") == "atb"):
                raise FormulaError(
                    "round_number() is unavailable under ATB — rounds are "
                    "disabled. Drive cadence off turns / charge instead.")
            return int(match.round_number)
        ns["round_number"] = _round_number

        def _turns_elapsed() -> int:
            """turns_elapsed(): how many TURN boundaries have occurred in
            this match, counting from 0. Unlike round_number() this works in
            BOTH turn models and is the only clock that advances under ATB
            (where rounds are disabled and round_number is frozen), so it's
            what turn-based durations and cadence should key on there.
            Monotonic within a timeline; a history restore rolls it back
            with the rest of the state. Example: a cooldown that is ready
            again after 3 turns -> `turns_elapsed() - entity[self].used_at
            >= 3`."""
            return int(match.turns_elapsed)
        ns["turns_elapsed"] = _turns_elapsed

        def _current_team() -> Any:
            """current_team(): under turn_mode team, the team whose side's
            turn is under way (None for a teamless unit's side, between
            sides and outside team mode). The `side_team` binding reads the
            same."""
            return match.side_team() if hasattr(match, "side_team") else None
        ns["current_team"] = _current_team

        def _side_units() -> List[str]:
            """side_units(): under turn_mode team, the units taking the
            side's turn under way (the unit taking an extra turn during
            one; [] between sides); outside team mode the unit whose turn
            it is. Loopable: `for u in side_units(): ...`."""
            return list(match.turn_units()) if hasattr(match, "turn_units") \
                else []
        ns["side_units"] = _side_units

        def _unit_done(eid_t: Any) -> bool:
            """unit_done(eid): under turn_mode team, whether the unit is
            done for the side's turn: marked done (`!turn done`,
            end_turn(eid)) or meeting unit_done_condition (its
            `__done_condition`)."""
            eid, _e = _resolve_entity(eid_t, "unit_done")
            return bool(match.unit_done(eid))
        ns["unit_done"] = _unit_done

        def _usable_actions(eid_t: Any, tag: Any = None) -> List[str]:
            """usable_actions(eid, tag=None): the names of the actions the
            unit could start now, judged without a target (its condition,
            cooldown, the own-turn check, forbidding statuses, actor tag
            filters, a done mark); `tag` a tag filter. A done condition
            "nothing left but free actions":
            `len(usable_actions(self, tag='not free')) == 0`. Loopable."""
            from action import usable_actions as _ua
            eid, _e = _resolve_entity(eid_t, "usable_actions")
            return _ua(match, eid, tag)
        ns["usable_actions"] = _usable_actions

        def _own_turns(eid_t: Any, acted: Any = False) -> int:
            """own_turns(eid, acted=False): how many turns the unit has
            begun in this match, extra turns included, under rounds and ATB
            alike; a turn a skips_turn status passed over counts too, and
            acted=True leaves those out. A cooldown in the owner's turns:
            the action stores `ready_at = own_turns(self) + 3` and its
            condition reads `own_turns(self) >= entity[self].ready_at`. A
            unit that leaves for good (no corpse) starts again at 0."""
            eid = str(_eid(eid_t))
            if eid not in match.entities and match.find_corpse(eid) is None:
                raise FormulaError(f"own_turns: no unit '{eid}'.")
            c = match.own_turn_counts.get(eid) or [0, 0]
            return int(c[1] if acted else c[0])
        ns["own_turns"] = _own_turns

        # ---- time values (#636): the time_units rule's table. ----
        def _time_table(units: Any, fname: str):
            from logic import parse_time_units
            raw = (units if units is not None
                   else match.rules.get("time_units", "d:1440,h:60,m:1"))
            try:
                return parse_time_units(raw, f"{fname}: units")
            except VTTError as ex:
                raise FormulaError(str(ex))

        def _time_count(n: Any, fname: str) -> int:
            if isinstance(n, bool) or not isinstance(n, (int, float)) or (
                    isinstance(n, float) and not n.is_integer()):
                raise FormulaError(f"{fname}: the time is a whole number "
                                   f"of the base unit.")
            n = int(n)
            if abs(n) > 10 ** 15:
                raise FormulaError(f"{fname}: the time is too large.")
            return n

        def _split_units(n: Any, units: Any = None) -> dict:
            """split_units(n, units=None): a time of n base units (the
            time_units rule's, or `units=`) as {unit: count}, biggest unit
            first: split_units(1950) -> {'d': 1, 'h': 8, 'm': 30}. Every
            unit is listed, zeros too; a negative time gives negative
            counts."""
            table = _time_table(units, "split_units")
            n = _time_count(n, "split_units")
            sign = -1 if n < 0 else 1
            rest = abs(n)
            out: Dict[str, int] = {}
            for name, size in table:
                out[name] = sign * (rest // size)
                rest %= size
            return out

        def _format_duration(n: Any, units: Any = None) -> str:
            """format_duration(n, units=None): a time of n base units as
            text, biggest unit first, zero parts left out:
            format_duration(1950) -> '1d 8h 30m'; 0 -> '0m' (the base
            unit); a negative time leads with '-'."""
            table = _time_table(units, "format_duration")
            n = _time_count(n, "format_duration")
            parts = [f"{abs(c)}{u}" for u, c in
                     _split_units(abs(n), units).items() if c]
            if not parts:
                base = next(u for u, sz in table if sz == 1)
                return f"0{base}"
            return ("-" if n < 0 else "") + " ".join(parts)

        def _parse_duration(text: Any, units: Any = None) -> int:
            """parse_duration(text, units=None): a time written with the
            time units ('8h', '1d 8h 30m', '1d8h') as a number of base
            units; a bare number is base units. An unknown unit is refused
            naming the known ones, a negative time too."""
            table = _time_table(units, "parse_duration")
            if isinstance(text, (int, float)) and not isinstance(text, bool):
                n = _time_count(text, "parse_duration")
                if n < 0:
                    raise FormulaError("parse_duration: a time can't be "
                                       "negative.")
                return n
            if not isinstance(text, str) or not text.strip():
                raise FormulaError("parse_duration(text): text is a time "
                                   "such as '1d 8h 30m'.")
            if len(text) > 200:
                raise FormulaError("parse_duration: the text is too long.")
            src = text.strip()
            if src.startswith("-"):
                raise FormulaError("parse_duration: a time can't be "
                                   "negative.")
            if re.fullmatch(r"\d+", src):
                return _time_count(int(src) if len(src) <= 16
                                   else 10 ** 16, "parse_duration")
            sizes = dict(table)
            total = 0

            def _not_time() -> FormulaError:
                return FormulaError(
                    f"parse_duration: '{_echo(text)}' isn't a time "
                    f"(numbers with units: '1d 8h 30m'; known units: "
                    f"{', '.join(n_ for n_, _sz in table)}).")
            # Each number takes the unit after it, a space between them
            # allowed; numbers never join across a space (L136: the words
            # were joined first, so '2 1d' read as 21 days).
            pos = 0
            for m_ in re.finditer(r"\s*(\d+)\s*([A-Za-z]+)\s*", src):
                if m_.start() != pos:
                    raise _not_time()
                pos = m_.end()
                u = m_.group(2)
                if u not in sizes:
                    raise FormulaError(
                        f"parse_duration: unknown unit `{u}` in "
                        f"'{_echo(text)}' (known: "
                        f"{', '.join(n_ for n_, _sz in table)}).")
                if len(m_.group(1)) > 16:
                    raise FormulaError(
                        "parse_duration: the time is too large.")
                total += int(m_.group(1)) * sizes[u]
            if pos != len(src) or pos == 0:
                raise _not_time()
            return _time_count(total, "parse_duration")

        ns["split_units"] = _split_units
        ns["format_duration"] = _format_duration
        ns["parse_duration"] = _parse_duration

        def _next_turns(n=None) -> List[str]:
            """next_turns(n=None): the ids of the next n turns as the turn
            forecast predicts them (`!turn forecast`): the board as it
            stands, nobody's initiative changing. Leaves out the turn under
            way and turns the turn_forecast_skips rule marks as skipped;
            sees every unit, fog or not. n defaults to the end of the next
            round (before the first turn, round 1); under ATB n is
            required. Example: the unit acting after me ->
            `get(next_turns(1), 0)`."""
            if n is not None and (isinstance(n, bool)
                                  or not isinstance(n, int)):
                raise FormulaError("next_turns(n): n must be a whole "
                                   "number of turns.")
            try:
                entries, _notes = match.turn_forecast(n)
            except VTTError as ex:
                raise FormulaError(str(ex))
            return [ent["eid"] for ent in entries
                    if not ent["now"] and not ent["skip"]]
        ns["next_turns"] = _next_turns

        def _grant_turn(eid_t: Any, n: Any = 1) -> int:
            """grant_turn(eid, n=1): give unit eid n extra turns (#224, as
            `!turn grant`). They run right after the turn under way ends
            (before the first turn, after it), queued in grant order; then
            play goes on where the order was, the unit's regular turn
            kept. Any living unit (not a glued or region part outside the
            turn order). Returns how many extra turns wait in the queue.
            Example, an action granting its target another turn:
            `grant_turn(target)`. Under turn_mode team the extra turn
            interrupts the side turn under way (at the end of the command),
            and `grant_turn('team:<t>')` gives team t an extra side turn.
            A list of units, `grant_turn(['a', 'b'])`, or
            `grant_turn('group:<name>')` gives them ONE extra turn they
            share, acting in any order (#653), split into one per team.
            The queue (extra_turn_queue()) names such a turn
            `units:a,b`."""
            from logic import GROUP_NAME_PREFIX as _GNP
            if isinstance(eid_t, str) and eid_t.startswith(("team:", _GNP)):
                eid = eid_t
            elif isinstance(eid_t, (list, tuple)):
                # #653: one extra turn the units share (split by team).
                eid = [_resolve_entity(u, "grant_turn")[0] for u in eid_t]
            else:
                eid, _e = _resolve_entity(eid_t, "grant_turn")
            if isinstance(n, bool) or not isinstance(n, int):
                raise FormulaError("grant_turn(eid, n=1): n must be a whole "
                                   "number of turns.")
            try:
                match.grant_extra_turns(eid, n)
            except VTTError as ex:
                raise FormulaError(str(ex))
            return len(match.extra_turns)

        def _clear_extra_turns(eid_t: Any = None) -> int:
            """clear_extra_turns(eid=None): drop the queued extra turns (of
            unit eid only, when given; as `!turn grant clear`). An extra
            turn under way isn't touched. Returns how many went."""
            eid = None
            if eid_t is not None:
                eid, _e = _resolve_entity(eid_t, "clear_extra_turns")
            return match.clear_extra_turns(eid)

        def _extra_turn_queue() -> List[str]:
            """extra_turn_queue(): the ids of the queued extra turns, in
            the order they run (a unit granted two appears twice); the
            extra turn under way isn't in it (`current_id()` names that
            one, the `extra_turn` binding tells it is one). Loopable."""
            return list(match.extra_turns)

        ns["grant_turn"] = _grant_turn
        ns["clear_extra_turns"] = _clear_extra_turns
        ns["extra_turn_queue"] = _extra_turn_queue

        def _reactions_used(eid_t: Any, since: Any = "own_turn",
                            tag: Any = None) -> int:
            """reactions_used(eid, since='own_turn', tag=None): how many
            reactions unit `eid` has used (#36): since the start of its own
            latest turn (`own_turn`, every one before its first turn), this
            `round`, this `turn`, the `action` resolving now (the latest
            one once it is over) or `ever`; `tag` (a tag filter) counts only
            reactions with matching tags. A refunded reaction isn't counted.
            The limits of a game go in a reaction's condition:
            `reactions_used(self, 'own_turn') < 1`."""
            import reactions
            eid, _e = _resolve_entity(eid_t, "reactions_used")
            try:
                return reactions.reactions_used(match, eid, str(since), tag)
            except VTTError as ex:
                raise FormulaError(str(ex))
        ns["reactions_used"] = _reactions_used

        def _reactions_picked(eid_t: Any, tag: Any = None) -> int:
            """reactions_picked(eid, tag=None): how many reactions unit
            `eid` has picked for the action whose windows are open now
            (W25; before and after windows, refunded and dropped picks left
            out), `tag` a tag filter on the reactions' tags. While the
            action resolves, a pick being judged again counts only the
            picks that ran before it, so a one-per-attack limit is
            `reactions_picked(self, tag='limited') == 0` in each limited
            reaction's condition. 0 with no window open."""
            import reactions
            eid, _e = _resolve_entity(eid_t, "reactions_picked")
            try:
                return reactions.reactions_picked(match, eid, tag)
            except VTTError as ex:
                raise FormulaError(str(ex))
        ns["reactions_picked"] = _reactions_picked

        def _reactions_picked_list(eid_t: Any, tag: Any = None) -> List[str]:
            """reactions_picked_list(eid, tag=None): the names of the
            reactions unit `eid` has picked for the action whose windows
            are open now, in pick order (a reaction picked twice is listed
            twice), filtered as reactions_picked counts them: before and
            after windows, refunded and dropped picks left out, `tag` a tag
            filter, while the action resolves only the picks that ran
            before. [] with no window open."""
            import reactions
            eid, _e = _resolve_entity(eid_t, "reactions_picked_list")
            try:
                return reactions.reactions_picked_list(match, eid, tag)
            except VTTError as ex:
                raise FormulaError(str(ex))
        ns["reactions_picked_list"] = _reactions_picked_list

        # ---- the action use log (#307), action data (#22), end_turn ----
        def _actions_used_entries(eid_t: Any, since: Any, tag: Any,
                                  name: Any, path: Any, fn: str):
            import action as _action
            eid, _e = _resolve_entity(eid_t, fn)
            try:
                return _action.action_uses(match, eid, since, tag, name,
                                           path, fn)
            except VTTError as ex:
                raise FormulaError(str(ex))

        def _actions_used(eid_t: Any, since: Any = "own_turn",
                          tag: Any = None, name: Any = None,
                          path: Any = None) -> int:
            """actions_used(eid, since='own_turn', tag=None, name=None,
            path=None): how many actions unit `eid` used (#307): since the
            start of its own latest turn (`own_turn`; every one before its
            first turn), this `turn`, this `round` (refused under ATB) or
            `ever` (the match keeps the newest 2000 uses). `tag` is a tag
            filter on the actions' tags, `name` an action name (two swords'
            `slash` both count), `path` one action's full path. A use is
            an action that ran to its end (typed, use_action, or another
            action's body), or one reactions cancelled that paid its cost;
            a failed or refunded one isn't, nor a reaction's half
            (reactions_used counts those). A rider's seat action counts on
            the rider. "One attack per turn" is `actions_used(self,
            tag='attack') < 1` in an action's condition."""
            return len(_actions_used_entries(eid_t, since, tag, name, path,
                                             "actions_used"))
        ns["actions_used"] = _actions_used

        def _actions_used_list(eid_t: Any, since: Any = "own_turn",
                               tag: Any = None, name: Any = None,
                               path: Any = None) -> List[str]:
            """actions_used_list(eid, since='own_turn', tag=None, name=None,
            path=None): the names of the actions actions_used counts, in
            the order they were used (an action used twice is listed
            twice). "Never the same action twice in a row":
            `len(actions_used_list(self, 'ever')) == 0 or
            actions_used_list(self, 'ever')[-1] != action_name`.
            Loopable."""
            return [str(r.get("name")) for r in _actions_used_entries(
                eid_t, since, tag, name, path, "actions_used_list")]
        ns["actions_used_list"] = _actions_used_list

        def _actions_used_add(eid_t: Any, name: Any, path: Any = None,
                              tags: Any = None) -> bool:
            """actions_used_add(eid, name, path=None, tags=None): record a
            use of action `name` by unit `eid` as if it had run (a status
            that costs the target its attack this turn). `tags` are the
            use's tags (a list or comma text); without them, the tags (and
            path) of the unit's action of that name when it has exactly
            one. Returns True."""
            import action as _action
            from logic import normalize_tags
            eid, _e = _resolve_entity(eid_t, "actions_used_add")
            if not isinstance(name, str) or not name.strip():
                raise FormulaError("actions_used_add: `name` is an action "
                                   "name.")
            use_path = str(path) if path is not None else ""
            use_tags = normalize_tags(tags) if tags is not None else []
            if tags is None or path is None:
                try:
                    act = _action.find_unit_action(match, eid, name, path,
                                                   "actions_used_add")
                    use_tags = list(act.tags) if tags is None else use_tags
                    use_path = act.full_path
                except VTTError:
                    pass
            _action.record_action_use(match, eid, name, use_path, use_tags,
                                      "added")
            return True
        ns["actions_used_add"] = _actions_used_add

        def _actions_used_remove(eid_t: Any, name: Any = None,
                                 tag: Any = None, path: Any = None) -> bool:
            """actions_used_remove(eid, name=None, tag=None, path=None):
            take the newest use of unit `eid` matching the filters out of
            the log, whenever it was ("your next attack this turn is free
            again"). Returns True when one was removed."""
            import action as _action
            eid, _e = _resolve_entity(eid_t, "actions_used_remove")
            try:
                return _action.remove_action_use(match, eid, name, tag, path)
            except VTTError as ex:
                raise FormulaError(str(ex))
        ns["actions_used_remove"] = _actions_used_remove

        def _count_use(on: Any = True) -> bool:
            """count_use(on=True): whether the use of the action running
            now goes into the action log (actions_used). Only inside an
            action's own programs (prepare, cost, body); it touches the
            log alone: the action's cooldown and anything its data counts
            stay as they are. count_use(False) keeps a free use out;
            count_use(True) records one that reactions cancelled although
            it was refunded. The last call wins; a failed action records
            nothing whatever it said. No effect in a reaction's halves
            (reactions_used counts reactions). Returns `on`."""
            import action as _action
            state = _action.ACTION_USE_STATE.get()
            if state is None:
                raise FormulaError("count_use() works only inside an "
                                   "action's own programs (prepare, cost, "
                                   "body).")
            state["count"] = bool(on)
            return bool(on)
        ns["count_use"] = _count_use

        def _action_get(eid_t: Any, name: Any, key: Any, default: Any = None,
                        path: Any = None) -> Any:
            """action_get(eid, name, key, default=None, path=None): the
            value at `key` (a dotted path) in the own data of action `name`
            of unit `eid` (its own, a status's, its seat's when it rides),
            else `default`. `path` picks one action when several share the
            name (else refused, naming them). A status's action reads the
            instance's `action_data.<action>` first, then the status's
            action. `action_get(self, 'dodge', 'cooldown_left', 0)` is the
            cooldown left; inside the action, `this_action.<key>` reads the
            same."""
            import action as _action
            eid, _e = _resolve_entity(eid_t, "action_get")
            if not isinstance(key, str) or not key:
                raise FormulaError("action_get: `key` is a var path.")
            try:
                act = _action.find_unit_action(match, eid, name, path,
                                               "action_get")
            except VTTError as ex:
                raise FormulaError(str(ex))
            return jcopy(_action.action_value(match, act, key, default))
        ns["action_get"] = _action_get

        def _action_set(eid_t: Any, name: Any, key: Any, value: Any,
                        path: Any = None) -> Any:
            """action_set(eid, name, key, value, path=None): write `value`
            at `key` (a dotted path) in the own data of action `name` of
            unit `eid`, as any var write (hooks, tracking); a
            status's action writes into the instance's
            `action_data.<action>`, a seat action onto its vehicle. Charges
            are composed with it: the action's cost checks and spends
            `this_action.charges`, a turn passive refills it. Returns
            `value`."""
            import action as _action
            eid, _e = _resolve_entity(eid_t, "action_set")
            if not isinstance(key, str) or not key:
                raise FormulaError("action_set: `key` is a var path.")
            try:
                act = _action.find_unit_action(match, eid, name, path,
                                               "action_set")
                match.surface_log(_action.action_write(match, act, key,
                                                       value))
            except VTTError as ex:
                raise FormulaError(str(ex))
            return value
        ns["action_set"] = _action_set

        def _action_var_path(eid_t: Any, name: Any, path: Any = None) -> str:
            """action_var_path(eid, name, path=None): the var path of
            action `name`'s dict on the unit that holds it, for
            entity[...] reads and the container helpers (`var_add(self,
            action_var_path(self, 'bolt') + '.charges', -1)`). A seat
            action's dict is on its vehicle; a status's action has none
            (its data lives in the status: action_get / action_set)."""
            import action as _action
            eid, _e = _resolve_entity(eid_t, "action_var_path")
            try:
                act = _action.find_unit_action(match, eid, name, path,
                                               "action_var_path")
            except VTTError as ex:
                raise FormulaError(str(ex))
            if act.full_path.startswith(_action.STATUS_SOURCE_PREFIX):
                raise FormulaError(
                    f"action_var_path: `{act.name}` is granted by a status; "
                    f"its data lives in the status (action_get / "
                    f"action_set).")
            return act.full_path
        ns["action_var_path"] = _action_var_path

        def _end_turn(eid_t: Any = None) -> bool:
            """end_turn(eid=None): the turn under way passes (as `!turn next`) once
            the outermost action running now and its reaction exchange have
            resolved; outside an action (a passive, a watcher, `!eval`), at
            the end of the command. A reaction window still waiting keeps
            the request until the command that resolves it. Nothing passes
            when the action fails (its rollback drops the request). An
            extra turn under way is the turn that passes. Ending only the
            acting unit's turn: `if current_id() == self: end_turn()`.
            Under turn_mode team, end_turn(<unit>) marks that unit done for
            the side's turn (as `!turn done`; its typed actions are refused
            until the turn ends) and the side's turn goes on. Returns
            True."""
            if eid_t is not None:
                eid, _e = _resolve_entity(eid_t, "end_turn")
                try:
                    match.mark_done(eid)
                except VTTError as ex:
                    raise FormulaError(str(ex))
                return True
            match.end_turn_pending = True
            return True
        ns["end_turn"] = _end_turn

        def _turn_reset(quiet: Any = False) -> bool:
            """turn_reset(quiet=False): end the battle's turns, as `!turn
            reset` (#632): the turn under way ends (its turn-end effects
            unless quiet=True), who acted this round, queued extra turns,
            the side state and an end_turn() request are cleared, and the
            match idles (no turn current, every unit may act) until the
            next `!turn next` opens a new round; the round number keeps
            counting. Fires the `turns_reset` event. Refused while a
            reaction window is open. Returns True."""
            if not isinstance(quiet, bool):
                raise FormulaError("turn_reset(quiet=...): quiet is True or "
                                   "False.")
            try:
                match.surface_log(match.reset_turns(quiet=quiet))
            except VTTError as ex:
                raise FormulaError(f"turn_reset: {ex}")
            return True
        ns["turn_reset"] = _turn_reset

        def _passive_where(owner: Any, pid: Any, fn: str):
            """(place, passive id) of the passive `pid` of `owner`: a unit
            id (its own passive, else one it holds in a status or an item),
            `global` or `team:<team>`."""
            from logic import passive_place
            if not isinstance(pid, str) or not pid:
                raise FormulaError(f"{fn}: `id` is a passive id.")
            if owner == "global":
                if pid not in match.global_passives:
                    raise FormulaError(f"{fn}: no global passive `{pid}`.")
                return ("global",), pid
            if isinstance(owner, str) and owner.startswith("team:"):
                team = owner[5:]
                if pid not in (match.team_passives.get(team) or {}):
                    raise FormulaError(f"{fn}: team `{team}` has no passive "
                                       f"`{pid}`.")
                return ("team", team), pid
            eid, e = _resolve_entity(owner, fn)
            if pid in e.passives:
                return ("own", eid), pid
            for hp in match.held_passives(e):
                if hp.id == pid:
                    return passive_place(match, hp, eid), pid
            raise FormulaError(f"{fn}: `{eid}` has no passive `{pid}`.")

        def _passive_get(owner: Any, pid: Any, key: Any, default: Any = None,
                         unit: Any = None) -> Any:
            """passive_get(owner, id, key, default=None, unit=None): the
            value at `key` (a dotted path) in passive `id`'s own data, else
            `default`. `owner` is a unit id (its own passive, else one a
            status or an item of it holds), `global` or `team:<team>`.
            With `unit`, the data the passive keeps for that unit
            (`this_passive_unit` when it fires there) instead."""
            from logic import (passive_data_read, passive_unit_key,
                               _dig_path, _MISSING)
            if not isinstance(key, str) or not key:
                raise FormulaError("passive_get: `key` is a var path.")
            place, pid = _passive_where(owner, pid, "passive_get")
            if unit is not None:
                uid, ue = _resolve_entity(unit, "passive_get")
                box = ue.passive_data.get(passive_unit_key(place, pid))
                got = _dig_path(box if isinstance(box, dict) else {}, key)
            else:
                got = _dig_path(passive_data_read(match, place, pid), key)
            return default if got is _MISSING else jcopy(got)
        ns["passive_get"] = _passive_get

        def _passive_set(owner: Any, pid: Any, key: Any, value: Any,
                         unit: Any = None) -> Any:
            """passive_set(owner, id, key, value, unit=None): write `value`
            at `key` in passive `id`'s own data (owner as passive_get; a
            status's passive writes into the bearer's instance, an item's
            into its record). With `unit`, into the data the passive keeps
            for that unit. Returns `value`."""
            from logic import (passive_data_write, passive_unit_write,
                               passive_unit_key)
            if not isinstance(key, str) or not key:
                raise FormulaError("passive_set: `key` is a var path.")
            place, pid = _passive_where(owner, pid, "passive_set")
            try:
                if unit is not None:
                    uid, _ue = _resolve_entity(unit, "passive_set")
                    passive_unit_write(match, uid,
                                       passive_unit_key(place, pid), key,
                                       value)
                else:
                    match.surface_log(passive_data_write(match, place, pid,
                                                         key, value))
            except VTTError as ex:
                raise FormulaError(str(ex))
            return value
        ns["passive_set"] = _passive_set

        # ---- the damage pipeline (#25, damage.py) ----
        _UNSET = object()

        def _packet_defaults(dealer: Any, source: Any) -> Tuple[Any, Any]:
            """The dealer and source a packet gets from where the formula
            runs: a status tick (the status), a zone or tile hook, an
            action body or a reaction's half (its unit and the action)."""
            import action as _action
            ex = ctx.extras or {}
            d_dealer, d_source = None, None
            if ex.get("status_name"):
                d_source = f"status:{ex['status_name']}"
                if ctx.target in match.entities:
                    d_dealer = match.status_source(ctx.target,
                                                   ex["status_name"])
            elif ex.get("zone_name"):
                d_source = f"zone:{ex['zone_name']}"
                # The zone's owner deals it (#358), while it is in play.
                owner = match.zone_owner(ex["zone_name"])
                if owner is not None and owner in match.entities:
                    d_dealer = owner
            elif ex.get("tile_x") is not None:
                d_source = (f"tile:{ex.get('tile_x')},{ex.get('tile_y')}"
                            + (f",{ex['tile_map']}" if ex.get("tile_map")
                               else ""))
            elif ACTION_PROGRAM.get():
                # The action's own programs (body, cost, the `!func`s they
                # call); a passive or hook firing while an action runs
                # names no source of its own (L80: thorns that killed the
                # attacker read "died (Gob's stab)").
                origin = _action.ACTION_ORIGIN.get()
                if origin is not None:
                    d_dealer, d_source = origin[0], f"action:{origin[1]}"
            if dealer is not _UNSET:
                if dealer is None:
                    d_dealer = None
                else:
                    d_dealer, _e = _resolve_entity(dealer, "deal_damage")
            if source is not _UNSET:
                d_source = None if source is None else str(source)
            return d_dealer, d_source

        def _packet(kind: str, fname: str, target: Any, amount: Any,
                    pool: Any, tags: Any, packet_tags: Any, dealer: Any,
                    source: Any, forecast: bool,
                    quiet: Any = False,
                    message: Any = None,
                    hold: Any = False) -> Dict[str, Any]:
            import damage as _damage
            tid, _te = _resolve_entity(target, fname)
            who, src = _packet_defaults(dealer, source)
            if not isinstance(hold, bool):
                raise FormulaError(f"{fname}: hold= is True or False.")
            if hold and not forecast:
                # #649: the target's death waits for the end of the
                # top-level action, or of the command
                match._death_hold_targets.add(tid)
            try:
                res = _damage.run_packet(
                    match, kind, tid, amount, pool=pool, tags=tags,
                    packet_tags=packet_tags, dealer=who, source=src,
                    forecast=forecast, quiet=bool(quiet), message=message)
            except VTTError as ex:
                raise FormulaError(f"{fname}: {ex}")
            match.surface_log(res["notes"] + res["log"])
            return res

        def _deal_damage(target: Any, damage: Any, pool: Any = None,
                         tags: Any = None, packet_tags: Any = None,
                         attacker: Any = _UNSET, source: Any = _UNSET,
                         quiet: Any = False,
                         message: Any = None,
                         hold: Any = False) -> Dict[str, Any]:
            """deal_damage(target, damage, pool=None, tags=None,
            packet_tags=None, attacker=..., source=..., quiet=False,
            message=None, hold=False): run a
            damage packet through the match's damage steps (attacker steps,
            then defender steps) and lower each pool once. `damage` is a
            number (one component) or a list of {amount, pool, tags};
            `pool` / `tags` fill in components without their own (pool
            default: the damage_default_pool rule, the hp var). `attacker`
            and `source` default from where it runs (an action: its unit
            and the action; a status tick, a tile or zone hook: that).
            `quiet` prints no line; `message` is this packet's line in
            place of the damage_message_format rule (its placeholders;
            "" = none), printed after the writes and before the hooks and
            a death, so a lethal hit reads its own line first.
            hold=True (#649) holds the target's death to the end of the
            top-level action (or of the command): a unit at 0 meanwhile
            still acts and can be hit, then dies with this packet's kill
            credit unless healed past its death condition first (an
            action's `deaths: end` holds every death its body causes).
            Returns the damage taken per pool ({'hp': 18})."""
            return dict(_packet("damage", "deal_damage", target, damage,
                                pool, tags, packet_tags, attacker, source,
                                False, quiet, message, hold)["taken"])

        def _heal(target: Any, healing: Any, pool: Any = None,
                  tags: Any = None, packet_tags: Any = None,
                  healer: Any = _UNSET, source: Any = _UNSET,
                  quiet: Any = False,
                  message: Any = None) -> Dict[str, Any]:
            """heal(target, healing, pool=None, tags=None, packet_tags=None,
            healer=..., source=..., quiet=False, message=None): run a
            healing packet
            through the match's healing steps (giver steps, then receiver
            steps) and raise each pool once; as deal_damage. Returns the
            healing received per pool."""
            return dict(_packet("healing", "heal", target, healing, pool,
                                tags, packet_tags, healer, source,
                                False, quiet, message)["taken"])

        def _damage_forecast(target: Any, damage: Any, pool: Any = None,
                             tags: Any = None, packet_tags: Any = None,
                             attacker: Any = _UNSET,
                             source: Any = _UNSET) -> Dict[str, Any]:
            """damage_forecast(target, damage, ...): what deal_damage would
            do, changing nothing (the steps run, then the match is put
            back): {'damage_raw': {pool: n}, 'damage_taken': {pool: n}},
            raw after the attacker's steps, taken after the defender's."""
            res = _packet("damage", "damage_forecast", target, damage, pool,
                          tags, packet_tags, attacker, source, True)
            return {"damage_raw": dict(res["raw"]),
                    "damage_taken": dict(res["taken"])}

        def _healing_forecast(target: Any, healing: Any, pool: Any = None,
                              tags: Any = None, packet_tags: Any = None,
                              healer: Any = _UNSET,
                              source: Any = _UNSET) -> Dict[str, Any]:
            """healing_forecast(target, healing, ...): what heal would do,
            changing nothing: {'healing_raw': ..., 'healing_received':
            ...} per pool."""
            res = _packet("healing", "healing_forecast", target, healing,
                          pool, tags, packet_tags, healer, source, True)
            return {"healing_raw": dict(res["raw"]),
                    "healing_received": dict(res["taken"])}

        def _last_packet(fname: str, kind: str, eid_t: Any,
                         which: Any) -> Any:
            import damage as _damage
            eid, _e = _resolve_entity(eid_t, fname)
            info = _damage.kind_info(kind)
            keys = ({"taken": info["rec_target"],
                     "dealt": info["rec_dealer"]} if kind == "damage"
                    else {"received": info["rec_target"],
                          "given": info["rec_dealer"]})
            if not isinstance(which, str) or which not in keys:
                raise FormulaError(
                    f"{fname}(eid, which): which is "
                    + ("taken or dealt" if kind == "damage"
                       else "received or given") + f", not {which!r}.")
            rec = (match.damage_records.get(eid) or {}).get(keys[which])
            return jcopy(rec) if rec is not None else None

        def _last_damage(eid_t: Any, which: Any = "taken") -> Any:
            """last_damage(eid, which='taken'): the last damage packet unit
            `eid` took (`dealt`: the last one it dealt), or None: attacker,
            defender, source, tags, damage_raw / damage_taken /
            damage_lost per pool, components, turn."""
            return _last_packet("last_damage", "damage", eid_t, which)

        def _last_healing(eid_t: Any, which: Any = "received") -> Any:
            """last_healing(eid, which='received'): the last healing packet
            unit `eid` received (`given`: the last one it gave), or None."""
            return _last_packet("last_healing", "healing", eid_t, which)

        ns["deal_damage"] = _deal_damage
        ns["heal"] = _heal
        ns["damage_forecast"] = _damage_forecast
        ns["healing_forecast"] = _healing_forecast
        ns["last_damage"] = _last_damage
        ns["last_healing"] = _last_healing

        def _step_fn(name: str):
            """The step helper of damage.py under its formula name; its
            docstring there is its `!help function` entry."""
            import damage as _damage
            impl = getattr(_damage, name)

            def call(*a: Any, **k: Any) -> Any:
                try:
                    return impl(*a, **k)
                except VTTError as ex:
                    raise FormulaError(f"{name}: {ex}")
            call.__doc__ = impl.__doc__
            call.__wrapped__ = impl
            return call
        for _sn in ("step_scale", "step_add", "step_reduce", "step_mods",
                    "step_move", "step_new", "step_drop", "step_total"):
            ns[_sn] = _step_fn(_sn)

        def _turn_index() -> int:
            """turn_index(): the 0-based position of the acting entity
            within the current round's turn order (match.active_index).
            Companion to round_number for finer-grained timing — e.g.
            'only on the first turn of the round' is `turn_index() ==
            0`. Returns 0 when turn order is empty."""
            if (match.rules.get("turn_mode") == "atb"):
                raise FormulaError(
                    "turn_index() is unavailable under ATB — there is no "
                    "round to be positioned within.")
            if (match.rules.get("turn_mode") == "team"):
                raise FormulaError(
                    "turn_index() is unavailable under turn_mode team: a "
                    "whole side acts. Read current_team() and side_units().")
            return int(match.pointed_index()) if match.turn_order else 0
        ns["turn_index"] = _turn_index

        def _atb_threshold() -> Any:
            """atb_threshold(): the ATB charge target (the atb_threshold
            rule). Handy in an atb_reset_formula, e.g.
            `entity[self].atb_charge = entity[self].atb_charge -
            atb_threshold()`."""
            return match._atb_clean_num(match._atb_threshold_value())
        ns["atb_threshold"] = _atb_threshold

        def _atb_rate(eid_t: Any) -> Any:
            """atb_rate(eid): the entity's current per-tick ATB charge rate
            (atb_charge_formula evaluated for it). 0 if it can't charge.
            For building ATB readouts / debugging cadence."""
            _eid2, e = _resolve_entity(eid_t, "atb_rate")
            return match._atb_clean_num(match._atb_charge_rate(e))
        ns["atb_rate"] = _atb_rate

        def _all_entities() -> list:
            """all_entities(): every ALIVE, independent entity id, in
            match.entities insertion order. The match-wide iteration
            primitive (no reference entity required). Attached body parts
            are excluded (they're not field units — reach them with
            parts(parent) / part(parent, name))."""
            return [eid for eid, e in match.entities.items()
                    if e.is_alive and not e.is_glued_part
                    and not e.is_hidden_rider]
        ns["all_entities"] = _all_entities

        def _parts(eid_token: Any) -> list:
            """parts(eid): the ids of every body part attached to `eid`,
            in order (loopable). Empty if it has none. Includes 0/0
            indestructible zones (which are 'not alive')."""
            eid, _e = _resolve_entity(eid_token, "parts")
            return [p.id for p in match.entity_parts(eid)]
        ns["parts"] = _parts

        def _part(parent_token: Any, handle: Any) -> str:
            """part(parent, name_or_id): the id of `parent`'s body part
            matching `name_or_id` — its part_name var OR its entity id (id
            wins on a clash). Raises if there's no such part."""
            pid, _pe = _resolve_entity(parent_token, "part")
            if not isinstance(handle, str) or not handle:
                raise FormulaError("part(parent, name): name must be a non-empty string.")
            p = match.find_part(pid, handle)
            if p is None:
                raise FormulaError(
                    f"part: `{pid}` has no body part `{handle}`.")
            return p.id
        ns["part"] = _part

        def _has_part(parent_token: Any, handle: Any) -> bool:
            """has_part(parent, name_or_id): True iff `parent` has a body
            part matching name_or_id. Never raises."""
            try:
                pid, _pe = _resolve_entity(parent_token, "has_part")
            except FormulaError:
                return False
            if not isinstance(handle, str) or not handle:
                return False
            return match.find_part(pid, handle) is not None
        ns["has_part"] = _has_part

        def _spread_packet(fname: str, tags: Any, packet_tags: Any,
                           attacker: Any, source: Any,
                           quiet: Any, message: Any = None
                           ) -> Dict[str, Any]:
            who, src = _packet_defaults(attacker, source)
            return {"tags": tags, "packet_tags": packet_tags, "dealer": who,
                    "source": src, "quiet": bool(quiet),
                    "message": message}

        def _damage_part(part_token: Any, amount: Any, tags: Any = None,
                         packet_tags: Any = None, attacker: Any = _UNSET,
                         source: Any = _UNSET, quiet: Any = False,
                         message: Any = None) -> int:
            """damage_part(part, amount, tags=None, packet_tags=None,
            attacker=..., source=..., quiet=False, message=None): a damage
            packet on a
            body part (as deal_damage on it): the part's steps and writes
            (its hp stops at 0), then its share to the parent (the
            part_damage_to_main_percent_default rule, the part's
            damage_to_main_percent / to_main_cap vars, sent per
            part_damage_share_mode), then, at 0 hp, its destruction (its
            on_death; a `vital` part kills the parent); `quiet` /
            `message` as deal_damage, for the part's own line (its share
            prints the rule's line). Returns the hp
            damage the share took off the parent. A raw entity[part].hp
            write does not spill to main."""
            pid, _pe = _resolve_entity(part_token, "damage_part")
            if isinstance(amount, bool) or not isinstance(amount, (int, float)):
                raise FormulaError("damage_part(part, amount): amount must be a number.")
            to_main, _log = match.damage_part(
                pid, amount, **_spread_packet("damage_part", tags,
                                              packet_tags, attacker,
                                              source, quiet, message))
            match.surface_log(_log)
            return to_main
        ns["damage_part"] = _damage_part

        def _damage_spread(target_token: Any, total: Any, mode: Any = None,
                           fragments: Any = None, origin_x: Any = None,
                           origin_y: Any = None, radius: Any = None,
                           tags: Any = None, packet_tags: Any = None,
                           attacker: Any = _UNSET, source: Any = _UNSET,
                           quiet: Any = False, message: Any = None) -> int:
            """damage_spread(target, total, mode=None, fragments=None,
            origin_x=None, origin_y=None, radius=None, tags=None,
            packet_tags=None, attacker=..., source=..., quiet=False,
            message=None):
            distribute `total` area damage across the target's body parts,
            returning the hp damage that reached the parent. The total is
            DIVIDED among parts (each a damage packet on the part, as
            damage_part), never full to each. Modes
            (default aoe_default_mode): weighted / uniform / fragment /
            main_only — see the aoe_* rules and per-part aoe_weight var. With
            origin_x/origin_y + radius, only parts with a cell within radius
            (Chebyshev) of the origin are hit — a blast that doesn't reach the
            whole body (located + footprint-region parts; a glued part is as
            near as its body). No (eligible) parts -> full total to main; a
            blast that reaches nothing of the unit deals 0. Loop
            entities_in_area(...) per entity.
            `quiet` / `message` as deal_damage, for each part's packet."""
            tid, _te = _resolve_entity(target_token, "damage_spread")
            if isinstance(total, bool) or not isinstance(total, (int, float)):
                raise FormulaError("damage_spread(...): total must be a number.")
            m = None if mode is None else str(mode)
            f = None
            if fragments is not None:
                if isinstance(fragments, bool) or not isinstance(fragments, (int, float)):
                    raise FormulaError("damage_spread(...): fragments must be a number.")
                f = int(fragments)
            origin = None
            radius_i = None
            if origin_x is not None and origin_y is not None and radius is not None:
                origin = (_coord_int(origin_x, "damage_spread", "origin_x"),
                          _coord_int(origin_y, "damage_spread", "origin_y"))
                if isinstance(radius, bool) or not isinstance(radius, (int, float)):
                    raise FormulaError("damage_spread(...): radius must be a number.")
                radius_i = int(radius)
            to_main, _log = match.damage_spread(
                tid, int(total), m, f, origin, radius_i,
                **_spread_packet("damage_spread", tags, packet_tags,
                                 attacker, source, quiet, message))
            match.surface_log(_log)
            return to_main
        ns["damage_spread"] = _damage_spread

        def _part_of(eid_token: Any) -> str:
            """part_of(eid): the parent entity id if `eid` is a body part,
            else '' (empty string). The query analog of the `parent`
            token — usable on any entity, no raise."""
            eid, e = _resolve_entity(eid_token, "part_of")
            po = e.part_of
            return po if (po and po in match.entities) else ""
        ns["part_of"] = _part_of

        def _is_indestructible(eid_token: Any) -> bool:
            """is_indestructible(eid): True when `eid` cannot die on its own —
            its `indestructible` var, or a body part with max_hp <= 0 (a 0/0
            passthrough zone). The carve-out the built-in alive rule applies;
            handy inside a custom alive_condition."""
            eid, e = _resolve_entity(eid_token, "is_indestructible")
            return bool(match.is_indestructible(e))
        ns["is_indestructible"] = _is_indestructible

        # ---- shields / temporary-HP absorb layer -------------------------
        def _shield_tags(tags: Any) -> list:
            """Normalize a tags argument: None -> [], a CSV string -> split,
            a list -> as-is."""
            if tags is None:
                return []
            if isinstance(tags, str):
                return [t.strip() for t in tags.split(",") if t.strip()]
            if isinstance(tags, (list, tuple)):
                return [str(t) for t in tags]
            raise FormulaError("shield tags must be a string or a list.")

        def _shield_roots(e) -> list:
            ov = e.vars.get("__temp_hp_sources")
            raw = ov if (isinstance(ov, str) and ov.strip()) \
                else match.rules.get("temp_hp_sources", "shields")
            return [r.strip() for r in str(raw).split(",") if r.strip()]

        def _vars_at(d: Any, path: str) -> Any:
            cur = d
            for seg in path.split("."):
                if not isinstance(cur, dict):
                    return None
                cur = cur.get(seg)
            return cur

        def _pool_amount(pool: Any) -> float:
            if isinstance(pool, dict):
                v = pool.get("amount", 0)
            elif isinstance(pool, bool) or not isinstance(pool, (int, float)):
                return 0.0
            else:
                v = pool
            try:
                f = float(v or 0)
            except (TypeError, ValueError):
                return 0.0
            # Text such as `inf` is no amount: an infinite pool drained to
            # inf less the hit couldn't be stored, failing every hit (L33).
            return f if math.isfinite(f) else 0.0

        def _pool_priority(pool: Any) -> float:
            if isinstance(pool, dict):
                try:
                    f = float(pool.get("priority", 0) or 0)
                except (TypeError, ValueError):
                    return 0.0
                return f if math.isfinite(f) else 0.0
            return 0.0

        def _pool_matches(pool: Any, hit_tags: set) -> bool:
            # A bare-number / untagged pool absorbs any hit. A pool's
            # `tags` is a tag filter (a list = any of them, or an
            # expression: `fire and magic`); `not_tags` excludes. Mirrors
            # the modifier tag-match.
            if not isinstance(pool, dict):
                return True
            exc = _shield_tags(pool.get("not_tags"))
            if not match._record_tags_ok(pool.get("tags"), set(hit_tags)):
                return False
            if any(t in hit_tags for t in exc):
                return False
            return True

        def _gather_pools(e, hit_tags: set) -> list:
            out = []
            for root in _shield_roots(e):
                d = _vars_at(e.vars, root)
                if not isinstance(d, dict):
                    continue
                for name, pool in d.items():
                    amt = _pool_amount(pool)
                    if amt <= 0 or not _pool_matches(pool, hit_tags):
                        continue
                    out.append((root, name, pool, _pool_priority(pool), amt))
            # Highest priority absorbs first; ties by name (deterministic).
            out.sort(key=lambda t: (-t[3], name_key(t[1])))
            return out

        def _clean_num(x: float):
            return int(x) if float(x).is_integer() else float(x)

        def _absorb_damage(eid_token: Any, amount: Any, tags: Any = None):
            """absorb_damage(eid, amount, tags=None): drain `eid`'s shield /
            temp-HP POOLS (the temp_hp_sources roots) by `amount`, HIGHEST
            priority first, and return the leftover that PENETRATES to be
            applied to HP (the GM applies it: `entity[t].hp = entity[t].hp -
            absorb_damage(t, dmg)`). Pools matching the hit's `tags` absorb it
            (an untagged pool absorbs anything; a typed ward only its type); a
            pool drained to 0 is removed. Multiple named pools coexist and
            drain in order. Mutates the pool vars (firing their var hooks)."""
            eid, e = _resolve_entity(eid_token, "absorb_damage")
            try:
                remaining = float(amount)
            except (TypeError, ValueError):
                raise FormulaError("absorb_damage(...): amount must be a number.")
            if remaining <= 0:
                return _clean_num(remaining)
            hit_tags = set(_shield_tags(tags))
            for (root, name, pool, _prio, amt) in _gather_pools(e, hit_tags):
                if remaining <= 0:
                    break
                absorbed = min(remaining, amt)
                remaining -= absorbed
                new_amt = amt - absorbed
                path = root + "." + name
                if new_amt <= 0:
                    match.surface_log(e.remove_var(path))
                elif isinstance(pool, dict):
                    match.surface_log(e.write_var(path + ".amount", _clean_num(new_amt)))
                else:
                    match.surface_log(e.write_var(path, _clean_num(new_amt)))
            return _clean_num(remaining)

        def _shield_total(eid_token: Any, tags: Any = None):
            """shield_total(eid, tags=None): the total absorb available to a
            hit of `tags` (sum of matching pool amounts; no mutation). For
            display / conditions."""
            eid, e = _resolve_entity(eid_token, "shield_total")
            hit_tags = set(_shield_tags(tags))
            return _clean_num(sum(t[4] for t in _gather_pools(e, hit_tags)))

        ns["absorb_damage"] = _absorb_damage
        ns["shield_total"]  = _shield_total

        # ---- stat modifiers (derived / effective stats) ------------------
        def _norm_mod_tags(tags: Any, fname: str) -> list:
            if tags is None:
                return []
            if isinstance(tags, str):
                return [tags]
            if isinstance(tags, (list, tuple)):
                return [str(t) for t in tags]
            raise FormulaError(
                f"{fname}(...): tags must be a string or a list of strings.")

        def _mod_context(target: Any, attacker: Any, defender: Any,
                         other: Any) -> dict:
            ctx: dict = {}
            if target is not None:
                ctx["target"] = target
            if attacker is not None:
                ctx["attacker"] = attacker
            if defender is not None:
                ctx["defender"] = defender
            if other is not None:
                ctx["other"] = other
            return ctx

        def _apply_mods(entity_token: Any, stat: Any, base: Any,
                        tags: Any = None, target: Any = None,
                        attacker: Any = None, defender: Any = None,
                        other: Any = None) -> float:
            """apply_mods(entity, stat, base, tags=None, target=None,
            attacker=None, defender=None, other=None): the effective value of `base` after the
            entity's modifiers for `stat` + `tags` (the HD-style derived
            stat). Modifiers come live from statuses / a direct
            `entity.modifiers` slot / scanned containers (e.g. equipped);
            each may carry a condition / value formula that reads `self`
            (the owner) plus the context entities passed here (e.g.
            condition `entity[target].undead` for '+X vs undead'). Folds
            per the modifier_op_priority / _order rules."""
            eid, _e = _resolve_entity(entity_token, "apply_mods")
            if not isinstance(stat, str) or not stat:
                raise FormulaError("apply_mods(...): stat must be a non-empty string.")
            if isinstance(base, bool) or not isinstance(base, (int, float)):
                raise FormulaError("apply_mods(...): base must be a number.")
            try:
                return match.apply_modifiers(
                    eid, stat, base, _norm_mod_tags(tags, "apply_mods"),
                    _mod_context(target, attacker, defender, other))
            except FormulaError:
                raise
            except VTTError as ex:
                raise FormulaError(f"apply_mods(...): {ex}")
        ns["apply_mods"] = _apply_mods

        def _list_mods(entity_token: Any, stat: Any, tags: Any = None,
                       target: Any = None, attacker: Any = None,
                       defender: Any = None, other: Any = None) -> list:
            """list_mods(entity, stat, tags=None, target=None, attacker=None,
            defender=None, other=None): the active modifier records for stat+tags
            (same filtering as apply_mods, before modifier_stack_groups
            picks), for introspection / breakdowns and a GM's own fold:
            each record with every field it holds (`type`, ...), op /
            value (a number) / priority / tags / not_tags resolved, its
            `source` and its `key` in its bundle (#640).
            Mostly useful at the command layer or via len() ('is any X
            modifier active?')."""
            eid, _e = _resolve_entity(entity_token, "list_mods")
            if not isinstance(stat, str) or not stat:
                raise FormulaError("list_mods(...): stat must be a non-empty string.")
            # Every field the record holds, the known ones resolved, plus
            # its `key` (#640); the engine's own working keys stay out.
            return [{k: whole_number(v) if k in ("value", "priority") else v
                     for k, v in r.items() if not k.startswith("_")}
                    for r in match.gather_modifiers(
                        eid, stat, _norm_mod_tags(tags, "list_mods"),
                        _mod_context(target, attacker, defender, other))]
        ns["list_mods"] = _list_mods

        # ---- team-level resources ----
        def _team_get(team: Any, path: Any, default: Any = None) -> Any:
            """team_get(team, path, default=None): read a dotted path in a
            team's shared data (command points, morale, ...)."""
            if not isinstance(team, str) or not isinstance(path, str):
                raise FormulaError("team_get(team, path): team and path must be strings.")
            return match.team_get(team, path, default)
        ns["team_get"] = _team_get

        def _team_has(team: Any, path: Any) -> bool:
            """team_has(team, path): whether a team's shared data has a value
            at the dotted path."""
            if not isinstance(team, str) or not isinstance(path, str):
                raise FormulaError("team_has(team, path): team and path must be strings.")
            return match.team_has(team, path)
        ns["team_has"] = _team_has

        def _team_set(team: Any, path: Any, value: Any) -> Any:
            """team_set(team, path, value): set a team's shared value."""
            if not isinstance(team, str) or not isinstance(path, str):
                raise FormulaError("team_set(team, path, value): team and path must be strings.")
            match.team_set(team, path, value)
            # The value stored, after a clamp (#364).
            return match.team_get(team, path)
        ns["team_set"] = _team_set

        def _team_add(team: Any, path: Any, delta: Any) -> Any:
            """team_add(team, path, delta): add to a numeric team value
            (0 if absent); returns the new value."""
            if not isinstance(team, str) or not isinstance(path, str):
                raise FormulaError("team_add(team, path, delta): team and path must be strings.")
            if isinstance(delta, bool) or not isinstance(delta, (int, float)):
                raise FormulaError("team_add(...): delta must be a number.")
            return match.team_add(team, path, delta)
        ns["team_add"] = _team_add

        def _entities_with_status(name: Any) -> list:
            """entities_with_status(name): alive entities that carry the
            named status, insertion order."""
            if not isinstance(name, str):
                raise FormulaError("entities_with_status(name): name must be a string.")
            return [eid for eid, e in match.entities.items()
                    if e.is_alive and name in e.status]
        ns["entities_with_status"] = _entities_with_status

        def _entities_with_var(path: Any) -> list:
            """entities_with_var(path): alive entities for which the
            dotted vars path resolves. Lets a formula find every
            "blessed" entity without hardcoding which ones can be."""
            if not isinstance(path, str) or not path:
                raise FormulaError("entities_with_var(path): path must be a non-empty string.")
            keys = path.split(".")
            out = []
            for eid, e in match.entities.items():
                if not e.is_alive:
                    continue
                cur: Any = e.vars
                ok = True
                for k in keys:
                    if not isinstance(cur, dict) or k not in cur:
                        ok = False
                        break
                    cur = cur[k]
                if ok:
                    out.append(eid)
            return out
        ns["entities_with_var"] = _entities_with_var

        def _unit_cover(fname: str, shares: Dict[Tuple[int, int], float],
                        unit: Optional[str], thr: Any, body_mode: Any,
                        key: Callable[[Any], Any]) -> list:
            """#647: the alive units an area's cell shares reach, ordered
            by `key`, each with its body's share (area_cover_body): [eid,
            share] with cover=, the ids passing min_cover= without."""
            bm = _cover_body_mode(body_mode, fname)
            here = _cur_map().name
            scored = []
            for eid, e in match.entities.items():
                if not e.is_alive or e.is_glued_part or e.is_hidden_rider \
                        or e.map != here:
                    continue
                cells = match.entity_cells(e)
                if not cells:
                    continue
                fs = [shares.get((cx, cy), 0.0) for cx, cy in cells]
                if not any(f > 1e-9 for f in fs):
                    continue
                if bm == "max":
                    f = max(fs)
                elif bm == "sum":
                    f = sum(fs)
                else:
                    f = sum(fs) / len(fs)
                if thr is not None and not _cover_keep(f, thr):
                    continue
                if thr is None and f <= 1e-9:
                    continue
                scored.append((key(e), eid, f))
            scored.sort(key=lambda t: (t[0], name_key(t[1])))
            if unit is None:
                return [eid for _k, eid, _f in scored]
            return [[eid, _cover_value(f, unit)] for _k, eid, f in scored]

        def _shares_of(pairs: list) -> Dict[Tuple[int, int], float]:
            return {tuple(c): f for c, f in pairs}

        def _entities_in_area(x: Any, y: Any, n: Any,
                              mode: Any = "square_radius_distance",
                              cover: Any = None, min_cover: Any = None,
                              cover_body: Any = None, los: Any = None,
                              caster: Any = None) -> list:
            """entities_in_area(x, y, n, mode): coord-rooted version of
            entities_within. Returns alive entity ids whose FOOTPRINT
            comes within distance n of the POINT (x, y) (nearest covered
            cell, like entities_within measures the nearest-cell gap),
            sorted by (distance, id). Use when the area is centered on a
            tile (e.g. AOE spell impact) instead of on an entity.

            cover= (#647: True for the area_cover_unit rule, 'percent',
            'fraction') gives [eid, share] pairs: each unit's share of the
            euclidean disc cells_in_burst(x, y, n, cover=...) covers (the
            mode is ignored), its body judged by area_cover_body or
            cover_body= (body, max, sum); min_cover= (that unit, or 'any')
            keeps the units covered at least that much.

            los= / caster= (#107, as cells_in_burst): a unit counts when a
            line of that kind from the centre reaches one of its cells
            inside the area."""
            unit, thr = _cover_opts("entities_in_area", cover, min_cover,
                                    _cover_unit())
            setup = _los_setup(los, caster, "entities_in_area")
            origin = None
            if setup is not None:
                origin = (_half_coord(x, "entities_in_area", "x"),
                          _half_coord(y, "entities_in_area", "y"))
            if unit is not None or thr is not None:
                pairs = _cells_in_burst(x, y, n, cover=_RAW_COVER,
                                        limit=cell_limit, bounds=_grid())
                if setup is not None:
                    pairs = _los_apply(pairs, origin, setup,
                                       "entities_in_area")
                return _unit_cover(
                    "entities_in_area", _shares_of(pairs), unit, thr,
                    cover_body, lambda e: match.cell_entity_distance(
                        x, y, e, "euclidean"))
            # Validate x, y, mode the same way distance() does (raises on
            # bad input); then measure the footprint-aware nearest-cell gap
            # per entity so a large body partly inside the radius counts.
            _distance(x, y, x, y, mode)
            if isinstance(n, bool) or not isinstance(n, (int, float)):
                raise FormulaError(
                    f"entities_in_area(...): n (the radius) must be a number, "
                    f"got {type(n).__name__}.")
            scored = []
            here_map = _cur_map().name
            for eid, e in match.entities.items():
                if not e.is_alive or e.is_glued_part or e.is_hidden_rider \
                        or e.map != here_map:
                    continue
                d = match.cell_entity_distance(x, y, e, mode)
                if d <= n:
                    scored.append((d, eid))
            if setup is not None and scored:
                reach = set(_los_apply(
                    _cells_in_burst(x, y, n, mode, limit=cell_limit,
                                    bounds=_grid()),
                    origin, setup, "entities_in_area"))
                scored = [(d, eid) for d, eid in scored
                          if any(c in reach for c in match.entity_cells(
                              match.entities[eid]))]
            scored.sort(key=lambda t: (t[0], name_key(t[1])))
            return [eid for _, eid in scored]
        ns["entities_in_area"] = _entities_in_area

        def _entities_in_cells(cells: Any, relation: Any = None,
                               of: Any = None) -> list:
            """entities_in_cells(cells, relation=None, of=None, tag=None):
            the alive units covering any cell of a cell list (the reader for
            shapes built with cells_union / cells_minus / cells_intersect),
            each once, in the order of the first of its cells the list
            names. A cell [x, y, map] is on that map, [x, y] on the
            formula's (or map=). A large body counts if any covered cell is
            listed; glued parts and riders hidden in a vehicle are left out,
            as in the other area searches. `relation` (any / hostile / ally /
            same_team / attackable) is judged against `of`, default self;
            `tag=` keeps the units whose tags match a filter. Loopable."""
            keys = [_cell_key(c, "entities_in_cells")
                    for c in _list_arg(cells, "entities_in_cells")]
            _cell_budget(len(keys), "entities_in_cells", cell_limit)
            rel = "" if relation is None else relation
            if not isinstance(rel, str):
                raise FormulaError("entities_in_cells(...): relation must "
                                   "be a string.")
            ref = None
            if rel not in ("", "any"):
                if of is not None:
                    ref, _ = _resolve_entity(of, "entities_in_cells")
                elif ctx.target:
                    ref = ctx.target
                else:
                    raise FormulaError(
                        "entities_in_cells(...): a relation is judged "
                        "against a unit: pass of=<unit> (self is unbound "
                        "here).")
            here = _cur_map().name
            out: list = []
            seen: set = set()
            for k in keys:
                mname = k[2] if len(k) == 3 else here
                if mname not in match.maps:
                    raise FormulaError(
                        f"entities_in_cells(...): this match has no map "
                        f"named `{mname}`.")
                for eid in _by_name(match._spatial.at(match, mname, k[0],
                                                    k[1])):
                    e = match.entities.get(eid)
                    if eid in seen or e is None or not _on_board(e):
                        continue
                    if ref is not None and (eid == ref or not _relation_ok(
                            rel, ref, eid)):
                        continue
                    seen.add(eid)
                    out.append(eid)
            return out
        ns["entities_in_cells"] = _entities_in_cells

        def _corpses_within(x: Any, y: Any, n: Any,
                            mode: Any = "square_radius_distance") -> list:
            """corpses_within(x, y, n, mode='square_radius_distance'): the
            ids of the corpses on the formula's map (or map=) whose body
            comes within distance n of the cell (x, y), nearest first (ties
            by id): a corpse target range-checked, the bones a necromancer
            reaches. Loopable."""
            _distance(x, y, x, y, mode)
            if isinstance(n, bool) or not isinstance(n, (int, float)):
                raise FormulaError(
                    f"corpses_within(...): n (the radius) must be a number, "
                    f"got {type(n).__name__}.")
            mp = _cur_map()
            scored = []
            for cx, cy, cid, corpse in match.all_corpses(mp):
                d = min(_distance(x, y, fx, fy, mode)
                        for fx, fy in match.corpse_cells(cx, cy, corpse, mp))
                if d <= n:
                    scored.append((d, cid))
            scored.sort(key=lambda t: (t[0], name_key(t[1])))
            return [cid for _, cid in scored]
        ns["corpses_within"] = _corpses_within

        # Shape-rooted entity queries: the entity-returning twins of the
        # cells_in_* helpers. Each builds the shape's cells then collects
        # the alive entities standing on them.
        def _view_map(vid):
            """The map a viewer-relative query reads: the map the call names
            (map=), else the viewer's map, else the formula's map."""
            if _map_stack:
                return _map_stack[-1]
            ve = match.entities.get(vid) if vid else None
            return match.map_of(ve) if ve is not None else _cur_map()

        def _on_board(e) -> bool:
            # Glued parts and hidden riders are left out of the spatial
            # searches (reach them with parts() / riders()).
            return e.is_alive and not e.is_glued_part \
                and not e.is_hidden_rider

        def _alive_at(cellset, mp=None):
            # Footprint-aware membership: a large entity is "in" the shape
            # if ANY cell it covers is in cellset (listed once, by anchor).
            # Only units on the shape's map (the formula's map), read from
            # the unit index (the shape's cells, not every unit).
            mname = (mp or _cur_map()).name
            out = []
            for eid in match._spatial.in_cells(match, mname, cellset):
                e = match.entities[eid]
                if _on_board(e):
                    out.append((e.x, e.y, eid))
            return out

        class _Occupants:
            # The units on each cell of map `mp`, read from the unit index
            # when asked: a large entity is on EVERY cell it covers, so it's
            # "on the line" / "in the way" if any part of its body is.
            # Consumers dedupe across cells.
            __slots__ = ("mname",)

            def __init__(self, mp=None):
                self.mname = (mp or _cur_map()).name

            def get(self, cell, default=None):
                ids = [eid for eid in match._spatial.at(
                           match, self.mname, cell[0], cell[1])
                       if _on_board(match.entities[eid])]
                return ids or default

        _occupants = _Occupants

        def _search_cells(fname: str, cx1: int, cy1: int, cx2: int,
                          cy2: int, width: Any, lmp: Any) -> list:
            """#314: the cells a line search walks, near->far: the thin
            line, or with width= the strip of cells_in_line(width=)."""
            if width is None:
                return match._line_cells(cx1, cy1, cx2, cy2, mp=lmp)
            if isinstance(width, bool) or not isinstance(width, (int, float)) \
                    or not math.isfinite(width) or width <= 0:
                raise FormulaError(f"{fname}(...): width= is a number of "
                                   f"cells above 0, got {width!r}.")
            return [tuple(c) for c in _cells_in_line(
                cx1, cy1, cx2, cy2, width, limit=cell_limit,
                bounds=(lmp.grid_width, lmp.grid_height, lmp.voids))]

        def _strip_lines(fname: str, x: int, y: int) -> Any:
            """Counts the lines a strip search walks from (x, y), one per
            cell holding a unit, against sight_check_limit."""
            most = int(match.rules.get("sight_check_limit", 1000000))
            walked = [0]

            def charge(cell: Any) -> None:
                walked[0] += max(abs(cell[0] - x), abs(cell[1] - y)) + 1
                if walked[0] > most:
                    raise FormulaError(
                        f"{fname}(...): the lines of this strip walk more "
                        f"than the sight_check_limit of {most} cells.")
            return charge

        def _entities_in_line_ignorelos(x1: Any, y1: Any,
                                        x2: Any, y2: Any,
                                        width: Any = None) -> list:
            """entities_in_line_ignorelos(x1, y1, x2, y2, width=None): alive
            entity ids on the geometric line from (x1,y1) to (x2,y2),
            INCLUDING the endpoints, ordered near->far (same line walk as
            has_los, but opacity is ignored — walls don't stop the count). A
            large entity counts if any footprint cell is on the line (listed
            once, at its nearest cell). width= (#314) searches the strip
            cells_in_line(width=) covers. For the sight-aware version that
            stops at terrain and skips the shooter and target, use
            entities_on_los."""
            cx1 = _coord_int(x1, "entities_in_line_ignorelos", "x1")
            cy1 = _coord_int(y1, "entities_in_line_ignorelos", "y1")
            cx2 = _coord_int(x2, "entities_in_line_ignorelos", "x2")
            cy2 = _coord_int(y2, "entities_in_line_ignorelos", "y2")
            lmp = _cur_map()
            here = _occupants(lmp)
            out: list = []
            seen: set = set()
            for cell in _search_cells("entities_in_line_ignorelos", cx1, cy1,
                                      cx2, cy2, width, lmp):
                for eid in _by_name(here.get(cell, ())):
                    if eid not in seen:
                        seen.add(eid)
                        out.append(eid)
            return out

        def _entities_on_los(x1: Any, y1: Any, x2: Any, y2: Any,
                             viewer: Any = None, los: Any = None,
                             width: Any = None) -> list:
            """entities_on_los(x1, y1, x2, y2, viewer=None, los=None,
            width=None): alive entity ids STRICTLY BETWEEN (x1,y1) and
            (x2,y2) that the viewer has line of sight to (terrain past an
            opaque cell is cut off), ordered near->far. The endpoints (a
            shooter at the start, the target at the end) are excluded —
            these are the bodies IN THE WAY. Compose the block rule
            yourself, e.g. `for e in entities_on_los(sx,sy,tx,ty): if not
            entity[e].tiny: fail('blocked')`. viewer is for
            viewer-conditional opacity. los= (#107) cuts the line by that
            line kind instead of sight; width= (#314) searches the strip
            cells_in_line(width=) covers, each cell judged by its own line
            from the start cell."""
            cx1 = _coord_int(x1, "entities_on_los", "x1")
            cy1 = _coord_int(y1, "entities_on_los", "y1")
            cx2 = _coord_int(x2, "entities_on_los", "x2")
            cy2 = _coord_int(y2, "entities_on_los", "y2")
            vid = None if viewer is None else _eid(viewer)
            lmp = _view_map(vid)
            test = _line_test(los, vid, lmp, "entities_on_los")
            here = _occupants(lmp)
            # Exclude the shooter and target BY ID, not just their anchor
            # cells: a large shooter/target's body can extend onto the
            # in-between cells, and those aren't "in the way" of its own shot.
            endpoint_ids = set(here.get((cx1, cy1), ())) | set(here.get((cx2, cy2), ()))
            out: list = []
            seen: set = set(endpoint_ids)
            ends = ((cx1, cy1), (cx2, cy2))
            charge = _strip_lines("entities_on_los", cx1, cy1)
            for cell in [c for c in _search_cells(
                             "entities_on_los", cx1, cy1, cx2, cy2, width,
                             lmp)
                         if c not in ends]:
                ids = here.get(cell)
                if not ids or seen.issuperset(ids):
                    continue
                if width is not None:
                    charge(cell)
                if not match.has_los(vid, cx1, cy1, cell[0], cell[1], lmp,
                                     test):
                    continue
                for eid in _by_name(ids):
                    if eid not in seen:
                        seen.add(eid)
                        out.append(eid)
            return out

        def _line_test(los: Any, vid: Any, lmp: Any, fname: str) -> Any:
            """#107: a line kind's test for `los=`, or None (sight)."""
            if los is None:
                return None
            try:
                return match.line_blocker(los, vid, lmp)
            except VTTError as ex:
                raise FormulaError(f"{fname}(...): {ex}")

        def _first_opaque(x1: Any, y1: Any, x2: Any, y2: Any,
                          viewer: Any = None, los: Any = None) -> Any:
            """first_opaque(x1, y1, x2, y2, viewer=None, los=None): the
            first opaque cell strictly between the two points (near->far)
            as an (x, y) pair, or None if the line is clear of terrain. Read
            the result with coord_x / coord_y. The terrain a beam would
            strike. los= (#107) asks for the first cell of that line kind."""
            cx1 = _coord_int(x1, "first_opaque", "x1")
            cy1 = _coord_int(y1, "first_opaque", "y1")
            cx2 = _coord_int(x2, "first_opaque", "x2")
            cy2 = _coord_int(y2, "first_opaque", "y2")
            vid = None if viewer is None else _eid(viewer)
            lmp = _view_map(vid)
            return match.first_opaque(vid, cx1, cy1, cx2, cy2, lmp,
                                      _line_test(los, vid, lmp,
                                                 "first_opaque"))

        def _raycast(x1: Any, y1: Any, x2: Any, y2: Any,
                     viewer: Any = None, los: Any = None) -> Any:
            """raycast(x1, y1, x2, y2, viewer=None, los=None): the IMPACT point of a
            beam cast from (x1,y1) toward (x2,y2) — the farthest cell with
            clear sight before terrain stops it, as an (x, y) pair (read with
            coord_x / coord_y). (x2,y2) if the line is clear; the last clear
            cell before the first opaque one otherwise. The companion to
            first_opaque (which returns the blocker); raycast returns where
            the beam LANDS — for placing an effect at the point of impact.
            los= (#107) casts a line of that kind instead."""
            cx1 = _coord_int(x1, "raycast", "x1")
            cy1 = _coord_int(y1, "raycast", "y1")
            cx2 = _coord_int(x2, "raycast", "x2")
            cy2 = _coord_int(y2, "raycast", "y2")
            vid = None if viewer is None else _eid(viewer)
            lmp = _view_map(vid)
            return match.raycast(vid, cx1, cy1, cx2, cy2, lmp,
                                 _line_test(los, vid, lmp, "raycast"))

        def _entities_in_cone(x: Any, y: Any, direction: Any, length: Any,
                              half_angle: Any = None,
                              include_origin: Any = False, end: Any = None,
                              origin: Any = None, metric: Any = None,
                              caster: Any = None, cover: Any = None,
                              min_cover: Any = None,
                              cover_body: Any = None, los: Any = None) -> list:
            """entities_in_cone(x, y, direction, length, half_angle=None,
            include_origin=False, end=None, origin=None, metric=None,
            caster=None): alive entity ids inside the cone (see
            cells_in_cone, whose options it takes), sorted by (distance
            from origin, id). The cone's source body (the unit standing on
            (x, y), or caster=) is left out unless include_origin=True.
            cover= / min_cover= / cover_body= (#647) as entities_in_area,
            over the cone's exact cell shares (cells_in_cone's cover=).
            los= (#107) as cells_in_cone: a unit counts when a line of that
            kind reaches one of its cells inside the cone."""
            unit, thr = _cover_opts("entities_in_cone", cover, min_cover,
                                    _cover_unit())
            if unit is not None or thr is not None:
                kc = {"cover": _RAW_COVER}
                if caster is not None:
                    kc["caster"] = caster
                if los is not None:
                    kc["los"] = los
                pairs = _cone_call(
                    lambda **k2: _cells_in_cone(limit=cell_limit,
                                                bounds=_grid(), **k2),
                    "entities_in_cone",
                    (x, y, direction, length, half_angle, include_origin,
                     end, origin, metric), kc)
                ox = _coord_int(x, "entities_in_cone", "x")
                oy = _coord_int(y, "entities_in_cone", "y")
                return _unit_cover(
                    "entities_in_cone", _shares_of(pairs), unit, thr,
                    cover_body, lambda e: min(
                        math.hypot(fx - ox, fy - oy)
                        for fx, fy in match.entity_cells(e)))
            cells = set(_cone_call(
                lambda **k2: _cells_in_cone(limit=cell_limit, bounds=_grid(),
                                            **k2),
                "entities_in_cone",
                (x, y, direction, length, half_angle, include_origin, end,
                 origin, metric),
                dict(({"caster": caster} if caster is not None else {}),
                     **({"los": los} if los is not None else {}))))
            cx0 = _coord_int(x, "entities_in_cone", "x")
            cy0 = _coord_int(y, "entities_in_cone", "y")
            # Order by NEAREST covered cell to the origin (so a large entity
            # is ranked by its closest part, matching the nearest-cell
            # distance convention).
            scored = [
                (min(_distance(cx0, cy0, fx, fy, "euclidean_distance")
                     for fx, fy in match.entity_cells(match.entities[eid])), eid)
                for (_ex, _ey, eid) in _alive_at(cells)
            ]
            scored.sort(key=lambda t: (t[0], name_key(t[1])))
            return [eid for _, eid in scored]

        def _entities_in_rect(x1: Any, y1: Any, x2: Any, y2: Any,
                              cover: Any = None, min_cover: Any = None,
                              cover_body: Any = None) -> list:
            """entities_in_rect(x1, y1, x2, y2): alive entity ids inside the
            axis-aligned rectangle (see cells_in_rect), sorted by
            (x, y, id). cover= / min_cover= / cover_body= (#647) as
            entities_in_area: a body partly inside covers that share."""
            unit, thr = _cover_opts("entities_in_rect", cover, min_cover,
                                    _cover_unit())
            if unit is not None or thr is not None:
                pairs = _cells_in_rect(x1, y1, x2, y2, cover=_RAW_COVER,
                                       limit=cell_limit, bounds=_grid())
                return _unit_cover("entities_in_rect", _shares_of(pairs),
                                   unit, thr, cover_body,
                                   lambda e: (e.x, e.y))
            cells = set(_cells_in_rect(x1, y1, x2, y2, limit=cell_limit,
                                       bounds=_grid()))
            return [eid for (_x, _y, eid) in sorted(_alive_at(cells))]

        def _entities_in_line_until(x1: Any, y1: Any, x2: Any, y2: Any,
                                    max_targets: Any, viewer: Any = None,
                                    los: Any = None,
                                    width: Any = None) -> list:
            """entities_in_line_until(x1, y1, x2, y2, max_targets,
            viewer=None, los=None, width=None): the first `max_targets`
            alive entity ids the segment passes through, near->far,
            endpoints INCLUDED — the capped sibling of
            entities_in_line_ignorelos, for 'a shot that pierces up to N
            targets'. With a `viewer`, sight is cut at the first opaque cell
            (LOS-aware); without one, walls are ignored. los= (#107) cuts
            it at the first cell of that line kind instead. width= (#314)
            searches the strip cells_in_line(width=) covers, each cell
            judged by its own line from the start cell. A large body counts
            once, at its nearest cell. max_targets <= 0 returns []. For
            armor-limited penetration (depth varies by what it hits) loop
            entities_in_line_ignorelos / entities_on_los with your own
            accumulator instead."""
            cx1 = _coord_int(x1, "entities_in_line_until", "x1")
            cy1 = _coord_int(y1, "entities_in_line_until", "y1")
            cx2 = _coord_int(x2, "entities_in_line_until", "x2")
            cy2 = _coord_int(y2, "entities_in_line_until", "y2")
            if isinstance(max_targets, bool) or not isinstance(max_targets, (int, float)):
                raise FormulaError(
                    "entities_in_line_until(...): max_targets must be a number.")
            cap = int(max_targets)
            if cap <= 0:
                return []
            vid = None if viewer is None else _eid(viewer)
            lmp = _view_map(vid)
            test = _line_test(los, vid, lmp, "entities_in_line_until")
            here = _occupants(lmp)
            out: list = []
            seen: set = set()
            charge = _strip_lines("entities_in_line_until", cx1, cy1)
            for cell in _search_cells("entities_in_line_until", cx1, cy1,
                                      cx2, cy2, width, lmp):
                if width is not None:
                    # Only a cell holding a unit not listed yet needs a line.
                    ids = here.get(cell)
                    if not ids or seen.issuperset(ids):
                        continue
                    charge(cell)
                # With a viewer (or los=), stop the line at the first cell
                # that blocks it (a wall halts the shot); the start cell
                # never blocks. A strip judges each cell on its own line.
                if (vid is not None or test is not None) \
                        and cell != (cx1, cy1) and \
                        not match.has_los(vid, cx1, cy1, cell[0], cell[1],
                                          lmp, test):
                    if width is None:
                        break
                    continue
                for eid in _by_name(here.get(cell, ())):
                    if eid not in seen:
                        seen.add(eid)
                        out.append(eid)
                        if len(out) >= cap:
                            return out
            return out

        ns["entities_in_line_ignorelos"] = _entities_in_line_ignorelos
        ns["entities_on_los"] = _entities_on_los
        ns["entities_in_line_until"] = _entities_in_line_until
        ns["first_opaque"] = _first_opaque
        ns["raycast"] = _raycast
        ns["entities_in_cone"] = _entities_in_cone
        ns["entities_in_rect"] = _entities_in_rect

        def _clip_cells(cells: Any) -> list:
            """clip_cells(cells): the subset of an (x,y) cell list that is
            on the grid. Wrap a cells_in_* call to drop off-grid cells, e.g.
            clip_cells(cells_in_burst(x, y, 3)). An [x, y, map] cell is
            clipped to its own map and keeps its map."""
            if not isinstance(cells, (list, tuple)):
                raise FormulaError(
                    "clip_cells(...): expects a list of (x, y) cells.")
            out = []
            for c in cells:
                if not isinstance(c, (list, tuple)) or len(c) not in (2, 3):
                    raise FormulaError(
                        "clip_cells(...): each cell must be an (x, y) pair.")
                cxv = _coord_int(c[0], "clip_cells", "x")
                cyv = _coord_int(c[1], "clip_cells", "y")
                if len(c) == 3:
                    if _map_arg(c[2], "clip_cells").in_bounds(cxv, cyv):
                        out.append((cxv, cyv, c[2]))
                elif _cur_map().in_bounds(cxv, cyv):
                    out.append((cxv, cyv))
            return out
        ns["clip_cells"] = _clip_cells

        # ---- directional / facing-relative primitives -------------------
        def _facing_of(eid_t: Any) -> str:
            """facing_of(eid): the entity's current facing as a direction
            name. Bridges the facing attribute (not a var) into formulas."""
            _, e = _resolve_entity(eid_t, "facing_of")
            return getattr(e, "facing", "up")

        def _arc_default(corner_arc: Any) -> float:
            """Resolve the corner_arc argument, falling back to the
            directional_corner_arc rule when not given."""
            if corner_arc is None:
                corner_arc = match.rules.get("directional_corner_arc", 30)
            return _coerce_corner_arc(corner_arc)

        def _check_sides(sides: Any, fname: str) -> int:
            if sides not in (4, 8):
                raise FormulaError(f"{fname}(...): sides must be 4 or 8.")
            return sides

        def _relative_side(facing: Any, abs_angle: Any,
                           sides: Any = 4, corner_arc: Any = None) -> str:
            """relative_side(facing, abs_angle, sides=4, corner_arc=None):
            bucket an ABSOLUTE compass bearing into a side of an entity
            facing `facing`. sides=4 -> front/back/left_side/right_side
            (each a 90deg face); sides=8 adds the diagonal corners
            front_right_side / back_right_side / back_left_side /
            front_left_side, each spanning corner_arc degrees (default the
            directional_corner_arc rule) while the cardinal faces span
            90 - corner_arc."""
            _check_sides(sides, "relative_side")
            rel = _relative_angle(facing, abs_angle)
            return _relative_side_name(rel, sides, _arc_default(corner_arc))

        def _hitbox_mode(hitbox: Any) -> str:
            """Resolve the hitbox mode: the per-call arg if given, else the
            side_hit_hitbox_mode rule. Validates box|center."""
            if hitbox is None:
                hitbox = match.rules.get("side_hit_hitbox_mode", "box")
            hb = str(hitbox)
            if hb not in ("box", "center"):
                raise FormulaError(
                    "hitbox must be 'box' or 'center'.")
            return hb

        def _side_hit(target_t: Any, from_x: Any, from_y: Any,
                      sides: Any = 4, corner_arc: Any = None,
                      hitbox: Any = None) -> str:
            """side_hit(target, from_x, from_y, sides=4, corner_arc=None,
            hitbox=None): which facing-relative side of `target` something
            coming FROM (from_x, from_y) strikes. Reads target's facing +
            position, takes the bearing from the target toward the source, and
            buckets it (see relative_side). Source where the target faces ->
            'front'; opposite -> 'back'. The basis for directional armor /
            weakspots. For a MULTI-TILE target the bearing is aspect-corrected
            by the footprint's half-extents (hitbox='box', the default per the
            side_hit_hitbox_mode rule) so a hit along a long flank reads as a
            side; hitbox='center' uses the legacy point-bearing from the
            center. 1×1 targets are identical under both."""
            _check_sides(sides, "side_hit")
            _, e = _resolve_entity(target_t, "side_hit")
            # Footprint center (true, possibly-fractional center for even
            # sizes; 1×1 -> the anchor) so a hit's side is judged against the
            # body's middle, not its top-left anchor.
            bx, by, w, h = match.body_box(e)
            cxf = bx + (w - 1) / 2.0
            cyf = by + (h - 1) / 2.0
            fx = _num_arg(from_x, "side_hit", "from_x")
            fy = _num_arg(from_y, "side_hit", "from_y")
            if _hitbox_mode(hitbox) == "box" and (w != 1 or h != 1):
                # Box-face: aspect-correct the center->source vector by the
                # footprint half-extents, then take the bearing of the
                # NORMALIZED vector. Dividing each axis by its half-extent
                # turns the rectangle into a unit square, so the face the
                # attacker is "beyond" (front/back vs side) reflects the body's
                # width-vs-depth, not just the raw angle. Feeding the corrected
                # bearing through the same relative_angle + relative_side_name
                # pipeline keeps 4/8-way + corner_arc + any facing working.
                dx = fx - cxf
                dy = fy - cyf
                hx = w / 2.0
                hy = h / 2.0
                if dx == 0 and dy == 0:
                    ab = 0.0  # source atop the center -> treat as front
                else:
                    ab = _angle(0.0, 0.0, dx / hx, dy / hy,
                                "up", "cw", False, False)
            else:
                # Full precision (as_int=False) so corner boundaries are exact.
                ab = _angle(cxf, cyf, fx, fy, "up", "cw", False, False)
            rel = _relative_angle(getattr(e, "facing", "up"), ab)
            return _relative_side_name(rel, sides, _arc_default(corner_arc))

        def _directional_get(eid_t: Any, base_path: Any, from_x: Any,
                             from_y: Any, default: Any = None,
                             sides: Any = 4, corner_arc: Any = None,
                             hitbox: Any = None) -> Any:
            """directional_get(eid, base_path, from_x, from_y, default=None,
            sides=4, corner_arc=None, hitbox=None): compute the side of `eid`
            struck from (from_x, from_y) via side_hit, then read eid's var at
            base_path.<side>. Returns `default` when that path is missing,
            so a partial table (only some sides defined) is fine. The
            one-call form of var_get(eid, base_path + '.' + side_hit(...))."""
            if not isinstance(base_path, str) or not base_path:
                raise FormulaError(
                    "directional_get(...): base_path must be a non-empty string.")
            side = _side_hit(eid_t, from_x, from_y, sides, corner_arc, hitbox)
            full = base_path + "." + side
            if not _var_has(eid_t, full):
                return default
            return _var_get(eid_t, full)

        ns["facing_of"] = _facing_of
        ns["relative_side"] = _relative_side
        ns["side_hit"] = _side_hit
        ns["directional_get"] = _directional_get

        # ---- facing writes / map size / unit geometry -------------------
        def _set_facing(eid_t: Any, direction: Any) -> str:
            """set_facing(eid, dir): turn a unit to `dir` (any direction
            alias, or cw/ccw to rotate one step) — same rules as `!ent face`
            (diagonals need allow_diagonal_facing); its glued and region parts
            turn with it (parts_turn_with_body), and so do its riders
            (riders_turn_with_mount). Returns the new facing."""
            eid, e = _resolve_entity(eid_t, "set_facing")
            if not isinstance(direction, str):
                raise FormulaError("set_facing(eid, dir): dir must be a string.")
            try:
                d = match.set_entity_facing(e, direction)
            except VTTError as ex:
                raise FormulaError(f"set_facing: {ex}")
            engine._note_affected(eid)
            return d

        def _set_name(eid_t: Any, name: Any) -> str:
            """set_name(eid, name): give a unit the display name `name`, as
            `!ent rename` does (its id stays). Returns the name."""
            eid, e = _resolve_entity(eid_t, "set_name")
            try:
                got = match.rename_entity(e, name)
            except VTTError as ex:
                raise FormulaError(f"set_name: {ex}")
            engine._note_affected(eid)
            return got

        def _face_toward(eid_t: Any, a: Any, b: Any = None) -> str:
            """face_toward(eid, target) / face_toward(eid, x, y) /
            face_toward(eid, coord): turn a unit toward another unit's body
            centre or a cell, measured from the centre of its own body —
            the nearest of 8 directions, or the dominant axis when
            allow_diagonal_facing is off. A target at its own centre leaves
            the facing unchanged. Returns the (new) facing."""
            eid, e = _resolve_entity(eid_t, "face_toward")
            if b is None and isinstance(a, str):
                _, t = _resolve_entity(a, "face_toward")
                if t.map != e.map:
                    raise FormulaError(
                        f"face_toward: `{e.id}` and `{t.id}` are on "
                        f"different maps.")
                bx, by, tw, th = match.body_box(t)
                tx, ty = bx + (tw - 1) / 2, by + (th - 1) / 2
            elif b is None:
                cm = _coord_map(a)
                if cm is not None and cm != e.map:
                    raise FormulaError(
                        f"face_toward: `{e.id}` is on map `{e.map}`, the "
                        f"cell on `{cm}`.")
                tx = _cell_arg(_coord_x(a), "face_toward", "x")
                ty = _cell_arg(_coord_y(a), "face_toward", "y")
            else:
                tx = _cell_arg(a, "face_toward", "x")
                ty = _cell_arg(b, "face_toward", "y")
            d = match.facing_toward(e, tx, ty)
            if d is None:
                return e.facing
            match.set_entity_facing(e, d)
            engine._note_affected(eid)
            return d

        def _grid_width() -> int:
            """grid_width(): the map's width in cells."""
            return _cur_map().grid_width

        def _grid_height() -> int:
            """grid_height(): the map's height in cells."""
            return _cur_map().grid_height

        def _in_bounds(x: Any, y: Any) -> bool:
            """in_bounds(x, y): whether (x, y) is a cell on the map."""
            return _cur_map().in_bounds(_cell_arg(x, "in_bounds", "x"),
                                   _cell_arg(y, "in_bounds", "y"))

        def _entity_distance(a_t: Any, b_t: Any,
                             mode: Any = "square_radius_distance") -> Any:
            """entity_distance(a, b, mode='square_radius_distance'): the gap
            between two units' bodies — nearest cell to nearest cell, so 0
            for overlapping bodies and 1 for adjacent ones whatever their
            size. Same measure as entities_within and `!dist`. Either may be
            a cell ([x, y], a location target), so one range check serves
            a unit target and a cell target: entity_distance(self, target)
            <= source.range."""
            def end(t: Any) -> Tuple[Any, Any]:
                """(the unit, None) or (None, the cell)."""
                if _is_coord_value(t):
                    return None, t
                return _resolve_entity(t, "entity_distance")[1], None
            ea, ca = end(a_t)
            eb, cb = end(b_t)
            _distance(0, 0, 0, 0, mode)        # validates the metric name
            maps = {n for n in (
                ea.map if ea is not None else _coord_map(ca),
                eb.map if eb is not None else _coord_map(cb))
                if n is not None}
            if len(maps) > 1:
                return None                    # no distance across maps
            if ea is not None and eb is not None:
                return match.entity_gap_distance(ea, eb, mode)
            if ea is None and eb is None:
                return match._rect_gap(_coord_x(ca), _coord_y(ca), 1, 1,
                                       _coord_x(cb), _coord_y(cb), 1, 1, mode)
            c = ca if ea is None else cb
            return match.cell_entity_distance(
                _coord_x(c), _coord_y(c), eb if ea is None else ea, mode)

        def _cell_blocked(eid_t: Any, x: Any, y: Any, mode: Any = None,
                          dir: Any = None) -> bool:
            """cell_blocked(eid, x, y, mode=None, dir=None): whether the
            unit can't enter (x, y) — the tile, a zone or a corpse there
            blocks it, or the cell is off the map. Units standing there
            don't count (see cell_entity). With a mode ('walk', 'tp', 'push'
            or 'swap') a block only counts when that block_<mode> rule is
            on. dir= judges a step entering the cell that way (the block
            conditions' move_dir / from_x / from_y: one-way doors)."""
            eid, _ = _resolve_entity(eid_t, "cell_blocked")
            cx = _cell_arg(x, "cell_blocked", "x")
            cy = _cell_arg(y, "cell_blocked", "y")
            bmp = _explicit_map() or match.map_of(match.entities[eid])
            if not bmp.in_bounds(cx, cy):
                return True
            step = None
            if dir is not None:
                canon = normalize_direction(dir) if isinstance(dir, str) \
                    else None
                if canon is None:
                    raise FormulaError(f"cell_blocked(...): dir must be a "
                                       f"direction, not {dir!r}.")
                sdx, sdy = DIRECTION_VECTORS[canon]
                step = (canon, sdx, sdy)
            if mode is None:
                return match.cell_blocks(eid, cx, cy, bmp, step)
            if mode not in ("walk", "tp", "push", "swap"):
                raise FormulaError(
                    "cell_blocked(...): mode must be 'walk', 'tp', 'push' or "
                    "'swap'.")
            return match._check_block(eid, cx, cy, mode, bmp, step)

        def _cell_opaque(x: Any, y: Any, viewer: Any = None) -> bool:
            """cell_opaque(x, y, viewer=None): whether (x, y) blocks sight —
            for `viewer` when given (opacity conditions can depend on who is
            looking), else with no viewer bound."""
            cx = _cell_arg(x, "cell_opaque", "x")
            cy = _cell_arg(y, "cell_opaque", "y")
            vid = None
            if viewer is not None:
                vid, _ = _resolve_entity(viewer, "cell_opaque")
            return match.cell_opaque(vid, cx, cy, _view_map(vid))

        def _free_cell_near(x: Any, y: Any, radius: Any, eid_t: Any = None):
            """free_cell_near(x, y, radius, eid=None): the nearest cell within
            `radius` (Chebyshev rings, nearest first) where a unit could
            stand, as a coordinate (read with coord_x / coord_y), or None.
            With `eid` the unit's whole body must fit there, clear of other
            units and not movement-blocked for it; without, any empty cell."""
            cx = _cell_arg(x, "free_cell_near", "x")
            cy = _cell_arg(y, "free_cell_near", "y")
            if isinstance(radius, bool) or not isinstance(radius, int) or radius < 0:
                raise FormulaError(
                    "free_cell_near(...): radius must be a whole number >= 0.")
            _cell_budget((2 * radius + 1) ** 2, "free_cell_near", cell_limit)
            e = None
            if eid_t is not None:
                _, e = _resolve_entity(eid_t, "free_cell_near")
            return match.free_cell_near(
                cx, cy, radius, e,
                mp=_explicit_map() or (match.map_of(e) if e is not None
                                       else _cur_map()))

        def _team_members(team: Any) -> list:
            """team_members(team): ids of the alive units on `team`, in turn
            order then id order; attached body parts are left out (they act
            through their owner). Loopable."""
            if not isinstance(team, str):
                raise FormulaError("team_members(team): team must be a string.")
            out = []
            for e in match.entities_in_turn_order():
                if e.is_alive and not e.is_part and e.team == team:
                    out.append(e.id)
            seen = set(out)
            for eid, e in _by_name(match.entities.items()):
                if eid not in seen and e.is_alive and not e.is_part \
                        and e.team == team:
                    out.append(eid)
            return out

        ns["set_facing"] = _set_facing
        ns["set_name"] = _set_name
        ns["face_toward"] = _face_toward
        ns["grid_width"] = _grid_width
        ns["grid_height"] = _grid_height
        ns["in_bounds"] = _in_bounds

        def _is_void(x: Any, y: Any) -> bool:
            """is_void(x, y): whether (x, y) is a void cell of the map: in
            its rectangle, but no cell (`!map void`). in_bounds is False
            there, as off the map."""
            return _cur_map().is_void(_cell_arg(x, "is_void", "x"),
                                      _cell_arg(y, "is_void", "y"))

        def _void_cells() -> list:
            """void_cells(): the map's void cells as [x, y], by row then
            column. Loopable."""
            return [[x, y] for x, y in sorted(_cur_map().voids,
                                              key=lambda c: (c[1], c[0]))]

        def _void_edit(fname: str, x: Any, y: Any, add: bool,
                       confirm: Any) -> bool:
            mp = _cur_map()
            cx, cy = _cell_arg(x, fname, "x"), _cell_arg(y, fname, "y")
            if not mp.in_rect(cx, cy):
                raise FormulaError(f"{fname}: ({cx},{cy}) is outside the "
                                   f"{mp.size_text()} map.")
            if mp.is_void(cx, cy) == add:
                return False
            target = (mp.voids | {(cx, cy)}) if add else \
                (mp.voids - {(cx, cy)})
            try:
                _res, log = match.set_voids(mp, target, confirm=bool(confirm))
            except VTTError as ex:
                raise FormulaError(f"{fname}: {ex}")
            match.surface_log(log)
            return True

        def _void_add(x: Any, y: Any, confirm: Any = False) -> bool:
            """void_add(x, y, confirm=False): make (x, y) a void cell, as
            `!map void add` (a collapsing floor). A unit standing there
            follows map_void_occupied_mode (refuse: an error; kill: it
            dies); tile data, corpses or zone cells there, or a kill, need
            confirm=True. Returns True when the cell changed."""
            return _void_edit("void_add", x, y, True, confirm)

        def _void_remove(x: Any, y: Any) -> bool:
            """void_remove(x, y): make void cell (x, y) an ordinary empty
            cell again. Returns True when the cell changed."""
            return _void_edit("void_remove", x, y, False, False)

        ns["is_void"] = _is_void
        ns["void_cells"] = _void_cells
        ns["void_add"] = _void_add
        ns["void_remove"] = _void_remove
        ns["entity_distance"] = _entity_distance
        ns["cell_blocked"] = _cell_blocked
        ns["cell_opaque"] = _cell_opaque
        ns["free_cell_near"] = _free_cell_near
        ns["team_members"] = _team_members

        def _fits_at(eid_t: Any, x: Any, y: Any, mode: Any = "tp") -> bool:
            """fits_at(eid, x, y, mode='tp'): whether the whole unit could
            stand with its top-left cell at (x, y) (of map=, else its own
            map): every cell of its body on the map and free of other units
            (its segments and riders don't count; a located part does, it
            stays where it stands; on another map its located parts at
            their offsets too, as a cross-map move carries them), and no
            cell blocking a move of
            `mode` (tp / walk / push / swap: the block_<mode> rule and the
            block conditions; none = occupancy only). For a location
            target's target_condition ("a cell where I fit"), so a
            teleport refuses a bad cell before any cost is paid."""
            _, e = _resolve_entity(eid_t, "fits_at")
            cx = _cell_arg(x, "fits_at", "x")
            cy = _cell_arg(y, "fits_at", "y")
            if mode not in ("tp", "walk", "push", "swap", "none", None):
                raise FormulaError(
                    f"fits_at(...): mode must be tp, walk, push, swap or "
                    f"none, got {mode!r}.")
            w, h = match.entity_footprint(e)
            _cell_budget(w * h, "fits_at", cell_limit)
            return match.body_fits_at(
                e, cx, cy, None if mode in ("none", None) else mode,
                _explicit_map() or match.map_of(e))

        def _free_cells_near(x: Any, y: Any, radius: Any, eid_t: Any = None,
                             fit: Any = "body") -> list:
            """free_cells_near(x, y, radius, eid=None, fit='body'): every
            cell within `radius` (Chebyshev rings, nearest first, in
            free_cell_near's order) where a unit could stand, as a list of
            coordinates. With `eid` the unit's whole body must fit there
            (clear of other units, not movement-blocked for it) and `fit`
            says how the body relates to the searched square: body (all of
            it inside), center (its centre cell), any (one cell) or anchor
            (its top-left cell); without, the empty cells. For a choose()
            of where a summon appears, or "is there room for three?".
            Charged to formula_cell_limit. Loopable."""
            cx = _cell_arg(x, "free_cells_near", "x")
            cy = _cell_arg(y, "free_cells_near", "y")
            if isinstance(radius, bool) or not isinstance(radius, int) \
                    or radius < 0:
                raise FormulaError(
                    "free_cells_near(...): radius must be a whole number "
                    ">= 0.")
            e = None
            if eid_t is not None:
                _, e = _resolve_entity(eid_t, "free_cells_near")
            mp = _explicit_map() or (match.map_of(e) if e is not None
                                     else _cur_map())
            area = set()
            order = {}
            for r in match._ring_radii(cx, cy, radius, mp):
                for c in match._ring_cells(cx, cy, r, mp):
                    order[c] = len(order)
                    area.add(c)
            w, h = match.entity_footprint(e) if e is not None else (1, 1)
            _cell_budget(len(area) * w * h, "free_cells_near", cell_limit)
            try:
                found = match.free_anchors_in_area(area, e, str(fit),
                                                   mp=mp)
            except VTTError as ex:
                raise FormulaError(f"free_cells_near(...): {ex}")
            far = len(order)

            def rank(c):
                # An anchor outside the square (fit center / any) ranks by
                # its ring distance from the search centre.
                if c in order:
                    return (order[c],)
                return (far + max(abs(c[0] - cx), abs(c[1] - cy)),
                        c[1], c[0])
            return [[a, b] for a, b in sorted(found, key=rank)]

        def _teams() -> list:
            """teams(): the teams in play: those of living units (a body
            part counts as its body's team), in the order they first act,
            then teams known only from corpses or team data, by name. For
            "each team" loops and scoring. Loopable."""
            out: list = []
            units = list(match.entities_in_turn_order())
            ids = {e.id for e in units}
            units += [e for _i, e in _by_name(match.entities.items())
                      if _i not in ids]
            for e in units:
                if not e.is_alive:
                    continue
                t = match._root_team(e)
                if t not in (None, "") and str(t) not in out:
                    out.append(str(t))
            rest = set()
            team_var = str(match.rules.get("team_var", "team"))
            for _mp, _x, _y, _cid, corpse in match.every_corpse():
                ent = corpse.get("entity") if isinstance(corpse, dict) \
                    else None
                cv = ent.get("vars") if isinstance(ent, dict) else None
                t = cv.get(team_var) if isinstance(cv, dict) else None
                if t not in (None, ""):
                    rest.add(str(t))
            for e in match.entities.values():
                t = match._root_team(e)
                if t not in (None, ""):
                    rest.add(str(t))
            rest.update(str(t) for t in match.team_data if t)
            out.extend(_by_name(rest - set(out)))
            return out

        def _group_names() -> list:
            """group_names(): the names of the match's unit groups (`!ent
            group`), sorted. Loopable."""
            return _by_name(match.groups)

        ns["fits_at"] = _fits_at
        ns["free_cells_near"] = _free_cells_near

        def _flood_start(x: Any, y: Any, caster: Any, fname: str
                         ) -> Tuple[Any, Any, Any, Any]:
            """(map, the cell, the start cells, the caster) of a flood from
            a cell, or from a unit's whole body when x is its id."""
            cid = None
            if caster is not None:
                cid, _ = _resolve_entity(caster, fname)
            if isinstance(x, str) and y is None:
                eid, e = _resolve_entity(x, fname)
                cells = match.body_cells(e)
                return (match.map_of(e), cells[0], cells,
                        cid if cid is not None else eid)
            cx, cy = _cell_arg(x, fname, "x"), _cell_arg(y, fname, "y")
            mp = _cur_map()
            if not mp.in_bounds(cx, cy):
                raise FormulaError(f"{fname}: ({cx},{cy}) "
                                   f"{mp.off_text(cx, cy)}.")
            return mp, (cx, cy), [(cx, cy)], cid

        def _flooded(fname: str, start: Tuple[Any, Any, Any, Any],
                     **kw: Any) -> list:
            mp, at, starts, cid = start
            try:
                got = match.connected_cells(mp, at, starts, caster=cid,
                                            limit=cell_limit, what=fname,
                                            **kw)
            except VTTError as ex:
                raise FormulaError(f"{fname}(...): {ex}")
            _cell_budget(len(got), fname, cell_limit)
            return [[a, b] for a, b in got]

        def _cells_connected(x: Any, y: Any = None, same: Any = None,
                             los: Any = None, caster: Any = None,
                             edge: Any = False) -> list:
            """cells_connected(x, y, same=None, los=None, caster=None,
            edge=False, map=None): every cell that can be reached from
            (x, y) going from a cell to the four beside it (#690), nearest
            first: a lake, a room, a patch. same='template' (the default
            without los=) goes on through cells of the same tile template,
            same='tag:<filter>' through cells whose tile has the tags,
            same='data:<path>' through cells whose tile data is the same
            there. los= (as in cells_in_burst: 'sight', 'move', 'tag:...',
            'when:...', a line_kinds name) goes through what a line of that
            kind crosses, for caster=; edge=True adds the cells around it
            that stopped it (a room's walls). x may be a unit's id (y left
            out): from its whole body. Loopable."""
            start = _flood_start(x, y, caster, "cells_connected")
            if same is None and los is None:
                same = "template"
            return _flooded("cells_connected", start, same=same, los=los,
                            edge=bool(edge))
        ns["cells_connected"] = _cells_connected

        def _cells_spread(x: Any, y: Any = None, n: Any = None,
                          los: Any = "move", steps: Any = None,
                          caster: Any = None, same: Any = None) -> list:
            """cells_spread(x, y, n, los='move', steps=None, caster=None,
            same=None, map=None): the n cells nearest to (x, y) that can be
            reached through open cells (#660), nearest first: gas filling a
            corridor, a blob in the open. It goes from a cell to the four
            beside it, round corners, through what a line of kind los=
            crosses (as in cells_in_burst) and, with same=, through like
            cells (as cells_connected); a last ring too large for n is cut
            in row order. steps= caps how far it goes; n=None takes every
            cell within steps. x may be a unit's id: from its whole body,
            then n goes by name. Loopable."""
            start = _flood_start(x, y, caster, "cells_spread")
            for v, name in ((n, "n"), (steps, "steps")):
                if v is not None and (isinstance(v, bool)
                                      or not isinstance(v, int) or v < 0):
                    raise FormulaError(f"cells_spread(...): {name} must be a "
                                       f"whole number >= 0, got {v!r}.")
            if n is None and steps is None:
                raise FormulaError("cells_spread(x, y, n): n is how many "
                                   "cells it fills (or steps=, how far it "
                                   "goes).")
            return _flooded("cells_spread", start, same=same, los=los,
                            count=n, steps=steps)
        ns["cells_spread"] = _cells_spread
        ns["teams"] = _teams
        ns["group_names"] = _group_names

        def _zone_distance(eid_t: Any, zone: Any,
                           mode: Any = "square_radius_distance") -> Any:
            """zone_distance(eid, zone, mode='square_radius_distance'): how
            far the unit's body is from the nearest cell of the zone — 0
            when any of its cells is inside. None for a zone with no cells
            (e.g. a suspended aura)."""
            _, e = _resolve_entity(eid_t, "zone_distance")
            if not isinstance(zone, str) or not match.has_zone(zone):
                raise FormulaError(f"zone_distance: no zone named {zone!r}.")
            _distance(0, 0, 0, 0, mode)        # validates the metric name
            cells = match.find_zone(zone).get("cells") or ()
            if not cells or match.zone_map(zone).name != e.map:
                return None                    # empty, or on another map
            return min(match.cell_entity_distance(cx, cy, e, mode)
                       for cx, cy in cells)

        def _entities_at(x: Any, y: Any) -> list:
            """entities_at(x, y): ids of every alive unit whose body covers
            the cell — stackable ones too (cell_entity returns only the one
            that blocks it) — in turn order, then in the order added. Glued body
            parts and riders hidden inside a vehicle are left out, as in the
            other spatial queries. Loopable."""
            cx = _cell_arg(x, "entities_at", "x")
            cy = _cell_arg(y, "entities_at", "y")
            ids = [eid for eid in match._spatial.at(
                       match, _cur_map().name, cx, cy)
                   if _on_board(match.entities[eid])]
            return match.in_turn_order(ids)

        ns["zone_distance"] = _zone_distance
        ns["entities_at"] = _entities_at

        # ---- flanking / nearest body cell / sight list -------------------
        def _body_center2(e) -> Tuple[int, int]:
            """A unit's body centre in DOUBLED cell coordinates (whole
            numbers even for an even-sized body)."""
            bx, by, w, h = match.body_box(e)
            return 2 * bx + (w - 1), 2 * by + (h - 1)

        def _flank_units(fname: str, target_t: Any, a_t: Any, b_t: Any):
            _, t = _resolve_entity(target_t, fname)
            _, ea = _resolve_entity(a_t, fname)
            _, eb = _resolve_entity(b_t, fname)
            return t, ea, eb

        def _flanking_angle(target_t: Any, a_t: Any, b_t: Any,
                            min_angle: Any = None) -> bool:
            """flanking_angle(target, a, b, min_angle=None): whether a and b
            flank the target by ANGLE — seen from the centre of the target's
            body, the bearings to the centres of a's and b's bodies are at
            least min_angle degrees apart (default the flanking_min_angle
            rule; 180 = exactly opposite). For a multi-tile target the
            bearings are corrected for its shape like side_hit (the
            side_hit_hitbox_mode rule). Range is not checked."""
            t, ea, eb = _flank_units("flanking_angle", target_t, a_t, b_t)
            if min_angle is None:
                min_angle = match.rules.get("flanking_min_angle", 135)
            if isinstance(min_angle, bool) or not isinstance(
                    min_angle, (int, float)) or not 0 <= min_angle <= 180:
                raise FormulaError(
                    "flanking_angle(...): min_angle must be a number from 0 "
                    "to 180.")
            if ea.id == eb.id or t.id in (ea.id, eb.id):
                return False
            tcx, tcy = _body_center2(t)
            _bx, _by, w, h = match.body_box(t)
            box = _hitbox_mode(None) == "box"
            bearings = []
            for e in (ea, eb):
                ex, ey = _body_center2(e)
                dx, dy = float(ex - tcx), float(ey - tcy)
                if box:
                    dx, dy = dx / w, dy / h
                if dx == 0 and dy == 0:
                    return False          # an attacker at the target's centre
                bearings.append(math.degrees(math.atan2(dy, dx)))
            diff = abs(bearings[0] - bearings[1]) % 360
            diff = min(diff, 360 - diff)
            return diff >= float(min_angle) - 1e-9

        def _flanking_line(target_t: Any, a_t: Any, b_t: Any) -> bool:
            """flanking_line(target, a, b): whether a and b flank the target
            by LINE — the straight line between the centres of a's and b's
            bodies crosses the target's body through two OPPOSITE sides
            (or opposite corners), the D&D rule. A line that only clips one
            corner, or touches a single point, doesn't flank. Range is not
            checked."""
            from fractions import Fraction
            t, ea, eb = _flank_units("flanking_line", target_t, a_t, b_t)
            if ea.id == eb.id or t.id in (ea.id, eb.id):
                return False
            tx0, ty0, w, h = match.body_box(t)
            # Doubled coordinates: cell centres are even, cell edges odd.
            xmin, xmax = 2 * tx0 - 1, 2 * (tx0 + w) - 1
            ymin, ymax = 2 * ty0 - 1, 2 * (ty0 + h) - 1
            (ax, ay), (bx, by) = _body_center2(ea), _body_center2(eb)
            for px, py in ((ax, ay), (bx, by)):
                if xmin < px < xmax and ymin < py < ymax:
                    return False          # an attacker inside the body
            dx, dy = bx - ax, by - ay
            t0, t1 = Fraction(0), Fraction(1)
            for p, q in ((-dx, ax - xmin), (dx, xmax - ax),
                         (-dy, ay - ymin), (dy, ymax - ay)):
                if p == 0:
                    if q < 0:
                        return False      # parallel and outside
                    continue
                r = Fraction(q, p)
                if p < 0:
                    t0 = max(t0, r)
                else:
                    t1 = min(t1, r)
            if t0 > t1:
                return False

            def sides(tt):
                px, py = ax + tt * dx, ay + tt * dy
                return {s for s, on in (("l", px == xmin), ("r", px == xmax),
                                        ("t", py == ymin), ("b", py == ymax))
                        if on}
            s0, s1 = sides(t0), sides(t1)
            return (("l" in s0 and "r" in s1) or ("r" in s0 and "l" in s1)
                    or ("t" in s0 and "b" in s1) or ("b" in s0 and "t" in s1))

        def _flanking(target_t: Any, a_t: Any, b_t: Any,
                      mode: Any = None) -> bool:
            """flanking(target, a, b, mode=None): whether a and b flank the
            target, by the flanking_mode rule ('angle' or 'line') unless
            `mode` names one — see flanking_angle and flanking_line."""
            mode_s = str(mode if mode is not None
                         else match.rules.get("flanking_mode", "angle"))
            if mode_s == "angle":
                return _flanking_angle(target_t, a_t, b_t)
            if mode_s == "line":
                return _flanking_line(target_t, a_t, b_t)
            raise FormulaError("flanking(...): mode must be 'angle' or 'line'.")

        def _nearest_cell(eid_t: Any, a: Any, b: Any = None) -> list:
            """nearest_cell(eid, x, y) / nearest_cell(eid, coord) /
            nearest_cell(eid, other): the cell of the unit's body nearest the
            point, or nearest any cell of the other unit's body, as [x, y] —
            where a big body's breath, shot or reach starts from. Nearest is
            the straight-line distance; a tie goes to the first cell
            row by row from the top-left. A glued part has the cells of the
            body it sits on."""
            _, e = _resolve_entity(eid_t, "nearest_cell")
            if b is None and isinstance(a, str):
                _, o = _resolve_entity(a, "nearest_cell")
                if o.map != e.map:
                    return None                # no nearest cell across maps
                targets = match.body_cells(o)
            elif b is None:
                cm = _coord_map(a)
                if cm is not None and cm != e.map:
                    return None                # no nearest cell across maps
                targets = [(_cell_arg(_coord_x(a), "nearest_cell", "x"),
                            _cell_arg(_coord_y(a), "nearest_cell", "y"))]
            else:
                targets = [(_cell_arg(a, "nearest_cell", "x"),
                            _cell_arg(b, "nearest_cell", "y"))]
            best, best_d = None, None
            for cx, cy in match.body_cells(e):
                d = min((cx - tx) ** 2 + (cy - ty) ** 2 for tx, ty in targets)
                if best_d is None or d < best_d:
                    best, best_d = [cx, cy], d
            return best

        def _visible_entities(eid_t: Any, relation: Any = "") -> list:
            """visible_entities(eid, relation=''): ids of the units this unit
            sees right now — some cell of their body within its vision radius
            with a clear line from its body (range + LOS, like can_see, fog
            toggles ignored) — leaving out units the stealth rule
            (entity_visibility_condition, with the unit's team as pov_team)
            hides from its team. `relation` filters like entities_within
            (any / hostile / ally / same_team / attackable). Nearest first,
            then by id. Loopable."""
            eid, viewer = _resolve_entity(eid_t, "visible_entities")
            if not isinstance(relation, str):
                raise FormulaError(
                    "visible_entities(...): relation must be a string.")
            scored = []
            budget = [cell_limit]
            for oid, oe, _ref in _candidates(eid, relation):
                if match.unit_sees_unit(viewer, oe, budget):
                    scored.append((match.entity_gap_distance(viewer, oe), oid))
            scored.sort(key=lambda t: (t[0], name_key(t[1])))
            return [oid for _, oid in scored]

        def _area_cells(fname: str, args: tuple) -> set:
            """The on-map cells of a zone name or an x1, y1, x2, y2
            rectangle (corners in any order) — the area random_cell /
            random_free_cell pick from."""
            if len(args) == 1 and isinstance(args[0], str):
                z = match.find_zone(args[0])
                if z is None:
                    raise FormulaError(f"{fname}: no zone named {args[0]!r}.")
                if match.zone_map(args[0]) is not _cur_map():
                    return set()           # the zone lies on another map
                return {c for c in (z.get("cells") or ())
                        if _cur_map().in_bounds(*c)}
            if len(args) == 4:
                xs = sorted(_cell_arg(v, fname, "x") for v in args[0::2])
                ys = sorted(_cell_arg(v, fname, "y") for v in args[1::2])
                x1, x2 = max(xs[0], 1), min(xs[1], _cur_map().grid_width)
                y1, y2 = max(ys[0], 1), min(ys[1], _cur_map().grid_height)
                if x1 > x2 or y1 > y2:
                    return set()
                _cell_budget((x2 - x1 + 1) * (y2 - y1 + 1), fname, cell_limit)
                voids = _cur_map().voids
                return {(x, y) for y in range(y1, y2 + 1)
                        for x in range(x1, x2 + 1) if (x, y) not in voids}
            raise FormulaError(
                f"{fname}(...): give a zone name or x1, y1, x2, y2.")

        def _scatter(fname: str, args: tuple, mv: Any, pick: Any) -> Any:
            """One random pick from the cells `pick()` lists on each map the
            call names (map= a name, a list or 'all'; a zone names its own
            map), every cell across them equally likely, so a bigger map
            gets a bigger share. A cell on another map than the formula's,
            or any cell when several maps were named, is [x, y, map]."""
            if mv is None and len(args) == 1 and isinstance(args[0], str) \
                    and match.find_zone(args[0]) is not None:
                mv = match.zone_map(args[0]).name
            if mv is None:
                pool = [list(c) for c in pick()]
            else:
                chosen = _map_arg(mv, fname, many=True)
                if not isinstance(chosen, list):
                    chosen = [chosen]
                here = _default_map_name()
                pool = []
                for mp in chosen:
                    _map_stack.append(mp)
                    try:
                        cells = pick()
                    finally:
                        _map_stack.pop()
                    tag = len(chosen) > 1 or mp.name != here
                    pool += [[c[0], c[1], mp.name] if tag else [c[0], c[1]]
                             for c in cells]
            return list(_active_rng().choice(pool)) if pool else None

        def _area_words(args: tuple, zone: Any, corners: tuple) -> tuple:
            """The area of random_cell / random_free_cell given by name
            (zone=, x1=, y1=, x2=, y2=) as the positional words."""
            if zone is not None:
                return (zone,) + args
            if any(c is not None for c in corners):
                given = list(args)
                return tuple(c if c is not None else
                             (given.pop(0) if given else None)
                             for c in corners) + tuple(given)
            return args

        def _random_cell(*args: Any, map: Any = None, zone: Any = None,
                         x1: Any = None, y1: Any = None, x2: Any = None,
                         y2: Any = None) -> Any:
            """random_cell(zone) / random_cell(x1, y1, x2, y2): a random cell
            of the zone or rectangle (clipped to the map) as [x, y], or None
            when it has no cell on the map. `map=` a map name, a list of
            them or 'all' picks across those maps (each eligible cell
            equally likely), as [x, y, map]. Uses the match RNG
            (random_seed, choose() replay)."""
            args = _area_words(args, zone, (x1, y1, x2, y2))
            return _scatter("random_cell", args, map, lambda: sorted(
                _area_cells("random_cell", args), key=lambda c: (c[1], c[0])))

        def _random_free_cell(*args: Any, fit: Any = "body",
                              map: Any = None, eid: Any = None,
                              zone: Any = None, x1: Any = None,
                              y1: Any = None, x2: Any = None,
                              y2: Any = None) -> Any:
            """random_free_cell(zone[, eid], fit='body') /
            random_free_cell(x1, y1, x2, y2[, eid], fit='body'): a random spot
            in the area where the unit could stand (its whole body on the map,
            clear of other units, not blocked for it — the free_cell_near
            test), as its anchor [x, y], or None. `fit` says how a multi-tile
            body must sit in the area: 'body' (every cell inside, the
            default), 'center' (its centre cell inside), 'any' (at least one
            cell inside) or 'anchor' (its top-left cell inside). Without eid,
            a random empty cell of the area. `map=` a map name, a list of
            them or 'all' picks across those maps (each spot equally
            likely), as [x, y, map]. Uses the match RNG."""
            e = None
            args = _area_words(args, zone, (x1, y1, x2, y2))
            area_args = args
            if eid is not None:
                _, e = _resolve_entity(eid, "random_free_cell")
            elif len(args) in (2, 5):
                area_args = args[:-1]
                _, e = _resolve_entity(args[-1], "random_free_cell")
            if not isinstance(fit, str):
                raise FormulaError("random_free_cell(...): fit must be text.")

            def pick() -> list:
                area = _area_cells("random_free_cell", area_args)
                try:
                    return match.free_anchors_in_area(area, e, fit, cell_limit,
                                                      mp=_cur_map())
                except VTTError as ex:
                    raise FormulaError(f"random_free_cell(...): {ex}")
            return _scatter("random_free_cell", area_args, map, pick)

        ns["random_cell"] = _random_cell
        ns["random_free_cell"] = _random_free_cell
        ns["flanking"] = _flanking
        ns["flanking_angle"] = _flanking_angle
        ns["flanking_line"] = _flanking_line
        ns["nearest_cell"] = _nearest_cell
        ns["visible_entities"] = _visible_entities

        def _hit_location(target_t: Any, from_x: Any, from_y: Any,
                          aim: Any = None, aim_weight: Any = None,
                          aim_bonus: Any = None, mode: Any = None,
                          sides: Any = 4, corner_arc: Any = None,
                          hitbox: Any = None) -> str:
            """hit_location(target, from_x, from_y, aim=None, aim_weight=None,
            aim_bonus=None, mode=None, sides=4, corner_arc=None,
            hitbox=None): roll WHICH
            body part of `target` a hit coming FROM (from_x, from_y) lands
            on, returning the part id. Modes (default hit_location_mode rule):
            `weighted` uses each part's hit_weights.<side> (side from
            side_hit — front/back/left_side/right_side); `uniform` gives
            equal odds. `aim` (a part name or id) biases toward that part:
            its weight is multiplied by aim_weight (default the
            hit_location_aim_weight rule) and aim_bonus (default 0) is added
            — so aiming raises but doesn't guarantee, and a 0-weight side
            stays 0 unless aim_bonus lifts it. With no parts (or no part
            eligible for this side) returns the target itself (the hit lands
            on the main body). RNG is the match RNG (replay-safe)."""
            tid, _te = _resolve_entity(target_t, "hit_location")
            body = match.entity_parts(tid)
            if not body:
                return tid
            mode_s = str(mode) if mode is not None else \
                str(match.rules.get("hit_location_mode", "weighted"))
            if mode_s not in ("weighted", "uniform"):
                raise FormulaError(
                    "hit_location(...): mode must be 'weighted' or 'uniform'.")
            side = _side_hit(target_t, from_x, from_y, sides, corner_arc, hitbox)
            aim_id = None
            if aim is not None and aim != "":
                ap = match.find_part(tid, str(aim))
                if ap is None:
                    raise FormulaError(
                        f"hit_location: aim '{aim}' is not a part of '{tid}'.")
                aim_id = ap.id
            aw = (float(aim_weight) if aim_weight is not None
                  else float(match.rules.get("hit_location_aim_weight", 3)))
            ab = float(aim_bonus) if aim_bonus is not None else 0.0
            weighted: list = []
            total = 0.0
            for p in body:
                if mode_s == "uniform":
                    w = 1.0
                else:
                    table = p.vars.get("hit_weights", {})
                    try:
                        w = float(table.get(side, 0)) if isinstance(table, dict) else 0.0
                    except (TypeError, ValueError):
                        w = 0.0
                if aim_id is not None and p.id == aim_id:
                    w = w * aw + ab
                if w > 0:
                    weighted.append((p.id, w))
                    total += w
            if total <= 0:
                # Nothing exposed for this side (and no aim_bonus lifted a
                # part above 0): the hit lands on the main body.
                return tid
            r = _active_rng().random() * total
            acc = 0.0
            for pid, w in weighted:
                acc += w
                if r <= acc:
                    return pid
            return weighted[-1][0]
        ns["hit_location"] = _hit_location

        # ---- vision primitives (range / LOS) ----------------------------
        # The bare names (can_see / team_sees_cell / team_sees_entity) mean
        # range AND line-of-sight; the _rangeonly / _losonly variants isolate
        # each concept. All ignore the fog_los rule (raw geometry queries);
        # fog applies LOS via fog_los internally.
        def _tm(team: Any) -> Optional[str]:
            return None if team is None else str(team)

        def _team_sees_cell(team: Any, x: Any, y: Any) -> bool:
            """team_sees_cell(team, x, y): whether any living unit of the team
            sees the cell (range and line), whatever the fog toggles."""
            return match._team_sees(_tm(team), _cell_arg(x, "team_sees_cell", "x"), _cell_arg(y, "team_sees_cell", "y"), _cur_map(), los=True)

        def _team_sees_cell_rangeonly(team: Any, x: Any, y: Any) -> bool:
            """team_sees_cell_rangeonly(team, x, y): whether the cell is within
            any living team unit's fog_vision_radius, walls ignored."""
            return match._team_sees(_tm(team), _cell_arg(x, "team_sees_cell_rangeonly", "x"), _cell_arg(y, "team_sees_cell_rangeonly", "y"), _cur_map(), los=False)

        def _team_sees_cell_losonly(team: Any, x: Any, y: Any) -> bool:
            """team_sees_cell_losonly(team, x, y): whether any living unit of
            the team has a clear line to the cell, whatever the range."""
            return match._team_has_los(_tm(team), _cell_arg(x, "team_sees_cell_losonly", "x"), _cell_arg(y, "team_sees_cell_losonly", "y"), _cur_map())

        def _team_sees_entity(team: Any, eid_t: Any) -> bool:
            """team_sees_entity(team, eid): whether the team sees any cell of
            the unit's body (range and line)."""
            # Footprint-aware: a large target is seen if ANY of its cells is.
            return match._team_sees_entity(_tm(team), _eid(eid_t), los=True)

        def _team_sees_entity_rangeonly(team: Any, eid_t: Any) -> bool:
            """team_sees_entity_rangeonly(team, eid): whether any cell of the
            unit's body is within a team unit's fog_vision_radius, walls
            ignored."""
            return match.team_sees_entity(_tm(team), _eid(eid_t))

        def _team_sees_entity_losonly(team: Any, eid_t: Any) -> bool:
            """team_sees_entity_losonly(team, eid): whether the team has a
            clear line to any cell of the unit's body, whatever the range."""
            return match._team_has_los_entity(_tm(team), _eid(eid_t))

        def _off_map_of(eid_t: Any, fname: str) -> bool:
            """Whether the call names (map=) a map other than the unit's."""
            if not _map_stack:
                return False
            _, ue = _resolve_entity(eid_t, fname)
            return ue.map != _map_stack[-1].name

        def _can_see(eid_t: Any, x: Any, y: Any) -> bool:
            """can_see(eid, x, y): whether the unit sees the cell: in its
            fog_vision_radius and with a clear line (False across maps). The
            fog toggles don't matter."""
            if _off_map_of(eid_t, "can_see"):
                return False               # no sight across maps
            return match._entity_sees(_eid(eid_t), _cell_arg(x, "can_see", "x"), _cell_arg(y, "can_see", "y"), los=True)

        def _can_see_rangeonly(eid_t: Any, x: Any, y: Any) -> bool:
            """can_see_rangeonly(eid, x, y): whether the cell is within the
            unit's fog_vision_radius, walls ignored."""
            if _off_map_of(eid_t, "can_see_rangeonly"):
                return False               # no sight across maps
            return match.entity_can_see(_eid(eid_t), _cell_arg(x, "can_see_rangeonly", "x"), _cell_arg(y, "can_see_rangeonly", "y"))

        def _can_see_losonly(eid_t: Any, x: Any, y: Any) -> bool:
            """can_see_losonly(eid, x, y): whether the unit has a clear line to
            the cell, whatever the range."""
            if _off_map_of(eid_t, "can_see_losonly"):
                return False               # no sight across maps
            return match._entity_has_los(_eid(eid_t), _cell_arg(x, "can_see_losonly", "x"), _cell_arg(y, "can_see_losonly", "y"))

        def _has_los(x1: Any, y1: Any, x2: Any, y2: Any,
                     viewer: Any = None, los: Any = None) -> bool:
            """has_los(x1,y1,x2,y2,viewer=None,los=None): clear line of
            sight between two cells? Pass a viewer entity for
            viewer-conditional opacity (without one, such conditions read
            transparent). los= (#107: 'move', 'tag:<filter>',
            'when:<expression>' or a line_kinds name) asks whether a line
            of that kind is clear instead (the viewer is the unit it reads
            for)."""
            vid = None if viewer is None else _eid(viewer)
            ve = match.entities.get(vid) if vid else None
            if _map_stack and ve is not None and ve.map != _map_stack[-1].name:
                return False               # no sight across maps
            lmp = _view_map(vid)
            return match.has_los(vid, _cell_arg(x1, "has_los", "x1"),
                                 _cell_arg(y1, "has_los", "y1"),
                                 _cell_arg(x2, "has_los", "x2"),
                                 _cell_arg(y2, "has_los", "y2"),
                                 lmp, _line_test(los, vid, lmp, "has_los"))

        # #638: corner-to-corner lines (5e / 4e / Pathfinder cover). Points
        # are in cell units, a half (3.5) a grid line, so a cell's corners
        # are its centre +- 0.5; the walk is exact (doubled integers).
        def _pt(v: Any, fname: str, what: str) -> int:
            return int(_half_coord(v, fname, what) * 2)

        def _out_pt(d: int) -> Any:
            return d // 2 if d % 2 == 0 else d / 2

        def _segment_cells(x1: Any, y1: Any, x2: Any, y2: Any,
                           touch: Any = False) -> List[Any]:
            """segment_cells(x1, y1, x2, y2, touch=False): the cells the
            segment between two points crosses, near to far. A point may sit
            on a grid line (3.5: a cell edge, both halves a corner), so
            corner-to-corner lines are exact. With touch=True also the cells
            it only runs along (an edge) or past (a corner), not at its two
            endpoints. Cells off the map are left out."""
            f = "segment_cells"
            p0 = (_pt(x1, f, "x1"), _pt(y1, f, "y1"))
            p1 = (_pt(x2, f, "x2"), _pt(y2, f, "y2"))
            mp = _cur_map()
            _cell_budget(abs(p1[0] - p0[0]) // 2 + abs(p1[1] - p0[1]) // 2
                         + 1, f, cell_limit)
            out: List[Any] = []
            seen: set = set()
            for piece in _segment_pieces(p0[0], p0[1], p1[0], p1[1]):
                cells = [piece[1]] if piece[0] == "in" else (
                    [piece[1], piece[2]] if touch else [])
                for c in cells:
                    if c not in seen and mp.in_bounds(*c):
                        seen.add(c)
                        out.append([c[0], c[1]])
            return out

        def _cell_corners(x: Any, y: Any) -> List[Any]:
            """cell_corners(x, y): the four corners of a cell as points
            ([x - 0.5, y - 0.5], [x + 0.5, y - 0.5], [x - 0.5, y + 0.5],
            [x + 0.5, y + 0.5]), for segment_cells."""
            cx = _cell_arg(x, "cell_corners", "x")
            cy = _cell_arg(y, "cell_corners", "y")
            return [[cx + ex, cy + ey] for ey in (-0.5, 0.5)
                    for ex in (-0.5, 0.5)]

        def _corner_side(v: Any, fname: str, what: str):
            """A side of a corner query: a unit id (its body's cells, its
            id) or a cell [x, y] (that cell, no unit)."""
            if isinstance(v, (list, tuple)):
                if len(v) < 2:
                    raise FormulaError(f"{fname}(...): {what} is a unit or "
                                       f"a cell [x, y].")
                cx = _cell_arg(v[0], fname, f"{what}'s x")
                cy = _cell_arg(v[1], fname, f"{what}'s y")
                mp = (_map_arg(v[2], fname) if len(v) > 2 and v[2]
                      else _cur_map())
                return [(cx, cy)], None, mp
            eid = _eid(v)
            e = match.entities.get(eid)
            if e is None:
                raise FormulaError(f"{fname}(...): no unit `{eid}`.")
            return list(match.body_cells(e)), eid, match.map_of(e)

        def _body_corners(eid_t: Any) -> List[Any]:
            """body_corners(eid): every grid corner of the unit's body
            (each covered cell's four corners, once), row by row."""
            cells, _eid_, _mp = _corner_side(eid_t, "body_corners", "eid")
            pts = sorted({(2 * x + ex, 2 * y + ey) for x, y in cells
                          for ex in (-1, 1) for ey in (-1, 1)},
                         key=lambda c: (c[1], c[0]))
            return [[_out_pt(a), _out_pt(b)] for a, b in pts]

        def _corner_lines(a: Any, b: Any) -> List[Any]:
            """corner_lines(a, b): the 16 segments from each corner of
            cell a to each corner of cell b, as [[x1, y1], [x2, y2]] pairs
            (a and b cells [x, y] or one-cell units); a body larger than one
            cell is refused: corner_blocked judges those."""
            out = []
            ends = []
            for v, what in ((a, "a"), (b, "b")):
                cells, _i, _m = _corner_side(v, "corner_lines", what)
                if len(cells) != 1:
                    raise FormulaError(
                        f"corner_lines(...): {what} covers {len(cells)} "
                        f"cells; give one cell [x, y] (corner_blocked judges "
                        f"a whole body).")
                ends.append(cells[0])
            ca = _cell_corners(*ends[0])
            cb = _cell_corners(*ends[1])
            for p in ca:
                for q in cb:
                    out.append([p, q])
            return out

        def _corner_query(a: Any, b: Any, fname: str, field: Any,
                          units: Any):
            ca, aid, ma = _corner_side(a, fname, "a")
            cb, bid, mb = _corner_side(b, fname, "b")
            if ma is not mb:
                raise FormulaError(f"{fname}(...): a and b are on two maps.")
            if field is not None and (not isinstance(field, str)
                                      or not field):
                raise FormulaError(f"{fname}(...): field= is a tile data "
                                   f"path (text).")
            ignore = tuple(x for x in (aid, bid) if x)
            if aid:
                ignore += tuple(p.id for p in match.entity_part_subtree(aid))
            if bid:
                ignore += tuple(p.id for p in match.entity_part_subtree(bid))

            def blocks(x: int, y: int) -> bool:
                if match.cell_opaque(aid, x, y, ma):
                    return True
                if field is not None and ma.in_bounds(x, y):
                    cell = ma.tiles.get((x, y))
                    tpl = match.cell_template(ma, cell)
                    for src in (cell, tpl.data if tpl is not None else None):
                        cur: Any = src
                        for key in field.split("."):
                            cur = cur.get(key) if isinstance(cur, dict) \
                                else None
                        if cur is not None:
                            if cur:
                                return True
                            break
                if units and match.cell_occupant(x, y, ignore, ma):
                    return True
                return False

            budget = [0]

            def charge(n: int) -> None:
                budget[0] += n
                _cell_budget(budget[0], fname, cell_limit)

            return match.corner_blocked(aid, ca, cb, ma, blocks, charge)

        def _corner_blocked(a: Any, b: Any, field: Any = None,
                            units: Any = False) -> int:
            """corner_blocked(a, b, field=None, units=False): how many of
            the four lines from the best corner of a's space to the corners
            of the best square of b are blocked, 0 to 4 (the 5e cover rule:
            0 none, 1-2 half, 3 three-quarters, 4 total). a and b are units
            (their whole bodies) or cells [x, y]. A line is blocked by an
            opaque cell it crosses; one it runs along or past follows
            los_corner_mode. field= also blocks on cells whose tile data
            holds that path truthy; units=True on cells another unit
            stands in. The two bodies never block."""
            return _corner_query(a, b, "corner_blocked", field, units)[0]

        def _has_los_corners(a: Any, b: Any, need: Any = "any") -> bool:
            """has_los_corners(a, b, need='any'): sight traced corner to
            corners: 'any' = at least one of the best four lines is clear,
            'all' = all four are, a number n = at least n are (opaque cells
            only; see corner_blocked)."""
            if need == "any":
                want = 1
            elif need == "all":
                want = 4
            elif isinstance(need, int) and not isinstance(need, bool) \
                    and 0 <= need <= 4:
                want = need
            else:
                raise FormulaError("has_los_corners(...): need is 'any', "
                                   "'all' or a number 0 to 4.")
            blocked = _corner_query(a, b, "has_los_corners", None, False)[0]
            return 4 - blocked >= want

        ns["segment_cells"] = _segment_cells
        ns["cell_corners"] = _cell_corners
        ns["body_corners"] = _body_corners
        ns["corner_lines"] = _corner_lines
        ns["corner_blocked"] = _corner_blocked
        ns["has_los_corners"] = _has_los_corners

        ns["team_sees_cell"] = _team_sees_cell
        ns["team_sees_cell_rangeonly"] = _team_sees_cell_rangeonly
        ns["team_sees_cell_losonly"] = _team_sees_cell_losonly
        ns["team_sees_entity"] = _team_sees_entity
        ns["team_sees_entity_rangeonly"] = _team_sees_entity_rangeonly
        ns["team_sees_entity_losonly"] = _team_sees_entity_losonly
        ns["can_see"] = _can_see
        ns["can_see_rangeonly"] = _can_see_rangeonly
        ns["can_see_losonly"] = _can_see_losonly
        ns["has_los"] = _has_los

        # Higher-order helpers (_HOF_FUNCS). The function is a `!func` name
        # or a lambda (the validator allows one only here). Each call is a
        # loop iteration against formula_loop_limit.
        def _hof_target(fn_name: str, f: Any) -> Callable[[Any], Any]:
            if isinstance(f, str):
                if f not in (getattr(match, "formula_functions", None) or {}):
                    raise FormulaError(f"{fn_name}: no `!func` named `{f}` "
                                       f"on this match.")
                return ns[f]
            if callable(f) and getattr(f, "__name__", "") == "<lambda>":
                return f
            raise FormulaError(f"{fn_name}: the function is a `!func` name "
                               f"(text) or a lambda (`lambda u: ...`).")

        def _hof_items(fn_name: str, items: Any) -> List[Any]:
            if not isinstance(items, (list, tuple, dict)):
                raise FormulaError(f"{fn_name}: the items must be a list or a "
                                   f"dict (its keys).")
            return _each(items, limit=size_limit)

        def _map_with(items: Any, f: Any) -> List[Any]:
            """map_with(items, f): [f(x) for each x in items]; f is a `!func`
            name or `lambda x: ...`. A dict gives its keys."""
            fn = _hof_target("map_with", f)
            out = []
            for x in _hof_items("map_with", items):
                _loop_tick()
                out.append(fn(x))
            return out

        def _filter_with(items: Any, f: Any) -> List[Any]:
            """filter_with(items, f): the items x for which f(x) is truthy, in
            order; f is a `!func` name or `lambda x: ...`."""
            fn = _hof_target("filter_with", f)
            out = []
            for x in _hof_items("filter_with", items):
                _loop_tick()
                if fn(x):
                    out.append(x)
            return out

        def _sort_by(items: Any, f: Any, desc: Any = False) -> List[Any]:
            """sort_by(items, f, desc=False): the items ordered by f(x)
            (stable; desc=True for highest first); f is a `!func` name or
            `lambda x: ...`. The keys must all be numbers or all text."""
            fn = _hof_target("sort_by", f)
            keyed = []
            for x in _hof_items("sort_by", items):
                _loop_tick()
                keyed.append((fn(x), x))
            try:
                keyed.sort(key=lambda kv: kv[0], reverse=bool(desc))
            except TypeError:
                raise FormulaError("sort_by: the keys must all be numbers or "
                                   "all text.")
            return [x for _, x in keyed]

        ns["map_with"] = _map_with
        ns["filter_with"] = _filter_with
        ns["sort_by"] = _sort_by

        # #694: the last attempt()'s refusal, "" after one that went well.
        refused = [""]

        def _attempt(fn: Any, *args: Any, **kwargs: Any) -> Any:
            """attempt(fn, ...): call the function named by the text `fn`,
            a built-in or a `!func`, with the arguments that follow, and
            give what it gives: attempt('mount', self, 'cart'). When it
            refuses (a full vehicle, no free cell, a missing slot), the
            answer is None, only what this call changed is taken back and
            the program goes on; attempt_error() then says why. A mistake
            in a formula (a misspelt var, a wrong number of arguments)
            still stops the program."""
            from action import (ActionFail, ActionEngineFault, ChoiceNeeded,
                                Undoable)
            _loop_charge(1, "calls of attempt()")
            f = ns.get(fn) if isinstance(fn, str) \
                and not fn.startswith("__") else None
            own = isinstance(fn, str) and fn in funcs
            if not callable(f) or not (
                    own or fn in _MATCH_FUNC_NAMES or fn in _ALLOWED_FUNCS
                    or fn in _ACTION_BUILTINS):
                hits = near_functions(fn, set(_MATCH_FUNC_NAMES)
                                      | set(_ALLOWED_FUNCS) | set(funcs)) \
                    if isinstance(fn, str) else []
                raise _mistake(FormulaError(
                    f"attempt: no function '{fn}' (its first argument is "
                    f"the name of a built-in or a `!func`, as text)."
                    + (" Did you mean: " + ", ".join(
                        f"'{h}'" for h in hits) + "?" if hits else "")))
            if not own:
                kwargs = {documented_keyword(fn, k): v
                          for k, v in kwargs.items()}
            refused[0] = ""
            writes = own or fn in ARG_MUTATING_MATCH_FUNCS \
                or fn in _ACTION_BUILTINS
            mgr_local = getattr(match, "_runtime_mgr", None) \
                or CURRENT_WORKSPACE.get()
            if not writes or READ_ONLY_EVAL.get():
                try:
                    return f(*args, **kwargs)
                except (ActionEngineFault, ChoiceNeeded):
                    raise
                except (VTTError, ActionFail) as ex:
                    if not _refuses(ex):
                        raise
                    refused[0] = _refusal_text(ex)
                    return None
            buf = getattr(match, "_runtime_buffer", None)
            said = len(buf.out) if fn == "cmd" and buf is not None else 0
            with Undoable(match, mgr_local) as was:
                try:
                    got = f(*args, **kwargs)
                    if fn == "cmd" and buf is not None:
                        # A line the command refused answers, it doesn't
                        # raise: its reply is the refusal.
                        no = next((ln for ln in buf.out[said:]
                                   if isinstance(ln, Refusal)), None)
                        if no is not None:
                            refused[0] = str(no).removeprefix("❌").strip()
                            was.undo()
                            del buf.out[said:]
                    return got
                except (ActionEngineFault, ChoiceNeeded):
                    raise
                except (VTTError, ActionFail) as ex:
                    if not _refuses(ex):
                        raise
                    refused[0] = _refusal_text(ex)
                    was.undo()
                    return None

        def _refuses(ex: BaseException) -> bool:
            from action import ActionFail
            if isinstance(ex, ActionFail):
                return True
            return _is_refusal(ex, frozenset(
                inspect.unwrap(v).__code__ for k, v in ns.items()
                if not k.startswith("__") and k not in funcs
                and hasattr(inspect.unwrap(v) if callable(v) else v,
                            "__code__")) | frozenset(
                v.__code__ for k, v in ns.items()
                if not k.startswith("__") and k not in funcs
                and hasattr(v, "__code__")))

        def _refusal_text(ex: BaseException) -> str:
            from action import ActionFail
            if isinstance(ex, ActionFail):
                return str(ex.message)
            return str(getattr(ex, "_plain", None) or ex).split(" 💡 ")[0]

        def _attempt_error() -> str:
            """attempt_error(): why the last attempt() of this program was
            refused, "" when it went well (or none ran)."""
            return refused[0]

        ns["attempt"] = _attempt
        ns["attempt_error"] = _attempt_error

        # User-defined formula functions. Each becomes a Python callable
        # in the namespace. The callable binds its arguments to the
        # function's parameters, then runs the (lazily compiled) body
        # with the SAME ctx as the caller — so entity[self] inside a
        # function body resolves to the caller's self, making functions
        # behave like inline macros rather than isolated frames.
        #
        # `ns` is captured by reference: the closures below see the
        # fully-populated namespace at call time (including each other),
        # so functions can call sibling functions and recurse. The
        # recursion guard (self._fn_depth vs the limit rule) prevents an
        # unbounded recursive function from blowing the stack.
        funcs = getattr(match, "formula_functions", None) or {}
        limit = int(match.rules.get(
            "formula_function_recursion_limit", 64)) if match else 64
        # The `self` this namespace was built for. eval_at() (#656) runs a
        # unit's stored formula with `self` = that unit by switching
        # ctx.target for the call (every binding below reads it when
        # called); the bare names `self` / `parent` are rebound per body.
        home_self = ctx.target

        def _self_names(call_ns: Dict[str, Any]) -> None:
            if ctx.target == home_self:
                return
            call_ns["self"] = ctx.target
            e_ = match.entities.get(ctx.target) if ctx.target else None
            call_ns["parent"] = (e_.part_of or None) if e_ is not None \
                else None

        def _bind(fdef, args, kwargs) -> Dict[str, Any]:
            """The call's parameter values: positional ones in order,
            then the named ones, then the defaults (#2: `f(1, b=2)`)."""
            params = fdef.params
            defaults = getattr(fdef, "defaults", None) or {}
            if len(args) > len(params):
                most = (f"at most {len(params)}" if defaults
                        else f"{len(params)}")
                raise FormulaError(
                    f"{fdef.signature()} takes {most} argument(s), got "
                    f"{len(args)}.")
            bound = dict(zip(params, args))
            for k, v in kwargs.items():
                if k not in params:
                    raise FormulaError(
                        f"{fdef.signature()} has no parameter `{k}`.")
                if k in bound:
                    raise FormulaError(
                        f"{fdef.signature()} got `{k}` twice (by "
                        f"position and by name).")
                bound[k] = v
            missing = [p for p in params
                       if p not in bound and p not in defaults]
            if missing:
                raise FormulaError(
                    f"{fdef.signature()} needs "
                    + ", ".join(f"`{p}`" for p in missing)
                    + " (no default).")
            for p in params:
                if p not in bound:
                    bound[p] = _own_value(defaults[p])
            return bound

        def _run_body(codes: Tuple[Any, Any], bound: Dict[str, Any],
                      src: str, name: str) -> Any:
            """Run a compiled `!func` body or stored formula with its
            arguments bound; its value. The caller checked the recursion
            limit and charged the step."""
            body_code, expr_code = codes
            # Fresh per-call namespace so parameter bindings from
            # one call don't leak into siblings. Inherits all the
            # builtins / match funcs / sibling functions from ns.
            call_ns = dict(ns)
            _self_names(call_ns)
            call_ns.update(bound)
            self._fn_depth += 1
            try:
                # One dict as globals and locals (see _namespace).
                if body_code is not None:
                    exec(body_code, call_ns)
                if expr_code is None:
                    return None
                return eval(expr_code, call_ns)
            except _ReturnSignal as r:
                return r.value          # `return value` (#324)
            except FormulaError as ex:
                raise _noted(ex, _line_note(
                    ex, src, "<formula-fn>", f"in `{name}`, "))
            except Exception as ex:
                # A raw Python error or an engine refusal inside
                # the body names the body's own line too (L69: it
                # took the caller's line, or none).
                from action import (ActionFail, ActionEngineFault,
                                    ChoiceNeeded)
                if isinstance(ex, (ActionFail, ActionEngineFault,
                                   ChoiceNeeded)):
                    raise
                err = (FormulaError(str(ex))
                       if isinstance(ex, VTTError) else
                       _mistake(FormulaError(
                           f"Runtime error: {_runtime_msg(ex)}")))
                raise _noted(err, _line_note(
                    ex, src, "<formula-fn>", f"in `{name}`, ")) from ex
            finally:
                self._fn_depth -= 1

        def _check_depth(what: str) -> None:
            if self._fn_depth >= limit:
                raise FormulaError(
                    f"formula function recursion limit ({limit}) exceeded "
                    f"while calling {what} — likely an unbounded recursive "
                    f"function.")

        def _make_callable(fdef):
            def _call(*args, **kwargs):
                bound = _bind(fdef, args, kwargs)
                _check_depth(f"'{fdef.name}'")
                # A call is a step of the loop limit: a function that
                # calls itself twice doubles at every level.
                _loop_charge(1, f"calls of `{fdef.name}`")
                return _run_body(self._compile_function_body(fdef), bound,
                                 fdef.body, fdef.name)
            return _call

        for fname, fdef in funcs.items():
            # A `__` name from an older save would replace one of the
            # engine's helpers (`__read`, `__safe_add`); `!system lint`
            # reports it, and it is never bound.
            if not fname.startswith("__"):
                ns[fname] = _make_callable(fdef)

        def _formula_home(owner: Any, path: Any
                          ) -> Tuple[Any, Any, Optional[str], str, str]:
            """Where eval_at(owner, path) finds its formula: (the entry or
            _GET_MISSING, `source`, the unit `self` becomes (None = the
            caller's), the container for messages, the formula's name)."""
            import action as _act
            if not isinstance(path, str) or not path.strip(". "):
                raise FormulaError(
                    "eval_at: the path names a formula, as "
                    "'equipped.sword.to_hit' (the text stands in "
                    "equipped.sword.formulas.to_hit).")
            segs = path.split(".")
            if len(segs) > 1 and segs[-2] == FORMULAS_KEY:
                del segs[-2]            # written out in full
            if type(owner) is _ReadOnlyAttrs:
                # The `source` of a stored formula that runs inside a read,
                # handed on to another one.
                owner = object.__getattribute__(owner, "_inner")
            name, cont = segs[-1], ".".join(segs[:-1])

            def under(proxy: Any) -> Any:
                return proxy.proxy_get(f"{FORMULAS_KEY}.{name}",
                                       _GET_MISSING)
            if isinstance(owner, _act.FORMULA_OWNERS):
                src = _act.sub_source(owner, cont)
                if src is None:
                    raise FormulaError(
                        "eval_at: name the formula alone for this source "
                        "(eval_at(source, 'to_hit')); it holds no "
                        "containers.")
                return under(src), src, None, _act.source_label(src), name
            if isinstance(owner, dict):
                raise FormulaError(
                    "eval_at: the owner is a unit, a store or `source` "
                    "itself; a container inside it goes into the path: "
                    "eval_at(source, 'gem.power').")
            ref = parse_store_ref(owner)
            if ref is not None:
                token, end = _var_end(owner, "eval_at")
                full = f"{cont}.{FORMULAS_KEY}" if cont else FORMULAS_KEY
                found, d = _end_read(token, end, full)
                rec = d.get(name, _GET_MISSING) if found and isinstance(
                    d, dict) else _GET_MISSING
                src = _act.StoreSourceProxy(match, ref, cont)
                return (rec, src, None,
                        f"{token} {cont}".strip(), name)
            eid = _eid(owner)
            e = match.entities.get(eid) if isinstance(eid, str) else None
            if e is None:
                raise FormulaError(
                    f"eval_at: `{eid}` is a corpse; a stored formula runs "
                    f"for a living unit." if isinstance(eid, str)
                    and match.find_corpse(eid) is not None else
                    f"eval_at: unknown entity id '{eid}'.")
            if cont.startswith(_act.STATUS_SOURCE_PREFIX) or (
                    not cont and name.startswith(_act.STATUS_SOURCE_PREFIX)):
                sname = cont[len(_act.STATUS_SOURCE_PREFIX):]
                if not cont:
                    raise FormulaError(
                        f"eval_at: `{path}` names a status alone; add the "
                        f"formula's name (`status:burn.tick_damage`).")
                src = _act.StatusSourceProxy(e, sname)
                return under(src), src, e.id, f"{e.id} {cont}", name
            src = _act.SourceProxy(e, cont)
            return (under(src), src, e.id, f"{e.id} {cont}".strip(), name)

        def _eval_at(owner, path, *, default=_GET_MISSING, **args):
            """eval_at(owner, path, default=None, **args): run a formula
            kept in data and return its value. Formulas stand in a
            container's `formulas` dict; the path leaves that word out:
            eval_at('hero', 'equipped.sword.to_hit', target='gob')
            runs hero.equipped.sword.formulas.to_hit. `owner` is a unit, a store
            (`zone:<name>`, `team:<t>`, `map:<name>`, `match`), or `source` /
            `this_action` in an action; 'status:burn.tick_damage' names a
            status the unit holds. Inside it `self` is that unit (the
            caller's for a store or a source), `source` the container, and
            each named argument its value. An entry is a text, which takes
            any argument, or {"params": "target, bonus=0", "body": "..."}.
            With default=, a missing formula gives that value."""
            rec, src, unit, where, name = _formula_home(owner, path)
            if rec is _GET_MISSING:
                if default is not _GET_MISSING:
                    return default
                held = (src.proxy_get(FORMULAS_KEY, None) or {})
                raise FormulaError(
                    f"eval_at: `{where}` holds no formula `{name}` "
                    f"(a text under its `{FORMULAS_KEY}`)."
                    + (" It holds " + ", ".join(
                        f"`{k}`" for k in list(held)[:12]) + "."
                       if isinstance(held, dict) and held else "")
                    + (f" 💡 `{name}` stands there as a plain var: move it "
                       f"to `{FORMULAS_KEY}.{name}`."
                       if isinstance(src.proxy_get(name, None), str)
                       else ""))
            label = f"{where}.{name}"
            try:
                params, defaults, text = stored_formula(rec)
                if params is None:
                    check_formula_args(args)
                    bound = dict(args)
                else:
                    bound = _bind(FormulaFunction(name, params, text,
                                                  defaults=defaults),
                                  (), args)
            except FormulaError:
                raise
            except VTTError as ex:
                raise FormulaError(f"eval_at: formula `{label}`: {ex}")
            _check_depth(f"formula `{label}`")
            _loop_charge(1, f"runs of formula `{label}`")
            codes = self._compile_stored(text, frozenset(bound), label)
            text = normalize_body_source(text)
            if READ_ONLY_EVAL.get():
                # A read changes nothing, `source.x = ...` included.
                src = _ReadOnlyAttrs(src)
                bound = {k: (_ReadOnlyAttrs(v)
                             if hasattr(v, "proxy_get")
                             and type(v) is not _ReadOnlyAttrs else v)
                         for k, v in bound.items()}
            bound["source"] = src
            was = ctx.target
            if unit is not None:
                ctx.target = unit
            try:
                return _run_body(codes, bound, text, label)
            finally:
                ctx.target = was
        ns["eval_at"] = _eval_at

        # Coordinates are lists in formulas: every built-in function's
        # result has its tuples turned into lists, so a coordinate from
        # free_cell_near / raycast / cells_in_* equals one read back from a
        # var (stored values are lists, as a save/load makes them).
        coord_params = {}
        by_name = _COORD_PARAMS_BY_NAME
        for fname in _TUPLE_FREE_FUNCS:
            fn = ns.get(fname)
            if fn is None:
                continue
            code = getattr(fn, "__code__", fn)
            hit = by_name.get(fname)
            if hit is not None and hit[0] is code:
                params = hit[1]
            elif callable(fn):
                params = _coord_pair_params(fn)
                by_name[fname] = (code, params)
            else:
                continue
            if params is not None:
                coord_params[fname] = params
            ns[fname] = (_proxies_in if fname in _PROXY_ARG_FUNCS
                         else _cells_in if fname in _CELL_LIST_FUNCS
                         else _lists_out)(fn)
        # `map=` on the unit-less spatial functions (multi_map_design §3):
        # the call runs on that map, and a cell result names it when it
        # isn't the formula's own map.
        for fname in _MAP_ARG_FUNCS:
            ns[fname] = _with_map(fname, ns[fname],
                                  cells=fname in _MAP_CELL_RESULT_FUNCS)
        # `tag=` on the unit searches (docs/tags_design.md §2): keep the
        # units whose tags match the filter.
        for fname in _TAG_ARG_FUNCS:
            ns[fname] = _with_tag(fname, ns[fname])
        # Status-granting zones (#136): a function changing a zone's cells
        # or grants, or which units stand where, settles the grants before
        # the formula reads on (moves settle per step themselves).
        for fname in _GRANT_SETTLE_FUNCS:
            if fname in ns:
                ns[fname] = _settling(ns[fname])

        # A coordinate where a function takes an x / y pair: [x, y] (or a
        # location target) fills both slots, and the map of an [x, y, map]
        # cell (one a function returned for another map) goes to the map
        # slot of a function that has one; any other function works on one
        # map (its unit's, its zone's), and a cell on another is refused.
        def _ref_map(fname: str, params: List[str], a: List[Any],
                     k: Dict[str, Any]) -> Any:
            first = params[0] if params else ""
            if first in _UNIT_REF_PARAMS and (a or first in k):
                eid = _eid(a[0] if a else k[first])
                ue = self._match.entities.get(eid) if eid else None
                return ue.map if ue is not None else None
            if "name" in params and fname.startswith(("zone_", "cell_in_")):
                i = params.index("name")
                zn = a[i] if i < len(a) else k.get("name")
                if isinstance(zn, str):
                    zm = self._match.zone_map(zn)
                    return zm.name if zm is not None else None
            return None

        def _map_word_hint(fname: str, a: Any, params: List[str],
                           takes_map: bool) -> Optional[str]:
            """For a call that failed with a map's name among its plain
            arguments (`can_see('hero', 3, 3, 'deck')`): where a map goes."""
            for i, v in enumerate(a):
                if not isinstance(v, str) or v not in self._match.maps:
                    continue
                p = params[i] if i < len(params) else ""
                if p == "map" or p in _UNIT_REF_PARAMS:
                    continue
                if takes_map:
                    return (f"{fname}(...): `{v}` is a map; a map goes in "
                            f"map='{v}' (or a cell [x, y, '{v}']).")
                return (f"{fname}(...): `{v}` is a map, and {fname} takes "
                        f"none (it works on one map).")
            return None

        def _coord_lists(fname: str, fn: Any, params: List[str],
                         xs: List[int], takes_map: bool) -> Any:
            def _call(*a: Any, **k: Any) -> Any:
                try:
                    return _expand(*a, **k)
                except (TypeError, FormulaError):
                    hint = _map_word_hint(fname, a, params, takes_map)
                    if hint is None:
                        raise
                    raise FormulaError(hint) from None

            def _expand(*a: Any, **k: Any) -> Any:
                # #528: a cell given by keyword (`x=[3, 3]`, or a form's
                # `coord=`, which compiles to the x parameter) fills its
                # pair as a positional one does, its map judged with theirs.
                by_name = [xi for xi in xs
                           if xi + 1 < len(params) and xi >= len(a)
                           and _is_coord_value(k.get(params[xi]))
                           and params[xi + 1] not in k]
                if not by_name and not any(_is_coord_value(v) for v in a):
                    return fn(*a, **k)
                args = list(a)
                maps: List[str] = []
                pairs = False          # a cell given without a map
                for xi in xs:
                    if xi in by_name:
                        c = k[params[xi]]
                        k[params[xi]] = _coord_x(c)
                        k[params[xi + 1]] = _coord_y(c)
                    elif xi < len(args) and _is_coord_value(args[xi]):
                        c = args[xi]
                        args[xi:xi + 1] = [_coord_x(c), _coord_y(c)]
                    else:
                        if xi < len(args) or params[xi] in k:
                            pairs = True
                        continue
                    mv = _coord_map(c)
                    if mv is not None:
                        maps.append(mv)
                    else:
                        pairs = True
                if not maps:
                    return fn(*args, **k)
                named = None
                if takes_map:
                    named = k.get("map")
                    if named is None and "map" in params:
                        mi = params.index("map")
                        named = args[mi] if mi < len(args) else None
                # A cell without a map is on map= when the call names
                # one, else on the formula's own map (a cell on another
                # map carries it, _tag_cells); on neither (several maps, no
                # hook map) it goes with the others.
                if named is None:
                    own = _default_map_name()
                else:      # a map name ('view' / '@unit' resolve later)
                    own = named if isinstance(named, str) \
                        and named in self._match.maps else None
                if pairs and own is not None and own not in maps:
                    maps.append(own)
                if len(set(maps)) > 1:
                    if fname in _CROSS_MAP_NO_RELATION:
                        return _own_value(_CROSS_MAP_NO_RELATION[fname])
                    raise FormulaError(
                        f"{fname}(...): the cells name different maps "
                        f"({', '.join(dict.fromkeys(maps))}).")
                mv = maps[0]
                if takes_map:
                    if named is None:
                        if "map" in params and params.index("map") < len(args):
                            args[params.index("map")] = mv
                        else:
                            k["map"] = mv
                    if named is not None and named != mv:
                        raise FormulaError(
                            f"{fname}(...): the cell is on map `{mv}` and "
                            f"map= names `{named}`.")
                    return fn(*args, **k)
                ref = _ref_map(fname, params, args, k)
                if ref is not None and ref != mv:
                    if fname in _CROSS_MAP_NO_RELATION:
                        return _own_value(_CROSS_MAP_NO_RELATION[fname])
                    raise FormulaError(
                        f"{fname}(...): the cell is on map `{mv}`, and "
                        f"{fname} works on map `{ref}`.")
                return fn(*args, **k)
            _call.__name__ = getattr(fn, "__name__", fname)
            _call.__doc__ = getattr(fn, "__doc__", None)
            _call.__wrapped__ = fn
            return _call

        # #641: a call naming no metric reads default_distance_metric.
        dm = str(self._match.rules.get("default_distance_metric",
                                       "square_radius") or "square_radius")

        def _dm(fn: Any, pos: int) -> Any:
            def w(*a: Any, **k: Any) -> Any:
                if "mode" in k:
                    if k["mode"] is None:
                        k["mode"] = dm
                elif len(a) > pos:
                    if a[pos] is None:
                        a = a[:pos] + (dm,) + a[pos + 1:]
                else:
                    k["mode"] = dm
                return fn(*a, **k)
            w.__name__ = getattr(fn, "__name__", "f")
            w.__doc__ = getattr(fn, "__doc__", None)
            w.__wrapped__ = fn
            return w
        for _n, _pos in (("distance", 4), ("cells_in_burst", 3),
                         ("entities_within", 2), ("nearest_entity", 2),
                         ("entities_in_area", 3), ("corpses_within", 3),
                         ("entity_distance", 2), ("zone_distance", 2),
                         ("chain_targets", 4)):
            if _n in ns:
                ns[_n] = _dm(ns[_n], _pos)
        for fname, params in coord_params.items():
            xs = _coord_x_slots(params)
            ns[fname] = _coord_lists(
                fname, ns[fname], params, xs,
                "map" in params or fname in _MAP_ARG_FUNCS)
        why = READ_ONLY_EVAL.get()
        if why:
            _read_only_namespace(ns, why)
        return ns

    def _compile_function_body(self, fdef):
        """Compile (and cache on the FormulaFunction) the body of a
        user-defined function into (body_code, trailing_expr_code).

        Mirrors eval_program's split: leading statements compile to an
        exec code object (or None if the body is a single expression),
        and a trailing expression compiles to an eval code object whose
        value is the function's return value (or None if the body has
        no trailing expression).

        Validation uses the current match's function names as
        known_funcs (so a body may call sibling functions / recurse)
        plus the function's own parameters as known_params (so the
        parameters are legal identifiers inside the body).
        """
        cached = getattr(fdef, "_compiled", None)
        if cached is not None:
            return cached
        try:
            return self._compile_function_body_impl(fdef)
        except FormulaError as e:
            raise _hinted(e, fdef.body, "exec", self._match)

    def _compile_function_body_impl(self, fdef):
        compiled = self._compile_body(
            fdef.body, frozenset(fdef.params),
            f"function '{fdef.name}' body syntax error: ")
        try:
            fdef._compiled = compiled
        except Exception:
            # FormulaFunction should always allow the attribute; if a
            # caller passes a different shape, just skip caching.
            pass
        return compiled

    def _compile_stored(self, src: str, names: "frozenset[str]",
                        label: str) -> Tuple[Any, Any]:
        """The compiled (statements, trailing expression) of a formula
        kept in data (#656), its arguments' `names` and `source` read by
        attribute as in an action. Cached for the process by its text, the
        names and the functions it may call."""
        key = (src, names, self._known_funcs())
        got = _STORED_CODE.get(key)
        if got is not None:
            return got
        roots = names | {"source"}
        try:
            got = self._compile_body(src, roots,
                                     f"formula `{label}`: syntax error: ",
                                     attr_roots=roots)
        except FormulaError as e:
            err = _hinted(e, src, "exec", self._match)
            text = str(err)
            raise FormulaError(text if f"`{label}`" in text
                               else f"formula `{label}`: {text}")
        if len(_STORED_CODE) >= _STORED_CODE_MAX:
            _STORED_CODE.clear()
        _STORED_CODE[key] = got
        return got

    def _compile_body(self, src: str, known_params: "frozenset[str]",
                      syntax: str, attr_roots: "frozenset[str]" = frozenset()
                      ) -> Tuple[Any, Any]:
        """A body compiled into (statements, trailing expression); either
        is None when the body has none (see _compile_function_body).
        `syntax` leads a syntax error's message."""
        known_funcs = self._known_funcs()
        try:
            full = parse_formula(normalize_body_source(src))
        except SyntaxError as e:
            raise FormulaError(f"{syntax}{e.msg}")
        _refuse_engine_names(full)
        # The body's locals live in its call's own namespace (a fresh
        # copy per call), so a function's `x = ...` never reaches its
        # caller.
        known_params = known_params | _collect_program_locals(
            full, known_funcs)
        trailing_expr = None
        if full.body and isinstance(full.body[-1], ast.Expr):
            trailing_expr = full.body.pop().value
        # Pass known_params so the transformer treats parameter names used
        # as entity[<param>] indices as dynamic runtime values, not
        # literal ids.
        full = _EntityAccessTransformer(known_params, locals_ok=True,
                                        attr_roots=attr_roots).visit(full)
        ast.fix_missing_locations(full)
        _validate_tree(full, known_funcs=known_funcs,
                       known_params=known_params)
        body_code = None
        expr_code = None
        if trailing_expr is None and full.body \
                and isinstance(full.body[-1], ast.If):
            # A body ending on an if / elif / else returns the trailing
            # value of the branch that ran (Y5: it returned None, and every
            # caller took its false branch). The rewrite runs after the
            # checks, so its engine name passes them.
            _branch_results(full.body[-1])
            full.body.insert(0, ast.Assign(
                targets=[ast.Name(id=_FN_RESULT, ctx=ast.Store())],
                value=ast.Constant(value=None)))
            ast.fix_missing_locations(full)
            expr_code = compile(ast.fix_missing_locations(ast.Expression(
                body=ast.Name(id=_FN_RESULT, ctx=ast.Load()))),
                "<formula-fn>", "eval")
        if full.body:
            body_code = compile(_guard_arith(full), "<formula-fn>", "exec")
        if trailing_expr is not None:
            expr_tree = ast.Expression(body=trailing_expr)
            expr_tree = _EntityAccessTransformer(
                known_params, attr_roots=attr_roots).visit(expr_tree)
            ast.fix_missing_locations(expr_tree)
            _validate_tree(expr_tree, known_funcs=known_funcs,
                           known_params=known_params)
            expr_code = compile(_guard_arith(expr_tree), "<formula-fn>", "eval")
        return body_code, expr_code

    @staticmethod
    def _prepare(
        src: str, mode: str,
        known_funcs: "frozenset[str]" = frozenset(),
        known_params: "frozenset[str]" = frozenset(),
        action_mode: bool = False,
        attr_roots: "frozenset[str]" = frozenset(),
    ) -> ast.AST:
        try:
            return FormulaEngine._prepare_impl(
                src, mode, known_funcs, known_params, action_mode,
                attr_roots)
        except FormulaError as e:
            raise _hinted(e, src, "action" if action_mode else mode)

    @staticmethod
    def _prepare_impl(src: str, mode: str, known_funcs: "frozenset[str]",
                      known_params: "frozenset[str]", action_mode: bool,
                      attr_roots: "frozenset[str]") -> ast.AST:
        # A formula read out of a unit's or a definition's data holds the
        # line breaks as they were typed in chat (two characters).
        src = normalize_body_source(src)
        try:
            tree = parse_formula(src, mode)
        except SyntaxError as e:
            if mode == "eval" and _RETURN_WORD.search(src):
                raise FormulaError(_RETURN_IN_EXPRESSION)
            raise FormulaError(_syntax_error_text(e, src))
        # In action mode every bare-name Assign target becomes an
        # implicit local; pre-collect them all so the validator allows
        # forward references (e.g. `x = x + 1` at line 1 — Python
        # exec will UnboundLocalError if x is never assigned before
        # that point, but the validator accepts the static program).
        _refuse_engine_names(tree)
        program = mode == "exec"
        # A program's locals; an expression's `:=` names (#431).
        known_params = known_params | _collect_program_locals(
            tree, known_funcs, action_mode)
        tree = _EntityAccessTransformer(
            known_params, action_mode=action_mode, locals_ok=program,
            attr_roots=attr_roots,
        ).visit(tree)
        ast.fix_missing_locations(tree)
        _validate_tree(
            tree, known_funcs=known_funcs, known_params=known_params,
            action_mode=action_mode,
        )
        return tree

    def _known_funcs(self) -> "frozenset[str]":
        """The set of user-defined function names callable on this match.
        Empty when the match has no formula functions (or isn't set)."""
        funcs = getattr(self._match, "formula_functions", None)
        if not funcs:
            return frozenset()
        return frozenset(funcs.keys())

    def eval_expression(self, src: str, ctx: EvalCtx, *,
                        attr_bindings: Optional[Dict[str, Any]] = None,
                        writes: bool = False,
                        ) -> Any:
        """Evaluate an expression. `attr_bindings` binds names read by
        attribute (`source.cooldown`): a reaction's condition reads its
        container as its halves do (Y7). An expression only reads (L67):
        a function that changes the match, a var write, and everything a
        `!func` it calls would change are refused (READ_ONLY_EVAL), unless
        `writes` (the engine's own calls of a writer, a host's command
        built on one)."""
        if writes or READ_ONLY_EVAL.get():
            return self._eval_expression(src, ctx, attr_bindings)
        token = READ_ONLY_EVAL.set(EXPRESSION_READ)
        try:
            return self._eval_expression(src, ctx, attr_bindings)
        finally:
            READ_ONLY_EVAL.reset(token)

    def _eval_expression(self, src: str, ctx: EvalCtx,
                         attr_bindings: Optional[Dict[str, Any]]) -> Any:
        # Fresh per-evaluation accounting so the !eval / passive-runner
        # caller sees only what THIS formula touched. eval_expression /
        # eval_program are the two entry points, so resetting here (vs.
        # in __init__) means a single FormulaEngine instance can be
        # re-used across multiple evals if a future caller wants.
        if ctx.match is None:
            ctx.match = self._match  # enable `parent`-token resolution
        self._reset_affected()
        roots = frozenset(attr_bindings or ())
        tree = self._prepare(src, "eval", known_funcs=self._known_funcs(),
                             known_params=roots, attr_roots=roots)
        code = compile(_guard_arith(tree), "<formula>", "eval")
        ns = self._namespace(ctx)
        if attr_bindings:
            ns.update(attr_bindings)
        try:
            return eval(code, ns)
        except FormulaError as e:
            raise _no_unit_hint(e)
        except Exception as e:
            # Action-system exceptions (ActionFail / ActionEngineFault)
            # propagate unwrapped — they carry user-visible messages the
            # runner uses to decide rollback vs surface vs branch, and
            # wrapping them as "Runtime error: ..." would hide that
            # signal from the action runner above us.
            from action import ActionFail, ActionEngineFault, ChoiceNeeded
            if isinstance(e, (ActionFail, ActionEngineFault, ChoiceNeeded)):
                raise
            if isinstance(e, VTTError):
                # The engine refused something (an entity not found, a cell
                # occupied, a budget exceeded) and its message says what.
                # "Runtime error:" is kept for raw Python errors.
                raise FormulaError(str(e))
            raise _hinted(FormulaError(f"Runtime error: {_runtime_msg(e)}"),
                          src, "eval", self._match)

    def _returned(self, value: Any, action_mode: bool) -> Any:
        """A program's `return value` (#324). An action, a reaction half
        and a damage step (action mode) don't read a value: one given
        there is noted with a ⚠️."""
        if action_mode and value is not None and self._match is not None:
            self._match.surface_log([
                "⚠️ `return <value>` in an action, a reaction half or a "
                "damage step ends it; the value isn't used there (`return` "
                "alone ends it, `return fail` fails it)."])
        return value

    def _ready(self, tree: ast.AST, ns: Dict[str, Any]) -> ast.AST:
        """A validated program's tree, ready to compile (`!eval show` notes
        the values its last statement computes, #695)."""
        tree = _guard_arith(tree)
        return tree if self.working is None else self.working.wrap(tree, ns)

    def eval_program(self, src: str, ctx: EvalCtx,
                     *, action_mode: bool = False, **kw: Any) -> Any:
        """eval_program_impl with ACTION_PROGRAM set to whether the program
        is an action's (a body, a half, a damage step): a use_action it
        makes is judged as the action's (#308), one from a passive or a
        hook the action set off as theirs."""
        from action import ActionEngineFault
        token = ACTION_PROGRAM.set(action_mode)
        try:
            return self._eval_program_impl(src, ctx, action_mode=action_mode,
                                           **kw)
        except ActionEngineFault as ef:
            # action_recursion_limit: up to the action whose program this
            # is; a passive, hook or `!eval` that asked for one action too
            # many fails as a formula does.
            if action_mode:
                raise
            raise FormulaError(ef.message)
        finally:
            ACTION_PROGRAM.reset(token)

    def _eval_program_impl(self, src: str, ctx: EvalCtx,
                     *, action_mode: bool = False,
                     action_bindings: Optional[Dict[str, Any]] = None,
                     locals_out: Optional[Dict[str, Any]] = None,
                     locals_in: Optional[Dict[str, Any]] = None,
                     attr_roots: "frozenset[str]" = frozenset()) -> Any:
        """Run statements; if the source ends with an expression, return its value.

        locals_out       filled with the program's locals once its
                         statements ran (an action's say_format reads
                         them, #215).

        action_mode      enables the action body language (cmd/fail/
                         source/args/target bindings, bare-name local
                         assignments, looping over `target`). The
                         caller MUST supply the matching values via
                         action_bindings.
        action_bindings  dict merged into the eval namespace AFTER
                         _namespace(ctx) — so it can override the
                         engine's default `cmd`/`fail` stubs with
                         action-aware ones, and inject
                         source/args/target proxies."""
        if ctx.match is None:
            ctx.match = self._match  # enable `parent`-token resolution
        self._reset_affected()
        src = normalize_body_source(src)
        prog = "action" if action_mode else "exec"      # for the hints
        try:
            full = parse_formula(src)
        except SyntaxError as e:
            raise _hinted(FormulaError(_syntax_error_text(e, src)), src,
                          "exec", self._match)
        try:
            _refuse_engine_names(full)

            known = self._known_funcs()
            trailing_expr = None
            if full.body and isinstance(full.body[-1], ast.Expr):
                trailing_expr = full.body.pop().value

            # Every program binds bare-name locals (actions always did). The
            # trailing-expr branch parses the trailing piece separately below;
            # collect locals from THAT too so a body whose trailing expr
            # references an earlier-assigned local validates.
            full_locals = _collect_program_locals(full, known, action_mode)
            if trailing_expr is not None:
                full_locals = full_locals | _collect_program_locals(
                    ast.Expression(body=trailing_expr), known, action_mode)
            # Locals given before the program runs (an action's body starts
            # with its `prepare`'s locals, #36): readable from the first line.
            preset = {k: v for k, v in (locals_in or {}).items()
                      if isinstance(k, str) and k.isidentifier()
                      and not k.startswith("__")}
            full_locals = full_locals | frozenset(preset)

            full = _EntityAccessTransformer(
                full_locals | attr_roots, action_mode=action_mode,
                locals_ok=True, attr_roots=attr_roots,
            ).visit(full)
            ast.fix_missing_locations(full)
            _validate_tree(
                full, known_funcs=known,
                known_params=full_locals | attr_roots,
                action_mode=action_mode,
            )
        except FormulaError as e:
            raise _hinted(e, src, prog, self._match)

        ns = self._namespace(ctx)
        if action_bindings:
            ns.update(action_bindings)
            for k in ("fail", *_CHOICE_FUNCS):
                if k in action_bindings:
                    ns[k] = _with_fields(k, ns[k], ns["__fill_text"])
        for k, v in preset.items():
            if k not in ns or k in full_locals:
                ns[k] = v
        returned = False
        try:
            try:
                if full.body:
                    exec(compile(self._ready(full, ns), "<formula>", "exec"),
                         ns)
            except _ReturnSignal as r:
                # `return value` (#324) ends the program with that value.
                returned, ret_value = True, r.value
            if locals_out is not None:
                locals_out.clear()
                locals_out.update({k: ns[k] for k in full_locals
                                   if k in ns and k not in _TEXT_TMPS})
            if returned:
                return self._returned(ret_value, action_mode)
            if trailing_expr is None:
                return None
            expr_tree = ast.Expression(body=trailing_expr)
            expr_tree = _EntityAccessTransformer(
                full_locals | attr_roots, action_mode=action_mode,
                attr_roots=attr_roots,
            ).visit(expr_tree)
            ast.fix_missing_locations(expr_tree)
            _validate_tree(
                expr_tree, known_funcs=known,
                known_params=full_locals | attr_roots,
                action_mode=action_mode,
            )
            try:
                return eval(compile(self._ready(expr_tree, ns), "<formula>",
                                    "eval"), ns)
            except _ReturnSignal as r:
                return self._returned(r.value, action_mode)
        except FormulaError as e:
            raise _noted(_hinted(e, src, prog, self._match),
                         _line_note(e, src, "<formula>"))
        except Exception as e:
            # Action-system exceptions (ActionFail / ActionEngineFault)
            # propagate unwrapped — they carry user-visible messages the
            # runner uses to decide rollback vs surface vs branch, and
            # wrapping them as "Runtime error: ..." would hide that
            # signal from the action runner above us.
            from action import ActionFail, ActionEngineFault, ChoiceNeeded
            if isinstance(e, (ActionFail, ActionEngineFault, ChoiceNeeded)):
                raise
            note = _line_note(e, src, "<formula>")
            if isinstance(e, VTTError):
                # The engine refused something (an entity not found, a cell
                # occupied, a budget exceeded) and its message says what.
                # "Runtime error:" is kept for raw Python errors.
                raise _noted(FormulaError(str(e)), note)
            name = getattr(e, "name", None)
            if isinstance(e, NameError) and name in full_locals:
                # A name assigned anywhere in a program is its local from
                # the first line, entity[<name>] included.
                unit = (f" `entity[{name}]` reads this local too; write "
                        f"entity['{name}'] for the unit `{name}`."
                        if self._match is not None
                        and name in self._match.entities else "")
                raise _noted(FormulaError(
                    f"`{name}` is used before it is assigned (it is a "
                    f"local of this formula).{unit}"), note)
            raise _noted(_hinted(
                FormulaError(f"Runtime error: {_runtime_msg(e)}"), src,
                prog, self._match), note)


# --- arg-token resolution ($(...) substitution) -----------------------------

_QUOTED_RE = re.compile(r'^\s*\$\(\s*"(?P<body>.*)"\s*\)\s*$', flags=re.DOTALL)
_BARE_RE   = re.compile(r'^\s*\$\((?P<body>.*)\)\s*$',           flags=re.DOTALL)


def _dollar_spans(token: str) -> List[Tuple[int, int]]:
    """The `$(...)` pieces of a word, as (start, end) spans: each `$(` to
    its matching `)`, parentheses inside quotes ignored. An unclosed one
    is malformed."""
    spans: List[Tuple[int, int]] = []
    i = 0
    while True:
        i = token.find("$(", i)
        if i < 0:
            return spans
        if i > 0 and token[i - 1] == "\\":
            i += 2          # `\$(`: an escaped `$(`, kept as text (L129)
            continue
        depth, j, quote = 0, i + 1, ""
        while j < len(token):
            c = token[j]
            if quote:
                if c == "\\":
                    j += 2
                    continue
                if c == quote:
                    quote = ""
            elif c in "'\"":
                quote = c
            elif c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        if j >= len(token):
            raise FormulaError(f"Malformed formula token: {token!r}")
        spans.append((i, j + 1))
        i = j + 1


def eval_typed(match: Any, src: str, ctx: EvalCtx) -> Any:
    """eval_expression for a formula typed in a command (`$()`, `!assert`):
    a refusal ends with its hint. A condition the engine reads for every
    unit of a pass goes without (a hint compares the unit's var names)."""
    try:
        return FormulaEngine(match).eval_expression(src, ctx)
    except FormulaError as e:
        raise _hinted(e, src, "eval", match)


def resolve_arg_token(token: str, match, self_id: Optional[str] = None) -> str:
    """
    If `token` is a $("...") or $(...) formula, evaluate it as an expression
    against `match` (with `this` = current-turn entity, `self` = self_id) and
    return the stringified result. A word without whitespace holding `$()`
    pieces among other text (`$(pool)d10>=6`, `key=$(n)`) gets each piece's
    text in its place (#651); a piece giving text with spaces there is
    refused, naming the word. An argument holding whitespace (a quoted
    body, a sentence) is evaluated only when it is one `$()` whole, so a
    stored formula or text keeps its `$()` as typed (L129). `\\$(` is an
    escaped `$(`: kept, without the backslash. Otherwise return `token`
    unchanged.
    """
    if not isinstance(token, str) or "$(" not in token:
        return token
    try:
        spans = _dollar_spans(token)
    except FormulaError:
        if any(ch.isspace() for ch in token):
            return token.replace("\\$(", "$(")    # text, kept as typed
        raise
    if not spans:
        return token.replace("\\$(", "$(")
    whole = len(spans) == 1 and spans[0] == (0, len(token))
    outside = "".join(token[b:a] for (_x, b), (a, _y) in
                      zip([(0, 0)] + spans, spans + [(len(token), 0)]))
    if not whole and any(ch.isspace() for ch in outside):
        # L129: text with spaces around its `$()` (a body, a sentence) is
        # stored as typed; spaces inside a `$()` are the formula's own.
        return token.replace("\\$(", "$(")
    if not whole:
        out: List[str] = []
        last = 0
        for a, b in spans:
            out.append(token[last:a])
            piece = _resolve_whole_token(token[a:b], match, self_id)
            if any(ch.isspace() for ch in piece):
                raise FormulaError(
                    f"`{_echo(token)}`: the `$()` in this word gives text "
                    f"with spaces ({_echo(piece)!r}); a `$()` inside a word "
                    f"must give one word.")
            out.append(piece)
            last = b
        out.append(token[last:])
        return "".join(o.replace("\\$(", "$(") for o in out)
    return _resolve_whole_token(token, match, self_id)


def _resolve_whole_token(token: str, match, self_id: Optional[str]) -> str:
    """One `$(...)` token, evaluated (resolve_arg_token)."""
    m = _QUOTED_RE.match(token) or _BARE_RE.match(token)
    if m is None:
        raise FormulaError(f"Malformed formula token: {token!r}")
    body = m.group("body")
    # STRICT read-only gate: a $() argument may only read/compute — any
    # state-changing function is banned (otherwise an arg like
    # `$(kill('boss'))` would mutate the match). See validate_arg_safe.
    validate_arg_safe(body)
    this_id = match.current_entity_id() if hasattr(match, "current_entity_id") else None
    ctx = EvalCtx(this=this_id, target=self_id)
    token = _IN_ARG_TOKEN.set(True)
    # A player's `$()` reads the vars as that player may (#70): every unit's
    # and corpse's private vars read as missing, a dict without them.
    reader = _VAR_READER.get()
    # The view also reads the library as the command's template viewer.
    view = (match.private_view(reader)
            if hasattr(match, "private_view")
            else contextlib.nullcontext())
    try:
        with view:
            val = eval_typed(match, body, ctx)
    finally:
        _IN_ARG_TOKEN.reset(token)
    rules = getattr(match, "rules", None) or {}
    return _stringify(val, int(rules.get("formula_size_limit",
                                         _DEFAULT_SIZE_LIMIT)))


# Whether the program running now is an action's (eval_program): an action
# a use_action() starts from it is judged by actions_need_own_turn (#308)
# when the outer action was typed.
ACTION_PROGRAM: "contextvars.ContextVar[bool]" = contextvars.ContextVar(
    "vtt_action_program", default=False)


# True while a `$()` command argument evaluates (resolve_arg_token): secret
# rules (logic.SECRET_RULES) can't be read there.
_IN_ARG_TOKEN: "contextvars.ContextVar[bool]" = contextvars.ContextVar(
    "vtt_in_arg_token", default=False)


def _stringify(v: Any, limit: int = _DEFAULT_SIZE_LIMIT) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    if v is None:
        return ""
    text = _text_of(v, limit, "$()")
    if isinstance(v, (list, tuple, dict)):
        # As JSON, which commands store as data: Python's quotes made a
        # list of names a text while a list of numbers stayed a list.
        try:
            return json.dumps(v, ensure_ascii=False)
        except (TypeError, ValueError):
            pass
    return text


# --- public validation helper -----------------------------------------------

def normalize_body_source(src: str, code: bool = True) -> str:
    """Translate the two-character documentation escapes `\\n` and
    `\\t` (literal backslash + n / backslash + t) into the real
    characters Python's parser expects.

    Necessary because every realistic input surface — Discord, the
    CLI's input(), shlex.split — preserves literal `\\n` rather than
    a real newline when the user types it inside a single-line quoted
    string. Without this normalization, a multi-line action or
    passive body typed at the CLI lands in storage with a literal
    backslash followed by `n`, and ast.parse rejects it with
    "unexpected character after line continuation character".

    The scenario harness does the same translation in
    `_interpret_escapes` for the same reason; this helper applies it
    everywhere user-supplied body text reaches the engine (action
    discovery, !passive add, !gpassive add, !func def). Idempotent:
    real newlines pass through unchanged because they don't contain
    the two-character `\\n` sequence.

    A line break inside a string literal (`say('a\\nb')`, a body handed
    to schedule() as text) stays an escape there: the plain translation
    is taken when it parses, else the one that leaves string literals
    alone when THAT parses (body_text_map).

    A formula written as code, all of it inside `...` or a ``` block, is the
    text inside (`code` False for a text that is no formula)."""
    if not isinstance(src, str):
        return src
    if code and "`" in src:
        a, b = code_range(src)
        src = src[a:b]
    return _normalized(src)


_CODE_MARKS = re.compile(
    r"\s*(?:```(?:[\w+#-]*(?:\n|\\n))?(.*)```|``([^`]+)``|`([^`]+)`)\s*\Z",
    re.DOTALL)


def code_range(src: str) -> Tuple[int, int]:
    """Where the formula of `src` stands: inside the backticks that wrap
    all of it (`...`, ``...``, or a ``` block with its language word),
    else the whole text. No formula starts with a backtick."""
    mo = _CODE_MARKS.match(src)
    if mo is None or "```" in (mo.group(1) or ""):
        return 0, len(src)
    return mo.span(mo.lastindex)


@functools.lru_cache(maxsize=4096)
def _normalized(src: str) -> str:
    plain = src.replace("\\n", "\n").replace("\\t", "\t")
    if "\n" not in plain or not ("'" in plain or '"' in plain):
        return plain
    if _parses(plain):
        return plain
    aware = body_text_map(src, True)[0]
    return aware if aware != plain and _parses(aware) else plain


def _parses(src: str) -> bool:
    try:
        ast.parse(src.strip())
        return True
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False


def body_text_map(src: str, in_strings: bool) -> Tuple[str, List[int]]:
    """`src` with the two-character `\\n` / `\\t` read as a line break and
    a tab, and each result character's offset in `src`. With `in_strings`
    a string literal keeps its escapes, and a real line break inside a
    one-line literal becomes one. Backticks around all of it are left out
    (code_range)."""
    out: List[str] = []
    back: List[int] = []
    quote, comment = "", False
    i, n = code_range(src)

    def put(text: str, at: int) -> None:
        out.append(text)
        back.extend([at] * len(text))
    while i < n:
        c, two = src[i], src[i:i + 2]
        if quote and c == "\\":
            put(two, i)
            i += 2
        elif quote:
            if src.startswith(quote, i):
                put(quote, i)
                i += len(quote)
                quote = ""
                continue
            put("\\n" if c == "\n" and len(quote) == 1 else c, i)
            i += 1
        elif two in ("\\n", "\\t"):
            put("\n" if two == "\\n" else "\t", i)
            comment = comment and two != "\\n"
            i += 2
        else:
            if c == "\n":
                comment = False
            elif c == "#":
                comment = True
            elif in_strings and c in "'\"" and not comment:
                quote = c * 3 if src.startswith(c * 3, i) else c
                put(quote, i)
                i += len(quote)
                continue
            put(c, i)
            i += 1
    back.append(n)
    return "".join(out), back


def validate_program(
    src: str,
    known_funcs: "frozenset[str]" = frozenset(),
    *, action_mode: bool = False,
    known_params: "frozenset[str]" = frozenset(),
    attr_roots: "frozenset[str]" = frozenset(),
) -> None:
    """
    Parse and validate a formula in program mode (statements + optional
    trailing expression). Raises FormulaError on syntax errors or disallowed
    constructs. Used to eagerly catch broken passive formulas at add time.
    Does not need a match — purely a syntax check.

    Pass known_funcs (the active match's defined formula-function names)
    so a passive body that calls a user-defined function validates at
    registration time instead of erroring only when the hook fires.

    action_mode  enables the action body language extensions: cmd/fail
                 calls, source/args/target name bindings, bare-name
                 local assignments, and `for x in target:` loops. Used
                 at action-definition time to surface errors before
                 the action is ever invoked.
    """
    FormulaEngine._prepare(
        src, "exec", known_funcs=known_funcs, action_mode=action_mode,
        known_params=known_params | attr_roots, attr_roots=attr_roots,
    )
    note_stored(src, "exec", action_mode or ("attr" if attr_roots else False),
                known_params | attr_roots)


def program_locals(src: str) -> "frozenset[str]":
    """The bare-name locals program `src` binds (empty when it doesn't
    parse): an action's `prepare` locals, which its body starts with."""
    try:
        tree = parse_formula(src or "")
    except SyntaxError:
        return frozenset()
    return frozenset(_collect_action_locals(tree))

# ---- the formula function reference (`!help function`, #202) -------------
# Built once from a throwaway match's namespace: every built-in function's
# signature (through the wrappers' __wrapped__) and docstring, and what it
# may do. Python built-ins in the sandbox get a line of their own.
_BUILTIN_DOCS = {
    "abs": "abs(x): the size of a number, its sign dropped.",
    "float": "float(x): a number (or numeric text) as a decimal number.",
    "int": "int(x): a number (or numeric text) as a whole number, rounded "
           "toward zero.",
    "max": "max(a, b, ...) or max(list): the largest value.",
    "min": "min(a, b, ...) or min(list): the smallest value.",
    "str": "str(value): the value as text (lists and dicts too).",
}
# Parameter spellings that read as implementation details in a signature.
_PARAM_SHOWN = re.compile(r"_(t|token)$")
_FUNCTION_REFERENCE: Optional[Dict[str, Dict[str, Any]]] = None


def _doc_call_forms(name: str, doc: str) -> Optional[str]:
    """The call forms a docstring opens with, up to the `:` after them
    (`f(a) / f(a, b)`, `max(a, b, ...) or max(list)`), or None when it
    doesn't open with `name(...)` followed by `:`."""
    flat = " ".join(doc.split())
    i, forms = 0, []
    while flat.startswith(name + "(", i):
        depth, j = 0, i
        for j in range(i, len(flat)):
            depth += {"(": 1, ")": -1}.get(flat[j], 0)
            if depth == 0 and flat[j] == ")":
                break
        else:
            return None
        forms.append(flat[i:j + 1])
        rest = flat[j + 1:]
        if rest.startswith(":"):
            return flat[:j + 1]
        sep = next((x for x in (" / ", " or ") if rest.startswith(x)), None)
        if sep is None:
            return None
        i = j + 1 + len(sep)
    return None


def called_name(node: ast.Call) -> Optional[str]:
    """The function a call names: attempt()'s is the one its first argument
    spells (#694)."""
    if not isinstance(node.func, ast.Name):
        return None
    if node.func.id == "attempt" and node.args and isinstance(
            node.args[0], ast.Constant) and isinstance(
            node.args[0].value, str):
        return node.args[0].value
    return node.func.id


def unknown_calls(src: Any, known_funcs: Any = ()) -> List[str]:
    """The names a formula calls that are neither built-in functions (any
    mode, action builtins included) nor in `known_funcs` (the match's
    `!func`s), in order of first call (#371). [] for text that doesn't
    parse (a broken formula is named where it runs)."""
    if not isinstance(src, str) or not src.strip():
        return []
    try:
        tree = parse_formula(normalize_body_source(src))
    except SyntaxError:
        return []
    builtin = (set(_MATCH_FUNC_NAMES) | set(_ALLOWED_FUNCS)
               | _ACTION_BUILTINS | set(_ENGINE_HELPER_NAMES)
               | set(known_funcs or ()))
    out: List[str] = []
    for node in ast.walk(tree):
        name = called_name(node) if isinstance(node, ast.Call) else None
        if name is not None and name not in builtin and name not in out:
            out.append(name)
    return out


# ---- documented call forms (#528) -----------------------------------------
# A built-in's docstring opens with its call forms (`move_entity(eid, x, y,
# map=None) / move_entity(eid, coord)`), which `!help function` shows and
# GMs copy. The code's parameters can read differently (`eid_t`, `v`,
# `direction`), so a keyword the documentation names is rewritten to the
# code's parameter when the formula compiles (DOC_KEYWORDS, built once),
# and a form that can't map onto the code's parameters by position and
# count is refused at import (doc_form_problems, the guard at the end of
# formula_index.py).
class FnSpec(tuple):
    """How a built-in may be called: its positional parameters in order,
    how many are required, the keyword names it takes, whether it takes
    more positional / keyword arguments than it names, and whether one
    `[x, y]` argument fills two positional parameters (`pairs`)."""
    __slots__ = ()
    _fields = ("positional", "required", "keywords", "varargs", "varkw",
               "pairs")

    def __new__(cls, positional: Tuple[str, ...], required: int,
                keywords: Any, varargs: bool, varkw: bool,
                pairs: bool = False) -> "FnSpec":
        return tuple.__new__(cls, (tuple(positional), required,
                                   frozenset(keywords), varargs, varkw,
                                   pairs))

    positional = property(lambda s: s[0])
    required = property(lambda s: s[1])
    keywords = property(lambda s: s[2])
    varargs = property(lambda s: s[3])
    varkw = property(lambda s: s[4])
    pairs = property(lambda s: s[5])


# The two parameters a coordinate argument fills (`_coord_lists`).
COORD_PAIRS = {"x": "y", "x1": "y1", "x2": "y2", "from_x": "from_y",
               "origin_x": "origin_y", "to_x": "to_y"}
_COORD_PARAM_NAMES = frozenset(COORD_PAIRS) | frozenset(COORD_PAIRS.values())
# Words a documented form uses for one [x, y] argument.
_DOC_COORD_WORDS = frozenset({"coord", "cell"})
_REFERENCE_NS: Optional[Dict[str, Any]] = None
_BUILTIN_SPECS: Optional[Dict[str, FnSpec]] = None
DOC_KEYWORDS: Optional[Dict[str, Dict[str, str]]] = None
_DOC_PROBLEMS: List[str] = []


def _reference_namespace() -> Dict[str, Any]:
    """A throwaway match's namespace, built once: the built-ins as a
    formula sees them, wrappers included."""
    global _REFERENCE_NS
    if _REFERENCE_NS is None:
        from logic import MatchManager
        mgr = MatchManager()
        mgr.create_match("ref", "ref", 2, 2)
        _REFERENCE_NS = FormulaEngine(mgr.matches["ref"])._namespace(
            EvalCtx())
    return _REFERENCE_NS


def _builtin_callable(name: str) -> Any:
    return _ALLOWED_FUNCS.get(name) or _reference_namespace().get(name)


def builtin_specs() -> Dict[str, FnSpec]:
    """Built-in function -> its FnSpec. The positional parameters are those
    of the innermost function a wrapper chain calls (a wrapper taking
    `*a, **k` passes them on), unless a wrapper declares its own
    (`__positional__`, as the cone wrappers do); every wrapper's named
    parameters and `__keywords__` count as keywords, and `map=` / `tag=`
    for the functions whose wrappers take them."""
    global _BUILTIN_SPECS
    if _BUILTIN_SPECS is not None:
        return _BUILTIN_SPECS
    out: Dict[str, FnSpec] = {}
    for name in sorted(set(_MATCH_FUNC_NAMES) | set(_ALLOWED_FUNCS)):
        fn = _builtin_callable(name)
        if not callable(fn) or name in _BUILTIN_DOCS:
            continue
        chain = []
        f = fn
        while f is not None and len(chain) < 12:
            chain.append(f)
            f = getattr(f, "__wrapped__", None)
        declared = next((g for g in chain
                         if getattr(g, "__positional__", None)), None)
        try:
            inner = inspect.signature(chain[-1], follow_wrapped=False)
        except (TypeError, ValueError):
            continue
        keywords: set = set()
        for g in chain:
            keywords |= set(getattr(g, "__keywords__", ()) or ())
        for g in chain[:-1]:
            try:
                for prm in inspect.signature(
                        g, follow_wrapped=False).parameters.values():
                    if prm.kind in (prm.KEYWORD_ONLY,
                                    prm.POSITIONAL_OR_KEYWORD):
                        keywords.add(prm.name)
            except (TypeError, ValueError):
                pass
        positional: List[str] = []
        required = 0
        varargs = varkw = False
        for prm in inner.parameters.values():
            if prm.kind == prm.VAR_POSITIONAL:
                varargs = True
            elif prm.kind == prm.VAR_KEYWORD:
                varkw = True
            elif prm.kind in (prm.POSITIONAL_ONLY,
                              prm.POSITIONAL_OR_KEYWORD):
                if prm.name.startswith("_"):
                    continue
                positional.append(prm.name)
                keywords.add(prm.name)
                if prm.default is prm.empty:
                    required += 1
            elif not prm.name.startswith("_"):
                keywords.add(prm.name)
        if declared is not None:
            positional = list(declared.__positional__)
            required = int(getattr(declared, "__required__", 0))
            keywords |= set(positional)
            varargs = False
        if name in _MAP_ARG_FUNCS:
            keywords.add("map")
        if name in _TAG_ARG_FUNCS:
            keywords.add("tag")
        keywords -= {"limit", "bounds"}
        out[name] = FnSpec(positional, required, keywords, varargs, varkw,
                           bool(set(positional) & _COORD_PARAM_NAMES))
    _BUILTIN_SPECS = out
    return out


def _doc_form_items(form: str) -> Optional[List[Tuple[str, str, bool]]]:
    """One documented call form's items, as (kind, text, optional): kind
    `name` (a parameter's name, `=default` dropped), `kw` (a name with a
    default), `star` (`*name`), `more` (`...`) or `literal` (an example
    value, `"a:3,b:2"`); `optional` for the items inside `[, ...]`."""
    i = form.find("(")
    if i < 0 or not form.endswith(")"):
        return None
    inner = form[i + 1:-1]
    items: List[Tuple[str, bool]] = []
    cur, depth, opt, quote = "", 0, 0, None
    start_opt = False

    def push() -> None:
        nonlocal cur, start_opt
        if cur.strip():
            items.append((cur.strip(), start_opt))
        cur = ""
        start_opt = opt > 0

    for j, ch in enumerate(inner):
        if quote:
            cur += ch
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
            cur += ch
        elif ch == "[" and depth == 0 and inner[j + 1:].lstrip().startswith(","):
            push()
            opt += 1
            start_opt = True
        elif ch == "]" and depth == 0 and opt:
            push()
            opt -= 1
            start_opt = opt > 0
        elif ch in "([{":
            depth += 1
            cur += ch
        elif ch in ")]}":
            depth -= 1
            cur += ch
        elif ch == "," and depth == 0:
            push()
        else:
            if not cur.strip():
                start_opt = opt > 0
            cur += ch
    push()
    out: List[Tuple[str, str, bool]] = []
    for text, optional in items:
        if text == "...":
            out.append(("more", text, optional))
        elif re.fullmatch(r"\*\w+", text):
            out.append(("star", text[1:], optional))
        elif re.fullmatch(r"\w+", text):
            out.append(("name", text, optional))
        elif re.fullmatch(r"\w+\s*=.*", text):
            out.append(("kw", text.split("=")[0].strip(), True))
        else:
            out.append(("literal", text, optional))
    return out


def _doc_forms(name: str) -> List[str]:
    """The call forms `name`'s docstring opens with ([] when none)."""
    fn = _builtin_callable(name)
    if fn is None:
        return []
    raw = inspect.unwrap(fn) if callable(fn) else fn
    doc = _BUILTIN_DOCS.get(name) or inspect.getdoc(raw) or ""
    head = _doc_call_forms(name, doc)
    if head is None:
        return []
    forms, depth, cur = [], 0, ""
    k = 0
    while k < len(head):
        ch = head[k]
        depth += {"(": 1, ")": -1}.get(ch, 0)
        for sep in (" / ", " or "):
            if depth == 0 and head.startswith(sep, k):
                forms.append(cur)
                cur, k = "", k + len(sep)
                break
        else:
            cur += ch
            k += 1
    forms.append(cur)
    return [f.strip() for f in forms if f.strip()]


def _check_doc_forms() -> Tuple[Dict[str, Dict[str, str]], List[str]]:
    """(name -> {documented keyword: the code's parameter}, problems):
    each documented form of each built-in mapped onto its FnSpec. A form
    fits when its items land on the code's positional parameters in
    order (a coordinate word fills an x / y pair), it names no more of
    them than the code takes (unless `*args`), it leaves out none the code
    requires, and each `name=default` it names past them is a keyword the
    code takes. A documented name that is another of the code's
    parameters at a different place is a problem (the order differs), as
    is one name meaning two parameters across forms."""
    table: Dict[str, Dict[str, str]] = {}
    problems: List[str] = []
    for name, spec in builtin_specs().items():
        forms = _doc_forms(name)
        P = spec.positional
        shown = {_PARAM_SHOWN.sub("", p): p for p in P}
        mapping: Dict[str, str] = {}
        for form in forms:
            items = _doc_form_items(form)
            if items is None:
                problems.append(f"{name}: can't read the form `{form}`")
                continue
            ci, needed, free = 0, 0, False
            for kind, text, optional in items:
                if kind in ("name", "kw") and _pykeyword.iskeyword(text):
                    problems.append(f"{name}: `{form}` names `{text}`, a "
                                    f"word Python reserves (no keyword "
                                    f"argument can take it)")
                if kind in ("more", "star"):
                    if not spec.varargs and kind == "star":
                        problems.append(f"{name}: `{form}` takes `*{text}`, "
                                        f"the code takes no more arguments")
                    free = True
                    break
                if kind == "literal":
                    ci += 1
                    if not optional:
                        needed = ci
                    continue
                code = P[ci] if ci < len(P) else None
                if kind == "kw" and code is None:
                    if text not in spec.keywords and not spec.varkw:
                        problems.append(f"{name}: `{form}` names `{text}=`, "
                                        f"a keyword the code doesn't take")
                    continue
                if code is None:
                    if not spec.varargs:
                        problems.append(f"{name}: `{form}` names more "
                                        f"arguments than the code's "
                                        f"{len(P)} ({', '.join(P)})")
                    free = True
                    break
                width = 1
                if text in _DOC_COORD_WORDS and code in COORD_PAIRS \
                        and ci + 1 < len(P) and P[ci + 1] == COORD_PAIRS[code]:
                    width = 2
                if text != code and shown.get(text) != code:
                    if text in spec.keywords or text in shown:
                        problems.append(
                            f"{name}: `{form}` names `{text}` where the "
                            f"code takes `{code}` (the code's order "
                            f"differs)")
                    elif mapping.get(text, code) != code:
                        problems.append(
                            f"{name}: `{text}` names both `{mapping[text]}`"
                            f" and `{code}` across its forms")
                    else:
                        mapping[text] = code
                elif text != code:
                    mapping[text] = code
                ci += width
                if not optional and kind == "name":
                    needed = ci
            if not free and needed < spec.required and not spec.varargs:
                problems.append(f"{name}: `{form}` leaves out "
                                f"{', '.join(P[needed:spec.required])}, "
                                f"which the code requires")
        if mapping:
            table[name] = mapping
    return table, problems


def doc_keyword_table() -> Dict[str, Dict[str, str]]:
    """name -> {keyword its documentation uses: the code's parameter}
    (#528), built once."""
    global DOC_KEYWORDS, _DOC_PROBLEMS
    if DOC_KEYWORDS is None:
        DOC_KEYWORDS, _DOC_PROBLEMS = _check_doc_forms()
    return DOC_KEYWORDS


def doc_form_problems() -> List[str]:
    """The documented call forms that don't fit their code (#528)."""
    doc_keyword_table()
    return list(_DOC_PROBLEMS)


def documented_keyword(fname: str, kw: str) -> str:
    """The code's parameter for keyword `kw` of built-in `fname` (`kw`
    itself when the code takes it, or nothing maps it)."""
    table = DOC_KEYWORDS
    if table is None:
        return kw
    return table.get(fname, {}).get(kw, kw)


class _DocKeywords(ast.NodeTransformer):
    """Rewrites a documented keyword in a built-in's call to the code's
    parameter (`atb_rate(eid='hero')` -> `eid_t=`), once, at compile."""

    def visit_Call(self, node: ast.Call) -> ast.AST:
        # (An attempt()'s keywords are its function's: rewritten as it
        # calls it, since the name may be computed.)
        self.generic_visit(node)
        if isinstance(node.func, ast.Name) and DOC_KEYWORDS:
            mp = DOC_KEYWORDS.get(node.func.id)
            if mp:
                for kw in node.keywords:
                    if kw.arg in mp:
                        kw.arg = mp[kw.arg]
        return node


# The functions an action's own programs alone have (`_ACTION_BUILTINS`).
_ACTION_BUILTIN_DOCS: Dict[str, str] = {
    "cmd": "cmd(command): run a command line (without its `!`), such as "
           "`cmd('ent move hero 2 right')`. The rule action_cmd_allowlist "
           "names the commands an action may run.",
    "fail": "fail() / fail(message) / fail(reason, message): end the action "
            "as failed: the message is shown and everything it changed is "
            "taken back. The {name} and {formula} fields of a message "
            "written out here are filled as say() fills them "
            "(fail('{self} needs {cost} gold')). `reason` is a word of yours that on_action_failed "
            "passives read as `fail_reason`. `return fail` does the same "
            "without a message. In a body that ran after reactions, the word "
            "`refund` among the arguments takes the reactions back too.",
    "choose": "choose(prompt, options, default=...): ask the player to pick "
              "one of the list `options`; gives the pick. The prompt's "
              "{fields} read as in say(). Typed ahead with `answer=<pick>`. "
              "`default` is what it gives where nobody can be asked: an "
              "action or a spawn a passive, a schedule or a watcher "
              "started; without it, that action is refused.",
    "choose_number": "choose_number(prompt, lo, hi, default=...): ask the "
                     "player for a whole number from `lo` to `hi`; gives it. "
                     "Typed ahead with `answer=<n>`. `default` as in "
                     "choose().",
    "choose_many": "choose_many(prompt, options, n, up_to=False, "
                   "repeat=False, default=...): ask the player to pick `n` "
                   "of the list `options` in one menu; gives the list of "
                   "picks. up_to=True takes fewer too, none included; "
                   "repeat=True lets an option be picked again (three "
                   "missiles at one target). Typed ahead with "
                   "`answer=a,b,c` (`answer=none` for no pick). `default` "
                   "as in choose().",
    "choose_split": "choose_split(prompt, options, total, each_max=None, "
                    "exact=True, default=...): ask the player to share the "
                    "number `total` out over `options` in one form; gives "
                    "{option: amount} with the options that got some. "
                    "each_max: the most one option takes, a number or "
                    "{option: number}; exact=False may leave some over. "
                    "Typed ahead with `answer=gob1:3,gob2:2`. `default` as "
                    "in choose().",
    "incoming_of": "incoming_of(eid): in an action a reaction window opened "
                   "for, the unit's own copy of the action's prepared "
                   "values: `incoming_of(target).damage`.",
    "redirect": "redirect(old, new): in a reaction's before half, make the "
                "incoming action hit the unit `new` where it named `old`.",
}


def function_reference() -> Dict[str, Dict[str, Any]]:
    """name -> {signature, doc, kind ('reads' / 'changes' / 'pure'),
    loopable, in_args} for every built-in formula function."""
    global _FUNCTION_REFERENCE
    if _FUNCTION_REFERENCE is not None:
        return _FUNCTION_REFERENCE
    ns = _reference_namespace()
    out: Dict[str, Dict[str, Any]] = {}
    for name in sorted(set(_MATCH_FUNC_NAMES) | set(_ALLOWED_FUNCS)):
        fn = _ALLOWED_FUNCS.get(name) or ns.get(name)
        raw = inspect.unwrap(fn) if callable(fn) else fn
        doc = _BUILTIN_DOCS.get(name) or inspect.getdoc(raw) or ""
        try:
            params = inspect.signature(raw).parameters.values()
            shown = []
            for p in params:
                if p.name.startswith("_") or (
                        p.kind == p.KEYWORD_ONLY
                        and p.name in ("limit", "bounds")):
                    continue
                label = _PARAM_SHOWN.sub("", p.name)
                if p.kind == p.VAR_POSITIONAL:
                    label = f"*{label}"
                elif p.default is not p.empty:
                    label = f"{label}={p.default!r}"
                shown.append(label)
            if name in _MAP_ARG_FUNCS and not any(
                    s.startswith("map") for s in shown):
                shown.append("map=None")
            if name in _TAG_ARG_FUNCS:
                shown.append("tag=None")
            sig = f"{name}({', '.join(shown)})"
        except (TypeError, ValueError):
            sig = f"{name}(...)"
        # The call form(s) a docstring opens with (wrapped over lines or
        # not: `nearest_cell(eid, x, y) / nearest_cell(eid, coord)`) name
        # the parameters better than the code does.
        head = _doc_call_forms(name, doc)
        if head is not None:
            sig = head
            if name in _MAP_ARG_FUNCS and "map" not in sig:
                sig = sig[:-1] + (", map=None)" if not sig.endswith("()")
                                  else "map=None)")
            if name in _TAG_ARG_FUNCS and "tag=" not in sig:
                sig = sig[:-1] + ", tag=None)"
        out[name] = {
            "signature": sig, "doc": " ".join(doc.split()),
            "kind": ("changes" if name in ARG_MUTATING_MATCH_FUNCS
                     else "reads" if name in ARG_SAFE_MATCH_FUNCS
                     else "pure"),
            "loopable": name in _LOOPABLE_FUNCS,
            "in_args": name in ARG_SAFE_FUNC_NAMES,
        }
    for name, doc in _ACTION_BUILTIN_DOCS.items():
        out[name] = {"signature": _doc_call_forms(name, doc) or f"{name}(...)",
                     "doc": " ".join(doc.split()), "kind": "action",
                     "loopable": False, "in_args": False}
    _FUNCTION_REFERENCE = out
    return out


def _check_func_refs() -> None:
    """Refuse a _FUNC_REFS entry for a name that is a function, and one
    whose text calls a function that doesn't exist."""
    known = (set(_ALLOWED_FUNCS) | set(_MATCH_FUNC_NAMES)
             | set(_ACTION_BUILTINS))
    if set(_ACTION_BUILTIN_DOCS) != set(_ACTION_BUILTINS):
        raise RuntimeError("_ACTION_BUILTIN_DOCS and _ACTION_BUILTINS name "
                           "different functions")
    for name, text in _FUNC_REFS.items():
        if name in known:
            raise RuntimeError(f"_FUNC_REFS: `{name}` is a function")
        for call in re.findall(r"([A-Za-z_]\w*)\(", text):
            if call not in known:
                raise RuntimeError(f"_FUNC_REFS[{name!r}] names `{call}()`, "
                                   f"which doesn't exist")


_check_func_refs()
