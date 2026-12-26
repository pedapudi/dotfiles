---
name: 3d-print-design
description: Use before designing, modelling, slicing or preparing any part for FDM (filament) 3D printing, and whenever a print warps, lifts, fuses to its brim or support, or comes out with scars or poor surfaces. Covers orientation, warp by material (PLA, PETG, ABS, ASA, TPU, nylon, PC), brims that hold and still peel off, supports modelled into the part that break off cleanly, support-free shapes, and surface, strength and fit. Includes the behaviour of Bambu Studio and OrcaSlicer and a script that checks the sliced first layer for unheld corners. Use it even when the user only asks for an STL, a 3MF or a printable model.
---

# Design for 3D printing

A part prints well when it stays on the plate, every layer has something under it, and whatever helped it print comes off without a mark. Settle these in the geometry and the slicer settings, then read the sliced file to confirm them. Slicers drop brims, merge bodies and close gaps without a warning.

Values here carry their basis. **Measured** values come from a controlled test, **documented** values from a slicer or printer maker, and **reported** values from users. **Sliced** values were read from Bambu Studio 02.09.02.65 toolpaths at a 0.4 mm nozzle and 0.2 mm layers. **Derived** values follow from the others. Treat reported and derived values as starting points.

## 1. Find out what decides the design

Material, nozzle, printer and plate; which faces show; which surfaces must fit something; which way the load pulls. Take what you can from the project files and the slicer profile, and ask only for what is missing. Without an answer, assume PLA, a 0.4 mm nozzle and a textured PEI plate, and say so.

## 2. Orient the part and remove the need for support

Choose the orientation in this order: load along the layers, a broad flat face down, show faces upright or on the plate, then the fewest overhangs. PLA pulled apart across its layers held about half of what it held along them (31 against 63 MPa, measured).

| Feature | Print it without support by |
|---|---|
| Underside | A slope of 45° or steeper. Up to 60° from vertical often works, with a rougher face. |
| Bottom edge | A 45° chamfer. A fillet starts nearly flat and droops. |
| Hole on its side | A teardrop, or a flat roof about one layer above the circle. |
| Hidden cavity | A 45° gable roof. |
| Flat ceiling | A bridge with both ends on material. Under 10 mm is dependable. Sources disagree between 10 and 25 mm. Check the direction of the lines in the sliced file: the slicer may run them the long way (section 6). |
| Counterbore facing down | Two stepped layers that bridge across the hole, the second at 90° to the first, or one closed layer to drill out. |

If a face still needs support, split the part there or model a support (section 4).

## 3. Hold the part down

Each layer shrinks as it cools and pulls inward on the layers below. This lifts the free ends of **every separate piece of the first layer**. The unbroken length matters most: in tests on ABS plates it explained about 90 % of the warp (measured).

1. **Look at the first-layer section, not the outline from above.** A groove or notch through the bottom splits it and makes new free ends that the outer outline does not show. Thin walls lift too, because they have little area on the plate.
2. **Shorten and soften.** Split long parts, round upright corners (4 mm or more, reported), and keep the first layer in one piece where the design allows. A relief slot shortens the pull, but one that cuts the first layer needs its own hold-down.
3. **Use a brim by default, and set it by hand.** Choose the outer brim, 5 mm wide, for any part with long or thin walls or sharp corners, and for any material that warps more than PLA. Leave it off only for a compact part with a broad, solid base, or when a clean bottom edge matters more, and state the reason. Bambu Studio's automatic brim checks only whether the part could topple. It adds nothing for warp.
4. **Let the slicer draw the brim.** Its lines run beside the part's edge, one layer high, so it can peel off along that edge. A brim or disc modelled into the part either fuses to it and tears the edge, or stands clear and holds nothing. Where a full brim is too much, use the slicer's painted brim ears at the free ends.
5. **Give the brim an upright edge to peel from.** Keep the outline of the first two layers the same. Start any bottom chamfer above them, and set these two layers in from the visible face, so that what is left of the brim stays hidden. A chamfer that starts at the plate puts the second layer on top of the brim, which fuses them (sliced).
6. **Set the material's conditions.** ABS, ASA, PC and nylon need an enclosed, warm chamber. A brim alone does not hold large parts in these materials.

Read `references/warp-and-brims.md` for the materials table, the brim gap and how to peel a brim cleanly.

## 4. Supports that come off cleanly

Read `references/supports.md` before modelling a support. The principles:

- **Beside the part, contact can break cleanly.** Keep the support a separate body so that the part's own outer wall runs unbroken past it. Touching walls still bond, at close to full strength per area, so make each contact small. Join the support to the part with tines, which are small fingers 1–2 lines wide and 1–3 layers high.
- **Under the part, separate walls do not help.** A layer fuses to whatever it is laid on. Leave one whole empty layer, or print the contact layers in a material that does not bond, such as PETG under PLA.
- **Put contacts on hidden faces,** and leave room to grip and wiggle the support. Pull along the layers.
- **A support standing on the plate is also a free piece of the first layer.** Give it a foot or a brim.

## 5. Surface, strength and fit

- **Remove thin leftovers.** Two cutouts close together leave a sliver between them that nobody designed. It warps, wobbles under the nozzle and snaps when handled. Ask what it is for. If it has no job, delete it by joining the two cutouts into one opening. If it has a job, move the cutouts apart.
- **Thickness of the walls that stay:** make them at least four lines wide, two for each face, and about 2 mm at a 0.4 mm nozzle. Go thinner only where the part has to flex or the space forces it, and say so. A wall held at one end only, such as a tongue at an edge, needs about twice that (calculated for a finger pushing on a PLA tongue 34 mm tall and 8 mm wide). Use whole numbers of lines, since other thicknesses leave thin gap fill.
- **Check for thin places** in sections at several heights, after all cutouts are made. Shrink each section by half the least wall and grow it back by the same amount. What does not come back, apart from the tips of sharp corners, is too thin.
- **Strength:** add walls before infill. Keep the layer height at or under half the nozzle diameter. Avoid grid infill for tall or fast prints, since its lines cross and leave bumps the nozzle can strike.
- **Seam:** give the slicer a concave corner or a back edge to hide it in. Paint it away from support contacts and thin edges.
- **First layer spread:** the first layer is pressed wider than the rest. The slicer's elephant foot compensation shrinks it to match, and Bambu Studio profiles have this on. Keep it on when the part has a brim: without it the first layer sits about 0.15 mm closer to the brim and is more likely to fuse to it (see the gap table in `references/warp-and-brims.md`).
- **Fits:** start with 0.2 mm of clearance per side for a loose fit, 0.1 mm for a tight one and 0.3 mm for moving parts (documented). Upright holes print small; add about 0.2 mm to the diameter or drill them.
- **Size:** PLA shrinks about 0.35 %, PETG 0.4 %, ABS and ASA 0.7 % (measured). Correct for this on long parts.
- **Even cooling:** a sudden change in layer area changes the gloss. Keep the section steady or print more copies at once.
- **Best faces:** the plate gives the smoothest flat face. Ironing suits only flat tops.

## 6. Slice and check before handing over

Slice with the real printer, nozzle and filament profile, then:

1. Run `python3 scripts/first_layer.py <sliced file>`. It lists each separate piece of the first layer and every outward corner with no brim beside it. Hold each listed corner, or say why it can stay free.
2. Look at the layers where supports meet the part. The part's outer wall must run unbroken past each tine, and each gap under a face must show an empty layer.
3. Look at the first layer over each open span. Its lines must run the short way, from one support to the next. The slicer chooses the direction and can lay lines 260 mm long over a 25 mm gap (sliced). Set `bridge_angle` for that part or region: 90 runs the lines front to back, 180 runs them left to right, and 0 means automatic.
4. Check for unexpected supports, for thin leftovers between cutouts, and that small contacts were not dropped.

If a fit, a gap or a contact decides whether the part works and no value here is measured for that material, print a small test piece of that detail first.

Tell the user in a few lines: the orientation, material and profile; what to remove and how; what to look at while the first layers print; and which values are untested. A sliced file shows where the plastic goes. It does not show that it sticks, so do not call a part proven until it has been printed.
