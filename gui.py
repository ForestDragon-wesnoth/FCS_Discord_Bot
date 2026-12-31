## gui.py (graphics surface: sprite rendering for the VTT)
#
# A desktop window that runs the SAME commands as cli.py but renders the
# match graphically (sprites) instead of as ASCII. It consumes the engine's
# pixel-agnostic render_scene() model and draws it with Pillow onto a tkinter
# canvas; the engine never loads an image.
#
# Deliberately split so the rendering logic is testable without a display:
#   - SpriteLoader : PNG-only, path-traversal-safe sprite cache (pure stdlib+PIL)
#   - SceneRenderer: render_scene() model -> a Pillow Image (pure PIL)
#   - GuiApp       : the tkinter window (command entry + canvas) — thin glue,
#                    tkinter imported lazily so the testable pieces load on a
#                    headless box.
#
# Scope: static sprites only (no animation), command input only (no mouse
# select/drag). The input box has shell-style editing: Tab completion
# (completion.py, shared with the CLI), Up/Down history on its first / last
# line, Ctrl+R reverse search, Esc to clear it and Ctrl+L to clear the log. The canvas pans and zooms locally (see GuiApp); Discord renders
# the same model to an image attachment via sprite_render (scene_for_png +
# render_scene_png).
from __future__ import annotations

import asyncio
from typing import Optional, Dict, Any, Tuple, List

# The sprite loading + scene-to-image rendering live in sprite_render.py so the
# Discord image surface can reuse them without depending on tkinter. gui.py is
# the tkinter glue around them.
from sprite_render import (
    _PIL_OK, SceneRenderer, SPRITES_DIR_DEFAULT, fit_cell_size, ruler_margin,
    scene_dims,
)

import sprite_files
from logic import LOCAL_WORKSPACE, is_refusal
from storage import open_workspaces, load_local_settings, local_persistence_note
from vtt_commands import (registry, _view_pov, split_command_line,
                          message_commands)
from completion import (apply_completion, format_candidates, picked_option,
                        by_name)


# ----------------------------------------------------------------------------
# The tkinter window (thin glue). Imported lazily so the above is usable
# (and testable) without tkinter / a display.
# ----------------------------------------------------------------------------
class GuiCtx:
    """ReplyContext for the GUI: same wiring as CLICtx but `send` routes to
    the on-screen log, and choices use a tkinter dialog."""
    channel_key = "GUI"
    supports_color = False      # graphics surface; ANSI not used
    viewport_capable = False    # v1 renders the whole map
    cli_mutable = True
    auto_approve = True

    def __init__(self, app: "GuiApp"):
        self.app = app
        self.user_id = "gui"
        self.user_name = "gui"

    async def send(self, message: str):
        if is_refusal(message):
            self.refused = str(message)     # what an editor window shows
        self.app.log(message)

    async def post_picture(self, img, name: str, text: str) -> None:
        """`!sprite show`: the picture in a window of its own."""
        await self.send(text)
        self.app.show_picture(img, name)

    async def post_text_file(self, head: str, name: str, text: str) -> None:
        """A long text asked for whole: a window that can save it."""
        await self.send(f"{head} in a window of its own (`{name}`).")
        TextWindow(self.app, head, name, text)

    async def offer_editor(self, form) -> None:
        """#735: the text in an editor window; its Save runs `!edit`."""
        self.app.open_editor(form)

    async def post_to_channel(self, channel_key: str, text: str):
        """A post to another channel (a reaction window shown to a team's
        channel, R5): shown here with the channel it went to."""
        await self.send(f"📨 to `{channel_key}`:\n{text}")

    def show_scene_view(self, pov, hidden=None, coords=None,
                        legend=None, mp=None) -> None:
        """A `!map` with its own view options (`as=`, `full`, `hide=`,
        `coords=`, `legend=`, a map): the canvas draws that view until the
        next command, as the ASCII reply does."""
        self.app._view = {"pov": pov, "hidden": hidden, "coords": coords,
                          "legend": legend,
                          "map": mp.name if mp is not None else None}

    async def post_scene_image(self, m, pov, highlights=None, hidden=None,
                               coords=None, legend=None, mp=None) -> str:
        """`!map image` (or a plain `!map` in image render mode): the
        canvas is the image here, so draw that view on it until the next
        command."""
        self.show_scene_view(pov, hidden, coords, legend, mp)
        if highlights:
            self.app._preview = highlights
        return ("🖼 Drawn on the canvas — "
                + (f"`{pov}`'s view." if pov is not None else "everything."))

    def show_past_match(self, m) -> None:
        """`!at`: the view just drawn is that match state's; the canvas
        draws it until the next command."""
        self.app._past = m

    def show_preview(self, highlights, mp=None) -> None:
        """`!map preview` hook: draw these highlight squares on the canvas
        (over units, on map `mp`) until the next command runs."""
        self.app._preview = highlights
        self.app._preview_map = mp.name if mp is not None else None

    async def offer_suggestions(self, question, name, choices):
        """W20: a near-miss name's corrected commands, asked in a dialog;
        the one picked runs after this command, as if typed."""
        labels = [label for label, _a in choices]
        ans = await self.prompt_choice(question, labels + ["no"], None, None)
        for label, args in choices:
            if ans == label:
                self.queued = (name, args)

    async def prompt_choice(self, prompt, options, lo, hi, need=None):
        from tkinter import simpledialog
        if need is not None and need.kind in ("many", "split"):
            return ask_choice_form(self.app.root, need)
        if need is not None and need.problem:
            prompt = f"{need.problem}.\n{prompt}"
        if options is not None:
            shown = "\n".join(f"{i + 1}) {o}" for i, o in enumerate(options))
            ans = simpledialog.askstring(
                "Choose", f"{prompt}\n{shown}\n(value or number; blank=cancel)")
        else:
            ans = simpledialog.askstring(
                "Choose", f"{prompt}\n(number {lo}-{hi}; blank=cancel)")
        if not ans:
            return None
        ans = ans.strip()
        return picked_option(ans, options) if options is not None else ans


def ask_choice_form(root, need) -> Optional[str]:
    """The dialog of a choice of several (#692) or of an amount to share
    out (#719): a tick box per option, or a number box where an option takes
    an amount or may be picked again; a line says how much is given and OK
    works once it fits. The answer as an `answer=` word holds it, None when
    cancelled."""
    import tkinter as tk
    from tkinter import simpledialog
    amounts = need.kind == "split" or need.repeat
    names = [str(o) for o in need.options]

    class _Form(simpledialog.Dialog):
        def body(self, master):
            tk.Label(master, text=need.prompt, wraplength=420,
                     justify="left").pack(anchor="w")
            # Many options scroll.
            box = tk.Canvas(master, highlightthickness=0, width=360,
                            height=min(360, 28 * len(names) + 4))
            rows = tk.Frame(box)
            bar = tk.Scrollbar(master, orient="vertical", command=box.yview)
            box.configure(yscrollcommand=bar.set)
            box.create_window((0, 0), window=rows, anchor="nw")
            rows.bind("<Configure>", lambda _e: box.configure(
                scrollregion=box.bbox("all")))
            self.vars = []
            for i, name in enumerate(names):
                top = need.each_max[i] if need.each_max else None
                if amounts:
                    v = tk.StringVar(value="0")
                    tk.Label(rows, text=name + (
                        f" (at most {top})" if top is not None else "")
                        ).grid(row=i, column=0, sticky="w", padx=4)
                    tk.Spinbox(rows, from_=0, width=6, textvariable=v,
                               to=need.count if top is None
                               else min(top, need.count)
                               ).grid(row=i, column=1, padx=4)
                else:
                    v = tk.BooleanVar(value=False)
                    tk.Checkbutton(rows, text=name, variable=v).grid(
                        row=i, column=0, sticky="w")
                v.trace_add("write", lambda *_a: self.check())
                self.vars.append(v)
            box.pack(side="left", fill="both", expand=True)
            if len(names) > 12:
                bar.pack(side="right", fill="y")
            return None

        def buttonbox(self):
            self.said = tk.Label(self, wraplength=420, justify="left")
            self.said.pack(anchor="w", padx=6)
            line = tk.Frame(self)
            self.ok_button = tk.Button(line, text="OK", width=10,
                                       command=self.ok)
            self.ok_button.pack(side="left", padx=5, pady=5)
            tk.Button(line, text="Cancel", width=10,
                      command=self.cancel).pack(side="left", padx=5)
            line.pack()
            self.bind("<Return>", self.ok)
            self.bind("<Escape>", self.cancel)
            self.check()

        def answer(self):
            """The answer as filled in; ValueError says what is wrong."""
            if not amounts:
                got = [need.options[i] for i, v in enumerate(self.vars)
                       if v.get()]
                return need.read(got)
            nums = []
            for name, v in zip(names, self.vars):
                text = v.get().strip() or "0"
                if not text.isdecimal():
                    raise ValueError(f"`{name}` needs a whole number")
                nums.append(int(text))
            return need.read_amounts(nums)

        def check(self):
            if not hasattr(self, "said"):
                return
            try:
                self.answer()
                why = ""
            except ValueError as ex:
                why = str(ex)
            self.said.configure(text=(why or need.how_many()) + ".")
            self.ok_button.configure(state="disabled" if why else "normal")

        def validate(self):
            try:
                self.result = need.text(self.answer())
                return True
            except ValueError:
                return False

    return _Form(root, "Choose").result


class EditorWindow:
    """#735: one stored text in a window of its own (`!edit`), beside the
    map while the game goes on. Save runs `!edit <place> was=... text=...`
    as a typed command; a refused save leaves the window open with the
    reason under the text."""

    def __init__(self, app: "GuiApp", form):
        tk = app.tk
        self.app, self.form = app, form
        self.top = top = tk.Toplevel(app.root)
        top.title(form.title.replace("`", ""))
        self.said = tk.Label(top, wraplength=620, justify="left", fg="#b00")
        line = tk.Frame(top)
        tk.Button(line, text="Save", width=10, command=self.save
                  ).pack(side="left", padx=5, pady=5)
        tk.Button(line, text="Cancel", width=10, command=self.close
                  ).pack(side="left", padx=5)
        line.pack(side="bottom")
        self.said.pack(side="bottom", anchor="w", padx=6)
        bar = tk.Scrollbar(top)
        bar.pack(side="right", fill="y")
        self.text = tk.Text(top, width=80, height=20, undo=True,
                            font="TkFixedFont", yscrollcommand=bar.set)
        self.text.pack(side="left", fill="both", expand=True)
        bar.configure(command=self.text.yview)
        self.text.insert("1.0", form.text)
        self.text.edit_reset()
        self.text.bind("<Control-s>", lambda _e: self.save() or "break")
        top.bind("<Escape>", lambda _e: self.close())
        top.protocol("WM_DELETE_WINDOW", self.close)
        self.text.focus_set()

    def save(self) -> None:
        text = self.text.get("1.0", "end-1c")
        why = self.app.save_editor(self, text)
        if not why:
            return self.close()
        # (The log holds both versions of a text changed meanwhile in full.)
        why = "\n".join(ln for ln in why.split("\n") if ln != "```")
        self.said.configure(text=why if len(why) <= 600 else
                            why[:600] + " ... (in full in the log)")

    def close(self) -> None:
        self.app.editors.pop(self.key(), None)
        self.top.destroy()

    def key(self) -> tuple:
        return tuple(self.form.args)


class TextWindow:
    """A long text (`!system info <system> full`) in a window of its own:
    "Save as..." writes it to a file, Enter in the field at the top goes to
    the next line holding the words typed there."""

    def __init__(self, app: "GuiApp", head: str, name: str, body: str):
        tk = app.tk
        self.name, self.body, self.at = name, body, -1
        self.top = top = tk.Toplevel(app.root)
        top.title(name)
        line = tk.Frame(top)
        line.pack(side="top", fill="x")
        tk.Label(line, text=head).pack(side="left", padx=6, pady=4)
        tk.Button(line, text="Save as...", command=self.save
                  ).pack(side="right", padx=6)
        self.words = tk.Entry(line, width=24)
        self.words.pack(side="right", padx=4)
        tk.Label(line, text="Find:").pack(side="right")
        bar = tk.Scrollbar(top)
        bar.pack(side="right", fill="y")
        self.text = tk.Text(top, width=100, height=34, wrap="word",
                            yscrollcommand=bar.set)
        self.text.pack(side="left", fill="both", expand=True)
        bar.configure(command=self.text.yview)
        self.text.insert("1.0", body)
        self.text.configure(state="disabled")
        self.text.tag_configure("found", background="#ffe08a")
        self.words.bind("<Return>", lambda _e: self.find())
        top.bind("<Control-f>", lambda _e: self.words.focus_set())
        top.bind("<Escape>", lambda _e: top.destroy())

    def find(self) -> None:
        """Mark the next line holding the words, from the top again past the
        last one. (Tk's own search crashes on a text with emoji.)"""
        words = self.words.get().lower()
        self.text.tag_remove("found", "1.0", "end")
        hits = [i for i, line in enumerate(self.body.split("\n"))
                if words and words in line.lower()]
        self.at = next((i for i in hits if i > self.at),
                       hits[0] if hits else -1)
        if hits:
            self.text.tag_add("found", f"{self.at + 1}.0",
                              f"{self.at + 1}.end")
            self.text.see(f"{self.at + 1}.0")

    def save(self) -> None:
        from tkinter import filedialog, messagebox
        path = filedialog.asksaveasfilename(
            parent=self.top, initialfile=self.name, defaultextension=".txt")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.body + "\n")
        except OSError as ex:
            messagebox.showerror(self.name, f"Not saved: {ex}",
                                 parent=self.top)


class MapView:
    """A canvas that draws a match's scene, with a camera of its own: PAN
    (scrollbars, left-drag, arrow keys) and ZOOM (mouse wheel; Ctrl +/- once
    `bind_keys` ran). It never touches the engine's per-channel viewport.
    `redraw` draws again after a zoom."""

    ZOOM_MIN = 0.1
    ZOOM_MAX = 4.0
    ZOOM_STEP = 1.25
    # Longest side of the rendered canvas, in pixels. The image is
    # cols*cell x rows*cell RGBA, so without a cap a 40x40 map at the default
    # 100 px cells and 4x zoom is 16000x16000 (~1 GB) and hangs the window.
    # Zooming past the cap does nothing; the readout shows the real zoom.
    MAX_CANVAS_PX = 8000

    def __init__(self, tk, parent, redraw, width: int = 800,
                 height: int = 420):
        self.redraw = redraw
        self.zoom: Optional[float] = 1.0    # None = the map fits the window
        self.shown_zoom = 1.0
        self._photo = None      # kept from Tk's GC
        self._followed = None   # where the followed unit was last drawn
        self.frame = tk.Frame(parent)
        cv = self.canvas = tk.Canvas(self.frame, width=width, height=height,
                                     bg="#141418", highlightthickness=0)
        vbar = tk.Scrollbar(self.frame, orient="vertical", command=cv.yview)
        hbar = tk.Scrollbar(self.frame, orient="horizontal", command=cv.xview)
        cv.configure(yscrollcommand=vbar.set, xscrollcommand=hbar.set)
        vbar.pack(side="right", fill="y")
        hbar.pack(side="bottom", fill="x")
        cv.pack(side="left", fill="both", expand=True)
        cv.bind("<ButtonPress-1>", lambda e: cv.scan_mark(e.x, e.y))
        cv.bind("<B1-Motion>", lambda e: cv.scan_dragto(e.x, e.y, gain=1))
        # Mouse wheel: Windows / Mac <MouseWheel>; Linux Button-4 / 5.
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            cv.bind(ev, self._on_wheel)
        # Arrow keys, while the canvas has the focus.
        cv.bind("<Up>", lambda e: cv.yview_scroll(-1, "units"))
        cv.bind("<Down>", lambda e: cv.yview_scroll(1, "units"))
        cv.bind("<Left>", lambda e: cv.xview_scroll(-1, "units"))
        cv.bind("<Right>", lambda e: cv.xview_scroll(1, "units"))

    def bind_keys(self, window) -> None:
        window.bind("<Control-plus>", lambda e: self.zoom_by(self.ZOOM_STEP))
        window.bind("<Control-equal>", lambda e: self.zoom_by(self.ZOOM_STEP))
        window.bind("<Control-minus>",
                    lambda e: self.zoom_by(1 / self.ZOOM_STEP))

    def zoom_by(self, factor: float) -> None:
        now = self.zoom if self.zoom is not None else self.shown_zoom
        self.zoom = max(self.ZOOM_MIN, min(self.ZOOM_MAX, now * factor))
        self.redraw()

    def _on_wheel(self, event) -> None:
        # Normalize across platforms: <MouseWheel>.delta (±120 steps) on
        # Windows/Mac, Button-4 (up) / Button-5 (down) on Linux.
        up = getattr(event, "delta", 0) > 0 or getattr(event, "num", 0) == 4
        self.zoom_by(self.ZOOM_STEP if up else 1 / self.ZOOM_STEP)

    def clear(self) -> None:
        self.canvas.delete("all")

    def draw(self, m, scene, loader, follow=None) -> None:
        """Draw `scene` of match `m`. `follow` = (what, box, margin): the
        body the camera follows (`!map follow`), scrolled into sight when it
        stands somewhere new, so a map dragged by hand stays where it was
        put until that unit moves."""
        try:
            base = max(1, int(m.rules.get("sprite_cell_size", 100)))
        except (TypeError, ValueError):
            base = 100
        if self.zoom is None:
            cols, rows = scene_dims(scene)
            cell = max(1, min(self.canvas.winfo_width() // cols,
                              self.canvas.winfo_height() // rows,
                              int(base * self.ZOOM_MAX)))
        else:
            cell = int(base * self.zoom)
        fit = fit_cell_size(scene, cell, self.MAX_CANVAS_PX)
        self.shown_zoom = fit / base
        if self.zoom is not None:
            if fit < cell:
                # The pixel cap bit: pin the zoom to what was rendered, so
                # further zoom-in stops instead of silently piling up a
                # factor.
                self.zoom = fit / base
            self.shown_zoom = self.zoom
        img = SceneRenderer(loader, fit).render(scene)
        from PIL import ImageTk
        self._photo = ImageTk.PhotoImage(img)
        self.canvas.config(scrollregion=(0, 0, img.width, img.height))
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self._photo)
        if follow is not None and not scene.get("blank"):
            self._keep_in_sight(follow, scene, fit, img.width, img.height)

    def _keep_in_sight(self, follow, scene, cell: int, width: int,
                       height: int) -> None:
        what, box, margin = follow
        if self._followed == (what, box):
            return
        self._followed = (what, box)
        left = top = 0
        if scene.get("coords"):
            left = ruler_margin(cell, int(scene.get("grid_height", 1)))
            top = ruler_margin(cell, 1)
        for i, size, off, at, seen, move in (
                (0, width, left, self.canvas.canvasx(0),
                 self.canvas.winfo_width(), self.canvas.xview_moveto),
                (1, height, top, self.canvas.canvasy(0),
                 self.canvas.winfo_height(), self.canvas.yview_moveto)):
            low = off + (box[i] - 1) * cell
            high = low + box[i + 2] * cell
            if low - at < margin * cell or at + seen - high < margin * cell:
                move(max(0.0, (low + high) / 2 - seen / 2) / max(1, size))


class TeamWindow:
    """One team's view of the active match in a window of its own (#725),
    for a TV or a shared screen: that team's scene (fog, hidden layers,
    coordinates), redrawn after each command. It has no input line and no
    log, so nothing a host reads reaches it. It starts fitted to its size
    (F), zooms on its own, and F11 fills the screen."""

    def __init__(self, app: "GuiApp", team: str):
        self.app, self.team = app, team
        tk = app.tk
        top = self.top = tk.Toplevel(app.root)
        self.map = MapView(tk, top, self.redraw)
        self.map.zoom = None
        self.map.frame.pack(fill="both", expand=True)
        self.map.bind_keys(top)
        self.map.canvas.focus_set()
        self._waiting = None
        self._full = False
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.bind("<F11>", lambda _e: self._fill(not self._full))
        top.bind("<Escape>", lambda _e: self._fill(False))
        top.bind("f", self._fit)
        top.bind("F", self._fit)
        self.map.canvas.bind("<Configure>", self._resized)
        top.update_idletasks()
        self.redraw()

    def _fill(self, on: bool) -> None:
        self._full = on
        self.top.attributes("-fullscreen", on)

    def _fit(self, _event=None) -> None:
        self.map.zoom = None
        self.redraw()

    def _resized(self, _event=None) -> None:
        # A drag of the window's edge sends many of these: one redraw after
        # the last.
        if self.map.zoom is not None:
            return
        if self._waiting is not None:
            self.top.after_cancel(self._waiting)
        self._waiting = self.top.after(120, self._refit)

    def _refit(self) -> None:
        self._waiting = None
        self.redraw()

    def close(self) -> None:
        self.app.team_windows.pop(self.team, None)
        if self._waiting is not None:
            self.top.after_cancel(self._waiting)
        self.top.destroy()

    def redraw(self) -> None:
        m = self.app._active_match()
        if m is None:
            self.top.title(f"{self.team}: no match")
            return self.map.clear()
        ck = self.app.ctx.channel_key
        e = m.followed_unit(ck, self.team)
        mp = m.maps[e.map] if e is not None and e.map in m.maps \
            and m.map_seen_by(m.maps[e.map], self.team) \
            else m.followed_map(self.team)
        try:
            scene = self.app.scene(m, mp, self.team, host=False)
            self.map.draw(m, scene, self.app.loader,
                          self.app.follow(m, mp, self.team))
        except Exception as ex:
            self.app.log(f"⚠️ render error ({self.team}'s window): {ex}")
        label = m.map_label(mp, self.team).replace("`", "")
        self.top.title(f"{m.name}: {self.team}"
                       + (f" · {label}" if len(m.maps) > 1 else ""))


def match_teams(m) -> List[str]:
    """Every team a unit, team data or a colour of match `m` names."""
    if m is None:
        return []
    tv = str(m.rules.get("team_var", "team"))
    return by_name({str(e.vars[tv]) for e in m.entities.values()
                    if e.vars.get(tv) is not None}
                   | {str(t) for t in m.team_data}
                   | {str(t) for t in m.team_colors})


class GuiApp:
    """The window: a command Entry + an output log + a MapView that redraws
    the active match's render_scene after every command."""

    def __init__(self, sprites_dir: str = SPRITES_DIR_DEFAULT):
        if not _PIL_OK:
            raise RuntimeError(
                "The GUI surface needs Pillow: pip install Pillow")
        import tkinter as tk  # lazy: needs a display
        self.tk = tk
        # The local workspace, persisted to data/local/ like the CLI's when
        # local_settings.json turns match persistence on.
        local = load_local_settings()
        self._persist_note = local_persistence_note(local)
        if self._persist_note:
            print(self._persist_note)
        self.workspaces = open_workspaces(persist=local["match_persistence"])
        self.mgr = self.workspaces.get(LOCAL_WORKSPACE)
        # The window holds this manager for its whole session: it never
        # leaves memory while idle (#197).
        self.workspaces.unload_guards.append(
            lambda mgr: "the GUI shows it" if mgr is self.mgr else None)
        self.ctx = GuiCtx(self)
        self.editors = {}     # `!edit` windows open, by the text's place
        self.team_windows: Dict[str, TeamWindow] = {}
        # The folder `!sprite` reads too.
        sprite_files.SHARED_DIR = sprites_dir
        self.loader = sprite_files.loader_of(self.mgr)
        self._preview = None  # highlight squares from `!map preview`
        self._preview_map = None  # ... and the map they are on
        self._view = None     # a `!map` / `!map image` view, until the next command
        self._past = None     # the match state an `!at` map drew, likewise
        self.loop = asyncio.new_event_loop()

        self.root = tk.Tk()
        self.root.title("FCS VTT — graphics")

        # A small toolbar (zoom buttons + readout) above the canvas.
        bar = tk.Frame(self.root, bg="#0e0e12")
        bar.pack(side="top", fill="x")
        tk.Button(bar, text="–", width=2,
                  command=lambda: self.board.zoom_by(
                      1 / MapView.ZOOM_STEP)).pack(side="left")
        tk.Button(bar, text="+", width=2,
                  command=lambda: self.board.zoom_by(
                      MapView.ZOOM_STEP)).pack(side="left")
        tk.Button(bar, text="Reset", command=self._zoom_reset).pack(side="left")
        # A window with one team's view (#725): the match's teams, listed
        # when the menu opens.
        teams = tk.Menubutton(bar, text="Players' window ▾", relief="raised")
        self.team_menu = tk.Menu(teams, tearoff=False,
                                 postcommand=self._fill_team_menu)
        teams.configure(menu=self.team_menu)
        teams.pack(side="left", padx=6)
        self.zoom_label = tk.Label(bar, text="100%", bg="#0e0e12", fg="#d0d0d0")
        self.zoom_label.pack(side="left", padx=6)
        tk.Label(bar, text="(drag to pan · wheel/Ctrl+wheel to zoom)",
                 bg="#0e0e12", fg="#707070").pack(side="left")
        # Map menu (whenever a match is shown, so the drawn map is always
        # named): picking another map shows it until the next turn change,
        # as a Discord board's map buttons do. Display state only; the
        # labels follow the view (an unseen map may show unnamed, a hidden
        # one isn't listed, a size shows only for a map the view has seen).
        from tkinter import ttk
        self._browse = None    # (match id, map name, turns_elapsed)
        self._map_choices: List[Any] = []
        self.map_box = tk.Frame(bar, bg="#0e0e12")
        tk.Label(self.map_box, text="Map:", bg="#0e0e12",
                 fg="#d0d0d0").pack(side="left")
        self.map_pick = ttk.Combobox(self.map_box, state="readonly", width=30)
        self.map_pick.pack(side="left")
        self.map_pick.bind("<<ComboboxSelected>>", self._on_map_pick)

        # ---- Widget creation ----
        # The map, the log and the input are panes of one vertical
        # PanedWindow: dragging the bar between two panes resizes them (the
        # log and the input keep their height when the window is resized;
        # the map takes or gives up the difference).
        panes = tk.PanedWindow(self.root, orient="vertical", sashwidth=6,
                               sashrelief="raised", bg="#2a2a32",
                               borderwidth=0, opaqueresize=True)
        self._panes = panes
        # The map.
        self.board = MapView(tk, panes, self._draw_again)
        self.board.bind_keys(self.root)

        # Output log: READ-ONLY (disabled except while we insert) so it can't
        # be mistaken for / typed into as the input box.
        self.log_widget = tk.Text(panes, height=6, bg="#0e0e12",
                                  fg="#d0d0d0", insertbackground="#d0d0d0",
                                  state="disabled")

        # Command input: a MULTI-LINE box so a pasted block of commands runs
        # line-by-line (like the CLI / a Discord !batch). Enter runs every
        # non-empty line in order; Shift+Enter inserts a literal newline.
        # Its pane also holds the Ctrl+R search bar while one is open.
        bottom = tk.Frame(panes, bg="#0e0e12")
        inbar = tk.Frame(bottom)
        tk.Button(inbar, text="Run", command=self._run_input).pack(side="right")
        self.entry = tk.Text(inbar, height=6, bg="#1a1a20", fg="#e0e0e0",
                             insertbackground="#e0e0e0", wrap="word")
        self.entry.pack(side="left", fill="both", expand=True)
        self.entry.bind("<Return>", self._on_enter)
        self.entry.bind("<Shift-Return>", lambda e: None)  # literal newline
        self.entry.bind("<Control-Return>", self._on_enter)
        self.entry.bind("<KP_Enter>", self._on_enter)
        # Shell-style editing (see the methods below).
        self.entry.bind("<Tab>", self._on_tab)
        self.entry.bind("<Up>", self._on_up)
        self.entry.bind("<Down>", self._on_down)
        self.entry.bind("<Escape>", self._on_escape)
        self.entry.bind("<Control-r>", self._search_start)
        self.entry.bind("<Control-R>", self._search_start)
        self.root.bind("<Control-l>", self._clear_log)
        self.root.bind("<Control-L>", self._clear_log)
        self.entry.focus_set()
        # Commands run this session, oldest first (consecutive repeats kept
        # once); _hist_pos is the entry shown while browsing (None = not
        # browsing) and _draft the unsent text browsing started from.
        self._history: List[str] = []
        self._hist_pos: Optional[int] = None
        self._draft = ""
        # (input text, cursor) after a Tab that added nothing: a second Tab
        # there lists the candidates.
        self._last_tab: Optional[Tuple[str, str]] = None

        # Ctrl+R reverse search: a bar above the input, shown while searching.
        self._search_bar = tk.Frame(bottom, bg="#0e0e12")
        self._search_label = tk.Label(self._search_bar, text="",
                                      bg="#0e0e12", fg="#a0a0a0", anchor="w")
        self._search_entry = tk.Entry(self._search_bar, bg="#1a1a20",
                                      fg="#e0e0e0", insertbackground="#e0e0e0")
        tk.Label(self._search_bar, text="(reverse-i-search)", bg="#0e0e12",
                 fg="#d0d0d0").pack(side="left")
        self._search_entry.pack(side="left")
        self._search_label.pack(side="left", fill="x", expand=True, padx=6)
        self._search_entry.bind("<KeyRelease>", self._search_update)
        self._search_entry.bind("<Control-r>", self._search_older)
        self._search_entry.bind("<Control-R>", self._search_older)
        self._search_entry.bind("<Return>", self._search_accept)
        self._search_entry.bind("<KP_Enter>", self._search_accept)
        self._search_entry.bind("<Escape>", self._search_cancel)
        # Clicking away takes the match shown, as Enter does.
        self._search_entry.bind("<FocusOut>", self._search_leave)
        self._search_idx: Optional[int] = None
        self._inbar = inbar

        # ---- Layout / resize priority ----
        # Map, log, input top to bottom; each pane keeps a minimum height so
        # a drag can't close it. On a window resize only the map stretches,
        # so the log and the input keep the height the user dragged them to.
        inbar.pack(side="bottom", fill="both", expand=True)
        panes.add(self.board.frame, minsize=60, stretch="always")
        panes.add(self.log_widget, minsize=40, stretch="never")
        panes.add(bottom, minsize=40, stretch="never")
        panes.pack(side="top", fill="both", expand=True)
        self.root.minsize(480, 300)

        self.log("FCS VTT graphics surface. Type !help (one command per line; "
                 "Enter runs all lines, Shift+Enter for a newline). Sprites "
                 f"from: {self.loader.folder}")
        self.log("Tab completes (twice lists the choices) · Up/Down recall "
                 "commands · Ctrl+R searches them · Esc clears the input · "
                 "Ctrl+L clears this log.")
        if self._persist_note:
            self.log(self._persist_note)

    def log(self, message: str):
        self.log_widget.config(state="normal")
        self.log_widget.insert("end", str(message) + "\n")
        self.log_widget.see("end")
        self.log_widget.config(state="disabled")

    def _clear_log(self, _event=None):
        self.log_widget.config(state="normal")
        self.log_widget.delete("1.0", "end")
        self.log_widget.config(state="disabled")
        return "break"

    # ---- shell-style input: completion, history, search -----------------
    def _set_input(self, text: str, cursor: str = "end-1c"):
        self.entry.delete("1.0", "end")
        self.entry.insert("1.0", text)
        self.entry.mark_set("insert", cursor)
        self.entry.see("insert")

    def _input_text(self) -> str:
        return self.entry.get("1.0", "end-1c")

    def _on_tab(self, _event=None):
        """Bash-style: complete the word before the cursor (on its line);
        when several candidates share nothing more, a second Tab lists them
        in the log."""
        before = self.entry.get("insert linestart", "insert")
        try:
            new, cands = apply_completion(before, self.mgr, self.ctx)
        except Exception as e:  # completion must never break the input box
            self.log(f"⚠️ completion error: {e}")
            return "break"
        if new != before:
            self.entry.delete("insert linestart", "insert")
            self.entry.insert("insert", new)
            self._last_tab = None
        elif cands:
            here = (self._input_text(), self.entry.index("insert"))
            if self._last_tab == here:
                self.log(format_candidates(cands))
                self._last_tab = None
            else:
                self._last_tab = here
                self.root.bell()
        else:
            self.root.bell()
        return "break"

    def _remember(self, block: str):
        block = block.strip()
        if block and (not self._history or self._history[-1] != block):
            self._history.append(block)
        self._hist_pos = None
        self._draft = ""

    def _display_lines(self, a: str, b: str) -> int:
        """Screen rows from index a to index b (a long line wraps)."""
        n = self.entry.count(a, b, "displaylines")
        return (n[0] if isinstance(n, tuple) else n) or 0

    def _on_up(self, _event=None):
        # Inside a multi-line block (or a line wrapped over several rows),
        # Up moves the cursor; on the first row it recalls the previous
        # command (cursor at the end of its first line, so another Up goes
        # further back).
        if self._display_lines("1.0", "insert") or not self._history:
            return None
        if self._hist_pos is None:
            self._draft = self._input_text()
            self._hist_pos = len(self._history)
        if self._hist_pos == 0:
            self.root.bell()
            return "break"
        self._hist_pos -= 1
        self._set_input(self._history[self._hist_pos], "1.end")
        return "break"

    def _on_down(self, _event=None):
        if (self._display_lines("insert", "end-1c")
                or self._hist_pos is None):
            return None
        self._hist_pos += 1
        if self._hist_pos >= len(self._history):
            self._hist_pos = None
            self._set_input(self._draft)
        else:
            self._set_input(self._history[self._hist_pos])
        return "break"

    def _on_escape(self, _event=None):
        self._set_input("")
        self._hist_pos = None
        self._draft = ""
        return "break"

    def _search_find(self, query: str, before: int) -> Optional[int]:
        q = query.lower()
        for i in range(min(before, len(self._history)) - 1, -1, -1):
            if q in self._history[i].lower():
                return i
        return None

    def _search_show(self):
        if self._search_idx is None:
            self._search_label.config(
                text="no match" if self._search_entry.get() else
                "type to search; Ctrl+R older · Enter takes it · Esc cancels")
            return
        self._set_input(self._history[self._search_idx])
        self._search_label.config(
            text=f"{len(self._history) - self._search_idx} back · Ctrl+R "
                 f"older · Enter takes it · Esc cancels")

    def _search_start(self, _event=None):
        if self._hist_pos is None:
            self._draft = self._input_text()
        self._search_entry.delete(0, "end")
        self._search_idx = None
        # Packed before the input row, so it takes its height first: the
        # input pane starts exactly as tall as the input row, and a bar
        # packed after it got no space and never showed (I1).
        self._search_bar.pack(side="top", fill="x", before=self._inbar)
        self._search_entry.focus_set()
        self._search_show()
        return "break"

    def _search_update(self, event=None):
        # Enter / Esc have their own handlers; Ctrl+<key> (Ctrl+R: older)
        # isn't typing.
        if event is not None and (
                event.keysym in ("Return", "KP_Enter", "Escape")
                or event.keysym.startswith("Control") or event.state & 0x4):
            return None
        q = self._search_entry.get()
        self._search_idx = (self._search_find(q, len(self._history))
                            if q else None)
        self._search_show()
        return None

    def _search_older(self, _event=None):
        q = self._search_entry.get()
        if q:
            start = (self._search_idx if self._search_idx is not None
                     else len(self._history))
            found = self._search_find(q, start)
            if found is None:
                self.root.bell()
            else:
                self._search_idx = found
            self._search_show()
        return "break"

    def _search_end(self):
        self._search_bar.pack_forget()
        self._search_idx = None
        self.entry.focus_set()

    def _search_accept(self, _event=None):
        if self._search_idx is None:
            self._set_input(self._draft)
        self._hist_pos = None
        self._search_end()
        self.entry.mark_set("insert", "end-1c")
        return "break"

    def _search_leave(self, _event=None):
        if self._search_bar.winfo_ismapped():
            self._hist_pos = None
            self._search_bar.pack_forget()
            self._search_idx = None
        return None

    def _search_cancel(self, _event=None):
        self._set_input(self._draft)
        self._hist_pos = None
        self._search_end()
        return "break"

    def _active_match(self):
        mid = self.mgr.active_by_channel.get(self.ctx.channel_key)
        return self.mgr.matches.get(mid) if mid else None

    def _zoom_reset(self):
        self.board.zoom = 1.0
        self._draw_again()

    # ---- the players' windows (#725) ---------------------------------------
    def _fill_team_menu(self) -> None:
        self.team_menu.delete(0, "end")
        teams = match_teams(self._active_match())
        for team in teams:
            self.team_menu.add_command(
                label=team, command=lambda t=team: self.open_team_window(t))
        if not teams:
            self.team_menu.add_command(label="(no team in this match)",
                                       state="disabled")

    def open_team_window(self, team: str) -> None:
        win = self.team_windows.get(team)
        if win is not None:
            win.top.lift()
            return
        self.team_windows[team] = TeamWindow(self, team)

    # ---- drawing -------------------------------------------------------------
    def _draw_again(self) -> None:
        """Redraw the main map (its own zoom, view or map changed)."""
        try:
            self.redraw()
        except Exception as e:
            self.log(f"⚠️ render error: {e}")

    def redraw_all(self) -> None:
        """After a command: the main map and every players' window."""
        self._draw_again()
        for win in list(self.team_windows.values()):
            win.redraw()

    @staticmethod
    def scene(m, mp, pov, host: bool, **options) -> Dict[str, Any]:
        """The scene of map `mp` as team `pov` sees it (None = all of it)."""
        # A redraw is a read: its formulas may not write (L70).
        from formula import READ_ONLY_EVAL
        from logic import CURRENT_WORKSPACE, VAR_READER, VarReader
        options.setdefault("legend", bool(getattr(m, "map_legend_enabled",
                                                  False)))
        rtoken = READ_ONLY_EVAL.set("map")
        # What it shows may follow the server's player data or templates.
        wtoken = CURRENT_WORKSPACE.set(self.mgr)
        # Under a team's view a private var (a unit's `legend` label) stays
        # unread, as in the `!map` reply.
        vtoken = VAR_READER.set(VarReader(team=pov, host=host)
                                if pov is not None else None)
        try:
            return m.render_scene(pov_team=pov, mp=mp, **options)
        finally:
            VAR_READER.reset(vtoken)
            CURRENT_WORKSPACE.reset(wtoken)
            READ_ONLY_EVAL.reset(rtoken)

    def follow(self, m, mp, pov) -> Optional[tuple]:
        """What MapView.draw keeps in sight on map `mp`: the unit this
        channel's camera follows (`!map follow`), as far as `pov` sees it."""
        e = m.followed_unit(self.ctx.channel_key, pov)
        if e is None or e.map != mp.name:
            return None
        return ((m.id, mp.name, e.id), m.body_box(e),
                max(0, int(m.rules.get("viewport_follow_margin", 3))))

    def redraw(self):
        m = self._past or self._active_match()
        if m is None:
            self.board.clear()
            self.map_box.pack_forget()
            return
        # The canvas shows the GUI channel's view, as `!map` would: the
        # channel's bound POV, or an `!as view <team>` preview (fog drawn).
        view = getattr(self, "_view", None)
        hidden = coords = legend = map_name = None
        if view is not None:
            pov, hidden, coords = view["pov"], view["hidden"], view["coords"]
            legend = view.get("legend")
            map_name = view.get("map")
        else:
            map_name = getattr(self, "_preview_map", None)
            try:
                pov = _view_pov(self.ctx, m, [])
            except Exception:
                pov = None
        if legend is None:
            legend = bool(getattr(m, "map_legend_enabled", False))
        # The map drawn: the one the view named, else the one picked in the
        # map menu (until the next turn change), else the channel's map.
        listed = m.listed_maps(pov)
        mp = m.maps.get(map_name) if map_name else None
        b = self._browse
        if mp is None and b and b[0] == m.id and b[2] == m.turns_elapsed:
            mp = m.maps.get(b[1])
            if mp not in listed:
                mp = None
        if mp is None:
            self._browse = None
            mp = m.channel_map(getattr(self.ctx, "channel_key", None), pov)
        self._update_map_pick(m, pov, listed, mp)
        scene = self.scene(m, mp, pov, host=True, hidden_layers=hidden,
                           legend=legend)
        if coords is not None:
            scene["coords"] = coords
        if getattr(self, "_preview", None):
            scene["highlights"] = self._preview
        self.board.draw(m, scene, self.loader, self.follow(m, mp, pov))
        view = f"view: {pov}" if pov is not None else "view: everything"
        if self._past is not None:
            view += " · the past (!at)"
        self.zoom_label.config(
            text=f"{int(round(self.board.shown_zoom * 100))}% · {view}")

    def show_picture(self, img, name: str) -> None:
        """A sprite in its own window, at most as large as most screens."""
        from PIL import ImageTk
        img = img.copy()
        img.thumbnail((800, 600))
        top = self.tk.Toplevel(self.root)
        top.title(name)
        label = self.tk.Label(top, bg="#0e0e12")
        label.photo = ImageTk.PhotoImage(img)       # kept from Tk's GC
        label.configure(image=label.photo)
        label.pack()
        top.bind("<Escape>", lambda _e: top.destroy())

    def _update_map_pick(self, m, pov, listed, shown) -> None:
        """The map menu: the maps the view knows of, as it names them (with
        their size once seen), the shown map selected."""
        if not listed:
            self.map_box.pack_forget()
            return
        self._map_choices = listed

        def label(i, mp):
            text = f"{i + 1}. {m.map_label(mp, pov)}".replace("`", "")
            if m.map_seen_by(mp, pov):
                text += f" ({mp.grid_width}x{mp.grid_height})"
            return text
        self.map_pick.configure(values=[label(i, mp)
                                        for i, mp in enumerate(listed)])
        if shown in listed:
            self.map_pick.current(listed.index(shown))
        self.map_box.pack(side="right", padx=4)

    def _on_map_pick(self, _event=None) -> None:
        m = self._active_match()
        i = self.map_pick.current()
        if m is None or not 0 <= i < len(self._map_choices):
            return
        self._view = None       # a `!map` view gives way to the pick
        self._past = None
        self._browse = (m.id, self._map_choices[i].name, m.turns_elapsed)
        self._draw_again()

    def _on_enter(self, _event=None):
        # Bound to <Return>: run all lines, and suppress the default newline
        # insertion in the Text widget (return "break"). Shift+Enter keeps the
        # default (a literal newline) because it's bound separately.
        self._run_input()
        return "break"

    def _run_input(self):
        block = self.entry.get("1.0", "end")
        self.entry.delete("1.0", "end")
        self._remember(block)
        self._last_tab = None
        self._preview = None  # a `!map preview` lasts until the next command
        self._preview_map = None
        self._view = None     # so does a `!map` view
        self._past = None
        # One command per `!` line, with the lines that go on with it (pasted
        # JSON, an open quote, a sentence): as a Discord message is read.
        lines = [ln.lstrip() for ln in message_commands(block)]
        if not lines:
            return
        for line in lines:
            self._run_line(line)
        # Reload sprites the GM may have dropped in, then redraw once.
        self.loader.clear()
        self.redraw_all()

    def open_editor(self, form) -> None:
        """An editor window for `form`; the one already open for that text
        comes to the front, and takes a refused save's new mark."""
        win = self.editors.get(tuple(form.args))
        if win is None:
            win = EditorWindow(self, form)
            self.editors[win.key()] = win
        elif form.problem:
            win.form = form
        else:
            win.top.lift()
            win.text.focus_set()

    def save_editor(self, win: "EditorWindow", text: str) -> str:
        """Run a window's save as a typed command: "" when it was stored,
        else why it wasn't."""
        self.ctx.refused = ""
        try:
            self.loop.run_until_complete(registry.run(
                "edit", win.form.save_args(text), self.ctx, self.mgr))
            self.redraw_all()
        except Exception as e:
            self.log(f"❌ {e}")
            return str(e)
        return self.ctx.refused

    def _run_line(self, line: str):
        self.log(f"> {line}")
        if self._past is not None:      # a line after an `!at` map
            self._past = self._view = None
            self._preview = self._preview_map = None
        if not line.startswith("!"):
            self.log("Commands must start with '!'")
            return
        try:
            parts = split_command_line(line[1:])
        except ValueError as e:
            self.log(f"❌ Parse error: {e}")
            return
        if not parts:
            return
        root, *args = parts
        while root is not None:
            self.ctx.queued = None
            try:
                self.loop.run_until_complete(
                    registry.run(root, args, self.ctx, self.mgr))
            except Exception as e:
                self.log(f"❌ {e}")
            # A "did you mean" the user accepted runs next (W20).
            root, args = getattr(self.ctx, "queued", None) or (None, [])
            if root is not None:
                self.log(f"> !{root} " + " ".join(args))

    def run(self):
        try:
            self.root.mainloop()
        finally:
            self.workspaces.storage.commit_all(self.workspaces)


def main(sprites_dir: str = SPRITES_DIR_DEFAULT):
    if not _PIL_OK:
        print("The GUI surface needs Pillow: pip install Pillow")
        return
    try:
        app = GuiApp(sprites_dir)
    except Exception as e:
        print(f"Could not start the GUI: {e}\n"
              "(needs tkinter + a display; use cli.py for a headless box.)")
        return
    app.run()


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else SPRITES_DIR_DEFAULT)
