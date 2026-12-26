# Supports modelled into the part

A modelled support is worth its effort when the slicer's own support would scar a visible face, fill a cavity that cannot be reached, or use far more material. Otherwise use the slicer's tree support, which can also use layer heights and gaps that a model cannot.

## Contact beside the part

Two bodies can touch while each keeps its own closed outer wall. The break then follows the line between the walls, and the part's wall stays whole. If the bodies merge, the wall runs out into the support and back, and removing the support opens it.

**What keeps the walls separate (sliced):**

| How the support is modelled | Touching | 0.05 mm gap | 0.1 mm gap or more |
|---|---|---|---|
| Separate object | separate | separate | separate |
| Second part of the same object, same settings | **merged** | separate | separate |
| Second part, with a different wall count or outer wall speed | separate | separate | separate |
| Same mesh as the part | **merged** | **merged** | separate |

- A second part with a different `wall_loops` value is the most convenient choice: the bodies touch, stay separate and move together. In Bambu Studio, add the support as a part of the object and change the wall count for that part. Separate objects also work, but auto-arrange moves them apart.
- To do this without the window, see "Giving one body its own settings" below.
- An STL holds one mesh, so give its supports a gap of 0.1 mm, or export the support as its own file.
- In one mesh, cracks under about 0.1 mm close because of the gap closing radius (`slice_closing_radius`, 0.049 mm). Interface shells, infill density and XY compensation do not separate merged bodies.
- Do not overlap the bodies. One of them is then cut away where they meet, which leaves a notch.
- On the first layer, elephant foot compensation shrinks each body, so contacts there open up. Start tines from the second layer or higher.

**Separate walls do not make the joint weak.** In PLA, lines laid side by side without overlap held 35 MPa, against 38 MPa with the usual small overlap [1, measured]. A joint against a wall that has already cooled is probably weaker, but no measurement was found. Set the strength by the contact area. As an upper limit (derived), a tine 1.2 mm wide and one 0.2 mm layer high holds about 8 N. A face 20 mm wide and 5 mm high could hold thousands, and will not come off by hand.

**Gap or no gap:** start with touching tines and a small contact. If they leave marks, open the gap to 0.05–0.1 mm. If they let go during the print, add tines. For a larger area, users report that 0.15 mm comes loose with effort, 0.2 mm separates and 0.25 mm is easy. These reports are for pins enclosed on all sides, mostly in PLA. Expect PETG and TPU to hold harder.

## Contact under the part

A layer is melted onto whatever it is laid on, over the full area, whichever body that belongs to. Use one of these:

1. **One empty layer.** The slicer samples each layer at mid-height, so gaps snap to whole layers. At 0.2 mm layers a 0.1 mm gap leaves no empty layer and the faces fuse without a warning (sliced). Put both faces on layer boundaries and make the gap exactly one layer high. A half-layer value such as 0.3 mm can come out as one or two.
2. **A material that does not bond, with no gap.** This gives the smoothest underside and suits printers with two nozzles. Use PETG for the contact layers under PLA, or the reverse, and only for those layers. Bambu Lab lists PLA Basic with PETG HF or PETG Basic, and excludes matte, silk and fibre-filled PLA [2].
3. **Less area.** End the support in ridges one or two lines wide, close enough for a short bridge (5 mm is a starting point, derived). The lines above must cross the ridges at right angles. Set `bridge_angle` to make them do so, because the slicer's own choice can differ between two similar parts (sliced).

With one empty layer the face above prints as a bridge, so its underside is slightly rough. With 0.6 and 0.8 mm nozzles a whole layer is a large gap; use a height-range setting to print thinner layers around the contact (derived).

## Building one

1. Choose a contact face that is hidden or will be trimmed.
2. To steady a tall or leaning part, stand a fin 0.8–1.2 mm thick about 1 mm from it. Join it with tines 1–2 lines wide and 1–3 layers high, spaced only as closely as the part needs to stay still.
3. To carry a flat ceiling, end the support one layer below it in ridges. Keep the support about 0.5 mm clear of the upright wall beside it. Run the ridges out from that wall, or run the bridging lines out from it, so that every line has something under both ends.
4. Give the fin a foot or a brim, since it is a tall, narrow piece on its own.
5. Leave an opening for fingers or pliers, and room to wiggle the fin sideways.
6. Keep the seam away from the tines.
7. Slice, and look at the layers with tines: two separate outer walls must show at each contact.
8. For a new material or nozzle, print a short piece with three or four contact sizes first. This takes the place of the missing measurements.

**Removing it:** wiggle the fin sideways to crack the tines, then pull along the layers. Do not lift the part by the support.

## Giving one body its own settings

Export the part and the support as separate STL files in the same coordinates. Then list them in a JSON file for Bambu Studio's command line:

```json
{"plates": [{"plate_name": "part", "need_arrange": true, "objects": [
  {"path": "/full/path/part.stl", "count": 1, "filaments": [1], "assemble_index": [1],
   "pos_x": [0], "pos_y": [0], "pos_z": [0]},
  {"path": "/full/path/support.stl", "count": 1, "filaments": [1], "assemble_index": [1],
   "pos_x": [0], "pos_y": [0], "pos_z": [0], "print_params": {"wall_loops": "3"}}]}]}
```

```sh
bambu-studio --datadir <scratch folder> --load-settings "machine.json;process.json" --load-filaments filament.json \
  --load-assemble-list parts.json --slice 0 --outputdir <folder> --export-3mf sliced.3mf
```

The same `assemble_index` makes them parts of one object. The settings in `print_params` are saved in the 3MF and still apply when it is sliced again (sliced). Give the support a wall count that differs from the part's. The three profile files must hold every setting, including those inherited from parent profiles.

## Slicer supports

- **Starting point (Bambu Lab profiles, documented):** tree support, 0.2 mm above and below, 0.35 mm to the side, two contact layers with lines 0.5 mm apart, from 30° above horizontal.
- **Distance under the part, same material:** Bambu Lab advises about one layer and Prusa 50–75 % of a layer. More distance comes off more easily and leaves a rougher face.
- **More or denser contact layers** give a flatter underside and hold harder. A concentric pattern tends to come off in one piece.

## Sources

1. Li, Xu, Fang 2024, strength of printed PLA across and between lines: https://opus.lib.uts.edu.au/bitstream/10453/186075/2/1-s2.0-S026382312400243X-main.pdf
2. Bambu Lab, PLA and PETG as support for each other: https://wiki.bambulab.com/en/filament-acc/filament/h2d-pla-and-petg-mutual-support
3. Support that touches without merging: https://hackaday.com/2026/01/22/touchless-support-leaves-no-mark
4. Small gaps closing in the slicer: https://forum.bambulab.com/t/slicer-fusing-parts-with-small-gaps/251065
5. Bambu Studio support settings: https://wiki.bambulab.com/en/software/bambu-studio/support
6. Prusa support settings: https://help.prusa3d.com/article/support-material_1698
7. Shapes that need no support: https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135
