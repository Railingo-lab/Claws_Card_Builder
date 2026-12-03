# Card Blank Builder

Builds fresh gold card blanks (frame + chrome, no card text) for every card type, all on
Lilly's PSYCHIC geometry. **Review only:** output goes to `exports\_REVIEW\blank_builder_<timestamp>\`.
Samuel approves blanks before anything goes live.

## Run it

From PowerShell in the `CardStudio` folder:

```
python tools\blank_builder\blank_builder.py                          # all types in types.json
python tools\blank_builder\blank_builder.py --types psychic,magic    # some types
python tools\blank_builder\blank_builder.py --seed 7                 # another random look
python tools\blank_builder\blank_builder.py --list                   # list the types
```

Or double-click `tools\blank_builder\Blank Builder.bat` for the editor (next section).

Needs Python 3 with numpy, opencv-python and Pillow (already installed for the studio tools).
About 3 s per type, 8 s for MAGIC (star fitting).

## The editor (`Blank Builder.bat`)

- **Left column:**
  - Pick the type to edit; its preview shows on the right. Tick the types that **Build ticked types** makes.
  - Set the global seed.
  - Buttons: Save, Undo, Reset, Build, Save preview, Open folder.
- **Preview:** rebuilds about a quarter second after you stop moving a control. A trim or colour change usually takes 0.5–2 s, and a type you haven't previewed yet takes about 3 s (MAGIC about 8 s, the first time).
- **Zoom panel:** shows a close-up (top rail, junction spirals, left medallion or a corner), with Lilly underneath for comparison.
- **Seeds tab:**
  - **Prev / Next / Reroll** change this type's own seed. Keep pressing Reroll until you like the look. This seed drives the frame, art well and box texture; **Use global** goes back to the global seed.
  - **Reroll one layer** changes only that layer: frame, art, box or trim. A trim reroll is stored on this type only, so the other types keep the shared trim.
  - Frame and art rerolls do nothing while a frame-art image is set.
- **Colours tab:** type box, power box, deck banner, accent (stars), ember colour, every frame colour stop and the three art-well colours. Click a swatch to pick a colour.
- **Texture tab:**
  - frame-art image and art-well image (`...` to browse, `x` to clear, so the procedural texture comes back)
  - texture preset
  - sliders for the texture, art-well and box knobs
- **Icon tab:** icon source, centre mode, scale to ring, mirror nudge, nudge x/y, max shift. Under the sliders: the measured icon offset and scale.
- **Trim tab:**
  - Choose whether a change applies to **all types** (the global `trim`) or to **this type only** (an override).
  - Sliders for bevel width and strength, shine tightness and strength, tone mean and contrast, light direction, wear, undulation and spiral height. A metal picker too.
  - **Remove this type's trim override** goes back to the global trim.
- **Saving and undoing:**
  - **Save types.json** writes your settings. The old file is copied to `types.json.bak_<timestamp>` first. Closing with unsaved changes asks first.
  - **Undo:** one step per slider drag or button.
  - **Reset this type** and **Reset global trim** go back to `types_default.json`. That is the config as of 2026-11-30 13:01: frame art, the icon fixes and the trim defaults. Undo brings your edits back.
- **Output:**
  - **Build ticked types** uses the editor's current settings, even unsaved ones, and records them in `types_used.json`. It writes `exports\_REVIEW\blank_builder_<timestamp>\` with QC.md and a contact sheet.
  - **Save preview PNG** writes `exports\_REVIEW\blank_builder_preview\<type>_<time>.png` plus the settings used.

### `types.json` keys the editor writes

| key | where | meaning |
|---|---|---|
| `seed` | top level | global seed for every type |
| `seed` | on a type | this type's own seed (frame, art, box); missing = global seed |
| `salts.frame` / `salts.art` / `salts.box` | on a type | layer reroll number; missing = the original look |
| `trim.seed_salt` | on a type | trim reroll for this type only (the trim's wear uses the global seed plus this) |
| `trim` | top level | global trim: `metal`, `ribbon_radius` (bevel width px), `bump` (bevel strength), `light` [x, y, height], `shine` (higher = tighter glint), `spec_gain` (glint strength, added after the tone match), `tone_target` [mean, sd] of the base metal, `wear`, `undulation`, `spiral_height`, `spirals` |
| `trim` | on a type | any of the above, overriding the global value for this type |
| `materials` | top level | photo trims made from `assets/art/textures` (read only): `image`, `crop` [x0, y0, x1, y1] as fractions of the photo, `pattern` (how much of the photo's facets or grain shows), `min_mean` / `min_sd` (lift a dark or flat photo; defaults 80 / 28), optional `tone_target`, `spec_tint` (BGR). Pick one with `trim.metal`, e.g. `"ruby"` |
| `trim.pattern_gain` | top level or on a type | multiplies the material's `pattern` (editor slider "Photo detail"); 1 = as set |
| `materials.<name>.code_style` / `code_pattern` / `code_size` | top level | code-drawn detail for a photo trim: `facets`, `grain`, `speckle` or `gloss`; strength (default 0.3); size |
| `trim.detail` | top level, on a type or on a material | `photo` (default) or `code`: where the trim's detail comes from. Colours always come from the photo |
| `rarities` | top level | one entry per rarity (wood, stone, iron, silver, gold, blood) with the `trim` keys it puts on top of every type's trim. Gold changes nothing. Now: wood = wood trim (code detail), stone = stone (photo), iron, silver, gold, blood = blood (code detail) |
| `gems` | top level | character gemstone blanks: name (= file name, e.g. `ruby_lilly`) -> `type`, `character`, `trim` keys. Built with `--gems all` or the editor's "Build character gem blanks too". A gem may also carry `icon` keys (Andreas's bone hand, Damian's fist size) |
| `owners` | top level | per-character sets the engine picks by card owner (`<type>_<owner>_<rarity>.jpg`): name (e.g. `physical_damian`) -> `type`, `character`, `icon` (and optional `trim`) keys on top of the type. Built in every rarity asked for with `--owners all` (CLI only for now; the editor does not edit them) |
| `trim.brightness` / `contrast` / `saturation` / `hue` | top level, on a type, a rarity or a gem | trim colour on the base metal (before the shine): Lab lightness mean and spread (0 = leave), saturation (x), hue shift (degrees). The gems use these, fitted to the old gem blanks |
| `icon.image` | on a type | a clean transparent icon file (1024x1024 PNG). Replaces cutting the icon out of `icon.source`. A full disc fills the ring; an emblem sits on the box colour |
| `icon.image_size` / `image_kind` / `bg` | on a type | size as a fraction of the ring opening (disc 1.06, emblem 0.95); `disc` or `emblem` (found by itself); emblem background colour (default `palette.box`) |
| `icon.mirror_right` / `icon.mirror_left` | on a type | flip the right-hand / left-hand icon so a pair faces each other (PHYSICAL and CHIVALRY flip the right, PSYCHIC flips the left) |
| `palette.box` / `.power` / `.banner` / `.accent` / `.frame` / `.art` | on a type | colours (`power` missing = same as box) |
| `texture.image`, `art.image` | on a type | frame art / art well picture (path from the CardStudio folder); missing = procedural |
| `icon.centre`, `icon.scale_to_ring`, `icon.nudge`, `icon.mirror_nudge`, `icon.max_shift`, `icon.source` | on a type | medallion placement |

## What it never touches

It only **reads** these:
- the masks
- Lilly's card
- the source blanks for the medallions
- `types.json`

It refuses an output folder inside `assets\`, `engine\`, `Card Studio\` or `CardStudio_Lite\`, or the
CardStudio folder itself. It never reuses an existing folder: a new name gets `_2`, `_3` and so on. It never touches:
- `assets\blanks`, `assets\for mask`, `assets\art\masks` (including `masks\trim`)
- `cards.json`, the engine, `bake_art`
- the other tools

## Inputs (read-only)

| what | file |
|---|---|
| Frame band | `assets\art\masks\sections\psychic\frame_mask_3.png` |
| Dark outlines | `...\outlines_mask_3.png` |
| Gold trim | `...\psychic_trim_mask_3.png` |
| Spaces | `art_mask`, `banner_mask`, `title_mask` (name plate), `type_mask`, `power_mask`, `description_mask`, `icon_left_mask`, `icon_right_mask` |
| Lilly (master) | `assets\blanks\psychic_gold.jpg` |
| Medallion icons | each type's current gold blank in `assets\blanks\`. MAGIC uses the approved centred v3 pentagram plate in `exports\_REVIEW\layout_unify_fresh_20261130_0930_pentagrams_v3\magic_gold.png` (it falls back to `assets\blanks\magic_gold.jpg`). |

The mask files and names are set in `types.json` (`mask_dir`, `masks`). Masks are used as soft alpha and never thresholded.

## Pipeline (per type)

1. **Frame band**: a procedural texture from a preset, coloured by the type's palette. The texture's
   values are ranked and mapped through the palette's percentile stops, so the colour spread matches the
   type's current blank. The presets are:
   - `nebula`: warped clouds, optional `stars` / `embers`
   - `storm`: nebula plus bright filaments
   - `radiant`: gold-leaf mottling plus light rays
   - `fabric`: wool weave and threads
   - `brushed`: brushed metal

   **AI texture hook:** set `"texture": {"image": "path\\to\\file.png"}`, and the image is scaled to cover the card.
   It is used instead of the generated frame. `"art": {"image": ...}` does the same for the art well.
   Since 2026-11-30, PSYCHIC, MAGIC, PHYSICAL, SHADOW, RELIGION and CHIVALRY use the frame art in
   `exports\_REVIEW\frame_art_20261130_1233\<type>_frame.png` for both the frame and the art well. GERMAN and
   SOVIET stay on the `fabric` preset (Samuel's choice). The frame art moves to `assets\art\frame_art\` only after Samuel says so.
2. **Art well**: a plain radial gradient in the type's art colours (`art.dim` darkens it). Card art covers it later.
3. **Deck banner, type box, power box**: solid type colour with light texture and slightly darker edges.
   The two junction triangles are found automatically: they are the uncovered pockets between the type
   box and the power box. They get the same fill.
4. **Name plate and description**: Lilly's pixels, exactly. Wherever those masks are fully on, the output
   pixel equals Lilly's (QC checks this).
5. **Medallions**: the type's icon disc is cut from its source blank, just inside that blank's own dark line.
   Then:
   - Everything outside the disc is filled from the disc itself, so moving it never drags old gold in.
   - The disc is scaled to Lilly's disc and moved so the icon's centre lands on the ring centre.
   - The ring is fitted from the trim mask (inner and outer gold edges, 720 rays).

   How the icon centre is found (`icon.centre`):
   - `star_tips`: fits a pentagram's five straight strokes; centre = mean of the five outer tips (MAGIC).
   - `bbox`: the middle of the icon's silhouette box (cross, helmet, iron cross, hammer and sickle).
   - `centroid`: the silhouette's centre of mass.
   - `ring`: keeps the artist's own centring. Used for:
     - PSYCHIC, because Lilly's brain is the master; `bbox` would lift it 8.8 px.
     - PHYSICAL, where the fist's shadowed lower half can't be cut out from the olive disc.
     - SHADOW, where the black hole sits in the middle of scattered stars.
     - CHIVALRY, where the helmet's dark shoulders merge into the night sky (the box came out 12 px short on one side).
     - RELIGION (since 2026-11-30): `bbox` dropped the cross about 12 px.

   `icon.nudge: [dx, dy]` adds a manual shift; the right side gets its x mirrored unless `mirror_nudge` is false.
   `icon.max_shift` (24 px) caps an automatic move. `icon.scale_to_ring: false` keeps the disc at its own size.
   RELIGION and SHADOW use this, because their bright or dark discs fool the disc-edge fit and they were shrunk 4–7%.
6. **Trim**: worn-metal relief built from the visible gold (trim minus outlines):
   - rounded ribbons with bright ridges
   - darker lows where the gold meets an outline
   - the two junction spirals rise as domes (`trim.spirals`: x, y, size, height)
   - gentle undulation, tone drift, fine scuffs and pits
   - light from the upper left

   The trim is finished in two steps:
   1. The base metal (light and wear) is tone-matched to `tone_target` on the trim core: mean 175, sd 34
      (Lilly's trim measures 175 / 31).
   2. The specular glints are added after that (`spec_gain`, default 40; `shine`, default 16), so the match
      can't flatten them.

   The bevel comes from `ribbon_radius` (4 px) and `bump` (6). Metals are `gold` (default), `silver`, `iron` and
   `emerald`; set `"trim": {"metal": "emerald"}` on a type for a variant such as Chad's gem frame.
   Photo trims (`materials`): blood, stone, wood, amethyst, diamond, peridot, ruby, sapphire, tanzanite and topaz.
   Their colours are the photo's own (the mean colour of each brightness band), and the photo's detail is tiled
   over the relief. Stone and wood use only the middle of the photo, because those photos have carved borders. The trim's wear
   pattern uses the global seed, so every type gets the same worn trim unless the type sets `trim.seed_salt`.
7. **Outlines**: near-black (`outline_colour`) from `outlines_mask_3`.
8. **Composite**:
   - Outlines go over the trim, and the trim goes over the rest.
   - The lower layers share what is left according to their own soft mask weights, normalised. A seam between
     two spaces therefore blends the two colours, with no dark fringe and no halo round the medallions.
   - The trim and outline edges get a 0.65 px render-time antialias; the mask files stay as they are.

## Output (`exports\_REVIEW\blank_builder_<timestamp>\`)

- `<type>_gold.png` and `.jpg` (q95). The names match the live ones (`german_equipment_gold`, ...) so they can be compared side by side.
- `contact_sheet.jpg`: Lilly plus every type.
- `side_by_side_lilly.jpg`: Lilly next to the built PSYCHIC, full size. `side_by_side\<type>_vs_lilly.jpg`: every type next to Lilly.
- `QC.md` (readable) and `qc_report.json` (all numbers). `qc_gaps.png` shows any uncovered pixels:
  - red = a real gap
  - green = the two junction triangles
- `types_used.json`: the exact config used.

## QC (built in)

- **Gaps:** pixels no mask covers (max < 0.5), not counting the two junction triangles. It should be 0.
- **Geometry:** each box is measured from the masks (section plus its own outline ring) against Lilly's boxes:
  - art 127,213–1089,1095
  - name 249,145–967,261
  - type 100,1107–752,1227
  - power centre 946,1171 r170
  - description 112,1241–1104,1535

  The tolerance is `qc.box_tolerance_px` (6). The art top measures 224 against Lilly's 213, and the art bottom 1101
  against 1095. These are flagged CHECK, because the brief's numbers come from the older engine masks, measured differently.
- **Dark lines vs Lilly:** the best whole-pixel shift between the blank's dark lines and Lilly's (should be 0,0).
- **Medallion offset:** re-measured on the finished blank with the same method (px from the ring centre).
- **Trim tone:** mean and sd of the base metal after matching, and with the shine added. Lilly's own trim, measured on the same core, is also reported.
- **Name plate and description:** whether they are exactly Lilly's pixels.

## Deterministic

The same seed, `types.json` and input files give the same pixels (checked byte for byte). Each type's
textures use their own seed, made from the main seed (or the type's `seed`), the type key and the layer's
salt. Adding or reordering types doesn't change the others. The editor's preview cache never changes pixels;
the tests compare against a build without it.

## Files

- `blank_builder.py`: the builder and command line.
- `blank_builder_gui.py` and `Blank Builder.bat`: the editor.
- `types.json`: the config. `types.json.bak_<timestamp>`: backups, one per save.
- `types_default.json`: what Reset goes back to.
- `sample_palettes.py`: re-samples the palettes from the current gold blanks. It prints JSON and never edits `types.json`.

## Rarities

Only the trim changes between rarities (as on the old blanks). Build them with

    python tools\blank_builder\blank_builder.py --rarities all          (or e.g. --rarities wood,stone)

or tick them under "Build rarities" in the editor; "Preview rarity" shows the selected type in any rarity.
Files are named `<type>_<rarity>.png` (e.g. `psychic_wood.png`). With more than one rarity the folder has
`contact_sheet.jpg` (types down, rarities across) and one `contact_sheet_<rarity>.jpg` each.
Gemstone blanks are per character (`gems` in types.json, same names as `assets\blanks\gems\`): ruby_lilly (PSYCHIC),
amethyst_isabella (MAGIC), tanzanite_ida (SHADOW), diamond_andreas and peridot_damian (PHYSICAL), topaz_grigori
(RELIGION), emerald_chadovsky (CHIVALRY, `emerald_gem` = the emerald photo). Only the trim changes. Build them with
`--gems all` (alone it builds only the gems; add `--rarities ...` for both). In the editor pick `gem: <name>` under
Preview rarity; the editor switches to that character's type.

Gem colours: each gem's brightness, contrast, saturation and hue were measured against the old blank in
`assets\blanks\gems\` and fitted (contrast capped at 28 so the sheen stays smooth; photo detail 0.35).
In the editor, pick `gem: <name>` under Preview rarity: the Trim tab then edits that gem only.
