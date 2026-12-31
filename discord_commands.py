## discord_commands.py (thin Discord adapter)

# discord_commands.py
from typing import Any, List, Dict, Optional, Tuple
import asyncio
import contextlib
import types
import discord
from discord import app_commands
from discord.ext import commands
import completion
from logic import CURRENT_WORKSPACE, MatchManager, Workspaces
import sprite_files
import vtt_commands
from vtt_commands import registry, run_approved_request
import json
import re

#DEBUG_CMDS = True         # console logging
DEBUG_CMDS = False         # console logging
DEBUG_CMDS_CHAT = False   # set True to also echo minimal info into Discord

def _dbg(ctx, **kv):
    if not DEBUG_CMDS:
        return
    # Safe console log (avoids spamming channels)
    try:
        who = f"g={getattr(getattr(ctx, 'guild', None), 'id', 'DM')} ch={getattr(getattr(ctx, 'channel', None), 'id', '?')}"
        print("[CMDDBG]", who, {k: v for k, v in kv.items()})
    except Exception:
        pass

async def _dbg_chat(ctx, text: str):
    if DEBUG_CMDS_CHAT:
        try:
            await ctx.send(f"DBG: {text}")
        except Exception:
            pass

# Max commands to run from a single paste to avoid accidental spam
BATCH_MAX_LINES = 200

# Discord's message cap (vtt_commands.MESSAGE_LIMIT) and the fence-aware
# splitter (vtt_commands.split_message) live in vtt_commands: the list /
# state boards pack their text with them, and the harness reads those.
from vtt_commands import MESSAGE_LIMIT, split_message

def _strip_prefix(line: str, prefix: str) -> str:
    s = line.lstrip()
    if prefix and s.startswith(prefix):
        s = s[len(prefix):].lstrip()
    return s

def _cut_line(line: str) -> str:
    """A pasted line as a notice quotes it, short enough to post."""
    return line if len(line) <= 300 else line[:299] + "…"


async def _notice(ctx, mgr, text: str) -> None:
    """A reply of the adapter's own (a line that can't be read); one the
    channel refuses is no error (D11)."""
    await DiscordCtxWrapper(ctx, mgr)._post(text)


async def _parse_and_run_single_line(ctx, line: str, mgr, known_roots) -> bool:
    """
    Returns True if it executed something, False if skipped.
    """
    try:
        prefix = getattr(ctx, "prefix", "")
        s = _strip_prefix(line, prefix)

        # If user omitted '!' but started with a known root, allow it.
        # Otherwise, if they included '!', the prefix strip already handled it.
        # After this, s should be "root arg1 arg2 ..."
        parts = vtt_commands.split_command_line(s)
        if not parts:
            #_dbg(ctx, batch_skip="empty_after_strip", line=line)
            return False

        root = parts[0]
        # If the line didn't have '!' and the first token isn't a known root, skip
        if not line.strip().startswith(prefix) and root not in known_roots:
            _dbg(ctx, batch_skip="not_a_root", line=line, first_token=root)
            return False

        args = parts[1:]
        _dbg(ctx, batch_exec_line=line, parsed_root=root, parsed_args=args)
        wrapper = DiscordCtxWrapper(ctx, mgr)
        try:
            await registry.run(root, args, wrapper, mgr)
        finally:
            await wrapper.flush_dropped()
        return True
    except ValueError as e:
        _dbg(ctx, batch_parse_error=str(e), line=line)
        await _notice(ctx, mgr, f"❌ Parse error in line: "
                                f"`{_cut_line(line)}`\n→ {e}")
        return False
    except Exception as e:
        _dbg(ctx, batch_unexpected_error=str(e), line=line)
        await _notice(ctx, mgr, f"❌ Error executing line: "
                                f"`{_cut_line(line)}`\n→ {_cut_line(str(e))}")
        return False


def _is_guild_admin(user) -> bool:
    """True iff `user` is a guild Member holding the Administrator
    permission (server-wide commands, see vtt_commands.ctx_is_admin)."""
    perms = getattr(user, "guild_permissions", None)
    return bool(getattr(perms, "administrator", False))


def _is_bot_owner(user, mgr) -> bool:
    """True iff `user` is among the bot owner ids read at startup (the
    Discord application's owner, or its team's members)."""
    owners = getattr(getattr(mgr, "workspaces", None), "owner_ids", None) or ()
    return str(getattr(user, "id", "")) in owners


# Every server has its own workspace (systems, matches, saves); a DM has no
# server to hold one, so commands there are refused with this reply.
DM_REFUSAL = ("❌ This bot only works in servers: each server keeps its own "
              "game systems, matches and saves. To play alone, create a "
              "server just for yourself (it takes a few seconds) and invite "
              "the bot there.")


def _role_ids(member) -> tuple:
    """A guild member's role ids, as text (none for a non-member)."""
    return tuple(str(r.id) for r in (getattr(member, "roles", None) or ())
                 if getattr(r, "id", None) is not None)


def _role_text(role) -> str:
    """A role as listings show it: its current name, with one `@`."""
    name = str(getattr(role, "name", ""))
    return f"**{name}**" if name.startswith("@") else f"**@{name}**"


# Channels (and reasons) the console already named as unpostable (D11).
_UNPOSTABLE_NOTED: set = set()


class DiscordCtxWrapper:
    # Discord renders ANSI colors inside ```ansi code blocks, so the
    # colorized map renderer is enabled for this surface.
    supports_color = True
    # Users are numeric ids: a typed name in `!host add` / `user=` can
    # never match one, so those commands want a mention or an id.
    numeric_user_ids = True
    # Discord messages are narrow, so the map viewport engages in 'auto'
    # mode on large maps (pan with `!map pan` / the arrow buttons).
    viewport_capable = True
    # Discord's message cap; the map reply drops its coordinate rulers rather
    # than split a map across two messages.
    message_limit = MESSAGE_LIMIT

    def __init__(self, ctx, mgr=None):
        self._ctx = ctx
        self._mgr = mgr
        gid = getattr(ctx.guild, "id", "DM")
        self.channel_key = f"{gid}:{ctx.channel.id}"
        # Identity comes from the message author. user_id is the stable
        # Discord snowflake (as a string); user_name is for display.
        author = getattr(ctx, "author", None)
        self.user_id = str(getattr(author, "id", "")) or "unknown"
        self.user_name = (
            getattr(author, "display_name", None)
            or getattr(author, "name", None)
            or self.user_id
        )
        # Real Discord authors are fixed — identity can't be reassigned
        # mid-session the way the CLI's stand-in can.
        self.cli_mutable = False
        # Server-wide commands (!system edits, !store, !run, ...) need the
        # guild Administrator permission — see vtt_commands.ctx_is_admin.
        self.is_admin = _is_guild_admin(author)
        self.is_bot_owner = _is_bot_owner(author, mgr)
        # The author's roles (#190: `!server perms` capabilities, `!host
        # access ... role=` overrides), by id.
        self.role_ids = _role_ids(author)
        self._guild = getattr(ctx, "guild", None)
        self._sent = 0
        self._dropped = 0
        # Every reply of the command, whole (W14: a cut one is attached).
        self._output: List[str] = []

    def resolve_role(self, text: str) -> tuple:
        """A role a command names (`!server perms`, `!host access ...
        role=`): a mention, an id or a name (any case). (id, label)."""
        guild = self._guild
        roles = list(getattr(guild, "roles", None) or ())
        t = text.strip()
        if t.lower() in ("@everyone", "everyone"):
            # Discord names that role `@everyone` (L46).
            found = [r for r in roles if r.name == "@everyone"]
            if found:
                return str(found[0].id), _role_text(found[0])
        if t.startswith("<@&") and t.endswith(">"):
            t = t[3:-1]
        if t.isdigit():
            for r in roles:
                if str(r.id) == t:
                    return str(r.id), _role_text(r)
            raise vtt_commands.VTTError(
                f"This server has no role with id `{t}`.")
        name = t[1:] if t.startswith("@") else t
        found = [r for r in roles if r.name.lower() == name.lower()]
        if not found:
            # A grant takes one role per word, so `Game Masters` unquoted
            # arrives as `Game` (L48).
            longer = [r.name for r in roles
                      if r.name.lower().startswith(name.lower() + " ")]
            hint = (f" Did you mean `\"{longer[0]}\"`? Quote a role name "
                    f"that contains spaces." if longer else "")
            raise vtt_commands.VTTError(
                f"This server has no role named `{name}` (mention it, give "
                f"its id, or quote a name with spaces).{hint}")
        if len(found) > 1:
            raise vtt_commands.VTTError(
                f"{len(found)} roles are named `{name}`: mention the one you "
                f"mean, or give its id.")
        return str(found[0].id), _role_text(found[0])

    async def member_authority(self, user_id: str):
        """A member's authority now, for a held command's resume (G8):
        (administrator, role ids), (False, ()) for someone no longer on the
        server, None when Discord can't say (the recorded authority holds
        then)."""
        guild = self._guild
        if guild is None or not str(user_id).isdigit():
            return None
        member = guild.get_member(int(user_id))
        if member is None:
            try:
                member = await guild.fetch_member(int(user_id))
            except discord.NotFound:
                return (False, ())
            except Exception:
                return None
        return (_is_guild_admin(member), _role_ids(member))

    def role_name(self, rid: str):
        """Role `rid` as listings show it, None when the server no longer
        has it."""
        for r in (getattr(self._guild, "roles", None) or ()):
            if str(r.id) == str(rid):
                return _role_text(r)
        return None

    def _rule_value(self, rule: str, default: Any) -> Any:
        """A rule of this channel's match (else of the server's default
        system)."""
        mgr = self._mgr
        try:
            mid = mgr.get_active_for_channel(self.channel_key) if mgr else None
            m = mgr.matches.get(mid) if mid else None
            if m is not None:
                return m.rules.get(rule, default)
            s = mgr.systems.get(mgr.default_system_name) if mgr else None
            if s is not None:
                return mgr.system_value(s, rule)
        except Exception:
            pass
        return default

    def _reply_cap(self, rule: str = "reply_message_cap",
                   default: int = 8) -> int:
        """A message-cap rule of this channel's match (else of the server's
        default system)."""
        try:
            return max(1, int(self._rule_value(rule, default)))
        except (TypeError, ValueError):
            return default

    def _cut_file(self, text: str, name: str):
        """(a discord.File of `text`, "") for a cut reply or command
        (cut_output_attachment, W14), else (None, why not: "" when the
        rule is off)."""
        if not bool(self._rule_value("cut_output_attachment", True)):
            return None, ""
        return self._text_file(text, name)

    def _text_file(self, text: str, name: str):
        """(a discord.File of `text`, "") or (None, why not). The file lives
        on Discord only; it is counted against the server's storage limit
        when posted, and must fit the upload size Discord allows in this
        server."""
        import io
        from storage import storage_of, fmt_bytes
        data = re.sub(r"\x1b\[[0-9;]*m", "", text).encode("utf-8")
        cap = getattr(self._guild, "filesize_limit", None) or 10 * 1024 * 1024
        if len(data) > cap:
            return None, (f" The whole output ({fmt_bytes(len(data))}) is "
                          f"past the {fmt_bytes(cap)} Discord takes here, "
                          f"so it isn't attached.")
        st = storage_of(self._mgr)
        key = getattr(self._mgr, "guild_key", None)
        if st is not None and key and st._over_limit(key, len(data)):
            return None, (" The whole output isn't attached: this server's "
                          "storage limit is reached (`!server storage`).")
        return discord.File(io.BytesIO(data), filename=name), ""

    def _channel_of(self, channel_key: str):
        """The channel of this server `channel_key` names, or None."""
        try:
            gid, cid = str(channel_key).split(":", 1)
            return (self._guild.get_channel(int(cid))
                    if self._guild is not None
                    and str(getattr(self._guild, "id", "")) == gid
                    else None)
        except (ValueError, AttributeError):
            return None

    async def post_to_channel(self, channel_key: str, text: str):
        """Post `text` to another channel of this server (R5: a reaction
        window shown to the channels bound to a team that may react). A
        channel the bot can't find or post in is skipped with one console
        line, as a reply is (D11)."""
        try:
            gid, cid = str(channel_key).split(":", 1)
            channel = (self._guild.get_channel(int(cid))
                       if self._guild is not None
                       and str(getattr(self._guild, "id", "")) == gid
                       else None)
        except (ValueError, AttributeError):
            channel = None
        if channel is None:
            return None
        for chunk in split_message(text):
            if not chunk.strip():
                continue
            try:
                await channel.send(chunk)
            except discord.HTTPException as ex:
                key = (channel_key, type(ex).__name__,
                       getattr(ex, "code", None))
                if key not in _UNPOSTABLE_NOTED:
                    _UNPOSTABLE_NOTED.add(key)
                    print(f"[discord] channel {channel_key}: a reaction "
                          f"window couldn't be posted there ({ex}).")
                return None

    async def _post(self, *args, **kwargs):
        """Post one message (D11). A channel where the bot can't post
        (Missing Permissions) or a post Discord refuses is no crash: the
        command keeps what it did, and the console names the channel and
        the reason once per channel and reason."""
        try:
            return await self._ctx.send(*args, **kwargs)
        except discord.HTTPException as ex:
            key = (self.channel_key, type(ex).__name__,
                   getattr(ex, "code", None))
            if key not in _UNPOSTABLE_NOTED:
                _UNPOSTABLE_NOTED.add(key)
                what = ("the bot can't post there (it lacks Send Messages "
                        "or View Channel)" if isinstance(ex, discord.Forbidden)
                        else f"Discord refused the post ({ex})")
                print(f"[discord] channel {self.channel_key}: {what}; "
                      f"commands there still run, their replies are lost.")
            return None

    async def send(self, message: str):
        # Split over-long output at line boundaries so we never trip
        # Discord's content-length cap (see split_message). Discord also
        # rejects an EMPTY / whitespace-only message (API error 50006), so a
        # handler whose output happened to be empty must not crash the send.
        # One reply takes at most reply_message_cap messages: the server's
        # command lock is held while they go out.
        message = "" if message is None else str(message)
        self._output.append(message)
        chunks = [c for c in split_message(message) if c.strip()]
        cap = self._reply_cap()
        cut_file = None
        if len(chunks) > cap:
            cut = sum(len(c) for c in chunks[cap:])
            cut_file, why = self._cut_file(message, "reply.txt")
            chunks = chunks[:cap] + [
                f"✂️ … {cut} more characters left out (reply_message_cap "
                f"{cap})" + (": the whole reply is attached." if cut_file
                             else ": narrow the command (a viewport, a page, "
                                  "fewer dice; for rules and help, `!help "
                                  "rule <rule>` or `!help find <words>`)."
                             + why)]
        # And one command at most command_message_cap messages in all (a
        # sweep, batch or macro posts one reply per line): the rest are
        # counted and named in one note, sent once the command ends.
        total = self._reply_cap("command_message_cap", 20)
        for i, chunk in enumerate(chunks):
            if self._sent >= total:
                self._dropped += 1
                continue
            self._sent += 1
            if cut_file is not None and i == len(chunks) - 1:
                await self._post(chunk, file=cut_file)
            else:
                await self._post(chunk)

    async def flush_dropped(self) -> None:
        """The note for the messages command_message_cap left out, with
        the command's whole output attached (cut_output_attachment, W14)."""
        output, self._output = self._output, []
        if self._dropped:
            n, self._dropped = self._dropped, 0
            cap = self._reply_cap("command_message_cap", 20)
            file, why = self._cut_file("\n\n".join(output), "output.txt")
            note = (f"✂️ … {n} more message(s) of this command left out "
                    f"(command_message_cap {cap})"
                    + (": its whole output is attached." if file
                       else "." + why))
            if file is not None:
                await self._post(note, file=file)
            else:
                await self._post(note)

    async def set_autoupdate(self, m, on: bool) -> str:
        """Turn this channel's self-refreshing map board on/off. Posts the
        board message (with pan buttons when the viewport is engaged) and
        registers it for post-command refresh; returns a status line. Called
        by the `!map autoupdate` handler via getattr (Discord-only — other
        surfaces lack this method and report the feature as unavailable)."""
        if not on:
            _boards.pop(self.channel_key, None)
            return "🗺️ Auto-update board OFF for this channel."
        msg, engaged, kind = await _post_board(
            self._ctx.send, m, self.channel_key, self._mgr)
        if msg is None:
            return "❌ The map board couldn't be posted here."
        old = _boards.get(self.channel_key)
        if old is not None:
            # A board turned on again replaces the old one, as a roster
            # board does: its arrows and its picture go.
            try:
                await old["message"].edit(
                    content="🗺️ This map board was replaced by the one below.",
                    attachments=[], view=None)
            except Exception:
                pass
        _boards[self.channel_key] = {"message": msg, "match_id": m.id,
                                     "rules": _rules_mark(m),
                                     "workspace": getattr(self._mgr, "guild_key", None)}
        self._watch_changes()
        return (f"🗺️ Auto-update {kind} board ON — this message refreshes on "
                "every change" + (" (use the arrows to pan)." if engaged else "."))

    def _watch_changes(self) -> None:
        """Keep the matches changed from now on (persist_workspace), for
        the next board refresh."""
        if getattr(self._mgr, "matches_to_redraw", None) is None:
            self._mgr.matches_to_redraw = set()

    async def set_roster_autoupdate(self, m, kind: str, on: bool,
                                    slots: int) -> str:
        """Turn this channel's `!list` / `!state` board on (posting `slots`
        messages, the text from the top, the rest reserved) or off. Called
        by `!list|state autoupdate` via getattr (Discord-only)."""
        key = (self.channel_key, kind)
        old = _roster_boards.pop(key, None)
        if not on:
            if old is None:
                return f"📋 This channel has no {kind} board."
            return (f"📋 Auto-update {kind} board OFF for this channel (its "
                    f"messages stay as they were).")
        if old is not None:
            # A board turned on again replaces the old one: its messages go.
            await _clear_roster_messages(
                old, f"📋 This {kind} board was replaced by the one below.")
        contents = _roster_contents(self._mgr, m, self.channel_key, kind,
                                    slots)
        msgs = await _post_roster(self._post, contents)
        if msgs is None:
            return f"❌ The {kind} board couldn't post its messages here."
        entry = {"messages": msgs, "kind": kind, "match_id": m.id,
                 "workspace": getattr(self._mgr, "guild_key", None),
                 "shown": [c if c is not None else _MAP_SLOT
                           for c in contents]}
        entry["rules"] = _rules_mark(m)
        _roster_boards[key] = entry
        self._watch_changes()
        if kind == "state":
            # The map message: drawn (and given its buttons) as a map board.
            await _apply_roster_board(entry, m, self.channel_key, self._mgr)
        filler = vtt_commands.autoupdate_filler(m, kind)
        used = sum(1 for c in contents if c != filler)
        return (f"📋 Auto-update {kind} board ON — {slots} message(s) "
                f"reserved above ({used} in use); they refresh on every "
                f"change.")

    async def retire_server_boards(self, mgr) -> None:
        """Stop every auto-update board of this server (`!server wipe`: the
        matches they show are gone)."""
        key = getattr(mgr, "guild_key", None)
        for ck, entry in list(_boards.items()):
            if entry.get("workspace") == key:
                await _retire_board(ck, entry, entry.get("match_id", "?"))
        for rk, entry in list(_roster_boards.items()):
            if entry.get("workspace") == key:
                await _retire_roster_board(rk, entry,
                                           entry.get("match_id", "?"))

    async def post_scene_image(self, m, pov, highlights=None,
                               hidden=None, coords=None, legend=None,
                               mp=None) -> str:
        """Render the match's graphics scene to a PNG and post it as an
        attachment. Called by `!map image` via getattr (Discord-only — other
        surfaces lack this method). Respects the resolved POV + the channel's
        viewport window; returns a short status line (the image is the
        payload). Reports a clean message if Pillow isn't installed."""
        try:
            from sprite_render import scene_for_png, render_scene_png
        except Exception:
            return ("❌ Graphics rendering needs Pillow on the bot host "
                    "(`pip install Pillow`).")
        mode = str(m.rules.get("viewport_mode", "auto"))
        enabled = mode != "off"
        mp = mp or m.channel_map(self.channel_key, pov)
        viewport = m.resolve_viewport(self.channel_key, enabled=enabled,
                                      mp=mp, pov=pov)
        try:
            # Build the scene HERE (it reads the match) and only draw pixels
            # in the worker thread — see sprite_render.scene_for_png.
            scene, cell = scene_for_png(m, pov_team=pov, viewport=viewport,
                                        highlights=highlights,
                                        hidden_layers=hidden, coords=coords,
                                        legend=(m.map_legend_enabled
                                                if legend is None else legend),
                                        mp=mp, describe=True)
            data = await asyncio.to_thread(
                render_scene_png, scene, _get_sprite_loader(self._mgr), cell)
        except RuntimeError as e:
            return f"❌ {e}"
        except Exception as e:
            return f"❌ Could not render the scene image: {e}"
        import io
        try:
            await self._ctx.send(
                file=discord.File(io.BytesIO(data), filename=f"{m.id}.png",
                                  description=scene.get("description")))
        except Exception as e:
            return f"❌ Could not post the image: {e}"
        # The attachment is the reply, plus a render note (looks past
        # look_condition_reads, #264).
        return "\n".join(scene.get("notes") or [])

    async def post_picture(self, img, name: str, text: str) -> None:
        """`!sprite show`: a picture of the server with its text."""
        import io
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        self._output.append(text)
        await self._post(text, file=discord.File(
            buf, filename=f"{name}.png", description=f"Picture {name}"))

    async def post_text_file(self, head: str, name: str, text: str) -> None:
        """`!system info <system> full`: a long text as an attached file,
        one message of command_message_cap's."""
        file, why = self._text_file(text, name)
        if file is None:
            return await self.send(vtt_commands.Refusal(f"❌{why}"))
        self._output.append(f"{head}\n{text}")
        if self._sent >= self._reply_cap("command_message_cap", 20):
            self._dropped += 1
            return
        self._sent += 1
        await self._post(f"{head}.", file=file)

    def in_channel(self, channel_key: str):
        """This caller's adapter on another channel of the server (#708: an
        approved command's replies go where it was asked), None when the
        bot can't find it."""
        channel = self._channel_of(channel_key)
        if channel is None:
            return None
        there = DiscordCtxWrapper.__new__(type(self))
        there.__dict__.update(self.__dict__)
        there._ctx, there.channel_key = channel, channel_key
        there._sent, there._dropped, there._output = 0, 0, []
        return there

    async def send_approval(self, req: dict,
                            channel_key: Optional[str] = None) -> bool:
        """Post an approval request with clickable Approve/Deny buttons,
        here or in the GM channel `channel_key` (#708); whether it was
        posted. Falls back to a plain text prompt if the discord UI
        components aren't available. Called by the dispatcher when a
        non-host's command is queued (see CommandRegistry.run)."""
        if channel_key is not None and channel_key != self.channel_key:
            there = self.in_channel(channel_key)
            return there is not None and await there.send_approval(req)
        cmd = _shown_cmd(req["name"], vtt_commands.kept_words(req["args"], req))
        text = (
            f"🕓 **{req['user_name']}** requests `{cmd}`"
            f"{req.get('note') or ''} "
            f"(id `{req['id']}`). A host can approve or deny."
        )
        m = self._mgr.matches.get(req.get("match_id")) if self._mgr else None
        limit = m.request_expiry() if m is not None else None
        if limit is not None:
            text += f" It expires in {vtt_commands._span_text(limit)}."
        try:
            # The buttons last as long as the request (#135), else 10 min.
            view = _ApprovalView(req, self._mgr, self.channel_key,
                                 timeout=float(limit) if limit else 600.0)
            view.message = await self._ctx.send(text, view=view)
            return True
        except Exception:
            # No UI support (older discord.py) — text prompt + commands.
            return await self._post(
                text + f"\nUse `!approve {req['id']}` or `!deny {req['id']}`."
            ) is not None

    async def offer_confirm(self, m, question: str, name: str,
                            args: list, stamp=None) -> None:
        """A yes / no question a command asks (an `!undo` that would change
        nothing offers the step past it): the question with Yes / No
        buttons; Yes runs `!<name> <args>` as the clicker. `stamp` is the
        match's turns_elapsed when asked: a Yes after a turn has passed
        runs nothing (the offered count is relative to that turn)."""
        try:
            view = _ConfirmView(m.id, self.user_id, name, args, self._mgr,
                                stamp=stamp)
            view.message = await self._ctx.send(question, view=view)
        except Exception:
            await self._post(question + f" Type `{_shown_cmd(name, args)}` "
                                        f"to do it.")

    async def offer_suggestions(self, question: str, name: str,
                                choices: list) -> None:
        """W20: a near-miss name's corrected commands as buttons (one per
        name, then No); a click by the person who typed the command runs
        that command as if typed."""
        try:
            view = _SuggestView(
                self.user_id, name, choices, self._mgr,
                mid=self._mgr.get_active_for_channel(self.channel_key)
                if self._mgr else None)
            view.message = await self._ctx.send(question, view=view)
        except Exception:
            await self._post(question)

    async def offer_choice(self, m, need, name: str, args: list,
                           private: bool,
                           approval: Optional[dict] = None) -> None:
        """#633: a choose() (or one of its family) the action asked without
        an answer (`need`, the ChoiceNeeded): its options as a select menu,
        one that takes several picks for choose_many (#692), a number range
        or an amount to share out (#719) as a button opening a form, with
        Cancel; a pick by the person who used the action or a host runs the
        command again with the answer added, as a typed command. A private_choice action posts only a button its
        user opens (Discord shows the menu to them alone). The menu lives
        as long as an approval request (pending_request_expiry_seconds)."""
        limit = m.request_expiry() if hasattr(m, "request_expiry") else None
        timeout = float(limit) if limit else None
        # The post holds the prompt cut to fit one message (a prompt near
        # 2000 characters lost its menu and the fallback alike).
        prompt = need.prompt
        if len(prompt) > 1500:
            prompt = prompt[:1499] + "…"
        # L130: an approved request's menu is the requester's, posted in
        # the channel they asked from.
        asker = str((approval or {}).get("user") or self.user_id)
        send = self._ctx.send
        where = (approval or {}).get("channel_key")
        if where and where != self.channel_key:
            target = self._channel_of(where)
            if target is not None:
                send = target.send
        try:
            view = _ChoiceView(m.id, asker, need, prompt,
                               name, args, self._mgr, timeout=timeout,
                               approval=approval)
            if private:
                opener = _PrivateChoiceView(view, asker, timeout=timeout)
                opener.message = await send(
                    f"🔒 {prompt}: the choice is for the person who used "
                    f"the action.", view=opener)
                return
            view.message = await send(view.text(), view=view)
        except Exception:
            await self._post(f"🔽 {prompt}: type the command again with "
                             f"`answer=<choice>`.")

    async def offer_actions(self, m, eid: str, names: list) -> None:
        """#633: a button per action of `eid` that takes no target and can
        be used now (`!action list`); a click runs `!action <eid> <name>`
        as the clicker, through the gate like a typed command."""
        try:
            view = _ActionButtonsView(m.id, eid, names, self._mgr)
            view.message = await self._ctx.send("▶", view=view)
        except Exception:
            pass

    # What a form's text field holds (Discord's own limit).
    editor_limit = 4000

    async def offer_editor(self, form) -> None:
        """#735: an Edit button that opens the text in a form (Discord opens
        one only from a click); saving runs `!edit` as the person who
        asked."""
        said = (f"✏️ {form.title}: your text is kept." if form.problem
                else f"✏️ {form.title}")
        try:
            view = _EditView(
                self._mgr.active_by_channel.get(self.channel_key),
                str(self.user_id), form, self._mgr)
            view.message = await self._ctx.send(said, view=view)
        except Exception:
            await self._post(f"{said}\nThe command that stores it (change "
                             f"the text):\n```\n{form.line()}\n```")

    async def offer_resume(self, m, entry: dict):
        """A host's command held on a paused match (pause_affects_hosts):
        ask to unpause, with Resume & run / Cancel buttons. Called by the
        dispatcher (CommandRegistry._hold_command)."""
        cmd = _shown_cmd(entry["name"], vtt_commands.kept_words(entry["args"], entry))
        n = len(m.held_commands)
        text = (f"⏸ **{m.name}** is paused — `{cmd}` is held"
                + (f" ({n} commands waiting)" if n > 1 else "")
                + ". Resume the match to run it?")
        try:
            view = _ResumeView(m.id, entry, self._mgr)
            view.message = await self._ctx.send(text, view=view)
        except Exception:
            await self._post(
                text + " `!match resume` runs it; `!match resume drop` "
                       "discards held commands.")


def _shown_cmd(name: str, args: list) -> str:
    """A command as a prompt shows it, cut to fit one Discord message
    (2000 characters, the prompt's own text included): a near-limit command
    queued a request whose prompt Discord refused."""
    cmd = "!" + name + (" " + " ".join(args) if args else "")
    return cmd if len(cmd) <= 1500 else cmd[:1499] + "…"


def _live_mgr(mgr):
    """The manager the server runs on now: a menu without a time limit may
    outlive the one it was posted under (an idle server leaves memory and
    is read from disk on its next use, #197), and what a click changed on
    the old one was never saved."""
    ws = getattr(mgr, "workspaces", None)
    key = getattr(mgr, "guild_key", None)
    return ws.get(key) if ws is not None and key is not None else mgr


class _InteractionCtx(DiscordCtxWrapper):
    """ReplyContext built from a button-click interaction, so an approved
    command runs with the CLICKER's identity (a host) against the
    interaction's channel. It is the typed commands' adapter on the
    interaction's channel, so a command run from Approve / Resume keeps the
    Discord surface: image maps, auto-update boards, the message limit,
    approval and resume prompts."""

    def __init__(self, interaction, mgr=None):
        guild = getattr(interaction, "guild", None)
        gid = getattr(guild, "id", "DM")
        self._mgr = mgr
        # channel.send takes what a command context's send takes (content,
        # file=, view=), so the wrapper's hooks post through it.
        self._ctx = interaction.channel
        self.channel_key = f"{gid}:{interaction.channel_id}"
        user = interaction.user
        self.is_admin = _is_guild_admin(user)
        self.is_bot_owner = _is_bot_owner(user, mgr)
        self.role_ids = _role_ids(user)
        self._guild = guild
        self.user_id = str(getattr(user, "id", "")) or "unknown"
        self.user_name = (
            getattr(user, "display_name", None)
            or getattr(user, "name", None)
            or self.user_id
        )
        self.cli_mutable = False
        self._sent = 0
        self._dropped = 0
        # Every reply of the command, whole (W14: a cut one is attached).
        self._output: List[str] = []


async def _ack_click(interaction, what: str) -> bool:
    """Answer a button click at once (D12): Discord refuses an interaction
    answered more than 3 seconds after the click, and a click that waited
    (the bot busy with another server's command) used to take its request
    out of the queue first, so an approved command never ran. On a refusal
    nothing is changed: the request (or held command) stays, and one
    console line says so in place of a traceback."""
    try:
        await interaction.response.defer()
        return True
    except discord.NotFound:
        print(f"[discord] a `{what}` click reached the bot after Discord's "
              f"3 seconds; nothing was done (click again, or use the "
              f"command).")
    except discord.HTTPException as ex:
        print(f"[discord] a `{what}` click couldn't be answered ({ex}); "
              f"nothing was done.")
    return False


async def _first_answer(view, interaction) -> bool:
    """Whether this click is the first to answer a question's buttons. A
    double click arrives as two clicks, both answered before the buttons
    are disabled, and each used to run the command (an undo went back
    twice)."""
    if getattr(view, "_answered", False):
        await _click_reply(interaction, "This was already answered.",
                           ephemeral=True)
        return False
    view._answered = True
    return True


async def _click_reply(interaction, text: str, ephemeral: bool = False):
    """A reply to a click, after `_ack_click` answered it (a follow-up),
    or before (the response)."""
    try:
        if interaction.response.is_done():
            await interaction.followup.send(text, ephemeral=ephemeral)
        else:
            await interaction.response.send_message(text,
                                                    ephemeral=ephemeral)
    except discord.HTTPException as ex:
        print(f"[discord] a click's reply couldn't be posted ({ex}).")


class _ApprovalView(discord.ui.View):
    """Approve / Deny buttons for one pending request. Only a host of the
    request's match may resolve it; non-hosts get an ephemeral refusal.
    Approving re-dispatches the original command with host authority via
    the shared registry; denying just drops it. Disables itself once
    resolved (or on timeout)."""

    def __init__(self, req: dict, mgr, channel_key: str, timeout: float = 600.0):
        super().__init__(timeout=timeout)
        self._req = req
        self._mgr = mgr
        self._channel_key = channel_key
        # The posted message, set by send_approval, so on_timeout can edit it.
        self.message = None

    async def on_timeout(self):
        """The buttons stop responding after `timeout`, but they used to stay
        clickable-looking ("This interaction failed" on click). Grey them out
        and say how to resolve the request, which is still queued: the text
        `!approve` / `!deny` commands have no timeout."""
        for child in self.children:
            child.disabled = True
        # The request's own expiry (#135): drop it and say so. Otherwise
        # (no expiry, or a raised one) only the buttons time out.
        m = self._match()
        rid = self._req.get("id")
        expired = (m is not None and m.pending_requests.get(rid) is self._req
                   and m.request_expired(self._req))
        if expired:
            m.pop_pending_request(rid)
        if self.message is None:
            return
        try:
            note = ("⌛ The request expired; nothing ran." if expired
                    else f"⌛ Buttons expired — use `!approve {rid}` or "
                         f"`!deny {rid}`.")
            await self.message.edit(
                content=(self.message.content or "") + "\n" + note,
                view=self)
        except Exception:
            pass

    def _match(self):
        if self._mgr is None:
            return None
        # Resolve against the match the request was QUEUED on (stored on the
        # request), NOT the channel's currently-active match — a host may have
        # switched the active match between queueing and clicking Approve, and
        # request ids are per-match sequential, so the active match could hold a
        # DIFFERENT request with the same id. Fall back to the channel's active
        # match for legacy requests lacking match_id.
        mid = self._req.get("match_id")
        if mid is None:
            mid = self._mgr.active_by_channel.get(self._channel_key)
        return self._mgr.matches.get(mid) if mid is not None else None

    def _pop_own(self, m):
        """Pop THIS view's request, or None if it's already gone. Checked by
        identity, not just id: ids are short per-match counters, so a button
        that outlived its request (resolved via text `!approve`, or a match
        reloaded from disk) must not resolve a DIFFERENT request that now
        holds the same id."""
        rid = self._req.get("id")
        if m is None or m.pending_requests.get(rid) is not self._req:
            return None
        return m.pop_pending_request(rid)

    async def _refuse_expired(self, interaction) -> bool:
        """An expired request (#135) is dropped, and the click says so."""
        m = self._match()
        rid = self._req.get("id")
        if m is None or m.pending_requests.get(rid) is not self._req \
                or not m.request_expired(self._req):
            return False
        m.pop_pending_request(rid)
        await _click_reply(interaction,
            vtt_commands._expired_refusal(m, self._req), ephemeral=True)
        await self._disable(interaction)
        return True

    async def _require_host(self, interaction) -> bool:
        m = self._match()
        ictx = _InteractionCtx(interaction, self._mgr)
        if m is None or not vtt_commands.caller_hosts(ictx, m):
            await _click_reply(interaction,
                "❌ Only a host can resolve this request.", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="Approve", style=discord.ButtonStyle.success)
    async def approve(self, interaction, button):
        if not await _ack_click(interaction, "Approve"):
            return
        if not await self._require_host(interaction):
            return
        if await self._refuse_expired(interaction):
            return
        m = self._match()
        # A command an open reaction window holds: the request stays (the
        # buttons too), to be approved once the window is closed.
        if m is not None and m.pending_requests.get(
                self._req.get("id")) is self._req:
            waits = vtt_commands.approval_waits(m, self._req)
            if waits:
                await _click_reply(interaction, waits,
                                                        ephemeral=True)
                return
        req = self._pop_own(m)
        if req is None:
            await _click_reply(interaction,
                "This request is no longer pending: it was approved, "
                "denied or cancelled, or a `!store load` / restore "
                "dropped it.", ephemeral=True
            )
            return self._finish()
        ictx = _InteractionCtx(interaction, self._mgr)
        cmd = _shown_cmd(req["name"], vtt_commands.kept_words(req["args"], req))
        await ictx.send(
            f"✅ {ictx.user_name} approved `{cmd}` (by {req['user_name']})."
        )
        # Re-dispatch against the request's OWN match and channel, not whatever
        # is active where the button was clicked — and without permanently
        # re-pointing that channel (see vtt_commands.run_approved_request).
        try:
            await run_approved_request(req, ictx, self._mgr)
        finally:
            await ictx.flush_dropped()
        if _boards or _roster_boards:
            await _refresh_boards(
                self._mgr, req.get("match_id") or
                self._mgr.get_active_for_channel(ictx.channel_key))
        await self._disable(interaction)

    @discord.ui.button(label="Deny", style=discord.ButtonStyle.danger)
    async def deny(self, interaction, button):
        if not await _ack_click(interaction, "Deny"):
            return
        if not await self._require_host(interaction):
            return
        if await self._refuse_expired(interaction):
            return
        m = self._match()
        req = self._pop_own(m)
        if req is None:
            await _click_reply(interaction,
                "This request is no longer pending: it was approved, "
                "denied or cancelled, or a `!store load` / restore "
                "dropped it.", ephemeral=True
            )
            return self._finish()
        cmd = _shown_cmd(req["name"], vtt_commands.kept_words(req["args"], req))
        await _click_reply(interaction,
            f"🚫 {interaction.user.display_name} denied `{cmd}` "
            f"(by {req['user_name']})."
        )
        ictx = _InteractionCtx(interaction, self._mgr)
        asked_in = req.get("channel_key")
        if asked_in and asked_in != ictx.channel_key:
            # Denied in the GM channel (#708): the requester's reads it.
            await ictx.post_to_channel(asked_in, vtt_commands._deny_line(
                req, ictx.user_name, ""))
        await self._disable(interaction)

    async def _disable(self, interaction):
        for child in self.children:
            child.disabled = True
        try:
            await interaction.message.edit(view=self)
        except Exception:
            pass
        self._finish()

    def _finish(self):
        self.stop()

class _ResumeView(discord.ui.View):
    """Resume & run / Cancel for one command held on a paused match.
    Resume & run = `!match resume` from the clicker (a host): it unpauses
    and runs EVERY held command in order, this one included. Cancel drops
    only this held command and leaves the match paused."""

    def __init__(self, match_id: str, entry: dict, mgr, timeout: float = 600.0):
        super().__init__(timeout=timeout)
        self._mid = match_id
        self._entry = entry
        self._mgr = mgr
        self.message = None

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True
        if self.message is None:
            return
        try:
            await self.message.edit(
                content=(self.message.content or "")
                + "\n⌛ Buttons expired — use `!match resume` (or `!match "
                  "resume drop`).",
                view=self)
        except Exception:
            pass

    def _match(self):
        return self._mgr.matches.get(self._mid) if self._mgr else None

    async def _require_host(self, interaction) -> bool:
        m = self._match()
        ictx = _InteractionCtx(interaction, self._mgr)
        if m is None or (m.owner is not None
                         and not vtt_commands.caller_hosts(ictx, m)):
            await _click_reply(interaction,
                "❌ Only a host can resume the match.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Resume & run", style=discord.ButtonStyle.success)
    async def resume(self, interaction, button):
        if not await _ack_click(interaction, "Resume & run"):
            return
        if not await self._require_host(interaction):
            return
        m = self._match()
        if m is None or not m.paused:
            await _click_reply(interaction,
                "The match isn't paused any more.", ephemeral=True)
            return await self._disable(interaction)
        ictx = _InteractionCtx(interaction, self._mgr)
        # Point the run at this match even if the clicked channel shows
        # another one, then put the channel back (run_approved_request's rule).
        # A click is not a typed command, so it isn't the clicker's `!again`.
        depth = vtt_commands._RUN_DEPTH.set(1)
        try:
            # The lock before the re-point (see run_approved_request).
            async with vtt_commands.holding_command_lock(self._mgr, ictx):
                with vtt_commands._channel_pointed_at(
                        self._mgr, ictx.channel_key, self._mid):
                    await registry.run("match", ["resume"], ictx, self._mgr)
        finally:
            vtt_commands._RUN_DEPTH.reset(depth)
            await ictx.flush_dropped()
        if _boards or _roster_boards:
            await _refresh_boards(self._mgr, self._mid)
        await self._disable(interaction)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction, button):
        if not await _ack_click(interaction, "Cancel"):
            return
        if not await self._require_host(interaction):
            return
        # By identity: the same text may be held twice. Under the server's
        # lock and saved after, as a command is: the drop used to be lost
        # in a restart, and the command came back held.
        dropped = None
        async with vtt_commands.holding_click_change(
                self._mgr, _InteractionCtx(interaction, self._mgr)):
            m = self._match()
            held = m.held_commands if m is not None else []
            for i, h in enumerate(held):
                if h is self._entry:
                    dropped = held.pop(i)
                    break
        if dropped is not None:
            cmd = _shown_cmd(dropped["name"], dropped["args"])
            await _click_reply(interaction,
                f"🚫 Dropped held `{cmd}`; the match stays paused.")
            return await self._disable(interaction)
        await _click_reply(interaction,
            "That command isn't held any more.", ephemeral=True)
        await self._disable(interaction)

    async def _disable(self, interaction):
        for child in self.children:
            child.disabled = True
        try:
            await interaction.message.edit(view=self)
        except Exception:
            pass
        self.stop()

class _SuggestView(discord.ui.View):
    """W20: "did you mean" buttons under a refusal: one per suggested
    name, then No. Only the person who typed the command may click; a name
    runs the corrected command as a typed one (the gate, the approval
    queue and the journal see it as typed)."""

    def __init__(self, asker: str, name: str, choices: list, mgr,
                 timeout: float = 600.0, mid: Optional[str] = None):
        super().__init__(timeout=timeout)
        self._asker = asker
        self._name = name
        self._mgr = mgr
        # The match the refused command ran on: a pick acts there, whatever
        # the channel shows by then.
        self._mid = mid
        self.message = None
        for label, args in choices:
            btn = discord.ui.Button(label=str(label)[:80],
                                    style=discord.ButtonStyle.primary)
            btn.callback = self._make_pick(list(args))
            self.add_item(btn)
        no = discord.ui.Button(label="No", style=discord.ButtonStyle.secondary)
        no.callback = self._no
        self.add_item(no)

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True
        if self.message is None:
            return
        try:
            await self.message.edit(view=self)
        except Exception:
            pass

    async def _mine(self, interaction) -> bool:
        if str(getattr(interaction.user, "id", "")) != self._asker:
            await _click_reply(interaction, "❌ These suggestions are for "
                               "the person who typed the command.",
                               ephemeral=True)
            return False
        return True

    def _make_pick(self, args: list):
        async def pick(interaction):
            if not await _ack_click(interaction, "suggestion"):
                return
            if not await self._mine(interaction) \
                    or not await _first_answer(self, interaction):
                return
            await self._disable(interaction)
            await _run_as_click(interaction, self._mgr, self._mid,
                                self._name, args)
        return pick

    async def _no(self, interaction):
        if not await _ack_click(interaction, "No"):
            return
        if not await self._mine(interaction) \
                or not await _first_answer(self, interaction):
            return
        await _click_reply(interaction, "Left as it is.", ephemeral=True)
        await self._disable(interaction)

    async def _disable(self, interaction):
        for child in self.children:
            child.disabled = True
        try:
            await interaction.message.edit(view=self)
        except Exception:
            pass
        self.stop()


async def _run_as_click(interaction, mgr, mid: str, name: str,
                        args: list, approval: Optional[dict] = None
                        ) -> None:
    """Run `!<name> <args>` from a click as a typed command by the clicker
    in the interaction's channel (the gate, lock, undo and journal see it
    as typed), then refresh the boards."""
    mgr = _live_mgr(mgr)
    ictx = _InteractionCtx(interaction, mgr)
    if mid is not None and mid not in mgr.matches:
        # L134: the match it was posted for is gone.
        await _click_reply(interaction,
            f"❌ Match `{mid}` no longer exists; this button no longer "
            f"does anything.", ephemeral=True)
        return
    depth = vtt_commands._RUN_DEPTH.set(0)
    # L130: the pick of an approved request's menu runs without a second
    # approval, the approver named beside it.
    ma_token = vtt_commands.MENU_APPROVAL.set(
        dict(approval, name=name, args=list(args)) if approval else None)
    ab_token = (vtt_commands.APPROVED_BY.set(approval.get("by"))
                if approval else None)
    try:
        # L134: it acts on the match it was posted for, whatever the
        # channel shows now, as the undo and resume offers do (the lock
        # before the re-point, see run_approved_request).
        async with vtt_commands.holding_command_lock(mgr, ictx):
            with vtt_commands._channel_pointed_at(
                    mgr, ictx.channel_key, mid):
                await registry.run(name, list(args), ictx, mgr)
    finally:
        if ab_token is not None:
            vtt_commands.APPROVED_BY.reset(ab_token)
        vtt_commands.MENU_APPROVAL.reset(ma_token)
        vtt_commands._RUN_DEPTH.reset(depth)
        await ictx.flush_dropped()
    if _boards or _roster_boards:
        await _refresh_boards(mgr, mid)


class _ChoiceView(discord.ui.View):
    """#633: a choice menu under a refusal asking for one: a select of the
    options, 25 at a time with ◀ / ▶ past that, or a button opening a
    number form; Cancel. The person who used the action or a host of the
    match picks; anyone else gets a refusal only they see. A pick runs the
    command again with the answer added (a late pick runs against the
    board as it is then).

    choose_many (#692) takes its picks in one select, which answers as it
    closes; past one page the picks gather in the post and Confirm sends
    them. choose_split (#719), and a choose_many whose options may be picked
    again, take an amount per option in a form of five fields: up to five
    options answer as the form is sent, more go form by form with
    Confirm."""

    PAGE = 25
    FIELDS = 5          # the inputs a Discord form holds

    def __init__(self, mid: str, asker: str, need, prompt: str,
                 name: str, args: list, mgr, timeout=None,
                 approval: Optional[dict] = None):
        super().__init__(timeout=timeout)
        self._mid, self._asker, self._prompt = mid, asker, prompt
        self._need = need
        # L130: an approved request's menu: its pick runs unasked.
        self._approval = approval
        self._options = [str(o) for o in need.options] \
            if need.options is not None else None
        self._lo, self._hi = need.lo, need.hi
        self._name, self._args, self._mgr = name, list(args), mgr
        self._page = 0
        self._amounts = need.kind == "split" or (need.kind == "many"
                                                 and need.repeat)
        # The picks (0 / 1 each) or amounts gathered so far.
        self._given = [0] * len(self._options or [])
        # Set before the first await of a pick, a number sent or Cancel
        # (L147: two picks, or a Cancel racing a pick, each went through
        # in the two round trips before the menu was disabled).
        self._answered = False
        self.message = None
        self._build()

    def _per_page(self) -> int:
        return self.FIELDS if self._amounts else self.PAGE

    def _gathers(self) -> bool:
        """Whether the answer is put together over several pages and sent
        by Confirm."""
        return self._need.kind in ("many", "split") \
            and len(self._options) > self._per_page()

    def _value(self):
        """What is gathered so far as the answer; ValueError when it
        doesn't do yet."""
        if self._amounts:
            return self._need.read_amounts(self._given)
        return self._need.read([self._need.options[i]
                                for i, n in enumerate(self._given) if n])

    def _ready(self) -> bool:
        try:
            self._value()
            return True
        except ValueError:
            return False

    def text(self) -> str:
        """The post: the prompt, what a choice of several takes, and what
        is picked so far."""
        if self._need.kind not in ("many", "split"):
            return f"🔽 {self._prompt}"
        out = f"🔽 {self._prompt} ({self._need.how_many()})"
        if self._gathers():
            got = [o + (f" ×{n}" if self._amounts else "")
                   for o, n in zip(self._options, self._given) if n]
            line = (f"So far {sum(self._given)} of {self._need.count}: "
                    + (", ".join(got) or "nothing") + ".")
            out += "\n" + (line if len(line) <= 400 else line[:399] + "…")
        return out

    def _build(self) -> None:
        self.clear_items()
        many = self._need.kind == "many" and not self._amounts
        start = self._page * self._per_page()
        if self._amounts:
            chunk = self._options[start:start + self.FIELDS]
            form = discord.ui.Button(
                label=(f"Enter amounts ({start + 1}-{start + len(chunk)})"
                       if self._gathers() else "Enter amounts"),
                style=discord.ButtonStyle.primary)
            form.callback = self._form
            self.add_item(form)
        elif self._options is not None:
            chunk = self._options[start:start + self.PAGE]
            top = min(self._need.count, len(chunk)) if many else 1
            low = (0 if self._gathers() or self._need.up_to
                   else self._need.count) if many else 1
            sel = discord.ui.Select(
                placeholder=self._prompt[:150] or "Choose",
                min_values=low, max_values=top,
                options=[discord.SelectOption(
                    label=o[:100] or "-", value=str(start + i),
                    default=many and self._gathers()
                    and bool(self._given[start + i]))
                    for i, o in enumerate(chunk)])
            sel.callback = self._picked_many if many else self._picked
            self.add_item(sel)
        else:
            num = discord.ui.Button(
                label=f"Enter a number ({self._lo}-{self._hi})"[:80],
                style=discord.ButtonStyle.primary)
            num.callback = self._number
            self.add_item(num)
        if self._options is not None \
                and len(self._options) > self._per_page():
            prev = discord.ui.Button(label="◀", disabled=self._page == 0)
            prev.callback = self._prev
            nxt = discord.ui.Button(
                label="▶",
                disabled=start + self._per_page() >= len(self._options))
            nxt.callback = self._next
            self.add_item(prev)
            self.add_item(nxt)
        if self._need.kind in ("many", "split"):
            if self._gathers():
                ok = discord.ui.Button(label="Confirm",
                                       disabled=not self._ready(),
                                       style=discord.ButtonStyle.success)
                ok.callback = self._confirm
                self.add_item(ok)
            elif self._need.up_to:
                # A menu closed with nothing picked sends no click.
                none = discord.ui.Button(label="None")
                none.callback = self._none
                self.add_item(none)
        cancel = discord.ui.Button(label="Cancel",
                                   style=discord.ButtonStyle.secondary)
        cancel.callback = self._cancel
        self.add_item(cancel)

    def _may(self, interaction) -> bool:
        """Whether the clicker may answer: the person who used the action
        or a host of the match."""
        if str(getattr(interaction.user, "id", "")) == self._asker:
            return True
        self._mgr = _live_mgr(self._mgr)
        m = self._mgr.matches.get(self._mid)
        ictx = _InteractionCtx(interaction, self._mgr)
        return m is not None and bool(vtt_commands.caller_hosts(ictx, m))

    async def _allowed(self, interaction) -> bool:
        if self._may(interaction):
            return True
        await _click_reply(interaction, "❌ This choice is for the person "
                           "who used the action (or a host).",
                           ephemeral=True)
        return False

    async def _claim(self, interaction, what: str) -> bool:
        """Take the menu's one answer for this click, before any await,
        and answer the click (`_ack_click`): False (with a reply only the
        clicker sees) when it may not answer or the choice was already
        made, and when the click came too late, which leaves the menu
        open (it used to be used up by a click that did nothing)."""
        if not self._may(interaction):
            await _click_reply(interaction, "❌ This choice is for the "
                               "person who used the action (or a host).",
                               ephemeral=True)
            return False
        if self._answered:
            await _click_reply(interaction, "This choice was already made.",
                               ephemeral=True)
            return False
        self._answered = True
        if not await _ack_click(interaction, what):
            self._answered = False
            return False
        return True

    async def _page_to(self, interaction, page: int) -> None:
        if not await self._allowed(interaction):
            return
        self._page = page
        await self._redraw(interaction)

    async def _redraw(self, interaction) -> None:
        """Show the menu as it stands now, as the answer to a click."""
        self._build()
        try:
            await interaction.response.edit_message(content=self.text(),
                                                    view=self)
        except Exception:
            pass

    async def _prev(self, interaction):
        await self._page_to(interaction, max(0, self._page - 1))

    async def _next(self, interaction):
        await self._page_to(interaction, self._page + 1)

    async def _picked(self, interaction):
        if not await self._claim(interaction, "choice"):
            return
        vals = (interaction.data or {}).get("values") or []
        try:
            answer = self._options[int(vals[0])]
        except (IndexError, ValueError, TypeError):
            return
        await self._run(interaction, answer)

    async def _open(self, interaction) -> bool:
        """Whether a click that asks for more (a form, a page's picks) may
        go on: the clicker may answer and nobody has yet."""
        if not await self._allowed(interaction):
            return False
        if self._answered:
            await _click_reply(interaction, "This choice was already made.",
                               ephemeral=True)
            return False
        return True

    async def _picked_many(self, interaction):
        vals = (interaction.data or {}).get("values") or []
        try:
            picks = {int(v) for v in vals}
        except (ValueError, TypeError):
            return
        if self._gathers():
            # One page of several: kept, shown, sent by Confirm.
            if not await self._open(interaction):
                return
            start = self._page * self.PAGE
            for i in range(start, min(start + self.PAGE,
                                      len(self._options))):
                self._given[i] = int(i in picks)
            await self._redraw(interaction)
            return
        try:
            answer = self._need.text(self._need.read(
                [self._need.options[i] for i in sorted(picks)]))
        except (IndexError, ValueError):
            await _click_reply(interaction, f"❌ This choice: "
                               f"{self._need.how_many()}.", ephemeral=True)
            return
        if await self._claim(interaction, "choice"):
            await self._run(interaction, answer)

    async def _none(self, interaction):
        if await self._claim(interaction, "choice"):
            await self._run(interaction, "none")

    async def _confirm(self, interaction):
        try:
            answer = self._need.text(self._value())
        except ValueError as ex:
            await _click_reply(
                interaction, f"❌ {str(ex)[:1].upper()}{str(ex)[1:]}.",
                ephemeral=True)
            return
        if await self._claim(interaction, "choice"):
            await self._run(interaction, answer)

    async def _form(self, interaction):
        """The amounts of this page's options, a field each."""
        if not await self._open(interaction):
            return
        view = self
        start = self._page * self.FIELDS
        idx = list(range(start, min(start + self.FIELDS,
                                    len(self._options))))

        class _AmountForm(discord.ui.Modal):
            def __init__(self):
                super().__init__(title=(view._prompt[:44] or "Amounts"))
                self.fields = []
                for i in idx:
                    top = view._need.each_max[i] if view._need.each_max \
                        else None
                    more = f" (at most {top})" if top is not None else ""
                    # A field's label holds 45 characters (L148).
                    name = view._options[i][:45 - len(more)] + more
                    field = discord.ui.TextInput(
                        label=name or "-", required=False, max_length=9,
                        default=str(view._given[i] or ""),
                        placeholder=f"0-{view._need.count}")
                    self.fields.append(field)
                    self.add_item(field)

            async def on_submit(self, inter):
                given = list(view._given)
                for i, field in zip(idx, self.fields):
                    text = str(field.value or "").strip() or "0"
                    if not text.isdecimal():
                        await _click_reply(
                            inter, f"❌ `{view._options[i]}` needs a whole "
                            f"number, not `{text}`.", ephemeral=True)
                        return
                    given[i] = int(text)
                if view._gathers():
                    if not await view._open(inter):
                        return
                    view._given = given
                    await view._redraw(inter)
                    return
                try:
                    answer = view._need.text(view._need.read_amounts(given))
                except ValueError as ex:
                    # Kept, so the form opens again as it was filled in.
                    view._given = given
                    await _click_reply(
                        inter, f"❌ {str(ex)[:1].upper()}{str(ex)[1:]}.",
                        ephemeral=True)
                    return
                # A form opened before another answer came in (L147).
                if await view._claim(inter, "amounts"):
                    await view._run(inter, answer)

        try:
            await interaction.response.send_modal(_AmountForm())
        except Exception:
            await _click_reply(
                interaction, f"❌ The form couldn't open. Type the command "
                f"again with `{self._need.example()}`.", ephemeral=True)

    async def _number(self, interaction):
        if not await self._open(interaction):
            return
        view = self
        # Discord's text input label holds 45 characters (L148: a long
        # prompt with a wide range broke it and the click did nothing):
        # the range first, the prompt in what is left.
        rng = f" ({view._lo}-{view._hi})"
        label = (view._prompt[:max(0, 45 - len(rng))] + rng)[:45].strip() \
            or "Number"

        class _NumberForm(discord.ui.Modal, title="Choose a number"):
            value = discord.ui.TextInput(label=label, max_length=20)

            async def on_submit(self, inter):
                try:
                    n = int(str(self.value).strip())
                except ValueError:
                    n = None
                if n is None or not (view._lo <= n <= view._hi):
                    await _click_reply(inter, f"❌ A whole number from "
                                       f"{view._lo} to {view._hi}.",
                                       ephemeral=True)
                    return
                # A form opened before another answer came in (L147).
                if not await view._claim(inter, "number"):
                    return
                await view._run(inter, str(n))

        try:
            await interaction.response.send_modal(_NumberForm())
        except Exception:
            await _click_reply(
                interaction, f"❌ The number form couldn't open. Type the "
                f"command again with `answer=<n>`, a whole number from "
                f"{view._lo} to {view._hi}.", ephemeral=True)

    async def _run(self, interaction, answer: str) -> None:
        await self._disable()
        await _run_as_click(interaction, self._mgr, self._mid, self._name,
                            self._args + [vtt_commands.answer_token(answer)],
                            approval=self._approval)

    async def _cancel(self, interaction):
        if not await self._claim(interaction, "Cancel"):
            return
        await _click_reply(interaction, "Choice cancelled.", ephemeral=True)
        await self._disable()

    async def _disable(self) -> None:
        for child in self.children:
            child.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except Exception:
                pass
        self.stop()

    async def on_timeout(self):
        await self._disable()


class _PrivateChoiceView(discord.ui.View):
    """#633: a private_choice action's menu: one button its user presses
    to see the menu (Discord shows a click's reply to the clicker alone)."""

    def __init__(self, inner: "_ChoiceView", asker: str, timeout=None):
        super().__init__(timeout=timeout)
        self._inner, self._asker = inner, asker
        self.message = None

    @discord.ui.button(label="Choose", style=discord.ButtonStyle.primary)
    async def open(self, interaction, button):
        if str(getattr(interaction.user, "id", "")) != self._asker:
            await _click_reply(interaction, "❌ This choice is for the "
                               "person who used the action.",
                               ephemeral=True)
            return
        if self._inner._answered:
            # Its menu is over: it opened again with nothing that worked.
            await _click_reply(interaction, "This choice was already made.",
                               ephemeral=True)
            return
        try:
            await interaction.response.send_message(
                self._inner.text(), view=self._inner, ephemeral=True)
        except Exception:
            pass


class _ActionButtonsView(discord.ui.View):
    """#633: `!action list`'s buttons, one per action that takes no
    target; a click runs `!action <eid> <name>` as the clicker (a player's
    goes to the approval queue like a typed one)."""

    def __init__(self, mid: str, eid: str, names: list, mgr,
                 timeout: float = 600.0):
        super().__init__(timeout=timeout)
        self._mid, self._eid, self._mgr = mid, eid, mgr
        self.message = None
        for n in names[:25]:
            btn = discord.ui.Button(label=str(n)[:80],
                                    style=discord.ButtonStyle.primary)
            btn.callback = self._press(str(n))
            self.add_item(btn)

    def _press(self, name: str):
        async def press(interaction):
            if not await _ack_click(interaction, "action"):
                return
            await _run_as_click(interaction, self._mgr, self._mid, "action",
                                [self._eid, name])
        return press

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except Exception:
                pass


class _EditView(discord.ui.View):
    """#735: the button that opens a stored text in a form, for the person
    who asked. The form's Submit runs `!edit <place> was=... text=...` as a
    typed command by them; a refused save offers a new button that holds the
    text as typed."""

    def __init__(self, mid, asker: str, form, mgr, timeout: float = 1800.0):
        super().__init__(timeout=timeout)
        self._mid, self._asker, self._form = mid, asker, form
        self._mgr = mgr
        self.message = None
        btn = discord.ui.Button(
            label="Edit again" if form.problem else "Edit",
            style=discord.ButtonStyle.primary)
        btn.callback = self._open
        self.add_item(btn)

    async def _open(self, interaction):
        if str(getattr(interaction.user, "id", "")) != self._asker:
            await _click_reply(interaction, "❌ This form is for the person "
                               "who asked for it.", ephemeral=True)
            return
        view, form = self, self._form

        class _TextForm(discord.ui.Modal):
            def __init__(self):
                # Discord holds 45 characters of a title and a label.
                super().__init__(title=form.title.replace("`", "")[:45])
                self.field = discord.ui.TextInput(
                    label="Text", default=form.text[:4000], required=False,
                    max_length=4000, style=discord.TextStyle.paragraph)
                self.add_item(self.field)

            async def on_submit(self, inter):
                if not await _ack_click(inter, "form"):
                    return
                await view._disable()
                await _run_as_click(inter, view._mgr, view._mid, "edit",
                                    form.save_args(str(self.field.value
                                                       or "")))

        try:
            await interaction.response.send_modal(_TextForm())
        except Exception:
            await _click_reply(
                interaction, "❌ The form couldn't open. `!edit` with "
                "`text=<text>` stores a text typed in chat.", ephemeral=True)

    async def _disable(self):
        for child in self.children:
            child.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except Exception:
                pass

    async def on_timeout(self):
        await self._disable()


class _ConfirmView(discord.ui.View):
    """Yes / No under a question a command asked (`offer_confirm`): Yes
    runs the command the question offers as the clicker (only the person
    who asked may answer), through the same gate as a typed command; No
    leaves things as they are. Both disable the buttons."""

    def __init__(self, match_id: str, asker: str, name: str, args: list,
                 mgr, timeout: float = 600.0, stamp=None):
        super().__init__(timeout=timeout)
        self._stamp = stamp
        self._mid = match_id
        self._asker = asker
        self._name = name
        self._args = list(args)
        self._mgr = mgr
        self.message = None

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True
        if self.message is None:
            return
        try:
            await self.message.edit(
                content=(self.message.content or "")
                + f"\n⌛ Buttons expired — type `{_shown_cmd(self._name, self._args)}` "
                  f"to do it.", view=self)
        except Exception:
            pass

    async def _mine(self, interaction) -> bool:
        if str(getattr(interaction.user, "id", "")) != self._asker:
            await _click_reply(interaction, "❌ This question is for the "
                               "person who asked it.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Yes", style=discord.ButtonStyle.success)
    async def yes(self, interaction, button):
        if not await _ack_click(interaction, "Yes"):
            return
        if not await self._mine(interaction) \
                or not await _first_answer(self, interaction):
            return
        m = self._mgr.matches.get(self._mid)
        stale = (vtt_commands.undo_offer_stale(m, self._stamp)
                 if self._stamp is not None else None)
        if stale:
            await _click_reply(
                interaction, f"❌ `{_shown_cmd(self._name, self._args)}`: "
                f"{stale}", ephemeral=True)
            await self._disable(interaction)
            return
        await self._disable(interaction)
        ictx = _InteractionCtx(interaction, self._mgr)
        depth = vtt_commands._RUN_DEPTH.set(1)
        try:
            async with vtt_commands.holding_command_lock(self._mgr, ictx):
                with vtt_commands._channel_pointed_at(
                        self._mgr, ictx.channel_key, self._mid):
                    await registry.run(self._name, self._args, ictx,
                                       self._mgr)
        finally:
            vtt_commands._RUN_DEPTH.reset(depth)
            await ictx.flush_dropped()
        if _boards or _roster_boards:
            await _refresh_boards(self._mgr, self._mid)

    @discord.ui.button(label="No", style=discord.ButtonStyle.secondary)
    async def no(self, interaction, button):
        if not await _ack_click(interaction, "No"):
            return
        if not await self._mine(interaction) \
                or not await _first_answer(self, interaction):
            return
        await _click_reply(interaction, "Left as it is.", ephemeral=True)
        await self._disable(interaction)

    async def _disable(self, interaction):
        for child in self.children:
            child.disabled = True
        try:
            await interaction.message.edit(view=self)
        except Exception:
            pass
        self.stop()


#now supports-multiple commands in one message - one command per line
# ----------------------------------------------------------------------
# Auto-update boards (#24) + pan buttons (#110, Discord surface)
# ----------------------------------------------------------------------
# A "board" is a self-refreshing map message: one per channel, edited in
# place after every state-changing command (and on a pan-button click)
# instead of spamming a fresh map. Runtime only — the Discord Message
# handles can't be serialized, so boards don't survive a restart (re-issue
# `!map autoupdate on`). The render itself (POV + viewport + legend) is the
# same surface-agnostic render_ascii the `!map` command uses; only the
# message lifecycle lives here, which is why it can't be harness-tested.

# channel_key -> {"message": discord.Message, "match_id": str,
#                 "workspace": the server's workspace key}
_boards: Dict[str, Dict[str, Any]] = {}

# The roster boards (`!list autoupdate`, `!state autoupdate`, W15): a set of
# messages posted once (autoupdate_reserved_messages, or `reserve=`) and
# edited in place, the text filled from the top
# (vtt_commands.autoupdate_board_messages). Runtime only, like the map
# boards. (channel_key, kind) -> {"messages": [discord.Message, ...],
# "shown": [what each shows now], "match_id", "workspace", "kind", and for a
# state board the map it browsed to ("browse")}.
_roster_boards: Dict[Tuple[str, str], Dict[str, Any]] = {}
# What `shown` holds for the message showing a state board's map.
_MAP_SLOT = "\0map"


# --- Graphics image rendering (the `!map image` surface hook) ---------------
# render_scene -> PNG bytes via sprite_render (Pillow). The loader caches PNGs
# from the sprites/ folder; we lazily build it once and reuse it. Importing
# sprite_render is deferred so a Discord deployment without Pillow still loads
# (the hook reports graphics as unavailable instead of crashing the adapter).
# One loader per server: its own data/<guild>/sprites/ folder is searched
# before the shared sprites/ folder.
_get_sprite_loader = sprite_files.loader_of


def _board_render(m, channel_key: str, kind: str = "map") -> Tuple[str, bool]:
    """(message text, viewport_engaged) for a channel's board: the same
    POV + viewport + legend render as `!map`, with a windowed header.

    A board is ONE message edited in place, so unlike a `!map` reply it
    can't be split across messages — and an edit over Discord's content cap
    fails, which used to silently drop the board. ANSI color costs ~9 chars
    per colored cell, so a default 28x28 window with a dozen or so team-
    colored units already crosses 2000. Degrade instead: drop color, then
    the legend; if even the bare map is too big, say so (the viewport rules
    set the window size)."""
    pov = m.channel_pov(channel_key)
    mode = str(m.rules.get("viewport_mode", "auto"))
    enabled = mode != "off"   # Discord is viewport_capable; auto => on
    mp = _board_map(m, channel_key, kind)
    viewport = m.resolve_viewport(channel_key, enabled=enabled, mp=mp,
                                  pov=pov)
    if m.map_blank_text(mp, pov) is not None:
        viewport = None             # a blank board has nothing to pan
    legend = bool(getattr(m, "map_legend_enabled", False))
    colorize = bool(getattr(m, "color_enabled", True))
    header = _board_header(m, mp, viewport, pov) + ("\n" if len(m.maps) > 1
                                              or viewport else "")
    coords = m.coords_on()
    # Richest first; each fallback drops one optional layer (the coordinate
    # rulers first: two-plus lines and a margin on every row).
    attempts = [(colorize, legend, coords), (colorize, legend, False),
                (False, legend, False), (False, False, False)]
    text = ""
    for col, leg, crd in dict.fromkeys(attempts):
        body = m.render_ascii(pov, colorize=col, viewport=viewport, legend=leg,
                              coords=crd, mp=mp)
        text = f"{header}```{'ansi' if col else ''}\n{body}\n```"
        if len(text) <= MESSAGE_LIMIT:
            if (col, leg, crd) != attempts[0]:
                dropped = [n for n, was, now in (("coordinates", coords, crd),
                                                 ("color", colorize, col),
                                                 ("legend", legend, leg))
                           if was and not now]
                text = (f"(board too large for one Discord message — "
                        f"showing without {' and '.join(dropped)})\n" + text)
                if len(text) > MESSAGE_LIMIT:
                    continue
            return text, bool(viewport)
    return (f"⚠️ This map board is {len(text)} characters, over Discord's "
            f"{MESSAGE_LIMIT}-character message limit even without "
            f"coordinates, color or legend. Lower the `viewport_width` / `viewport_height` "
            f"rules to shrink the window."), bool(viewport)


async def _board_image(m, channel_key: str, mgr=None, kind: str = "map"):
    """(header text, PNG bytes, viewport_engaged, the picture in words or
    None) for an IMAGE board: the same
    POV + viewport as the text board, rendered to a PNG via sprite_render.
    Raises if Pillow is unavailable (caller falls back to a text board)."""
    from sprite_render import scene_for_png, render_scene_png
    pov = m.channel_pov(channel_key)
    vmode = str(m.rules.get("viewport_mode", "auto"))
    enabled = vmode != "off"
    mp = _board_map(m, channel_key, kind)
    viewport = m.resolve_viewport(channel_key, enabled=enabled, mp=mp,
                                  pov=pov)
    if m.map_blank_text(mp, pov) is not None:
        viewport = None             # a blank board has nothing to pan
    # Scene on the event loop (reads the match), pixels in a worker thread.
    scene, cell = scene_for_png(m, pov_team=pov, viewport=viewport,
                                legend=bool(m.map_legend_enabled), mp=mp,
                                describe=True)
    data = await asyncio.to_thread(
        render_scene_png, scene, _get_sprite_loader(mgr), cell)
    return (_board_header(m, mp, viewport, pov), data, bool(viewport),
            scene.get("description"))


def _board_header(m, mp, viewport, pov=None) -> str:
    """A board's header line: the map's title on a match with several (its
    name and place among the maps the view knows of, or the unnamed label
    of a map it hasn't seen), and the viewport window when one is engaged
    ("" when neither applies)."""
    bits = []
    if len(m.maps) > 1:
        bits.append(m.map_heading(mp, pov))
    if viewport and m.map_blank_text(mp, pov) is None:
        vx, vy, vw, vh = viewport
        bits.append(f"viewport ({vx},{vy})–({vx + vw - 1},{vy + vh - 1}) "
                    f"of {mp.grid_width}×{mp.grid_height}")
    return ("🗺️ " + " · ".join(bits)) if bits else ""


# Channels a board is being posted in: its own message isn't chat (#688).
_POSTING: Dict[str, int] = {}


@contextlib.contextmanager
def _posting_board(channel_key: str):
    _POSTING[channel_key] = _POSTING.get(channel_key, 0) + 1
    try:
        yield
    finally:
        _POSTING[channel_key] -= 1
        if not _POSTING[channel_key]:
            del _POSTING[channel_key]


def _entry_messages(entry: Dict[str, Any]) -> list:
    return entry["messages"] if "messages" in entry else [entry["message"]]


async def count_message(message) -> None:
    """A message was posted (discord.py's on_message, the bot's own ones
    included): the boards above it count it, for board_repost_after."""
    if not _boards and not _roster_boards:
        return
    guild, channel = message.guild, message.channel
    ck = f"{getattr(guild, 'id', 'DM')}:{channel.id}"
    entries = [e for e in (_boards.get(ck), _roster_boards.get((ck, "list")),
                           _roster_boards.get((ck, "state"))) if e]
    if not entries or ck in _POSTING:
        return
    boards = {x.id for e in entries for x in _entry_messages(e)}
    if message.id in boards:
        return
    for e in entries:
        if message.id > max(x.id for x in _entry_messages(e)):
            e["under"] = e.get("under", 0) + 1


async def _post_board(send, m, channel_key: str, mgr: MatchManager):
    """Post a map board through `send`: (the message or None, whether its
    viewport is engaged, `image` or `map`). An image when the match's render
    mode is `image` (and Pillow is there), else the text board."""
    import io
    with _posting_board(channel_key), _board_reader(m, channel_key):
        if m.map_render_mode_now() == "image":
            try:
                header, data, engaged, said = await _board_image(
                    m, channel_key, mgr)
                view = _board_view(m, channel_key, mgr, engaged)
                file = discord.File(io.BytesIO(data), filename=f"{m.id}.png",
                                    description=said)
                return (await send(header or "🗺️", file=file,
                                   **({"view": view} if view else {})),
                        engaged, "image")
            except Exception:
                pass        # a text board
        text, engaged = _board_render(m, channel_key)
        view = _board_view(m, channel_key, mgr, engaged)
        try:
            return (await send(text, **({"view": view} if view else {})),
                    engaged, "map")
        except Exception:
            return None, engaged, "map"


async def _post_roster(send, contents) -> Optional[list]:
    """Post a roster board's messages through `send` (None for one it can't
    post): all of them, or none and None."""
    msgs = []
    for content in contents:
        msg = await send(content if content is not None else "🗺️")
        if msg is None:
            await _delete_messages(msgs)
            return None
        msgs.append(msg)
    return msgs


async def _delete_messages(messages, note: str = "") -> None:
    """Delete a board's messages; one Discord won't delete says `note`."""
    for msg in messages:
        try:
            await msg.delete()
        except Exception:
            if note:
                try:
                    await msg.edit(content=note, attachments=[], view=None)
                except Exception:
                    pass


async def _board_moved(entry: Dict[str, Any], m, channel_key: str,
                       mgr: MatchManager) -> bool:
    """#688: post a board that board_repost_after messages have piled up on
    again under them, and delete the old one. Whether it moved (it is then
    up to date but for a state board's map). A channel that takes no post
    leaves it where it is."""
    limit = int(m.rules.get("board_repost_after", 0) or 0)
    if limit <= 0 or entry.get("under", 0) < limit:
        return False
    old = _entry_messages(entry)
    channel = old[0].channel
    kind = entry.get("kind", "map")

    async def send(*args, **kwargs):
        try:
            return await channel.send(*args, **kwargs)
        except discord.HTTPException:
            return None
    if "message" in entry:
        msg, _engaged, _kind = await _post_board(send, m, channel_key, mgr)
        msgs = [msg]
    else:
        contents = _roster_contents(mgr, m, channel_key, kind, len(old))
        with _posting_board(channel_key):
            msgs = await _post_roster(send, contents)
    if not msgs or msgs[0] is None:
        return False
    if _board_entry(channel_key, kind) is not entry:
        # Turned off or on again meanwhile: the live board has its own.
        await _delete_messages(msgs, "⬇️ This board was replaced.")
        return True
    if "message" in entry:
        entry["message"] = msgs[0]
    else:
        entry["messages"] = msgs
        entry["shown"] = [c if c is not None else _MAP_SLOT
                          for c in contents]
    entry["under"] = 0
    await _delete_messages(old, "⬇️ This board moved below.")
    return True


@contextlib.contextmanager
def _board_reader(m, channel_key: str):
    """Draw a board as its channel's players read it, whoever turned it on
    or refreshed it: a board refreshes outside any command and everyone in
    the channel reads it, so a private var (a unit's `legend` label) stays
    off it (L50; L51: a channel without a team view read as a host). The GM
    channel's (#708) reads as a host does. A drawing is a read: the formulas
    it reads (look conditions, visibility rules, colour formulas) may not
    write (L70: a look condition's write landed after the command's commit
    and journal)."""
    from logic import VAR_READER, VarReader
    from formula import READ_ONLY_EVAL
    token = VAR_READER.set(
        None if channel_key in m.gm_channels()
        else VarReader(team=m.channel_pov(channel_key), host=False))
    rtoken = READ_ONLY_EVAL.set("map")
    try:
        yield
    finally:
        READ_ONLY_EVAL.reset(rtoken)
        VAR_READER.reset(token)


async def _apply_board(message, m, channel_key: str, mgr: MatchManager,
                       kind: str = "map") -> bool:
    """Edit an existing board `message` to the current view, honoring the
    match's render_mode (`image` → a PNG attachment, else the ASCII block).
    Returns whether the viewport is engaged. Image mode falls back to text if
    rendering fails (e.g. Pillow missing). Raises only on the edit itself."""
    import io
    with _board_reader(m, channel_key):
        if m.map_render_mode_now() == "image":
            try:
                header, data, engaged, said = await _board_image(
                    m, channel_key, mgr, kind)
                view = _board_view(m, channel_key, mgr, engaged, kind)
                await message.edit(
                    content=(header or None),
                    attachments=[discord.File(io.BytesIO(data),
                                              filename=f"{m.id}.png",
                                              description=said)],
                    view=view)
                return engaged
            except Exception:
                pass  # fall through to a text board
        text, engaged = _board_render(m, channel_key, kind)
        view = _board_view(m, channel_key, mgr, engaged, kind)
        await message.edit(content=text, attachments=[], view=view)
        return engaged


def _pan_step(m, axis_dim: int) -> int:
    """Tiles per arrow-button click: the viewport_button_step rule, or half
    the window (0 = half-screen scroll) for that axis."""
    step = int(m.rules.get("viewport_button_step", 0))
    return step if step > 0 else max(1, axis_dim // 2)


def _board_entry(channel_key: str, kind: str = "map"):
    """The registry entry of a channel's board of `kind` (map, list,
    state), None when there is none."""
    if kind == "map":
        return _boards.get(channel_key)
    return _roster_boards.get((channel_key, kind))


def _board_map(m, channel_key: str, kind: str = "map"):
    """The map a channel's board shows: the one a viewer browsed to with
    the board's map buttons, until the next turn change (any team's) or
    until the view may no longer list it; else the channel's map (`!map
    use`, else the map the board follows). Browsing is the board's own
    display state: nothing else reads it. A state board's map message
    browses on its own (`kind` state)."""
    entry = _board_entry(channel_key, kind)
    pov = m.channel_pov(channel_key)
    browse = (entry or {}).get("browse")
    if browse and browse.get("match") == m.id \
            and browse.get("turn") == m.turns_elapsed:
        mp = m.maps.get(browse.get("map"))
        if mp is not None and mp in m.listed_maps(pov):
            return mp
    if entry is not None:
        entry.pop("browse", None)
    return m.channel_map(channel_key, pov)


def _board_view(m, channel_key: str, mgr: MatchManager, engaged: bool,
                kind: str = "map"):
    """The buttons under a board: the pan arrows while the viewport is
    engaged, and map browsing while the channel's view knows of several
    maps (None when neither applies)."""
    maps = m.listed_maps(m.channel_pov(channel_key))
    if not engaged and len(maps) < 2:
        return None
    return _BoardView(channel_key, mgr, engaged, len(maps), kind)


# More maps than this get a select menu instead of the ◀ ▶ buttons.
_BOARD_MAP_BUTTONS_MAX = 5
# Discord's limit on a select menu's options.
_SELECT_MAX = 25


class _BoardView(discord.ui.View):
    """The controls under an auto-update board: 4 pan arrows (each click
    pans that channel's viewport on the shown map by the button step) and,
    on a match with several maps the channel's view knows of, ◀ ▶ buttons
    or a select menu that show another map until the next turn change.
    Each click edits the board in place."""

    def __init__(self, channel_key: str, mgr: MatchManager, pan: bool,
                 n_maps: int, kind: str = "map"):
        super().__init__(timeout=None)
        self.channel_key = channel_key
        self._mgr = mgr
        # "map" for a map board, "state" for a state board's map message.
        self.kind = kind
        if pan:
            for label, dx, dy in (("⬆", 0, -1), ("⬇", 0, 1), ("⬅", -1, 0),
                                  ("➡", 1, 0)):
                btn = discord.ui.Button(label=label, row=0,
                                        style=discord.ButtonStyle.secondary)
                btn.callback = self._pan_cb(dx, dy)
                self.add_item(btn)
        if n_maps > _BOARD_MAP_BUTTONS_MAX:
            m = self._match()
            if m is not None:
                pov = m.channel_pov(channel_key)
                listed = m.listed_maps(pov)
                # A select menu holds 25 options (Discord's limit): past
                # that it lists the 25 around the shown map, and ◀ ▶
                # buttons step on from its ends.
                start = 0
                if len(listed) > _SELECT_MAX:
                    cur = _board_map(m, channel_key, kind)
                    ci = listed.index(cur) if cur in listed else 0
                    start = max(0, min(ci - _SELECT_MAX // 2,
                                       len(listed) - _SELECT_MAX))
                opts = [discord.SelectOption(
                            label=f"{i + 1}. {m.map_label(mp, pov)}".replace(
                                "`", "")[:100], value=str(i))
                        for i, mp in enumerate(listed)
                        if start <= i < start + _SELECT_MAX]
                sel = discord.ui.Select(placeholder="Show another map",
                                        options=opts, row=1)

                async def _picked(interaction, sel=sel):
                    await self._browse(interaction, index=int(sel.values[0]))
                sel.callback = _picked
                self.add_item(sel)
                if len(listed) > _SELECT_MAX:
                    for label, step in (("◀ map", -1), ("map ▶", 1)):
                        btn = discord.ui.Button(
                            label=label, row=2,
                            style=discord.ButtonStyle.secondary)
                        btn.callback = self._browse_cb(step)
                        self.add_item(btn)
        elif n_maps > 1:
            for label, step in (("◀ map", -1), ("map ▶", 1)):
                btn = discord.ui.Button(label=label, row=1,
                                        style=discord.ButtonStyle.secondary)
                btn.callback = self._browse_cb(step)
                self.add_item(btn)

    def _match(self):
        entry = _board_entry(self.channel_key, self.kind)
        mid = (entry or {}).get("match_id") or \
            self._mgr.get_active_for_channel(self.channel_key)
        return self._mgr.matches.get(mid) if mid else None

    def _pan_cb(self, dx: int, dy: int):
        async def _cb(interaction):
            await self._pan(interaction, dx, dy)
        return _cb

    def _browse_cb(self, step: int):
        async def _cb(interaction):
            await self._browse(interaction, step=step)
        return _cb

    async def _ack(self, interaction) -> None:
        try:
            await interaction.response.defer()
        except Exception:
            pass

    async def _usable_match(self, interaction):
        """The match the BOARD shows (the channel may have switched its
        active match since); None after retiring a board whose channel was
        unbound."""
        self._mgr = _live_mgr(self._mgr)
        entry = _board_entry(self.channel_key, self.kind)
        m = self._match()
        if m is not None and self.channel_key not in m.bound_channels:
            await self._ack(interaction)
            if entry is not None and self.kind == "map":
                if self._is_board(entry, interaction.message):
                    entry["message"] = interaction.message
                await _retire_board(self.channel_key, entry, m.id)
            elif entry is not None:
                await _retire_roster_board((self.channel_key, self.kind),
                                           entry, m.id)
            return None
        return m

    @staticmethod
    def _is_board(entry, message) -> bool:
        """Whether a clicked message is the channel's board now. A board
        turned off keeps its arrows, and one click on it used to take the
        place of the board turned on since."""
        return getattr(entry.get("message"), "id", None) == \
            getattr(message, "id", None)

    async def _redraw(self, interaction, m) -> None:
        entry = _board_entry(self.channel_key, self.kind)
        if entry is not None and self.kind == "map" \
                and self._is_board(entry, interaction.message):
            entry["message"] = interaction.message
        await self._ack(interaction)
        try:
            await _apply_board(interaction.message, m, self.channel_key,
                               self._mgr, self.kind)
        except Exception:
            pass

    async def _redraw_others(self, interaction, m,
                             kinds=("map", "state")) -> None:
        """The channel's other maps after a click: a map board and a state
        board's map look through the same camera, and a click on a former
        board browses the one that took its place."""
        clicked = getattr(interaction.message, "id", None)
        for kind in kinds:
            entry = _board_entry(self.channel_key, kind)
            if entry is None or entry.get("match_id") != m.id:
                continue
            msgs = [entry["message"]] if kind == "map" else [
                msg for msg, c in zip(entry["messages"], entry["shown"])
                if c is _MAP_SLOT]
            for msg in msgs:
                if getattr(msg, "id", None) == clicked:
                    continue
                try:
                    await _apply_board(msg, m, self.channel_key, self._mgr,
                                       kind)
                except Exception:
                    pass

    async def _pan(self, interaction, dx: int, dy: int):
        # Acknowledge first: Discord fails a click not answered within 3 s,
        # and the pan below waits for the command running on the server.
        await self._ack(interaction)
        m = await self._usable_match(interaction)
        if m is None:
            return
        # The map the board shows (a match with several maps has a camera
        # per map).
        mp = _board_map(m, self.channel_key, self.kind)
        if not m.viewport_engaged(mp):
            await self._ack(interaction)
            return
        # A click isn't a command, but it changes the camera like one: it
        # waits for the command running on this server and is saved after.
        async with vtt_commands.holding_click_change(self._mgr):
            m.channel_follow.pop(self.channel_key, None)
            vw, vh = m._viewport_dims(mp)
            m.pan_view(self.channel_key,
                       dx * _pan_step(m, vw), dy * _pan_step(m, vh), mp)
        await self._redraw(interaction, m)
        await self._redraw_others(interaction, m)

    async def _browse(self, interaction, step: int = 0,
                      index: Optional[int] = None):
        m = await self._usable_match(interaction)
        if m is None:
            return
        entry = _board_entry(self.channel_key, self.kind)
        listed = m.listed_maps(m.channel_pov(self.channel_key))
        if entry is None or not listed:
            await self._ack(interaction)
            return
        cur = _board_map(m, self.channel_key, self.kind)
        if index is None:
            i = listed.index(cur) if cur in listed else 0
            index = (i + step) % len(listed)
        index = max(0, min(index, len(listed) - 1))
        # Browsing is display state on this board only (no undo step, no
        # journal entry); the next turn change returns it to its followed
        # map (_board_map).
        entry["browse"] = {"match": m.id, "map": listed[index].name,
                           "turn": m.turns_elapsed}
        await self._redraw(interaction, m)
        await self._redraw_others(interaction, m, (self.kind,))


def _rules_mark(m) -> int:
    """The rules a match plays by, as one number: a board whose match got
    new ones (a system edit from any channel) is drawn again."""
    return hash(json.dumps(m.rules, sort_keys=True, default=str))


async def _refresh_boards(mgr: MatchManager, match_id: Optional[str]) -> None:
    """_redraw_boards with the server set as in a command: what a board
    shows may follow its player data or templates."""
    token = CURRENT_WORKSPACE.set(mgr)
    try:
        await _redraw_boards(mgr, match_id)
    finally:
        CURRENT_WORKSPACE.reset(token)


async def _redraw_boards(mgr: MatchManager, match_id: Optional[str]) -> None:
    """Edit this server's boards in place after a command or a click that
    ran on match `match_id`: the boards of that match, of every other match
    changed since the last refresh (a transfer into one, a command that
    names one, `mgr.matches_to_redraw`) and of a match whose rules changed.
    A board whose match is gone says so. Best-effort: a failed edit
    (deleted message, perms) drops that board."""
    key = getattr(mgr, "guild_key", None)
    # Match ids are per server: another server's board on a match with the
    # same id is not this match's board.
    boards = [(ck, e) for ck, e in list(_boards.items())
              if e.get("workspace") == key]
    rosters = [(rk, e) for rk, e in list(_roster_boards.items())
               if e.get("workspace") == key]
    if not boards and not rosters:
        # Nothing to redraw, and nothing to remember for later.
        mgr.matches_to_redraw = None
        return
    changed = {match_id} | (getattr(mgr, "matches_to_redraw", None) or set())
    mgr.matches_to_redraw = set()

    def due(entry: Dict[str, Any]) -> bool:
        m = mgr.matches.get(entry.get("match_id"))
        if m is None:
            return True
        mark = _rules_mark(m)
        old, entry["rules"] = entry.get("rules"), mark
        return m.id in changed or (old is not None and old != mark)
    for ck, entry in boards:
        if not due(entry):
            continue
        match_id = entry.get("match_id")
        m = mgr.matches.get(match_id)
        if m is None:
            await _retire_board(ck, entry, match_id, gone=True)
            continue
        if ck not in m.bound_channels:
            # The channel was unbound (`!match unbind`, or an undo under
            # undo_channel_bindings_mode=revert). An unbound channel has no
            # POV, i.e. omniscient — refreshing would post the whole fogged
            # board into what was a team channel. Retire the board instead.
            await _retire_board(ck, entry, match_id)
            continue
        try:
            # One at a time: a second command's refresh waits for the board
            # to have moved (#688).
            async with entry.setdefault("lock", asyncio.Lock()):
                if _boards.get(ck) is entry \
                        and not await _board_moved(entry, m, ck, mgr):
                    await _apply_board(entry["message"], m, ck, mgr)
        except Exception:
            if _boards.get(ck) is entry:
                _boards.pop(ck, None)
    for rk, entry in rosters:
        if not due(entry):
            continue
        match_id = entry.get("match_id")
        m = mgr.matches.get(match_id)
        if m is None:
            await _retire_roster_board(rk, entry, match_id, gone=True)
            continue
        if rk[0] not in m.bound_channels:
            await _retire_roster_board(rk, entry, match_id)
            continue
        try:
            async with entry.setdefault("lock", asyncio.Lock()):
                if _roster_boards.get(rk) is entry:
                    await _board_moved(entry, m, rk[0], mgr)
                    await _apply_roster_board(entry, m, rk[0], mgr)
        except Exception:
            if _roster_boards.get(rk) is entry:
                _roster_boards.pop(rk, None)


def _roster_contents(mgr: MatchManager, m, channel_key: str, kind: str,
                     slots: int) -> List[Optional[str]]:
    """What each message of a roster board shows now (None = the state
    board's map)."""
    text = vtt_commands.autoupdate_board_text(mgr, m, channel_key, kind)
    return vtt_commands.autoupdate_board_messages(m, text, slots, kind)


async def _apply_roster_board(entry: Dict[str, Any], m, channel_key: str,
                              mgr: MatchManager) -> None:
    """Edit a roster board's messages to the board as it reads now. A
    message whose text is what it already shows isn't edited (Discord
    limits edits per channel); the state board's map is drawn again each
    time, as a map board is."""
    kind = entry["kind"]
    msgs = entry["messages"]
    contents = _roster_contents(mgr, m, channel_key, kind, len(msgs))
    shown = entry.setdefault("shown", [None] * len(msgs))
    for i, (msg, content) in enumerate(zip(msgs, contents)):
        if content is None:
            await _apply_board(msg, m, channel_key, mgr, kind)
            shown[i] = _MAP_SLOT
            continue
        if shown[i] == content:
            continue
        await msg.edit(content=content, attachments=[], view=None)
        shown[i] = content


async def _retire_roster_board(key: Tuple[str, str], entry: Dict[str, Any],
                               match_id: str, gone: bool = False) -> None:
    """Stop a roster board whose channel no longer belongs to its match: its
    first message says so, the others are deleted (or emptied when Discord
    refuses), so nothing stale or unfiltered stays on screen."""
    _roster_boards.pop(key, None)
    await _clear_roster_messages(
        entry, f"📋 Auto-update {key[1]} board stopped — "
        + (f"match `{match_id}` no longer exists." if gone else
           f"this channel is no longer bound to `{match_id}`."))


async def _clear_roster_messages(entry: Dict[str, Any], note: str) -> None:
    for i, msg in enumerate(entry.get("messages") or ()):
        try:
            if i == 0:
                await msg.edit(content=note, attachments=[], view=None)
            else:
                await msg.delete()
        except Exception:
            try:
                await msg.edit(content=".", attachments=[], view=None)
            except Exception:
                pass


async def _retire_board(channel_key: str, entry: Dict[str, Any],
                        match_id: str, gone: bool = False) -> None:
    """Stop a board whose channel no longer belongs to its match, or whose
    match is gone: drop it
    from the registry and replace its content (and pan buttons) with a
    note, so nothing stale or unfiltered stays on screen."""
    _boards.pop(channel_key, None)
    try:
        await entry["message"].edit(
            content="🗺️ Auto-update board stopped — "
            + (f"match `{match_id}` no longer exists." if gone else
               f"this channel is no longer bound to `{match_id}`."),
            attachments=[], view=None)
    except Exception:
        pass


# --- /vtt: Tab completion on Discord (#727) --------------------------------
# Discord sends the bot nothing while a `!` message is being typed, but it
# asks for offers while a slash command's box is: `/vtt` takes any command
# line and offers what Tab offers in the GUI and the CLI (completion.py).
SLASH_NAME = "vtt"
SLASH_OFFERS = 25           # Discord's cap on the offers of one answer
SLASH_OFFER_LENGTH = 100    # ... and on the length of one


class _SlashCtx:
    """A `/vtt` line as the context a typed message gives. The command's
    replies are ordinary messages of the channel: a board or a menu among
    them outlives the 15 minutes Discord lets a bot answer a slash
    command."""

    def __init__(self, interaction, line: str) -> None:
        self.guild, self.channel = interaction.guild, interaction.channel
        self.author = interaction.user
        self.prefix, self.command = "!", None
        self.message = types.SimpleNamespace(content="!" + line)
        self.invoked_with = (line.split() or [""])[0]

    async def send(self, content=None, **kwargs):
        return await self.channel.send(content, **kwargs)


def slash_line(typed: str) -> str:
    """What was typed in `/vtt`'s box as a command line without its `!`."""
    return typed.strip().removeprefix("!").lstrip()


def slash_offers(typed: str, mgr: MatchManager, ctx) -> List[str]:
    """The whole lines `/vtt` offers for what is typed so far. A line the
    typed word already ends comes first, and so does the line as typed when
    the next word hasn't been begun: Enter takes the first offer, so a
    finished command is sent as it stands. One past Discord's length for an
    offer is left out (the box still takes any line typed out)."""
    typed = typed.lstrip().removeprefix("!").lstrip()
    text = "!" + typed
    start, names = completion.complete(text, mgr, ctx)
    word = text[start:]
    lines = [text[1:start] + name for name in sorted(
        names, key=lambda n: n.lower() != word.lower())]
    if not word and typed.strip():
        lines.insert(0, typed.strip())
    return [ln for ln in dict.fromkeys(ln.strip() for ln in lines)
            if 0 < len(ln) <= SLASH_OFFER_LENGTH][:SLASH_OFFERS]


def _wire_slash(bot, workspace, dispatch) -> None:
    """Register `/vtt` (once per process Discord is told of it)."""
    async def vtt(interaction: discord.Interaction, command: str) -> None:
        line = slash_line(command)
        ctx = _SlashCtx(interaction, line)
        said = f"`!{line}`" if "`" not in line else f"!{line}"
        if len(said) > 300:
            said = said[:298] + "…" + "`" * said.startswith("`")
        try:
            # Discord takes an answer within 3 seconds, and the command may
            # wait behind another: the typed line is the answer.
            await interaction.response.send_message(said)
        except discord.HTTPException as ex:
            print(f"[discord] `/{SLASH_NAME}` came too late to answer, "
                  f"nothing was run ({ex}).")
            return
        if not line:
            return await _notice(ctx, None, f"❌ Usage: /{SLASH_NAME} "
                                 f"<command>, the line you would type after "
                                 f"the `!`")
        await dispatch(ctx, ctx.invoked_with)

    async def offers(interaction: discord.Interaction, current: str
                     ) -> List[app_commands.Choice[str]]:
        ctx = _SlashCtx(interaction, current)
        mgr = workspace(ctx)
        if mgr is None or vtt_commands._command_lock(mgr).locked():
            return []       # a DM, or a command is changing the match
        return [app_commands.Choice(name=ln, value=ln) for ln in
                slash_offers(current, mgr, DiscordCtxWrapper(ctx, mgr))]

    slash = app_commands.Command(
        name=SLASH_NAME, callback=vtt,
        description="Run any command of the bot, with completion")
    slash.guild_only = True
    app_commands.describe(
        command="The command as after the !, e.g. ent move hero 2 right"
        )(slash)
    slash.autocomplete("command")(offers)
    bot.tree.add_command(slash, override=True)
    told = False

    async def tell_discord():
        nonlocal told
        if told:
            return              # on_ready comes again after a reconnect
        try:
            await bot.tree.sync()
            told = True
        except discord.HTTPException as ex:
            print(f"⚠️ Discord didn't take the `/{SLASH_NAME}` command "
                  f"({ex}); typed `!` commands work as before.")

    bot.add_listener(tell_discord, "on_ready")


def wire_commands(bot: commands.Bot, workspaces: Workspaces):
    """Register every registry root as a discord.py command. Each command
    runs against the workspace (MatchManager) of the server it came from;
    DMs are refused (DM_REFUSAL)."""
    # A live auto-update board holds its server's manager (pan clicks,
    # refreshes): that server stays loaded while one is up (#197).
    workspaces.unload_guards.append(
        lambda mgr: "an auto-update board is up" if any(
            e.get("workspace") == mgr.guild_key
            for e in list(_boards.values()) + list(_roster_boards.values()))
        else None)

    def _workspace(ctx) -> Optional[MatchManager]:
        guild = getattr(ctx, "guild", None)
        if guild is None:
            return None
        mgr = workspaces.get(guild.id)
        mgr.guild_name = str(getattr(guild, "name", "") or guild.id)
        return mgr

    async def _post_alert(channel_key: str, text: str, earlier=None):
        """Workspaces.alert_poster: a crash line (#699) in a channel of any
        server, or the message an earlier one was posted as, edited."""
        if earlier is not None:
            try:
                await earlier.edit(content=text)
                return earlier
            except discord.HTTPException:
                pass            # deleted meanwhile: a new line
        channel = bot.get_channel(int(channel_key.rpartition(":")[2]))
        if channel is None:
            raise LookupError("the bot sees no such channel")
        return await channel.send(text)

    workspaces.alert_poster = _post_alert

    async def _load_owners():
        # The bot owner: the Discord application's owner, or every member of
        # the team that owns it.
        try:
            app = await bot.application_info()
        except Exception as ex:  # noqa: BLE001 - startup must not die on it
            print(f"⚠️ Couldn't read the bot's owner ({ex}); `!owner` is "
                  f"refused to everyone until the next start.")
            return
        team = getattr(app, "team", None)
        if team is not None:
            ids = {str(mem.id) for mem in getattr(team, "members", [])}
        else:
            owner = getattr(app, "owner", None)
            ids = {str(owner.id)} if owner is not None else set()
        workspaces.owner_ids = ids

    bot.add_listener(_load_owners, "on_ready")
    bot.add_listener(count_message, "on_message")

    async def _label_servers():
        # Each server folder gets a file naming its server (the folder is
        # the numeric id), refreshed at every start in case of a rename.
        st = getattr(workspaces, "storage", None)
        if st is None:
            return
        for guild in list(getattr(bot, "guilds", []) or []):
            name = str(getattr(guild, "name", "") or guild.id)
            st.label_server(str(guild.id), name, force=True)
            w = workspaces.peek(str(guild.id))
            if w is not None:
                w.guild_name = name

    bot.add_listener(_label_servers, "on_ready")

    async def _dispatch(ctx, bound_root: str):
        mgr = _workspace(ctx)
        if mgr is None:
            return await _notice(ctx, None, DM_REFUSAL)
        content = ctx.message.content or ""
        # --- BATCH MODE: multiple non-empty lines pasted in one message ---
        # (a `!template import`'s JSON lines stay with it: message_commands)
        lines = vtt_commands.message_commands(
            content, getattr(ctx, "prefix", "") or "")
        if len(lines) == 1:
            content = lines[0]
        s = content.lstrip()
        if len(lines) > 1:
            known_roots = set(registry._handlers.keys())
            _dbg(ctx, batch_detected=True, line_count=len(lines))
    
            if len(lines) > BATCH_MAX_LINES:
                await _notice(ctx, mgr, f"⚠️ Paste has {len(lines)} lines; max allowed is {BATCH_MAX_LINES}. Aborting.")
                return
    
            executed = 0
            for i, line in enumerate(lines, 1):
                ok = await _parse_and_run_single_line(ctx, line, mgr, known_roots)
                executed += int(ok)
    
            _dbg(ctx, batch_done=True, executed=executed, total=len(lines))
            # Optional: summarize; individual commands will have already sent their outputs
            await _dbg_chat(ctx, f"batch executed {executed}/{len(lines)} lines")
            if _boards or _roster_boards:
                gid = getattr(ctx.guild, "id", "DM")
                ck = f"{gid}:{ctx.channel.id}"
                await _refresh_boards(mgr, mgr.get_active_for_channel(ck))
            return
        # --- END BATCH MODE ---
    
        # (keep your existing single-line logic below)
        _dbg(
            ctx,
            content=content,
            prefix=getattr(ctx, "prefix", None),
            invoked_with=getattr(ctx, "invoked_with", None),
            command=getattr(getattr(ctx, "command", None), "name", None),
            bound_root=bound_root,
        )
    
        prefix = getattr(ctx, "prefix", "")
        if prefix and s.startswith(prefix):
            s = s[len(prefix):].lstrip()
        _dbg(ctx, after_prefix=s)
    
        if s[:len(bound_root)].lower() == bound_root.lower():
            s = s[len(bound_root):].lstrip()
            _dbg(ctx, root_stripped_by="bound_root", after_root=s)
        else:
            parts = s.split(maxsplit=1)
            s = parts[1] if len(parts) > 1 else ""
            _dbg(ctx, root_stripped_by="fallback_first_token", after_root=s)
    
        try:
            args = vtt_commands.split_command_args(bound_root, s)
        except ValueError as e:
            _dbg(ctx, parse_error=str(e), raw_tail=s)
            await _dbg_chat(ctx, f"parse error: {e}")
            return await _notice(ctx, mgr, f"❌ Parse error: {e}")
    
        _dbg(ctx, final_args=args)
        await _dbg_chat(ctx, f"root={bound_root} args={args}")
        wrapper = DiscordCtxWrapper(ctx, mgr)
        try:
            await registry.run(bound_root, args, wrapper, mgr)
        finally:
            await wrapper.flush_dropped()
        # Auto-update boards (#24): after any command settles, re-render the
        # boards of the matches it changed, whichever channel shows them.
        if _boards or _roster_boards:
            await _refresh_boards(
                mgr, mgr.get_active_for_channel(wrapper.channel_key))

    _wire_slash(bot, _workspace, _dispatch)

    # Make sure discord.py’s default help is gone (your registry defines its own help)
    if bot.get_command("help"):
        bot.remove_command("help")

    # --- factory to avoid late-binding bugs in a loop ---
    def register_one(root: str):
        async def _cmd(ctx):
            _dbg(ctx, entry="_cmd", bound_root=root)
            await _dispatch(ctx, root)
        # apply the decorator explicitly at runtime
        bot.command(name=root, ignore_extra=True)(_cmd)

    # Remove any pre-existing commands with the same names, then register
    for root in list(registry._handlers.keys()):
        if bot.get_command(root):
            bot.remove_command(root)
        register_one(root)

    # Aliases (`!alias add fb "ent hp ..."`) are per-match data, not
    # discord.py commands, so `!fb` used to die in discord.py's own lookup
    # (CommandNotFound — logged, never answered) and aliases only worked on
    # the CLI. Route an unknown command through the registry when it is an
    # alias on the channel's active match; anything else stays ignored so a
    # server's other `!`-prefixed bots don't get "unknown command" replies.
    @bot.event
    async def on_command_error(ctx, error):
        if isinstance(error, commands.CommandNotFound):
            name = getattr(ctx, "invoked_with", None) or ""
            guild = getattr(ctx, "guild", None)
            # find: an unknown word must not create a workspace (it loads
            # one from disk), and a DM (no server) has no aliases.
            mgr = workspaces.find(guild.id) if guild is not None else None
            mid = mgr.get_active_for_channel(f"{guild.id}:{ctx.channel.id}") \
                if mgr is not None else None
            m = mgr.matches.get(mid) if mid else None
            if name and m is not None and (name in m.aliases
                                           or name.lower() in m.aliases):
                await _dispatch(ctx, name)
            return
        # Keep discord.py's default reporting for everything else.
        import traceback
        traceback.print_exception(type(error), error, error.__traceback__)
