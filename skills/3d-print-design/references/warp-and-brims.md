# Warp, materials and brims

## Why ends lift

Hot plastic shrinks onto cooler plastic below it, so the top of the part always pulls inward. The pull acts above the plate and turns into a lifting force at the free ends. It grows with the shrinkage, the unbroken length and the height the pull acts at. The plate resists only where the part touches it.

- ABS plates in a 75 °C chamber warped about 0.4, 0.65 and 1.0 mm at lengths of 60, 100 and 140 mm. Width had no significant effect. [1, measured]
- One example: a PLA piece with 1.6 mm walls, 280 mm long and 27 mm tall, lifted an estimated 2 mm at the two wall ends beside a groove. The hold-down discs sat only on the corners of the overall outline, and the automatic brim had added nothing.

Holding a part down does not remove the pull. If a brim holds but the flexible plate lifts with it, or the part bends after removal, change the geometry: split it, shorten it or make its section lighter.

## Materials

Bed, chamber and fan are Bambu Lab profile values for a textured PEI plate (documented); use the profile of the actual filament where it differs. Shrinkage is measured [2]; a dash means no measured value was found. The order of warp risk is Bambu Lab's: PC, PA6-CF, PA, ABS, ASA, PETG, PLA from worst to best [3].

| Material | Shrinkage | Bed °C | Chamber | Part fan | Layers without fan | What it needs |
|---|---|---|---|---|---|---|
| PLA | 0.35 % | 55 | open or vented | high | 1 | Brim for long or thin parts |
| PLA, matte or fibre-filled | – | 55 | open or vented | high | 1 | As PLA. Matte PLA has about half the impact strength between layers, so remove brims and supports gently |
| PETG | 0.4 % | 70 | open | 10–40 % | 3 | Brim. It bonds strongly to itself, so supports and brims are harder to remove |
| TPU 95A | – | 35 | open | high | 1 | Rarely warps. A brim helps tall, thin parts |
| ABS, ASA | 0.7 % | 90–100 | 65 °C | 10–60 % | 3 | Enclosure and brim, no draughts |
| Nylon with fibre | – | 100 | 60 °C | 10–30 % | 3 | Enclosure, dry filament, glue and brim |
| PC | – | 110 | 60 °C | 10–60 % | 3 | Enclosure, glue and brim. The highest risk |

- **PLA bed temperature:** sources disagree. On glass and polyimide, grip was best at 60–70 °C [4, measured]; a study of thin walls advises 50 °C or less because a hot bed keeps the lowest layers soft [5]. Stay with the profile value and rely on the brim.
- **Fan:** if one side of a long PLA part lifts, turn the auxiliary (side) fan down or off first (reported).
- **Advice without test data:** corner rounding, low or gyroid infill, draft shields, and the claim that matte PLA warps less.

## Setting the brim

| Setting (Bambu Studio and OrcaSlicer key) | Start with | Reason |
|---|---|---|
| `brim_type` | `outer_only` | `auto_brim` in Bambu Studio multiplies its warp estimate by zero, so long, thin and flat parts get no brim [6]. OrcaSlicer keeps the estimate, but the result still needs checking. |
| `brim_width` | 5 mm; 8–10 mm for ABS, ASA, PC and nylon | 5 mm is the Bambu Lab profile value. The wider value is a guess, since no controlled width test was found. |
| `brim_object_gap` | 0.1 mm | See below. For a part that has lifted before, widen the brim or line the inside as well before closing the gap. |

- `outer_and_inner` also lines holes. Use it for thin rings and frames when the outer brim alone has not held.
- An outer brim follows each separate piece of the first layer, so it also covers the ends beside a groove at least about 1.5 mm wide (derived).
- `brim_ears` means points placed by hand in Bambu Studio and automatic ears in OrcaSlicer. In Bambu Studio an empty list of points gives no brim.

**The real gap is wider than the setting.** Bambu Studio and OrcaSlicer shrink the first layer slightly to offset its spread (elephant foot compensation) and measure the brim gap from the outline before shrinking. PrusaSlicer documents the opposite order, so gap values do not transfer between them.

| Gap setting | Compensation | Distance between brim and part (sliced) |
|---|---|---|
| 0.1 mm | 0.15 mm | 0.23 mm |
| 0 | 0.15 mm | 0.13 mm |
| 0 | 0 | touching |

First-layer squish closes part of this. The compensation of 0.15 mm is the profile's estimate of how far the first layer spreads. If the part and the brim both spread that far, a setting of 0.1 mm leaves them just touching (derived). Some users report that the brim did not hold even at 0, so watch the first layers.

**Why a light contact is enough.** Warp loads the brim along its length at once, while peeling loads only the few millimetres at the moving front. The brim is also a thin strip that lifts off the plate at its inner edge under a small force, so a stronger bond to the part adds scars and little hold. For more hold, add brim area (derived).

**The second layer must not reach over the brim.** With a 45° chamfer from the plate up, the second layer covered the innermost brim line by about 0.1 mm along most of the edge, at a 0.1 mm gap and 0.2 mm layers. With the first two layers upright and the chamfer above them, it covered none (sliced).

No measurement of peel force against gap was found for any material. If the brim lets go, reduce the gap. If it fuses, raise the gap by 0.05 mm, and check the first-layer height and flow, which are common causes.

**Brims and discs modelled into the part (sliced).** With 0.15 mm compensation, a gap of 0.05 mm or less in one mesh closes and the brim fuses. A gap of 0.1 mm opens to about 0.4 mm and holds nothing. A fused disc has to be cut off, and its lines run through the part's edge. Discs 0.4 mm thick on five matte PLA test parts left torn edges wherever they were removed.

## Peeling a brim cleanly

These steps follow from how the edge is built and have not been compared in a test.

1. Let the plate cool, so that the part releases and the edge is stiff.
2. Flex the plate and lift the part off with its brim attached.
3. Start at a corner and fold the brim down, away from the walls, then pull along the edge. Pulling it straight up can split matte PLA between layers.
4. Clean any remaining edge with a deburring tool. The second layer overhangs the first slightly, which hides a small burr.

## Sources

1. Armillotta et al., warping of ABS plates: https://bura.brunel.ac.uk/bitstream/2438/25747/1/FullText.pdf
2. CNC Kitchen, shrinkage: https://www.cnckitchen.com/blog/calibration-cubes-are-bad-this-is-how-you-calibrate-your-3d-printer
3. Bambu Lab, warping: https://wiki.bambulab.com/en/filament-acc/filament/print-quality/warping-falling-off-collapsing
4. PLA adhesion and bed temperature: https://par.nsf.gov/servlets/purl/10291472
5. Curvature of thin PLA walls: https://hal.archives-ouvertes.fr/hal-02111375
6. Bambu Studio brim code, `configBrimWidthByVolumeGroups`: https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/Brim.cpp
