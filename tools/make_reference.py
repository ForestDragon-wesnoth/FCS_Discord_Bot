"""The reference pages in docs/help/, written from the texts `!help` prints
(#700): every command, every gamerule and every formula function.

    python tools/make_reference.py            write the pages
    python tools/make_reference.py --check    say which are out of date

The texts live in the code (a command's usage and description, a rule's
`desc` in RULES_REGISTRY, a function's docstring); the pages are never edited
by hand. run_scenarios.py fails a full run while one is out of date.
"""
import os
import re
import sys
from typing import Dict, List

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import vtt_commands                                         # noqa: E402
from formula import (                                       # noqa: E402
    DATA_FORMS, data_form_note, function_reference)
from logic import DEFAULT_SYSTEM_SETTINGS, RULES_REGISTRY   # noqa: E402

PAGES_DIR = os.path.join(ROOT, "docs", "help")
MADE_BY = ("<!-- Written by tools/make_reference.py from the bot's own help "
           "texts. Edit those, then run the script. -->")
_CODE_SPAN = re.compile(r"(`+)(.+?)\1", re.S)


def _md(text: str) -> str:
    """A help text as Markdown: outside code spans, the characters Markdown
    or HTML would swallow (`<eid>`, a lone `*`) are escaped."""
    out, at = [], 0
    for span in _CODE_SPAN.finditer(text):
        out.append(_plain(text[at:span.start()]))
        out.append(span.group(0))
        at = span.end()
    return "".join(out + [_plain(text[at:])]).replace("\n", "  \n").strip()


def _plain(text: str) -> str:
    text = text.replace("&", "&amp;").replace("<", "&lt;")
    # Discord's own marks stay marks: **bold**.
    return re.sub(r"(?<!\*)\*(?!\*)", r"\\*", re.sub(
        r"(?<!\w)_|_(?!\w)", r"\\_", text))


def _code(text: str) -> str:
    """A code span, whatever backticks the text holds."""
    fence = "`"
    while fence in text:
        fence += "`"
    pad = " " if text[:1] == "`" or text[-1:] == "`" else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def _index(names: List[str]) -> str:
    """Links to the page's headings (GitHub's own anchors)."""
    return " · ".join(
        f"[{n}](#{re.sub(r'[^a-z0-9 _-]', '', n.lower()).replace(' ', '-')})"
        for n in names)


def commands_page() -> str:
    helps = vtt_commands.registry._help
    roots = sorted(vtt_commands.registry._handlers)
    out = [MADE_BY, "# Commands", "",
           f"{len(roots)} commands, as `!help <command>` describes them. In a "
           f"usage, `<x>` is a word you fill in, `[...]` may be left out, "
           f"`|` separates alternatives and `...` means any number more.",
           "", _index([f"!{r}" for r in roots]), ""]
    for root in roots:
        meta = helps.get(root, {})
        out += [f"## !{root}", "", _code(meta.get("usage") or f"!{root}"), ""]
        if meta.get("desc"):
            out += [_md(meta["desc"]), ""]
        subs = meta.get("subs") or {}
        for _name, sub in sorted(subs.items()):
            out.append(f"- {_code(sub['usage'])}"
                       + (f"  \n  {_md(sub['desc'])}" if sub.get("desc")
                          else ""))
        if subs:
            out.append("")
    return "\n".join(out).rstrip() + "\n"


def gamerules_page() -> str:
    names = sorted(RULES_REGISTRY)
    out = [MADE_BY, "# Gamerules", "",
           f"{len(names)} rules, as `!help rule <rule>` describes them. "
           f"`!system set <system> <rule> <value>` changes one for a game "
           f"system.", ""]
    for name in names:
        out += [f"### {name}", "",
                f"Allowed: {_md(vtt_commands.rule_allowed(name))}  ",
                f"Default: {_code(repr(DEFAULT_SYSTEM_SETTINGS.get(name)))}",
                "", _md(RULES_REGISTRY[name].get("desc", ""))]
        out += [""] + [f"{_md(line)}\n" for line in
                       vtt_commands.rule_notes(name)]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).rstrip() + "\n"


def functions_page() -> str:
    ref = function_reference()
    out = [MADE_BY, "# Formula functions", "",
           f"{len(ref)} functions, as `!help function <name>` describes "
           f"them.", "",
           "## Reading and writing data", "",
           "These need no function (`!help function zone` shows one).", "",
           _md(data_form_note("zone")), ""]
    for form, text in DATA_FORMS.values():
        out += [f"### {_code(form)}", "", _md(text), ""]
    out += ["## Functions", ""]
    for name in sorted(ref, key=str.lower):
        out += [f"### {name}", "", _code(ref[name]["signature"]), "",
                f"*{_plain(vtt_commands.function_notes(ref[name]))}.*  "
                .replace("`$()`", "$()"),
                _md(vtt_commands._func_doc_body(ref[name])), ""]
    return "\n".join(out).rstrip() + "\n"


def pages() -> Dict[str, str]:
    """File name -> text of every page."""
    return {"commands.md": commands_page(), "gamerules.md": gamerules_page(),
            "functions.md": functions_page()}


def stale_pages() -> List[str]:
    """The pages that differ from what the code says now."""
    stale = []
    for name, text in pages().items():
        path = os.path.join(PAGES_DIR, name)
        try:
            with open(path, encoding="utf-8", newline="") as f:
                same = f.read().replace("\r\n", "\n") == text
        except OSError:
            same = False
        if not same:
            stale.append(f"docs/help/{name}")
    return stale


def main() -> int:
    if "--check" in sys.argv[1:]:
        stale = stale_pages()
        print(f"Out of date: {', '.join(stale)}. Run python "
              f"tools/make_reference.py." if stale else
              "The reference pages are up to date.")
        return 1 if stale else 0
    os.makedirs(PAGES_DIR, exist_ok=True)
    for name, text in pages().items():
        with open(os.path.join(PAGES_DIR, name), "w", encoding="utf-8",
                  newline="\n") as f:
            f.write(text)
        print(f"docs/help/{name}: {len(text):,} characters")
    return 0


if __name__ == "__main__":
    sys.exit(main())
