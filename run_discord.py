"""run_discord.py — play test_sequences.txt through the Discord adapter.

run_scenarios.py runs the scenarios against the command layer, so nothing in
discord_commands.py (posts, boards, buttons, menus) runs there. This script
types the same commands into a fake Discord server: the real discord.py views
and the real adapter, over fake channels, messages and clicks that hold
Discord's limits. It connects to nothing and needs no token.

What it adds to each scenario:
  - a map board and a roster board on every match, each in a channel of its
    own;
  - clicks on the buttons and menus the bot posts, by the host or whoever is
    typing, some of them reaching the bot too late for Discord to take an
    answer, some pressed twice at once; buttons that run out of time;
  - in half the scenarios, a channel that sometimes refuses the bot's posts
    (Missing Permissions);
  - in half the scenarios, commands from two channels at the same moment.

What it reports:
  - an exception out of the adapter, a "💥 Unexpected error" reply, an entry
    in the bot's error log;
  - a post, a menu or a form Discord would refuse (too long, too many
    options, an empty label, ...);
  - a click the bot never answered; a click that came too late and changed
    a match, or closed its menu, anyway; a question answered twice by a
    double click;
  - a board that shows something else than a board drawn now, and a board
    left up for a match that is gone.
It checks no reply wording: the `??` lines belong to run_scenarios.py, and
the clicks here change what later commands find.

Usage:
    python run_discord.py                # every scenario, about a minute
    python run_discord.py 1470 1482      # only these
    python run_discord.py --seed 7       # other clicks, other refused posts
    python run_discord.py --every 10     # each tenth scenario
    python run_discord.py --images       # image boards (Pillow; slow)
    python run_discord.py -j 2           # worker processes

What happens in a scenario follows from the seed and its number, so a
finding comes back with `python run_discord.py <number> --seed <seed>`.

Needs discord.py (`pip install discord.py`). Exit code: 0 clean, 1 with
findings, 2 when discord.py is missing.
"""
from __future__ import annotations
import argparse
import asyncio
import concurrent.futures
import contextlib
import io
import os
import random
import re
import shutil
import sys
import tempfile
import time
import traceback
import types
from typing import Any, Dict, List, Optional, Tuple

try:
    import discord
    from discord.ext import commands
except ImportError as _ex:
    print(f"run_discord.py needs discord.py: pip install discord.py ({_ex})")
    sys.exit(2)

import discord_commands as adapter
import run_scenarios
import vtt_commands
from logic import LOCAL_WORKSPACE, state_text
from storage import open_workspaces, reload_workspaces

HOST_ID = 100                 # the server's administrator and bot owner
REFUSED_POSTS = 0.15          # of the commands in a refusing scenario
OVERLAPS = 0.3                # of the commands in an overlapping scenario
CLICKS = 0.95                 # of the commands with something to click
LATE_CLICKS = 0.05            # of the clicks
SLASHED = 0.15                # of the commands: typed into /vtt
DOUBLE_CLICKS = 0.1           # of the clicks
MORE_BOARDS = 0.05            # of the commands: a board where they are typed
ALERTS_CHANNEL = 900
TIMEOUTS = 0.02               # of the commands: some buttons run out
CHUNK = 12                    # scenarios handed to a worker at a time

Finding = Tuple[int, str, str]

# The buttons that take one answer (a pan arrow or an action's button may be
# pressed again).
ONE_ANSWER = (adapter._ApprovalView, adapter._ResumeView,
              adapter._SuggestView, adapter._ChoiceView, adapter._ConfirmView)

_commands_run = 0
_registry_run = vtt_commands.registry.run


async def _counted_run(*args, **kw):
    """registry.run, counting the commands the adapter starts."""
    global _commands_run
    _commands_run += 1
    return await _registry_run(*args, **kw)

vtt_commands.registry.run = _counted_run


# --- Discord, as far as the adapter sees it --------------------------------

class _Http:
    """The response object a discord.py exception carries."""

    def __init__(self, status: int, reason: str) -> None:
        self.status, self.reason = status, reason


def _forbidden() -> discord.Forbidden:
    return discord.Forbidden(_Http(403, "Forbidden"), "Missing Permissions")


def _too_late() -> discord.NotFound:
    return discord.NotFound(_Http(404, "Not Found"), "Unknown interaction")


def _view_problem(view) -> Optional[str]:
    """Why Discord would refuse a message's buttons and menus, or None."""
    view.to_components()
    items = view.children
    if len(items) > 25:
        return f"{len(items)} components (25 at most)"
    for item in items:
        if isinstance(item, discord.ui.Button):
            label = item.label or ""
            if not label.strip():
                return "a button without a label"
            if len(label) > 80:
                return f"a button label of {len(label)} characters"
        elif isinstance(item, discord.ui.Select):
            if not 1 <= len(item.options) <= 25:
                return f"a menu of {len(item.options)} options"
            if len(item.placeholder or "") > 150:
                return "a menu placeholder over 150 characters"
            values = [o.value for o in item.options]
            if len(set(values)) != len(values):
                return "a menu with two options of one value"
            if not 0 <= item.min_values <= item.max_values \
                    <= len(values) or item.max_values < 1:
                return (f"a menu of {len(values)} options taking "
                        f"{item.min_values} to {item.max_values} picks")
            for o in item.options:
                if not o.label.strip() or len(o.label) > 100:
                    return f"a menu option labelled {o.label[:40]!r}"
    return None


def _form_problem(form) -> Optional[str]:
    if not 1 <= len(form.title) <= 45:
        return f"a form title of {len(form.title)} characters"
    if not 1 <= len(form.children) <= 5:
        return f"a form of {len(form.children)} fields"
    for item in form.children:
        label = item.to_component_dict().get("label") or ""
        if not 1 <= len(label) <= 45:
            return f"a form field label of {len(label)} characters"
    return None


def _picture(file) -> Optional[bytes]:
    if file is None:
        return None
    file.fp.seek(0)
    return file.fp.read()


class FakeMessage:
    """A posted message: its text, attachment and buttons."""
    count = 0
    of_board = False        # posted by a board (boards count others only)

    def __init__(self, channel, content=None, view=None, file=None) -> None:
        FakeMessage.count += 1
        self.id = FakeMessage.count
        self.channel = channel
        self.content, self.view, self.picture = None, None, None
        self._show(content, view, _picture(file))

    def _show(self, content, view, picture) -> None:
        if len(content or "") > 2000:
            raise discord.HTTPException(
                _Http(400, "Bad Request"), f"{len(content)} characters")
        if not (content or "").strip() and picture is None:
            raise discord.HTTPException(
                _Http(400, "Bad Request"), "an empty message")
        if view is not None:
            problem = _view_problem(view)
            if problem:
                raise discord.HTTPException(_Http(400, "Bad Request"), problem)
        self.content, self.view, self.picture = content, view, picture

    async def edit(self, **change) -> None:
        await asyncio.sleep(0)
        if self.channel is not None and self.channel.refuses:
            raise _forbidden()
        picture = self.picture
        if "attachments" in change:
            files = change["attachments"] or [None]
            picture = _picture(files[0])
        try:
            self._show(change.get("content", self.content),
                       change.get("view", self.view), picture)
        except discord.HTTPException as ex:
            if self.channel is not None:
                self.channel.guild.report(f"an edit Discord refuses: {ex.text}")
            raise

    async def delete(self) -> None:
        if self.channel.refuses:
            raise _forbidden()
        self.channel.messages.remove(self)

    def shows(self) -> tuple:
        return self.content, self.picture


class _Sketch(FakeMessage):
    """A message nobody sees: a board is drawn on it to compare."""

    def __init__(self) -> None:
        self.channel = None
        self.content, self.view, self.picture = None, None, None


class FakeChannel:
    def __init__(self, guild: "FakeGuild", cid: int) -> None:
        self.guild, self.id = guild, cid
        self.messages: List[FakeMessage] = []
        self.refuses = False      # the bot may not post here just now

    @property
    def key(self) -> str:
        return f"{self.guild.id}:{self.id}"

    async def send(self, content=None, *, view=None, file=None,
                   **_kw) -> FakeMessage:
        await asyncio.sleep(0)
        if self.refuses:
            raise _forbidden()
        try:
            msg = FakeMessage(self, content, view, file)
        except discord.HTTPException as ex:
            self.guild.report(f"a post Discord refuses: {ex.text}")
            raise
        msg.of_board = self.key in adapter._POSTING
        self.messages.append(msg)
        if "💥 Unexpected" in (content or ""):
            self.guild.report(f"crash: {content[:200]}")
        await self.guild.heard(msg)
        return msg


class FakeGuild:
    """A server: its channels, members and roles."""
    filesize_limit = 10 << 20

    def __init__(self, gid: int, name: str, report, roles=()) -> None:
        self.id, self.name, self.report = gid, name, report
        self.roles = [types.SimpleNamespace(id=gid, name="@everyone")]
        self.roles += [types.SimpleNamespace(id=9000 + i, name=r)
                       for i, r in enumerate(roles)]
        self.channels: Dict[int, FakeChannel] = {}
        self.members: Dict[int, Any] = {}
        self.listeners: List[Any] = []      # on_message

    async def heard(self, msg: FakeMessage) -> None:
        """Discord tells the bot of every message, its own ones too."""
        event = types.SimpleNamespace(id=msg.id, guild=self,
                                      channel=msg.channel)
        for func in self.listeners:
            await func(event)

    def channel(self, cid: int) -> FakeChannel:
        if cid not in self.channels:
            self.channels[cid] = FakeChannel(self, cid)
        return self.channels[cid]

    def member(self, uid: int, name: str, admin: bool = False):
        if uid not in self.members:
            self.members[uid] = types.SimpleNamespace(
                id=uid, name=name, display_name=name, bot=False,
                roles=[self.roles[0]],
                guild_permissions=types.SimpleNamespace(administrator=admin))
        return self.members[uid]

    def get_channel(self, cid: int):
        return self.channels.get(cid)

    def get_member(self, uid: int):
        return self.members.get(uid)

    async def fetch_member(self, uid: int):
        raise _too_late()


class FakeTree:
    """The bot's slash commands."""

    def __init__(self) -> None:
        self.commands: Dict[str, Any] = {}
        self.allowed_contexts = discord.app_commands.AppCommandContext()
        self.allowed_installs = discord.app_commands.AppInstallationType()

    def add_command(self, command, *, override: bool = False) -> None:
        self.commands[command.name] = command

    async def sync(self) -> None:
        for command in self.commands.values():
            command.to_dict(self)


class FakeBot:
    """What wire_commands asks of a discord.py Bot."""

    def __init__(self, guilds: List[FakeGuild]) -> None:
        self.guilds = guilds
        self.typed: Dict[str, Any] = {}
        self.ready: List[Any] = []
        self.heard: List[Any] = []
        self.tree = FakeTree()
        self.on_error = None

    async def application_info(self):
        return types.SimpleNamespace(
            team=None, owner=types.SimpleNamespace(id=HOST_ID))

    def get_channel(self, cid: int):
        return next((c for g in self.guilds
                     for c in [g.channels.get(cid)] if c), None)

    def get_command(self, name: str):
        return self.typed.get(name)

    def remove_command(self, name: str) -> None:
        self.typed.pop(name, None)

    def add_listener(self, func, name: str) -> None:
        if name == "on_ready":
            self.ready.append(func)
        elif name == "on_message":
            self.heard.append(func)

    def command(self, name: str, **_kw):
        def register(func):
            self.typed[name] = func
            return func
        return register

    def event(self, func):
        if func.__name__ == "on_command_error":
            self.on_error = func
        return func


class FakeContext:
    """The context discord.py hands a command for one typed message."""

    def __init__(self, channel: FakeChannel, user, content: str) -> None:
        self.channel, self.guild, self.author = channel, channel.guild, user
        self.prefix, self.command = "!", None
        self.message = types.SimpleNamespace(content=content)
        self.invoked_with = (content.lstrip("! ").split() or [""])[0]

    async def send(self, content=None, **kw) -> FakeMessage:
        return await self.channel.send(content, **kw)


class FakeResponse:
    """A click's one answer (Discord takes a second as an error)."""

    def __init__(self, click: "FakeClick") -> None:
        self._click, self._done = click, False

    def is_done(self) -> bool:
        return self._done

    async def _answer(self) -> None:
        await asyncio.sleep(0)
        if self._click.late:
            raise _too_late()
        if self._done:
            raise discord.InteractionResponded(self._click)
        self._done = True

    async def defer(self, **_kw) -> None:
        await self._answer()

    async def send_message(self, content=None, *, view=None, **_kw) -> None:
        await self._answer()
        self._click.replies.append(
            FakeMessage(self._click.channel, content, view))

    async def edit_message(self, **change) -> None:
        await self._answer()
        await self._click.message.edit(**change)

    async def send_modal(self, form) -> None:
        await self._answer()
        self._click.form = form


class FakeClick:
    """One press of a button, pick from a menu or form sent."""

    def __init__(self, user, message: FakeMessage, values=(),
                 late: bool = False) -> None:
        self.user, self.message, self.late = user, message, late
        self.channel, self.guild = message.channel, message.channel.guild
        self.channel_id = self.channel.id
        self.data = {"values": list(values)}
        self.response = FakeResponse(self)
        self.followup = types.SimpleNamespace(send=self._follow_up)
        self.replies: List[FakeMessage] = []
        self.form = None

    async def _follow_up(self, content=None, *, view=None, file=None,
                         **_kw) -> FakeMessage:
        msg = FakeMessage(self.channel, content, view, file)
        self.replies.append(msg)
        return msg


class FakeSlash(FakeClick):
    """One use of a slash command, or one request for its offers."""

    def __init__(self, user, channel: FakeChannel, late: bool = False) -> None:
        super().__init__(user, types.SimpleNamespace(channel=channel),
                         late=late)
        self.offers: Optional[List[Any]] = None
        self.response.send_message = self._reply
        self.response.autocomplete = self._offer

    async def _reply(self, content=None, *, view=None, **_kw) -> None:
        await self.response._answer()
        # The answer stands in the channel for everyone.
        said = FakeMessage(self.channel, content, view)
        self.channel.messages.append(said)
        await self.channel.guild.heard(said)

    async def _offer(self, choices) -> None:
        await self.response._answer()
        self.offers = [c.to_dict() for c in choices]


# --- A scenario played on it -----------------------------------------------

def _short(line: str) -> str:
    line = line.replace("\n", "\\n")
    return line if len(line) <= 160 else line[:159] + "…"


class Table:
    """One scenario on its own fake Discord and temp data folder."""

    def __init__(self, num: int, cmds: List[str], seed: int,
                 images: bool) -> None:
        self.num, self.cmds, self.images = num, cmds, images
        self.rnd = random.Random(f"{seed}/{num}")
        self.refusing = self.rnd.random() < 0.5
        self.overlapping = self.rnd.random() < 0.5
        self.at = ""                      # what is being played, for reports
        self.found: List[Finding] = []
        self.stats = {"commands": 0, "clicks": 0, "boards": 0, "offers": 0}
        self.root = tempfile.mkdtemp(prefix="fcs_discord_")
        # The roles the scenario's players hold, on every server.
        self.roles = sorted({r for ln in cmds
                             for m in re.findall(r"\broles=(\S+)", ln)
                             for r in m.split(",") if r})
        self.guilds: Dict[str, FakeGuild] = {}
        self.heard: List[Any] = []          # the adapter's on_message
        # board_repost_after on the default system (#688), 0 = off.
        self.repost = self.rnd.choice([0, 0, 1, 4])
        self.alerts = self.rnd.random() < 0.3       # !owner alerts (#699)
        self.guild = self._guild(LOCAL_WORKSPACE)
        self.channel_name = "CLI"
        # A name `!as player` uses reads as a mention of that member in the
        # words that name a user.
        self.player_ids: Dict[str, int] = {"cli": HOST_ID}
        for ln in cmds:
            m = re.match(r"!as\s+player\s+(\w+)", ln)
            if m and "=" not in m.group(0):
                self.player_ids.setdefault(m.group(1),
                                           200 + len(self.player_ids))
        self.user_name: Optional[str] = None        # None = the host
        self.boarded: set = set()                   # (server, match)
        for registry in (adapter._boards, adapter._roster_boards,
                         adapter._UNPOSTABLE_NOTED):
            registry.clear()
        self.workspaces = open_workspaces(self.root)
        self.bot = FakeBot(list(self.guilds.values()))
        adapter.wire_commands(self.bot, self.workspaces)
        self.heard += self.bot.heard

    def report(self, what: str) -> None:
        self.found.append((self.num, _short(self.at), what))

    # Who types, and where.
    def _guild(self, key: str) -> FakeGuild:
        if key not in self.guilds:
            self.guilds[key] = FakeGuild(
                len(self.guilds) + 1, f"Server {key}", self.report, self.roles)
            self.guilds[key].listeners = self.heard
        return self.guilds[key]

    @property
    def channel(self) -> FakeChannel:
        cid = 10 if self.channel_name == "CLI" else \
            20 + sum(map(ord, self.channel_name))
        return self.guild.channel(cid)

    @property
    def host(self):
        return self.guild.member(HOST_ID, "Host", admin=True)

    @property
    def user(self):
        if self.user_name is None:
            return self.host
        return self.guild.member(
            self.player_ids.setdefault(self.user_name,
                                       200 + len(self.player_ids)),
            self.user_name)

    @property
    def mgr(self):
        return self.workspaces.get(self.guild.id)

    async def say(self, channel: FakeChannel, user, text: str) -> None:
        """A message typed in a channel, routed as discord.py routes it."""
        FakeMessage.count += 1
        await channel.guild.heard(types.SimpleNamespace(
            id=FakeMessage.count, channel=channel))
        ctx = FakeContext(channel, user, text)
        func = self.bot.typed.get(ctx.invoked_with.lower())
        if func is not None:
            await func(ctx)
        else:
            await self.bot.on_error(ctx, commands.CommandNotFound())

    async def slash(self, channel: FakeChannel, user, text: str) -> None:
        """The same line sent through `/vtt` (with or without its `!`)."""
        late = self.rnd.random() < LATE_CLICKS
        before = self._matches_now() if late else None
        slash = self.bot.tree.commands[adapter.SLASH_NAME]
        use = FakeSlash(user, channel, late)
        await slash.callback(use, self.rnd.choice([text, text[1:]]))
        if late and self._matches_now() != before:
            self.report("a /vtt Discord no longer took an answer for "
                        "changed a match")
        if late:        # typed again, as its user would
            await self.say(channel, user, text)

    async def _ask_offers(self, text: str) -> List[str]:
        """What `/vtt` offers while its box holds the text."""
        slash = self.bot.tree.commands[adapter.SLASH_NAME]
        asked = FakeSlash(self.user, self.channel)
        with self.reported("the offers of /vtt"):
            await slash._invoke_autocomplete(
                asked, "command", types.SimpleNamespace(
                    command=self.rnd.choice([text, text[1:]])))
        offers = asked.offers or []
        self.stats["offers"] += len(offers)
        if len(offers) > 25:
            self.report(f"{len(offers)} offers of /vtt")
        for offer in offers:
            if not 1 <= len(offer["name"]) <= 100 \
                    or not 1 <= len(offer["value"]) <= 100:
                self.report(f"an offer Discord refuses: {offer['name']!r}")
        return [offer["value"] for offer in offers]

    @contextlib.contextmanager
    def reported(self, what: str):
        """An exception out of the adapter is a finding; play goes on."""
        try:
            yield
        except Exception as ex:  # noqa: BLE001 - every one is a finding
            frames = traceback.extract_tb(ex.__traceback__)
            # The bot's own line, not the fake's that refused.
            frame = next((f for f in reversed(frames) if os.path.basename(
                f.filename) != os.path.basename(__file__)), frames[-1])
            self.report(f"{what} raised {type(ex).__name__}: {str(ex)[:200]} "
                        f"({os.path.basename(frame.filename)}:{frame.lineno})")

    # The scenario's lines.
    async def play(self) -> None:
        try:
            await self._ready()
            for line in self.cmds:
                self.at = line
                if line.startswith("?file "):
                    run_scenarios._file_action(
                        line, self.workspaces, types.SimpleNamespace(
                            guild_key=str(self.guild.id)))
                elif line.startswith(("?pick ", "?choose ")):
                    await self._answer(line.split(" ", 1)[1].strip())
                elif line.startswith("?save "):
                    await self._save(line[len("?save "):].replace("\\n",
                                                                  "\n"))
                elif line.startswith("?tab "):
                    await self._ask_offers(line[len("?tab "):].strip('"'))
                elif re.match(r"!as\b", line):
                    await self._play_as(line.split()[1:])
                elif line.startswith(("!", "?message ")):
                    await self._type(line)
                    await self._maybe_click()
                    if self.rnd.random() < MORE_BOARDS:
                        await self._post_board_here()
                    if self.rnd.random() < TIMEOUTS:
                        await self._run_out()
            self.at = "(end)"
            await self._run_out()
            # A scenario that damages files (`?file`) fills the log itself.
            log = [] if any(c.startswith("?file ") for c in self.cmds) \
                else self.workspaces.crashes.entries
            for entry in log:
                self.at = str(entry.get("command") or "")
                if not self.at.startswith("!as crash"):
                    self.report(f"error log: {str(entry.get('error'))[:200]}")
            self._check_alerts()
        finally:
            shutil.rmtree(self.root, ignore_errors=True)

    def _check_alerts(self) -> None:
        """The newest crash stands in the channel `!owner alerts` named."""
        crashes = self.workspaces.crashes
        if not (self.alerts and crashes.entries and crashes.alert_channel):
            return
        ref, cid = crashes.entries[-1]["ref"], ALERTS_CHANNEL
        shown = [m.content for m in self.bot.get_channel(cid).messages]
        if not any(f"**ref {ref}**" in text for text in shown):
            self.report(f"crash {ref} isn't in the alerts channel")

    async def _ready(self) -> None:
        self.at = "(startup)"
        for func in self.bot.ready:
            with self.reported("on_ready"):
                await func()
        if self.images:
            await self.say(self.channel, self.host,
                           "!system set default map_render_mode image")
        if self.alerts and not self.workspaces.crashes.alert_channel:
            await self.say(self.guild.channel(ALERTS_CHANNEL), self.host,
                           "!owner alerts here")
        if self.repost:
            await self.say(self.channel, self.host, "!system set default "
                           f"board_repost_after {self.repost}")

    async def _type(self, line: str) -> None:
        text = (run_scenarios.message_text(line)
                if line.startswith("?message ")
                else run_scenarios.chat_text(line))
        names = "|".join(map(re.escape, self.player_ids))
        text = re.sub(rf"(\buser=|^!host \w+ )({names})\b",
                      lambda m: f"{m.group(1)}<@{self.player_ids[m.group(2)]}>",
                      text)
        self.stats["commands"] += 1
        channel = self.channel
        one_line = text.startswith("!") and "\n" not in text
        if one_line and self.rnd.random() < SLASHED:
            await self._ask_offers(text[:self.rnd.randint(1, len(text))])
        channel.refuses = self.refusing and self.rnd.random() < REFUSED_POSTS
        typed = [self.slash(channel, self.user, text)
                 if one_line and self.rnd.random() < SLASHED
                 else self.say(channel, self.user, text)]
        if self.overlapping and self.rnd.random() < OVERLAPS:
            typed.append(self.say(
                self.guild.channel(11), self.host, self.rnd.choice(
                    ["!list", "!map", "!state", "!turn", "!turn next",
                     "!undo command 1", "!map autoupdate on", "!match list",
                     "!whoami"])))
        newest = FakeMessage.count
        try:
            for result in await asyncio.gather(*typed, return_exceptions=True):
                if isinstance(result, Exception):
                    with self.reported("the command"):
                        raise result
        finally:
            refused, channel.refuses = channel.refuses, False
        await self._check_boards()
        if len(typed) == 1 and not refused:
            self._check_moved(channel)
            self._check_file(channel, text, newest)
        await self._post_boards()

    def _check_moved(self, channel: FakeChannel) -> None:
        """After a command, no board of its match in the channel has
        board_repost_after messages under it (#688). Posts of the channel's
        boards don't count, those of another match and of a board dropped
        since included."""
        m = self.mgr.matches.get(self.mgr.active_by_channel.get(channel.key))
        limit = int(m.rules.get("board_repost_after", 0)) if m else 0
        entries = [e for e in [adapter._boards.get(channel.key)] + [
            adapter._roster_boards.get((channel.key, k))
            for k in ("list", "state")] if e and e["match_id"] == m.id] \
            if limit else []
        for entry in entries:
            last = max(x.id for x in adapter._entry_messages(entry))
            under = [x for x in channel.messages
                     if x.id > last and not x.of_board]
            if len(under) >= limit:
                self.report(f"{len(under)} messages under a board "
                            f"(board_repost_after {limit})")

    def _check_file(self, channel: FakeChannel, text: str,
                    newest: int) -> None:
        """`!system info <system> full` and `!system rules full` answer with
        one message and the text attached (`/vtt` shows the line first)."""
        said = [x for x in channel.messages if x.id > newest
                and not x.of_board and x.content != f"`{text}`"]
        if re.match(r"!system (info|rules)\b.* full$", text) and not any(
                (x.content or "").startswith("❌") for x in said) and not (
                len(said) == 1 and b"(type: " in (said[0].picture or b"")):
            self.report(f"{len(said)} messages in place of a text file")

    async def _post_boards(self) -> None:
        """A channel with boards for each match that has none yet."""
        for mid in list(self.mgr.matches):
            if (self.guild.id, mid) in self.boarded:
                continue
            self.boarded.add((self.guild.id, mid))
            channel = self.guild.channel(500 + len(self.boarded))
            roster = self.rnd.choice(["!list autoupdate on",
                                      "!state autoupdate on reserve=3"])
            for text in (f"!match use {mid}", roster, "!map autoupdate on"):
                with self.reported(text):
                    await self.say(channel, self.host, text)

    async def _post_board_here(self) -> None:
        text = self.rnd.choice(["!map autoupdate on", "!list autoupdate on",
                                "!state autoupdate on reserve=3"])
        with self.reported(text):
            await self.say(self.channel, self.host, text)

    async def _play_as(self, words: List[str]) -> None:
        """A `!as` line: who types and where, and the test hooks (a restart,
        idle hours, waiting). On Discord a view is the channel's binding."""
        what, rest = (words[0].lower() if words else ""), words[1:]
        if what in ("host", "owner"):
            self.user_name = None
        elif what == "player":
            self.user_name = next((w for w in rest if "=" not in w), "player")
            held = [r for w in rest if w.startswith("roles=")
                    for r in w[len("roles="):].split(",")]
            self.user.roles = [r for r in self.guild.roles
                               if r.name == "@everyone" or r.name in held]
        elif what == "channel" and rest:
            self.channel_name = rest[0]
        elif what == "server":
            self.guild = self._guild(rest[0] if rest else LOCAL_WORKSPACE)
        elif what == "servername" and rest:
            self.guild.name = " ".join(rest)
        elif what == "view":
            team = rest[0] if rest else "omniscient"
            if team.lower() in ("clear", "all", "full"):
                team = "omniscient"
            with self.reported("binding the view"):
                await self.say(self.channel, self.host,
                               f"!match bind pov={team}")
        elif what == "restart":
            reload_workspaces(self.workspaces)
            # The boards and buttons of the last run are dead messages.
            adapter._boards.clear()
            adapter._roster_boards.clear()
            for guild in self.guilds.values():
                for channel in guild.channels.values():
                    for msg in channel.messages:
                        msg.view = None
            self.boarded.clear()
            await self._ready()
        elif what in ("idle", "wait", "crash"):
            ctx = run_scenarios._Ctx()
            ctx.guild_key = str(self.guild.id)
            await vtt_commands.registry.run("as", words, ctx, self.mgr)

    # Buttons and menus.
    @staticmethod
    def _clickable(channel: FakeChannel) -> List[FakeMessage]:
        return [m for m in channel.messages
                if m.view is not None and not m.view.is_finished()
                and any(not i.disabled for i in m.view.children)]

    async def _maybe_click(self) -> None:
        """Press something: mostly what is newest where the commands are
        typed, else in any channel (the boards)."""
        messages = self._clickable(self.channel)[-3:]
        if not messages or self.rnd.random() < 0.2:
            messages = [m for c in self.guild.channels.values()
                        for m in self._clickable(c)]
        if not messages or self.rnd.random() >= CLICKS:
            return
        message = self.rnd.choice(messages)
        item = self.rnd.choice([i for i in message.view.children
                                if not i.disabled])
        user = self.rnd.choice([self.host, self.user])
        fault = self.rnd.random()
        await self._click(user, message, item, late=fault < LATE_CLICKS,
                          twice=fault > 1 - DOUBLE_CLICKS)

    async def _answer(self, pick: str) -> None:
        """A `?pick` / `?choose` line: press what it names on the newest
        message holding it."""
        wanted = {pick, "No" if pick == "no" else
                  "Cancel" if pick.lower() == "cancel" else pick}
        for message in reversed(self._clickable(self.channel)):
            view = message.view
            if isinstance(view, adapter._ChoiceView) \
                    and view._need.kind in ("many", "split") \
                    and pick.lower() != "cancel":
                return await self._answer_several(message, view, pick)
            for item in message.view.children:
                if isinstance(item, discord.ui.Select):
                    value = next((o.value for o in item.options
                                  if o.label == pick), None)
                    if value is not None:
                        return await self._click(self.user, message, item,
                                                 value=value)
                elif item.label in wanted or item.label == "Choose" \
                        or item.label.startswith("Enter a number"):
                    return await self._click(self.user, message, item,
                                             value=pick)

    async def _save(self, text: str) -> None:
        """A `?save <text>` line: open the newest `!edit` form and submit
        it with that text."""
        for message in reversed(self._clickable(self.channel)):
            if isinstance(message.view, adapter._EditView):
                return await self._click(self.user, message,
                                         message.view.children[0],
                                         value=text)

    async def _answer_several(self, message: FakeMessage, view,
                              pick: str) -> None:
        """A `?choose a,b` / `?choose a:3,b:2` line on the menu or the form
        of a choice of several, page by page."""
        need = view._need
        try:
            value = need.read(pick)
        except ValueError:
            return await self._click(self.user, message, view.children[0])
        names = [str(o) for o in need.options]
        given = ([value.get(o, 0) for o in names] if need.kind == "split"
                 else [sum(str(v) == o for v in value) for o in names])
        gathers, per = view._gathers(), view._per_page()

        def button(label: str):
            return next((b for b in view.children
                         if getattr(b, "label", None) == label), None)
        if not gathers and not any(given) and button("None"):
            return await self._click(self.user, message, button("None"))
        for start in range(0, len(names), per):
            page = given[start:start + per]
            if view._amounts:
                await self._click(self.user, message, view.children[0],
                                  value=[str(n) for n in page])
            else:
                await self._click(
                    self.user, message, view.children[0],
                    value=[str(start + i) for i, n in enumerate(page) if n])
            if gathers and start + per < len(names):
                await self._click(self.user, message, button("▶"))
        if gathers:
            await self._click(self.user, message, button("Confirm"))

    async def _click(self, user, message: FakeMessage, item,
                     value: Any = None, late: bool = False,
                     twice: bool = False) -> None:
        name = getattr(item, "label", None) or "menu"
        typed, self.at = self.at, f"{_short(self.at)} > click [{name}]" \
            + (" too late" if late else " twice" if twice else "")
        self.stats["clicks"] += 1
        values = []
        if isinstance(item, discord.ui.Select):
            known = [o.value for o in item.options]
            if isinstance(value, list):
                values = value
            elif value in known:
                values = [value]
            else:
                values = self.rnd.sample(known, self.rnd.randint(
                    item.min_values, item.max_values))
            item._values = values
        click = FakeClick(user, message, values, late)
        before = self._matches_now() if late else None
        ran = _commands_run
        view = message.view
        with self.reported("the click"):
            presses = [item.callback(click)]
            if twice:
                presses.append(item.callback(FakeClick(user, message, values)))
            for result in await asyncio.gather(*presses,
                                               return_exceptions=True):
                if isinstance(result, Exception):
                    raise result
            if twice and isinstance(view, ONE_ANSWER) \
                    and _commands_run > ran + 1:
                self.report(f"a double click ran {_commands_run - ran} "
                            f"commands")
            if late:
                if self._matches_now() != before:
                    self.report("a click Discord no longer took an answer "
                                "for changed a match")
                if view.is_finished() or getattr(view, "_answered", False):
                    self.report("a click Discord no longer took an answer "
                                "for used the buttons up")
            elif not click.response.is_done():
                self.report("the click was never answered")
            if click.form is not None:
                await self._fill(user, message, click.form, value)
            for reply in click.replies:
                # A private menu: only the clicker sees it, and uses it.
                if reply.view is not None and reply.view.children:
                    await self._click(user, reply, reply.view.children[0],
                                      value)
        await self._check_boards()
        self.at = typed

    async def _fill(self, user, message: FakeMessage, form,
                    value: Any) -> None:
        problem = _form_problem(form)
        if problem:
            self.report(f"a form Discord refuses: {problem}")
        for i, field in enumerate(form.children):
            texts = ["1", "x", "3", "99999"]
            if field.style is discord.TextStyle.paragraph:
                # A stored text (`!edit`): as it is, changed, broken, gone.
                texts = [field.default or "", (field.default or "") + "\n1",
                         "x = (", ""]
            field._value = (value[i] if isinstance(value, list) else
                            value or self.rnd.choice(texts))
        sent = FakeClick(user, message)
        await form.on_submit(sent)
        if not sent.response.is_done():
            self.report("the form was never answered")

    async def _run_out(self) -> None:
        """Half the buttons with a time limit reach it."""
        for guild in self.guilds.values():
            for channel in guild.channels.values():
                for message in list(channel.messages):
                    view = message.view
                    if view is None or view.timeout is None \
                            or view.is_finished() or self.rnd.random() < 0.5:
                        continue
                    with self.reported(f"{type(view).__name__}.on_timeout"):
                        await view.on_timeout()
                    view.stop()

    def _matches_now(self) -> Dict[str, str]:
        """Every match of the server as text, its cameras left out."""
        out = {}
        for mid, m in self.mgr.matches.items():
            state = dict(m.to_dict(include_history=False))
            for camera in ("channel_views", "channel_follow"):
                state.pop(camera, None)
            out[mid] = state_text(state)
        return out

    # The boards.
    async def _check_boards(self) -> None:
        """Every board on screen against one drawn now."""
        for guild in self.guilds.values():
            mgr = self.workspaces.peek(str(guild.id))
            if mgr is None:
                continue
            for key, entry in list(adapter._boards.items()):
                if entry["workspace"] == mgr.guild_key:
                    await self._check_board(
                        mgr, key, "map", entry["match_id"],
                        [entry["message"]], lambda m, n: [None])
            for (key, kind), entry in list(adapter._roster_boards.items()):
                if entry["workspace"] == mgr.guild_key:
                    await self._check_board(
                        mgr, key, kind, entry["match_id"], entry["messages"],
                        lambda m, n: adapter._roster_contents(
                            mgr, m, key, kind, n))

    async def _check_board(self, mgr, key: str, kind: str, mid: str,
                           messages: List[FakeMessage], contents) -> None:
        """One board: `contents` gives the text each message should show,
        None where the map is drawn."""
        self.stats["boards"] += 1
        m = mgr.matches.get(mid)
        if m is None:
            return self.report(f"the {kind} board of `{mid}` stays up, and "
                               f"the match is gone")
        for i, (message, text) in enumerate(
                zip(messages, contents(m, len(messages)))):
            now = _Sketch()
            if text is None:
                await adapter._apply_board(now, m, key, mgr, kind)
            else:
                now.content = text
            if now.shows() != message.shows():
                self.report(f"the {kind} board of `{mid}` is out of date "
                            f"(message {i + 1})")
        for message in messages:
            if message not in message.channel.messages:
                self.report(f"the {kind} board of `{mid}` names a deleted "
                            f"message")


# --- The run ----------------------------------------------------------------

def _play_chunk(chunk: List[Tuple[int, List[str]]], seed: int,
                images: bool) -> Tuple[List[Finding], Dict[str, int]]:
    """A worker's share: each scenario on a table of its own."""
    async def play() -> Tuple[List[Finding], Dict[str, int]]:
        found: List[Finding] = []
        stats: Dict[str, int] = {}
        for num, cmds in chunk:
            # The bot's console lines are no part of the check.
            with contextlib.redirect_stdout(io.StringIO()):
                table = Table(num, cmds, seed, images)
                await table.play()
            found += table.found
            for k, n in table.stats.items():
                stats[k] = stats.get(k, 0) + n
        return found, stats
    return asyncio.run(play())


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Play test_sequences.txt through the Discord adapter on "
                    "a fake Discord server.")
    ap.add_argument("numbers", nargs="*", type=int,
                    help="scenario numbers (default: all)")
    ap.add_argument("--seed", type=int, default=1,
                    help="picks the clicks, refused posts and overlaps")
    ap.add_argument("--every", type=int, default=1, metavar="N",
                    help="only each Nth scenario")
    ap.add_argument("--images", action="store_true",
                    help="maps as images (needs Pillow; slow)")
    ap.add_argument("-j", "--jobs", type=int,
                    default=min(8, os.cpu_count() or 1),
                    help="worker processes")
    args = ap.parse_args()
    if args.images:
        try:
            import PIL  # noqa: F401
        except ImportError:
            print("--images needs Pillow: pip install Pillow")
            return 2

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
    found: List[Finding] = []
    stats: Dict[str, int] = {}
    if args.jobs <= 1 or len(chunks) <= 1:
        results = [_play_chunk(c, args.seed, args.images) for c in chunks]
    else:
        with concurrent.futures.ProcessPoolExecutor(args.jobs) as pool:
            results = list(pool.map(
                _play_chunk, chunks, [args.seed] * len(chunks),
                [args.images] * len(chunks)))
    for part, counts in results:
        found += part
        for k, n in counts.items():
            stats[k] = stats.get(k, 0) + n
    for num, at, what in found:
        print(f"[{num}] {at}\n      {what}")
    print(f"{len(scenarios)} scenario(s) on Discord, seed {args.seed}: "
          f"{stats.get('commands', 0)} commands, {stats.get('clicks', 0)} "
          f"clicks, {stats.get('offers', 0)} offers, "
          f"{stats.get('boards', 0)} boards compared, "
          f"{time.time() - start:.0f} s; {len(found)} finding(s).")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
