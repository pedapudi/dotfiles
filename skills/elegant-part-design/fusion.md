# Autodesk Fusion Reference for Elegant Mechanical Parts

Apply these Fusion-specific patterns alongside `SKILL.md`.

## 1. Master Layout Sketches and Parameters

- Store all shared interface coordinates, wall thicknesses, reveal gaps, and the `R1 / R2 / R3` radius family in **Modify → Change Parameters** before creating sketches.
- Create a top-level **Master Layout** component holding two orthographic layout sketches:
  - **Sagittal / Primary Silhouette Sketch:** Full outer outline of all linked parts (a chain of links, or a body and its covers) in one sketch so shared hub radii, tangencies, and reveal gaps stay locked across components.
  - **Section / Depth Sketch:** Parting planes, structural plate thicknesses, outboard tapers, and clearance envelopes.
- Constrain every silhouette transition with **Tangent (G1)** or **Curvature (G2)** constraints. Turn on **Show Curvature Comb** inside the sketch to verify smooth, monotonic curvature along arcs and control-point splines (prefer degree-3 or degree-5 control-point splines with 4–6 poles over dense fit-point splines).

## 2. Timeline Order and Primary Form

Follow a strict single-body-first timeline inside each component:

1. **Primary solid:** Extrude the master silhouette as one continuous body (`New Body`). To taper thickness cleanly while keeping planar faces, create a **Construct → Plane at Angle** and extrude **Extent Type: To Object** onto that plane (or apply **Modify → Draft** from the parting plane).
2. **Optional gentle crown:** When a subtly crowned outer fairing is needed, build one single-span **Surface → Loft** or **Surface → Patch** (`G1`/`G2`) slightly wider than the silhouette, then trim the extruded blank with **Modify → Replace Face** or **Split Body**. Keep circular mounting lands planar.
3. **Primary perimeter fillet (`R1`):** Run **Modify → Fillet** on the unbroken outer perimeter loop with **Tangent Chain** enabled and **Continuity: Curvature (G2)** (or **Constant Radius** for strictly machined parts). Use **Rule Fillet** (`All Edges` of the primary extrude feature) when edge counts may change across revisions.
4. **Shell:** Run **Modify → Shell** removing the flat parting face (`Direction: Inside`, `Thickness: wall`). Because `R1` ran first, the inner cavity tracks the outer round uniformly.
5. **Internal structure:** Project the master layout into an internal sketch on the parting face. Extrude mounting columns, dowel bosses, ribs (`Draft` ≥ 0° along the inner setup axis), and hidden metal-plate pockets with `R >= 3.2 mm` internal corners.
6. **Architectural reveals and openings:** Cut fork clearances and shallow circular reveal grooves (`0.8 mm × 0.7 mm`) using **Thin Extrude** (`Cut`) or **Sweep** (`Cut`) along a sketch curve inside the flat land.
7. **Fasteners:** Use **Create → Hole** with `ISO Metric Profile`, `Socket Head Cap Screw (ISO 4762)`, clearance fit, placed strictly on planar faces perpendicular to the hole axis.
8. **Tertiary edge breaks (`R3`):** Apply `R0.6–R1.0 mm` fillets or chamfers to exposed opening rims and counterbore entries in one grouped feature at the end of the timeline.

## 3. Multi-Part Joint Continuity

- Build mating parts as separate **Components** referencing the same Master Layout sketch so changing a joint radius updates both parts together.
- Use **As-Built Joints** or **Revolute Joints** with motion limits to sweep the assembly through the nominal pose and both ends of travel.
- Run **Inspect → Interference** across key poses and verify constant concentric reveal gaps around rotating hubs.

## 4. Built-In Visual and Surface Inspection

Run these built-in Fusion checks before exporting:

- **Shaded view without edges:** Switch Visual Style to **Shaded** (`Ctrl+4`, hiding visible edges) from side, front, top, and three-quarter views to expose G0 shading breaks and surface bulges.
- **Zebra Analysis (`Inspect → Zebra Analysis`):** Set high-contrast horizontal and vertical stripes. Confirm stripes flow smoothly across the perimeter fillet and transitions with no sharp kinks (G0) or closed-ring bullseyes (pillowed bulges).
- **Curvature Map (`Inspect → Curvature Map Analysis`):** Confirm broad faces show uniform low curvature and perimeter fillets show even curvature bands with no pinch hotspots.
- **Section Analysis (`Inspect → Section Analysis`):** Drag a section plane along the part length at `15–20 mm` steps to verify uniform wall thickness, flat-land fraction, and zero hidden internal collisions with metal plates or bearings.
- **Accessibility / Draft Analysis (`Inspect → Draft Analysis`):** Run once along each listed CNC setup axis (0° limit), including the parting-face direction, to verify zero undercuts on every face.
- **Parameter robustness check:** Change one primary parameter in **Change Parameters** by `±10%` and confirm the entire timeline recomputes with zero yellow warnings or red errors.
