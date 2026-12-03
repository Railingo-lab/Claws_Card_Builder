# Card Blank Builder on Linux

This is the `CardStudio_Linux` branch. It's the same Blank Builder as on Windows, with a Linux launcher.
It only writes review files to `exports/_REVIEW/`. It never changes `cards.json`, the masks or the live blanks.

## 1. Install what it needs (once)

The Blank Builder needs Python 3 with Tkinter (the window toolkit), Pillow, numpy and OpenCV.

| System | Command |
|---|---|
| Ubuntu, Debian, Mint, Pop!_OS | `sudo apt install python3 python3-tk python3-pil python3-pil.imagetk python3-numpy python3-opencv` |
| Fedora | `sudo dnf install python3 python3-tkinter python3-pillow python3-pillow-tk python3-numpy python3-opencv` |
| Arch, Manjaro | `sudo pacman -S python tk python-pillow python-numpy python-opencv` |

If you'd rather use pip, Tkinter still has to come from the system (the `python3-tk` line above). Then:
`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`, and start the builder with
`PYTHON=$PWD/.venv/bin/python CardStudio/tools/blank_builder/blank_builder.sh`.

## 2. Start it

From a terminal at the top of this package:

```
CardStudio/tools/blank_builder/blank_builder.sh
```

If it says "Permission denied", run `chmod +x CardStudio/tools/blank_builder/blank_builder.sh` once and try
again. If something is missing, the script tells you what to install.

The command-line builder works the same as on Windows, with forward slashes:

```
python3 CardStudio/tools/blank_builder/blank_builder.py --types psychic,magic --seed 7
```

## What's different from Windows

- The launcher is `blank_builder.sh` instead of `Blank Builder.bat`.
- "Open output folder" opens your file manager through `xdg-open`.
- The blanks are built from the image files only, with no system fonts, so a blank built on Linux should come
  out the same as one built on Windows.
