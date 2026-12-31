"""run_disk.py — play test_sequences.txt on a disk that fails.

run_scenarios.py saves every command to a real folder, but that folder never
refuses anything, so what storage.py does when a write fails halfway runs
nowhere. This script plays the same commands on a data folder where some
writes, renames and deletes go wrong, then loads the folder afresh, as a bot
restart would, and compares what it finds with what the bot held.

What it adds to each scenario:
  - commands that use the disk most, between the scenario's own: templates
    and prefabs saved, renamed and moved between folders, undo, manual
    saves, matches cloned, removed, restored and rerun, system edits;
  - refusals: for one command the disk says no at random (a write may leave
    half its text behind first);
  - stops: the process ends at some file operation of a command, and nothing
    after it reaches the disk; play goes on from what a fresh start loads;
  - in a quarter of the scenarios, a storage limit close to what the server
    already holds.

What it reports:
  - after a refusal, once a command has saved again: anything a fresh start
    would load differently from what the bot holds (matches, undo history,
    journals, systems, templates, prefabs, player data), and a storage
    counter that
    differs from the folder's size;
  - after a stop: a match, system, template or prefab that is neither as it
    was before the command nor as the command left it; a template or prefab
    gone under both its names; an undo step or journal entry that was never
    recorded; a file the start couldn't read; saves that don't work again;
  - an exception that reaches the surface, and a save that goes on failing
    on a healthy disk;
  - a server over its storage limit although no operation failed.
One command that meets a refusal may answer with an error: that is no
finding. Reading never fails here, and `?file` lines (a scenario damaging
its own files) are left out. It checks no reply wording.

Usage:
    python run_disk.py                   # every scenario, about a minute
    python run_disk.py 1575 1276         # only these
    python run_disk.py --seed 7          # other failures
    python run_disk.py --every 10        # each tenth scenario
    python run_disk.py -v 1575 --seed 7  # with every failure as it happens
    python run_disk.py -j 2              # worker processes

What happens in a scenario follows from the seed and its number, so a
finding comes back with `python run_disk.py <number> --seed <seed>`.

Exit code: 0 clean, 1 with findings.
"""
from __future__ import annotations
import argparse
import asyncio
import builtins
import concurrent.futures
import contextlib
import errno
import io
import json
import os
import random
import re
import secrets
import shutil
import sys
import tempfile
import time
import traceback
from typing import Any, Dict, List, Optional, Set, Tuple

import run_scenarios
import vtt_commands
from formula import function_reference
from logic import Workspaces
from storage import Storage, _dir_size

FAULTS = 0.08                 # of a scenario's own commands meet one
EXTRAS = 0.12                 # of the commands: a storage command after it
EXTRA_FAULTS = 0.6            # of those meet one
STOPS = 0.5                   # of the faults end the process
REFUSAL_RATES = (0.05, 0.2, 0.6)
LAST_STOP = 14                # a stop comes at the 1st to 14th operation
TIGHT = 0.25                  # of the scenarios get a storage limit
TIGHT_ROOM = (20_000, 200_000)   # bytes left under that limit
CHUNK = 12                    # scenarios handed to a worker at a time

# What a start journals for a match whose file is ahead of its journal.
LOADED_ENTRY = ["(loaded from disk)"]

Finding = Tuple[int, str, str]


class Stopped(BaseException):
    """The process ended at a file operation. A BaseException, so no handler
    of the bot's catches it, as none would catch a power cut."""


class FailingDisk:
    """Every write, rename and delete under `root`, whoever makes it, while
    installed (`with disk:`). It works until `arm()` says otherwise."""

    def __init__(self, root: str, rnd: random.Random) -> None:
        self.root, self.rnd = root, rnd
        self.calm()

    def calm(self) -> None:
        """A healthy disk again."""
        self.rate = 0.0
        self.countdown: Optional[int] = None
        self.stopped = False
        self.failed: List[str] = []

    def arm(self, stop: bool) -> None:
        """Faults for one command: a stop some operations from now, or
        refusals at a random rate."""
        self.calm()
        if stop:
            self.countdown = self.rnd.randint(1, LAST_STOP)
        else:
            self.rate = self.rnd.choice(REFUSAL_RATES)

    def _fails(self, what: str, path: Any) -> bool:
        """Whether this operation fails. Past a stop every one raises."""
        if not str(path).startswith(self.root):
            return False
        if self.stopped:
            raise Stopped(what)
        if self.countdown is not None:
            self.countdown -= 1
            self.stopped = self.countdown <= 0
            failing = self.stopped
        else:
            failing = self.rate > 0 and self.rnd.random() < self.rate
        if failing:
            self.failed.append(
                f"{what} {os.path.relpath(str(path), self.root)}")
        return failing

    def _refuse(self, path: Any, code: int = errno.EIO) -> None:
        if self.stopped:
            raise Stopped(str(path))
        raise OSError(code, os.strerror(code), str(path))

    def _some(self, n: int) -> int:
        """0 to n. One draw whatever n is, so sizes that differ by a clock
        or a name don't change what happens later."""
        return int(self.rnd.random() * (n + 1))

    # The operations, over the real ones.
    def _wrapped(self, what: str, real, at: int = 0):
        def op(*args, **kw):
            if self._fails(what, args[at]):
                self._refuse(args[at])
            return real(*args, **kw)
        return op

    def _open(self, path, mode="r", *args, **kw):
        f_real = self._real[(builtins, "open")]
        if not isinstance(path, (str, os.PathLike)) or \
                not any(c in mode for c in "wax+"):
            return f_real(path, mode, *args, **kw)
        if self._fails("open", path):
            self._refuse(path, errno.EACCES)
        return _File(self, f_real(path, mode, *args, **kw), str(path))

    def _rmtree(self, path, *args, **kw):
        if self._fails("delete folder", path):
            # Part of it went first.
            files = sorted(os.path.join(base, f)
                           for base, _dirs, fs in os.walk(path) for f in fs)
            for f in files[:self._some(len(files))]:
                self._real[(os, "remove")](f)
            self._refuse(path)
        return self._real[(shutil, "rmtree")](path, *args, **kw)

    def __enter__(self) -> "FailingDisk":
        names = [(builtins, "open"), (os, "replace"), (os, "remove"),
                 (os, "makedirs"), (os, "rmdir"), (shutil, "rmtree"),
                 (shutil, "move"), (shutil, "copy2")]
        self._real = {(mod, name): getattr(mod, name) for mod, name in names}
        for (mod, name), real in self._real.items():
            setattr(mod, name,
                    self._open if name == "open"
                    else self._rmtree if name == "rmtree"
                    else self._wrapped(name, real,
                                       at=1 if name == "copy2" else 0))
        return self

    def __exit__(self, *_exc) -> None:
        for (mod, name), real in self._real.items():
            setattr(mod, name, real)


class _File:
    """An open file whose write may be cut short."""

    def __init__(self, disk: FailingDisk, f, path: str) -> None:
        self.disk, self.f, self.path = disk, f, path

    def write(self, text):
        if self.disk._fails("write", self.path):
            self.f.write(text[:self.disk._some(len(text))])
            self.f.flush()
            self.disk._refuse(self.path, errno.ENOSPC)
        return self.f.write(text)

    def __enter__(self) -> "_File":
        return self

    def __exit__(self, *_exc) -> None:
        self.f.close()

    def __getattr__(self, name):
        return getattr(self.f, name)


# --- What a server holds ----------------------------------------------------

def _text(value: Any) -> str:
    return json.dumps(value, sort_keys=True, default=str)


def picture(mgr) -> Dict[Tuple[str, ...], str]:
    """Everything of one server a restart must bring back, in pieces: one
    per file, or per undo step and journal entry. Rules are left out, as
    match files leave them out."""
    out = {("system", n): _text(s.to_dict()) for n, s in mgr.systems.items()}
    out[("default system",)] = _text(mgr.default_system_name)
    out[("role permissions",)] = _text(mgr.role_perms)
    out[("active matches",)] = _text(mgr.active_by_channel)
    out[("earlier definitions of systems",)] = _text(mgr.definition_log)
    out.update({("player data", uid): _text(rec)
                for uid, rec in mgr.player_data.items()})
    for lib in ("templates", "prefabs"):
        for name, data in getattr(mgr, lib).items():
            out[(lib[:-1], name)] = _text(data)
        for name, folder in mgr.library_folders.get(lib, {}).items():
            if folder:
                out[("folder of " + lib[:-1], name)] = folder
    for mid, m in mgr.matches.items():
        state = m.to_dict(include_history=False)
        state.pop("rules", None)
        out[("match", mid)] = _text(state)
        if m.rules.get("persist_undo_history", True):
            for snap in m.history.stored_snapshots():
                state = dict(snap.state)
                state.pop("rules", None)
                out[("undo step", mid, str(snap.sequence))] = _text(state)
            out[("earlier definitions", mid)] = _text(m.history.definitions)
            out[("player changes to undo", mid)] = _text(
                m.history.player_log)
            out[("undos to take back", mid)] = _text(
                [step.meta() for step in m.history.redo])
        for i, entry in enumerate(m.journal.entries() if m.journal else ()):
            out[("journal entry", mid, str(entry.get("n", f"?{i}")))] = \
                _text(entry)
    return out


def _difference(a: Optional[str], b: Optional[str]) -> str:
    """Where two texts of one piece part, `held | loaded`."""
    if a is None or b is None:
        return f"{'nothing' if a is None else a[:80]} | " \
               f"{'nothing' if b is None else b[:80]}"
    x, y, path = json.loads(a), json.loads(b), []
    while isinstance(x, dict) and isinstance(y, dict):
        key = next(k for k in sorted({*x, *y})
                   if x.get(k, path) != y.get(k, path))
        path.append(key)
        if key not in x or key not in y:
            return f"{'.'.join(path)}: only in " \
                   f"{'memory' if key in x else 'the files'}"
        x, y = x[key], y[key]
    return f"{'.'.join(path)}: {str(x)[:100]} | {str(y)[:100]}"


# --- One scenario -----------------------------------------------------------

class Play:
    """One scenario on its own failing disk."""

    def __init__(self, num: int, cmds: List[str], seed: int,
                 verbose: bool) -> None:
        self.num, self.cmds, self.verbose = num, cmds, verbose
        self.rnd = random.Random(f"{seed}/{num}")
        self.at = ""                      # the command, for reports
        self.found: List[Finding] = []
        self.stats = {"commands": 0, "refusals": 0, "stops": 0}
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="fcs_disk_"))
        self.disk = FailingDisk(self.root, self.rnd)
        self.workspaces = Workspaces()
        self.workspaces.storage = Storage(self.root)
        self.workspaces.storage.attach_crash_log(self.workspaces)
        self.ctx = run_scenarios._Ctx()
        self.ctx.restart_workspaces = self._restart
        self.limit: Optional[int] = None
        self.tight_from = (self.rnd.randrange(len(cmds))
                           if cmds and self.rnd.random() < TIGHT else None)
        self.healthy = True               # since the limit was set
        self.lines: List[str] = []        # the --verbose record

    def report(self, what: str) -> None:
        at = self.at if len(self.at) <= 100 else self.at[:97] + "..."
        if self.disk.failed:
            at += "   [" + "; ".join(self.disk.failed[:3]) + "]"
        self.found.append((self.num, at.replace("\n", "\\n"), what))

    def note(self, text: str) -> None:
        if self.verbose:
            self.lines.append(f"[{self.num}] {text}")

    @property
    def key(self) -> str:
        return self.ctx.guild_key

    @property
    def mgr(self):
        return self.workspaces.get(self.key)

    @property
    def storage(self) -> Storage:
        return self.workspaces.storage

    async def play(self) -> None:
        token_hex = secrets.token_hex
        # Match seeds and uids, from a generator of their own.
        ids = random.Random(f"{self.rnd.random()}")
        secrets.token_hex = lambda n=16: ids.randbytes(n).hex()
        try:
            with self.disk:
                for i, line in enumerate(self.cmds):
                    if i == self.tight_from:
                        self._tighten()
                    if not line.startswith("!"):
                        continue          # reply checks, `?file`, clicks
                    faulty = (not re.match(r"!(as|owner)\b", line)
                              and self.rnd.random() < FAULTS)
                    await self.step(line, faulty)
                    if self.rnd.random() < EXTRAS:
                        await self._extra()
        finally:
            secrets.token_hex = token_hex
            shutil.rmtree(self.root, ignore_errors=True)

    def _tighten(self) -> None:
        self.limit = (self.storage.server_usage(self.key)
                      + self.rnd.randint(*TIGHT_ROOM))
        self.healthy = True
        self._adopt(self.workspaces)

    def _restart(self) -> List[str]:
        """`!as restart` in a scenario."""
        from storage import reload_workspaces
        notes = reload_workspaces(self.workspaces)
        self._adopt(self.workspaces)
        return notes

    def _adopt(self, workspaces: Workspaces) -> None:
        """Play on with these servers, under the scenario's limit."""
        self.workspaces = workspaces
        if self.limit is not None:
            limit, key = self.limit, self.key
            real = type(workspaces.storage).server_limit
            workspaces.storage.server_limit = lambda k: (
                limit if k == key else real(workspaces.storage, k))

    def _fresh(self) -> Tuple[Workspaces, str]:
        """What a start would load now, and what it says on the console."""
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            fresh = Workspaces()
            fresh.storage = Storage(self.root)
            fresh.storage.open(fresh)
            fresh.get(self.key)
        for base, _dirs, files in os.walk(self.root):
            for f in files:
                if f.endswith(".tmp"):
                    self.report(f"a start leaves the half-written "
                                f"{os.path.relpath(base, self.root)}/{f}")
        # Clearing away a file the stop cut short is part of a start, and a
        # unit keeping its old var names (var_name_collision refuse) is said
        # at every start of such a match. A stop between systems.json and a
        # match leaves a var rename for the next start to finish, which says
        # so (what it loads is compared either way).
        return fresh, "\n".join(
            ln for ln in said.getvalue().splitlines()
            if "half-written" not in ln and "keeps its old var names" not in ln
            and not re.search(r"` (moved to `\w+`|stays as plain data) "
                              r"\(\w+_var\)", ln))

    async def type(self, line: str, ctx=None) -> List[str]:
        """A command, as typed; its replies."""
        ctx = ctx or self.ctx
        ctx.out = []
        try:
            parts = vtt_commands.split_command_line(
                run_scenarios.chat_text(line.lstrip("!")))
        except ValueError:
            return []
        if parts:
            await vtt_commands.registry.run(
                parts[0], parts[1:], ctx, self.workspaces.get(ctx.guild_key))
        return list(ctx.out)

    async def step(self, line: str, faulty: bool, ctx=None) -> None:
        """One command, and a fault in it when `faulty`."""
        self.at = line
        self.stats["commands"] += 1
        stop = faulty and self.rnd.random() < STOPS
        before = picture(self.mgr) if stop else {}
        if faulty:
            self.disk.arm(stop)
        out: List[str] = []
        try:
            out = await self.type(line, ctx)
        except Stopped:
            pass
        except Exception as ex:  # noqa: BLE001 - every one is a finding
            frame = traceback.extract_tb(ex.__traceback__)[-1]
            self.report(f"raised {type(ex).__name__}: {str(ex)[:200]} "
                        f"({os.path.basename(frame.filename)}:{frame.lineno})")
        stopped, failed = self.disk.stopped, list(self.disk.failed)
        self.disk.calm()
        self.disk.failed = failed         # named in a report
        if failed:
            self.healthy = False
            self.note(f"{'stop' if stopped else 'refusals'}: "
                      f"{'; '.join(failed)}   {line[:90]}")
        if stopped:
            self.stats["stops"] += 1
            await self._after_stop(before)
        elif failed:
            self.stats["refusals"] += 1
            await self._after_refusal()
        elif self.limit is not None and self.healthy:
            held = _dir_size(self.storage.server_dir(self.key))
            if held > self.limit * 1.02 and not out[-1:]:
                self.report(f"{held} bytes under a limit of {self.limit}")
        self.disk.failed = []

    async def _after_refusal(self) -> None:
        """The disk works again: the next save makes the folder say what the
        bot holds."""
        if not await self._saves_again():
            return
        held = picture(self.mgr)
        counted = self.storage.server_usage(self.key)
        real = _dir_size(self.storage.server_dir(self.key))
        if counted != real:
            self.report(f"the storage counter says {counted} bytes, the "
                        f"folder holds {real}")
        fresh, said = self._fresh()
        if said:
            self.report(f"the next start said: {said[:300]}")
        loaded = picture(fresh.get(self.key))
        self._compare(held, loaded, "after a refusal")
        if held != loaded:
            self._adopt(fresh)            # one fault, one report

    async def _after_stop(self, before: Dict[Tuple[str, ...], str]) -> None:
        after = picture(self.mgr)
        fresh, said = self._fresh()
        if said:
            self.report(f"the next start said: {said[:300]}")
        loaded = picture(fresh.get(self.key))
        new_rules = any(before.get(p) != after.get(p)
                        for p in {*before, *after} if p[0] == "system")
        for piece in sorted({*before, *after, *loaded}):
            was, now, got = (p.get(piece) for p in (before, after, loaded))
            if got == was or got == now:
                continue
            if piece[0].startswith("folder of "):
                continue                  # moves with its entry's own file
            if self.at.startswith("!server wipe ") and (
                    got is None or was is None
                    or piece[0] == "active matches"
                    # systems.json in the trash: a fresh `default`.
                    or piece == ("system", "default")):
                continue                  # folders go and come one at a time
            if piece[0] == "journal entry" and got is not None and \
                    json.loads(got).get("cmd") == LOADED_ENTRY:
                continue                  # the match saved, its entry not
            if piece[0] == "match" and new_rules and got is not None:
                continue                  # its file, under the other rules
            what = " ".join(piece)
            if got is None:
                self.report(f"{what}: gone after the stop")
            elif was is None and now is None:
                self.report(f"{what}: never recorded, and loaded")
            else:
                self.report(f"{what}: neither as before nor as after the "
                            f"command: " + "; ".join(
                                _difference(p, got) for p in (was, now) if p))
        for lib in ("template", "prefab"):
            texts: List[Set[str]] = [
                {t for p, t in pic.items() if p[0] == lib}
                for pic in (before, after, loaded)]
            for text in (texts[0] & texts[1]) - texts[2]:
                names = sorted({p[1] for pic in (before, after)
                                for p, t in pic.items()
                                if p[0] == lib and t == text})
                if self.at.startswith("!server wipe ") and any(
                        self._in_trash(f"{n}.json") for n in names):
                    continue              # a wipe's stop: it can be undone
                self.report(f"{lib} {' / '.join(names)}: gone under every "
                            f"name")
        self._adopt(fresh)
        if await self._saves_again():
            held = picture(self.mgr)
            loaded = picture(self._fresh()[0].get(self.key))
            self._compare(held, loaded, "after a stop and a save")

    def _in_trash(self, name: str) -> bool:
        """Whether a file of this name lies in what a wipe put away."""
        root = os.path.join(self.storage._trash_root(), self.key)
        return any(name in files for _d, _s, files in os.walk(root))

    async def _saves_again(self) -> bool:
        """A command on a healthy disk. False when the server won't save (a
        storage limit in the way, or files a recovery is waiting on)."""
        host = run_scenarios._Ctx()
        host.guild_key, host.channel_key = self.key, self.ctx.channel_key
        for line in self.rnd.choice((["!whoami"], ["!match var set disk_check "
                                                  f"{self.rnd.randrange(99)}"],
                                     ["!turn next", "!whoami"])):
            for reply in await self.type(line, host):
                if "💥" in reply or "Saving to disk failed" in reply:
                    self.report(f"then `{line}` answered: {reply[:300]}")
        return getattr(self.mgr, "recovery", None) is None

    def _compare(self, held: Dict[Tuple[str, ...], str],
                 loaded: Dict[Tuple[str, ...], str], when: str) -> None:
        for piece in sorted({*held, *loaded}):
            a, b = held.get(piece), loaded.get(piece)
            if a != b:
                self.report(f"{' '.join(piece)}: {when}, memory and a fresh "
                            f"start differ: {_difference(a, b)}")

    async def _extra(self) -> None:
        """A command that uses the disk, typed by the host; then the channel
        shows the scenario's match again."""
        host = run_scenarios._Ctx()
        host.guild_key, host.channel_key = self.key, self.ctx.channel_key
        shown = self.mgr.active_by_channel.get(host.channel_key)
        await self.step(self._storage_command(),
                        self.rnd.random() < EXTRA_FAULTS, host)
        if shown != self.mgr.active_by_channel.get(host.channel_key) \
                and shown in self.mgr.matches:
            await self.type(f"!match use {shown}", host)

    def _storage_command(self) -> str:
        pick, n = self.rnd.choice, self.rnd.randint
        m = self.mgr.matches.get(
            self.mgr.active_by_channel.get(self.ctx.channel_key))
        unit = pick(sorted(m.entities)) if m and m.entities else "nobody"
        tpl = lambda: f"disk_t{n(1, 3)}"                      # noqa: E731
        fab = lambda: f"disk_p{n(1, 2)}"                      # noqa: E731
        folder = lambda: pick(["a", "b", "b/c", "/"])         # noqa: E731
        system = m.system_name if m else "default"
        return pick((
            lambda: f"!template save {unit} {tpl()}",
            lambda: f"!template save {unit} {tpl()} folder={folder()}",
            lambda: f"!template move {tpl()} {folder()}",
            lambda: f"!template rename {tpl()} {tpl()}",
            lambda: f"!template copy {tpl()} {tpl()}",
            lambda: f"!template set {tpl()} vars.x {n(1, 99)}",
            lambda: f"!template remove {tpl()}",
            lambda: f"!template restore {tpl()}",
            lambda: f"!template folder rename {folder()} {pick(['a', 'd/e'])}",
            lambda: f"!template folder new {pick(['a', 'x/y'])}",
            lambda: f"!template folder remove {pick(['a', 'x', 'x/y'])}",
            lambda: f"!prefab save {fab()} 1 1 3 3",
            lambda: f"!prefab rename {fab()} {fab()}",
            lambda: f"!prefab remove {fab()}",
            lambda: f"!prefab restore {fab()}",
            lambda: f"!ent set_var {unit} disk_v {n(0, 99)}",
            lambda: f"!player set me disk_v {n(0, 99)}",
            lambda: f"!player add me notes.n {n(1, 9)}",
            lambda: f"!player new disk_u{n(0, 1)}",
            lambda: f"!player remove disk_u{n(0, 1)}",
            lambda: "!turn next",
            lambda: f"!func def disk_f a \"a + {n(0, 9)}\"",
            lambda: "!func revert disk_f",
            lambda: "!func remove disk_f confirm",
            lambda: f"!system table def {system} disk_t \"{n(1, 9)}:a\"",
            lambda: f"!system table revert {system} disk_t",
            lambda: f"!undo command {n(1, 3)} confirm",
            lambda: "!undo turn 1 confirm",
            lambda: f"!undo command {n(1, 3)} unit={unit}",
            lambda: f"!history restore disk{n(0, 2)} unit={unit}",
            lambda: f"!history restore disk{n(0, 2)} confirm",
            lambda: "!redo",
            lambda: "!redo",
            lambda: "!redo 2",
            lambda: "!retry",
            lambda: "!retry new_dice",
            lambda: f"!history save disk{n(0, 2)}",
            lambda: f"!history delete disk{n(0, 2)}",
            lambda: f"!history export disk{n(0, 2)} disk_e overwrite",
            lambda: f"!store save disk_s{n(0, 1)} overwrite",
            lambda: f"!store load disk_s{n(0, 1)}",
            lambda: "!match new disk_m Other 6 6",
            lambda: "!match remove disk_m confirm",
            lambda: "!match restore disk_m",
            lambda: "!match clone disk_k",
            lambda: "!match remove disk_k confirm",
            lambda: "!match rerun",
            lambda: "!match rerun undo",
            lambda: f"!system set {system} command_journal_limit "
                    f"{pick([3, 5, 200])}",
            lambda: f"!system set {system} persist_undo_history "
                    f"{pick(['true', 'true', 'false'])}",
            lambda: f"!system set {system} autosave_command_retention_turns "
                    f"{n(1, 3)}",
            lambda: f"!system set {system} redo_steps {pick([0, 1, 10])}",
            lambda: "!system new disk_sys",
            lambda: "!system remove disk_sys",
            lambda: "!system undo confirm",
            lambda: f"!server perms grant host disk_role{n(0, 3)}",
        ))()


# --- The run ----------------------------------------------------------------

def _play_chunk(chunk: List[Tuple[int, List[str]]], seed: int, verbose: bool
                ) -> Tuple[List[Finding], Dict[str, int], List[str]]:
    """A worker's share: each scenario on a disk of its own."""
    # Built once in a process, from a match with a seed of its own: built
    # now, so no scenario's dice depend on the ones played before it.
    function_reference()

    async def play():
        found: List[Finding] = []
        stats: Dict[str, int] = {}
        lines: List[str] = []
        for num, cmds in chunk:
            # The bot's console lines are no part of the check.
            with contextlib.redirect_stdout(io.StringIO()):
                p = Play(num, cmds, seed, verbose)
                await p.play()
            found += p.found
            lines += p.lines
            for k, n in p.stats.items():
                stats[k] = stats.get(k, 0) + n
        return found, stats, lines
    return asyncio.run(play())


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Play test_sequences.txt on a disk that fails.")
    ap.add_argument("numbers", nargs="*", type=int,
                    help="scenario numbers (default: all)")
    ap.add_argument("--seed", type=int, default=1,
                    help="picks the failures and the added commands")
    ap.add_argument("--every", type=int, default=1, metavar="N",
                    help="only each Nth scenario")
    ap.add_argument("-v", "--verbose", action="store_true",
                    help="print every failure and the command it hit")
    ap.add_argument("-j", "--jobs", type=int,
                    default=min(8, os.cpu_count() or 1),
                    help="worker processes")
    args = ap.parse_args()

    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "test_sequences.txt")
    scenarios = [(num, cmds) for num, _title, cmds, _allows
                 in run_scenarios.parse_scenarios(path)]
    if args.numbers:
        missing = set(args.numbers) - {num for num, _c in scenarios}
        if missing:
            print("No scenario " + ", ".join(map(str, sorted(missing))))
            return 1
        scenarios = [s for s in scenarios if s[0] in set(args.numbers)]
    scenarios = scenarios[::max(1, args.every)]
    chunks = [scenarios[i:i + CHUNK] for i in range(0, len(scenarios), CHUNK)]

    start = time.time()
    if args.jobs <= 1 or len(chunks) <= 1:
        results = [_play_chunk(c, args.seed, args.verbose) for c in chunks]
    else:
        with concurrent.futures.ProcessPoolExecutor(args.jobs) as pool:
            results = list(pool.map(
                _play_chunk, chunks, [args.seed] * len(chunks),
                [args.verbose] * len(chunks)))
    found: List[Finding] = []
    stats: Dict[str, int] = {}
    for part, counts, lines in results:
        found += part
        for k, n in counts.items():
            stats[k] = stats.get(k, 0) + n
        for ln in lines:
            print(ln)
    for num, at, what in found:
        print(f"[{num}] {at}\n      {what}")
    print(f"{len(scenarios)} scenario(s) on a failing disk, seed {args.seed}: "
          f"{stats.get('commands', 0)} commands, {stats.get('refusals', 0)} "
          f"with refusals, {stats.get('stops', 0)} stops, "
          f"{time.time() - start:.0f} s; {len(found)} finding(s).")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
