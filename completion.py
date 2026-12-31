# completion.py — Tab completion for typed commands, shared by the GUI and
# the CLI (readline). Surface-agnostic: complete() takes the text before the
# cursor and returns where the current word starts plus the candidates.
#
# What completes:
#   - the first word: command roots and the active match's aliases;
#   - later words: whatever the command's usage strings (the same ones the
#     stray-word check reads) allow at that position. Literal words
#     (subcommands, `on|off`, `force`) complete as themselves; a `<slot>`
#     completes from the names that fit it (unit ids of the channel's match,
#     filtered by its POV; template, match, system, rule, macro, table,
#     status, zone, ... names; a unit's or a template's var paths one
#     segment at a time), and a slot whose kind isn't clear from its name
#     completes from a general pool of names. `key=` options of the matched
#     forms complete too.
#   - after ` ; ` in `!batch` / `!foreach`, the next command (no `!`).
# Nothing here changes state: completion only reads.
from __future__ import annotations

import os
import re
import shlex
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

import logic
import formula
import sprite_files
from logic import by_name
from match_history import DEFINITION_KINDS
from vtt_commands import (registry, _reason_cut, _usage_tokens, _split_top, _usage_tails,
                          _is_option_group, _is_variadic, _OPTION_WORD,
                          _alias_words, _FLAG_WORDS, _query_pov,
                          _formula_tail, _FORMULA_END_KEYS,
                          _TEMPLATE_EDIT_FIELDS, _pov_hides, _MAP_LAYERS,
                          _ENT_CORPSE_SUBS, _apostrophe, escaped_apostrophes,
                          _view_pov, SHAPE_JOINS)

# Placeholder names whose words are free values (numbers, formulas, text,
# new names): nothing to offer.
_FREE_SLOTS = {
    "half_angle", "new_pid",
    "x", "y", "x1", "y1", "x2", "y2", "n", "value", "formula", "body", "dice",
    "hp", "maxhp", "w", "h", "number", "delay", "delta", "level", "duration", "count",
    "r", "radius", "dx", "dy", "expansion", "params", "spec", "json", "text", "mask",
    "offsets-json", "wxh",
    "phrase", "condition", "effect", "new_name", "new_id", "init", "field",
    "base", "op", "0-100", "MB", "csv", "row", "legend", "char", "color",
    "r,g,b", "predicate", "selector", "selector_a", "selector_b", "reason",
    "args", "tokens", "label", "user", "server", "metric", "role",
    "role,...",
    "anchor", "word", "type", "template_text", "winner", "stat", "pid",
    "passive_id", "path", "var.path", "key", "dest_path", "stash_path",
    "shape args", "cmd1", "cmd2", "file", "seed", "pos", "new_map", "ref",
    "new_folder",
    # L151: numbers, text, formulas and new names.
    "amount", "format", "expression", "expr", "entries", "X", "sprite",
    "sprite:weight", "hours", "seconds", "identity", "arg", "description",
    "dice_or_list", "length", "cells:word",
    # The formula index's search (#203) and `!var rename` (#204).
    "query", "new_path",
    # An answer typed ahead for a choose() (#726).
    "pick",
    # A named selector's `!find` words (#151).
    "words",
}
# Placeholders that name a unit.
_ENTITY_SLOTS = {
    "attacker", "defender", "giver", "receiver",
    "eid", "id", "unit", "entity_id", "part_id", "rider", "vehicle", "parent",
    "other_eid", "a", "b", "id1", "id2", "src_id", "dest_id", "head", "seg_id", "target",
    "from", "to", "part",
}
# The unit slots that take a store too (`team:red`, `zone:pit`, `map:main`,
# `match`): (root, subcommand) -> the slots.
_STORE_SLOTS: Dict[Tuple[str, str], Tuple[str, ...]] = {
    ("ent", "var_add"): ("id",), ("ent", "clear_var"): ("id",),
    ("ent", "var_move"): ("id", "dest_id"),
    ("ent", "var_copy"): ("id", "dest_id"),
    ("ent", "store_entity_into_var"): ("dest_id",),
    ("clamp", "add"): ("eid",), ("clamp", "remove"): ("eid",),
    ("clamp", "list"): ("eid",),
}
# Slots that name something NEW: the existing names would only be in the way.
_NEW_NAME = {("ent", "add", "id"), ("match", "new", "id"),
             ("part", "add", "part_id"), ("part", "segment", "seg_id"),
             ("system", "new", "name"), ("zone", "new", "name"),
             ("status", "def", "name"), ("ent", "add", "name"),
             ("part", "add", "name"), ("part", "segment", "name"),
             ("prefab", "save", "name"), ("prefab", "import", "name"),
             ("player", "new", "name")}
_DIRECTIONS = sorted(logic.ALLOWED_DIRECTIONS)
_REGIONS = sorted(logic.Match._PART_REGIONS)
# A runaway guard for the grammar walk (usage strings are small; this only
# bounds a pathological one).
_WALK_BUDGET = 20000
# The most candidates a listing shows (the caller says how many were left).
LIST_CAP = 120


# ---- usage grammar ---------------------------------------------------------
# A usage tail parses into nodes: ("lit", word) / ("slot", name) consume one
# word; ("seq", [nodes]); ("alt", [seq, ...]); ("opt", node) may be skipped;
# ("star", node) repeats; ("keys", [option keys]) consumes nothing.

def _bare(word: str, in_group: bool) -> tuple:
    """A bare usage word: a literal, except that inside `<..>` / `[..]` a
    known placeholder name (`<eid | x y>`, `[name]`) is a slot."""
    if word.endswith("..."):
        return ("star", _bare(word[:-3], True))
    if "|" in word and all(re.fullmatch(r"[A-Za-z_]\w*", w)
                           for w in word.split("|")):
        # `on|off` without brackets: either word.
        return ("alt", [("lit", w.lower()) for w in word.split("|")])
    if in_group and (word in _FREE_SLOTS or word in _ENTITY_SLOTS
                     or word in _KIND_SLOTS
                     or not re.fullmatch(r"[A-Za-z_][\w:-]*", word)):
        return ("slot", word)          # `=n`, `+n`: a value, not a word
    if word == "N":
        return ("slot", "n")            # `[N]`: how many
    if ":" in word:
        # `group:NAME`: the literal part, continued by the name.
        return ("lit", word.split(":", 1)[0].lower() + ":")
    return ("lit", word.lower())


def _parse_seq(text: str, in_group: bool) -> tuple:
    nodes: List[tuple] = []
    toks = _usage_tokens(text)
    for pos, tok in enumerate(toks):
        tok = tok.strip('"')
        if not tok:
            continue
        if tok in ("...", "…"):
            if nodes:
                nodes[-1] = ("star", nodes[-1])
            continue
        if _is_option_group(tok) and re.match(r"\[?[A-Za-z_]", tok):
            body = tok[1:-1] if tok.startswith("[") else tok
            keys = [w.split("=", 1)[0].rsplit("|", 1)[-1]
                    for w in _usage_tokens(body) if "=" in w]
            nodes.append(("keys", keys))
            # `[spread|spread=<mode>]`: the bare flag beside the option.
            nodes += [("opt", ("lit", f.lower())) for f in re.findall(
                r"^\[(\w+)\|\w+=", tok)]
            continue
        if tok[0] == "[" and tok[1:-1] in _FLAG_WORDS:
            nodes.append(("opt", ("lit", tok[1:-1])))      # `[confirm]`
            continue
        if tok[0] in "<[" and tok[-1] in ">]":
            inner = tok[1:-1].strip()
            # The group repeats when its own text ends with `...`; one
            # ending with a NESTED `<x ...>` doesn't (L141: `<list <s> |
            # remove <s> <tag ...>>` repeated whole, so a finished form
            # offered the subcommand words again).
            variadic = inner.endswith(("...", "…"))
            if variadic:
                inner = inner.rstrip(".…").strip()
            if tok[0] == "<" and "|" not in inner and not any(
                    c in inner for c in "<[") or (
                    tok[0] == "<" and "|" not in inner
                    and inner[:1] not in "<["):
                # `<eid>`, `<request id>`, `<dir[,dir...]>`: one value.
                node: tuple = ("slot", inner.split("[", 1)[0].strip())
            else:
                alts = [_parse_seq(a, True) for a in _split_top(inner) if a]
                node = alts[0] if len(alts) == 1 else ("alt", alts)
            if variadic:
                node = ("star", node)
            if tok[0] == "[":
                node = ("opt", node)
            nodes.append(node)
            continue
        # An alternative's leading word followed by placeholders is its
        # literal action (`when <system> <name> ...` inside `!system status
        # <list <system> | when ...>`), even when it is also a slot name.
        lead = (in_group and pos == 0 and pos + 1 < len(toks)
                and toks[pos + 1][:1] == "<")
        nodes.append(_bare(tok, in_group and not lead))
    return ("seq", nodes)


# The binding under which the walker records the latest literal word it
# matched (an action like `promote`, a kind like `tiles`); no placeholder is
# named this.
_LAST_LIT = " lit"
# The binding of a form whose repeated slot (`<text ...>`) got no word yet.
_NO_WORDS = " empty"


def _lead(node: tuple) -> tuple:
    """The node a form starts with."""
    while node[0] == "seq" and node[1]:
        node = node[1][0]
    return node


class _Walk:
    """Walks typed words through a grammar; collects what may come next
    (expectations, with the words each slot consumed on the way) and the
    option keys seen."""

    def __init__(self, words: List[str]):
        self.words = words
        self.expect: List[Tuple[tuple, Dict[str, str]]] = []
        self.keys: Set[str] = set()
        self.budget = _WALK_BUDGET

    def visit(self, node: tuple, i: int, binds: Dict[str, str],
              k: Callable[[int, Dict[str, str]], None]) -> None:
        self.budget -= 1
        if self.budget <= 0:
            return
        kind = node[0]
        n = len(self.words)
        if kind in ("lit", "slot"):
            if i == n:
                self.expect.append((node, binds))
                return
            if kind == "lit" and self.words[i].lower() != node[1]:
                return
            nb = dict(binds)
            if kind == "slot":
                nb.setdefault(node[1], self.words[i])
            else:
                nb[_LAST_LIT] = node[1]  # the latest literal word typed
            k(i + 1, nb)
        elif kind == "seq":
            items = node[1]

            def go(j: int, idx: int, b: Dict[str, str]) -> None:
                if idx == len(items):
                    k(j, b)
                else:
                    self.visit(items[idx], j, b,
                               lambda e, b2: go(e, idx + 1, b2))
            go(i, 0, binds)
        elif kind == "alt":
            forms = node[1]
            if i < n:
                # A typed literal (`!action list`, `layer list`) rules out
                # the alternatives whose placeholder it would fill, as in
                # the stray-word check.
                led = [f for f in forms
                       if _lead(f) == ("lit", self.words[i].lower())]
                forms = led or forms
            for s in forms:
                self.visit(s, i, binds, k)
        elif kind == "opt":
            k(i, binds)
            self.visit(node[1], i, binds, k)
        elif kind == "star":
            k(i, binds if i < n else {**binds, _NO_WORDS: ""})
            self.visit(node[1], i, binds,
                       lambda e, b2: e > i and self.visit(node, e, b2, k))
        elif kind == "keys":
            if i == n:
                self.keys.update(node[1])
            k(i, binds)


def _grammar(root: str) -> Optional[tuple]:
    """Every form of `root` (its own usage and each subcommand's) as one
    alternation. A root usage that is only `<subcommand> ...` adds nothing
    the subcommand forms don't."""
    meta = registry._help.get(root) or {}
    tails = _usage_tails(meta.get("usage") or "", root)
    # `<subcommand> ...` / `<save|spawn|...> ...`: a listing of the
    # subcommands, whose own forms say more.
    tails = [t for t in tails
             if not (len(_usage_tokens(t)) == 2
                     and _usage_tokens(t)[0].startswith("<")
                     and _usage_tokens(t)[1] in ("...", "…"))]
    for sub in (meta.get("subs") or {}).values():
        tails += _usage_tails(sub.get("usage") or "", root)
    alts = [_parse_seq(t, False) for t in tails if t]
    return ("alt", alts) if alts else None


# ---- name sources ----------------------------------------------------------

def _match(mgr, ctx):
    mid = mgr.get_active_for_channel(getattr(ctx, "channel_key", None))
    return mgr.matches.get(mid) if mid else None


def _acts_host(ctx, m) -> bool:
    from vtt_commands import _acts_as_host
    return _acts_as_host(ctx, m)


def _entity_ids(mgr, ctx) -> List[str]:
    m = _match(mgr, ctx)
    if m is None:
        return []
    try:
        pov = _query_pov(ctx, m)
    except Exception:
        pov = None
    with m.vision_pass():
        return by_name(e for e in m.entities if not _pov_hides(m, pov, e))


def _corpse_ids(mgr, ctx) -> List[str]:
    """The corpses this channel's view sees, on every map (a team view
    reads each through corpse_visible_to, as `!ent info` does)."""
    m = _match(mgr, ctx)
    if m is None:
        return []
    try:
        pov = _query_pov(ctx, m)
        return by_name({eid for mp, x, y, eid, c in m.every_corpse()
                       if pov is None or m.corpse_visible_to(
                           eid, c, x, y, pov, mp)})
    except Exception:
        return []


def _corpse_vars(mgr, ctx, eid: str):
    """The vars of visible corpse `eid` as the caller may read them."""
    m = _match(mgr, ctx)
    if m is None or eid not in _corpse_ids(mgr, ctx):
        return None
    loc = m.find_corpse(eid)
    if loc is None:
        return None
    from vtt_commands import _var_reader
    reader = _var_reader(ctx, mgr, mgr.active_by_channel.get(
        ctx.channel_key))
    return m.corpse_reader_vars(loc[2], reader)


def _teams(mgr, ctx) -> List[str]:
    """Team names: every team a unit, team data or a colour names; under a
    team view, only the viewer's own and those of the units it sees."""
    m = _match(mgr, ctx)
    if m is None:
        return []
    try:
        pov = _query_pov(ctx, m)
    except Exception:
        pov = None
    tv = str(m.rules.get("team_var", "team"))
    seen = set(_entity_ids(mgr, ctx))
    out = {str(e.vars.get(tv)) for e in m.entities.values()
           if e.vars.get(tv) is not None and e.id in seen}
    if pov is None:
        out |= {str(t) for t in m.team_data} | {str(t) for t in m.team_colors}
    else:
        out.add(str(pov))
    return by_name(out)


def _var_paths(tree: Any, prefix: str) -> List[str]:
    """Var-path completions one segment at a time: the children of the
    container `prefix` names (up to its last dot) that start with what
    follows it; a container ends with `.` so the next Tab goes inside.
    Engine keys (`__x`) show only once the segment typed starts with `_`."""
    head, _, part = prefix.rpartition(".")
    node = tree
    for seg in head.split(".") if head else []:
        node = node.get(seg) if isinstance(node, dict) else None
    if not isinstance(node, dict):
        return []
    out = []
    for k, v in node.items():
        k = str(k)
        if k.startswith("__") and not part.startswith("_"):
            continue
        full = f"{head}.{k}" if head else k
        out.append(full + "." if isinstance(v, dict) and v else full)
    return by_name(out)


def _template_tree(mgr, name: Optional[str]) -> Any:
    t = mgr.templates.get(name or "")
    if not isinstance(t, dict):
        return None
    return t.get("data") if t.get("kind") == "partial" else t


def _view(m, ctx) -> Optional[str]:
    """The team view completion follows (None = everything)."""
    if m is None:
        return None
    try:
        return _query_pov(ctx, m)
    except Exception:
        return None


def _map_names(m: Any, ctx: Any) -> List[str]:
    """The map names the channel's view may name (unseen_map_display: an
    unseen blank_unnamed or hidden map isn't offered)."""
    if m is None:
        return []
    try:
        pov = _view_pov(ctx, m, [])
    except Exception:
        pov = None
    return [n for n, mp in m.maps.items() if m.map_named_for(mp, pov)]


def _zones(m, ctx) -> List[str]:
    """Zone names the channel's view may see (zone_visibility_condition)."""
    pov = _view(m, ctx)
    return [z for z in m.zone_names()
            if pov is None or m.zone_visible_to(z, pov)]


def _group_names(m, ctx) -> List[str]:
    """The groups this channel's view may name: under a team view those
    whose data it reads (team_data_visibility)."""
    if m is None:
        return []
    from vtt_commands import _group_data_open
    pov = _view(m, ctx)
    return [g for g in by_name(m.groups)
            if pov is None or _group_data_open(m, g, pov)]


def _store_names(mgr, m, ctx) -> List[str]:
    """The stores this channel's view may name (#436)."""
    if m is None:
        return []
    return ([f"team:{t}" for t in _teams(mgr, ctx)]
            + [f"group:{g}" for g in _group_names(m, ctx)]
            + [f"zone:{z}" for z in _zones(m, ctx)]
            + [f"map:{n}" for n in _map_names(m, ctx)]
            + [f"player:{p}" for p in _players(mgr, m, ctx)] + ["match"])


def _players(mgr, m, ctx) -> List[str]:
    """The names of the players whose data the caller may read (#710), and
    for a host everyone who typed a command since the start; `me` first."""
    import player_data
    from vtt_commands import _player_host, ctx_user
    host, user = _player_host(ctx, m), ctx_user(ctx)
    pool = player_data.known(mgr, m) if host else player_data.records(mgr, m)
    return ["me"] + by_name(n for u, n in pool.items() if u != user
                            and player_data.readable(m, u, user, host))


def _player_rows(mgr, m, ctx, word: str) -> List[str]:
    """The paths any of the readable players' data holds (`!player list
    <path>`)."""
    out: Dict[str, None] = {}
    for name in _players(mgr, m, ctx):
        out.update(dict.fromkeys(_player_paths(mgr, m, ctx, name, word)))
    return list(out)


def _player_paths(mgr, m, ctx, token: str, word: str) -> List[str]:
    """The paths of a player's data the caller may read."""
    import player_data
    from vtt_commands import _player_host, ctx_user
    user = ctx_user(ctx)
    uid = user if token.lower() == "me" else player_data.find(
        mgr, m, token)[0]
    if uid is None or not player_data.readable(m, uid, user,
                                               _player_host(ctx, m)):
        return []
    rec = mgr.player_data.get(uid)
    return _var_paths(rec["data"] if rec is not None else None, word)


def _store_paths(m, ctx, ref: Tuple[str, str], reader: Any,
                 word: str) -> List[str]:
    """The data paths of a store this caller may read."""
    kind, name = ref
    if kind == "player":
        return _player_paths(logic.CURRENT_WORKSPACE.get(), m, ctx, name,
                             word)
    if kind == "team":
        pov = _view(m, ctx)
        vis = str(m.rules.get("team_data_visibility", "own"))
        if pov is not None and (vis == "host" or (
                vis == "own" and name != str(pov))):
            return []
        return _var_paths(m.team_data.get(name), word)
    if kind == "group":
        return _var_paths(m.group_data.get(name), word) \
            if name in _group_names(m, ctx) else []
    if kind == "zone":
        if name not in _zones(m, ctx):
            return []
        return _var_paths(m.reader_data(
            "zone", (m.find_zone(name) or {}).get("data"), reader,
            m.zone_data_team(name)), word)
    if _view(m, ctx) is not None or reader is not None:
        return []                       # a host's reads
    if kind == "map":
        mp = m.maps.get(name)
        return _var_paths(mp.vars if mp is not None else None, word)
    return _var_paths(m.vars, word)


def _general_pool(mgr, ctx) -> List[str]:
    m = _match(mgr, ctx)
    out = set(_entity_ids(mgr, ctx)) | set(mgr.templates) | set(mgr.matches) \
        | set(mgr.systems)
    if m is not None:
        out |= set(_zones(m, ctx)) | set(m.status_definitions) \
            | set(m.macros) | set(m.tables)
        if _view(m, ctx) is None:
            out |= set(m.groups)      # group reads are a host's
    return by_name(str(x) for x in out)


def _declared_tags(mgr, ctx) -> List[str]:
    """The tags the channel's game system declares (its tag vocabulary:
    the match's system, else the channel's default) and the engine tags."""
    m = _match(mgr, ctx)
    sysname = (m.system_name if m is not None
               else mgr.effective_system_name(getattr(ctx, "channel_key", "")))
    s = mgr.systems.get(sysname)
    vocab = mgr.system_library(s, "tag_vocabulary") if s is not None else {}
    return by_name(set(vocab) | set(logic.ENGINE_TAGS))


# The slots naming a file of the server's saves folder to read.
_FILE_SLOTS = {("store", "load", "name"), ("history", "import", "path"),
               ("match", "replay", "file"), ("system", "import", "file")}
_SAVE_FILES_MAX = 500


def _save_files(mgr: Any, ctx: Any) -> List[str]:
    """The files in the server's saves folder as commands name them
    (`sub/bar`), for a caller who may read them."""
    from vtt_commands import server_saves_dir
    if "files" not in logic.caller_capabilities(ctx):
        return []
    out: List[str] = []
    try:
        base = server_saves_dir(mgr)
        for folder, _dirs, files in os.walk(base):
            rel = os.path.relpath(folder, base).replace(os.sep, "/")
            out += [f if rel == "." else f"{rel}/{f}" for f in files]
            if len(out) >= _SAVE_FILES_MAX:
                break
    except (OSError, logic.VTTError):
        return []
    return by_name(out)[:_SAVE_FILES_MAX]


def _readable_template_names(mgr: Any, ctx: Any) -> List[str]:
    """The library's names the caller may read: a private template
    (`!template private`) it may not read left out (the same viewer as
    `!template list`)."""
    from vtt_commands import _template_viewer
    viewer = _template_viewer(ctx, mgr)
    return by_name(n for n, t in mgr.templates.items()
                  if not logic.template_hidden(t, viewer))


def _slot_names(slot: str, root: str, sub: Optional[str],
                binds: Dict[str, str], word: str, mgr, ctx) -> List[str]:
    """The candidates for one placeholder, from its name and command."""
    m = _match(mgr, ctx)
    if (root, sub, slot) in _NEW_NAME or not re.fullmatch(
            r"[A-Za-z_][\w.,: -]*", slot):
        return []                      # a new name, or `=n` / `+n`
    if slot == "place":
        # `func:dmg`: the kind stays, the name after it completes.
        kind, colon, _rest = word.rpartition(":")
        return [kind + colon + w for w in _edit_words(ctx, m)]
    if slot == "picture" or (root == "sprite" and slot == "prefix"):
        return by_name(sprite_files.files(sprite_files.loader_of(mgr))) \
            if m is None or _acts_host(ctx, m) else []
    if root == "remind" and slot == "id":
        # The secret ones are listed to a host in a channel without a view.
        host = m is not None and _view(m, ctx) is None and _acts_host(ctx, m)
        return [str(r.get("id")) for r in (m.reminders if m else [])
                if host or not r.get("secret")]
    if (root in ("approve", "deny") and slot == "id") or slot == "request id":
        return by_name(m.pending_requests) if m is not None else []
    if slot == "capability":
        return list(logic.CAPABILITIES)
    if root == "turn" and sub in ("set", "grant") and slot == "id" \
            and m is not None and m._team_turns():
        # Team turns: `!turn set` takes a team (a side) too, `!turn grant`
        # a `team:<t>` entry (an extra side turn).
        teams = _teams(mgr, ctx)
        if sub == "grant" and word.startswith("team:"):
            return ["team:" + t for t in teams]
        units = _entity_ids(mgr, ctx)
        return by_name(set(units) | set(teams if sub == "set" else
                                        ["team:" + t for t in teams]))
    if (root, sub, slot) in _FILE_SLOTS or (root, slot) == ("run", "path"):
        return _save_files(mgr, ctx)
    if root == "help" and slot == "sub":
        meta = registry._help.get((binds.get("command") or "").lower()) or {}
        return by_name(meta.get("subs") or {})
    ent = binds.get("eid") or binds.get("id") or binds.get("unit") \
        or binds.get("entity_id")
    named = _named_slot(slot, root, sub, binds, mgr, ctx, m)
    if named is not None:
        return named
    if slot in ("name", "step") and root in ("damage", "healing") \
            and m is not None:
        # A step of the match's damage / healing steps (#25).
        return by_name(m.damage_steps if root == "damage"
                      else m.healing_steps)
    if slot == "reaction":
        # `!react <eid> <reaction>`: what the unit may pick in the open
        # window now (#36), and `pass`.
        ex = getattr(m, "reaction_exchange", None) if m is not None else None
        if ex is None or ent not in (ex.get("units") or {}) \
                or ent not in _entity_ids(mgr, ctx):
            return []
        import reactions
        opts = reactions.available(m, ex, ent, ex.get("phase", "before"))
        return by_name({reactions._pick_word(a, v, opts)
                        for a, v in opts} | {"pass"})
    if slot in ("path", "var.path", "key", "stash_path", "dest_path",
                "template_ref"):
        if root == "template" and slot == "path" and "name" in binds:
            name = binds.get("name")
            got = _var_paths(_template_tree(mgr, name), word)
            if sub in ("set", "unset") and (
                    (getattr(mgr, "templates", {}) or {}).get(name)
                    or {}).get("kind") != "partial":
                got = [p for p in got if p.split(".", 1)[0]
                       in _TEMPLATE_EDIT_FIELDS]
            return got
        # Under a team view, only what that view's reads show: its own
        # team's data (team_data_visibility), no match vars (a host's
        # read), the data of zones it can see.
        pov = _view(m, ctx)
        if root == "player":
            own = _player_paths(mgr, m, ctx, binds.get("player", ""), word)
            return own or (_player_rows(mgr, m, ctx, word)
                           if sub == "list" else [])
        if root == "team" and m is not None:
            return _store_paths(m, ctx, ("team", binds.get("team", "")),
                                None, word)
        if root == "ent" and sub == "group" and m is not None:
            return _store_paths(m, ctx, ("group", binds.get("group", "")),
                                None, word)
        from vtt_commands import _var_reader
        reader = (_var_reader(ctx, mgr, mgr.active_by_channel.get(
            ctx.channel_key)) if m is not None else None)
        if root == "match" and m is not None:
            # A host's read (V44: a player in an omniscient channel got
            # the match var paths whose reads a host must approve).
            return _var_paths(m.vars, word) if pov is None \
                and reader is None else []
        if root == "zone" and m is not None:
            zname = binds.get("name", "")
            if sub == "sprite":
                return []               # a sprite key, no data path (L93)
            if sub == "def":
                # L93: a definition's own data, not a zone of its name.
                d = m.zone_definitions.get(zname)
                return _var_paths(d.get("data") if isinstance(d, dict)
                                  else None, word) if pov is None else []
            if zname not in _zones(m, ctx):
                return []
            data = (m.find_zone(zname) or {}).get("data")
            # V44: the paths this caller may read (private zone data).
            data = m.reader_data("zone", data, reader,
                                 m.zone_data_team(zname))
            return _var_paths(data, word)
        if root == "system" and sub == "data":
            return _rulebook_paths(mgr, ctx, binds.get("system", ""), word,
                                   binds.get(_LAST_LIT) == "private")
        if root == "system" and slot == "key":
            return _rule_names(mgr, mgr.systems.get(
                binds.get("system", binds.get("name", ""))))
        if slot == "dest_path":
            ent = binds.get("dest_id")
        if m is not None and (root, sub) in _STORE_SLOTS:
            ref = logic.parse_store_ref(ent)
            if ref is not None:
                return _store_paths(m, ctx, ref, reader, word)
        if (root == "corpse" or root == "ent" and sub in _ENT_CORPSE_SUBS) \
                and m is not None and ent not in _entity_ids(mgr, ctx):
            cv = _corpse_vars(mgr, ctx, ent)
            if cv is not None:
                return _var_paths(cv, word)
        if m is not None and ent in _entity_ids(mgr, ctx):
            # Only the vars this caller may read (#70: private vars).
            paths = _var_paths(m.reader_vars(m.entities[ent], None, reader)
                               if reader is not None
                               else m.entities[ent].vars, word)
            if slot == "template_ref":
                paths += _entity_ids(mgr, ctx)
            return paths
        return _entity_ids(mgr, ctx) if slot == "template_ref" else []
    if slot == "map":
        return _map_names(m, ctx)
    if root == "system" and slot in ("parent", "other"):
        # `!system parent <name> <parent|none>` names a system, not a unit.
        return by_name(mgr.systems)
    if word and slot in _STORE_SLOTS.get((root, sub), ()):
        # Once a letter is typed, so a bare Tab lists the units alone.
        stores = [s for s in _store_names(mgr, m, ctx)
                  if s.lower().startswith(word.lower())]
        if stores:
            return stores + [u for u in _entity_ids(mgr, ctx)
                             if u.lower().startswith(word.lower())]
    if slot in _ENTITY_SLOTS and not (root == "match" and slot == "id"):
        if root == "template" and slot == "part":
            t = mgr.templates.get(binds.get("name", ""))
            parts = t.get("parts") if isinstance(t, dict) else None
            if isinstance(parts, dict):
                return by_name(str(p) for p in parts)
            return by_name(str(p.get("id", "")).replace(logic.TEMPLATE_ROOT + "_", "")
                          for p in parts or [] if isinstance(p, dict))
        if root == "corpse" and slot != "dest_id":
            # `!corpse` names corpses only (W18).
            return _corpse_ids(mgr, ctx)
        if root == "ent" and sub in _ENT_CORPSE_SUBS or root == "corpse":
            # These take a corpse's id too (L56).
            return by_name(set(_entity_ids(mgr, ctx))
                          | set(_corpse_ids(mgr, ctx)))
        return _entity_ids(mgr, ctx)
    if slot == "corpse_id":
        return _corpse_ids(mgr, ctx)
    if slot == "prefix" and root == "prefab":
        return by_name(getattr(mgr, "prefabs", {}) or {})
    if slot == "template" and root == "tile":
        return by_name(m.tile_templates) if m is not None else []
    if slot in ("template", "template_ref") or (
            root == "template" and slot in ("other", "prefix")):
        return _readable_template_names(mgr, ctx)
    if slot == "partial":
        if root == "template" and sub == "take" and m is not None \
                and ent in _entity_ids(mgr, ctx):
            # The layers of the container (#673), read like its vars.
            from vtt_commands import _var_reader
            reader = _var_reader(ctx, mgr, mgr.active_by_channel.get(
                ctx.channel_key))
            u = m.entities[ent]
            _f, node = logic._rel_get(
                u.vars if reader is None else m.reader_vars(u, None, reader),
                binds.get("path", ""))
            mk = node.get(logic.TEMPLATE_MARKER) if isinstance(
                node, dict) else None
            on = logic.marker_names(mk)[1:] if isinstance(mk, dict) else []
            return [n for n in _readable_template_names(mgr, ctx) if n in on]
        return [n for n in _readable_template_names(mgr, ctx)
                if mgr.templates[n].get("kind") == "partial"]
    if slot in ("system", "dest_match") or (root == "match" and slot == "id"):
        return by_name(mgr.systems if slot == "system" else mgr.matches)
    if slot == "rule":
        from vtt_commands import _channel_system
        return _rule_names(mgr, _channel_system(ctx, mgr))
    if slot == "var_path" and root == "system" and sub == "schema":
        if binds.get(_LAST_LIT) == "set":
            return []
        s = mgr.systems.get(binds.get("system", ""))
        return by_name(mgr.system_library(s, "var_schemas")) if s else []
    if slot == "type" and root == "system" and sub == "schema":
        return list(logic.VAR_SCHEMA_TYPES)
    if slot == "var_path" and root == "system" and sub == "labels":
        # `set` names any path; the removals one the system labels.
        if binds.get(_LAST_LIT) == "set":
            return []
        s = mgr.systems.get(binds.get("system", ""))
        return by_name(mgr.system_library(s, "var_labels")) if s else []
    if slot in ("tag", "filter"):
        if root == "system" and sub == "tags":
            # `add` names a new tag; the others one the system declares.
            if binds.get(_LAST_LIT) == "add":
                return []
            s = mgr.systems.get(binds.get("system", ""))
            return by_name(mgr.system_library(s, "tag_vocabulary")) if s else []
        return _declared_tags(mgr, ctx)
    if slot == "function":
        own = (set(m.formula_functions) if m is not None else set())
        return by_name(set(formula.function_reference()) | own
                       | set(formula.DATA_FORMS))
    if slot == "team":
        return _teams(mgr, ctx)
    if slot == "player":
        return _players(mgr, m, ctx)
    if slot == "group":
        return _group_names(m, ctx)
    if slot in ("when", "hook_name"):
        of = root if root != "system" else sub
        if of == "tile":
            return sorted(logic.TILE_HOOK_NAMES)
        if of == "zone":
            return sorted(logic.ZONE_HOOK_NAMES) + ["event:"]
        names = sorted(logic.HOOK_NAMES) + ["event:"]
        if slot == "when" and "," in word:
            # A passive listing several hooks (#489): complete the word
            # after the last comma, leaving out the hooks already listed.
            head = word[:word.rindex(",") + 1]
            done = set(head.split(","))
            return [head + n for n in names if n not in done]
        return names
    if slot in ("dir", "facing"):
        return _DIRECTIONS
    if slot == "region":
        return _REGIONS
    if slot == "layers":
        return list(_MAP_LAYERS)
    if slot in ("cmd", "command", "subcommand"):
        return sorted(registry._handlers)
    if slot == "token":
        return by_name(m.status_definitions) if m is not None else []
    if slot == "definition" and root == "zone":
        # Zone definitions are a host's (`!zone def` is host-gated).
        if m is None or _view(m, ctx) is not None:
            return []
        return by_name(m.zone_definitions)
    if slot == "slot" and m is not None:
        seen = set(_entity_ids(mgr, ctx))
        holder = binds.get("vehicle")
        if holder is None and binds.get("rider") in seen:
            holder = m.entities[binds["rider"]].mounted_on
        e = m.entities.get(holder or "") if holder in seen else None
        return by_name(str(s) for s in m.vehicle_slots(e.id)) \
            if e is not None else []
    if slot == "folder" and root in ("template", "prefab"):
        lib = "templates" if root == "template" else "prefabs"
        readable = (set(_readable_template_names(mgr, ctx))
                    if lib == "templates" else set(mgr.prefabs))
        out = ["/"]
        for f in by_name(mgr.lib_dirs(lib)):
            inside = [n for n in mgr.lib_entries(lib)
                      if logic.folder_within(mgr.lib_folder(lib, n), f)]
            if not inside or any(n in readable for n in inside):
                out.append(f)
        return out
    if slot == "prefab" or (slot == "name" and root == "prefab"):
        return by_name(getattr(mgr, "prefabs", {}) or {})
    if slot == "name":
        if root == "template":
            # Only the kind the subcommand takes.
            kind = {"spawn": "entity", "on_spawn": "entity",
                    "path": "partial", "on_give": "partial"}.get(sub or "")
            return [n for n in _readable_template_names(mgr, ctx)
                    if kind is None or (kind == "partial") == (
                        mgr.templates[n].get("kind") == "partial")]
        if root == "system" and sub in _SYSTEM_LIBS:
            # A library entry: the system's (inherited ones too), plus the
            # channel's match's for `promote`.
            kind = _SYSTEM_LIBS[sub]
            if sub == "rule" and binds.get(_LAST_LIT) == "new":
                return []
            if binds.get(_LAST_LIT) == "promote":
                return by_name(getattr(m, kind)) if m is not None else []
            s = mgr.systems.get(binds.get("system", ""))
            return by_name(mgr.system_library(s, kind)) if s else []
        if root == "system" and sub == "linekind":
            # A line kind (#107) of the system: `set` names any kind.
            if binds.get(_LAST_LIT) == "set":
                return []
            s = mgr.systems.get(binds.get("system", ""))
            kinds = mgr.system_value(s, "line_kinds") if s else None
            return by_name(kinds) if isinstance(kinds, dict) else []
        if root == "system" and sub == "modgroup":
            # A stack group (#640) of the system: `set` names any group.
            if binds.get(_LAST_LIT) == "set":
                return []
            s = mgr.systems.get(binds.get("system", ""))
            groups = mgr.system_value(s, "modifier_stack_groups") if s \
                else None
            return by_name(groups) if isinstance(groups, dict) else []
        if root == "system":
            return by_name(mgr.systems)
        if m is None:
            return []
        seen = set(_entity_ids(mgr, ctx))
        if root in ("action", "ent") and (root == "action" or sub == "action"):
            if ent in seen:
                # What the view may see (entity_description_action_visibility).
                from vtt_commands import _visible_actions
                try:
                    pov = _query_pov(ctx, m)
                except Exception:
                    pov = None
                return by_name(_visible_actions(m, m.entities[ent], pov))
            return []
        if root == "ent" and sub == "status":
            own = set(m.entities[ent].status) if ent in seen else set()
            return by_name(own | set(m.status_definitions))
        by_root = {
            "macro": m.macros, "table": m.tables, "alias": m.aliases,
            "selector": m.selectors,
            "func": m.formula_functions, "status": m.status_definitions,
            "zone": _zones(m, ctx), "watch": m.watchers, "tile": m.tile_templates,
            "history": m.history.manual_saves,
            "at": m.history.manual_saves,
        }
        if root == "ent" and sub == "group":
            return []                       # a new group's
        if root == "zone" and sub == "def":
            return (by_name(m.zone_definitions) if _view(m, ctx) is None
                    else [])
        if root == "match" and sub == "templates":
            return by_name(m.template_pins)
        if root == "match" and sub == "sync":
            s = mgr.systems.get(m.system_name)
            kind = _SYNC_LIBS.get(binds.get(_LAST_LIT, ""))
            return by_name(mgr.system_library(s, kind)) if s and kind else []
        if root in by_root:
            return by_name(str(x) for x in by_root[root])
    if slot in _FREE_SLOTS:
        return []
    return _general_pool(mgr, ctx)


def _edit_words(ctx, m) -> List[str]:
    """The words `!edit` names places with (#735): those of the places'
    labels. None in a team's view, where it is refused."""
    if m is None or _view(m, ctx) is not None:
        return []
    import editor
    import formula_index
    out: Set[str] = set()
    for sl in formula_index.match_slots(m):
        if sl.mode in editor.MODES:
            for w in editor.words_of(sl.where):
                out |= {w, w.rsplit(".", 1)[-1]}
    return by_name(out)


def _history_names(root: str, sub: Optional[str], binds: Dict[str, str],
                   mgr, m) -> Optional[List[str]]:
    """`!func history <name>` and its twins (#734): the definitions with
    earlier versions, removed ones too. None for another command."""
    word = sub if root == "system" else root
    lib = _SYSTEM_LIBS.get("zone" if word == "zone" else word) \
        or ("watchers" if word == "watch" else None)
    if lib not in DEFINITION_KINDS:
        return None
    if root == "system":
        return mgr.definition_log.names(binds.get("system", ""), lib)
    return m.history.definitions.names("", lib) if m is not None else []


def _named_slot(slot: str, root: str, sub: Optional[str],
                binds: Dict[str, str], mgr, ctx, m) -> Optional[List[str]]:
    """Placeholders that name one kind of thing (L151: they completed
    from the general name pool): their names, else None."""
    if slot == "name" and (sub in ("history", "revert") if root != "system"
                           else binds.get(_LAST_LIT) in ("history", "revert")) \
            or slot == "name" and root in ("zone", "tile") and sub == "def" \
            and binds.get(_LAST_LIT) in ("history", "revert"):
        return _history_names(root, sub, binds, mgr, m)
    if slot == "status":
        if root == "system":
            s = mgr.systems.get(binds.get("system", ""))
            return by_name(mgr.system_library(s, "status_definitions")) \
                if s else []
        return by_name(m.status_definitions) if m is not None else []
    if slot == "zone_def":
        return by_name(m.zone_definitions) if m is not None else []
    if slot == "shape":
        # #594: the shape words; a shape's own numbers are free
        return ["bounce", "burst", "cells:", "cone", "connected", "line", "rect",
                "spread"]
    if slot in ("holder", "dest_eid"):
        return _entity_ids(mgr, ctx)
    if slot == "action" and root == "status" and m is not None:
        d = m.status_definitions.get(binds.get("name", ""))
        acts = d.get("actions") if isinstance(d, dict) else None
        return by_name(acts) if isinstance(acts, dict) else []
    if slot == "action" and root in ("zone", "system"):
        return []                      # a new or a held action's name
    if slot != "name":
        return None
    if (root, sub) in (("as", "player"), ("as", "servername"),
                       ("match", "new"), ("match", "clone"),
                       ("store", "save"), ("map", "border")) \
            or sub == "effect" or (root == "team" and sub == "passive"):
        return []                      # a new name, a colour, an effect's
    if m is None:
        return None
    if root == "schedule":
        return by_name(str(sc.get("name")) for sc in m.scheduled
                      if isinstance(sc, dict) and sc.get("name"))
    if root == "emit":
        # The events some passive or zone answers (`event:<name>`).
        found: Set[str] = set()
        pools = [m.global_passives.values()]
        pools += [e.passives.values() for e in m.entities.values()]
        pools += [d.values() for d in m.team_passives.values()]
        pools += [d.values() for d in m.group_passives.values()]
        for pool in pools:
            for p in pool:
                for h in getattr(p, "hooks", None) or [p.when]:
                    if str(h).startswith("event:"):
                        found.add(str(h)[6:])
        return by_name(found)
    if root == "map" and sub == "layer":
        return by_name(_MAP_LAYERS)
    return None


def _rule_names(mgr, s) -> List[str]:
    """Every rule of system `s`: the engine's and its custom ones (#715)."""
    own = mgr.system_library(s, "custom_rules") if s is not None else {}
    return by_name(set(logic.RULES_REGISTRY) | set(own))


def _rulebook_paths(mgr, ctx, name: str, word: str,
                    marks_too: bool = False) -> List[str]:
    """The paths of system `name`'s rulebook data (#716), one segment at a
    time; without the private ones for a reader they are hidden from."""
    from vtt_commands import _data_reads_private
    s = mgr.systems.get(name)
    if s is None:
        return []
    tree, marks = mgr.system_data_tree(s)
    full = _data_reads_private(ctx, mgr)
    got = _var_paths(logic.read_system_data(tree, marks, "", {}, full), word)
    return by_name(set(got) | (set(marks) if marks_too and full else set()))


# `!system <sub>` library editors -> the library their `<name>` names.
_SYSTEM_LIBS = {"alias": "aliases", "tile": "tile_templates",
                "func": "formula_functions", "status": "status_definitions",
                "table": "tables", "macro": "macros",
                "zone": "zone_definitions", "damage": "damage_steps",
                "healing": "healing_steps", "selector": "selectors",
                "rule": "custom_rules"}
# `!match sync <kind>` -> the library named.
_SYNC_LIBS = {"aliases": "aliases", "tiles": "tile_templates",
              "funcs": "formula_functions", "statuses": "status_definitions",
              "tables": "tables", "macros": "macros",
              "zones": "zone_definitions", "damage": "damage_steps",
              "healing": "healing_steps", "selectors": "selectors"}


# Placeholders _slot_names knows a source for (used to tell slots from
# literal words inside groups).
_KIND_SLOTS = {"name", "template", "template_ref", "partial", "system", "map",
               "dest_match", "rule", "function", "team", "when", "hook_name", "dir",
               "region", "layers", "cmd", "command", "subcommand", "token",
               "slot", "corpse_id", "key", "path", "sub", "definition",
               "prefab", "tag", "filter", "facing", "step", "folder",
               "prefix", "group"}


# Placeholders _slot_names answers by an explicit case (beside the three
# sets above). Every placeholder a usage string names is in one of the
# four (L151): a new one completed from the general name pool (unit and
# system names where a number or a status goes) until someone noticed.
_CASE_SLOTS = {"action", "capability", "dest_eid", "holder", "other",
               "picture", "place", "player", "reaction", "request id", "shape", "status", "var_path",
               "zone_def"}


def _slot_drift() -> List[str]:
    """The placeholders of the registered usage strings that no set above
    decides; empty when every one is decided."""
    def slots_of(node: tuple, out: Set[str]) -> None:
        if node[0] == "slot":
            out.add(node[1])
        elif node[0] in ("seq", "alt"):
            for n in node[1]:
                slots_of(n, out)
        elif node[0] in ("opt", "star"):
            slots_of(node[1], out)
    names: Set[str] = set()
    bare: List[str] = []
    for root, meta in registry._help.items():
        tails = list(_usage_tails(meta.get("usage") or "", root))
        for sub in (meta.get("subs") or {}).values():
            tails += _usage_tails(sub.get("usage") or "", root)
        for t in tails:
            slots_of(_parse_seq(t, False), names)
            if "|" in _usage_tokens(t):
                # Alternatives outside brackets: the stray-word check would
                # read each `|` as a word the command takes.
                bare.append(f"`!{root} {t}`: `|` outside `<...>`")
            bare.extend(
                f"[{w}] of `!{root} {t[:40]}`"
                for w in re.findall(r"\[([a-z_]\w*)\]", t)
                if w not in _FLAG_WORDS and w not in _FREE_SLOTS
                and w not in _ENTITY_SLOTS and w not in _KIND_SLOTS
                and w not in _CASE_SLOTS)
    known = _FREE_SLOTS | _ENTITY_SLOTS | _KIND_SLOTS | _CASE_SLOTS
    # `=n`, `+n`, `key>=<value`, `sort:<var>`: values, not names
    # (_slot_names answers nothing for a placeholder that isn't a word).
    return by_name(n for n in names if n not in known
                  and re.fullmatch(r"[A-Za-z_][\w.,: -]*", n)) + bare


_DRIFT = _slot_drift()
if _DRIFT:
    raise RuntimeError(
        "completion.py: usage placeholder(s) " + ", ".join(_DRIFT)
        + " complete from no decided source: add each to _FREE_SLOTS "
          "(numbers, text, new names), _ENTITY_SLOTS, or a case in "
          "_slot_names listed in _CASE_SLOTS (a bracketed literal flag to "
          "vtt_commands._FLAG_WORDS).")


# ---- the entry point -------------------------------------------------------

def _split_words(text: str) -> Optional[List[str]]:
    """The words of `text` (quotes honoured), or None inside an open quote."""
    try:
        lex = shlex.shlex(escaped_apostrophes(text), posix=True)
        lex.whitespace_split = True
        lex.commenters = ""
        return list(lex)
    except ValueError:
        return None


# The options each shape takes (#594), and the words between two (#720).
_SHAPE_OPTIONS_OF = {
    "burst": ("from=", "metric=", "los", "los=", "min_cover="),
    "cone": ("from=", "end=", "origin=", "metric=", "los", "los=",
             "min_cover="),
    "line": ("width=", "los", "los=", "min_cover="),
    "rect": ("min_cover=",),
    "bounce": ("bounces=", "edges=", "bounce_all=", "los", "los="),
    "connected": ("same=", "edge=", "los", "los="),
    "spread": ("same=", "steps=", "los", "los="),
}


def _shape_words(args: List[str], word: str) -> Optional[List[str]]:
    """What goes on a shape typed so far in `args`: its own options and the
    words that put another one to it; None where a shape is to start."""
    at = next((i for i in range(len(args) - 1, 0, -1)
               if args[i].lower() in _SHAPE_OPTIONS_OF
               or args[i].lower().startswith("cells:")
               or args[i].lower() in SHAPE_JOINS), None)
    if at is None or args[at].lower() in SHAPE_JOINS:
        return None
    if at == len(args) - 1 and args[at].lower() in _SHAPE_OPTIONS_OF:
        return []                      # its numbers come first
    out = list(SHAPE_JOINS) + list(
        _SHAPE_OPTIONS_OF.get(args[at].lower(), ("cells:",)))
    if word.lower().startswith("same="):
        out += ["same=template", "same=tag:", "same=data:"]
    elif word.lower().startswith(("edge=", "edges=", "bounce_all=")):
        out += [word.lower().split("=", 1)[0] + "=yes"]
    return out


def slots_after(root: str, words: List[str]
                ) -> Tuple[Set[str], Set[str], bool]:
    """What may follow `words` in `root`'s usage forms: (the placeholders
    that go on with the words they have, `<text ...>` after `the gate`; the
    ones the next word would begin; whether a form is complete as it
    stands). The value of a `<field> <value ...>` (settings, no sentence) is
    named `field value`."""
    gram = _grammar(root)
    if gram is None:
        return set(), set(), False
    walk = _Walk(_alias_words(root, [w for w in words
                                     if not _OPTION_WORD.match(w)]))
    ends: List[bool] = []
    walk.visit(gram, 0, {}, lambda i, b: ends.append(
        i == len(walk.words) and _NO_WORDS not in b))
    slots = [(node[1], binds) for node, binds in walk.expect
             if node[0] == "slot"]
    return ({"field value" if s == "value" and "field" in b else s
             for s, b in slots if s in b},
            {s for s, b in slots if s not in b}, any(ends))


def _inner_words(root: str, words: List[str]) -> Optional[List[str]]:
    """The words of the command a `!dry` or an `!at` runs, once its own
    words stand; None for another command."""
    own = {"dry": 1, "at": 3}.get(root)
    if own is None or len(words) < own:
        return None
    rest = list(words[own:])
    if rest:
        rest[0] = rest[0].lstrip("!")
    return rest


def _command_candidates(words: List[str], word: str, mgr, ctx) -> List[str]:
    """Candidates for `word` after the command words `words` (root first,
    no `!`)."""
    if not words:
        m = _match(mgr, ctx)
        names = set(registry._handlers) | (set(m.aliases) if m else set())
        return by_name(names)
    root = words[0].lower()
    m = _match(mgr, ctx)
    if root not in registry._handlers and m is not None and root in m.aliases:
        exp = _split_words(logic.entry_body(m.aliases[root])) or []
        if exp:
            return _command_candidates(exp + words[1:], word, mgr, ctx)
    # The command a `!dry` or an `!at` runs completes as its own line.
    inner = _inner_words(root, words)
    if inner is not None:
        return _command_candidates(inner, word, mgr, ctx)
    if root in ("batch", "foreach"):
        # `ent hp a 5; ent ...`: a `;` ending a word separates too.
        words = [w for t in words for w in (
            (t[:-1], ";") if len(t) > 1 and t.endswith(";") else (t,))]
    if root in ("batch", "foreach") and ";" in words:
        tail = words[len(words) - words[::-1].index(";"):]
        return _command_candidates([w.lstrip("!") for w in tail], word,
                                   mgr, ctx)
    gram = _grammar(root)
    if gram is None:
        return []
    args = [w for w in words[1:] if not _OPTION_WORD.match(w)]
    args = _alias_words(root, args)
    sub = args[0].lower() if args else None
    walk = _Walk(args)
    walk.visit(gram, 0, {}, lambda i, b: None)
    out: Set[str] = set()
    for node, binds in walk.expect:
        if node[0] == "lit":
            out.add(node[1])
            if node[1] == "group:" and word.lower().startswith("group:") \
                    and m is not None and _view(m, ctx) is None:
                out |= {f"group:{g}" for g in m.groups}
        elif node[1] == "shape" and _shape_words(args, word) is not None:
            out.update(_shape_words(args, word))
        else:
            try:
                out.update(_slot_names(node[1], root, sub, binds, word,
                                       mgr, ctx))
            except Exception:
                pass             # a name source that can't be read: skip
    if "full" in out and m is not None and root in ("ent", "map", "state",
                                                     "list"):
        # `full` (omniscient, or private vars too) is for hosts: a player
        # is refused it, so it isn't offered (L46).
        if not _acts_host(ctx, m):
            out.discard("full")
    if root == "map" and not args and m is not None:
        out |= set(_map_names(m, ctx))   # `!map <name>` renders that map
    if "=" not in word:
        # `[key=value ...]` names no option: the args a template declares
        # stand in for it on a spawn or a give (#627).
        # A key holding a placeholder (`set.<path>=`, #274) offers its
        # literal head (`set.`), which the word continues.
        out |= {(k.split("<", 1)[0] if "<" in k else f"{k}=")
                for k in walk.keys if k != "key"}
        if root == "template" and sub == "spawn" and len(args) > 2:
            # A spawn at a cell takes no zone (#502).
            out -= {"in=", "fit="}
        if "key" in walk.keys and root == "template" \
                and sub in ("spawn", "give") and len(args) > 1:
            name = args[1].lower()
            if name in _readable_template_names(mgr, ctx):
                tpl = (getattr(mgr, "templates", {}) or {}).get(name)
                decl = tpl.get("args") if isinstance(tpl, dict) else None
                out |= {f"{k}=" for k in (decl or {})}
    elif root == "edit" and word.lower().startswith(("system=",
                                                     "template=")):
        key = word.partition("=")[0].lower()
        out |= {f"{key}={n}" for n in (
            mgr.systems if key == "system" else
            _readable_template_names(mgr, ctx))}
    elif (word.lower().startswith("map=") and "map" in walk.keys
          and m is not None):
        out |= {f"map={n}" for n in _map_names(m, ctx)}
    elif (word.lower().startswith("in=") and "in" in walk.keys
          and root == "template" and m is not None):
        # #502: a spawn in a zone, the zones the channel's view sees.
        out |= {f"in={n}" for n in _zones(m, ctx)}
    elif (word.lower().startswith("layers=") and "layers" in walk.keys
          and root == "template"):
        # #673: partials, one after a comma each.
        head, _, _last = word.partition("=")[2].rpartition(",")
        pre = f"layers={head}," if head else "layers="
        out |= {pre + n for n in _readable_template_names(mgr, ctx)
                if mgr.templates[n].get("kind") == "partial"}
    elif (word.lower().startswith("from=") and "from" in walk.keys
          and root == "map"):
        out |= {f"from={n}" for n in getattr(mgr, "prefabs", {}) or {}}
    elif (root == "zone" and word.lower().startswith("def=")
          and "def" in walk.keys and m is not None
          and _view(m, ctx) is None):
        out |= {f"def={n}" for n in m.zone_definitions}
    else:
        # An option whose values are fixed words (`follow=team|off|default`,
        # `save_entities_inside=<on|off>`): the words its usage names.
        # One that names a unit (`from=<eid>`): the units, and the dead ones
        # an undo can bring back.
        key = word.split("=", 1)[0].lower()
        if key in walk.keys:
            out |= {f"{key}={v}" for v in _option_words(root, key)}
            if _option_names_unit(root, sub, key):
                out |= {f"{key}={v}" for v in _entity_ids(mgr, ctx) + (
                    _corpse_ids(mgr, ctx) if root in ("undo", "history")
                    else [])}
    return by_name(out)


def _option_names_unit(root: str, sub: Optional[str], key: str) -> bool:
    """Whether a `key=<eid>` / `key=<unit>` option of the command (its
    subcommand's usage, else the root's) takes a unit."""
    meta = registry._help.get(root) or {}
    text = ((meta.get("subs") or {}).get(sub or "") or meta).get("usage") or ""
    return re.search(r"(?<![\w.])" + re.escape(key) + r"=<(eid|unit)>",
                     text) is not None


def _option_words(root: str, key: str) -> List[str]:
    """The fixed values a `key=<a|b>` / `key=a|b` option of `root`'s
    usage names (none for a placeholder value)."""
    meta = registry._help.get(root) or {}
    texts = [meta.get("usage") or ""] + [
        (sub.get("usage") or "") for sub in (meta.get("subs") or {}).values()]
    found: Set[str] = set()
    for text in texts:
        for mt in re.finditer(re.escape(key) + r"=<?([A-Za-z_|]+)>?", text):
            vals = mt.group(1).split("|")
            if len(vals) > 1:
                found |= {v for v in vals if v}
    return by_name(found)


def complete(text: str, mgr, ctx) -> Tuple[int, List[str]]:
    """Tab completion for one command line (see _complete). A line long
    enough to run the grammar walk past Python's recursion limit (a `!find`
    of 150 selector words) offers nothing (it raised)."""
    try:
        return _complete(text, mgr, ctx)
    except RecursionError:
        return len(text), []


def _complete(text: str, mgr, ctx) -> Tuple[int, List[str]]:
    """Tab completion for one command line. `text` is the line up to the
    cursor. Returns (start, candidates): the word being completed is
    text[start:], and each candidate is a whole replacement for it that
    starts with it (case-insensitively). Candidates ending in `.`, `=` or
    `:` continue the word (no space after them)."""
    stripped = text.lstrip()
    lead = len(text) - len(stripped)
    if not stripped.startswith("!"):
        return len(text), []
    body = stripped[1:]
    if body[:1].isspace():
        return len(text), []
    # Completion runs outside a command: read as the command would (the
    # caller's private-var reader, the workspace), so what a read hides
    # (a private container's actions under private_container_effects
    # hide) isn't offered either (L46).
    from vtt_commands import _var_reader
    try:
        reader = _var_reader(ctx, mgr, mgr.active_by_channel.get(
            getattr(ctx, "channel_key", None)))
    except Exception:
        reader = None
    t1 = logic.VAR_READER.set(reader)
    t2 = logic.CURRENT_WORKSPACE.set(mgr)
    try:
        got = _formula_complete(text, body, mgr, ctx)
    except Exception:
        got = None
    finally:
        logic.CURRENT_WORKSPACE.reset(t2)
        logic.VAR_READER.reset(t1)
    if got is not None:
        return got
    root, _sp, tail = body.partition(" ")
    if "#" in tail and _reason_cut(root.lower(), tail) \
            is not None:
        return len(text), []            # typing the reason (#722)
    words = _split_words(body)
    if words is None:
        return len(text), []
    if body and not body[-1].isspace() and words:
        word = words.pop()
    else:
        word = ""
    start = len(text) - len(word)
    if not words and start == lead:
        start += 1                      # the `!` stays
    t1 = logic.VAR_READER.set(reader)
    t2 = logic.CURRENT_WORKSPACE.set(mgr)
    try:
        cands = _command_candidates(words, word, mgr, ctx)
    finally:
        logic.CURRENT_WORKSPACE.reset(t2)
        logic.VAR_READER.reset(t1)
    low = word.lower()
    # A name of several words (a player's, a save's) is typed in quotes.
    return start, [f'"{c}"' if " " in c and c[:1] != '"' else c
                   for c in cands if c.lower().startswith(low)]


# ---- formulas (#194) --------------------------------------------------------
# Inside an open quote whose usage slot takes a formula (`!eval "...`,
# a passive's, watcher's, hook's or tick's formula, a `condition=` /
# `until=` / `tally=` option, a formula rule's value) and inside an
# unclosed `$(` anywhere, Tab completes the formula under the cursor:
# built-in functions and the match's `!func`s, unit ids after `entity[`,
# that unit's vars after `entity[x].`, match vars after `match.`, the
# names and paths of `zone[...]`, `team[...]`, ... (#373, #488), keyword
# names inside a call's parentheses, and the names the slot's hook binds.
_FORMULA_SLOTS = frozenset({"formula", "expr", "expression", "body",
                            "condition", "effect"})
_FORMULA_OPTIONS = frozenset({"condition", "until", "tally"})
_FORMULA_IDENT = re.compile(r"[A-Za-z_]\w*$")


def _open_quote(body: str) -> Optional[int]:
    """The index just past the quote `body` leaves open (shlex's posix
    rules: `\\` escapes outside single quotes), or None when none is."""
    quote, i, start = None, 0, None
    while i < len(body):
        c = body[i]
        if quote is None:
            if c == "\\":
                i += 2
                continue
            if c in "\"'" and not _apostrophe(body, i):
                quote, start = c, i + 1
        elif c == quote:
            quote = None
        elif c == "\\" and quote == '"':
            i += 2
            continue
        i += 1
    return start if quote is not None else None


def _dollar_open(word: str) -> Optional[int]:
    """The index just past the last `$(` of `word` its parentheses leave
    open, or None."""
    depth_at: List[int] = []
    i = 0
    while i < len(word):
        if word.startswith("$(", i):
            depth_at.append(i + 2)
            i += 2
            continue
        if word[i] == "(" and depth_at:
            depth_at.append(-1)
        elif word[i] == ")" and depth_at:
            depth_at.pop()
        i += 1
    opens = [d for d in depth_at if d >= 0]
    return opens[-1] if opens else None


def _formula_slot(before: str, mgr, ctx) -> Optional[Tuple[str, Set[str],
                                                            List[str]]]:
    """Whether the quote opened after `before` (the command line up to it,
    no `!`) is a formula: (mode, hook kinds, parameter names), or None."""
    words = _split_words(before)
    if not words:
        return None
    attached = "" if before[-1:].isspace() else words.pop()
    if attached:
        key = attached[:-1].lower() if attached.endswith("=") else ""
        if key in _FORMULA_OPTIONS:
            return "eval", set(), []
        return None
    root = words[0].lower()
    m = _match(mgr, ctx)
    if root not in registry._handlers and m is not None and root in m.aliases:
        exp = _split_words(logic.entry_body(m.aliases[root])) or []
        if exp:
            words = exp + words[1:]
            root = words[0].lower()
    while (inner := _inner_words(root, words)):
        words, root = inner, inner[0].lower()
    gram = _grammar(root)
    if gram is None:
        return None
    args = [w for w in words[1:] if not _OPTION_WORD.match(w)]
    args = _alias_words(root, args)
    sub = args[0].lower() if args else None
    walk = _Walk(args)
    walk.visit(gram, 0, {}, lambda i, b: None)
    for node, binds in walk.expect:
        if node[0] != "slot":
            continue
        slot = node[1]
        if root == "system" and sub == "set" and slot == "value":
            rule = binds.get("key", binds.get("rule", ""))
            home = mgr.systems.get(binds.get("system", binds.get("name",
                                                                 "")))
            key = mgr.rule_key(home, rule) if home is not None else rule
            mode = (mgr.rule_info(home, key)[0].get("formula")
                    if home is not None and key else None)
            if mode:
                return ("eval" if mode == "expression" else "exec",
                        set(), [])
            continue
        if slot not in _FORMULA_SLOTS:
            continue
        if slot == "body" and (root == "macro"
                               or (root == "system" and sub == "macro")):
            continue
        if slot == "effect" and not (root == "watch" or (
                root == "system" and sub == "watch")):
            continue
        hooks: Set[str] = set()
        when = binds.get("when")
        lit = binds.get(_LAST_LIT, "")
        if root in ("watch",) or (root == "system" and sub == "watch"):
            hooks.add("watcher")
        elif (root == "status" and sub == "tick") or (
                root == "system" and lit == "tick"):
            hooks.add("status_tick")
        elif when:
            pre = ("tile:" if root == "tile" or (root == "system"
                                                 and sub == "tile")
                   else "zone:" if root == "zone" or (root == "system"
                                                      and sub == "zone")
                   else "")
            hooks |= {pre + w for w in when.split(",") if w}
        params = [p.split("=")[0] for p in
                  (binds.get("params") or "").split(",") if p] \
            if root == "func" or (root == "system" and sub == "func") else []
        mode = "eval" if slot in ("condition", "expr", "expression") \
            else "exec"
        return mode, hooks, params
    return None


def _formula_head_drift() -> List[str]:
    """The usage forms ending in a formula that vtt_commands._FORMULA_HEADS
    doesn't find: there a formula typed without quotes around it would lose
    its own. Empty when every one is found."""
    def forms(node: tuple) -> List[List[Tuple[str, str]]]:
        kind = node[0]
        if kind in ("lit", "slot"):
            return [[(kind, node[1])]]
        if kind == "alt":
            return [f for n in node[1] for f in forms(n)]
        if kind == "opt":
            return [[]] + forms(node[1])
        if kind == "star":
            return forms(node[1])
        if kind == "seq":
            out: List[List[Tuple[str, str]]] = [[]]
            for n in node[1]:
                out = [a + b for a in out for b in forms(n)][:4000]
            return out
        return [[]]                                       # option keys
    bad: List[str] = []
    for root in registry._help:
        # A macro's body is command text, `!watch add` takes two formulas,
        # `!assert` has a reader of its own, `!zone color` takes a colour.
        if root in ("macro", "watch", "assert", "simulate"):
            continue
        gram = _grammar(root)
        for form in forms(gram) if gram else ():
            if not form or form[-1][0] != "slot" \
                    or form[-1][1] not in _FORMULA_SLOTS - {"effect"} \
                    or [w for _k, w in form[:2]] in (
                        ["macro", "set"], ["watch", "add"],
                        ["color", "name"]):
                continue
            head = "".join(("zz" if k == "slot" and w[:2] != "--" else w)
                           + " " for k, w in form[:-1])
            got = _formula_tail(root, head + "a + 'b c'")
            if got is None or got[1] != "a + 'b c'":
                bad.append(f"!{root} {head}<{form[-1][1]}>")
    return by_name(set(bad))


_HEAD_DRIFT = _formula_head_drift()
if _HEAD_DRIFT:
    raise RuntimeError(
        "vtt_commands._FORMULA_HEADS misses the formula of "
        + ", ".join(f"`{f}`" for f in _HEAD_DRIFT)
        + ": add what stands before it.")


def _innermost_call(code: str) -> Optional[str]:
    """The function whose parentheses `code` (strings blanked) ends
    inside, or None."""
    depth = 0
    for i in range(len(code) - 1, -1, -1):
        c = code[i]
        if c in ")]}":
            depth += 1
        elif c in "([{":
            if depth == 0:
                if c != "(":
                    return None
                m_ = re.search(r"([A-Za-z_]\w*)\s*$", code[:i])
                return m_.group(1) if m_ else None
            depth -= 1
    return None


def _call_keywords(fname: str) -> List[str]:
    """The keyword names a call of built-in `fname` takes: its documented
    names and the code's own (no engine-internal ones)."""
    spec = formula.builtin_specs().get(fname)
    if spec is None:
        return []
    names = set(spec.keywords)
    names |= set((formula.DOC_KEYWORDS or {}).get(fname, {}))
    # The code's own spelling of a documented name (`eid_t`) stays out.
    names -= set((formula.DOC_KEYWORDS or {}).get(fname, {}).values())
    return by_name(n for n in names if not n.startswith("_")
                  and n not in ("cover_default", "body", "body_rect"))


_STORE_OPEN = re.compile(r"(?<![\w.\]])({})\[\s*([\w-]*)$".format(
    "|".join(formula.STORE_FORMS)))
_STORE_PATH = re.compile(
    r"(?<![\w.\]])({})\[\s*([\w-]+)\s*\]\.([\w.]*)$".format(
        "|".join(formula.STORE_FORMS)))
_RULE_PATH = re.compile(r"(?<![\w.\]])rule\.(\w*)$")


def _status_paths(m, eid: Optional[str], ctx, frag: str) -> List[str]:
    """`status[<unit>].` paths: the statuses the view sees on the unit and
    the defined ones, then a status's fields."""
    tree: Dict[str, Any] = {}
    for name, d in m.status_definitions.items():
        data = d.get("data") if isinstance(d, dict) else None
        tree[name] = {"level": 1, "duration": 1,
                      **(data if isinstance(data, dict) else {})}
    if eid is not None:
        held = m.presented_statuses(m.entities[eid], _view(m, ctx))
        for name, inst in held.items():
            tree[name] = {**tree.get(name, {}),
                          **(inst if isinstance(inst, dict) else {})}
    return _var_paths(tree, frag)


def _store_candidates(code: str, m, mgr, ctx
                      ) -> Optional[Tuple[int, List[str]]]:
    """Completion inside `zone[`, after `zone[lava].` and after `rule.`:
    the names and paths the caller may read, as `!ent var_add` and
    `!status` complete them. None elsewhere."""
    mt = _RULE_PATH.search(code)
    if mt:
        frag = mt.group(1)
        s = mgr.systems.get(m.system_name) if m is not None else None
        return len(frag), [r for r in _rule_names(mgr, s)
                           if r.startswith(frag)]
    mt = _STORE_OPEN.search(code)
    if mt:
        kind, frag = mt.groups()
        if m is None:
            return len(frag), []
        names = {"zone": lambda: _zones(m, ctx),
                 "team": lambda: ["self"] + _teams(mgr, ctx),
                 "map": lambda: ["self"] + _map_names(m, ctx),
                 "group": lambda: _group_names(m, ctx),
                 "player": lambda: _players(mgr, m, ctx),
                 "status": lambda: ["self"] + _entity_ids(mgr, ctx),
                 "tile": lambda: ["self"] + _entity_ids(mgr, ctx),
                 "corpse": lambda: _corpse_ids(mgr, ctx)}[kind]()
        return len(frag), [f"{n if n.isidentifier() else repr(n)}]."
                           for n in names if n.startswith(frag)]
    mt = _STORE_PATH.search(code)
    if mt is None:
        return None
    kind, name, frag = mt.groups()
    if m is None:
        return len(frag), []
    from vtt_commands import _var_reader
    reader = _var_reader(ctx, mgr, mgr.active_by_channel.get(
        getattr(ctx, "channel_key", None)))
    if kind == "status":
        paths = _status_paths(m, name if name in _entity_ids(mgr, ctx)
                              else None, ctx, frag)
    elif kind == "corpse":
        paths = _var_paths(_corpse_vars(mgr, ctx, name), frag)
    elif kind == "tile":
        paths = []
    else:
        paths = _store_paths(m, ctx, (kind, name), reader, frag)
    return len(frag), [p for p in paths if p.startswith(frag)]


def _formula_candidates(ftext: str, mgr, ctx, hooks: Set[str],
                        params: List[str], safe_only: bool
                        ) -> Tuple[int, List[str]]:
    """(the length of the fragment being completed, candidates) for the
    formula text `ftext` up to the cursor."""
    code = formula._code_only(ftext)
    if code.count("'") % 2 or code.count('"') % 2:
        return 0, []                     # inside a string literal
    m = _match(mgr, ctx)
    mt = re.search(r"entity\[\s*([\w-]*)$", code)
    if mt:
        frag = mt.group(1)
        return len(frag), [f"{i}]." for i in _entity_ids(mgr, ctx)
                           if i.startswith(frag)]
    mt = re.search(r"entity\[\s*['\"]?([\w-]+)['\"]?\s*\]\.([\w.]*)$", code)
    if mt:
        eid, frag = mt.group(1), mt.group(2)
        if m is None or eid not in _entity_ids(mgr, ctx):
            return len(frag), []
        from vtt_commands import _var_reader
        reader = _var_reader(ctx, mgr, mgr.active_by_channel.get(
            getattr(ctx, "channel_key", None)))
        tree = (m.reader_vars(m.entities[eid], None, reader)
                if reader is not None else m.entities[eid].vars)
        return len(frag), [p for p in _var_paths(tree, frag)
                           if p.startswith(frag)]
    mt = re.search(r"(?<![\w.\]])match\.([\w.]*)$", code)
    if mt:
        frag = mt.group(1)
        if m is None or _view(m, ctx) is not None:
            return len(frag), []
        return len(frag), [p for p in _var_paths(m.vars, frag)
                           if p.startswith(frag)]
    got = _store_candidates(code, m, mgr, ctx)
    if got is not None:
        return got
    mt = _FORMULA_IDENT.search(code)
    frag = mt.group(0) if mt else ""
    if frag and code[:len(code) - len(frag)].endswith("."):
        return len(frag), []             # an attribute: nothing known
    names: Set[str] = set()
    funcs = set(formula.ARG_SAFE_FUNC_NAMES) if safe_only else (
        set(formula._MATCH_FUNC_NAMES) | set(formula._ALLOWED_FUNCS))
    if m is not None and not safe_only:
        funcs |= set(m.formula_functions)
    names |= {f"{f}(" for f in funcs}
    names |= {"entity[", "match."} if not safe_only else {"entity["}
    names |= {f"{k}[" for k in formula.STORE_FORMS} | {"rule."}
    names |= set(formula._ENTITY_TOKEN_NAMES) | set(formula.ALWAYS_BOUND)
    names |= {"true", "false", "none"} | set(params)
    for kind in hooks:
        names |= set(formula.hook_bindings(kind) or ())
    call = _innermost_call(code[:len(code) - len(frag)])
    if call and re.search(r"[(,]\s*$", code[:len(code) - len(frag)]):
        names |= {f"{k}=" for k in _call_keywords(call)}
    return len(frag), by_name(n for n in names if n.startswith(frag))


def _formula_complete(text: str, body: str, mgr, ctx
                      ) -> Optional[Tuple[int, List[str]]]:
    """Formula completion for `text` (the line up to the cursor; `body`
    is it after the `!`), or None when the cursor isn't in a formula."""
    q = _open_quote(body)
    if q is not None:
        inside = body[q:]
        d = _dollar_open(inside)
        if d is not None:
            n, cands = _formula_candidates(inside[d:], mgr, ctx, set(), [],
                                           True)
            return len(text) - n, cands
        root, _sp, tail = body.partition(" ")
        bare = _formula_tail(root.lower(), tail)
        if bare is not None and not re.match(r"\w+=[\"']", bare[1]):
            return len(text), []         # a text inside an unquoted formula
        slot = _formula_slot(body[:q - 1], mgr, ctx)
        if slot is not None:
            mode, hooks, params = slot
            n, cands = _formula_candidates(inside, mgr, ctx, hooks, params,
                                           False)
            return len(text) - n, cands
    # A formula typed without quotes around it.
    root, _sp, tail = body.partition(" ")
    typed = None if body[-1:].isspace() else _formula_tail(root.lower(), tail)
    if typed is not None and not typed[2]:
        slot = _formula_slot(f"{root} {typed[0]}", mgr, ctx)
        d = _dollar_open(typed[1])
        if slot is not None and d is None:
            n, cands = _formula_candidates(typed[1], mgr, ctx, slot[1],
                                           slot[2], False)
            word = re.search(r"(?<=\s)\w+$", typed[1])
            if n and word and root.lower() != "system":
                # An option of the command may follow the formula.
                keys = _FORMULA_END_KEYS.get(root.lower(), "").split("|")
                cands = by_name(set(cands) | {
                    k + "=" for k in keys if k.startswith(word.group())})
            if n or cands:
                return len(text) - n, cands
    if q is not None:
        return None
    words = _split_words(body)
    if not words or body[-1:].isspace():
        return None
    d = _dollar_open(words[-1])
    if d is None:
        return None
    n, cands = _formula_candidates(words[-1][d:], mgr, ctx, set(), [], True)
    return len(text) - n, cands


def common_prefix(cands: Iterable[str]) -> str:
    """The longest prefix every candidate shares (case-sensitive)."""
    cands = list(cands)
    if not cands:
        return ""
    lo, hi = min(cands), max(cands)
    i = 0
    while i < len(lo) and i < len(hi) and lo[i] == hi[i]:
        i += 1
    return lo[:i]


def word_gap(candidate: str) -> str:
    """The space after a completed word; none after one that goes on
    (`inventory.`, `metric=`, `near:`, `floor(`, `entity[`)."""
    return "" if candidate.endswith((".", "=", ":", "(", "[")) else " "


def picked_option(answer: str, options: List) -> object:
    """What a typed answer to a list of choices means: the option it spells,
    else the one it numbers (`1` from [2, 1] is the 1), else itself."""
    if answer in [str(o) for o in options] or not answer.isdecimal():
        return answer
    i = int(answer) - 1
    return options[i] if 0 <= i < len(options) else answer


def answer_hint(need) -> str:
    """What to type at a prompt for a choice (a ChoiceNeeded, or None for a
    plain list)."""
    kind = getattr(need, "kind", "one")
    if kind == "many":
        return (f"{need.how_many()}: values or numbers with commas "
                f"between, `1,3`"
                + (", or 'none'" if need.up_to else ""))
    if kind == "split":
        return (f"{need.how_many()}: `<value or number>:<amount>` with "
                f"commas between, `1:3,2:2`"
                + (", or 'none'" if need.up_to else ""))
    return "type a value"


def picked_answer(answer: str, options: List, need=None) -> object:
    """A typed answer to choice `need` with the options it numbers spelled
    out (`1,3`, `1:3,2:2`); picked_option for a choice of one."""
    kind = getattr(need, "kind", "one")
    if kind not in ("many", "split"):
        return picked_option(answer, options)
    try:
        need.read(answer)
        return answer
    except ValueError:
        pass
    out = []
    for piece in answer.split(","):
        name, colon, n = (piece.rpartition(":") if kind == "split"
                          else (piece, "", ""))
        got = picked_option(name.strip(), options)
        out.append(f"{got}{colon}{n.strip()}")
    return ",".join(out)


def apply_completion(text: str, mgr, ctx) -> Tuple[str, List[str]]:
    """Bash-style: (new text, candidates to list). One candidate replaces
    the word (plus its word_gap); several
    extend it to their common prefix and are returned for listing when
    nothing could be added."""
    start, cands = complete(text, mgr, ctx)
    word = text[start:]
    if not cands:
        return text, []
    if len(cands) == 1:
        c = cands[0]
        return text[:start] + c + word_gap(c), []
    pre = common_prefix(cands)
    if len(pre) > len(word):
        return text[:start] + pre, []
    return text, cands


def format_candidates(cands: List[str]) -> str:
    """A candidate listing for a log / terminal, capped at LIST_CAP."""
    shown = cands[:LIST_CAP]
    more = len(cands) - len(shown)
    return "  ".join(shown) + (f"  …and {more} more" if more > 0 else "")
