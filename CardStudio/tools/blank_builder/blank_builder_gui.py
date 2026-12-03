"""Card Blank Builder editor: live preview, seeds and rerolls, colours, textures, icons and trim knobs.

    python tools\\blank_builder\\blank_builder_gui.py      (or double-click "Blank Builder.bat")

Everything you change is kept in memory until you press Save, which writes types.json after copying
the old file to types.json.bak_<timestamp>. Preview images stay in memory ("Save preview PNG" writes
one to exports\\_REVIEW\\blank_builder_preview\\). Build writes exports\\_REVIEW\\blank_builder_<timestamp>\\.
Nothing is ever written into assets\\.
"""
from __future__ import annotations

import copy
import json
import os
import queue
import random
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

import cv2
import numpy as np
from PIL import Image, ImageTk

import blank_builder as bb

CFG_PATH = bb.HERE / "types.json"
DEFAULT_PATH = bb.HERE / "types_default.json"
PREVIEW_DIR = bb.ROOT / "exports" / "_REVIEW" / "blank_builder_preview"
PRESETS = ["nebula", "storm", "radiant", "fabric", "brushed"]
CENTRES = ["ring", "bbox", "centroid", "star_tips"]
ZOOMS = {  # name: (x0, y0, x1, y1, factor)
    "Top rail": (240, 28, 520, 118, 3),
    "Junction spirals": (700, 1098, 840, 1246, 3),
    "Left medallion": (50, 48, 262, 256, 2),
    "Bottom-left corner": (30, 1450, 250, 1610, 2.5),
}
DEBOUNCE_MS = 250


def get_in(d: dict, path: str, default=None):
    for part in path.split("."):
        if not isinstance(d, dict) or part not in d:
            return default
        d = d[part]
    return d


def set_in(d: dict, path: str, value):
    parts = path.split(".")
    for part in parts[:-1]:
        d = d.setdefault(part, {})
    d[parts[-1]] = value


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Card Blank Builder: editor (review only)")
        bb.CACHE_ON = True
        self.cfg = bb.load_config(CFG_PATH)
        self.saved = json.dumps(self.cfg, sort_keys=True)
        self.undo_stack: list[str] = []
        self.in_burst = False
        self.loading = False
        self.q: queue.Queue = queue.Queue()
        self.inp = None
        self.worker_busy = False
        self.want_preview = False
        self.building = False
        self.preview_img: np.ndarray | None = None
        self.preview_key = None
        self.out_dir: Path | None = None
        self.after_id = None
        self.binds: list = []          # (refresh_fn) called by load_controls

        self.cur = tk.StringVar(value=next(iter(self.cfg["types"])))
        self.build_vars = {k: tk.BooleanVar(value=True) for k in self.cfg["types"]}
        self.rarity = tk.StringVar(value="gold")
        self.rarity_vars = {r: tk.BooleanVar(value=(r == "gold")) for r in bb.rarity_names(self.cfg)}
        self.gems_var = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Loading masks ...")
        self._layout()
        self.load_controls()
        threading.Thread(target=self._load_inputs, daemon=True).start()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.after(100, self.poll)

    # ------------------------------------------------------------ layout
    def _layout(self):
        left = ttk.Frame(self.root, padding=6)
        left.pack(side="left", fill="y")
        ttk.Label(left, text="Type (edit + preview)   build", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        for k, v in self.cfg["types"].items():
            r = ttk.Frame(left)
            r.pack(anchor="w", fill="x")
            ttk.Radiobutton(r, text=v.get("name", k), value=k, variable=self.cur,
                            command=self.on_type).pack(side="left")
            ttk.Checkbutton(r, variable=self.build_vars[k]).pack(side="right")
        ttk.Separator(left).pack(fill="x", pady=6)
        r = ttk.Frame(left)
        r.pack(anchor="w", fill="x")
        ttk.Label(r, text="Preview rarity").pack(side="left")
        cb = ttk.Combobox(r, textvariable=self.rarity, state="readonly", width=20,
                          values=list(self.rarity_vars) + [f"gem: {g}" for g in self.cfg.get("gems", {})])
        cb.pack(side="right")
        cb.bind("<<ComboboxSelected>>", lambda _e: self.on_rarity())
        ttk.Label(left, text="Build rarities").pack(anchor="w", pady=(4, 0))
        rg = ttk.Frame(left)
        rg.pack(anchor="w")
        for i, rn in enumerate(self.rarity_vars):
            ttk.Checkbutton(rg, text=rn, variable=self.rarity_vars[rn]).grid(row=i // 3, column=i % 3, sticky="w")
        ttk.Checkbutton(left, text="Build character gem blanks too", variable=self.gems_var).pack(anchor="w")
        ttk.Separator(left).pack(fill="x", pady=6)
        ttk.Label(left, text="Global seed (all types)").pack(anchor="w")
        self.gseed = tk.StringVar()
        e = ttk.Entry(left, textvariable=self.gseed, width=12)
        e.pack(anchor="w")
        e.bind("<Return>", lambda _e: self.set_global_seed())
        ttk.Button(left, text="Use this seed", command=self.set_global_seed).pack(anchor="w", pady=(2, 8))
        for text, cmd in [("Save types.json", self.save), ("Undo", self.undo),
                          ("Reset this type", self.reset_type), ("Reset global trim", self.reset_trim),
                          ("Build ticked types", self.build), ("Save preview PNG", self.save_preview),
                          ("Open output folder", self.open_out)]:
            ttk.Button(left, text=text, command=cmd).pack(fill="x", pady=1)
        ttk.Label(left, textvariable=self.status, wraplength=190, foreground="#333").pack(anchor="w", pady=(10, 0))

        mid = ttk.Frame(self.root, padding=(0, 6))
        mid.pack(side="left", fill="y")
        self.nb = ttk.Notebook(mid, width=330)
        self.nb.pack(fill="both", expand=True)
        for name, fn in [("Seeds", self._tab_seeds), ("Colours", self._tab_colours), ("Texture", self._tab_texture),
                         ("Icon", self._tab_icon), ("Trim", self._tab_trim)]:
            f = ttk.Frame(self.nb, padding=6)
            self.nb.add(f, text=name)
            fn(f)

        right = ttk.Frame(self.root, padding=6)
        right.pack(side="left", fill="both", expand=True)
        zr = ttk.Frame(right, width=380)
        zr.pack(side="right", fill="y", padx=(6, 0))  # packed first so the preview can't push it off
        self.view_box = tk.Frame(right, bg="#1b1b1b", width=560, height=760)
        self.view_box.pack_propagate(False)         # the picture must not resize its own box
        self.view_box.pack(side="left", fill="both", expand=True)
        self.view = tk.Label(self.view_box, bg="#1b1b1b")
        self.view.pack(fill="both", expand=True)
        self.view_box.bind("<Configure>", lambda _e: self.root.after_idle(self.show_preview))
        self.zoom_name = tk.StringVar(value="Top rail")
        ttk.Combobox(zr, textvariable=self.zoom_name, values=list(ZOOMS), state="readonly", width=20).pack(anchor="w")
        self.zoom_name.trace_add("write", lambda *_: self.show_preview())
        self.zoom_lilly = tk.BooleanVar(value=True)
        ttk.Checkbutton(zr, text="Lilly underneath", variable=self.zoom_lilly, command=self.show_preview).pack(anchor="w")
        self.zoom = tk.Label(zr, bg="#1b1b1b")
        self.zoom.pack(anchor="n", pady=4)
        self.photo = self.zphoto = None

    # ------------------------------------------------------------ control helpers
    def tcfg(self) -> dict:
        return self.cfg["types"][self.cur.get()]

    def slider(self, parent, label, path, lo, hi, res, default, scope="type", as_int=False, index=None):
        """A slider bound to self.cfg. scope: 'type' (path inside the current type) or 'trim'."""
        f = ttk.Frame(parent)
        f.pack(fill="x")
        ttk.Label(f, text=label, width=17).pack(side="left", anchor="s")
        var = tk.DoubleVar()
        sc = tk.Scale(f, from_=lo, to=hi, resolution=res, orient="horizontal", length=170, variable=var,
                      showvalue=True, highlightthickness=0)
        sc.pack(side="left")

        def read():
            if scope == "trim":
                v = self.trim_view().get(path, default)
            else:
                v = get_in(self.tcfg(), path, default)
            if index is not None:
                v = v[index] if isinstance(v, list) else default
            return v

        def write(*_):
            if self.loading:
                return
            v = var.get()
            v = int(round(v)) if as_int else round(float(v), 4)
            try:
                if abs(float(read()) - v) < 1e-9:
                    return                  # Tk echoing a value we set ourselves, not an edit
            except (TypeError, ValueError):
                pass

            def apply():
                if scope == "trim":
                    tgt = self.trim_target()
                    if index is not None:
                        cur = list(self.trim_view().get(path, default_list(path)))
                        cur[index] = v
                        tgt[path] = cur
                    else:
                        tgt[path] = v
                elif index is not None:
                    cur = list(get_in(self.tcfg(), path, None) or default_list(path))
                    cur[index] = v
                    set_in(self.tcfg(), path, cur)
                else:
                    set_in(self.tcfg(), path, v)
            self.change(apply)

        sc.configure(command=write)
        self.binds.append(lambda: var.set(read()))

    def swatch(self, parent, label, path, default="#808080", index=None):
        f = ttk.Frame(parent)
        f.pack(fill="x", pady=1)
        ttk.Label(f, text=label, width=17).pack(side="left")
        b = tk.Button(f, width=10, relief="groove")
        b.pack(side="left")

        def read():
            v = get_in(self.tcfg(), path, None)
            if index is not None:
                v = v[index] if isinstance(v, list) and len(v) > index else None
                if isinstance(v, list):          # frame stops: [pct, hex]
                    v = v[1]
            return v

        def refresh():
            v = read()
            b.configure(bg=v or "#d9d9d9", text=v or "(same as box)")

        def pick():
            v = read() or default
            c = colorchooser.askcolor(color=v, title=label, parent=self.root)
            if not c or not c[1]:
                return

            def apply():
                if index is None:
                    set_in(self.tcfg(), path, c[1])
                else:
                    lst = get_in(self.tcfg(), path)
                    if isinstance(lst[index], list):
                        lst[index][1] = c[1]
                    else:
                        lst[index] = c[1]
            self.change(apply, now=True)
            refresh()

        b.configure(command=pick)
        self.binds.append(refresh)
        return b

    def combo(self, parent, label, path, values, default):
        f = ttk.Frame(parent)
        f.pack(fill="x", pady=2)
        ttk.Label(f, text=label, width=17).pack(side="left")
        var = tk.StringVar()
        cb = ttk.Combobox(f, textvariable=var, values=values, state="readonly", width=14)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda _e: self.change(lambda: set_in(self.tcfg(), path, var.get()), now=True))
        self.binds.append(lambda: var.set(get_in(self.tcfg(), path, default)))

    def check(self, parent, label, path, default):
        var = tk.BooleanVar()
        ttk.Checkbutton(parent, text=label, variable=var,
                        command=lambda: self.change(lambda: set_in(self.tcfg(), path, bool(var.get())), now=True)
                        ).pack(anchor="w", pady=2)
        self.binds.append(lambda: var.set(bool(get_in(self.tcfg(), path, default))))

    def file_row(self, parent, label, path):
        ttk.Label(parent, text=label).pack(anchor="w", pady=(6, 0))
        f = ttk.Frame(parent)
        f.pack(fill="x")
        var = tk.StringVar()
        e = ttk.Entry(f, textvariable=var, width=30)
        e.pack(side="left")

        def set_val(v):
            def apply():
                if v:
                    set_in(self.tcfg(), path, v)
                else:
                    parent_d = get_in(self.tcfg(), path.rsplit(".", 1)[0], {})
                    parent_d.pop(path.rsplit(".", 1)[1], None)
            self.change(apply, now=True)
            var.set(v)

        def browse():
            p = filedialog.askopenfilename(parent=self.root, initialdir=str(bb.ROOT / "exports" / "_REVIEW"),
                                           filetypes=[("Images", "*.png *.jpg *.jpeg"), ("All", "*.*")])
            if p:
                pp = Path(p)
                try:
                    p = pp.resolve().relative_to(bb.ROOT.resolve()).as_posix()
                except ValueError:
                    p = pp.as_posix()
                set_val(p)

        e.bind("<Return>", lambda _e: set_val(var.get().strip()))
        ttk.Button(f, text="...", width=3, command=browse).pack(side="left")
        ttk.Button(f, text="x", width=2, command=lambda: set_val("")).pack(side="left")
        self.binds.append(lambda: var.set(get_in(self.tcfg(), path, "") or ""))

    # ------------------------------------------------------------ tabs
    def _tab_seeds(self, f):
        ttk.Label(f, text="Type seed (frame, art and box of this type)", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.own_seed = tk.StringVar()
        ttk.Label(f, textvariable=self.own_seed).pack(anchor="w")
        r = ttk.Frame(f)
        r.pack(anchor="w", pady=2)
        ttk.Button(r, text="< Prev", command=lambda: self.step_seed(-1)).pack(side="left")
        ttk.Button(r, text="Next >", command=lambda: self.step_seed(1)).pack(side="left")
        ttk.Button(r, text="Reroll", command=self.random_seed).pack(side="left")
        ttk.Button(r, text="Use global", command=self.clear_seed).pack(side="left")
        ttk.Label(f, text="Press Reroll until you like it; Save keeps that seed.", foreground="#666").pack(anchor="w")
        ttk.Separator(f).pack(fill="x", pady=8)
        ttk.Label(f, text="Reroll one layer only", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.salt_vars = {}
        for layer in ("frame", "art", "box", "trim"):
            r = ttk.Frame(f)
            r.pack(anchor="w", fill="x", pady=1)
            ttk.Label(r, text=layer.capitalize(), width=7).pack(side="left")
            ttk.Button(r, text="<", width=3, command=lambda l=layer: self.step_salt(l, -1)).pack(side="left")
            v = tk.StringVar()
            self.salt_vars[layer] = v
            ttk.Label(r, textvariable=v, width=12).pack(side="left")
            ttk.Button(r, text="Reroll >", command=lambda l=layer: self.step_salt(l, 1)).pack(side="left")
        ttk.Label(f, text=("Frame/art rerolls do nothing while a frame-art image is set.\n"
                           "Trim reroll is saved on this type only (trim.seed_salt);\n"
                           "the other types keep the shared trim."), foreground="#666").pack(anchor="w", pady=4)
        self.binds.append(self.refresh_seeds)

    def _tab_colours(self, f):
        for label, path, d in [("Type box", "palette.box", None), ("Power box", "palette.power", None),
                               ("Deck banner", "palette.banner", None), ("Accent (stars)", "palette.accent", "#ffffff"),
                               ("Ember colour", "texture.ember_colour", "#ff963c")]:
            self.swatch(f, label, path, d or "#808080")
        ttk.Button(f, text="Power box = type box", command=lambda: self.change(
            lambda: self.tcfg()["palette"].pop("power", None), now=True)).pack(anchor="w", pady=2)
        ttk.Label(f, text="Frame colour stops (by brightness %)", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(8, 0))
        self.stop_frame = ttk.Frame(f)
        self.stop_frame.pack(fill="x")
        ttk.Label(f, text="Art well (dark, mid, light)", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(8, 0))
        for i, n in enumerate(("dark", "mid", "light")):
            self.swatch(f, "Art " + n, "palette.art", index=i)
        self.binds.append(self.rebuild_stops)

    def rebuild_stops(self):
        for w in self.stop_frame.winfo_children():
            w.destroy()
        n_before = len(self.binds)
        for i, st in enumerate(self.tcfg()["palette"]["frame"]):
            self.swatch(self.stop_frame, f"{st[0]:g} %", "palette.frame", index=i)
        new = self.binds[n_before:]
        del self.binds[n_before:]           # these belong to this type only; refreshed here
        for fn in new:
            fn()

    def _tab_texture(self, f):
        self.file_row(f, "Frame art image (empty = generated)", "texture.image")
        self.file_row(f, "Art well image (empty = plain)", "art.image")
        ttk.Button(f, text="Art well = frame art", command=lambda: self.change(
            lambda: set_in(self.tcfg(), "art.image", get_in(self.tcfg(), "texture.image")), now=True)).pack(anchor="w")
        self.combo(f, "Texture preset", "texture.preset", PRESETS, "nebula")
        for label, path, lo, hi, res, d, it in [
                ("Warp", "texture.warp", 0, 160, 1, 70, False),
                ("Streaks", "texture.streaks", 0, 1.5, 0.05, 0.4, False),
                ("Filaments (storm)", "texture.filaments", 0, 3, 0.05, 1.6, False),
                ("Rays (radiant)", "texture.rays", 0, 1.5, 0.05, 0.6, False),
                ("Weave (fabric)", "texture.weave", 0, 1, 0.01, 0.35, False),
                ("Weave px (fabric)", "texture.weave_px", 2, 8, 0.1, 3.4, False),
                ("Mottle (fabric)", "texture.mottle", 0, 2, 0.05, 1.0, False),
                ("Stars", "texture.stars", 0, 4000, 50, 0, True),
                ("Star size", "texture.star_size", 0.5, 2, 0.05, 1.0, False),
                ("Embers", "texture.embers", 0, 5000, 50, 0, True),
                ("Contrast (gamma)", "texture.gamma", 0.5, 2, 0.05, 1.0, False),
                ("Art well dim", "art.dim", 0.2, 1.2, 0.02, 0.45, False),
                ("Box texture", "boxes.texture", 0, 0.2, 0.005, 0.05, False),
                ("Box edge dark", "boxes.edge_dark", 0, 0.6, 0.01, 0.28, False),
                ("Box edge width", "boxes.edge_px", 4, 30, 1, 14, False)]:
            self.slider(f, label, path, lo, hi, res, d, as_int=it)

    def _tab_icon(self, f):
        self.file_row(f, "Icon file (clean PNG)", "icon.image")
        ttk.Label(f, text="When an icon file is set it is used; the settings below\nthe line are for cutting from a blank.",
                  foreground="#666").pack(anchor="w")
        self.check(f, "Mirror the left-hand icon", "icon.mirror_left", False)
        self.check(f, "Mirror the right-hand icon", "icon.mirror_right", False)
        self.slider(f, "Icon file size", "icon.image_size", 0.6, 1.3, 0.01, 1.06)
        ttk.Separator(f).pack(fill="x", pady=6)
        self.file_row(f, "Icon source (a gold blank)", "icon.source")
        self.combo(f, "Centre by", "icon.centre", CENTRES, "bbox")
        ttk.Label(f, text="ring = artist's own centring; bbox = icon box;\nstar_tips = five star tips",
                  foreground="#666").pack(anchor="w")
        self.check(f, "Scale disc to Lilly's ring (scale_to_ring)", "icon.scale_to_ring", True)
        self.check(f, "Mirror the x nudge on the right", "icon.mirror_nudge", True)
        self.slider(f, "Nudge x (px)", "icon.nudge", -20, 20, 0.5, 0, index=0)
        self.slider(f, "Nudge y (px)", "icon.nudge", -20, 20, 0.5, 0, index=1)
        self.slider(f, "Max auto shift", "icon.max_shift", 0, 40, 1, 24)
        self.icon_info = tk.StringVar()
        ttk.Label(f, textvariable=self.icon_info, foreground="#444", wraplength=300).pack(anchor="w", pady=6)

    def _tab_trim(self, f):
        self.trim_scope = tk.StringVar(value="global")
        ttk.Radiobutton(f, text="Edit trim for ALL types (global)", value="global", variable=self.trim_scope,
                        command=self.load_controls).pack(anchor="w")
        ttk.Radiobutton(f, text="Edit trim for THIS type only (override)", value="type", variable=self.trim_scope,
                        command=self.load_controls).pack(anchor="w")
        self.trim_note = tk.StringVar()
        ttk.Label(f, textvariable=self.trim_note, foreground="#a33", wraplength=300).pack(anchor="w")
        f2 = ttk.Frame(f)
        f2.pack(fill="x", pady=2)
        ttk.Label(f2, text="Metal", width=17).pack(side="left")
        self.metal = tk.StringVar()
        cb = ttk.Combobox(f2, textvariable=self.metal, values=bb.material_names(self.cfg), state="readonly", width=12)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda _e: self.change(
            lambda: self.trim_target().__setitem__("metal", self.metal.get()), now=True))
        self.binds.append(lambda: self.metal.set(self.trim_view().get("metal", "gold")))
        for label, key, lo, hi, res, d, idx in [
                ("Bevel width (px)", "ribbon_radius", 1.5, 9, 0.1, 4.0, None),
                ("Photo detail (x)", "pattern_gain", 0, 3, 0.05, 1.0, None),
                ("Bevel strength", "bump", 1, 14, 0.1, 6.0, None),
                ("Shine tightness", "shine", 4, 64, 1, 16, None),
                ("Shine strength", "spec_gain", 0, 120, 1, 40, None),
                ("Tone mean", "tone_target", 120, 220, 1, 175, 0),
                ("Tone contrast (sd)", "tone_target", 10, 60, 1, 34, 1),
                ("Light x (- = left)", "light", -1, 1, 0.02, -0.5, 0),
                ("Light y (- = top)", "light", -1, 1, 0.02, -0.6, 1),
                ("Light height", "light", 0.1, 1.5, 0.02, 0.62, 2),
                ("Wear", "wear", 0, 2, 0.05, 1.0, None),
                ("Undulation", "undulation", 0, 0.6, 0.01, 0.18, None),
                ("Spiral height", "spiral_height", 0, 6, 0.1, 3.2, None),
                ("Brightness (0 = auto)", "brightness", 0, 100, 0.5, 0, None),
                ("Contrast (0 = auto)", "contrast", 0, 40, 0.5, 0, None),
                ("Saturation", "saturation", 0, 3, 0.01, 1.0, None),
                ("Hue shift (deg)", "hue", -180, 180, 1, 0, None)]:
            self.slider(f, label, key, lo, hi, res, d, scope="trim", index=idx)
        ttk.Button(f, text="Remove this type's trim override", command=self.drop_trim_override).pack(anchor="w", pady=6)

    # ------------------------------------------------------------ state changes
    def gem(self):
        """The gem blank being previewed (its type is the current type), else None."""
        rv = self.rarity.get()
        if rv.startswith("gem: ") and self.cfg.get("gems", {}).get(rv[5:], {}).get("type") == self.cur.get():
            return rv[5:]
        return None

    def trim_view(self) -> dict:
        """Trim values the sliders show: global + type, plus the gem's own keys while a gem is previewed."""
        g = self.gem()
        tcfg = self.tcfg()
        if g:
            tcfg = {**tcfg, "trim": {**tcfg.get("trim", {}), **self.cfg["gems"][g].get("trim", {})}}
        return bb.trim_settings(self.cfg, tcfg)

    def trim_target(self) -> dict:
        g = self.gem()
        if g:                                            # editing a gem blank: its own trim only
            return self.cfg["gems"][g].setdefault("trim", {})
        return self.tcfg().setdefault("trim", {}) if self.trim_scope.get() == "type" else self.cfg["trim"]

    def snapshot(self):
        self.undo_stack.append(json.dumps(self.cfg))
        del self.undo_stack[:-80]

    def change(self, apply, now=False):
        """Apply an edit. A run of slider moves counts as one undo step."""
        if not self.in_burst:
            self.snapshot()
            self.in_burst = True
        apply()
        if now:
            self.in_burst = False
        self.schedule_preview()
        self.update_title()

    def schedule_preview(self):
        if self.after_id:
            self.root.after_cancel(self.after_id)
        self.after_id = self.root.after(DEBOUNCE_MS, self._debounced)

    def _debounced(self):
        self.after_id = None
        self.in_burst = False
        self.request_preview()

    def load_controls(self):
        self.loading = True
        try:
            self.gseed.set(str(self.cfg.get("seed", 1216)))
            for fn in list(self.binds):
                fn()
            ov = sorted(self.tcfg().get("trim", {}))
            if self.gem():
                self.trim_note.set(f"Editing the gem blank {self.gem()} only (trim sliders change just this gem).")
            elif self.trim_scope.get() == "global" and ov:
                self.trim_note.set(f"This type overrides: {', '.join(ov)} (those sliders show its own values).")
            else:
                self.trim_note.set("")
        finally:
            self.loading = False
        self.update_title()

    def update_title(self):
        dirty = json.dumps(self.cfg, sort_keys=True) != self.saved
        self.root.title("Card Blank Builder: editor (review only)" + ("   * unsaved changes" if dirty else ""))

    def on_rarity(self):
        rv = self.rarity.get()
        if rv.startswith("gem: "):                       # edit + preview the gem's own type
            t = self.cfg.get("gems", {}).get(rv[5:], {}).get("type")
            if t and t != self.cur.get():
                self.cur.set(t)
                self.on_type()
                return
        self.load_controls()
        self.request_preview()

    def on_type(self):
        self.in_burst = False
        self.load_controls()
        self.request_preview()

    def set_global_seed(self):
        try:
            v = int(self.gseed.get())
        except ValueError:
            messagebox.showerror("Blank Builder", "The seed must be a whole number.")
            return
        self.change(lambda: self.cfg.__setitem__("seed", v), now=True)

    def refresh_seeds(self):
        t = self.tcfg()
        own = t.get("seed")
        self.own_seed.set(f"Own seed: {own}" if own is not None else f"Uses the global seed ({self.cfg.get('seed')})")
        for layer, v in self.salt_vars.items():
            salt = t.get("trim", {}).get("seed_salt", "") if layer == "trim" else t.get("salts", {}).get(layer, "")
            v.set(f"reroll {salt}" if salt not in ("", None) else "original")

    def step_seed(self, d):
        t = self.tcfg()
        base = int(t.get("seed", self.cfg.get("seed", 1216)))
        self.change(lambda: t.__setitem__("seed", base + d), now=True)
        self.refresh_seeds()

    def random_seed(self):
        t = self.tcfg()
        self.change(lambda: t.__setitem__("seed", random.randint(1, 999999)), now=True)
        self.refresh_seeds()

    def clear_seed(self):
        self.change(lambda: self.tcfg().pop("seed", None), now=True)
        self.refresh_seeds()

    def step_salt(self, layer, d):
        t = self.tcfg()

        def apply():
            if layer == "trim":
                tr = t.setdefault("trim", {})
                n = int(tr.get("seed_salt") or 0) + d
                if n <= 0:
                    tr.pop("seed_salt", None)
                    if not tr:
                        t.pop("trim")
                else:
                    tr["seed_salt"] = str(n)
            else:
                s = t.setdefault("salts", {})
                n = int(s.get(layer) or 0) + d
                if n <= 0:
                    s.pop(layer, None)
                    if not s:
                        t.pop("salts")
                else:
                    s[layer] = str(n)
        self.change(apply, now=True)
        self.refresh_seeds()

    def drop_trim_override(self):
        self.change(lambda: self.tcfg().pop("trim", None), now=True)
        self.load_controls()

    def undo(self):
        if not self.undo_stack:
            self.status.set("Nothing to undo.")
            return
        self.cfg = json.loads(self.undo_stack.pop())
        self.in_burst = False
        self.load_controls()
        self.request_preview()
        self.status.set("Undone.")

    def defaults(self) -> dict:
        p = DEFAULT_PATH if DEFAULT_PATH.exists() else CFG_PATH
        return bb.load_config(p)

    def reset_type(self):
        k = self.cur.get()
        d = self.defaults()
        if k not in d["types"]:
            messagebox.showinfo("Blank Builder", f"{k} is not in {DEFAULT_PATH.name}.")
            return
        self.change(lambda: self.cfg["types"].__setitem__(k, copy.deepcopy(d["types"][k])), now=True)
        self.load_controls()
        self.status.set(f"{k}: back to {DEFAULT_PATH.name} (Undo brings your edits back).")

    def reset_trim(self):
        d = self.defaults()
        self.change(lambda: self.cfg.__setitem__("trim", copy.deepcopy(d["trim"])), now=True)
        self.load_controls()
        self.status.set(f"Global trim: back to {DEFAULT_PATH.name}.")

    def save(self):
        text = bb.dump_config(self.cfg)
        if json.loads(text) != self.cfg:
            messagebox.showerror("Blank Builder", "Internal error: the config did not survive a round trip; not saved.")
            return
        stamp = time.strftime("%Y%m%d_%H%M%S")
        bak = CFG_PATH.with_name(f"types.json.bak_{stamp}")
        if CFG_PATH.exists():
            bak.write_bytes(CFG_PATH.read_bytes())
        CFG_PATH.write_text(text, encoding="utf-8", newline="\n")
        self.saved = json.dumps(self.cfg, sort_keys=True)
        self.update_title()
        self.status.set(f"Saved types.json (old copy: {bak.name}).")

    # ------------------------------------------------------------ preview
    def _load_inputs(self):
        try:
            self.inp = bb.Inputs(self.cfg)
            self.q.put(("log", "Ready."))
            self.q.put(("inputs", None))
        except Exception as e:                      # noqa: BLE001
            self.q.put(("error", f"Could not load masks: {e}"))

    def request_preview(self):
        if self.inp is None or self.building:
            return
        if self.worker_busy:
            self.want_preview = True
            return
        self.worker_busy = True
        self.want_preview = False
        key = self.cur.get()
        rv = self.rarity.get()
        if rv.startswith("gem: ") and self.cfg.get("gems", {}).get(rv[5:], {}).get("type") != key:
            rv = "gold"                                  # another type was picked: leave the gem preview
            self.rarity.set(rv)
        if rv.startswith("gem: "):                       # a character's gem blank shows on that character's type
            cfg, key = bb.gem_cfg(copy.deepcopy(self.cfg), rv[5:])
        else:
            cfg = bb.rarity_cfg(copy.deepcopy(self.cfg), rv)
        self.status.set(f"Previewing {key} ({self.rarity.get()}) ...")

        def work():
            try:
                t0 = time.time()
                img, info = bb.build_type(self.inp, cfg, key, int(cfg.get("seed", 1216)))
                self.q.put(("preview", (key, img, info, time.time() - t0)))
            except Exception as e:                  # noqa: BLE001
                self.q.put(("perror", f"{key}: {e}"))

        threading.Thread(target=work, daemon=True).start()

    def show_preview(self):
        if self.preview_img is None:
            return
        rgb = cv2.cvtColor(self.preview_img, cv2.COLOR_BGR2RGB)
        h = max(self.view_box.winfo_height(), 300) - 4
        w = max(self.view_box.winfo_width(), 220) - 4
        s = min(h / bb.H, w / bb.W)
        im = Image.fromarray(rgb).resize((int(bb.W * s), int(bb.H * s)), Image.LANCZOS)
        self.photo = ImageTk.PhotoImage(im)
        self.view.configure(image=self.photo)
        x0, y0, x1, y1, f = ZOOMS[self.zoom_name.get()]
        tiles = [rgb[y0:y1, x0:x1]]
        if self.zoom_lilly.get() and self.inp is not None:
            tiles.append(cv2.cvtColor(self.inp.lilly.astype(np.uint8)[y0:y1, x0:x1], cv2.COLOR_BGR2RGB))
        z = np.vstack(tiles) if (x1 - x0) > (y1 - y0) else np.hstack(tiles)
        zi = Image.fromarray(z).resize((int(z.shape[1] * f), int(z.shape[0] * f)), Image.NEAREST)
        zi.thumbnail((380, 720))
        self.zphoto = ImageTk.PhotoImage(zi)
        self.zoom.configure(image=self.zphoto)

    # ------------------------------------------------------------ build / output
    def build(self):
        if self.building:
            return
        types = [k for k, v in self.build_vars.items() if v.get()]
        if not types:
            messagebox.showinfo("Blank Builder", "Tick at least one type to build.")
            return
        rars = [r for r, v in self.rarity_vars.items() if v.get()]
        gems = list(self.cfg.get("gems", {})) if self.gems_var.get() else []
        if not rars and not gems:
            messagebox.showinfo("Blank Builder", "Tick at least one rarity (or the gem blanks) to build.")
            return
        self.building = True
        cfg = copy.deepcopy(self.cfg)
        unsaved = json.dumps(cfg, sort_keys=True) != self.saved

        def work():
            try:
                out = bb.run(types, int(cfg.get("seed", 1216)), log=lambda m: self.q.put(("log", m)),
                             cfg_obj=cfg, rarities=rars, gems=gems)
                self.q.put(("done", (out, unsaved)))
            except BaseException as e:              # SystemExit from the safety checks too
                self.q.put(("error", str(e)))

        threading.Thread(target=work, daemon=True).start()

    def save_preview(self):
        if self.preview_img is None:
            self.status.set("No preview yet.")
            return
        d = PREVIEW_DIR
        d.mkdir(parents=True, exist_ok=True)
        name = f"{self.preview_key}_{self.rarity.get().replace('gem: ', 'gem_')}_{time.strftime('%Y%m%d_%H%M%S')}"
        cv2.imwrite(str(d / f"{name}.png"), self.preview_img)
        (d / f"{name}_types.json").write_text(bb.dump_config(self.cfg), encoding="utf-8")
        self.out_dir = d
        self.status.set(f"Saved {name}.png (+ its settings) in exports\\_REVIEW\\blank_builder_preview.")

    def open_out(self):
        d = self.out_dir or (bb.ROOT / "exports" / "_REVIEW")
        if os.name == "nt":
            os.startfile(d)
        else:  # Linux: xdg-open, macOS: open (CardStudio_Linux)
            import subprocess
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(d)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self.status.set(val)
                elif kind == "inputs":
                    self.request_preview()
                elif kind == "preview":
                    key, img, info, secs = val
                    self.worker_busy = False
                    self.preview_img, self.preview_key = img, key
                    self.show_preview()
                    tr = info["trim"]
                    self.status.set(f"{key}: preview {secs:.1f} s. Trim tone {tr.get('tone_after')}, "
                                    f"with shine {tr.get('tone_with_shine')}.")
                    m = info["medallions"]
                    self.icon_info.set("; ".join(
                        f"{s[5:]}: " + (f"offset in source {m[s]['icon_offset_in_source']}, " if 'icon_offset_in_source' in m[s]
                                        else ("mirrored, " if m[s].get("mirrored") else "")) + f"scale {m[s]['scale']}"
                        for s in ("icon_left", "icon_right")))
                    if self.want_preview:
                        self.request_preview()
                elif kind == "perror":
                    self.worker_busy = False
                    self.status.set("Preview failed: " + val)
                    if self.want_preview:
                        self.request_preview()
                elif kind == "done":
                    out, unsaved = val
                    self.building = False
                    self.out_dir = Path(out)
                    self.status.set(f"Built: {out}" + ("\n(with unsaved editor settings; see types_used.json)" if unsaved else ""))
                    self.request_preview()
                elif kind == "error":
                    self.building = False
                    self.worker_busy = False
                    self.status.set("Failed: " + val)
                    messagebox.showerror("Blank Builder", val)
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def on_close(self):
        if json.dumps(self.cfg, sort_keys=True) != self.saved:
            a = messagebox.askyesnocancel("Blank Builder", "Save your changes to types.json before closing?")
            if a is None:
                return
            if a:
                self.save()
        self.root.destroy()


def default_list(path):
    return {"tone_target": [175, 34], "light": [-0.5, -0.6, 0.62]}.get(path, [0, 0])


def main():
    root = tk.Tk()
    root.geometry("1500x900")
    try:
        root.state("zoomed")                       # fill the screen on Windows
    except tk.TclError:
        try:
            root.attributes("-zoomed", True)       # the Linux (X11) spelling
        except tk.TclError:
            pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
