#!/usr/bin/env bash
# Card Blank Builder window for Linux (and macOS). Review only: writes to exports/_REVIEW/blank_builder_<time>.
# Needs Python 3 with Tkinter, Pillow, numpy and OpenCV. Never changes cards.json, masks or the live blanks.
cd "$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")" || exit 1
PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "Blank Builder needs Python 3. On Ubuntu/Debian: sudo apt install python3"
  exit 1
fi
if ! "$PY" -c "import tkinter, numpy, cv2; from PIL import Image, ImageTk" 2>/dev/null; then
  echo "Blank Builder needs Tkinter, Pillow (with ImageTk), numpy and OpenCV for $PY."
  echo "  Ubuntu/Debian: sudo apt install python3-tk python3-pil python3-pil.imagetk python3-numpy python3-opencv"
  echo "  Fedora:        sudo dnf install python3-tkinter python3-pillow python3-pillow-tk python3-numpy python3-opencv"
  echo "  Arch:          sudo pacman -S tk python-pillow python-numpy python-opencv"
  echo "See README_LINUX.md at the top of the package for the details."
  exit 1
fi
exec "$PY" blank_builder_gui.py "$@"
