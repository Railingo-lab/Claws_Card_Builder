Card Blank Builder (Claude's), self-contained package, 2026-12-03
Source: CardStudio\tools\blank_builder (copied only, code and types.json unchanged).

Needs: Python 3.10+ (3.12 on Samuel's PC), then: pip install -r requirements.txt
  (numpy, opencv-python, Pillow; tkinter ships with Windows Python and is needed for the GUI only)

Run (from the CardStudio folder in this package):
  GUI (Windows):  double-click CardStudio\tools\blank_builder\Blank Builder.bat
  Command line:   cd CardStudio
                  python tools/blank_builder/blank_builder.py --out ../out
                  python tools/blank_builder/blank_builder.py --types psychic --rarities all --gems all --owners all
  Default output: CardStudio\exports\_REVIEW\blank_builder_<time> (created on first run).
Keep the folder layout: the builder resolves everything relative to the CardStudio folder.

Included (97 files + this README and requirements.txt):
  tools/blank_builder/   blank_builder.py, blank_builder_gui.py, sample_palettes.py, types.json, types_default.json, README.md, Blank Builder.bat
  assets/art/masks/sections/psychic/   shared masks (Lilly's layout)
  assets/art/textures/   material and gem textures
  assets/blanks/         *_gold.jpg palette sources
  assets/chrome/frames/  frame art
  assets/icons/          corner icons
  assets/ref/            lilly_master_psychic_gold.jpg
Not included: backups, .bak files, __pycache__, exports.
Tested on Linux, Python 3.13: all 8 types, all rarities, 7 gem blanks and owner sets built with no missing files.
