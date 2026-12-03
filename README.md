# Card Blank Builder

This tool builds the empty card frames for **In the Claws of the Eagle**: the gold blanks, the other rarity trims (wood, stone, iron, silver, blood), the per-character owner sets, and the character gemstone blanks.

Every blank uses the same layout: Lilly's PSYCHIC card. The builder paints the frame, the trim, the text boxes and the two corner icons. It does **not** fill in card names, rules text or artwork. Those go on later, in Card Studio, once a blank is approved.

This package is a self-contained copy of Claude's Card Blank Builder, dated 3 December 2026. Keep the folders together as they are. The builder finds every picture by a path relative to the `CardStudio` folder.

## The most important rule

**This tool is for review only.** It never writes into the live blank folders, never edits `cards.json`, and never changes the masks. Finished pictures go into a new dated folder under `CardStudio/exports/_REVIEW/`.

Samuel looks at those pictures and approves them before anything is copied into the live set. Do not paste a new blank into the live folders yourself.

If you ask it to write inside `assets`, `engine`, `Card Studio`, `CardStudio_Lite`, or the `CardStudio` folder itself, it will refuse and stop.

## What you need

- **Python 3.10 or later.** Samuel's PC has 3.12. The Windows installer from [python.org](https://www.python.org/downloads/) is fine. Tick "Add Python to PATH" when you install it. The editor also needs **tkinter**, which that installer includes.
- Then, in a terminal, from this package's top folder (the one that contains `requirements.txt`):

```
pip install -r requirements.txt
```

That installs `numpy`, `opencv-python-headless` and `Pillow`. Those are the only extra libraries the builder needs.

## How to run it

Always keep this folder layout. You can start the tool from anywhere, but the usual way is to work from the `CardStudio` folder inside the package.

### The editor (easiest on Windows)

Double-click:

```
CardStudio\tools\blank_builder\Blank Builder.bat
```

A window opens. On the left you pick a type, change colours, textures, icons and trim, and tick what you want to build. The preview on the right updates shortly after you stop moving a control. Buttons:

- **Save types.json** — keeps your settings. The previous file is copied first, as `types.json.bak_` plus the time.
- **Undo** — one step back.
- **Reset this type** / **Reset global trim** — go back to `types_default.json`.
- **Build ticked types** — builds the types (and rarities or gems, if ticked) using the settings currently in the window, even if you have not saved them. The exact settings used are written to `types_used.json` in the output folder.
- **Save preview PNG** — writes one preview picture, plus its settings, to `CardStudio\exports\_REVIEW\blank_builder_preview\`.
- **Open folder** — opens the last output folder (or the `_REVIEW` folder).

Closing the window with unsaved changes will ask if you want to save.

You can also start the editor from a terminal:

```
cd CardStudio
python tools\blank_builder\blank_builder_gui.py
```

### The command line

From a terminal, in the `CardStudio` folder:

```
python tools\blank_builder\blank_builder.py
```

That builds every type in `types.json`, gold rarity only. Other useful commands:

```
python tools\blank_builder\blank_builder.py --list
python tools\blank_builder\blank_builder.py --types psychic,magic
python tools\blank_builder\blank_builder.py --seed 7
python tools\blank_builder\blank_builder.py --rarities all
python tools\blank_builder\blank_builder.py --rarities wood,stone
python tools\blank_builder\blank_builder.py --gems all
python tools\blank_builder\blank_builder.py --owners all
python tools\blank_builder\blank_builder.py --types psychic --rarities all --gems all --owners all
python tools\blank_builder\blank_builder.py --out C:\temp\my_blanks
python tools\blank_builder\blank_builder.py --config tools\blank_builder\types.json
```

On a Mac or on Linux, use `python3` and forward slashes (`tools/blank_builder/blank_builder.py`). The `.bat` file is Windows-only.

A gold blank usually takes a few seconds. MAGIC is slower the first time (about 8 seconds) because it fits the pentagram.

### Command-line options

| Option | What it does |
|---|---|
| `--types psychic,magic` | Build only those types. Default: every type in `types.json`. |
| `--seed 7` | Use a different random seed. Default: the `seed` in `types.json` (currently 1216). The same seed, the same `types.json` and the same input pictures always give the same pixels. |
| `--rarities gold` | Which rarities to build. A comma list, or `all`. The six rarities are `wood`, `stone`, `iron`, `silver`, `gold`, `blood`. Default: `gold`. Only the trim changes between rarities. |
| `--gems all` | Build the character gemstone blanks (or a comma list, for example `ruby_lilly`). Used on its own, this builds only the gems, not the ordinary types. Add `--rarities ...` as well if you want both. |
| `--owners all` | Build the per-character sets (or a comma list, for example `physical_damian`). Each one is built in every rarity you asked for. The editor does not edit owner sets; this is command-line only. |
| `--out FOLDER` | Where to write the pictures. Default: `CardStudio\exports\_REVIEW\blank_builder_<dateandtime>\`. If that folder already exists, the builder adds `_2`, `_3` and so on. It will not overwrite. |
| `--config FILE` | Use a different `types.json`. |
| `--list` | Print the types and stop. |

## Folder layout

```
Card_Builder_20261203/
  README.md                 ← you are here
  README_PACKAGE.txt        ← short pointer to this file
  requirements.txt
  CardStudio/
    tools/blank_builder/    ← the program and its settings
    assets/                 ← every picture the program reads
    exports/_REVIEW/        ← created on the first run; output goes here
```

Inside `CardStudio/assets/`:

| Folder | What it is for |
|---|---|
| `art/masks/sections/psychic/` | The shared layout masks, all taken from Lilly's PSYCHIC card. Every type uses these. |
| `art/textures/` | Photos used to paint material trims: wood, stone, blood, and the gemstones (ruby, amethyst, and so on). |
| `blanks/` | The current gold blanks. The builder reads these as a colour source when it cuts a corner icon from an old blank, and as a reference when sampling palettes. It never writes here. |
| `chrome/frames/` | Frame-art pictures for PSYCHIC, MAGIC, PHYSICAL, SHADOW, RELIGION and CHIVALRY. GERMAN and SOVIET do not use a frame-art file; they use a woven fabric texture instead. |
| `icons/` | Clean transparent corner-icon PNGs (the brain, the fist, the bone hand, and so on). |
| `ref/` | Lilly's master card, `lilly_master_psychic_gold.jpg`. The name plate and the description box are copied from this picture, pixel for pixel. |

Inside `CardStudio/tools/blank_builder/`:

| File | What it is |
|---|---|
| `blank_builder.py` | The builder and the command line. |
| `blank_builder_gui.py` | The editor window. |
| `Blank Builder.bat` | Starts the editor on Windows. |
| `types.json` | All the settings: colours, icons, trims, gems, owners. |
| `types_default.json` | What **Reset** in the editor goes back to. |
| `sample_palettes.py` | An optional helper that reads the gold blanks and prints palette colours. It never edits `types.json`. |
| `README.md` | A more technical note about the painting pipeline, if you want the details. |

The builder does not use `assets/for mask` or `assets/art/masks/trim`. Those live in the full Card Studio tree and are not part of this package.

## What it makes, and where

By default, pictures land in:

```
CardStudio\exports\_REVIEW\blank_builder_YYYYMMDD_HHMMSS\
```

A typical gold run writes:

- `<name>_gold.png` and the same file as a `.jpg` — for example `psychic_gold.png`, `german_equipment_gold.png`. The names match the live blanks, so they are easy to compare side by side.
- `contact_sheet.jpg` — Lilly plus every type.
- `side_by_side_lilly.jpg` — Lilly next to the built PSYCHIC, full size (only when PSYCHIC was built and you asked for one rarity).
- `side_by_side\<name>_gold_vs_lilly.jpg` — each type next to Lilly.
- `QC.md` and `qc_report.json` — a written check of the layout, plus `qc_gaps.png` if any pixels were left uncovered (red is a real gap; green is the two small triangles between the type box and the power box, which are filled on purpose).
- `types_used.json` — the exact settings used for that run.

If you build more than one rarity, each file is named `<name>_<rarity>.png` (for example `psychic_wood.png`). You also get `contact_sheet.jpg` (types down, rarities across) and one `contact_sheet_<rarity>.jpg` for each rarity.

Owner sets are named `<owner>_<rarity>.png`, for example `physical_damian_gold.png`, plus `contact_sheet_owners.jpg`.

Gem blanks are named after the gem, with no rarity suffix: `ruby_lilly.png`, `amethyst_isabella.png`, and so on, plus `contact_sheet_gems.jpg`.

A "Save preview PNG" from the editor goes to `exports\_REVIEW\blank_builder_preview\<type>_<time>.png`, with a small settings file beside it.

## The settings file: `types.json`

All paths in this file are relative to the `CardStudio` folder. Colours are six-digit hex, like `#7d547b`.

You can edit `types.json` in a text editor, or change most of the same things in the editor window and press **Save types.json**. If a setting looks wrong, compare it with `types_default.json` or with a neighbouring type.

### Settings that apply to every type

| Key | Meaning |
|---|---|
| `seed` | The shared random seed (currently 1216). |
| `mask_dir` and `masks` | Which mask folder and which mask files to use. See [Masks](#masks-and-the-trim) below. |
| `lilly` | Path to Lilly's master card. |
| `outline_colour` | Colour of the dark outline lines. |
| `lilly_boxes` and `qc` | The layout measurements the quality check compares against, and how many pixels of difference are allowed (`box_tolerance_px`, currently 6). |
| `trim` | The shared gold-trim look: the metal, the bevel, the shine, the wear, and the two little spirals by the type box. A type, a rarity or a gem can override any of these. |
| `materials` | How photo trims are made from the pictures in `assets/art/textures/`. You pick one by setting `trim.metal` to a name such as `ruby` or `wood`. |
| `rarities` | What changes for wood, stone, iron, silver, gold and blood. Gold changes nothing. The others swap the trim metal (and, for wood and blood, use a drawn grain or gloss instead of the photo's own detail). |
| `gems` | The seven character gemstone blanks. Each names a type, a character, and trim colour settings. Some also name a different corner icon (Andreas's bone hand, Damian's fist). |
| `owners` | Per-character sets the game picks by card owner, such as `physical_damian` and `physical_andreas`. Each names a type, a character, and an icon (and may add trim). |
| `types` | One block per card type. |

### Settings on one type

Each type (for example `"psychic"`) has:

| Key | Meaning |
|---|---|
| `name` | The label, such as `PSYCHIC`. |
| `out_name` | The file-name stem. Most types use the short name (`psychic`). GERMAN and SOVIET use `german_equipment` and `soviet_equipment` so the files match the live blanks. |
| `palette` | The colours for that type. |
| `texture` | How the frame band is painted (a preset, or a frame-art image). |
| `art` | How the art window is painted (a soft gradient, or a picture). Card artwork covers this later. |
| `icon` | The two corner medallions. |
| `seed`, `salts`, `trim` | Optional. A type can have its own seed, its own reroll numbers for the frame, art and box layers, and its own trim overrides. |

### Colours (`palette`)

| Key | Where it shows |
|---|---|
| `frame` | A list of brightness stops for the frame band, each written as `[percentile, "#rrggbb"]`. Darker frame areas take the low-percentile colours, brighter areas the high ones. |
| `box` | The type box (and the power box, if `power` is not set). |
| `power` | Optional separate colour for the power box. If it is missing, the power box uses `box`. |
| `banner` | The small deck banner. |
| `art` | Three colours for the art-window gradient, dark to light. |
| `accent` | Highlights such as stars. |

In the editor, these are on the **Colours** tab. Click a swatch to pick a colour.

### Frame and art window

`texture.preset` chooses a generated look:

- `nebula` — warped clouds, optional `stars` or `embers`
- `storm` — nebula plus bright filaments
- `radiant` — gold-leaf mottling and light rays
- `fabric` — a wool weave (used by GERMAN and SOVIET)
- `brushed` — brushed metal

If you set `texture.image` to a picture (as the six main types do, pointing at `assets/chrome/frames/<type>_frame.png`), that picture is scaled to cover the card and used instead of the generated frame. `art.image` does the same for the art window. `art.dim` darkens the art window (1.0 is no extra darkening).

To go back to a generated texture, clear the image path in the editor (the `x` button) or remove the `image` line from `types.json`.

### Icons, size, and mirroring

If `icon.image` is set, the builder places that transparent PNG in both corner rings. This is how the types are set up now.

| Key | Meaning |
|---|---|
| `image` | Path to a clean transparent PNG. A square around 1024×1024 works well. |
| `image_kind` | `disc` (the picture fills the ring, slightly over the opening so the rim hides under the dark line) or `emblem` (the picture sits on the box colour). If you leave this out, the builder looks at the file and chooses. |
| `image_size` | How big the icon is, as a fraction of the ring opening. A typical disc is `1.06`. A typical emblem is `0.95`. PHYSICAL's fist is `0.9`; Damian's fist on the gem and owner set is `0.8`; Andreas's bone hand is `1.0`. |
| `bg` | Optional background colour for an emblem. If missing, it uses `palette.box`. |
| `nudge` | A manual shift in pixels, written `[x, y]`. Positive `x` is to the right, positive `y` is down. Example: Damian's fist uses `[0, 12]`. |
| `mirror_right` | `true` flips the right-hand icon so the pair can face each other. PHYSICAL and CHIVALRY use this. |
| `mirror_left` | `true` flips the left-hand icon. PSYCHIC uses this. |
| `mirror_nudge` | If `true` (the default), the right-hand icon gets the opposite X nudge, so a shift inward or outward is mirrored. Set it to `false` if both sides should move the same way. |

If `icon.image` is not set, the builder cuts the icon out of an old gold blank (`icon.source`, with `icon.fallback` if that file is missing). Extra keys for that older method:

| Key | Meaning |
|---|---|
| `centre` | How to find the middle of the icon: `ring` keeps the artist's own centring (used by PSYCHIC, PHYSICAL, SHADOW, RELIGION and CHIVALRY); `star_tips` fits a pentagram (MAGIC); `bbox` uses the middle of the silhouette (GERMAN and SOVIET); `centroid` uses the silhouette's centre of mass. |
| `scale_to_ring` | `true` (the default) scales the cut disc to Lilly's ring. `false` leaves it at its own size. RELIGION and SHADOW use `false`, because their very bright or very dark discs were being shrunk. |
| `max_shift` | Caps an automatic centre move, in pixels. Default 24. |

### How to add or change a type

To change colours, an icon, or the trim of an existing type, it is safest to use the editor, then press **Save types.json**. Or copy the type's block in `types.json` and edit it carefully.

To add a new type:

1. Copy a whole type block inside `"types"` and give it a new key, for example `"dream"`.
2. Set `name` and `out_name`.
3. Put in a `palette` (you can start from a nearby type and change the hex colours).
4. Set `texture` and `art`. If you have frame art, put the file under `assets/chrome/frames/` and point `texture.image` and `art.image` at it. Otherwise pick a `preset`.
5. Set `icon`. Put a transparent PNG in `assets/icons/` and point `icon.image` at it. Adjust `image_size`, `nudge`, and `mirror_left` / `mirror_right` until both corners look right.
6. Leave the masks alone. The new type will use Lilly's shared layout, like the others.
7. Build just that type first: `python tools\blank_builder\blank_builder.py --types dream`. Check the pictures and `QC.md` before building every rarity.

To add a gem, add an entry under `"gems"` with a file name (such as `sapphire_someone`), a `"type"` that already exists, a `"character"`, and a `"trim"` that names a material in `"materials"` plus any brightness, contrast, saturation and hue adjustments. You can also add an `"icon"` block, the same way the Andreas and Damian gems do.

To add an owner set, add an entry under `"owners"` with a name the engine will recognise (such as `physical_someone`), a `"type"`, a `"character"`, and an `"icon"`.

## Masks and the trim

Every type is built on the same masks, listed in `types.json` under `mask_dir` and `masks`. They live in `assets/art/masks/sections/psychic/` and are all 1216×1632 pixels, the size of a card. The builder uses them as soft transparency. It never thresholds them, and it never writes to them.

| Mask file | What it marks |
|---|---|
| `frame_mask_3.png` | The outer frame band. |
| `outlines_mask_3.png` | The dark outline lines, painted in `outline_colour`. |
| `psychic_trim_mask_3.png` | The gold (or other metal) trim and filigree. The two corner rings are measured from this mask. |
| `art_mask.png` | The art window. |
| `banner_mask.png` | The deck banner. |
| `title_mask.png` | The name plate. Pixels here are copied from Lilly's master card. |
| `type_mask.png` | The type box. |
| `power_mask.png` | The power box. |
| `description_mask.png` | The description box. Pixels here are also copied from Lilly. |
| `icon_left_mask.png` and `icon_right_mask.png` | The two corner medallions. |

The trim is painted in two steps. First the base metal is lit and worn, then matched to a target brightness (`tone_target`, on gold). Then the bright glints are added, so the match cannot flatten them. The wear pattern uses the global seed, so every type gets the same worn trim unless that type sets its own `trim.seed_salt`.

Built-in metals are `gold`, `silver`, `iron` and `emerald`. Photo metals come from `"materials"`: `wood`, `stone`, `blood`, and the gemstones (`ruby`, `amethyst`, `tanzanite`, `diamond`, `topaz`, `peridot`, `emerald_gem`, `sapphire`). A rarity or a gem picks one of these with `"trim": {"metal": "ruby"}`. Optional colour tweaks on the base metal, before the shine, are `brightness`, `contrast`, `saturation` and `hue`. The seven gems use those, fitted to the older gem blanks.

Do not replace or "clean up" the mask files unless Samuel has asked for that work. A typo in `masks` or a file that is not 1216×1632 will stop the build.

## Troubleshooting

**`No module named cv2` / `numpy` / `PIL`**
From the package's top folder, run `pip install -r requirements.txt`. If you have more than one Python, use the same one you will run the builder with, for example `py -3.12 -m pip install -r requirements.txt` and then `py -3.12 tools\blank_builder\blank_builder.py` from `CardStudio`.

**The editor will not start (`No module named tkinter`)**
The command line will still work. On Windows, reinstall Python from python.org and leave the tcl/tk option on. On Linux, install the `python3-tk` package.

**`FileNotFoundError` and a path to a PNG or JPG**
A picture `types.json` asks for is missing, or the folders were split up. Put the package back together so `CardStudio/tools` and `CardStudio/assets` sit next to each other, and check that the path in `types.json` is relative to `CardStudio` (for example `assets/icons/psychic_icon.png`). This package was tested with every type, rarity, gem and owner set, and all of those files are included.

**`frame_mask_3.png is 0000x0000, expected 1216x1632` (or any other size)**
A mask is the wrong size. Every mask, and Lilly's master card, must be 1216 pixels wide and 1632 pixels tall.

**`Lilly's card is not 1216x1632`**
The file at `lilly` in `types.json` is the wrong size or is not a readable picture.

**`Unknown type` / `Unknown rarity` / `Unknown gem blank` / `Unknown owner set`**
A name on the command line does not match `types.json`. Run `--list`, or open `types.json` and copy the name exactly (for example `german`, not `german_equipment`; the longer form is only the output file name).

**`Refusing to write inside ...` / `Refusing to write into the CardStudio folder itself`**
Pick a folder under `exports\_REVIEW`, or any other folder that is not inside `assets`, `engine`, `Card Studio` or `CardStudio_Lite`.

**`--gems all` did not also build the ordinary types**
That is on purpose. Used on its own, `--gems` builds only the gems. Add `--rarities gold` (or `all`) if you want the types as well.

**The output folder name has `_2` on the end**
The builder never overwrites a folder. It created a new one beside the previous run.

**The loop or the look changed when I did not mean it to**
Check that you are using this package's `types.json`, not an older one, and that you did not pass a different `--seed`. Changing one type's seed or salts does not change the others.

**I edited a file in `assets/blanks` and nothing new appeared**
The builder only *reads* those files. New blanks always appear under `exports\_REVIEW`. They become live only after Samuel approves them and someone copies them on purpose.

## What this package does not include

Backups, `.bak` files, `__pycache__`, and any previous output folders were left out on purpose. The full Card Studio tree, the card engine, and `cards.json` are also not here.

This package was tested on Linux with Python 3.13: every type, every rarity, all seven gem blanks and both owner sets built with no missing-file errors.
