"""action.py — the action subsystem.

Actions are GM-defined effect bundles stored under entity vars at any
path ending in `<container>.actions.<name>`. The full vars subtree at
that name is an Action dict:

    {
        "body": "<formula program with cmd()/source/fail extensions>",
        "description": "<human-readable explanation>",   # optional
        "target":      "entity|location|entity_list|location_list|none",
                                                          # optional, default "none"
    }

Discovery walks the entity's whole vars tree (subject to
action_container_mode / action_container_paths) and surfaces every
such dict as an available action. The body is run when the player
issues `!action <eid> <name> [target] [k=v ...]` (or the equivalent
`!ent <eid> action <name> ...`). The runner is transactional: it
captures pre-state, suspends the dispatcher's per-command snapshots
for the duration of the body (so a single action is one undo unit),
runs the body, and on any failure rolls back to the captured state.

Three runtime concepts the body language adds on top of plain
formulas:

  cmd(line)         dispatch a `!command` from inside an action,
                    subject to action_cmd_allowlist
  fail(message)     abort the body cleanly; the runner rolls back,
                    surfaces `❌ <action>: <message>`, and does NOT
                    fire on_action_used (unlike a successful body)
  source            a proxy bound to the enclosing container; reads
                    and writes pass through to `entity.vars.<container>`.
                    For a top-level action (no enclosing container)
                    `source` aliases the entity's vars root, so
                    `source.<path>` is equivalent to
                    `entity[self].<path>`. Reserved name — cannot be
                    used as a vars key.

  target            the resolved target token(s) — shape depends on
                    the action's declared target type
  args              a dict view over the GM-supplied key=value tokens

The implementation lives here (data shape + proxies + runner) rather
than in logic.py so the domain model stays browsable in one file. The
formula sandbox (formula.py) gains the new builtins; the command
surface (vtt_commands.py) gains `!action`.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import copy
import json
import math
import re
import contextvars
from typing import Callable, Any, Dict, List, Optional, Set, Tuple, TYPE_CHECKING

from logic import (SHARE_HITS, typed_data, say_plain_text, EVERY_ACTION_WORDS, DataProxy, Lines, VTTError, soft_breaks, held_arrivals, NotFound, FACING_VECTORS, CARDINAL_DIRECTIONS, same_value, CROSS_MATCH_GUARD, VAR_READER, normalize_tags, caller_capabilities, MATCH_CAPABILITIES,
                   ACTIONS_USED_MAX,
                   check_tag_filter, tag_filter_matches, tag_filter_empty,
                   RULES_REGISTRY)
import action_changes as _changes

# The other-matches guards of the action levels running now, outermost
# first (each a run_action's `cross`): a level that changes another match
# saves it for every level above that hasn't yet.
_CROSS_LEVELS: "contextvars.ContextVar[tuple]" = contextvars.ContextVar(
    "vtt_cross_levels", default=())

if TYPE_CHECKING:
    from logic import Match, Entity


class _BufferCtx:
    """Synchronous reply sink used for the command dispatch an action
    body performs via cmd() (and for nested sub-actions).

    The crux: the formula engine is SYNCHRONOUS, but command handlers
    are async and a real reply context (e.g. the Discord bot) awaits a
    network round-trip inside send(). A synchronous formula can't await
    that. _BufferCtx.send is a coroutine that completes WITHOUT a real
    suspension point (it just appends to a list), so the sync engine
    can drive a dispatched command to completion by pumping the
    coroutine (see _sync_dispatch) — there's no pending future to wait
    on. The buffered lines are flushed through the REAL awaitable
    reply context after the top-level action finishes, back in async
    land where awaiting is legal.

    channel_key mirrors the real context so active-match lookups inside
    the dispatched command resolve to the same match."""

    def __init__(self, channel_key: str, user_id: Optional[str] = None,
                 user_name: Optional[str] = None):
        self.channel_key = channel_key
        # Who ran the action: every identity check a cmd() line meets
        # (a transfer into another match needs its host) sees that user. An
        # identity-less context passed those checks (the gate's no-op for
        # single-operator surfaces), so a cmd() line reached any match.
        # Never an administrator (`is_admin` unset: default-deny).
        self.user_id = user_id
        self.user_name = user_name
        self.out: List[str] = []

    @classmethod
    def for_ctx(cls, ctx: Any) -> "_BufferCtx":
        out = cls(getattr(ctx, "channel_key", "CLI"),
                  getattr(ctx, "user_id", None),
                  getattr(ctx, "user_name", None))
        # The runner's per-match capabilities (#190: `gm` hosts every
        # match, `templates`...) carry over like its identity; the
        # server-wide ones don't, as the administrator flag doesn't.
        out.capabilities = sorted(caller_capabilities(ctx)
                                  & MATCH_CAPABILITIES)
        return out

    async def send(self, message: str) -> None:
        self.out.append(message)


# Reserved subkey under any vars container that holds the action
# dictionary. A container with a key named "actions" whose value is a
# dict has each child of that dict treated as an Action definition.
ACTIONS_KEY = "actions"
# The container path of an action a status grants (#412): `status:<name>`
# (no var path holds a `:`), so `source` reads and writes the instance.
STATUS_SOURCE_PREFIX = "status:"
# A zone's actions (#338) sit at `zone:<name>.actions.<action>`.
ZONE_SOURCE_PREFIX = "zone:"

# Action tags (#234). An action's own `tags` stay with it; a container's
# `action_tags` (any dict above an action: the vars root, an item, an
# `actions` dict, a mount slot) reach every action below it; an
# `exclude_inherited_action_tags` (`all` / `*`, or tags) on an action or a
# container cuts the tags arriving from above, for everything at and below
# it. Statuses forbid or block actions by their final tags (logic.py,
# Match.action_restrictions).
ACTION_OWN_TAGS_KEY = "tags"
# Action fields filtering an entity / corpse target by the target's tags.
TARGET_TAG_FIELDS = ("target_requires_tags", "target_refuses_tags")
# Action fields filtering the acting unit by its own tags (#356).
ACTOR_TAG_FIELDS = ("actor_requires_tags", "actor_refuses_tags")
ACTION_TAGS_KEY = "action_tags"
ACTION_TAG_EXCLUDE_KEY = "exclude_inherited_action_tags"
# Keys of an `actions` dict read as the dict's own tag fields, never as
# actions.
_ACTIONS_DICT_FIELDS = (ACTION_TAGS_KEY, ACTION_TAG_EXCLUDE_KEY)

# Allowed values for an Action dict's `target` field. Anything else at
# definition time is a validation error.
ALLOWED_TARGET_TYPES = frozenset({
    "entity", "location", "entity_list", "location_list", "none",
    # Corpse targets: the input is a corpse id (string). The runner
    # binds `target` to that id; the body uses it via revive(target)
    # / has_corpse(target) / corpse_at(target). `corpse_list` accepts
    # multiple ids (loopable in the body).
    "corpse", "corpse_list",
    # Zone targets (#311): a zone's name, checked and seen through the
    # channel's view; the body reads `target.name`, `.cells`, `.map`,
    # `.def`, `.owner` (ZoneTarget), and the zone functions take it whole.
    "zone", "zone_list",
})
ZONE_TARGET_TYPES = ("zone", "zone_list")

# Reserved bindings the action body language injects into the eval
# namespace. The GM cannot use these as vars keys at the affected paths
# (the validator + the cmd dispatcher refuse them).
ACTION_RESERVED_BINDINGS = frozenset({
    "source", "target", "args", "cmd", "fail",
})


class ActionFail(Exception):
    """Raised by fail(...) inside an action body to abort the body
    cleanly. The runner catches this, rolls back to pre-state, and
    replies `❌ <action>: [<reason>] <message>` (reason is dropped
    from the prefix when empty). NOT a FormulaError — that would be
    caught and re-wrapped by the formula engine; ActionFail bubbles
    past the engine's catch so the runner can see it.

    `reason` is a free-form GM-chosen tag — "cost", "out_of_range",
    "invalid_target", etc. — surfaced to on_action_failed passives
    via the `fail_reason` binding. Empty string means "no reason
    tag" (the single-arg `fail("msg")` form)."""

    def __init__(self, message: str, *, reason: str = "",
                 refund: bool = False):
        super().__init__(message)
        self.message = message
        self.reason = reason
        # fail(refund) (#36): a body failing after reactions ran rolls the
        # whole exchange back, the reactions' effects too.
        self.refund = refund


class ReactPointNeeded(BaseException):
    """An action a formula started inside a resolving step (a body, a cost,
    a reaction's half) has units that may react to it and a window must
    open (#36, an automatic react point). Raised from use_action and
    carried up to the step that runs the outermost action
    (reactions._run_step), which rolls the step back, opens the window and
    replays the step from its start once the window closes. A
    BaseException, so the formula engine and the passive runners, which
    catch Exception, let it pass."""

    def __init__(self, exchange: Dict[str, Any], lines: List[str]):
        super().__init__("react point")
        self.exchange = exchange
        self.lines = lines


# The resolving step a react point belongs to (reactions._run_step sets it
# around the step's run_action): its exchange, the step key, the replay
# records of its react points and the counter of use_action calls.
REACT_STEP: "contextvars.ContextVar[Optional[Dict[str, Any]]]" = \
    contextvars.ContextVar("vtt_react_step", default=None)
# What starts an action now (#36): (chain depth, reactable). A reaction's
# half runs at its exchange's depth + 1; an action's own body at its depth.
REACT_ORIGIN: "contextvars.ContextVar[Optional[Tuple[int, bool]]]" = \
    contextvars.ContextVar("vtt_react_origin", default=None)
# The action whose programs run now: (its actor, its full path). A
# deal_damage / heal in it defaults to that unit and action (#25); a
# reaction's half runs as its own action, so it names the reacting unit.
ACTION_ORIGIN: "contextvars.ContextVar[Optional[Tuple[str, str]]]" = \
    contextvars.ContextVar("vtt_action_origin", default=None)
# How many action hooks (on_action_used, on_action_used_on_target,
# on_action_failed) are running inside one another. An action their passives
# start counts toward action_recursion_limit like one its body starts: a
# passive answering its own action went on to Python's stack limit.
ACTION_HOOK_DEPTH: "contextvars.ContextVar[int]" = \
    contextvars.ContextVar("vtt_action_hook_depth", default=0)
# The actions one top-level action has started so far, a one-number list
# (action_chain_limit): one that starts itself twice doubles at every level,
# within action_recursion_limit.
ACTION_RUNS: "contextvars.ContextVar[Optional[List[int]]]" = \
    contextvars.ContextVar("vtt_action_runs", default=None)
# Set while a typed `!action` (or `!ent action`) runs (#308): the action
# and the actions its programs start with use_action are judged by
# actions_need_own_turn / own_turn; passives, hooks, watchers, `!eval` and
# reactions start theirs freely.
TYPED_ACTION: "contextvars.ContextVar[bool]" = \
    contextvars.ContextVar("vtt_typed_action", default=False)
# Whether the use of the action whose programs run now is logged (#307):
# {"count": None (the default: logged unless refunded) | True | False},
# set by count_use(). run_action sets it around its programs.
ACTION_USE_STATE: "contextvars.ContextVar[Optional[Dict[str, Any]]]" = \
    contextvars.ContextVar("vtt_action_use_state", default=None)


class _RefundWord(str):
    """The word `refund` bound in action bodies, which fail() reads."""


REFUND = _RefundWord("refund")


class ActionValidationError(VTTError):
    """Raised when an action dict's shape (or body's syntax) is
    invalid at definition time. Subclass of VTTError so the command
    dispatcher's standard `❌ <error>` path catches it."""
    pass


# Answer tokens (any case) that mean "abort this action" at a prompt.
CHOICE_CANCEL_TOKENS = frozenset({"cancel", "__cancel__"})

# Sentinel for "the supplied answer matched no option".
_CHOICE_MISS = object()
# A choice function given no `default=`.
_NO_DEFAULT = object()


class ChoiceNeeded(Exception):
    """A choice an action body asks for (choose() / choose_number() /
    choose_many() / choose_split()), and how an answer to it reads.

    Raised by those bindings when no answer was supplied. The TOP-LEVEL
    run_action catches it, rolls back the attempt, obtains an answer
    (interactively, or fails cleanly if the surface can't prompt), appends
    it to the answer queue, and re-runs the body from the top: the replay
    model. Not an ActionFail (the action isn't aborting) and not a
    FormulaError (the formula engine must let it pass through to the
    runner: it's in eval_program's unwrapped-exception set).

    `kind`: "one" (an option of the list), "number" (`lo`..`hi`), "many"
    (#692: `count` options of the list, `up_to` fewer, an option again with
    `repeat`) or "split" (#719: `count` shared out over the options, all of
    it unless `up_to`, `each_max` at most per option)."""

    def __init__(self, prompt: str, options: Optional[List[Any]] = None, *,
                 lo: Optional[int] = None, hi: Optional[int] = None,
                 kind: Optional[str] = None, count: int = 0,
                 up_to: bool = False, repeat: bool = False,
                 each_max: Optional[List[Optional[int]]] = None):
        super().__init__(prompt)
        self.prompt = prompt
        self.options = options
        self.lo = lo
        self.hi = hi
        self.kind = kind or ("number" if options is None else "one")
        self.count = count
        self.up_to = up_to
        self.repeat = repeat
        # One entry per option (None: no limit of its own).
        self.each_max = each_max
        # Why the last answer typed at a prompt didn't do; the surface
        # shows it as it asks again.
        self.problem = ""

    # -- how the question reads ----------------------------------------

    def _names(self, mark: str = "") -> List[str]:
        """The options as listed, a split's own limits beside them."""
        out = []
        for i, o in enumerate(self.options or []):
            top = self.each_max[i] if self.each_max else None
            out.append(f"{mark}{o}{mark}"
                       + (f" (at most {top})" if top is not None else ""))
        return out

    def how_many(self) -> str:
        """What a "many" or "split" choice takes, in words ("" for the
        others)."""
        if self.kind == "many":
            return ((f"pick up to {self.count}" if self.up_to else
                     f"pick {self.count}")
                    + (", an option again if you like"
                       if self.repeat else ""))
        if self.kind == "split":
            return (f"share out up to {self.count}" if self.up_to else
                    f"share out {self.count}")
        return ""

    def asks(self, mark: str = "", sep: str = ", ") -> str:
        """What may be answered, for a refusal or a printed menu."""
        if self.kind == "number":
            return f"a number from {self.lo} to {self.hi}"
        names = sep.join(self._names(mark))
        more = self.how_many()
        return f"{more}: {names}" if more else names

    def example(self) -> str:
        """The `answer=` word's form."""
        opts = [str(o) for o in self.options or []]
        if self.kind == "many":
            if self.repeat:
                # One of each, the first again for what is left.
                each = opts[:max(1, min(self.count, 3))]
                more = 0 if self.up_to else self.count - len(each)
                picks = [f"{o}:{more + 1}" if more and i == 0 else o
                         for i, o in enumerate(each)]
            else:
                picks = opts[:max(1, min(self.count, 3) if self.up_to
                                  else self.count)]
            text = ",".join(picks)
        elif self.kind == "split":
            tops = self.each_max or [None] * len(opts)
            left, got = self.count, [0] * len(opts)
            for i, top in enumerate(tops[:2]):
                n = max(1, left // 2)
                got[i] = min(n, left, top if top is not None else n)
                left -= got[i]
            for i in [*range(2, len(opts)), *range(min(2, len(opts)))]:
                top = tops[i]
                n = left if top is None else min(left, top - got[i])
                got[i] += n
                left -= n
            text = ",".join(f"{o}:{n}" for o, n in zip(opts, got) if n)
        else:
            return "answer=<value>"
        # (A word with a space in it is typed in quotes.)
        return f'"answer={text}"' if " " in text else f"answer={text}"

    # -- reading an answer ---------------------------------------------

    def _pieces(self, raw: str) -> List[Tuple[int, int]]:
        """An `a,b,c` / `a:3,b:2` answer as (option index, amount) pairs.
        The options' own texts are looked for, the longest first, so one
        holding a comma or a colon reads as itself."""
        opts = [str(o) for o in self.options or []]
        order = sorted(range(len(opts)), key=lambda i: -len(opts[i]))
        # (`fire:2` picks an option twice where it may be picked again.)
        tail = re.compile(
            r"\s*:\s*(\d+)\s*(?:,|$)" if self.kind == "split" else
            r"\s*(?::\s*(\d+)\s*)?(?:,|$)" if self.repeat else
            r"\s*()(?:,|$)")
        out: List[Tuple[int, int]] = []
        taken: Dict[int, int] = {}
        pos = 0
        while pos < len(raw):
            if raw[pos].isspace() or raw[pos] == ",":
                pos += 1
                continue
            hit = None
            for i in order:
                if opts[i] and raw.startswith(opts[i], pos):
                    mo = tail.match(raw, pos + len(opts[i]))
                    if mo is not None and (hit is None or
                                           (opts[i] == opts[hit[0]]
                                            and taken.get(hit[0]))):
                        # Of options that read alike, the next one not
                        # taken yet.
                        hit = (i, mo)
            if hit is None:
                word = raw[pos:].split(",", 1)[0].strip()
                name, _, n = word.rpartition(":")
                if self.kind == "split" and (
                        word in opts or name.strip() in opts):
                    raise ValueError(
                        f"`{word}` needs a whole number after the colon "
                        f"(`{(name.strip() if name.strip() in opts else word)}"
                        f":2`)")
                raise ValueError(f"`{word}` is no option")
            i, mo = hit
            taken[i] = taken.get(i, 0) + 1
            out.append((i, int(mo.group(1)) if mo.group(1) else 1))
            pos = mo.end()
        return out

    def _read_many(self, raw: Any) -> List[Any]:
        opts = self.options or []
        if isinstance(raw, (list, tuple)):
            pairs = []
            left = list(range(len(opts)))
            for v in raw:
                hit = _match_option(v, opts)
                if hit is _CHOICE_MISS:
                    raise ValueError(f"`{v}` is no option")
                same = [i for i in range(len(opts))
                        if str(opts[i]) == str(hit)]
                i = next((i for i in same if i in left), same[0])
                if i in left:
                    left.remove(i)
                pairs.append((i, 1))
        else:
            pairs = self._pieces(str(raw))
        if not self.repeat:
            seen = set()
            for i, _n in pairs:
                if i in seen:
                    raise ValueError(f"`{opts[i]}` is picked twice")
                seen.add(i)
        n = sum(k for _i, k in pairs)
        if n > self.count or (n < self.count and not self.up_to):
            raise ValueError(f"{n} picked; {self.how_many()}")
        return [opts[i] for i, k in pairs for _ in range(k)]

    def _read_split(self, raw: Any) -> Dict[str, int]:
        opts = self.options or []
        if isinstance(raw, dict):
            pairs = []
            for k, v in raw.items():
                i = next((i for i, o in enumerate(opts)
                          if str(o) == str(k)), None)
                if i is None:
                    raise ValueError(f"`{k}` is no option")
                if not isinstance(v, int) or isinstance(v, bool) or v < 0:
                    raise ValueError(f"`{k}` needs a whole number")
                pairs.append((i, v))
        else:
            pairs = self._pieces(str(raw))
        out: Dict[str, int] = {}
        for i, n in pairs:
            top = self.each_max[i] if self.each_max else None
            name = str(opts[i])
            if name in out:
                raise ValueError(f"`{name}` is named twice")
            if top is not None and n > top:
                raise ValueError(f"`{name}` takes at most {top}, got {n}")
            out[name] = n
        total = sum(out.values())
        if total > self.count or (total < self.count and not self.up_to):
            raise ValueError(f"the amounts come to {total}; "
                             f"{self.how_many()}")
        return {k: n for k, n in out.items() if n}

    def read_amounts(self, nums: List[int]) -> Any:
        """The value a form with a number per option gives: a "split"'s
        amounts, or how often each option is picked where one may be
        picked again."""
        pairs = [(str(o), n) for o, n in zip(self.options or [], nums) if n]
        if self.kind == "split":
            return self._read_split(dict(pairs))
        if sum(n for _o, n in pairs) > self.count:
            raise ValueError(f"{sum(n for _o, n in pairs)} picked; "
                             f"{self.how_many()}")
        return self._read_many([o for o, n in zip(self.options or [], nums)
                                for _ in range(n)])

    def read(self, raw: Any) -> Any:
        """The value answer `raw` gives the body. ValueError says why it
        doesn't do."""
        if self.kind == "number":
            try:
                n = int(raw)
            except (TypeError, ValueError):
                raise ValueError(f"`{raw}` is no whole number")
            if not (self.lo <= n <= self.hi):
                raise ValueError(f"{n} is out of range "
                                 f"[{self.lo},{self.hi}]")
            return n
        if self.kind == "one":
            got = _match_option(raw, self.options)
            if got is _CHOICE_MISS:
                raise ValueError(f"`{raw}` is no option")
            return got
        if isinstance(raw, str) and raw.strip().lower() in ("", "none") \
                and _match_option(raw.strip(), self.options) is _CHOICE_MISS:
            raw = [] if self.kind == "many" else {}
        if isinstance(raw, str) and raw.strip()[:1] == (
                "[" if self.kind == "many" else "{") and not any(
                raw.strip().startswith(str(o)) for o in self.options or []):
            # A list or a dict as JSON, the way other arguments take one.
            try:
                raw = typed_data(raw.strip())
            except ValueError:
                pass
        return self._read_many(raw) if self.kind == "many" \
            else self._read_split(raw)

    def text(self, value: Any) -> str:
        """A picked value as the answer word that gives it again."""
        if self.kind == "many":
            return ",".join(str(v) for v in value) if value else "none"
        if self.kind == "split":
            return (",".join(f"{k}:{n}" for k, n in value.items())
                    if value else "none")
        return str(value)


def _match_option(raw: Any, options: List[Any]) -> Any:
    """Match a supplied answer against an option list — exact value first,
    then string-equality (so the CLI/Discord token "3" matches the int 3,
    "fire" matches "fire"). Returns the matched OPTION (preserving its
    original type) or _CHOICE_MISS. An option equal to the answer wins
    over one only its text matches (`'1'` picks `'1'` from [1, '1'])."""
    for opt in options:
        if raw == opt and type(raw) is type(opt):
            return opt
    for opt in options:
        if raw == opt or str(raw) == str(opt):
            return opt
    return _CHOICE_MISS


def _cancels(raw: Any, options: Optional[List[Any]]) -> bool:
    """Whether answer `raw` cancels the choice: a cancel word that names
    no option (`choose('Proceed?', ['Confirm', 'Cancel'])` can return
    'Cancel')."""
    if not (isinstance(raw, str)
            and raw.strip().lower() in CHOICE_CANCEL_TOKENS):
        return False
    return options is None or _match_option(raw, options) is _CHOICE_MISS


def _snapshot_rng(match: "Match") -> Dict[str, Any]:
    """Capture RNG state so the body replays the same random draws across
    choice prompts (a roll BEFORE a choice stays stable). Covers both the
    global RNG (unseeded) and the match-seeded RNG."""
    import random
    state: Dict[str, Any] = {"global": random.getstate()}
    # Build the seeded RNG now if a seed is set, so a body that makes the
    # first roll of the match still replays it identically.
    rng = match.formula_rng() if hasattr(match, "formula_rng") else None
    if rng is random:
        rng = None
    if rng is not None:
        state["match"] = rng.getstate()
    return state


def _restore_rng(match: "Match", state: Dict[str, Any]) -> None:
    import random
    random.setstate(state["global"])
    rng = getattr(match, "_rng", None)
    if rng is not None and "match" in state:
        rng.setstate(state["match"])


# Answers given at an interactive prompt during the command running now, in
# order: the command journal replays them as `answer=` tokens.
INTERACTIVE_ANSWERS: "contextvars.ContextVar[Optional[list]]" = \
    contextvars.ContextVar("vtt_interactive_answers", default=None)


def choice_unasked_text(nc: "ChoiceNeeded", private: bool = False) -> str:
    """The refusal of a choice nobody could be asked: what it asks and the
    word that answers it. L121: the options are listed, so the first try
    names them; a private choice's stay out of what others read."""
    what = (f"'{nc.prompt}'" if private
            else f"'{nc.prompt}': {nc.asks()}")
    how = "answer=<value>" if private else nc.example()
    return (f"it needs a choice ({what}) but no answer was supplied — pass "
            f"it as an `{how}` token, or run on a surface that can prompt.")


async def _obtain_answer(ctx: Any, nc: "ChoiceNeeded") -> Any:
    """Get one interactive answer for a ChoiceNeeded, as the text an
    `answer=` word would hold. Uses the surface's `prompt_choice(prompt,
    options, lo, hi, need)` coroutine if it has one (the CLI, the GUI);
    otherwise there's no way to ask, so raise ActionFail telling the GM to
    pre-supply `answer=` tokens (the harness / a menu-less surface path).
    Asks again on an answer that doesn't do, `nc.problem` saying why; a
    None / "cancel" reply aborts the action (ActionFail)."""
    prompter = getattr(ctx, "prompt_choice", None)
    if not callable(prompter):
        # #633: the command layer offers a menu for it where the surface
        # can (Discord), re-running the command with the pick.
        try:
            ctx.choice_needed = nc
        except Exception:
            pass
        raise ActionFail(choice_unasked_text(nc), reason="needs_choice")
    while True:
        raw = await prompter(nc.prompt, nc.options, nc.lo, nc.hi, nc)
        if raw is None or _cancels(raw, nc.options):
            raise ActionFail("choice cancelled.", reason="cancelled")
        try:
            got = nc.read(raw)
        except ValueError as ex:
            nc.problem = str(ex)        # ask again, saying why
            continue
        return nc.text(got)


def fire_action_hook(fire: Callable[..., List[str]], **bindings: Any
                     ) -> List[str]:
    """Fire one of the action hooks (Match.fire_action_used, ...) and
    return its passives' lines."""
    token = ACTION_HOOK_DEPTH.set(ACTION_HOOK_DEPTH.get() + 1)
    try:
        return fire(**bindings)
    finally:
        ACTION_HOOK_DEPTH.reset(token)


class ActionEngineFault(Exception):
    """Engine-level refusal to keep running an action chain — the
    recursion limit was hit, an internal invariant broke, etc.
    DISTINCT from ActionFail (which is the GM's clean abort signal):
    engine faults propagate up the action chain regardless of
    use_action() return-value branching, because the engine is
    refusing the operation rather than the GM's body choosing to
    bail. use_action() catches ActionFail and translates to a False
    return; ActionEngineFault is allowed to bubble past."""
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


# ----------------------------------------------------------------------
# Reaction fields (#36)
# ----------------------------------------------------------------------

REACTS_ON = ("target", "any")
AFTER_ON = ("resolved", "cancelled", "any")
ON_CANCEL = ("refund", "keep")
CANCEL_COST = ("refund", "pay")


@dataclass
class ReactionSpec:
    """What makes an action a reaction (docs/damage_reactions_design.md
    §2): its halves, what it answers, when it is available and how it
    orders. `cancels` is detected: the before half assigns
    `incoming.cancel` somewhere in its text."""
    before: str = ""
    after: str = ""
    reacts_to: Any = None          # a checked tag filter, or None = any
    reacts_to_error: str = ""      # a filter that doesn't parse: matches nothing
    reacts_on: str = "target"
    condition: str = ""
    after_on: str = "resolved"
    priority: float = 0
    before_priority: Optional[float] = None
    after_priority: Optional[float] = None
    self_trigger: bool = False
    on_cancel: Optional[str] = None   # reaction_on_cancel override
    auto_when: str = ""
    cancels: bool = False
    # False: the actions this reaction's halves start are never reacted to.
    reactable: bool = True
    # A bystander reaction without a condition is never offered.
    disabled: str = ""


def detects_cancel(src: str) -> bool:
    """Whether the program `src` assigns `incoming.cancel` (or
    `incoming_of(...).cancel`) anywhere, a branch included."""
    import ast
    try:
        tree = ast.parse(src or "", mode="exec")
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        for t in node.targets:
            if not (isinstance(t, ast.Attribute) and t.attr == "cancel"
                    or isinstance(t, ast.Subscript)
                    and isinstance(t.slice, ast.Constant)
                    and t.slice.value == "cancel"):
                continue
            v = t.value
            if isinstance(v, ast.Name) and v.id == "incoming":
                return True
            if (isinstance(v, ast.Call) and isinstance(v.func, ast.Name)
                    and v.func.id == "incoming_of"):
                return True
    return False


def _formula_field(raw: Dict[str, Any], key: str, full_path: str,
                   problems: List[str]) -> str:
    """A formula-text field of an action dict (normalized), "" when
    absent; a value that isn't text is named in `problems` and ignored."""
    from formula import normalize_body_source
    v = raw.get(key)
    if v is None or v == "":
        return ""
    if not isinstance(v, str):
        problems.append(f"`{full_path}.{key}` isn't formula text "
                        f"({type(v).__name__}); it is ignored.")
        return ""
    return normalize_body_source(v)


def _list_note_field(raw: Dict[str, Any], full_path: str,
                     problems: List[str]) -> Optional[str]:
    """An action's `list_note` (W23): None when absent (the rule applies),
    "" for no note, else the expression; one that calls a function that
    changes the match is named in `problems` (it fails when read)."""
    from formula import normalize_body_source, note_write_problem
    if raw.get("list_note") is None:
        return None
    v = raw["list_note"]
    if not isinstance(v, str):
        problems.append(f"`{full_path}.list_note` isn't formula text "
                        f"({type(v).__name__}); the rule applies.")
        return None
    v = normalize_body_source(v).strip()
    why = note_write_problem(v)
    if why:
        problems.append(f"`{full_path}.list_note` {why}")
    return v


def _expression_field(raw: Dict[str, Any], key: str, full_path: str,
                      problems: List[str]) -> str:
    """An expression field that may also hold a bool: `!ent set_var u
    actions.r.condition true` stores True, which reads as always."""
    v = raw.get(key)
    if isinstance(v, bool):
        return "True" if v else "False"
    return _formula_field(raw, key, full_path, problems)


def _word_field(raw: Dict[str, Any], key: str, choices: Tuple[str, ...],
                default: Optional[str], full_path: str,
                problems: List[str]) -> Optional[str]:
    v = raw.get(key)
    if v is None:
        return default
    w = str(v).strip().lower()
    if w not in choices:
        problems.append(f"`{full_path}.{key}` must be one of "
                        f"{', '.join(choices)}, not {v!r}; "
                        f"{default or 'the rule'} applies.")
        return default
    return w


def _number_field(raw: Dict[str, Any], key: str, full_path: str,
                  problems: List[str]) -> Optional[float]:
    import math
    v = raw.get(key)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) \
            or not math.isfinite(v):
        try:
            v = float(str(v))
            if not math.isfinite(v):
                raise ValueError
        except ValueError:
            problems.append(f"`{full_path}.{key}` must be a number, "
                            f"not {raw.get(key)!r}; it is ignored.")
            return None
    return int(v) if float(v).is_integer() else float(v)


# Words `!react <eid> <word>` reads before any reaction's name (W26): a
# reaction so named could never be picked.
REACTION_RESERVED_NAMES = frozenset({"pass"})


def _parse_reaction(raw: Dict[str, Any], full_path: str,
                    problems: List[str], name: str = ""
                    ) -> Optional[ReactionSpec]:
    """The reaction fields of an action dict, or None for an action that
    has neither half."""
    if raw.get("before") is None and raw.get("after") is None:
        return None
    spec = ReactionSpec()
    spec.before = _formula_field(raw, "before", full_path, problems)
    spec.after = _formula_field(raw, "after", full_path, problems)
    rt = raw.get("reacts_to")
    if rt is True or isinstance(rt, str) and rt.strip().lower() \
            in EVERY_ACTION_WORDS:
        rt = None               # every action, as the source fields read it
    if rt is not None and not tag_filter_empty(rt):
        try:
            spec.reacts_to = check_tag_filter(rt)
        except VTTError as ex:
            spec.reacts_to = rt
            spec.reacts_to_error = str(ex)
            problems.append(f"`{full_path}.reacts_to`: {ex} It matches "
                            f"nothing until fixed.")
    spec.reacts_on = _word_field(raw, "reacts_on", REACTS_ON, "target",
                                 full_path, problems) or "target"
    spec.condition = _expression_field(raw, "condition", full_path,
                                       problems)
    spec.after_on = _word_field(raw, "after_on", AFTER_ON, "resolved",
                                full_path, problems) or "resolved"
    spec.priority = _number_field(raw, "priority", full_path, problems) or 0
    spec.before_priority = _number_field(raw, "before_priority", full_path,
                                         problems)
    spec.after_priority = _number_field(raw, "after_priority", full_path,
                                        problems)
    st = raw.get("self_trigger")
    if isinstance(st, str):
        st = st.strip().lower() in ("true", "yes", "on", "1")
    spec.self_trigger = bool(st)
    ra = raw.get("reactable")
    if isinstance(ra, str):
        ra = ra.strip().lower() not in ("false", "no", "off", "0")
    spec.reactable = True if ra is None else bool(ra)
    spec.on_cancel = _word_field(raw, "reaction_on_cancel", ON_CANCEL, None,
                                 full_path, problems)
    spec.auto_when = _expression_field(raw, "auto_when", full_path,
                                       problems)
    spec.cancels = bool(spec.before) and detects_cancel(spec.before)
    if not spec.before and not spec.after:
        spec.disabled = "it has no `before` or `after` text"
    elif spec.reacts_on == "any" and not spec.condition:
        spec.disabled = ("a `reacts_on: any` reaction needs a `condition` "
                         "(`condition: true` answers every action)")
    elif name.strip().lower() in REACTION_RESERVED_NAMES:
        spec.disabled = (f"`{name}` is the word `!react <eid> {name}` reads "
                         f"before any reaction's name, so it couldn't be "
                         f"picked; rename it")
    if spec.disabled:
        problems.append(f"`{full_path}` is never offered: {spec.disabled}.")
    return spec


# ----------------------------------------------------------------------
# Action dataclass
# ----------------------------------------------------------------------

@dataclass
class Action:
    """One discovered action ready to be invoked.

    `name`            the bare action name (e.g. "slice")
    `body`            the formula program source (string)
    `description`     GM-facing prose; "" if not declared
    `target_type`     one of ALLOWED_TARGET_TYPES; "none" if not declared
    `container_path`  the dotted vars path of the ENCLOSING container —
                      what `source` binds to. Empty string for a
                      top-level action (lives under `entity.vars.actions
                      .<name>` directly). Example: an action at
                      `inventory.sword.actions.slice` has
                      container_path = "inventory.sword".
    `full_path`       the dotted vars path of this action's dict —
                      e.g. "inventory.sword.actions.slice". Used as the
                      stable identifier for disambiguation menus and
                      as the `action_path` binding fed to
                      on_action_used.
    """
    name: str
    body: str
    description: str
    target_type: str
    container_path: str
    full_path: str
    # Mounts: when this action is offered to a vehicle's RIDERS, the slot
    # names allowed to use it (parsed from the def's `allowed_slots` —
    # list or CSV; "*"/"all" = any slot). None = not a rider-shared
    # action (the vehicle's own). Only consulted for vehicle-owned actions
    # during mount-action discovery; ignored for ordinary entity actions.
    allowed_slots: Optional[List[str]] = None
    # The action's final tags: its own `tags`, then the inherited ones
    # nearest first (what survived the exclusions), each once.
    tags: List[str] = field(default_factory=list)
    # tag -> where it came from: the action's own path, a container's path
    # ("" = the vars root).
    tag_sources: Dict[str, str] = field(default_factory=dict)
    # Tag fields that weren't a tag list (a value dropped from discovery's
    # view, named by `!action info`).
    tag_problems: List[str] = field(default_factory=list)
    # Tag filters an entity / corpse target must match (requires) and must
    # not match (refuses); None = no such field. A filter that doesn't
    # parse is kept as written and refuses every target, naming the error.
    target_requires_tags: Any = None
    target_refuses_tags: Any = None
    actor_requires_tags: Any = None
    actor_refuses_tags: Any = None
    # #308: True / False overrides actions_need_own_turn; None = the rule.
    own_turn: Optional[bool] = None
    # #649: `deaths: end` holds every death the action's programs cause
    # to the end of its body (before its used line).
    deaths_end: bool = False
    # #633: a Discord choice menu for this action shows only to the person
    # who used it (`private_choice: true`).
    private_choice: bool = False
    # The unit whose vars hold the action (set by discover_actions; a
    # vehicle for a rider's seat action). run_action records a successful
    # use on it, per team that saw it (Entity.actions_seen).
    holder: Optional[str] = None
    # The line printed after a successful run (#215): placeholders read the
    # body's locals, `self` / `target` (names as each view sees the unit,
    # `.name` / `.<var path>`) and `args.<key>`. "" = none.
    say_format: str = ""
    # Reactions (#36, docs/damage_reactions_design.md): `prepare` runs when
    # the action is used, before any reaction window, its locals becoming
    # `incoming`; `cost` runs right before the body (a cancelled action's
    # per cancelled_action_cost); `affects` names the units the action
    # directly affects (default its entity targets); `target_condition`
    # judges each target when the action is used and again at resolution.
    prepare: str = ""
    cost: str = ""
    affects: str = ""
    target_condition: str = ""
    cancelled_action_cost: Optional[str] = None
    # A precondition (Y4): an expression judged before `prepare` (self =
    # the actor), refusing the action while false; `condition_message`
    # words the refusal (else action_condition_message_format). A
    # reaction's `condition` decides when it is offered instead
    # (ReactionSpec.condition).
    condition: str = ""
    condition_message: str = ""
    # The refusal of a target its `target_condition` turns down (#10 of
    # the Solis / FCS1 requests), filled like condition_message plus
    # {target}; "" = the engine's wording.
    target_condition_message: str = ""
    # The note `!action list` / `!action info` show for the action (W23):
    # an expression replacing the action_list_note rule; None = the rule,
    # "" = no note.
    list_note: Optional[str] = None
    # W17 (user design): a location target also takes a direction word
    # and an optional count (`left`, `right 2`): the cell that many steps
    # from the acting unit's anchor that way. Off unless the action holds
    # `direction_target: true`.
    direction_target: bool = False
    # #516: whether the actor turns toward its target as the action is
    # used; None = the action_faces_target rule.
    faces_target: Optional[bool] = None
    # The arg key the words typed after the target without `=` fill
    # (user design): `default_arg: path` lets `!action hero sprint 2 right
    # up` give args.path = "2 right up". None = such words are refused.
    default_arg: Optional[str] = None
    # #22: the action's cooldown, a number or an expression (self = the
    # actor) read when it is used; None = no cooldown. What it puts in
    # `cooldown_left` is the action_cooldown_start_formula rule's.
    cooldown: Any = None
    # Set when the action is a reaction (it holds a `before` and / or
    # `after` half).
    reaction: Optional["ReactionSpec"] = None
    # What it was built from, for building it again with an effect's changes
    # (#702): its dict (shared with the store: read only), what its
    # containers handed down and the cooldown rule's tags.
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)
    inherited: List[Tuple[str, str]] = field(default_factory=list,
                                             repr=False)
    inherited_problems: List[str] = field(default_factory=list, repr=False)
    cooldown_tags: List[str] = field(default_factory=list, repr=False)
    # The effects that changed it (action_changes.Applied) and their changed
    # values: of its own dict (`this_action` reads them) and of its
    # container (`source` does).
    changes: List[Any] = field(default_factory=list, repr=False)
    own_changes: Tuple[Any, ...] = ()
    source_changes: Tuple[Any, ...] = ()

    @staticmethod
    def from_dict(
        name: str, raw: Any, *,
        container_path: str, full_path: str,
        inherited: Optional[List[Tuple[str, str]]] = None,
        inherited_problems: Optional[List[str]] = None,
    ) -> "Action":
        """Build an Action from a vars subtree. Raises
        ActionValidationError if the shape is wrong."""
        if not isinstance(raw, dict):
            raise ActionValidationError(
                f"action '{name}' at `{full_path}` must be a dict "
                f"(got {type(raw).__name__})."
            )
        body = raw.get("body", "")
        is_reaction = (raw.get("before") is not None
                       or raw.get("after") is not None)
        if is_reaction and body in (None, ""):
            body = ""
        elif not isinstance(body, str) or not body.strip():
            raise ActionValidationError(
                f"action '{name}' at `{full_path}`: `body` is "
                f"required and must be a non-empty string."
            )
        # Translate the documentation escapes `\n` and `\t` so a body
        # typed at the CLI / Discord (where shlex preserves literal
        # backslash-n) loads with real newlines for ast.parse. See
        # formula.normalize_body_source for the full rationale.
        from formula import normalize_body_source
        body = normalize_body_source(body)
        description = raw.get("description", "")
        if not isinstance(description, str):
            raise ActionValidationError(
                f"action '{name}' at `{full_path}`: `description` "
                f"must be a string."
            )
        say_format = raw.get("say_format", "")
        if say_format is None:
            say_format = ""
        if not isinstance(say_format, str):
            raise ActionValidationError(
                f"action '{name}' at `{full_path}`: `say_format` "
                f"must be a string."
            )
        target_type = raw.get("target", "none")
        if not isinstance(target_type, str) or target_type not in ALLOWED_TARGET_TYPES:
            allowed = ", ".join(sorted(ALLOWED_TARGET_TYPES))
            raise ActionValidationError(
                f"action '{name}' at `{full_path}`: `target` must be "
                f"one of {{{allowed}}}; got {target_type!r}."
            )
        raw_slots = raw.get("allowed_slots")
        allowed_slots: Optional[List[str]] = None
        if isinstance(raw_slots, str):
            allowed_slots = _split_csv(raw_slots)
        elif isinstance(raw_slots, (list, tuple)):
            allowed_slots = [str(s).strip() for s in raw_slots if str(s).strip()]
        problems: List[str] = list(inherited_problems or [])
        chain = _inherit_tags(inherited or [], raw, full_path, problems,
                              own_key=None)
        own = _tag_field(raw, ACTION_OWN_TAGS_KEY, full_path, problems)
        tags: List[str] = []
        sources: Dict[str, str] = {}
        # Own tags first, then each container's nearest first, in the
        # order the container lists them.
        order = list(dict.fromkeys(src for _t, src in chain))
        nearest = [(t, src) for o in reversed(order)
                   for t, src in chain if src == o]
        for t, src in [(t, full_path) for t in own] + nearest:
            if t not in sources:
                tags.append(t)
                sources[t] = src
        filters: Dict[str, Any] = {}
        for key in TARGET_TAG_FIELDS + ACTOR_TAG_FIELDS:
            raw_f = raw.get(key)
            if raw_f is None or tag_filter_empty(raw_f):
                continue
            try:
                filters[key] = check_tag_filter(raw_f)
            except VTTError as ex:
                problems.append(f"`{full_path}.{key}`: {ex}")
                filters[key] = raw_f
        prepare = _formula_field(raw, "prepare", full_path, problems)
        cost = _formula_field(raw, "cost", full_path, problems)
        affects = _formula_field(raw, "affects", full_path, problems)
        target_condition = _formula_field(raw, "target_condition",
                                          full_path, problems)
        cancel_cost = _word_field(raw, "cancelled_action_cost", CANCEL_COST,
                                  None, full_path, problems)
        reaction = _parse_reaction(raw, full_path, problems, name)
        condition = "" if reaction is not None else _expression_field(
            raw, "condition", full_path, problems)
        condition_message = raw.get("condition_message", "")
        if condition_message is None:
            condition_message = ""
        if not isinstance(condition_message, str):
            problems.append(f"`{full_path}.condition_message` isn't text "
                            f"({type(condition_message).__name__}); the "
                            f"rule's wording applies.")
            condition_message = ""
        target_condition_message = raw.get("target_condition_message", "")
        if target_condition_message is None:
            target_condition_message = ""
        if not isinstance(target_condition_message, str):
            problems.append(f"`{full_path}.target_condition_message` isn't "
                            f"text ({type(target_condition_message).__name__})"
                            f"; the engine's wording applies.")
            target_condition_message = ""
        list_note = _list_note_field(raw, full_path, problems)
        direction_target = False
        dt = raw.get("direction_target")
        if dt is not None:
            if isinstance(dt, bool):
                direction_target = dt
            elif isinstance(dt, str) and dt.strip().lower() in (
                    "true", "false"):
                direction_target = dt.strip().lower() == "true"
            else:
                problems.append(f"`{full_path}.direction_target` is true "
                                f"or false, not {dt!r}; directions aren't "
                                f"taken.")
            if direction_target and target_type != "location":
                problems.append(f"`{full_path}.direction_target` applies to "
                                f"a `location` target only; this action's "
                                f"is `{target_type}`.")
                direction_target = False
        default_arg = _default_arg_field(raw, target_type, full_path,
                                         problems)
        cooldown = _cooldown_field(raw, full_path, problems)
        faces_target: Optional[bool] = None
        ft = raw.get("faces_target")
        if isinstance(ft, bool):
            faces_target = ft
        elif isinstance(ft, str) and ft.strip().lower() in ("true", "false"):
            faces_target = ft.strip().lower() == "true"
        elif ft is not None:
            problems.append(f"`{full_path}.faces_target` is true or false, "
                            f"not {ft!r}; the action_faces_target rule "
                            f"applies.")
        deaths_end = False
        dv = raw.get("deaths")
        if isinstance(dv, str) and dv.strip().lower() in ("end", "now"):
            deaths_end = dv.strip().lower() == "end"
        elif dv is not None:
            problems.append(f"`{full_path}.deaths` is `end` (deaths wait "
                            f"for the body's end) or `now`, not {dv!r}; "
                            f"deaths happen at once.")
        pc = raw.get("private_choice")
        private_choice = (pc is True or (isinstance(pc, str)
                          and pc.strip().lower() == "true"))
        if pc is not None and not isinstance(pc, bool) and not (
                isinstance(pc, str)
                and pc.strip().lower() in ("true", "false")):
            problems.append(f"`{full_path}.private_choice` is true or "
                            f"false, not {pc!r}.")
        own_turn: Optional[bool] = None
        ot = raw.get("own_turn")
        if isinstance(ot, bool):
            own_turn = ot
        elif isinstance(ot, str) and ot.strip().lower() in ("true", "false"):
            own_turn = ot.strip().lower() == "true"
        elif ot is not None:
            problems.append(f"`{full_path}.own_turn` is true or false, "
                            f"not {ot!r}; the actions_need_own_turn rule "
                            f"applies.")
        return Action(
            name=name, body=body, description=description,
            own_turn=own_turn, deaths_end=deaths_end,
            private_choice=private_choice,
            target_type=target_type,
            direction_target=direction_target,
            default_arg=default_arg,
            container_path=container_path, full_path=full_path,
            allowed_slots=allowed_slots,
            tags=tags, tag_sources=sources, tag_problems=problems,
            target_requires_tags=filters.get("target_requires_tags"),
            target_refuses_tags=filters.get("target_refuses_tags"),
            actor_requires_tags=filters.get("actor_requires_tags"),
            actor_refuses_tags=filters.get("actor_refuses_tags"),
            say_format=normalize_body_source(say_format, code=False),
            prepare=prepare, cost=cost, affects=affects,
            target_condition=target_condition,
            cancelled_action_cost=cancel_cost, reaction=reaction,
            condition=condition, condition_message=condition_message,
            target_condition_message=target_condition_message,
            list_note=list_note, cooldown=cooldown,
            faces_target=faces_target,
            raw=raw, inherited=list(inherited or []),
            inherited_problems=list(inherited_problems or []),
        )


def action_faces(match: "Match", action: "Action") -> bool:
    """Whether `action` turns its actor toward its target (#516): its
    `faces_target` field, else the action_faces_target rule."""
    if isinstance(getattr(action, "faces_target", None), bool):
        return action.faces_target
    return bool(match.rules.get("action_faces_target", True))


def face_action_targets(match: "Match", actor_id: str, target: Any) -> None:
    """Turn the acting unit toward its target as the action is used (#516):
    toward each target in turn for a list, so it ends facing the last. A
    glued part turns the body it turns with, up to the first part that
    keeps its own facing (`parts_turn_with_body`), and faces the target
    itself; one that keeps its own facing turns alone. A target on another
    map, the actor's own body, or a cell at its centre leaves the facing as
    it is."""
    e = actor = match.entities.get(actor_id)
    if e is None:
        return
    if e.is_glued_part:
        seen = {e.id}
        while match.part_turns_with_body(e) and e.part_of not in seen:
            e = match.entities[e.part_of]
            seen.add(e.id)
    root_id = match.body_root(actor).id
    items = target if isinstance(target, list) else [target]
    for t in items:
        point = None
        if isinstance(t, Coord):
            if t.map is not None and t.map != e.map:
                continue
            point = (t.x, t.y)
        elif isinstance(t, ZoneTarget):
            # Toward the zone's cell nearest the actor's body (#311).
            if t.map != e.map:
                continue
            body = set(map(tuple, match.body_cells(e)))
            cells = [c for c in t.cells if tuple(c) not in body]
            if not cells:
                continue
            bx, by, tw, th = match.body_box(e)
            cx, cy = bx + (tw - 1) / 2, by + (th - 1) / 2
            point = tuple(min(cells, key=lambda c: (
                max(abs(c[0] - cx), abs(c[1] - cy)),
                abs(c[0] - cx) + abs(c[1] - cy), c[1], c[0])))
        elif isinstance(t, str) and t:
            u = match.entities.get(t)
            if u is not None:
                if u.map != e.map or match.body_root(u).id == root_id:
                    continue
                bx, by, tw, th = match.body_box(u)
                point = (bx + (tw - 1) / 2, by + (th - 1) / 2)
            else:
                loc = match.find_corpse(t)
                if loc is None or getattr(loc[3], "name", None) != e.map:
                    continue
                point = (loc[0], loc[1])
        if point is None:
            continue
        d = match.facing_toward(e, point[0], point[1])
        for u in (e, actor):
            if d is not None and d != u.facing:
                match.set_entity_facing(u, d)


def _cooldown_field(raw: Dict[str, Any], full_path: str,
                    problems: List[str]) -> Any:
    """An action's `cooldown` (#22): a number of at least 0, or an
    expression read when the action is used; None when absent. A value of
    another kind is named in `problems` and gives no cooldown."""
    import math
    from formula import normalize_body_source
    v = raw.get("cooldown")
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        problems.append(f"`{full_path}.cooldown` is a number or an "
                        f"expression, not {v!r}; the action has no "
                        f"cooldown.")
        return None
    if isinstance(v, (int, float)):
        if not math.isfinite(v) or v < 0:
            problems.append(f"`{full_path}.cooldown` is a number of at "
                            f"least 0, not {v!r}; the action has no "
                            f"cooldown.")
            return None
        return v
    if isinstance(v, str):
        return normalize_body_source(v).strip()
    problems.append(f"`{full_path}.cooldown` is a number or an expression, "
                    f"not a {type(v).__name__}; the action has no "
                    f"cooldown.")
    return None


# Words no default_arg can name: `answer=` feeds choose(), and `map=`
# names a location target's map, so for those targets the command line
# never hands them to args.
_DEFAULT_ARG_RESERVED = frozenset({"answer"})
_LOCATION_TARGETS = frozenset({"location", "location_list"})
_ARG_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _default_arg_field(raw: Dict[str, Any], target_type: str, path: str,
                       problems: List[str]) -> Optional[str]:
    """The action's `default_arg` (the key bare words after the target
    fill), or None, noting in `problems` a value that can't be one: not a
    plain key, a word the command line keeps for itself, or a list target
    that takes every bare word as a target."""
    v = raw.get("default_arg")
    if v is None or v == "":
        return None
    if not isinstance(v, str) or not _ARG_KEY_RE.match(v.strip()) \
            or v.strip().startswith("__"):
        problems.append(f"`{path}.default_arg` is an arg key (letters, "
                        f"digits and `_`, as `args.<key>` reads it), not "
                        f"{v!r}; bare words aren't taken.")
        return None
    v = v.strip()
    if v in _DEFAULT_ARG_RESERVED or (v == "map"
                                      and target_type in _LOCATION_TARGETS):
        problems.append(f"`{path}.default_arg` can't be `{v}`: `{v}=` "
                        f"is read by the command itself; bare words "
                        f"aren't taken.")
        return None
    if target_type in ("entity_list", "corpse_list"):
        problems.append(f"`{path}.default_arg` can't take words after an "
                        f"`{target_type}` target, which takes every word "
                        f"without `=` as a target; bare words aren't "
                        f"taken.")
        return None
    return v


def _tag_field(d: Dict[str, Any], key: str, path: str,
               problems: List[str]) -> List[str]:
    """The tags `d[key]` holds (a list or comma / space text), noting in
    `problems` a value that isn't a tag list or words that can't be tags."""
    raw = d.get(key)
    if raw is None:
        return []
    tags = normalize_tags(raw)
    if not isinstance(raw, (str, list)) or (isinstance(raw, list) and any(
            not isinstance(t, str) or t.strip() not in tags for t in raw)):
        where = f"{path}.{key}" if path else key
        problems.append(f"`{where}` isn't a list of one-word tags "
                        f"({raw!r}); only {tags or 'nothing'} counts.")
    return tags


def _inherit_tags(chain: List[Tuple[str, str]], d: Dict[str, Any],
                  path: str, problems: List[str],
                  own_key: Optional[str] = ACTION_TAGS_KEY,
                  ) -> List[Tuple[str, str]]:
    """The (tag, source) list reaching below the dict `d` at `path`: the
    `chain` arriving from above minus what `d`'s
    exclude_inherited_action_tags cuts, plus `d`'s own `own_key` tags."""
    out = list(chain)
    if ACTION_TAG_EXCLUDE_KEY in d:
        raw = d[ACTION_TAG_EXCLUDE_KEY]
        if isinstance(raw, str) and raw.strip().lower() in ("all", "*"):
            out = []
        else:
            cut = set(_tag_field(d, ACTION_TAG_EXCLUDE_KEY, path, problems))
            out = [(t, s) for t, s in out if t not in cut]
    if own_key is not None:
        out += [(t, path) for t in _tag_field(d, own_key, path, problems)]
    return out


# ----------------------------------------------------------------------
# Container scope rules
# ----------------------------------------------------------------------

def _split_csv(value: Any) -> List[str]:
    """Parse the comma-separated string-list shape used by the action
    container/allowlist rules. Whitespace around items is stripped;
    empty items are dropped."""
    if not isinstance(value, str):
        return []
    return [tok.strip() for tok in value.split(",") if tok.strip()]


def _log_target_str(target: Any) -> str:
    """Compact string form of an action's resolved target for the event
    log: entity id as-is, a (x, y) location as '(x,y)', a list joined by
    ', ', and None (target=none) as ''."""
    if target is None:
        return ""
    if isinstance(target, str):
        return target
    if isinstance(target, Coord):
        # A location target is a Coord (its repr, `Coord(4, 4)`, went into
        # the log).
        return f"({target.x},{target.y})"
    if isinstance(target, (tuple, list)):
        if (len(target) == 2 and all(isinstance(c, int) for c in target)):
            return f"({target[0]},{target[1]})"
        return ", ".join(_log_target_str(t) for t in target)
    return str(target)


def _top_container_allowed(top_key: str, rules: Dict[str, Any]) -> bool:
    """True iff the top-level vars key `top_key` should be descended
    into by the action discovery walker. Consults
    action_container_mode + action_container_paths."""
    mode = rules.get("action_container_mode", "all")
    paths = _split_csv(rules.get("action_container_paths", ""))
    if mode == "all":
        return True
    if mode == "whitelist":
        return top_key in paths
    if mode == "blacklist":
        return top_key not in paths
    # Unknown mode: behave like "all" rather than silently hiding
    # everything. Rule schema validation should catch the bad value
    # before it gets here.
    return True


# ----------------------------------------------------------------------
# Discovery
# ----------------------------------------------------------------------

def discover_actions(
    entity: "Entity", rules: Dict[str, Any],
    rider: Optional["Entity"] = None,
) -> Dict[str, List[Action]]:
    """Walk `entity.vars` and return every action keyed by name, as the
    effects on the unit change them (#702, action_changes.py; `rider`: the
    unit using them from a seat, whose effects count too).

    Result shape: `{action_name: [Action, ...]}` — the list is per-
    name because two containers can both declare an action of the
    same name (e.g. two swords both having `slice`), in which case
    the caller (the !action handler) shows a disambiguation menu.

    Discovery rules:
      - any vars subtree whose IMMEDIATE child key is `actions` and
        whose `actions` value is a dict, contributes its children as
        actions of the enclosing container
      - depth is unbounded — `inventory.bags.left.sword.actions.slice`
        is just as valid as `inventory.sword.actions.slice`
      - the `actions` subkey is itself skipped during descent (we
        don't recurse into an action's `body` looking for nested
        action dicts; bodies are strings anyway)
      - the action_container_mode/paths rules gate WHICH top-level
        containers to descend into. Mode `all` searches everything;
        whitelist/blacklist scope to the named first-segments. A
        top-level `actions` container (entity.vars.actions.<name>) is
        always considered regardless of the rules (it's the
        "intrinsic actions" slot, not a container being scoped).
      - malformed action subtrees (missing `body`, wrong shape) are
        SKIPPED with no error — discovery is read-only and tolerant.
        The validation-error path is for the explicit invocation
        attempt. (We don't want one broken action to make the entity's
        whole action list unreadable.)

    The result preserves the order Python dict iteration produces
    (insertion order), so `entity_actions()` and the disambiguation
    menu give a stable view across calls."""
    out: Dict[str, List[Action]] = {}
    # The vars root is a container too: its action_tags reach every action.
    problems: List[str] = []
    root_chain = _inherit_tags([], entity.vars, "", problems)

    # Top-level intrinsic actions: entity.vars.actions.<name>. Bypass
    # the container scoping (it's the catch-all slot for entity-level
    # actions that don't belong to any item/skill/etc.).
    intrinsic = entity.vars.get(ACTIONS_KEY)
    if isinstance(intrinsic, dict):
        _add_actions(intrinsic, "", root_chain, problems, out)

    # Container actions. Each top-level key (subject to the container
    # rules) is the root of a recursive walk that looks for `.actions.`
    # subdicts at any depth. Note that the walker descends INTO each
    # container but skips the `actions` key when it finds one (no
    # actions-within-actions).
    # The disguise var holds a decoy statblock (its `vars.actions` are what
    # a fooled viewer is shown), never the unit's own actions.
    disguise = str(rules.get("disguise_var", "disguise"))
    for top_key, top_val in entity.vars.items():
        if top_key == ACTIONS_KEY or top_key == disguise:
            continue  # already handled above / a decoy
        if not _top_container_allowed(top_key, rules):
            continue
        if not isinstance(top_val, dict):
            continue
        _walk_for_actions(
            top_val, base_path=top_key, out=out,
            chain=root_chain, problems=problems,
        )
    # Actions a status grants while the unit holds it (#412): its
    # `actions` (instance, definition, level entries) at
    # `status:<name>.actions.<action>`, the status's `action_tags`
    # reaching them as a container's do.
    m = getattr(entity, "_match", None)
    if m is not None and entity.status:
        for sname, inst in list(entity.status.items()):
            # A suppressed status (#340) gives no actions.
            if inst is None or (isinstance(inst, dict)
                                and inst.get("__suppressed") is True):
                continue
            if not m.status_holds_key(inst, sname, ACTIONS_KEY):
                continue
            acts = m.status_field(inst, sname, ACTIONS_KEY)
            if not isinstance(acts, dict):
                continue
            base = f"{STATUS_SOURCE_PREFIX}{sname}"
            probs: List[str] = []
            holder_dict = {k: m.status_field(inst, sname, k)
                           for k in (ACTION_TAGS_KEY, ACTION_TAG_EXCLUDE_KEY)}
            holder_dict = {k: v for k, v in holder_dict.items()
                           if v is not None}
            chain = _inherit_tags([], holder_dict, base, probs)
            _add_actions(acts, base, chain, probs, out)
    finish, reach_changes = action_finisher(entity, rules, rider)
    for acts in out.values():
        acts[:] = [finish(a) for a in acts]
    # Actions the zones in reach offer (#338).
    if m is not None:
        for n, acts in zone_actions_offered(m, entity, finish,
                                            reach_changes).items():
            out.setdefault(n, []).extend(acts)
    return out


def action_finisher(entity: "Entity", rules: Dict[str, Any],
                    rider: Optional["Entity"] = None
                    ) -> Tuple[Callable[[Action], Action], bool]:
    """(what makes an action read from a store the one `entity` has: its
    holder, the cooldown rule's tags and the effects reaching it (#702),
    whether one of those effects changes a `reach`)."""
    m = getattr(entity, "_match", None)
    holder = getattr(entity, "id", None)
    cd_tags = cooldown_tags(rules)
    effects: List[Any] = []
    seen: Dict[Tuple[str, str], Any] = {}
    actor, extra = entity, None
    if m is not None and not _changes.working():
        effects = _changes.gather(m, m.action_forbid_units(
            entity.id, None, rider.id if rider is not None else None))
        if rider is not None and effects:
            extra = {"vehicle": entity.id, "rider": rider.id,
                     "slot": rider.mount_slot}
            mode = entity.vars.get("mount_action_actor") \
                or rules.get("mount_action_actor", "rider")
            actor = entity if str(mode) == "vehicle" else rider

    def finish(act: Action) -> Action:
        act.holder = holder
        add_cooldown_tags(act, cd_tags)
        if effects:
            who = act
            if rider is not None and actor is rider:
                # A seat action the rider itself acts with reads its own
                # vars as `source`, as the run does.
                who = copy.copy(act)
                who.container_path = ""
            got = _changes.changed(m, who, effects, actor.id, extra, seen)
            if got is not who:
                got.container_path = act.container_path
                return got
        return act
    return finish, any(
        leaf.segs[0] == "reach" for c in effects
        for leaf in _changes.record_leaves(c.rec))


COOLDOWN_TAGS_SOURCE = "rule action_cooldown_tags"


def add_cooldown_tags(act: Action, cd_tags: List[str]) -> None:
    """#22: the action_cooldown_tags rule's tags on an action with a
    cooldown, after its own and inherited ones; ordinary tag words."""
    act.cooldown_tags = cd_tags
    if act.cooldown in (None, 0):
        return
    for t in cd_tags:
        if t not in act.tag_sources:
            act.tags.append(t)
            act.tag_sources[t] = COOLDOWN_TAGS_SOURCE


def zone_action_list(match: "Match", zname: str) -> Dict[str, List[Action]]:
    """The actions zone `zname` grants (#338) as Actions at
    `zone:<name>.actions.<action>`, its `action_tags` reaching them."""
    acts = match.zone_actions(zname)
    out: Dict[str, List[Action]] = {}
    if not acts:
        return out
    base = f"{ZONE_SOURCE_PREFIX}{zname}"
    probs: List[str] = []
    tags = match.zone_action_setting(zname, ACTION_TAGS_KEY)
    chain = _inherit_tags([], {ACTION_TAGS_KEY: tags} if tags else {},
                          base, probs)
    _add_actions(acts, base, chain, probs, out)
    return out


def zone_reach_distance(match: "Match", e: "Entity", zname: str,
                        within: Optional[int] = None) -> Optional[int]:
    """The fewest cells between any cell of `e`'s body and any cell of
    zone `zname` (Chebyshev, 0 = inside it); None on another map or for a
    zone without cells. With `within`, only distances up to it are looked
    for (None past it), through the zone's cell index around the body:
    the cost follows the body and the reach, never the zone's size (X36)."""
    mp = match.zone_map(zname)
    if mp is None or mp.name != e.map:
        return None
    cells = mp.zones[zname].get("cells") or ()
    if not cells:
        return None
    body = match.body_cells(e)
    if within is not None and (2 * within + 1) ** 3 * len(body) \
            < len(cells):
        bset = set(body)
        for r in range(0, within + 1):
            for bx, by in body:
                for zx in range(bx - r, bx + r + 1):
                    for zy in range(by - r, by + r + 1):
                        if max(abs(zx - bx), abs(zy - by)) != r:
                            continue
                        if r and (zx, zy) in bset:
                            continue
                        if zname in mp.zones_at(zx, zy):
                            return r
        return None
    # A small zone (or a long reach): the scan costs less than the rings.
    best: Optional[int] = None
    for bx, by in body:
        for zx, zy in cells:
            d = max(abs(bx - zx), abs(by - zy))
            if best is None or d < best:
                best = d
                if best == 0:
                    return 0
    return best


def zone_action_reach(match: "Match", zname: str, action: "Action") -> int:
    """How far from zone `zname` its action may be used: the action's own
    `reach`, else the zone's (or its definition's) `action_reach`."""
    v = action.raw.get("reach")
    if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
        return v
    return match.zone_action_setting(zname, "action_reach")


def zone_actions_offered(match: "Match", e: "Entity",
                         finish: Callable[[Action], Action] = lambda a: a,
                         reach_changes: bool = False
                         ) -> Dict[str, List[Action]]:
    """The actions the zones on `e`'s map offer it (#338): each zone its
    body team's view sees, whose action's reach takes in `e`'s body. A
    dead unit, a glued part and a hidden rider are offered none. `finish`
    makes each action the one `e` has (#702): with `reach_changes` before
    the reach is judged, else only those in reach."""
    out: Dict[str, List[Action]] = {}
    if not e.is_alive or e.is_glued_part or e.is_hidden_rider \
            or e.id not in match.entities:
        return out
    mp = match.map_of(e)
    names = match.zones_with_actions(mp)
    if not names:
        return out
    team = match.body_team(e)
    for zn in names:
        if team not in (None, "") and not match.zone_visible_to(
                zn, str(team), mp):
            continue
        listed = zone_action_list(match, zn)
        if reach_changes:
            listed = {n: [finish(a) for a in acts]
                      for n, acts in listed.items()}
        reach = max((zone_action_reach(match, zn, a)
                     for acts in listed.values() for a in acts), default=0)
        dist = zone_reach_distance(match, e, zn, within=reach)
        if dist is None:
            continue
        for n, acts in listed.items():
            for a in acts:
                if dist <= zone_action_reach(match, zn, a):
                    out.setdefault(n, []).append(
                        a if reach_changes else finish(a))
    return out


def zone_of_action(action: "Action") -> Optional[str]:
    """The zone granting `action` (#338), else None."""
    if not action.container_path.startswith(ZONE_SOURCE_PREFIX):
        return None
    return action.container_path[len(ZONE_SOURCE_PREFIX):]


def cooldown_tags(rules: Dict[str, Any]) -> List[str]:
    """The tags the action_cooldown_tags rule gives every action with a
    `cooldown` (#22); words that aren't tags are skipped."""
    raw = rules.get("action_cooldown_tags", "cooldown")
    try:
        return normalize_tags(raw) if raw not in (None, "") else []
    except VTTError:
        return []


def _add_actions(actions_subtree: Dict[str, Any], base_path: str,
                 chain: List[Tuple[str, str]], problems: List[str],
                 out: Dict[str, List[Action]]) -> None:
    """Each action of the `actions` dict of the container at `base_path`
    ("" = the vars root) into `out`, with the tags arriving from above
    (`chain`) and the `actions` dict's own tag fields."""
    path = f"{base_path}.{ACTIONS_KEY}" if base_path else ACTIONS_KEY
    probs = list(problems)
    chain = _inherit_tags(chain, actions_subtree, path, probs)
    for name, raw in actions_subtree.items():
        if name in _ACTIONS_DICT_FIELDS:
            continue
        try:
            act = Action.from_dict(
                name, raw, container_path=base_path,
                full_path=f"{path}.{name}",
                inherited=chain, inherited_problems=probs,
            )
        except ActionValidationError:
            continue
        out.setdefault(name, []).append(act)


def _walk_for_actions(
    container: Dict[str, Any], *,
    base_path: str, out: Dict[str, List[Action]],
    chain: List[Tuple[str, str]], problems: List[str],
) -> None:
    """Recursive helper for discover_actions. Walks `container` and:
      - if it has an `actions` key with a dict value, every child of
        that dict is an Action of `base_path`
      - for every OTHER child that's itself a dict, recurses with the
        extended path (so nested containers like
        `inventory.bags.left.sword` are reachable)
    Non-dict children are leaves and ignored. The `actions` subkey
    is NEVER recursed into. `chain` is the (tag, source) list of the
    action_tags reaching `container` from above, `problems` the tag
    fields above it that weren't tag lists."""
    problems = list(problems)
    chain = _inherit_tags(chain, container, base_path, problems)
    actions_subtree = container.get(ACTIONS_KEY)
    if isinstance(actions_subtree, dict):
        _add_actions(actions_subtree, base_path, chain, problems, out)
    for k, v in container.items():
        if k == ACTIONS_KEY:
            continue
        if isinstance(v, dict):
            _walk_for_actions(
                v,
                base_path=f"{base_path}.{k}",
                out=out, chain=chain, problems=problems,
            )


def discover_mount_actions(
    rider: "Entity", match: "Match", rules: Dict[str, Any],
) -> Dict[str, List[Action]]:
    """Actions a MOUNTED rider can invoke through its vehicle, same
    `{name: [Action, ...]}` shape as discover_actions. Two sources:
      - SLOT actions: defined at `vehicle.vars.slots.<slot>.actions.<name>`
        — available only to riders in that slot (container_path
        `slots.<slot>` or below it).
      - VEHICLE actions with `allowed_slots`: any action on the vehicle
        (outside the slots subtree) whose `allowed_slots` list includes the
        rider's slot (or "*" / "all").
    A vehicle action with NO allowed_slots, and any OTHER slot's actions,
    are excluded. Empty when the rider isn't mounted / the host is gone."""
    if not rider.is_mounted:
        return {}
    veh = match.entities.get(rider.mounted_on)
    if veh is None:
        return {}
    slot = rider.mount_slot
    slot_container = f"slots.{slot}"
    out: Dict[str, List[Action]] = {}
    for name, acts in discover_actions(veh, rules, rider).items():
        for act in acts:
            cp = act.container_path
            if cp == slot_container or cp.startswith(slot_container + "."):
                # This slot's own action, or one of something the slot
                # holds (`slots.gunner.turret.actions.fire`).
                avail = True
            elif cp.startswith("slots."):
                avail = False                      # another slot's action
            elif act.allowed_slots is not None:
                al = act.allowed_slots
                avail = (slot in al) or ("*" in al) or ("all" in al)
            else:
                avail = False                      # vehicle-private action
            if avail:
                out.setdefault(name, []).append(act)
    return out


def lookup_action(
    actions_by_name: Dict[str, List[Action]],
    requested: str, rules: Dict[str, Any],
) -> List[Action]:
    """Resolve a user-typed action name against the discovery result.
    Returns the list of matching actions (length 0, 1, or more — the
    caller decides what to do with each). Respects
    action_names_case_sensitive."""
    case_sensitive = rules.get("action_names_case_sensitive", True)
    if case_sensitive:
        return list(actions_by_name.get(requested, []))
    target = requested.lower()
    matches: List[Action] = []
    for name, acts in actions_by_name.items():
        if name.lower() == target:
            matches.extend(acts)
    return matches


def action_by_path(pairs: List[Tuple[Action, Optional[str]]],
                   requested: str
                   ) -> Optional[Tuple[Action, Optional[str]]]:
    """The (action, vehicle it comes through or None) of `pairs` a typed
    full path names: the unit's own first, then its seat's. A rider's own
    action and its vehicle's may stand at the same path, so
    `<vehicle>:<path>` names the vehicle's alone."""
    for a, via in pairs:
        if via and requested == f"{via}:{a.full_path}":
            return a, via
    found = [p for p in pairs if p[0].full_path == requested]
    return min(found, key=lambda p: p[1] is not None) if found else None


def action_menu_path(act: Action, via: Optional[str],
                     pairs: List[Tuple[Action, Optional[str]]]) -> str:
    """The path a menu names `act` by, so that action_by_path finds it."""
    clash = via and any(v is None and a.full_path == act.full_path
                        for a, v in pairs)
    return f"{via}:{act.full_path}" if clash else act.full_path


# ----------------------------------------------------------------------
# Source / args proxies
# ----------------------------------------------------------------------

_MISS = object()


class _ActionSource(DataProxy):
    """What an action reads as `source`. `_changes` holds the values an
    effect changes there (#702, action_changes.Leaf): a read gives the
    changed one, while a write, `source.ammo -= 1` and a copy stored in a
    var work on what the container holds (`stored()`)."""

    __slots__ = ("_changes",)

    def _stored_top(self, key: str) -> Any:
        """The container's own value at `key`, or _MISS."""
        raise NotImplementedError

    def _changed(self, key: str) -> Tuple[bool, Any]:
        """(whether an effect touches the dotted `key`, its value there or
        _MISS)."""
        if not self._changes:
            return False, _MISS
        hit, v = _changes.read(
            self._changes, key,
            lambda k: _changes.MISSING if self._stored_top(k) is _MISS
            else self._stored_top(k))
        return hit, _MISS if v is _changes.MISSING else v

    def _changed_attr(self, attr: str) -> Any:
        """The changed value `source.<attr>` reads; _MISS where no effect
        touches it (or nothing is there to change)."""
        hit, got = self._changed(attr)
        if hit and got is _MISS and self._stored_top(attr) is not _MISS:
            raise AttributeError(f"an effect on the action removed "
                                 f"'{attr}' (via source).")
        return got

    def _with(self, d: Dict[str, Any]) -> Dict[str, Any]:
        return _changes.apply_leaves(d, self._changes)

    def store_value(self) -> Dict[str, Any]:
        return self.stored().whole()


class SourceProxy(_ActionSource):
    """Body-language binding that mirrors `entity[self]` reads/writes
    but rooted at a fixed sub-path of the entity's vars.

    For an action at `inventory.sword.actions.slice`, `source` is a
    SourceProxy whose base_path is `inventory.sword`. Then:

        source.damage             reads entity.vars.inventory.sword.damage
        source.damage = source.damage - 1
                                  writes through Entity.write_var so
                                  on_var_changed fires the same way it
                                  would for `entity[self].inventory
                                  .sword.damage = ...`

    For a top-level action (container_path == "") the proxy's base
    path is the empty string, so `source.<path>` is functionally
    identical to `entity[self].<path>`.

    The proxy reserves underscore-prefixed attribute names for its own
    internal slots (`_entity`, `_base_path`) — those aren't legal vars
    key shapes anyway (vars keys are user-defined strings, conventionally
    not starting with `_`)."""

    __slots__ = ("_entity", "_base_path")

    def __init__(self, entity: "Entity", base_path: str,
                 changes: Tuple[Any, ...] = ()):
        object.__setattr__(self, "_entity", entity)
        object.__setattr__(self, "_base_path", base_path)
        object.__setattr__(self, "_changes", changes)

    def stored(self) -> "SourceProxy":
        return SourceProxy(self._entity, self._base_path)

    def _stored_top(self, key: str) -> Any:
        return _dig(self._entity.vars, self._full(key))

    def _full(self, attr: str) -> str:
        if self._base_path:
            return f"{self._base_path}.{attr}"
        return attr

    def __getattr__(self, attr: str) -> Any:
        # Underscore-prefixed lookups bypass — they're the slots
        # we set in __init__ and don't represent vars keys.
        if attr.startswith("_"):
            raise AttributeError(attr)
        path = self._full(attr)
        got = self._changed_attr(attr)
        if got is not _MISS:
            return got
        cur: Any = self._entity.vars
        for seg in path.split("."):
            if not isinstance(cur, dict) or seg not in cur:
                # Re-raise as AttributeError so the formula engine's
                # error-message machinery surfaces it as a "no var at
                # path" rather than a Python attribute miss.
                raise AttributeError(
                    f"`{self._entity.id}` has no var at "
                    f"'{path}' (via source)."
                )
            cur = cur[seg]
        return cur

    def whole(self) -> Dict[str, Any]:
        cur = _dig(self._entity.vars, self._base_path) if self._base_path \
            else self._entity.vars
        return self._with(copy.deepcopy(cur) if isinstance(cur, dict)
                          else {})

    def proxy_get(self, key: Any, default: Any = None) -> Any:
        """get(source, 'a.b', default): a dotted path under the container,
        any key name (one starting with `_` too, which attribute syntax
        refuses, F25)."""
        hit, got = self._changed(str(key))
        if hit:
            return default if got is _MISS else got
        cur: Any = self._entity.vars
        for seg in self._full(str(key)).split("."):
            if not isinstance(cur, dict) or seg not in cur:
                return default
            cur = cur[seg]
        return copy.deepcopy(cur)

    def __setattr__(self, attr: str, value: Any) -> None:
        if attr.startswith("_"):
            object.__setattr__(self, attr, value)
            return
        path = self._full(attr)
        log = self._entity.write_var(path, value)
        # Hook output of the write joins the action's output (like an
        # `entity[x].path = ...` write; it used to be dropped).
        m = getattr(self._entity, "_match", None)
        if m is not None:
            m.surface_log(log)


class StatusSourceProxy(_ActionSource):
    """`source` of an action a status grants (#412): its status instance
    on the holder. `source.charges` reads the instance's field, else the
    definition's at its level (as status_get); `source.charges -= 1`
    writes the instance as status_set does (max_level holds, the status
    hooks and lines fire)."""

    __slots__ = ("_entity", "_status")

    def __init__(self, entity: "Entity", sname: str,
                 changes: Tuple[Any, ...] = ()):
        object.__setattr__(self, "_entity", entity)
        object.__setattr__(self, "_status", sname)
        object.__setattr__(self, "_changes", changes)

    def stored(self) -> "StatusSourceProxy":
        return StatusSourceProxy(self._entity, self._status)

    def _stored_top(self, key: str) -> Any:
        return self.stored().proxy_get(key, _MISS)

    def _inst(self) -> Dict[str, Any]:
        inst = self._entity.status.get(self._status)
        if not isinstance(inst, dict):
            raise AttributeError(
                f"`{self._entity.id}` no longer holds status "
                f"`{self._status}` (via source).")
        return inst

    def __getattr__(self, attr: str) -> Any:
        if attr.startswith("_"):
            raise AttributeError(attr)
        inst = self._inst()
        got = self._changed_attr(attr)
        if got is not _MISS:
            return got
        if attr in inst:
            return copy.deepcopy(inst[attr])
        m = self._entity._match
        view = m.status_def_view(self._status, m.status_level(inst)) \
            if m is not None else {}
        if attr not in view:
            raise AttributeError(
                f"status `{self._entity.id}.{self._status}` has no value "
                f"at '{attr}' (via source).")
        return copy.deepcopy(view[attr])

    def whole(self) -> Dict[str, Any]:
        # What the level entries give under the instance's own fields (the
        # definition's `data` among them), the engine's `__` keys left out.
        inst = self._inst()
        m = self._entity._match
        view = m.status_level_data(self._status, m.status_level(inst))[0] \
            if m is not None else {}
        return self._with({
            k: copy.deepcopy(v) for k, v in {**view, **inst}.items()
            if not str(k).startswith("__")})

    def proxy_get(self, key: Any, default: Any = None) -> Any:
        """get(source, key, default): a field of the status instance, else
        of its definition at its level."""
        try:
            inst = self._inst()
        except AttributeError:
            return default
        hit, got = self._changed(str(key))
        if hit:
            return default if got is _MISS else got
        segs = str(key).split(".")
        m = self._entity._match
        top = inst if segs[0] in inst else (
            m.status_def_view(self._status, m.status_level(inst))
            if m is not None else {})
        cur: Any = top
        for seg in segs:
            if not isinstance(cur, dict) or seg not in cur:
                return default
            cur = cur[seg]
        return copy.deepcopy(cur)

    def __setattr__(self, attr: str, value: Any) -> None:
        if attr.startswith("_"):
            object.__setattr__(self, attr, value)
            return
        from logic import (check_store_path, checked_status_value,
                           check_status_self_grant, _own_value)
        e = self._entity
        m = e._match
        inst = self._inst()
        where = f"status '{e.id}.{self._status}'"
        check_store_path(attr, "status path")
        value = checked_status_value(attr, value, where)
        check_status_self_grant(self._status, attr, value)
        owned = _own_value(value)
        before = copy.deepcopy(inst)
        if m is None:
            inst[attr] = owned
            return
        m.status_path_write(self._status, inst, attr, owned, where)
        m.surface_log(m._emit_status_diff(
            e.id, self._status, before, copy.deepcopy(inst),
            written=attr in ("level", "duration")))


class ZoneSourceProxy(_ActionSource):
    """`source` of an action a zone grants (#338): the zone's data.
    `source.open` reads it; `source.open = true` writes through the zone
    store (its clamps, #364)."""

    __slots__ = ("_m", "_zone")

    def __init__(self, match: "Match", zname: str,
                 changes: Tuple[Any, ...] = ()):
        object.__setattr__(self, "_m", match)
        object.__setattr__(self, "_zone", zname)
        object.__setattr__(self, "_changes", changes)

    def stored(self) -> "ZoneSourceProxy":
        return ZoneSourceProxy(self._m, self._zone)

    def _stored_top(self, key: str) -> Any:
        return self.stored().proxy_get(key, _MISS)

    def __getattr__(self, attr: str) -> Any:
        if attr.startswith("_"):
            raise AttributeError(attr)
        got = self._changed_attr(attr)
        if got is not _MISS:
            return got
        try:
            found, v = self._m.store_read("zone", self._zone, attr)
        except VTTError as ex:
            raise AttributeError(str(ex))
        if not found:
            raise AttributeError(f"zone `{self._zone}` has no value at "
                                 f"'{attr}' (via source).")
        return copy.deepcopy(v)

    def whole(self) -> Dict[str, Any]:
        return self._with(_store_dict(self._m, "zone", self._zone, ""))

    def proxy_get(self, key: Any, default: Any = None) -> Any:
        """get(source, key, default): a path of the zone's data."""
        hit, got = self._changed(str(key))
        if hit:
            return default if got is _MISS else got
        try:
            found, v = self._m.store_read("zone", self._zone, str(key))
        except VTTError:
            return default
        return copy.deepcopy(v) if found else default

    def __setattr__(self, attr: str, value: Any) -> None:
        if attr.startswith("_"):
            object.__setattr__(self, attr, value)
            return
        self._m.store_write("zone", self._zone, attr, value)


class StoreSourceProxy(_ActionSource):
    """`source` of a formula kept in a store's data (#656): a container of
    team data, a zone's data, a map's vars or the match vars. Reads and
    writes go through the store's own reader and writer (its clamps,
    #364)."""

    __slots__ = ("_m", "_ref", "_base_path")

    def __init__(self, match: "Match", ref: Tuple[str, str],
                 base_path: str = "", changes: Tuple[Any, ...] = ()):
        object.__setattr__(self, "_m", match)
        object.__setattr__(self, "_ref", ref)
        object.__setattr__(self, "_base_path", base_path)
        object.__setattr__(self, "_changes", changes)

    def stored(self) -> "StoreSourceProxy":
        return StoreSourceProxy(self._m, self._ref, self._base_path)

    def _stored_top(self, key: str) -> Any:
        return self.stored().proxy_get(key, _MISS)

    def _full(self, attr: str) -> str:
        return f"{self._base_path}.{attr}" if self._base_path else attr

    def _label(self) -> str:
        kind, name = self._ref
        return f"{kind}:{name}" if name else kind

    def __getattr__(self, attr: str) -> Any:
        if attr.startswith("_"):
            raise AttributeError(attr)
        got = self.proxy_get(attr, _MISS)
        if got is _MISS:
            raise AttributeError(f"`{self._label()}` has no value at "
                                 f"'{self._full(attr)}' (via source).")
        return got

    def whole(self) -> Dict[str, Any]:
        return self._with(_store_dict(self._m, *self._ref,
                                      self._base_path))

    def proxy_get(self, key: Any, default: Any = None) -> Any:
        """get(source, key, default): a dotted path under the container."""
        hit, got = self._changed(str(key))
        if hit:
            return default if got is _MISS else got
        try:
            found, v = self._m.store_read(*self._ref, self._full(str(key)))
        except VTTError:
            return default
        return copy.deepcopy(v) if found else default

    def __setattr__(self, attr: str, value: Any) -> None:
        if attr.startswith("_"):
            object.__setattr__(self, attr, value)
            return
        self._m.store_write(*self._ref, self._full(attr), value)


def _store_dict(m: "Match", kind: str, name: str, path: str
                ) -> Dict[str, Any]:
    """A copy of the dict a store holds at `path` ({} without one)."""
    try:
        _found, v = m.store_read(kind, name, path)
    except VTTError:
        return {}
    return copy.deepcopy(v) if isinstance(v, dict) else {}


def make_source(entity: "Entity", action: "Action") -> Any:
    """`source` for `action` used by `entity`: its var container
    (SourceProxy), its status instance for an action a status grants
    (#412), or the zone's data for a zone's action (#338), with what the
    effects on the action change there (#702)."""
    path, changes = action.container_path, action.source_changes
    if path.startswith(ZONE_SOURCE_PREFIX) \
            and getattr(entity, "_match", None) is not None:
        return ZoneSourceProxy(entity._match,
                               path[len(ZONE_SOURCE_PREFIX):], changes)
    if path.startswith(STATUS_SOURCE_PREFIX):
        return StatusSourceProxy(entity, path[len(STATUS_SOURCE_PREFIX):],
                                 changes)
    return SourceProxy(entity, path, changes)


def sub_source(proxy: Any, cont: str) -> Any:
    """`source` for the container `cont` inside `proxy` ('' = the proxy
    itself); None where it holds no containers by path (a status, a
    zone's action source, this_action)."""
    if not cont:
        return proxy
    if isinstance(proxy, SourceProxy):
        return SourceProxy(proxy._entity, proxy._full(cont),
                           _changes.under(proxy._changes, cont))
    if isinstance(proxy, StoreSourceProxy):
        return StoreSourceProxy(proxy._m, proxy._ref, proxy._full(cont),
                                _changes.under(proxy._changes, cont))
    if isinstance(proxy, ZoneSourceProxy):
        return StoreSourceProxy(proxy._m, ("zone", proxy._zone), cont,
                                _changes.under(proxy._changes, cont))
    return None


def source_label(proxy: Any) -> str:
    """Where a proxy's data stands, for a message."""
    if isinstance(proxy, SourceProxy):
        return f"{proxy._entity.id} {proxy._base_path}".strip()
    if isinstance(proxy, StatusSourceProxy):
        return f"{proxy._entity.id} {STATUS_SOURCE_PREFIX}{proxy._status}"
    if isinstance(proxy, ZoneSourceProxy):
        return f"{ZONE_SOURCE_PREFIX}{proxy._zone}"
    if isinstance(proxy, StoreSourceProxy):
        return f"{proxy._label()} {proxy._base_path}".strip()
    return f"action {proxy._action.name}"


# ----------------------------------------------------------------------
# An action's own data (this_action, action_get / action_set, #22)
# ----------------------------------------------------------------------

# A status-granted action keeps the data it writes in the status instance,
# under action_data.<action>, so each holder counts on its own (the
# definition, shared by every holder, stays as written).
STATUS_ACTION_DATA_KEY = "action_data"
ZONE_ACTION_DATA_KEY = "action_data"



def _status_action_names(action: "Action") -> Optional[Tuple[str, str]]:
    """(status, action name) for an action a status grants, else None."""
    if not action.full_path.startswith(STATUS_SOURCE_PREFIX):
        return None
    rest = action.full_path[len(STATUS_SOURCE_PREFIX):]
    return rest.rsplit(f".{ACTIONS_KEY}.", 1)[0], action.name


def _dig(d: Any, path: str) -> Any:
    for seg in path.split("."):
        if not isinstance(d, dict) or seg not in d:
            return _MISS
        d = d[seg]
    return d


def action_holder(match: "Match", action: "Action") -> Optional["Entity"]:
    """The unit whose data holds the action (a vehicle for a seat action,
    the bearer for a status's)."""
    return match.entities.get(action.holder) if action.holder else None


def action_value(match: "Match", action: "Action", key: str,
                 default: Any = _MISS) -> Any:
    """The value at `key` (a dotted path) in the action's own dict, as the
    effects on it change it (#702); `default` (else _MISS) when it holds
    nothing there."""
    if action.own_changes:
        def stored(k: str) -> Any:
            v = stored_action_value(match, action, k)
            return _changes.MISSING if v is _MISS else v
        hit, got = _changes.read(action.own_changes, key, stored, True)
        if hit:
            return default if got is _changes.MISSING else got
    return stored_action_value(match, action, key, default)


def stored_action_value(match: "Match", action: "Action", key: str,
                        default: Any = _MISS) -> Any:
    """The value at `key` (a dotted path) the action's own dict holds, read
    live; for a status's action the instance's action_data first, then
    the definition's action (at the instance's level). `default` (else
    _MISS) when it holds nothing there."""
    zname = zone_of_action(action)
    if zname is not None:
        # A zone's action (#338): the zone's own action_data first, then
        # the action's dict (the zone's or its definition's).
        try:
            found, data = match.store_read("zone", zname, "")
        except VTTError:
            return default
        got = _dig(data.get(ZONE_ACTION_DATA_KEY) if isinstance(data, dict)
                   else None, f"{action.name}.{key}")
        if got is not _MISS:
            return got
        got = _dig(match.zone_actions(zname), f"{action.name}.{key}")
        return default if got is _MISS else got
    holder = action_holder(match, action)
    if holder is None:
        return default
    st = _status_action_names(action)
    if st is None:
        got = _dig(holder.vars, f"{action.full_path}.{key}")
        return default if got is _MISS else got
    sname, aname = st
    inst = holder.status.get(sname)
    if not isinstance(inst, dict):
        return default
    got = _dig(inst.get(STATUS_ACTION_DATA_KEY), f"{aname}.{key}")
    if got is not _MISS:
        return got
    acts = match.status_field(inst, sname, "actions")
    got = _dig(acts, f"{aname}.{key}")
    return default if got is _MISS else got


def _action_dict(match: "Match", action: "Action") -> Dict[str, Any]:
    """A copy of the action's own dict; a zone's or a status's action
    with the data kept beside it on top."""
    layers: List[Any] = []
    zname = zone_of_action(action)
    holder = action_holder(match, action)
    if zname is not None:
        layers = [_dig(match.zone_actions(zname), action.name),
                  _dig(_store_dict(match, "zone", zname, ""),
                       f"{ZONE_ACTION_DATA_KEY}.{action.name}")]
    elif holder is not None:
        st = _status_action_names(action)
        if st is None:
            layers = [_dig(holder.vars, action.full_path)]
        else:
            inst = holder.status.get(st[0])
            if isinstance(inst, dict):
                layers = [_dig(match.status_field(inst, st[0], "actions"),
                               st[1]),
                          _dig(inst, f"{STATUS_ACTION_DATA_KEY}.{st[1]}")]
    out: Dict[str, Any] = {}
    for layer in layers:
        if isinstance(layer, dict):
            out.update(copy.deepcopy(layer))
    return out


def action_write(match: "Match", action: "Action", key: str,
                 value: Any) -> List[str]:
    """Write `key` (a dotted path) in the action's own dict through the
    store chokepoints: write_var for an action in a unit's vars, a status
    change (hooks, lines) for a status's action, whose data goes into the
    instance. Returns the log lines."""
    from logic import check_store_path, _own_value, _set_in
    check_store_path(key, "action data path")
    if "." in key and (zone_of_action(action) is not None
                       or _status_action_names(action) is not None):
        # The data written here is kept apart from the action's own dict
        # (the zone's / instance's action_data) and its key wins whole: a
        # nested write starts from what the definition gives, or
        # `cfg.n = 1` took `cfg.m` away.
        top = key.split(".")[0]
        whole = stored_action_value(match, action, top)
        if isinstance(whole, dict) and value is not None:
            box = {top: copy.deepcopy(whole)}
            _set_in(box, key, value, f"action `{action.name}`'s data")
            key, value = top, box[top]
    zname = zone_of_action(action)
    if zname is not None:
        # A zone's action (#338): its data under action_data.<action>.
        if value is None:
            match.store_delete("zone", zname,
                               f"{ZONE_ACTION_DATA_KEY}.{action.name}.{key}")
        else:
            match.store_write("zone", zname,
                              f"{ZONE_ACTION_DATA_KEY}.{action.name}.{key}",
                              value)
        return []
    holder = action_holder(match, action)
    if holder is None:
        raise VTTError(f"the unit holding action `{action.name}` is gone.")
    st = _status_action_names(action)
    if st is None:
        return holder.write_var(f"{action.full_path}.{key}", value)
    sname, aname = st
    inst = holder.status.get(sname)
    if not isinstance(inst, dict):
        raise VTTError(f"`{holder.id}` no longer holds status `{sname}`, "
                       f"which grants action `{aname}`.")
    before = copy.deepcopy(inst)
    owned = _own_value(value)
    cur = inst.setdefault(STATUS_ACTION_DATA_KEY, {})
    if not isinstance(cur, dict):
        raise VTTError(f"`{holder.id}.{sname}.{STATUS_ACTION_DATA_KEY}` "
                       f"isn't a dict.")
    cur = cur.setdefault(aname, {})
    if not isinstance(cur, dict):
        raise VTTError(f"`{holder.id}.{sname}.{STATUS_ACTION_DATA_KEY}."
                       f"{aname}` isn't a dict.")
    segs = key.split(".")
    for seg in segs[:-1]:
        nxt = cur.setdefault(seg, {})
        if not isinstance(nxt, dict):
            raise VTTError(f"`{key}` passes through a value that isn't a "
                           f"dict in action `{aname}`'s data.")
        cur = nxt
    cur[segs[-1]] = owned
    return match._emit_status_diff(holder.id, sname, before,
                                   copy.deepcopy(inst))


class ActionDataProxy(DataProxy):
    """`this_action` (#22): the action's own dict, by attribute.
    `this_action.cooldown_left` reads it; `this_action.hits -= 1` writes
    through action_write (write_var for an action in vars, the status
    instance's action_data for a status's action), so var hooks, status
    hooks and template tracking see it like any write there."""

    __slots__ = ("_match", "_action")

    def __init__(self, match: "Match", action: "Action"):
        object.__setattr__(self, "_match", match)
        object.__setattr__(self, "_action", action)

    def stored(self) -> "ActionDataProxy":
        """The dict as it is held, without the effects on it (#702)."""
        if not self._action.own_changes:
            return self
        act = copy.copy(self._action)
        act.own_changes = ()
        return ActionDataProxy(self._match, act)

    def store_value(self) -> Dict[str, Any]:
        return self.stored().whole()

    def __getattr__(self, attr: str) -> Any:
        if attr.startswith("_"):
            raise AttributeError(attr)
        got = action_value(self._match, self._action, attr)
        if got is _MISS:
            raise AttributeError(
                f"action `{self._action.name}` has no value at '{attr}' "
                f"(via this_action).")
        return got

    def __setattr__(self, attr: str, value: Any) -> None:
        if attr.startswith("_"):
            object.__setattr__(self, attr, value)
            return
        self._match.surface_log(action_write(self._match, self._action,
                                             attr, value))

    def whole(self) -> Dict[str, Any]:
        """The action's fields with what was written over them, as the
        effects on the action change them (#702)."""
        return _changes.apply_leaves(_action_dict(self._match, self._action),
                                     self._action.own_changes, True)

    def proxy_get(self, key: str, default: Any = None) -> Any:
        """get(this_action, key, default)."""
        got = action_value(self._match, self._action, str(key))
        return default if got is _MISS else got


# What eval_at() takes as its owner beside a unit or a store name (#656).
FORMULA_OWNERS = (SourceProxy, StatusSourceProxy, ZoneSourceProxy,
                  StoreSourceProxy, ActionDataProxy)


# ----------------------------------------------------------------------
# Cooldowns (#22)
# ----------------------------------------------------------------------

COOLDOWN_LEFT_KEY = "cooldown_left"
COOLDOWN_STARTED_KEY = "cooldown_started"
# Who used a zone's action (#338): its cooldown counts on that unit's turns.
COOLDOWN_USER_KEY = "cooldown_user"
COOLDOWN_WHENS = ("turn_start", "turn_end", "never")


def _number(v: Any) -> Optional[float]:
    import math
    if isinstance(v, bool) or not isinstance(v, (int, float)) \
            or not math.isfinite(v):
        return None
    return v


def cooldown_left(match: "Match", action: "Action") -> Any:
    """The turns of cooldown the action has left: its `cooldown_left`
    when that is a number above 0, else 0."""
    v = _number(action_value(match, action, COOLDOWN_LEFT_KEY, None))
    return v if v is not None and v > 0 else 0


def _cooldown_eval(match: "Match", src: str, self_id: str,
                   action: "Action", attr: Dict[str, Any],
                   what: str, extra: Optional[Dict[str, Any]] = None) -> float:
    from formula import FormulaEngine, EvalCtx
    extras = expression_extras(action, self_id, extra)
    bindings = dict(attr)
    bindings["this_action"] = ActionDataProxy(match, action)
    try:
        val = FormulaEngine(match).eval_expression(
            src, EvalCtx(this=match.current_entity_id(), target=self_id,
                         extras=extras),
            attr_bindings=bindings)
    except Exception as ex:      # noqa: BLE001 - reported to the caller
        raise VTTError(f"{what} of `{action.name}` failed: {ex}")
    num = _number(val)
    if num is None:
        raise VTTError(f"{what} of `{action.name}` gave {val!r}, not a "
                       f"number.")
    if abs(num) > COOLDOWN_MAX:
        # A 1e308 cooldown became a 309-digit number the refusal printed
        # whole: no count of turns is that long.
        raise VTTError(f"{what} of `{action.name}` gave {num:.3g}, past the "
                       f"longest cooldown ({COOLDOWN_MAX} turns).")
    return int(num) if float(num).is_integer() else num


COOLDOWN_MAX = 10 ** 9


def start_cooldown(match: "Match", action: "Action", actor_id: str,
                   extra_ctx: Optional[Dict[str, Any]] = None) -> List[str]:
    """After a successful use (or a cancelled one that isn't refunded):
    the action's `cooldown` (a number, or an expression with self = the
    actor and `source` its container) through the action_cooldown_start_formula rule into
    `cooldown_left`, and the turn it started into `cooldown_started`.
    Nothing for an action without a cooldown. A formula that fails or
    gives no number starts no cooldown and is named in a ⚠️."""
    if action.cooldown is None or action_holder(match, action) is None:
        return []
    try:
        if isinstance(action.cooldown, str):
            base = _cooldown_eval(
                match, action.cooldown, actor_id, action,
                expression_bindings(action, actor_id, match), "the cooldown",
                extra_ctx)
        else:
            base = action.cooldown
        rule = str(match.rules.get("action_cooldown_start_formula")
                   or "cooldown")
        left = _cooldown_eval(match, rule, actor_id, action,
                              {"cooldown": base},
                              "action_cooldown_start_formula", extra_ctx)
    except VTTError as ex:
        return [match.unit_tag(actor_id) + f"⚠️ {ex} No cooldown started."]
    log = list(action_write(match, action, COOLDOWN_LEFT_KEY, left))
    log += action_write(match, action, COOLDOWN_STARTED_KEY,
                        match.turns_elapsed)
    if zone_of_action(action) is not None:
        # A zone's action (#338) counts down on its user's turns.
        log += action_write(match, action, COOLDOWN_USER_KEY, actor_id)
    return log


def cooldown_refusal(match: "Match", action: "Action",
                     actor_id: str) -> Optional[str]:
    """The refusal of an action on cooldown (#22), None when it is ready:
    action_cooldown_message_format filled with the actor's placeholders
    plus {actor}, {action}, {left}."""
    from logic import RULES_REGISTRY
    if action.cooldown is None and action_value(
            match, action, COOLDOWN_LEFT_KEY, None) is None:
        return None
    left = cooldown_left(match, action)
    if not left:
        return None
    if abs(left) > COOLDOWN_MAX:
        left = f"{left:.3g}"     # a value a GM wrote by hand
    fmt = str(match.rules.get("action_cooldown_message_format") or "") \
        or RULES_REGISTRY["action_cooldown_message_format"]["default"]
    actor = match.entities.get(actor_id)
    extra = {"actor": actor_id, "action": action.name, "left": left}
    if actor is None:
        return fmt.replace("{action}", action.name).replace(
            "{left}", str(left))
    return match.render_unit_message(fmt, actor_id, actor.name, actor.x,
                                     actor.y, actor.vars,
                                     actor.part_of or "", extra=extra)


def tick_cooldowns(match: "Match", unit_ids: List[str],
                   when: str = "turn_end") -> List[str]:
    """The cooldowns of the actions `unit_ids` hold count down (#22), at
    the action_cooldown_when phase of their own turn: each action whose
    `cooldown_left` is above 0 takes the action_cooldown_tick_formula's
    value, unless its cooldown started this very turn (so cooldown n is
    n of the holder's own turns). A vehicle outside the turn order counts
    its actions down on the turns of the units riding it."""
    rules = match.rules
    src = str(rules.get("action_cooldown_tick_formula")
              or "cooldown_left - 1")
    log: List[str] = []
    holders: List[str] = []
    for uid in unit_ids:
        if uid not in holders:
            holders.append(uid)
        e = match.entities.get(uid)
        if e is not None and e.is_mounted and e.mounted_on \
                and e.mounted_on not in match.turn_order \
                and e.mounted_on not in holders:
            holders.append(e.mounted_on)
    # The zones' actions (#338) count on the turns of the unit that used
    # them, wherever it stands now.
    zone_acts: List[Tuple[str, "Action"]] = []
    for mp in match.maps.values():
        for zn in match.zones_with_actions(mp):
            for acts in zone_action_list(match, zn).values():
                for act in acts:
                    user = action_value(match, act, COOLDOWN_USER_KEY, None)
                    if user in holders:
                        act.holder = user
                        zone_acts.append((user, act))
                    elif user not in match.entities \
                            or not match.entities[user].is_alive:
                        # L94: its user died or left, or none is recorded (a
                        # stamped zone, a cooldown a formula set); the action
                        # counts at every turn's phase, as an action held by
                        # no one.
                        act.holder = None
                        zone_acts.append(("", act))
    if any(u == "" for u, _a in zone_acts):
        holders.append("")
    for hid in holders:
        if hid == "":
            for _u, act in [x for x in zone_acts if x[0] == ""]:
                left = cooldown_left(match, act)
                started = action_value(match, act, COOLDOWN_STARTED_KEY,
                                       None)
                if not left or (when != "turn_start"
                                and started == match.turns_elapsed):
                    continue
                if when == "turn_start" and started is not None:
                    log += action_write(match, act, COOLDOWN_STARTED_KEY,
                                        None)
                    continue
                try:
                    new = _cooldown_eval(match, src, None, act,
                                         {"cooldown_left": left},
                                         "action_cooldown_tick_formula")
                    log += action_write(match, act, COOLDOWN_LEFT_KEY, new)
                except VTTError as ex:
                    log.append(f"⚠️ {ex}")
            continue
        e = match.entities.get(hid)
        if e is None:
            continue
        mine = [a for acts in discover_actions(e, rules).values()
                for a in acts if zone_of_action(a) is None]
        mine += [a for u, a in zone_acts if u == hid]
        for act in mine:
            if hid not in match.entities:
                return log
            left = cooldown_left(match, act)
            if not left:
                continue
            started = action_value(match, act, COOLDOWN_STARTED_KEY,
                                   None)
            if when == "turn_start":
                # The first own turn start after the use is the first of
                # its n turns: it doesn't count (L65: counting it made
                # `cooldown: n` block n - 1 turns, 1 none). The stamp
                # goes once spent.
                if started is not None:
                    log += action_write(match, act, COOLDOWN_STARTED_KEY,
                                        None)
                    continue
            elif started == match.turns_elapsed:
                continue
            try:
                new = _cooldown_eval(match, src, hid, act,
                                     {"cooldown_left": left},
                                     "action_cooldown_tick_formula")
                log += action_write(match, act, COOLDOWN_LEFT_KEY, new)
            except VTTError as ex:
                log.append(match.unit_tag(hid) + f"⚠️ {ex}")
    return log


def find_unit_action(match: "Match", eid: str, name: Any,
                     path: Any = None, fn: str = "action_get") -> "Action":
    """The action `name` unit `eid` can use (its own, a status's, its
    seat's when it rides), narrowed by its full path; refused when none or
    several match (naming their paths)."""
    e = match.entities.get(eid)
    if e is None:
        raise NotFound(f"{fn}: no unit `{eid}`.")
    found = discover_actions(e, match.rules)
    for n, acts in discover_mount_actions(e, match, match.rules).items():
        found.setdefault(n, []).extend(acts)
    acts = lookup_action(found, str(name), match.rules)
    if path is not None:
        acts = [a for a in acts if a.full_path == str(path)]
    if not acts:
        where = f" at `{path}`" if path is not None else ""
        raise NotFound(f"{fn}: `{eid}` has no action `{name}`{where}.")
    if len(acts) > 1:
        raise VTTError(f"{fn}: `{eid}` has several actions `{name}` ("
                       + ", ".join(f"`{a.full_path}`" for a in acts)
                       + "); name one with path=.")
    return acts[0]


# ----------------------------------------------------------------------
# The action use log (#307)
# ----------------------------------------------------------------------

# How many uses the match keeps (Match.action_log), newest last.
ACTION_LOG_MAX = 2000
ACTION_SINCE_WORDS = ("own_turn", "turn", "round", "ever")


def record_action_use(match: "Match", unit: str, name: str, path: str,
                      tags: Any, outcome: str) -> None:
    """One use of an action by `unit` (the unit the command named: a rider
    for its seat's action) into the match's log; `outcome` used (it ran),
    cancelled (reactions cancelled it and it wasn't refunded) or added
    (actions_used_add)."""
    match.action_log.append({
        "unit": unit, "name": name, "path": path,
        "tags": [str(t) for t in (tags or [])],
        "turn": match.turns_elapsed, "round": int(match.round_number),
        "outcome": outcome,
    })
    if len(match.action_log) > ACTION_LOG_MAX:
        del match.action_log[:len(match.action_log) - ACTION_LOG_MAX]


def action_uses(match: "Match", eid: str, since: Any = "own_turn",
                tag: Any = None, name: Any = None, path: Any = None,
                fn: str = "actions_used") -> List[Dict[str, Any]]:
    """The log entries of `eid`'s uses since a point, oldest first:
    `own_turn` (since its own latest turn began; every one before its
    first turn), `turn`, `round` (refused under ATB) or `ever`, narrowed by
    a tag filter, an action name and a full action path."""
    since = str(since)
    if since not in ACTION_SINCE_WORDS:
        raise VTTError(f"{fn}(since=): one of "
                       f"{', '.join(ACTION_SINCE_WORDS)}, not {since!r}.")
    if since == "round" and (match.rules.get("turn_mode") == "atb"):
        raise VTTError(f"{fn}(since='round'): ATB has no rounds; use "
                       f"'turn', 'own_turn' or 'ever'.")
    if tag is not None:
        try:
            check_tag_filter(tag)
        except VTTError as ex:
            raise VTTError(f"{fn}(tag=): {ex}")
    start = match.own_turn_at.get(eid, 0)
    out: List[Dict[str, Any]] = []
    for r in match.action_log:
        if r.get("unit") != eid:
            continue
        if since == "own_turn" and int(r.get("turn", 0)) < start:
            continue
        if since == "turn" and int(r.get("turn", 0)) != match.turns_elapsed:
            continue
        if since == "round" and int(r.get("round", 0)) != int(
                match.round_number):
            continue
        if name is not None and r.get("name") != str(name):
            continue
        if path is not None and r.get("path") != str(path):
            continue
        if tag is not None and not tag_filter_matches(r.get("tags") or [],
                                                      tag):
            continue
        out.append(r)
    return out


def remove_action_use(match: "Match", eid: str, name: Any = None,
                      tag: Any = None, path: Any = None) -> bool:
    """Take the newest use of `eid` matching the filters out of the log
    (actions_used_remove). True when one went."""
    if tag is not None:
        try:
            check_tag_filter(tag)
        except VTTError as ex:
            raise VTTError(f"actions_used_remove(tag=): {ex}")
    for i in range(len(match.action_log) - 1, -1, -1):
        r = match.action_log[i]
        if r.get("unit") != eid:
            continue
        if name is not None and r.get("name") != str(name):
            continue
        if path is not None and r.get("path") != str(path):
            continue
        if tag is not None and not tag_filter_matches(r.get("tags") or [],
                                                      tag):
            continue
        del match.action_log[i]
        return True
    return False


def use_unit(actor_id: str, extra_ctx: Optional[Dict[str, Any]]) -> str:
    """The unit a use is recorded on: the unit the command named (a rider
    using its seat's action, whichever unit mount_action_actor makes act)."""
    rider = (extra_ctx or {}).get("rider")
    return rider if isinstance(rider, str) and rider else actor_id


# The partial templates whose on_give is running: a give of one of them
# from inside its own code builds the container plainly (user design).
GIVING_TEMPLATES: "contextvars.ContextVar[frozenset]" = contextvars.ContextVar(
    "GIVING_TEMPLATES", default=frozenset())
# The `giver` of the give whose on_give is running, for a give its code
# makes (a kit's code giving another partial passes it on).
GIVE_GIVER: "contextvars.ContextVar[Optional[str]]" = contextvars.ContextVar(
    "GIVE_GIVER", default=None)


def current_giver() -> Optional[str]:
    """The giver of a give made now: inside a template's on_give the
    giver of that give, inside an action body its acting unit, else
    None."""
    if GIVING_TEMPLATES.get():
        return GIVE_GIVER.get()
    origin = ACTION_ORIGIN.get()
    return origin[0] if origin else None


def template_give_prepare(match: Any, name: str, path: Optional[str],
                          args: Dict[str, Any], check_args: bool = True,
                          add: bool = False
                          ) -> Tuple[Dict[str, Any], str, Dict[str, Any]]:
    """(template, path, args) for a give of partial `name`: the path typed
    or else the template's default, the args checked against its
    declarations with the defaults filled (logic.template_give_args)."""
    from logic import TEMPLATE_GIVE_PATH_KEY, check_store_path
    t = match._template_library().get(name)
    if not isinstance(t, dict):
        t = (match.template_pins.get(name) or {}) if name in \
            getattr(match, "template_pins", {}) else {}
    if not path:
        path = t.get(TEMPLATE_GIVE_PATH_KEY) if isinstance(t, dict) else None
        if not path:
            raise VTTError(f"`{name}` has no default path; name one "
                           f"(`!template give {name} <unit> <path>`, or "
                           f"`!template path {name} <path>`).")
    if path in ("", "."):
        raise VTTError("A partial is given into a var path (`inventory.axe`"
                       "); "
                       + ("a whole unit takes layers at its spawn "
                          "(`!template spawn ... layers=`)." if add else
                          "a whole unit is built from one through an entity "
                          "template whose vars reference it."))
    check_store_path(path, "Var path")
    if not check_args:
        return t, path, {}
    return t, path, template_args_filled(match, t, args, name)


def template_args_filled(match: Any, t: Any, args: Optional[Dict[str, Any]],
                         name: str) -> Dict[str, Any]:
    """The args a give or a spawn of template `name` runs with: checked
    against its declarations with the defaults filled
    (logic.template_give_args); a unit arg must name a unit."""
    from logic import template_give_args
    filled = template_give_args(t if isinstance(t, dict) else {},
                                dict(args or {}), name)
    for k, spec in ((t or {}).get("args") or {}).items():
        if spec.get("type") == "unit" and filled.get(k) is not None \
                and filled[k] not in match.entities:
            raise NotFound(f"`{name}`: `{k}` names no unit "
                           f"(`{filled[k]}`).")
    return filled


async def template_give(match: Any, mgr: Any, ctx: Any, e: Any, name: str,
                        path: Optional[str], args: Dict[str, Any],
                        giver: Optional[str] = None, add: bool = False,
                        answers: Optional[List[Any]] = None
                        ) -> Tuple[bool, Optional[Any], List[str], str]:
    """Give partial `name` to unit `e` (user design): (ok, why, log, path).
    A template holding `on_give` hands the give to that program, run like
    an action body on `e` (one transaction, fail() refuses and changes
    nothing; bindings self, args, template_path, template_name, giver),
    which builds the container itself with give_template(self,
    template_path, template_name); a give of the same template from
    inside its own code, and a template without one, builds it plainly
    (Match.give_partial). `add` lays it on the container there as a layer
    (#673); the code reads it as `template_add`. `answers`: those typed
    for the choices the code asks (#726)."""
    from logic import TEMPLATE_ON_GIVE_KEY
    if name in GIVING_TEMPLATES.get():
        # Its own code building the container: plainly, args unread.
        _t, path, _f = template_give_prepare(match, name, path, {},
                                             check_args=False)
        return True, None, match.give_partial(e, path, name, add), path
    t, path, filled = template_give_prepare(match, name, path, args,
                                            add=add)
    code = t.get(TEMPLATE_ON_GIVE_KEY) if isinstance(t, dict) else None
    if answers and not code:
        raise VTTError(_no_questions(name, "on_give"))
    if not code:
        return True, None, match.give_partial(e, path, name, add), path
    act = Action(name=f"{name}.on_give", body=code, description="",
                 target_type="none", container_path="",
                 full_path=f"template:{name}.on_give")
    token = GIVING_TEMPLATES.set(GIVING_TEMPLATES.get() | {name})
    gtoken = GIVE_GIVER.set(giver)
    htoken = _code_text_hidden(t)
    tout: Dict[str, Any] = {}
    try:
        ok, why = await run_action(
            act, actor_id=e.id, target=None, args=filled, match=match,
            mgr=mgr, ctx=ctx, finish=False, skip_checks=True,
            quiet_fail=True, answers=answers, target_out=tout,
            extra_bindings={"template_path": path, "template_name": name,
                            "template_add": add, "giver": giver})
    finally:
        _code_text_restore(htoken)
        GIVE_GIVER.reset(gtoken)
        GIVING_TEMPLATES.reset(token)
    left = list(answers or [])[int(tout.get("answers_used", 0)):]
    return ok, why, _unused_answers(name, left) if ok else [], path


def _no_questions(name: str, key: str) -> str:
    return (f"`{name}` asks no questions (it has no {key} code), so it "
            f"takes no `answer=`.")


def _unused_answers(name: str, left: List[Any]) -> List[str]:
    """The warning about `answer=` words a template's code never asked for
    (as an action's: a typo'd count, or a branch the caller didn't
    expect)."""
    if not left:
        return []
    return [f"⚠️ `{name}` asked for fewer answers; unused: "
            + ", ".join(f"`{a}`" for a in left) + "."]


def _code_text_hidden(tpl: Any) -> Any:
    """While a template's own code runs for a caller who may not read the
    template (creator_template_use `use`), its error notes give the line's
    number only (V32: the quoted line let that host read the code a line
    at a time). Returns the token _code_text_restore takes."""
    from logic import FORMULA_TEXT_HIDDEN, TEMPLATE_VIEWER, template_hidden
    if template_hidden(tpl, TEMPLATE_VIEWER.get()):
        return FORMULA_TEXT_HIDDEN.set(True)
    return None


def _code_text_restore(token: Any) -> None:
    if token is not None:
        from logic import FORMULA_TEXT_HIDDEN
        FORMULA_TEXT_HIDDEN.reset(token)


async def template_spawn(match: Any, mgr: Any, ctx: Any, name: str,
                         tpl: Dict[str, Any], args: Dict[str, Any],
                         place: Any, answers: Optional[List[Any]] = None
                         ) -> Tuple[bool, Optional[Any], List[str],
                                    List[str]]:
    """Spawn entity template `name` (#627): (ok, why, ids, log). The args
    are checked against the template's `args` first (undeclared,
    mistyped or missing refused, before anything spawns); `place()` makes
    the units (a list of new ids and the spawn's log lines). A template
    holding `on_spawn` then runs it on each new unit in turn, like an
    action body (self = the unit; bindings args, template_name), all in
    one transaction with the spawn: a fail() or an error takes every unit
    of the spawn back and the match is as it was, its dice too when the
    spawn is no part of an action. Without code, the spawn is `place()`
    alone. The code may ask (#726, choose() and its family): each unit
    in turn takes its answers from `answers`, then at a prompt; inside an
    action the questions join the action's own."""
    from logic import TEMPLATE_ON_SPAWN_KEY
    filled = template_args_filled(match, tpl, args, name)
    code = tpl.get(TEMPLATE_ON_SPAWN_KEY) if isinstance(tpl, dict) else None
    if answers and not code:
        raise VTTError(_no_questions(name, "on_spawn"))
    pre = match.to_dict(include_history=False) if code else None
    hist = match.history.mark() if code else None
    rng = _snapshot_rng(match) if code and match._action_depth == 0 else None
    # What the spawn's hooks surface (an on_entity_spawned passive's say())
    # goes to the command's sink or the action buffer at once; a spawn taken
    # back (its code refused it, or a copy didn't fit and the placement
    # rolled back) drops it, as a rolled-back action drops its buffered
    # lines (L60).
    mark = match._surface_mark()
    if not code:
        try:
            ids, log = place()
        except BaseException:
            match._take_surfaced(mark)
            raise
        return True, None, ids, log
    # The units' arrival hooks (#557) fire once their code has run.
    arrived: List[str] = []
    with held_arrivals(arrived):
        res = await _template_spawn_code(match, mgr, ctx, name, tpl, filled,
                                         code, pre, hist, mark, place,
                                         list(answers or []))
    if res[0]:
        res[3].extend(arrived)
    elif rng is not None:
        # L121, as an action's: the same command again draws the same.
        _restore_rng(match, rng)
    return res


async def _template_spawn_code(match: Any, mgr: Any, ctx: Any, name: str,
                               tpl: Dict[str, Any], filled: Dict[str, Any],
                               code: str, pre: Any, hist: Any, mark: Any,
                               place: Any, answers: List[Any]
                               ) -> Tuple[bool, Optional[Any], List[str],
                                          List[str]]:
    """template_spawn's place() and on_spawn runs."""
    try:
        ids, log = place()
    except BaseException:
        match._take_surfaced(mark)
        raise
    act = Action(name=f"{name}.on_spawn", body=code, description="",
                 target_type="none", container_path="",
                 full_path=f"template:{name}.on_spawn")
    for eid in ids:
        if eid not in match.entities:
            continue
        htoken = _code_text_hidden(tpl)
        tout: Dict[str, Any] = {}
        try:
            ok, why = await run_action(
                act, actor_id=eid, target=None, args=dict(filled),
                match=match, mgr=mgr, ctx=ctx, finish=False,
                skip_checks=True, quiet_fail=True, answers=answers,
                target_out=tout,
                extra_bindings={"template_name": name})
        except BaseException:
            _code_text_restore(htoken)
            htoken = None
            # A formula error in the code (run_action rolled its own body
            # back): the units the spawn made go too.
            _rollback_match(match, mgr, pre)
            match.history.rewind(hist)
            match._take_surfaced(mark)
            raise
        finally:
            _code_text_restore(htoken)
        if not ok:
            _rollback_match(match, mgr, pre)
            match.history.rewind(hist)
            match._take_surfaced(mark)
            return False, why, [], []
        answers = answers[int(tout.get("answers_used", 0)):]
    return True, None, ids, log + _unused_answers(name, answers)


def _count_word(tok: str) -> bool:
    """A direction's count: a whole number word (`2`), no `=`."""
    return tok.isdigit()


def _direction_cell(match: Any, actor: Optional[str], word: str,
                    tokens: List[str], map_name: Optional[str]) -> "Coord":
    """W17: the cell `n` steps from the actor's anchor toward `word` (n the
    count after it, default 1), on the actor's map. The anchor is the
    unit's top-left cell, so for a multi-tile body the direction is where
    the anchor shifts to (user call)."""
    ae = match.entities.get(actor) if actor else None
    if ae is None:
        raise VTTError(f"`{word}` counts from the acting unit, and there is "
                       f"none here; give `<x> <y>`.")
    if word not in CARDINAL_DIRECTIONS and not match.rules.get(
            "allow_diagonal_movement", False):
        raise VTTError(f"`{word}` is diagonal, and allow_diagonal_movement "
                       f"is off; give `<x> <y>` or up / down / left / "
                       f"right.")
    n = 1
    if len(tokens) > 1 and _count_word(tokens[1]):
        n = int(tokens[1])
        if n < 1 or n > 10 ** 6:
            raise VTTError(f"the count after `{word}` is a whole number "
                           f"from 1, got {tokens[1]}.")
    home = match.map_of(ae)
    if map_name is not None and map_name != home.name:
        raise VTTError(f"`{word}` counts from `{ae.id}` on map "
                       f"`{home.name}`; map= can't name another map.")
    dx, dy = FACING_VECTORS[word]
    return _check_on_map(match, ae.x + dx * n, ae.y + dy * n, actor, None)


def _check_on_map(match: Any, x: int, y: int,
                  actor: Optional[str] = None,
                  map_name: Optional[str] = None) -> "Coord":
    """A location target names a cell of the map (one off it used to run
    the body on a cell nothing can occupy): the map it names, else the
    acting unit's map, else the match's only map. Returns the Coord, which
    carries that map."""
    ae = match.entities.get(actor) if actor else None
    home = match.map_of(ae) if ae is not None else match.get_map()
    mp = home if map_name is None else match.get_map(map_name)
    if not mp.in_bounds(x, y):
        if mp.in_rect(x, y):
            raise VTTError(f"location ({x},{y}) is a void cell.")
        raise VTTError(f"location ({x},{y}) is off the map "
                       f"({mp.size_text()}).")
    return Coord(x, y, mp.name, named=mp is not home)


class Coord:
    """Tiny `.x` / `.y` value object used for `target` bindings on
    location-typed actions. The formula sandbox rejects subscript
    (`target[0]`) so a tuple wouldn't be usable from the body; an
    object with attributes is the consistent shape with everything
    else the body sees (entity[X].x, source.x, etc.).

    Mutable by intent — assigning to `.x` / `.y` updates the local
    copy but does NOT write through to anything in the match (a
    coordinate is just a value). For *_list targets, the runner
    wraps each tuple individually so a `for loc in target:` loop
    binds `loc` to one Coord per iteration."""

    __slots__ = ("x", "y", "map", "named")

    def __init__(self, x: int, y: int, map: Optional[str] = None,
                 named: bool = False):
        self.x = x
        self.y = y
        # The map the cell is on (`target.map`); `named` when it isn't the
        # acting unit's, so a stored copy says which map.
        self.map = map
        self.named = named

    def __repr__(self) -> str:
        # What a formula's str(target) / fmt() / say() prints, alone or in
        # a list: the cell as replies write one. It was the class's Python
        # form ("failed on Coord(4, 4)").
        return f"({self.x},{self.y})"

    def store_value(self) -> List[Any]:
        """How a var stores it: a coordinate list [x, y], like every other
        stored coordinate (logic._own_value), or [x, y, map] for a cell on
        another map than the acting unit's."""
        if self.named and self.map is not None:
            return [self.x, self.y, self.map]
        return [self.x, self.y]

    # A cell is a coordinate list everywhere else in a formula, so the
    # target compares, counts and is found in a list of cells as one:
    # `target in cells_in_burst(3, 3, 1)` was always false.
    def __eq__(self, other: Any) -> bool:
        if isinstance(other, Coord):
            return (self.x, self.y) == (other.x, other.y) and (
                self.map == other.map or None in (self.map, other.map))
        if isinstance(other, (list, tuple)):
            return list(other) == self.store_value() or (
                self.map is not None
                and list(other) == [self.x, self.y, self.map])
        return NotImplemented

    def __hash__(self) -> int:
        return hash((self.x, self.y))

    def __len__(self) -> int:
        return len(self.store_value())

    def __iter__(self):
        # Allow `for cx, cy in [coord1, coord2]:` style unpacking
        # (the action validator's `for (cx, cy) in ...` form expects
        # 2-tuple-shaped iterables).
        yield self.x
        yield self.y


class ZoneTarget(str):
    """A `zone` / `zone_list` target (#311): the zone's name (so every zone
    function takes it, a var stores it as text and a reply prints it) with
    read-only attributes read live from the match: `.name`, `.cells`
    ([x, y] lists, sorted), `.map`, `.def` (its definition, or None) and
    `.owner` (#358). A zone deleted since reads as no cells."""

    def __new__(cls, name: str, match: Any) -> "ZoneTarget":
        obj = super().__new__(cls, name)
        obj._m = match
        return obj

    def _zone(self) -> Optional[Dict[str, Any]]:
        mp = self._m.zone_map(str(self))
        return None if mp is None else mp.zones.get(str(self))

    @property
    def name(self) -> str:
        return str(self)

    @property
    def cells(self) -> List[List[int]]:
        z = self._zone()
        return [[x, y] for x, y in sorted(z.get("cells") or ())] if z else []

    @property
    def map(self) -> Optional[str]:
        mp = self._m.zone_map(str(self))
        return mp.name if mp is not None else None

    @property
    def owner(self) -> Optional[str]:
        return self._m.zone_owner(str(self))

    def __getattr__(self, attr: str) -> Any:
        # `def` is a Python keyword: `target.def` reads through here.
        if attr == "def":
            z = self._zone()
            d = (z or {}).get("def")
            return d if isinstance(d, str) and d else None
        raise AttributeError(attr)

    def store_value(self) -> str:
        return str(self)

    def __deepcopy__(self, memo: Any) -> "ZoneTarget":
        return ZoneTarget(str(self), self._m)

    def __copy__(self) -> "ZoneTarget":
        return self

    def __reduce__(self) -> Any:
        return (str, (str(self),))


def zone_targets(target_type: str, value: Any, match: Any) -> Any:
    """A zone / zone_list target's names as ZoneTargets bound to `match`
    (the runner binds them); anything else as it is."""
    if target_type == "zone" and isinstance(value, str):
        return ZoneTarget(str(value), match)
    if target_type == "zone_list" and isinstance(value, list):
        return [ZoneTarget(str(v), match) if isinstance(v, str) else v
                for v in value]
    return value


class ArgsProxy(DataProxy):
    """Body-language binding over the GM-supplied args dict. Attribute
    access only — `args.amount` reads, `args.amount = ...` writes
    (writes are local to the proxy; they DON'T persist beyond this
    action call). Missing attributes raise AttributeError (which the
    formula engine surfaces as "Unknown identifier" or similar)."""

    __slots__ = ("_data",)

    def __init__(self, data: Dict[str, Any]):
        object.__setattr__(self, "_data", dict(data))

    def __getattr__(self, attr: str) -> Any:
        if attr.startswith("_"):
            raise AttributeError(attr)
        d = object.__getattribute__(self, "_data")
        if attr not in d:
            raise AttributeError(
                f"action args has no `{attr}` (passed args: "
                f"{sorted(d.keys()) or 'none'})."
            )
        return d[attr]

    def __setattr__(self, attr: str, value: Any) -> None:
        if attr.startswith("_"):
            object.__setattr__(self, attr, value)
            return
        d = object.__getattribute__(self, "_data")
        *way, last = attr.split(".")
        if way:
            # `args.cfg.n = 1`: on a copy, the caller's dict stays.
            d[way[0]] = copy.deepcopy(d.get(way[0], {}))
        for seg in way:
            d = d.setdefault(seg, {})
            if not isinstance(d, dict):
                raise AttributeError(f"`args.{attr}` passes through a value "
                                     f"that isn't a dict.")
        d[last] = value

    def whole(self) -> Dict[str, Any]:
        return copy.deepcopy(object.__getattribute__(self, "_data"))


# ----------------------------------------------------------------------
# Argument coercion (for `key=value` tokens on the command line)
# ----------------------------------------------------------------------

def coerce_args_token(value: str) -> Any:
    """Best-effort scalar coercion of a value typed on the command
    line. Matches the convention used by !find and similar commands:
    `true`/`false` → bool, integer → int, float → float, a whole JSON
    list or object → that data (as every stored value typed on a command
    line, 1638), otherwise raw string. Quotation marks aren't preserved —
    shlex already stripped them at the command-parsing layer."""
    if value.lower() in ("true", "false"):
        return value.lower() == "true"
    try:
        return int(value)
    except ValueError:
        pass
    try:
        num = float(value)
        # "inf", "nan" and "1e999" are words, as a stored value reads them.
        return num if math.isfinite(num) else value
    except ValueError:
        pass
    text = value.strip()
    if text[:1] + text[-1:] in ("{}", "[]"):
        try:
            data = typed_data(text)
        except (ValueError, RecursionError):
            return value
        if isinstance(data, (dict, list)):
            return data
    return value


def parse_args_tokens(tokens: List[str],
                      default_arg: Optional[str] = None) -> Dict[str, Any]:
    """Parse `key=value` tokens into the args dict. Tokens without `=`
    are rejected so a typo doesn't silently become an empty-named
    key, unless the action names a `default_arg`: then they are joined
    with spaces, in order, into that key (one word converted as a
    `key=value` value is, several kept as text). Duplicate keys: last
    write wins (matches shell convention); a default_arg given both ways
    is refused.
    """
    out: Dict[str, Any] = {}
    bare = [t for t in tokens if "=" not in t]
    if bare and default_arg is not None:
        tokens = [t for t in tokens if "=" in t]
        if any(t.partition("=")[0] == default_arg for t in tokens):
            raise VTTError(
                f"`{default_arg}` is given twice: as `{default_arg}=` and "
                f"as the words `{' '.join(bare)}`.")
    for tok in tokens:
        if "=" not in tok:
            raise VTTError(
                f"action arg `{tok}` must be in `key=value` form."
            )
        k, _, v = tok.partition("=")
        if not k:
            raise VTTError(
                f"action arg `{tok}` has an empty key."
            )
        out[k] = coerce_args_token(v)
    if bare and default_arg is not None:
        out[default_arg] = (coerce_args_token(bare[0]) if len(bare) == 1
                            else " ".join(bare))
    return out


# ----------------------------------------------------------------------
# Target parsing (per declared target_type)
# ----------------------------------------------------------------------

def _spread_cells(tokens: List[str], limit: Optional[int]) -> List[str]:
    """The target's words with cells typed as one word (`(3,4)`, `3,4`) as
    their two numbers: the words a location target starts with, at most
    `limit` cells of them."""
    from logic import cell_of_word, join_cell_words
    if not any("," in t for t in tokens[:2 if limit else None]):
        return tokens
    out: List[str] = []
    joined = join_cell_words(tokens)
    for i, t in enumerate(joined):
        cell = cell_of_word(t)
        if cell is not None and (limit is None or i < limit):
            out += cell
        elif cell is None and limit is None and "=" in t:
            return out + joined[i:]
        else:
            out.append(t)
    return out


def parse_target(
    target_type: str, tokens: List[str], match: "Match",
    actor: Optional[str] = None,
    missing: Optional[Any] = None,
    missing_corpse: Optional[Any] = None,
    map_of: Optional[Any] = None,
    directions: bool = False,
    select: Optional[Any] = None,
    missing_zone: Optional[Any] = None,
) -> Tuple[Any, List[str]]:
    """Consume the leading tokens that constitute the target and
    return `(target_value, remaining_tokens)`. The remaining tokens
    are the args portion (key=value). Raises VTTError on shape
    violations.

    target_type semantics:
      none           consumes 0 tokens; target value is None
      entity         consumes 1 token (an entity id, or `self`/`this`/
                     `current`); value is the resolved eid string
      location       consumes 2 tokens (x then y, ints); value is (x,y)
      entity_list    consumes EVERY non-key=value token (entity ids);
                     value is List[str]
      location_list  consumes paired x/y tokens (must be even count);
                     value is List[Tuple[int,int]]

    For the *_list variants the boundary between target tokens and
    args is "first token containing `=`". So `!action self lightning
    3 4 5 6 power=10` parses as target=[(3,4),(5,6)] and args={power:10}.

    A location / location_list target takes `map=<map>` among the tokens
    (anywhere): the map its cells are on (default the actor's), as every
    other command with coordinates names one; `map_of(spec)` turns the word
    into a map name (the caller's view rules), and the key is not an
    action arg for those targets.

    `directions` (the action's `direction_target`, W17): a location target
    also takes a direction word and an optional count (`left`, `right 2`),
    the cell that many steps from the actor's anchor that way; diagonals
    where allow_diagonal_movement is on. A word typed for an action
    without it is refused with the way to opt in.

    `select` (#433): the caller's selector reader. An entity_list or
    corpse_list target then also takes `!find` selector words
    (`group:party`, `near:hero:5`, `find:"team=blue hp<5"`, see
    selector_word), and a location_list target `cells:` words:
    `select(kind, words, typed=, map_name=)` gives the ids ("entity" /
    "corpse") or (map name, cells) ("cells") they match, the typed ids
    first, the matches after them.
    """
    # `missing(eid, token)`: the caller's test for a unit to treat as
    # missing (one the channel's view hides), raising its own refusal.
    def check(eid: str, token: str) -> None:
        if missing is not None:
            missing(eid, token)
        elif eid not in match.entities:
            raise NotFound(f"Entity '{eid}' not found.")

    # `missing_zone(name)`: the same for a zone (#311).
    def check_zone(name: str) -> None:
        if missing_zone is not None:
            missing_zone(name)
        elif match.zone_map(name) is None:
            raise NotFound(f"Zone '{name}' not found.")

    # `missing_corpse(cid)`: the same for a corpse (one the view hides).
    def check_corpse(cid: str) -> None:
        if missing_corpse is not None:
            missing_corpse(cid)
        elif match.find_corpse(cid) is None:
            raise NotFound(f"No corpse with id '{cid}'.")
    map_name: Optional[str] = None
    if target_type in ("location", "location_list"):
        rest: List[str] = []
        for t in tokens:
            if t.startswith("map="):
                if map_name is not None:
                    raise VTTError("map= is given twice.")
                map_name = t[4:]
                if not map_name:
                    raise VTTError("map= needs a map name.")
            else:
                rest.append(t)
        tokens = rest
        if map_name is not None and map_of is not None:
            map_name = map_of(map_name)
        tokens = _spread_cells(tokens, 1 if target_type == "location"
                               else None)
    if target_type == "none":
        return None, list(tokens)
    if target_type == "entity":
        if not tokens:
            raise VTTError("expected an entity id after the action name.")
        eid_token = tokens[0]
        eid = _resolve_eid_for_action(eid_token, match)
        check(eid, eid_token)
        return eid, list(tokens[1:])
    if target_type == "location":
        if tokens and tokens[0].lower() in FACING_VECTORS:
            word = tokens[0].lower()
            if not directions:
                raise VTTError(
                    f"`{tokens[0]}` is a direction; this action takes "
                    f"`<x> <y>` coords. An action takes direction words "
                    f"when it holds `direction_target: true`.")
            return (_direction_cell(match, actor, word, tokens, map_name),
                    list(tokens[2:] if len(tokens) > 1
                         and _count_word(tokens[1]) else tokens[1:]))
        if len(tokens) < 2:
            raise VTTError(
                "expected `<x> <y>` coords after the action name"
                + (" (or a direction: `left`, `right 2`)."
                   if directions else ".")
            )
        try:
            x = int(tokens[0]); y = int(tokens[1])
        except ValueError:
            raise VTTError(
                f"location target needs integer coords; got "
                f"`{tokens[0]} {tokens[1]}`."
            )
        return (_check_on_map(match, x, y, actor, map_name),
                list(tokens[2:]))
    if target_type in ("entity_list", "corpse_list"):
        ids: List[str] = []
        words: List[str] = []
        i = 0
        while i < len(tokens):
            t = tokens[i]
            if select is not None and selector_word(t):
                words.append(t)
            elif "=" in t:
                break
            elif select is not None and re.fullmatch(r"!?\w+:.+", t):
                # No id holds a `:`; `team:mob` meant a selector.
                kind, _, val = t.partition(":")
                raise VTTError(
                    f"`{t}` is neither a unit nor a selector (`!help find` "
                    f"lists the kinds). A var is matched as "
                    f"`find:\"{kind}={val}\"`.")
            elif target_type == "entity_list":
                eid = _resolve_eid_for_action(t, match)
                check(eid, t)
                ids.append(eid)
            else:
                check_corpse(t)
                ids.append(t)
            i += 1
        if words:
            got = select("entity" if target_type == "entity_list"
                         else "corpse", words, typed=bool(ids))
            ids += [x for x in got if x not in ids]
        if not ids:
            hint = ""
            if select is not None and i < len(tokens):
                # A comparison is an action arg here (#433).
                hint = (f" `{tokens[i]}` is an action arg here: a "
                        f"comparison selects in `find:\"{tokens[i]}\"`.")
            raise VTTError(("entity_list target needs at least one entity."
                            if target_type == "entity_list" else
                            "corpse_list target needs at least one corpse "
                            "id.") + hint)
        return ids, list(tokens[i:])
    if target_type == "location_list":
        coords: List[Coord] = []
        cwords = ([t for t in tokens if _is_cells_token(t)]
                  if select is not None else [])
        tokens = [t for t in tokens if t not in cwords]
        i = 0
        while i + 1 < len(tokens) and "=" not in tokens[i] and "=" not in tokens[i + 1]:
            try:
                x = int(tokens[i]); y = int(tokens[i + 1])
            except ValueError:
                break
            coords.append(_check_on_map(match, x, y, actor, map_name))
            i += 2
        if cwords:
            # The `cells:` words' cells after the typed ones (#433, #455),
            # on the typed cells' map when there are any.
            cmap, cells = select("cells", cwords, typed=bool(coords),
                                 map_name=(coords[0].map if coords
                                           else map_name))
            have = {(c.x, c.y) for c in coords}
            coords += [_check_on_map(match, x, y, actor, cmap)
                       for x, y in cells if (x, y) not in have]
        if not coords:
            raise VTTError(
                "location_list target needs at least one paired `<x> <y>`."
            )
        return coords, list(tokens[i:])
    if target_type == "corpse":
        if not tokens:
            raise VTTError("expected a corpse id after the action name.")
        cid = tokens[0]
        check_corpse(cid)
        return cid, list(tokens[1:])
    if target_type == "zone":
        if not tokens or "=" in tokens[0]:
            raise VTTError("expected a zone name after the action name.")
        check_zone(tokens[0])
        return tokens[0], list(tokens[1:])
    if target_type == "zone_list":
        names: List[str] = []
        i = 0
        while i < len(tokens) and "=" not in tokens[i]:
            check_zone(tokens[i])
            names.append(tokens[i])
            i += 1
        if not names:
            raise VTTError("zone_list target needs at least one zone name.")
        return names, list(tokens[i:])
    # Should be unreachable given ALLOWED_TARGET_TYPES.
    raise VTTError(f"unknown target type `{target_type}`.")


# The `!find` selector kinds a list target takes as words (#433), plus
# `find:"<selector words>"` for anything, comparisons included (a bare
# `team=blue` is an action arg).
SELECTOR_KINDS = frozenset({
    "status", "group", "action", "tag", "map", "size", "near", "chain",
    "within", "zone", "part_of", "riding", "sees", "where", "find", "var"})


def selector_word(token: str) -> bool:
    """Whether `token` is a selector word of a list target: a `!find` kind
    word (`group:party`, `!status:stunned`), never a unit id (ids hold no
    `:`)."""
    body = token[1:] if token.startswith("!") else token
    if body.startswith("@") and len(body) > 1:
        return True             # a named selector (#151)
    kind, sep, _rest = body.partition(":")
    return bool(sep) and kind in SELECTOR_KINDS


def _is_cells_token(token: str) -> bool:
    return token.startswith("cells:") or token.startswith("!cells:")


def _resolve_eid_for_action(token: str, match: "Match") -> str:
    """Tiny shim that resolves `self`/`this`/`current` to the current
    entity id, leaving other tokens unchanged. Mirrors the convention
    used by other commands that accept those shortcuts. Defined here
    (rather than importing from vtt_commands) to keep the action
    module loadable without the command layer."""
    t = token.strip().lower()
    if t in {"self", "this", "current"}:
        eid = match.current_entity_id()
        if not eid:
            raise NotFound("No current entity (turn order is empty).")
        return eid
    if t == "me":
        from logic import resolve_me
        return resolve_me(match, token)
    return token


def dedupe_targets(target_type: str, value: Any,
                   name: str) -> Tuple[Any, Optional[str]]:
    """A list target with each unit / cell / corpse once (first-seen
    order), and a warning naming the repeats, or None. Listing one twice
    used to run the body on it twice (user call: merge and say so; to act
    on something twice, run the action twice)."""
    if not target_type.endswith("_list") or not isinstance(value, list):
        return value, None
    seen: Set[Any] = set()
    out: List[Any] = []
    dups: List[str] = []
    for v in value:
        k = (v.x, v.y) if isinstance(v, Coord) else v
        if k in seen:
            label = f"({k[0]},{k[1]})" if isinstance(k, tuple) else f"`{k}`"
            if label not in dups:
                dups.append(label)
            continue
        seen.add(k)
        out.append(v)
    if not dups:
        return value, None
    return out, (f"⚠️ {', '.join(dups)} listed more than once in `{name}`'s "
                 f"targets: the action runs on each once. To act on one "
                 f"twice, run the action twice.")


def coerce_target(target_type: str, value: Any, match: "Match",
                  name: str, actor: Optional[str] = None,
                  directions: bool = False) -> Any:
    """use_action()'s target turned into what the action's body gets from
    `!action` (parse_target): an entity id, a Coord (from [x, y] or a
    Coord), a list of either, a corpse id or None, checked the same way.
    A coordinate list used to reach the body as a list, so `target.x`
    failed with a Python error."""
    def _coord(v: Any) -> "Coord":
        mname = None
        if directions and isinstance(v, str):
            # W17: 'left' or 'right 2', as typed after the action name.
            words = v.split()
            if (words and words[0].lower() in FACING_VECTORS
                    and (len(words) == 1 or (len(words) == 2
                                             and _count_word(words[1])))):
                return _direction_cell(match, actor, words[0].lower(),
                                       words, None)
        if isinstance(v, Coord):
            x, y, mname = v.x, v.y, v.map
        elif (isinstance(v, (list, tuple)) and len(v) in (2, 3)
              and all(isinstance(c, int) and not isinstance(c, bool)
                      for c in v[:2])
              and (len(v) == 2 or isinstance(v[2], str))):
            x, y = v[0], v[1]
            mname = v[2] if len(v) == 3 else None
        else:
            raise VTTError(f"action `{name}` takes a location target: "
                           f"[x, y] or [x, y, map]"
                           + (", or a direction ('left', 'right 2')"
                              if directions else "")
                           + f", got {v!r}.")
        return _check_on_map(match, x, y, actor, mname)

    def _eid(v: Any) -> str:
        if not isinstance(v, str) or not v:
            raise VTTError(f"action `{name}` takes an entity target: an id, "
                           f"got {v!r}.")
        eid = _resolve_eid_for_action(v, match)
        if eid not in match.entities:
            raise NotFound(f"Entity '{eid}' not found.")
        return eid

    def _cid(v: Any) -> str:
        if not isinstance(v, str) or match.find_corpse(v) is None:
            raise NotFound(f"No corpse with id {v!r}.")
        return v

    def _zid(v: Any) -> str:
        if not isinstance(v, str) or match.zone_map(v) is None:
            raise NotFound(f"No zone {v!r}.")
        return str(v)

    def _many(each: Any, what: str) -> List[Any]:
        if not isinstance(value, (list, tuple)) or not value:
            raise VTTError(f"action `{name}` takes a non-empty list of "
                           f"{what}, got {value!r}.")
        return [each(v) for v in value]

    if target_type == "none":
        if value is not None:
            raise VTTError(f"action `{name}` takes no target, got {value!r}.")
        return None
    if target_type == "entity":
        return _eid(value)
    if target_type == "location":
        return _coord(value)
    if target_type == "entity_list":
        return _many(_eid, "entity ids")
    if target_type == "location_list":
        return _many(_coord, "[x, y] locations")
    if target_type == "corpse":
        return _cid(value)
    if target_type == "corpse_list":
        return _many(_cid, "corpse ids")
    if target_type == "zone":
        return _zid(value)
    if target_type == "zone_list":
        return _many(_zid, "zone names")
    return value


# ----------------------------------------------------------------------
# Allowlist parsing (used by the cmd() builtin)
# ----------------------------------------------------------------------

def parse_cmd_allowlist(rules: Dict[str, Any]) -> "frozenset[str]":
    """Return the set of command names an action body's cmd() can
    dispatch. Pulled from the action_cmd_allowlist rule. Empty when
    the rule is empty (cmd() then refuses every dispatch)."""
    return frozenset(_split_csv(rules.get("action_cmd_allowlist", "")))


# ----------------------------------------------------------------------
# Runner
# ----------------------------------------------------------------------

async def run_action(action: "Action", **kw: Any) -> Tuple[bool, Optional[str]]:
    """_run_action_impl, with a reaction's half and what it starts outside
    actions_need_own_turn (#308: reactions happen off-turn by design)."""
    if kw.get("reaction_half"):
        token = TYPED_ACTION.set(False)
        try:
            return await _run_action_impl(action, **kw)
        finally:
            TYPED_ACTION.reset(token)
    return await _run_action_impl(action, **kw)


async def _run_action_impl(
    action: Action, *,
    actor_id: str,
    target: Any,
    args: Dict[str, Any],
    match: "Match",
    mgr: Any,           # MatchManager (kept loose to avoid import cycle)
    ctx: Any,           # ReplyContext for cmd()'s dispatch output
    answers: Optional[List[Any]] = None,  # pre-supplied choose() answers
    extra_ctx: Optional[Dict[str, Any]] = None,  # extra hook-ctx bindings
    # Reactions (#36). `steps`: the programs to run, in order, as one
    # transaction (default prepare, cost, body: those the action has).
    # `preset_locals`: locals the first step starts with (a resolving
    # body gets its prepare's). `prepare_out` / `body_out`: filled with
    # those steps' locals. `finish`: run the success tail (say_format,
    # hooks, the log); a prepare-only run doesn't. `skip_checks`: the
    # restrictions and target_condition were judged already (a
    # resolution re-checks them itself). `extra_bindings`: merged into the
    # body's bindings last. `fail_out`: gets "refund" when fail(refund).
    # `target_out`: gets the target as the checks left it ("target") and
    # how many choice answers the run used ("answers_used").
    steps: Optional[Tuple[str, ...]] = None,
    preset_locals: Optional[Dict[str, Any]] = None,
    prepare_out: Optional[Dict[str, Any]] = None,
    body_out: Optional[Dict[str, Any]] = None,
    finish: bool = True,
    skip_checks: bool = False,
    extra_bindings: Optional[Dict[str, Any]] = None,
    fail_out: Optional[Dict[str, Any]] = None,
    target_out: Optional[Dict[str, Any]] = None,
    quiet_fail: bool = False,
    # #307: `use_state` {"count": None | bool}, what count_use() set (an
    # exchange carries it from the prepare's run to the body's);
    # `reaction_half`: a reaction's half, which the action log doesn't
    # record (reactions_used does) but whose first half starts the
    # reaction's cooldown.
    use_state: Optional[Dict[str, Any]] = None,
    reaction_half: bool = False,
    # Called as the programs end, inside the run, with their locals and the
    # target the checks kept; an ActionFail from it fails the run.
    prepared: Optional[Callable[[Dict[str, Any], Any], None]] = None,
) -> Tuple[bool, Optional[str]]:
    """Execute an action body transactionally.

    Returns (success, fail_message). On success, fail_message is None.
    On a clean fail(...) abort, success is False and fail_message is
    the GM-supplied reason (the runner has already rolled back the
    pre-state and the !action handler should surface
    `❌ <action_name>: <message>`).

    On an unexpected runtime error (FormulaError or other Exception),
    the runner ALSO rolls back, but re-raises so the dispatcher's
    standard `💥 Unexpected error: ...` path catches it.

    Recursion: an action body's `cmd()` or `use_action()` calls
    increment match._action_depth; the runner enforces
    action_recursion_limit at the top of every nested call.
    """
    from logic import Match  # for type hint, no runtime impact
    from formula import FormulaEngine, EvalCtx, DICE_LOG

    # Enforce recursion limit BEFORE allocating any state for this
    # call. The check uses the CURRENT depth — _action_depth gets
    # bumped just below, so the limit value is "max nested actions
    # including this one". This is an ENGINE FAULT (raised) rather
    # than a clean fail (returned), so use_action() can't accidentally
    # swallow it by ignoring the False return — the exception
    # propagates up the whole chain so EVERY level rolls back.
    limit = int(match.rules.get("action_recursion_limit", 8))
    depth_now = match._action_depth + ACTION_HOOK_DEPTH.get()
    if depth_now >= limit:
        raise ActionEngineFault(
            f"action recursion limit reached ({limit}). The action "
            f"`{action.name}` would be call #{depth_now + 1} "
            f"in a chain — break the cycle or raise "
            f"`action_recursion_limit`."
        )
    runs = ACTION_RUNS.get()
    if depth_now == 0 or runs is None:
        ACTION_RUNS.set([0])
    else:
        runs[0] += 1
        most = int(match.rules.get("action_chain_limit", 500))
        if runs[0] > most:
            raise ActionEngineFault(
                f"one action started more than {most} others "
                f"(action_chain_limit): an action that starts itself more "
                f"than once multiplies at every level.")

    actor = match.entities.get(actor_id)
    if actor is None:
        raise NotFound(f"Action actor '{actor_id}' not found.")
    # A zone target binds as a ZoneTarget (#311): the name, with `.cells`.
    target = zone_targets(action.target_type, target, match)

    # Snapshot pre-state for transactional rollback on failure. The
    # match-history layer handles serialization; we just stash the
    # pre-state dict (no history-snapshot append yet — that happens
    # in the dispatcher AFTER the action completes).
    pre_state = match.to_dict(include_history=False)
    # The death holds (#649) rewind with the state (L138).
    holds_mark = match.hold_mark()
    hist_mark = match.history.mark()
    pre_action_depth = match._action_depth
    is_top_level = (pre_action_depth == 0)

    # Buffer for command output produced by cmd() inside the body.
    # cmd() can't dispatch into the real (awaitable) ctx because the
    # formula engine is synchronous — so it dispatches into a
    # _BufferCtx whose send() never truly suspends, and we flush the
    # buffer through the real ctx after a SUCCESSFUL top-level action.
    # Nested sub-actions reuse the top-level buffer (stored on the
    # match) so all command echoes flush together, once, at the top.
    if is_top_level:
        buffer_ctx = _BufferCtx.for_ctx(ctx)
        match._runtime_buffer = buffer_ctx
    else:
        buffer_ctx = getattr(match, "_runtime_buffer", None)
        if buffer_ctx is None:
            buffer_ctx = _BufferCtx.for_ctx(ctx)
            match._runtime_buffer = buffer_ctx

    # Build the action's eval bindings. SourceProxy/ArgsProxy
    # implement the body-side magic; cmd/fail are closure-built so
    # they can see this runner's match + buffer + allowlist.
    source = make_source(actor, action)
    source_before = source_fields(match, action, actor_id, action.say_format)
    args_proxy = ArgsProxy(args)
    cmd_allowlist = parse_cmd_allowlist(match.rules)
    # The other matches as they were before this level's first cmd() line
    # that can change them (see _cmd); None until one runs.
    cross: Dict[str, Any] = {"snap": None}

    def _rollback_all() -> None:
        _rollback_match(match, mgr, pre_state)
        match.hold_rewind(holds_mark)
        # Autosaves the rolled-back body recorded (a turn advanced by a
        # cmd() line) go too, and the ones pruned meanwhile return.
        match.history.rewind(hist_mark)
        if cross["snap"] is not None:
            _restore_other_matches(mgr, match, cross["snap"])
            cross["snap"] = None

    def _guard_cross() -> None:
        """Save the other matches before this level's first change to one
        of them (a transfer_entity in the body), so _rollback_all puts
        them back too. Every enclosing action level that has no copy yet
        takes the same one: a nested action that moved a unit and
        succeeded used to leave it in both matches when its caller then
        failed."""
        levels = [lvl for lvl in _CROSS_LEVELS.get() + (cross,)
                  if lvl["snap"] is None]
        if levels:
            snap = _snapshot_other_matches(mgr, match)
            for lvl in levels:
                lvl["snap"] = snap

    def _cmd(line: Any) -> None:
        """cmd('<command line>'): dispatch the line as if the GM
        typed it. shlex-tokenized; first token must be an
        action_cmd_allowlist member. Raises ActionFail on a
        disallowed or malformed line — the body can preempt-check
        instead by reading from vars / using has_action / etc."""
        if not isinstance(line, str) or not line.strip():
            raise ActionFail(
                "cmd(...) needs a non-empty string command line."
            )
        # Lazy import: action.py is loaded by vtt_commands at module
        # init, so importing the registry at module scope would
        # cycle. Inside this closure we're past both modules' loads.
        from vtt_commands import (registry, ASSERT_STOP,  # noqa: PLC0415
                                  split_command_line)
        try:
            tokens = split_command_line(line)
        except ValueError as ex:
            raise ActionFail(f"cmd(): cannot parse `{line}`: {ex}")
        if not tokens:
            raise ActionFail("cmd(): line is empty after parsing.")
        # `!ent hp ...`, as typed in chat, is the same line.
        if tokens[0][:1] == "!" and len(tokens[0]) > 1:
            tokens[0] = tokens[0][1:]
        name = tokens[0]
        if name not in cmd_allowlist:
            allowed = ", ".join(sorted(cmd_allowlist)) or "(none)"
            raise ActionFail(
                f"cmd(): command `{name}` is not on this system's "
                f"action_cmd_allowlist. Allowed: {allowed}."
            )
        # A line that can change ANOTHER match (`ent transfer` / `ent copy`
        # into it, `match ...`): the other matches are saved before the
        # first such line of this action level, so a rollback puts them
        # back with this match (a failed send-to-another-battlefield action
        # left the unit in both matches).
        sub = tokens[1].lower() if len(tokens) > 1 else ""
        if name == "match" or (name == "ent" and sub in ("transfer", "copy")):
            _guard_cross()
        # Dispatch into the synchronous buffer context. Because
        # _BufferCtx.send never suspends on a real future, the
        # dispatched (async) command coroutine runs to completion
        # under a single _sync_dispatch pump — no event loop needed,
        # so this works identically whether we're under the CLI's
        # asyncio.run, the scenario harness, or the live Discord
        # bot's running loop. The dispatcher's per-command snapshot is
        # suppressed because match._action_depth > 0 (set below).
        # Use the CURRENT buffer (the replay loop swaps in a fresh one
        # per attempt, so reference it dynamically rather than capturing).
        from vtt_commands import _GATE_LINES, _IN_SCRIPT  # noqa: PLC0415
        coro = registry.dispatch_no_snapshot(
            tokens[0], tokens[1:], match._runtime_buffer or buffer_ctx, mgr,
        )
        # The body is GM-written: its lines aren't a caller's typed lines,
        # even when the action ran from a batch (_GATE_LINES).
        # A macro the body runs reports its own error there, also when a
        # macro's line used the action (_IN_SCRIPT).
        gate_token = _GATE_LINES.set(False)
        script_token = _IN_SCRIPT.set(False)
        try:
            result = _sync_dispatch_returning(coro)
        finally:
            _IN_SCRIPT.reset(script_token)
            _GATE_LINES.reset(gate_token)
        # A failed `!assert` line stops the body like fail() does (rolled
        # back); the ❌ Assertion failed line is already in the buffer.
        if result == ASSERT_STOP:
            raise ActionFail(f"cmd(): `{line}` failed its assertion.",
                             reason="assert")

    def _fail(*fail_args: Any, refund: Any = False, reason: Any = None,
              message: Any = None) -> None:
        """fail(message) | fail(reason, message): abort the action
        body cleanly. The runner catches ActionFail, rolls back to
        pre-state, fires on_action_failed (when reachable), and
        surfaces `❌ <action>: [<reason>] <message>` (the [reason]
        prefix is dropped when reason is empty). Always raises —
        control does NOT return to the body.

        Reason is a GM-chosen tag like "cost", "out_of_range",
        "invalid_target". It's surfaced to on_action_failed passives
        via the `fail_reason` binding so reactive logic can
        discriminate between failure modes. The word `refund` among the
        arguments (or refund=True) makes a body failing after reactions
        ran roll the whole exchange back, the reactions too (#36)."""
        refund_flag = bool(refund) or any(type(a) is _RefundWord
                                          for a in fail_args)
        fail_args = tuple(a for a in fail_args if type(a) is not _RefundWord)
        if reason is not None:
            fail_args = (reason, message if message is not None
                         else fail_args[0] if fail_args
                         else "the action failed.")
        elif message is not None:
            fail_args += (message,)
        if not fail_args:
            raise ActionFail("the action failed.", reason="",
                             refund=refund_flag)
        if len(fail_args) == 1:
            reason = ""
            message = str(fail_args[0])
        elif len(fail_args) == 2:
            reason = str(fail_args[0])
            message = str(fail_args[1])
        else:
            raise ActionFail(
                "fail() takes 1 or 2 arguments: fail(message) or "
                "fail(reason, message), plus the word refund.",
                reason="usage",
            )
        raise ActionFail(message, reason=reason, refund=refund_flag)

    def _private_choices() -> bool:
        """Whether this run's choices are private (`private_choice`), its
        own or those of the typed action that started it."""
        return bool(action.private_choice
                    or getattr(match, "_choice_private", False))

    def _next_choice() -> Tuple[int, List[Any]]:
        """This prompt's number and the answers given so far, answers typed
        up front (`answer=`, a menu's pick) held to action_choice_limit as
        those asked for are."""
        cur = match._choice_cursor
        limit = int(match.rules.get("action_choice_limit", 20))
        if cur >= limit:
            raise ActionEngineFault(
                f"action_choice_limit reached ({limit}): the body asked for "
                f"more choices than the limit (likely an unbounded choose "
                f"loop).")
        return cur, match._choice_answers

    def _answered(nc: "ChoiceNeeded", default: Any) -> Any:
        """The value of choice `nc`: the next answer given so far, read
        against it; with none left, `default` where nobody can be asked
        (the action started from a hook, a schedule, a watcher or a typed
        formula), else ChoiceNeeded, so the top-level runner prompts and
        replays. An answer that doesn't do (or the reserved 'cancel'
        token) aborts the action."""
        cur, ans = _next_choice()
        if cur >= len(ans):
            if default is _NO_DEFAULT or not match._choice_unasked:
                raise nc
            from logic import _own_value
            ans.append(default)
            match._choice_cursor = cur + 1
            return _own_value(default)
        raw = ans[cur]
        match._choice_cursor = cur + 1
        if _cancels(raw, nc.options):
            raise ActionFail("choice cancelled.", reason="cancelled")
        try:
            return nc.read(raw)
        except ValueError as ex:
            # A private choice's options stay out of the refusal, the
            # failure hook and the log, which others read.
            if nc.kind == "number":
                msg = (f"the number for '{nc.prompt}' is out of range or no "
                       f"number (this action's choices are private)."
                       if _private_choices() else
                       f"{ex} for '{nc.prompt}'.")
            elif _private_choices():
                msg = (f"invalid choice for '{nc.prompt}' (this action's "
                       f"options are private).")
            elif nc.kind == "one":
                msg = (f"invalid choice {raw!r} for '{nc.prompt}' (options: "
                       + ", ".join(f"`{o}`" for o in nc.options) + ").")
            else:
                msg = (f"invalid choice {raw!r} for '{nc.prompt}': {ex} "
                       f"(options: {', '.join(nc._names('`'))}; "
                       f"`{nc.example()}`).")
            raise ActionFail(msg, reason="invalid_choice")

    def _option_list(fn: str, prompt: Any, options: Any,
                     may_be_empty: bool = False) -> List[Any]:
        if not isinstance(options, (list, tuple)):
            raise ActionFail(f"{fn}: options must be a list.",
                             reason="usage")
        opts = list(options)
        if not opts and not may_be_empty:
            raise ActionFail(f"{fn.split('(')[0]}('{prompt}', ...): the "
                             f"options list is empty.", reason="usage")
        return opts

    def _whole(fn: str, what: str, v: Any) -> int:
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        if not isinstance(v, int) or isinstance(v, bool) or v < 0:
            raise ActionFail(f"{fn}: {what} must be a whole number, 0 or "
                             f"more.", reason="usage")
        return v

    def _choose(prompt: Any, options: Any, default: Any = _NO_DEFAULT) -> Any:
        """choose(prompt, options, default=...): present `options` (a list)
        and return the chosen element."""
        opts = _option_list("choose(prompt, options)", prompt, options)
        return _answered(ChoiceNeeded(str(prompt), options=opts), default)

    def _choose_number(prompt: Any, lo: Any, hi: Any,
                       default: Any = _NO_DEFAULT) -> int:
        """choose_number(prompt, lo, hi, default=...): return a chosen
        integer in [lo, hi]. Same answer/replay model as choose()."""
        try:
            lo_i = int(lo); hi_i = int(hi)
        except (TypeError, ValueError):
            raise ActionFail(
                "choose_number(prompt, lo, hi): lo and hi must be integers.",
                reason="usage")
        if lo_i > hi_i:
            raise ActionFail(
                f"choose_number('{prompt}', {lo_i}, {hi_i}): lo > hi.",
                reason="usage")
        return _answered(ChoiceNeeded(str(prompt), options=None, lo=lo_i,
                                      hi=hi_i), default)

    def _choose_many(prompt: Any, options: Any, n: Any, up_to: Any = False,
                     repeat: Any = False,
                     default: Any = _NO_DEFAULT) -> List[Any]:
        """choose_many(prompt, options, n, up_to=False, repeat=False,
        default=...): return a list of `n` chosen options (#692)."""
        fn = "choose_many(prompt, options, n)"
        opts = _option_list(fn, prompt, options, may_be_empty=True)
        n = _whole(fn, "n", n)
        if n == 0 or (not opts and up_to):
            return []
        if not opts:
            raise ActionFail(f"choose_many('{prompt}', ...): the options "
                             f"list is empty.", reason="usage")
        if n > len(opts) and not repeat:
            if not up_to:
                raise ActionFail(
                    f"choose_many('{prompt}', ...): {n} picks out of "
                    f"{len(opts)} option(s); ask for min(n, length(options))"
                    f", or pass up_to=True or repeat=True.", reason="usage")
            n = len(opts)
        return _answered(ChoiceNeeded(
            str(prompt), options=opts, kind="many", count=n,
            up_to=bool(up_to), repeat=bool(repeat)), default)

    def _choose_split(prompt: Any, options: Any, total: Any,
                      each_max: Any = None, exact: Any = True,
                      default: Any = _NO_DEFAULT) -> Dict[str, int]:
        """choose_split(prompt, options, total, each_max=None, exact=True,
        default=...): return {option: amount} sharing `total` out over the
        options (#719)."""
        fn = "choose_split(prompt, options, total)"
        opts = _option_list(fn, prompt, options, may_be_empty=True)
        total = _whole(fn, "total", total)
        if total == 0 or (not opts and not exact):
            return {}
        if not opts:
            raise ActionFail(f"choose_split('{prompt}', ...): the options "
                             f"list is empty.", reason="usage")
        names = [str(o) for o in opts]
        twice = next((o for i, o in enumerate(names) if o in names[:i]),
                     None)
        if twice is not None:
            raise ActionFail(f"choose_split('{prompt}', ...): the option "
                             f"`{twice}` is listed twice.", reason="usage")
        tops: Optional[List[Optional[int]]] = None
        if isinstance(each_max, dict):
            strange = [str(k) for k in each_max if str(k) not in names]
            if strange:
                raise ActionFail(f"choose_split('{prompt}', ...): each_max "
                                 f"names `{strange[0]}`, which is no "
                                 f"option.", reason="usage")
            by = {str(k): _whole(fn, "each_max", v)
                  for k, v in each_max.items()}
            tops = [by.get(o) for o in names]
        elif each_max is not None:
            tops = [_whole(fn, "each_max", each_max)] * len(names)
        if exact and tops is not None and None not in tops \
                and sum(tops) < total:
            raise ActionFail(
                f"choose_split('{prompt}', ...): {total} can't be shared out "
                f"over options that take {sum(tops)} together; pass a "
                f"smaller total or exact=False.", reason="usage")
        return _answered(ChoiceNeeded(
            str(prompt), options=opts, kind="split", count=total,
            up_to=not exact, each_max=tops), default)

    def _no_window(*_a: Any, **_k: Any) -> Any:
        raise ActionFail("incoming_of() / redirect() work only while an "
                         "action resolves its reactions.", reason="usage")

    bindings = {
        "source": source,
        "args": args_proxy,
        "target": target,
        "cmd": _cmd,
        "fail": _fail,
        "choose": _choose,
        "choose_number": _choose_number,
        "choose_many": _choose_many,
        "choose_split": _choose_split,
        "refund": REFUND,
        "reaction_target": None,
        "reaction_args": ArgsProxy({}),
        "incoming_of": _no_window,
        "redirect": _no_window,
        "this_action": ActionDataProxy(match, action),
        # The zone granting the action (#338), else None.
        "source_zone": zone_of_action(action),
    }
    if extra_bindings:
        bindings.update(extra_bindings)
    if steps is None:
        steps = ("prepare", "cost", "body")
    programs = [(k, getattr(action, k)) for k in steps
                if isinstance(getattr(action, k, ""), str)
                and getattr(action, k, "").strip()]
    if not programs and "body" in steps:
        # A reaction without a body of its own runs only through !react.
        return _finish_body_less(action, match, pre_action_depth,
                                 is_top_level)

    def _finish_action_fail(af: "ActionFail") -> Tuple[bool, Optional[str]]:
        """Shared tail for a clean abort (body fail() OR a cancelled /
        unanswerable choice). The caller has ALREADY rolled back to
        pre-state; this resets depth, drops the buffer, fires
        on_action_failed (passives see pre-action state), logs, and
        returns the (False, (reason, message)) tuple."""
        match._action_depth = pre_action_depth
        if is_top_level:
            match._runtime_buffer = None
        if quiet_fail or af.reason in ("needs_choice", "cancelled"):
            # A program that isn't an action (a template's on_give): its
            # fail() refuses with no on_action_failed and no log entry.
            # A choice left unanswered is a question, no failure (L146:
            # each menu step fired on_action_failed, a fizzle cost charged
            # once per menu, and left a log line and an undo step); a
            # choice cancelled (`answer=cancel`, a prompt's cancel) ends
            # the same way (user call).
            return False, (af.reason, af.message)
        match.surface_log(fire_action_hook(
            match.fire_action_failed,
            action_tags=action.tags,
            actor_id=actor_id,
            action_name=action.name,
            action_path=action.full_path,
            target=target,
            args=dict(args),
            fail_reason=af.reason,
            fail_message=say_plain_text(af.message)))
        match.log_event(
            "action_failed", actor=actor_id,
            actor_name=match._entity_name(actor_id),
            action=action.name, action_path=action.full_path,
            target=_log_target_str(target),
            reason=af.reason, message=say_plain_text(af.message),
        )
        return False, (af.reason, af.message)

    # A destroyed body part doesn't act (destroyed_parts_act); a reaction
    # needs a living unit already (reactions.available, _half).
    if not skip_checks and not reaction_half:
        dp_msg = destroyed_refusal(match, action, actor_id)
        if dp_msg is not None:
            return _finish_action_fail(ActionFail(dp_msg,
                                                  reason="destroyed"))

    # The action's precondition (Y4), before its prepare and the status
    # checks.
    if not skip_checks and action.condition:
        ok_c, err_c = action_condition_ok(action, actor_id, match,
                                          target=target, args=args,
                                          extra=extra_ctx)
        if not ok_c:
            return _finish_action_fail(ActionFail(
                action_condition_text(action, actor_id, match, target,
                                      err_c), reason="condition"))

    # An action on cooldown (#22) is refused before anything runs. A
    # reaction's halves are judged when it is offered and picked.
    if not skip_checks and not reaction_half:
        cd_msg = cooldown_refusal(match, action, actor_id)
        if cd_msg is not None:
            return _finish_action_fail(ActionFail(cd_msg, reason="cooldown"))
        # Own-turn actions (#308): a typed action, or one its programs
        # start (a passive or hook it sets off starts its own freely).
        from formula import ACTION_PROGRAM
        if TYPED_ACTION.get() and (match._action_depth == 0
                                   or ACTION_PROGRAM.get()):
            ot_msg = own_turn_refusal(match, action, actor_id)
            if ot_msg is not None:
                return _finish_action_fail(ActionFail(ot_msg,
                                                      reason="own_turn"))
            # Team turns: a unit marked done for the side's turn.
            dn_msg = done_refusal(match, action, actor_id)
            if dn_msg is not None:
                return _finish_action_fail(ActionFail(dn_msg, reason="done"))

    # Statuses that forbid the action, or make its targets immune (#234),
    # before the body runs; an immune unit in a list target is dropped.
    # The target_condition is read on the targets those checks kept (a
    # list that dropped an immune unit was not judged at all before), and
    # taunt and fear (#497) on what is left after it.
    for check in (() if skip_checks else ("status", "condition",
                                          "source")):
        if check == "status":
            refusal = _restriction_refusal(action, actor_id, target, match,
                                           extra_ctx)
        elif check == "source":
            refusal = _target_source_refusal(action, actor_id, target, match,
                                             extra_ctx)
        elif action.target_condition:
            refusal = _target_condition_refusal(action, actor_id, target,
                                                match, args, extra_ctx)
        else:
            refusal = None
        if refusal is None:
            continue
        reason, message, kept, notes = refusal
        if reason:
            return _finish_action_fail(ActionFail(message, reason=reason))
        if notes:
            if is_top_level:
                for note in notes:
                    await ctx.send(note)
            else:
                match.surface_log(notes)
        target = kept
        if not (extra_bindings and "target" in extra_bindings):
            bindings["target"] = target

    # The teams that see the actor as it begins: they see the action used
    # (recorded on success, below).
    seers = match.teams_seeing(actor_id)
    # #516: the actor turns toward its target as the action is used (each
    # attempt, so a choice replay turns it again; a failure rolls it back).
    # A resolving body (skip_checks) and a reaction's halves don't.
    faces = not skip_checks and not reaction_half \
        and action.target_type != "none" and action_faces(match, action)
    body_locals: Dict[str, Any] = {}
    match._action_depth += 1
    try:
        engine = FormulaEngine(match)
        extras = dict(extra_ctx) if extra_ctx else {}
        extras.setdefault("action_name", action.name)
        extras.setdefault("action_tags", list(action.tags))
        # As its conditions and list note bind them (`actor` read None in
        # the body alone; a reaction's halves keep the incoming actor).
        extras.setdefault("action_path", action.full_path)
        extras.setdefault("actor", actor_id)
        # `affected` outside the reaction exchange (R4): the units its
        # `affects` gives, else its unit targets, as the exchange binds it;
        # it was None unless some unit on the match held a reaction. Read
        # only when a program names it (an `affects` formula costs a
        # namespace).
        if "affected" not in extras and any(
                "affected" in src for _k, src in programs):
            from reactions import _affects
            try:
                extras["affected"] = _affects(match, action, actor_id,
                                              target, dict(args), extra_ctx)
            except VTTError as err:
                return _finish_action_fail(ActionFail(str(err),
                                                      reason="affects"))
        eval_ctx = EvalCtx(
            this=match.current_entity_id(),
            target=actor_id,
            extras=extras,
        )
        # Mid-body choices use a REPLAY model: only the top-level
        # invocation owns the loop + answer queue. It seeds the queue
        # from pre-supplied `answer=` tokens, then re-runs the body once
        # per interactive prompt (rolling back each attempt, replaying
        # the same RNG draws) until the body completes without needing a
        # new choice. A nested action just lets ChoiceNeeded propagate up
        # to this loop.
        if is_top_level:
            match._choice_answers = list(answers or [])
            match._choice_private = bool(action.private_choice)
            # Nobody typed what started this run (a hook, a schedule, a
            # formula at the console): its choices take their `default=`.
            match._choice_unasked = isinstance(ctx, _BufferCtx)
            rng_state = _snapshot_rng(match)
            # The run a resolving step started owns its react point counter
            # (#36); a later top-level run in the same step (a passive's
            # use_action after the body) doesn't reset it.
            own_step = REACT_STEP.get()
            if own_step is not None and not own_step.get("owned"):
                own_step["owned"] = True
            else:
                own_step = None
            # The per-command summon budget at action start. Each replay
            # attempt re-runs the body from the top (its summons are rolled
            # back between attempts), so the counter must reset to this — NOT
            # accumulate across attempts (which would falsely exhaust the
            # budget for a summon-before-choose action). _rollback_match now
            # PRESERVES _summon_count for the fail()/exception case, so we
            # restore the start value here explicitly for the replay case.
            summon_at_start = match._summon_count
            choice_limit = int(match.rules.get("action_choice_limit", 20))
        # L61: whether the acting unit is alive as the body begins, its
        # name and where it stands, for a body that errors after it died.
        _actor0 = match.entities.get(actor_id)
        actor_alive_at_start = _actor_alive(_actor0)
        actor_name_at_start = _actor0.name if _actor0 is not None \
            else actor_id
        actor_tag_at_start = match.unit_tag(actor_id)
        actor_gone_stop = False
        if use_state is None:
            use_state = {}
        use_at_start = use_state.get("count")
        while True:
            # Each attempt (a choice replay) starts from what count_use()
            # said before the run.
            use_state["count"] = use_at_start
            if is_top_level:
                match._choice_cursor = 0
                match._summon_count = summon_at_start
                ACTION_RUNS.set([0])
                _restore_rng(match, rng_state)
                # Each attempt replays from the top: react points count
                # again from the first use_action (#36).
                if own_step is not None:
                    own_step["counter"][0] = 0
                # Fresh output buffer per attempt — rolled-back attempts'
                # command echoes must not leak into the committed run.
                match._runtime_buffer = _BufferCtx.for_ctx(ctx)
            try:
                guard_token = CROSS_MATCH_GUARD.set(_guard_cross)
                levels_token = _CROSS_LEVELS.set(_CROSS_LEVELS.get()
                                                 + (cross,))
                # A body reads every var, private ones included (#70), its
                # cmd() lines too: `cmd('assert ...')` read through the
                # caller's reader, so the outcome hung on who ran it (L45).
                reader_token = VAR_READER.set(None)
                origin_token = ACTION_ORIGIN.set((actor_id,
                                                  action.full_path))
                # #422: the packets this attempt's own programs deal, one
                # grouped line per kind under damage_line_grouping.
                import damage as _damage_mod
                group = _damage_mod.group_begin(match, actor_id, action.name)
                group_token = _damage_mod.GROUP_FRAME.set(group)
                # #706: what its hits took from each shared pool.
                hits_token = SHARE_HITS.set([])
                # The dice this attempt rolls (#520); a replayed or failed
                # attempt's go with it.
                dice_rolls = []
                dice_token = DICE_LOG.set(dice_rolls)
                use_token = ACTION_USE_STATE.set(use_state)
                # #649: `deaths: end` holds the deaths the programs cause.
                death_scope = bool(getattr(action, "deaths_end", False))
                if death_scope:
                    match._death_hold_all += 1
                try:
                    if faces:
                        face_action_targets(match, actor_id, target)
                    carried: Dict[str, Any] = dict(preset_locals or {})
                    for kind, src in programs:
                        out_locals: Dict[str, Any] = {}
                        engine.eval_program(
                            src, eval_ctx,
                            action_mode=True,
                            action_bindings=bindings,
                            locals_out=out_locals,
                            locals_in=carried,
                        )
                        if kind == "prepare":
                            # The body starts with the prepare's locals.
                            carried = dict(carried, **out_locals)
                            if prepare_out is not None:
                                prepare_out.clear()
                                prepare_out.update(out_locals)
                        elif kind == "body":
                            body_locals.clear()
                            body_locals.update(out_locals)
                            if body_out is not None:
                                body_out.clear()
                                body_out.update(out_locals)
                    if prepared is not None:
                        # What the exchange needs from the prepare; an
                        # ActionFail from it undoes the prepare too.
                        prepared(carried, target)
                    if death_scope:
                        # the body ended: its held deaths happen now,
                        # before its used line
                        death_scope = False
                        match._death_hold_all -= 1
                        match.surface_log(match.settle_held_deaths())
                finally:
                    if death_scope:
                        match._death_hold_all -= 1
                    _damage_mod.GROUP_FRAME.reset(group_token)
                    SHARE_HITS.reset(hits_token)
                    _damage_mod.group_end(match, group)
                    ACTION_USE_STATE.reset(use_token)
                    DICE_LOG.reset(dice_token)
                    ACTION_ORIGIN.reset(origin_token)
                    VAR_READER.reset(reader_token)
                    _CROSS_LEVELS.reset(levels_token)
                    CROSS_MATCH_GUARD.reset(guard_token)
            except ChoiceNeeded as nc:
                if not is_top_level:
                    raise  # the top-level loop owns replay
                _rollback_all()
                if len(match._choice_answers) >= choice_limit:
                    match._action_depth = pre_action_depth
                    match._runtime_buffer = None
                    raise ActionEngineFault(
                        f"action_choice_limit reached ({choice_limit}) in "
                        f"`{action.name}` — the body asked for more choices "
                        f"than the limit (likely an unbounded choose loop)."
                    )
                try:
                    ans = await _obtain_answer(ctx, nc)
                    _log = INTERACTIVE_ANSWERS.get()
                    if _log is not None:
                        _log.append(ans)
                except ActionFail as af:
                    # L121: a try refused by a choice keeps no draw: the
                    # same command again shows the same options.
                    _restore_rng(match, rng_state)
                    return _finish_action_fail(af)
                match._choice_answers.append(ans)
                continue
            except ActionFail as af:
                # Clean GM-initiated abort. Roll back, then finish.
                # Buffered command echoes are DISCARDED — the action
                # rolled back, so its partial output would mislead.
                _rollback_all()
                if is_top_level:
                    # L121 (user call): a refused top-level action changes
                    # nothing, its dice included; a nested one keeps its
                    # draws (the outer body goes on).
                    _restore_rng(match, rng_state)
                if fail_out is not None:
                    fail_out["refund"] = bool(getattr(af, "refund", False))
                return _finish_action_fail(af)
            except ReactPointNeeded:
                # A window must open at a react point (#36): the step that
                # runs the outermost action rolls the match back and opens
                # it (reactions._run_step). Every level puts back what it
                # changed, other matches included, so the step's re-run
                # doesn't repeat a transfer.
                _rollback_all()
                match._action_depth = pre_action_depth
                if is_top_level:
                    match._runtime_buffer = None
                raise
            except ActionEngineFault:
                # Engine refusal (recursion / choice limit). Roll back
                # AND re-raise so every level unwinds.
                _rollback_all()
                match._action_depth = pre_action_depth
                if is_top_level:
                    match._runtime_buffer = None
                raise
            except Exception as err:
                if actor_alive_at_start and not _actor_alive(
                        match.entities.get(actor_id)):
                    # L61 (user's choice): the body went on after its unit
                    # died or left (a reaction it provoked killed it) and
                    # stopped on that. The action ends here as a success:
                    # what it did stays, the lines so far print, and one
                    # line says why it stopped. A fail() still rolls back.
                    line = soft_breaks(match.action_actor_gone_line(
                        actor_id, action.name, actor_name_at_start,
                        str(err)))
                    if line:
                        match.surface_log(match.tag_lines(
                            actor_tag_at_start, [line]))
                    actor_gone_stop = True
                    if target_out is not None:
                        target_out["answers_used"] = match._choice_cursor
                    break
                _rollback_all()
                match._action_depth = pre_action_depth
                if is_top_level:
                    match._runtime_buffer = None
                    _restore_rng(match, rng_state)       # L121, as fail()
                raise
            else:
                if target_out is not None:
                    target_out["answers_used"] = match._choice_cursor
                if is_top_level and finish:
                    # Answers the body never asked for (user call: warn,
                    # still run): a typo'd count, or a body that took
                    # another branch than the caller expected.
                    unused = match._choice_answers[match._choice_cursor:]
                    if unused:
                        match.surface_log([
                            f"⚠️ `{action.name}` asked for "
                            f"{match._choice_cursor} answer(s); unused: "
                            + ", ".join(f"`{a}`" for a in unused) + "."])
                break  # body completed without needing another choice
    finally:
        # Defensive: depth back to baseline no matter how we exit.
        if match._action_depth > pre_action_depth:
            match._action_depth = pre_action_depth
        # The choice queue is per-invocation; clear it once the
        # top-level call is done (success, fail, or error).
        if is_top_level:
            match._choice_answers = []
            match._choice_cursor = 0
            match._choice_private = False
            match._choice_unasked = False
            # #649: deal_damage(hold=True) holds to the end of the
            # top-level action.
            if match._death_hold_targets and match._death_hold_all == 0:
                match.surface_log(match.release_death_holds())

    if target_out is not None:
        target_out["target"] = target
    if not finish:
        # A prepare-only run (#36): its output and dice line go out,
        # nothing else.
        dice_line = match.action_dice_line(actor_id, action.name, dice_rolls)
        if dice_line:
            match.surface_log(match.tag_lines(match.unit_tag(actor_id),
                                              [dice_line]))
        if is_top_level:
            flush = match._runtime_buffer
            match._runtime_buffer = None
            if flush is not None and flush.out:
                await ctx.send(Lines("\n".join(str(x) for x in flush.out)))
        return True, None
    # The action's say_format line (#215), about the actor; an action that
    # stopped part-way when its unit died (L61) didn't do what it says.
    if action.say_format.strip() and not actor_gone_stop:
        def of_source(path: str) -> Any:
            # As it is now; a container the body used up (a potion drunk
            # to the last) as it was when the action began.
            found, v = source_field(match, action, actor_id, path)
            return v if found else source_before.get(f"source.{path}")
        match.say(say_format_text(match, action.say_format, actor_id, target,
                                  dict(args), body_locals, of_source,
                                  {**(extra_ctx or {}), "source_zone":
                                   zone_of_action(action) or ""}),
                  about=actor_id if (actor_id in match.entities or
                                     match.find_corpse(actor_id)) else "")
    # The dice line (#520), about the actor.
    dice_line = match.action_dice_line(actor_id, action.name, dice_rolls)
    if dice_line:
        match.surface_log(match.tag_lines(match.unit_tag(actor_id),
                                          [dice_line]))
    # Successful completion: the holder has now used this action
    # (entity_description_action_visibility `used`). Recorded before the
    # hooks, so a hook that kills or removes the holder can't skip it; an
    # enclosing action that fails rolls it back with everything else.
    holder = match.entities.get(action.holder) if action.holder else None
    if holder is not None:
        for team in seers:
            paths = holder.actions_seen.setdefault(team, [])
            if action.full_path not in paths \
                    and len(paths) < ACTIONS_USED_MAX:
                paths.append(action.full_path)
                holder.mark_changed()
    # The use log (#307): a reaction's half is counted by reactions_used;
    # count_use(False) keeps the use out. Then the action's cooldown (#22)
    # starts, on the reaction's first half too.
    if not reaction_half and use_state.get("count") is not False:
        record_action_use(match, use_unit(actor_id, extra_ctx), action.name,
                          action.full_path, action.tags, "used")
    match.surface_log(start_cooldown(match, action, actor_id, extra_ctx))
    # Successful completion. Fire the on_action_used hook AFTER the
    # body's writes have settled (so a passive observing this hook
    # sees post-action state).
    # Its log entry first: an event stands before what its hooks do (#663).
    match.log_event(
        "action_used", actor=actor_id,
        actor_name=match._entity_name(actor_id),
        action=action.name, action_path=action.full_path,
        target=_log_target_str(target),
    )
    if not (actor_gone_stop and actor_id not in match.entities):
        # A unit gone from the match fires no hooks of its own (L61, ghost
        # firing).
        match.surface_log(fire_action_hook(
            match.fire_action_used,
            action_tags=action.tags,
            actor_id=actor_id,
            action_name=action.name,
            action_path=action.full_path,
            target=target,
            args=dict(args)))
    # Target-side hook: fires on each ENTITY target after the
    # actor-side hook. For target=entity, fires once on that target.
    # For target=entity_list, once per eid. For location /
    # location_list / none, doesn't fire — there's no entity target.
    # The hook gives reactive passives a place to live: "shield
    # reflects melee", "trap counters attacker", etc. Inside the
    # hook, `self` binds to the target (the entity being acted on),
    # `actor` binds to the entity that used the action.
    target_eids: List[str] = []
    if action.target_type == "entity" and isinstance(target, str):
        if target in match.entities:
            target_eids.append(target)
    elif action.target_type == "entity_list" and isinstance(target, list):
        target_eids = [t for t in target if isinstance(t, str) and t in match.entities]
    for tid in target_eids:
        match.surface_log(fire_action_hook(
            match.fire_action_used_on_target,
            action_tags=action.tags,
            target_id=tid,
            actor_id=actor_id,
            action_name=action.name,
            action_path=action.full_path,
            args=dict(args)))
    # Flush buffered command output through the real (awaitable) reply
    # context. Only the TOP-LEVEL action flushes — nested sub-actions
    # accumulated into the same shared buffer. This runs in async land
    # (run_action is a coroutine) so awaiting the real network send()
    # is legal here, even though the cmd() calls that produced these
    # lines ran under the synchronous formula engine.
    if is_top_level:
        flush = match._runtime_buffer
        match._runtime_buffer = None
        if flush is not None and flush.out:
            # One reply for the whole action (#215): on Discord each send
            # is a message, and an attack's say() lines read as one.
            await ctx.send(Lines("\n".join(str(x) for x in flush.out)))
    return True, None


_SAY_FIELD_RE = re.compile(r"\{([A-Za-z_]\w*(?:\.[\w]+)*)\}")


_FORMULA_FIELD_RE = re.compile(
    r"\{entity\[\s*([A-Za-z_]\w*|'[^'{}]+'|\"[^\"{}]+\")\s*\]\.([\w.]+)\}")


def _unit_fields(fmt: str) -> str:
    """An action's own format with `{entity[self].hp}`, as a formula writes
    it, spelled `{self.hp}`, the field these formats have."""
    return _FORMULA_FIELD_RE.sub(
        lambda mo: "{%s.%s}" % (mo.group(1).strip("'\""), mo.group(2)), fmt)


def say_format_text(match: "Match", fmt: str, actor_id: str, target: Any,
                    args: Dict[str, Any], body_locals: Dict[str, Any],
                    source: Optional[Callable[[str], Any]] = None,
                    seat: Optional[Dict[str, Any]] = None) -> str:
    """An action's say_format with its placeholders filled (#215)."""
    value = _format_values(match, actor_id, target, args, body_locals,
                           source, seat)
    return _SAY_FIELD_RE.sub(lambda mo: value(mo.group(1)),
                             _unit_fields(fmt))


def _format_values(match: "Match", actor_id: str, target: Any,
                   args: Dict[str, Any], body_locals: Dict[str, Any],
                   source: Optional[Callable[[str], Any]] = None,
                   seat: Optional[Dict[str, Any]] = None
                   ) -> Callable[[str], str]:
    """What each placeholder of an action's own format prints: the
    body's locals, `self` (the actor), `target`, `args.<key>`,
    `source.<path>` (its container, through `source`), a seat action's
    `vehicle` / `rider` / `slot` and a zone action's `source_zone`
    (`seat`). A unit (or
    corpse) id prints as a say name marker, which each channel's view reads
    as it sees the unit; `.name` the same; any other `.<path>` is the var,
    through the command's reader (a private var prints private_var_text).
    A list prints each item, joined with commas; an unknown placeholder
    prints nothing."""
    from logic import VAR_READER, privacy_spec, path_privacy, reader_sees
    hidden_text = str(match.rules.get("private_var_text", "?"))

    def is_unit(v: Any) -> bool:
        return not isinstance(v, ZoneTarget) and match.names_unit(v)

    def unit_path(eid: str, path: str) -> str:
        if path in ("", "name"):
            return match.say_name(eid)
        e = match.entities.get(eid)
        if e is None:
            loc = match.find_corpse(eid)
            if loc is None:
                return ""
            at = {"x": loc[0], "y": loc[1],
                  "map": getattr(loc[3], "name", "")}
            if path in at:
                return str(at[path])
            uvars = match.corpse_reader_vars(loc[2])
        else:
            if path in ("x", "y", "map"):
                return str(getattr(e, path))
            uvars = e.vars
            reader = VAR_READER.get()
            if reader is not None:
                spec = privacy_spec(match.rules, uvars)
                team = match.body_team(e)
                if not reader_sees(path_privacy(spec, uvars, path), reader,
                                   None if team in (None, "") else str(team)):
                    return hidden_text
        cur: Any = uvars
        for seg in path.split("."):
            if not isinstance(cur, dict) or seg not in cur:
                return ""
            cur = cur[seg]
        return text_of(cur)

    def text_of(v: Any) -> str:
        if isinstance(v, ZoneTarget):
            return str(v)
        if is_unit(v):
            return match.say_name(v)
        if isinstance(v, Coord):
            return f"({v.x},{v.y})"
        if isinstance(v, (list, tuple)):
            return ", ".join(text_of(x) for x in v)
        if v is None:
            return ""
        return str(v)

    def value(key: str) -> str:
        head, _, rest = key.partition(".")
        if head == "self":
            base: Any = actor_id
        elif head == "target":
            base = target
        elif head == "args":
            if not rest:
                return ""
            cur: Any = args
            for seg in rest.split("."):
                if not isinstance(cur, dict) or seg not in cur:
                    return ""
                cur = cur[seg]
            return text_of(cur)
        elif head == "source" and head not in body_locals:
            return text_of(source(rest)) if source is not None and rest \
                else ""
        elif head in body_locals:
            base = body_locals[head]
        elif head in ("vehicle", "rider", "slot", "source_zone"):
            base = (seat or {}).get(head)
        elif head == "match" and rest:
            base = match.vars
        elif rest and head in match.entities:
            base = head
        else:
            return ""
        if not rest:
            return text_of(base)
        if isinstance(base, Coord):
            return str(getattr(base, rest, "")) if rest in ("x", "y", "map") else ""
        if isinstance(base, ZoneTarget):
            # `{target.name}`, `{target.map}`, `{target.owner}`.
            v = getattr(base, rest, None) if rest in (
                "name", "map", "owner", "def") else None
            return "" if v is None else str(v)
        if isinstance(base, (list, tuple)):
            return ", ".join(unit_path(t, rest) if is_unit(t) else ""
                             for t in base)
        if is_unit(base):
            return unit_path(base, rest)
        cur = base
        for seg in rest.split("."):
            if not isinstance(cur, dict) or seg not in cur:
                return ""
            cur = cur[seg]
        return text_of(cur)

    return value


def _restriction_refusal(action: Action, actor_id: str, target: Any,
                         match: "Match", extra_ctx: Optional[Dict[str, Any]],
                         ) -> Optional[Tuple[str, str, Any, List[str]]]:
    """None when no status restricts the action; else (reason, message,
    target, notes): reason `forbidden` / `immune` with the refusal, or ""
    with the entity_list target minus its immune units and the notes naming
    them."""
    from logic import ACTION_FORBID_FIELDS, ACTION_IMMUNE_FIELDS
    extra = extra_ctx or {}
    units = match.action_forbid_units(actor_id, extra.get("vehicle"),
                                      extra.get("rider"))
    hits = match.action_restrictions(ACTION_FORBID_FIELDS, units, action.name,
                                     action.tags, actor_id)
    if hits:
        return ("forbidden", "\n".join(
            match.action_restriction_line(
                "action_forbidden_message_format", h, action.name,
                action.tags, actor_id) for h in hits), target, [])
    # The acting unit's own tags (#356), after the statuses forbidding it.
    lines = actor_tag_lines(action, actor_id, match)
    if lines:
        return "actor_tags", "\n".join(lines), target, []

    def immune_lines(tid: str) -> List[str]:
        return [match.action_restriction_line(
                    "action_immune_message_format", h, action.name,
                    action.tags, actor_id, tid)
                for h in match.action_restrictions(
                    ACTION_IMMUNE_FIELDS, match.action_immune_units(tid),
                    action.name, action.tags, actor_id, tid)]

    corpse_target: Any = action.target_type in ("corpse", "corpse_list")
    if action.target_type in ZONE_TARGET_TYPES:
        corpse_target = "zone"

    def refusals(tid: str) -> Tuple[str, List[str]]:
        # (reason, lines): immunity first (units only), then the target tag
        # filters (units, corpses and zones).
        if not corpse_target:
            lines = immune_lines(tid)
            if lines:
                return "immune", lines
        lines = _target_tag_lines(action, actor_id, tid, match,
                                  corpse_target)
        return ("target_tags", lines) if lines else ("", [])

    now: Any = target
    notes: List[str] = []
    if action.target_type in ("entity", "corpse", "zone") \
            and isinstance(target, str):
        reason, lines = refusals(target)
        if lines:
            return reason, "\n".join(lines), target, []
    elif action.target_type in ("entity_list", "corpse_list", "zone_list") \
            and isinstance(target, list):
        kept: List[Any] = []
        dropped: List[str] = []
        reasons: List[str] = []
        for tid in target:
            reason, lines = refusals(tid) if isinstance(tid, str) \
                else ("", [])
            if lines:
                dropped.extend(lines)
                reasons.append(reason)
            else:
                kept.append(tid)
        if dropped and not kept:
            return reasons[0], "\n".join(dropped), target, []
        if dropped:
            now = kept
            notes = [f"⚠️ `{action.name}` dropped a target: {ln}"
                     for ln in dropped]
    if notes:
        return "", "", now, notes
    return None


def _target_source_refusal(action: Action, actor_id: str, target: Any,
                           match: "Match",
                           extra: Optional[Dict[str, Any]],
                           ) -> Optional[Tuple[str, str, Any, List[str]]]:
    """target_source_check in _restriction_refusal's shape: read after the
    other target checks, so `must` judges the targets they left."""
    now, dropped, lines = target_source_check(action, actor_id, target,
                                              match, extra)
    if lines:
        return "target_source", "\n".join(lines), target, []
    return ("", "", now, [f"⚠️ `{action.name}` dropped a target: {ln}"
                          for _t, ln in dropped]) if dropped else None


def target_source_check(action: Action, actor_id: str, target: Any,
                        match: "Match",
                        extra: Optional[Dict[str, Any]] = None,
                        ) -> Tuple[Any, List[Tuple[Any, str]], List[str]]:
    """#497: (target kept, [(dropped target, why)], refusal lines) under the
    must_target_source / cannot_target_source statuses of the acting unit
    (its body root, and a mount action's rider and vehicle with theirs).
    Only `entity` / `entity_list` targets are judged. Under `cannot` no
    source may be targeted: a single target is refused, a list drops the
    source (refused when none is left); under `must` a single target must
    be a source and a list must keep one. Any one source satisfies `must`;
    a target counts as a source when its body root is the source's."""
    if action.target_type not in ("entity", "entity_list") or \
            not isinstance(target, (str, list)):
        return target, [], []
    ex = extra or {}
    units = match.action_forbid_units(actor_id, ex.get("vehicle"),
                                      ex.get("rider"))
    hits = match.target_source_rules(units, action.name, action.tags,
                                     actor_id, target)
    if not hits:
        return target, [], []
    must = [h for h in hits if h["kind"] == "must"]
    cannot = [h for h in hits if h["kind"] == "cannot"]

    def line(h: Dict[str, Any], t: Any) -> str:
        return match.target_source_line(h, action.name, action.tags,
                                        actor_id, t)

    def met(t: Any) -> bool:
        return any(match.is_target_source(t, h) for h in must)
    if isinstance(target, list):
        kept: List[Any] = []
        dropped: List[Tuple[Any, str]] = []
        for tid in target:
            bad = [h for h in cannot if match.is_target_source(tid, h)]
            if bad:
                dropped.extend((tid, line(h, tid)) for h in bad)
            else:
                kept.append(tid)
        if dropped and not kept:
            return target, [], [ln for _t, ln in dropped]
        if must and not any(met(t) for t in kept):
            return target, [], [line(h, kept) for h in must]
        return kept, dropped, []
    bad = [h for h in cannot if match.is_target_source(target, h)]
    if bad:
        return target, [], [line(h, target) for h in bad]
    if must and not met(target):
        return target, [], [line(h, target) for h in must]
    return target, [], []


def expression_extras(action: Action, actor_id: str,
                      extra: Optional[Dict[str, Any]] = None,
                      target: Any = None) -> Dict[str, Any]:
    """The plain names an action's own expressions read: `actor`, `target`,
    action_name / action_tags / action_path and, for a seat's action,
    vehicle / rider / slot."""
    out: Dict[str, Any] = {k: v for k, v in (extra or {}).items()
                           if k in ("vehicle", "rider", "slot")}
    out.update({"target": target, "actor": actor_id,
                "action_name": action.name,
                "action_tags": list(action.tags),
                "action_path": action.full_path})
    return out


def expression_bindings(action: Action, actor_id: str, match: "Match",
                        args: Optional[Dict[str, Any]] = None,
                        target: Any = None) -> Dict[str, Any]:
    """What an action's own expressions (its condition, target_condition,
    affects, cooldown, list note) read by attribute, as its body does:
    `source` (its container), `args`, `target` (a cell's `.x` / `.y`, a
    zone's `.cells`), `this_action` and `source_zone` (the zone granting
    it, else None: a door's condition reads the door)."""
    out: Dict[str, Any] = {"args": ArgsProxy(dict(args or {})),
                           "target": target,
                           "this_action": ActionDataProxy(match, action),
                           "source_zone": zone_of_action(action)}
    actor = match.entities.get(actor_id)
    if actor is not None:
        out["source"] = make_source(actor, action)
    return out


_SOURCE_FIELD_RE = re.compile(r"\{\??(source\.[\w.]+)\??\}")


def source_field(match: "Match", action: Action, actor_id: str,
                 path: str) -> Tuple[bool, Any]:
    """(found, value) of `{source.<path>}` in an action's message: a path of
    its container as the command's reader may read it (a private one gives
    private_var_text)."""
    from logic import VAR_READER, privacy_spec, path_privacy, reader_sees
    actor = match.entities.get(actor_id)
    if actor is None:
        return False, None
    src = make_source(actor, action)
    reader = VAR_READER.get()
    if reader is not None:
        hidden = False
        if isinstance(src, SourceProxy):
            team = match.body_team(actor)
            hidden = not reader_sees(
                path_privacy(privacy_spec(match.rules, actor.vars),
                             actor.vars, src._full(path)), reader,
                None if team in (None, "") else str(team))
        elif isinstance(src, ZoneSourceProxy):
            mp = match.zone_map(src._zone)
            hidden = mp is not None and match.data_path_hidden(
                "zone", mp.zones[src._zone].get("data"), path, reader,
                match.zone_data_team(src._zone))
        if hidden:
            return True, str(match.rules.get("private_var_text", "?"))
    got = src.proxy_get(path, _MISS)
    return (False, None) if got is _MISS else (True, got)


def source_fields(match: "Match", action: Action, actor_id: str,
                  fmt: str) -> Dict[str, Any]:
    """The `{source.<path>}` values a message format names, by their whole
    key, for render_unit_message; `{source_zone}`, the zone granting the
    action, too."""
    out: Dict[str, Any] = {"source_zone": zone_of_action(action) or ""}
    for key in set(_SOURCE_FIELD_RE.findall(fmt or "")):
        found, v = source_field(match, action, actor_id,
                                key.partition(".")[2])
        out[key] = v if found else None
    return out


def _refusal_fields(match: "Match", action: Action, actor_id: str,
                    target: Any, fmt: str) -> Dict[str, Any]:
    """The values of a refusal's own placeholders beside the acting unit's:
    {actor}, {action}, {target}, `{source.<path>}`, and, written as in the
    action's say_format, `{self}`, `{self.<path>}` and `{target.<path>}`
    (pass 70: `{self.name} is out of ammo` printed no name)."""
    value = _format_values(match, actor_id, target, {}, {})
    return {"actor": actor_id, "action": action.name,
            "target": _log_target_str(target) if target is not None else "",
            **{key: value(key) for key in _UNIT_FIELD_RE.findall(fmt or "")},
            **source_fields(match, action, actor_id, fmt)}


_UNIT_FIELD_RE = re.compile(r"\{\??(self|(?:self|target)\.[\w.]+)\??\}")


def action_condition_ok(action: Action, actor_id: str, match: "Match", *,
                        target: Any = None,
                        args: Optional[Dict[str, Any]] = None,
                        extra: Optional[Dict[str, Any]] = None,
                        ) -> Tuple[bool, str]:
    """Whether `actor_id` meets the action's precondition (Y4; `self` =
    the actor, `source` its container, `target` / `args` as typed, None /
    empty when `!action list` asks), and the error text when the formula
    fails (a failing formula is not met)."""
    if not action.condition:
        return True, ""
    from formula import FormulaEngine, EvalCtx
    actor = match.entities.get(actor_id)
    if actor is None:
        return False, f"`{actor_id}` isn't in the match"
    extras = expression_extras(action, actor_id, extra, target)
    try:
        ok = FormulaEngine(match).eval_expression(
            action.condition,
            EvalCtx(this=match.current_entity_id(), target=actor_id,
                    extras=extras),
            attr_bindings=expression_bindings(action, actor_id, match, args,
                                              target))
        return bool(ok), ""
    except Exception as ex:      # noqa: BLE001 - reported, not raised
        return False, str(ex)


LIST_NOTE_MAX = 200


def _list_note_text(v: Any) -> Optional[str]:
    """A list note's value as shown: a text, or a list of texts joined with
    ` · `; None / "" / [] = nothing; cut at LIST_NOTE_MAX characters."""
    if v is None or v == "" or v == []:
        return None
    if isinstance(v, list):
        parts = [str(x) for x in v if x is not None and str(x) != ""]
        if not parts:
            return None
        text = " · ".join(parts)
    elif isinstance(v, bool):
        text = "yes" if v else "no"
    else:
        text = str(v)
    text = " ".join(text.split("\n")).strip()
    if not text:
        return None
    if len(text) > LIST_NOTE_MAX:
        text = text[:LIST_NOTE_MAX - 1] + "…"
    return text


def action_list_note(action: Action, actor_id: str, match: "Match", *,
                     extra: Optional[Dict[str, Any]] = None,
                     ) -> Tuple[Optional[str], str]:
    """The note `!action list` / `!action info` show for the action (W23):
    its `list_note`, else the action_list_note rule, read with self =
    `actor_id`, `source` its container, action_name / action_tags /
    action_path, `target` None and `args` empty, with every write refused
    (READ_ONLY_EVAL). Returns (text or None, the error when it failed)."""
    from formula import FormulaEngine, EvalCtx, READ_ONLY_EVAL
    src = (action.list_note if action.list_note is not None
           else str(match.rules.get("action_list_note") or ""))
    if not src.strip():
        return None, ""
    actor = match.entities.get(actor_id)
    if actor is None:
        return None, f"`{actor_id}` isn't in the match"
    extras = expression_extras(action, actor_id, extra)
    token = READ_ONLY_EVAL.set(READ_ONLY_EVAL.get() or "action list")
    try:
        val = FormulaEngine(match).eval_expression(
            src, EvalCtx(this=match.current_entity_id(), target=actor_id,
                         extras=extras),
            attr_bindings=expression_bindings(action, actor_id, match))
    except Exception as ex:      # noqa: BLE001 - shown as (note failed)
        return None, str(ex) or type(ex).__name__
    finally:
        READ_ONLY_EVAL.reset(token)
    return _list_note_text(val), ""


def action_condition_text(action: Action, actor_id: str, match: "Match",
                          target: Any = None, err: str = "") -> str:
    """The refusal of an action whose precondition isn't met: its own
    `condition_message`, else action_condition_message_format, filled
    as _refusal_fields says."""
    from logic import RULES_REGISTRY, formula_text
    fmt = action.condition_message or str(
        match.rules.get("action_condition_message_format") or "") \
        or RULES_REGISTRY["action_condition_message_format"]["default"]
    fmt = _unit_fields(fmt)
    actor = match.entities.get(actor_id)
    if actor is None:
        text = fmt
    else:
        text = match.render_unit_message(
            fmt, actor_id, actor.name, actor.x, actor.y, actor.vars,
            actor.part_of or "",
            extra=_refusal_fields(match, action, actor_id, target, fmt))
    if err:
        text += f" (its condition formula failed: {formula_text(err)})"
    return text


def target_condition_ok(action: Action, actor_id: str, tid: Any,
                        match: "Match", *,
                        args: Optional[Dict[str, Any]] = None,
                        extra: Optional[Dict[str, Any]] = None,
                        ) -> Tuple[bool, str]:
    """Whether target `tid` meets the action's target_condition (#36;
    `self` = the actor, `target` = the target: a unit id, or a location
    target's cell; `source` / `args` as in its body, so a gun's range is
    `source.range`), and the error text when the formula fails (a failing
    formula is not met)."""
    if not action.target_condition:
        return True, ""
    from formula import FormulaEngine, EvalCtx
    try:
        ok = FormulaEngine(match).eval_expression(
            action.target_condition,
            EvalCtx(this=match.current_entity_id(), target=actor_id,
                    extras=expression_extras(action, actor_id, extra, tid)),
            attr_bindings=expression_bindings(action, actor_id, match, args,
                                              tid))
        return bool(ok), ""
    except Exception as ex:      # noqa: BLE001 - reported, not raised
        return False, str(ex)


def target_condition_text(action: Action, actor_id: str, match: "Match",
                          tid: Any, err: str = "",
                          failed: str = "", shown: str = "") -> str:
    """Why target `tid` is refused by the action's target_condition, with
    no final period: the action's `target_condition_message` filled as
    condition_message is (the acting unit's placeholders, {actor},
    {action}, {target}), else "`x` doesn't meet `a`'s target condition";
    a formula that failed is named after either (`failed` words it, else
    "its formula failed: <err>")."""
    from logic import formula_text
    fmt = _unit_fields(action.target_condition_message or "")
    actor = match.entities.get(actor_id)
    if fmt and actor is not None:
        text = match.render_unit_message(
            fmt, actor_id, actor.name, actor.x, actor.y, actor.vars,
            actor.part_of or "",
            extra=_refusal_fields(match, action, actor_id, tid, fmt)
        ).rstrip().rstrip(".")
    else:
        text = (f"{shown or f'`{tid}`'} doesn't meet `{action.name}`'s "
                f"target condition")
    if err:
        text += (f" ({failed or 'its formula failed: ' + formula_text(err).rstrip('.')})"
                 )
    return text


def _target_condition_refusal(action: Action, actor_id: str, target: Any,
                              match: "Match",
                              args: Optional[Dict[str, Any]] = None,
                              extra: Optional[Dict[str, Any]] = None,
                              ) -> Optional[Tuple[str, str, Any, List[str]]]:
    """Like _restriction_refusal, for the action's target_condition: a
    single target that fails refuses the action; a list drops the ones
    that fail, refused only when none is left."""
    # A location target is judged too (#540: `fits_at(self, target)` on a
    # teleport), `target` bound to the cell.
    if action.target_type not in ("entity", "entity_list", "location",
                                  "location_list", "zone", "zone_list"):
        return None

    def line(tid: Any, err: str) -> str:
        return target_condition_text(action, actor_id, match, tid,
                                     err) + "."
    if action.target_type in ("entity", "location", "zone") \
            and not isinstance(target, list):
        ok, err = target_condition_ok(action, actor_id, target, match,
                                      args=args, extra=extra)
        return None if ok else ("target_condition", line(target, err),
                                target, [])
    if isinstance(target, list):
        kept, dropped = [], []
        for tid in target:
            ok, err = target_condition_ok(action, actor_id, tid, match,
                                          args=args, extra=extra)
            (kept if ok else dropped).append((tid, err))
        if not dropped:
            return None
        if not kept:
            return ("target_condition",
                    "\n".join(line(t, e) for t, e in dropped), target, [])
        return "", "", [t for t, _e in kept], [
            f"⚠️ `{action.name}` dropped a target: {line(t, e)}"
            for t, e in dropped]
    return None


def _finish_body_less(action: Action, match: "Match", depth: int,
                      top: bool) -> Tuple[bool, Any]:
    """A reaction without a body of its own used as an action: refused."""
    match._action_depth = depth
    if top:
        match._runtime_buffer = None
    return False, ("reaction", f"`{action.name}` is a reaction: it runs "
                   f"through `!react` while a reaction window offers it.")


def _target_tag_lines(action: Action, actor_id: str, tid: str,
                      match: "Match", corpse: bool) -> List[str]:
    """Why target `tid` (a unit, or a corpse id) fails the action's
    target_requires_tags / target_refuses_tags filters, worded by
    action_target_tags_message_format; [] when it fits."""
    if action.target_requires_tags is None and \
            action.target_refuses_tags is None:
        return []
    if corpse == "zone":
        # A zone target (#311): its tags, its definition's included.
        if match.zone_map(tid) is None:
            return []
        tags = match.zone_tags(tid)
    elif corpse:
        loc = match.find_corpse(tid)
        tags = match.corpse_tags(loc[2]) if loc and isinstance(loc[2], dict) \
            else []
    else:
        e = match.entities.get(tid)
        if e is None:
            return []
        tags = match.unit_tags(e)
    # The refusal names the tags the caller's view sees (a disguise's
    # decoys, V5++); the filters judge the real ones.
    seen = tags if corpse else match.unit_tags(e, match.command_pov())
    out: List[str] = []
    for key, want in (("target_requires_tags", True),
                      ("target_refuses_tags", False)):
        filt = getattr(action, key)
        if filt is None:
            continue
        try:
            ok = tag_filter_matches(tags, filt) == want
            err = None
        except VTTError as ex:
            ok, err = False, str(ex)
        if ok:
            continue
        shown = (", ".join(f"`{t}`" for t in filt) if isinstance(filt, list)
                 else f"`{filt}`")
        if len(shown) > 80:
            # A stored filter can run to a thousand characters (L23).
            shown = shown[:77] + "..."
        fmt = str(match.rules.get("action_target_tags_message_format") or "") \
            or RULES_REGISTRY["action_target_tags_message_format"]["default"]
        fixed = {"target": tid, "actor": actor_id, "action": action.name,
                 "field": key, "filter": shown,
                 "target_tags": ", ".join(seen) or "none",
                 "fails": (f"don't match {shown}" if want
                           else f"match {shown}")}
        text = match.actor_message(fmt, actor_id, fixed)
        if err:
            text += f" (its `{key}` doesn't parse: {err})"
        out.append(text)
    return out


def done_refusal(match: "Match", action: Action,
                 actor_id: str) -> Optional[str]:
    """Team turns: the refusal of an action typed for a unit marked done
    for the side's turn (action_done_message_format), or None."""
    if not match.done_marked(actor_id):
        return None
    fmt = str(match.rules.get("action_done_message_format") or "") \
        or RULES_REGISTRY["action_done_message_format"]["default"]
    fixed = {"actor": actor_id, "action": action.name}
    return match.actor_message(fmt, actor_id, fixed)


def destroyed_actor(match: "Match", action: Action,
                    actor_id: str) -> Optional[str]:
    """The destroyed body part that keeps this action from being used
    (destroyed_parts_act): the acting unit, or the part holding a seat's
    action; None when nothing does. A part whose destruction is running its
    hooks may still act."""
    from logic import PARTS_DYING
    for uid in dict.fromkeys((actor_id, action.holder)):
        e = match.entities.get(uid) if uid else None
        if e is None or not e.is_part \
                or not e.vars.get("__part_destroyed") \
                or uid in PARTS_DYING.get():
            continue
        own = e.vars.get("__acts_when_destroyed")
        if not (own if isinstance(own, bool)
                else match.rules.get("destroyed_parts_act", False)):
            return uid
    return None


def destroyed_refusal(match: "Match", action: Action,
                      actor_id: str) -> Optional[str]:
    """The refusal of a destroyed body part's action
    (action_destroyed_part_message_format), or None."""
    part = destroyed_actor(match, action, actor_id)
    if part is None:
        return None
    fmt = str(match.rules.get("action_destroyed_part_message_format")
              or "") \
        or RULES_REGISTRY["action_destroyed_part_message_format"]["default"]
    fixed = {"actor": actor_id, "part": part, "action": action.name}
    return match.actor_message(fmt, actor_id, fixed)


def usable_actions(match: "Match", eid: str,
                   tag: Any = None) -> List[str]:
    """The names of the actions unit `eid` could start now, judged without
    a target (team turns, docs/team_turns_design.md §3): not a body-less
    reaction, matching `tag` (a tag filter) when given, and passing what a
    use checks before its target: a done mark, a destroyed body part, the
    cooldown, the own-turn check, its condition (no target, no args), the statuses forbidding it
    and the actor tag filters. A suppressed status's actions aren't
    discovered. Targets and range aren't judged (they live in the GM's
    target_condition)."""
    from logic import tag_filter_matches, ACTION_FORBID_FIELDS
    e = match.entities.get(eid)
    if e is None or match.done_marked(eid):
        return []
    out: List[str] = []
    for name, acts in discover_actions(e, match.rules).items():
        for act in acts:
            if not act.body:
                continue
            if tag is not None and not tag_filter_matches(act.tags, tag):
                continue
            if cooldown_refusal(match, act, eid) is not None \
                    or destroyed_actor(match, act, eid) is not None:
                continue
            if own_turn_refusal(match, act, eid) is not None:
                continue
            if act.condition:
                ok, _err = action_condition_ok(act, eid, match)
                if not ok:
                    continue
            if match.action_restrictions(
                    ACTION_FORBID_FIELDS, match.action_forbid_units(eid),
                    act.name, act.tags, eid):
                continue
            if actor_tag_lines(act, eid, match):
                continue
            if name not in out:
                out.append(name)
            break
    return out


def needs_own_turn(match: "Match", action: Action) -> bool:
    """Whether the action may be typed only on its actor's turn (#308):
    its `own_turn` field, else the actions_need_own_turn rule."""
    if action.own_turn is not None:
        return action.own_turn
    return bool(match.rules.get("actions_need_own_turn", False))


def own_turn_refusal(match: "Match", action: Action,
                     actor_id: str) -> Optional[str]:
    """The refusal of an own-turn action used off its actor's turn (#308,
    action_own_turn_message_format), or None."""
    if not needs_own_turn(match, action) or match.acts_on_turn(actor_id):
        return None
    fmt = str(match.rules.get("action_own_turn_message_format") or "") \
        or RULES_REGISTRY["action_own_turn_message_format"]["default"]
    fixed = {"actor": actor_id, "action": action.name}
    return match.actor_message(fmt, actor_id, fixed)


def actor_tag_lines(action: Action, actor_id: str,
                    match: "Match") -> List[str]:
    """Why the acting unit fails the action's actor_requires_tags /
    actor_refuses_tags filters (#356), worded by
    action_actor_tags_message_format; [] when it fits. The unit's own tags
    (unit_tags: its tags var, granted tags, its body root's, engine tags),
    never the action's."""
    if action.actor_requires_tags is None and \
            action.actor_refuses_tags is None:
        return []
    e = match.entities.get(actor_id)
    if e is None:
        return []
    tags = match.unit_tags(e)
    seen = match.unit_tags(e, match.command_pov())
    out: List[str] = []
    for key, want in (("actor_requires_tags", True),
                      ("actor_refuses_tags", False)):
        filt = getattr(action, key)
        if filt is None:
            continue
        try:
            ok = tag_filter_matches(tags, filt) == want
            err = None
        except VTTError as ex:
            ok, err = False, str(ex)
        if ok:
            continue
        shown = (", ".join(f"`{t}`" for t in filt) if isinstance(filt, list)
                 else f"`{filt}`")
        if len(shown) > 80:
            shown = shown[:77] + "..."
        fmt = str(match.rules.get("action_actor_tags_message_format") or "") \
            or RULES_REGISTRY["action_actor_tags_message_format"]["default"]
        fixed = {"actor": actor_id, "action": action.name, "field": key,
                 "filter": shown, "actor_tags": ", ".join(seen) or "none",
                 "fails": (f"don't match {shown}" if want
                           else f"match {shown}")}
        text = match.actor_message(fmt, actor_id, fixed)
        if err:
            text += f" (its `{key}` doesn't parse: {err})"
        out.append(text)
    return out


_ROLLBACK_FIELDS_CHECKED = False


# Match fields saved under another key (Match.to_dict), restored by a
# rollback like the rest of the state.
_SERIALIZED_FLAGS = {"_atb_last_skipped": "atb_turn_skipped",
                     "_turn_order_dirty": "turn_order_dirty",
                     "_watcher_backlog": "watcher_backlog"}
# A list saved only while it holds something, which Match.from_dict leaves
# out (a copy of a match, a restored snapshot has none): the rollback puts
# it back from the pre-state itself.
_ROLLED_BACK_LISTS = ("player_writes",)


def _check_rollback_fields(preserved_attrs) -> None:
    """Drift guard, run once: every Match field the rollback pre-state does
    NOT carry must be in `preserved_attrs`, or a rollback silently resets it
    (this list went stale twice: the event-bus fields, then `history`)."""
    global _ROLLBACK_FIELDS_CHECKED
    if _ROLLBACK_FIELDS_CHECKED:
        return
    import dataclasses
    from logic import Match, default_maps
    probe = Match(id="_probe", name="_probe", maps=default_maps(1, 1),
                  system_name="default")
    # Flags saved under another name, and only while set: game state, which
    # a rollback restores from the pre-state. They sat in preserved_attrs,
    # so a `!dry` / `!simulate` / failed action kept the value its run left
    # (a round wrap inside one cleared a deferred re-sort for good).
    for attr in _SERIALIZED_FLAGS:
        setattr(probe, attr, True)
    for attr in _ROLLED_BACK_LISTS:
        setattr(probe, attr, [[0]])
    carried = probe.to_dict(include_history=False)
    unsaved = [a for a, key in _SERIALIZED_FLAGS.items()
               if carried.get(key) is not True or a in preserved_attrs]
    unsaved += [a for a in _ROLLED_BACK_LISTS if carried.get(a) != [[0]]]
    if unsaved:
        raise RuntimeError(
            f"action._rollback_match: flag(s) {unsaved} are listed as "
            f"serialized (_SERIALIZED_FLAGS) but Match.to_dict doesn't save "
            f"them, or preserved_attrs keeps them across a rollback.")
    missing = [f.name for f in dataclasses.fields(Match)
               if f.name not in carried and f.name not in preserved_attrs
               and f.name not in _SERIALIZED_FLAGS
               and f.name not in _ROLLED_BACK_LISTS]
    if missing:
        raise RuntimeError(
            f"action._rollback_match: Match field(s) {missing} are neither "
            f"serialized nor in preserved_attrs — a rollback would reset "
            f"them. Add them to preserved_attrs (runtime state) or to "
            f"Match.to_dict (game state).")
    _ROLLBACK_FIELDS_CHECKED = True


def _snapshot_other_matches(mgr: Any, match: "Match") -> Dict[str, Any]:
    """Every match of the server but `match`, serialized, and the channel
    pointers: what an action's cmd() line may change elsewhere."""
    return {"matches": {mid: m.to_dict(include_history=False)
                        for mid, m in mgr.matches.items() if m is not match},
            "objs": {mid: m for mid, m in mgr.matches.items()
                     if m is not match},
            "hist": {mid: m.history.mark() for mid, m in mgr.matches.items()
                     if m is not match},
            "active": dict(mgr.active_by_channel),
            "event_posts": len(mgr._event_posts)}


class Undoable:
    """What a formula changes from here on, put back by `undo()` while the
    program goes on (attempt(), #694): the match with its death holds, undo
    history, surfaced lines and the damage group of the running action, and
    the other matches once a call inside changes one (transfer_entity).
    A `with` block: the guard for the other matches lasts as long."""

    def __init__(self, match: "Match", mgr: Any) -> None:
        import damage as _damage_mod
        self.m, self.mgr = match, mgr
        self.pre = match.to_dict(include_history=False)
        self.holds, self.hist = match.hold_mark(), match.history.mark()
        self.lines = match._surface_mark()
        self.cross: Dict[str, Any] = {"snap": None}
        self.group = _damage_mod.GROUP_FRAME.get()
        self.kinds = None if self.group is None else {
            k: dict(g, targets=copy.deepcopy(g["targets"]))
            for k, g in self.group["kinds"].items()}
        self.hits = copy.deepcopy(SHARE_HITS.get())

    def _guard(self) -> None:
        levels = [lvl for lvl in _CROSS_LEVELS.get() + (self.cross,)
                  if lvl["snap"] is None]
        if levels and self.mgr is not None:
            snap = _snapshot_other_matches(self.mgr, self.m)
            for lvl in levels:
                lvl["snap"] = snap

    def __enter__(self) -> "Undoable":
        self._tokens = (CROSS_MATCH_GUARD.set(self._guard),
                        _CROSS_LEVELS.set(_CROSS_LEVELS.get()
                                          + (self.cross,)))
        return self

    def __exit__(self, *_exc: Any) -> None:
        CROSS_MATCH_GUARD.reset(self._tokens[0])
        _CROSS_LEVELS.reset(self._tokens[1])

    def undo(self) -> None:
        _rollback_match(self.m, self.mgr, self.pre)
        self.m.hold_rewind(self.holds)
        self.m.history.rewind(self.hist)
        self.m._take_surfaced(self.lines)
        if self.group is not None:
            self.group["kinds"] = self.kinds
        if self.hits is not None:
            SHARE_HITS.get()[:] = self.hits
        if self.cross["snap"] is not None:
            _restore_other_matches(self.mgr, self.m, self.cross["snap"])
            self.cross["snap"] = None


def _restore_other_matches(mgr: Any, match: "Match",
                           snap: Dict[str, Any]) -> None:
    """Put the other matches back as `snap` (_snapshot_other_matches) holds
    them: a match made since goes, a deleted one returns, a changed one is
    rolled back in place (keeping its undo history); channel pointers too."""
    from logic import Match as _Match
    pre = snap["matches"]
    for mid in [mid for mid, m in mgr.matches.items()
                if m is not match and mid not in pre]:
        del mgr.matches[mid]
    for mid, state in pre.items():
        m = mgr.matches.get(mid)
        if m is None:
            m = snap["objs"].get(mid) or _Match.from_dict(copy.deepcopy(state))
            mgr.matches[mid] = m
            if not same_value(m.to_dict(include_history=False), state):
                _rollback_match(m, mgr, state)
        elif not same_value(m.to_dict(include_history=False), state):
            _rollback_match(m, mgr, state)
        if mid in snap["hist"]:
            m.history.rewind(snap["hist"][mid])
        if m.system_name in mgr.systems:
            mgr.apply_system_rules(m)
    mgr.active_by_channel.clear()
    mgr.active_by_channel.update(snap["active"])
    del mgr._event_posts[snap["event_posts"]:]


def _actor_alive(e: Any) -> bool:
    """Whether unit `e` (None: not in the match) is alive by the match's
    alive_condition, for L61's test of an acting unit lost mid-body."""
    if e is None:
        return False
    try:
        return bool(e.is_alive)
    except Exception:      # noqa: BLE001 - a broken condition: not judged
        return True


def _rollback_match(match: "Match", mgr: Any, pre_state: Dict[str, Any]) -> None:
    """Restore a Match in-place to the given pre-state dict. Used by
    the action runner when the body raises. We swap the live Match
    object's contents rather than replacing the manager's pointer
    because the action runner is deeply nested in coroutines that
    hold references to the original instance; rebinding the
    manager's entry would leave them pointing at the post-rollback
    state through stale aliases.

    Implementation: build a fresh Match from pre_state (which
    captures vars, entities, rules, etc.), then copy its __dict__
    entries back into the live match. Runtime-only state (_rng,
    _action_depth, _var_event_depth) is preserved on the live match
    — those are by-design transient and shouldn't be reset by an
    action rollback."""
    from logic import Match  # local import
    restored = Match.from_dict(pre_state)
    # Preserve ALL runtime-only fields the snapshot doesn't carry: they are
    # by-design transient and must NOT be reset by an action rollback, which
    # only restores SERIALIZED state. Critically, several of these track an
    # operation that is STILL IN FLIGHT around the rollback — e.g. the event
    # bus stack/depth when an action runs inside an emitted handler (resetting
    # it crashes the outer emit's cleanup with "pop from empty list"), or the
    # per-command summon budget (resetting it would refill it mid-command).
    # This list must stay in sync with the runtime (underscore) fields declared
    # on Match; from_dict gives them defaults, so anything omitted here would be
    # clobbered. Only SERIALIZED state should come from `restored`.
    preserved_attrs = (
        "_rng", "_rng_seed",
        # The RNG keeps its live seed and position (not undo state).
        "rng_seed", "rng_pos",
        # The command journal records the match from outside its state.
        "journal",
        "_var_event_depth", "_var_event_warned", "_var_event_warnings",
        "_hook_written", "_hook_root",
        "_status_event_depth", "_status_event_warned",
        "_damage_hook_depth", "_damage_hook_warned",
        "_grant_syncing", "_grant_dirty", "_grant_changes",
        "_supp_judging", "_supp_dirty", "_team_syncing", "_team_dirty",
        "_held_passive_cache",
        "_grant_warned",
        "_action_depth", "_runtime_buffer",
        # The mid-body choice queue + cursor must survive an action's
        # rollback-and-retry (the whole point of replay).
        "_choice_answers", "_choice_cursor", "_choice_private",
        "_choice_unasked",
        # In-flight operation guards/state that span a nested rollback.
        "_summon_count", "_death_processing", "_death_check_suppressed_ids",
        "_removals", "_emptied",
        "_dying_ids", "_death_recheck", "_death_depth", "_death_draining",
        "_death_check_deferred_ids", "_deleting_maps",
        "_death_hold_all", "_death_hold_targets", "_death_hold_queue",
        "_planned_ids",
        "_alive_eval_depth", "_vision_memo", "_looks_memo", "_spatial", "_log_txt", "_uflags", "_size_touch",
        "_gone_units", "_kill_hook_depth", "_kill_hook_warned",
        "_request_seq", "pending_requests", "held_commands",
        # Wall clock of the open reaction window (expiry; runtime).
        "_reaction_opened",
        # Event bus: the live emit stack/depth + warning latch. Resetting
        # these mid-emit corrupts the outer emit (the verified crash).
        "_event_depth", "_event_stack", "_event_warned", "_event_warnings",
        "event_handlers_run",
        # ATB latch (the one-time dormant-round warning).
        "_atb_round_warned",
        # The undo history. The pre-state is taken WITHOUT history, so
        # from_dict builds an empty one; copying that over wiped every
        # autosave AND manual save on each failed action.
        "history",
        # Serialized, but only `!system rename` changes it, and a rollback
        # (a `!batch strict` that renamed a system, then failed) must not
        # point the match back at a name that no longer exists.
        "system_name",
    )
    _check_rollback_fields(preserved_attrs)
    preserved = {a: getattr(match, a) for a in preserved_attrs
                 if hasattr(match, a)}
    live_units = dict(match.entities)
    live_maps = dict(match.maps)
    # Replace serialized state. We iterate a snapshot of restored's
    # __dict__ to avoid mutating-while-iterating shenanigans.
    for k, v in vars(restored).items():
        setattr(match, k, v)
    # Restore runtime-only state.
    for a, v in preserved.items():
        setattr(match, a, v)
    for a in _ROLLED_BACK_LISTS:
        setattr(match, a, list(pre_state.get(a) or []))
    # A unit or a map that stands on both sides keeps its OBJECT, holding
    # the restored state. A rollback can run in the middle of an engine
    # operation that goes on afterwards (damage_forecast or a failing
    # use_action inside a movement hook): its unit and map references used
    # to be left pointing at objects no longer in the match, so a walk's
    # remaining steps moved nothing while the reply counted them.
    for eid, fresh in list(match.entities.items()):
        kept = live_units.get(eid)
        if kept is not None and kept is not fresh:
            kept.__dict__.clear()
            kept.__dict__.update(fresh.__dict__)
            match.entities[eid] = kept
    for name, fresh_map in list(match.maps.items()):
        kept_map = live_maps.get(name)
        if kept_map is not None and kept_map is not fresh_map:
            kept_map.__dict__.clear()
            kept_map.__dict__.update(fresh_map.__dict__)
            match.maps[name] = kept_map
    # Re-parent entities so their _match backref points at the live
    # match instance (Match.from_dict set them to `restored`).
    for e in match.entities.values():
        e._match = match
    match._spatial.reset()


def _sync_dispatch(coro) -> None:
    """Synchronously drive a coroutine to completion. Used by the
    action runner's cmd() so a sync formula evaluator can dispatch
    an async command. Works by repeatedly calling .send(None) until
    the coroutine raises StopIteration. The dispatcher's awaits are
    all ctx.send() calls (which we control — _Ctx.send in the
    scenario harness is a coroutine that completes immediately), so
    this finishes in one trip in practice. For non-trivial async
    contexts (the real Discord client), this would need a different
    bridge — but inside an action body run from an already-async
    handler, we know the only awaits are the trivial ones the
    command surface generates."""
    try:
        while True:
            coro.send(None)
    except StopIteration:
        return


def _sync_dispatch_returning(coro) -> Any:
    """Same as _sync_dispatch but returns the coroutine's return
    value (carried in StopIteration.value). Used by use_action to
    propagate the (success, message) tuple back to the formula."""
    try:
        while True:
            coro.send(None)
    except StopIteration as stop:
        return stop.value
