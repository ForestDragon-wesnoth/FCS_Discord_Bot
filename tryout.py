"""tryout.py — `!system tryout` (#712): plays the channel's match on a
throwaway copy to find the mistakes only play shows.

Units use their actions on suitable targets and turns pass between, as typed
commands would do both (`_sim_command`), inside `!simulate`'s sandbox: every
match and its RNG go back at the end. formula.FORMULA_TRACE notes each formula
that ran or failed; the formula index (§7.25) names the places they stand in
and says which never ran.
"""
from __future__ import annotations

import asyncio
import random
import re
import time
from collections import Counter, defaultdict
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

from formula import FORMULA_TRACE, FormulaTrace, normalize_body_source
from logic import Match, by_name, crash_ref, is_refusal, owner_limit

PER_TURN = 2            # actions a turn's units try before it passes
GAME_USES = 60          # uses before the board starts over
MOST_TARGETS = 30       # candidates read through a target_condition
SHOWN = 12              # lines per section without `full`

_NO_ARG = re.compile(r"action args has no `(\w+)`")

Key = Tuple[str, str]


class _Act:
    """One action a unit can use: the unit, the action, and the words that
    name it after `!action <eid>`."""

    def __init__(self, eid: str, act: Any, words: List[str], key: Key):
        self.eid, self.act, self.words, self.key = eid, act, words, key


def _acts(m: Match, start: Set[str]) -> Iterator[_Act]:
    """Every action a living unit could use now: its own, its seat's, those
    zones offer it. A body-less reaction can't be used."""
    from action import (discover_actions, discover_mount_actions,
                        zone_actions_offered, zone_of_action)
    for eid, e in list(m.entities.items()):
        if not e.is_alive:
            continue
        # A unit made while playing counts by its name: `wolf_7` is no new
        # case beside `wolf_2`.
        who = eid if eid in start else str(e.name)
        found = [(a, [a.full_path]) for acts in
                 discover_actions(e, m.rules).values() for a in acts]
        found += [(a, [f"{e.mounted_on}:{a.full_path}"]) for acts in
                  discover_mount_actions(e, m, m.rules).values()
                  for a in acts]
        found += [(a, [a.name, f"zone={zone_of_action(a)}"]) for acts in
                  zone_actions_offered(m, e).values() for a in acts]
        for a, words in found:
            if a.body:
                yield _Act(eid, a, words, (who, " ".join(words)))


def _near_cells(m: Match, e: Any, rnd: random.Random) -> List[Any]:
    """Cells an action might aim at: other units' cells, the ones around
    the actor, a few at random."""
    mp = m.map_of(e)
    cells = [(o.x, o.y) for o in m.entities.values()
             if o.id != e.id and m.map_of(o) is mp]
    rnd.shuffle(cells)
    around = [(e.x + dx, e.y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
              if dx or dy]
    rnd.shuffle(around)
    far = [(rnd.randint(1, mp.grid_width), rnd.randint(1, mp.grid_height))
           for _ in range(5)]
    return [c for c in dict.fromkeys(cells[:8] + around + far)
            if 1 <= c[0] <= mp.grid_width and 1 <= c[1] <= mp.grid_height
            and not mp.is_void(*c)]


def _pick_target(m: Match, a: _Act, rnd: random.Random, first: bool
                 ) -> Tuple[Optional[List[str]], str]:
    """The words of a target the action's target_condition accepts, an enemy
    the first time; one it refuses when none does. (None, why) when the
    board has nothing of that kind."""
    from action import Coord, target_condition_ok
    kind, e = a.act.target_type, m.entities[a.eid]
    one = kind.removesuffix("_list")
    if kind == "none":
        return [], ""
    mp = m.map_of(e)
    if one == "entity":
        ids = [o.id for o in m.entities.values()
               if o.id != a.eid and m.map_of(o) is mp
               and not o.is_hidden_rider]
        rnd.shuffle(ids)
        team = str(m.body_team(e))
        if first:
            ids.sort(key=lambda i: str(m.body_team(m.entities[i])) == team)
        pool: List[Any] = ids[:MOST_TARGETS] + [a.eid]
    elif one == "corpse":
        pool = [str(c) for _mp, _x, _y, c, _r in m.every_corpse()]
        rnd.shuffle(pool)
    elif one == "zone":
        pool = list(m.zone_names())
        rnd.shuffle(pool)
    else:
        pool = [Coord(x, y, mp.name) for x, y in _near_cells(m, e, rnd)]
        if not first:
            rnd.shuffle(pool)
    if not pool:
        return None, f"the board has no {one}"
    pool = pool[:MOST_TARGETS + 1]
    fit = [t for t in pool if target_condition_ok(a.act, a.eid, t, m)[0]] \
        if a.act.target_condition else pool
    fit = fit or pool[:1]
    if kind.endswith("_list"):
        picked = fit[:rnd.randint(1, min(3, len(fit)))]
    else:
        picked = [fit[0] if first else rnd.choice(fit)]
    out: List[str] = []
    for t in picked:
        out += [str(t.x), str(t.y)] if isinstance(t, Coord) else [str(t)]
    return out, ""


def _random_answer(nc: Any, rnd: random.Random) -> Any:
    """An answer the choice `nc` takes."""
    opts = list(nc.options or [])
    if nc.kind == "number":
        return rnd.randint(nc.lo, nc.hi)
    if nc.kind == "one":
        return rnd.choice(opts)
    count = rnd.randint(0, nc.count) if nc.up_to else nc.count
    if nc.kind == "many":
        return [rnd.choice(opts) for _ in range(count)] if nc.repeat \
            else rnd.sample(opts, min(count, len(opts)))
    out: Dict[str, int] = defaultdict(int)
    room = [t if t is not None else count
            for t in (nc.each_max or [None] * len(opts))]
    for _ in range(count):
        free = [i for i in range(len(opts)) if out[str(opts[i])] < room[i]]
        if not free:
            break
        out[str(opts[rnd.choice(free)])] += 1
    return dict(out)


def _alike(text: str) -> str:
    """`text` with the numbers and names in it left out: one mistake on two
    units is one finding."""
    return re.sub(r"\d+|'[^']*'|`[^`]*`", "·", text)


class _Tryout:
    def __init__(self, mgr: Any, m: Match, ctx: Any, n: int, seed: str):
        self.mgr, self.mid, self.ctx, self.n = mgr, m.id, ctx, n
        self.asked, self.seconds = n, owner_limit("tryout_seconds")
        self.ends = time.monotonic() + self.seconds
        self.seed = seed
        self.rnd = random.Random(f"{seed}/play")
        self.trace = FormulaTrace()
        self.start = set(m.entities)
        self.teams = self._teams(m)
        self.first = {a.key: a.act.name for a in _acts(m, self.start)}
        self.tries: Counter = Counter()
        self.good: Counter = Counter()
        self.passed = self.games = 0
        self.uses = 0
        self.no_target: Dict[Key, str] = {}
        # (formula text, its error generalized) -> [count, message, led by]
        self.errors: Dict[Tuple[str, str], List[Any]] = {}
        # (action, refusal generalized) -> [count, message, units]
        self.refusals: Dict[Tuple[str, str], List[Any]] = {}
        self.turns_stop = ""

    @staticmethod
    def _teams(m: Match) -> Set[str]:
        return {str(m.body_team(e)) for e in m.entities.values()
                if e.is_alive}

    async def _command(self, name: str, words: List[str], led_by: str
                       ) -> Tuple[List[Tuple[str, str]], List[str]]:
        """Run a command as typed; (the formulas that failed, the
        refusals)."""
        from vtt_commands import _SimCtx, _sim_command
        sctx = _SimCtx(self.ctx)

        async def answer(prompt: Any, options: Any, lo: Any, hi: Any,
                         nc: Any) -> Any:
            return _random_answer(nc, self.rnd)
        object.__setattr__(sctx, "prompt_choice", answer)
        crash = ""
        try:
            await _sim_command(name, words, sctx, self.mgr, self.mid, True)
        except Exception as ex:  # noqa: BLE001 - one step's, the play goes on
            crash = (f"engine error {type(ex).__name__}, ref "
                     f"{crash_ref(f'!system tryout: {led_by}', ex)}")
        failed, self.trace.failed = self.trace.failed, []
        for text, why in failed + ([("", crash)] if crash else []):
            rec = self.errors.setdefault((text, _alike(why)),
                                         [0, why, led_by])
            rec[0] += 1
        return failed, [str(r).split("\n", 1)[0] for r in sctx.replies
                        if is_refusal(r)]

    async def _use(self, m: Match, a: _Act) -> None:
        self.tries[a.key] += 1
        self.uses += 1
        target, why = _pick_target(m, a, self.rnd, self.tries[a.key] == 1)
        if target is None:
            self.no_target[a.key] = why
            return
        args: List[str] = []
        for _ in range(4):
            words = [a.eid, *a.words[:1], *target, *a.words[1:], *args]
            led = (f"`{a.eid}` using `{a.act.name}`"
                   + (f" on `{' '.join(target)}`" if target else "")
                   + (f" with `{' '.join(args)}`" if args else ""))
            missing = None
            known = dict(self.errors)
            failed, refused = await self._command("action", words, led)
            for _text, msg in failed:
                missing = missing or _NO_ARG.search(msg)
            if missing is None or self.mid not in self.mgr.matches:
                break
            # The player types that one: try it with a number.
            for k in [k for k in self.errors if k not in known
                      and _NO_ARG.search(self.errors[k][1])]:
                del self.errors[k]
            args.append(f"{missing.group(1)}=1")
        if failed:
            return
        if not refused:
            self.good[a.key] += 1
            return
        text = refused[0].removeprefix("❌").strip()
        rec = self.refusals.setdefault((a.act.name, _alike(text)),
                                       [0, text, set()])
        rec[0] += 1
        rec[2].add(a.key[0])

    async def _next_turn(self) -> None:
        self.passed += 1
        cur = self.mgr.matches[self.mid]
        who = cur.current_entity_id()
        _failed, refused = await self._command(
            "turn", ["next"], "a turn passing"
            + (f" (after `{who}`)" if who else ""))
        if refused and not self.turns_stop:
            self.turns_stop = refused[0]

    async def play(self) -> None:
        from vtt_commands import _Sandbox
        token = FORMULA_TRACE.set(self.trace)
        try:
            with _Sandbox(self.mgr, self.mid) as box:
                while self.uses < self.n and self.passed <= 2 * self.n \
                        and not self._late():
                    if self.games:
                        box.restore()
                    box.start(f"{self.seed}/{self.games}")
                    self.games += 1
                    done = self.uses + self.passed
                    await self._game()
                    if self.uses + self.passed == done:
                        break       # nobody alive, or no turn to pass
        finally:
            FORMULA_TRACE.reset(token)

    def _late(self) -> bool:
        """Whether tryout_seconds is up: no use after this one."""
        if time.monotonic() < self.ends:
            return False
        self.n = self.uses
        return True

    def _over(self, m: Optional[Match], before: Any) -> bool:
        """Whether this play of the board has nothing more to show."""
        if m is None or m.outcome != before:
            return True
        alive = self._teams(m)
        return not alive or len(alive) < 2 <= len(self.teams)

    async def _game(self) -> None:
        m = self.mgr.matches[self.mid]
        before, uses, passed = m.outcome, self.uses, self.passed
        untried = [a for a in _acts(m, self.start) if not self.tries[a.key]]
        if untried and self.games > 1:
            # A unit that never got its turn: this play starts with it.
            a = self.rnd.choice(untried)
            await self._turn_to(m, a.eid)
            m = self.mgr.matches.get(self.mid)
            if m is not None and a.eid in m.entities \
                    and m.entities[a.eid].is_alive:
                await self._use(m, a)
        while self.uses < self.n and self.uses - uses < GAME_USES \
                and self.passed - passed <= GAME_USES and not self._late():
            m = self.mgr.matches.get(self.mid)
            if self._over(m, before):
                return await self._last_rites(m)
            live = list(_acts(m, self.start))
            if self.games > 1 or self.uses - uses >= len(live):
                # Every action the living units have was tried, and some of
                # a unit that is gone wasn't: start over with it.
                here = {a.key for a in live}
                if not any(not self.tries[k] for k in here) and any(
                        not self.tries[k] for k in self.first
                        if k not in here):
                    return
            for _ in range(PER_TURN):
                m = self.mgr.matches.get(self.mid)
                if self._over(m, before) or self.uses >= self.n \
                        or self._late():
                    break
                now = [a for a in _acts(m, self.start)
                       if self.turns_stop or m.acts_on_turn(a.eid)]
                if not now:
                    break
                await self._use(m, min(now, key=lambda a: (
                    self.tries[a.key], self.rnd.random())))
                # Other servers' commands get a turn between steps.
                await asyncio.sleep(0)
            if self.mid not in self.mgr.matches:
                return
            if self.turns_stop:
                self.passed += not live
            else:
                await self._next_turn()

    async def _last_rites(self, m: Optional[Match]) -> None:
        """A side is gone: the actions on corpses that found none so far."""
        for a in list(_acts(m, self.start)) if m is not None else ():
            m = self.mgr.matches.get(self.mid)
            if m is None or self.uses >= self.n or not m.every_corpse():
                return
            if a.act.target_type.startswith("corpse") \
                    and not self.good[a.key] and a.eid in m.entities:
                await self._use(m, a)

    async def _turn_to(self, m: Match, eid: str) -> None:
        """The turn to `eid`'s (its side's under team turns); a board that
        refuses keeps its own."""
        e = m.entities[eid]
        who = str(m.body_team(e)) if m._team_turns() else m.body_root(e).id
        await self._command("turn", ["set", who], f"`!turn set {who}`")

    # -- the report ------------------------------------------------------

    def report(self, m: Match, full: bool) -> str:
        from formula_index import match_slots
        where: Dict[str, List[str]] = {}
        for sl in match_slots(m):
            if sl.lint and sl.mode in ("eval", "exec") \
                    and isinstance(sl.text, str) and sl.text.strip():
                where.setdefault(normalize_body_source(sl.text),
                                 []).append(sl.where)
        for rule, v in m.rules.items():
            if isinstance(v, str) and v.strip():
                rtext = normalize_body_source(v)
                if rtext not in where and rtext in {t for t, _k
                                                    in self.errors}:
                    where[rtext] = [f"rule `{rule}`"]

        def place(text: str) -> str:
            at = where.get(text)
            if not text:
                return "the engine"
            if not at:
                return f"`{_clip(text)}`"
            return at[0] + (f" (and {len(at) - 1} more)" if len(at) > 1
                            else "")

        def section(head: str, rows: List[str]) -> List[str]:
            if not rows:
                return []
            most = len(rows) if full else SHOWN
            return [head] + [f"- {r}" for r in rows[:most]] + (
                [f"… and {len(rows) - most} more (`!system tryout {self.asked} "
                 f"seed={self.seed} full` lists them)."]
                if len(rows) > most else [])
        lines = [f"🧪 Tried `{m.name}` out (seed `{self.seed}`): {self.uses} "
                 f"action use(s) and {self.passed} turn(s) passed in "
                 f"{self.games} play(s) of the board. Nothing was kept."]
        if self.n < self.asked:
            lines.append(f"⏱️ Stopped after {self.seconds} s, at "
                         f"{self.uses} of {self.asked} uses (the owner limit "
                         f"tryout_seconds).")
        if not self.teams:
            lines.append("ℹ️ No unit on the board is alive.")
        elif not self.first:
            lines.append("ℹ️ No unit has an action: only turns passed.")
        if self.turns_stop:
            lines.append(f"⚠️ Turns didn't pass: "
                         f"{self.turns_stop.removeprefix('❌').strip()}")
        errs = sorted(self.errors.items(), key=lambda kv: -kv[1][0])
        lines += section(
            f"❌ **{len(errs)} mistake(s) found:**",
            [f"{place(text)}: {why.rstrip('.')}. (×{n}, first by {led})"
             for (text, _k), (n, why, led) in errs]) \
            or ["✅ No formula failed."]
        lines += section(
            "🚫 **Refusals, by reason:**",
            [f"`{name}` ×{n} ("
             + _units(who) + f"): {why}"
             for (name, _k), (n, why, who) in sorted(
                 self.refusals.items(), key=lambda kv: -kv[1][0])])
        never = [k for k in self.first if not self.tries[k]]
        lines += section(
            "⏭️ **Actions with nothing to use them on:**",
            [f"`{k[0]}` `{self.first.get(k, k[1])}`: {why}"
             for k, why in by_name(self.no_target.items(),
                                   key=lambda kv: kv[0][0])
             if not self.good[k]])
        if never:
            lines.append(f"⏭️ {len(never)} action(s) weren't reached in "
                         f"{self.uses} uses: a larger number tries them.")
        idle = [t for t in where if t not in self.trace.ran
                and not re.fullmatch(r"-?[\d.]+|True|False|None", t.strip())]
        ran = len(where) - len(idle)
        lines += section(
            f"💤 **{len(idle)} of {ran + len(idle)} stored formulas never "
            f"ran:**",
            [place(t) for t in idle])
        return "\n".join(lines)


def _clip(text: str) -> str:
    text = " ⏎ ".join(text.split("\n"))
    return text if len(text) <= 80 else text[:79] + "…"


def _units(ids: Set[str]) -> str:
    names = by_name(ids)
    return ", ".join(f"`{i}`" for i in names[:3]) + (
        f" and {len(names) - 3} more" if len(names) > 3 else "")


async def tryout(ctx: Any, mgr: Any, m: Match, n: int, seed: str,
                 full: bool) -> str:
    """Play match `m` for `n` action uses; the report."""
    t = _Tryout(mgr, m, ctx, n, seed)
    await t.play()
    return t.report(mgr.matches[t.mid], full)
