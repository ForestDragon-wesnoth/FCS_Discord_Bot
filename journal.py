"""The per-match command journal (`!match journal`, `!match replay`).

A journal is a list of SEGMENTS, oldest first, at most two. Each starts from
a stored state (`start`: the match state without its rules, the systems of
its chain, the server's templates, when and why it started) and lists the
ENTRIES after it, numbered on across segments (`n`):

  cmd       a command that changed the match: its tokens as typed, who ran
            it (`by`, `uid`), the channel, when, the RNG [seed, position
            before, position after], a hash of the state after it and the
            prefab library reads it made (`prefabs`, prefab_reads)
  state     a stored state, for a change a command can't replay from the
            match alone: an undo or history restore, a `!run` file, a change
            made from a channel showing another match
  systems   the match's system chain after a server-wide edit
  template  a server template saved, replaced, renamed or deleted

When the newest segment holds command_journal_limit entries, the next one
starts a new segment from the state then, and the segment before it is
dropped: a journal holds between the limit and twice the limit entries, and
an export always starts from a real state.

The journal is runtime state on the Match (`Match.journal`): it isn't in
to_dict, undo snapshots or match files. storage.py writes it under
matches/<id>/journal/ (a header file and an append-only entries file per
segment)."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

from match_history import _now_iso

JOURNAL_FORMAT = "fcs-journal"
JOURNAL_VERSION = 1

# Match fields an undo leaves alone (vtt_commands._NOT_UNDO_STATE): a change
# to them alone is no journal entry or undo step, and the state hash leaves
# them out. channel_views / channel_maps are each channel's camera and
# `!map use` choice: display state (a player panning took undo steps).
UNDO_IGNORED = ("paused", "rules", "rng_seed", "rng_pos", "channel_views",
                "channel_maps", "channel_follow", "unit_focus")
# The journal records a `!map use` (and a `!map follow`) all the same: a
# later `map=view` or a strict edit's channel map reads it, so a replay
# needs it.
# `!ent focus` (#400) too: a later command's `me` reads it.
JOURNAL_IGNORED = tuple(k for k in UNDO_IGNORED
                        if k not in ("channel_maps", "channel_follow",
                                     "unit_focus"))

# Left out of the state hash too: say(private=True) lines waiting for a
# host (#215). Where one goes follows the channel's view, which a CLI
# `!as view` preview sets without a journal entry, so a replay may route it
# elsewhere; it is output, never game state.
HASH_IGNORED = UNDO_IGNORED + ("held_says",)

# Segments kept: the newest and the one before it.
KEPT_SEGMENTS = 2


def journal_limit(m: Any) -> int:
    """The match's command_journal_limit, with -1 (and anything past the
    owner's ceiling) read as the ceiling; 0 = no journal."""
    from logic import rule_max
    hi = rule_max("command_journal_limit")
    try:
        v = int(m.rules.get("command_journal_limit", 5000))
    except (TypeError, ValueError):
        v = 5000
    if hi is None:
        return v if v >= 0 else 100_000
    return hi if v < 0 or v > hi else v


def journal_state(state: Dict[str, Any]) -> Dict[str, Any]:
    """A match state (Match.to_dict) as a journal stores it: without its
    rules, which are rebuilt from the systems."""
    return {k: v for k, v in state.items() if k != "rules"}


def state_hash(state: Dict[str, Any], match: Any = None) -> str:
    """A short hash of what an undo restores in `state` (bar the match id:
    a replay may rename it), to tell where a replay stops matching the
    recording. `match`: the match the state was just taken from, whose
    cached piece texts make it cheap (logic.state_text)."""
    from logic import state_text
    body = {k: v for k, v in state.items()
            if k not in HASH_IGNORED and k != "id"}
    text = state_text(body, match, sort=True)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


# Left out of a redo's mark (redo_mark) beside HASH_IGNORED: what `!redo`
# keeps as it is now, or what a read may hand on in between.
_REDO_IGNORED = HASH_IGNORED + ("id", "name", "bound_channels",
                                "held_reminders", "player_writes",
                                "event_log", "event_log_cut")


def redo_mark(state: Dict[str, Any], match: Any = None) -> str:
    """A hash of the match as an undo left it, to tell whether anything has
    changed it since (`!redo`, #66). The line a refused action leaves in the
    event log is no change (vtt_commands._changed_for_undo), so the log
    counts by its newest other entries."""
    from logic import state_text
    body = {k: v for k, v in state.items() if k not in _REDO_IGNORED}
    log = [e for e in (state.get("event_log") or [])[-60:]
           if e.get("type") != "action_failed"]
    text = state_text(body, match, sort=True) + json.dumps(
        log[-20:], sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def effective_seed(m: Any) -> str:
    return str(m.rules.get("random_seed", "") or "") or m.rng_seed


class Journal:
    def __init__(self) -> None:
        self.segments: List[Dict[str, Any]] = []
        self.next_n = 1
        # (segment no, entry n or 0, state): the newest segment's last
        # stored state (stored_state), runtime-only.
        self._last: Optional[Tuple[int, int, Dict[str, Any]]] = None
        # Segments whose entries file on disk ends in a write cut short
        # (storage.write_journals puts them down anew), runtime-only.
        self.torn: Set[int] = set()

    def stored_state(self) -> Optional[Dict[str, Any]]:
        """The newest segment's last stored match state: its start's, or
        that of its newest `state` entry (a diff against the one before,
        add_state). Shared: nothing may change it."""
        if not self.segments:
            return None
        seg = self.segments[-1]
        last_n = 0
        for e in reversed(seg["entries"]):
            if e.get("kind") == "state":
                last_n = e.get("n") or 0
                break
        cache = self._last
        if cache is not None and cache[0] == seg["no"] and cache[1] == last_n:
            return cache[2]
        st = segment_states(seg)
        self._last = (seg["no"], last_n, st)
        return st

    def add_state(self, entry: Dict[str, Any],
                  post: Dict[str, Any]) -> Dict[str, Any]:
        """Add a `state` entry recording match state `post` (Match.to_dict)
        as a diff against the newest segment's last stored state
        (`diff`), or whole (`state`) when there is none."""
        from match_history import state_diff
        st = journal_state(post)
        base = self.stored_state()
        if base is None:
            entry["state"] = st
        else:
            entry["diff"] = state_diff(base, st)
        self.add(entry)
        self._last = (self.segments[-1]["no"], entry["n"], st)
        return entry

    def entries(self) -> Iterator[Dict[str, Any]]:
        for seg in self.segments:
            yield from seg["entries"]

    def count(self) -> int:
        return sum(len(seg["entries"]) for seg in self.segments)

    def add(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        entry["n"] = self.next_n
        self.next_n += 1
        self.segments[-1]["entries"].append(entry)
        return entry

    def mark(self) -> Tuple[int, int, int]:
        """Where the journal stands: its newest segment, the entries that
        holds and the next number (rewind)."""
        if not self.segments:
            return 0, 0, self.next_n
        seg = self.segments[-1]
        return seg["no"], len(seg["entries"]), self.next_n

    def rewind(self, mark: Tuple[int, int, int]) -> bool:
        """Drop the commands and states recorded since `mark`: the match was
        put back to where it stood then. What the server keeps (a template
        written, a system edited) stays recorded. False when a new segment
        began meanwhile, whose start is a state that is gone."""
        no, count, next_n = mark
        if self.next_n == next_n:
            return True
        if not self.segments or self.segments[-1]["no"] != no:
            return False
        entries = self.segments[-1]["entries"]
        kept = [e for e in entries[count:]
                if e.get("kind") not in ("cmd", "state")]
        self.next_n = next_n
        del entries[count:]
        self._last = None
        for e in kept:
            self.add(e)
        return True

    def last_state_hash(self) -> Optional[str]:
        """The state hash the journal last recorded: its newest entry that
        carries one, else its newest segment's starting state."""
        for seg in reversed(self.segments):
            for e in reversed(seg["entries"]):
                if e.get("hash"):
                    return e["hash"]
            st = (seg.get("start") or {}).get("state")
            if isinstance(st, dict):
                return state_hash(st)
        return None

    def start_segment(self, header: Dict[str, Any]) -> None:
        header["no"] = (self.segments[-1]["no"] + 1) if self.segments else 1
        header["first_n"] = self.next_n
        self.segments.append({"no": header["no"], "start": header,
                              "entries": []})
        del self.segments[:-KEPT_SEGMENTS]


def entry_state(base: Optional[Dict[str, Any]],
                e: Dict[str, Any]) -> Dict[str, Any]:
    """A `state` entry's match state: whole, or its diff applied to
    `base` (the segment's stored state before it)."""
    if isinstance(e.get("state"), dict):
        return e["state"]
    from match_history import apply_state_diff
    diff = e.get("diff")
    return apply_state_diff(base or {}, diff if isinstance(diff, dict)
                            else {})


def segment_states(seg: Dict[str, Any], upto: Optional[int] = None
                   ) -> Dict[str, Any]:
    """The segment's last stored state (through entry `upto` when
    given): its start's, then each `state` entry's in turn."""
    st = (seg.get("start") or {}).get("state") or {}
    for e in seg.get("entries") or []:
        if upto is not None and isinstance(e.get("n"), int) \
                and e["n"] > upto:
            break
        if e.get("kind") == "state":
            st = entry_state(st, e)
    return st


def chain_systems(mgr: Any, m: Any) -> Dict[str, Any]:
    """The systems the match reads its rules from, root first."""
    s = mgr.systems.get(m.system_name)
    if s is None:
        return {}
    return {x.name: x.to_dict() for x in mgr.system_chain(s)}


def known_systems(j: "Journal") -> Dict[str, Any]:
    """The system chain a journal last recorded."""
    for seg in reversed(j.segments):
        for e in reversed(seg["entries"]):
            if e.get("kind") == "systems":
                return e.get("systems") or {}
        return seg["start"].get("systems") or {}
    return {}


def start_header(mgr: Any, m: Any, reason: str,
                 state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    import copy
    if state is None:
        state = m.to_dict(include_history=False)
    return {"at": _now_iso(), "reason": reason, "match": m.id,
            "system_name": m.system_name,
            "state": journal_state(copy.deepcopy(state)),
            "systems": chain_systems(mgr, m),
            "templates": copy.deepcopy(mgr.templates)}


def ensure_journal(mgr: Any, m: Any, reason: str = "started",
                   state: Optional[Dict[str, Any]] = None
                   ) -> Optional[Journal]:
    """The match's journal, started now (from `state`, else its current
    state) when it has none; None (and any journal dropped) when the rule
    turns it off."""
    if journal_limit(m) == 0:
        m.journal = None
        return None
    if m.journal is None:
        j = Journal()
        j.start_segment(start_header(mgr, m, reason, state))
        m.journal = j
    return m.journal


def maybe_roll(mgr: Any, m: Any) -> None:
    """Start a new segment once the newest holds the limit's worth."""
    j = m.journal
    if j is None:
        return
    lim = journal_limit(m)
    if lim and len(j.segments[-1]["entries"]) >= lim:
        j.start_segment(start_header(mgr, m, "rollover"))


def bundle(mgr: Any, m: Any) -> Dict[str, Any]:
    """Everything `!match replay` needs, as one JSON value."""
    import copy
    j = m.journal
    return {"format": JOURNAL_FORMAT, "version": JOURNAL_VERSION,
            "match": m.id, "server": mgr.guild_key,
            "exported_at": _now_iso(),
            "segments": copy.deepcopy(j.segments) if j else []}


def _short(tokens: Any, why: Any = None) -> str:
    words = list(map(str, tokens or []))
    if why and words and words[-1] == f"# {why}":
        words.pop()         # a batch's reason, its last line's: said apart
    text = " ".join(words).replace("\n", "\\n")
    return text if len(text) <= 100 else text[:97] + "..."


def entry_text(e: Dict[str, Any]) -> str:
    """One entry as a line of `!match journal`."""
    kind = e.get("kind")
    by = (f" by {e['by']}" + (f" (approved by {e['approved_by']})"
                               if e.get("approved_by") else "")
          if e.get("by") else "")
    head = f"#{e.get('n')} {e.get('at', '?')}{by}: "
    why = f" 💭 {e['why']}" if e.get("why") else ""
    if kind == "cmd":
        return head + "`!" + _short(e.get("cmd"), e.get("why")) + "`" + why
    if kind == "state":
        cmd = _short(e.get("cmd"), e.get("why"))
        if cmd.startswith("("):
            # No command: what the load or the storage commit found.
            return head + "stored state " + cmd
        return head + "stored state after `!" + cmd + "`" + why
    if kind == "systems":
        return head + "systems " + ", ".join(
            f"`{n}`" for n in (e.get("systems") or {})) + " changed"
    if kind == "template":
        what = e.get("what") or "changed"
        return head + f"template `{e.get('name')}` {what}"
    return head + str(kind)


def prefab_hash(pf: Any) -> str:
    text = json.dumps(pf, sort_keys=True, default=str)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def prefab_reads(j: Journal, reads: Dict[str, Any]) -> Dict[str, Any]:
    """A command's prefab library reads (logic.PREFAB_READS) as its `cmd`
    entry stores them: `names` the name list it read, `data` per prefab
    name None (none in the library) or {hash, data}. A prefab the
    newest segment already holds is stored as its hash alone, so a
    passive stamping one prefab every turn stores it once per segment."""
    import copy
    held = {d["hash"] for e in j.segments[-1]["entries"]
            for d in ((e.get("prefabs") or {}).get("data") or {}).values()
            if isinstance(d, dict) and "data" in d}
    held_names = {(e.get("prefabs") or {})["names"]["hash"]
                  for e in j.segments[-1]["entries"]
                  if isinstance((e.get("prefabs") or {}).get("names"), dict)
                  and "list" in e["prefabs"]["names"]}
    out: Dict[str, Any] = {}
    if "names" in reads:
        # The name list the same way: whole once per segment, then its
        # hash (a watcher calling prefab_names() stored it every entry,
        # J14+).
        names = list(reads["names"])
        h = prefab_hash(names)
        out["names"] = ({"hash": h} if h in held_names
                        else {"hash": h, "list": names})
    data: Dict[str, Any] = {}
    for name, pf in (reads.get("data") or {}).items():
        if pf is None:
            data[name] = None
            continue
        h = prefab_hash(pf)
        data[name] = ({"hash": h} if h in held
                      else {"hash": h, "data": copy.deepcopy(pf)})
        held.add(h)
    if data:
        out["data"] = data
    if reads.get("players"):
        # The player data it read (#710), as the command found it.
        out["players"] = copy.deepcopy(reads["players"])
    return out


def replay_prefabs(e: Dict[str, Any], seen: Dict[str, Any]
                   ) -> Optional[Dict[str, Any]]:
    """An entry's recorded prefab reads as a replay reads them
    (logic.PREFAB_REPLAY), resolving hashes through `seen` (hash ->
    prefab, filled as the replay goes); None when it recorded none. A
    hash the replay never saw (a hand-edited export) is left out, so that
    prefab reads the library."""
    rec = e.get("prefabs")
    if not isinstance(rec, dict):
        return None
    out: Dict[str, Any] = {"data": {}}
    names = rec.get("names")
    if isinstance(names, list):
        out["names"] = [str(n) for n in names]
    elif isinstance(names, dict):
        if isinstance(names.get("list"), list):
            seen["names:" + str(names.get("hash"))] = [
                str(n) for n in names["list"]]
        key = "names:" + str(names.get("hash"))
        if key in seen:
            out["names"] = list(seen[key])
    for name, d in (rec.get("data") or {}).items():
        if d is None:
            out["data"][name] = None
        elif isinstance(d, dict) and isinstance(d.get("data"), dict):
            seen[str(d.get("hash"))] = d["data"]
            out["data"][name] = d["data"]
        elif isinstance(d, dict) and d.get("hash") in seen:
            out["data"][name] = seen[d["hash"]]
    if isinstance(rec.get("players"), dict):
        out["players"] = rec["players"]
    return out
