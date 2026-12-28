"""run_scenarios.py — execute the scenarios in test_sequences.txt.

test_sequences.txt is the project's living integration-test document:
each SCENARIO block is a sequence of `!command` lines followed by a
freeform "Expected:" prose description. The prose isn't machine-checked
(that would mean restructuring every scenario), but RUNNING every
command catches the failures that matter most:

  - 💥  an unexpected Python exception escaped a command handler
        (always a bug)
  - "Syntax error: ..."  a formula failed to PARSE. In a well-formed
        scenario this never happens — the sandbox's *intentional*
        rejections surface as "Disallowed syntax: X", "Unknown
        identifier", "Function not allowed", etc., never as a Python
        "Syntax error". So a "Syntax error" line means the scenario's
        command is malformed (the historical cause: multi-line formulas
        written with literal `\n` that nothing un-escaped).

Multi-line formulas: scenarios write newlines inside a command as the
two-character escape `\n` (and tabs as `\t`), as a GM types a command on
one line in chat. The commands get them AS TYPED: whatever stores or runs
a formula must read them (formula.normalize_body_source). With
FCS_REAL_LINES=1 they arrive as real line breaks, as in a message typed
over several lines; run it that way too after touching how bodies are read.

Reply expectations: a line `?? <text>` right after a command checks that
the command's reply CONTAINS <text>; `?! <text>` checks that it does NOT.
They run in order with the commands (above the Expected: prose) and a miss
prints `❌ Expectation failed`, which is always flagged — the way to check
wording and refusal messages, which `!assert` (formulas only) can't see.
Surrounding double quotes on <text> are stripped, so `?? "  spaced "` keeps
its inner spaces. `?? <a> >> <b> >> <c>` checks that the texts stand in the
reply in that order.

Tab completion: a line `?tab <text>` runs the completer (completion.py, the
GUI's and the CLI's) on <text> as if Tab were pressed at its end, in the
scenario's workspace, and replies with the completed line (`→ ...`) and the
candidates; `??` / `?!` lines after it check that reply. Quote <text> to
keep a trailing space: `?tab "!ent hp "`.

Roster boards: a line `?board list|state [reserve=<n>]` prints the messages
a `!list` / `!state` autoupdate board (Discord-only in play) would show in
the scenario's channel now.

Usage:
    python run_scenarios.py                 # run all, summarize failures
    python run_scenarios.py -v              # also print a transcript
    python run_scenarios.py 244 245         # run only these scenarios
    python run_scenarios.py --list          # list scenario numbers/titles
    python run_scenarios.py --review 613    # full replies next to the prose

Exit code is nonzero if any scenario produced a flagged failure.
"""
from __future__ import annotations
import argparse
import asyncio
import os
import re
import sys
from typing import Dict, List, Tuple

from logic import Workspaces, LOCAL_WORKSPACE, Refusal, Lines
from vtt_commands import registry, split_command_line

SCENARIO_RE = re.compile(
    r"\nSCENARIO (\d+)\s*[—-]\s*([^\n]*)\n[-]+\n(.*?)(?=\n\nSCENARIO |\Z)",
    re.DOTALL,
)

# Output substrings that ALWAYS mark a flagged failure. 💥 is the dispatcher's
# unexpected-exception prefix; "Syntax error" is a formula parse failure
# (see module docstring for why that's always a malformed scenario).
_FAILURE_MARKERS = ("Syntax error",)
# A crash: the dispatcher's "💥 Unexpected error", a hook's "💥 ... CRASHED",
# the harness's own "💥 Uncaught" / "💥 shlex parse error" / "💥 ?file"
# lines. Game text may hold 💥 ("💥 Critical hit!"), so the emoji alone
# isn't one (Y9).
_CRASH_RE = re.compile(
    r"💥 (?:Unexpected error|Uncaught|shlex parse error|\?file|\?pick|\?choose|\?save|Usage: \?file|Unmarked refusal)"
    r"|💥[^\n]*CRASHED")

# Substrings that mark a top-level command error (a caught VTTError/FormulaError
# surfaced as a ❌ reply). In a WELL-FORMED scenario these are bugs — a core
# feature silently returning ❌ is exactly how the summon regression rotted
# undetected across eleven of its own tests. They're flagged UNLESS a scenario
# deliberately exercises error handling (a func-deletion test, a rejection
# test) and opts out with the `HARNESS-ALLOWS-ERRORS` tag in its Expected prose.
_ERROR_MARKERS = ("❌ Runtime error:", "❌ Unexpected error:",
                  "isn't a valid command (unknown subcommand",
                  "is missing arguments (got", "❌ Usage:",
                  "❌ Unexpected `")
# The same error from an action's programs names the action first.
_ACTION_ERROR_RE = re.compile(r"❌ action `[^`]*`: Runtime error:")
_ALLOW_ERRORS_TAG = "harness-allows-errors"

# A failed `!assert` is a scenario checking its own end state and finding it
# wrong — always a failure, whatever HARNESS-ALLOWS-ERRORS says. Only a
# scenario demonstrating a failing assert on purpose opts out, with its own
# `HARNESS-ALLOWS-ASSERT-FAIL` tag.
_ASSERT_MARKERS = ("❌ Assertion failed", "❌ Expectation failed")
_ALLOW_ASSERT_TAG = "harness-allows-assert-fail"
_ALLOW_SYNTAX_TAG = "harness-allows-syntax-errors"


class _Ctx:
    """Minimal ReplyContext stand-in: collects sent messages. Carries a
    switchable identity (default owner "cli") so scenarios can exercise
    the host/player gating with `!as host` / `!as player <name>`."""
    channel_key = "CLI"
    cli_mutable = True
    # `!as server <key>` moves the harness into another server's workspace
    # (run_one routes each command by guild_key), so scenarios can show two
    # servers' systems, matches and saves staying apart.
    workspace_switchable = True

    def __init__(self) -> None:
        self.out: List[str] = []
        self.user_id = "cli"
        self.user_name = "cli"
        self.guild_key = LOCAL_WORKSPACE
        self.known_member_roles: Dict[str, Tuple[str, ...]] = {}

    @property
    def is_admin(self) -> bool:
        # Server-wide commands (!system edits, !store, !run, ...) need an
        # admin. The harness's owner identity stands in for a server
        # administrator; `!as player <name>` drops it, so scenarios can test
        # the refusal.
        return self.user_id == "cli"

    @property
    def is_bot_owner(self) -> bool:
        # Same stand-in for the bot owner (the `!owner` commands).
        return self.user_id == "cli"

    async def member_authority(self, user_id: str):
        """A member's authority now, for a held command's resume (G8): the
        stand-in administrator, and the roles `!as player <name> roles=`
        last gave that name."""
        return (user_id == "cli",
                tuple(getattr(self, "known_member_roles", {}).get(user_id, ())))

    async def send(self, message: str) -> None:
        self.out.append(message)
        # #583: a reply whose first line starts with ❌ is a refusal, and
        # every refusal goes through `refuse()` (or a raised VTTError), so
        # strict batches, `!simulate` and position notes see it. One that
        # didn't is flagged; gathered nested output (Lines) is exempt.
        if isinstance(message, str) \
                and not isinstance(message, (Refusal, Lines)) \
                and message.lstrip().startswith("❌"):
            self.out.append("💥 Unmarked refusal (sent past refuse(), #583): "
                            + message.lstrip().split("\n", 1)[0][:160])

    async def post_to_channel(self, channel_key: str, text: str) -> None:
        """A post to another channel (R5: a reaction window shown to a
        team's channel), printed in the transcript with its channel."""
        self.out.append(f"📨 to `{channel_key}`:\n{text}")

    async def post_alert(self, channel_key: str, text: str, earlier=None):
        """#699: a crash line posted where nobody typed, or the line of an
        earlier one edited."""
        self.out.append(f"{'📨 to' if earlier is None else '📝 edited in'} "
                        f"`{channel_key}`:\n{text}")
        return True

    def in_channel(self, channel_key: str):
        """This identity answering in another channel (#708)."""
        return _OtherChannel(self, channel_key)

    async def offer_suggestions(self, question: str, name: str,
                                choices) -> None:
        """W20: a near-miss name's corrected commands; `?pick <name>` on a
        later line runs one as typed (`?pick no` drops them)."""
        self.offered = (name, list(choices))
        self.out.append(question + " (" + " / ".join(
            f"`?pick {label}`" for label, _a in choices) + " / `?pick no`)")

    async def offer_choice(self, m, need, name: str, args, private: bool,
                           approval=None) -> None:
        """#633: the choice menu Discord posts under a refusal asking for a
        choice; `?choose <option>` on a later line runs the command again
        with it as an answer (`?choose cancel` drops the menu). An approved
        request's menu (L130) is the requester's, posted in their channel;
        its pick runs without asking again."""
        asker = str((approval or {}).get("user") or self.user_id)
        self.choice_offer = ("choice", name, list(args), approval, asker,
                             getattr(m, "id", None))
        what = need.asks("`", " / ")
        whose = (f" for {approval.get('user_name') or approval.get('user')}"
                 f" in `{approval.get('channel_key')}`"
                 if approval else "")
        self.out.append(f"🔽 menu{' (private)' if private else ''}{whose}: "
                        f"{need.prompt}: {what} (`?choose <option>` / "
                        f"`?choose cancel`)")

    # Discord's form field limit, so scenarios meet it.
    editor_limit = 4000

    async def offer_editor(self, form) -> None:
        """#735: the text a form would open with; `?save <text>` on a later
        line submits it (`\\n` a line break)."""
        self.editor_offer = form
        self.out.append(f"✏️ form{' (your text kept)' if form.problem else ''}"
                        f": {form.title}\n```\n{form.text}\n```\n"
                        f"(`?save <text>`, or `{form.line()}`)")

    async def offer_actions(self, m, eid: str, names) -> None:
        """#633: `!action list`'s buttons for the actions that take no
        target; `?choose <name>` presses one."""
        self.choice_offer = ("actions", eid, list(names),
                             getattr(m, "id", None))
        self.out.append("▶ buttons: " + " / ".join(f"`{n}`" for n in names))


class _OtherChannel:
    """`ctx` whose replies go to another channel, printed as posts there."""

    def __init__(self, ctx: "_Ctx", channel_key: str) -> None:
        self._ctx, self.channel_key = ctx, channel_key

    async def send(self, message: str) -> None:
        await self._ctx.post_to_channel(self.channel_key, message)

    def __getattr__(self, name):
        return getattr(self._ctx, name)


def _interpret_escapes(raw: str) -> str:
    """The escapes `\\n` and `\\t` as real characters: a `?file` line's text,
    and every command under FCS_REAL_LINES=1 (done before shlex, which
    keeps real newlines inside quotes)."""
    return raw.replace("\\n", "\n").replace("\\t", "\t")


def message_text(line: str) -> str:
    """The message a `?message` line stands for."""
    return line[len(_MESSAGE_PREFIX):].replace("⏎", "\n")


def chat_text(raw: str) -> str:
    """A scenario line as the command layer receives it: as typed, or
    with real line breaks under FCS_REAL_LINES=1."""
    return _interpret_escapes(raw) if os.environ.get("FCS_REAL_LINES") \
        else raw


def parse_scenarios(path: str) -> List[Tuple[int, str, List[str], "frozenset[str]"]]:
    """Return [(number, title, [command_line, ...], allows), ...] in file
    order. `allows` holds "errors" when the scenario's prose carries the
    HARNESS-ALLOWS-ERRORS opt-out tag (a deliberate error-handling test) and
    "assert" for HARNESS-ALLOWS-ASSERT-FAIL (a deliberately failing !assert)."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    out: List[Tuple[int, str, List[str], "frozenset[str]"]] = []
    for m in SCENARIO_RE.finditer(text):
        num = int(m.group(1))
        title = m.group(2).strip()
        body = m.group(3)
        low = body.lower()
        allows = frozenset(
            (["errors"] if _ALLOW_ERRORS_TAG in low else [])
            + (["assert"] if _ALLOW_ASSERT_TAG in low else [])
            + (["syntax"] if _ALLOW_SYNTAX_TAG in low else []))
        # Commands live ABOVE the "Expected:" prose. Stop collecting at
        # the Expected marker so prose lines that happen to start with
        # `!` (e.g. "!ent info shows ...", "!map renders ...") aren't
        # mistaken for commands.
        cmds: List[str] = []
        for ln in body.splitlines():
            if ln.strip().lower().startswith("expected:"):
                break
            if ln.startswith(("!", _TAB_PREFIX, _FILE_PREFIX, _BOARD_PREFIX,
                              "?pick ", "?choose ", "?save ", _MESSAGE_PREFIX)) \
                    or ln.startswith(_EXPECT_PREFIXES):
                cmds.append(ln)
        out.append((num, title, cmds, allows))
    return out


_EXPECT_PREFIXES = ("??", "?!")
_TAB_PREFIX = "?tab "
# `?message <text>`: a chat message of several lines (`⏎` a line break),
# cut into its commands as Discord and the GUI cut it.
_MESSAGE_PREFIX = "?message "
# `?file corrupt <path>` / `?file delete <path>`: damage a file of the
# scenario's server folder (a path relative to it), as a crash or a careless
# operator would, to test what a load does with it (`!as restart`).
# `?file set <path> <a.b.c> <json>` writes a JSON value at a dotted path of
# a JSON file and `?file replace <path> "<old>" "<new>"` replaces text in
# it: data in the shape an older build wrote. `?file list [<dir>]` names
# the files of the folder (or a folder in it), `?file show <path>` prints a
# text file's lines. `?file copy|move <path> <path>` copies a file (a new
# modification time) or moves a file or folder, as an operator would.
_FILE_PREFIX = "?file "
_FILE_USAGE = ("💥 Usage: ?file corrupt|delete <path> | set <path> <a.b.c> "
               "<json> | replace <path> \"<old>\" \"<new>\" | list [<dir>] | "
               "show <path> | copy|move <path> <path> | write <path> <text> "
               "| picture <path> (paths in the server folder)")


def _file_action(line: str, workspaces, ctx) -> List[str]:
    words = line[len(_FILE_PREFIX):].split(maxsplit=3)
    st = getattr(workspaces, "storage", None)
    if st is None or not words:
        return [_FILE_USAGE]
    if words[0] in ("set", "replace"):
        return _file_edit(line, words, st, ctx)
    if words[0] == "write" and len(words) >= 3:
        # A file an operator (or a GM's editor) wrote: the rest of the line,
        # `\n` a line break, as typed (a `!run` file, a hand-made system
        # file).
        rel, text = line[len(_FILE_PREFIX):].split(maxsplit=2)[1:]
        path = os.path.join(st.server_dir(ctx.guild_key), rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(_interpret_escapes(text) + "\n")
        st.rescan()
        return [f"(wrote {rel})"]
    if words[0] == "picture" and len(words) == 2:
        # A small PNG, as an operator puts one in a sprites folder.
        import struct
        import zlib

        def chunk(kind: bytes, data: bytes) -> bytes:
            return (struct.pack(">I", len(data)) + kind + data
                    + struct.pack(">I", zlib.crc32(kind + data)))
        path = os.path.join(st.server_dir(ctx.guild_key), words[1])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n"
                    + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2,
                                                 0, 0, 0))
                    + chunk(b"IDAT", zlib.compress(
                        (b"\0" + b"\xc0\x40\x20" * 8) * 8))
                    + chunk(b"IEND", b""))
        st.rescan()
        return [f"(drew {words[1]})"]
    if words[0] in ("copy", "move") and len(words) == 3:
        import shutil
        base = st.server_dir(ctx.guild_key)
        src, dest = os.path.join(base, words[1]), os.path.join(base, words[2])
        if not os.path.exists(src):
            return [f"💥 ?file: no file or folder {words[1]}"]
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if words[0] == "copy":
            shutil.copyfile(src, dest)
        else:
            shutil.move(src, dest)
        st.rescan()
        return [f"({words[0]} {words[1]} -> {words[2]})"]
    if words[0] == "list" and len(words) <= 2:
        path = os.path.join(st.server_dir(ctx.guild_key), *words[1:])
        if not os.path.isdir(path):
            return [f"💥 ?file: no folder {words[1] if len(words) > 1 else '.'}"]
        names = sorted(n for n in os.listdir(path)
                       if os.path.isfile(os.path.join(path, n)))
        return ["files: " + (" | ".join(names) if names else "(none)")]
    if words[0] == "show" and len(words) >= 2:
        # The rest of the line, spaces included, is the path.
        rel = line[len(_FILE_PREFIX):].split(maxsplit=1)[1].strip().strip('"')
        path = os.path.join(st.server_dir(ctx.guild_key), rel)
        if not os.path.isfile(path):
            return [f"💥 ?file: no file {rel}"]
        with open(path, encoding="utf-8") as f:
            return [ln.rstrip("\n") for ln in f]
    if len(words) != 2 or words[0] not in ("corrupt", "delete"):
        return [_FILE_USAGE]
    path = os.path.join(st.server_dir(ctx.guild_key), words[1])
    if not os.path.isfile(path):
        return [f"💥 ?file: no file {words[1]}"]
    if words[0] == "delete":
        os.remove(path)
        out = [f"(deleted {words[1]})"]
    else:
        with open(path, "r+", encoding="utf-8") as f:
            text = f.read()
            f.seek(0)
            f.write(text[:max(0, len(text) - 5)])
            f.truncate()
        out = [f"(cut the end off {words[1]})"]
    # The usage counter measures the folder again, as a restart would.
    st.rescan()
    return out


def _file_edit(line: str, words: List[str], st, ctx) -> List[str]:
    import json
    import shlex
    if len(words) < 4:
        return [_FILE_USAGE]
    path = os.path.join(st.server_dir(ctx.guild_key), words[1])
    if not os.path.isfile(path):
        return [f"💥 ?file: no file {words[1]}"]
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if words[0] == "replace":
        pair = shlex.split(line[len(_FILE_PREFIX):])[2:]
        if len(pair) != 2 or pair[0] not in text:
            return [f"💥 ?file replace: `{pair[0] if pair else ''}` isn't "
                    f"in {words[1]}" if pair else _FILE_USAGE]
        text = text.replace(pair[0], pair[1])
        out = [f"(replaced `{pair[0]}` in {words[1]})"]
    else:
        data = json.loads(text)
        keys = words[2].split(".")
        node = data
        for k in keys[:-1]:
            node = (node[int(k)] if isinstance(node, list)
                    else node.setdefault(k, {}))
        if isinstance(node, list):
            node[int(keys[-1])] = json.loads(words[3])
        else:
            node[keys[-1]] = json.loads(words[3])
        text = json.dumps(data, indent=1, sort_keys=True)
        out = [f"(set {words[2]} in {words[1]})"]
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    st.rescan()
    return out


# `?board list|state [reserve=<n>]`: the messages a `!list` / `!state`
# autoupdate board in the scenario's channel would show now (Discord-only
# in play), one `[message i/n]` line before each; a state board's map
# message reads `(the map board)`.
_BOARD_PREFIX = "?board "


def _board_reply(line: str, mgr, ctx) -> List[str]:
    import vtt_commands
    words = line[len(_BOARD_PREFIX):].split()
    if not words or words[0] not in vtt_commands.AUTOUPDATE_KINDS:
        return ["💥 Usage: ?board list|state [reserve=<n>]"]
    kind = words[0]
    given = next((w.split("=", 1)[1] for w in words[1:]
                  if w.startswith("reserve=")), None)
    mid = mgr.get_active_for_channel(ctx.channel_key)
    m = mgr.matches.get(mid) if mid else None
    if m is None:
        return ["(no match in this channel)"]
    try:
        slots = vtt_commands.autoupdate_reserve(m, kind, given)
    except vtt_commands.VTTError as e:
        return [f"❌ {e}"]
    text = vtt_commands.autoupdate_board_text(mgr, m, ctx.channel_key, kind)
    msgs = vtt_commands.autoupdate_board_messages(m, text, slots, kind)
    out: List[str] = []
    for i, msg in enumerate(msgs, 1):
        out.append(f"[message {i}/{len(msgs)}, "
                   f"{len(msg) if msg is not None else 0} characters]")
        out.append(msg if msg is not None else "(the map board)")
    return out


def _tab_reply(line: str, mgr, ctx) -> List[str]:
    """The reply for a `?tab <text>` line: what Tab does at its end."""
    from completion import apply_completion, complete, format_candidates
    text = line[len(_TAB_PREFIX):].strip()
    if len(text) >= 2 and text[0] == text[-1] == '"':
        text = text[1:-1]
    new, _listed = apply_completion(text, mgr, ctx)
    _start, cands = complete(text, mgr, ctx)
    return [f"→ {new!r}", "candidates: " + (format_candidates(cands)
                                            if cands else "(none)")]


def _check_expectation(line: str, previous: List[str]) -> str:
    """The transcript reply for a `?? text` / `?! text` line, checked
    against the previous command's reply."""
    want = line[2:].strip()
    if len(want) >= 2 and want[0] == want[-1] == '"':
        want = want[1:-1]
    reply = "\n".join(previous)
    if not want:
        return f"❌ Expectation failed: `{line}` has no text to look for."
    # `?? a >> b >> c`: the texts stand in the reply in this order.
    at, present = 0, True
    for piece in want.split(" >> "):
        i = reply.find(piece, at)
        if i < 0:
            present = False
            break
        at = i + len(piece)
    if line.startswith("??"):
        return ("✅ reply contains the text" if present else
                f"❌ Expectation failed: the reply doesn't contain {want!r}")
    return ("✅ reply doesn't contain the text" if not present else
            f"❌ Expectation failed: the reply contains {want!r}")


async def run_one(cmds: List[str]) -> List[Tuple[str, List[str]]]:
    """Run a scenario's commands against fresh workspaces (the local one
    unless `!as server <key>` switches). Returns
    [(command_line, [output_line, ...]), ...]. A `??` / `?!` line checks the
    reply of the command before it (see the module docstring)."""
    # Each scenario gets its own throwaway data folder, so every command
    # runs through the real storage commit (writes, limits, rollback) and
    # nothing persists past the scenario.
    import shutil
    import tempfile
    from storage import Storage
    data_root = tempfile.mkdtemp(prefix="fcs_data_")
    workspaces = Workspaces()
    workspaces.storage = Storage(data_root)
    workspaces.storage.attach_crash_log(workspaces)
    try:
        return await _run_cmds(cmds, workspaces)
    finally:
        shutil.rmtree(data_root, ignore_errors=True)


async def _run_cmds(cmds: List[str], workspaces) -> List[Tuple[str, List[str]]]:
    from storage import reload_workspaces
    ctx = _Ctx()
    ctx.restart_workspaces = lambda: reload_workspaces(workspaces)
    workspaces.alert_poster = ctx.post_alert
    transcript: List[Tuple[str, List[str]]] = []
    previous: List[str] = []
    for line in cmds:
        if line.startswith(_EXPECT_PREFIXES):
            transcript.append((line, [_check_expectation(line, previous)]))
            continue
        if line.startswith(_FILE_PREFIX):
            out = _file_action(line, workspaces, ctx)
            transcript.append((line, out))
            previous = out
            continue
        if line.startswith(_BOARD_PREFIX):
            try:
                out = _board_reply(line, workspaces.get(ctx.guild_key), ctx)
            except Exception as e:  # noqa: BLE001 - surface as a flagged failure
                out = [f"💥 Uncaught: {type(e).__name__}: {e}"]
            transcript.append((line, out))
            previous = out
            continue
        if line.startswith("?save "):
            # #735: submit the last `!edit` form with this text.
            form, ctx.editor_offer = getattr(ctx, "editor_offer", None), None
            ctx.out = []
            if form is None:
                ctx.out.append("💥 ?save: no form is open")
            else:
                try:
                    await registry.run(
                        "edit", form.save_args(_interpret_escapes(
                            line[len("?save "):])), ctx,
                        workspaces.get(ctx.guild_key))
                except Exception as e:  # noqa: BLE001
                    ctx.out.append(f"💥 Uncaught: {type(e).__name__}: {e}")
            transcript.append((line, ctx.out))
            previous = ctx.out
            continue
        if line.startswith("?choose "):
            # #633: answer the last choice menu or press an action button,
            # as a click would (the command runs again as typed).
            pick = line[len("?choose "):].strip()
            offer = getattr(ctx, "choice_offer", None)
            ctx.choice_offer = None
            run = None
            if offer is None:
                out = ["💥 ?choose: nothing was offered"]
            elif pick.lower() == "cancel":
                out = ["(menu dropped)"]
            elif offer[0] == "actions":
                if pick in offer[2]:
                    run = ("action", [offer[1], pick])
                    out = None
                else:
                    out = [f"(no such button: `{pick}`)"]
            else:
                from vtt_commands import answer_token
                run = (offer[1], list(offer[2]) + [answer_token(pick)])
                out = None
            if run is None:
                transcript.append((line, out))
                previous = out
                continue
            ctx.out = []
            # L134: a click acts on the match it was posted for, as the
            # Discord adapter's _run_as_click does.
            import vtt_commands
            mgr_ = workspaces.get(ctx.guild_key)
            mid = offer[-1]
            approval = offer[3] if offer[0] == "choice" else None
            ma_token = vtt_commands.MENU_APPROVAL.set(
                dict(approval, name=run[0], args=list(run[1]))
                if approval else None)
            ab_token = (vtt_commands.APPROVED_BY.set(approval.get("by"))
                        if approval else None)
            asker = offer[4] if offer[0] == "choice" else None
            m_ = mgr_.matches.get(mid) if mid else None
            try:
                if asker is not None and asker != ctx.user_id and not (
                        m_ is not None and vtt_commands.caller_hosts(ctx, m_)):
                    # The person who used the action, or a host (as the
                    # Discord menu's _may).
                    ctx.out.append("❌ This choice is for the person who "
                                   "used the action (or a host).")
                    ctx.choice_offer = offer    # the menu stays up
                elif mid is not None and mid not in mgr_.matches:
                    ctx.out.append(f"❌ Match `{mid}` no longer exists; "
                                   f"this button no longer does anything.")
                else:
                    with vtt_commands._channel_pointed_at(
                            mgr_, ctx.channel_key, mid):
                        await registry.run(run[0], run[1], ctx, mgr_)
            except Exception as e:  # noqa: BLE001
                ctx.out.append(f"💥 Uncaught: {type(e).__name__}: {e}")
            finally:
                if ab_token is not None:
                    vtt_commands.APPROVED_BY.reset(ab_token)
                vtt_commands.MENU_APPROVAL.reset(ma_token)
            transcript.append((line, list(ctx.out)))
            previous = list(ctx.out)
            continue
        if line.startswith("?pick "):
            # W20: answer the last "did you mean" offer, as a click would.
            label = line[len("?pick "):].strip()
            offered = getattr(ctx, "offered", None)
            ctx.offered = None
            pick = None
            if offered is not None:
                pick = next((a for lb, a in offered[1] if lb == label), None)
            if pick is None:
                out = ([f"(no offer taken: `{label}`)"] if offered or
                       label == "no" else ["💥 ?pick: nothing was offered"])
                transcript.append((line, out))
                previous = out
                continue
            ctx.out = []
            try:
                await registry.run(offered[0], pick, ctx,
                                   workspaces.get(ctx.guild_key))
            except Exception as e:  # noqa: BLE001
                ctx.out.append(f"💥 Uncaught: {type(e).__name__}: {e}")
            transcript.append((line, list(ctx.out)))
            previous = list(ctx.out)
            continue
        if line.startswith(_TAB_PREFIX):
            try:
                out = _tab_reply(line, workspaces.get(ctx.guild_key), ctx)
            except Exception as e:  # noqa: BLE001 - surface as a flagged failure
                out = [f"💥 Uncaught: {type(e).__name__}: {e}"]
            transcript.append((line, out))
            previous = out
            continue
        ctx.out = []
        if line.startswith(_MESSAGE_PREFIX):
            import vtt_commands
            typed = [c.strip().lstrip("!") for c in
                     vtt_commands.message_commands(message_text(line))
                     if c.strip().startswith("!")]
        else:
            typed = [chat_text(line.lstrip("!"))]
        for body in typed:
            try:
                parts = split_command_line(body)
            except ValueError as e:
                ctx.out.append(f"💥 shlex parse error: {e}")
                continue
            if not parts:
                continue
            try:
                mgr = workspaces.get(ctx.guild_key)
                await registry.run(parts[0], parts[1:], ctx, mgr)
            except Exception as e:  # noqa: BLE001 - a flagged failure
                ctx.out.append(f"💥 Uncaught: {type(e).__name__}: {e}")
        transcript.append((line, list(ctx.out)))
        previous = list(ctx.out)
    return transcript


def _flagged(transcript: List[Tuple[str, List[str]]],
             allows: "frozenset[str]" = frozenset()) -> List[Tuple[str, str]]:
    """Return [(command, output_line), ...] for every flagged failure. 💥 /
    Syntax error always flag; a top-level ❌ Runtime/Unexpected error flags too
    unless the scenario opted out ("errors" in allows); a failed !assert
    flags unless "assert" is in allows."""
    # A scenario testing the wording of a parse refusal (L118) opts out
    # of the Syntax error marker with HARNESS-ALLOWS-SYNTAX-ERRORS.
    markers = () if "syntax" in allows else _FAILURE_MARKERS
    if "errors" not in allows:
        markers = markers + _ERROR_MARKERS
    if "assert" not in allows:
        markers = markers + _ASSERT_MARKERS
    hits = []
    for cmd, outs in transcript:
        # `!as crash` is the error log's test hook: its 💥 is the point,
        # typed or as a `!batch` line.
        crash_hook = re.search(r"(^!|;\s*)as crash\b", cmd) is not None
        for o in outs:
            if crash_hook and o.startswith("💥 Unexpected error (ref "):
                continue
            if any(marker in o for marker in markers) \
                    or _CRASH_RE.search(o) or (
                        "errors" not in allows
                        and _ACTION_ERROR_RE.search(o)):
                hits.append((cmd, o))
    return hits


_HEADER_RE = re.compile(r"^SCENARIO (\d+)\b", re.MULTILINE)


# #583: a reply that refuses goes through `refuse()` (logic.py), never a
# `.send(` of text starting with ❌; this scan fails the run on one.
_REFUSAL_SOURCES = ("vtt_commands.py", "reactions.py", "action.py",
                    "formula.py", "logic.py", "damage.py", "prefab.py",
                    "storage.py")
_UNMARKED_SEND_RE = re.compile(
    r"\.send\(\s*\(?\s*(?:f|r|rf|fr)?[\"']❌")


def unmarked_send_sites() -> List[str]:
    """`file:line` of every `.send(` whose text starts with a ❌ literal."""
    here = os.path.dirname(os.path.abspath(__file__))
    out = []
    for name in _REFUSAL_SOURCES:
        with open(os.path.join(here, name), encoding="utf-8") as f:
            text = f.read()
        for mt in _UNMARKED_SEND_RE.finditer(text):
            out.append(f"{name}:{text.count(chr(10), 0, mt.start()) + 1}")
    return out


def header_problems(path: str,
                    scenarios: List[Tuple[int, str, List[str], bool]]) -> List[str]:
    """Cross-check every `SCENARIO N` header line against what SCENARIO_RE
    actually parsed. A header the regex misses (e.g. no blank line before it,
    or no dashes underline) is silently folded into the PREVIOUS scenario's
    Expected: prose — where command collection has already stopped — so its
    commands never run. That hid scenarios 230/232/236 for a long stretch.
    Also reports duplicate numbers. Returns human-readable problem lines."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    headers = [int(n) for n in _HEADER_RE.findall(text)]
    parsed = [s[0] for s in scenarios]
    problems = []
    unparsed = sorted(set(headers) - set(parsed))
    if unparsed:
        problems.append(
            f"header(s) not parsed (need a blank line before + a dashes "
            f"line after): {unparsed}")
    dupes = sorted({n for n in headers if headers.count(n) > 1})
    if dupes:
        problems.append(f"duplicate scenario number(s): {dupes}")
    return problems


def scenario_prose(path: str) -> Dict[int, str]:
    """{number: the scenario's prose from `Expected:` on} — for --review."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    out: Dict[int, str] = {}
    for m in SCENARIO_RE.finditer(text):
        body = m.group(3)
        idx = body.lower().find("\nexpected:")
        if body.lower().startswith("expected:"):
            idx = 0
        out[int(m.group(1))] = body[idx:].strip() if idx >= 0 else ""
    return out


def _print_review(num: int, title: str, transcript, prose: str) -> None:
    """Every command with its FULL reply, then the scenario's prose, so the
    two can be read side by side (the prose is documentation nobody checks
    by machine; this is the quick way to spot it drifting)."""
    print(f"\n{'=' * 72}\nSCENARIO {num} — {title}\n{'=' * 72}")
    for cmd, outs in transcript:
        print(f"> {cmd}")
        for o in outs:
            for ln in o.splitlines() or [""]:
                print(f"    {ln}")
    print(f"{'-' * 72}\n{prose}")


async def main_async(args: argparse.Namespace) -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    seq_path = os.path.join(here, "test_sequences.txt")
    scenarios = parse_scenarios(seq_path)
    problems = header_problems(seq_path, scenarios)
    problems += [f"a ❌ reply sent past refuse() (#583) at {site}"
                 for site in unmarked_send_sites()]
    if problems:
        for p in problems:
            print(f"❌ test_sequences.txt: {p}")
        return 1

    if args.list:
        for num, title, _, _ in scenarios:
            print(f"{num:>4}  {title}")
        return 0

    wanted = set(args.scenarios)
    if wanted:
        scenarios = [s for s in scenarios if s[0] in wanted]
        missing = wanted - {s[0] for s in scenarios}
        if missing:
            print(f"⚠️ no such scenario(s): {sorted(missing)}")

    prose = scenario_prose(seq_path) if args.review else {}
    total_fail = 0
    for num, title, cmds, allows in scenarios:
        transcript = await run_one(cmds)
        hits = _flagged(transcript, allows)
        if args.review:
            _print_review(num, title, transcript, prose.get(num, ""))
        if args.verbose:
            print(f"\n=== SCENARIO {num} — {title} ===")
            for cmd, outs in transcript:
                joined = " / ".join(o.replace("\n", " ⏎ ") for o in outs)
                print(f"> {cmd[:60]:60} | {joined[:90]}")
        if hits:
            total_fail += 1
            print(f"\n❌ SCENARIO {num} — {title}")
            for cmd, o in hits:
                print(f"    {cmd[:70]}")
                print(f"      → {o.splitlines()[0][:100]}")

    print(
        f"\n{len(scenarios)} scenario(s) run; "
        f"{total_fail} with flagged failures."
    )
    if _bindings_check():
        total_fail += 1
    from tools.make_reference import stale_pages
    stale = stale_pages()
    if stale:
        total_fail += 1
        print(f"❌ Out of date: {', '.join(stale)} (#700). Run python "
              f"tools/make_reference.py.")
    return 1 if total_fail else 0


def _bindings_check() -> bool:
    """FCS_BINDINGS_CHECK=1 (#427): compare the bindings each kind of fire
    site supplied during the run with formula.HOOK_BINDINGS. A name a site
    supplied that the table lacks fails the run (the binding lint would
    call it unsupplied); table names no site supplied are listed only, as
    the suite needn't reach every path. FCS_BINDINGS_DUMP=<file> writes
    what was recorded as JSON."""
    import json
    import os
    import logic
    import formula
    rec = logic.BINDINGS_RECORD
    if rec is None:
        return False
    dump = os.environ.get("FCS_BINDINGS_DUMP")
    if dump:
        with open(dump, "w", encoding="utf-8") as fh:
            json.dump({k: sorted(v) for k, v in sorted(rec.items())}, fh,
                      indent=1)
    table = formula.HOOK_BINDINGS
    bad = []
    for kind, names in sorted(rec.items()):
        known = formula.hook_bindings(kind)
        if known is None:
            bad.append(f"  {kind}: not in HOOK_BINDINGS ({sorted(names)})")
            continue
        extra = sorted(set(names) - set(known))
        if extra:
            bad.append(f"  {kind}: supplies {extra}, not in the table")
    unseen = sorted(k for k in table if k not in rec)
    print(f"\nBindings check: {len(rec)} kind(s) recorded, "
          f"{len(bad)} mismatch(es).")
    for line in bad:
        print(line)
    if unseen:
        print(f"  (not reached by the suite: {', '.join(unseen)})")
    return bool(bad)


def main() -> None:
    # File commands (!store / !run / !history export|import) are confined to
    # vtt_commands.SAVES_DIR. Point it at a throwaway folder for the run, so
    # scenarios never touch — or leave junk in — a real `saves/` folder that
    # holds someone's campaign files.
    import shutil
    import tempfile
    import vtt_commands
    scratch = tempfile.mkdtemp(prefix="fcs_scenarios_")
    vtt_commands.SAVES_DIR = scratch
    try:
        _main()
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _main() -> None:
    ap = argparse.ArgumentParser(description="Run test_sequences.txt scenarios.")
    ap.add_argument("scenarios", nargs="*", type=int,
                    help="scenario numbers to run (default: all)")
    ap.add_argument("-v", "--verbose", action="store_true",
                    help="print a per-command transcript")
    ap.add_argument("--list", action="store_true",
                    help="list scenario numbers and titles, then exit")
    ap.add_argument("--review", action="store_true",
                    help="print every command's full reply followed by the "
                         "scenario's Expected prose, to compare the two")
    args = ap.parse_args()
    sys.exit(asyncio.run(main_async(args)))


if __name__ == "__main__":
    main()
