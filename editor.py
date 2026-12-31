"""editor.py — editing one stored text (#735, `!edit`): which place the typed
words name, and the form a surface shows for it.

The places are the formula index's slots (§7.25), each with the writer that
stores through its owner's own path. A surface with `offer_editor(form)` shows
the text to change (a Discord form, the GUI's editor window) and saves by
running `form.save_args(<new text>)` as `!edit`, so access, the undo step and
the journal are a typed command's; elsewhere the reply is that command line.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

from formula import normalize_body_source

# Words typed for what a slot's label calls otherwise.
_KIND_WORDS = {"func": "function", "watch": "watcher", "tile_def": "tile",
               "gpassive": "global", "defpassive": "default"}
MODES = ("eval", "exec", "command", "table", "selector")


def shown_text(sl: Any) -> str:
    """A slot's text as an editor shows it: with real line breaks."""
    text = str(sl.text)
    return normalize_body_source(text) if sl.mode in ("eval", "exec") \
        and "\n" not in text else text


def stamp(text: str) -> str:
    """A short mark of a text: a save says which one it was opened on."""
    return hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:8]


def words_of(where: str) -> List[str]:
    """A slot label's words: "`hero` action `actions.slash` cost" ->
    hero, action, actions.slash, cost."""
    return where.replace("`", " ").split()


def _names(piece: str, words: List[str]) -> bool:
    """Whether the typed `piece` names one of a label's words: the word
    itself, or the last steps of its path; a piece of several steps may
    name several words (`hero.slash`), as the warnings write a var's place
    (`hero.actions.slash.body`, an action's label naming no `body`)."""
    if any(w == piece or w.endswith("." + piece) for w in words):
        return True
    head, dot, last = piece.rpartition(".")
    if dot and last == "body" and "action" in words and _names(head, words):
        return True
    steps = piece.split(".")
    return any(_names(".".join(steps[:i]), words)
               and _names(".".join(steps[i:]), words)
               for i in range(1, len(steps))) if all(steps) else False


def _kind_first(typed: List[str]) -> List[str]:
    """The typed words with the first one's kind as the labels write it
    (`func:dmg` -> `function:dmg`)."""
    if not typed:
        return []
    kind, colon, rest = typed[0].partition(":")
    return [_KIND_WORDS.get(kind, kind) + colon + rest] + list(typed[1:])


def find(slots: Iterable[Any], typed: List[str]) -> List[Any]:
    """The slots every typed word names, written as the label's own words
    where some are; one alone when the others only add a field to it (an
    action's body beside its cost and condition)."""
    pieces = _kind_first(typed)

    def named(p: str, ws: List[str]) -> bool:
        return _names(p, ws) or ":" in p and all(
            _names(x, ws) for x in p.split(":") if x)
    hits = [(sl, words_of(sl.where)) for sl in slots if sl.mode in MODES]
    hits = [(sl, ws) for sl, ws in hits if all(named(p, ws)
                                               for p in pieces)]
    hits = [h for h in hits if all(p in h[1] for p in pieces)] or hits
    for sl, ws in hits:
        if sum(1 for _s, o in hits if set(ws) == set(o)) == 1 and all(
                set(ws) <= set(o) for _s, o in hits):
            return [sl]
    return [sl for sl, _ws in hits]


def quoted(text: str) -> str:
    """`text` as one typed word: in quotes, its line breaks as `\\n`."""
    return '"' + (text.replace("\\", "\\\\").replace('"', '\\"')
                  .replace("\n", "\\n")) + '"'


class EditForm:
    """One text open for editing. `title` names the place, `args` are
    `!edit`'s words for it, `text` what the editor shows, `problem` why the
    last save was refused ("" when it is freshly opened)."""

    def __init__(self, title: str, args: List[str], text: str, was: str,
                 problem: str = ""):
        self.title, self.args, self.text = title, list(args), text
        self.was, self.problem = was, problem

    def save_args(self, text: str) -> List[str]:
        """The `!edit` arguments that store `text` here."""
        text = text.replace("\r\n", "\n").rstrip("\n")
        return self.args + [f"was={self.was}", f"text={text}"]

    def line(self) -> str:
        """The command that stores the text, ready to change."""
        return "!edit " + " ".join(
            [a if re.fullmatch(r"[^\s\"'\\#$]+", a) else quoted(a)
             for a in self.args] + [f"was={self.was}",
                                    f"text={quoted(self.text)}"])


def parse(args: List[str]) -> Tuple[List[str], Dict[str, str],
                                    Optional[str]]:
    """`!edit`'s words: (the place's, the options, the new text or None).
    Everything from `text=` on is the text."""
    place: List[str] = []
    opts: Dict[str, str] = {}
    for i, a in enumerate(args):
        key, eq, val = a.partition("=")
        if eq and key.lower() == "text":
            rest = [val] if val else []
            return place, opts, " ".join(rest + list(args[i + 1:]))
        if eq and key.lower() in ("system", "template", "was"):
            opts[key.lower()] = val
        else:
            place.append(a)
    return place, opts, None
