# Custom icons (optional)

Named-character portraits already ship inside the editor. Extra PNGs here
override or extend them. Item icons are optional: without one, an item gets a
coloured dot by type. Anyone without a portrait still gets the coloured dot in
the unit list and an initials badge in the header.

| Folder | File name | Shown |
|---|---|---|
| `items/` | the item id (`cac4f645.png`) **or** its English name in lower case with `_` for spaces (`iron_sword.png`) | next to the item in every list, scaled to ~22 px |
| `units/` | the unit's name as the editor shows it (`Cai.png`) or the same in lower case (`cai.png`) | beside the name in the unit list, and in the unit header |

On a packaged Mac build, drop custom icons in
`~/Library/Application Support/Fortune's Weave Save Editor/icons/` instead.
On Windows and Linux, use the `icons/` folder next to the program.

Ids are shown in the *Id* column of the item catalogue. PNG only (Tk reads it
natively); square images look best.
