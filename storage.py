"""storage.py — the bot's data on disk: one folder per server.

Layout under the data root (default `data/` next to the code):

    bot_settings.json           the bot owner's settings (storage limits,
                                rule ceilings)
    errors.json                 the error log (crashes with their ref
                                numbers and tracebacks, `!owner errors`)
    .trash/<server>/<stamp>-<scope>/
                                what a `!server wipe` removed, kept 24 h for
                                `!server wipe undo` (counts toward the global
                                limit only)
    <server>/                   one per server (a Discord guild id, or
                                `local` for the CLI / GUI)
        workspace.json          channel pointers, default system, per-channel
                                system defaults
        systems.json            the server's game systems
        players.json            player data (`player:<name>`, player_data.py)
        system_history.json, audit.json, definition_history.json
                                the `!system undo` steps, the `!server audit`
                                log, earlier versions of the systems'
                                definitions (`!system func history`, ...)
        matches/<id>.json       one per match (Match.to_dict without history)
        matches/<id>/history/   that match's undo history: index.json (the
                                snapshots' metadata) + <sequence>.json each,
                                and definitions.json (earlier versions of its
                                definitions, `!func history`, ...)
        saves/                  `!store save`, `!history export`, `!run` files
        sprites/                the server's own sprites (searched before the
                                shared sprites/ folder)
        templates/[<folder>/]<name>.json
                                saved entity and partial templates
                                (`!template`): written when saved, loaded at
                                start — even with match persistence off;
                                folders organize them, names are unique
        templates/.trash/       replaced / edited / deleted template versions,
                                kept 24 h (`!template restore`), cut first
                                when the server nears its limit
        prefabs/[<folder>/]<name>.json
                                saved prefabs (`!prefab`), with their own
                                .trash/
        corrupt/                files that failed to load, moved aside

The live state is in memory (logic.Workspaces); this module mirrors it. After
every command (`commit`), each file whose content changed is rewritten — the
match state is serialized and compared with the text last written — and files
of removed matches / snapshots are deleted. Each file write is atomic (a temp
file moved over the target); a crash between two files of one command can
leave them a command apart, which is accepted (no journal).

Storage limits: a server's folder may hold `server_limit` bytes and the whole
data root `global_limit` (bot_settings.json, `!owner limit`). A commit that
would grow past either first cuts the server's oldest persisted autosaves
(matches whose `storage_trim_autosaves` rule is on); if that can't make room,
the command is rolled back — every match, the channel pointers and the systems
go back to what is on disk — and the caller is warned. A commit that doesn't
grow the data is always allowed.
"""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import time
import uuid
from typing import Any, Dict, List, Optional, Set, Tuple

from logic import (GameSystem, is_file_id, Match, MatchManager,
                   RULE_CEILINGS, VTTError, Workspaces, check_template,
                   check_template_name, legacy_template_fixes,
                   LEGACY_IDS_OK, owner_limit, unreachable_id,
                   check_role_perms, state_text, LOCAL_WORKSPACE,
                   check_library_folder, folder_ancestors,
                   LIBRARY_FOLDER_DEPTH, STRAY_TEMP_FILES)
from match_history import (DefinitionLog, MatchHistory, HistoryError,
                           _now_iso)
from journal import start_header
import player_data

MB = 1024 * 1024
DEFAULT_SERVER_LIMIT_MB = 1000
DEFAULT_GLOBAL_LIMIT_MB = 20 * 1024
TRASH_SECONDS = 24 * 3600
TRASH_DIR = ".trash"
SETTINGS_FILE = "bot_settings.json"
# The bot's error log (logic.CrashLog: `!owner errors`, `!server errors`).
ERRORS_FILE = "errors.json"

def valid_id(name: Any) -> bool:
    return is_file_id(name)


def _dump(obj: Any) -> str:
    """The text written to disk: compact, keys in their order in memory.
    That order is meaningful (units, passives, statuses and watchers act in
    creation order: turn ties under insertion_order, hook firing), so a
    reload keeps it; an unchanged state still serializes to the same text."""
    return json.dumps(obj, separators=(",", ":"))


# Server-wide lists kept beside systems.json: `_written` key -> (file name,
# MatchManager attribute).
# The key of a match file holding a copy of its system chain
# (system_load_failure = match_backup).
SYSTEM_BACKUP_KEY = "system_backup"

# The server files a copy is taken of each time they change (backups/,
# `!server backups`): what a server can't be rebuilt without.
BACKUP_DIR = "backups"
BACKED_UP_FILES = ("systems.json", "workspace.json", "players.json",
                   "system_history.json", "audit.json")
# What belongs to the people of the server (#710, player_data.py).
PLAYERS_FILE = "players.json"
# Of those, the logs (only server_backup_log_count copies kept).
BACKED_UP_LOGS = ("players.json", "system_history.json", "audit.json")

SERVER_LOGS: Dict[str, Tuple[str, str]] = {
    "syshist": ("system_history.json", "system_history"),
    "audit": ("audit.json", "audit_log"),
    "defs": ("definition_history.json", "definition_log"),
}


def _log_text(log: Any) -> str:
    """A server log as its file holds it."""
    return log.text() if isinstance(log, DefinitionLog) else _dump(log)


def _set_log(mgr: MatchManager, attr: str, entries: List[Any]) -> None:
    setattr(mgr, attr, DefinitionLog(entries) if attr == "definition_log"
            else entries)


# A text file at the top of each Discord server's folder naming the server
# (the folder is its numeric id): `0 server - <name>.txt`. Written at bot
# startup for every server with a folder, and after a command whose server
# name differs from the one last written (a new server's first save, a
# rename); a rename replaces the file. The bot never loads it; `!owner
# servers` / `!owner storage` read it for a server not in memory.
SERVER_LABEL_PREFIX = "0 server - "
SERVER_LABEL_SUFFIX = ".txt"
SERVER_LABEL_NAME_MAX = 80
# The name part's most bytes once encoded (W12): a file name holds 255
# bytes on common file systems, and the write goes through a temporary
# name about 40 bytes longer; an emoji takes 4 bytes, a CJK character 3.
SERVER_LABEL_NAME_BYTES = 150
_LABEL_BAD_CHARS = set('<>:"/\\|?*')


def server_label_file(name: str, key: str) -> str:
    """The label file's name for server `name`: characters no file system
    takes become `_`, whitespace runs one space, cut at
    SERVER_LABEL_NAME_MAX characters and SERVER_LABEL_NAME_BYTES encoded
    bytes, the key when nothing is left."""
    text = "".join("_" if (c in _LABEL_BAD_CHARS or ord(c) < 32) else c
                   for c in str(name))
    text = " ".join(text.split())[:SERVER_LABEL_NAME_MAX]
    while len(text.encode("utf-8")) > SERVER_LABEL_NAME_BYTES:
        text = text[:-1]
    text = text.rstrip(" .")
    return f"{SERVER_LABEL_PREFIX}{text or key}{SERVER_LABEL_SUFFIX}"


def _is_label_file(fname: str) -> bool:
    return (fname.startswith(SERVER_LABEL_PREFIX)
            and fname.endswith(SERVER_LABEL_SUFFIX))


def _disk_state(d: Dict[str, Any]) -> Dict[str, Any]:
    """A match state as written to disk: without its `rules`, a copy of its
    game system's (5-6 KB a match, and again in every undo snapshot) that is
    rebuilt from the system whenever a match is loaded or restored. Leaving
    it out also keeps a rule change from growing every match file."""
    return {k: v for k, v in d.items() if k != "rules"}


# The temp file an all-or-nothing write goes through.
_TEMP_FILE_RE = re.compile(r"\..+\.[0-9a-f]{32}\.tmp")


def _write_text(path: str, text: str) -> None:
    """Write `text` to `path` all-or-nothing (temp file + rename)."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, f".{os.path.basename(path)}.{uuid.uuid4().hex}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except FileNotFoundError:
            pass
        except OSError:
            STRAY_TEMP_FILES.add(tmp)
        raise


def _mtime(path: str) -> float:
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def _file_size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _dir_size(path: str) -> int:
    total = 0
    for base, _dirs, files in os.walk(path):
        for name in files:
            total += _file_size(os.path.join(base, name))
    return total


def _temp_files(folder: str) -> List[str]:
    """The half-written files (_write_text, logic.write_text_file) anywhere
    in `folder`."""
    return [os.path.join(base, f) for base, _dirs, files in os.walk(folder)
            for f in files if _TEMP_FILE_RE.fullmatch(f)]


def kept_copy_name(rec: Dict[str, Any], mid: str) -> str:
    """The file name of a kept match copy: its time stamp and the match."""
    return f"{rec['at']:.3f}-{mid}.json"


def _remove_path(path: str) -> bool:
    """Delete a file or folder; False when the disk refused."""
    try:
        if os.path.isdir(path):
            shutil.rmtree(path)
        elif os.path.exists(path):
            os.remove(path)
    except OSError:
        return False
    return True


def _move_if_there(src: str, dest: str, moved: List[Tuple[str, str]]) -> None:
    """Move a file or folder that exists, noting it in `moved`."""
    if os.path.exists(src):
        shutil.move(src, dest)
        moved.append((src, dest))


def _move_back(moved: List[Tuple[str, str]]) -> bool:
    """Put back what _move_if_there moved; False when the disk refused one."""
    ok = True
    for src, dest in reversed(moved):
        try:
            shutil.move(dest, src)
        except OSError:
            ok = False
    return ok


def fmt_bytes(n: float) -> str:
    if n >= MB:
        return f"{n / MB:.1f} MB"
    if n >= 1024:
        return f"{n / 1024:.1f} KB"
    return f"{int(n)} B"


class Storage:
    """See the module docstring. One instance serves every workspace; it is
    reached from a manager as `mgr.workspaces.storage`."""

    def __init__(self, root: str, persist: bool = True):
        self.root = os.path.abspath(root)
        os.makedirs(self.root, exist_ok=True)
        # persist=False (cli.py / gui.py with match persistence off in
        # local_settings.json): nothing is loaded from or committed to the
        # server folders; the data folder still holds the bot settings and
        # each server's saves/ and sprites/.
        self.persist = persist
        self.settings: Dict[str, Any] = {"limits": {}, "ceilings": {}}
        # What was last written, per server: the text of each file, so a
        # commit rewrites only what changed and a rollback can read it back.
        #   {"workspace": str, "systems": str, "matches": {mid: str},
        #    "index": {mid: str}, "seqs": {mid: {seq: base}}, "hist": {mid: (seq, turn, player log)}}
        self._written: Dict[str, Dict[str, Any]] = {}
        # Bytes in each top-level folder of the root (a server, or .trash),
        # kept current by the writes this class makes; rescanned by
        # `rescan` (startup, `!owner storage`, files written elsewhere).
        self._usage: Dict[str, int] = {}
        self._last_trash_purge = 0.0
        # storage_trim_autosaves per match as of the last commit (see
        # _trim_candidates).
        self._trim_before: Dict[str, Dict[str, bool]] = {}
        # Command journals on disk, per server: {match id: {segment number:
        # entries written}} (see write_journals).
        self._jwritten: Dict[str, Dict[str, Dict[int, float]]] = {}
        # Whose files a match's journal folder holds: the Journal object. A
        # rerun, its undo or a match made again under the id brings another
        # one, and then every file there is stale.
        self._jfiles: Dict[str, Dict[str, Any]] = {}
        # Files a commit that failed may have written: what they hold isn't
        # what `_written` says, so the next commit puts each down again.
        self._unsure: Dict[str, Set[str]] = {}
        # Files a commit couldn't delete, per server (_retry_removals).
        self._undeleted: Dict[str, Set[str]] = {}
        # Kept match copies a running command restored a match from: they go
        # once that match is saved, and count for nothing until then.
        self.restoring: Set[str] = set()
        # The matches whose files the last commit of each server rewrote:
        # a journaled match changed from outside its channel shows up here.
        self.last_changed: Dict[str, set] = {}
        # Server key -> the name its label file was last written with.
        self._labels: Dict[str, str] = {}
        self._load_settings()
        # The owner's rule ceilings are process-wide (logic.RULE_CEILINGS).
        RULE_CEILINGS.clear()
        RULE_CEILINGS.update(self.settings["ceilings"])

    # ---- paths ------------------------------------------------------------
    def server_dir(self, key: str) -> str:
        if not valid_id(key):
            raise VTTError("This server's workspace key can't name a folder.")
        return os.path.join(self.root, key)

    def saves_dir(self, key: str) -> str:
        return os.path.join(self.server_dir(key), "saves")

    def sprites_dir(self, key: str) -> str:
        return os.path.join(self.server_dir(key), "sprites")

    def _match_file(self, key: str, mid: str) -> str:
        return os.path.join(self.server_dir(key), "matches", f"{mid}.json")

    def _history_dir(self, key: str, mid: str) -> str:
        return os.path.join(self.server_dir(key), "matches", mid, "history")

    def _journal_dir(self, key: str, mid: str) -> str:
        return os.path.join(self.server_dir(key), "matches", mid, "journal")

    def _snap_file(self, key: str, mid: str, seq: int) -> str:
        return os.path.join(self._history_dir(key, mid), f"{seq}.json")

    def _trash_root(self) -> str:
        return os.path.join(self.root, TRASH_DIR)

    def templates_dir(self, key: str) -> str:
        return os.path.join(self.server_dir(key), "templates")

    def library_dir(self, key: str, lib: str = "templates") -> str:
        """The folder of server `key`'s library `lib`: templates/ for entity
        and partial templates, prefabs/ for prefabs (their own namespace).
        Each holds the library's folders as subfolders (organization only:
        a name is unique across a library)."""
        return os.path.join(self.server_dir(key),
                            "prefabs" if lib == "prefabs" else "templates")

    def folder_dir(self, key: str, lib: str, folder: str) -> str:
        base = self.library_dir(key, lib)
        return os.path.join(base, *folder.split("/")) if folder else base

    def template_file(self, mgr: MatchManager, name: str,
                      lib: str = "templates",
                      folder: Optional[str] = None) -> str:
        """The file of library `lib`'s entry `name`: in `folder`, by default
        the folder it lives in now."""
        if folder is None:
            folder = mgr.lib_folder(lib, name)
        return os.path.join(self.folder_dir(mgr.guild_key, lib, folder),
                            f"{name}.json")

    # ---- entity templates -------------------------------------------------
    # Templates are the server's library, outside the match state: each one
    # is written the moment it is saved and removed the moment it is deleted
    # (never through commit / rollback), and they load at start whether or
    # not match persistence is on.
    # Old versions: a template that is replaced, edited or deleted keeps its
    # previous file in templates/.trash/[<folder>/]<stamp>-<name>.json for
    # 24 hours (`!template trash` / `!template restore`), the folder it was
    # in mirrored there. They count toward the server's limit and are the
    # first thing cut when a write needs room.
    # These methods change the disk only; the caller keeps the manager's
    # folder records (MatchManager.lib_set_folder and friends).
    def template_trash_dir(self, key: str, lib: str = "templates") -> str:
        return os.path.join(self.library_dir(key, lib), TRASH_DIR)

    def trash_folder(self, key: str, path: str, lib: str = "templates") -> str:
        """The library folder an old version in the trash was in."""
        rel = os.path.relpath(os.path.dirname(path),
                              self.template_trash_dir(key, lib))
        return "" if rel in (".", "") else rel.replace(os.sep, "/")

    def write_template(self, mgr: MatchManager, name: str,
                       data: Dict[str, Any], keep_old: bool = True,
                       lib: str = "templates",
                       folder: Optional[str] = None) -> Tuple[List[str], bool]:
        """Write template `name` (a prefab with lib="prefabs") into `folder`
        (default: the folder it is in now), first moving the file it
        replaces into the library's trash (keep_old). Returns (notes,
        whether an old version was kept). Room is made BEFORE anything
        moves (old versions are cut oldest first), so a refused write
        changes nothing on disk."""
        key = mgr.guild_key
        old_path = self.template_file(mgr, name, lib)
        path = self.template_file(mgr, name, lib, folder)
        # Keys in their order (a template's passives fire in it).
        text = json.dumps(data, indent=2) + "\n"
        size = len(text.encode("utf-8"))
        old = _file_size(old_path)
        kept = keep_old and os.path.isfile(old_path)
        # A kept old version still counts, so the whole new file is growth.
        notes = self._room_for_template(key, size if kept else size - old)
        # The trash gets a COPY and the new file goes over the old one, so a
        # full disk or a stop in between never leaves the library without
        # the template.
        trashed = (self.trash_template(mgr, name, lib, copy_only=True)
                   if kept else None)
        try:
            _write_text(path, text)
        except OSError:
            self._drop_copy(key, trashed)
            raise
        if old_path != path and not _remove_path(old_path):
            self._undeleted.setdefault(key, set()).add(old_path)
        self.note_written(key, path, 0 if kept else old)
        return notes, kept

    def trash_template(self, mgr: MatchManager, name: str,
                       lib: str = "templates",
                       copy_only: bool = False) -> Optional[str]:
        """Move template `name`'s file into the library's trash (no change
        in size), under the folder it was in; `copy_only` leaves the file
        where it is. Returns the trashed file's path, None when there is no
        file."""
        key = mgr.guild_key
        path = self.template_file(mgr, name, lib)
        if not os.path.isfile(path):
            return None
        folder = mgr.lib_folder(lib, name)
        tdir = self.template_trash_dir(key, lib)
        if folder:
            tdir = os.path.join(tdir, *folder.split("/"))
        os.makedirs(tdir, exist_ok=True)
        stamp = time.time()
        dest = os.path.join(tdir, f"{stamp:.6f}-{name}.json")
        while os.path.exists(dest):
            stamp += 0.000001
            dest = os.path.join(tdir, f"{stamp:.6f}-{name}.json")
        if copy_only:
            with open(path, encoding="utf-8") as f:
                _write_text(dest, f.read())
        else:
            os.replace(path, dest)
        return dest

    def _drop_copy(self, key: str, trashed: Optional[str]) -> None:
        """The write a trash copy was made for failed: the copy goes, now or
        with a later commit."""
        if trashed and not _remove_path(trashed):
            self._undeleted.setdefault(key, set()).add(trashed)

    def delete_template(self, mgr: MatchManager, name: str,
                        lib: str = "templates") -> None:
        """Move template `name` to the library's trash."""
        self.trash_template(mgr, name, lib)

    def rename_template_file(self, mgr: MatchManager, old: str,
                             new: str, lib: str = "templates") -> bool:
        """Rename an entry's file in its folder (the new name takes the
        old one's folder), replacing an entry already named `new`, which
        the trash gets a copy of first; returns whether there was one."""
        folder = mgr.lib_folder(lib, old)
        src = self.template_file(mgr, old, lib, folder)
        dest = self.template_file(mgr, new, lib, folder)
        there = self.template_file(mgr, new, lib)
        if not os.path.isfile(src):
            return False
        trashed = self.trash_template(mgr, new, lib, copy_only=True)
        try:
            os.replace(src, dest)
        except OSError:
            self._drop_copy(mgr.guild_key, trashed)
            raise
        if trashed and there != dest and not _remove_path(there):
            self._undeleted.setdefault(mgr.guild_key, set()).add(there)
        return trashed is not None

    def move_template_file(self, mgr: MatchManager, name: str, folder: str,
                           lib: str = "templates") -> None:
        """Move an entry's file into `folder` (no change in size)."""
        src = self.template_file(mgr, name, lib)
        dest = self.template_file(mgr, name, lib, folder)
        if src != dest and os.path.isfile(src):
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            os.replace(src, dest)

    def make_folder(self, key: str, lib: str, folder: str) -> None:
        if folder:
            os.makedirs(self.folder_dir(key, lib, folder), exist_ok=True)

    def remove_folder(self, key: str, lib: str, folder: str) -> None:
        """Remove an empty folder (with its empty subfolders). Raises when
        the folder holds a file on disk, which the caller didn't know of
        (an operator's own file)."""
        path = self.folder_dir(key, lib, folder)
        if not folder or not os.path.isdir(path):
            return
        for base, _dirs, files in os.walk(path):
            if files:
                raise VTTError(
                    f"Folder `{folder}/` holds a file the bot doesn't load "
                    f"(`{os.path.relpath(os.path.join(base, files[0]), self.root)}`"
                    f"); move it away first.")
        shutil.rmtree(path)

    def rename_folder(self, key: str, lib: str, old: str, new: str) -> None:
        """Move folder `old` (with its entries and subfolders) to `new`,
        which must not exist on disk."""
        src = self.folder_dir(key, lib, old)
        dest = self.folder_dir(key, lib, new)
        if os.path.exists(dest):
            raise VTTError(f"Folder `{new}/` already exists on disk.")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if os.path.isdir(src):
            os.replace(src, dest)
        else:
            os.makedirs(dest, exist_ok=True)

    def prune_folder(self, key: str, lib: str, folder: str) -> None:
        """Remove `folder`'s directory when it is empty on disk."""
        path = self.folder_dir(key, lib, folder)
        if folder and os.path.isdir(path):
            try:
                os.rmdir(path)
            except OSError:
                pass

    def template_trash(self, key: str, name: Optional[str] = None,
                       lib: str = "templates"
                       ) -> List[Tuple[float, str, str]]:
        """(time, template name, path) of server `key`'s old versions in
        library `lib` from the last 24 hours, newest first (any folder;
        `trash_folder` names a version's); older ones are deleted on the
        way."""
        tdir = self.template_trash_dir(key, lib)
        out: List[Tuple[float, str, str]] = []
        if not os.path.isdir(tdir):
            return out
        now = time.time()
        for base, _dirs, files in os.walk(tdir):
            for fname in files:
                stamp_s, _, rest = fname.partition("-")
                if not rest.endswith(".json"):
                    continue
                try:
                    stamp = float(stamp_s)
                except ValueError:
                    continue
                path = os.path.join(base, fname)
                if now - stamp > TRASH_SECONDS:
                    self._drop_file(key, path)
                    continue
                tname = rest[:-5]
                if name is None or tname == name:
                    out.append((stamp, tname, path))
        out.sort(reverse=True)
        return out

    def drop_trashed_template(self, key: str, path: str) -> None:
        self._drop_file(key, path)

    def _drop_file(self, key: str, path: str) -> int:
        """Delete a file of server `key` and count it off its usage; the
        bytes freed (at least 1), 0 when the disk refused."""
        size = _file_size(path)
        if not _remove_path(path):
            return 0
        self._add_usage(key, -size)
        return max(1, size)

    def _cut_template_trash(self, key: str, need: int) -> Tuple[int, int]:
        """Delete server `key`'s oldest old template versions until `need`
        bytes are freed (or none are left). Returns (count, bytes freed)."""
        n = freed = 0
        olds = sorted(self.template_trash(key)
                      + self.template_trash(key, lib="prefabs"))
        for _stamp, _name, path in olds:
            if freed >= need:
                break
            got = self._drop_file(key, path)
            n += 1 if got else 0
            freed += got
        return n, freed

    def _room_for_template(self, key: str, delta: int) -> List[str]:
        if self._over_limit(key, delta) is None:
            return []
        kcut = self._room_by_kept(key, lambda: delta)
        msgs = ([f"🗄️ Storage limit: cut the {kcut} oldest kept match "
                 f"cop{'y' if kcut == 1 else 'ies'} (`!match trash`) to "
                 f"make room."] if kcut else [])
        n = 0
        while self._over_limit(key, delta) is not None:
            cut, _freed = self._cut_template_trash(key, 1)
            if not cut:
                break
            n += cut
        msg = self._over_limit(key, delta)
        if msg:
            raise VTTError(msg.removeprefix("❌ "))
        return msgs + ([f"🗄️ Storage limit: cut the {n} oldest old "
                        f"template / prefab version(s) to make room."]
                       if n else [])

    def _scan_library(self, mgr: MatchManager, lib: str, notes: List[str]
                      ) -> List[Tuple[str, str, str]]:
        """(name, path, folder) of every entry file of library `lib`, each
        name once: records the library's folders on `mgr`, skips (with a
        note) a folder whose name the bot can't use, and moves every copy
        of a name found in two folders but the newest to corrupt/ (a note,
        and an entry in the error log)."""
        key = mgr.guild_key
        base = self.library_dir(key, lib)
        mgr.lib_reset(lib)
        found: Dict[str, List[Tuple[str, str]]] = {}
        if not os.path.isdir(base):
            return []
        for here, dirs, files in os.walk(base):
            rel = os.path.relpath(here, base)
            folder = "" if rel == "." else rel.replace(os.sep, "/")
            keep = []
            for d in sorted(dirs):
                if d.startswith("."):
                    continue
                sub = f"{folder}/{d}" if folder else d
                try:
                    ok = check_library_folder(sub) == sub
                except VTTError:
                    ok = False
                if ok:
                    keep.append(d)
                    mgr.lib_dirs(lib).update(folder_ancestors(sub))
                else:
                    notes.append(
                        f"⚠️ [{key}] {lib}/{sub} isn't a folder name the "
                        f"library uses (lower-case letters, digits, `_` and "
                        f"`-`, at most {LIBRARY_FOLDER_DEPTH} levels); the "
                        f"files in it weren't loaded.")
            dirs[:] = keep
            for fname in sorted(files):
                if fname.endswith(".json"):
                    found.setdefault(fname[:-5], []).append(
                        (os.path.join(here, fname), folder))
        out: List[Tuple[str, str, str]] = []
        for name in sorted(found):
            cands = found[name]
            if len(cands) > 1:
                # The copy changed last wins (user call); the others go to
                # corrupt/, kept for an operator.
                cands.sort(key=lambda c: (-_mtime(c[0]), c[0]))
                kept = os.path.relpath(cands[0][0], self.root)
                for path, _folder in cands[1:]:
                    why = f"a second copy of `{name}`, which loads from {kept}"
                    note = self._quarantine(key, path, why)
                    notes.append(note)
                    self._record_load_problem(mgr, note)
            out.append((name, cands[0][0], cands[0][1]))
        return out

    def _record_load_problem(self, mgr: MatchManager, text: str) -> None:
        """An entry in the error log (`!server errors`) for a load problem
        an operator should see."""
        ws = getattr(mgr, "workspaces", None)
        log = getattr(ws, "crashes", None)
        if log is None:
            return
        try:
            raise VTTError(text.removeprefix("⚠️ "))
        except VTTError as ex:
            log.record("loading the server's library", ex,
                       server=mgr.guild_key)

    def load_templates(self, mgr: MatchManager) -> List[str]:
        """Read the server's templates/ folder (its subfolders too) into
        `mgr.templates`; a file that doesn't load is moved to corrupt/."""
        key = mgr.guild_key
        # Old prefabs out of templates/ first, so they don't read as
        # templates.
        notes: List[str] = self._migrate_prefabs(key)
        mgr.templates = {}
        fixed: List[str] = []
        for stem, fpath, folder in self._scan_library(mgr, "templates", notes):
            try:
                name = check_template_name(stem, legacy=True)
                if name != stem:
                    raise ValueError("file name isn't a template name")
                raw = self._read_json(fpath)
                fixes = legacy_template_fixes(raw, name)
                for note in fixes:
                    print(f"⚠️ [{key}] {note}")
                token = LEGACY_IDS_OK.set(True)
                try:
                    data, _ = check_template(raw, name)
                finally:
                    LEGACY_IDS_OK.reset(token)
            except Exception as ex:  # noqa: BLE001 - any bad file is quarantined
                notes.append(self._quarantine(key, fpath, type(ex).__name__))
                continue
            mgr.templates[name] = data
            mgr.lib_set_folder("templates", name, folder)
            if fixes:
                fixed.append(name)
        # A template the load changed is recorded in every match journal
        # as a library save is, so a replay spawns what the server holds.
        for name in fixed:
            for m in mgr.matches.values():
                if m.journal is not None:
                    m.journal.add({
                        "kind": "template", "name": name, "new_name": None,
                        "at": _now_iso(),
                        "by": "", "what": "updated at load",
                        "data": copy.deepcopy(mgr.templates[name])})
        return notes

    def _migrate_prefabs(self, key: str) -> List[str]:
        """Prefabs lived in templates/prefabs/ before they had folders; a
        server whose prefabs/ folder doesn't exist yet gets them moved
        there (the files that read as prefabs, and their old versions)."""
        from prefab import check_prefab
        old = os.path.join(self.templates_dir(key), "prefabs")
        new = self.library_dir(key, "prefabs")
        if not os.path.isdir(old) or os.path.exists(new):
            return []
        moved = 0
        for fname in sorted(os.listdir(old)):
            path = os.path.join(old, fname)
            if not (fname.endswith(".json") and os.path.isfile(path)):
                continue
            try:
                check_prefab(self._read_json(path), fname[:-5])
            except Exception:  # noqa: BLE001 - not a prefab: a template folder's
                continue
            os.makedirs(new, exist_ok=True)
            os.replace(path, os.path.join(new, fname))
            moved += 1
        otrash = os.path.join(old, TRASH_DIR)
        if moved and os.path.isdir(otrash):
            os.replace(otrash, os.path.join(new, TRASH_DIR))
        try:
            os.rmdir(old)
        except OSError:
            pass
        return ([f"ℹ️ [{key}] moved {moved} prefab(s) from templates/prefabs/ "
                 f"to prefabs/."] if moved else [])

    def load_prefabs(self, mgr: MatchManager) -> List[str]:
        """Read the server's prefabs/ folder (its subfolders too) into
        `mgr.prefabs`; a file that doesn't load is moved to corrupt/."""
        from prefab import check_prefab, check_prefab_name
        key = mgr.guild_key
        notes: List[str] = []
        mgr.prefabs = {}
        for stem, fpath, folder in self._scan_library(mgr, "prefabs", notes):
            try:
                name = check_prefab_name(stem)
                if name != stem:
                    raise ValueError("file name isn't a prefab name")
                data = check_prefab(self._read_json(fpath), name)
            except Exception as ex:  # noqa: BLE001 - any bad file is quarantined
                notes.append(self._quarantine(key, fpath, type(ex).__name__))
                continue
            mgr.prefabs[name] = data
            mgr.lib_set_folder("prefabs", name, folder)
        return notes

    # ---- error log --------------------------------------------------------
    def attach_crash_log(self, workspaces: Workspaces) -> None:
        """Load errors.json into the workspaces' crash log and have each new
        entry written back. Match persistence off: kept in memory only."""
        log = workspaces.crashes
        if not self.persist:
            return
        log.alert_channel = self.settings.get("crash_alerts")
        path = os.path.join(self.root, ERRORS_FILE)
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict):
                    raise ValueError("not an object")
                log.load(data)
            except (OSError, ValueError, TypeError) as ex:
                print(f"⚠️ {ERRORS_FILE} couldn't be read ({ex}); starting "
                      f"a new error log.")
        log.save = self.save_crash_log

    def save_crash_log(self, log: Any) -> None:
        _write_text(os.path.join(self.root, ERRORS_FILE),
                    json.dumps(log.to_dict(), indent=1, sort_keys=True))

    # ---- bot settings -----------------------------------------------------
    def _load_settings(self) -> None:
        path = os.path.join(self.root, SETTINGS_FILE)
        if not os.path.exists(path):
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("not an object")
        except (OSError, ValueError) as ex:
            print(f"⚠️ {SETTINGS_FILE} couldn't be read ({ex}); using the "
                  f"default limits.")
            return
        self.settings["limits"] = dict(data.get("limits") or {})
        if isinstance(data.get("crash_alerts"), str):
            self.settings["crash_alerts"] = data["crash_alerts"]
        self.settings["ceilings"] = {
            str(k): int(v) for k, v in (data.get("ceilings") or {}).items()
            if isinstance(v, (int, float))}

    def save_settings(self) -> None:
        _write_text(os.path.join(self.root, SETTINGS_FILE),
                    json.dumps(self.settings, indent=2, sort_keys=True))

    def server_limit(self, key: str) -> int:
        lim = self.settings["limits"]
        per = (lim.get("servers") or {}).get(key)
        mb = per if per is not None else lim.get("server_default",
                                                  DEFAULT_SERVER_LIMIT_MB)
        return int(float(mb) * MB)

    def global_limit(self) -> int:
        return int(float(self.settings["limits"].get(
            "global", DEFAULT_GLOBAL_LIMIT_MB)) * MB)

    # ---- usage ------------------------------------------------------------
    def rescan(self) -> None:
        """Measure every top-level folder of the root from disk."""
        self._usage = {}
        for name in os.listdir(self.root):
            path = os.path.join(self.root, name)
            if os.path.isdir(path):
                self._usage[name] = _dir_size(path)

    def server_usage(self, key: str) -> int:
        if key not in self._usage:
            self._measure(key)
        return self._usage[key]

    def _measure(self, key: str) -> None:
        """Set the server's usage from its folder on disk."""
        path = os.path.join(self.root, key)
        self._usage[key] = _dir_size(path) if os.path.isdir(path) else 0

    # ---- server label file ---------------------------------------------
    def label_server(self, key: str, name: str, force: bool = False) -> bool:
        """Write server `key`'s label file (SERVER_LABEL_PREFIX) naming
        `name`, replacing an older one, in its folder and in its trash
        folder (`data/.trash/<key>/`, W13), whichever exist. Without
        `force`, only when `name` differs from the name last written (or
        tried) in this process, so a write that fails warns once per name
        (W12). Returns whether it wrote. The local workspace has none."""
        if key == LOCAL_WORKSPACE:
            return False
        name = str(name)
        if not force and self._labels.get(key) == name:
            return False
        tdir = os.path.join(self._trash_root(), key)
        has_trash = os.path.isdir(tdir)
        if not self.has_server(key) and not has_trash:
            return False        # nothing to label yet: try again later
        self._labels[key] = name
        wrote = False
        if self.has_server(key):
            wrote = self._write_label(self.server_dir(key), key, name, key)
        if has_trash:
            wrote = self._write_label(tdir, key, name, TRASH_DIR) or wrote
        return wrote

    def _write_label(self, folder: str, key: str, name: str,
                     usage_key: str) -> bool:
        """Write the label file naming `name` into `folder`, removing an
        older label there; its bytes count toward `usage_key`."""
        fname = server_label_file(name, key)
        trash = usage_key == TRASH_DIR
        text = (f"Discord server: {name}\n"
                f"Server id: {key}\n"
                f"Written by the bot on "
                f"{time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}.\n\n"
                + ("This folder holds that server's wiped data (`!server "
                   "wipe`), kept for 24 hours. "
                   if trash else "This folder holds that server's data. ")
                + "The bot writes this file at startup and when the "
                  "server's name changes; editing or deleting it changes "
                  "nothing else.\n")
        path = os.path.join(folder, fname)
        delta = -_file_size(path)
        try:
            _write_text(path, text)
            delta += _file_size(path)
            for other in os.listdir(folder):
                opath = os.path.join(folder, other)
                if (other != fname and _is_label_file(other)
                        and os.path.isfile(opath)):
                    delta -= _file_size(opath)
                    os.remove(opath)
        except OSError as ex:
            print(f"⚠️ [{key}] couldn't write the server name file"
                  f"{' in the trash' if trash else ''}: {ex}")
            return False
        finally:
            if trash:
                if TRASH_DIR in self._usage:
                    self._usage[TRASH_DIR] += delta
            else:
                self._add_usage(key, delta)
        return True

    def label_on_disk(self, key: str) -> Optional[str]:
        """The server name server `key`'s label file holds, if it has one."""
        if not self.has_server(key):
            return None
        sdir = os.path.join(self.root, key)
        for fname in sorted(os.listdir(sdir)):
            if not _is_label_file(fname):
                continue
            try:
                with open(os.path.join(sdir, fname), encoding="utf-8") as f:
                    first = f.readline()
            except (OSError, UnicodeDecodeError):
                continue
            head = "Discord server: "
            if first.startswith(head):
                return first[len(head):].rstrip("\n") or None
        return None

    def server_breakdown(self, key: str) -> List[Tuple[str, int]]:
        """Server `key`'s disk use by part, largest first: each match (its
        file) and its undo history, templates, their version trash, saves,
        sprites, corrupt files and the workspace / systems files."""
        sdir = os.path.join(self.root, key)
        out: Dict[str, int] = {}
        mdir = os.path.join(sdir, "matches")
        if os.path.isdir(mdir):
            for name in sorted(os.listdir(mdir)):
                path = os.path.join(mdir, name)
                if name.endswith(".json") and os.path.isfile(path):
                    label = f"match {name[:-5]}"
                    out[label] = out.get(label, 0) + _file_size(path)
                elif os.path.isdir(path):
                    jsize = _dir_size(os.path.join(path, "journal"))
                    label = f"match {name} undo history"
                    out[label] = out.get(label, 0) + _dir_size(path) - jsize
                    out[f"match {name} journal"] = jsize
        for lib, label in (("templates", "template"), ("prefabs", "prefab")):
            ldir = os.path.join(sdir, lib)
            if os.path.isdir(ldir):
                trash = _dir_size(os.path.join(ldir, TRASH_DIR))
                out[f"{label}s"] = _dir_size(ldir) - trash
                out[f"old {label} versions"] = trash
        for sub, label in (("saves", "saves"), ("sprites", "sprites"),
                           ("corrupt", "corrupt files"),
                           (BACKUP_DIR, "server file backups")):
            out[label] = _dir_size(os.path.join(sdir, sub))
        out["kept matches (trash)"] = self.kept_usage(key)
        out["workspace and systems"] = sum(
            _file_size(os.path.join(sdir, f))
            for f in ("workspace.json", "systems.json"))
        out["player data"] = _file_size(os.path.join(sdir, PLAYERS_FILE))
        out["system undo history"] = _file_size(
            os.path.join(sdir, SERVER_LOGS["syshist"][0]))
        out["audit log"] = _file_size(os.path.join(sdir,
                                                   SERVER_LOGS["audit"][0]))
        out["earlier definitions of systems"] = _file_size(
            os.path.join(sdir, SERVER_LOGS["defs"][0]))
        return sorted(((k, v) for k, v in out.items() if v > 0),
                      key=lambda kv: (-kv[1], kv[0]))

    def global_usage(self) -> int:
        if not self._usage:
            self.rescan()
        return (sum(self._usage.values())
                + _file_size(os.path.join(self.root, SETTINGS_FILE))
                + _file_size(os.path.join(self.root, ERRORS_FILE)))

    def _add_usage(self, key: str, delta: int) -> None:
        self._usage[key] = max(0, self.server_usage(key) + delta)

    def check_room(self, key: str, path: str, new_size: int) -> None:
        """Raise unless writing `new_size` bytes at `path` (a file in server
        `key`'s folder, e.g. a `!store save`) fits the storage limits."""
        delta = new_size - _file_size(path)
        if delta <= 0:
            return
        msg = self._over_limit(key, delta)
        if msg:
            raise VTTError(msg.removeprefix("❌ "))

    def note_written(self, key: str, path: str, old_size: int) -> None:
        """Account for a file written in server `key`'s folder outside a
        commit (a `!store save`)."""
        self._add_usage(key, _file_size(path) - old_size)

    def _over_limit(self, key: str, delta: int) -> Optional[str]:
        """The refusal message when growing server `key` by `delta` bytes
        breaks a limit, else None."""
        if delta <= 0:
            return None
        # The server's kept matches (deleted, replaced by a rerun) live in
        # the trash but count as the server's own (X30).
        used = self.server_usage(key) + self.kept_usage(key)
        lim = self.server_limit(key)
        if used + delta > lim:
            return (f"❌ This server's storage limit is reached: "
                    f"{fmt_bytes(used)} used of {fmt_bytes(lim)}, and this "
                    f"would add {fmt_bytes(delta)}. Delete matches or saves "
                    f"to make room (the bot owner can raise the limit).")
        gused = self.global_usage()
        glim = self.global_limit()
        if gused + delta > glim:
            return (f"❌ The bot's total storage limit is reached "
                    f"({fmt_bytes(gused)} used of {fmt_bytes(glim)}). Tell "
                    f"the bot owner.")
        return None

    # ---- loading ----------------------------------------------------------
    def open(self, workspaces: Workspaces) -> None:
        """Start serving `workspaces` from the data folder: the crash log,
        the hourly trash purge, the usage counters. No server is read:
        each loads on first use (load_on_demand, from Workspaces.load)."""
        self.attach_crash_log(workspaces)
        if self.persist:
            self._sweep_root()
            self.purge_trash()
        self.rescan()

    def _sweep_root(self) -> None:
        """Delete the half-written files an earlier run left beside the
        servers' folders (errors.json, bot_settings.json) and in the trash;
        a server's own are swept when it loads."""
        beside = [os.path.join(self.root, f) for f in os.listdir(self.root)
                  if _TEMP_FILE_RE.fullmatch(f)] \
            if os.path.isdir(self.root) else []
        for path in beside + _temp_files(self._trash_root()):
            _remove_path(path)

    def has_server(self, key: str) -> bool:
        """Whether server `key` has a folder to load."""
        return valid_id(key) and os.path.isdir(os.path.join(self.root, key))

    def load_on_demand(self, mgr: MatchManager) -> List[str]:
        """Load server `mgr`'s folder into the fresh manager, if it has one.
        Returns the console notes (also printed): files that failed to load
        are moved to the server's corrupt/ folder and everything else still
        loads. With match persistence off only its templates and prefabs
        load (they ignore the switch)."""
        key = mgr.guild_key
        if not self.has_server(key):
            return []
        if self.persist:
            notes = self.load_server(mgr)
        else:
            from logic import NAME_LENGTH_LIMIT
            token = NAME_LENGTH_LIMIT.set(None)
            try:
                notes = self.load_templates(mgr) + self.load_prefabs(mgr)
            finally:
                NAME_LENGTH_LIMIT.reset(token)
        self._usage[key] = _dir_size(os.path.join(self.root, key))
        for n in notes:
            print(n)
        return notes

    def forget_loaded(self, key: str) -> None:
        """Server `key` was unloaded: drop what this mirror remembers of its
        written files (the next load reads them again)."""
        self._written.pop(key, None)
        self._jwritten.pop(key, None)
        self._jfiles.pop(key, None)
        self._unsure.pop(key, None)
        self.last_changed.pop(key, None)

    def _quarantine(self, key: str, path: str, why: str) -> str:
        dest_dir = os.path.join(self.server_dir(key), "corrupt")
        os.makedirs(dest_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dest = os.path.join(dest_dir, f"{os.path.basename(path)}.{stamp}")
        n = 2
        while os.path.exists(dest):
            dest = os.path.join(dest_dir,
                                f"{os.path.basename(path)}.{stamp}-{n}")
            n += 1
        try:
            shutil.move(path, dest)
        except OSError:
            pass
        rel = os.path.relpath(dest, self.root)
        return f"⚠️ [{key}] {os.path.relpath(path, self.root)} failed to load ({why}); moved to {rel}."

    def _read_json(self, path: str) -> Any:
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def load_server(self, mgr: MatchManager) -> List[str]:
        """Load one server's folder into `mgr` (replacing what it holds).
        Names read up to the owner's name_length_limit ceiling, whatever
        the command that set off the load allows (a name saved under a
        raised limit stays loadable)."""
        from logic import NAME_LENGTH_LIMIT
        token = NAME_LENGTH_LIMIT.set(None)
        try:
            return self._load_server(mgr)
        finally:
            NAME_LENGTH_LIMIT.reset(token)

    def _load_server(self, mgr: MatchManager) -> List[str]:
        key = mgr.guild_key
        notes: List[str] = []
        sdir = self.server_dir(key)
        w = self._written.setdefault(key, self._blank_written())
        self._retry_removals(key)
        self._sweep_temp(key)
        # Systems.
        systems = {"default": GameSystem("default", settings={})}
        sys_path = os.path.join(sdir, "systems.json")
        sys_failed: Optional[str] = None
        mgr.recovery = None
        if os.path.exists(sys_path):
            try:
                raw = self._read_json(sys_path)
                loaded = {n: GameSystem.from_dict(d) for n, d in raw.items()}
                if not loaded:
                    raise ValueError("no systems")
                systems = loaded
            except Exception as ex:  # noqa: BLE001 - any bad file is quarantined
                sys_failed = type(ex).__name__
                notes.append(self._quarantine(key, sys_path, sys_failed))
        mgr.systems = systems
        for note in mgr.check_system_links():
            notes.append(f"{key}: {note}")
        # Workspace.
        mgr.active_by_channel = {}
        mgr.default_system_name = "default" if "default" in systems \
            else sorted(systems)[0]
        mgr.default_system_per_channel = {}
        mgr.role_perms = {}
        pointers: Dict[str, Any] = {}
        ws_path = os.path.join(sdir, "workspace.json")
        if os.path.exists(ws_path):
            try:
                raw = self._read_json(ws_path)
                pointers = {
                    "default": raw.get("default_system_name"),
                    "channels": dict(raw.get("default_system_per_channel")
                                     or {})}
                mgr.active_by_channel = {str(k): str(v) for k, v in
                                         (raw.get("active_by_channel") or {}).items()}
                d = raw.get("default_system_name")
                if d in systems:
                    mgr.default_system_name = d
                mgr.default_system_per_channel = {
                    str(k): str(v) for k, v in
                    (raw.get("default_system_per_channel") or {}).items()
                    if v in systems}
                mgr.role_perms = check_role_perms(raw.get("role_perms"))
            except Exception as ex:  # noqa: BLE001
                notes.append(self._quarantine(key, ws_path, type(ex).__name__))
        # Matches.
        mgr.matches = {}
        backups: Dict[str, Tuple[float, Dict[str, Any]]] = {}
        mdir = os.path.join(sdir, "matches")
        if os.path.isdir(mdir):
            for fname in sorted(os.listdir(mdir)):
                if not fname.endswith(".json"):
                    continue
                mid = fname[:-5]
                fpath = os.path.join(mdir, fname)
                try:
                    m, backup = self._load_match(
                        mgr, mid, fpath,
                        stand_in=sys_failed is not None
                        or not os.path.exists(sys_path))
                    if isinstance(backup, dict):
                        backups[mid] = (os.path.getmtime(fpath), backup)
                except Exception as ex:  # noqa: BLE001
                    notes.append(self._quarantine(key, fpath, type(ex).__name__))
                    continue
                hnote = self._load_history(mgr, m)
                if hnote:
                    notes.append(hnote)
                dnote = self._load_definitions(mgr, m)
                if dnote:
                    notes.append(dnote)
                jnote = self._load_journal(mgr, m)
                if jnote:
                    notes.append(jnote)
                mgr.matches[mid] = m
        mgr.active_by_channel = {ch: mid for ch, mid in mgr.active_by_channel.items()
                                 if mid in mgr.matches}
        mgr.player_data = {}
        path = os.path.join(sdir, PLAYERS_FILE)
        if os.path.exists(path):
            try:
                mgr.player_data = player_data.checked_file(
                    self._read_json(path))
            except Exception as ex:  # noqa: BLE001
                notes.append(self._quarantine(key, path, type(ex).__name__))
        # The `!system undo` steps and the `!server audit` log.
        for _k, (fname, attr) in SERVER_LOGS.items():
            _set_log(mgr, attr, [])
            path = os.path.join(sdir, fname)
            if os.path.exists(path):
                try:
                    raw = self._read_json(path)
                    if not isinstance(raw, list) or not all(
                            isinstance(e, dict) for e in raw):
                        raise ValueError("not a list of entries")
                    _set_log(mgr, attr, raw)
                except Exception as ex:  # noqa: BLE001
                    notes.append(self._quarantine(key, path,
                                                  type(ex).__name__))
        # The journals as read from disk: the entries the load adds after
        # this (a template updated at load, a changed match's state) are
        # not on disk yet, so the next write_journals writes them (J16).
        on_disk = {mid: {seg["no"]: len(seg["entries"])
                         for seg in m.journal.segments}
                   for mid, m in mgr.matches.items()
                   if m.journal is not None}
        notes.extend(self.load_templates(mgr))
        notes.extend(self.load_prefabs(mgr))
        self._journal_load_changes(mgr)
        lost = any(m.system_name not in mgr.systems
                   for m in mgr.matches.values())
        notes.extend(self._settle_lost_systems(mgr, backups, sys_failed,
                                               pointers))
        self._remember(mgr, w)
        self._jwritten[mgr.guild_key] = {
            mid: dict(on_disk.get(mid, {})) for mid in mgr.matches
            if mgr.matches[mid].journal is not None}
        if sys_failed or lost:
            # systems.json on disk isn't what the server holds: the next
            # commit (once any lock is lifted) writes it and the workspace.
            w["systems"] = None
            w["workspace"] = None
        return notes

    @staticmethod
    def _journal_load_changes(mgr: MatchManager) -> None:
        """A match the load changed (data an older build wrote, brought up
        to date; a file edited by hand) no longer has the state its journal
        last recorded: a `state` entry records the loaded one, so a replay
        goes on from what the server holds. So does a match whose systems
        are others than its journal's (a wipe undone after its system was
        edited, a systems.json put back by hand): a `systems` entry."""
        from journal import (chain_systems, effective_seed, known_systems,
                             state_hash)
        for m in mgr.matches.values():
            if m.journal is None or not m.journal.segments:
                continue
            post = m.to_dict(include_history=False)
            h = state_hash(post, m)
            now = chain_systems(mgr, m)
            moved = bool(now) and now != known_systems(m.journal)
            if moved:
                m.journal.add({"kind": "systems", "at": _now_iso(),
                               "by": "", "cmd": ["(loaded from disk)"],
                               "system_name": m.system_name, "systems": now})
            if h == m.journal.last_state_hash() and not moved:
                continue
            m.journal.add_state({"kind": "state", "at": _now_iso(),
                                 "by": "", "cmd": ["(loaded from disk)"],
                                 "outside": True,
                                 "rng": [effective_seed(m), m.rng_position(),
                                         m.rng_position()], "hash": h}, post)

    def _settle_lost_systems(self, mgr: MatchManager,
                             backups: Dict[str, Tuple[float, Dict[str, Any]]],
                             sys_failed: Optional[str],
                             pointers: Dict[str, Any]) -> List[str]:
        """Matches naming a system the server didn't load (systems.json
        unreadable or gone): rebuild their systems from the copies their
        files carry (system_load_failure = match_backup), or, when any of
        them has none, lock the server until an administrator recovers it
        (`!server recover`; MatchManager.recovery)."""
        key = mgr.guild_key
        sys_path = os.path.join(self.server_dir(key), "systems.json")
        # Without a systems.json that loaded, the server's `default` is the
        # registry's fresh one, a stand-in for whatever the server had
        # (most servers customize it): its matches lost their system too.
        placeholders = set() if (sys_failed is None
                                 and os.path.exists(sys_path)) \
            else set(mgr.systems)
        lost = {mid: m.system_name for mid, m in mgr.matches.items()
                if m.system_name not in mgr.systems
                or m.system_name in placeholders}
        if not lost:
            return []
        why = (f"systems.json failed to load ({sys_failed})" if sys_failed
               else "systems.json is missing (a failed load moves it to "
                    "corrupt/)" if not os.path.exists(sys_path)
               else "systems.json doesn't hold every system the matches use")
        covered = {mid: backups[mid][1] for mid in lost
                   if mid in backups and lost[mid] in backups[mid][1]}
        uncovered = {mid: name for mid, name in lost.items()
                     if mid not in covered}
        if uncovered:
            mgr.recovery = {"reason": why, "uncovered": uncovered,
                            "covered": {mid: lost[mid] for mid in covered},
                            "backups": {mid: backups[mid] for mid in covered},
                            "pointers": pointers,
                            "placeholders": sorted(placeholders)}
            return [f"🔒 [{key}] {why}: match(es) "
                    + ", ".join(f"{mid} ({n})" for mid, n in
                                sorted(uncovered.items()))
                    + " lost their system and carry no backup of it. The "
                    "server is locked (nothing runs or is saved) until an "
                    "administrator runs `!server recover`."]
        return self.rebuild_from_match_backups(
            mgr, {mid: backups[mid] for mid in covered}, pointers, why,
            placeholders)

    @staticmethod
    def rebuild_from_match_backups(
            mgr: MatchManager,
            backups: Dict[str, Tuple[float, Dict[str, Any]]],
            pointers: Dict[str, Any], why: str,
            placeholders: Any = ()) -> List[str]:
        """Add the systems the matches' backups hold that the server lacks
        or holds only as `placeholders` (the registry's fresh `default` a
        failed load builds; the newest file's copy wins a name two backups
        hold), point the
        default pointers back where they were, and re-apply rules to those
        matches. Returns notes."""
        key = mgr.guild_key
        found: Dict[str, Tuple[float, Dict[str, Any]]] = {}
        for _mid, (mtime, chain) in backups.items():
            for name, d in chain.items():
                if name not in found or mtime > found[name][0]:
                    found[name] = (mtime, d)
        added = []
        for name in sorted(found):
            if name not in mgr.systems or name in placeholders:
                mgr.systems[name] = GameSystem.from_dict(found[name][1])
                added.append(name)
        notes = [f"♻️ [{key}] {why}: rebuilt system(s) "
                 + ", ".join(added) + " from the copies the match files "
                 "carry. Systems no match used are gone; a dated copy of "
                 "systems.json may still hold them (`!server backups`)."]
        notes += [f"{key}: {n}" for n in mgr.check_system_links()]
        d = pointers.get("default")
        if d in mgr.systems:
            mgr.default_system_name = d
        mgr.default_system_per_channel = {
            str(ch): str(n) for ch, n in (pointers.get("channels")
                                          or {}).items() if n in mgr.systems}
        for mid in sorted(backups):
            m = mgr.matches.get(mid)
            if m is not None and m.system_name in mgr.systems:
                notes += [f"[storage] {key}/{mid}: {n}"
                          for n in mgr.apply_system_rules(m)]
        return notes

    def _load_match(self, mgr: MatchManager, mid: str, path: str,
                    stand_in: bool = False) -> Tuple[Match, Any]:
        if not valid_id(mid):
            raise ValueError("bad match id")
        raw = self._read_json(path)
        backup = raw.pop(SYSTEM_BACKUP_KEY, None) if isinstance(raw, dict) \
            else None
        m = Match.from_dict(raw)
        if m.id != mid:
            raise ValueError("id doesn't match the file name")
        for eid in sorted(e for e in m.entities if unreachable_id(e)):
            print(f"[storage] {mgr.guild_key}/{m.id}: unit `{eid}` has an id "
                  f"a formula reads as a binding or keyword; reach it with "
                  f"entity['{eid}'] (new units can't take the id).")
        # A match whose system wasn't loaded keeps its name and units as
        # they are: _settle_lost_systems rebuilds the system or locks the
        # server (renaming its vars to another system's names would be
        # saved over the good file). `stand_in`: systems.json didn't load,
        # so even `default` is the registry's stand-in.
        if m.system_name in mgr.systems and not stand_in:
            for note in mgr.apply_system_rules(m):
                print(f"[storage] {mgr.guild_key}/{m.id}: {note}")
        return m, backup

    def _defs_file(self, key: str, mid: str) -> str:
        return os.path.join(self._history_dir(key, mid), "definitions.json")

    def _load_definitions(self, mgr: MatchManager, m: Match
                          ) -> Optional[str]:
        """The earlier versions of `m`'s definitions (#734), beside its
        undo history."""
        path = self._defs_file(mgr.guild_key, m.id)
        if not os.path.exists(path):
            return None
        try:
            raw = self._read_json(path)
            if not isinstance(raw, list) or not all(
                    isinstance(e, dict) and {"kind", "name", "data"} <= set(e)
                    for e in raw):
                raise ValueError("not a list of versions")
            m.history.definitions = DefinitionLog(raw)
        except Exception as ex:  # noqa: BLE001
            return self._quarantine(mgr.guild_key, path, type(ex).__name__)
        return None

    def _load_history(self, mgr: MatchManager, m: Match) -> Optional[str]:
        key = mgr.guild_key
        hdir = self._history_dir(key, m.id)
        ipath = os.path.join(hdir, "index.json")
        if not os.path.exists(ipath):
            return None
        try:
            raw = self._read_json(ipath)
            m.history = MatchHistory.from_index(
                raw, lambda seq, k=key, mid=m.id: self._snap_file(k, mid, seq))
            if m.history.index_stale:
                self._unsure.setdefault(key, set()).add(ipath)
            gone = [s.sequence for s in m.history.stored_snapshots()
                    if not os.path.exists(s.path)]
            if gone:
                had = {s.sequence for s in m.history.stored_snapshots()}
                m.history.discard(gone)
                self._lost_note(key, m.id, sorted(
                    had - {s.sequence
                           for s in m.history.stored_snapshots()}))
        except Exception as ex:  # noqa: BLE001
            m.history = MatchHistory()
            dest_dir = os.path.join(self.server_dir(key), "corrupt")
            os.makedirs(dest_dir, exist_ok=True)
            dest = os.path.join(dest_dir, f"{m.id}-history.{time.strftime('%Y%m%d-%H%M%S')}")
            try:
                shutil.move(hdir, dest)
            except OSError:
                pass
            return (f"⚠️ [{key}] the undo history of `{m.id}` failed to load "
                    f"({type(ex).__name__}); moved to "
                    f"{os.path.relpath(dest, self.root)}.")
        return None

    # ---- what's on disk ---------------------------------------------------
    @staticmethod
    def _blank_written() -> Dict[str, Any]:
        return {"workspace": None, "systems": None, "players": None,
                "matches": {},
                "index": {}, "seqs": {}, "hist": {},
                "defs_of": {}, "syshist": None, "audit": None, "defs": None}

    @staticmethod
    def _workspace_dict(mgr: MatchManager) -> Dict[str, Any]:
        return {"active_by_channel": dict(mgr.active_by_channel),
                "default_system_name": mgr.default_system_name,
                "default_system_per_channel": dict(mgr.default_system_per_channel),
                "role_perms": {c: list(ids) for c, ids in
                               sorted(mgr.role_perms.items())}}

    @staticmethod
    def _systems_dict(mgr: MatchManager) -> Dict[str, Any]:
        return {n: s.to_dict() for n, s in mgr.systems.items()}

    def _persists_history(self, m: Match) -> bool:
        return bool(m.rules.get("persist_undo_history", True))

    def _remember(self, mgr: MatchManager, w: Dict[str, Any]) -> None:
        """Record the in-memory state as what's on disk (after a load). A
        file that isn't there (a stop before the first save was through)
        is recorded as unwritten, so the next commit writes it."""
        sdir = self.server_dir(mgr.guild_key)

        def there(fname: str, value: Any) -> Optional[str]:
            return _log_text(value) if os.path.exists(
                os.path.join(sdir, fname)) else None
        w["workspace"] = there("workspace.json", self._workspace_dict(mgr))
        w["systems"] = there("systems.json", self._systems_dict(mgr))
        w["players"] = there(PLAYERS_FILE, mgr.player_data)
        for k, (fname, attr) in SERVER_LOGS.items():
            w[k] = there(fname, getattr(mgr, attr))
        w["matches"] = {mid: self._match_text(mgr, m)
                        for mid, m in mgr.matches.items()}
        w["index"] = {}
        w["seqs"] = {}
        w["hist"] = {}
        w["defs_of"] = {
            mid: m.history.definitions.text()
            for mid, m in mgr.matches.items() if os.path.exists(
                self._defs_file(mgr.guild_key, mid))}
        self._trim_before[mgr.guild_key] = {
            mid: bool(m.rules.get("storage_trim_autosaves", True))
            for mid, m in mgr.matches.items()}
        self._jwritten[mgr.guild_key] = {
            mid: {seg["no"]: len(seg["entries"]) for seg in m.journal.segments}
            for mid, m in mgr.matches.items() if m.journal is not None}
        self._jfiles[mgr.guild_key] = {
            mid: m.journal for mid, m in mgr.matches.items()
            if m.journal is not None}
        for mid, m in mgr.matches.items():
            h = m.history
            w["hist"][mid] = (h._seq, h._turn_index, list(h.player_log))
            if os.path.exists(os.path.join(self._history_dir(mgr.guild_key, mid),
                                           "index.json")):
                w["index"][mid] = _dump(h.index())
                w["seqs"][mid] = {s.sequence: s.base
                                  for s in h.stored_snapshots()}

    # ---- committing -------------------------------------------------------
    def _plan(self, mgr: MatchManager, w: Dict[str, Any]
              ) -> Tuple[Dict[str, Optional[str]], Dict[str, Any]]:
        """The writes (path -> text) and deletes (path -> None) that bring the
        disk in line with `mgr`, plus what `_written` becomes after them."""
        key = mgr.guild_key
        sdir = self.server_dir(key)
        plan: Dict[str, Optional[str]] = {}
        after = {"workspace": w["workspace"], "systems": w["systems"],
                 "matches": dict(w["matches"]), "index": dict(w["index"]),
                 "seqs": {k: dict(v) for k, v in w["seqs"].items()},
                 "hist": dict(w["hist"]),
                 "defs_of": dict(w.get("defs_of") or {})}
        unsure = self._unsure.get(key) or set()
        for k, (fname, attr) in SERVER_LOGS.items():
            after[k] = w.get(k)
            text = _log_text(getattr(mgr, attr))
            path = os.path.join(sdir, fname)
            if text != w.get(k) or path in unsure:
                plan[path] = text
                after[k] = text
        # No player data yet: no file, unless a save that failed wrote one (it
        # came back at the next start after a command took the data back).
        after["players"] = w.get("players")
        players = ([("players", mgr.player_data)] if mgr.player_data
                   or w.get("players") is not None
                   or os.path.join(sdir, PLAYERS_FILE) in unsure else [])
        for k, d in [("workspace", self._workspace_dict(mgr)),
                     ("systems", self._systems_dict(mgr))] + players:
            text = _dump(d)
            path = os.path.join(sdir, f"{k}.json")
            if text != w[k] or path in unsure:
                plan[path] = text
                after[k] = text
        # A dated copy of each critical file the commit changes.
        if owner_limit("server_backup_days") > 0:
            for fname in BACKED_UP_FILES:
                text = plan.get(os.path.join(sdir, fname))
                if text is not None:
                    plan[self._new_backup_path(key, fname)] = text
        for mid, m in mgr.matches.items():
            text = self._match_text(mgr, m)
            path = self._match_file(key, mid)
            if text != w["matches"].get(mid) or path in unsure:
                plan[path] = text
                after["matches"][mid] = text
            h = m.history
            after["hist"][mid] = (h._seq, h._turn_index,
                                  list(h.player_log))
            old_seqs = w["seqs"].get(mid, {})
            if self._persists_history(m):
                # A snapshot whose state is lost (a missing or unreadable
                # file) leaves the history: planning its file would fail
                # every commit of the server. A snapshot whose base changed
                # (a merge on prune, match_history._relink) is written anew.
                lost = []
                for s in h.stored_snapshots():
                    # One without a path was never written: a match made
                    # again under the id counts its snapshots from 1 too.
                    if s.sequence not in old_seqs or s.path is None \
                            or old_seqs[s.sequence] != s.base:
                        try:
                            plan[self._snap_file(key, mid, s.sequence)] = \
                                self._snap_text(s, m)
                        except HistoryError:
                            lost.append(s.sequence)
                if lost:
                    had = {s.sequence for s in h.stored_snapshots()}
                    h.discard(lost)
                    kept = {s.sequence for s in h.stored_snapshots()}
                    self._lost_note(key, mid, sorted(had - kept))
                    for path in [self._snap_file(key, mid, q) for q in
                                 range(1, h._seq + 1) if q not in kept]:
                        plan.pop(path, None)
                snaps = h.stored_snapshots()
                seqs = {s.sequence: s.base for s in snaps}
                for seq in set(old_seqs) - set(seqs):
                    plan[self._snap_file(key, mid, seq)] = None
                itext = _dump(h.index())
                path = os.path.join(self._history_dir(key, mid),
                                    "index.json")
                if itext != w["index"].get(mid) or path in unsure:
                    plan[path] = itext
                    after["index"][mid] = itext
                after["seqs"][mid] = seqs
                # Earlier versions of its definitions (#734).
                path = self._defs_file(key, mid)
                dtext = (h.definitions.text() if h.definitions else None)
                if dtext != after["defs_of"].get(mid) or path in unsure:
                    plan[path] = dtext
                    if dtext is None:
                        after["defs_of"].pop(mid, None)
                    else:
                        after["defs_of"][mid] = dtext
            elif mid in w["index"] or os.path.join(
                    self._history_dir(key, mid), "index.json") in unsure:
                # persist_undo_history was switched off: drop the files, after
                # reading back the states they hold (a persisted snapshot
                # keeps only its path in memory).
                lost = []
                for s in h.stored_snapshots():
                    if s.path is not None:
                        try:
                            s.state
                        except HistoryError:
                            lost.append(s.sequence)
                        s.path = None
                if lost:
                    h.discard(lost)
                    self._lost_note(key, mid, lost)
                plan[self._history_dir(key, mid)] = None
                after["index"].pop(mid, None)
                after["seqs"].pop(mid, None)
                after["defs_of"].pop(mid, None)
        for mid in list(w["matches"]):
            if mid not in mgr.matches:
                plan[self._match_file(key, mid)] = None
                plan[os.path.join(sdir, "matches", mid)] = None
                for d in ("matches", "index", "seqs", "hist", "defs_of"):
                    after[d].pop(mid, None)
        # A match only a failed commit wrote, gone since (rolled back).
        for path in unsure:
            mid = os.path.basename(path)[:-5]
            if path == self._match_file(key, mid) and mid not in mgr.matches:
                plan[path] = None
                plan[os.path.join(sdir, "matches", mid)] = None
        return plan, after

    # ---- critical-file copies (backups/) ----------------------------------
    def backup_dir(self, key: str) -> str:
        return os.path.join(self.server_dir(key), BACKUP_DIR)

    def _new_backup_path(self, key: str, fname: str) -> str:
        stem = fname[:-5]
        stamp = int(time.time() * 1000)
        while True:
            path = os.path.join(self.backup_dir(key), f"{stem}.{stamp}.json")
            if not os.path.exists(path):
                return path
            stamp += 1

    def backups(self, key: str, fname: Optional[str] = None
                ) -> List[Tuple[float, str, str]]:
        """Server `key`'s copies of its critical files, newest first:
        (unix time, file name, path); only `fname`'s when given."""
        bdir = self.backup_dir(key)
        out: List[Tuple[float, str, str]] = []
        if not os.path.isdir(bdir):
            return out
        for entry in os.listdir(bdir):
            parts = entry.split(".")
            if len(parts) != 3 or parts[2] != "json" \
                    or not parts[1].isdigit():
                continue
            name = parts[0] + ".json"
            if name not in BACKED_UP_FILES or (fname and name != fname):
                continue
            out.append((int(parts[1]) / 1000.0, name,
                        os.path.join(bdir, entry)))
        out.sort(key=lambda t: (-t[0], t[1]))
        return out

    def prune_backups(self, key: str) -> None:
        """Drop server `key`'s copies past server_backup_days or past
        server_backup_count per file (server_backup_log_count for the
        two logs)."""
        days = owner_limit("server_backup_days")
        count = owner_limit("server_backup_count")
        log_count = owner_limit("server_backup_log_count")
        now = time.time()
        kept: Dict[str, int] = {}
        for stamp, name, path in self.backups(key):
            kept[name] = kept.get(name, 0) + 1
            cap = min(count, log_count) if name in BACKED_UP_LOGS else count
            if kept[name] > cap or now - stamp > days * 86400:
                self._drop_file(key, path)

    def _cut_backups(self, key: str, keep: Set[str]) -> int:
        """Delete server `key`'s oldest copy (one), keeping the newest of
        each file in `keep` (files no new copy replaces this commit).
        Returns the bytes freed (0: nothing left to cut)."""
        newest: Dict[str, str] = {}
        allb = self.backups(key)
        for _stamp, name, path in allb:
            newest.setdefault(name, path)
        for _stamp, name, path in reversed(allb):
            if name in keep and newest.get(name) == path:
                continue
            freed = self._drop_file(key, path)
            if freed:
                return freed
        return 0

    @staticmethod
    def _lost_note(key: str, mid: str, seqs: List[int]) -> None:
        print(f"⚠️ [{key}] undo snapshot(s) {', '.join(map(str, sorted(seqs)))} "
              f"of `{mid}` couldn't be read from disk; dropped from its "
              f"undo history.")

    @staticmethod
    def _match_text(mgr: MatchManager, m: Match) -> str:
        """A match's file text: its state without `rules`, plus, when its
        system's system_load_failure rule is `match_backup`, a copy of its
        system chain (SYSTEM_BACKUP_KEY) a load rebuilds lost systems from."""
        d = _disk_state(m.to_dict(include_history=False))
        sysobj = mgr.systems.get(m.system_name)
        if sysobj is not None and str(mgr.system_value(
                sysobj, "system_load_failure")) == "match_backup":
            d[SYSTEM_BACKUP_KEY] = {x.name: x.to_dict()
                                    for x in mgr.system_chain(sysobj)}
        # The same text as _dump(d), from the cached text of each unit,
        # tile and zone (logic.state_text).
        return state_text(d, m)

    @staticmethod
    def _snap_text(s, m: Optional[Match] = None) -> str:
        """A snapshot's file: its index entry plus its full state (a
        keyframe; from the cached piece texts of `m` where they are the
        state's, logic.state_text) or its diff against the snapshot before
        (match_history.state_diff), both without the match's `rules`."""
        head = _dump(s.meta())
        if s.base is None:
            return (head[:-1] + ',"state":'
                    + state_text(_disk_state(s.state), m) + "}")
        diff = s.diff
        top = diff.get("s")
        if top and "rules" in top:
            diff = dict(diff, s={k: v for k, v in top.items()
                                 if k != "rules"})
        if "rules" in (diff.get("d") or ()):
            diff = dict(diff, d=[k for k in diff["d"] if k != "rules"])
        return head[:-1] + ',"diff":' + _dump(diff) + "}"

    @staticmethod
    def _plan_delta(plan: Dict[str, Optional[str]]) -> int:
        delta = 0
        for path, text in plan.items():
            old = _dir_size(path) if os.path.isdir(path) else _file_size(path)
            delta += (len(text.encode("utf-8")) if text is not None else 0) - old
        return delta

    def _trim_candidates(self, mgr: MatchManager) -> List[Tuple[str, str, int, int]]:
        """Autosaves that may be cut to fit a limit, oldest first:
        (timestamp, match id, sequence, bytes it frees)."""
        out = []
        before = self._trim_before.get(mgr.guild_key, {})
        for mid, m in mgr.matches.items():
            # Eligible when the rule is on now OR was on before this command,
            # so the command turning it off can still make room for itself.
            trim = (m.rules.get("storage_trim_autosaves", True)
                    or before.get(mid, False))
            if not (self._persists_history(m) and trim):
                continue
            for s in (m.history.round_saves + m.history.turn_saves
                      + m.history.command_saves):
                path = self._snap_file(mgr.guild_key, mid, s.sequence)
                size = _file_size(path)
                if not size:
                    try:
                        size = len(self._snap_text(s).encode("utf-8"))
                    except HistoryError:
                        continue    # lost: _plan drops it
                out.append((s.timestamp, mid, s.sequence, size))
        out.sort(key=lambda t: (t[0], t[2]))
        return out

    def commit(self, mgr: MatchManager) -> List[str]:
        """Write what changed in server `mgr` since the last commit. Returns
        lines to show the user (a trim note, or the rollback warning)."""
        if not self.persist or mgr.recovery:
            # A locked server (MatchManager.recovery) saves nothing: its
            # files on disk are what a recovery works from.
            return []
        key = mgr.guild_key
        w = self._written.setdefault(key, self._blank_written())
        self.last_changed[key] = set()
        self._retry_removals(key)
        msgs: List[str] = []
        plan, after = self._plan(mgr, w)
        self.last_changed[key] = {
            mid for mid in mgr.matches
            if plan.get(self._match_file(key, mid)) is not None}
        if not plan:
            self._maybe_purge_trash()
            return msgs
        # The command journals grow after the commit (write_journals): their
        # growth counts toward the limit too, but only write_journals adds it
        # to the usage counter (as it subtracts a dropped segment's files when
        # it deletes them), so the counter follows the disk.
        fdelta = self._plan_delta(plan)
        jfreed = 0      # bytes on disk of journal segments dropped for room

        def need() -> int:
            return fdelta + self._journal_pending(mgr) - jfreed
        refusal = self._over_limit(key, need())
        kept_segments = {mid: list(m.journal.segments)
                         for mid, m in mgr.matches.items() if m.journal}
        if refusal:
            # Old template versions go first, then the older segment of each
            # match's journal (a journal with one segment rolls over: a new
            # segment from the state now, the old one dropped), then the
            # oldest autosaves (storage_trim_autosaves), if that makes room;
            # otherwise undo the command.
            # What `!redo` could bring back goes before anything else (#66).
            rcut = sum(len(m.history.redo) for m in mgr.matches.values())
            if rcut:
                for m in mgr.matches.values():
                    m.history.drop_redo()
                plan, after = self._plan(mgr, w)
                fdelta = self._plan_delta(plan)
                msgs.append(f"🗄️ Storage limit: dropped what `!redo` could "
                            f"take back ({rcut} undo(s)) to make room.")
            # The kept match copies (deleted, rerun) go first (X30).
            kcut = self._room_by_kept(key, need)
            if kcut:
                msgs.append(f"🗄️ Storage limit: cut the {kcut} oldest kept "
                            f"match cop{'y' if kcut == 1 else 'ies'} "
                            f"(`!match trash`) to make room.")
            tcut = 0
            while self._over_limit(key, need()) is not None:
                n, _freed = self._cut_template_trash(key, 1)
                if not n:
                    break
                tcut += n
            if tcut:
                msgs.append(f"🗄️ Storage limit: cut the {tcut} oldest old "
                            f"template version(s) to make room.")
            # Then the oldest copies of the critical files, keeping the
            # newest of each file this commit doesn't copy anew.
            bdir = self.backup_dir(key)
            renewed = {os.path.basename(p).split(".")[0] + ".json"
                       for p in plan if os.path.dirname(p) == bdir}
            bcut = 0
            while self._over_limit(key, need()) is not None:
                if not self._cut_backups(key, set(BACKED_UP_FILES) - renewed):
                    break
                bcut += 1
            if bcut:
                msgs.append(f"🗄️ Storage limit: cut the {bcut} oldest "
                            f"server file backup(s) to make room.")
            jcut = 0
            for mid in sorted(mgr.matches):
                if self._over_limit(key, need()) is None:
                    break
                m = mgr.matches[mid]
                j = m.journal
                if j is None:
                    continue
                jdir = self._journal_dir(key, mid)
                if len(j.segments) == 1 and j.segments[0]["entries"]:
                    j.start_segment(start_header(mgr, m, "room"))
                while len(j.segments) > 1 \
                        and self._over_limit(key, need()) is not None:
                    seg = j.segments.pop(0)
                    jfreed += sum(
                        _file_size(os.path.join(jdir, f"{seg['no']}.{x}"))
                        for x in ("json", "jsonl"))
                    jcut += 1
            if jcut:
                msgs.append(f"🗄️ Storage limit: dropped {jcut} older command "
                            f"journal segment(s) to make room.")
            refusal = self._over_limit(key, need())
        if refusal:
            # One autosave at a time, oldest first, planned again after
            # each: a cut diff snapshot frees its diff, but cutting a full
            # one makes the snapshot after it full in its place
            # (MatchHistory._relink), so only a new plan tells what a cut
            # freed. The cuts stay only if they make room.
            cands = self._trim_candidates(mgr)
            marks = {mid: m.history.mark() for mid, m in mgr.matches.items()}
            n = 0
            freed = 0
            for _ts, mid, seq, size in cands:
                if self._over_limit(key, need() - freed) is None:
                    break
                freed += size
                if self._over_limit(key, need() - freed) is not None:
                    continue    # cut it with the next ones, planned once
                cut_now = [c for c in cands[n:cands.index(
                    (_ts, mid, seq, size)) + 1]]
                for _t2, mid2, seq2, _s2 in cut_now:
                    mgr.matches[mid2].history.drop_sequences([seq2])
                n += len(cut_now)
                plan, after = self._plan(mgr, w)
                fdelta = self._plan_delta(plan)
                freed = 0
            refusal = self._over_limit(key, need())
            if n and refusal is None:
                msgs.append(f"🗄️ Storage limit: cut the {n} oldest undo "
                            f"autosave(s) to make room.")
            elif n:
                for mid, mk in marks.items():
                    if mid in mgr.matches:
                        mgr.matches[mid].history.rewind(mk)
                plan, after = self._plan(mgr, w)
                fdelta = self._plan_delta(plan)
                refusal = self._over_limit(key, need())
            if refusal:
                # The journals go back to what is on disk too.
                for mid, segs in kept_segments.items():
                    if mid in mgr.matches and mgr.matches[mid].journal:
                        mgr.matches[mid].journal.segments = segs
                self.rollback(mgr)
                if self._unsure.get(key):
                    # A save that failed before this one wrote part of what
                    # the rollback took back.
                    plan, after = self._plan(mgr, w)
                    self._apply_plan(key, plan)
                    self._written[key] = after
                    self._measure(key)
                self.last_changed[key] = set()
                return [refusal + " The command was undone."]
        try:
            self._apply_plan(key, plan)
        except OSError:
            # Some files may be written: measure the folder anew.
            self._measure(key)
            raise
        self._written[key] = after
        if self._undeleted.get(key):
            # A path written now is wanted, whatever was there before.
            self._undeleted[key] -= {p for p, t in plan.items()
                                     if t is not None}
            self._measure(key)
        else:
            self._add_usage(key, fdelta)
        if any(os.path.dirname(p) == self.backup_dir(key) for p in plan):
            self.prune_backups(key)
        self._trim_before[key] = {
            mid: bool(m.rules.get("storage_trim_autosaves", True))
            for mid, m in mgr.matches.items()}
        # Persisted snapshots read their state back from disk when needed.
        for mid, m in mgr.matches.items():
            if self._persists_history(m):
                for s in m.history.stored_snapshots():
                    s.path = self._snap_file(key, mid, s.sequence)
                    s.release_state()
        self._maybe_purge_trash()
        return msgs

    def _apply_plan(self, key: str, plan: Dict[str, Optional[str]]) -> None:
        """Write the new files (systems.json first, holding the systems that
        leave until the matches are written; after the matches
        workspace.json, then the history indexes), then delete the old: a
        stop in between leaves extra files, never a match whose system isn't
        there yet (which would lock the server), a channel showing a match
        that isn't, or an index naming snapshot files that are gone. A file
        the disk won't delete now is kept for the next commit to try again
        (_retry_removals): a removed match's file left behind would bring
        the match back at the next start."""
        writes = [(p, t) for p, t in plan.items() if t is not None]
        sdir = self.server_dir(key)
        rank = {os.path.join(sdir, "systems.json"): 0,
                os.path.join(sdir, "workspace.json"): 2}
        writes.sort(key=lambda pt: (
            3 if os.path.basename(pt[0]) == "index.json"
            else rank.get(pt[0], 1)))
        self._unsure.setdefault(key, set()).update(p for p, _t in writes)
        # A system that goes (renamed, or an undone rename) stays in the file
        # until the matches that named it on disk are written: a stop in
        # between left a match naming a system that isn't there.
        syspath = os.path.join(sdir, "systems.json")
        both = self._with_leaving_systems(key, plan.get(syspath))
        if both is not None:
            _write_text(syspath, both)
            i = next((i for i, (p, _t) in enumerate(writes)
                      if rank.get(p, 1) > 1
                      or os.path.basename(p) == "index.json"), len(writes))
            writes = writes[1:i] + writes[:1] + writes[i:]
        for path, text in writes:
            _write_text(path, text)
        self._unsure.pop(key, None)
        left = {path for path, text in plan.items()
                if text is None and not _remove_path(path)}
        if left:
            print(f"⚠️ [{key}] the disk refused to delete {len(left)} old "
                  f"file(s); trying again with the next save.")
            self._undeleted.setdefault(key, set()).update(left)

    def _with_leaving_systems(self, key: str,
                              text: Optional[str]) -> Optional[str]:
        """`text`, the systems.json about to be written, with the systems it
        drops from the file on disk; None when it drops none."""
        old = (self._written.get(key) or {}).get("systems")
        if text is None or old is None:
            return None
        new, was = json.loads(text), json.loads(old)
        leaving = {n: d for n, d in was.items() if n not in new}
        return json.dumps({**new, **leaving}) if leaving else None

    def _sweep_temp(self, key: str) -> None:
        """Delete the temp files a stop in the middle of a write left in
        server `key`'s folder (_write_text, logic.write_text_file)."""
        n = sum(bool(self._drop_file(key, path))
                for path in _temp_files(self.server_dir(key)))
        if n:
            print(f"🧹 [{key}] deleted {n} half-written file(s) from an "
                  f"interrupted save.")

    def _retry_removals(self, key: str) -> None:
        """Delete what an earlier commit couldn't. It runs before the
        commit writes, so a match made again under the id keeps its new
        files."""
        stray = {t for t in STRAY_TEMP_FILES
                 if t.startswith(self.server_dir(key) + os.sep)}
        STRAY_TEMP_FILES.difference_update(stray)
        left = self._undeleted.get(key, set()) | stray
        if left:
            left = {path for path in left if not _remove_path(path)}
            self._undeleted[key] = left
            self._measure(key)

    def rollback(self, mgr: MatchManager) -> None:
        """Put server `mgr` back to what is on disk (the state after the last
        commit): matches in place (live objects and their runtime state kept),
        their undo history, the channel pointers and the systems."""
        from action import _rollback_match
        key = mgr.guild_key
        w = self._written.setdefault(key, self._blank_written())
        if w["systems"] is not None:
            mgr.systems = {n: GameSystem.from_dict(d)
                           for n, d in json.loads(w["systems"]).items()}
        for k, (_f, attr) in SERVER_LOGS.items():
            if w.get(k) is not None:
                _set_log(mgr, attr, json.loads(w[k]))
        mgr.player_data = json.loads(w.get("players") or "{}")
        if w["workspace"] is not None:
            ws = json.loads(w["workspace"])
            mgr.active_by_channel = dict(ws.get("active_by_channel") or {})
            mgr.default_system_name = ws.get("default_system_name", "default")
            mgr.default_system_per_channel = dict(
                ws.get("default_system_per_channel") or {})
        for mid in [mid for mid in mgr.matches if mid not in w["matches"]]:
            del mgr.matches[mid]
        for mid, text in w["matches"].items():
            state = json.loads(text)
            state.pop(SYSTEM_BACKUP_KEY, None)
            m = mgr.matches.get(mid)
            if m is None:
                m = Match.from_dict(state)
                mgr.matches[mid] = m
            elif self._match_text(mgr, m) != text:
                _rollback_match(m, mgr, state)
            if m.system_name in mgr.systems:
                mgr.apply_system_rules(m)
            self._truncate_journal(mgr, m)
            itext = w["index"].get(mid)
            if itext is not None:
                m.history = MatchHistory.from_index(
                    json.loads(itext),
                    lambda seq, k=key, i=mid: self._snap_file(k, i, seq))
                m.history.definitions = DefinitionLog(json.loads(
                    (w.get("defs_of") or {}).get(mid) or "[]"))
            elif mid in w["hist"]:
                seq, turn, plog = w["hist"][mid]
                h = m.history
                h.redo = []
                h.drop_sequences([s.sequence for s in h.all_snapshots()
                                  if s.sequence > seq])
                for name in [n for n, s in h.manual_saves.items()
                             if s.sequence > seq]:
                    del h.manual_saves[name]
                h._seq, h._turn_index = seq, turn
                h.player_log = list(plog)
                h._defs_seen = None     # as they are now, not as refused

    # ---- command journals (journal.py) -----------------------------------
    def _truncate_journal(self, mgr: MatchManager, m: Match) -> None:
        """After a rollback: the match's journal as it is on disk (entries a
        refused command added go)."""
        key = mgr.guild_key
        j = m.journal
        done = self._jwritten.get(key, {}).get(m.id)
        if done is None:
            return
        if self._jfiles.get(key, {}).get(m.id) is not j:
            # The refused command removed or replaced the match (a rerun):
            # the journal of the one that is back is the one on disk.
            self._load_journal(mgr, m)
            self._jfiles.setdefault(key, {})[m.id] = m.journal
            return
        if j is None:
            return
        j.segments = [seg for seg in j.segments if seg["no"] in done]
        for seg in j.segments:
            del seg["entries"][done[seg["no"]]:]
        last = [e["n"] for e in j.entries()]
        j.next_n = (max(last) + 1 if last else
                    (j.segments[-1]["start"].get("first_n", 1)
                     if j.segments else 1))
        if not j.segments:
            m.journal = None

    def _segment_pending(self, key: str, mid: str, seg: Dict[str, Any]) -> int:
        """Bytes write_journals would add for journal segment `seg` of match
        `mid` (its header and entries not yet on disk)."""
        done = self._jwritten.get(key, {}).get(mid, {})
        if all(seg is not x for x in getattr(
                self._jfiles.get(key, {}).get(mid), "segments", ())):
            done = {}
        n = len(seg["entries"])
        no = seg["no"]
        if no not in done or n < done[no]:
            return (len(_dump(seg["start"]).encode("utf-8"))
                    + sum(len((_dump(e) + "\n").encode("utf-8"))
                          for e in seg["entries"]))
        return sum(len((_dump(e) + "\n").encode("utf-8"))
                   for e in seg["entries"][done[no]:])

    def _journal_pending(self, mgr: MatchManager) -> int:
        """Bytes the journals will add when written (write_journals)."""
        total = 0
        for mid, m in mgr.matches.items():
            for seg in (m.journal.segments if m.journal else []):
                total += self._segment_pending(mgr.guild_key, mid, seg)
        return total

    def write_journals(self, mgr: MatchManager) -> None:
        """Bring each match's journal files in line with its journal: a new
        segment writes its header and entries, a grown one appends its new
        entries, a dropped one is deleted."""
        if not self.persist or mgr.recovery:
            return
        key = mgr.guild_key
        jw = self._jwritten.setdefault(key, {})
        jf = self._jfiles.setdefault(key, {})
        for mid in [mid for mid in jw if mid not in mgr.matches]:
            del jw[mid]
            jf.pop(mid, None)
        try:
            grown = self._write_journal_files(mgr, jw)
        except OSError:
            self._measure(key)
            raise
        self._add_usage(key, grown)

    def _write_journal_files(self, mgr: MatchManager,
                             jw: Dict[str, Dict[int, int]]) -> int:
        """write_journals' files; returns the bytes the folder grew by."""
        key = mgr.guild_key
        grown = 0
        for mid, m in mgr.matches.items():
            j = m.journal
            done = jw.setdefault(mid, {})
            jdir = self._journal_dir(key, mid)
            live = {seg["no"]: seg for seg in j.segments} if j else {}
            jf = self._jfiles.setdefault(key, {})
            if jf.get(mid) is not j:
                # Another journal's files: each goes, or is written anew
                # (a count no segment reaches).
                for f in (os.listdir(jdir) if os.path.isdir(jdir) else ()):
                    if f.split(".")[0].isdigit():
                        done[int(f.split(".")[0])] = float("inf")
                for no in done:
                    done[no] = float("inf")
                jf[mid] = j
            for no in [no for no in done if no not in live]:
                gone = True
                for ext in ("json", "jsonl"):
                    path = os.path.join(jdir, f"{no}.{ext}")
                    size = _file_size(path)
                    if _remove_path(path):
                        grown -= size
                    else:
                        gone = False    # tried again with the next save
                if gone:
                    del done[no]
            for no, seg in live.items():
                n = len(seg["entries"])
                head = os.path.join(jdir, f"{no}.json")
                body = os.path.join(jdir, f"{no}.jsonl")
                # Torn until its files are whole: an append the disk cut
                # short would swallow the entries after it, so the next
                # write puts the segment down anew.
                torn = no in j.torn
                if no in done and n == done[no] and not torn:
                    continue
                j.torn.add(no)
                if no not in done or n < done[no] or torn:
                    grown -= _file_size(head) + _file_size(body)
                    _write_text(head, _dump(seg["start"]))
                    _write_text(body, "".join(_dump(e) + "\n"
                                              for e in seg["entries"]))
                    grown += _file_size(head) + _file_size(body)
                else:
                    text = "".join(_dump(e) + "\n"
                                   for e in seg["entries"][done[no]:])
                    with open(body, "a", encoding="utf-8") as f:
                        f.write(text)
                    grown += len(text.encode("utf-8"))
                done[no] = n
                j.torn.discard(no)
            if not live and os.path.isdir(jdir):
                grown -= _dir_size(jdir)
                if not _remove_path(jdir):
                    # Refused halfway: some of its files went.
                    grown += _dir_size(jdir)
        return grown

    def _load_journal(self, mgr: MatchManager, m: Match) -> Optional[str]:
        from journal import Journal
        key = mgr.guild_key
        jdir = self._journal_dir(key, m.id)
        m.journal = None
        if not os.path.isdir(jdir):
            return None
        try:
            nos = sorted(int(f[:-5]) for f in os.listdir(jdir)
                         if f.endswith(".json") and f[:-5].isdigit())
            j = Journal()
            torn: Set[int] = set()
            for no in nos:
                start = self._read_json(os.path.join(jdir, f"{no}.json"))
                entries = []
                body = os.path.join(jdir, f"{no}.jsonl")
                if os.path.exists(body):
                    with open(body, encoding="utf-8") as f:
                        for line in f:
                            if not line.strip():
                                continue
                            try:
                                entries.append(json.loads(line))
                            except ValueError:
                                entries.append(None)
                            if entries[-1] is None or line[-1:] != "\n":
                                # A write cut short: stop there, and write
                                # the file anew before anything is appended.
                                torn.add(no)
                                break
                j.segments.append({"no": no, "start": start,
                                   "entries": [e for e in entries
                                               if e is not None]})
            if j.segments:
                last = [e.get("n", 0) for e in j.entries()]
                j.next_n = (max(last) + 1 if last else
                            j.segments[-1]["start"].get("first_n", 1))
                j.torn = torn
                m.journal = j
        except Exception as ex:  # noqa: BLE001
            m.journal = None
            dest_dir = os.path.join(self.server_dir(key), "corrupt")
            os.makedirs(dest_dir, exist_ok=True)
            dest = os.path.join(dest_dir, f"{m.id}-journal."
                                          f"{time.strftime('%Y%m%d-%H%M%S')}")
            try:
                shutil.move(jdir, dest)
            except OSError:
                pass
            return (f"⚠️ [{key}] the command journal of `{m.id}` failed to "
                    f"load ({type(ex).__name__}); moved to "
                    f"{os.path.relpath(dest, self.root)}.")
        return None

    def commit_all(self, workspaces: Workspaces) -> None:
        """Write every workspace (shutdown). Limits are not enforced: the
        state was already accepted command by command."""
        if not self.persist:
            return
        for _key, mgr in workspaces.items():
            # One server failing must not keep the others from saving; a
            # locked one saves nothing.
            if mgr.recovery:
                continue
            try:
                w = self._written.setdefault(mgr.guild_key,
                                             self._blank_written())
                self._retry_removals(mgr.guild_key)
                plan, after = self._plan(mgr, w)
                self._apply_plan(mgr.guild_key, plan)
                self._written[mgr.guild_key] = after
                self.write_journals(mgr)
            except Exception as ex:  # noqa: BLE001
                print(f"⚠️ [{mgr.guild_key}] saving to disk at shutdown "
                      f"failed: {ex!r}")

    def forget(self, key: str) -> None:
        """Treat server `key` as having nothing on disk (after its files were
        moved away), so the next commit writes everything fresh."""
        self._written[key] = self._blank_written()
        self._jwritten[key] = {}
        self._jfiles.pop(key, None)
        self._undeleted.pop(key, None)
        self._unsure.pop(key, None)

    # ---- trash (`!server wipe`) ------------------------------------------
    def _maybe_purge_trash(self) -> None:
        if time.time() - self._last_trash_purge > 3600:
            self.purge_trash()

    def purge_trash(self) -> None:
        """Delete trash entries (and old template versions) older than 24
        hours."""
        self._last_trash_purge = time.time()
        root = self._trash_root()
        now = time.time()
        if os.path.isdir(root):
            for server in os.listdir(root):
                sdir = os.path.join(root, server)
                if not os.path.isdir(sdir):
                    continue
                for entry in os.listdir(sdir):
                    if entry in self.KEPT_MATCH_DIRS:
                        kdir = os.path.join(sdir, entry)
                        for f in (os.listdir(kdir) if os.path.isdir(kdir)
                                  else []):
                            try:
                                stamp = float(f.split("-", 1)[0])
                            except ValueError:
                                continue
                            if now - stamp > TRASH_SECONDS:
                                _remove_path(os.path.join(kdir, f))
                        continue
                    try:
                        stamp = float(entry.split("-", 1)[0])
                    except ValueError:
                        continue
                    if now - stamp > TRASH_SECONDS:
                        _remove_path(os.path.join(sdir, entry))
            self._usage[TRASH_DIR] = _dir_size(root)
        # Old template versions live in each server's templates/.trash;
        # critical-file copies past their days in backups/.
        for server in os.listdir(self.root):
            if valid_id(server) and os.path.isdir(
                    os.path.join(self.root, server, BACKUP_DIR)):
                self.prune_backups(server)
        for server in os.listdir(self.root):
            for lib in ("templates", "prefabs"):
                if valid_id(server) and os.path.isdir(
                        os.path.join(self.root, server, lib, TRASH_DIR)):
                    self.template_trash(server, lib=lib)

    # The folders of a server's trash holding single kept matches (#440
    # deleted matches, `!match rerun`'s replaced ones), each file named
    # `<time stamp>-<match id>.json`.
    KEPT_MATCH_DIRS = ("deleted_matches", "reruns")

    def _kept_files(self, key: str) -> List[Tuple[float, str]]:
        """(time stamp, path) of server `key`'s kept match copies, oldest
        first."""
        out: List[Tuple[float, str]] = []
        for kind in self.KEPT_MATCH_DIRS:
            d = os.path.join(self._trash_root(), key, kind)
            if not os.path.isdir(d):
                continue
            for f in os.listdir(d):
                path = os.path.join(d, f)
                if path in self.restoring:
                    continue
                try:
                    out.append((float(f.partition("-")[0]), path))
                except ValueError:
                    continue
        out.sort()
        return out

    def kept_usage(self, key: str) -> int:
        """Bytes of server `key`'s kept match copies (X30: counted against
        the server's own limit, though they sit in the trash)."""
        return sum(_file_size(p) for _t, p in self._kept_files(key))

    def _cut_kept_copies(self, key: str, need: int) -> Tuple[int, int]:
        """Delete server `key`'s oldest kept match copies until `need`
        bytes are freed (or none are left). Returns (count, bytes freed)."""
        n = freed = 0
        for _t, path in self._kept_files(key):
            if freed >= need:
                break
            size = _file_size(path)
            if not _remove_path(path):
                continue
            if TRASH_DIR in self._usage:
                self._usage[TRASH_DIR] = max(
                    0, self._usage[TRASH_DIR] - size)
            n += 1
            freed += size
        return n, freed

    def drop_kept_copy(self, path: str) -> None:
        """Delete one kept match copy and take it off the trash's usage."""
        size = _file_size(path)
        if _remove_path(path) and TRASH_DIR in self._usage:
            self._usage[TRASH_DIR] = max(0, self._usage[TRASH_DIR] - size)

    def _room_by_kept(self, key: str, need: Any) -> int:
        """Cut kept copies, oldest first, while growing server `key` by
        `need()` bytes breaks a limit. Returns how many were cut."""
        n = 0
        while self._over_limit(key, need()) is not None:
            cut, _freed = self._cut_kept_copies(key, 1)
            if not cut:
                break
            n += cut
        return n

    def keep_trash_copy(self, key: str, kind: str, mid: str,
                        rec: Dict[str, Any]) -> Optional[str]:
        """Write a kept match `rec` into server `key`'s trash folder `kind`
        (KEPT_MATCH_DIRS) as compact JSON, after dropping that folder's
        copies past 24 hours, and count it in the trash's usage at once
        (X30: indented copies 7x a match file, counted only after the next
        purge, which skipped these folders). Returns a note instead of
        writing when the copy would pass the bot's total limit; a disk that
        refuses the copy is a VTTError, and the caller changes nothing."""
        d = os.path.join(self._trash_root(), key, kind)
        try:
            os.makedirs(d, exist_ok=True)
        except OSError as ex:
            raise self._no_copy(mid, ex)
        before = _dir_size(d)
        now = time.time()
        for f in os.listdir(d):
            try:
                if now - float(f.partition("-")[0]) > TRASH_SECONDS:
                    os.remove(os.path.join(d, f))
            except (ValueError, OSError):
                continue
        text = json.dumps(rec, ensure_ascii=False, separators=(",", ":"))
        size = len(text.encode("utf-8"))
        pruned = _dir_size(d)
        self._usage[TRASH_DIR] = max(
            0, self._usage.get(TRASH_DIR, 0) + pruned - before)
        # Older kept copies of the server make room for this one (X30);
        # past that no copy is kept.
        cut = self._room_by_kept(key, lambda: size)
        refusal = self._over_limit(key, size)
        if refusal:
            return (f"⚠️ No copy was kept: it would pass the "
                    + ("bot's total" if refusal.startswith(
                        "❌ The bot's") else "server's")
                    + f" storage limit"
                    + (f" (the {cut} older kept match copies were cut)"
                       if cut else "") + ".")
        try:
            _write_text(os.path.join(d, kept_copy_name(rec, mid)), text)
        except OSError as ex:
            raise self._no_copy(mid, ex)
        self._usage[TRASH_DIR] = self._usage.get(TRASH_DIR, 0) + size
        return None

    @staticmethod
    def _no_copy(mid: str, ex: OSError) -> VTTError:
        return VTTError(f"The disk refused to keep a copy of `{mid}` in the "
                        f"trash ({ex.strerror or type(ex).__name__}), so it "
                        f"stays as it was.")

    def trash_entries(self, key: str) -> List[Tuple[float, str, str]]:
        """(time, scope, path) of server `key`'s trash entries, newest first."""
        sdir = os.path.join(self._trash_root(), key)
        out = []
        if os.path.isdir(sdir):
            for entry in os.listdir(sdir):
                stamp, _, scope = entry.partition("-")
                try:
                    t = float(stamp)
                except ValueError:
                    continue
                if time.time() - t <= TRASH_SECONDS:
                    out.append((t, scope, os.path.join(sdir, entry)))
        out.sort(reverse=True)
        return out

    def move_to_trash(self, mgr: MatchManager, scope: str) -> str:
        """Move the files a `!server wipe <scope>` removes into the trash and
        return the trash entry's path. `matches`: the matches folder (with
        their histories). `all`: also systems.json, saves/, templates/ and prefabs/.
        A copy of
        workspace.json goes along so an undo can restore the channel
        pointers."""
        if not self.persist:
            raise VTTError(NO_PERSIST_WIPE)
        key = mgr.guild_key
        sdir = self.server_dir(key)
        # Make sure what's in memory is what gets trashed.
        self.commit_all_one(mgr)
        entry = os.path.join(self._trash_root(), key, f"{time.time():.3f}-{scope}")
        os.makedirs(entry, exist_ok=True)
        # The trash folder names its server too (W13).
        name = getattr(mgr, "guild_name", None) or self._labels.get(key)
        if name:
            self._write_label(os.path.join(self._trash_root(), key), key,
                              str(name), TRASH_DIR)
        ws = os.path.join(sdir, "workspace.json")
        names = ["matches"] + (["systems.json", PLAYERS_FILE, "saves",
                                "templates", "prefabs"]
                               if scope == "all" else [])
        moved: List[Tuple[str, str]] = []
        try:
            if os.path.exists(ws):
                shutil.copy2(ws, os.path.join(entry, "workspace.json"))
            for name in names:
                _move_if_there(os.path.join(sdir, name),
                               os.path.join(entry, name), moved)
            if scope == "all" and os.path.exists(ws):
                # The role capabilities outlive a wipe: a stop before the
                # next save writes the new workspace.json keeps them too.
                if mgr.role_perms:
                    _write_text(ws, json.dumps({"role_perms": {
                        c: list(ids) for c, ids in
                        sorted(mgr.role_perms.items())}}))
                else:
                    os.remove(ws)
        except OSError as e:
            if not _move_back(moved):
                self.forget(key)        # written anew by the next save
            else:
                _remove_path(entry)
            raise VTTError(f"The disk refused ({e.strerror or e}): nothing "
                           f"was wiped.")
        self._usage[key] = _dir_size(sdir) if os.path.isdir(sdir) else 0
        self._usage[TRASH_DIR] = _dir_size(self._trash_root())
        self.forget(key)
        return entry

    def commit_all_one(self, mgr: MatchManager) -> None:
        if not self.persist:
            return
        w = self._written.setdefault(mgr.guild_key, self._blank_written())
        self._retry_removals(mgr.guild_key)
        plan, after = self._plan(mgr, w)
        self._apply_plan(mgr.guild_key, plan)
        self._written[mgr.guild_key] = after
        self.write_journals(mgr)

    def restore_from_trash(self, mgr: MatchManager, entry: str, scope: str) -> None:
        """Move a trash entry back into the server's folder and reload the
        server from disk."""
        if not self.persist:
            raise VTTError(NO_PERSIST_WIPE)
        key = mgr.guild_key
        sdir = self.server_dir(key)
        os.makedirs(sdir, exist_ok=True)
        # The systems come first: a stop between would leave matches without
        # theirs, which locks the server.
        moved: List[Tuple[str, str]] = []
        try:
            for name in ("systems.json", PLAYERS_FILE, "matches", "saves",
                         "templates", "prefabs"):
                src, dest = os.path.join(entry, name), os.path.join(sdir, name)
                if os.path.exists(src) and not _remove_path(dest):
                    raise OSError(f"{name} is in the way")
                _move_if_there(src, dest, moved)
            self._restore_workspace_file(mgr, entry, scope)
        except OSError as e:
            _move_back(moved)
            self.forget(key)            # written anew by the next save
            raise VTTError(f"The disk refused ({e.strerror or e}): the wipe "
                           f"wasn't undone. Its data is still in the trash.")
        _remove_path(entry)
        self.forget(key)
        self.load_server(mgr)
        self._usage[key] = _dir_size(sdir)
        self._usage[TRASH_DIR] = _dir_size(self._trash_root())

    def _restore_workspace_file(self, mgr: MatchManager, entry: str,
                                scope: str) -> None:
        """The workspace.json part of restore_from_trash."""
        sdir = self.server_dir(mgr.guild_key)
        ws_src = os.path.join(entry, "workspace.json")
        ws_dest = os.path.join(sdir, "workspace.json")
        if os.path.exists(ws_src):
            if scope == "all" or not os.path.exists(ws_dest):
                # The role capabilities stay as they are now: a wipe kept
                # them, and edits made since aren't undone with it.
                try:
                    old = self._read_json(ws_src)
                    old["role_perms"] = {c: list(ids) for c, ids in
                                         sorted(mgr.role_perms.items())}
                    _write_text(ws_dest, json.dumps(old, sort_keys=True))
                except (ValueError, AttributeError):
                    shutil.copy2(ws_src, ws_dest)
            else:
                # A matches-only wipe kept the defaults; restore the channel
                # pointers alone.
                try:
                    old = self._read_json(ws_src)
                    cur = self._read_json(ws_dest)
                    cur["active_by_channel"] = old.get("active_by_channel") or {}
                    _write_text(ws_dest, json.dumps(cur, sort_keys=True))
                except ValueError:
                    pass


DATA_DIR_DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

NO_PERSIST_WIPE = ("Match persistence is off (local_settings.json), so this session "
                   "keeps its matches in memory only: restart for a clean "
                   "state, or `!match remove <id>`. A wipe would act on the "
                   "data left on disk, which this session ignores.")

# cli.py / gui.py settings (the Discord bot always persists). A JSON file
# beside the code, created with these defaults on first start.
LOCAL_SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "local_settings.json")
_LOCAL_SETTINGS_COMMENT = [
    "Settings for cli.py and gui.py (the Discord bot always saves its data).",
    "match_persistence: true = matches, undo history, game systems and "
    "channel pointers are written to data/local after every command and "
    "loaded at the next start.",
    "match_persistence: false = every session starts empty and writes none "
    "of that. Whatever is already in data/local is IGNORED and LEFT ON DISK "
    "untouched; setting match_persistence back to true loads it again.",
    "Either way, entity templates (!template) are saved to and loaded from "
    "data/local/templates, manual saves (!store save, !history export) go "
    "to data/local/saves, and data/local/sprites is used.",
]


def load_local_settings(path: str = LOCAL_SETTINGS_FILE) -> Dict[str, Any]:
    """The local surfaces' settings: {"match_persistence": bool}. A missing
    file is created with the defaults (match persistence off) and its
    _comment notes; an unreadable one is reported and the defaults are
    used."""
    settings: Dict[str, Any] = {"match_persistence": False}
    if not os.path.exists(path):
        try:
            _write_text(path, json.dumps(
                {"_comment": _LOCAL_SETTINGS_COMMENT,
                 "match_persistence": False},
                indent=2) + "\n")
        except OSError as ex:
            print(f"⚠️ Couldn't create {os.path.basename(path)} ({ex}).")
        return settings
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("not an object")
    except (OSError, ValueError) as ex:
        print(f"⚠️ {os.path.basename(path)} couldn't be read ({ex}); "
              f"match persistence stays off.")
        return settings
    key = "match_persistence"
    if key not in data and "persistence" in data:
        print(f"⚠️ {os.path.basename(path)}: `persistence` is now called "
              f"`match_persistence` (templates are always saved); rename it "
              f"in the file. Using its value for now.")
        key = "persistence"
    val = data.get(key, False)
    if not isinstance(val, bool):
        print(f"⚠️ {os.path.basename(path)}: `match_persistence` must be "
              f"true or false; it stays off.")
        val = False
    settings["match_persistence"] = val
    return settings


def local_persistence_note(settings: Dict[str, Any]) -> Optional[str]:
    """The startup warning while local match persistence is off, else None."""
    if settings.get("match_persistence"):
        return None
    return ("⚠️ Match persistence is off: this session's matches and undo "
            "history are lost when you close it, and nothing already saved "
            "in data/local is loaded (it stays on disk). Entity templates "
            "(`!template`) are still saved and loaded, and manual saves "
            "(`!store save`) still go to data/local/saves. To keep sessions, "
            "set \"match_persistence\": true in local_settings.json.")


def open_workspaces(root: str = DATA_DIR_DEFAULT,
                    persist: bool = True) -> Workspaces:
    """Workspaces backed by the data folder at `root` (the bot / CLI / GUI
    startup); each server loads from it on first use. persist=False:
    start empty and write nothing (Storage.persist)."""
    ws = Workspaces()
    ws.storage = Storage(root, persist=persist)
    ws.storage.open(ws)
    return ws


def reload_workspaces(workspaces: Workspaces) -> List[str]:
    """Write everything, then rebuild `workspaces` from its data folder in
    place (the `!as restart` test hook: what a bot restart would load)."""
    st = workspaces.storage
    st.commit_all(workspaces)
    fresh = Workspaces()
    fresh.storage = Storage(st.root, persist=st.persist)
    fresh.storage.open(fresh)
    # The servers loaded before are loaded again now, so the restart shows
    # what loading them does (servers load on first use).
    notes: List[str] = []
    for key in [k for k, _m in workspaces.items()]:
        notes.extend(fresh.load(key)[1])
    workspaces._by_key = fresh._by_key
    workspaces.storage = fresh.storage
    if st.persist:
        workspaces.crashes = fresh.crashes
    for _key, mgr in workspaces.items():
        mgr.workspaces = workspaces
    return notes


def storage_of(mgr: Any) -> Optional[Storage]:
    """The Storage behind a manager, or None when nothing persists."""
    ws = getattr(mgr, "workspaces", None)
    return getattr(ws, "storage", None) if ws is not None else None
