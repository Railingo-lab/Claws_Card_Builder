"""Sample colour palettes for types.json from the current gold blanks (read-only).

Prints JSON to the screen (or to --out). It never edits types.json: copy the
numbers in by hand if you want them.

    python tools\\blank_builder\\sample_palettes.py
    python tools\\blank_builder\\sample_palettes.py --types magic,shadow --out C:\\temp\\pal.json

How it samples (all from assets\\blanks\\<file>_gold.jpg, using Lilly's PSYCHIC
section masks, eroded so edges and trim are skipped):
  frame : colours at luminance percentiles of the frame band, so the builder can
          reproduce the same colour spread (stops = [percentile, "#rrggbb"]).
  box   : median colour of the type box.     banner : median of the deck banner.
  art   : dark / mid / light of the art well (10th, 50th, 90th percentile).
  accent: a bright colour from the frame band (99.7th percentile), for stars etc.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BLANKS = ROOT / "assets" / "blanks"
MASKS = ROOT / "assets" / "art" / "masks" / "sections" / "psychic"
FRAME_PCTS = [1, 5, 15, 30, 50, 70, 85, 95, 99.5]


def hexc(bgr) -> str:
    b, g, r = [int(round(float(v))) for v in bgr]
    return f"#{r:02x}{g:02x}{b:02x}"


def load_mask(name: str, erode: int) -> np.ndarray:
    m = cv2.imread(str(MASKS / name), cv2.IMREAD_GRAYSCALE) > 200
    if erode:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * erode + 1, 2 * erode + 1))
        m = cv2.erode(m.astype(np.uint8), k) > 0
    return m


def colour_at_pcts(px: np.ndarray, pcts) -> list:
    lum = px @ np.array([0.114, 0.587, 0.299], np.float32)
    order = np.argsort(lum, kind="stable")
    n = len(order)
    out = []
    for p in pcts:
        i = int(round(p / 100 * (n - 1)))
        lo, hi = max(0, i - n // 200), min(n, i + n // 200 + 1)
        out.append([p, hexc(np.median(px[order[lo:hi]], axis=0))])
    return out


def sample(file_stem: str) -> dict:
    img = cv2.imread(str(BLANKS / f"{file_stem}_gold.jpg"))
    if img is None:
        raise FileNotFoundError(BLANKS / f"{file_stem}_gold.jpg")
    img = img.astype(np.float32)
    frame = load_mask("frame_mask_3.png", 6)
    box = load_mask("type_mask.png", 10)
    banner = load_mask("banner_mask.png", 8)
    art = load_mask("art_mask.png", 12)
    fpx = img[frame]
    apx = img[art]
    alum = apx @ np.array([0.114, 0.587, 0.299], np.float32)
    order = np.argsort(alum, kind="stable")
    art3 = [hexc(np.median(apx[order[int(p * (len(order) - 1)) - 500:int(p * (len(order) - 1)) + 500]], axis=0))
            for p in (0.10, 0.50, 0.90)]
    return {
        "frame": colour_at_pcts(fpx, FRAME_PCTS),
        "box": hexc(np.median(img[box], axis=0)),
        "banner": hexc(np.median(img[banner], axis=0)),
        "art": art3,
        "accent": colour_at_pcts(fpx, [99.7])[0][1],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--types", default="", help="comma list of type keys from types.json (default: all)")
    ap.add_argument("--out", default="", help="write the JSON here instead of printing it")
    a = ap.parse_args(argv)
    cfg = json.loads((HERE / "types.json").read_text(encoding="utf-8"))
    keys = [k.strip() for k in a.types.split(",") if k.strip()] or list(cfg["types"])
    res = {}
    for k in keys:
        stem = cfg["types"][k].get("palette_source", cfg["types"][k].get("out_name", k))
        res[k] = sample(stem)
    text = json.dumps(res, indent=1)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
