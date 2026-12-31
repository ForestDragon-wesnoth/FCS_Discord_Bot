# §3 Servers, storage and files

Part of `CLAUDE.md`'s reference: how this works now, with the invariants that
bit before. `§` numbers are CLAUDE.md's sections (its §7 lists the files);
bare numbers in parentheses are scenarios.

### Server workspaces (each Discord server is separate)

ONE bot process serves every Discord server it's in, and each server has its
own WORKSPACE: a `MatchManager` holding that server's GameSystems (rules,
`command_access`, default vars / passives / clamps, system aliases), matches,
channel pointers, saves folder and command lock. `logic.Workspaces` maps a
guild id to its manager, creating it (with a fresh `default` system built from
RULES_REGISTRY) on the server's first command (loading it from its data folder when it has
one, §3 "Startup and lazy servers"). The Discord adapter
(`discord_commands.wire_commands(bot, workspaces)`) routes every command,
alias, button click and board refresh by the guild the message came from, so
a match id, system name or save name only means something inside its own
server, and nothing can name another server's data. The CLI / GUI / harness
use the `local` workspace (`logic.LOCAL_WORKSPACE`); the CLI and the harness
switch workspaces with `!as server <key>` (scenarios 698-700).
- **DMs are refused** (`DM_REFUSAL`: make a one-person server instead) — a
  DM has no server to hold a workspace. An unknown `!word` in a DM is ignored.
- **Server-wide commands need a server administrator** — `!system` edits,
  `!defvar`/`!defpassive`/`!gclamp` edits, `!log format`, `!store`, `!run`,
  `!history export/import`, `!server wipe` (`vtt_commands._admin_required` + `ctx_is_admin`; Discord =
  the guild Administrator permission, CLI/GUI = always). They change state
  shared by every match of the server, and anyone can create and host a
  match, so a match host isn't enough. Checked in BOTH `CommandRegistry.run`
  and `dispatch_no_snapshot` (so batch/macro/foreach/`!run` lines and action
  `cmd()` can't wrap them), rejected outright (never queued), not overridable
  by `!host access` / `command_access`, and it skips the per-match gate once
  passed. Action bodies can't run them at all (`_BufferCtx` carries no admin
  flag — default-deny).
- **Role capabilities** (#190, user design; 1026-1029): `MatchManager.
  role_perms` (capability -> Discord role ids, saved in workspace.json,
  kept across `!server wipe`, its undo and `!store load`) gives a role's
  members one of the fixed `logic.CAPABILITIES` (user call, "for now"):
  `systems`, `templates`, `prefabs`, `host`, `gm`, `files`, `server`.
  `!server perms [list] | grant | revoke <capability> <role>` (edits
  administrator-only, recorded with `audit_note`, outside `!system
  undo`; anyone lists). A server administrator holds every one (so is a
  host of every match). `_capability_needed` maps each server-wide
  invocation to `admin` (only administrators: `!server audit / errors /
  perms` edits) or the capability whose holders may run it too, checked
  by `_caller_may` at both admin checks. `logic.caller_capabilities(ctx)`:
  all for an administrator, a fixed `capabilities` list when the context
  carries one (a held command, a journal replay's `auth[2]`, an action's
  `_BufferCtx`, which keeps only `MATCH_CAPABILITIES`), else from
  `ctx.role_ids` (Discord: the member's roles; CLI / harness `!as player
  <name> roles=a,b`). A journal entry also records the caller's role ids
  (`roles`), so a replay judges per-role access overrides as the caller
  met them. A held command runs at `!match resume` with its holder's
  authority as it is THEN (user call, G8): the surface's async
  `member_authority(user_id)` gives (administrator, role ids) now
  (Discord: the member, fetched if uncached; (False, ()) once they left;
  None when Discord can't say, and the authority recorded at the hold
  applies), and the capabilities follow the role map as it stands; the
  harness answers from the roles `!as player <name> roles=` last gave
  that name (1033). `files` covers `!store save`, `!run` and the
  exports; `!store load` replaces every match and system, so it needs
  `server` (user call, 1033). `templates` / `prefabs`: save without hosting and
  edit anyone's entries (`_template_may_save`, `_template_saver_ok`, a
  forced partial rename / delete), and read the library as a host
  outside a team view. `host`: once any role holds it, only its holders
  and administrators create matches (`_require_match_creator`: `!match
  new` / `clone`). `gm`: a host of every match (`caller_hosts`, behind
  `_acts_as_host`, the gate, `require_target_host`, the Discord buttons),
  never its owner; what a `gm` writes records no player author.
  Roles are kept by id: Discord's `resolve_role` takes a mention, id or
  name (`@everyone` too), `role_name` shows the current name (None =
  deleted; dropped at the next grant / revoke); a grant / revoke takes
  several roles, one per word, and the CLI's roles are single words.
  `!match replay` builds a match, so it passes `_require_match_creator`
  too (1031).
- **Commands that NAME another match** (`!match use/bind/rename/delete <id>`,
  `!ent copy/transfer <id> <dest>`) need host (delete: owner) of THAT match
  (`require_target_host`) — the access gate only checks the CHANNEL's match,
  and one server can run several matches with different hosts.
- **Bot owner.** `Workspaces.owner_ids` is read at startup from Discord
  (`bot.application_info()`: the application's owner, or its team's members);
  `ctx_is_bot_owner` (Discord sets `is_bot_owner`; CLI/GUI = always; default-
  deny elsewhere). Owner-only commands live under `!owner` (`!owner servers`
  lists every workspace, `!owner errors` the crash log and `!owner alerts`
  where crashes are posted, §7.16); `!whoami`
  shows the badge. Owner is NOT admin of
  every server: server-wide commands still need that server's Administrator.
- **System rules on load:** a system saved by an older build may name a
  gamerule that no longer exists — `GameSystem.from_dict` drops it with a
  console note; a parent link to a missing system or one closing a loop is
  dropped too (`MatchManager.check_system_links`). A gamerule the save lacks needs nothing: systems store only
  overrides, so it reads the RULES_REGISTRY default.
- `!system default server|channel` (the old `global` scope and the per-server
  default map are gone — a workspace is one server). `!match` / `!match list`
  are player-available: they list only this server's matches.
- STILL SHARED across servers: the process and its event loop. A slow command
  in one server delays every server, so anything whose cost follows a user's
  numbers needs a budget. The limit rules a server could raise high enough to
  stall everyone carry a CEILING (schema `"max"` + `"ceiling": True`; the bot
  owner changes it with `!owner ceiling`, kept in `logic.RULE_CEILINGS` and
  bot_settings.json; `_build_rules_dict` clamps values above it). Sight lines
  and area builders are CLIPPED to the map before they are walked
  (`Match._line_span`, `formula._clip_range` / `_bresenham_on_map`), so their
  cost follows the map, not the arguments. A NEW limit rule a server can set
  needs a ceiling; a NEW function whose cost follows its arguments needs
  clipping or a budget.

### Persistence: the data folder (storage.py)

Everything persists to `data/` (`storage.DATA_DIR_DEFAULT`, git-ignored),
one folder per server (`local` for the CLI / GUI):
`workspace.json` (channel pointers, default system, per-channel defaults),
`systems.json`, `players.json` (player data, §7.1; no file until there is
some), `system_history.json` (`!system undo` steps), `audit.json`
(`!server audit`), `definition_history.json` (earlier versions of the
systems' definitions, §7.16), `matches/<id>.json`, `matches/<id>/history/`
(`index.json` + one `<sequence>.json` per undo snapshot, and
`definitions.json`, the match's earlier versions of definitions),
`matches/<id>/journal/` (per segment `<n>.json` = its starting state and
`<n>.jsonl` = its entries, appended to; `Storage.write_journals` after each
commit, `_truncate_journal` on a rollback), `saves/`, `sprites/`, `templates/`
(entity and partial templates in folders, outside commits; `templates/.trash/`
= their replaced / edited / deleted versions, 24 h, under the folder each
was in; §7.17 "Folders"), `prefabs/` (the prefabs, the same way, with their
own `.trash/`, §7.19), `backups/` (a dated copy of
systems.json, workspace.json, players.json, system_history.json and
audit.json, written
by each commit that changes one, `<stem>.<unix ms>.json`; kept for the
owner limits `server_backup_days` (7) and `server_backup_count` (200 per
file), pruned after each copy and hourly), `corrupt/`;
plus `data/bot_settings.json` (owner limits, rule ceilings, the crash alerts'
channel), `data/errors.json`
(the crash log, §7.16) and
`data/.trash/` (wiped data, 24 h). Mechanics:
- **Commit after every top-level command** (`vtt_commands.persist_workspace`,
  called from `CommandRegistry.run` inside the command lock, also after a
  Discord pan click). `Storage.commit(mgr)` serializes every match and the
  workspace / systems and rewrites only files whose text changed (compared
  with `_written`, the text last written); removed matches / snapshots are
  deleted. Each file is atomic (temp + rename); no journal (user-accepted:
  a crash can leave two files of one command a command apart). New files
  are written before old ones are deleted (`_apply_plan`), systems.json
  first (a system that leaves, by a rename or an undone one, stays in it
  until the match files that named it are written:
  `_with_leaving_systems`), workspace.json after the matches, the history indexes last, so a
  stop between leaves extra files, never a match without its system (which
  locks the server), a channel showing a match that isn't there, or an index
  naming missing snapshots. A snapshot whose file is missing or
  unreadable leaves its history with a console note (at load, in a commit,
  across the `persist_undo_history` switch; `MatchHistory.discard`) instead
  of failing every commit; `commit_all` saves each server on its own.
- **A disk that refuses or a stop halfway** (pass 61): a commit that fails
  partway marks the files it was writing (`Storage._unsure`), which the
  next commit writes again even when their text looks unchanged (one
  nothing needs any more goes: a first `players.json` or
  `definitions.json`, pass 77); a file
  that can't be deleted is tried again (`_undeleted`, `_retry_removals`),
  since a removed match's file would bring the match back; a journal
  append cut short makes its segment be written anew before anything is
  appended (`Journal.torn`, also found at load: the torn entry alone is
  lost); a template write puts the new file in place before the old one
  leaves (the trash gets a copy); a load deletes half-written temp files
  (`_sweep_temp`; the trash's and those beside the server folders at
  startup, `_sweep_root`), and one the disk won't delete now goes with the
  next save (`logic.STRAY_TEMP_FILES`). A snapshot's file names its own
  base first, and a load believes it over the index
  (`Snapshot.follow_file`): a merge on prune rewrites the file before the
  index, and a stop between applied the merged diff to the wrong base
  (1581). A file that isn't there at load is recorded as unwritten
  (`_remember`), so the next save writes it (1582). `!match rerun` and
  `!match remove` are refused when the trash can't take the copy. The journal files follow the Journal OBJECT
  (`_jfiles`) and a snapshot without a `path` is always written, so a
  match taking over an id (a rerun, removed and made again in one
  command) keeps none of the other's files (1575). A crash reply names no
  host path (an OSError reads as its `strerror`).
- **Match files and snapshot files leave out `rules`** (`_disk_state`): it
  was 87% of an empty match file and is rebuilt from the system on every load
  / restore. A snapshot read back from disk therefore has no `rules`; the
  snapshot diff only compares rules when both sides have them.
- **Lazy history:** `Snapshot.state` is a property; a persisted snapshot
  drops its state from memory after the commit (`release_state`) and reads
  `path` on first use. `MatchHistory.index()` / `from_index()` are the disk
  shape. `persist_undo_history` (rule, default on) = history files written;
  off = memory only, files deleted (the commit that drops them first reads
  each released snapshot's state back into memory).
- **Limits** (`Storage._over_limit`): per server (default 1000 MB, the whole
  server folder) and global (20 GB, everything incl. trash), owner-set with
  `!owner limit`. A commit that GROWS past a limit first cuts the server's
  old template versions (`templates/.trash`), then each match's older
  command journal segment (a journal with one segment rolls over first: a
  new segment from the state now, the old one dropped), then its oldest
  autosaves (never manual saves) from matches with
  `storage_trim_autosaves` on (now OR at the last commit, so turning it off
  works over the limit); if that can't make room, `Storage.rollback` puts
  the server back to what's on disk — matches in place via
  `action._rollback_match`, history from the index — and the user is warned.
  A commit that doesn't grow is always allowed. The usage counter follows
  the disk: a commit adds its own files' delta, `write_journals` the
  journal bytes it writes or deletes (the limit check counts both).
  `!store save` / `!history
  export` check room first (`check_room`) and are refused if over.
  `!server storage` lists the server's use by part, largest first
  (`Storage.server_breakdown`: each match and its undo history, templates,
  old template versions, saves, sprites, corrupt files, workspace / systems).
- **Startup and lazy servers** (#197, 1070-1071):
  `storage.open_workspaces()` (bot.py, cli.py, gui.py) reads no server
  (`Storage.open`: crash log, trash purge, usage counters). A server's
  folder loads on its first use (`Workspaces.load` / `get` ->
  `Storage.load_on_demand`; `find` loads one only when its folder exists,
  for the Discord alias lookup; `peek` never loads); a file that fails to
  load moves to `corrupt/` with a console note and the rest loads;
  unknown gamerules in systems are dropped. `Workspaces.items()` lists the
  LOADED servers only (`!owner servers` adds the ones on disk as "not
  loaded"). `persist_workspace` runs `Workspaces.sweep_idle` at most
  hourly: a server unused for the owner limit `server_idle_unload_hours`
  (12, 0 = never) is written (`commit_all_one`; a locked one writes
  nothing) and dropped (`unload`), unless `unload_blocker` names a reason:
  a command running on it, an approval request waiting (runtime-only;
  expired ones are dropped first, L53), a
  surface guard (`Workspaces.unload_guards`, each returning its reason:
  Discord keeps a server with a live auto-update board, the GUI the local
  workspace it holds). A server whose write fails stays loaded, the
  error goes to the crash log once and the sweep goes on (W11: it raised
  out of another server's command). `!as idle <hours>` (CLI / harness) moves every
  loaded server's last use back and sweeps. `!as restart` loads again the
  servers that were loaded. Data of servers the bot left is kept. On
  shutdown `commit_all` writes the loaded servers once more.
- **Lost systems** (`Storage._settle_lost_systems`): a match whose system
  didn't load (systems.json unreadable or gone) keeps its system name and
  units untouched. If every such match's file carries a copy of its
  system chain (the `system_load_failure` rule `match_backup`: `_match_text`
  adds `system_backup` to the file), the load rebuilds those systems from
  them (the newest file wins a name, default pointers restored); otherwise
  the server is LOCKED (`MatchManager.recovery`, runtime): every command
  but `!server recover`, `!server backups`, `!help` and `!as` is refused
  (`_runs_while_locked`), and nothing is saved (commit, journals,
  commit_all), so the files on disk stay what a recovery works from.
  `!server recover` (admin) shows the reason, the matches and the options:
  `backup <n>` restores a dated systems.json copy, `accept [confirm]`
  moves the uncovered matches to the default system; both rebuild what the
  match backups cover; the journal of each match a recovery moves records
  its new chain as a `systems` entry, and a replayed `state` entry takes
  its stored system when the replay has it (J18, 1142). After a lock or rebuild the next commit rewrites
  systems.json and workspace.json (864-865). Without a systems.json that
  loaded, `default` is the registry's stand-in (most servers customize
  it), so its matches count as lost too and aren't renamed at load; a
  match backup replaces the stand-in (869).
- **Saved data from older builds loads** (`LEGACY_IDS_OK`, set while
  saved units are read): legacy ids, a clamp bound that is neither a
  number nor a var path (dropped with a console note, the clamp too when
  no bound is left), a var under a now-reserved name (`map`) in a
  template file (`legacy_template_fixes`) or on a match's unit or corpse
  (at match load), moved to `<name>_old` with a console note, a numeric
  team (read as text at match load, corpses too). A refusal added for new input must
  not move old files to `corrupt/` (868). What a load changes reaches the
  command journals: a template it fixed as a `template` entry, a match
  whose loaded state differs from its journal's last hash as a `state`
  entry (`(loaded from disk)`, `Storage._journal_load_changes`), and one
  whose systems are others than its journal's last (a wipe undone after
  its system was edited, 1621) as a `systems` entry, so a replay goes on
  from what the server holds.
- **Backups** (`!server backups [file] | restore <n>`, admin): each file's
  copies numbered on their own, newest first; `restore <n>` puts
  systems.json copy n back through `_restore_systems` (refused if a match's
  system isn't in it), an ordinary `!system undo` step (863); a copy equal
  to the systems now is refused, and the listing marks such copies (874).
  players.json and the two logs (system_history.json, audit.json) keep only
  their newest
  owner limit `server_backup_log_count` (3) copies: they grow with every
  change and are copied whole. The other
  files' copies are for an operator to copy back by hand. A commit over the
  limit cuts the oldest copies after old template versions, keeping each
  file's newest unless this commit writes a new one.
- **Server name file:** each Discord server's folder (named by its
  numeric id) holds `0 server - <name>.txt` (`storage.server_label_file`:
  characters no file system takes become `_`), whose first lines give the
  server's name and id (the name cut to `SERVER_LABEL_NAME_BYTES`
  encoded bytes, W12, 1237; a name is recorded once tried, so a failing
  write warns once). The server's trash folder (`data/.trash/<key>/`)
  gets the same file (`_write_label`: at a wipe and with every label
  write, W13; its readers skip names that aren't a stamp).
  `Storage.label_server` writes it at bot startup
  for every server with a folder (`_label_servers`, an on_ready listener
  in discord_commands.py) and after a commit whose `mgr.guild_name`
  differs from the name last written (a new server's first save, a rename
  seen since startup); a new name replaces the old file. Loads ignore it,
  wipes leave it, `local` has none; `!owner servers` / `!owner storage`
  read it (`label_on_disk`) for a server not in memory. `!as servername
  <name>` (CLI / harness) plays the startup step; the harness's `?file
  list [dir]` / `?file show <path>` read the folder (1200-1201).
- **A replaced manager doesn't save:** `persist_workspace` skips a manager
  its workspace no longer holds (after `!as restart`, the old one's state
  would overwrite what was loaded).
- **cli.py / gui.py persist only when asked (user call).** They read
  `local_settings.json` beside the code (`storage.load_local_settings`;
  created on first start with `"match_persistence": false` and a `_comment`
  list explaining it — JSON has no comments; git-ignored; the key was
  `persistence` until templates shipped, an old file's key still works with
  a rename warning). One switch for both.
  Off = `open_workspaces(persist=False)`: `Storage.persist` False makes
  load_all load no match / system / workspace data and every commit a
  no-op, so each session starts empty; whatever is in data/local is IGNORED
  AND LEFT ON DISK (turning it back on loads it). Entity TEMPLATES ignore
  the switch (user call): always written as saved and loaded at start.
  Manual saves still go to data/local/saves and data/local/sprites is still
  searched. `!server wipe` is refused
  (`NO_PERSIST_WIPE`: it would act on the ignored disk state); `!as restart`
  gives an empty session. A startup warning (`local_persistence_note`) is
  printed by both and shown in the GUI log. The Discord bot always persists;
  the harness uses its own temp Storage (persist on).
- **`!server wipe matches|all`** (admin; refused inside batch / macro / alias
  / action / `!again`: `_SERVER_TYPED_ONLY`): prints a phrase, accepted from the
  same admin in the same channel within 2 minutes (case / spaces ignored);
  `Storage.move_to_trash` (a move the disk refuses puts back what was moved:
  nothing wiped, and an undo refused partway leaves the data in the trash;
  an undo moves systems.json back first); channels then point at no match and Discord boards
  are retired (`retire_server_boards`). `!server wipe undo` restores the
  newest trash entry within 24 h, refused while anything made since exists
  (`_wipe_blockers` lists it, prefabs, player data and any change of
  `default` included)
  or, for a matches-only wipe, a system its matches need is gone
  (`_wipe_lost_systems`; 1616). Player data goes with `all` and stays with
  `matches` (1841); `!store save` files don't carry it, nor the templates.
  `!server storage` shows use vs limit.
- **Tests:** the scenario harness gives every scenario its own temp data
  folder, so every command runs through the real commit / rollback; `!as
  restart` (CLI / harness, `storage.reload_workspaces`) reloads everything
  from disk as a bot restart would — use it to prove something persists.
- Undo history disk growth is a tracked concern (§8 "Deferred").

### Disk access is confined to the server's saves folder

Every command that reads or writes a host file — `!store save/load`, `!run`,
`!history export/import` — goes through `vtt_commands.saves_path(name, mgr,
write=)`, which resolves plain relative names (subfolders allowed) inside the
workspace's folder (`server_saves_dir`: with storage `data/<guild id>/saves/`;
without it `SAVES_DIR` for `local` and `SAVES_DIR/servers/<guild id>/` for a
Discord server, so one server's `!store load` can't read another's files)
and refuses `..`, absolute paths,
drive letters and anything whose realpath (symlinks included) leaves the
folder. Replies show `saves/<name>`, never the host's absolute path. Before
this, `!run 1bot_token.txt` echoed the bot token back line by line ("Unknown
command `<token>`") to ANY user, and `!store save` could overwrite any file.
`saves/` is git-ignored. The scenario harness points `SAVES_DIR` at a temp
folder for the run (never touch a real campaign folder). If you add a new
file-touching command, use `saves_path` AND list it in `_admin_required`.
