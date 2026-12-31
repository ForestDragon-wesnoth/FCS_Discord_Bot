"""player_data.py — what belongs to a person (#710): hero points that
outlive a character, a win count, preferences, notes.

`MatchManager.player_data` is the server's store: {user id: {"name": the
name shown, "data": {...}}}, saved in players.json. Formulas and commands
name a player `player:<name>`, `player:<id>` or `player:me` (whoever typed
the command) wherever they name a team's or a zone's store
(logic.parse_store_ref).

A command's writes wait on the match they were made from
(`Match.player_writes`, in its state while they wait), so whatever puts the
match back (a failed action, `!batch strict`, `!simulate`, a forecast)
drops them. Reads see them at once. `settle` applies them when the typed
command ends, and notes each change in that match's undo history
(MatchHistory.player_log), which `take_back` reads when an undo passes it.

A journal entry carries what its command read (PREFAB_READS "players"); a
replay reads that copy and its own writes are dropped.
"""
from __future__ import annotations
import json
import re
from typing import Any, Dict, List, Optional, Set, Tuple, TYPE_CHECKING

import logic
from logic import (NotFound, VTTError, _dict_set_path, _own_value, brief_value,
                   check_no_value_ancestor, check_store_path, jcopy,
                   same_value, store_clamp_key_error)

if TYPE_CHECKING:
    from logic import Match, MatchManager

# An op waiting on a match: [serial, user id, path, written (False =
# deleted), value, the undo history's sequence as it was written, mark].
# Path "" is the whole record, its value {"name", "data"}. Marks: "" a
# formula's or a store command's write, "typed" a `!player` command's,
# "own" one of a player's own paths (no undo step, no journal entry),
# "undo" an undo taking a change back.
Op = List[Any]
SERIAL, UID, PATH, HAS, VALUE, SEQ, MARK = range(7)

# The first words of the undo reply's line about player data.
TAKEN_BACK = "Player data taken back: "
LEFT_ALONE = "⚠️ Player data changed since, left as it is: "
PUT_FORWARD = "Player data changed again: "

_MENTION = re.compile(r"<@!?(\d+)>")
_NAME_MAX = 100


def workspace() -> "MatchManager":
    ws = logic.CURRENT_WORKSPACE.get()
    if ws is None:
        raise VTTError("player data is read and written while a command "
                       "runs.")
    return ws


# ---- who -------------------------------------------------------------------
def seen(ws: "MatchManager", uid: Optional[str], name: str) -> None:
    """User `uid` typed a command, shown as `name`: a name formulas may
    use, and the one their record shows from now on."""
    if not uid:
        return
    name = str(name)[:_NAME_MAX]
    ws.players_seen[uid] = name
    rec = ws.player_data.get(uid)
    if rec is not None and rec["name"] != name:
        ws.player_data[uid] = {**rec, "name": name}


def _waiting(ws: "MatchManager", m: Optional["Match"]) -> List["Match"]:
    """The matches with writes waiting, `m` among them when it isn't (or no
    longer) one of the server's."""
    out = [x for x in ws.matches.values() if x.player_writes]
    if m is not None and m.player_writes and all(x is not m for x in out):
        out.append(m)
    return out


def _ops(ws: "MatchManager", m: Optional["Match"],
         uid: Optional[str] = None) -> List[Op]:
    return sorted((op for x in _waiting(ws, m) for op in x.player_writes
                   if uid is None or op[UID] == uid),
                  key=lambda op: op[SERIAL])


def records(ws: "MatchManager", m: Optional["Match"]) -> Dict[str, str]:
    """{user id: name} of everyone with a record, waiting writes in."""
    out = {uid: rec["name"] for uid, rec in ws.player_data.items()}
    for op in _ops(ws, m):
        if op[PATH] or op[HAS]:
            name = (op[VALUE].get("name") if not op[PATH]
                    else ws.players_seen.get(op[UID]))
            out.setdefault(op[UID], str(name or op[UID]))
        else:
            out.pop(op[UID], None)
    return out


def known(ws: "MatchManager", m: Optional["Match"]) -> Dict[str, str]:
    """{user id: name} of everyone a name may mean: the records, and who
    typed a command since the bot started."""
    return {**records(ws, m), **ws.players_seen}


def find(ws: "MatchManager", m: Optional["Match"], token: str
         ) -> Tuple[Optional[str], str]:
    """(user id, "") for the player `token` names, or (None, why not)."""
    hit = _MENTION.fullmatch(token)
    if hit:
        return hit.group(1), ""
    pool = known(ws, m)
    if token in pool:
        return token, ""
    same = [u for u, n in pool.items() if n == token] or \
        [u for u, n in pool.items() if n.lower() == token.lower()]
    if len(same) == 1:
        return same[0], ""
    if same:
        return None, (f"{len(same)} players are named `{token}`; use the id: "
                      + ", ".join(f"`{u}`" for u in sorted(same)) + ".")
    return None, (f"No player `{token}` is known here. Someone is once they "
                  f"typed a command since the bot started or have player "
                  f"data; `!player new <name|@mention>` starts a record.")


def resolve(m: Optional["Match"], token: Any) -> str:
    """The user id the player word of `player:<word>` means."""
    ws = workspace()
    t = str(token).strip()
    if t.lower() == "me":
        me = logic.ME_USER.get()
        if not me:
            raise NotFound("`player:me` is whoever typed the command, and "
                           "nobody did here.")
        return me
    rep = _replayed()
    if rep is not None and t in rep["names"]:
        uid, why = rep["names"][t], f"No player `{t}` was known here."
    else:
        uid, why = find(ws, m, t)
    reads = logic.PREFAB_READS.get()
    if reads is not None:
        reads.setdefault("players", {}).setdefault("names", {})[t] = uid
    if uid is None:
        raise NotFound(why)
    return uid


def name_of(ws: "MatchManager", m: Optional["Match"], uid: str) -> str:
    return known(ws, m).get(uid, uid)


def label(m: Optional["Match"], token: Any) -> str:
    return f"player `{name_of(workspace(), m, resolve(m, token))}`"


def means_user(token: Any, user: Optional[str]) -> bool:
    """Whether the typed word `token` names user `user` themselves."""
    if not user:
        return False
    t = str(token).strip()
    if t.lower() == "me" or t == user:
        return True
    ws = logic.CURRENT_WORKSPACE.get()
    return ws is not None and find(ws, None, t)[0] == user


# ---- reading ---------------------------------------------------------------
def _replayed() -> Optional[Dict[str, Any]]:
    """What the journal entry a replay runs recorded, else None."""
    rep = logic.PREFAB_REPLAY.get()
    rep = rep.get("players") if rep is not None else None
    if not isinstance(rep, dict):
        return None
    return {"names": rep.get("names") or {}, "data": rep.get("data") or {}}


def _base(ws: "MatchManager", uid: str) -> Dict[str, Any]:
    """The data of `uid` as the command found it."""
    rep = _replayed()
    if rep is not None and uid in rep["data"]:
        return rep["data"][uid]
    rec = ws.player_data.get(uid)
    return rec["data"] if rec is not None else {}


def _note_read(ws: "MatchManager", uid: str, key: Optional[str]) -> None:
    """Record for the journal that the command read `key` of `uid`'s data
    (None = all of it)."""
    reads = logic.PREFAB_READS.get()
    if reads is None:
        return
    rec = reads.setdefault("players", {}).setdefault("data", {}).setdefault(
        uid, {})
    base = _base(ws, uid)
    for k in [key] if key is not None else list(base):
        if k not in rec:
            if k in base:
                rec[k] = base[k]
        elif not same_value(rec[k], base.get(k, logic._MISSING)):
            # A run nested in the command changed it meanwhile.
            logic._journal_as_state()


def _apply(data: Dict[str, Any], op: Op) -> Dict[str, Any]:
    """`data` with `op` in it (changed in place unless the op is the whole
    record)."""
    path = op[PATH]
    if not path:
        return jcopy(op[VALUE]["data"]) if op[HAS] else {}
    if op[HAS]:
        _dict_set_path(data, path, jcopy(op[VALUE]))
        return data
    cur: Any = data
    keys = path.split(".")
    for k in keys[:-1]:
        cur = cur.get(k) if isinstance(cur, dict) else None
    if isinstance(cur, dict):
        cur.pop(keys[-1], None)
    return data


def _view(ws: "MatchManager", m: Optional["Match"], uid: str
          ) -> Dict[str, Any]:
    """`uid`'s data with the waiting writes in. Kept until a write or a
    rollback changes them, so a loop adding to it doesn't copy it anew."""
    base = _base(ws, uid)
    hold = _waiting(ws, m)
    if not hold:
        return base
    key = tuple((id(x), len(x.player_writes), x.player_writes[-1][SERIAL])
                for x in hold)
    kept = ws._player_view.get(uid)
    if kept is not None and kept[0] is base and kept[1] == key:
        return kept[2]
    data = jcopy(base)
    for op in _ops(ws, m, uid):
        data = _apply(data, op)
    ws._player_view[uid] = (base, key, data)
    return data


def _walk(data: Any, path: str) -> Tuple[bool, Any]:
    for k in path.split(".") if path else []:
        if not isinstance(data, dict) or k not in data:
            return False, None
        data = data[k]
    return True, data


def root(m: Optional["Match"], token: Any) -> Dict[str, Any]:
    ws, uid = workspace(), resolve(m, token)
    _note_read(ws, uid, None)
    return _view(ws, m, uid)


def read(m: Optional["Match"], token: Any, path: str) -> Tuple[bool, Any]:
    if not path:
        return True, root(m, token)
    ws, uid = workspace(), resolve(m, token)
    _note_read(ws, uid, path.split(".", 1)[0])
    return _walk(_view(ws, m, uid), path)


def readable(m: Optional["Match"], uid: str, user: Optional[str],
             host: bool) -> bool:
    """Whether `user` (`host`: with a host's authority) reads the data of
    `uid`, by player_data_visibility."""
    if host:
        return True
    mode = str(_rule(m, "player_data_visibility"))
    return mode == "all" or (mode == "own" and uid == user)


def check_readable(m: "Match", token: Any, reader: Any) -> None:
    """Refuse a `$()`, `!assert` or read-only `!eval` of a reader
    (logic.VarReader) who may not read the player's data."""
    if not readable(m, resolve(m, token), logic.ME_USER.get(),
                    bool(getattr(reader, "host", False))):
        raise VTTError(not_readable(m))


def not_readable(m: Optional["Match"], mine: str = "`player:me` is your own."
                 ) -> str:
    """The refusal of a read player_data_visibility doesn't open; `mine`
    names the caller's own data, where that is open."""
    if str(_rule(m, "player_data_visibility")) == "host":
        return "Player data is the hosts' to read (player_data_visibility)."
    return ("That player's data isn't yours to read "
            f"(player_data_visibility). {mine}")


def _rule(m: Optional["Match"], name: str) -> Any:
    default = logic.RULES_REGISTRY[name]["default"]
    if m is not None:
        return m.rules.get(name, default)
    ws = logic.CURRENT_WORKSPACE.get()
    s = ws.systems.get(ws.default_system_name) if ws is not None else None
    return ws.system_value(s, name) if s is not None else default


# ---- writing ---------------------------------------------------------------
def _put(ws: "MatchManager", m: Optional["Match"], uid: str, path: str,
         has: bool, value: Any, mark: str) -> None:
    ws._player_serial += 1
    op: Op = [ws._player_serial, uid, path, has, value,
              m.history._seq if m is not None else 0, mark]
    if m is None:
        ws._player_notes += _settle(ws, [(op, None)], {})[1]
        return
    kept = ws._player_view.get(uid)
    live = kept is not None and _view(ws, m, uid) is kept[2] \
        and bool(_waiting(ws, m))
    last = m.player_writes[-1] if m.player_writes else None
    if last is not None and path and [last[UID], last[PATH], last[SEQ],
                                      last[MARK]] == [uid, path, op[SEQ],
                                                      mark]:
        m.player_writes[-1] = op
    else:
        m.player_writes.append(op)
    if live:
        data = _apply(kept[2], op)
        ws._player_view[uid] = (kept[0], tuple(
            (id(x), len(x.player_writes), x.player_writes[-1][SERIAL])
            for x in _waiting(ws, m)), data)


def write(m: Optional["Match"], token: Any, path: str, value: Any,
          mark: str = "") -> Any:
    """Write a path of a player's data (their record is made with the first
    write); returns the value stored."""
    ws, uid = workspace(), resolve(m, token)
    where = f"player `{name_of(ws, m, uid)}`"
    check_store_path(path, f"{where} path")
    if store_clamp_key_error(path, where):
        raise VTTError(f"{where}: player data has no clamps.")
    _note_read(ws, uid, path.split(".", 1)[0])
    check_no_value_ancestor(_view(ws, m, uid), path, where)
    _put(ws, m, uid, path, True, _own_value(value), mark)
    return _walk(_view(ws, m, uid), path)[1]


def delete(m: Optional["Match"], token: Any, path: str, mark: str = ""
           ) -> bool:
    """Delete a path; False when it wasn't there."""
    ws, uid = workspace(), resolve(m, token)
    check_store_path(path, "player path")
    _note_read(ws, uid, path.split(".", 1)[0])
    if not _walk(_view(ws, m, uid), path)[0]:
        return False
    _put(ws, m, uid, path, False, None, mark)
    return True


def add_record(m: Optional["Match"], token: str) -> Tuple[str, str, bool]:
    """Start a record for the player `token` names (a known user, a
    mention, else someone new by that name). (id, name, was it new)."""
    ws = workspace()
    t = token.strip()
    uid, why = (resolve(m, t), "") if t.lower() == "me" else find(ws, m, t)
    if uid is None and why[:1].isdigit():
        raise VTTError(why)
    if uid is None:
        if not t or len(t) > _NAME_MAX \
                or re.search(r"[`\x00-\x1f<>@]", t):
            raise VTTError(f"`{t}` can't name a player: a name of up to "
                           f"{_NAME_MAX} characters, without backticks, `<`, "
                           f"`>` and `@`; or an @mention.")
        uid = t
    name = name_of(ws, m, uid)
    if uid in records(ws, m):
        return uid, name, False
    _put(ws, m, uid, "", True, {"name": name, "data": {}}, "typed")
    return uid, name, True


def remove_record(m: Optional["Match"], uid: str) -> bool:
    """Delete a player's record with everything in it."""
    ws = workspace()
    if uid not in records(ws, m):
        return False
    _put(ws, m, uid, "", False, None, "typed")
    return True


def own_paths(m: Optional["Match"]) -> List[str]:
    """The paths of their own data players write themselves."""
    return [p for p in (w.strip() for w in str(
        _rule(m, "player_own_paths")).split(",")) if p]


def is_own_path(m: Optional["Match"], path: str) -> bool:
    return any(path == p or path.startswith(p + ".") for p in own_paths(m))


def check_own_size(m: Optional["Match"], uid: str, path: str, value: Any
                   ) -> None:
    """Refuse a player's write that takes what they keep under their own
    paths past player_own_limit."""
    limit = int(_rule(m, "player_own_limit"))
    if limit < 0:
        return
    data = jcopy(_view(workspace(), m, uid))
    _dict_set_path(data, path, _own_value(value))
    size = sum(len(v if isinstance(v, str)
                   else json.dumps(v, ensure_ascii=False))
               for found, v in (_walk(data, p) for p in own_paths(m))
               if found)
    if size > limit:
        raise VTTError(f"That makes {size} characters of your own data, and "
                       f"this match keeps {limit} per player "
                       f"(player_own_limit).")


# ---- the end of a command ----------------------------------------------------
def settle(ws: "MatchManager", seqs: Dict[str, int], replay: str = ""
           ) -> Tuple[Set[str], List[str], int]:
    """Apply the writes waiting on the server's matches. `seqs`: match id ->
    the sequence of the undo snapshot the command made there. `replay`: they
    are a replay's (`replay`), which change nothing here, or a rerun's
    (`rerun`), whose recorded run made them already: only its new undo
    history hears of them. Returns (the matches with a change their journal
    keeps, the `!server audit` lines of typed changes, how many writes there
    were)."""
    held = [(op, x) for x in ws.matches.values() for op in x.player_writes]
    if not held:
        return set(), [], 0
    for x in ws.matches.values():
        x.player_writes = []
    ws._player_view.clear()
    if replay == "replay":
        return set(), [], len(held)
    held.sort(key=lambda pair: pair[0][SERIAL])
    if replay:
        _settle(ws, [h for h in held if h[0][PATH]], seqs, True)
        return set(), [], len(held)
    kept, notes = _settle(ws, held, seqs)
    return kept, notes, len(held)


def _settle(ws: "MatchManager", held: List[Tuple[Op, Optional["Match"]]],
            seqs: Dict[str, int], note_only: bool = False
            ) -> Tuple[Set[str], List[str]]:
    new: Dict[str, Optional[Dict[str, Any]]] = {}
    kept: Set[str] = set()
    notes: List[str] = []
    for op, m in held:
        uid, path, mark = op[UID], op[PATH], op[MARK]
        if uid not in new:
            rec = ({"name": uid, "data": _base(ws, uid)} if note_only
                   else ws.player_data.get(uid))
            new[uid] = None if rec is None else {
                "name": rec["name"], "data": jcopy(rec["data"])}
        rec = new[uid]
        if path:
            had, old = _walk(rec["data"], path) if rec else (False, None)
        else:
            had, old = rec is not None, jcopy(rec)
        if had:
            old = jcopy(old)
        if had == op[HAS] and same_value(old, op[VALUE] if had else None):
            continue
        deep, made = 0, False
        if path:
            if rec is None:
                made = True
                rec = new[uid] = {
                    "name": ws.players_seen.get(uid, uid), "data": {}}
            keys = path.split(".")
            while deep < len(keys) - 1 and _walk(
                    rec["data"], ".".join(keys[:deep + 1]))[0]:
                deep += 1
            rec["data"] = _apply(rec["data"], op)
        else:
            new[uid] = jcopy(op[VALUE]) if op[HAS] else None
        change = {"uid": uid, "path": path, "had": had, "old": old,
                  "has": op[HAS], "new": jcopy(op[VALUE])}
        if deep < path.count("."):
            # The write made the dicts below its first `deep` keys.
            change["deep"] = deep
        if made:
            change["made"] = True
        if mark == "typed":
            name = (rec or op[VALUE])["name"]
            notes.append(f"player `{name}`" + (
                f": {change_text(change)}" if path else
                " added" if op[HAS] else " removed"))
        if m is None or mark == "own":
            continue
        kept.add(m.id)
        if mark != "undo":
            m.history.note_player_change({
                "seq": max(op[SEQ], seqs.get(m.id, 0)), **change})
    for uid, rec in new.items() if not note_only else ():
        if rec is None:
            ws.player_data.pop(uid, None)
        else:
            ws.player_data[uid] = rec
    return kept, notes


def change_text(c: Dict[str, Any], back: bool = False) -> str:
    """`hero_points 2 -> 3` for a noted change (`back`: an undo of it)."""
    ends = [(c["had"], c["old"]), (c["has"], c["new"])]
    was, now = reversed(ends) if back else ends
    if not c["path"]:
        return "the whole record" + ("" if now[0] else ", removed")
    return (f"{c['path']} {brief_value(was[1], 40) if was[0] else 'unset'} "
            f"-> {brief_value(now[1], 40) if now[0] else 'unset'}")


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _back(m: "Match", c: Dict[str, Any], write_it: bool
          ) -> Optional[Dict[str, Any]]:
    """Take change `c` back on the data as it is now: the value before it,
    or, for a number changed since, the difference it made. None when the
    data moved on some other way (left alone); else what changes."""
    ws, uid, path = workspace(), c["uid"], c["path"]
    if not path:
        here = uid in records(ws, m)
        cur = jcopy(_view(ws, m, uid)) if here else None
        same = here == c["has"] and (
            not here or same_value(cur, c["new"]["data"]))
        if not same:
            return None
        has, value = c["had"], c["old"]
        was: Any = c["new"]
    else:
        here, was = _walk(_view(ws, m, uid), path)
        has, value = c["had"], c["old"]
        if here != c["has"] or not same_value(was, c["new"] if here
                                              else None):
            start = c["old"] if c["had"] else 0
            if not (here and c["has"] and _is_num(was) and _is_num(start)
                    and _is_num(c["new"])):
                return None
            has, value = True, was - (c["new"] - start)
    if write_it:
        keys = path.split(".")
        while not has and len(keys) - 1 > c.get("deep", len(keys)) and len(
                _walk(_view(ws, m, uid), ".".join(keys[:-1]))[1]) == 1:
            # A dict the change made goes with the last value in it.
            keys.pop()
        _put(ws, m, uid, ".".join(keys), has, jcopy(value) if has else None,
             "undo")
        if c.get("made") and not has and not _view(ws, m, uid):
            # The record the change made goes with the last value in it.
            _put(ws, m, uid, "", False, None, "undo")
    return {"uid": uid, "path": path, "had": here, "old": jcopy(was),
            "has": has, "new": value}


def put_forward(m: "Match", changes: List[Dict[str, Any]]) -> List[str]:
    """Make the changes an undo took back again (`changes`, newest first),
    for `!redo`: each one's opposite taken back, oldest first."""
    return take_back(m, [
        {"uid": c["uid"], "path": c["path"], "had": c["has"],
         "old": c["new"], "has": c["had"], "new": c["old"]}
        for c in reversed(changes)], PUT_FORWARD)


def take_back(m: "Match", changes: List[Dict[str, Any]],
              said: str = TAKEN_BACK) -> List[str]:
    """Take back what undone commands changed in player data (`changes`,
    newest first: MatchHistory.take_player_log). The lines for the reply
    name the paths only (players may read them)."""
    if not changes:
        return []
    ws = workspace()
    done: List[str] = []
    left: List[str] = []
    for c in changes:
        who = f"`{name_of(ws, m, c['uid'])}`"
        word = f"{who}.{c['path']}" if c["path"] else f"{who} (the record)"
        got = _back(m, c, True)
        if got is None:
            left.append(word)
        else:
            done.append(word)
    return ([said + ", ".join(dict.fromkeys(done)) + "."]
            if done else []) + (
        [LEFT_ALONE + ", ".join(dict.fromkeys(left)) + "."] if left else [])


def change_lines(m: "Match", changes: List[Dict[str, Any]]) -> List[str]:
    """Noted `changes`, oldest first, one line per path, for a redo's
    preview."""
    ws = workspace()
    net: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for c in changes:
        f = net.setdefault((c["uid"], c["path"]), dict(c))
        f.update(has=c["has"], new=c["new"])
    return ["- Player data:"] + [
        f"  `{name_of(ws, m, uid)}` {change_text(c)}"
        for (uid, _p), c in net.items()] if net else []


def back_lines(m: "Match", seq: int) -> List[str]:
    """What an undo to the snapshot of sequence `seq` would take back, for
    its preview."""
    if all(c["seq"] < seq for c in m.history.player_log):
        return []
    ws = workspace()
    held, m.player_writes = m.player_writes, list(m.player_writes)
    out: List[str] = []
    try:
        first: Dict[Tuple[str, str], Dict[str, Any]] = {}
        left: List[str] = []
        for c in reversed([c for c in m.history.player_log
                           if c["seq"] >= seq]):
            got = _back(m, c, True)
            who = name_of(ws, m, c["uid"])
            if got is None:
                left.append(f"  `{who}` {c['path'] or 'the record'}: changed "
                            f"since, left as it is")
                continue
            f = first.setdefault((c["uid"], c["path"]), got)
            f.update(has=got["has"], new=got["new"])
        out = [f"  `{name_of(ws, m, uid)}` {change_text(c)}"
               for (uid, _p), c in first.items()] + left
    finally:
        m.player_writes = held
        ws._player_view.clear()
    return ["- Player data:"] + out if out else []


def waiting_lines(ops: Any) -> List[str]:
    """The writes in a match state (`!dry`, `!simulate`) for its change
    list."""
    ws = logic.CURRENT_WORKSPACE.get()
    if not ops or ws is None:
        return []
    out = []
    for op in ops:
        who = f"  `{name_of(ws, None, op[UID])}` "
        out.append(who + (
            f"{op[PATH]} = {brief_value(op[VALUE], 40)}"
            if op[PATH] and op[HAS] else f"{op[PATH]} unset" if op[PATH]
            else "added" if op[HAS] else "removed"))
    return ["- Player data:"] + out


# ---- the file ----------------------------------------------------------------
def checked_file(raw: Any) -> Dict[str, Dict[str, Any]]:
    """players.json as loaded; raises ValueError on anything else."""
    if not isinstance(raw, dict):
        raise ValueError("not a table of players")
    out = {}
    for uid, rec in raw.items():
        if not isinstance(rec, dict) or not isinstance(rec.get("data"), dict):
            raise ValueError("a player without data")
        out[str(uid)] = {"name": str(rec.get("name") or uid),
                         "data": rec["data"]}
    return out
