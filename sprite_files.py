"""sprite_files.py — `!sprite` (#698): which pictures a server has, and which
the game's data asks for.

A picture is a PNG in the server's own sprites folder or the shared one, named
by its path without `.png` (its key). Data asks for one under the keys the
renderer reads (`sprite`, `sprites`, `sprite_variants`, `corpse_sprite`,
`corpse_sprites`, an overlay, a map's background) and in the picture rules.
A key no file answers draws the glyph; nothing said so before.
"""
from __future__ import annotations

import difflib
import os
from typing import Any, Dict, Iterator, List, Optional, Tuple

import formula_index
from logic import by_name
from sprite_render import _PIL_OK as PIL_OK
from sprite_render import SPRITES_DIR_DEFAULT, SpriteLoader

# The folder every server's pictures fall back on (gui.py takes another).
SHARED_DIR = SPRITES_DIR_DEFAULT
_LOADERS: Dict[Tuple[str, Optional[str]], SpriteLoader] = {}

RULES = ("fallback_sprite", "corpse_default_sprite", "background_sprite",
         "fog_sprite", "void_sprite")
_ONE = ("sprite", "corpse_sprite")
_MANY = ("sprites", "corpse_sprites")
_PNG = b"\x89PNG\r\n\x1a\n"

Want = Tuple[str, str]          # where, the key asked for


def loader_of(mgr: Any = None) -> SpriteLoader:
    """The server's pictures: its own folder, then the shared one."""
    from storage import storage_of
    key, st = getattr(mgr, "guild_key", None), storage_of(mgr)
    own = st.sprites_dir(key) if st is not None and key else None
    if (SHARED_DIR, own) not in _LOADERS:
        _LOADERS[SHARED_DIR, own] = SpriteLoader(SHARED_DIR, first=own)
    return _LOADERS[SHARED_DIR, own]


def files(loader: SpriteLoader) -> Dict[str, bool]:
    """Every picture by its key: whether it is the server's own (which
    hides a shared one of the same key)."""
    out: Dict[str, bool] = {}
    for folder in loader.folders:
        own = folder != loader.folder
        for at, dirs, names in os.walk(folder):
            if at == folder and "fonts" in dirs:
                dirs.remove("fonts")
            for n in names:
                stem, ext = os.path.splitext(n)
                if ext.lower() == ".png":
                    key = os.path.relpath(os.path.join(at, stem), folder)
                    out.setdefault(key.replace(os.sep, "/"), own)
    return out


def path_of(loader: SpriteLoader, key: Any) -> Optional[str]:
    """The file a key draws, None when there is none."""
    for folder in loader.folders:
        path = loader._safe_path(key, folder)
        if path and os.path.isfile(path):
            return path
    return None


def problem(loader: SpriteLoader, key: str) -> Optional[str]:
    """Why `key` draws no picture, None when it does."""
    path = path_of(loader, key)
    if path is None:
        ext = os.path.splitext(key.strip())[1].lower()
        return ("only .png files are read"
                if ext in (".jpg", ".jpeg", ".gif", ".webp", ".bmp")
                else "no such file")
    try:
        with open(path, "rb") as f:
            return None if f.read(8) == _PNG else "the file is no PNG"
    except OSError as e:
        return f"the file can't be read ({e.strerror})"


def closest(key: str, known: Dict[str, bool]) -> List[str]:
    """The pictures whose names look like `key`."""
    key = os.path.splitext(key.strip())[0]
    known = {k: v for k, v in known.items() if k != key}
    low = {k.lower(): k for k in known}
    tails = {k.lower().rsplit("/", 1)[-1]: k for k in known}
    hit = low.get(key.lower()) or tails.get(key.lower())
    if hit:
        return [hit]
    return [low[h] for h in difflib.get_close_matches(
        key.lower(), list(low), n=2, cutoff=0.7)]


# -- what the data asks for --------------------------------------------------

def in_data(where: str, node: Any, overlays: str = "",
            path: Tuple[str, ...] = ()) -> Iterator[Want]:
    """The keys a data tree asks for; `overlays` is the var whose entries
    are overlays (a text there is a key)."""
    if isinstance(node, list):
        for i, v in enumerate(node):
            yield from in_data(where, v, overlays, path + (str(i),))
        return
    if not isinstance(node, dict):
        return

    def at(*more: str) -> str:
        return f"{where} `{'.'.join(path + more)}`"
    for k, v in node.items():
        ks = str(k)
        if ks in _ONE and isinstance(v, str):
            if v.strip():
                yield at(ks), v
        elif ks == "sprite_variants" and isinstance(v, (list, dict)):
            for key in v:
                if isinstance(key, str) and key.strip():
                    yield at(ks), key
        elif (ks in _MANY or (overlays and ks == overlays and not path)) \
                and isinstance(v, dict):
            for name, key in v.items():
                if isinstance(key, str) and key.strip():
                    yield at(ks, str(name)), key
                else:
                    yield from in_data(where, key, "", path + (ks, str(name)))
        else:
            yield from in_data(where, v, "", path + (ks,))


def _libraries(statuses: Dict[str, Any], tiles: Dict[str, Any],
               zones: Dict[str, Any]) -> Iterator[Want]:
    for noun, lib in (("status", statuses), ("tile template", tiles),
                      ("zone definition", zones)):
        for name, d in by_name(lib.items()):
            yield from in_data(f"{noun} `{name}`", getattr(d, "data", d))


def _rules(value: Any) -> Iterator[Want]:
    for rule in RULES:
        key = value(rule)
        if isinstance(key, str) and key.strip():
            yield f"rule `{rule}`", key


def wanted_by_match(m: Any) -> Iterator[Want]:
    """Every picture the match's data asks for, with its place."""
    overlays = str(m.rules.get("overlay_var", "overlays")) or "overlays"
    background = str(m.rules.get("map_background_var", "background"))
    for where, data in formula_index.match_data_stores(m):
        if where.startswith("zone "):
            continue                        # read whole below
        yield from in_data(where, data, overlays)
    for eid, e in by_name(m.entities.items()):
        yield from in_data(f"`{eid}` status", e.status or {})
    for mp in m.maps.values():
        key = mp.vars.get(background)
        if isinstance(key, str) and key.strip():
            yield f"map `{mp.name}` background", key
        for name, z in by_name(mp.zones.items()):
            yield from in_data(f"zone `{name}`", z)
    yield from _libraries(m.status_definitions, m.tile_templates,
                          m.zone_definitions)
    yield from _rules(m.rules.get)


def wanted_by_system(mgr: Any, s: Any) -> Iterator[Want]:
    """Every picture the system's rules and libraries ask for."""
    yield from _libraries(*(mgr.system_library(s, lib) for lib in (
        "status_definitions", "tile_templates", "zone_definitions")))
    yield from _rules(lambda rule: mgr.system_value(s, rule))


def missing(loader: SpriteLoader, wants: Iterator[Want]
            ) -> List[Tuple[str, str, List[str], List[str]]]:
    """(key, why it draws nothing, the closest pictures, the places asking
    for it) of every key that draws nothing, by name."""
    places: Dict[str, List[str]] = {}
    why: Dict[str, Optional[str]] = {}
    for where, key in wants:
        if key not in why:
            why[key] = problem(loader, key)
        if why[key] is not None:
            places.setdefault(key, []).append(where)
    known = files(loader) if places else {}
    return [(key, str(why[key]), closest(key, known), at)
            for key, at in by_name(places.items())]


def missing_lines(found: List[Tuple[str, str, List[str], List[str]]],
                  most: int = 6) -> List[str]:
    """One line per missing picture for a reader."""
    out = []
    for key, why, near, at in found:
        more = f" and {len(at) - most} more" if len(at) > most else ""
        said = "" if why == "no such file" else f" ({why})"
        out.append(f"`{key}`{said}: " + ", ".join(at[:most]) + more
                   + (". Closest: " + ", ".join(f"`{k}`" for k in near)
                      if near else "") + ".")
    return out
