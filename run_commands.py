"""run_commands.py — random commands made from the commands' own usage.

The scenarios type what somebody thought of. This script takes every usage
string the bot shows in `!help`, picks one of its forms at random and fills
its slots: names that exist on the board (units, body parts, zones, maps,
templates, vars), names that don't, clear words (`-`, `none`), empty texts,
huge and negative numbers, broken formulas. It types a few hundred of them on
a crowded board (a dragon with parts, a worm, a horse with riders and a map
inside it, auras, granting zones, actions, macros, libraries, two linked
matches) under some random gamerules, and checks after each one:
  - the bot didn't crash, and no Python message reached the reply;
  - a command that answers ❌ left every match, system, template and prefab
    as it was;
  - the match survives being written to JSON and read back;
  - `!undo command 1` gives back the state from before the command;
  - it took less than 8 seconds;
  - the bot's own indexes agree with the board (FCS_SPATIAL_CHECK=1).

It reads no reply for sense, and it leaves out the commands that touch files
or the whole server (run_disk.py has those) and the ones that only run
others (`!batch`, `!dry`, `!run`, ...).

Usage:
    python run_commands.py                 # 72 boards, about a minute
    python run_commands.py --boards 400    # a longer search
    python run_commands.py --seed 7        # other commands
    python run_commands.py --only zone     # only `!zone ...`
    python run_commands.py 17 --seed 7 -v  # board 17 again, every command
    python run_commands.py -j 2            # worker processes

What happens on a board follows from the seed and its number, so a finding
comes back with `python run_commands.py <board> --seed <seed>` (and the same
`--only` / `--commands`).

Exit code: 0 clean, 1 with findings.
"""
from __future__ import annotations
import argparse
import asyncio
import concurrent.futures
import contextlib
import io
import json
import os
import random
import re
import secrets
import signal
import sys
import time
import traceback
from typing import Any, Dict, List, Optional, Tuple

os.environ.setdefault("FCS_SPATIAL_CHECK", "1")

import completion
import journal
import logic
import run_scenarios
import logic
import vtt_commands
from logic import Match, Refusal, Workspaces

BOARDS = 72
COMMANDS = 120                 # typed on each board
SECONDS = 8                    # a command may take
RULE_SHARE = 0.35              # of RULES are set on a board
UNDO_SHARE = 0.35              # of the commands that changed the match
READ_BACK_EVERY = 5            # commands: the JSON round trip

# Roots left out: they touch files or the server, or only run other commands.
SKIP_ROOTS = {"as", "owner", "run", "store", "server", "batch", "dry",
              "simulate", "again"}
SKIP_SUBS = {("match", "remove"), ("match", "replay"), ("match", "rerun"),
             ("match", "restore"), ("system", "default"),
             ("history", "import"), ("system", "import"),
             ("system", "export"), ("match", "journal"),
             ("history", "export")}
# Roots whose commands are no undo step of the match, a step of another
# kind (a turn), or one that takes the place of the step before it (a retry:
# an undo goes back before the command it ran again).
NO_UNDO = {"turn", "undo", "retry", "history", "match", "system", "defvar",
           "defpassive", "gclamp", "log"}

BOARD = r'''
match new d D 12 12
match new g Game 20 20
match use d
match link g
match use g
match link d
system set default transform_rider_mismatch_mode eject
system set default map_resize_shrink_mode kill
system set default map_void_occupied_mode kill
system set default map_delete_mode kill
<rules>
ent add dragon Dragon 30 4 4 10 footprint_w=2 footprint_h=2 team=red
part add dragon head Head 10 10
part add head fang Fang 3 3
part add dragon tail Tail 10 10
part region tail back
part add dragon claw Claw 8 8
part locate claw 7 4
ent add worm Worm 20 4 10 8 team=blue
part segment worm s1 S1 5 5
part segment worm s2 S2 5 5
ent add horse Horse 30 10 4 9 footprint_w=2 footprint_h=2 team=red
ent set_var horse slots {"back": {"capacity": 2, "region": "center"}, "bag": {"capacity": 3}, "drive": {"controls_movement": true, "region": "front"}}
ent add hero Hero 12 13 13 7 team=red
ent add squire Squire 12 14 13 7 team=red
ent add imp Imp 10 15 13 6 team=blue
ent add rat Rat 3 16 13 5 team=blue
ent add gob Gob 4 12 10 5 team=blue
ent add dead Dead 5 15 15 4 team=blue
map new in 6 6
map attach in horse
ent add mole Mole 5 2 2 3 map=in team=blue
mount hero horse drive
mount squire horse bag
mount rat horse back
ent kill dead
ent add cart Cart 5 2 17 map=main footprint_w=2
ent set_var cart slots {"box": {"capacity": 2}, "seat": {"capacity": 2, "region": "front"}}
ent set_var cart __mount_on_vehicle_death keep
ent add boy Boy 6 3 13 2 map=main team=red
ent add girl Girl 6 4 13 2 map=main team=blue
mount boy cart box
mount girl cart seat
ent kill cart
zone new z map=main
zone fill z rect 9 7 12 9
zone new aura map=main
zone anchor aura imp 1
zone new daura map=main
zone anchor daura head 1
status def burn
status def curse
zone grant z curse level=1
status apply gob burn level=2 duration=3
status apply imp burn level=1 duration=1
tile def new lava
tile hook 12 11 on_enter "1" map=main
template save gob goblin
template save horse steed
template save dragon wyrm
ent set_var gob inv.axe.dmg 3
template save gob axe path=inv.axe
ent transform imp mole old
ent group add grp gob imp
prefab save camp 11 9 16 15 map=main
ent set_var imp actions.strike.target entity
ent set_var imp actions.strike.body "deal_damage(target, 6)\npush_entity(target, 'up', 1)"
ent set_var imp actions.blow.target entity_list
ent set_var imp actions.blow.body "for t in target:\n  deal_damage(t, 60)\nmove_step(self, 'up')"
ent set_var imp actions.dash.target location
ent set_var imp actions.dash.body "move_entity(self, target)"
ent set_var imp actions.late.target entity_list
ent set_var imp actions.late.deaths end
ent set_var imp actions.late.body "for t in target:\n  deal_damage(t, 60)\nmove_step(self, 'up')"
ent set_var tail actions.slap.target entity
ent set_var tail actions.slap.body "deal_damage(target, 1)"
turn next
turn next
gpassive add gp on_var_written "None" target=mana
passive add gob pp on_turn_start "None"
team set red gold 5
team passive add red tp on_turn_start "None"
macro set mac "ent hp gob 4\nlet x = 3"
table def loot "a,b:2,@gem"
table def gem "ruby,opal"
func def dbl x "x * 2"
ent set_var gob inv.axe.formulas {"swing": "dbl(entity[self].hp) + bonus", "drop": {"params": "n=1", "body": "table_roll('loot')"}}
ent set_var imp actions.use.target entity
ent set_var imp actions.use.body "say(eval_at(target, 'inv.axe.swing', bonus=1))"
template save gob brute definitions=all
template import keen {"kind": "partial", "path": "inv.axe", "max_layers": 2, "data": {"dmg": {"__add": 2}, "note": {"__append": "!"}, "fx": {"__set": {"a": 1}}}}
template import elite {"kind": "partial", "data": {"hp": {"__mul": 2}, "max_hp": {"__mul": 2}, "inv": {"axe": {"__template_layers": ["keen"]}}}}
template give axe hero inv.axe
template give keen hero inv.axe add
template spawn goblin 2 9 map=main layers=elite
alias def hurt "ent damage"
watch add w "entity[gob].hp < 2" "say('low')"
watch add w2 "zone[pit].heat > 3" "team[red].gold += zone[pit].heat\nmap[main].alarm = 1"
selector def reds team=red
match var set a.b 5
map var set wind 3 map=main
damage step add arm side=defender "step_reduce(1)"
healing step add bless side=giver "None"
zone def new fire
zone def data fire heat 3
zone new pit def=fire map=main
zone fill pit rect 2 14 3 15
zone color pit red
zone glyph pit f
zone tags pit hot
tile def data lava color red
tile place lava 17 17 map=main
tile set 18 18 heat 3 map=main
schedule turn gob 2 "say('x')"
remind 3 hey
history save alpha
system new kid parent=default
system status def default frost
system zone new default ice
system tile new default mud
system macro set default sm "ent hp gob 3"
system table def default st "a,b"
system func def default zap x "x"
system alias def default zed "ent hp"
system tags add default hot "warm"
system labels set default mana Mana
system schema set default mana int
player new Ana
player set Ana wins 2
player set me kit.potions 1
player set me notes mine
ent group set grp ammo 6
ent group set grp modifiers.aim {"path": "atk", "value": 2}
ent group passive add grp gpx on_damage_taken "var_add('group:grp', 'ammo', -1)"
ent group add mob gob rat hero
ent set_var gob actions.hit.body "deal_damage(target, 2)"
ent set_var gob actions.hit.target entity
ent set_var gob actions.hit.tags ["melee"]
ent set_var gob actions.hit.cooldown 1
ent group set mob action_changes.fire {"filter": "melee", "add_tags": ["fire"], "mul": {"cooldown": 2}}
ent share hp gob rat
ent set_var hero mana 4
ent share mana hero squire
status def oiled action_changes={"o":{"filter":"melee","set":{"cooldown":0},"add":{"range":1}}}
status apply gob oiled
team set red action_changes.r {"add_tags": ["red"], "set": {"note": "r"}}
system rule new default edge int default=3 min=0 max=9
system rule new default swing formula default="n + 1" params=n
system rule new default motto text default=forward
system set default edge 5
system data set default armor.plate 7
system data set default armor.leather 3
system data private default armor.plate on
ent set_var imp actions.calc.body "entity[self].t = rule_get('edge') + rule_eval('swing', n=2) + system_data('armor.leather')"
map effect add dusk tint color=#0000ff strength=0.3 map=main
map follow hero
gpassive add gtell on_entity_despawned "emit('gone', {}, match='d')"
macro set mch "let k = 2" "ent hp gob $k"
gpassive add pts on_death "var_add('player:Ana', 'kills', 1)"
gpassive add hits on_damage_taken "var_add('player:me', 'kit.hits', 1)"
turn next
ent hp gob 3
'''

RULES: List[Tuple[str, List[str]]] = [
    ("arrival_fires_enter_hooks", ["true"]),
    ("turn_mode", ["team", "atb"]),
    ("death_result", ["delete"]),
    ("segment_death_mode", ["solid", "cascade", "split"]),
    ("segment_removal_mode", ["cascade", "split", "death"]),
    ("spawn_block_mode", ["refuse", "nearest"]),
    ("mount_on_vehicle_death", ["keep", "kill"]),
    ("mount_on_wreck", ["free"]),
    ("anchored_zone_on_anchor_loss", ["suspend", "freeze"]),
    ("turnorder_change_policy", ["deferred"]),
    ("part_damage_to_main_percent_default", ["100"]),
    ("map_vehicle_death_map", ["wreck", "destroy"]),
    ("transform_hp_mode", ["full", "keep"]),
    ("revive_blocked_mode", ["nearest"]),
    ("zone_status_grant_bodies", ["all"]),
    ("side_auto_end", ["true"]),
    ("damage_line_grouping", ["per_action"]),
    ("segment_follow_mode", ["path"]),
    ("initiative_reroll_each_round", ["true"]),
    ("parts_turn_with_body", ["false"]),
    ("riders_turn_with_mount", ["false"]),
    ("destroyed_parts_act", ["true"]),
]

NUMBERS = ["0", "1", "2", "3", "5", "-1", "10", "17", "2.5", "+3", "-3",
           "999999999"]
FORMULAS = ['"True"', '"None"', '"1 +"', '"entity[gob].hp"', '"[1,2]"', "-",
            "`entity[gob].hp + 1`", "```py\nlen('a b')\n```",
            '"zone[pit].heat += rule.edge"', '"team[red].gold -= 1"',
            '"tile[2, 2, main].oil = 1"', '"status[imp].burn.level -= 1"']
TEXTS = ['""', '" "', '"é🜁"', r'"a\nb"', "-", "none", "clear", "default",
         "on", "off", "yes", "no", "all", "x", "red", "#ff0000", '"a b"',
         "'[[0,0],[1,0]]'", "'{\"a\": 1}'", '{"a": [1, 2]}', "5", "cw",
         "left", "up", "team=red", "tag:hot", "full", "confirm", "list",
         "(3,4)", "3,4"] + FORMULAS
UNITS = ["gob", "imp", "dragon", "head", "horse", "hero", "worm", "s1",
         "claw", "dead", "boy", "girl", "cart", "self", "current", "nobody"]
# Keys for a `[key=value ...]` slot: the engine's own names (some a command
# must refuse), paths and plain words.
FREE_KEYS = ["x", "y", "name", "hp", "max_hp", "initiative", "team", "tags",
             "size_num", "size_total", "footprint_w", "footprint_h", "facing",
             "map", "slots", "actions", "status", "glyph", "color", "block",
             "grants", "expires_in", "a", "a.b", "a..b", "hp.b", "note",
             "gold", "__template", "__part_region", "_template", "class",
             "cells", "set.hp", "set.x", "owner", "level", "duration"]
NEW_NAMES = ["nu1", "nu2", "gob", "z", "fire", "lava", "burn"]
_NUMBER_SLOT = re.compile(
    r"(x|y|n|w|h|dx|dy|x1|x2|y1|y2|radius|r|count|level|amount|index|turns"
    r"|delay|hp|maxhp|value|priority|weight)")
_FORMULA_SLOT = re.compile(r"formula|cond|body|expr")
# What a Python error looks like when it reaches a reply unhandled.
_PYTHON_ERROR = re.compile(
    r"object has no attribute|NoneType|not subscriptable|unhashable"
    r"|unexpected keyword|positional argument")

Finding = Tuple[int, str, str]


class TookTooLong(BaseException):
    """The time limit of a command. A BaseException: the bot's own handlers
    let it through."""


@contextlib.contextmanager
def _time_limit(seconds: int):
    """Raises TookTooLong after `seconds` (where the system has alarms)."""
    if not hasattr(signal, "setitimer"):
        yield
        return

    def late(*_args) -> None:
        raise TookTooLong()
    old = signal.signal(signal.SIGALRM, late)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


def usage_forms(only: Optional[str]) -> List[Tuple[str, tuple]]:
    """(root, grammar node) of every usage form the bot shows."""
    out: List[Tuple[str, tuple]] = []
    for root, meta in vtt_commands.registry._help.items():
        if root in SKIP_ROOTS or (only and root != only):
            continue
        usages = [meta.get("usage") or ""] + [
            s.get("usage") or "" for s in (meta.get("subs") or {}).values()]
        for usage in usages:
            for tail in completion._usage_tails(usage, root):
                out.append((root, completion._parse_seq(tail, False)))
    return out


PLAYERS = "the player data"


def picture(mgr: Any) -> Dict[str, str]:
    """What a refused command must leave alone, in pieces."""
    out = {f"match `{mid}`": logic.state_text(
        m.to_dict(include_history=False)) for mid, m in mgr.matches.items()}
    out["the systems"] = json.dumps(
        {k: s.to_dict() for k, s in mgr.systems.items()}, default=str)
    out["the templates"] = json.dumps(mgr.templates, default=str)
    out["the prefabs"] = json.dumps(mgr.prefabs, default=str)
    out[PLAYERS] = json.dumps(mgr.player_data, default=str)
    return out


def _difference(a: Any, b: Any) -> str:
    """Where two JSON values part, `before | after`."""
    path: List[str] = []
    while isinstance(a, dict) and isinstance(b, dict):
        key = next((k for k in list(a) + [k for k in b if k not in a]
                    if a.get(k) != b.get(k) or (k in a) != (k in b)), None)
        if key is None:
            return "only the order differs"
        path.append(str(key))
        if key not in a or key not in b:
            return f"{'.'.join(path)}: only {'before' if key in a else 'after'}"
        a, b = a[key], b[key]
    return f"{'.'.join(path)}: {str(a)[:120]} | {str(b)[:120]}"


# Reasons after ` # ` (#722), typed on some of the lines.
REASONS = (" # fell in a pit", " # the ogre's \"turn\" ; $id", " # # `x` {")


class Board:
    """One board and the commands typed on it."""

    def __init__(self, num: int, seed: int, commands: int,
                 only: Optional[str], verbose: bool) -> None:
        self.num, self.commands, self.verbose = num, commands, verbose
        self.rnd = random.Random(f"{seed}/{num}")
        self.forms = usage_forms(only)
        self.workspaces = Workspaces()
        self.workspaces.storage = None
        self.ctx = run_scenarios._Ctx()
        self.ctx.restart_workspaces = lambda: None
        self.found: List[Finding] = []
        self.lines: List[str] = []
        self.typed = self.refused = 0

    @property
    def mgr(self) -> Any:
        return self.workspaces.get(self.ctx.guild_key)

    def match(self) -> Any:
        mgr = self.mgr
        return mgr.matches.get(mgr.active_by_channel.get(self.ctx.channel_key))

    def report(self, at: str, what: str) -> None:
        self.found.append((self.num, at.replace("\n", "\\n")[:200], what))

    async def run(self, line: str) -> List[Any]:
        self.ctx.out = []
        try:
            words = vtt_commands.split_command_line(line[1:])
        except ValueError:
            return [Refusal("❌ unbalanced quotes")]
        with contextlib.redirect_stdout(io.StringIO()):
            await vtt_commands.registry.run(words[0], words[1:], self.ctx,
                                            self.mgr)
        return list(self.ctx.out)

    async def set_up(self) -> None:
        rules = [f"system set default {key} {self.rnd.choice(values)}"
                 for key, values in RULES if self.rnd.random() < RULE_SHARE]
        for line in BOARD.replace("<rules>", "\n".join(rules)).split("\n"):
            if not line.strip():
                continue
            for reply in await self.run("!" + line):
                if "💥" in reply:
                    self.report(line, f"set-up: {reply[:200]}")

    # --- One command from the usage grammar ---------------------------------

    def _fill(self, slot: str, root: str, sub: Optional[str],
              binds: Dict[str, str]) -> str:
        """A word for a slot: mostly one that exists, sometimes nonsense."""
        rnd = self.rnd
        try:
            names = sorted(completion._slot_names(slot, root, sub, binds, "",
                                                  self.mgr, self.ctx))
        except logic.VTTError:
            names = []
        q, low = rnd.random(), slot.lower()
        if names and q < 0.72:
            return rnd.choice(names).rstrip(".")
        if slot in completion._ENTITY_SLOTS and q < 0.9:
            return rnd.choice(UNITS)
        if _NUMBER_SLOT.fullmatch(low) and q < 0.92:
            return rnd.choice(NUMBERS)
        if "new" in low:
            return rnd.choice(NEW_NAMES)
        if _FORMULA_SLOT.search(low):
            return rnd.choice(FORMULAS)
        return rnd.choice(TEXTS if q < 0.96 else NUMBERS)

    def _derive(self, node: tuple, out: List[str], root: str,
                binds: Dict[str, str]) -> None:
        rnd, kind = self.rnd, node[0]
        if kind == "lit":
            out.append(node[1] + (rnd.choice(["grp", "x", "3"])
                                  if node[1].endswith(":") else ""))
        elif kind == "slot":
            if ">=<" in node[1]:            # `<field>=<value>`
                out.append(self._pair())
                return
            word = self._fill(node[1], root, out[0].lower() if out else None,
                              binds)
            binds.setdefault(node[1], word.strip('"'))
            if node[1] == "y" and out and rnd.random() < 0.15 \
                    and re.fullmatch(r"-?\d+", out[-1]) \
                    and re.fullmatch(r"-?\d+", word):
                word = f"({out.pop()},{word})"      # a cell as one word
            out.append(word)
        elif kind == "seq":
            for sub in node[1]:
                self._derive(sub, out, root, binds)
        elif kind == "alt":
            self._derive(rnd.choice(node[1]), out, root, binds)
        elif kind == "opt":
            if rnd.random() < 0.5:
                self._derive(node[1], out, root, binds)
        elif kind == "star":
            for _ in range(rnd.choice([1, 1, 1, 2])):
                self._derive(node[1], out, root, binds)
        elif kind == "keys":
            for key in node[1]:
                if key == "key":            # `[key=value ...]`: any word
                    if rnd.random() < 0.6:
                        out += [self._pair()
                                for _ in range(rnd.choice([1, 1, 2, 3]))]
                    continue
                if rnd.random() >= 0.35 or not re.fullmatch(r"\w+", key):
                    continue
                fixed = completion._option_words(root, key)
                out.append(f"{key}=" + rnd.choice(
                    fixed if fixed and rnd.random() < 0.8
                    else NUMBERS + TEXTS))

    def _pair(self) -> str:
        """A `key=value` word of a command that takes any key."""
        return (self.rnd.choice(FREE_KEYS) + "="
                + self.rnd.choice(NUMBERS + TEXTS + UNITS))

    def command(self) -> str:
        while True:
            root, node = self.rnd.choice(self.forms)
            words: List[str] = []
            self._derive(node, words, root, {})
            if words and (root, words[0]) in SKIP_SUBS:
                continue
            line = f"!{root} " + " ".join(words)
            if self.rnd.random() < 0.05:
                line += self.rnd.choice(REASONS)
            if "999999999" in line and self.rnd.random() < 0.7:
                continue
            return line

    # --- The checks ---------------------------------------------------------

    async def play(self) -> None:
        token_hex = secrets.token_hex
        ids = random.Random(f"{self.rnd.random()}")
        secrets.token_hex = lambda n=16: ids.randbytes(n).hex()
        try:
            await self.set_up()
            line = ""
            for n in range(1, self.commands + 1):
                if self.match() is None:
                    break
                # A refusal asking which map it means gets its answer.
                line = (line + " map=main" if any(
                    "add `map=<name>`" in reply for reply in self.ctx.out)
                    and "map=" not in line else self.command())
                try:
                    with _time_limit(SECONDS):
                        await self._step(line, n)
                except TookTooLong:
                    self.report(line, f"took more than {SECONDS} seconds")
                    break           # it stopped anywhere: a broken board
                except Exception:
                    self.report(line, "raised: " + traceback.format_exc(
                        limit=-3)[-600:])
        finally:
            secrets.token_hex = token_hex

    async def _step(self, line: str, n: int) -> None:
        mgr = self.mgr
        before = picture(mgr)
        replies = await self.run(line)
        self.typed += 1
        text = "\n".join(replies)
        if self.verbose:
            self.lines.append(f"[{self.num}] {line}\n    "
                              + text.replace("\n", "\n    "))
        for ln in text.split("\n"):
            if "💥" in ln or "CRASHED (" in ln or (
                    _PYTHON_ERROR.search(ln)
                    # (A formula's own mistake, as a tryout reports it.)
                    and not re.search(r"Runtime error: unsupported operand",
                                      ln)):
                self.report(line, ln[:200])
                break
        after = picture(self.mgr)
        changed = [k for k in {**before, **after}
                   if before.get(k) != after.get(k)]
        if replies and isinstance(replies[0], Refusal):
            self.refused += 1
            for what in changed[:1]:
                self.report(line, f"answered ❌ and changed {what}: "
                            + _difference(json.loads(before.get(what, "{}")),
                                          json.loads(after.get(what, "{}")))
                            + f"\n      ({replies[0][:120]})")
        elif self.rnd.random() < UNDO_SHARE:
            await self._undo(line, before, after)
        if n % READ_BACK_EVERY == 0:
            self._read_back(line)

    async def _undo(self, line: str, before: Dict[str, str],
                    after: Dict[str, str]) -> None:
        """Undoes the command and compares with the state before it."""
        m = self.match()
        key = f"match `{m.id}`" if m is not None else ""
        if line[1:].split(" ", 1)[0] in NO_UNDO or key not in before:
            return

        def kept(pic: Dict[str, str]) -> Dict[str, Any]:
            out = {k: v for k, v in json.loads(pic.get(key, "{}")).items()
                   if k not in journal.HASH_IGNORED}
            # A player's own notes are no step of the match (#710).
            out[PLAYERS] = {
                uid: {k: v for k, v in rec["data"].items() if k != "notes"}
                for uid, rec in json.loads(pic[PLAYERS]).items()}
            return out
        want = kept(before)
        if kept(after) == want:
            return
        await self.run("!undo command 1 confirm")
        got = kept(picture(self.mgr))
        if got != want:
            self.report(line, "`!undo command 1` gives another state than "
                              "before it: " + _difference(want, got))

    def _read_back(self, line: str) -> None:
        """Every match written to JSON and read back is the same match."""
        for mid, m in self.mgr.matches.items():
            state = json.loads(json.dumps(m.to_dict(include_history=False)))
            again = Match.from_dict(json.loads(json.dumps(state)))
            back = json.loads(json.dumps(again.to_dict(include_history=False)))
            if back != state:
                self.report(line, f"match `{mid}` read back from JSON "
                                  f"differs: {_difference(state, back)}")


def _play(num: int, seed: int, commands: int, only: Optional[str],
          verbose: bool) -> Tuple[List[Finding], int, int, List[str]]:
    # A try-out plays as long as it may.
    logic.RULE_CEILINGS["tryout_seconds"] = SECONDS // 2
    board = Board(num, seed, commands, only, verbose)
    asyncio.run(board.play())
    return board.found, board.typed, board.refused, board.lines


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Random commands made from the commands' own usage.")
    ap.add_argument("numbers", nargs="*", type=int,
                    help="board numbers (default: 1 to --boards)")
    ap.add_argument("--seed", type=int, default=1,
                    help="picks the rules and the commands")
    ap.add_argument("--boards", type=int, default=BOARDS, metavar="N",
                    help=f"how many boards (default {BOARDS})")
    ap.add_argument("--commands", type=int, default=COMMANDS, metavar="N",
                    help=f"commands on each board (default {COMMANDS})")
    ap.add_argument("--only", metavar="ROOT",
                    help="only the commands of one root (`zone`)")
    ap.add_argument("-v", "--verbose", action="store_true",
                    help="print every command and its reply")
    ap.add_argument("-j", "--jobs", type=int,
                    default=min(8, os.cpu_count() or 1),
                    help="worker processes")
    args = ap.parse_args()
    if args.only and not usage_forms(args.only):
        print(f"No command `!{args.only}` to make commands of.")
        return 1
    numbers = args.numbers or list(range(1, args.boards + 1))
    k = len(numbers)
    rest = ([args.seed] * k, [args.commands] * k, [args.only] * k,
            [args.verbose] * k)
    start = time.time()
    if args.jobs <= 1 or k == 1:
        results = list(map(_play, numbers, *rest))
    else:
        with concurrent.futures.ProcessPoolExecutor(args.jobs) as pool:
            results = list(pool.map(_play, numbers, *rest))
    findings = [f for found, _t, _r, _l in results for f in found]
    for _found, _typed, _refused, lines in results:
        for ln in lines:
            print(ln)
    for num, at, what in findings:
        print(f"[{num}] {at}\n      {what}")
    print(f"{k} board(s), seed {args.seed}: "
          f"{sum(t for _f, t, _r, _l in results)} commands, "
          f"{sum(r for _f, _t, r, _l in results)} refused, "
          f"{time.time() - start:.0f} s; {len(findings)} finding(s).")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
