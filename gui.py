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
import os
import asyncio
from typing import Optional, Dict, Any, Tuple, List

# The sprite loading + scene-to-image rendering live in sprite_render.py so the
# Discord image surface can reuse them without depending on tkinter. gui.py is
# the tkinter glue around them.
from sprite_render import (
    _PIL_OK, SceneRenderer, SPRITES_DIR_DEFAULT, fit_cell_size,
)

import sprite_files
from logic import LOCAL_WORKSPACE, is_refusal
from storage import open_workspaces, load_local_settings, local_persistence_note
from vtt_commands import (registry, _view_pov, split_command_line,
                          message_commands)
from completion import (apply_completion, format_candidates, picked_option,
                        picked_answer)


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


class GuiApp:
    """The window: a command Entry + an output log + a render Canvas that
    redraws the active match's render_scene after every command. The canvas
    supports in-GUI PAN (scrollbars, left-drag, arrow keys) and ZOOM (mouse
    wheel, +/- keys, on-screen buttons) — the camera is GUI-local and does not
    touch the engine's per-channel viewport."""

    _ZOOM_MIN = 0.25
    _ZOOM_MAX = 4.0
    _ZOOM_STEP = 1.25
    # Longest side of the rendered canvas, in pixels. The image is
    # cols*cell x rows*cell RGBA, so without a cap a 40x40 map at the default
    # 100 px cells and 4x zoom is 16000x16000 (~1 GB) and hangs the window.
    # Zooming past the cap does nothing; the readout shows the real zoom.
    _MAX_CANVAS_PX = 8000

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
        # The folder `!sprite` reads too.
        sprite_files.SHARED_DIR = sprites_dir
        self.loader = sprite_files.loader_of(self.mgr)
        self._preview = None  # highlight squares from `!map preview`
        self._preview_map = None  # ... and the map they are on
        self._view = None     # a `!map` / `!map image` view, until the next command
        self._past = None     # the match state an `!at` map drew, likewise
        self.loop = asyncio.new_event_loop()
        self._photo = None  # keep a ref so Tk doesn't GC the image
        self._zoom = 1.0

        self.root = tk.Tk()
        self.root.title("FCS VTT — graphics")

        # A small toolbar (zoom buttons + readout) above the canvas.
        bar = tk.Frame(self.root, bg="#0e0e12")
        bar.pack(side="top", fill="x")
        tk.Button(bar, text="–", width=2,
                  command=lambda: self._zoom_by(1 / self._ZOOM_STEP)).pack(side="left")
        tk.Button(bar, text="+", width=2,
                  command=lambda: self._zoom_by(self._ZOOM_STEP)).pack(side="left")
        tk.Button(bar, text="Reset", command=self._zoom_reset).pack(side="left")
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
        # Canvas + scrollbars (the map).
        frame = tk.Frame(panes)
        self.canvas = tk.Canvas(frame, width=800, height=420,
                                bg="#141418", highlightthickness=0)
        vbar = tk.Scrollbar(frame, orient="vertical", command=self.canvas.yview)
        hbar = tk.Scrollbar(frame, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=vbar.set, xscrollcommand=hbar.set)
        vbar.pack(side="right", fill="y")
        hbar.pack(side="bottom", fill="x")
        self.canvas.pack(side="left", fill="both", expand=True)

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
        panes.add(frame, minsize=60, stretch="always")
        panes.add(self.log_widget, minsize=40, stretch="never")
        panes.add(bottom, minsize=40, stretch="never")
        panes.pack(side="top", fill="both", expand=True)
        self.root.minsize(480, 300)

        # Pan: left-drag (scan), arrow keys.
        self.canvas.bind("<ButtonPress-1>",
                         lambda e: self.canvas.scan_mark(e.x, e.y))
        self.canvas.bind("<B1-Motion>",
                         lambda e: self.canvas.scan_dragto(e.x, e.y, gain=1))
        # Zoom: mouse wheel (Windows/Mac <MouseWheel>; Linux Button-4/5).
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Button-4>", self._on_wheel)
        self.canvas.bind("<Button-5>", self._on_wheel)
        # Keyboard camera (when the canvas has focus).
        self.root.bind("<Control-plus>", lambda e: self._zoom_by(self._ZOOM_STEP))
        self.root.bind("<Control-equal>", lambda e: self._zoom_by(self._ZOOM_STEP))
        self.root.bind("<Control-minus>", lambda e: self._zoom_by(1 / self._ZOOM_STEP))
        self.canvas.bind("<Up>", lambda e: self.canvas.yview_scroll(-1, "units"))
        self.canvas.bind("<Down>", lambda e: self.canvas.yview_scroll(1, "units"))
        self.canvas.bind("<Left>", lambda e: self.canvas.xview_scroll(-1, "units"))
        self.canvas.bind("<Right>", lambda e: self.canvas.xview_scroll(1, "units"))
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

    @staticmethod
    def _base_cell(m) -> int:
        try:
            return max(1, int(m.rules.get("sprite_cell_size", 100)))
        except (TypeError, ValueError):
            return 100

    def _cell_size(self, m, scene) -> int:
        return fit_cell_size(scene, int(self._base_cell(m) * self._zoom),
                             self._MAX_CANVAS_PX)

    # -- zoom controls ---------------------------------------------------
    def _zoom_by(self, factor: float):
        self._zoom = max(self._ZOOM_MIN, min(self._ZOOM_MAX, self._zoom * factor))
        self.zoom_label.config(text=f"{int(self._zoom * 100)}%")
        try:
            self.redraw()
        except Exception as e:
            self.log(f"⚠️ render error: {e}")

    def _zoom_reset(self):
        self._zoom = 1.0
        self._zoom_by(1.0)

    def _on_wheel(self, event):
        # Normalize across platforms: <MouseWheel>.delta (±120 steps) on
        # Windows/Mac, Button-4 (up) / Button-5 (down) on Linux.
        up = getattr(event, "delta", 0) > 0 or getattr(event, "num", 0) == 4
        self._zoom_by(self._ZOOM_STEP if up else 1 / self._ZOOM_STEP)

    def redraw(self):
        m = self._past or self._active_match()
        if m is None:
            self.canvas.delete("all")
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
        # A redraw is a read: its formulas may not write (L70).
        from formula import READ_ONLY_EVAL
        from logic import VAR_READER, VarReader
        rtoken = READ_ONLY_EVAL.set("map")
        # Under a team's view a private var (a unit's `legend` label) stays
        # unread, as in the `!map` reply.
        vtoken = VAR_READER.set(VarReader(team=pov, host=True)
                                if pov is not None else None)
        try:
            scene = m.render_scene(pov_team=pov, hidden_layers=hidden,
                                   legend=legend, mp=mp)
        finally:
            VAR_READER.reset(vtoken)
            READ_ONLY_EVAL.reset(rtoken)
        if coords is not None:
            scene["coords"] = coords
        if getattr(self, "_preview", None):
            scene["highlights"] = self._preview
        cell = self._cell_size(m, scene)
        base = self._base_cell(m)
        if cell < int(base * self._zoom):
            # The pixel cap bit: pin the zoom to what was actually rendered,
            # so further zoom-in stops instead of silently piling up a factor.
            self._zoom = cell / base
        view = f"view: {pov}" if pov is not None else "view: everything"
        if self._past is not None:
            view += " · the past (!at)"
        self.zoom_label.config(text=f"{int(round(self._zoom * 100))}% · {view}")
        renderer = SceneRenderer(self.loader, cell)
        img = renderer.render(scene)
        from PIL import ImageTk
        self._photo = ImageTk.PhotoImage(img)
        self.canvas.config(scrollregion=(0, 0, img.width, img.height))
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self._photo)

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
        try:
            self.redraw()
        except Exception as e:
            self.log(f"⚠️ render error: {e}")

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
        try:
            self.redraw()
        except Exception as e:
            self.log(f"⚠️ render error: {e}")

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
            self.redraw()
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
