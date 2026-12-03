"""Card Blank Builder: fresh gold card blanks (frame + chrome, no card text) for
every type, all on Lilly's PSYCHIC geometry.

Run from PowerShell in the CardStudio folder:
    python tools\\blank_builder\\blank_builder.py                 # every type in types.json
    python tools\\blank_builder\\blank_builder.py --types psychic,magic --seed 7
    python tools\\blank_builder\\blank_builder_gui.py             # small window

Writes only to exports\\_REVIEW\\blank_builder_<timestamp>\\ (or --out, which may not
be inside assets\\ or engine\\). Never touches assets\\blanks, masks, cards.json, the
engine or other tools. Same seed + same types.json + same inputs = same pixels.
See README.md in this folder.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import zlib
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]                     # ...\CardStudio
H, W = 1632, 1216
LUMW = np.array([0.114, 0.587, 0.299], np.float32)   # BGR luminance weights
PROTECTED = ["assets", "engine", "Card Studio", "CardStudio_Lite"]

cv2.setNumThreads(1)                       # keeps float sums in the same order every run


# ----------------------------------------------------------------- helpers
def rpath(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def hex_bgr(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16)], np.float32)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:12]


def type_seed(seed: int, key: str, salt: str = "") -> int:
    return (int(seed) * 1000003 + zlib.crc32((key + "/" + salt).encode())) % (2 ** 32)


def layer_seed(seed: int, tcfg: dict, key: str, layer: str) -> int:
    """Seed for one layer of one type. A type may set its own "seed" (else the global seed) and a
    per-layer salt in "salts": {"frame": .., "art": .., "box": ..}; a reroll only changes that salt.
    With no seed/salt set this is exactly the seed earlier builds used."""
    base = int(tcfg.get("seed", seed))
    salt = str(tcfg.get("salts", {}).get(layer, ""))
    return type_seed(base, key, layer + (":" + salt if salt else ""))


# ---- optional layer cache (the editor turns it on so a slider only rebuilds what it touches)
CACHE_ON = False
_CACHE: dict = {}
_CACHE_MAX = 14


def cached(name, keyobj, fn):
    if not CACHE_ON:
        return fn()
    k = name + "|" + json.dumps(keyobj, sort_keys=True, default=str)
    if k in _CACHE:
        v = _CACHE.pop(k)
        _CACHE[k] = v                       # most recently used goes last
        return v
    v = fn()
    _CACHE[k] = v
    while len(_CACHE) > _CACHE_MAX:
        _CACHE.pop(next(iter(_CACHE)))
    return v


def file_key(p) -> list:
    p = rpath(p)
    return [str(p), p.stat().st_mtime_ns if p.exists() else 0]


def dump_config(cfg: dict) -> str:
    """types.json text: indented, but short lists of plain values kept on one line."""
    def fmt(v, ind):
        pad = " " * ind
        if isinstance(v, dict):
            if not v:
                return "{}"
            items = [f'{pad} {json.dumps(k)}: {fmt(x, ind + 1)}' for k, x in v.items()]
            return "{\n" + ",\n".join(items) + "\n" + pad + "}"
        if isinstance(v, list):
            flat = json.dumps(v)
            if len(flat) <= 110 and not any(isinstance(x, dict) for x in v):
                return flat
            items = [f"{pad} {fmt(x, ind + 1)}" for x in v]
            return "[\n" + ",\n".join(items) + "\n" + pad + "]"
        return json.dumps(v)
    return fmt(cfg, 0) + "\n"


def over(dst, col, a):
    a = a[..., None] if a.ndim == 2 else a
    return dst * (1 - a) + col * a


def ramp(t, stops):
    """stops: [(pos 0..1, BGR array)] -> HxWx3 float."""
    t = np.clip(t, 0, 1)
    xs = [s[0] for s in stops]
    out = np.empty(t.shape + (3,), np.float32)
    for c in range(3):
        out[..., c] = np.interp(t, xs, [float(s[1][c]) for s in stops])
    return out


def pct_stops(stops) -> list:
    """[[percentile, '#hex'], ...] -> [(0..1, BGR)] with the first stop at 0 and the last at 1."""
    p = np.array([float(s[0]) for s in stops])
    p = (p - p[0]) / max(p[-1] - p[0], 1e-6)
    return [(float(x), hex_bgr(s[1])) for x, s in zip(p, stops)]


def fbm(rng, octaves=6, base=6, pers=0.55):
    out = np.zeros((H, W), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        n = base * 2 ** o
        g = rng.standard_normal((int(n * H / W) + 2, n + 2)).astype(np.float32)
        out += amp * cv2.resize(g, (W, H), interpolation=cv2.INTER_CUBIC)
        tot += amp
        amp *= pers
    out /= tot
    return (out - out.mean()) / (out.std() + 1e-6)


_MX, _MY = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))


def warp(f, wx, wy, s):
    return cv2.remap(f, _MX + s * wx, _MY + s * wy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def rank_in(t, region):
    """Turn field t into 0..1 by its rank among the region's pixels (matches a colour histogram)."""
    vals = np.sort(t[region].ravel())
    return (np.searchsorted(vals, t.ravel()).reshape(t.shape) / max(len(vals), 1)).astype(np.float32)


def sample_bilinear(img, xs, ys):
    xs = np.clip(xs, 0, img.shape[1] - 1.001)
    ys = np.clip(ys, 0, img.shape[0] - 1.001)
    x0 = xs.astype(np.int32)
    y0 = ys.astype(np.int32)
    fx, fy = xs - x0, ys - y0
    a = img[y0, x0] * (1 - fx) + img[y0, x0 + 1] * fx
    b = img[y0 + 1, x0] * (1 - fx) + img[y0 + 1, x0 + 1] * fx
    return a * (1 - fy) + b * fy


def fit_circle(pts):
    """Algebraic least squares, then one pass dropping outliers. pts Nx2 -> (cx, cy, r, kept, med_residual)."""
    pts = np.asarray(pts, np.float64)
    if len(pts) < 12:
        return None

    def solve(p):
        x, y = p[:, 0], p[:, 1]
        A = np.c_[2 * x, 2 * y, np.ones_like(x)]
        c = np.linalg.lstsq(A, x * x + y * y, rcond=None)[0]
        r = np.sqrt(c[2] + c[0] ** 2 + c[1] ** 2)
        return c[0], c[1], r, np.abs(np.hypot(x - c[0], y - c[1]) - r)

    cx, cy, r, res = solve(pts)
    keep = res < max(1.5, 3 * np.median(res))
    cx, cy, r, res2 = solve(pts[keep])
    return float(cx), float(cy), float(r), float(keep.mean()), float(np.median(res2))


def crossings(rs, p, thr, start_i=0, rising=True):
    """First place after index start_i where profile p crosses thr (sub-pixel radius, index)."""
    idx = np.arange(len(p))
    cond = (p >= thr) if rising else (p < thr)
    j = np.where((idx > start_i) & cond)[0]
    if not len(j) or j[0] == 0:
        return None, None
    j = j[0]
    a, b = p[j - 1], p[j]
    f = (thr - a) / (b - a) if b != a else 0.0
    return rs[j - 1] + f * (rs[j] - rs[j - 1]), j


# ----------------------------------------------------------------- inputs
class Inputs:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        md = rpath(cfg["mask_dir"])
        self.mask_files = {k: md / v for k, v in cfg["masks"].items()}
        self.m = {}
        for k, p in self.mask_files.items():
            a = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
            if a is None:
                raise FileNotFoundError(p)
            if a.shape != (H, W):
                raise ValueError(f"{p.name} is {a.shape[1]}x{a.shape[0]}, expected {W}x{H}")
            self.m[k] = a.astype(np.float32) / 255.0        # soft alpha, never thresholded
        self.lilly_path = rpath(cfg["lilly"])
        self.lilly = cv2.imread(str(self.lilly_path)).astype(np.float32)
        if self.lilly.shape[:2] != (H, W):
            raise ValueError("Lilly's card is not 1216x1632")
        self.sections = [k for k in self.m if k not in ("frame", "trim", "outlines")]
        self.stack_max = np.max(np.stack(list(self.m.values())), 0)
        self.triangles, self.triangle_alpha = self._junction_triangles()
        self.rings = {side: ring_from_trim(self.m["trim"], self.m[side]) for side in ("icon_left", "icon_right")}

    def _junction_triangles(self):
        """Uncovered pockets between the type box and the power box (the two small junction triangles)."""
        gap = (self.stack_max < 0.5).astype(np.uint8)
        n, lab, st, _ = cv2.connectedComponentsWithStats(gap, connectivity=8)
        # the pockets sit between the type box and the power box (in x), within their height band
        ty, tx = np.nonzero(self.m["type"] > 0.5)
        py, px = np.nonzero(self.m["power"] > 0.5)
        x_lo, x_hi = tx.max() - 60, px.min() + 60
        y_lo, y_hi = min(ty.min(), py.min()) - 12, max(ty.max(), py.max()) + 12
        tri = np.zeros((H, W), np.float32)
        for i in range(1, n):
            x, y, w, h, area = st[i]
            if area < 2000 and x >= x_lo and x + w <= x_hi and y >= y_lo and y + h <= y_hi:
                tri[lab == i] = 1.0
        # soft weight that tucks 2 px under the neighbouring outline (outlines are drawn on top)
        alpha = cv2.GaussianBlur(cv2.dilate(tri, np.ones((5, 5), np.uint8)), (0, 0), 0.8)
        return tri > 0, np.clip(alpha, 0, 1)


def ring_from_trim(trim, icon_mask):
    """Medallion ring centre from the trim mask: inner and outer edge of the gold ring along 720 rays."""
    ys, xs = np.where(icon_mask > 0.5)
    c0 = (float(xs.mean()), float(ys.mean()))
    rs = np.arange(74, 124, 0.25, dtype=np.float32)
    inner, outer = [], []
    for t in np.linspace(0, 2 * np.pi, 720, endpoint=False):
        ct, st = np.cos(t), np.sin(t)
        p = sample_bilinear(trim, c0[0] + rs * ct, c0[1] + rs * st)
        ri, j = crossings(rs, p, 0.5, 0, True)
        if ri is None or ri < 80:
            continue
        inner.append((c0[0] + ri * ct, c0[1] + ri * st))
        ro, _ = crossings(rs, p, 0.5, j, False)
        if ro is not None and 6 < ro - ri < 22:
            outer.append((c0[0] + ro * ct, c0[1] + ro * st))
    fi, fo = fit_circle(inner), fit_circle(outer)
    if fi is None:
        raise RuntimeError("could not fit the medallion ring from the trim mask")
    if fo is not None and abs(fo[0] - fi[0]) < 3 and abs(fo[1] - fi[1]) < 3:
        cx, cy = (fi[0] + fo[0]) / 2, (fi[1] + fo[1]) / 2
    else:
        cx, cy = fi[0], fi[1]
    r_disc = float(np.sqrt((icon_mask > 0.5).sum() / np.pi))
    return {"cx": cx, "cy": cy, "r_inner": fi[2], "r_disc": r_disc, "inner_fit": fi, "outer_fit": fo}


# ----------------------------------------------------------------- frame textures
def stars_layer(rng, n, size=1.0):
    m = np.zeros((H, W), np.float32)
    x = rng.integers(0, W, n)
    y = rng.integers(0, H, n)
    v = rng.random(n) ** 3
    m[y, x] = v * 3.0
    return cv2.GaussianBlur(m, (0, 0), 0.8 * size) + cv2.GaussianBlur(m, (0, 0), 2.6 * size) * 0.55


def make_frame(key, tcfg, pal, region, seed):
    tex = tcfg.get("texture", {})
    img_path = tex.get("image")
    if img_path:                                       # hook: drop in an AI-made texture instead
        return cached("img", file_key(img_path), lambda: cover_image(rpath(img_path)))
    lseed = layer_seed(seed, tcfg, key, "frame")
    return cached("frame", [key, tex, pal["frame"], pal.get("accent"), lseed],
                  lambda: _procedural_frame(key, tex, pal, region, lseed))


def _procedural_frame(key, tex, pal, region, lseed):
    rng = np.random.default_rng(lseed)
    preset = tex.get("preset", "nebula")
    wv = float(tex.get("warp", 70))
    wx, wy = fbm(rng, 5, 2), fbm(rng, 5, 2)
    if preset in ("nebula", "storm"):
        t = warp(fbm(rng, 7, 3), wx, wy, wv) + 0.45 * warp(fbm(rng, 6, 5), wy, wx, wv * 0.6)
        t += float(tex.get("streaks", 0.4)) * np.clip(warp(fbm(rng, 6, 4), wx, wy, wv * 1.3), 0, None) ** 2
        if preset == "storm":
            ridge = (1 - np.abs(warp(fbm(rng, 6, 3), wy, wx, wv * 0.8))) ** 10
            t += float(tex.get("filaments", 1.6)) * ridge
    elif preset == "radiant":
        mott = warp(fbm(rng, 6, 4), wx, wy, wv)
        cx, cy = W * 0.5, H * 0.40
        ang = np.arctan2(_MY - cy, _MX - cx)
        rad = np.hypot((_MX - cx) / W, (_MY - cy) / H)
        rays = np.interp((ang + np.pi) / (2 * np.pi) * 720, np.arange(721),
                         np.r_[rng.standard_normal(720), 0]).astype(np.float32)
        rays = cv2.GaussianBlur(rays, (0, 0), 1.2)
        t = 0.8 * mott + float(tex.get("rays", 0.6)) * rays - 1.6 * rad
    elif preset == "fabric":
        mott = fbm(rng, 5, 5)
        per = float(tex.get("weave_px", 3.4))
        weave = np.sin(2 * np.pi * _MX / per) * np.sin(2 * np.pi * _MY / per)
        th = cv2.GaussianBlur(rng.standard_normal((H, W)).astype(np.float32), (0, 0), 0.5)
        threads = cv2.blur(th, (15, 1)) + cv2.blur(th, (1, 15))
        t = mott * float(tex.get("mottle", 1.0)) + float(tex.get("weave", 0.35)) * weave + 0.6 * threads
    elif preset == "brushed":
        n = rng.standard_normal((H, W)).astype(np.float32)
        t = cv2.blur(n, (61, 1)) * 4 + 0.6 * fbm(rng, 5, 4)
    else:
        raise ValueError(f"{key}: unknown texture preset {preset!r}")
    frame = ramp(rank_in(t, region) ** float(tex.get("gamma", 1.0)), pct_stops(pal["frame"]))
    acc = hex_bgr(pal.get("accent", "#ffffff"))
    if tex.get("stars", 0):
        frame += np.clip(stars_layer(rng, int(tex["stars"]), float(tex.get("star_size", 1.0))), 0, 1.4)[..., None] * acc
    if tex.get("embers", 0):
        frame += np.clip(stars_layer(rng, int(tex["embers"])), 0, 1.5)[..., None] * hex_bgr(tex.get("ember_colour", "#ff9640"))
    return np.clip(frame, 0, 255)


def cover_image(p: Path):
    im = cv2.imread(str(p))
    if im is None:
        raise FileNotFoundError(p)
    s = max(W / im.shape[1], H / im.shape[0])
    im = cv2.resize(im, (int(np.ceil(im.shape[1] * s)), int(np.ceil(im.shape[0] * s))), interpolation=cv2.INTER_AREA)
    y0, x0 = (im.shape[0] - H) // 2, (im.shape[1] - W) // 2
    return im[y0:y0 + H, x0:x0 + W].astype(np.float32)


def make_art(key, tcfg, pal, seed):
    a = tcfg.get("art", {})
    if a.get("image"):
        return cached("img", file_key(a["image"]), lambda: cover_image(rpath(a["image"])))
    lseed = layer_seed(seed, tcfg, key, "art")
    return cached("art", [a, pal["art"], lseed], lambda: _procedural_art(a, pal, lseed))


def _procedural_art(a, pal, lseed):
    rng = np.random.default_rng(lseed)
    dim = float(a.get("dim", 0.45))
    cols = [hex_bgr(c) * dim for c in pal["art"]]
    cx, cy = 608, 654
    rr = np.sqrt(((_MX - cx) / 520) ** 2 + ((_MY - cy) / 480) ** 2)
    art = ramp(1 - np.clip(rr, 0, 1.3) / 1.3, [(0.0, cols[0]), (0.6, cols[1]), (1.0, cols[2])])
    return art + fbm(rng, 5, 8)[..., None] * float(a.get("noise", 1.5))


def box_fill(colour, alpha, tex, shade=14.0, edge=0.28):
    d = cv2.distanceTransform((alpha >= 0.5).astype(np.uint8), cv2.DIST_L2, 5)
    inner = 1 - edge * np.exp(-d / shade)                  # slightly darker toward the edges
    return colour[None, None, :] * (tex * inner)[..., None]


# ----------------------------------------------------------------- trim
METALS = {   # BGR stops for the shading value 0..1
    "gold": [(0.0, (40, 66, 104)), (0.2, (72, 115, 160)), (0.4, (87, 136, 183)), (0.6, (119, 179, 220)),
             (0.8, (135, 195, 231)), (1.0, (166, 220, 244))],
    "silver": [(0.0, (52, 50, 48)), (0.3, (120, 116, 112)), (0.6, (180, 176, 172)), (0.85, (214, 210, 206)),
               (1.0, (246, 244, 242))],
    "iron": [(0.0, (26, 26, 28)), (0.35, (66, 66, 70)), (0.7, (110, 110, 116)), (1.0, (170, 170, 176))],
    "emerald": [(0.0, (30, 60, 20)), (0.3, (60, 120, 40)), (0.6, (110, 180, 80)), (0.85, (160, 220, 130)),
                (1.0, (210, 245, 200))],
}


def trim_settings(cfg: dict, tcfg: dict) -> dict:
    """Global "trim" with the type's own "trim" keys on top; the chosen photo material (if any) as "_material"."""
    tc = {**cfg.get("trim", {}), **tcfg.get("trim", {})}
    mat = cfg.get("materials", {}).get(tc.get("metal", "gold"))
    if mat and tc.get("metal") not in METALS:
        tc["_material"] = {**mat, "_file": file_key(mat["image"])}
    return tc


def material_names(cfg: dict) -> list:
    return list(METALS) + [k for k in cfg.get("materials", {}) if k not in METALS]


def _material_photo(mat):
    """The texture photo (cropped to its usable part), read-only."""
    im = cv2.imread(str(rpath(mat["image"])))
    if im is None:
        raise FileNotFoundError(mat["image"])
    c = mat.get("crop")                                    # fractions [x0, y0, x1, y1] of the photo
    if c:
        h, w = im.shape[:2]
        im = im[int(c[1] * h):int(c[3] * h), int(c[0] * w):int(c[2] * w)]
    return im.astype(np.float32)


def material_stops(mat, n=9):
    """Colour ramp from the photo: the mean colour of each brightness band, darkest to brightest."""
    def calc():
        im = _material_photo(mat).reshape(-1, 3)
        lum = im @ LUMW
        edges = np.percentile(lum, np.linspace(1, 99.5, n + 1))
        stops = []
        for i in range(n):
            sel = (lum >= edges[i]) & (lum <= edges[i + 1])
            stops.append((i / (n - 1), im[sel].mean(0) if sel.any() else im.mean(0)))
        return stops
    return cached("mstops", [mat["_file"], mat.get("crop"), n], calc)


def material_pattern(mat):
    """The photo's own detail (facets, grain) tiled over the card, as a -1..1 height-like field."""
    def calc():
        im = _material_photo(mat)
        s = float(mat.get("scale", 0.5))
        im = cv2.resize(im, (max(8, int(im.shape[1] * s)), max(8, int(im.shape[0] * s))), interpolation=cv2.INTER_AREA)
        lum = im @ LUMW
        reps = (int(np.ceil(H / lum.shape[0])), int(np.ceil(W / lum.shape[1])))
        t = np.tile(lum, reps)[:H, :W]
        t = t - cv2.GaussianBlur(t, (0, 0), 12)            # keep the detail, drop the slow light falloff
        return np.clip(t / (3 * t.std() + 1e-3), -1, 1).astype(np.float32)
    return cached("mpat", [mat["_file"], mat.get("crop"), mat.get("scale", 0.5)], calc)


def code_pattern(style, dV, lseed, size=1.0):
    """Code-drawn detail for a material, -1..1: facets (gems), grain (wood), speckle (stone), gloss (blood)."""
    def calc():
        rng = np.random.default_rng(lseed)
        if style == "facets":                              # flat cut faces with bright edges between them
            step = max(6, int(22 * size))
            n = (H // step) * (W // step)
            px = rng.integers(0, W, n)
            py = rng.integers(0, H, n)
            src = np.full((H, W), 255, np.uint8)
            src[py, px] = 0
            dist, lab = cv2.distanceTransformWithLabels(src, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
            k = lab.max() + 1
            cx = np.zeros(k, np.float32)
            cy = np.zeros(k, np.float32)
            ys, xs = np.nonzero(src == 0)
            cx[lab[ys, xs]], cy[lab[ys, xs]] = xs, ys
            base, gxr, gyr = rng.uniform(-0.7, 0.7, k), rng.normal(0, 1, k) / step, rng.normal(0, 1, k) / step
            face = base[lab] + gxr[lab] * (_MX - cx[lab]) + gyr[lab] * (_MY - cy[lab])
            lap = cv2.Laplacian(lab.astype(np.float32), cv2.CV_32F)
            edge = cv2.GaussianBlur((np.abs(lap) > 0).astype(np.float32), (0, 0), 0.6)
            out = np.clip(face, -1, 1) * 0.8 + edge * 0.9
        elif style == "grain":                             # lines running along the ribbon, with knots and streaks
            warp = fbm(rng, 4, 10) * 1.6
            out = np.sin(dV * (2.2 / size) + warp) * 0.6 + fbm(rng, 3, 40) * 0.35
        elif style == "speckle":                           # fine grit over soft mottling
            grit = cv2.GaussianBlur(rng.standard_normal((H, W)).astype(np.float32), (0, 0), 0.7 * size)
            out = grit / (grit.std() + 1e-6) * 0.45 + fbm(rng, 4, 12) * 0.45
        else:                                              # gloss: slow, deep variation only
            out = fbm(rng, 3, 6) * 0.7
        return np.clip(out, -1, 1).astype(np.float32)
    return cached("cpat", [style, lseed, size], calc)


def lab_stats(bgr, core):
    """Mean L, sd L, mean a, mean b (OpenCV float Lab: L 0..100) on the core pixels."""
    lab = cv2.cvtColor(np.clip(bgr / 255.0, 0, 1).astype(np.float32), cv2.COLOR_BGR2Lab)[core]
    return [float(lab[:, 0].mean()), float(lab[:, 0].std()), float(lab[:, 1].mean()), float(lab[:, 2].mean())]


def colour_adjust(trim, core, tc, info):
    """Optional trim colour settings (any metal): brightness / contrast = Lab L mean / sd on the trim core
    (0 or missing = leave), saturation (x), hue (degrees). Done on the base metal, before the shine."""
    br, ct = float(tc.get("brightness", 0) or 0), float(tc.get("contrast", 0) or 0)
    sat, hue = float(tc.get("saturation", 1.0)), float(tc.get("hue", 0.0))
    if not br and not ct and sat == 1.0 and hue == 0.0:
        return trim
    lab = cv2.cvtColor(np.clip(trim / 255.0, 0, 1).astype(np.float32), cv2.COLOR_BGR2Lab)
    L = lab[..., 0]
    m0, s0 = float(L[core].mean()), float(L[core].std())
    if br or ct:
        lab[..., 0] = np.clip((L - m0) / max(s0, 1e-3) * (ct or s0) + (br or m0), 0, 100)
    if sat != 1.0 or hue != 0.0:
        c, sn = np.cos(np.radians(hue)), np.sin(np.radians(hue))
        a, b = lab[..., 1].copy(), lab[..., 2].copy()
        lab[..., 1] = np.clip((a * c - b * sn) * sat, -127, 127)
        lab[..., 2] = np.clip((a * sn + b * c) * sat, -127, 127)
    info["colour_adjust"] = {"brightness": br, "contrast": ct, "saturation": sat, "hue": hue}
    return cv2.cvtColor(lab, cv2.COLOR_Lab2BGR) * 255.0


def make_trim(inp: Inputs, tcfg, gcfg, seed, key):
    tc = trim_settings(gcfg, tcfg)
    return cached("trim", [tc, seed], lambda: _make_trim(inp, tc, seed))


def _make_trim(inp: Inputs, tc, seed):
    rng = np.random.default_rng(type_seed(seed, "trim", str(tc.get("seed_salt", ""))))
    TR, OU = inp.m["trim"], inp.m["outlines"]
    V = np.clip(TR * (1 - OU), 0, 1)                       # the visible gold
    dV = cv2.distanceTransform((V >= 0.5).astype(np.uint8), cv2.DIST_L2, 5)
    R = float(tc.get("ribbon_radius", 4.5))
    prof = np.where(dV < R, np.sqrt(np.clip(1 - (1 - dV / R) ** 2, 0, 1)), 1.0).astype(np.float32)
    dome = np.zeros((H, W), np.float32)
    for sp in tc.get("spirals", []):
        x, y, s = sp[0], sp[1], (sp[2] if len(sp) > 2 else 13.0)
        h = sp[3] if len(sp) > 3 else 1.0
        dome += h * np.exp(-(((_MX - x) ** 2 + (_MY - y) ** 2) / (2 * s * s)))
    hgt = prof + dome * float(tc.get("spiral_height", 3.2)) + float(tc.get("undulation", 0.18)) * fbm(rng, 4, 14)
    hgt = cv2.GaussianBlur(hgt, (0, 0), 0.9)
    gx = cv2.Sobel(hgt, cv2.CV_32F, 1, 0, ksize=3) / 8
    gy = cv2.Sobel(hgt, cv2.CV_32F, 0, 1, ksize=3) / 8
    k = float(tc.get("bump", 4.2))
    nx, ny, nz = -gx * k, -gy * k, np.ones_like(hgt)
    nn = np.sqrt(nx ** 2 + ny ** 2 + nz ** 2)
    nx, ny, nz = nx / nn, ny / nn, nz / nn
    L = np.array(tc.get("light", [-0.5, -0.6, 0.62]), np.float64)   # from the upper left
    L /= np.linalg.norm(L)
    lam = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1)
    Hv = L + np.array([0, 0, 1.0])
    Hv /= np.linalg.norm(Hv)
    spec = np.clip(nx * Hv[0] + ny * Hv[1] + nz * Hv[2], 0, 1) ** float(tc.get("shine", 28))
    ao = np.clip(dV / 3.0, 0, 1) ** 0.7                    # darker lows next to the outlines
    drift = fbm(rng, 5, 18)
    sc = cv2.GaussianBlur(rng.standard_normal((H, W)).astype(np.float32), (0, 0), 0.6)
    scuff = cv2.filter2D(sc, -1, np.ones((1, 9), np.float32) / 9) * 0.6 + \
        cv2.filter2D(sc, -1, np.eye(7, dtype=np.float32) / 7) * 0.6
    pits = cv2.GaussianBlur((rng.random((H, W)) < 0.004).astype(np.float32), (0, 0), 0.8) * 6
    wear = float(tc.get("wear", 1.0))
    tt = (-0.12 + 0.95 * lam * ao + 0.10 * prof + 0.08 * ao + wear * (0.07 * drift + 0.04 * scuff * (0.5 + prof)
          - 0.06 * np.clip(pits, 0, 1)))
    metal = tc.get("metal", "gold")
    mat = tc.get("_material")
    if mat:                                                # photo material: its colours, plus its facets/grain
        gain = float(tc.get("pattern_gain", 1.0)) * (0.4 + 0.6 * prof)
        if tc.get("detail", mat.get("detail", "photo")) == "code":       # detail drawn by code instead of the photo
            lseed = type_seed(seed, "detail", str(tc.get("seed_salt", "")))
            tt = tt + float(mat.get("code_pattern", 0.3)) * gain * code_pattern(
                mat.get("code_style", "gloss"), dV, lseed, float(mat.get("code_size", 1.0)))
        else:
            tt = tt + float(mat.get("pattern", 0.25)) * gain * material_pattern(mat)
        stops = material_stops(mat)
    else:
        stops = [(p, np.array(c, np.float32)) for p, c in METALS.get(metal, METALS["gold"])]
    trim = ramp(tt, stops)                                 # the base metal (light + wear), no shine yet
    info = {"metal": metal}
    tgt = tc.get("tone_target") if metal == "gold" else (mat or {}).get("tone_target", tc.get("tone_target_" + metal))
    core = trim_core(inp)
    lum = trim @ LUMW
    m0, s0 = float(lum[core].mean()), float(lum[core].std())
    info["tone_before"] = [round(m0, 1), round(s0, 1)]
    if mat and not tgt:                                    # photo material: keep its look, but lift very dark or flat ones
        tgt = [max(m0, float(mat.get("min_mean", 80))), max(s0, float(mat.get("min_sd", 28)))]
    if tgt:                                                # match the base metal to the tone target (mean, sd)
        new = (lum - m0) / max(s0, 1e-3) * float(tgt[1]) + float(tgt[0])
        trim = trim * (np.clip(new, 1, 400) / np.maximum(lum, 1))[..., None]
    trim = colour_adjust(trim, core, tc, info)
    lum = np.clip(trim, 0, 255) @ LUMW
    info["tone_after"] = [round(float(lum[core].mean()), 1), round(float(lum[core].std()), 1)]
    # specular glints go on after the match so they stay bright (warm white, BGR)
    gain = float(tc.get("spec_gain", 34))
    tint = (mat or {}).get("spec_tint", [1.0, 1.0, 1.0] if mat else [1.0, 1.06, 0.88])   # BGR
    trim = trim + (spec * prof)[..., None] * (gain * np.array(tint, np.float32))
    trim = np.clip(trim, 0, 255)
    lum = trim @ LUMW
    info["tone_with_shine"] = [round(float(lum[core].mean()), 1), round(float(lum[core].std()), 1)]
    return trim, info


def trim_core(inp: Inputs):
    V = inp.m["trim"] * (1 - inp.m["outlines"])
    return cv2.erode((V > 0.9).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0


def antialias(m, s=0.65):
    """Render-time edge softening of the trim/outline alpha (mask files are not changed)."""
    b = cv2.GaussianBlur(m, (0, 0), s)
    return np.clip((b - 0.5) * 1.25 + 0.5, 0, 1)


# ----------------------------------------------------------------- medallions
def source_ring(lum, c0):
    """Ring centre in a source card: the dark line inside the gold ring, then the rising edge to gold."""
    rs = np.arange(76, 120, 0.25, dtype=np.float32)
    g = cv2.GaussianBlur(lum, (0, 0), 0.8)
    pts = []
    for t in np.linspace(0, 2 * np.pi, 720, endpoint=False):
        ct, st = np.cos(t), np.sin(t)
        p = sample_bilinear(g, c0[0] + rs * ct, c0[1] + rs * st)
        m = (rs > 80) & (rs < 102)
        dk = int(np.where(m)[0][np.argmin(p[m])])
        lo = p[dk]
        hi = p[dk:dk + 40].max()
        if lo > 60 or hi - lo < 50:
            continue
        r, _ = crossings(rs, p, (lo + hi) / 2, dk, True)
        if r is not None and r - rs[dk] < 8:
            pts.append((c0[0] + r * ct, c0[1] + r * st))
    return fit_circle(pts)


def disc_edge(lum, cx, cy, r_gold):
    """Radius where the icon disc meets the source's own dark line (dark lines differ in width per blank)."""
    rs = np.arange(60, r_gold + 2, 0.25, dtype=np.float32)
    g = cv2.GaussianBlur(lum, (0, 0), 0.8)
    found = []
    for t in np.linspace(0, 2 * np.pi, 360, endpoint=False):
        ct, st = np.cos(t), np.sin(t)
        p = sample_bilinear(g, cx + rs * ct, cy + rs * st)
        lo = p[-24:].min()
        k = len(p) - 24 + int(np.argmin(p[-24:]))
        hi = np.median(p[max(0, k - 60):max(1, k - 20)])
        if hi - lo < 35:
            continue                      # disc as dark as the line here: no edge to see
        thr = lo + 0.5 * (hi - lo)
        j = k
        while j > 0 and p[j] < thr:
            j -= 1
        if 0 < rs[k] - rs[j] <= 14:
            found.append(rs[j])
    if len(found) < 60:
        return r_gold - 5.0, len(found)
    return float(np.median(found)), len(found)


def star_centre(lum, cx, cy, r):
    """Fit a pentagram (5 straight strokes) to the dark strokes; centre = centroid of the five outer tips."""
    g = cv2.GaussianBlur(lum.astype(np.float32), (0, 0), 0.8)
    bh = cv2.morphologyEx(g, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    fr = np.linspace(0.12, 0.88, 80, dtype=np.float32)

    def score(x, y, R, th):
        a = th + 2 * np.pi * np.arange(5) / 5
        tx, ty = x + R * np.cos(a), y + R * np.sin(a)
        i, j = np.arange(5), (np.arange(5) + 2) % 5
        xs = tx[i, None] + fr[None] * (tx[j] - tx[i])[:, None]
        ys = ty[i, None] + fr[None] * (ty[j] - ty[i])[:, None]
        return float(sample_bilinear(bh, xs.ravel(), ys.ravel()).mean())

    best = None
    for th in np.deg2rad(np.arange(54, 126, 4)):
        for R in np.arange(0.62 * r, 0.98 * r, 3):
            for dx in range(-24, 25, 4):
                for dy in range(-24, 25, 4):
                    s = score(cx + dx, cy + dy, R, th)
                    if best is None or s > best[0]:
                        best = (s, cx + dx, cy + dy, R, th)
    s, x, y, R, th = best
    steps = [2.0, 2.0, 2.0, np.deg2rad(2.0)]
    p = [x, y, R, th]
    for _ in range(40):
        improved = False
        for i in range(4):
            for sgn in (1, -1):
                q = list(p)
                q[i] += sgn * steps[i]
                v = score(*q)
                if v > s:
                    s, p, improved = v, q, True
        if not improved:
            steps = [v / 2 for v in steps]
            if steps[0] < 0.05:
                break
    a = p[3] + 2 * np.pi * np.arange(5) / 5
    tips = np.c_[p[0] + p[2] * np.cos(a), p[1] + p[2] * np.sin(a)]
    return float(tips[:, 0].mean()), float(tips[:, 1].mean()), {"score": round(s, 2), "tips": tips.round(1).tolist(),
                                                                "radius": round(float(p[2]), 1)}


def icon_silhouette(src, cx, cy, r):
    """The icon's shape: pixels that stand out from the disc's own background, holes filled,
    thin arcs along the rim (embossed disc edges) dropped."""
    yy, xx = np.mgrid[:src.shape[0], :src.shape[1]].astype(np.float32)
    d = np.hypot(xx - cx, yy - cy)
    rim = (d > r - 12) & (d < r - 3)
    disc = d < r - 3
    bg = np.median(src[rim], axis=0)
    dist = np.linalg.norm(src - bg, axis=2)
    v = np.clip(dist[disc], 0, 255).astype(np.uint8)
    thr, _ = cv2.threshold(v.reshape(-1, 1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    fg = ((dist > thr) & disc).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    keep = np.zeros_like(fg)
    big = st[1:, cv2.CC_STAT_AREA].max() if n > 1 else 0
    outer = d > r - 26
    for i in range(1, n):
        comp = lab == i
        if st[i, cv2.CC_STAT_AREA] < max(60, 0.02 * big):
            continue
        if (comp & outer).sum() > 0.6 * comp.sum():
            continue                      # an arc hugging the rim, not part of the icon
        keep[comp] = 1
    ff = keep.copy()                      # fill holes
    m = np.zeros((ff.shape[0] + 2, ff.shape[1] + 2), np.uint8)
    cv2.floodFill(ff, m, (0, 0), 1)
    return (keep | (1 - ff)).astype(bool), float(thr)


def icon_centre(src, cx, cy, r, how):
    """Visual centre of a non-star icon: 'bbox' = middle of the silhouette's box, 'centroid' = its centre of mass."""
    sil, thr = icon_silhouette(src, cx, cy, r)
    ys, xs = np.nonzero(sil)
    if len(xs) < 300:
        return cx, cy, {"fg_px": int(len(xs)), "note": "icon shape not found; kept the ring centre"}
    if how == "centroid":
        x, y = float(xs.mean()), float(ys.mean())
    else:
        x, y = float(xs.min() + xs.max() + 1) / 2.0, float(ys.min() + ys.max() + 1) / 2.0
    return x, y, {"fg_px": int(len(xs)), "icon_box_in_crop": [int(xs.min()), int(ys.min()), int(xs.max()) + 1,
                                                                 int(ys.max()) + 1]}


def make_icon_image(inp: Inputs, tcfg, key):
    """Clean transparent icon file (icon.image) placed in Lilly's rings. A full disc fills the opening (slightly
    over, so its rim hides under the dark line); an emblem sits on the box colour. icon.mirror_right flips the
    right-hand copy (e.g. PHYSICAL's fists), icon.mirror_left the left-hand one."""
    icfg = tcfg.get("icon", {})
    p = rpath(icfg["image"])
    im = cv2.imread(str(p), cv2.IMREAD_UNCHANGED)
    if im is None:
        raise FileNotFoundError(p)
    if im.ndim == 2:
        im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGRA)
    if im.shape[2] == 3:
        im = np.dstack([im, np.full(im.shape[:2], 255, np.uint8)])
    rgb, a = im[..., :3].astype(np.float32), im[..., 3].astype(np.float32) / 255.0
    h, w = a.shape
    yy, xx = np.mgrid[:h, :w]
    inside = np.hypot(xx - (w - 1) / 2, yy - (h - 1) / 2) < min(h, w) * 0.45
    kind = icfg.get("image_kind") or ("disc" if a[inside].mean() > 0.97 else "emblem")
    size = float(icfg.get("image_size", 1.06 if kind == "disc" else 0.95))
    pal = tcfg["palette"]
    bg_col = hex_bgr(icfg.get("bg", pal.get("box")))
    layer = np.zeros((H, W, 3), np.float32)
    info = {"image": str(icfg["image"]), "kind": kind, "size": size, "mode": "image"}
    for side in ("icon_left", "icon_right"):
        tgt = inp.rings[side]
        Tx, Ty = tgt["cx"], tgt["cy"]
        nud = list(icfg.get("nudge", [0, 0]))
        flip = bool(icfg.get("mirror_right" if side == "icon_right" else "mirror_left", False))
        if side == "icon_right" and icfg.get("mirror_nudge", True):
            nud = [-nud[0], nud[1]]
        src_rgb, src_a = (rgb[:, ::-1].copy(), a[:, ::-1].copy()) if flip else (rgb, a)
        s = 2 * tgt["r_disc"] * size / w
        # premultiplied (no dark fringe), shrink with area averaging to about twice the final size, then place with sub-pixel accuracy
        sw = max(8, min(w, int(round(w * s * 2))))
        small = cv2.resize(np.dstack([src_rgb * src_a[..., None], src_a * 255]), (sw, sw * h // w), interpolation=cv2.INTER_AREA)
        s2 = 2 * tgt["r_disc"] * size / small.shape[1]
        M = np.float32([[s2, 0, Tx + nud[0] - s2 * (small.shape[1] - 1) / 2],
                        [0, s2, Ty + nud[1] - s2 * (small.shape[0] - 1) / 2]])
        sm = cv2.warpAffine(small, M, (W, H), flags=cv2.INTER_CUBIC)
        fg, al = sm[..., :3], np.clip(sm[..., 3] / 255.0, 0, 1)
        sel = (inp.m[side] > 0).astype(np.float32)
        d = cv2.distanceTransform((inp.m[side] >= 0.5).astype(np.uint8), cv2.DIST_L2, 5)
        bg = bg_col[None, None, :] * (1 - 0.30 * np.exp(-d / 12.0))[..., None]   # recessed disc, darker rim
        layer += (fg + bg * (1 - al[..., None])) * sel[..., None]       # fg is premultiplied
        info[side] = {"ring_target": [round(Tx, 2), round(Ty, 2), round(tgt["r_inner"], 2)],
                      "scale": round(s, 4), "nudge": nud, "mirrored": bool(flip)}
    return np.clip(layer, 0, 255), info


def make_medallions(inp: Inputs, tcfg, key):
    icfg = tcfg.get("icon", {})
    if icfg.get("image"):
        return make_icon_image(inp, tcfg, key)
    src_path = rpath(icfg["source"])
    if not src_path.exists() and icfg.get("fallback"):
        src_path = rpath(icfg["fallback"])
    src = cv2.imread(str(src_path))
    if src is None:
        raise FileNotFoundError(src_path)
    if src.shape[:2] != (H, W):
        src = cv2.resize(src, (W, H), interpolation=cv2.INTER_AREA)
    src = src.astype(np.float32)
    lum = src @ LUMW
    layer = np.zeros((H, W, 3), np.float32)
    info = {"source": str(src_path.relative_to(ROOT)) if src_path.is_relative_to(ROOT) else str(src_path),
            "mode": icfg.get("centre", "bbox")}
    for side in ("icon_left", "icon_right"):
        tgt = inp.rings[side]
        Tx, Ty, Tr = tgt["cx"], tgt["cy"], tgt["r_inner"]
        f = source_ring(lum, (Tx, Ty))
        if f is not None:
            f2 = source_ring(lum, (f[0], f[1]))
            f = f2 or f
        if f is None or f[3] < 0.5:
            Sx, Sy, Sr = Tx, Ty, Tr
            ring_note = "source ring not found; assumed Lilly's position"
        else:
            Sx, Sy, Sr = f[0], f[1], f[2]
            ring_note = f"source ring fit kept {f[3]:.0%}, median residual {f[4]:.2f} px"
        # crop and fill everything outside the disc from the disc itself, so a shift never drags gold in
        half = 118
        x0, y0 = int(round(Sx)) - half, int(round(Sy)) - half
        crop = np.zeros((2 * half, 2 * half, 3), np.float32)
        sx0, sy0 = max(0, x0), max(0, y0)
        sx1, sy1 = min(W, x0 + 2 * half), min(H, y0 + 2 * half)
        crop[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = src[sy0:sy1, sx0:sx1]
        ccx, ccy = Sx - x0, Sy - y0
        yy, xx = np.mgrid[:2 * half, :2 * half].astype(np.float32)
        r_disc, n_edge = disc_edge(src @ LUMW, Sx, Sy, Sr) if f is not None else (Sr - 5.0, 0)
        r_disc = min(r_disc, Sr - 3.0)
        outside = (np.hypot(xx - ccx, yy - ccy) > r_disc - 1.0).astype(np.uint8)
        crop8 = cv2.inpaint(np.clip(crop, 0, 255).astype(np.uint8), outside, 6, cv2.INPAINT_TELEA)
        crop = crop8.astype(np.float32)
        mode = icfg.get("centre", "bbox")
        clum = crop @ LUMW
        if mode == "star_tips":
            ix, iy, extra = star_centre(clum, ccx, ccy, r_disc)
        elif mode in ("bbox", "centroid"):
            ix, iy, extra = icon_centre(crop, ccx, ccy, r_disc, mode)
        else:                                          # "ring": keep the artist's own centring
            ix, iy, extra = ccx, ccy, {}
        nud = icfg.get("nudge", [0, 0])
        if side == "icon_right" and icfg.get("mirror_nudge", True):
            nud = [-nud[0], nud[1]]
        off = (ix - ccx, iy - ccy)
        lim = float(icfg.get("max_shift", 24))
        clamp = (abs(off[0]) > lim or abs(off[1]) > lim)
        off_used = (float(np.clip(off[0], -lim, lim)), float(np.clip(off[1], -lim, lim)))
        # scale so the source disc fills Lilly's disc (inside her dark line)
        s = tgt["r_disc"] / r_disc if icfg.get("scale_to_ring", True) else 1.0
        # icon centre (crop coords) -> target ring centre (+ nudge); scale about that point
        icx, icy = ccx + off_used[0], ccy + off_used[1]
        M = np.float32([[s, 0, Tx + nud[0] - s * icx], [0, s, Ty + nud[1] - s * icy]])
        layer += cv2.warpAffine(crop, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE) \
            * (inp.m[side] > 0)[..., None]
        info[side] = {"ring_target": [round(Tx, 2), round(Ty, 2), round(Tr, 2)],
                      "ring_source": [round(Sx, 2), round(Sy, 2), round(Sr, 2)], "ring_note": ring_note,
                      "disc_radius_source": round(r_disc, 2), "disc_edge_rays": n_edge,
                      "icon_offset_in_source": [round(off[0], 2), round(off[1], 2)],
                      "clamped": bool(clamp), "nudge": nud, "scale": round(s, 4), **extra}
    return np.clip(layer, 0, 255), info


# ----------------------------------------------------------------- one blank
def box_texture(bx, bseed):
    rng = np.random.default_rng(bseed)
    wx, wy = fbm(rng, 5, 2), fbm(rng, 5, 2)
    return 1 + float(bx.get("texture", 0.05)) * fbm(rng, 6, 10) + float(bx.get("texture2", 0.03)) * warp(fbm(rng, 5, 4), wx, wy, 40)


def build_type(inp: Inputs, cfg: dict, key: str, seed: int):
    t0 = time.time()
    tcfg = cfg["types"][key]
    pal = tcfg["palette"]
    m = inp.m
    frame_region = m["frame"] > 0.5
    layers, weights = {}, {}
    layers["frame"] = make_frame(key, tcfg, pal, frame_region, seed)
    weights["frame"] = m["frame"]
    layers["art"] = make_art(key, tcfg, pal, seed)
    weights["art"] = m["art"]
    bx = tcfg.get("boxes", {})
    bseed = layer_seed(seed, tcfg, key, "box")
    tex = cached("boxtex", [bx.get("texture", 0.05), bx.get("texture2", 0.03), bseed], lambda: box_texture(bx, bseed))
    box_col = hex_bgr(pal["box"])
    power_col = hex_bgr(pal.get("power", pal["box"]))
    shade, edge = float(bx.get("edge_px", 14)), float(bx.get("edge_dark", 0.28))
    layers["banner"] = box_fill(hex_bgr(pal.get("banner", pal["box"])), m["banner"], tex, shade, edge)
    layers["type"] = box_fill(box_col, m["type"], tex, shade, edge)
    layers["power"] = box_fill(power_col, m["power"], tex, shade, edge)
    layers["triangles"] = box_fill(box_col, np.maximum(inp.triangles.astype(np.float32), m["type"]), tex, shade, edge)
    for k in ("banner", "type", "power"):
        weights[k] = m[k]
    weights["triangles"] = inp.triangle_alpha
    layers["title"] = inp.lilly                     # Lilly's pixels exactly
    layers["description"] = inp.lilly
    weights["title"], weights["description"] = m["title"], m["description"]
    icfg = tcfg.get("icon", {})
    med, med_info = cached("icon", [key, icfg, file_key(icfg.get("source", "")), file_key(icfg.get("fallback", "x")),
                                   file_key(icfg.get("image", "x")), pal.get("box") if icfg.get("image") else None],
                           lambda: make_medallions(inp, tcfg, key))
    layers["icons"] = med
    weights["icons"] = np.maximum(m["icon_left"], m["icon_right"])
    trim, trim_info = make_trim(inp, tcfg, cfg, seed, key)
    TRr, OUr = antialias(m["trim"]), antialias(m["outlines"])
    out_col = hex_bgr(cfg.get("outline_colour", "#0c0508"))

    # composite: outlines over trim over everything else; the lower layers share what is left by
    # their own soft weights (normalised), so a seam between two of them never shows a dark fringe
    a_out = OUr
    a_trim = TRr * (1 - a_out)
    rest = np.clip(1 - a_out - a_trim, 0, 1)
    wsum = sum(weights.values())
    lower = sum(layers[k] * weights[k][..., None] for k in weights)
    empty = wsum < 1e-3
    lower = np.where(empty[..., None], layers["frame"], lower / np.maximum(wsum, 1e-3)[..., None])
    img = lower * rest[..., None] + trim * a_trim[..., None] + out_col * a_out[..., None]
    # name plate + description: Lilly's pixels exactly wherever their mask is fully on
    exact = (m["title"] >= 1.0) | (m["description"] >= 1.0)
    img = np.where(exact[..., None], inp.lilly, img)
    out = np.clip(np.round(img), 0, 255).astype(np.uint8)
    return out, {"trim": trim_info, "medallions": med_info, "seconds": round(time.time() - t0, 1)}


# ----------------------------------------------------------------- QC
def box_qc(inp: Inputs, cfg):
    ref = cfg.get("lilly_boxes", {})
    tol = float(cfg.get("qc", {}).get("box_tolerance_px", 6))
    OU = inp.m["outlines"] > 0.5
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))
    res = {}
    for name, sec in (("art", "art"), ("name", "title"), ("type", "type"), ("description", "description"), ("power", "power")):
        m = inp.m[sec] > 0.5
        ys, xs = np.nonzero(m)
        inner = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
        withline = m | ((cv2.dilate(m.astype(np.uint8), k) > 0) & OU)
        ys2, xs2 = np.nonzero(withline)
        outer = [int(xs2.min()), int(ys2.min()), int(xs2.max()) + 1, int(ys2.max()) + 1]
        r = {"mask_box": inner, "box_with_outline": outer}
        if name == "power":
            cnts, _ = cv2.findContours(withline.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
            (cx, cy), rad = cv2.minEnclosingCircle(max(cnts, key=cv2.contourArea))
            r["circle"] = [round(cx, 1), round(cy, 1), round(rad, 1)]
            if "power" in ref:
                want = ref["power"]
                d = [round(cx - want[0], 1), round(cy - want[1], 1), round(rad - want[2], 1)]
                r["lilly"], r["delta"] = want, d
                r["ok"] = all(abs(v) <= tol for v in d)
        elif name in ref:
            want = ref[name]
            d = [outer[i] - want[i] for i in range(4)]
            r["lilly"], r["delta"] = want, d
            r["ok"] = all(abs(v) <= tol for v in d)
        res[name] = r
    return res, tol


def gap_qc(inp: Inputs, out_dir: Path):
    gap = inp.stack_max < 0.5
    other = gap & ~inp.triangles
    n, lab, st, _ = cv2.connectedComponentsWithStats(other.astype(np.uint8), connectivity=8)
    comps = [{"x": int(st[i, 0]), "y": int(st[i, 1]), "w": int(st[i, 2]), "h": int(st[i, 3]),
              "px": int(st[i, 4])} for i in range(1, n)]
    vis = (inp.lilly * 0.35).astype(np.uint8)
    vis[inp.triangles] = (0, 200, 0)
    vis[other] = (0, 0, 255)
    for c in comps:
        cv2.rectangle(vis, (c["x"] - 6, c["y"] - 6), (c["x"] + c["w"] + 6, c["y"] + c["h"] + 6), (0, 0, 255), 2)
    cv2.imwrite(str(out_dir / "qc_gaps.png"), vis)
    overl = sum(inp.m.values()) > 1.5
    return {"uncovered_px_excluding_triangles": int(other.sum()), "components": comps,
            "junction_triangles_px": int(inp.triangles.sum()),
            "overlap_px_sum_over_1_5": int(overl.sum()),
            "note": "gap = no mask reaches 0.5 there. Green in qc_gaps.png = the two junction triangles (filled "
                    "with the box colour by the builder); red = any other gap."}


def outline_shift(img, lilly, inp: Inputs):
    """Best whole-pixel shift between this blank's dark lines and Lilly's (should be 0,0)."""
    band = (inp.m["outlines"] > 0.05) | (inp.m["trim"] > 0.05)
    band = cv2.dilate(band.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    a = ((img.astype(np.float32) @ LUMW) < 45) & band
    b = ((lilly @ LUMW) < 45) & band
    best = None
    r = 4
    A = a[r:-r, r:-r].astype(np.float32)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            B = b[r + dy:H - r + dy, r + dx:W - r + dx].astype(np.float32)
            s = float((A * B).sum() / (np.sqrt(A.sum() * B.sum()) + 1e-6))
            if best is None or s > best[0]:
                best = (s, dx, dy)
    return {"best_shift": [best[1], best[2]], "overlap": round(best[0], 3)}


def medallion_check(img, inp: Inputs, key_info):
    """Re-measure the placed icon on the finished blank: offset from the ring centre (px)."""
    out = {}
    f = img.astype(np.float32)
    for side in ("icon_left", "icon_right"):
        r = inp.rings[side]
        x0, y0 = int(round(r["cx"])) - 118, int(round(r["cy"])) - 118
        crop = f[max(0, y0):y0 + 236, max(0, x0):x0 + 236]
        ccx, ccy = r["cx"] - max(0, x0), r["cy"] - max(0, y0)
        mode = key_info.get("mode")
        if mode == "image":
            out[side] = "icon file (placed at the ring centre)"
            continue
        if mode == "star_tips":
            ix, iy, _ = star_centre(crop @ LUMW, ccx, ccy, r["r_disc"])
        elif mode in ("bbox", "centroid"):
            ix, iy, _ = icon_centre(crop, ccx, ccy, r["r_disc"], mode)
        else:
            out[side] = "ring mode (not re-measured)"
            continue
        out[side] = [round(ix - ccx, 2), round(iy - ccy, 2)]
    return out


# ----------------------------------------------------------------- sheets
def label(img, text, scale=1.0):
    img = img.copy()
    cv2.putText(img, text, (12, int(34 * scale)), cv2.FONT_HERSHEY_SIMPLEX, 1.0 * scale, (0, 0, 0), int(6 * scale), cv2.LINE_AA)
    cv2.putText(img, text, (12, int(34 * scale)), cv2.FONT_HERSHEY_SIMPLEX, 1.0 * scale, (255, 255, 255), int(2 * scale), cv2.LINE_AA)
    return img


def contact_sheet(items, path, cols=4, w=304):
    h = int(w * H / W)
    tiles = [label(cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA), name, 0.7) for name, im in items]
    while len(tiles) % cols:
        tiles.append(np.zeros((h, w, 3), np.uint8))
    rows = [np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]
    cv2.imwrite(str(path), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 92])


# ----------------------------------------------------------------- run
def safe_out_dir(out: Path) -> Path:
    out = out.resolve()
    for p in PROTECTED:
        prot = (ROOT / p).resolve()
        if out == prot or prot in out.parents:
            raise SystemExit(f"Refusing to write inside {prot}. Use exports\\_REVIEW (the default).")
    if out == ROOT.resolve():
        raise SystemExit("Refusing to write into the CardStudio folder itself.")
    base, n = out, 2
    while out.exists():
        out = base.with_name(f"{base.name}_{n}")
        n += 1
    return out


def load_config(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


RARITY_ORDER = ["wood", "stone", "iron", "silver", "gold", "blood"]


def rarity_names(cfg: dict) -> list:
    r = cfg.get("rarities", {})
    return [k for k in RARITY_ORDER if k in r] + [k for k in r if k not in RARITY_ORDER] or ["gold"]


def rarity_cfg(cfg: dict, rarity: str) -> dict:
    """The config for one rarity: the rarity's trim keys go on top of every type's own trim. Gold = no change."""
    rc = cfg.get("rarities", {}).get(rarity)
    if rarity == "gold" and not (rc or {}).get("trim"):
        return cfg
    if rc is None:
        raise SystemExit(f"Unknown rarity {rarity!r}. Known: {', '.join(rarity_names(cfg))}")
    out = json.loads(json.dumps(cfg))
    for t in out["types"].values():
        t["trim"] = {**t.get("trim", {}), **rc.get("trim", {})}
    return out


def gem_cfg(cfg: dict, gem: str):
    """(config, type key) for one character's gemstone blank: that type with the gem's trim keys on top,
    and the gem's own icon keys (e.g. Andreas's bone hand) on top of the type's icon."""
    g = cfg.get("gems", {}).get(gem)
    if g is None:
        raise SystemExit(f"Unknown gem blank {gem!r}. Known: {', '.join(cfg.get('gems', {}))}")
    out = json.loads(json.dumps(cfg))
    t = out["types"][g["type"]]
    t["trim"] = {**t.get("trim", {}), **g.get("trim", {})}
    if g.get("icon"):
        t["icon"] = {**t.get("icon", {}), **g["icon"]}
    return out, g["type"]


def owner_cfg(cfg: dict, owner: str):
    """(config, type key) for a per-character blank set such as physical_damian (the engine's
    <type>_<owner>_<rarity>.jpg): the type, with the owner's icon (and any trim) keys on top.
    Pass a rarity config to get that rarity of the set."""
    o = cfg.get("owners", {}).get(owner)
    if o is None:
        raise SystemExit(f"Unknown owner set {owner!r}. Known: {', '.join(cfg.get('owners', {}))}")
    out = json.loads(json.dumps(cfg))
    t = out["types"][o["type"]]
    t["trim"] = {**t.get("trim", {}), **o.get("trim", {})}
    if o.get("icon"):
        t["icon"] = {**t.get("icon", {}), **o["icon"]}
    return out, o["type"]


def run(types=None, seed=None, out=None, config=None, log=print, cfg_obj=None, rarities=None, gems=None,
        owners=None) -> Path:
    """cfg_obj: an in-memory config (the editor's current, maybe unsaved, settings) instead of a file.
    owners: per-character sets from cfg['owners'] (e.g. physical_damian), built in every rarity asked for."""
    cfg_path = Path(config) if config else HERE / "types.json"
    cfg = cfg_obj if cfg_obj is not None else load_config(cfg_path)
    seed = int(cfg.get("seed", 1216) if seed is None else seed)
    keys = types or list(cfg["types"])
    for k in keys:
        if k not in cfg["types"]:
            raise SystemExit(f"Unknown type {k!r}. Known: {', '.join(cfg['types'])}")
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = safe_out_dir(Path(out) if out else ROOT / "exports" / "_REVIEW" / f"blank_builder_{stamp}")
    (out_dir / "side_by_side").mkdir(parents=True)
    log("Loading masks and Lilly's card ...")
    inp = Inputs(cfg)
    lilly8 = inp.lilly.astype(np.uint8)
    inputs = {k: {"file": str(p.relative_to(ROOT)), "sha256_12": sha(p)} for k, p in inp.mask_files.items()}
    inputs["lilly"] = {"file": str(inp.lilly_path.relative_to(ROOT)), "sha256_12": sha(inp.lilly_path)}
    lil_core = (inp.lilly @ LUMW)[trim_core(inp)]
    report = {"built": stamp, "seed": seed, "config": "editor settings (see types_used.json)" if cfg_obj is not None else str(cfg_path), "inputs": inputs,
              "lilly_trim_tone_same_region": [round(float(lil_core.mean()), 1), round(float(lil_core.std()), 1)],
              "rings_from_trim_mask": {s: {k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items()
                                           if k in ("cx", "cy", "r_inner")} for s, r in inp.rings.items()},
              "gaps": gap_qc(inp, out_dir), "types": {}}
    report["boxes"], tol = box_qc(inp, cfg)
    sheet = [("LILLY - master", lilly8)]
    title_m, desc_m = inp.m["title"] >= 1.0, inp.m["description"] >= 1.0
    rars = rarities if rarities is not None else ["gold"]
    gcfgs = {g: gem_cfg(cfg, g) for g in (gems or [])}
    rcfgs = {r: rarity_cfg(cfg, r) for r in rars}          # checks the names before anything is built
    by_rarity = {r: [] for r in rars}
    for r in rars:
        rcfg = rcfgs[r]
        for k in keys:
            log(f"Building {k} {r} ...")
            img, info = build_type(inp, rcfg, k, seed)
            name = cfg["types"][k].get("out_name", k)
            rk = k if r == "gold" else f"{k}_{r}"
            cv2.imwrite(str(out_dir / f"{name}_{r}.png"), img)
            cv2.imwrite(str(out_dir / f"{name}_{r}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
            pair = np.hstack([label(lilly8, "LILLY"), label(img, f"{k.upper()} {r}")])
            cv2.imwrite(str(out_dir / "side_by_side" / f"{name}_{r}_vs_lilly.jpg"),
                        cv2.resize(pair, (W, H // 2), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 92])
            info["outline_vs_lilly"] = outline_shift(img, inp.lilly, inp)
            info["medallion_offset_on_output"] = medallion_check(img, inp, info["medallions"])
            info["title_desc_exact_lilly_px"] = bool((img[title_m | desc_m] == lilly8[title_m | desc_m]).all())
            info["png_sha256_12"] = hashlib.sha256(cv2.imencode(".png", img)[1].tobytes()).hexdigest()[:12]
            info["rarity"] = r
            report["types"][rk] = info
            if r == rars[0]:
                sheet.append((k.upper(), img))
            by_rarity[r].append((f"{k.upper()} {r}", cv2.resize(img, (456, 612), interpolation=cv2.INTER_AREA)))
            log(f"  {name}_{r}.png  ({info['seconds']} s)")
    owner_items = []
    for o in (owners or []):
        owner_cfg(cfg, o)                                  # checks the name
        for r in rars:
            oc, k = owner_cfg(rcfgs[r], o)
            name = f"{o}_{r}"
            log(f"Building {name} ({k}) ...")
            img, info = build_type(inp, oc, k, seed)
            cv2.imwrite(str(out_dir / f"{name}.png"), img)
            cv2.imwrite(str(out_dir / f"{name}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
            info["outline_vs_lilly"] = outline_shift(img, inp.lilly, inp)
            info["medallion_offset_on_output"] = medallion_check(img, inp, info["medallions"])
            info["title_desc_exact_lilly_px"] = bool((img[title_m | desc_m] == lilly8[title_m | desc_m]).all())
            info["png_sha256_12"] = hashlib.sha256(cv2.imencode(".png", img)[1].tobytes()).hexdigest()[:12]
            info["owner"], info["type"], info["rarity"] = o, k, r
            report["types"][f"owner_{name}"] = info
            owner_items.append((name, cv2.resize(img, (456, 612), interpolation=cv2.INTER_AREA)))
            log(f"  {name}.png  ({info['seconds']} s)")
    if owner_items:
        contact_sheet(owner_items, out_dir / "contact_sheet_owners.jpg", cols=max(1, len(rars)), w=228)
    gem_items = []
    for g, (gc, k) in gcfgs.items():
        log(f"Building gem blank {g} ({k}) ...")
        img, info = build_type(inp, gc, k, seed)
        cv2.imwrite(str(out_dir / f"{g}.png"), img)
        cv2.imwrite(str(out_dir / f"{g}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
        info["outline_vs_lilly"] = outline_shift(img, inp.lilly, inp)
        info["medallion_offset_on_output"] = medallion_check(img, inp, info["medallions"])
        info["title_desc_exact_lilly_px"] = bool((img[title_m | desc_m] == lilly8[title_m | desc_m]).all())
        info["png_sha256_12"] = hashlib.sha256(cv2.imencode(".png", img)[1].tobytes()).hexdigest()[:12]
        info["gem"], info["type"] = g, k
        report["types"][f"gem_{g}"] = info
        gem_items.append((g, cv2.resize(img, (456, 612), interpolation=cv2.INTER_AREA)))
        log(f"  {g}.png  ({info['seconds']} s)")
    if gem_items:
        contact_sheet(gem_items, out_dir / "contact_sheet_gems.jpg")
    if len(rars) == 1:
        contact_sheet(sheet, out_dir / "contact_sheet.jpg")
    elif rars:                                             # one sheet per rarity, plus types x rarities
        for r, items in by_rarity.items():
            contact_sheet(items, out_dir / f"contact_sheet_{r}.jpg")
        grid = [it for i in range(len(keys)) for it in (by_rarity[r][i] for r in rars)]
        contact_sheet(grid, out_dir / "contact_sheet.jpg", cols=len(rars), w=228)
    if "psychic" in keys and len(rars) == 1:
        i = [s[0] for s in sheet].index("PSYCHIC")
        cv2.imwrite(str(out_dir / "side_by_side_lilly.jpg"),
                    np.hstack([label(lilly8, "LILLY - master"), label(sheet[i][1], "PSYCHIC - built")]),
                    [cv2.IMWRITE_JPEG_QUALITY, 92])
    report["rarities"] = rars
    report["gems"] = list(gcfgs)
    report["owners"] = list(owners or [])
    (out_dir / "types_used.json").write_text(dump_config(cfg), encoding="utf-8")
    (out_dir / "qc_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    (out_dir / "QC.md").write_text(qc_markdown(report, tol), encoding="utf-8")
    log(f"Done: {out_dir}")
    return out_dir


def qc_markdown(r, tol) -> str:
    L = [f"# Blank Builder QC ({r['built']}, seed {r['seed']})", "",
         "Review only. Nothing here is live; Samuel approves blanks before anything goes in.", "",
         "## Mask stack", "",
         f"- Uncovered pixels (no mask >= 0.5), not counting the two junction triangles: "
         f"**{r['gaps']['uncovered_px_excluding_triangles']}** in {len(r['gaps']['components'])} spot(s). See `qc_gaps.png`.",
         f"- Junction triangles: {r['gaps']['junction_triangles_px']} px, filled with the type/power box colour.",
         f"- Pixels where the masks add up past 1.5 (mostly trim and outline sharing an edge): {r['gaps']['overlap_px_sum_over_1_5']}.",
         "", f"## Geometry vs Lilly's boxes (tolerance {tol:g} px)", "",
         "Measured on the masks: the section plus its own outline ring. Lilly's numbers are the ones in the brief; "
         "they were measured on the older engine masks (exports/_REVIEW/layout_unify_20261129_225200), so a few px "
         "of difference is the method. The art top (224 vs 213) is the one real gap: Lilly's 213 is where her old "
         "art-well mask started. Every blank uses the same masks, so the geometry is identical across types; "
         "the 'dark lines vs Lilly' column below checks the result against Lilly's actual card.", "",
         "| box | measured | Lilly | delta | ok |", "|---|---|---|---|---|"]
    for n, b in r["boxes"].items():
        meas = b.get("circle", b["box_with_outline"])
        L.append(f"| {n} | {meas} | {b.get('lilly', '')} | {b.get('delta', '')} | {'yes' if b.get('ok') else 'CHECK'} |")
    L += ["", f"Lilly's trim tone measured on the same trim core: mean/sd {r['lilly_trim_tone_same_region']}.", "",
          "## Per type", "",
          "| type | trim tone: base after match / with shine (mean, sd) | dark lines vs Lilly: shift, overlap | medallion offset on output L / R (px) | name+description = Lilly | time |",
          "|---|---|---|---|---|---|"]
    for k, t in r["types"].items():
        ov = t["outline_vs_lilly"]
        mo = t["medallion_offset_on_output"]
        L.append(f"| {k} | {t['trim']['tone_after']} / {t['trim'].get('tone_with_shine', '')} | {ov['best_shift']}, {ov['overlap']} | {mo['icon_left']} / {mo['icon_right']} | "
                 f"{'yes' if t['title_desc_exact_lilly_px'] else 'NO'} | {t['seconds']} s |")
    L += ["", "Medallion offsets are re-measured on the finished blank with the same method that placed the icon "
          "(silhouette box, or the five star tips for MAGIC); 0,0 = icon centre on the ring centre fitted from the trim mask. "
          "'ring' types keep the artist's own centring inside the ring (see README: Lilly's brain is the master; "
          "the fist, black hole and helmet shapes can't be cut out cleanly from their discs).", ""]
    for k, t in r["types"].items():
        for side in ("icon_left", "icon_right"):
            s = t["medallions"][side]
            if s.get("clamped") or "not found" in s.get("ring_note", "") or s.get("note"):
                L.append(f"- {k} {side}: {s.get('ring_note')}; offset in source {s['icon_offset_in_source']}"
                         f"{' (CLAMPED)' if s.get('clamped') else ''} {s.get('note', '')}")
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build fresh gold card blanks on Lilly's PSYCHIC geometry (review only).")
    ap.add_argument("--types", default="", help="comma list, e.g. psychic,magic (default: all in types.json)")
    ap.add_argument("--seed", type=int, default=None, help="random seed (default: the seed in types.json)")
    ap.add_argument("--out", default="", help="output folder (default exports\\_REVIEW\\blank_builder_<timestamp>)")
    ap.add_argument("--config", default="", help="another types.json")
    ap.add_argument("--rarities", default="gold", help="comma list (wood,stone,iron,silver,gold,blood) or all; default gold")
    ap.add_argument("--gems", default="", help="character gemstone blanks: comma list (e.g. ruby_lilly) or all")
    ap.add_argument("--owners", default="", help="per-character sets, e.g. physical_damian, or all; built in each --rarities")
    ap.add_argument("--list", action="store_true", help="list the types and stop")
    a = ap.parse_args(argv)
    if a.list:
        cfg = load_config(Path(a.config) if a.config else HERE / "types.json")
        for k, v in cfg["types"].items():
            print(f"{k:10s} {v.get('name', ''):10s} {v.get('texture', {}).get('preset', '')}")
        return 0
    types = [t.strip().lower() for t in a.types.split(",") if t.strip()] or None
    rars = [r.strip().lower() for r in a.rarities.split(",") if r.strip()]
    if rars == ["all"]:
        rars = rarity_names(load_config(Path(a.config) if a.config else HERE / "types.json"))
    gems = [g.strip().lower() for g in a.gems.split(",") if g.strip()]
    if gems == ["all"]:
        gems = list(load_config(Path(a.config) if a.config else HERE / "types.json").get("gems", {}))
    owners = [o.strip().lower() for o in a.owners.split(",") if o.strip()]
    if owners == ["all"]:
        owners = list(load_config(Path(a.config) if a.config else HERE / "types.json").get("owners", {}))
    if gems and a.rarities == "gold" and "--rarities" not in " ".join(argv or sys.argv):
        rars = []                                          # --gems alone builds only the gem blanks
    run(types, a.seed, a.out or None, a.config or None, rarities=rars if (rars or gems) else None, gems=gems,
        owners=owners)
    return 0


if __name__ == "__main__":
    sys.exit(main())
